"""Full-Stack Engine for end-to-end testing."""
import asyncio
from typing import Dict, List, Optional, Any
from devguardian.core.project import ProjectManager
from devguardian.frontend.engine import FrontendEngine
from devguardian.backend.engine import BackendEngine
from devguardian.fullstack.flow_manager import FlowManager
from devguardian.fullstack.flow_executor import FlowExecutor
from devguardian.fullstack.contract_validator import ContractValidator
from devguardian.database.repositories import EndpointRepository
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class FullStackEngine:
    """Main full-stack testing engine."""
    
    def __init__(self, project_manager: ProjectManager):
        """Initialize full-stack engine.
        
        Args:
            project_manager: Initialized project manager.
        """
        self.project_manager = project_manager
        self.config = project_manager.get_config()
        
        if not self.config.fullstack:
            raise ValueError("Full-stack configuration not found")
        
        # Initialize sub-engines
        self.backend_engine = BackendEngine(project_manager)
        self.frontend_engine = FrontendEngine(project_manager)
        
        # Initialize flow manager
        self.flow_manager = FlowManager(self.config)
        
        # Initialize Playwright runner for flows
        from devguardian.frontend.testing.playwright_runner import PlaywrightRunner
        frontend_config = self.config.frontend if self.config.frontend else None
        self.playwright_runner = PlaywrightRunner(
            base_url=self.config.fullstack.frontend_url,
            headless=frontend_config.headless if frontend_config else True,
            max_concurrent=1,  # Sequential flow execution
        )
    
    async def _get_project_id(self) -> int:
        """Get project ID from database.
        
        Returns:
            Project ID.
        """
        async with self.project_manager.get_db_session() as session:
            from devguardian.database.repositories import ProjectRepository
            project_repo = ProjectRepository(session)
            project = await project_repo.get_by_name(self.config.project_name)
            if project:
                return project.id
            raise RuntimeError(f"Project {self.config.project_name} not found")
    
    async def check_health(self) -> Dict[str, bool]:
        """Check health of backend and frontend servers.
        
        Returns:
            Dictionary with health status for each service.
        """
        health_status = {
            "backend": False,
            "frontend": False,
        }
        
        # Check backend
        if self.config.backend:
            try:
                from devguardian.utils.http_client import AsyncHttpClient
                backend_client = AsyncHttpClient(
                    base_url=self.config.backend.base_url,
                    timeout=5,
                )
                response = await backend_client.get("/health")
                health_status["backend"] = response.status_code == 200
            except Exception as e:
                logger.warning(f"Backend health check failed: {e}")
        
        # Check frontend
        if self.config.frontend:
            try:
                from devguardian.utils.http_client import AsyncHttpClient
                frontend_client = AsyncHttpClient(
                    base_url=self.config.fullstack.frontend_url,
                    timeout=5,
                )
                response = await frontend_client.get("/")
                health_status["frontend"] = response.status_code in [200, 404]  # 404 is OK for SPA
            except Exception as e:
                logger.warning(f"Frontend health check failed: {e}")
        
        return health_status
    
    async def execute_flows(
        self,
        flow_names: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Execute user flows.
        
        Args:
            flow_names: Optional list of flow names to execute. If None, executes all.
            
        Returns:
            Flow execution results.
        """
        logger.info("Starting full-stack flow execution")
        
        # Load flows
        all_flows = self.flow_manager.load_flows()
        
        if not all_flows:
            return {
                "status": "skipped",
                "message": "No flows configured",
            }
        
        # Filter flows if names provided
        flows_to_execute = all_flows
        if flow_names:
            flows_to_execute = [f for f in all_flows if f.get("name") in flow_names]
        
        if not flows_to_execute:
            return {
                "status": "error",
                "message": f"No flows found matching: {flow_names}",
            }
        
        # Check health
        health = await self.check_health()
        if not health.get("backend") or not health.get("frontend"):
            logger.warning("Health checks failed, but proceeding with flow execution")
        
        # Initialize Playwright
        await self.playwright_runner.initialize()
        
        # Initialize flow executor
        flow_executor = FlowExecutor(
            playwright_runner=self.playwright_runner,
            backend_url=self.config.backend.base_url if self.config.backend else "",
        )
        
        try:
            # Execute flows sequentially
            flow_results = []
            for flow in flows_to_execute:
                result = await flow_executor.execute_flow(flow)
                flow_results.append(result)
            
            # Get captured requests from all flows
            all_captured_requests = flow_executor.get_captured_requests()
            
            # Validate contracts if configured
            contract_results = None
            if self.config.fullstack.contracts:
                project_id = await self._get_project_id()
                async with self.project_manager.get_db_session() as session:
                    endpoint_repo = EndpointRepository(session)
                    contract_validator = ContractValidator(
                        endpoint_repo=endpoint_repo,
                        project_id=project_id,
                    )
                    contract_results = await contract_validator.validate_contracts(
                        contracts=self.config.fullstack.contracts,
                        captured_requests=all_captured_requests,
                    )
            
            # Aggregate results
            total_flows = len(flow_results)
            passed_flows = len([r for r in flow_results if r.get("status") == "passed"])
            failed_flows = total_flows - passed_flows
            
            return {
                "status": "completed",
                "total_flows": total_flows,
                "passed_flows": passed_flows,
                "failed_flows": failed_flows,
                "flow_results": flow_results,
                "contract_results": contract_results,
                "captured_requests": all_captured_requests,
            }
        
        finally:
            await self.playwright_runner.close()
    
    async def run(self) -> Dict[str, Any]:
        """Run full full-stack engine workflow.
        
        Returns:
            Engine execution results.
        """
        logger.info("Running Full-Stack Engine")
        
        # Execute flows
        flow_results = await self.execute_flows()
        
        # Optionally run backend and frontend engines for comprehensive testing
        backend_results = None
        frontend_results = None
        
        if self.config.fullstack.run_backend_tests:
            logger.info("Running backend tests as part of full-stack")
            backend_results = await self.backend_engine.execute_full_flow()
        
        if self.config.fullstack.run_frontend_tests:
            logger.info("Running frontend tests as part of full-stack")
            frontend_results = await self.frontend_engine.run()
        
        return {
            "status": "completed",
            "flow_results": flow_results,
            "backend_results": backend_results,
            "frontend_results": frontend_results,
        }

