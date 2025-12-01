import asyncio
from pathlib import Path
from typing import Optional, Tuple, List
from concurrent.futures import ProcessPoolExecutor
from PIL import Image
import imagehash
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class PHashEngine:
    """Calculates perceptual hashes for image comparison."""
    
    def __init__(self, threshold: int = 10):
        """Initialize pHash engine.
        
        Args:
            threshold: Maximum hash difference to consider similar.
        """
        self.threshold = threshold
    
    async def compare_images(
        self,
        baseline_path: Path,
        current_path: Path,
    ) -> Tuple[int, bool]:
        """Compare two images using perceptual hash.
        
        Args:
            baseline_path: Path to baseline image.
            current_path: Path to current image.
            
        Returns:
            Tuple of (hash_difference, is_similar).
        """
        try:
            # Use process pool for CPU-bound image processing
            loop = asyncio.get_event_loop()
            with ProcessPoolExecutor() as executor:
                difference = await loop.run_in_executor(
                    executor,
                    self._calculate_hash_difference,
                    str(baseline_path),
                    str(current_path),
                )
            
            is_similar = difference <= self.threshold
            logger.debug(f"pHash difference: {difference} (threshold: {self.threshold})")
            
            return (difference, is_similar)
        
        except Exception as e:
            logger.error(f"pHash comparison failed: {e}")
            return (999, False)
    
    @staticmethod
    def _calculate_hash_difference(baseline_path: str, current_path: str) -> int:
        """Calculate hash difference (runs in separate process).
        
        Args:
            baseline_path: Path to baseline image.
            current_path: Path to current image.
            
        Returns:
            Hash difference (0 = identical, higher = more different).
        """
        try:
            # Load images
            baseline_img = Image.open(baseline_path)
            current_img = Image.open(current_path)
            
            # Calculate perceptual hashes
            baseline_hash = imagehash.phash(baseline_img)
            current_hash = imagehash.phash(current_img)
            
            # Calculate difference
            difference = baseline_hash - current_hash
            
            return int(difference)
        
        except Exception as e:
            logger.error(f"pHash calculation error: {e}")
            return 999
    
    async def compare_batch(
        self,
        comparisons: List[Tuple[Path, Path]],
    ) -> List[Tuple[int, bool]]:
        """Compare multiple image pairs concurrently.
        
        Args:
            comparisons: List of (baseline_path, current_path) tuples.
            
        Returns:
            List of (hash_difference, is_similar) tuples.
        """
        tasks = [self.compare_images(baseline, current) for baseline, current in comparisons]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        processed_results = []
        for result in results:
            if isinstance(result, Exception):
                logger.error(f"pHash comparison error: {result}")
                processed_results.append((999, False))
            elif isinstance(result, tuple):
                processed_results.append(result)
            else:
                processed_results.append((999, False))
        
        return processed_results

