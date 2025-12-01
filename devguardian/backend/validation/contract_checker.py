from typing import Dict, List, Optional, Any
from devguardian.database.models import Endpoint
from devguardian.database.repositories import EndpointRepository
from devguardian.backend.testing.response_analyzer import ResponseAnalyzer
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class ContractChecker:
    """Checks API contracts for breaking changes."""
    
    def __init__(
        self,
        endpoint_repo: EndpointRepository,
        response_analyzer: ResponseAnalyzer,
    ):
        """Initialize contract checker.
        
        Args:
            endpoint_repo: Endpoint repository.
            response_analyzer: Response analyzer.
        """
        self.endpoint_repo = endpoint_repo
        self.response_analyzer = response_analyzer
    
    async def check_contracts(
        self,
        project_id: int,
        endpoints: List[Endpoint],
    ) -> Dict[str, Any]:
        """Check contracts for multiple endpoints.
        
        Args:
            project_id: Project ID.
            endpoints: List of endpoints to check.
            
        Returns:
            Contract check results.
        """
        logger.info(f"Checking contracts for {len(endpoints)} endpoints")
        
        results = []
        breaking_changes = []
        
        for endpoint in endpoints:
            result = await self.check_endpoint_contract(project_id, endpoint)
            results.append(result)
            
            if result.get("is_breaking"):
                breaking_changes.append(result)
        
        return {
            "total_endpoints": len(endpoints),
            "endpoints_with_changes": len([r for r in results if r.get("has_changes")]),
            "breaking_changes": len(breaking_changes),
            "results": results,
        }
    
    async def check_endpoint_contract(
        self,
        project_id: int,
        endpoint: Endpoint,
    ) -> Dict[str, Any]:
        """Check contract for a single endpoint.
        
        Args:
            project_id: Project ID.
            endpoint: Endpoint to check.
            
        Returns:
            Contract check result.
        """
        # Get current response schema
        current_schema = endpoint.response_schema or {}
        
        # Compare with baseline
        comparison = await self.response_analyzer.compare_with_baseline(
            project_id=project_id,
            endpoint_path=endpoint.path,
            current_response=current_schema,
        )
        
        return {
            "endpoint_id": endpoint.id,
            "endpoint_path": endpoint.path,
            "has_changes": len(comparison.get("changes", [])) > 0,
            "is_breaking": comparison.get("is_breaking", False),
            "changes": comparison.get("changes", []),
            "breaking_changes": comparison.get("breaking_changes", []),
        }

