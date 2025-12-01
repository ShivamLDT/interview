import asyncio
from pathlib import Path
from typing import Dict, Optional, List, Any
from datetime import datetime
from playwright.async_api import Page
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class ScreenshotCapture:
    """Captures screenshots for visual regression testing."""
    
    def __init__(self, output_dir: Path):
        """Initialize screenshot capture.
        
        Args:
            output_dir: Directory to save screenshots.
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    async def capture_screenshot(
        self,
        page: Page,
        route: str,
        viewport: Dict[str, int],
        full_page: bool = True,
    ) -> Path:
        """Capture screenshot of page.
        
        Args:
            page: Playwright page.
            route: Route path.
            viewport: Viewport dimensions.
            full_page: Whether to capture full page or viewport only.
            
        Returns:
            Path to saved screenshot.
        """
        viewport_name = f"{viewport['width']}x{viewport['height']}"
        route_safe = route.replace("/", "_").replace("\\", "_").strip("_") or "root"
        filename = f"{viewport_name}__{route_safe}.png"
        
        screenshot_path = self.output_dir / filename
        
        # Capture screenshot
        await page.screenshot(
            path=str(screenshot_path),
            full_page=full_page,
            timeout=30000,
        )
        
        logger.debug(f"Captured screenshot: {screenshot_path}")
        return screenshot_path
    
    async def capture_baseline(
        self,
        page: Page,
        route: str,
        viewport: Dict[str, int],
        baseline_dir: Path,
    ) -> Path:
        """Capture baseline screenshot.
        
        Args:
            page: Playwright page.
            route: Route path.
            viewport: Viewport dimensions.
            baseline_dir: Baseline directory.
            
        Returns:
            Path to saved baseline screenshot.
        """
        baseline_dir = Path(baseline_dir)
        baseline_dir.mkdir(parents=True, exist_ok=True)
        
        viewport_name = f"{viewport['width']}x{viewport['height']}"
        route_safe = route.replace("/", "_").replace("\\", "_").strip("_") or "root"
        filename = f"{viewport_name}__{route_safe}.png"
        
        baseline_path = baseline_dir / filename
        
        await page.screenshot(
            path=str(baseline_path),
            full_page=True,
            timeout=30000,
        )
        
        logger.info(f"Captured baseline: {baseline_path}")
        return baseline_path
    
    async def capture_multiple(
        self,
        pages_data: List[Dict[str, Any]],
        output_dir: Path,
        full_page: bool = True,
    ) -> List[Dict[str, Any]]:
        """Capture screenshots for multiple pages.
        
        Args:
            pages_data: List of page data dictionaries with 'page' and route/viewport info.
            output_dir: Output directory.
            full_page: Whether to capture full page.
            
        Returns:
            List of results with screenshot paths.
        """
        tasks = []
        for page_data in pages_data:
            page = page_data.get("page")
            route = page_data.get("route", "")
            viewport = page_data.get("viewport", {})
            
            if page:
                tasks.append(
                    self.capture_screenshot(page, route, viewport, full_page)
                )
        
        screenshot_paths = await asyncio.gather(*tasks, return_exceptions=True)
        
        results = []
        for i, path in enumerate(screenshot_paths):
            if isinstance(path, Exception):
                logger.error(f"Screenshot capture error: {path}")
                results.append({
                    "success": False,
                    "error": str(path),
                })
            else:
                results.append({
                    "success": True,
                    "screenshot_path": path,
                    "route": pages_data[i].get("route"),
                    "viewport": pages_data[i].get("viewport"),
                })
        
        return results

