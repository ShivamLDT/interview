"""Pattern analyzer for discovering endpoints from example endpoints."""
import re
from typing import Dict, List, Optional, Any, Set
from urllib.parse import urlparse
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class EndpointPatternAnalyzer:
    """Analyzes example endpoints to extract patterns and generate variations."""
    
    def __init__(self, example_endpoints: List[str]):
        """Initialize pattern analyzer.
        
        Args:
            example_endpoints: List of example endpoint paths (e.g., ["/api/v1/users", "/api/v1/posts/1"]).
        """
        self.example_endpoints = example_endpoints
        self.patterns: Dict[str, Any] = {}
    
    def analyze_patterns(self) -> Dict[str, Any]:
        """Analyze example endpoints to extract patterns.
        
        Returns:
            Dictionary of extracted patterns.
        """
        if not self.example_endpoints:
            return {}
        
        patterns = {
            "base_paths": set(),
            "resource_names": set(),
            "id_patterns": [],
            "nested_patterns": [],
            "path_separators": set(),
            "version_patterns": set(),
        }
        
        for endpoint in self.example_endpoints:
            # Normalize path
            path = endpoint.strip()
            if not path.startswith("/"):
                path = f"/{path}"
            
            # Extract base path (everything before resource)
            base_path = self._extract_base_path(path)
            if base_path:
                patterns["base_paths"].add(base_path)
            
            # Extract resource names
            resources = self._extract_resources(path)
            patterns["resource_names"].update(resources)
            
            # Detect ID patterns
            id_pattern = self._detect_id_pattern(path)
            if id_pattern:
                patterns["id_patterns"].append(id_pattern)
            
            # Detect nested resources
            nested = self._detect_nested_resources(path)
            if nested:
                patterns["nested_patterns"].extend(nested)
            
            # Extract path structure
            parts = [p for p in path.split("/") if p]
            if len(parts) > 1:
                patterns["path_separators"].add("/".join(parts[:2]))
        
        # Convert sets to lists for JSON serialization
        self.patterns = {
            "base_paths": list(patterns["base_paths"]),
            "resource_names": list(patterns["resource_names"]),
            "id_patterns": list(set(patterns["id_patterns"])),
            "nested_patterns": list(set(patterns["nested_patterns"])),
            "version_patterns": list(patterns["version_patterns"]),
        }
        
        logger.info(f"Extracted patterns: {len(self.patterns['resource_names'])} resources, {len(self.patterns['base_paths'])} base paths")
        
        return self.patterns
    
    def _extract_base_path(self, path: str) -> Optional[str]:
        """Extract base path prefix.
        
        Args:
            path: Endpoint path.
            
        Returns:
            Base path if found, None otherwise.
        """
        # Common base paths
        base_patterns = [
            r"^(/api/v?\d*/?)",
            r"^(/v\d*/?)",
            r"^(/api/?)",
        ]
        
        for pattern in base_patterns:
            match = re.match(pattern, path)
            if match:
                return match.group(1).rstrip("/")
        
        # If no standard pattern, take first 2 segments
        parts = [p for p in path.split("/") if p]
        if len(parts) >= 2:
            return f"/{parts[0]}/{parts[1]}"
        elif len(parts) == 1:
            return f"/{parts[0]}"
        
        return None
    
    def _extract_resources(self, path: str) -> List[str]:
        """Extract resource names from path.
        
        Args:
            path: Endpoint path.
            
        Returns:
            List of resource names.
        """
        resources = []
        
        # Remove base path and IDs
        # /api/v1/users/123 -> users
        # /api/v1/users/123/posts -> users, posts
        
        # Remove common prefixes
        path_clean = re.sub(r"^/api/v?\d*/?", "", path)
        path_clean = path_clean.strip("/")
        
        if not path_clean:
            return resources
        
        # Split by /
        parts = path_clean.split("/")
        
        for part in parts:
            # Skip if it looks like an ID
            if not self._looks_like_id(part):
                # Remove plural/singular variations
                resource = part.rstrip("s")  # Simple: users -> user
                if resource and resource not in ["api", "v1", "v2"]:
                    resources.append(part)  # Keep original for now
        
        return resources
    
    def _looks_like_id(self, segment: str) -> bool:
        """Check if a path segment looks like an ID.
        
        Args:
            segment: Path segment.
            
        Returns:
            True if looks like ID, False otherwise.
        """
        # UUID pattern
        if re.match(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", segment, re.I):
            return True
        
        # Numeric ID
        if segment.isdigit():
            return True
        
        # Parameter patterns
        if segment.startswith(":") or segment.startswith("{") or segment.startswith("<"):
            return True
        
        return False
    
    def _detect_id_pattern(self, path: str) -> Optional[str]:
        """Detect ID pattern used in path.
        
        Args:
            path: Endpoint path.
            
        Returns:
            ID pattern if found, None otherwise.
        """
        # Look for numeric IDs
        if re.search(r"/\d+/", path):
            return "numeric"
        
        # Look for UUIDs
        if re.search(r"/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/", path, re.I):
            return "uuid"
        
        # Look for parameter patterns
        if re.search(r"/:\w+/", path):
            return "colon_param"  # :id
        if re.search(r"/\{\w+\}/", path):
            return "brace_param"  # {id}
        if re.search(r"/<\w+>/", path):
            return "angle_param"  # <id>
        
        return None
    
    def _detect_nested_resources(self, path: str) -> List[str]:
        """Detect nested resource patterns.
        
        Args:
            path: Endpoint path.
            
        Returns:
            List of nested patterns.
        """
        nested = []
        
        # Split path and look for resource/resource patterns
        parts = [p for p in path.split("/") if p and not self._looks_like_id(p)]
        
        if len(parts) >= 2:
            # Check if it's a nested pattern (not just base/resource)
            if parts[0] not in ["api", "v1", "v2"]:
                nested.append(f"/{parts[0]}/:id/{parts[1]}")
            elif len(parts) >= 3:
                nested.append(f"/{parts[1]}/:id/{parts[2]}")
        
        return nested
    
    def generate_endpoint_variations(self, max_variations: int = 100) -> List[str]:
        """Generate endpoint variations based on extracted patterns.
        
        Args:
            max_variations: Maximum number of variations to generate.
            
        Returns:
            List of generated endpoint paths.
        """
        if not self.patterns:
            self.analyze_patterns()
        
        variations = set()
        
        # Common resource names to try if we found some resources
        common_resources = [
            "users", "user", "posts", "post", "comments", "comment",
            "products", "product", "orders", "order", "items", "item",
            "categories", "category", "tags", "tag", "files", "file",
            "auth", "login", "logout", "register", "profile", "settings",
            "admin", "dashboard", "api", "health", "status",
        ]
        
        # Use discovered resources + common ones
        resources = list(self.patterns.get("resource_names", []))
        if not resources:
            # If no resources found, try to extract from example endpoints
            for endpoint in self.example_endpoints:
                # Extract potential resource names
                parts = [p for p in endpoint.split("/") if p and not self._looks_like_id(p)]
                for part in parts:
                    if part not in ["api", "v1", "v2", "v3"] and len(part) > 2:
                        # Clean up resource name
                        resource = part.split(".")[0]  # Handle "res.partner" -> "res"
                        if resource not in resources:
                            resources.append(resource)
            
            # If still no resources, use common ones
            if not resources:
                resources = common_resources[:10]
        else:
            # Add common resources that might be missing (but prioritize discovered ones)
            discovered_set = set(resources)
            additional = [r for r in common_resources if r not in discovered_set]
            resources.extend(additional[:5])  # Add only top 5 common ones
        
        # Generate variations for each base path
        base_paths = self.patterns.get("base_paths", [])
        if not base_paths:
            base_paths = ["/api", "/api/v1", "/v1"]  # Default base paths
        
        id_patterns = self.patterns.get("id_patterns", [])
        if not id_patterns:
            id_patterns = ["numeric"]  # Default to numeric IDs
        
        # Generate: base_path + resource
        for base_path in base_paths[:3]:  # Limit base paths
            for resource in resources[:20]:  # Limit resources
                # Simple resource endpoint
                variations.add(f"{base_path}/{resource}")
                variations.add(f"{base_path}/{resource}/")
                
                # Resource with ID
                for id_pattern in id_patterns[:2]:  # Limit ID patterns
                    if id_pattern == "numeric":
                        variations.add(f"{base_path}/{resource}/1")
                        variations.add(f"{base_path}/{resource}/123")
                    elif id_pattern == "colon_param":
                        variations.add(f"{base_path}/{resource}/:id")
                    elif id_pattern == "brace_param":
                        variations.add(f"{base_path}/{resource}/{{id}}")
                
                # Nested resources
                for nested_resource in resources[:5]:  # Limit nested
                    if nested_resource != resource:
                        variations.add(f"{base_path}/{resource}/1/{nested_resource}")
                        variations.add(f"{base_path}/{resource}/:id/{nested_resource}")
        
        # Add original example endpoints
        variations.update(self.example_endpoints)
        
        # Limit total variations
        variations_list = list(variations)[:max_variations]
        
        logger.info(f"Generated {len(variations_list)} endpoint variations from {len(self.example_endpoints)} examples")
        
        return variations_list
    
    def extract_http_methods(self, example_endpoints_with_methods: Optional[List[Dict[str, str]]] = None) -> List[str]:
        """Extract HTTP methods from example endpoints.
        
        Args:
            example_endpoints_with_methods: Optional list of dicts with 'method' and 'path' keys.
            
        Returns:
            List of HTTP methods found.
        """
        if not example_endpoints_with_methods:
            # Default methods if not specified
            return ["GET", "POST", "PUT", "DELETE", "PATCH"]
        
        methods = set()
        for endpoint_info in example_endpoints_with_methods:
            if isinstance(endpoint_info, dict):
                method = endpoint_info.get("method", "GET")
                methods.add(method.upper())
            elif isinstance(endpoint_info, str):
                # Try to parse "GET /api/users" format
                parts = endpoint_info.split()
                if len(parts) >= 2:
                    methods.add(parts[0].upper())
        
        return list(methods) if methods else ["GET", "POST", "PUT", "DELETE", "PATCH"]


class ExampleEndpointGenerator:
    """Generates endpoint discovery hints from example endpoints."""
    
    def __init__(self, example_endpoints: List[str]):
        """Initialize generator.
        
        Args:
            example_endpoints: List of example endpoint paths.
        """
        self.example_endpoints = example_endpoints
        self.analyzer = EndpointPatternAnalyzer(example_endpoints)
    
    def generate_discovery_hints(self) -> List[Dict[str, Any]]:
        """Generate discovery hints from example endpoints.
        
        Returns:
            List of endpoint hints for discovery.
        """
        hints = []
        
        try:
            # Analyze patterns
            patterns = self.analyzer.analyze_patterns()
            
            # Generate variations
            variations = self.analyzer.generate_endpoint_variations()
            
            # Ensure variations is a list (not None)
            if variations is None:
                logger.warning("generate_endpoint_variations returned None, using empty list")
                variations = []
            
            # Convert to discovery hints format
            for path in variations:
                # Extract likely methods based on path patterns
                methods = self._infer_methods(path)
                
                hints.append({
                    "path": path,
                    "methods": methods,
                    "source": "example_endpoints",
                    "confidence": "medium",
                })
        except Exception as e:
            logger.warning(f"Error generating discovery hints from example endpoints: {e}")
            # Return empty list on error
        
        return hints
    
    def _infer_methods(self, path: str) -> List[str]:
        """Infer likely HTTP methods for a path.
        
        Args:
            path: Endpoint path.
            
        Returns:
            List of likely HTTP methods.
        """
        methods = ["GET"]  # Always try GET
        
        # If path has ID, likely supports PUT, DELETE, PATCH
        if re.search(r"/\d+/", path) or re.search(r"/:\w+/", path) or re.search(r"/\{\w+\}/", path):
            methods.extend(["PUT", "DELETE", "PATCH"])
        
        # If path is a resource (not nested), likely supports POST
        parts = [p for p in path.split("/") if p and not p.startswith(":") and not p.startswith("{")]
        if len(parts) <= 3:  # Simple resource path
            methods.append("POST")
        
        return list(set(methods))  # Remove duplicates

