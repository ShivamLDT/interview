import os
import yaml
from pathlib import Path
from typing import Optional, Dict, Any
from devguardian.config.schema import DevGuardianConfig
from devguardian.config.defaults import DEFAULT_CONFIG
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)

CONFIG_FILE_NAME = "devguardian.yaml"
CONFIG_FILE_NAMES = [CONFIG_FILE_NAME, ".devguardian.yaml", "devguardian.yml", ".devguardian.yml"]


class ConfigManager:
    """Manages DevGuardian configuration loading and validation."""
    
    def __init__(self, config_path: Optional[str] = None):
        """Initialize config manager.
        
        Args:
            config_path: Optional path to config file. If None, searches for config file.
        """
        self.config_path = config_path
        self.config: Optional[DevGuardianConfig] = None
    
    def find_config_file(self, start_dir: Optional[Path] = None) -> Optional[Path]:
        """Find config file by searching up the directory tree.
        
        Args:
            start_dir: Directory to start search from. Defaults to current working directory.
            
        Returns:
            Path to config file if found, None otherwise.
        """
        if start_dir is None:
            start_dir = Path.cwd()
        
        current = Path(start_dir).resolve()
        
        # Check current directory and all parent directories
        for directory in [current] + list(current.parents):
            for config_name in CONFIG_FILE_NAMES:
                config_file = directory / config_name
                if config_file.exists():
                    logger.debug(f"Found config file: {config_file}")
                    return config_file
        
        return None
    
    def load_config(self, config_path: Optional[str] = None) -> DevGuardianConfig:
        """Load configuration from file or environment.
        
        Args:
            config_path: Optional path to config file.
            
        Returns:
            DevGuardianConfig instance.
            
        Raises:
            FileNotFoundError: If config file is required but not found.
            ValueError: If config validation fails.
        """
        # Determine config file path
        if config_path:
            config_file = Path(config_path)
            if not config_file.exists():
                raise FileNotFoundError(f"Config file not found: {config_path}")
        elif self.config_path:
            config_file = Path(self.config_path)
            if not config_file.exists():
                raise FileNotFoundError(f"Config file not found: {self.config_path}")
        else:
            config_file = self.find_config_file()
        
        # Load YAML config
        if config_file and config_file.exists():
            logger.info(f"Loading config from: {config_file}")
            with open(config_file, "r", encoding="utf-8") as f:
                raw_config = yaml.safe_load(f) or {}
        else:
            logger.warning("No config file found, using defaults")
            raw_config = {}
        
        # Merge with defaults
        merged_config = self._merge_config(DEFAULT_CONFIG.copy(), raw_config)
        
        # Apply environment variable overrides
        merged_config = self._apply_env_overrides(merged_config)
        
        # Validate and create config object
        try:
            self.config = DevGuardianConfig(**merged_config)
            logger.info(f"Config loaded successfully. Active modes: {self.config.get_active_modes()}")
            return self.config
        except Exception as e:
            raise ValueError(f"Config validation failed: {e}") from e
    
    def _merge_config(self, base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
        """Recursively merge override config into base config.
        
        Args:
            base: Base configuration dictionary.
            override: Override configuration dictionary.
            
        Returns:
            Merged configuration dictionary.
        """
        result = base.copy()
        
        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._merge_config(result[key], value)
            else:
                result[key] = value
        
        return result
    
    def _apply_env_overrides(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """Apply environment variable overrides to config.
        
        Environment variables should be prefixed with DEVGUARDIAN_ and use double underscore
        for nested keys (e.g., DEVGUARDIAN_DATABASE__URL).
        
        Args:
            config: Configuration dictionary.
            
        Returns:
            Configuration dictionary with environment overrides applied.
        """
        prefix = "DEVGUARDIAN_"
        
        for key, value in os.environ.items():
            if not key.startswith(prefix):
                continue
            
            # Remove prefix and convert to nested key path
            config_key = key[len(prefix):].lower()
            keys = config_key.split("__")
            
            # Navigate/create nested structure
            current = config
            for k in keys[:-1]:
                if k not in current:
                    current[k] = {}
                current = current[k]
            
            # Set the value
            current[keys[-1]] = value
        
        return config
    
    def get_config(self) -> DevGuardianConfig:
        """Get current configuration.
        
        Returns:
            DevGuardianConfig instance.
            
        Raises:
            RuntimeError: If config hasn't been loaded yet.
        """
        if self.config is None:
            raise RuntimeError("Config not loaded. Call load_config() first.")
        return self.config
    
    def create_default_config(self, output_path: Path) -> None:
        """Create a default configuration file.
        
        Args:
            output_path: Path where config file should be created.
        """
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        default_yaml = {
            "project_name": "my-project",
            "version": "1.0.0",
            "backend": {
                "base_url": "http://localhost:8000",
            },
            "frontend": {
                "base_url": "http://localhost:8000",
            },
        }
        
        with open(output_path, "w", encoding="utf-8") as f:
            yaml.dump(default_yaml, f, default_flow_style=False, sort_keys=False)
        
        logger.info(f"Created default config file: {output_path}")
    
    def create_config_from_dict(self, config_dict: Dict[str, Any], output_path: Path) -> None:
        """Create configuration file from dictionary.
        
        Args:
            config_dict: Configuration dictionary.
            output_path: Path where config file should be created.
        """
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, "w", encoding="utf-8") as f:
            yaml.dump(config_dict, f, default_flow_style=False, sort_keys=False, allow_unicode=True)
        
        logger.info(f"Created config file: {output_path}")

