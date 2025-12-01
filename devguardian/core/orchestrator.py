import asyncio
from typing import List, Optional
from devguardian.core.modes import ExecutionMode
from devguardian.core.project import ProjectManager
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class DevGuardianOrchestrator:
    """Orchestrates execution across Backend, Frontend, and Full-Stack engines (async)."""
    
    def __init__(self, project_manager: ProjectManager):
        """Initialize orchestrator.
        
        Args:
            project_manager: Initialized project manager.
        """
        self.project_manager = project_manager
        self.config = project_manager.get_config()
    
    def determine_modes(self, requested_mode: Optional[ExecutionMode] = None) -> List[ExecutionMode]:
        """Determine which modes to execute.
        
        Args:
            requested_mode: Optional specific mode to run. If None, uses config.
            
        Returns:
            List of modes to execute.
        """
        if requested_mode:
            if requested_mode == ExecutionMode.AUTO:
                # Auto-detect based on config
                active_modes = self.config.get_active_modes()
                return [ExecutionMode(mode) for mode in active_modes]
            else:
                return [requested_mode]
        
        # Use config to determine modes
        active_modes = self.config.get_active_modes()
        if not active_modes:
            logger.warning("No active modes configured. Please configure backend, frontend, or fullstack in config.")
            return []
        
        return [ExecutionMode(mode) for mode in active_modes]
    
    async def run_backend(self) -> dict:
        """Run backend engine (async) with timeout protection.
        
        Returns:
            Execution results.
        """
        logger.info("Starting Backend Engine...")
        try:
            from devguardian.backend.engine import BackendEngine
            
            backend_engine = BackendEngine(self.project_manager)
            try:
                # Add timeout to prevent hanging (10 minutes max)
                results = await asyncio.wait_for(
                    backend_engine.execute_full_flow(),
                    timeout=600.0,  # 10 minutes
                )
                return {"status": "completed", "mode": "backend", "results": results}
            except asyncio.TimeoutError:
                logger.error("Backend engine timed out after 10 minutes")
                return {"status": "error", "mode": "backend", "error": "Execution timed out"}
            finally:
                await backend_engine.close()
        except Exception as e:
            logger.error(f"Backend engine execution failed: {e}")
            return {"status": "error", "mode": "backend", "error": str(e)}
    
    async def run_frontend(self) -> dict:
        """Run frontend engine (async).
        
        Returns:
            Execution results.
        """
        logger.info("Starting Frontend Engine...")
        try:
            from devguardian.frontend.engine import FrontendEngine
            
            frontend_engine = FrontendEngine(self.project_manager)
            try:
                results = await frontend_engine.run()
                return {"status": "completed", "mode": "frontend", "results": results}
            finally:
                # Cleanup handled by engine
                pass
        except Exception as e:
            logger.error(f"Frontend engine execution failed: {e}")
            return {"status": "error", "mode": "frontend", "error": str(e)}
    
    async def run_fullstack(self) -> dict:
        """Run full-stack engine (async).
        
        Returns:
            Execution results.
        """
        logger.info("Starting Full-Stack Engine...")
        try:
            from devguardian.fullstack.engine import FullStackEngine
            
            fullstack_engine = FullStackEngine(self.project_manager)
            try:
                results = await fullstack_engine.run()
                return {"status": "completed", "mode": "fullstack", "results": results}
            finally:
                # Cleanup handled by engine
                pass
        except Exception as e:
            logger.error(f"Full-stack engine execution failed: {e}")
            return {"status": "error", "mode": "fullstack", "error": str(e)}
    
    async def execute(self, mode: Optional[ExecutionMode] = None) -> dict:
        """Execute DevGuardian in specified mode(s) (async).
        
        Args:
            mode: Optional execution mode. If None, uses config.
            
        Returns:
            Combined execution results.
        """
        modes = self.determine_modes(mode)
        
        if not modes:
            return {"status": "error", "message": "No modes to execute"}
        
        results = {}
        
        # Run modes concurrently for better performance
        tasks = []
        for exec_mode in modes:
            if exec_mode == ExecutionMode.BACKEND:
                tasks.append(("backend", self.run_backend()))
            elif exec_mode == ExecutionMode.FRONTEND:
                tasks.append(("frontend", self.run_frontend()))
            elif exec_mode == ExecutionMode.FULLSTACK:
                tasks.append(("fullstack", self.run_fullstack()))
        
        # Execute all modes concurrently
        if tasks:
            task_results = await asyncio.gather(*[task[1] for task in tasks], return_exceptions=True)
            for (mode_name, _), result in zip(tasks, task_results):
                if isinstance(result, Exception):
                    results[mode_name] = {"status": "error", "error": str(result)}
                else:
                    results[mode_name] = result
        
        # Create timestamped run directory and generate reports
        from pathlib import Path
        from datetime import datetime
        from devguardian.reporting.html_reporter import HTMLReporter
        from devguardian.reporting.markdown_reporter import MarkdownReporter
        
        run_timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        runs_dir = self.project_manager.project_root / ".devguardian" / "runs"
        current_run_dir = runs_dir / f"run-{run_timestamp}"
        current_run_dir.mkdir(parents=True, exist_ok=True)
        
        # Set up file logging to capture all logs
        from devguardian.utils.logger import setup_file_logging
        log_file = current_run_dir / "execution.log"
        setup_file_logging(log_file)
        logger.info(f"Logging to file: {log_file}")
        
        # Generate reports in the run directory
        final_results = {
            "status": "completed",
            "modes": [m.value for m in modes],
            "results": results,
        }
        
        # Generate HTML report
        try:
            html_reporter = HTMLReporter()
            html_report_path = await html_reporter.generate_report(
                results=final_results,
                report_name="report.html",
                run_dir=current_run_dir,
            )
            logger.info(f"HTML report saved to: {html_report_path}")
        except Exception as e:
            logger.error(f"Failed to generate HTML report: {e}")
        
        # Generate Markdown report
        try:
            md_reporter = MarkdownReporter()
            md_report_path = await md_reporter.generate_report(
                results=final_results,
                report_name="report.md",
                run_dir=current_run_dir,
            )
            logger.info(f"Markdown report saved to: {md_report_path}")
        except Exception as e:
            logger.error(f"Failed to generate Markdown report: {e}")
        
        return final_results
