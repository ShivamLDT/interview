"""Frontend Engine for visual regression testing."""
import asyncio
from pathlib import Path
from typing import Dict, Optional, List, Any
from datetime import datetime
from playwright.async_api import Page
from devguardian.core.project import ProjectManager
from devguardian.database.repositories import BaselineRepository, TestResultRepository
from devguardian.frontend.analysis.git_analyzer import GitAnalyzer
from devguardian.frontend.analysis.dependency_graph import DependencyGraph
from devguardian.frontend.testing.playwright_runner import PlaywrightRunner
from devguardian.frontend.testing.screenshot_capture import ScreenshotCapture
from devguardian.frontend.testing.dom_capture import DOMCapture
from devguardian.frontend.visual.baseline_manager import BaselineManager
from devguardian.frontend.visual.ssim_engine import SSIMEngine
from devguardian.frontend.visual.phash_engine import PHashEngine
from devguardian.frontend.visual.dom_differ import DOMDiffer
from devguardian.frontend.storage.cleanup_manager import CleanupManager
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class FrontendEngine:
    """Main frontend testing engine for visual regression testing."""
    
    def __init__(self, project_manager: ProjectManager):
        """Initialize frontend engine.
        
        Args:
            project_manager: Initialized project manager.
        """
        self.project_manager = project_manager
        self.config = project_manager.get_config()
        
        if not self.config.frontend:
            raise ValueError("Frontend configuration not found")
        
        # Initialize components
        self.git_analyzer = GitAnalyzer(repo_path=project_manager.project_root)
        self.dependency_graph = DependencyGraph()
        
        # Initialize Playwright runner
        self.playwright_runner = PlaywrightRunner(
            base_url=self.config.frontend.base_url,
            headless=self.config.frontend.headless,
            max_concurrent=self.config.frontend.max_concurrent or 3,
        )
        
        # Flow-based testing support
        self.use_flow_based = getattr(self.config.frontend, "use_flow_based", False)
        
        # Initialize visual diff engines
        self.ssim_engine = SSIMEngine(
            threshold=self.config.frontend.visual_testing.ssim_threshold if self.config.frontend.visual_testing else 0.85,
        )
        self.phash_engine = PHashEngine(
            threshold=self.config.frontend.visual_testing.phash_threshold if self.config.frontend.visual_testing else 10,
        )
        self.dom_differ = DOMDiffer(
            ignore_selectors=self.config.frontend.visual_testing.ignore_regions if self.config.frontend.visual_testing else [],
        )
        
        # Output directories
        self.project_root = project_manager.project_root
        self.baseline_dir = self.project_root / ".devguardian" / "baselines" / "frontend"
        self.runs_dir = self.project_root / ".devguardian" / "runs"
        
        # Create timestamped run directory for this test run
        run_timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self.current_run_dir = self.runs_dir / f"run-{run_timestamp}"
        self.screenshots_dir = self.current_run_dir / "screenshots"
        self.dom_dir = self.current_run_dir / "dom_snapshots"
        
        # Create directories
        self.baseline_dir.mkdir(parents=True, exist_ok=True)
        self.screenshots_dir.mkdir(parents=True, exist_ok=True)
        self.dom_dir.mkdir(parents=True, exist_ok=True)
    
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
    
    async def discover_routes(self) -> List[str]:
        """Discover routes to test.
        
        Returns:
            List of route paths.
        """
        # Use configured routes
        routes = self.config.frontend.routes or []
        
        if not routes:
            logger.warning("No routes configured for frontend testing")
            return []
        
        # Extract route paths
        route_paths = []
        for route in routes:
            if isinstance(route, dict):
                route_paths.append(route.get("path", ""))
            elif isinstance(route, str):
                route_paths.append(route)
        
        logger.info(f"Discovered {len(route_paths)} routes to test")
        return route_paths
    
    async def analyze_changes(self) -> Dict[str, Any]:
        """Analyze git changes to determine affected routes.
        
        Returns:
            Change analysis results.
        """
        if not self.config.frontend.git_analysis:
            logger.info("Git analysis disabled, testing all routes")
            return {
                "has_changes": True,
                "changed_files": [],
                "affected_routes": None,  # None means test all
            }
        
        # Get changed frontend files
        changed_files = await self.git_analyzer.get_frontend_changes()
        
        if not changed_files:
            logger.info("No frontend changes detected")
            return {
                "has_changes": False,
                "changed_files": [],
                "affected_routes": [],
            }
        
        # Build dependency graph if needed
        if self.config.frontend.use_dependency_graph:
            await self.dependency_graph.build_graph(changed_files)
            affected_components = self.dependency_graph.get_affected_components(changed_files)
            # Map components to routes (simplified - would need route mapping)
            affected_routes = None  # Test all for now
        else:
            affected_routes = None  # Test all routes when changes detected
        
        return {
            "has_changes": True,
            "changed_files": [str(f) for f in changed_files],
            "affected_routes": affected_routes,
        }
    
    async def run_tests(
        self,
        routes: Optional[List[str]] = None,
        viewports: Optional[List[Dict[str, int]]] = None,
    ) -> Dict[str, Any]:
        """Run visual regression tests.
        
        Args:
            routes: Optional list of routes to test. If None, uses configured routes.
            viewports: Optional list of viewports. If None, uses configured viewports.
            
        Returns:
            Test results.
        """
        logger.info("Starting frontend visual regression tests")
        
        # Get routes
        if routes is None:
            routes = await self.discover_routes()
        
        if not routes:
            return {
                "status": "skipped",
                "message": "No routes to test",
            }
        
        # Get viewports
        if viewports is None:
            viewports = self.config.frontend.viewports or [{"width": 1920, "height": 1080}]
        
        # Initialize Playwright
        await self.playwright_runner.initialize()
        
        try:
            # Run tests with timeout
            test_results = await asyncio.wait_for(
                self.playwright_runner.test_routes(
                    routes=routes,
                    viewports=viewports,
                ),
                timeout=300.0,  # 5 minute timeout for all tests
            )
            
            # Process test results and compare with baselines
            project_id = await self._get_project_id()
            
            async with self.project_manager.get_db_session() as session:
                baseline_repo = BaselineRepository(session)
                
                baseline_manager = BaselineManager(
                    baseline_repo=baseline_repo,
                    baseline_dir=self.baseline_dir,
                    project_id=project_id,
                )
                
                screenshot_capture = ScreenshotCapture(self.screenshots_dir)
                
                # Process each test result
                visual_results = []
                for result in test_results:
                    if result.get("success"):
                        route = result["route"]
                        viewport = result["viewport"]
                        
                        # Save DOM snapshot if available
                        dom_content = result.get("dom")
                        if dom_content:
                            dom_path = await self._save_dom_snapshot(route, viewport, dom_content)
                        else:
                            dom_path = None
                        
                        # Get screenshot from result (captured during test)
                        screenshot_bytes = result.get("screenshot")
                        if screenshot_bytes:
                            # Save screenshot
                            viewport_name = f"{viewport['width']}x{viewport['height']}"
                            route_safe = route.replace("/", "_").replace("\\", "_").strip("_") or "root"
                            screenshot_filename = f"{viewport_name}__{route_safe}.png"
                            screenshot_path = self.screenshots_dir / screenshot_filename
                            self.screenshots_dir.mkdir(parents=True, exist_ok=True)
                            screenshot_path.write_bytes(screenshot_bytes)
                        else:
                            screenshot_path = await self._get_current_screenshot(route, viewport)
                        
                        # Use detected viewport if available, otherwise use configured
                        detected_viewport = result.get("detected_viewport") or viewport
                        
                        # Get baseline (use detected viewport)
                        baseline = await baseline_manager.get_baseline(route, detected_viewport)
                        
                        # If no baseline found, use first page as baseline
                        if not baseline and screenshot_path and screenshot_path.exists():
                            logger.info(f"No baseline for {route} ({detected_viewport}) - using first page as baseline")
                            # Create baseline from current page
                            baseline_result = await baseline_manager.create_baseline(
                                route=route,
                                viewport=detected_viewport,
                                screenshot_path=screenshot_path,
                                dom_path=dom_path,
                            )
                            await session.commit()
                            baseline = await baseline_manager.get_baseline(route, detected_viewport)
                        
                        # Compare with baseline if exists
                        if baseline:
                            # Try hash-based comparison first (faster, no image needed)
                            comparison = await self._compare_with_baseline(
                                route=route,
                                viewport=detected_viewport,
                                baseline=baseline,
                                current_screenshot_path=screenshot_path,
                                current_dom_path=dom_path,
                            )
                            
                            # Only store image if there's a regression
                            if comparison.get("is_regression") and screenshot_path:
                                # Keep screenshot for failed test
                                pass  # Screenshot already saved
                            elif screenshot_path and self.config.frontend.storage_retention:
                                # Delete screenshot if test passed and hash-only mode
                                if self.config.frontend.storage_retention.keep_failed_only:
                                    await asyncio.to_thread(screenshot_path.unlink, missing_ok=True)
                            
                            visual_results.append(comparison)
                        else:
                            # No baseline - mark for baseline creation
                            logger.info(f"No baseline for {route} ({viewport}) - will create on baseline run")
                            visual_results.append({
                                "route": route,
                                "viewport": viewport,
                                "status": "no_baseline",
                                "screenshot_path": screenshot_path,
                                "dom_path": dom_path,
                            })
                
                # Cleanup old runs if configured
                if self.config.frontend.storage_retention and self.config.frontend.storage_retention.auto_cleanup:
                    await self._cleanup_old_runs(visual_results)
                
                return {
                    "status": "completed",
                    "total_tests": len(test_results),
                    "successful": len([r for r in test_results if r.get("success")]),
                    "failed": len([r for r in test_results if not r.get("success")]),
                    "visual_results": visual_results,
                }
        
        except asyncio.TimeoutError:
            logger.error("Frontend tests timed out after 5 minutes")
            return {
                "status": "error",
                "error": "Tests timed out",
                "test_results": {"total_tests": 0, "successful": 0, "failed": 0},
            }
        except Exception as e:
            logger.error(f"Frontend test execution error: {e}")
            return {
                "status": "error",
                "error": str(e),
                "test_results": {"total_tests": 0, "successful": 0, "failed": 0},
            }
        finally:
            # Always close Playwright browser with timeout
            try:
                await asyncio.wait_for(
                    self.playwright_runner.close(),
                    timeout=5.0,  # Max 5 seconds to close browser
                )
            except (asyncio.TimeoutError, Exception) as e:
                logger.warning(f"Error closing Playwright (non-critical): {e}")
    
    async def _cleanup_old_runs(self, visual_results: List[Dict[str, Any]]) -> None:
        """Clean up old test runs based on retention policy.
        
        Args:
            visual_results: Visual test results to determine failed routes.
        """
        if not self.config.frontend.storage_retention:
            return
        
        retention = self.config.frontend.storage_retention
        
        cleanup_manager = CleanupManager(
            runs_dir=self.runs_dir,
            keep_last_n_runs=retention.keep_last_n_runs,
            keep_days=retention.keep_days,
            keep_failed_only=retention.keep_failed_only,
        )
        
        # Get failed routes if keeping failed only
        failed_routes = None
        if retention.keep_failed_only:
            failed_routes = [
                result.get("route") for result in visual_results
                if result.get("status") in ["regression", "failed"]
            ]
        
        # Cleanup old run directories
        deleted_runs = await cleanup_manager.cleanup_old_runs()
        if deleted_runs > 0:
            logger.info(f"Cleaned up {deleted_runs} old test run directories")
        
        # Cleanup screenshots if keeping failed only
        if retention.keep_failed_only:
            deleted_screenshots = await cleanup_manager.cleanup_screenshots(
                screenshots_dir=self.screenshots_dir,
                keep_failed_only=True,
                failed_routes=failed_routes,
            )
            if deleted_screenshots > 0:
                logger.info(f"Cleaned up {deleted_screenshots} screenshots (kept failed only)")
    
    async def _compare_with_baseline(
        self,
        route: str,
        viewport: Dict[str, int],
        baseline: Dict[str, Any],
        current_screenshot_path: Optional[Path] = None,
        current_dom_path: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Compare current test with baseline.
        
        Args:
            route: Route path.
            viewport: Viewport dimensions.
            baseline: Baseline data.
            current_dom_path: Path to current DOM snapshot.
            
        Returns:
            Comparison results.
        """
        baseline_data = baseline.get("data", {})
        baseline_screenshot = baseline_data.get("screenshot_path")
        baseline_dom = baseline_data.get("dom_path")
        baseline_perceptual_hash = baseline_data.get("perceptual_hash")
        
        # Get current artifacts
        current_screenshot = current_screenshot_path or await self._get_current_screenshot(route, viewport)
        current_dom = current_dom_path or await self._get_current_dom(route, viewport)
        
        # Fast hash-based comparison first (no image loading needed)
        phash_diff = None
        phash_similar = True
        ssim_score = None
        ssim_similar = True
        
        if baseline_perceptual_hash and current_screenshot:
            # Calculate current hash
            from devguardian.frontend.storage.image_optimizer import ImageOptimizer
            optimizer = ImageOptimizer()
            current_hash = await optimizer.calculate_hash(current_screenshot)
            
            # Compare hashes (fast, no image loading)
            from devguardian.frontend.storage.hash_storage import HashStorage
            hash_storage = HashStorage()
            phash_diff, phash_similar = await hash_storage.compare_hashes(
                baseline_perceptual_hash,
                current_hash,
            )
            
            # If hash comparison shows difference, do full image comparison for accuracy
            if not phash_similar and baseline_screenshot:
                baseline_screenshot_path = Path(baseline_screenshot)
                if baseline_screenshot_path.exists():
                    ssim_score, ssim_similar = await self.ssim_engine.compare_images(
                        baseline_screenshot_path,
                        current_screenshot,
                    )
        
        # Fallback to full image comparison if no hash available
        elif current_screenshot and baseline_screenshot:
            baseline_screenshot_path = Path(baseline_screenshot)
            if baseline_screenshot_path.exists():
                ssim_score, ssim_similar = await self.ssim_engine.compare_images(
                    baseline_screenshot_path,
                    current_screenshot,
                )
                
                phash_diff, phash_similar = await self.phash_engine.compare_images(
                    baseline_screenshot_path,
                    current_screenshot,
                )
        
        # Compare DOM if available
        dom_diff = None
        if current_dom and baseline_dom:
            baseline_dom_path = Path(baseline_dom)
            if baseline_dom_path.exists():
                dom_diff = await self.dom_differ.compare_dom(
                    baseline_dom_path,
                    current_dom,
                )
        
        # Determine if regression
        is_regression = not (ssim_similar and phash_similar)
        if dom_diff and dom_diff.get("has_changes"):
            # DOM changes might be acceptable, but flag for review
            pass
        
        return {
            "route": route,
            "viewport": viewport,
            "status": "regression" if is_regression else "passed",
            "ssim_score": ssim_score,
            "phash_diff": phash_diff,
            "dom_diff": dom_diff,
            "is_regression": is_regression,
        }
    
    async def _save_dom_snapshot(
        self,
        route: str,
        viewport: Dict[str, int],
        dom_content: str,
    ) -> Path:
        """Save DOM snapshot to file.
        
        Args:
            route: Route path.
            viewport: Viewport dimensions.
            dom_content: DOM HTML content.
            
        Returns:
            Path to saved DOM snapshot.
        """
        viewport_name = f"{viewport['width']}x{viewport['height']}"
        route_safe = route.replace("/", "_").replace("\\", "_").strip("_") or "root"
        filename = f"{viewport_name}__{route_safe}.html"
        
        dom_path = self.dom_dir / filename
        await asyncio.to_thread(dom_path.write_text, dom_content, encoding="utf-8")
        
        return dom_path
    
    async def _get_current_screenshot(
        self,
        route: str,
        viewport: Dict[str, int],
    ) -> Optional[Path]:
        """Get current screenshot path.
        
        Args:
            route: Route path.
            viewport: Viewport dimensions.
            
        Returns:
            Path to screenshot if exists.
        """
        viewport_name = f"{viewport['width']}x{viewport['height']}"
        route_safe = route.replace("/", "_").replace("\\", "_").strip("_") or "root"
        filename = f"{viewport_name}__{route_safe}.png"
        
        screenshot_path = self.screenshots_dir / filename
        if screenshot_path.exists():
            return screenshot_path
        
        return None
    
    async def _get_current_dom(
        self,
        route: str,
        viewport: Dict[str, int],
    ) -> Optional[Path]:
        """Get current DOM snapshot path.
        
        Args:
            route: Route path.
            viewport: Viewport dimensions.
            
        Returns:
            Path to DOM snapshot if exists.
        """
        viewport_name = f"{viewport['width']}x{viewport['height']}"
        route_safe = route.replace("/", "_").replace("\\", "_").strip("_") or "root"
        filename = f"{viewport_name}__{route_safe}.html"
        
        dom_path = self.dom_dir / filename
        if dom_path.exists():
            return dom_path
        
        return None
    
    async def create_baselines(
        self,
        routes: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Create baselines for routes.
        
        Args:
            routes: Optional list of routes. If None, uses configured routes.
            
        Returns:
            Baseline creation results.
        """
        logger.info("Creating frontend baselines")
        
        if routes is None:
            routes = await self.discover_routes()
        
        if not routes:
            return {
                "status": "skipped",
                "message": "No routes to baseline",
            }
        
        viewports = self.config.frontend.viewports or [{"width": 1920, "height": 1080}]
        
        # Initialize Playwright
        await self.playwright_runner.initialize()
        
        try:
            project_id = await self._get_project_id()
            screenshot_capture = ScreenshotCapture(self.screenshots_dir)
            dom_capture = DOMCapture(self.dom_dir)
            
            async with self.project_manager.get_db_session() as session:
                baseline_repo = BaselineRepository(session)
                baseline_manager = BaselineManager(
                    baseline_repo=baseline_repo,
                    baseline_dir=self.baseline_dir,
                    project_id=project_id,
                )
                
                baselines_created = 0
                
                # Test each route and capture screenshots
                for route in routes:
                    for viewport in viewports:
                        try:
                            # Create context and page for this route
                            context = await self.playwright_runner.create_context(viewport)
                            page = await context.new_page()
                            
                            try:
                                # Navigate and wait
                                await self.playwright_runner.navigate_and_wait(page, route)
                                
                                # Capture screenshot directly from page
                                screenshot_path = await screenshot_capture.capture_baseline(
                                    page=page,
                                    route=route,
                                    viewport=viewport,
                                    baseline_dir=self.baseline_dir,
                                )
                                
                                # Capture DOM snapshot
                                dom_path = await dom_capture.capture_baseline_dom(
                                    page=page,
                                    route=route,
                                    viewport=viewport,
                                    baseline_dir=self.baseline_dir,
                                )
                                
                                # Create baseline in database
                                baseline_result = await baseline_manager.create_baseline(
                                    route=route,
                                    viewport=viewport,
                                    screenshot_path=screenshot_path,
                                    dom_path=dom_path,
                                )
                                
                                # Commit the session to ensure baseline is saved
                                await session.commit()
                                
                                baselines_created += 1
                                logger.info(f"Created baseline for {route} ({viewport}) - ID: {baseline_result.get('baseline_id')}")
                            
                            finally:
                                # Close page and context
                                try:
                                    await asyncio.wait_for(page.close(), timeout=2.0)
                                except Exception:
                                    pass
                                try:
                                    await asyncio.wait_for(context.close(), timeout=2.0)
                                except Exception:
                                    pass
                        except Exception as e:
                            logger.error(f"Failed to create baseline for {route}: {e}")
                
                return {
                    "status": "completed",
                    "baselines_created": baselines_created,
                    "total_routes": len(routes),
                }
        
        finally:
            await self.playwright_runner.close()
    
    async def import_baseline_from_file(
        self,
        screenshot_file: Path,
        route: str = "/",
        viewport: Optional[Dict[str, int]] = None,
        dom_file: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Import baseline from user-provided file.
        
        Args:
            screenshot_file: Path to screenshot file.
            route: Route path (default: /).
            viewport: Viewport dimensions (default: 1920x1080).
            dom_file: Optional DOM snapshot file.
            
        Returns:
            Imported baseline information.
        """
        if viewport is None:
            viewport = {"width": 1920, "height": 1080}
        
        project_id = await self._get_project_id()
        
        async with self.project_manager.get_db_session() as session:
            baseline_repo = BaselineRepository(session)
            baseline_manager = BaselineManager(
                baseline_repo=baseline_repo,
                baseline_dir=self.baseline_dir,
                project_id=project_id,
            )
            
            result = await baseline_manager.import_baseline_from_file(
                route=route,
                viewport=viewport,
                screenshot_file=screenshot_file,
                dom_file=dom_file,
            )
            
            return result
    
    async def _has_baselines(self, routes: List[str]) -> bool:
        """Check if baselines exist for any routes.
        
        Args:
            routes: List of routes to check.
            
        Returns:
            True if any baseline exists, False otherwise.
        """
        project_id = await self._get_project_id()
        async with self.project_manager.get_db_session() as session:
            baseline_repo = BaselineRepository(session)
            baseline_manager = BaselineManager(
                baseline_repo=baseline_repo,
                baseline_dir=self.baseline_dir,
                project_id=project_id,
            )
            
            viewports = self.config.frontend.viewports or [{"width": 1920, "height": 1080}]
            for route in routes:
                for viewport in viewports:
                    baseline = await baseline_manager.get_baseline(route, viewport)
                    if baseline:
                        return True
            return False
    
    async def _run_flow_based_tests(self, routes: List[str]) -> Dict[str, Any]:
        """Run flow-based tests starting from first route, continuing through app.
        
        Args:
            routes: List of routes (first one is starting point).
            
        Returns:
            Test results dictionary.
        """
        from playwright.async_api import async_playwright
        from devguardian.frontend.testing.flow_executor import FlowExecutor
        
        logger.info("Running flow-based frontend tests (browser stays open, continues through app)")
        
        playwright = await async_playwright().start()
        
        # Get backend framework for CSRF token handling
        backend_framework = None
        if self.config.backend and self.config.backend.framework:
            backend_framework = self.config.backend.framework.framework
        
        flow_executor = FlowExecutor(
            base_url=self.config.frontend.base_url,
            headless=self.config.frontend.headless,
            framework=backend_framework,
        )
        
        try:
            await flow_executor.initialize(playwright)
            
            # Start from first route (or root if no routes)
            start_url = routes[0] if routes else "/"
            page = await flow_executor.start_flow(start_url)
            
            # Detect viewport from actual page
            viewport = await flow_executor.detect_viewport(page)
            logger.info(f"Detected viewport from page: {viewport['width']}x{viewport['height']}")
            
            # Capture first page state (use as baseline)
            page_state = await flow_executor.capture_page_state(page)
            
            # Save screenshot and DOM
            viewport_name = f"{viewport['width']}x{viewport['height']}"
            route_safe = start_url.replace("/", "_").replace("\\", "_").strip("_") or "root"
            screenshot_filename = f"{viewport_name}__{route_safe}.png"
            screenshot_path = self.screenshots_dir / screenshot_filename
            self.screenshots_dir.mkdir(parents=True, exist_ok=True)
            screenshot_path.write_bytes(page_state["screenshot"])
            
            # Save DOM
            dom_filename = f"{viewport_name}__{route_safe}.html"
            dom_path = self.dom_dir / dom_filename
            self.dom_dir.mkdir(parents=True, exist_ok=True)
            dom_path.write_text(page_state["dom"], encoding="utf-8")
            
            # Create baseline from first page
            project_id = await self._get_project_id()
            async with self.project_manager.get_db_session() as session:
                baseline_repo = BaselineRepository(session)
                baseline_manager = BaselineManager(
                    baseline_repo=baseline_repo,
                    baseline_dir=self.baseline_dir,
                    project_id=project_id,
                )
                
                await baseline_manager.create_baseline(
                    route=start_url,
                    viewport=viewport,
                    screenshot_path=screenshot_path,
                    dom_path=dom_path,
                )
                await session.commit()
                logger.info(f"Created baseline from first page: {start_url}")
            
            # Check if this is a login page and continue flow
            is_login_page = await self._detect_login_page(page)
            
            results = [{
                "route": start_url,
                "viewport": viewport,
                "success": True,
                "dom": page_state["dom"],
                "screenshot_path": screenshot_path,
                "dom_path": dom_path,
                "consistency_checks": page_state["consistency_checks"],
                "api_checks": page_state["api_checks"],
                "is_login_page": is_login_page,
            }]
            
            # If login page detected, try to continue flow
            if is_login_page and len(routes) > 1:
                logger.info("Login page detected - attempting to continue flow after login")
                try:
                    # Look for login form fields
                    username_selector = await self._find_login_field(page, "username")
                    password_selector = await self._find_login_field(page, "password")
                    submit_selector = await self._find_submit_button(page)
                    
                    if username_selector and password_selector:
                        logger.info("Found login form - would fill and submit (test credentials needed)")
                        # For now, just continue to next route
                        # In future, can add config for test credentials
                except Exception as e:
                    logger.debug(f"Could not auto-fill login: {e}")
            
            # Continue to other routes if configured (browser stays open)
            for route in routes[1:]:
                try:
                    logger.info(f"Continuing flow to {route}")
                    page = await flow_executor.continue_flow("navigate", url=route)
                    page_state = await flow_executor.capture_page_state(page)
                    
                    # Save artifacts
                    route_safe = route.replace("/", "_").replace("\\", "_").strip("_") or "root"
                    screenshot_filename = f"{viewport_name}__{route_safe}.png"
                    screenshot_path = self.screenshots_dir / screenshot_filename
                    screenshot_path.write_bytes(page_state["screenshot"])
                    
                    dom_filename = f"{viewport_name}__{route_safe}.html"
                    dom_path = self.dom_dir / dom_filename
                    dom_path.write_text(page_state["dom"], encoding="utf-8")
                    
                    # Compare with baseline if exists
                    async with self.project_manager.get_db_session() as session:
                        baseline_repo = BaselineRepository(session)
                        baseline_manager = BaselineManager(
                            baseline_repo=baseline_repo,
                            baseline_dir=self.baseline_dir,
                            project_id=project_id,
                        )
                        
                        baseline = await baseline_manager.get_baseline(route, viewport)
                        if baseline:
                            comparison = await self._compare_with_baseline(
                                route=route,
                                viewport=viewport,
                                baseline=baseline,
                                current_screenshot_path=screenshot_path,
                                current_dom_path=dom_path,
                            )
                            results.append(comparison)
                        else:
                            # No baseline for this route - create one
                            await baseline_manager.create_baseline(
                                route=route,
                                viewport=viewport,
                                screenshot_path=screenshot_path,
                                dom_path=dom_path,
                            )
                            await session.commit()
                            results.append({
                                "route": route,
                                "viewport": viewport,
                                "status": "baseline_created",
                                "screenshot_path": screenshot_path,
                                "dom_path": dom_path,
                                "consistency_checks": page_state["consistency_checks"],
                                "api_checks": page_state["api_checks"],
                            })
                except Exception as e:
                    logger.error(f"Failed to test route {route} in flow: {e}")
                    results.append({
                        "route": route,
                        "viewport": viewport,
                        "success": False,
                        "error": str(e),
                    })
            
            return {
                "status": "completed",
                "total_tests": len(results),
                "successful": len([r for r in results if r.get("success") or r.get("status") == "baseline_created"]),
                "failed": len([r for r in results if not r.get("success") and r.get("status") != "baseline_created"]),
                "visual_results": results,
            }
        
        finally:
            await flow_executor.close()
            await playwright.stop()
    
    async def _detect_login_page(self, page: Page) -> bool:
        """Detect if current page is a login page.
        
        Args:
            page: Playwright page.
            
        Returns:
            True if login page detected, False otherwise.
        """
        is_login = await page.evaluate("""() => {
            const hasUsernameField = document.querySelector('input[type="text"][name*="user"], input[type="email"], input[name*="username"], input[id*="username"]');
            const hasPasswordField = document.querySelector('input[type="password"]');
            
            // Check for login button using standard CSS (no :has-text() pseudo-class)
            const buttons = document.querySelectorAll('button, input[type="submit"]');
            let hasLoginButton = false;
            for (let btn of buttons) {
                const text = (btn.textContent || btn.value || '').toLowerCase();
                if (text.includes('login') || text.includes('sign in')) {
                    hasLoginButton = true;
                    break;
                }
            }
            
            const urlHasLogin = window.location.pathname.toLowerCase().includes('login') || window.location.pathname.toLowerCase().includes('signin');
            const titleHasLogin = document.title.toLowerCase().includes('login') || document.title.toLowerCase().includes('sign in');
            
            return !!(hasUsernameField && hasPasswordField) || !!(hasLoginButton && hasPasswordField) || urlHasLogin || titleHasLogin;
        }""")
        return is_login
    
    async def _find_login_field(self, page: Page, field_type: str) -> Optional[str]:
        """Find login form field selector.
        
        Args:
            page: Playwright page.
            field_type: 'username' or 'password'.
            
        Returns:
            CSS selector if found, None otherwise.
        """
        if field_type == "username":
            selectors = [
                'input[type="text"][name*="user"]',
                'input[type="email"]',
                'input[name*="username"]',
                'input[id*="username"]',
            ]
        else:
            selectors = [
                'input[type="password"]',
            ]
        
        for selector in selectors:
            try:
                element = await page.query_selector(selector)
                if element:
                    return selector
            except Exception:
                continue
        return None
    
    async def _find_submit_button(self, page: Page) -> Optional[str]:
        """Find submit button selector.
        
        Args:
            page: Playwright page.
            
        Returns:
            CSS selector if found, None otherwise.
        """
        selectors = [
            'button[type="submit"]',
            'input[type="submit"]',
        ]
        
        # Try standard CSS selectors first
        for selector in selectors:
            try:
                element = await page.query_selector(selector)
                if element:
                    # Check text content
                    text = await element.text_content() or await element.get_attribute("value") or ""
                    if "login" in text.lower() or "sign in" in text.lower():
                        return selector
            except Exception:
                continue
        
        # Fallback: find any button and check text
        try:
            all_buttons = await page.query_selector_all('button, input[type="submit"]')
            for btn in all_buttons:
                text = await btn.text_content() or await btn.get_attribute("value") or ""
                if "login" in text.lower() or "sign in" in text.lower():
                    # Return a selector that matches this button
                    btn_id = await btn.get_attribute("id")
                    if btn_id:
                        return f'#{btn_id}'
                    btn_class = await btn.get_attribute("class")
                    if btn_class:
                        first_class = btn_class.split()[0] if btn_class.split() else None
                        if first_class:
                            return f'.{first_class}'
                    return 'button[type="submit"]'  # Generic fallback
        except Exception:
            pass
        
        for selector in selectors:
            try:
                element = await page.query_selector(selector)
                if element:
                    return selector
            except Exception:
                continue
        return None
    
    async def run(self) -> Dict[str, Any]:
        """Run full frontend engine workflow.
        
        Returns:
            Engine execution results.
        """
        logger.info("Running Frontend Engine")
        
        # Analyze changes
        change_analysis = await self.analyze_changes()
        
        # Get routes to test
        routes = await self.discover_routes()
        if not routes:
            return {
                "status": "skipped",
                "message": "No routes configured for testing",
            }
        
        # Check if baselines exist (first run detection)
        has_baselines = await self._has_baselines(routes)
        
        # Determine routes to test
        if change_analysis.get("has_changes"):
            # Changes detected - test affected routes or all if None
            affected_routes = change_analysis.get("affected_routes")
            routes_to_test = affected_routes if affected_routes is not None else routes
        elif not has_baselines:
            # No changes but no baselines - first run, test all routes to create baselines
            logger.info("No baselines found - running initial tests to create baselines")
            routes_to_test = routes
        else:
            # No changes and baselines exist - skip tests
            logger.info("No changes detected and baselines exist, skipping tests")
            return {
                "status": "skipped",
                "message": "No frontend changes detected",
            }
        
        # Run tests (flow-based if no baselines, traditional if baselines exist)
        if not has_baselines:
            # Use flow-based testing - start from first route, continue through app
            logger.info("Using flow-based testing (no baselines found - first page will be baseline)")
            test_results = await self._run_flow_based_tests(routes_to_test)
        else:
            # Traditional route-based testing
            test_results = await self.run_tests(routes=routes_to_test)
        
        return {
            "status": "completed",
            "change_analysis": change_analysis,
            "test_results": test_results,
        }

