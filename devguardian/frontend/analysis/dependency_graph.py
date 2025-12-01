from pathlib import Path
from typing import Dict, List, Set, Optional
from collections import defaultdict
from devguardian.frontend.analysis.ast_parser import ASTParser
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class DependencyGraph:
    """Builds and manages component dependency graph."""
    
    def __init__(self):
        """Initialize dependency graph."""
        self.parser = ASTParser()
        self.graph: Dict[str, Set[str]] = defaultdict(set)  # component -> dependencies
        self.reverse_graph: Dict[str, Set[str]] = defaultdict(set)  # dependency -> dependents
        self.component_files: Dict[str, Path] = {}  # component -> file path
    
    async def build_graph(self, file_paths: List[Path]) -> None:
        """Build dependency graph from files.
        
        Args:
            file_paths: List of frontend files to analyze.
        """
        logger.info(f"Building dependency graph from {len(file_paths)} files")
        
        # Parse all files
        file_data = {}
        for file_path in file_paths:
            parsed = self.parser.parse_file(file_path)
            file_data[file_path] = parsed
            
            # Map components to files
            for component in parsed.get("components", []):
                self.component_files[component] = file_path
        
        # Build graph
        for file_path, data in file_data.items():
            components = data.get("components", [])
            imports = data.get("imports", [])
            
            for component in components:
                for imp in imports:
                    # Try to resolve import to component name
                    dep_component = self._resolve_import_to_component(imp, file_paths)
                    if dep_component:
                        self.graph[component].add(dep_component)
                        self.reverse_graph[dep_component].add(component)
        
        logger.info(f"Built graph with {len(self.graph)} components")
    
    def _resolve_import_to_component(self, import_info: Dict, file_paths: List[Path]) -> Optional[str]:
        """Resolve import path to component name.
        
        Args:
            import_info: Import information.
            file_paths: Available file paths.
            
        Returns:
            Component name if found, None otherwise.
        """
        import_path = import_info.get("path", "")
        if not import_path:
            return None
        
        # Try to find the imported file
        for file_path in file_paths:
            if import_path in str(file_path) or str(file_path).endswith(import_path.replace("./", "")):
                parsed = self.parser.parse_file(file_path)
                components = parsed.get("components", [])
                if components:
                    return components[0]  # Return first component
        
        return None
    
    def get_affected_components(self, changed_files: List[Path]) -> Set[str]:
        """Get components affected by changed files.
        
        Args:
            changed_files: List of changed file paths.
            
        Returns:
            Set of affected component names.
        """
        affected = set()
        
        for file_path in changed_files:
            parsed = self.parser.parse_file(file_path)
            components = parsed.get("components", [])
            
            for component in components:
                affected.add(component)
                # Add all dependents (components that import this)
                affected.update(self.reverse_graph.get(component, set()))
        
        return affected
    
    def get_component_dependencies(self, component: str) -> Set[str]:
        """Get dependencies of a component.
        
        Args:
            component: Component name.
            
        Returns:
            Set of dependency component names.
        """
        return self.graph.get(component, set())
    
    def get_component_dependents(self, component: str) -> Set[str]:
        """Get components that depend on this component.
        
        Args:
            component: Component name.
            
        Returns:
            Set of dependent component names.
        """
        return self.reverse_graph.get(component, set())

