from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from devguardian.database.models import Project
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class ProjectRepository:
    """Repository for Project model operations (async)."""
    
    def __init__(self, session: AsyncSession):
        """Initialize repository.
        
        Args:
            session: Async database session.
        """
        self.session = session
    
    async def create(self, name: str, version: str = "1.0.0", config: Optional[dict] = None) -> Project:
        """Create a new project.
        
        Args:
            name: Project name.
            version: Project version.
            config: Optional project configuration.
            
        Returns:
            Created Project instance.
        """
        project = Project(name=name, version=version, config=config)
        self.session.add(project)
        await self.session.commit()
        await self.session.refresh(project)
        logger.info(f"Created project: {name}")
        return project
    
    async def get_by_name(self, name: str) -> Optional[Project]:
        """Get project by name.
        
        Args:
            name: Project name.
            
        Returns:
            Project instance if found, None otherwise.
        """
        result = await self.session.execute(
            select(Project).where(Project.name == name)
        )
        return result.scalar_one_or_none()
    
    async def get_by_id(self, project_id: int) -> Optional[Project]:
        """Get project by ID.
        
        Args:
            project_id: Project ID.
            
        Returns:
            Project instance if found, None otherwise.
        """
        result = await self.session.execute(
            select(Project).where(Project.id == project_id)
        )
        return result.scalar_one_or_none()
    
    async def get_or_create(self, name: str, version: str = "1.0.0", config: Optional[dict] = None) -> Project:
        """Get existing project or create new one.
        
        Args:
            name: Project name.
            version: Project version.
            config: Optional project configuration.
            
        Returns:
            Project instance.
        """
        project = await self.get_by_name(name)
        if project is None:
            project = await self.create(name, version, config)
        return project
    
    async def list_all(self) -> List[Project]:
        """List all projects.
        
        Returns:
            List of all projects.
        """
        result = await self.session.execute(select(Project))
        return list(result.scalars().all())
    
    async def update(self, project: Project) -> Project:
        """Update project.
        
        Args:
            project: Project instance to update.
            
        Returns:
            Updated project.
        """
        await self.session.commit()
        await self.session.refresh(project)
        logger.debug(f"Updated project: {project.name}")
        return project
    
    async def delete(self, project: Project) -> None:
        """Delete project.
        
        Args:
            project: Project instance to delete.
        """
        await self.session.delete(project)
        await self.session.commit()
        logger.info(f"Deleted project: {project.name}")
