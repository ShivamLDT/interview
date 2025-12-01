from enum import Enum


class ExecutionMode(str, Enum):
    """DevGuardian execution modes."""
    BACKEND = "backend"
    FRONTEND = "frontend"
    FULLSTACK = "fullstack"
    AUTO = "auto" 

