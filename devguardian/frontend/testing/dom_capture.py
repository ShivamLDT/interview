"""Async DOM snapshot capture for structural analysis."""
import asyncio
from pathlib import Path
from typing import Dict, Optional, List, Any
from playwright.async_api import Page
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class DOMCapture:
    """Captures DOM snapshots for structural analysis."""
    
    def __init__(self, output_dir: Path):
        """Initialize DOM capture.
        
        Args:
            output_dir: Directory to save DOM snapshots.
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    async def capture_dom_snapshot(
        self,
        page: Page,
        route: str,
        viewport: Dict[str, int],
        strip_dynamic: bool = True,
    ) -> Dict[str, Any]:
        """Capture DOM snapshot of page.
        
        Args:
            page: Playwright page.
            route: Route path.
            viewport: Viewport dimensions.
            strip_dynamic: Whether to strip dynamic attributes.
            
        Returns:
            Dictionary with DOM snapshot data.
        """
        # Get full HTML
        html_content = await page.content()
        
        # Optionally strip dynamic attributes
        if strip_dynamic:
            html_content = self._strip_dynamic_attributes(html_content)
        
        # Generate filename
        viewport_name = f"{viewport['width']}x{viewport['height']}"
        route_safe = route.replace("/", "_").replace("\\", "_").strip("_") or "root"
        filename = f"{viewport_name}__{route_safe}.html"
        
        dom_path = self.output_dir / filename
        
        # Save DOM snapshot
        dom_path.write_text(html_content, encoding="utf-8")
        
        logger.debug(f"Captured DOM snapshot: {dom_path}")
        
        return {
            "dom_path": dom_path,
            "html_content": html_content,
            "route": route,
            "viewport": viewport,
        }
    
    def _strip_dynamic_attributes(self, html: str) -> str:
        """Strip dynamic attributes from HTML.
        
        Args:
            html: HTML content.
            
        Returns:
            HTML with dynamic attributes removed.
        """
        import re
        
        # Remove data-testid, data-id, and similar dynamic attributes
        html = re.sub(r'\s+data-[^=]*="[^"]*"', '', html)
        
        # Remove IDs that look dynamic (UUIDs, timestamps, etc.)
        html = re.sub(r'\s+id="[a-f0-9-]{20,}"', '', html)  # UUIDs
        html = re.sub(r'\s+id="[0-9]+"', '', html)  # Numeric IDs
        
        # Remove inline styles with dynamic values (timestamps, etc.)
        # Keep this simple for now - can be enhanced
        
        return html
    
    async def capture_baseline_dom(
        self,
        page: Page,
        route: str,
        viewport: Dict[str, int],
        baseline_dir: Path,
    ) -> Path:
        """Capture baseline DOM snapshot.
        
        Args:
            page: Playwright page.
            route: Route path.
            viewport: Viewport dimensions.
            baseline_dir: Baseline directory.
            
        Returns:
            Path to saved DOM snapshot.
        """
        baseline_dir = Path(baseline_dir)
        baseline_dir.mkdir(parents=True, exist_ok=True)
        
        viewport_name = f"{viewport['width']}x{viewport['height']}"
        route_safe = route.replace("/", "_").replace("\\", "_").strip("_") or "root"
        filename = f"{viewport_name}__{route_safe}.html"
        
        dom_path = baseline_dir / filename
        
        html_content = await page.content()
        html_content = self._strip_dynamic_attributes(html_content)
        
        dom_path.write_text(html_content, encoding="utf-8")
        
        logger.info(f"Captured baseline DOM: {dom_path}")
        return dom_path

