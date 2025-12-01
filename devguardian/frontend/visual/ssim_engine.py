import asyncio
from pathlib import Path
from typing import Optional, Tuple, List
from concurrent.futures import ProcessPoolExecutor
from PIL import Image
import numpy as np

try:
    from skimage.metrics import structural_similarity as ssim
    SKIMAGE_AVAILABLE = True
except ImportError:
    SKIMAGE_AVAILABLE = False
    ssim = None

from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class SSIMEngine:
    """Calculates SSIM scores for image comparison."""
    
    def __init__(self, threshold: float = 0.85):
        """Initialize SSIM engine.
        
        Args:
            threshold: SSIM threshold (0-1). Scores below this indicate regression.
        """
        self.threshold = threshold
        if not SKIMAGE_AVAILABLE:
            logger.warning(
                "scikit-image is not available. SSIM comparison will be disabled. "
                "Install scikit-image for SSIM-based image comparison: pip install scikit-image"
            )
    
    async def compare_images(
        self,
        baseline_path: Path,
        current_path: Path,
    ) -> Tuple[float, bool]:
        """Compare two images using SSIM.
        
        Args:
            baseline_path: Path to baseline image.
            current_path: Path to current image.
            
        Returns:
            Tuple of (ssim_score, is_similar).
        """
        if not SKIMAGE_AVAILABLE:
            logger.warning("SSIM comparison unavailable: scikit-image not installed")
            return (0.0, False)
        
        try:
            # Use process pool for CPU-bound image processing
            loop = asyncio.get_event_loop()
            with ProcessPoolExecutor() as executor:
                score = await loop.run_in_executor(
                    executor,
                    self._calculate_ssim,
                    str(baseline_path),
                    str(current_path),
                )
            
            is_similar = score >= self.threshold
            logger.debug(f"SSIM score: {score:.4f} (threshold: {self.threshold})")
            
            return (score, is_similar)
        
        except Exception as e:
            logger.error(f"SSIM comparison failed: {e}")
            return (0.0, False)
    
    @staticmethod
    def _calculate_ssim(baseline_path: str, current_path: str) -> float:
        """Calculate SSIM score (runs in separate process).
        
        Args:
            baseline_path: Path to baseline image.
            current_path: Path to current image.
            
        Returns:
            SSIM score (0-1).
        """
        if not SKIMAGE_AVAILABLE or ssim is None:
            logger.warning("SSIM calculation unavailable: scikit-image not installed")
            return 0.0
        
        try:
            # Load images
            baseline_img = Image.open(baseline_path).convert("RGB")
            current_img = Image.open(current_path).convert("RGB")
            
            # Resize to same dimensions if needed
            if baseline_img.size != current_img.size:
                current_img = current_img.resize(baseline_img.size, Image.Resampling.LANCZOS)
            
            # Convert to numpy arrays
            baseline_arr = np.array(baseline_img)
            current_arr = np.array(current_img)
            
            # Convert to grayscale for SSIM
            if len(baseline_arr.shape) == 3:
                baseline_gray = np.dot(baseline_arr[..., :3], [0.2989, 0.5870, 0.1140])
            else:
                baseline_gray = baseline_arr
            
            if len(current_arr.shape) == 3:
                current_gray = np.dot(current_arr[..., :3], [0.2989, 0.5870, 0.1140])
            else:
                current_gray = current_arr
            
            # Calculate SSIM
            score = ssim(
                baseline_gray,
                current_gray,
                data_range=255,
            )
            
            return float(score)
        
        except Exception as e:
            logger.error(f"SSIM calculation error: {e}")
            return 0.0
    
    async def compare_batch(
        self,
        comparisons: List[Tuple[Path, Path]],
    ) -> List[Tuple[float, bool]]:
        """Compare multiple image pairs concurrently.
        
        Args:
            comparisons: List of (baseline_path, current_path) tuples.
            
        Returns:
            List of (ssim_score, is_similar) tuples.
        """
        tasks = [self.compare_images(baseline, current) for baseline, current in comparisons]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        processed_results = []
        for result in results:
            if isinstance(result, Exception):
                logger.error(f"SSIM comparison error: {result}")
                processed_results.append((0.0, False))
            elif isinstance(result, tuple):
                processed_results.append(result)
            else:
                processed_results.append((0.0, False))
        
        return processed_results

