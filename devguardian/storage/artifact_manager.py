"""Artifact manager for storing test artifacts."""
import asyncio
from pathlib import Path
from typing import Optional, Dict, Any
from devguardian.config import DevGuardianConfig
from devguardian.storage.local_storage import LocalStorage
from devguardian.storage.s3_storage import S3Storage
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class ArtifactManager:
    """Manages storage of test artifacts."""
    
    def __init__(self, config: DevGuardianConfig):
        """Initialize artifact manager.
        
        Args:
            config: DevGuardian configuration.
        """
        self.config = config
        self.storage = None
        
        # Initialize storage based on config
        if config.storage.type == "s3":
            if config.storage.s3_bucket and config.storage.s3_region:
                self.storage = S3Storage(
                    bucket=config.storage.s3_bucket,
                    region=config.storage.s3_region,
                )
            else:
                logger.warning("S3 configured but bucket/region not set, falling back to local")
                self.storage = LocalStorage(Path(config.storage.local_path))
        else:
            self.storage = LocalStorage(Path(config.storage.local_path))
    
    async def save_artifact(
        self,
        artifact_type: str,
        artifact_name: str,
        data: bytes,
    ) -> str:
        """Save an artifact.
        
        Args:
            artifact_type: Type of artifact (screenshot, dom, report, etc.).
            artifact_name: Name of the artifact.
            data: Artifact data.
            
        Returns:
            Storage path.
        """
        path = f"{artifact_type}/{artifact_name}"
        return await self.storage.save(path, data)
    
    async def load_artifact(
        self,
        artifact_type: str,
        artifact_name: str,
    ) -> Optional[bytes]:
        """Load an artifact.
        
        Args:
            artifact_type: Type of artifact.
            artifact_name: Name of the artifact.
            
        Returns:
            Artifact data if exists, None otherwise.
        """
        path = f"{artifact_type}/{artifact_name}"
        return await self.storage.load(path)
    
    async def delete_artifact(
        self,
        artifact_type: str,
        artifact_name: str,
    ) -> bool:
        """Delete an artifact.
        
        Args:
            artifact_type: Type of artifact.
            artifact_name: Name of the artifact.
            
        Returns:
            True if deleted, False otherwise.
        """
        path = f"{artifact_type}/{artifact_name}"
        return await self.storage.delete(path)

