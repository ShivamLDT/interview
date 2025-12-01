"""URL pattern converter for Django and other frameworks."""
import re
from typing import List, Optional


class URLPatternConverter:
    """Converts framework URL patterns to concrete HTTP paths for probing."""
    
    # Common ID values to try
    ID_VALUES = ["1", "123", "999"]
    
    def __init__(self):
        """Initialize pattern converter."""
        pass
    
    def convert_pattern_to_paths(self, pattern: str, max_variations: int = 5) -> List[str]:
        """Convert a URL pattern to concrete paths for HTTP probing.
        
        Args:
            pattern: URL pattern (e.g., "update/<int:pk>", "users/{id}", "/api/v1/posts").
            max_variations: Maximum number of path variations to generate.
            
        Returns:
            List of concrete paths to probe.
        """
        if not pattern:
            return []
        
        # Normalize: ensure starts with /
        # But don't add / if pattern starts with < (Django pattern at start)
        if not pattern.startswith("/") and not pattern.startswith("<"):
            pattern = f"/{pattern}"
        elif pattern.startswith("<") and not pattern.startswith("/"):
            # Pattern at start - this is unusual, but handle it
            pattern = f"/{pattern}"
        
        # If pattern has no parameters, return as-is
        if "<" not in pattern and "{" not in pattern and (":" not in pattern or pattern.startswith("http")):
            return [pattern]
        
        paths = []
        
        # Django patterns: <int:pk>, <str:slug>, <uuid:id>, etc.
        django_pattern = r'<(?P<type>\w+):(?P<name>\w+)>'
        django_matches = list(re.finditer(django_pattern, pattern))
        
        if django_matches:
            # Replace each Django parameter with concrete values
            for id_value in self.ID_VALUES[:max_variations]:
                converted = pattern
                # Replace in reverse order to maintain positions
                for match in reversed(django_matches):
                    param_type = match.group("type")
                    param_name = match.group("name")
                    
                    # Choose appropriate value based on type
                    if param_type == "int":
                        replacement = id_value
                    elif param_type == "uuid":
                        replacement = "123e4567-e89b-12d3-a456-426614174000"  # Sample UUID
                    elif param_type == "str":
                        replacement = "test"  # Sample string
                    elif param_type == "slug":
                        replacement = "test-slug"  # Sample slug
                    else:
                        replacement = id_value  # Default
                    
                    # Replace the entire match
                    converted = converted[:match.start()] + replacement + converted[match.end():]
                
                # Clean up any double slashes
                converted = re.sub(r'/+', '/', converted)
                # Ensure it starts with /
                if not converted.startswith("/"):
                    converted = f"/{converted}"
                # Validate: ensure no patterns remain
                if "<" not in converted and "{" not in converted:
                    paths.append(converted)
                else:
                    # If patterns remain, try harder to clean
                    converted = re.sub(r'<[^>]+>', '', converted)
                    converted = re.sub(r'\{[^}]+\}', '', converted)
                    converted = re.sub(r'/+', '/', converted)
                    if converted and converted != "/" and "<" not in converted:
                        paths.append(converted if converted.startswith("/") else f"/{converted}")
        
        # REST-style patterns: {id}, {pk}, {slug}
        rest_pattern = r'\{(\w+)\}'
        rest_matches = list(re.finditer(rest_pattern, pattern))
        
        if rest_matches and not django_matches:
            # Replace each REST parameter with concrete values
            for id_value in self.ID_VALUES[:max_variations]:
                converted = pattern
                # Replace in reverse order
                for match in reversed(rest_matches):
                    param_name = match.group(1)
                    converted = converted[:match.start()] + id_value + converted[match.end():]
                # Clean up
                converted = re.sub(r'/+', '/', converted)
                if not converted.startswith("/"):
                    converted = f"/{converted}"
                paths.append(converted)
        
        # Express-style patterns: :id, :pk, :slug (but not http://)
        express_pattern = r':(\w+)'
        express_matches = list(re.finditer(express_pattern, pattern))
        
        if express_matches and not django_matches and not rest_matches:
            # Filter out http:// patterns
            express_matches = [m for m in express_matches if not pattern[max(0, m.start()-5):m.start()].endswith("http")]
            
            if express_matches:
                # Replace each Express parameter with concrete values
                for id_value in self.ID_VALUES[:max_variations]:
                    converted = pattern
                    # Replace in reverse order
                    for match in reversed(express_matches):
                        param_name = match.group(1)
                        converted = converted[:match.start()] + id_value + converted[match.end():]
                    # Clean up
                    converted = re.sub(r'/+', '/', converted)
                    if not converted.startswith("/"):
                        converted = f"/{converted}"
                    paths.append(converted)
        
        # If no patterns matched but pattern looks suspicious, try to clean it
        if not paths and ("<" in pattern or "{" in pattern or (":" in pattern and not pattern.startswith("http"))):
            # Try to extract base path and add ID
            base_path = re.sub(r'<[^>]+>', '', pattern)  # Remove Django patterns
            base_path = re.sub(r'\{[^}]+\}', '', base_path)  # Remove REST patterns
            base_path = re.sub(r':\w+', '', base_path)  # Remove Express patterns
            base_path = re.sub(r'/+', '/', base_path)  # Clean up slashes
            base_path = base_path.rstrip("/")
            if base_path and base_path != "/":
                paths.append(f"{base_path}/1")
                paths.append(f"{base_path}/123")
            elif base_path == "/":
                paths.append("/")
        
        # If still no paths or paths are invalid, try to fix malformed patterns
        if not paths or any("<" in p or "{" in p for p in paths):
            # Last resort: try to extract any valid path segments
            # Remove all pattern syntax
            cleaned = re.sub(r'<[^>]+>', '', pattern)
            cleaned = re.sub(r'\{[^}]+\}', '', cleaned)
            cleaned = re.sub(r':\w+', '', cleaned)
            cleaned = re.sub(r'/+', '/', cleaned)
            if cleaned and cleaned != "/":
                # Try adding an ID
                paths = [f"{cleaned}/1", f"{cleaned}/123"]
            elif cleaned == "/":
                paths = ["/"]
        
        # Remove duplicates and invalid paths (those still containing patterns)
        valid_paths = [p for p in paths if "<" not in p and "{" not in p and (not ":" in p or p.startswith("http"))]
        if not valid_paths:
            # If all paths are invalid, return empty (don't probe malformed paths)
            return []
        
        # Limit and return
        return list(set(valid_paths))[:max_variations]
    
    def is_pattern(self, path: str) -> bool:
        """Check if a path contains URL pattern syntax.
        
        Args:
            path: Path to check.
            
        Returns:
            True if path contains pattern syntax, False otherwise.
        """
        return bool(
            "<" in path and ">" in path or  # Django: <int:pk>
            "{" in path and "}" in path or  # REST: {id}
            (":" in path and not path.startswith("http"))  # Express: :id (but not http://)
        )
    
    def extract_base_path(self, pattern: str) -> str:
        """Extract base path from pattern (remove parameters).
        
        Args:
            pattern: URL pattern.
            
        Returns:
            Base path without parameters.
        """
        # Remove Django patterns
        base = re.sub(r'<[^>]+>', '', pattern)
        # Remove REST patterns
        base = re.sub(r'\{[^}]+\}', '', base)
        # Remove Express patterns
        base = re.sub(r':\w+', '', base)
        # Clean up
        base = re.sub(r'/+', '/', base)
        return base.rstrip("/") or "/"

