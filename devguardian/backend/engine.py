import asyncio
from typing import Dict, Optional, List, Any
from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict
from devguardian.utils.http_client import AsyncHttpClient
from devguardian.database.repositories import (
    EndpointRepository,
    TestResultRepository,
    BaselineRepository,
    ProjectRepository,
)
from devguardian.backend.discovery.endpoint_discovery import EndpointDiscovery
from devguardian.backend.discovery.schema_discovery import SchemaDiscovery
from devguardian.backend.testing.payload_generator import PayloadGenerator
from devguardian.backend.testing.test_runner import TestRunner
from devguardian.backend.testing.response_analyzer import ResponseAnalyzer
from devguardian.backend.validation.contract_checker import ContractChecker
from devguardian.backend.analysis.dependency_graph import EndpointDependencyGraph
from devguardian.backend.analysis.endpoint_analyzer import EndpointAnalyzer
from devguardian.integrations.ai.openai_client import AIClient
from devguardian.core.project import ProjectManager
from devguardian.utils.logger import get_logger
from pathlib import Path

logger = get_logger(__name__)


class BackendEngine:
    """Main backend testing engine."""
    
    def __init__(self, project_manager: ProjectManager):
        """Initialize backend engine.
        
        Args:
            project_manager: Initialized project manager.
        """
        self.project_manager = project_manager
        self.config = project_manager.get_config()
        
        if not self.config.backend:
            raise ValueError("Backend configuration not found")
        
        # Initialize HTTP client
        self.http_client = AsyncHttpClient(
            base_url=self.config.backend.base_url,
            timeout=self.config.backend.timeout,
            default_headers=self.config.backend.headers,
            max_concurrent=20,
        )
        
        # Initialize token manager
        from devguardian.utils.token_manager import TokenManager
        framework_name = self.config.backend.framework.framework if self.config.backend.framework else None
        self.token_manager = TokenManager(
            framework=framework_name,
            base_url=self.config.backend.base_url,
            http_client=self.http_client,
        )
        
        # Configure manual tokens if provided
        if self.config.backend.tokens:
            if self.config.backend.tokens.csrf_token:
                self.token_manager.configure_manual_token(
                    "csrf",
                    self.config.backend.tokens.csrf_token,
                    "X-CSRFToken" if framework_name == "django" else "X-CSRF-Token",
                )
            if self.config.backend.tokens.jwt_token:
                self.token_manager.configure_manual_token(
                    "jwt",
                    self.config.backend.tokens.jwt_token,
                    "Authorization",
                )
            if self.config.backend.tokens.bearer_token:
                self.token_manager.configure_manual_token(
                    "bearer",
                    self.config.backend.tokens.bearer_token,
                    "Authorization",
                )
            # Configure custom tokens
            for token_name, token_config in self.config.backend.tokens.custom_tokens.items():
                self.token_manager.configure_manual_token(
                    token_name,
                    token_config.get("value", ""),
                    token_config.get("header", f"X-{token_name}-Token"),
                    token_config.get("expiry_seconds"),
                )
        
        # Pass token manager to HTTP client
        self.http_client.token_manager = self.token_manager
        
        # Initialize AI client if enabled
        self.ai_client = None
        if self.config.ai.enabled and self.config.backend.ai_enabled:
            try:
                self.ai_client = AIClient(
                    api_key=self.config.ai.api_key,
                    model=self.config.ai.model,
                )
                logger.info("AI client initialized")
            except Exception as e:
                logger.warning(f"Failed to initialize AI client: {e}")
        
        # Store project manager for async session access
        self.project_manager = project_manager
        self._project_id = None
        
        # Initialize dependency graph and analyzer
        # Get project root from project manager
        self.project_root = project_manager.project_root if hasattr(project_manager, 'project_root') else Path.cwd()
        self.endpoint_analyzer = EndpointAnalyzer(project_root=self.project_root)
        self.dependency_graph: Optional[EndpointDependencyGraph] = None
        
        # Components will be initialized lazily with project_id
        self._endpoint_discovery = None
        self._schema_discovery = None
        self._test_runner = None
        self._response_analyzer = None
        self._contract_checker = None
        
        # Initialize payload generator (doesn't need DB session)
        self.payload_generator = PayloadGenerator(
            ai_client=self.ai_client,
            use_ai=self.config.backend.ai_enabled,
        )
        
    
    async def _get_project_id(self) -> int:
        """Get project ID from database.
        
        Returns:
            Project ID.
        """
        if self._project_id:
            return self._project_id
        
        async with self.project_manager.get_db_session() as session:
            project_repo = ProjectRepository(session)
            project = await project_repo.get_by_name(self.config.project_name)
            if not project:
                raise ValueError(f"Project {self.config.project_name} not found")
            self._project_id = project.id
            return self._project_id
    
    async def discover_endpoints(self, custom_paths: Optional[List[str]] = None) -> List[Dict]:
        """Discover API endpoints using multiple strategies.
        
        Args:
            custom_paths: Optional custom paths to probe.
            
        Returns:
            List of discovered endpoints.
        """
        logger.info("Starting endpoint discovery")
        
        # First, verify server is accessible (with timeout to prevent hanging)
        try:
            logger.info(f"Verifying server connection to {self.config.backend.base_url}")
            import asyncio
            # Use a shorter timeout for health check (10 seconds)
            health_response = await asyncio.wait_for(
                self.http_client.get("/"),
                timeout=10.0
            )
            if health_response.status_code == 0 or health_response.error:
                logger.error(f"Cannot connect to server at {self.config.backend.base_url}")
                logger.error(f"Error: {health_response.error}")
                logger.error("Please ensure your Django server is running and accessible")
                return []
            logger.info(f"Server connection verified (status: {health_response.status_code})")
        except asyncio.TimeoutError:
            logger.error(f"Health check timed out after 10 seconds. Server at {self.config.backend.base_url} may be slow or unresponsive.")
            logger.error("Please ensure your Django server is running and accessible")
            return []
        except Exception as e:
            logger.error(f"Failed to connect to server at {self.config.backend.base_url}: {e}")
            logger.error("Please ensure your Django server is running and accessible")
            return []
        
        # CRITICAL: Always run codebase analysis FIRST to build dependency graph
        # This ensures we have the full picture of endpoints from the codebase
        # even if some endpoints already exist in the database
        logger.info("Running codebase analysis to build dependency graph...")
        await self._build_dependency_graph_from_codebase_if_available()
        
        # Load dependency graph from file if it exists (built from codebase)
        project_root = self.project_manager.project_root
        graph_file = project_root / ".devguardian" / "dependency_graph.json"
        if graph_file.exists() and not self.dependency_graph:
            try:
                from devguardian.backend.analysis.dependency_graph import EndpointDependencyGraph
                self.dependency_graph = EndpointDependencyGraph.load_from_file(graph_file)
                logger.info(f"Loaded dependency graph from file: {len(self.dependency_graph.nodes)} endpoints")
            except Exception as e:
                logger.debug(f"Could not load dependency graph from file: {e}")
        
        # Check for existing endpoints in database
        project_id = await self._get_project_id()
        async with self.project_manager.get_db_session() as session:
            endpoint_repo = EndpointRepository(session)
            existing_endpoints = await endpoint_repo.list_by_project(project_id)
            
            # If we have a dependency graph with more endpoints than in database, we should re-probe
            # to discover the missing ones
            should_reprobe = False
            if self.dependency_graph and self.dependency_graph.nodes:
                graph_endpoint_count = len(self.dependency_graph.nodes)
                if graph_endpoint_count > len(existing_endpoints):
                    logger.info(f"Dependency graph has {graph_endpoint_count} endpoints, but database only has {len(existing_endpoints)}. Will re-probe to discover missing endpoints.")
                    should_reprobe = True
                else:
                    logger.info(f"Dependency graph has {graph_endpoint_count} endpoints, database has {len(existing_endpoints)}. Will still run discovery to ensure all endpoints are probed.")
                    # Always re-probe if we have a dependency graph to ensure endpoints are tested
                    should_reprobe = True
            
            # Only skip discovery if we have existing endpoints AND no dependency graph AND not forced to reprobe
            if existing_endpoints and not should_reprobe and not self.dependency_graph:
                logger.info(f"Found {len(existing_endpoints)} existing endpoints in database (no dependency graph, skipping discovery)")
                # Return existing endpoints as dicts
                base_url = self.config.backend.base_url.rstrip("/")
                return [
                    {
                        "id": ep.id,
                        "method": ep.method,
                        "path": ep.path,
                        "full_url": ep.full_url,
                        "discovery_source": ep.discovery_source,
                        "discovery_metadata": ep.discovery_metadata,
                    }
                    for ep in existing_endpoints
                ]
        
        # Get hints from all sources (static analysis, semantic search, documentation, patterns)
        # This will also build the dependency graph from codebase if semantic search is available
        static_hints = await self._get_static_analysis_hints()
        
        # Add endpoints from dependency graph to hints (if graph exists)
        if self.dependency_graph and self.dependency_graph.nodes:
            logger.info(f"Adding {len(self.dependency_graph.nodes)} endpoints from dependency graph to discovery hints")
            for node in self.dependency_graph.nodes.values():
                # Convert dependency graph node to hint format
                hint = {
                    "method": node.method,
                    "path": node.path,
                    "full_url": node.full_url,
                    "discovery_source": "codebase_analysis",
                    "discovery_metadata": {
                        "folder": node.folder,
                        "auth_required": node.auth_required,
                        "creates_resource": node.creates_resource,
                        "resource_type": node.resource_type,
                        "handler_info": node.handler_info if hasattr(node, 'handler_info') else None,
                    },
                }
                static_hints.append(hint)
            logger.info(f"Total hints for discovery: {len(static_hints)} (including {len(self.dependency_graph.nodes)} from dependency graph)")
        
        # Get custom paths from config if not provided
        if custom_paths is None:
            discovery_config = self.config.backend.discovery or {}
            custom_paths = discovery_config.get("custom_paths", [])
        
        async with self.project_manager.get_db_session() as session:
            endpoint_repo = EndpointRepository(session)
            
            # Get patterns from config if available
            discovery_config = self.config.backend.discovery or {}
            patterns = discovery_config.get("patterns")
            methods = discovery_config.get("methods")
            
            endpoint_discovery = EndpointDiscovery(
                http_client=self.http_client,
                endpoint_repo=endpoint_repo,
                project_id=project_id,
                patterns=patterns,
                methods=methods,
            )
            endpoints = await endpoint_discovery.discover(
                custom_paths=custom_paths,
                static_hints=static_hints,
            )
        
        logger.info(f"Discovered {len(endpoints)} endpoints")
        return endpoints
    
    async def _get_static_analysis_hints(self) -> List[Dict[str, Any]]:
        """Get endpoint hints from static analysis, documentation, semantic search, and example endpoints.
        
        Returns:
            List of endpoint hints from multiple sources.
        """
        hints = []
        
        framework_config = self.config.backend.framework
        if not framework_config:
            return hints
        
        try:
            from devguardian.backend.discovery.framework_detector import StaticAnalyzer, DocumentationParser
            from devguardian.backend.discovery.pattern_analyzer import ExampleEndpointGenerator
            
            project_root = self.project_manager.project_root
            
            # Strategy 1: Parse documentation (fastest, most accurate)
            if framework_config.use_documentation:
                doc_parser = DocumentationParser(project_root)
                doc_files = doc_parser.find_documentation_files()
                
                for doc_file in doc_files:
                    if doc_file.suffix in [".json", ".yaml", ".yml"]:
                        doc_endpoints = doc_parser.parse_openapi(doc_file)
                        # Add discovery source
                        for ep in doc_endpoints:
                            ep["discovery_source"] = "documentation"
                        hints.extend(doc_endpoints)
                        logger.info(f"Found {len(doc_endpoints)} endpoints from {doc_file.name}")
            
            # Strategy 2: Static code analysis (if framework supported)
            if framework_config.use_static_analysis:
                supported_frameworks = ["flask", "django", "fastapi", "express", "spring", "spring-boot", "gin", "echo"]
                framework_name = (framework_config.framework or "").lower()
                
                if framework_name in supported_frameworks:
                    static_analyzer = StaticAnalyzer(
                        project_root=project_root,
                        framework=framework_config.framework,
                        language=framework_config.language,
                    )
                    
                    # Use routes file if specified (single file)
                    routes_file = None
                    if framework_config.routes_file:
                        routes_file = project_root / framework_config.routes_file
                        if not routes_file.exists():
                            logger.warning(f"Routes file not found: {routes_file}")
                            routes_file = None
                    
                    # Use source directory if specified (multiple files)
                    source_directory = None
                    if framework_config.source_directory:
                        source_directory = project_root / framework_config.source_directory
                        if not source_directory.exists():
                            logger.warning(f"Source directory not found: {source_directory}")
                            source_directory = None
                    
                    static_endpoints = static_analyzer.extract_endpoints(
                        routes_file=routes_file,
                        source_directory=source_directory,
                    )
                    # Add discovery source
                    for ep in static_endpoints:
                        ep["discovery_source"] = "static_analysis"
                    hints.extend(static_endpoints)
                    logger.info(f"Found {len(static_endpoints)} endpoints from static analysis")
            
            # Strategy 3: Semantic search (framework-independent, uses embeddings)
            semantic_hints = await self._get_semantic_search_hints()
            hints.extend(semantic_hints)
            
            # Strategy 4: Pattern-based discovery from example endpoints (framework-independent)
            if framework_config.example_endpoints and isinstance(framework_config.example_endpoints, list) and len(framework_config.example_endpoints) > 0:
                logger.info(f"Using {len(framework_config.example_endpoints)} example endpoints for pattern-based discovery")
                try:
                    generator = ExampleEndpointGenerator(framework_config.example_endpoints)
                    example_hints = generator.generate_discovery_hints()
                    if example_hints:  # Check if hints is not None
                        # Add discovery source
                        for ep in example_hints:
                            ep["discovery_source"] = "pattern_based"
                        hints.extend(example_hints)
                        logger.info(f"Generated {len(example_hints)} endpoint hints from example patterns")
                except Exception as gen_err:
                    logger.warning(f"Pattern-based discovery failed: {gen_err}")
        
        except Exception as e:
            logger.warning(f"Hint generation failed: {e}")
        
        return hints
    
    async def _get_semantic_search_hints(self) -> List[Dict[str, Any]]:
        """Get endpoint hints from semantic search.
        
        Returns:
            List of endpoint hints from semantic search.
        """
        hints = []
        
        try:
            from devguardian.backend.discovery.semantic_discovery import SemanticEndpointDiscovery
            
            # Check if OpenAI API key is available
            openai_api_key = None
            if hasattr(self.config, 'ai') and self.config.ai:
                # Try openai_api_key first (newer config format)
                openai_api_key = getattr(self.config.ai, 'openai_api_key', None)
                # Fallback to api_key (older/config file format)
                if not openai_api_key:
                    openai_api_key = getattr(self.config.ai, 'api_key', None)
            if not openai_api_key:
                # Try environment variable
                import os
                openai_api_key = os.getenv("OPENAI_API_KEY")
            
            if not openai_api_key:
                logger.info("OpenAI API key not found. Skipping semantic search.")
                logger.info("To enable semantic search, set OPENAI_API_KEY environment variable or add it to config.ai.openai_api_key")
                return hints
            
            logger.info(f"OpenAI API key found. Initializing semantic search...")
            project_root = self.project_manager.project_root
            
            # Initialize semantic discovery
            try:
                semantic_discovery = SemanticEndpointDiscovery(
                    project_root=project_root,
                    openai_api_key=openai_api_key,
                )
                logger.info("Semantic discovery initialized successfully")
                
                # Verify vector store is actually initialized
                if semantic_discovery.vector_store is None:
                    logger.warning("Vector store is None after initialization! Check ChromaDB initialization.")
                    logger.warning(f"Embeddings initialized: {semantic_discovery.embeddings is not None}")
                    logger.warning(f"OpenAI API key present: {openai_api_key is not None and len(openai_api_key) > 0}")
                    logger.warning("Falling back to codebase chunker without semantic discovery")
                    # Fallback: build dependency graph from codebase chunker without semantic discovery
                    await self._build_dependency_graph_from_codebase_chunker()
                    return
                else:
                    logger.debug(f"Vector store verified: {type(semantic_discovery.vector_store)}")
            except Exception as e:
                logger.error(f"Failed to initialize semantic discovery: {e}", exc_info=True)
                return hints
            
            # Index codebase if not already indexed
            logger.info("Indexing codebase for semantic search...")
            indexed_count = await semantic_discovery.index_codebase(force_reindex=False)
            logger.info(f"Indexed {indexed_count} code chunks for semantic search")
            
            # Build dependency graph from codebase structure (route chunks)
            # Only if vector store is available and indexing succeeded
            if semantic_discovery.vector_store is not None and indexed_count > 0:
                logger.info("Building dependency graph from codebase structure...")
                await self._build_dependency_graph_from_codebase(semantic_discovery)
            else:
                logger.warning("Cannot build dependency graph from semantic discovery (vector store unavailable or no chunks indexed)")
                logger.warning("Falling back to codebase chunker without semantic discovery")
                await self._build_dependency_graph_from_codebase_chunker()
            
            # Perform semantic search
            logger.info("Performing semantic search for API endpoints...")
            discovered = await semantic_discovery.discover_endpoints(
                query="API endpoints and routes",
                top_k=100,
                min_confidence=0.3,
            )
            logger.info(f"Semantic search returned {len(discovered)} potential endpoints")
            
            # Convert to hints format
            base_url = self.config.backend.base_url.rstrip("/")
            for ep in discovered:
                full_url = f"{base_url}{ep.path}"
                hint = {
                    "path": ep.path,
                    "methods": [ep.method],
                    "discovery_source": "semantic_search",
                    "discovery_metadata": {
                        "confidence": ep.confidence,
                        "source_file": ep.source_file,
                        "context": ep.context,
                    },
                }
                hints.append(hint)
            
            logger.info(f"Found {len(hints)} endpoints from semantic search")
            
        except ImportError as e:
            logger.warning(f"Semantic search dependencies not available: {e}")
            logger.warning("Install with: pip install langchain langchain-openai langchain-community chromadb")
        except Exception as e:
            logger.error(f"Semantic search failed: {e}", exc_info=True)
        
        return hints
    
    async def _build_dependency_graph_from_codebase(
        self,
        semantic_discovery: Any,  # SemanticEndpointDiscovery instance
    ) -> None:
        """Build dependency graph from codebase route chunks (from embeddings).
        
        Args:
            semantic_discovery: SemanticEndpointDiscovery instance with indexed codebase.
        """
        logger.info("Building dependency graph from embedded codebase structure...")
        
        try:
            # Get route chunks from the chunker
            route_chunks = await semantic_discovery.chunker.extract_route_chunks()
            
            if not route_chunks:
                logger.warning("No route chunks found in codebase for dependency graph")
                return
            
            # Get full codebase structure for relationship analysis
            logger.info("Extracting full codebase structure for relationship analysis...")
            code_chunks = await semantic_discovery.chunker.extract_codebase_structure()
            logger.info(f"Extracted {len(code_chunks)} code structure chunks")
            
            # Build dependency graph from route chunks and code structure
            self.dependency_graph = EndpointDependencyGraph()
            base_url = self.config.backend.base_url.rstrip("/")
            project_root = self.project_manager.project_root
            self.dependency_graph.build_from_codebase(
                route_chunks=route_chunks,
                code_chunks=code_chunks,
                base_url=base_url,
                project_root=project_root,
            )
            
            # Log statistics
            stats = self.dependency_graph.get_statistics()
            logger.info(f"Dependency graph built from codebase: {stats['total_endpoints']} endpoints, {stats['endpoints_with_dependencies']} with dependencies")
            logger.info(f"Graph spans {stats['total_folders']} folders/apps: {', '.join(stats['folders'][:10])}")
            
            # Save to file
            project_root = self.project_manager.project_root
            graph_file = project_root / ".devguardian" / "dependency_graph.json"
            self.dependency_graph.save_to_file(graph_file)
            logger.info(f"Dependency graph saved to {graph_file}")
            
        except Exception as e:
            logger.error(f"Failed to build dependency graph from codebase: {e}", exc_info=True)
    
    async def _build_dependency_graph_from_codebase_chunker(self) -> None:
        """Build dependency graph from codebase chunker without requiring semantic discovery.
        
        This is a fallback when semantic discovery dependencies are not available.
        """
        logger.info("Building dependency graph from codebase chunker (without semantic discovery)...")
        
        try:
            from devguardian.backend.discovery.codebase_chunker import CodebaseChunker
            
            project_root = self.project_manager.project_root
            # Extract framework name string from FrameworkConfig object
            framework_config = self.config.backend.framework
            if framework_config and hasattr(framework_config, 'framework') and framework_config.framework:
                framework = framework_config.framework
            else:
                framework = "express"  # Default for Node.js
            
            # Initialize codebase chunker
            chunker = CodebaseChunker(project_root=project_root)
            
            # Extract route chunks
            logger.info("Extracting route chunks from codebase...")
            route_chunks = await chunker.extract_route_chunks(framework=framework)
            logger.info(f"Extracted {len(route_chunks)} route chunks from codebase")
            
            if not route_chunks:
                logger.warning("No route chunks found in codebase for dependency graph")
                return
            
            # Extract full codebase structure for relationship analysis
            logger.info("Extracting full codebase structure for relationship analysis...")
            code_chunks = await chunker.extract_codebase_structure()
            logger.info(f"Extracted {len(code_chunks)} code structure chunks")
            
            # Build dependency graph from route chunks and code structure
            self.dependency_graph = EndpointDependencyGraph()
            base_url = self.config.backend.base_url.rstrip("/")
            self.dependency_graph.build_from_codebase(
                route_chunks=route_chunks,
                code_chunks=code_chunks,
                base_url=base_url,
                project_root=project_root,
            )
            
            # Log statistics
            stats = self.dependency_graph.get_statistics()
            logger.info(f"Dependency graph built from codebase: {stats['total_endpoints']} endpoints, {stats['endpoints_with_dependencies']} with dependencies")
            logger.info(f"Graph spans {stats['total_folders']} folders/apps: {', '.join(stats['folders'][:10])}")
            
            # Save to file
            graph_file = project_root / ".devguardian" / "dependency_graph.json"
            self.dependency_graph.save_to_file(graph_file)
            logger.info(f"Dependency graph saved to {graph_file}")
            
        except Exception as e:
            logger.error(f"Failed to build dependency graph from codebase chunker: {e}", exc_info=True)
            # Even if building fails, create an empty graph so the system doesn't break
            if not self.dependency_graph:
                self.dependency_graph = EndpointDependencyGraph()
                logger.warning("Created empty dependency graph due to build failure")
    
    async def _build_dependency_graph_from_codebase_if_available(self) -> None:
        """Try to build dependency graph from codebase if semantic discovery is available."""
        try:
            from devguardian.backend.discovery.semantic_discovery import SemanticEndpointDiscovery
            
            # Check if OpenAI API key is available
            openai_api_key = None
            if hasattr(self.config, 'ai') and self.config.ai:
                openai_api_key = getattr(self.config.ai, 'openai_api_key', None) or getattr(self.config.ai, 'api_key', None)
            if not openai_api_key:
                import os
                openai_api_key = os.getenv("OPENAI_API_KEY")
            
            if not openai_api_key:
                logger.info("OpenAI API key not found, skipping codebase analysis and semantic search")
                logger.info("To enable codebase analysis, set OPENAI_API_KEY environment variable or configure ai.openai_api_key in devguardian.yaml")
                return
            
            project_root = self.project_manager.project_root
            
            logger.info("Initializing semantic discovery for codebase analysis...")
            semantic_discovery = SemanticEndpointDiscovery(
                project_root=project_root,
                openai_api_key=openai_api_key,
            )
            
            if semantic_discovery.vector_store is None:
                logger.warning("Vector store not initialized, falling back to codebase chunker without semantic discovery")
                # Fallback: build dependency graph from codebase chunker without semantic discovery
                await self._build_dependency_graph_from_codebase_chunker()
                return
            
            # Index codebase if not already indexed
            logger.info("Indexing codebase for dependency graph...")
            indexed_count = await semantic_discovery.index_codebase(force_reindex=False, include_full_structure=True)
            logger.info(f"Indexed {indexed_count} code chunks")
            
            # Build dependency graph from codebase
            await self._build_dependency_graph_from_codebase(semantic_discovery)
                
        except ImportError as e:
            logger.warning(f"Semantic search dependencies not available: {e}")
            logger.warning("Install with: pip install langchain langchain-openai langchain-community chromadb")
            # Fallback: build dependency graph from codebase chunker without semantic discovery
            await self._build_dependency_graph_from_codebase_chunker()
        except Exception as e:
            logger.warning(f"Could not build dependency graph from codebase: {e}", exc_info=True)
            # Fallback: try building from codebase chunker without semantic discovery
            await self._build_dependency_graph_from_codebase_chunker()
    
    async def _store_dependency_graph_endpoints(self) -> None:
        """Store endpoints from dependency graph in database so they can be tested.
        
        This allows testing endpoints discovered from codebase analysis even if HTTP probing failed.
        """
        if not self.dependency_graph:
            return
        
        logger.info("Storing dependency graph endpoints in database...")
        
        project_id = await self._get_project_id()
        base_url = self.config.backend.base_url.rstrip("/")
        
        async with self.project_manager.get_db_session() as session:
            endpoint_repo = EndpointRepository(session)
            stored_count = 0
            
            for node in self.dependency_graph.nodes.values():
                try:
                    # Create full URL
                    full_url = f"{base_url}{node.path}" if base_url else node.path
                    
                    # Store endpoint
                    endpoint = await endpoint_repo.get_or_create(
                        project_id=project_id,
                        method=node.method,
                        path=node.path,
                        full_url=full_url,
                        discovery_source="codebase_analysis",
                        discovery_metadata={
                            "folder": node.folder,
                            "auth_required": node.auth_required,
                            "creates_resource": node.creates_resource,
                            "resource_type": node.resource_type,
                            "dependencies": list(node.dependencies),
                            "dependents": list(node.dependents),
                        },
                    )
                    stored_count += 1
                    logger.debug(f"Stored endpoint from graph: {node.method} {node.path}")
                except Exception as e:
                    logger.error(f"Failed to store endpoint {node.method} {node.path}: {e}")
            
            logger.info(f"Stored {stored_count} endpoints from dependency graph in database")
    
    async def _build_dependency_graph(self, endpoints: List) -> None:
        """Build dependency graph from discovered endpoints.
        
        Args:
            endpoints: List of discovered endpoints (Endpoint objects or dicts).
        """
        logger.info("Building dependency graph from discovered endpoints")
        
        project_id = await self._get_project_id()
        
        async with self.project_manager.get_db_session() as session:
            endpoint_repo = EndpointRepository(session)
            
            # Get all endpoints from database (they should match discovered ones)
            db_endpoints = await endpoint_repo.list_by_project(project_id)
            
            if not db_endpoints:
                logger.warning("No endpoints in database to build dependency graph")
                return
            
            # Get urls.py files for folder mapping
            project_root = self.project_manager.project_root
            urls_files = list(project_root.rglob("urls.py"))
            
            # Analyze endpoints to get folder mappings
            analysis = self.endpoint_analyzer.analyze_endpoints(
                endpoints=db_endpoints,
                urls_files=urls_files,
            )
            
            # Build dependency graph
            self.dependency_graph = EndpointDependencyGraph()
            self.dependency_graph.build_from_endpoints(
                endpoints=db_endpoints,
                folder_mapping=analysis.get("folder_mapping", {}),
            )
            
            # Log statistics
            stats = self.dependency_graph.get_statistics()
            logger.info(f"Dependency graph built: {stats['total_endpoints']} endpoints, {stats['endpoints_with_dependencies']} with dependencies")
            logger.info(f"Graph spans {stats['total_folders']} folders/apps: {', '.join(stats['folders'][:10])}")
            
            # Log per-folder statistics
            for folder in stats['folders']:
                folder_graph = self.dependency_graph.get_folder_graph(folder)
                logger.info(f"  Folder '{folder}': {len(folder_graph)} endpoints")
            
            # Display discovered endpoints and dependency graph
            self._display_endpoints_and_graph(db_endpoints)
    
    def _display_endpoints_and_graph(self, endpoints: List) -> None:
        """Display discovered endpoints and dependency graph in a readable format.
        
        Args:
            endpoints: List of Endpoint objects.
        """
        if not self.dependency_graph:
            return
        
        print("\n" + "=" * 80)
        print(" " * 25 + "DISCOVERED ENDPOINTS")
        print("=" * 80)
        
        # Group endpoints by folder
        endpoints_by_folder: Dict[str, List] = defaultdict(list)
        for endpoint in endpoints:
            folder = "root"
            # Try to find folder from graph
            key = (endpoint.method, endpoint.path)
            if key in self.dependency_graph.nodes:
                node = self.dependency_graph.nodes[key]
                folder = node.folder or "root"
            endpoints_by_folder[folder].append(endpoint)
        
        # Display endpoints grouped by folder
        for folder, folder_endpoints in endpoints_by_folder.items():
            print(f"\n📁 Folder: {folder} ({len(folder_endpoints)} endpoints)")
            print("-" * 80)
            
            for endpoint in sorted(folder_endpoints, key=lambda e: (e.method, e.path)):
                # Get dependencies for this endpoint
                deps = self.dependency_graph.get_dependencies(endpoint.method, endpoint.path)
                dependents = self.dependency_graph.get_dependents(endpoint.method, endpoint.path)
                
                # Format endpoint display
                method_color = {
                    "GET": "\033[92m",      # Green
                    "POST": "\033[94m",      # Blue
                    "PUT": "\033[93m",       # Yellow
                    "PATCH": "\033[95m",     # Magenta
                    "DELETE": "\033[91m",    # Red
                }.get(endpoint.method, "\033[0m")
                reset = "\033[0m"
                
                print(f"  {method_color}{endpoint.method:6}{reset} {endpoint.path}")
                
                # Show dependencies
                if deps:
                    dep_list = [f"{m} {p}" for m, p in deps[:3]]  # Show first 3
                    if len(deps) > 3:
                        dep_list.append(f"... and {len(deps) - 3} more")
                    print(f"         └─ Depends on: {', '.join(dep_list)}")
                
                # Show dependents (if any)
                if dependents:
                    dep_list = [f"{m} {p}" for m, p in dependents[:2]]  # Show first 2
                    if len(dependents) > 2:
                        dep_list.append(f"... and {len(dependents) - 2} more")
                    print(f"         └─ Used by: {', '.join(dep_list)}")
        
        # Display dependency graph summary
        print("\n" + "=" * 80)
        print(" " * 25 + "DEPENDENCY GRAPH SUMMARY")
        print("=" * 80)
        
        stats = self.dependency_graph.get_statistics()
        print(f"\nTotal Endpoints: {stats['total_endpoints']}")
        print(f"Endpoints with Dependencies: {stats['endpoints_with_dependencies']}")
        print(f"Endpoints with Dependents: {stats['endpoints_with_dependents']}")
        print(f"Total Folders/Apps: {stats['total_folders']}")
        
        # Show test execution order (first 10)
        execution_order = self.dependency_graph.get_execution_order()
        if execution_order:
            print(f"\n📋 Recommended Test Execution Order (first 10):")
            print("-" * 80)
            for i, (method, path) in enumerate(execution_order[:10], 1):
                print(f"  {i:2}. {method:6} {path}")
            if len(execution_order) > 10:
                print(f"  ... and {len(execution_order) - 10} more endpoints")
        
        # Show folder breakdown
        if stats['folders']:
            print(f"\n📂 Folder Breakdown:")
            print("-" * 80)
            for folder in sorted(stats['folders']):
                folder_graph = self.dependency_graph.get_folder_graph(folder)
                folder_order = self.dependency_graph.get_execution_order(folder=folder)
                print(f"  {folder}: {len(folder_graph)} endpoints, {len(folder_order)} in execution order")
        
        print("\n" + "=" * 80 + "\n")
    
    async def discover_schemas(self, endpoints: Optional[List] = None) -> Dict[str, Any]:
        """Discover schemas for endpoints.
        
        Args:
            endpoints: Optional list of endpoints. If None, discovers for all.
            
        Returns:
            Schema discovery summary.
        """
        logger.info("Starting schema discovery")
        
        project_id = await self._get_project_id()
        
        async with self.project_manager.get_db_session() as session:
            endpoint_repo = EndpointRepository(session)
            schema_discovery = SchemaDiscovery(
                http_client=self.http_client,
                endpoint_repo=endpoint_repo,
                ai_client=self.ai_client,
                use_ai=self.config.backend.ai_enabled,
            )
            
            if endpoints is None:
                endpoints = await endpoint_repo.list_by_project(project_id)
            
            # Discover schemas concurrently in batches with progress logging
            batch_size = 20
            total_batches = (len(endpoints) + batch_size - 1) // batch_size
            updated = 0
            
            for batch_num in range(total_batches):
                batch_start = batch_num * batch_size
                batch_end = min(batch_start + batch_size, len(endpoints))
                batch = endpoints[batch_start:batch_end]
                
                logger.info(f"Discovering schemas for batch {batch_num + 1}/{total_batches} ({len(batch)} endpoints)")
                
                # Create tasks with timeout protection
                async def discover_with_timeout(endpoint):
                    """Discover schema with timeout."""
                    try:
                        return await asyncio.wait_for(
                            schema_discovery.discover_schema(endpoint),
                            timeout=60.0  # 60 second timeout per endpoint
                        )
                    except asyncio.TimeoutError:
                        logger.warning(f"Schema discovery timed out for {endpoint.method} {endpoint.path}")
                        return None
                    except Exception as e:
                        logger.debug(f"Schema discovery error for {endpoint.method} {endpoint.path}: {e}")
                        return None
                
                tasks = [discover_with_timeout(endpoint) for endpoint in batch]
                batch_results = await asyncio.gather(*tasks, return_exceptions=True)
                
                # Update endpoints with discovered schemas
                for endpoint, result in zip(batch, batch_results):
                    if isinstance(result, dict) and not isinstance(result, Exception) and result is not None:
                        endpoint.request_schema = result.get("request_schema")
                        endpoint.response_schema = result.get("response_schema")
                        await endpoint_repo.update(endpoint)
                        updated += 1
            
            logger.info(f"Discovered schemas for {updated} endpoints")
            
            return {
                "total_endpoints": len(endpoints),
                "schemas_discovered": updated,
            }
    
    async def run_tests(
        self,
        endpoints: Optional[List] = None,
        test_types: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Run tests for endpoints.
        
        Args:
            endpoints: Optional list of endpoints. If None, tests all.
            test_types: Optional test types to run.
            
        Returns:
            Test execution summary.
        """
        logger.info("Starting test execution")
        
        project_id = await self._get_project_id()
        
        async with self.project_manager.get_db_session() as session:
            endpoint_repo = EndpointRepository(session)
            test_result_repo = TestResultRepository(session)
            
            test_runner = TestRunner(
                http_client=self.http_client,
                test_result_repo=test_result_repo,
                endpoint_repo=endpoint_repo,
                payload_generator=self.payload_generator,
                project_id=project_id,
            )
            
            if endpoints is None:
                endpoints = await endpoint_repo.list_by_project(project_id)
            
            summary = await test_runner.run_tests(endpoints, test_types)
            
            # Commit all test results
            await test_result_repo.commit()
        
        logger.info(f"Test execution complete: {summary.get('passed')} passed, {summary.get('failed')} failed")
        return summary
    
    async def check_contracts(self, endpoints: Optional[List] = None) -> Dict[str, Any]:
        """Check API contracts for breaking changes.
        
        Args:
            endpoints: Optional list of endpoints. If None, checks all.
            
        Returns:
            Contract check results.
        """
        logger.info("Starting contract checking")
        
        project_id = await self._get_project_id()
        
        async with self.project_manager.get_db_session() as session:
            endpoint_repo = EndpointRepository(session)
            baseline_repo = BaselineRepository(session)
            
            response_analyzer = ResponseAnalyzer(baseline_repo=baseline_repo)
            contract_checker = ContractChecker(
                endpoint_repo=endpoint_repo,
                response_analyzer=response_analyzer,
            )
            
            if endpoints is None:
                endpoints = await endpoint_repo.list_by_project(project_id)
            
            results = await contract_checker.check_contracts(
                project_id=project_id,
                endpoints=endpoints,
            )
        
        logger.info(f"Contract check complete: {results.get('breaking_changes')} breaking changes found")
        return results
    
    async def _auto_authenticate(self) -> Dict[str, Any]:
        """Automatically detect and test login endpoints to get authentication tokens.
        
        Returns:
            Authentication results.
        """
        logger.info("Attempting automatic authentication")
        
        project_id = await self._get_project_id()
        
        async with self.project_manager.get_db_session() as session:
            endpoint_repo = EndpointRepository(session)
            endpoints = await endpoint_repo.list_by_project(project_id)
            
            # Find potential login/auth endpoints
            login_keywords = ["login", "signin", "auth", "authenticate", "token"]
            login_endpoints = []
            
            for endpoint in endpoints:
                path_lower = endpoint.path.lower().strip("/")
                # Check if path contains login keywords (handle both /login/ and /login)
                # Also check for POST method or if it's a common login endpoint
                is_login_endpoint = any(keyword in path_lower for keyword in login_keywords)
                is_post_method = endpoint.method == "POST"
                
                # Also check GET for login pages (some frameworks use GET for login page)
                if is_login_endpoint and (is_post_method or endpoint.method == "GET"):
                    login_endpoints.append(endpoint)
                    logger.debug(f"Found potential login endpoint: {endpoint.method} {endpoint.path}")
            
            if not login_endpoints:
                logger.info("No login endpoints found, skipping auto-authentication")
                return {"authenticated": False, "reason": "no_login_endpoints"}
            
            logger.info(f"Found {len(login_endpoints)} potential login endpoints")
            
            # Try each login endpoint with common credentials
            common_credentials = [
                {"email": "test@example.com", "password": "test123"},
                {"username": "test", "password": "test123"},
                {"email": "admin@example.com", "password": "admin123"},
                {"username": "admin", "password": "admin123"},
            ]
            
            # For Django, get CSRF token first
            if self.config.backend.framework and self.config.backend.framework.framework == "django":
                logger.info("Django detected - retrieving CSRF token before login")
                try:
                    csrf_response = await asyncio.wait_for(
                        self.http_client.get("/"),
                        timeout=5.0
                    )
                    # CSRF token should be extracted automatically by token manager
                    await self.token_manager.get_csrf_token()
                except Exception as e:
                    logger.debug(f"Failed to get CSRF token: {e}")
            
            for login_endpoint in login_endpoints:
                logger.info(f"Trying login endpoint: {login_endpoint.path}")
                
                for creds in common_credentials:
                    try:
                        response = await asyncio.wait_for(
                            self.http_client.post(login_endpoint.path, json=creds),
                            timeout=10.0
                        )
                        
                        # Check if login was successful (200, 201, or 202)
                        if response.status_code in [200, 201, 202]:
                            logger.info(f"Login successful at {login_endpoint.path}")
                            
                            # IMPORTANT: After successful login, get CSRF token from authenticated session
                            # Django sets a new CSRF token in cookies after login
                            if self.config.backend.framework and self.config.backend.framework.framework == "django":
                                logger.info("Retrieving CSRF token from authenticated session after login")
                                try:
                                    # Make a GET request to get CSRF token from authenticated session
                                    auth_csrf_response = await asyncio.wait_for(
                                        self.http_client.get("/"),
                                        timeout=5.0
                                    )
                                    # CSRF token will be extracted automatically from response cookies
                                    await self.token_manager.get_csrf_token()
                                    logger.debug("CSRF token retrieved from authenticated session")
                                except Exception as e:
                                    logger.debug(f"Failed to get CSRF token after login: {e}")
                            
                            # Extract all possible tokens from response
                            extracted_tokens = await self.token_manager.extract_tokens_from_response(response)
                            
                            # Store extracted tokens
                            if 'jwt_token' in extracted_tokens:
                                self.token_manager.jwt_token = extracted_tokens['jwt_token']
                                self.token_manager.jwt_token_expiry = datetime.now() + timedelta(hours=1)
                                logger.info("JWT token extracted from login response")
                            
                            if 'oauth2_token' in extracted_tokens:
                                self.token_manager.oauth2_token = extracted_tokens['oauth2_token']
                                self.token_manager.oauth2_token_expiry = datetime.now() + timedelta(hours=1)
                                logger.info("OAuth2 token extracted from login response")
                            
                            if 'bearer_token' in extracted_tokens:
                                self.token_manager.bearer_token = extracted_tokens['bearer_token']
                                self.token_manager.bearer_token_expiry = datetime.now() + timedelta(hours=1)
                                logger.info("Bearer token extracted from login response")
                            
                            if 'csrf_token' in extracted_tokens:
                                self.token_manager.csrf_token = extracted_tokens['csrf_token']
                                self.token_manager.csrf_token_expiry = datetime.now() + timedelta(hours=1)
                                logger.info("CSRF token extracted from login response")
                            
                            if 'session_token' in extracted_tokens:
                                self.token_manager.session_token = extracted_tokens['session_token']
                                self.token_manager.session_token_expiry = datetime.now() + timedelta(hours=1)
                                logger.info("Session token extracted from login response")
                            
                            if 'api_key' in extracted_tokens:
                                self.token_manager.api_key = extracted_tokens['api_key']
                                logger.info("API key extracted from login response")
                            
                            return {
                                "authenticated": True,
                                "endpoint": login_endpoint.path,
                                "credentials_used": list(creds.keys()),
                                "has_jwt_token": self.token_manager.jwt_token is not None,
                                "has_csrf_token": self.token_manager.csrf_token is not None,
                            }
                    
                    except asyncio.TimeoutError:
                        logger.debug(f"Login attempt timed out for {login_endpoint.path}")
                        continue
                    except Exception as e:
                        logger.debug(f"Login attempt failed for {login_endpoint.path}: {e}")
                        continue
            
            logger.info("Auto-authentication failed - no valid credentials found")
            return {"authenticated": False, "reason": "invalid_credentials"}
    
    async def execute_full_flow(self) -> Dict[str, Any]:
        """Execute full backend testing flow.
        
        Returns:
            Complete execution results.
        """
        logger.info("Starting full backend engine flow")
        
        results = {}
        
        try:
            # 1. Discover endpoints
            endpoints = await self.discover_endpoints()
            
            # Calculate discovery source breakdown
            project_id = await self._get_project_id()
            async with self.project_manager.get_db_session() as session:
                endpoint_repo = EndpointRepository(session)
                all_endpoints = await endpoint_repo.list_by_project(project_id)
                
                discovery_sources = {}
                for ep in all_endpoints:
                    source = ep.discovery_source or "unknown"
                    discovery_sources[source] = discovery_sources.get(source, 0) + 1
            
            results["endpoint_discovery"] = {
                "count": len(endpoints),
                "discovery_sources": discovery_sources,
            }
            
            # Build dependency graph after endpoint discovery (if not already built from codebase)
            if endpoints and not self.dependency_graph:
                await self._build_dependency_graph(endpoints)
            elif not self.dependency_graph:
                # Try to build from codebase if no endpoints discovered
                logger.info("No endpoints discovered, attempting to build dependency graph from codebase...")
                await self._build_dependency_graph_from_codebase_if_available()
            
            # Store endpoints from dependency graph in database if HTTP probing failed
            if self.dependency_graph and len(endpoints) == 0:
                logger.info("Storing endpoints from dependency graph in database for testing...")
                await self._store_dependency_graph_endpoints()
            
            # Include dependency graph info in results
            if self.dependency_graph:
                stats = self.dependency_graph.get_statistics()
                results["dependency_graph"] = {
                    "total_endpoints": stats["total_endpoints"],
                    "endpoints_with_dependencies": stats["endpoints_with_dependencies"],
                    "endpoints_with_dependents": stats["endpoints_with_dependents"],
                    "total_folders": stats["total_folders"],
                    "folders": stats["folders"],
                    "execution_order": self.dependency_graph.get_execution_order()[:20],  # First 20
                }
            
            # 1.5. Auto-authenticate FIRST (before endpoint discovery)
            # This ensures we have authentication tokens and CSRF cookies before probing endpoints
            logger.info("Attempting authentication before endpoint discovery...")
            auth_result = await self._auto_authenticate()
            results["auto_authentication"] = auth_result
            if auth_result.get("authenticated"):
                logger.info("Auto-authentication successful - tokens and cookies will be used for subsequent requests")
            else:
                logger.info("Auto-authentication skipped or failed - proceeding without authentication")
            
            # CRITICAL: Even if auto-auth is skipped, we still need to get CSRF token for Django
            # Django requires CSRF token for POST/PUT/PATCH/DELETE requests
            if self.config.backend.framework and self.config.backend.framework.framework == "django":
                logger.info("Retrieving CSRF token for Django (auto-auth was skipped)")
                try:
                    # Make a GET request to get CSRF token cookie
                    csrf_response = await asyncio.wait_for(
                        self.http_client.get("/"),
                        timeout=5.0
                    )
                    # CSRF token will be extracted automatically from response cookies
                    await self.token_manager.get_csrf_token()
                    logger.debug("CSRF token retrieved for Django (auto-auth skipped)")
                except Exception as e:
                    logger.debug(f"Failed to get CSRF token after auto-auth skip: {e}")
            
            # 2. Discover schemas
            schema_results = await self.discover_schemas()
            results["schema_discovery"] = schema_results
            
            # 3. Run tests
            test_results = await self.run_tests()
            results["test_execution"] = test_results
            
            # 4. Check contracts
            contract_results = await self.check_contracts()
            results["contract_checking"] = contract_results
            
            # 5. Test authentication workflows (if enabled)
            if self.config.backend.auth_workflow and self.config.backend.auth_workflow.enabled:
                auth_results = await self.test_auth_workflows()
                results["auth_workflow"] = auth_results
            
            # 6. Test OTP flows (if enabled)
            if self.config.backend.otp and self.config.backend.otp.enabled:
                otp_results = await self.test_otp_flows()
                results["otp_testing"] = otp_results
            
            # 7. Test rate limiting (if enabled)
            if self.config.backend.rate_limiting and self.config.backend.rate_limiting.enabled:
                rate_limit_results = await self.test_rate_limiting()
                results["rate_limiting"] = rate_limit_results
            
            # 8. Generate Postman collection
            postman_collection = await self.generate_postman_collection()
            if postman_collection:
                results["postman_collection"] = {"generated": True, "path": str(postman_collection)}
            
            results["status"] = "completed"
            results["success"] = True
            
        except Exception as e:
            logger.error(f"Backend engine execution failed: {e}")
            results["status"] = "error"
            results["success"] = False
            results["error"] = str(e)
        
        finally:
            await self.http_client.close()
        
        return results
    
    async def test_auth_workflows(self) -> Dict[str, Any]:
        """Test authentication workflows.
        
        Returns:
            Auth workflow test results.
        """
        logger.info("Testing authentication workflows")
        
        from devguardian.backend.testing.auth_workflow import AuthWorkflowTester
        
        auth_config = self.config.backend.auth_workflow
        tester = AuthWorkflowTester(
            http_client=self.http_client,
            login_endpoint=auth_config.login_endpoint,
            signup_endpoint=auth_config.signup_endpoint,
            logout_endpoint=auth_config.logout_endpoint,
        )
        
        results = {}
        
        # Test signup
        if auth_config.test_signup:
            signup_data = {
                "email": "test@example.com",
                "password": "TestPassword123!",
                "username": "testuser",
            }
            results["signup"] = await tester.test_signup_flow(signup_data)
        
        # Test login
        if auth_config.test_login:
            login_creds = {
                "email": "test@example.com",
                "password": "TestPassword123!",
            }
            results["login"] = await tester.test_login_flow(login_creds)
        
        # Test logout
        if auth_config.test_logout:
            results["logout"] = await tester.test_logout_flow()
        
        # Test full workflow
        if auth_config.test_full_workflow:
            signup_data = {
                "email": "workflow@example.com",
                "password": "WorkflowPassword123!",
                "username": "workflowuser",
            }
            login_creds = {
                "email": "workflow@example.com",
                "password": "WorkflowPassword123!",
            }
            results["full_workflow"] = await tester.test_full_auth_workflow(
                signup_data=signup_data,
                login_credentials=login_creds,
            )
        
        return results
    
    async def test_otp_flows(self) -> Dict[str, Any]:
        """Test OTP-based authentication flows.
        
        Returns:
            OTP test results.
        """
        logger.info("Testing OTP flows")
        
        from devguardian.backend.testing.otp_tester import OTPTester
        
        otp_config = self.config.backend.otp
        tester = OTPTester(
            http_client=self.http_client,
            signup_endpoint=otp_config.signup_endpoint,
            verify_otp_endpoint=otp_config.verify_otp_endpoint,
            resend_otp_endpoint=otp_config.resend_otp_endpoint,
        )
        
        results = {}
        
        # Test OTP signup
        signup_data = {
            "username": "otptestuser",
            "name": "OTP Test User",
        }
        results["otp_signup"] = await tester.test_otp_signup_flow(
            user_data=signup_data,
            timeout=otp_config.email_timeout,
        )
        
        # Test OTP login
        results["otp_login"] = await tester.test_otp_login_flow(
            timeout=otp_config.email_timeout,
        )
        
        return results
    
    async def test_rate_limiting(self) -> Dict[str, Any]:
        """Test rate limiting on endpoints.
        
        Returns:
            Rate limiting test results.
        """
        logger.info("Testing rate limiting")
        
        from devguardian.backend.testing.rate_limiter import RateLimiterTester
        
        rate_config = self.config.backend.rate_limiting
        tester = RateLimiterTester(http_client=self.http_client)
        
        results = {}
        
        # Test configured endpoints
        for endpoint in rate_config.test_endpoints:
            expected_limit = rate_config.expected_limits.get(endpoint)
            
            endpoint_results = await tester.test_rate_limit_behavior(
                endpoint=endpoint,
                expected_limit=expected_limit,
            )
            results[endpoint] = endpoint_results
            
            # Test recovery if enabled
            if rate_config.test_recovery:
                recovery_results = await tester.test_rate_limit_recovery(
                    endpoint=endpoint,
                )
                results[f"{endpoint}_recovery"] = recovery_results
        
        return results
    
    async def generate_postman_collection(self) -> Optional[Path]:
        """Generate Postman collection from discovered endpoints.
        
        Returns:
            Path to generated Postman collection file, or None if generation failed.
        """
        try:
            from datetime import datetime
            from devguardian.documentation.postman_generator import PostmanGenerator
            
            project_id = await self._get_project_id()
            
            async with self.project_manager.get_db_session() as session:
                from devguardian.database.repositories import EndpointRepository
                endpoint_repo = EndpointRepository(session)
                
                # Create Postman generator
                postman_gen = PostmanGenerator(
                    endpoint_repo=endpoint_repo,
                    base_url=self.config.backend.base_url,
                )
                
                # Generate collection
                collection = await postman_gen.generate_collection(
                    project_id=project_id,
                    name=f"{self.config.project_name} API Collection",
                )
                
                # Save to runs directory
                run_timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
                runs_dir = self.project_manager.project_root / ".devguardian" / "runs" / f"run-{run_timestamp}"
                runs_dir.mkdir(parents=True, exist_ok=True)
                
                collection_path = runs_dir / "postman_collection.json"
                await postman_gen.save_collection(collection, collection_path)
                
                logger.info(f"Postman collection generated: {collection_path}")
                return collection_path
        
        except Exception as e:
            logger.error(f"Failed to generate Postman collection: {e}")
            return None
    
    async def close(self):
        """Close engine resources."""
        await self.http_client.close()

