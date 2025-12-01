from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from devguardian.database.models import Baseline
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class BaselineRepository:
    """Repository for Baseline model operations (async)."""
    
    def __init__(self, session: AsyncSession):
        """Initialize repository.
        
        Args:
            session: Async database session.
        """
        self.session = session
    
    async def create(
        self,
        project_id: int,
        baseline_type: str,
        identifier: str,
        data: Optional[dict] = None,
        hash: Optional[str] = None,
    ) -> Baseline:
        """Create a new baseline.
        
        Args:
            project_id: Project ID.
            baseline_type: Type of baseline (api_response, screenshot, dom_snapshot).
            identifier: Unique identifier for the baseline.
            data: Baseline data.
            hash: Optional hash for comparison.
            
        Returns:
            Created Baseline instance.
        """
        # Deactivate old baselines with same identifier
        await self.deactivate_by_identifier(project_id, baseline_type, identifier)
        
        baseline = Baseline(
            project_id=project_id,
            baseline_type=baseline_type,
            identifier=identifier,
            data=data,
            hash=hash,
        )
        self.session.add(baseline)
        await self.session.commit()
        await self.session.refresh(baseline)
        logger.debug(f"Created baseline: {baseline_type}/{identifier}")
        return baseline
    
    async def get_active(
        self,
        project_id: int,
        baseline_type: str,
        identifier: str,
    ) -> Optional[Baseline]:
        """Get active baseline by type and identifier.
        
        Args:
            project_id: Project ID.
            baseline_type: Type of baseline.
            identifier: Baseline identifier.
            
        Returns:
            Active Baseline instance if found, None otherwise.
        """
        result = await self.session.execute(
            select(Baseline).where(
                Baseline.project_id == project_id,
                Baseline.baseline_type == baseline_type,
                Baseline.identifier == identifier,
                Baseline.is_active == True,
            )
        )
        return result.scalar_one_or_none()
    
    async def deactivate_by_identifier(
        self,
        project_id: int,
        baseline_type: str,
        identifier: str,
    ) -> None:
        """Deactivate all baselines with given identifier.
        
        Args:
            project_id: Project ID.
            baseline_type: Type of baseline.
            identifier: Baseline identifier.
        """
        await self.session.execute(
            update(Baseline)
            .where(
                Baseline.project_id == project_id,
                Baseline.baseline_type == baseline_type,
                Baseline.identifier == identifier,
                Baseline.is_active == True,
            )
            .values(is_active=False)
        )
        await self.session.commit()
    
    async def list_by_project(self, project_id: int, baseline_type: Optional[str] = None) -> List[Baseline]:
        """List active baselines for a project.
        
        Args:
            project_id: Project ID.
            baseline_type: Optional filter by type.
            
        Returns:
            List of active baselines.
        """
        query = select(Baseline).where(
            Baseline.project_id == project_id,
            Baseline.is_active == True,
        )
        if baseline_type:
            query = query.where(Baseline.baseline_type == baseline_type)
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
