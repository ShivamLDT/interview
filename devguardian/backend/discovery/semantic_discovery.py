"""Semantic endpoint discovery using vector embeddings and similarity search."""
import asyncio
from pathlib import Path
from typing import List, Dict, Optional, Any, Set
from dataclasses import dataclass
import json

try:
    from langchain_openai import OpenAIEmbeddings
    from langchain_community.vectorstores import Chroma
    # Try different import paths for text_splitter (LangChain version differences)
    try:
        from langchain.text_splitter import RecursiveCharacterTextSplitter
    except ImportError:
        try:
            from langchain_text_splitters import RecursiveCharacterTextSplitter
        except ImportError:
            from langchain_core.text_splitter import RecursiveCharacterTextSplitter
    # Try different import paths for Document
    try:
        from langchain.schema import Document
    except ImportError:
        try:
            from langchain_core.documents import Document
        except ImportError:
            from langchain.docstore.document import Document
    LANGCHAIN_AVAILABLE = True
    _LANGCHAIN_IMPORT_ERROR = None
except ImportError as e:
    LANGCHAIN_AVAILABLE = False
    _LANGCHAIN_IMPORT_ERROR = str(e)

from devguardian.utils.logger import get_logger
from devguardian.backend.discovery.codebase_chunker import CodebaseChunker

logger = get_logger(__name__)


@dataclass
class DiscoveredEndpoint:
    """Represents an endpoint discovered via semantic search."""
    method: str
    path: str
    full_url: str
    source_file: Optional[str] = None
    confidence: float = 0.0
    context: Optional[str] = None
    discovery_source: str = "semantic_search"


class SemanticEndpointDiscovery:
    """Discovers API endpoints using semantic search on codebase."""
    
    def __init__(
        self,
        project_root: Path,
        openai_api_key: Optional[str] = None,
        vector_db_path: Optional[Path] = None,
    ):
        """Initialize semantic endpoint discovery.
        
        Args:
            project_root: Root directory of the project.
            openai_api_key: OpenAI API key for embeddings.
            vector_db_path: Path to store ChromaDB database.
        """
        if not LANGCHAIN_AVAILABLE:
            error_msg = "LangChain dependencies not available. Install with: pip install langchain langchain-openai langchain-community chromadb"
            try:
                if '_LANGCHAIN_IMPORT_ERROR' in globals() and _LANGCHAIN_IMPORT_ERROR:
                    error_msg += f"\nImport error details: {_LANGCHAIN_IMPORT_ERROR}"
            except:
                pass
            raise ImportError(error_msg)
        
        self.project_root = Path(project_root)
        self.openai_api_key = openai_api_key
        
        # Set up vector DB path
        if vector_db_path is None:
            vector_db_path = self.project_root / ".devguardian" / "vector_db"
        self.vector_db_path = Path(vector_db_path)
        self.vector_db_path.mkdir(parents=True, exist_ok=True)
        
        # Initialize embeddings and vector store
        self.embeddings = None
        self.vector_store = None
        
        if not openai_api_key:
            logger.warning("OpenAI API key not provided. Semantic search will be disabled.")
        else:
            try:
                logger.debug("Initializing OpenAI embeddings...")
                self.embeddings = OpenAIEmbeddings(
                    model="text-embedding-3-small",
                    openai_api_key=openai_api_key,
                )
                logger.debug("Embeddings initialized, creating ChromaDB vector store...")
                
                # Check for pydantic-settings dependency (required for ChromaDB with Pydantic v2)
                try:
                    import pydantic_settings
                    logger.debug("pydantic-settings is available")
                except ImportError:
                    logger.warning("pydantic-settings is not installed. ChromaDB requires it for Pydantic v2 compatibility.")
                    logger.warning("To fix: pip install pydantic-settings")
                    logger.warning("Or reinstall the package: pip install -e .")
                
                # Initialize or load ChromaDB
                # Try new import first, fallback to old
                vector_store_created = False
                try:
                    from langchain_chroma import Chroma as ChromaNew
                    logger.debug("Attempting to use langchain_chroma.Chroma (new)")
                    self.vector_store = ChromaNew(
                        persist_directory=str(self.vector_db_path),
                        embedding_function=self.embeddings,
                        collection_name="endpoint_discovery",
                    )
                    vector_store_created = True
                    logger.debug("Successfully created vector store using langchain_chroma.Chroma (new)")
                except ImportError as import_err:
                    logger.debug(f"langchain_chroma not available ({import_err}), falling back to old import")
                    # Fallback to old import
                    try:
                        self.vector_store = Chroma(
                            persist_directory=str(self.vector_db_path),
                            embedding_function=self.embeddings,
                            collection_name="endpoint_discovery",
                        )
                        vector_store_created = True
                        logger.debug("Successfully created vector store using langchain_community.vectorstores.Chroma (old)")
                    except Exception as old_err:
                        # Suppress verbose errors - we have a fallback mechanism
                        error_msg = str(old_err)
                        if "chromadb" in error_msg.lower() or "pydantic" in error_msg.lower():
                            logger.warning("ChromaDB initialization failed (likely due to missing pydantic-settings). Semantic search will be disabled, but dependency graph will still be built from codebase.")
                            logger.debug(f"ChromaDB error details: {old_err}", exc_info=True)
                        else:
                            logger.warning(f"Failed to create vector store: {old_err}")
                        # Don't raise - allow fallback to codebase chunker
                        self.vector_store = None
                except Exception as new_err:
                    # Suppress verbose errors - we have a fallback mechanism
                    error_msg = str(new_err)
                    if "chromadb" in error_msg.lower() or "pydantic" in error_msg.lower():
                        logger.warning("ChromaDB initialization failed (likely due to missing pydantic-settings). Semantic search will be disabled, but dependency graph will still be built from codebase.")
                        logger.debug(f"ChromaDB error details: {new_err}", exc_info=True)
                    else:
                        logger.warning(f"Failed to create vector store with new import: {new_err}")
                    # Try old import as fallback
                    try:
                        logger.debug("Trying old import as fallback...")
                        self.vector_store = Chroma(
                            persist_directory=str(self.vector_db_path),
                            embedding_function=self.embeddings,
                            collection_name="endpoint_discovery",
                        )
                        vector_store_created = True
                        logger.debug("Successfully created vector store using old import after new import failed")
                    except Exception as fallback_err:
                        # Suppress verbose errors - we have a fallback mechanism
                        error_msg = str(fallback_err)
                        if "chromadb" in error_msg.lower() or "pydantic" in error_msg.lower() or "basesettings" in error_msg.lower():
                            logger.warning("ChromaDB initialization failed due to missing pydantic-settings dependency.")
                            logger.warning("To enable vector database: pip install pydantic-settings")
                            logger.warning("Or reinstall the package: pip install -e .")
                            logger.warning("Semantic search will be disabled, but dependency graph will still be built from codebase.")
                            logger.debug(f"ChromaDB error details: {fallback_err}", exc_info=True)
                        else:
                            logger.warning(f"Both new and old imports failed. Last error: {fallback_err}")
                        # Don't raise - allow fallback to codebase chunker
                        self.vector_store = None
                
                # Verify vector store is actually initialized
                if not vector_store_created or self.vector_store is None:
                    # Don't raise - allow fallback to codebase chunker
                    logger.warning("Vector store could not be created. Semantic search will be disabled, but dependency graph will still be built from codebase.")
                    self.vector_store = None
                else:
                    logger.info(f"Initialized ChromaDB at {self.vector_db_path}")
                    logger.debug(f"Vector store type: {type(self.vector_store)}")
                    logger.debug(f"Vector store object: {self.vector_store}")
                
                # Verify vector store is actually working (only if it was created)
                if self.vector_store is not None:
                    try:
                        # Try to access the collection to verify it's initialized
                        if hasattr(self.vector_store, '_collection'):
                            collection = self.vector_store._collection
                            logger.debug(f"Vector store collection verified: {collection is not None}")
                        else:
                            logger.warning("Vector store does not have _collection attribute")
                    except Exception as verify_error:
                        logger.warning(f"Vector store verification failed: {verify_error}")
                        # Don't fail completely, but log the issue
                
            except Exception as e:
                logger.error(f"Failed to initialize embeddings/vector store: {e}", exc_info=True)
                self.embeddings = None
                self.vector_store = None
        
        # Initialize codebase chunker
        self.chunker = CodebaseChunker(project_root)
        
        # Text splitter for code chunks
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=200,
            separators=["\n\n", "\n", " ", ""],
        )
    
    async def index_codebase(self, force_reindex: bool = False, include_full_structure: bool = True) -> int:
        """Index the codebase for semantic search.

        Args:
            force_reindex: If True, reindex even if already indexed.
            include_full_structure: If True, index entire codebase structure (controllers, models, services).

        Returns:
            Number of chunks indexed.
        """
        # Debug: Check vector store state
        logger.debug(f"index_codebase called: vector_store={self.vector_store is not None}, embeddings={self.embeddings is not None}")
        
        if self.vector_store is None:
            logger.warning("Vector store not initialized. Cannot index codebase.")
            logger.warning(f"Vector store state: embeddings={self.embeddings is not None}, vector_store={self.vector_store}")
            logger.warning(f"OpenAI API key present: {self.openai_api_key is not None and len(self.openai_api_key) > 0}")
            if not self.embeddings:
                logger.warning("Embeddings also not initialized. Check OpenAI API key.")
            return 0

        # Check if already indexed
        if not force_reindex:
            try:
                collection = self.vector_store._collection
                if collection and collection.count() > 0:
                    logger.info(f"Codebase already indexed ({collection.count()} chunks). Use force_reindex=True to reindex.")
                    return collection.count()
            except Exception:
                pass

        logger.info("Indexing codebase for semantic endpoint discovery...")

        # Extract route definitions from codebase
        route_chunks = await self.chunker.extract_route_chunks()
        logger.info(f"Extracted {len(route_chunks)} route chunks")

        # Extract full codebase structure if requested
        code_chunks = []
        if include_full_structure:
            logger.info("Extracting full codebase structure (controllers, models, services)...")
            code_chunks = await self.chunker.extract_codebase_structure()
            logger.info(f"Extracted {len(code_chunks)} code structure chunks")

        if not route_chunks and not code_chunks:
            logger.warning("No chunks found in codebase.")
            return 0

        # Create documents for vector store
        documents = []
        
        # Add route chunks
        for chunk in route_chunks:
            metadata = {
                "file_path": str(chunk.file_path.relative_to(self.project_root)),
                "file_type": chunk.file_type,
                "framework": chunk.framework,
                "chunk_type": "route",
                "line_start": chunk.line_start,
                "line_end": chunk.line_end,
                "route_path": chunk.route_path or "",
                "http_method": chunk.http_method or "",
                "handler_name": chunk.handler_name or "",
            }
            doc = Document(
                page_content=chunk.code_content,
                metadata=metadata,
            )
            documents.append(doc)
        
        # Add code structure chunks
        for chunk in code_chunks:
            metadata = {
                "file_path": str(chunk.file_path.relative_to(self.project_root)),
                "file_type": chunk.file_type,
                "chunk_type": chunk.chunk_type,
                "line_start": chunk.line_start,
                "line_end": chunk.line_end,
                "class_name": chunk.class_name or "",
                "function_name": chunk.function_name or "",
                "imports": ",".join(chunk.imports) if chunk.imports else "",
            }
            if chunk.metadata:
                metadata.update(chunk.metadata)
            
            doc = Document(
                page_content=chunk.code_content,
                metadata=metadata,
            )
            documents.append(doc)

        # Split documents if needed
        split_docs = []
        for doc in documents:
            splits = self.text_splitter.split_documents([doc])
            split_docs.extend(splits)

        # Add to vector store
        try:
            self.vector_store.add_documents(split_docs)
            self.vector_store.persist()
            total_chunks = len(route_chunks) + len(code_chunks)
            logger.info(f"Indexed {len(split_docs)} code chunks from {total_chunks} source chunks ({len(route_chunks)} routes, {len(code_chunks)} structure)")
            return len(split_docs)
        except Exception as e:
            logger.error(f"Failed to index codebase: {e}")
            return 0
    
    async def discover_endpoints(
        self,
        query: str = "API endpoints and routes",
        top_k: int = 50,
        min_confidence: float = 0.3,
    ) -> List[DiscoveredEndpoint]:
        """Discover endpoints using semantic search.
        
        Args:
            query: Search query (e.g., "user authentication endpoints").
            top_k: Number of results to return.
            min_confidence: Minimum similarity score threshold.
            
        Returns:
            List of discovered endpoints.
        """
        if not self.vector_store:
            logger.warning("Vector store not initialized. Cannot perform semantic search.")
            if not self.openai_api_key:
                logger.warning("OpenAI API key not set. Cannot initialize embeddings.")
            return []
        
        logger.info(f"Performing semantic search with query: '{query}' (top_k={top_k}, min_confidence={min_confidence})")
        
        try:
            # Perform similarity search
            results = self.vector_store.similarity_search_with_score(
                query,
                k=top_k,
            )
            
            discovered = []
            seen_paths: Set[tuple] = set()  # (method, path) tuples
            
            for doc, score in results:
                # Filter by confidence
                confidence = 1.0 - score  # Convert distance to similarity
                if confidence < min_confidence:
                    continue
                
                # Extract endpoint info from metadata
                metadata = doc.metadata
                route_path = metadata.get("route_path", "")
                http_method = metadata.get("http_method", "GET")
                
                # Try to extract path from code content if not in metadata
                if not route_path:
                    route_path = self._extract_path_from_content(doc.page_content)
                
                if not route_path:
                    continue
                
                # Normalize path
                if not route_path.startswith("/"):
                    route_path = f"/{route_path}"
                
                # Deduplicate
                key = (http_method.upper(), route_path)
                if key in seen_paths:
                    continue
                seen_paths.add(key)
                
                # Create discovered endpoint
                endpoint = DiscoveredEndpoint(
                    method=http_method.upper(),
                    path=route_path,
                    full_url=route_path,  # Will be combined with base_url later
                    source_file=metadata.get("file_path"),
                    confidence=confidence,
                    context=doc.page_content[:200],  # First 200 chars
                )
                discovered.append(endpoint)
            
            logger.info(f"Semantic search discovered {len(discovered)} endpoints (from {len(results)} search results)")
            if discovered:
                logger.info(f"Sample semantic endpoints: {[f'{ep.method} {ep.path}' for ep in discovered[:5]]}")
            return discovered
            
        except Exception as e:
            logger.error(f"Semantic search failed: {e}")
            return []
    
    def _extract_path_from_content(self, content: str) -> Optional[str]:
        """Extract route path from code content.
        
        Args:
            content: Code content string.
            
        Returns:
            Extracted path or None.
        """
        import re
        
        # Common patterns
        patterns = [
            r'path\s*[=\(]\s*["\']([^"\']+)["\']',  # Django: path("...")
            r'route\s*[=\(]\s*["\']([^"\']+)["\']',  # Flask: @app.route("...")
            r'@app\.(get|post|put|delete|patch)\s*\(["\']([^"\']+)["\']',  # FastAPI: @app.get("...")
            r'["\']([/][^"\']+)["\']',  # Generic: "/path"
        ]
        
        for pattern in patterns:
            match = re.search(pattern, content, re.IGNORECASE)
            if match:
                path = match.group(1) if len(match.groups()) > 0 else match.group(0)
                if path.startswith("/"):
                    return path
        
        return None
    
    async def discover_related_endpoints(
        self,
        known_endpoints: List[Dict[str, Any]],
        dependency_graph: Optional[Any] = None,
    ) -> List[DiscoveredEndpoint]:
        """Discover endpoints related to known endpoints using dependency graph and semantic search.
        
        Args:
            known_endpoints: List of known endpoints (dicts with 'method' and 'path').
            dependency_graph: Optional dependency graph to use for finding related endpoints.
            
        Returns:
            List of discovered related endpoints.
        """
        discovered = []
        
        # Strategy 1: Use dependency graph
        if dependency_graph:
            for endpoint in known_endpoints:
                method = endpoint.get("method", "GET")
                path = endpoint.get("path", "")
                
                # Get dependents from graph
                try:
                    dependents = dependency_graph.get_dependents(method, path)
                    for dep_method, dep_path in dependents:
                        discovered.append(DiscoveredEndpoint(
                            method=dep_method,
                            path=dep_path,
                            full_url=dep_path,
                            discovery_source="dependency_graph",
                            confidence=0.8,
                        ))
                except Exception as e:
                    logger.debug(f"Failed to get dependents from graph: {e}")
        
        # Strategy 2: Semantic search for related endpoints
        for endpoint in known_endpoints:
            path = endpoint.get("path", "")
            method = endpoint.get("method", "GET")
            
            # Create query from endpoint
            query = f"{method} {path} endpoint and related routes"
            related = await self.discover_endpoints(query, top_k=10, min_confidence=0.4)
            
            # Filter out the known endpoint itself
            for ep in related:
                if ep.path != path or ep.method != method:
                    discovered.append(ep)
        
        # Deduplicate
        seen = set()
        unique_discovered = []
        for ep in discovered:
            key = (ep.method, ep.path)
            if key not in seen:
                seen.add(key)
                unique_discovered.append(ep)
        
        return unique_discovered
    
    def get_index_stats(self) -> Dict[str, Any]:
        """Get statistics about the indexed codebase.
        
        Returns:
            Dictionary with index statistics.
        """
        if not self.vector_store:
            return {"indexed": False, "chunk_count": 0}
        
        try:
            collection = self.vector_store._collection
            if collection:
                return {
                    "indexed": True,
                    "chunk_count": collection.count(),
                    "vector_db_path": str(self.vector_db_path),
                }
        except Exception:
            pass
        
        return {"indexed": False, "chunk_count": 0}

