"""Logging utilities."""
import logging
import sys
import os
from pathlib import Path
from typing import Optional
from datetime import datetime


# Custom formatter that safely handles pathnames
class SafeFormatter(logging.Formatter):
    """Formatter that prevents recursion errors from malformed pathnames."""
    
    def format(self, record):
        """Format log record with safe pathname handling."""
        try:
            # Safely handle pathname to prevent recursion
            if hasattr(record, 'pathname') and record.pathname:
                try:
                    # Try to normalize the pathname
                    pathname = str(record.pathname)
                    # Truncate very long pathnames
                    if len(pathname) > 500:
                        pathname = pathname[:500] + "..."
                    # Try to get basename safely
                    try:
                        # Use a simple string operation instead of os.path.basename
                        # to avoid recursion issues
                        if '/' in pathname:
                            filename = pathname.split('/')[-1]
                        elif '\\' in pathname:
                            filename = pathname.split('\\')[-1]
                        else:
                            filename = pathname
                        record.filename = filename[:255] if len(filename) > 255 else filename
                    except Exception:
                        record.filename = "unknown"
                    record.pathname = pathname
                except Exception:
                    record.pathname = "unknown"
                    record.filename = "unknown"
            
            return super().format(record)
        except (RecursionError, Exception):
            # If formatting fails, return a safe fallback
            try:
                level = getattr(record, 'levelname', 'UNKNOWN')
                msg = str(record.getMessage())[:500] if hasattr(record, 'getMessage') else str(record)[:500]
                return f"{level}: {msg}"
            except Exception:
                return f"Logging error: {type(record).__name__}"


# Patch the root logger to use SafeFormatter
_root_logger_patched = False
_log_file_handler = None

def setup_file_logging(log_file_path: Optional[Path] = None) -> Path:
    """Set up file logging to capture all logs.
    
    Args:
        log_file_path: Optional path to log file. If None, creates in .devguardian/runs.
        
    Returns:
        Path to the log file.
    """
    global _log_file_handler
    
    if log_file_path is None:
        # Create log file in current run directory
        from pathlib import Path
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        log_file_path = Path(".devguardian") / "runs" / f"run-{timestamp}" / "execution.log"
        log_file_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Remove existing file handler if any
    root_logger = logging.getLogger()
    if _log_file_handler:
        root_logger.removeHandler(_log_file_handler)
        _log_file_handler.close()
    
    # Create file handler
    _log_file_handler = logging.FileHandler(log_file_path, encoding="utf-8", mode="w")
    formatter = SafeFormatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    _log_file_handler.setFormatter(formatter)
    _log_file_handler.setLevel(logging.DEBUG)  # Log everything to file
    root_logger.addHandler(_log_file_handler)
    
    return log_file_path

def _patch_root_logger():
    """Patch root logger to prevent recursion errors."""
    global _root_logger_patched
    if _root_logger_patched:
        return
    
    root_logger = logging.getLogger()
    # Remove existing handlers and add safe one
    for handler in root_logger.handlers[:]:
        if not isinstance(handler, logging.FileHandler):  # Keep file handlers
            root_logger.removeHandler(handler)
    
    handler = logging.StreamHandler(sys.stdout)
    formatter = SafeFormatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    handler.setFormatter(formatter)
    root_logger.addHandler(handler)
    _root_logger_patched = True


def get_logger(name: str, level: Optional[int] = None) -> logging.Logger:
    """Get a logger instance.
    
    Args:
        name: Logger name (typically __name__).
        level: Optional log level. Defaults to INFO.
        
    Returns:
        Configured logger instance.
    """
    # Patch root logger on first call
    _patch_root_logger()
    
    logger = logging.getLogger(name)
    
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = SafeFormatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    
    if level is not None:
        logger.setLevel(level)
    elif logger.level == logging.NOTSET:
        logger.setLevel(logging.INFO)
    
    return logger

