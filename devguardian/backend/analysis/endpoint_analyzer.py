"""Analyzes endpoints to detect dependencies and relationships."""
from typing import Dict, List, Set, Optional, Tuple
from pathlib import Path
from devguardian.database.models import Endpoint
from devguardian.utils.logger import get_logger
from collections import defaultdict
logger = get_logger(__name__)


class EndpointAnalyzer:
    """Analyzes endpoints to detect dependencies and extract metadata."""
    
    def __init__(self, project_root: Path):
        """Initialize endpoint analyzer.
        
        Args:
            project_root: Root directory of the project.
        """
        self.project_root = Path(project_root)
    
    def analyze_endpoints(
        self,
        endpoints: List[Endpoint],
        urls_files: Optional[List[Path]] = None,
    ) -> Dict[str, any]:
        """Analyze endpoints to extract metadata and folder mappings.
        
        Args:
            endpoints: List of Endpoint objects.
            urls_files: Optional list of urls.py file paths.
            
        Returns:
            Dictionary with analysis results including folder mappings.
        """
        logger.info(f"Analyzing {len(endpoints)} endpoints")
        
        # Map endpoints to folders/apps
        folder_mapping = self._map_endpoints_to_folders(endpoints, urls_files)
        
        # Detect resource types
        resource_types = self._detect_resource_types(endpoints)
        
        # Detect authentication requirements
        auth_endpoints = self._detect_auth_endpoints(endpoints)
        
        return {
            "folder_mapping": folder_mapping,
            "resource_types": resource_types,
            "auth_endpoints": auth_endpoints,
            "total_endpoints": len(endpoints),
            "total_folders": len(set(folder_mapping.values())),
        }
    
    def _map_endpoints_to_folders(
        self,
        endpoints: List[Endpoint],
        urls_files: Optional[List[Path]] = None,
    ) -> Dict[int, str]:
        """Map endpoints to their source folders/apps.
        
        Args:
            endpoints: List of Endpoint objects.
            urls_files: Optional list of urls.py file paths.
            
        Returns:
            Dictionary mapping endpoint IDs to folder names.
        """
        folder_mapping: Dict[int, str] = {}
        
        if not urls_files:
            # Try to find urls.py files
            urls_files = list(self.project_root.rglob("urls.py"))
        
        # Build mapping from path patterns
        for endpoint in endpoints:
            folder = None
            
            # Method 1: Extract from path (e.g., /api/users -> "api")
            if endpoint.path:
                path_parts = [p for p in endpoint.path.split("/") if p]
                if len(path_parts) > 0:
                    first_part = path_parts[0]
                    # Skip common prefixes
                    if first_part not in ["api", "v1", "v2", "v3"]:
                        folder = first_part
                    elif len(path_parts) > 1:
                        folder = path_parts[1]
            
            # Method 2: Try to match with urls.py file locations
            if not folder and urls_files:
                # This is a simplified approach - in practice, you'd need to
                # parse the urls.py files and match patterns
                # For now, we'll use path-based detection
                pass
            
            # Method 3: Use full_url to extract folder
            if not folder and endpoint.full_url:
                try:
                    from urllib.parse import urlparse
                    parsed = urlparse(endpoint.full_url)
                    path_parts = [p for p in parsed.path.split("/") if p]
                    if len(path_parts) > 0:
                        folder = path_parts[0] if path_parts[0] not in ["api", "v1", "v2"] else (path_parts[1] if len(path_parts) > 1 else None)
                except Exception:
                    pass
            
            if folder:
                folder_mapping[endpoint.id] = folder
        
        logger.info(f"Mapped {len(folder_mapping)} endpoints to {len(set(folder_mapping.values()))} folders")
        return folder_mapping
    
    def _detect_resource_types(self, endpoints: List[Endpoint]) -> Dict[str, Set[str]]:
        """Detect resource types from endpoints.
        
        Args:
            endpoints: List of Endpoint objects.
            
        Returns:
            Dictionary mapping resource types to endpoint paths.
        """
        resource_types: Dict[str, Set[str]] = defaultdict(set)
        
        for endpoint in endpoints:
            resource_type = self._extract_resource_type(endpoint.path)
            if resource_type:
                resource_types[resource_type].add(endpoint.path)
        
        return dict(resource_types)
    
    def _extract_resource_type(self, path: str) -> Optional[str]:
        """Extract resource type from path.
        
        Args:
            path: Endpoint path.
            
        Returns:
            Resource type if found, None otherwise.
        """
        if not path:
            return None
        
        # Extract resource from paths like /users/{id}, /api/posts/{pk}
        parts = [p for p in path.split("/") if p and "{" not in p and "<" not in p]
        
        # Common resource patterns
        resource_keywords = [
            "user", "post", "comment", "article", "product", "order", "item",
            "profile", "account", "auth", "login", "register", "category",
            "tag", "file", "image", "document", "message", "notification",
        ]
        
        for part in reversed(parts):  # Check from end (most specific)
            part_lower = part.lower()
            # Remove pluralization
            if part_lower.endswith("s") and len(part_lower) > 1:
                part_lower = part_lower[:-1]
            
            if part_lower in resource_keywords:
                return part_lower
        
        # Fallback: use last non-parameter part
        if parts:
            return parts[-1].lower().rstrip("s")
        
        return None
    
    def _detect_auth_endpoints(self, endpoints: List[Endpoint]) -> List[Tuple[str, str]]:
        """Detect authentication-related endpoints.
        
        Args:
            endpoints: List of Endpoint objects.
            
        Returns:
            List of (method, path) tuples for auth endpoints.
        """
        auth_keywords = ["login", "auth", "signin", "authenticate", "token", "logout", "signout", "register", "signup"]
        auth_endpoints = []
        
        for endpoint in endpoints:
            path_lower = endpoint.path.lower()
            if any(keyword in path_lower for keyword in auth_keywords):
                auth_endpoints.append((endpoint.method, endpoint.path))
        
        return auth_endpoints

