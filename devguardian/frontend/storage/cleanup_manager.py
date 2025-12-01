"""Cleanup manager for managing screenshot storage and retention."""
import asyncio
from pathlib import Path
from typing import Optional, List
from datetime import datetime, timedelta
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class CleanupManager:
    """Manages cleanup and retention of test artifacts."""
    
    def __init__(
        self,
        runs_dir: Path,
        keep_last_n_runs: int = 5,
        keep_days: Optional[int] = None,
        keep_failed_only: bool = False,
    ):
        """Initialize cleanup manager.
        
        Args:
            runs_dir: Directory containing test runs.
            keep_last_n_runs: Keep last N run directories (default: 5).
            keep_days: Keep runs for N days (None = no time-based cleanup).
            keep_failed_only: Only keep screenshots for failed tests (default: False).
        """
        self.runs_dir = Path(runs_dir)
        self.keep_last_n_runs = keep_last_n_runs
        self.keep_days = keep_days
        self.keep_failed_only = keep_failed_only
    
    async def cleanup_old_runs(self) -> int:
        """Clean up old test run directories.
        
        Returns:
            Number of directories cleaned up.
        """
        if not self.runs_dir.exists():
            return 0
        
        # Get all run directories (assuming timestamped naming)
        run_dirs = []
        for item in self.runs_dir.iterdir():
            if item.is_dir() and item.name.startswith("run-"):
                try:
                    # Parse timestamp from directory name
                    timestamp_str = item.name.replace("run-", "")
                    timestamp = datetime.fromisoformat(timestamp_str.replace("_", ":"))
                    run_dirs.append((item, timestamp))
                except (ValueError, AttributeError):
                    # Skip directories that don't match pattern
                    continue
        
        if not run_dirs:
            return 0
        
        # Sort by timestamp (newest first)
        run_dirs.sort(key=lambda x: x[1], reverse=True)
        
        # Determine which to keep
        to_keep = []
        cutoff_date = None
        
        if self.keep_days:
            cutoff_date = datetime.now() - timedelta(days=self.keep_days)
        
        for run_dir, timestamp in run_dirs:
            keep = False
            
            # Keep if within last N runs
            if len(to_keep) < self.keep_last_n_runs:
                keep = True
            
            # Keep if within time window
            if cutoff_date and timestamp > cutoff_date:
                keep = True
            
            if keep:
                to_keep.append(run_dir)
        
        # Delete old runs
        deleted_count = 0
        for run_dir, _ in run_dirs:
            if run_dir not in to_keep:
                try:
                    await asyncio.to_thread(self._delete_directory, run_dir)
                    deleted_count += 1
                    logger.info(f"Deleted old run directory: {run_dir}")
                except Exception as e:
                    logger.error(f"Failed to delete {run_dir}: {e}")
        
        return deleted_count
    
    async def cleanup_screenshots(
        self,
        screenshots_dir: Path,
        keep_failed_only: bool = False,
        failed_routes: Optional[List[str]] = None,
    ) -> int:
        """Clean up screenshots, optionally keeping only failed test screenshots.
        
        Args:
            screenshots_dir: Directory containing screenshots.
            keep_failed_only: If True, only keep screenshots for failed routes.
            failed_routes: List of routes that failed (for filtering).
            
        Returns:
            Number of screenshots deleted.
        """
        if not screenshots_dir.exists():
            return 0
        
        if keep_failed_only and not failed_routes:
            # If keeping failed only but no failed routes, delete all
            return await self._delete_all_screenshots(screenshots_dir)
        
        deleted_count = 0
        failed_routes_set = set(failed_routes or [])
        
        for screenshot_file in screenshots_dir.glob("*.png"):
            # Extract route from filename
            route = self._extract_route_from_filename(screenshot_file.name)
            
            # Delete if keeping failed only and this route didn't fail
            if keep_failed_only and route not in failed_routes_set:
                try:
                    await asyncio.to_thread(screenshot_file.unlink)
                    deleted_count += 1
                except Exception as e:
                    logger.error(f"Failed to delete {screenshot_file}: {e}")
        
        if deleted_count > 0:
            logger.info(f"Cleaned up {deleted_count} screenshots")
        
        return deleted_count
    
    def _extract_route_from_filename(self, filename: str) -> str:
        """Extract route from screenshot filename.
        
        Args:
            filename: Screenshot filename (e.g., "1920x1080__login.png").
            
        Returns:
            Route path (e.g., "/login").
        """
        # Format: {viewport}__{route}.png
        parts = filename.replace(".png", "").split("__", 1)
        if len(parts) == 2:
            route = parts[1].replace("_", "/")
            if not route.startswith("/"):
                route = "/" + route
            return route
        return "/"
    
    async def _delete_all_screenshots(self, screenshots_dir: Path) -> int:
        """Delete all screenshots in directory.
        
        Args:
            screenshots_dir: Directory containing screenshots.
            
        Returns:
            Number of screenshots deleted.
        """
        deleted_count = 0
        for screenshot_file in screenshots_dir.glob("*.png"):
            try:
                await asyncio.to_thread(screenshot_file.unlink)
                deleted_count += 1
            except Exception as e:
                logger.error(f"Failed to delete {screenshot_file}: {e}")
        
        return deleted_count
    
    @staticmethod
    def _delete_directory(directory: Path) -> None:
        """Delete directory and all contents (sync).
        
        Args:
            directory: Directory to delete.
        """
        import shutil
        shutil.rmtree(directory, ignore_errors=True)
    
    async def get_storage_stats(self) -> dict:
        """Get storage statistics.
        
        Returns:
            Dictionary with storage statistics.
        """
        stats = {
            "total_size_bytes": 0,
            "screenshot_count": 0,
            "dom_snapshot_count": 0,
            "run_directories": 0,
        }
        
        if not self.runs_dir.exists():
            return stats
        
        # Count screenshots and calculate size
        screenshots_dir = self.runs_dir / "screenshots"
        if screenshots_dir.exists():
            for screenshot_file in screenshots_dir.glob("*.png"):
                stats["screenshot_count"] += 1
                try:
                    stats["total_size_bytes"] += screenshot_file.stat().st_size
                except Exception:
                    pass
        
        # Count DOM snapshots
        dom_dir = self.runs_dir / "dom_snapshots"
        if dom_dir.exists():
            for dom_file in dom_dir.glob("*.html"):
                stats["dom_snapshot_count"] += 1
                try:
                    stats["total_size_bytes"] += dom_file.stat().st_size
                except Exception:
                    pass
        
        # Count run directories
        for item in self.runs_dir.iterdir():
            if item.is_dir() and item.name.startswith("run-"):
                stats["run_directories"] += 1
        
        stats["total_size_mb"] = stats["total_size_bytes"] / (1024 * 1024)
        
        return stats

