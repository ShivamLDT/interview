from typing import Dict, List, Optional, Any
from devguardian.database.models import Baseline
from devguardian.database.repositories import BaselineRepository
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class ResponseAnalyzer:
    """Analyzes API responses for contract changes and regressions."""
    
    def __init__(self, baseline_repo: BaselineRepository):
        """Initialize response analyzer.
        
        Args:
            baseline_repo: Baseline repository.
        """
        self.baseline_repo = baseline_repo
    
    async def compare_with_baseline(
        self,
        project_id: int,
        endpoint_path: str,
        current_response: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Compare current response with baseline.
        
        Args:
            project_id: Project ID.
            endpoint_path: Endpoint path.
            current_response: Current response body.
            
        Returns:
            Comparison result with detected changes.
        """
        # Get baseline
        baseline = await self.baseline_repo.get_active(
            project_id=project_id,
            baseline_type="api_response",
            identifier=endpoint_path,
        )
        
        if not baseline:
            logger.debug(f"No baseline found for {endpoint_path}")
            return {
                "has_baseline": False,
                "changes": [],
                "breaking_changes": [],
            }
        
        baseline_data = baseline.data or {}
        
        # Compare schemas
        changes = self._detect_schema_changes(baseline_data, current_response)
        
        # Classify changes
        breaking_changes = [c for c in changes if c.get("is_breaking", False)]
        
        return {
            "has_baseline": True,
            "baseline_id": baseline.id,
            "changes": changes,
            "breaking_changes": breaking_changes,
            "is_breaking": len(breaking_changes) > 0,
        }
    
    def _detect_schema_changes(
        self,
        baseline: Dict[str, Any],
        current: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Detect schema changes between baseline and current.
        
        Args:
            baseline: Baseline response data.
            current: Current response data.
            
        Returns:
            List of detected changes.
        """
        changes = []
        
        # Compare structure
        baseline_keys = set(baseline.keys()) if isinstance(baseline, dict) else set()
        current_keys = set(current.keys()) if isinstance(current, dict) else set()
        
        # Removed fields (breaking)
        removed = baseline_keys - current_keys
        for field in removed:
            changes.append({
                "change_type": "field_removed",
                "field_name": field,
                "old_value": baseline.get(field),
                "new_value": None,
                "is_breaking": True,
            })
        
        # Added fields (usually non-breaking)
        added = current_keys - baseline_keys
        for field in added:
            changes.append({
                "change_type": "field_added",
                "field_name": field,
                "old_value": None,
                "new_value": current.get(field),
                "is_breaking": False,
            })
        
        # Type changes (breaking)
        common_keys = baseline_keys & current_keys
        for field in common_keys:
            baseline_type = self._get_type(baseline.get(field))
            current_type = self._get_type(current.get(field))
            
            if baseline_type != current_type:
                changes.append({
                    "change_type": "type_changed",
                    "field_name": field,
                    "old_value": {"type": baseline_type, "value": baseline.get(field)},
                    "new_value": {"type": current_type, "value": current.get(field)},
                    "is_breaking": True,
                })
        
        return changes
    
    def _get_type(self, value: Any) -> str:
        """Get type string for a value.
        
        Args:
            value: Value to get type for.
            
        Returns:
            Type string.
        """
        if value is None:
            return "null"
        elif isinstance(value, bool):
            return "boolean"
        elif isinstance(value, int):
            return "integer"
        elif isinstance(value, float):
            return "number"
        elif isinstance(value, str):
            return "string"
        elif isinstance(value, list):
            return "array"
        elif isinstance(value, dict):
            return "object"
        else:
            return "unknown"
    
    async def create_baseline(
        self,
        project_id: int,
        endpoint_path: str,
        response_data: Dict[str, Any],
    ) -> Baseline:
        """Create a baseline from current response.
        
        Args:
            project_id: Project ID.
            endpoint_path: Endpoint path.
            response_data: Response data to baseline.
            
        Returns:
            Created baseline.
        """
        return await self.baseline_repo.create(
            project_id=project_id,
            baseline_type="api_response",
            identifier=endpoint_path,
            data=response_data,
        )

