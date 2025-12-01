"""Flow manager for parsing and managing user flow definitions."""
from typing import List, Dict, Any, Optional
from devguardian.config import DevGuardianConfig
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class FlowManager:
    """Manages user flow definitions from configuration."""
    
    def __init__(self, config: DevGuardianConfig):
        """Initialize flow manager.
        
        Args:
            config: DevGuardian configuration.
        """
        self.config = config
        self.flows: List[Dict[str, Any]] = []
    
    def load_flows(self) -> List[Dict[str, Any]]:
        """Load flows from configuration.
        
        Returns:
            List of flow definitions.
        """
        if not self.config.fullstack:
            logger.warning("Full-stack configuration not found")
            return []
        
        flows = self.config.fullstack.flows or []
        
        # Validate flows
        validated_flows = []
        for flow in flows:
            if self._validate_flow(flow):
                validated_flows.append(flow)
            else:
                logger.warning(f"Invalid flow definition: {flow.get('name', 'unknown')}")
        
        self.flows = validated_flows
        logger.info(f"Loaded {len(validated_flows)} user flows")
        return validated_flows
    
    def _validate_flow(self, flow: Dict[str, Any]) -> bool:
        """Validate a flow definition.
        
        Args:
            flow: Flow definition dictionary.
            
        Returns:
            True if valid, False otherwise.
        """
        if not isinstance(flow, dict):
            return False
        
        if "name" not in flow:
            logger.error("Flow missing 'name' field")
            return False
        
        if "steps" not in flow:
            logger.error(f"Flow '{flow['name']}' missing 'steps' field")
            return False
        
        if not isinstance(flow["steps"], list):
            logger.error(f"Flow '{flow['name']}' steps must be a list")
            return False
        
        # Validate each step
        valid_actions = [
            "navigate", "fill_form", "click", "wait_for",
            "assert_api", "assert_redirect", "screenshot",
            "assert_text", "assert_visible", "assert_not_visible",
        ]
        
        for i, step in enumerate(flow["steps"]):
            if not isinstance(step, dict):
                logger.error(f"Flow '{flow['name']}' step {i} must be a dictionary")
                return False
            
            if "action" not in step:
                logger.error(f"Flow '{flow['name']}' step {i} missing 'action' field")
                return False
            
            if step["action"] not in valid_actions:
                logger.warning(f"Flow '{flow['name']}' step {i} has unknown action: {step['action']}")
        
        return True
    
    def get_flow(self, name: str) -> Optional[Dict[str, Any]]:
        """Get a flow by name.
        
        Args:
            name: Flow name.
            
        Returns:
            Flow definition if found, None otherwise.
        """
        for flow in self.flows:
            if flow.get("name") == name:
                return flow
        return None
    
    def get_all_flows(self) -> List[Dict[str, Any]]:
        """Get all loaded flows.
        
        Returns:
            List of all flow definitions.
        """
        return self.flows.copy()

