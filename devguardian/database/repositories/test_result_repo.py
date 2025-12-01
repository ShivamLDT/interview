from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from devguardian.database.models import TestResult
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class TestResultRepository:
    """Repository for TestResult model operations (async)."""
    
    def __init__(self, session: AsyncSession):
        """Initialize repository.
        
        Args:
            session: Async database session.
        """
        self.session = session
    
    async def create(
        self,
        project_id: int,
        test_type: str,
        test_name: str,
        status: str,
        endpoint_id: Optional[int] = None,
        request_data: Optional[dict] = None,
        response_data: Optional[dict] = None,
        error_message: Optional[str] = None,
        execution_time_ms: Optional[int] = None,
    ) -> TestResult:
        """Create a new test result.
        
        Args:
            project_id: Project ID.
            test_type: Type of test (backend, frontend, fullstack).
            test_name: Test name.
            status: Test status (passed, failed, error).
            endpoint_id: Optional endpoint ID.
            request_data: Optional request data.
            response_data: Optional response data.
            error_message: Optional error message.
            execution_time_ms: Optional execution time in milliseconds.
            
        Returns:
            Created TestResult instance.
        """
        test_result = TestResult(
            project_id=project_id,
            endpoint_id=endpoint_id,
            test_type=test_type,
            test_name=test_name,
            status=status,
            request_data=request_data,
            response_data=response_data,
            error_message=error_message,
            execution_time_ms=execution_time_ms,
        )
        self.session.add(test_result)
        # Don't commit here - let the context manager handle it
        # Flush to ensure ID is available if needed
        await self.session.flush()
        await self.session.refresh(test_result)
        return test_result
    
    async def commit(self):
        """Commit the current transaction."""
        await self.session.commit()
    
    async def list_by_project(
        self,
        project_id: int,
        test_type: Optional[str] = None,
        status: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[TestResult]:
        """List test results for a project.
        
        Args:
            project_id: Project ID.
            test_type: Optional filter by test type.
            status: Optional filter by status.
            limit: Optional limit on number of results.
            
        Returns:
            List of test results.
        """
        query = select(TestResult).where(TestResult.project_id == project_id)
        
        if test_type:
            query = query.where(TestResult.test_type == test_type)
        if status:
            query = query.where(TestResult.status == status)
        
        query = query.order_by(desc(TestResult.created_at))
        
        if limit:
            query = query.limit(limit)
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def get_by_id(self, result_id: int) -> Optional[TestResult]:
        """Get test result by ID.
        
        Args:
            result_id: Test result ID.
            
        Returns:
            TestResult instance if found, None otherwise.
        """
        result = await self.session.execute(
            select(TestResult).where(TestResult.id == result_id)
        )
        return result.scalar_one_or_none()
