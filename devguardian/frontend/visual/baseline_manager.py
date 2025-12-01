"""Baseline manager for frontend visual regression testing."""
import asyncio
from pathlib import Path
from typing import Dict, List, Optional, Any
from devguardian.database.repositories import BaselineRepository
from devguardian.utils.hash_utils import calculate_file_hash
from devguardian.frontend.storage.image_optimizer import ImageOptimizer
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class BaselineManager:
    """Manages baseline snapshots for visual regression testing."""
    
    def __init__(
        self,
        baseline_repo: BaselineRepository,
        baseline_dir: Path,
        project_id: int,
        use_webp: bool = True,
        store_hash_only: bool = False,
    ):
        """Initialize baseline manager.
        
        Args:
            baseline_repo: Baseline repository.
            baseline_dir: Directory for baseline files.
            project_id: Project ID.
            use_webp: Use WebP format for better compression.
            store_hash_only: Only store hash, not image file (for passed tests).
        """
        self.baseline_repo = baseline_repo
        self.baseline_dir = Path(baseline_dir)
        self.baseline_dir.mkdir(parents=True, exist_ok=True)
        self.project_id = project_id
        self.image_optimizer = ImageOptimizer(use_webp=use_webp)
        self.store_hash_only = store_hash_only
    
    async def get_baseline_path(
        self,
        route: str,
        viewport: Dict[str, int],
        artifact_type: str = "screenshot",
    ) -> Optional[Path]:
        """Get path to baseline artifact.
        
        Args:
            route: Route path.
            viewport: Viewport dimensions.
            artifact_type: Type of artifact (screenshot, dom_snapshot).
            
        Returns:
            Path to baseline if exists, None otherwise.
        """
        viewport_name = f"{viewport['width']}x{viewport['height']}"
        route_safe = route.replace("/", "_").replace("\\", "_").strip("_") or "root"
        
        if artifact_type == "screenshot":
            filename = f"{viewport_name}__{route_safe}.png"
        elif artifact_type == "dom_snapshot":
            filename = f"{viewport_name}__{route_safe}.html"
        else:
            filename = f"{viewport_name}__{route_safe}"
        
        baseline_path = self.baseline_dir / filename
        
        if baseline_path.exists():
            return baseline_path
        
        return None
    
    async def create_baseline(
        self,
        route: str,
        viewport: Dict[str, int],
        screenshot_path: Path,
        dom_path: Optional[Path] = None,
        store_image: bool = True,
    ) -> Dict[str, Any]:
        """Create baseline from current artifacts.
        
        Args:
            route: Route path.
            viewport: Viewport dimensions.
            screenshot_path: Path to screenshot.
            dom_path: Optional path to DOM snapshot.
            store_image: Whether to store image file or just hash.
            
        Returns:
            Created baseline information.
        """
        # Calculate hashes
        screenshot_hash = await asyncio.to_thread(calculate_file_hash, screenshot_path)
        perceptual_hash = await self.image_optimizer.calculate_hash(screenshot_path)
        
        # Get baseline identifier
        viewport_name = f"{viewport['width']}x{viewport['height']}"
        identifier = f"{route}__{viewport_name}"
        
        baseline_screenshot = None
        
        # Store image only if requested (or if it's a baseline, always store)
        if store_image and not self.store_hash_only:
            # Construct baseline path (don't check if exists - we're creating it)
            viewport_name = f"{viewport['width']}x{viewport['height']}"
            route_safe = route.replace("/", "_").replace("\\", "_").strip("_") or "root"
            filename = f"{viewport_name}__{route_safe}.png"
            baseline_screenshot = self.baseline_dir / filename
            
            baseline_screenshot.parent.mkdir(parents=True, exist_ok=True)
            
            # Optimize image (convert to WebP if enabled)
            if self.image_optimizer.use_webp:
                baseline_screenshot_webp = baseline_screenshot.with_suffix(".webp")
                baseline_screenshot = await self.image_optimizer.convert_to_webp(
                    screenshot_path,
                    baseline_screenshot_webp,
                )
                baseline_screenshot = baseline_screenshot_webp  # Use WebP path
            else:
                # Copy screenshot to baseline directory
                await asyncio.to_thread(
                    lambda: baseline_screenshot.write_bytes(screenshot_path.read_bytes()),
                )
        
        # Copy DOM if provided
        baseline_dom = None
        if dom_path and dom_path.exists():
            # Construct baseline DOM path
            viewport_name = f"{viewport['width']}x{viewport['height']}"
            route_safe = route.replace("/", "_").replace("\\", "_").strip("_") or "root"
            dom_filename = f"{viewport_name}__{route_safe}.html"
            baseline_dom = self.baseline_dir / dom_filename
            
            baseline_dom.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(
                lambda: baseline_dom.write_bytes(dom_path.read_bytes()),
            )
        
        # Store in database with hashes
        baseline_data = {
            "screenshot_path": str(baseline_screenshot) if baseline_screenshot else None,
            "dom_path": str(baseline_dom) if baseline_dom else None,
            "screenshot_hash": screenshot_hash,
            "perceptual_hash": perceptual_hash,  # Store pHash for quick comparison
        }
        
        baseline = await self.baseline_repo.create(
            project_id=self.project_id,
            baseline_type="screenshot",
            identifier=identifier,
            data=baseline_data,
            hash=screenshot_hash,
        )
        
        logger.info(f"Created baseline for {route} ({viewport_name})")
        
        return {
            "baseline_id": baseline.id,
            "screenshot_path": baseline_screenshot,
            "dom_path": baseline_dom,
            "hash": screenshot_hash,
            "perceptual_hash": perceptual_hash,
        }
    
    async def get_baseline(
        self,
        route: str,
        viewport: Dict[str, int],
    ) -> Optional[Dict[str, Any]]:
        """Get baseline for route and viewport.
        
        Args:
            route: Route path.
            viewport: Viewport dimensions.
            
        Returns:
            Baseline data if exists, None otherwise.
        """
        viewport_name = f"{viewport['width']}x{viewport['height']}"
        identifier = f"{route}__{viewport_name}"
        
        baseline = await self.baseline_repo.get_active(
            project_id=self.project_id,
            baseline_type="screenshot",
            identifier=identifier,
        )
        
        if baseline:
            return {
                "baseline_id": baseline.id,
                "data": baseline.data,
                "hash": baseline.hash,
            }
        
        return None
    
    async def import_baseline_from_file(
        self,
        route: str,
        viewport: Dict[str, int],
        screenshot_file: Path,
        dom_file: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Import baseline from user-provided files.
        
        Args:
            route: Route path.
            viewport: Viewport dimensions.
            screenshot_file: Path to user-provided screenshot file.
            dom_file: Optional path to user-provided DOM snapshot.
            
        Returns:
            Created baseline information.
        """
        if not screenshot_file.exists():
            raise FileNotFoundError(f"Screenshot file not found: {screenshot_file}")
        
        # Get baseline path
        baseline_screenshot = await self.get_baseline_path(route, viewport, "screenshot")
        if not baseline_screenshot:
            viewport_name = f"{viewport['width']}x{viewport['height']}"
            route_safe = route.replace("/", "_").replace("\\", "_").strip("_") or "root"
            filename = f"{viewport_name}__{route_safe}.png"
            baseline_screenshot = self.baseline_dir / filename
        
        # Copy screenshot to baseline directory
        baseline_screenshot.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(
            lambda: baseline_screenshot.write_bytes(screenshot_file.read_bytes()),
        )
        
        # Copy DOM if provided
        baseline_dom = None
        if dom_file and dom_file.exists():
            baseline_dom = await self.get_baseline_path(route, viewport, "dom_snapshot")
            if not baseline_dom:
                viewport_name = f"{viewport['width']}x{viewport['height']}"
                route_safe = route.replace("/", "_").replace("\\", "_").strip("_") or "root"
                filename = f"{viewport_name}__{route_safe}.html"
                baseline_dom = self.baseline_dir / filename
            
            baseline_dom.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(
                lambda: baseline_dom.write_bytes(dom_file.read_bytes()),
            )
        
        # Calculate hash
        screenshot_hash = await asyncio.to_thread(calculate_file_hash, baseline_screenshot)
        
        # Get baseline identifier
        viewport_name = f"{viewport['width']}x{viewport['height']}"
        identifier = f"{route}__{viewport_name}"
        
        # Store in database
        baseline_data = {
            "screenshot_path": str(baseline_screenshot),
            "dom_path": str(baseline_dom) if baseline_dom else None,
            "screenshot_hash": screenshot_hash,
            "source": "user_imported",  # Mark as user-imported
        }
        
        baseline = await self.baseline_repo.create(
            project_id=self.project_id,
            baseline_type="screenshot",
            identifier=identifier,
            data=baseline_data,
            hash=screenshot_hash,
        )
        
        logger.info(f"Imported baseline from file for {route} ({viewport_name})")
        
        return {
            "baseline_id": baseline.id,
            "screenshot_path": baseline_screenshot,
            "dom_path": baseline_dom,
            "hash": screenshot_hash,
        }

