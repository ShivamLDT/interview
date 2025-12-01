"""Dependency graph builder for backend API endpoints."""
from typing import Dict, List, Set, Optional, Tuple, Any
from collections import defaultdict, deque
from dataclasses import dataclass
from devguardian.database.models import Endpoint
from devguardian.utils.logger import get_logger
from pathlib import Path

logger = get_logger(__name__)


@dataclass
class EndpointNode:
    """Represents an endpoint in the dependency graph."""
    method: str
    path: str
    full_url: str
    endpoint_id: Optional[int] = None
    folder: Optional[str] = None  # App/folder name
    dependencies: Set[str] = None  # Set of (method, path) tuples
    dependents: Set[str] = None  # Set of (method, path) tuples
    auth_required: bool = False
    creates_resource: bool = False  # Does this endpoint create a resource?
    resource_type: Optional[str] = None  # Type of resource (e.g., "user", "post")
    handler_info: Optional[Dict[str, Any]] = None  # Handler function/class information
    
    def __post_init__(self):
        if self.dependencies is None:
            self.dependencies = set()
        if self.dependents is None:
            self.dependents = set()
        if self.handler_info is None:
            self.handler_info = {}
    
    def __hash__(self):
        return hash((self.method, self.path))
    
    def __eq__(self, other):
        if not isinstance(other, EndpointNode):
            return False
        return self.method == other.method and self.path == other.path
    
    @property
    def key(self) -> Tuple[str, str]:
        """Get unique key for this endpoint."""
        return (self.method, self.path)


class EndpointDependencyGraph:
    """Builds and manages dependency graph for API endpoints and entire codebase structure."""
    
    def __init__(self):
        """Initialize dependency graph."""
        self.nodes: Dict[Tuple[str, str], EndpointNode] = {}
        self.folder_graphs: Dict[str, Dict[Tuple[str, str], EndpointNode]] = defaultdict(dict)
        self.reverse_dependencies: Dict[Tuple[str, str], Set[Tuple[str, str]]] = defaultdict(set)
        # Store full codebase structure (controllers, models, services)
        self.code_structure: Dict[str, Dict[str, Any]] = {}  # key: "controller|file_path|class_name" -> chunk info
    
    def add_endpoint(
        self,
        method: str,
        path: str,
        full_url: str,
        endpoint_id: Optional[int] = None,
        folder: Optional[str] = None,
        auth_required: bool = False,
        creates_resource: bool = False,
        resource_type: Optional[str] = None,
    ) -> EndpointNode:
        """Add an endpoint to the graph.
        
        Args:
            method: HTTP method.
            path: Endpoint path.
            full_url: Full URL.
            endpoint_id: Optional endpoint ID from database.
            folder: Optional folder/app name.
            auth_required: Whether authentication is required.
            creates_resource: Whether this endpoint creates a resource.
            resource_type: Type of resource created.
            
        Returns:
            EndpointNode instance.
        """
        key = (method, path)
        
        if key not in self.nodes:
            node = EndpointNode(
                method=method,
                path=path,
                full_url=full_url,
                endpoint_id=endpoint_id,
                folder=folder,
                auth_required=auth_required,
                creates_resource=creates_resource,
                resource_type=resource_type,
            )
            self.nodes[key] = node
            
            # Add to folder-specific graph
            if folder:
                self.folder_graphs[folder][key] = node
        
        return self.nodes[key]
    
    def add_dependency(
        self,
        endpoint_key: Tuple[str, str],
        dependency_key: Tuple[str, str],
    ) -> None:
        """Add a dependency between endpoints.
        
        Args:
            endpoint_key: (method, path) of dependent endpoint.
            dependency_key: (method, path) of dependency endpoint.
        """
        if endpoint_key not in self.nodes:
            logger.warning(f"Endpoint {endpoint_key} not in graph, cannot add dependency")
            return
        
        if dependency_key not in self.nodes:
            logger.warning(f"Dependency {dependency_key} not in graph, cannot add dependency")
            return
        
        # Add dependency
        self.nodes[endpoint_key].dependencies.add(dependency_key)
        
        # Add reverse dependency
        self.reverse_dependencies[dependency_key].add(endpoint_key)
        self.nodes[dependency_key].dependents.add(endpoint_key)
    
    def build_from_codebase(
        self,
        route_chunks: List[Any],  # List of RouteChunk from codebase_chunker
        code_chunks: Optional[List[Any]] = None,  # List of CodeChunk for full codebase structure
        base_url: str = "",
        project_root: Optional[Path] = None,
    ) -> None:
        """Build dependency graph from codebase by analyzing code structure and relationships.
        
        This method:
        1. Maps endpoints to their handler functions/classes by analyzing code
        2. Builds relationships using imports and function calls
        3. Understands architecture regardless of file naming conventions
        
        Args:
            route_chunks: List of RouteChunk objects from codebase analysis.
            code_chunks: Optional list of CodeChunk objects for full codebase structure.
            base_url: Base URL for constructing full URLs.
        """
        logger.info(f"Building dependency graph from codebase (routes: {len(route_chunks)}, code: {len(code_chunks) if code_chunks else 0})")
        
        # Build handler mapping: endpoint -> handler function/class
        handler_mapping: Dict[Tuple[str, str], Dict[str, Any]] = {}
        
        # First pass: analyze route chunks to map endpoints to handlers
        processed_count = 0
        error_count = 0
        for chunk in route_chunks:
            try:
                # Extract handler name from route chunk
                handler_name = getattr(chunk, 'handler_name', None)
                if not handler_name and hasattr(chunk, 'code_content'):
                    # Try to extract handler from code content
                    handler_name = self._extract_handler_from_route_code(chunk.code_content)
                
                # Get route path and method
                route_path = getattr(chunk, 'route_path', None) or ""
                http_method = getattr(chunk, 'http_method', 'GET') or 'GET'
                
                # Skip if no route path
                if not route_path:
                    continue
                
                # Normalize path
                if route_path and not route_path.startswith("/"):
                    route_path = f"/{route_path}"
                
                # For Django, ensure trailing slashes for non-root paths (to avoid APPEND_SLASH issues)
                # Only add trailing slash if path doesn't already have one and is not root
                # Skip if path contains URL patterns (they'll be converted later)
                # Check if this is Django from the chunk's framework attribute
                framework_value = getattr(chunk, 'framework', '') if hasattr(chunk, 'framework') else ''
                # Handle case where framework might be a FrameworkConfig object instead of string
                framework = ''
                if framework_value:
                    if hasattr(framework_value, 'framework'):
                        framework = str(framework_value.framework).lower() if framework_value.framework else ''
                    elif isinstance(framework_value, str):
                        framework = framework_value.lower()
                    else:
                        framework = str(framework_value).lower()
                
                if framework == 'django' and route_path != "/" and not route_path.endswith("/") and "<" not in route_path and "{" not in route_path:
                    # Add trailing slash for Django paths to avoid APPEND_SLASH redirect issues
                    route_path = f"{route_path}/"
                
                # Handle multiple methods
                methods = [m.strip().upper() for m in http_method.split(",")] if http_method else ["GET"]
                
                # Extract folder/app from file path (use actual path structure)
                folder = None
                handler_file = None
                if hasattr(chunk, 'file_path'):
                    try:
                        file_path = Path(chunk.file_path)
                        
                        # Get relative path from project root if provided
                        if project_root:
                            try:
                                handler_file = str(file_path.relative_to(project_root))
                            except:
                                handler_file = str(file_path)
                        else:
                            handler_file = str(file_path)
                        
                        # Extract meaningful folder name from path structure
                        parts = [p for p in file_path.parts if p not in ['', '.']]
                        if len(parts) >= 2:
                            # Use directory structure, not file name
                            folder = parts[-2] if parts[-2] not in ['src', 'app', 'apps', 'lib'] else (parts[-3] if len(parts) >= 3 else None)
                    except Exception as e:
                        logger.debug(f"Error extracting folder from file path: {e}")
                
                # Create full URL (convert patterns to concrete paths for full_url)
                # Keep original pattern in path, but use concrete path for full_url
                concrete_path = route_path
                if "<" in route_path or "{" in route_path:
                    # For patterns, create a placeholder URL (actual probing will use concrete paths)
                    import re
                    # Replace Django patterns: <int:pk> -> 1
                    concrete_path = re.sub(r'<[^>]+>', '1', route_path)
                    # Replace REST patterns: {id} -> 1
                    concrete_path = re.sub(r'\{[^}]+\}', '1', concrete_path)
                
                full_url = f"{base_url.rstrip('/')}{concrete_path}" if base_url else concrete_path
                
                # Add endpoint for each method and map to handler
                for method in methods:
                    if method in ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]:
                        key = (method, route_path)
                        
                        # Detect if this creates a resource
                        creates_resource = method in ["POST", "PUT"]
                        
                        # Detect resource type from path
                        resource_type = self._extract_resource_type(route_path)
                        
                        # Detect auth requirement from code content
                        auth_required = False
                        if hasattr(chunk, 'code_content'):
                            try:
                                code_lower = chunk.code_content.lower()
                                auth_required = any(keyword in code_lower for keyword in [
                                    "@login_required", "@require_auth", "@authenticated",
                                    "is_authenticated", "authentication_required", "permission_required"
                                ])
                            except:
                                pass
                        
                        self.add_endpoint(
                            method=method,
                            path=route_path,
                            full_url=full_url,
                            folder=folder,
                            auth_required=auth_required,
                            creates_resource=creates_resource,
                            resource_type=resource_type,
                        )
                        processed_count += 1
                        
                        # Map endpoint to handler
                        handler_mapping[key] = {
                            "handler_name": handler_name,
                            "handler_file": handler_file,
                            "route_file": handler_file,
                            "line_start": getattr(chunk, 'line_start', 0),
                            "line_end": getattr(chunk, 'line_end', 0),
                        }
            except Exception as e:
                error_count += 1
                logger.debug(f"Error processing route chunk: {e}", exc_info=True)
                continue
        
        logger.info(f"Processed {processed_count} endpoints from {len(route_chunks)} route chunks (errors: {error_count})")
        
        # Second pass: store full codebase structure (controllers, models, services)
        if code_chunks:
            try:
                self._store_codebase_structure(code_chunks, project_root)
                # Build relationships between endpoints and code
                self._build_code_relationships(route_chunks, code_chunks, handler_mapping)
            except Exception as e:
                logger.warning(f"Error storing codebase structure: {e}", exc_info=True)
        
        # Third pass: detect dependencies from code structure and relationships
        try:
            self._detect_dependencies_from_code(handler_mapping, code_chunks or [])
        except Exception as e:
            logger.warning(f"Error detecting dependencies from code: {e}", exc_info=True)
        
        # Always detect basic dependencies even if code analysis fails
        try:
            self._detect_dependencies()
        except Exception as e:
            logger.warning(f"Error detecting basic dependencies: {e}", exc_info=True)
        
        logger.info(f"Built dependency graph from codebase: {len(self.nodes)} endpoints, {len(self.code_structure)} code components, {len(self.folder_graphs)} folders")
        logger.info(f"Mapped {len(handler_mapping)} endpoints to their handler functions/classes")
    
    def _extract_handler_from_route_code(self, code: str) -> Optional[str]:
        """Extract handler function/class name from route definition code."""
        import re
        
        # Django: path('route', views.function_name)
        match = re.search(r'views\.(\w+)', code)
        if match:
            return match.group(1)
        
        # Flask/FastAPI: @app.route('/path', handler_function)
        match = re.search(r'def\s+(\w+)\s*\(', code)
        if match:
            return match.group(1)
        
        # Express: app.get('/path', handler_function)
        match = re.search(r'(?:app|router)\.\w+\s*\([^,]+,\s*(\w+)', code)
        if match:
            return match.group(1)
        
        return None
    
    def _store_codebase_structure(
        self,
        code_chunks: List[Any],
        project_root: Optional[Path] = None,
    ) -> None:
        """Store full codebase structure (controllers, models, services) in the graph.
        
        This stores all code components (not just endpoints) for navigation and understanding.
        """
        logger.info(f"Storing {len(code_chunks)} code structure chunks (controllers, models, services)...")
        
        for chunk in code_chunks:
            file_path = getattr(chunk, 'file_path', None)
            if not file_path:
                continue
            
            # Get relative path
            if project_root:
                try:
                    rel_path = str(Path(file_path).relative_to(project_root))
                except:
                    rel_path = str(file_path)
            else:
                rel_path = str(file_path)
            
            chunk_type = getattr(chunk, 'chunk_type', 'code')
            class_name = getattr(chunk, 'class_name', None)
            function_name = getattr(chunk, 'function_name', None)
            
            # Create unique key for this code component
            if class_name:
                key = f"{chunk_type}|{rel_path}|{class_name}"
            elif function_name:
                key = f"{chunk_type}|{rel_path}|{function_name}"
            else:
                key = f"{chunk_type}|{rel_path}|unknown"
            
            # Store code component information
            self.code_structure[key] = {
                "chunk_type": chunk_type,
                "file_path": rel_path,
                "class_name": class_name,
                "function_name": function_name,
                "imports": getattr(chunk, 'imports', []),
                "line_start": getattr(chunk, 'line_start', 0),
                "line_end": getattr(chunk, 'line_end', 0),
                "metadata": getattr(chunk, 'metadata', {}),
            }
        
        logger.info(f"Stored {len(self.code_structure)} code components in dependency graph")
    
    def _build_code_relationships(
        self,
        route_chunks: List[Any],
        code_chunks: List[Any],
        handler_mapping: Dict[Tuple[str, str], Dict[str, Any]],
    ) -> None:
        """Build relationships between endpoints and code by analyzing imports and function calls."""
        # Map handler names to code chunks
        handler_to_chunk: Dict[str, Any] = {}
        
        for chunk in code_chunks:
            if hasattr(chunk, 'function_name') and chunk.function_name:
                handler_to_chunk[chunk.function_name] = chunk
            if hasattr(chunk, 'class_name') and chunk.class_name:
                handler_to_chunk[chunk.class_name] = chunk
        
        # Connect endpoints to their handlers
        for (method, path), handler_info in handler_mapping.items():
            handler_name = handler_info.get("handler_name")
            if handler_name and handler_name in handler_to_chunk:
                handler_chunk = handler_to_chunk[handler_name]
                # Store handler information in endpoint metadata
                if (method, path) in self.nodes:
                    node = self.nodes[(method, path)]
                    if not hasattr(node, 'handler_info'):
                        node.handler_info = {}
                    node.handler_info = {
                        "handler_name": handler_name,
                        "handler_file": handler_info.get("handler_file"),
                        "handler_imports": getattr(handler_chunk, 'imports', []),
                        "handler_calls": handler_chunk.metadata.get("function_calls", []) if hasattr(handler_chunk, 'metadata') else [],
                    }
    
    def _detect_dependencies_from_code(
        self,
        handler_mapping: Dict[Tuple[str, str], Dict[str, Any]],
        code_chunks: List[Any],
    ) -> None:
        """Detect dependencies by analyzing code relationships (imports, function calls)."""
        logger.info("Detecting dependencies from code structure...")
        
        # Build import graph
        import_graph: Dict[str, List[str]] = {}  # module -> [imported modules]
        
        for chunk in code_chunks:
            if hasattr(chunk, 'imports') and chunk.imports:
                file_path = str(getattr(chunk, 'file_path', ''))
                import_graph[file_path] = chunk.imports
        
        # Analyze endpoint dependencies based on handler relationships
        for (method, path), handler_info in handler_mapping.items():
            if (method, path) not in self.nodes:
                continue
            
            node = self.nodes[(method, path)]
            handler_file = handler_info.get("handler_file")
            
            if handler_file and handler_file in import_graph:
                # Find endpoints that use imported modules
                imports = import_graph[handler_file]
                for other_node in self.nodes.values():
                    other_file = getattr(other_node, 'handler_info', {}).get("handler_file") if hasattr(other_node, 'handler_info') else None
                    if other_file and other_file in imports:
                        # This endpoint depends on the imported endpoint
                        self.add_dependency(node.key, other_node.key)
    
    def build_from_endpoints(
        self,
        endpoints: List[Endpoint],
        folder_mapping: Optional[Dict[str, str]] = None,
    ) -> None:
        """Build dependency graph from endpoint list.
        
        Args:
            endpoints: List of Endpoint objects.
            folder_mapping: Optional mapping of endpoint IDs to folder names.
        """
        logger.info(f"Building dependency graph from {len(endpoints)} endpoints")
        
        # First pass: add all endpoints
        for endpoint in endpoints:
            folder = None
            if folder_mapping and endpoint.id:
                folder = folder_mapping.get(endpoint.id)
            
            # Extract folder from path if not provided (e.g., /api/users -> "api")
            if not folder and endpoint.path:
                path_parts = [p for p in endpoint.path.split("/") if p]
                if len(path_parts) > 0:
                    # Use first non-empty part as folder (e.g., "api", "v1")
                    folder = path_parts[0] if path_parts[0] not in ["api", "v1", "v2"] else (path_parts[1] if len(path_parts) > 1 else None)
            
            self.add_endpoint(
                method=endpoint.method,
                path=endpoint.path,
                full_url=endpoint.full_url,
                endpoint_id=endpoint.id,
                folder=folder,
                auth_required=endpoint.response_schema and endpoint.response_schema.get("auth_required", False),
            )
        
        # Second pass: detect dependencies
        self._detect_dependencies()
        
        logger.info(f"Built dependency graph with {len(self.nodes)} nodes")
        logger.info(f"Graph spans {len(self.folder_graphs)} folders/apps")
    
    def _detect_dependencies(self) -> None:
        """Detect dependencies between endpoints."""
        logger.info("Detecting endpoint dependencies...")
        
        # Group endpoints by path pattern
        path_patterns: Dict[str, List[EndpointNode]] = defaultdict(list)
        for node in self.nodes.values():
            # Extract base path (remove parameters)
            base_path = self._extract_base_path(node.path)
            path_patterns[base_path].append(node)
        
        # Detect common dependency patterns
        for node in self.nodes.values():
            # 1. Authentication dependencies
            if node.auth_required:
                # Find login/auth endpoints
                login_endpoints = [
                    (m, p) for (m, p), n in self.nodes.items()
                    if any(keyword in p.lower() for keyword in ["login", "auth", "signin", "authenticate"])
                    and m == "POST"
                ]
                for login_key in login_endpoints:
                    if login_key in self.nodes:
                        self.add_dependency(node.key, login_key)
            
            # 2. Resource dependencies (GET /users/{id} depends on POST /users)
            if node.method == "GET" and "{" in node.path:
                # Extract resource type from path
                resource_type = self._extract_resource_type(node.path)
                if resource_type:
                    # Find creation endpoint for this resource
                    create_endpoints = [
                        (m, p) for (m, p), n in self.nodes.items()
                        if m == "POST" and resource_type in p.lower()
                    ]
                    for create_key in create_endpoints:
                        if create_key in self.nodes:
                            self.add_dependency(node.key, create_key)
            
            # 3. Update/Delete dependencies (PUT/DELETE /users/{id} depends on POST /users)
            if node.method in ["PUT", "PATCH", "DELETE"] and "{" in node.path:
                resource_type = self._extract_resource_type(node.path)
                if resource_type:
                    # Depend on creation endpoint
                    create_endpoints = [
                        (m, p) for (m, p), n in self.nodes.items()
                        if m == "POST" and resource_type in p.lower()
                    ]
                    for create_key in create_endpoints:
                        if create_key in self.nodes:
                            self.add_dependency(node.key, create_key)
            
            # 4. Path-based dependencies (nested resources)
            if "/" in node.path and node.path.count("/") > 2:
                # Check if this is a nested resource (e.g., /users/{id}/posts)
                parts = [p for p in node.path.split("/") if p and "{" not in p]
                if len(parts) >= 2:
                    # Parent resource is the first part
                    parent_resource = parts[0]
                    # Find parent creation endpoint
                    parent_endpoints = [
                        (m, p) for (m, p), n in self.nodes.items()
                        if m == "POST" and parent_resource in p.lower()
                    ]
                    for parent_key in parent_endpoints:
                        if parent_key in self.nodes:
                            self.add_dependency(node.key, parent_key)
        
        logger.info(f"Detected dependencies for {len([n for n in self.nodes.values() if n.dependencies])} endpoints")
    
    def _extract_base_path(self, path: str) -> str:
        """Extract base path from endpoint path (remove parameters).
        
        Args:
            path: Endpoint path.
            
        Returns:
            Base path without parameters.
        """
        # Remove path parameters like {id}, <int:pk>, etc.
        import re
        # Remove Django-style: <int:pk>, <str:slug>
        path = re.sub(r'<[^>]+>', '', path)
        # Remove REST-style: {id}, {pk}
        path = re.sub(r'\{[^}]+\}', '', path)
        # Clean up double slashes
        path = re.sub(r'/+', '/', path)
        return path.rstrip("/") or "/"
    
    def _extract_resource_type(self, path: str) -> Optional[str]:
        """Extract resource type from path.
        
        Args:
            path: Endpoint path.
            
        Returns:
            Resource type if found, None otherwise.
        """
        # Extract resource from paths like /users/{id}, /api/posts/{pk}
        parts = [p for p in path.split("/") if p and "{" not in p and "<" not in p]
        
        # Common resource patterns
        resource_keywords = ["user", "post", "comment", "article", "product", "order", "item"]
        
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
    
    def get_execution_order(self, folder: Optional[str] = None) -> List[Tuple[str, str]]:
        """Get topological sort of endpoints for test execution.
        
        Args:
            folder: Optional folder to get order for. If None, returns global order.
            
        Returns:
            List of (method, path) tuples in execution order.
        """
        # Get nodes to process
        if folder and folder in self.folder_graphs:
            nodes_to_process = list(self.folder_graphs[folder].values())
        else:
            nodes_to_process = list(self.nodes.values())
        
        # Topological sort using Kahn's algorithm
        in_degree: Dict[Tuple[str, str], int] = {}
        for node in nodes_to_process:
            in_degree[node.key] = len(node.dependencies)
        
        # Queue of nodes with no dependencies
        queue = deque([node.key for node in nodes_to_process if in_degree[node.key] == 0])
        result = []
        
        while queue:
            node_key = queue.popleft()
            result.append(node_key)
            
            # Reduce in-degree of dependents
            for dependent_key in self.reverse_dependencies.get(node_key, []):
                if dependent_key in in_degree:
                    in_degree[dependent_key] -= 1
                    if in_degree[dependent_key] == 0:
                        queue.append(dependent_key)
        
        # Add any remaining nodes (cycles)
        remaining = [node.key for node in nodes_to_process if node.key not in result]
        result.extend(remaining)
        
        return result
    
    def get_dependents(self, method: str, path: str) -> List[Tuple[str, str]]:
        """Get all endpoints that depend on the given endpoint.
        
        Args:
            method: HTTP method.
            path: Endpoint path.
            
        Returns:
            List of (method, path) tuples that depend on this endpoint.
        """
        key = (method, path)
        if key not in self.nodes:
            return []
        
        return list(self.nodes[key].dependents)
    
    def get_dependencies(self, method: str, path: str) -> List[Tuple[str, str]]:
        """Get all endpoints that the given endpoint depends on.
        
        Args:
            method: HTTP method.
            path: Endpoint path.
            
        Returns:
            List of (method, path) tuples that this endpoint depends on.
        """
        key = (method, path)
        if key not in self.nodes:
            return []
        
        return list(self.nodes[key].dependencies)
    
    def has_dependencies(self, method: str, path: str) -> bool:
        """Check if endpoint has dependencies.
        
        Args:
            method: HTTP method.
            path: Endpoint path.
            
        Returns:
            True if endpoint has dependencies, False otherwise.
        """
        key = (method, path)
        if key not in self.nodes:
            return False
        
        return len(self.nodes[key].dependencies) > 0
    
    def get_folder_graph(self, folder: str) -> Dict[Tuple[str, str], EndpointNode]:
        """Get dependency graph for a specific folder/app.
        
        Args:
            folder: Folder/app name.
            
        Returns:
            Dictionary of endpoint nodes for this folder.
        """
        return self.folder_graphs.get(folder, {})
    
    def get_folders(self) -> List[str]:
        """Get list of all folders/apps in the graph.
        
        Returns:
            List of folder names.
        """
        return list(self.folder_graphs.keys())
    
    def get_statistics(self) -> Dict[str, any]:
        """Get statistics about the dependency graph.
        
        Returns:
            Dictionary with graph statistics.
        """
        total_nodes = len(self.nodes)
        nodes_with_deps = len([n for n in self.nodes.values() if n.dependencies])
        nodes_with_dependents = len([n for n in self.nodes.values() if n.dependents])
        
        return {
            "total_endpoints": total_nodes,
            "endpoints_with_dependencies": nodes_with_deps,
            "endpoints_with_dependents": nodes_with_dependents,
            "total_folders": len(self.folder_graphs),
            "folders": list(self.folder_graphs.keys()),
        }
    
    def save_to_file(self, file_path: Path) -> None:
        """Save dependency graph to JSON file.
        
        Args:
            file_path: Path to save the graph.
        """
        import json
        
        graph_data = {
            "nodes": {},  # Endpoints
            "code_structure": {},  # Controllers, models, services
            "reverse_dependencies": {},
            "folder_graphs": {},
        }
        
        # Serialize codebase structure (controllers, models, services)
        graph_data["code_structure"] = self.code_structure
        
        # Serialize nodes (endpoints)
        for key, node in self.nodes.items():
            node_data = {
                "method": node.method,
                "path": node.path,
                "full_url": node.full_url,
                "endpoint_id": node.endpoint_id,
                "folder": node.folder,
                "auth_required": node.auth_required,
                "creates_resource": node.creates_resource,
                "resource_type": node.resource_type,
                "dependencies": [f"{d[0]}|{d[1]}" for d in node.dependencies],
                "dependents": [f"{d[0]}|{d[1]}" for d in node.dependents],
            }
            # Include handler info if available
            if node.handler_info:
                node_data["handler_info"] = node.handler_info
            graph_data["nodes"][f"{key[0]}|{key[1]}"] = node_data
        
        # Serialize reverse dependencies
        for key, deps in self.reverse_dependencies.items():
            graph_data["reverse_dependencies"][f"{key[0]}|{key[1]}"] = [
                f"{d[0]}|{d[1]}" for d in deps
            ]
        
        # Serialize folder graphs
        for folder, folder_nodes in self.folder_graphs.items():
            graph_data["folder_graphs"][folder] = {
                f"{key[0]}|{key[1]}": {
                    "method": node.method,
                    "path": node.path,
                }
                for key, node in folder_nodes.items()
            }
        
        file_path.parent.mkdir(parents=True, exist_ok=True)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(graph_data, f, indent=2)
        
        logger.info(f"Saved dependency graph to {file_path}")
    
    @classmethod
    def load_from_file(cls, file_path: Path) -> "EndpointDependencyGraph":
        """Load dependency graph from JSON file.
        
        Args:
            file_path: Path to load the graph from.
            
        Returns:
            EndpointDependencyGraph instance.
        """
        import json
        
        graph = cls()
        
        if not file_path.exists():
            logger.warning(f"Dependency graph file not found: {file_path}")
            return graph
        
        with open(file_path, "r", encoding="utf-8") as f:
            graph_data = json.load(f)
        
        # Deserialize nodes
        for key_str, node_data in graph_data.get("nodes", {}).items():
            method, path = key_str.split("|", 1)
            key = (method, path)
            
            node = EndpointNode(
                method=node_data["method"],
                path=node_data["path"],
                full_url=node_data["full_url"],
                endpoint_id=node_data.get("endpoint_id"),
                folder=node_data.get("folder"),
                auth_required=node_data.get("auth_required", False),
                creates_resource=node_data.get("creates_resource", False),
                resource_type=node_data.get("resource_type"),
            )
            
            # Restore dependencies and dependents
            for dep_str in node_data.get("dependencies", []):
                dep_method, dep_path = dep_str.split("|", 1)
                node.dependencies.add((dep_method, dep_path))
            
            for dep_str in node_data.get("dependents", []):
                dep_method, dep_path = dep_str.split("|", 1)
                node.dependents.add((dep_method, dep_path))
            
            graph.nodes[key] = node
        
        # Restore reverse dependencies
        for key_str, deps in graph_data.get("reverse_dependencies", {}).items():
            method, path = key_str.split("|", 1)
            key = (method, path)
            graph.reverse_dependencies[key] = {
                tuple(dep_str.split("|", 1)) for dep_str in deps
            }
        
        # Restore folder graphs
        for folder, folder_nodes in graph_data.get("folder_graphs", {}).items():
            for key_str, node_data in folder_nodes.items():
                method, path = key_str.split("|", 1)
                key = (method, path)
                if key in graph.nodes:
                    graph.folder_graphs[folder][key] = graph.nodes[key]
        
        logger.info(f"Loaded dependency graph from {file_path} ({len(graph.nodes)} nodes)")
        return graph

