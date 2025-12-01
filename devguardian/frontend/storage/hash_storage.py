"""Hash-based storage for efficient image comparison."""
import asyncio
from pathlib import Path
from typing import Dict, Optional, Tuple
from devguardian.frontend.storage.image_optimizer import ImageOptimizer
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class HashStorage:
    """Stores image hashes instead of full images for space efficiency."""
    
    def __init__(self):
        """Initialize hash storage."""
        self.image_optimizer = ImageOptimizer()
    
    async def store_hash_only(
        self,
        image_path: Path,
        route: str,
        viewport: Dict[str, int],
    ) -> Dict[str, str]:
        """Store only hash of image, not the image itself.
        
        Args:
            image_path: Path to image.
            route: Route path.
            viewport: Viewport dimensions.
            
        Returns:
            Dictionary with hash information.
        """
        # Calculate perceptual hash (64 bytes vs 500KB image)
        perceptual_hash = await self.image_optimizer.calculate_hash(image_path)
        
        # Calculate file hash for integrity
        from devguardian.utils.hash_utils import calculate_file_hash
        file_hash = await asyncio.to_thread(calculate_file_hash, image_path)
        
        return {
            "perceptual_hash": perceptual_hash,
            "file_hash": file_hash,
            "route": route,
            "viewport": f"{viewport['width']}x{viewport['height']}",
        }
    
    async def compare_hashes(
        self,
        baseline_hash: str,
        current_hash: str,
    ) -> Tuple[int, bool]:
        """Compare two perceptual hashes.
        
        Args:
            baseline_hash: Baseline perceptual hash.
            current_hash: Current perceptual hash.
            
        Returns:
            Tuple of (difference, is_similar).
        """
        try:
            import imagehash
            baseline_phash = imagehash.hex_to_hash(baseline_hash)
            current_phash = imagehash.hex_to_hash(current_hash)
            difference = baseline_phash - current_phash
            return (int(difference), difference <= 10)  # Default threshold
        except Exception as e:
            logger.error(f"Hash comparison failed: {e}")
            return (999, False)

