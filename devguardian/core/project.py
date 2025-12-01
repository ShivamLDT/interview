from pathlib import Path
from typing import Optional
from devguardian.config import ConfigManager, DevGuardianConfig
from devguardian.database import DatabaseManager
from devguardian.database.repositories import ProjectRepository
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class ProjectManager:
    """Manages DevGuardian project lifecycle (async)."""
    
    def __init__(self, project_root: Optional[Path] = None):
        """Initialize project manager.
        
        Args:
            project_root: Root directory of the project. Defaults to current directory.
        """
        self.project_root = project_root or Path.cwd()
        self.config_manager = ConfigManager()
        self.config: Optional[DevGuardianConfig] = None
        self.db_manager: Optional[DatabaseManager] = None
        self.project_repo: Optional[ProjectRepository] = None
    
    async def initialize(self, config_path: Optional[str] = None) -> None:
        """Initialize project: load config and database (async).
        
        Args:
            config_path: Optional path to config file.
        """
        # Find config file to determine project root
        if config_path:
            config_file = Path(config_path)
            if not config_file.exists():
                raise FileNotFoundError(f"Config file not found: {config_path}")
            self.project_root = config_file.parent.resolve()
        else:
            config_file = self.config_manager.find_config_file()
            if config_file:
                self.project_root = config_file.parent.resolve()
            else:
                # Fallback to current directory if no config found
                self.project_root = Path.cwd().resolve()
        
        # Load configuration (sync operation)
        self.config = self.config_manager.load_config(config_path)
        
        # Resolve database URL relative to project root
        db_url = self.config.database.url
        if db_url.startswith("sqlite:///"):
            # Extract path from SQLite URL
            db_path = db_url.replace("sqlite:///", "")
            # If relative path, resolve relative to project root
            if not Path(db_path).is_absolute():
                db_path = str(self.project_root / db_path)
            # Ensure parent directory exists
            db_file = Path(db_path)
            db_file.parent.mkdir(parents=True, exist_ok=True)
            # Reconstruct URL with absolute path (use forward slashes for SQLite)
            db_path_normalized = str(db_file.resolve()).replace("\\", "/")
            db_url = f"sqlite:///{db_path_normalized}"
        elif db_url.startswith("sqlite://"):
            # Handle sqlite:// (in-memory) - no changes needed
            pass
        
        # Initialize database (async)
        self.db_manager = DatabaseManager(
            database_url=db_url,
            echo=self.config.database.echo,
        )
        await self.db_manager.initialize()
        
        # Get or create project in database (async)
        async with self.db_manager.get_session() as session:
            self.project_repo = ProjectRepository(session)
            project = await self.project_repo.get_or_create(
                name=self.config.project_name,
                version=self.config.version,
                config=self.config.model_dump(),
            )
            logger.info(f"Project initialized: {project.name} (v{project.version})")
    
    def get_config(self) -> DevGuardianConfig:
        """Get current configuration.
        
        Returns:
            DevGuardianConfig instance.
            
        Raises:
            RuntimeError: If project not initialized.
        """
        if self.config is None:
            raise RuntimeError("Project not initialized. Call await initialize() first.")
        return self.config
    
    def get_db_session(self):
        """Get async database session.
        
        Returns:
            Async database session context manager.
            
        Raises:
            RuntimeError: If project not initialized.
        """
        if self.db_manager is None:
            raise RuntimeError("Project not initialized. Call await initialize() first.")
        return self.db_manager.get_session()
    
    async def close(self) -> None:
        """Close project resources (async)."""
        if self.db_manager:
            await self.db_manager.close()
