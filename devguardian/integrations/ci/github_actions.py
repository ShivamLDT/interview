"""GitHub Actions CI integration."""
import os
from typing import Dict, Any, Optional
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class GitHubActionsIntegration:
    """GitHub Actions CI integration."""
    
    def __init__(self):
        """Initialize GitHub Actions integration."""
        self.is_ci = os.getenv("GITHUB_ACTIONS") == "true"
        self.workflow_run_id = os.getenv("GITHUB_RUN_ID")
        self.repository = os.getenv("GITHUB_REPOSITORY")
    
    def is_active(self) -> bool:
        """Check if running in GitHub Actions.
        
        Returns:
            True if in GitHub Actions, False otherwise.
        """
        return self.is_ci
    
    def set_output(self, name: str, value: str) -> None:
        """Set GitHub Actions output.
        
        Args:
            name: Output name.
            value: Output value.
        """
        if self.is_ci:
            output_file = os.getenv("GITHUB_OUTPUT")
            if output_file:
                with open(output_file, "a") as f:
                    f.write(f"{name}={value}\n")
    
    def set_summary(self, summary: str) -> None:
        """Set GitHub Actions job summary.
        
        Args:
            summary: Summary markdown.
        """
        if self.is_ci:
            summary_file = os.getenv("GITHUB_STEP_SUMMARY")
            if summary_file:
                with open(summary_file, "w") as f:
                    f.write(summary)

