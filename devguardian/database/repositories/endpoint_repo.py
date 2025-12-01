from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from devguardian.database.models import Endpoint
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class EndpointRepository:
    """Repository for Endpoint model operations (async)."""
    
    def __init__(self, session: AsyncSession):
        """Initialize repository.
        
        Args:
            session: Async database session.
        """
        self.session = session
    
    async def create(
        self,
        project_id: int,
        method: str,
        path: str,
        full_url: str,
        request_schema: Optional[dict] = None,
        response_schema: Optional[dict] = None,
        discovery_source: Optional[str] = None,
        discovery_metadata: Optional[dict] = None,
    ) -> Endpoint:
        """Create a new endpoint.
        
        Args:
            project_id: Project ID.
            method: HTTP method.
            path: Endpoint path.
            full_url: Full URL.
            request_schema: Optional request schema.
            response_schema: Optional response schema.
            discovery_source: Source of discovery (static_analysis, semantic_search, http_probing, etc.).
            discovery_metadata: Additional metadata about discovery.
            
        Returns:
            Created Endpoint instance.
        """
        endpoint = Endpoint(
            project_id=project_id,
            method=method,
            path=path,
            full_url=full_url,
            request_schema=request_schema,
            response_schema=response_schema,
            discovery_source=discovery_source,
            discovery_metadata=discovery_metadata,
        )
        self.session.add(endpoint)
        await self.session.commit()
        await self.session.refresh(endpoint)
        logger.debug(f"Created endpoint: {method} {path} (source: {discovery_source})")
        return endpoint
    
    async def get_by_url(self, project_id: int, method: str, full_url: str) -> Optional[Endpoint]:
        """Get endpoint by URL and method.
        
        Args:
            project_id: Project ID.
            method: HTTP method.
            full_url: Full URL.
            
        Returns:
            Endpoint instance if found, None otherwise.
        """
        result = await self.session.execute(
            select(Endpoint).where(
                Endpoint.project_id == project_id,
                Endpoint.method == method,
                Endpoint.full_url == full_url,
            )
        )
        return result.scalar_one_or_none()
    
    async def get_or_create(
        self,
        project_id: int,
        method: str,
        path: str,
        full_url: str,
        request_schema: Optional[dict] = None,
        response_schema: Optional[dict] = None,
        discovery_source: Optional[str] = None,
        discovery_metadata: Optional[dict] = None,
    ) -> Endpoint:
        """Get existing endpoint or create new one.
        
        Args:
            project_id: Project ID.
            method: HTTP method.
            path: Endpoint path.
            full_url: Full URL.
            request_schema: Optional request schema.
            response_schema: Optional response schema.
            discovery_source: Source of discovery.
            discovery_metadata: Additional metadata about discovery.
            
        Returns:
            Endpoint instance.
        """
        endpoint = await self.get_by_url(project_id, method, full_url)
        if endpoint is None:
            endpoint = await self.create(
                project_id, method, path, full_url, 
                request_schema, response_schema,
                discovery_source, discovery_metadata
            )
        else:
            # Update schemas if provided
            if request_schema is not None:
                endpoint.request_schema = request_schema
            if response_schema is not None:
                endpoint.response_schema = response_schema
            # Update discovery info if provided and not already set
            if discovery_source and not endpoint.discovery_source:
                endpoint.discovery_source = discovery_source
            if discovery_metadata and not endpoint.discovery_metadata:
                endpoint.discovery_metadata = discovery_metadata
            # Don't commit here - let the session context manager handle it
            # This avoids concurrent commit issues
            await self.session.flush()
        return endpoint
    
    async def list_by_project(self, project_id: int) -> List[Endpoint]:
        """List all endpoints for a project.
        
        Args:
            project_id: Project ID.
            
        Returns:
            List of endpoints.
        """
        result = await self.session.execute(
            select(Endpoint).where(Endpoint.project_id == project_id)
        )
        return list(result.scalars().all())
    
    async def update(self, endpoint: Endpoint) -> Endpoint:
        """Update endpoint.
        
        Args:
            endpoint: Endpoint instance to update.
            
        Returns:
            Updated endpoint.
        """
        # Don't commit here - let the session context manager handle it
        # This avoids concurrent commit issues when called from multiple tasks
        # Just flush to ensure changes are tracked
        await self.session.flush()
        return endpoint
