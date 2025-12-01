"""GitLab CI integration."""
import os
from typing import Dict, Any, Optional
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class GitLabCIIntegration:
    """GitLab CI integration."""
    
    def __init__(self):
        """Initialize GitLab CI integration."""
        self.is_ci = os.getenv("CI") == "true" and os.getenv("GITLAB_CI") == "true"
        self.pipeline_id = os.getenv("CI_PIPELINE_ID")
        self.job_id = os.getenv("CI_JOB_ID")
    
    def is_active(self) -> bool:
        """Check if running in GitLab CI.
        
        Returns:
            True if in GitLab CI, False otherwise.
        """
        return self.is_ci
    
    def set_variable(self, name: str, value: str) -> None:
        """Set GitLab CI variable.
        
        Args:
            name: Variable name.
            value: Variable value.
        """
        if self.is_ci:
            # GitLab CI variables are set via .gitlab-ci.yml
            logger.debug(f"GitLab CI variable {name}={value} (would be set in .gitlab-ci.yml)")

