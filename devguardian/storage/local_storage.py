"""Local file storage implementation."""
import asyncio
from pathlib import Path
from typing import Optional, BinaryIO
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class LocalStorage:
    """Local file system storage."""
    
    def __init__(self, base_path: Path):
        """Initialize local storage.
        
        Args:
            base_path: Base directory for storage.
        """
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)
    
    async def save(self, path: str, data: bytes) -> str:
        """Save data to local storage.
        
        Args:
            path: Relative path within storage.
            data: Data to save.
            
        Returns:
            Full path to saved file.
        """
        file_path = self.base_path / path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        
        await asyncio.to_thread(file_path.write_bytes, data)
        logger.debug(f"Saved file to local storage: {file_path}")
        
        return str(file_path)
    
    async def load(self, path: str) -> Optional[bytes]:
        """Load data from local storage.
        
        Args:
            path: Relative path within storage.
            
        Returns:
            File data if exists, None otherwise.
        """
        file_path = self.base_path / path
        
        if not file_path.exists():
            return None
        
        return await asyncio.to_thread(file_path.read_bytes)
    
    async def delete(self, path: str) -> bool:
        """Delete file from local storage.
        
        Args:
            path: Relative path within storage.
            
        Returns:
            True if deleted, False otherwise.
        """
        file_path = self.base_path / path
        
        if not file_path.exists():
            return False
        
        await asyncio.to_thread(file_path.unlink)
        return True
    
    async def exists(self, path: str) -> bool:
        """Check if file exists.
        
        Args:
            path: Relative path within storage.
            
        Returns:
            True if exists, False otherwise.
        """
        file_path = self.base_path / path
        return file_path.exists()

