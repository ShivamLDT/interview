import asyncio
from pathlib import Path
from typing import Optional, Dict, Any
from PIL import Image
import imagehash
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class ImageOptimizer:
    """Optimizes image storage using various strategies."""
    
    def __init__(
        self,
        use_webp: bool = True,
        webp_quality: int = 85,
        store_hash_only_for_passed: bool = True,
    ):
        """Initialize image optimizer.
        
        Args:
            use_webp: Use WebP format instead of PNG (better compression).
            webp_quality: WebP quality (1-100, default: 85).
            store_hash_only_for_passed: Only store hashes for passed tests, not images.
        """
        self.use_webp = use_webp
        self.webp_quality = webp_quality
        self.store_hash_only_for_passed = store_hash_only_for_passed
    
    async def calculate_hash(self, image_path: Path) -> str:
        """Calculate perceptual hash for an image.
        
        Args:
            image_path: Path to image file.
            
        Returns:
            Hexadecimal hash string.
        """
        try:
            loop = asyncio.get_event_loop()
            with Image.open(image_path) as img:
                phash = await loop.run_in_executor(
                    None,
                    imagehash.phash,
                    img,
                )
                return str(phash)
        except Exception as e:
            logger.error(f"Failed to calculate hash for {image_path}: {e}")
            return ""
    
    async def convert_to_webp(
        self,
        source_path: Path,
        output_path: Optional[Path] = None,
        quality: Optional[int] = None,
    ) -> Path:
        """Convert image to WebP format for better compression.
        
        Args:
            source_path: Path to source image.
            output_path: Optional output path. If None, replaces extension.
            quality: WebP quality (1-100). Uses default if None.
            
        Returns:
            Path to converted WebP image.
        """
        if output_path is None:
            output_path = source_path.with_suffix(".webp")
        
        quality = quality or self.webp_quality
        
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                self._convert_to_webp_sync,
                source_path,
                output_path,
                quality,
            )
            logger.debug(f"Converted {source_path} to WebP: {output_path}")
            return output_path
        except Exception as e:
            logger.error(f"Failed to convert to WebP: {e}")
            return source_path
    
    @staticmethod
    def _convert_to_webp_sync(source_path: Path, output_path: Path, quality: int) -> None:
        """Convert image to WebP (sync operation).
        
        Args:
            source_path: Source image path.
            output_path: Output WebP path.
            quality: WebP quality.
        """
        with Image.open(source_path) as img:
            # Convert to RGB if necessary (WebP doesn't support RGBA well)
            if img.mode in ("RGBA", "LA", "P"):
                rgb_img = Image.new("RGB", img.size, (255, 255, 255))
                if img.mode == "P":
                    img = img.convert("RGBA")
                rgb_img.paste(img, mask=img.split()[-1] if img.mode in ("RGBA", "LA") else None)
                img = rgb_img
            elif img.mode != "RGB":
                img = img.convert("RGB")
            
            img.save(output_path, "WEBP", quality=quality, method=6)
    
    async def compress_image(
        self,
        image_path: Path,
        max_size_kb: Optional[int] = None,
    ) -> Path:
        """Compress image to reduce file size.
        
        Args:
            image_path: Path to image.
            max_size_kb: Maximum size in KB. If None, uses default compression.
            
        Returns:
            Path to compressed image (may be same file if already small).
        """
        current_size_kb = image_path.stat().st_size / 1024
        
        if max_size_kb and current_size_kb <= max_size_kb:
            return image_path
        
        # Try WebP conversion
        if self.use_webp and image_path.suffix.lower() != ".webp":
            webp_path = await self.convert_to_webp(image_path)
            webp_size_kb = webp_path.stat().st_size / 1024
            
            if not max_size_kb or webp_size_kb <= max_size_kb:
                # Delete original if WebP is smaller
                if webp_size_kb < current_size_kb:
                    await asyncio.to_thread(image_path.unlink)
                    return webp_path
        
        return image_path
    
    def get_file_size_reduction(self, original_path: Path, optimized_path: Path) -> float:
        """Calculate file size reduction percentage.
        
        Args:
            original_path: Original file path.
            optimized_path: Optimized file path.
            
        Returns:
            Reduction percentage (0-100).
        """
        try:
            original_size = original_path.stat().st_size
            optimized_size = optimized_path.stat().st_size
            reduction = ((original_size - optimized_size) / original_size) * 100
            return max(0, min(100, reduction))
        except Exception:
            return 0.0

