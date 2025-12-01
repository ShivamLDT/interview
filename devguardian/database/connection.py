from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import NullPool
from typing import Optional
from devguardian.database.models import Base
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


def convert_sqlite_url(url: str) -> str:
    """Convert SQLite URL to async-compatible format.
    
    Args:
        url: Original database URL.
        
    Returns:
        Async-compatible database URL.
    """
    if url.startswith("sqlite:///"):
        return url.replace("sqlite:///", "sqlite+aiosqlite:///", 1)
    elif url.startswith("sqlite://"):
        return url.replace("sqlite://", "sqlite+aiosqlite://", 1)
    elif url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgresql+psycopg2://"):
        return url.replace("postgresql+psycopg2://", "postgresql+asyncpg://", 1)
    return url


class DatabaseManager:
    """Manages async database connections and sessions."""
    
    def __init__(self, database_url: str, echo: bool = False):
        """Initialize database manager.
        
        Args:
            database_url: SQLAlchemy database URL.
            echo: Whether to echo SQL queries.
        """
        self.original_url = database_url
        self.database_url = convert_sqlite_url(database_url)
        self.echo = echo
        self.engine = None
        self.async_session_factory = None
    
    async def initialize(self) -> None:
        """Initialize async database engine and create tables."""
        # Configure connect args based on database type
        connect_args = {}
        poolclass = None
        
        if "sqlite" in self.database_url:
            # SQLite async configuration
            connect_args = {"check_same_thread": False}
            poolclass = NullPool  # Use NullPool for SQLite async
        
        # Create async engine
        self.engine = create_async_engine(
            self.database_url,
            echo=self.echo,
            connect_args=connect_args,
            poolclass=poolclass,
        )
        
        # Create tables
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        
        # Create async session factory
        self.async_session_factory = async_sessionmaker(
            self.engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
        
        logger.info(f"Async database initialized: {self.original_url}")
    
    def get_session(self) -> AsyncSession:
        """Get an async database session.
        
        Returns:
            Async SQLAlchemy session.
            
        Raises:
            RuntimeError: If database hasn't been initialized.
        """
        if self.async_session_factory is None:
            raise RuntimeError("Database not initialized. Call await initialize() first.")
        return self.async_session_factory()
    
    async def close(self) -> None:
        """Close database connection."""
        if self.engine:
            await self.engine.dispose()
            logger.debug("Database connection closed")
