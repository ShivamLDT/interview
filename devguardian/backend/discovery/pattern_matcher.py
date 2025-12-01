"""Pattern matcher for endpoint discovery."""
import re
from typing import List, Set, Optional
from urllib.parse import urlparse, urljoin


class PatternMatcher:
    """Matches and expands URL patterns for endpoint discovery."""
    
    # Common REST patterns
    REST_PATTERNS = [
        r"/{resource}",
        r"/{resource}/{id}",
        r"/{resource}/{id}/{subresource}",
        r"/api/v{version}/{resource}",
        r"/api/v{version}/{resource}/{id}",
    ]
    
    def __init__(self):
        """Initialize pattern matcher."""
        pass
    
    def expand_pattern(self, pattern: str, resources: Optional[List[str]] = None) -> List[str]:
        """Expand a pattern into concrete paths.
        
        Args:
            pattern: Pattern string (e.g., "/api/*", "/v1/{resource}").
            resources: Optional list of resource names to use.
            
        Returns:
            List of expanded paths.
        """
        if resources is None:
            resources = [
                "users", "user", "items", "item", "products", "product",
                "orders", "order", "posts", "post", "comments", "comment",
                "auth", "login", "logout", "register", "profile", "settings",
                "categories", "category", "tags", "tag", "files", "file",
            ]
        
        paths = []
        
        # Handle wildcard patterns
        if "*" in pattern:
            base = pattern.replace("*", "")
            # If base is empty or just "/", it's root-level
            if base == "" or base == "/":
                for resource in resources:
                    paths.append(f"/{resource}")
                    paths.append(f"/{resource}/1")
            else:
                for resource in resources:
                    paths.append(f"{base}{resource}")
                    paths.append(f"{base}{resource}/1")
                    paths.append(f"{base}{resource}/1/items")
        # Handle placeholder patterns
        elif "{resource}" in pattern:
            for resource in resources:
                expanded = pattern.replace("{resource}", resource)
                # Replace other placeholders
                expanded = expanded.replace("{id}", "1")
                expanded = expanded.replace("{version}", "1")
                expanded = expanded.replace("{subresource}", "items")
                paths.append(expanded)
        # Handle regex patterns
        elif pattern.startswith("^") or "(" in pattern:
            # Simple regex to path conversion (limited)
            for resource in resources:
                # Try to extract base path
                base = pattern.split("(")[0] if "(" in pattern else pattern
                paths.append(f"{base}{resource}")
        else:
            # Literal path
            paths.append(pattern)
        
        return list(set(paths))  # Remove duplicates
    
    def match_pattern(self, path: str, pattern: str) -> bool:
        """Check if a path matches a pattern.
        
        Args:
            path: Path to check.
            pattern: Pattern to match against.
            
        Returns:
            True if path matches pattern.
        """
        # Convert pattern to regex
        regex_pattern = pattern
        
        # Replace wildcards
        regex_pattern = regex_pattern.replace("*", ".*")
        regex_pattern = regex_pattern.replace("{id}", r"\d+")
        regex_pattern = regex_pattern.replace("{resource}", r"\w+")
        regex_pattern = regex_pattern.replace("{version}", r"\d+")
        regex_pattern = regex_pattern.replace("{subresource}", r"\w+")
        
        # Anchor pattern
        if not regex_pattern.startswith("^"):
            regex_pattern = "^" + regex_pattern
        if not regex_pattern.endswith("$"):
            regex_pattern = regex_pattern + "$"
        
        try:
            return bool(re.match(regex_pattern, path))
        except re.error:
            return False
    
    def extract_resources_from_path(self, path: str) -> List[str]:
        """Extract potential resource names from a path.
        
        Args:
            path: URL path.
            
        Returns:
            List of potential resource names.
        """
        parts = [p for p in path.split("/") if p and not p.isdigit()]
        return parts
    
    def suggest_patterns(self, known_paths: List[str]) -> List[str]:
        """Suggest patterns based on known paths.
        
        Args:
            known_paths: List of known API paths.
            
        Returns:
            List of suggested patterns.
        """
        patterns = set()
        
        for path in known_paths:
            # Extract base pattern
            parts = path.split("/")
            
            # Replace IDs with placeholders
            pattern_parts = []
            for part in parts:
                if part.isdigit():
                    pattern_parts.append("{id}")
                elif part:
                    pattern_parts.append(part)
            
            if pattern_parts:
                pattern = "/" + "/".join(pattern_parts)
                patterns.add(pattern)
            
            # Also suggest wildcard version
            if len(parts) > 1:
                base = "/" + "/".join(parts[:-1])
                patterns.add(f"{base}/*")
        
        return sorted(list(patterns))

