import asyncio
from typing import List, Set, Optional, Dict,Any
from urllib.parse import urljoin
from devguardian.utils.http_client import AsyncHttpClient, HttpResponse
from devguardian.database.repositories import EndpointRepository
from devguardian.backend.discovery.pattern_matcher import PatternMatcher
from devguardian.backend.discovery.url_pattern_converter import URLPatternConverter
from devguardian.utils.logger import get_logger
from pathlib import Path

logger = get_logger(__name__)


class EndpointDiscovery:
    """Discovers API endpoints via HTTP probing."""
    
   
    DEFAULT_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
    
 
    DEFAULT_PATTERNS = [
        "/",
        "/api/v1/*",
        "/api/*",
        "/v1/*",
        "/v2/*",
        "/admin/",
        "/api/admin/*",
        "/api/auth/*",
        "/api/accounts/*",
        "/api/users/*",
        "/api/posts/*",
        "/api/products/*",
        "/graphql",
        "/graphiql",
        "/health",
        "/status",
        "/healthcheck",
        "/ping",
        "/*",  
    ]
    
   
    COMMON_RESOURCES = [
        "users", "user", "items", "item", "products", "product",
        "orders", "order", "posts", "post", "comments", "comment",
        "auth", "login", "logout", "register", "profile", "settings",
        "accounts", "account", "categories", "category", "tags", "tag",
        "files", "file", "images", "image", "documents", "document",
        "admin", "dashboard", "api", "v1", "v2",
    ]
    
    def __init__(
        self,
        http_client: AsyncHttpClient,
        endpoint_repo: EndpointRepository,
        project_id: int,
        methods: Optional[List[str]] = None,
        patterns: Optional[List[str]] = None,
        max_concurrent: int = 20,
    ):
        """Initialize endpoint discovery.
        
        Args:
            http_client: Async HTTP client.
            endpoint_repo: Endpoint repository.
            project_id: Project ID.
            methods: HTTP methods to probe. Defaults to DEFAULT_METHODS.
            patterns: Path patterns to probe. Defaults to DEFAULT_PATTERNS.
            max_concurrent: Maximum concurrent probes.
        """
        self.http_client = http_client
        self.endpoint_repo = endpoint_repo
        self.project_id = project_id
        self.methods = methods or self.DEFAULT_METHODS
        self.patterns = patterns or self.DEFAULT_PATTERNS
        self.max_concurrent = max_concurrent
        self.semaphore = asyncio.Semaphore(max_concurrent)
        self.discovered_endpoints: Set[tuple] = set()  
        self.pattern_matcher = PatternMatcher()
        self.pattern_converter = URLPatternConverter()
    
    def _expand_patterns(self, patterns: List[str]) -> List[str]:
        """Expand wildcard patterns into concrete paths.
        
        Args:
            patterns: List of path patterns.
            
        Returns:
            List of expanded paths.
        """
        paths = []
        for pattern in patterns:
            expanded = self.pattern_matcher.expand_pattern(pattern, self.COMMON_RESOURCES)
            paths.extend(expanded)
        return paths
    
    async def _probe_endpoint(self, method: str, path: str) -> Optional[Dict]:
        """Probe a single endpoint.
        
        Args:
            method: HTTP method.
            path: Endpoint path.
            
        Returns:
            Endpoint info if discovered, None otherwise.
        """
        async with self.semaphore:
            try:
                # Make request
                try:
                    if method == "GET":
                        response = await self.http_client.get(path)
                    elif method == "POST":
                        response = await self.http_client.post(path, json={})
                    elif method == "PUT":
                        response = await self.http_client.put(path, json={})
                    elif method == "PATCH":
                        response = await self.http_client.patch(path, json={})
                    elif method == "DELETE":
                        response = await self.http_client.delete(path)
                    elif method == "OPTIONS":
                        response = await self.http_client.options(path)
                    else:
                        response = await self.http_client.request(method, path)
                except Exception as req_error:
                    # Log request errors with more detail
                    logger.debug(f"HTTP request failed for {method} {path}: {type(req_error).__name__}: {str(req_error)}")
                    # Return None to indicate probe failed
                    return None
                
                # Log response for debugging (first few or if status is interesting)
                if len(self.discovered_endpoints) < 5 or response.status_code not in [404, 0]:
                    logger.debug(f"Response for {method} {path}: status={response.status_code}, error={response.error if response.error else 'None'}")
                
                # Consider endpoint discovered if not 404
                # Also accept 405 (Method Not Allowed) as it means endpoint exists
                # Accept 403 (CSRF/Forbidden) as endpoint exists but needs auth/CSRF
                # Accept 500 (Server Error) as endpoint exists but has issues
                if response.status_code not in [404, 0]:
                    logger.debug(f"Endpoint candidate found: {method} {path} with status {response.status_code}")
                    # For Django, preserve trailing slashes to avoid APPEND_SLASH redirect issues
                    # Only normalize if it's not a Django-style path (with trailing slash)
                    # Root path should always be "/"
                    if path == "/":
                        normalized_path = "/"
                    elif path.endswith("/"):
                        # Preserve trailing slash for Django compatibility
                        normalized_path = path
                    else:
                        # For paths without trailing slash, keep as-is
                        # (Django will handle redirect if needed for GET, but POST will fail)
                        normalized_path = path
                    
                    full_url = f"{self.http_client.base_url}{normalized_path}"
                    endpoint_key = (method, full_url)
                    
                    if endpoint_key not in self.discovered_endpoints:
                        self.discovered_endpoints.add(endpoint_key)
                        logger.debug(f"Discovered: {method} {normalized_path} (status: {response.status_code})")
                        
                        return {
                            "method": method,
                            "path": normalized_path,
                            "full_url": full_url,
                            "status_code": response.status_code,
                            "auth_required": response.status_code in [401, 403],
                        }
            
            except Exception as e:
                # Log more details about failures for debugging
                error_msg = str(e)
                error_type = type(e).__name__
                logger.debug(f"Probe failed for {method} {path}: {error_type}: {error_msg}")
                # If it's a connection error, log at info level for visibility
                if "connection" in error_msg.lower() or "refused" in error_msg.lower() or "timeout" in error_msg.lower():
                    logger.warning(f"Connection issue probing {method} {path}: {error_msg}")
            
            return None
    
    async def _discover_via_options(self, path: str) -> Optional[List[str]]:
        """Use OPTIONS request to discover allowed methods for a path.
        
        Args:
            path: Endpoint path to probe.
            
        Returns:
            List of allowed HTTP methods, or None if endpoint doesn't exist.
        """
        try:
            response = await self.http_client.options(path)
            # If OPTIONS returns 200/204, check Allow header
            if response.status_code in [200, 204]:
                allow_header = response.headers.get("Allow", "")
                if allow_header:
                    methods = [m.strip().upper() for m in allow_header.split(",")]
                    return methods
                # If no Allow header but OPTIONS worked, endpoint exists
                return ["GET", "POST", "PUT", "DELETE", "PATCH"]  # Default assumption
            # 405 means method not allowed but endpoint exists
            elif response.status_code == 405:
                allow_header = response.headers.get("Allow", "")
                if allow_header:
                    methods = [m.strip().upper() for m in allow_header.split(",")]
                    return methods
        except Exception as e:
            logger.debug(f"OPTIONS probe failed for {path}: {e}")
        return None
    
    async def _ensure_csrf_token(self):
        """Ensure CSRF token is available for state-changing requests.
        
        This is called once before probing, not for every request.
        The token manager caches the token, so subsequent requests won't need to fetch it again.
        """
        # Check if we need CSRF tokens (for POST, PUT, PATCH, DELETE methods)
        needs_csrf = any(method in ["POST", "PUT", "PATCH", "DELETE"] for method in self.methods)
        if not needs_csrf:
            return
        
        # Try to get CSRF token via token manager if available (with timeout)
        # This will only make a GET request if the token is not cached
        # Token manager caches the token, so subsequent requests won't trigger GET /
        if hasattr(self.http_client, 'token_manager') and self.http_client.token_manager:
            try:
                token = await asyncio.wait_for(
                    self.http_client.token_manager.get_csrf_token(),
                    timeout=5.0  # 5 second timeout for CSRF token retrieval
                )
                if token:
                    logger.debug("CSRF token retrieved via token manager (cached or fresh)")
                else:
                    logger.debug("CSRF token not available (may not be needed for this framework)")
            except asyncio.TimeoutError:
                logger.debug("CSRF token retrieval timed out")
            except Exception as e:
                logger.debug(f"Failed to get CSRF token via token manager: {e}")
        
        # Don't make additional GET requests - token manager handles it with caching
        # The token manager will only make ONE GET / request if token is not cached
    
    async def discover(
        self,
        custom_paths: Optional[List[str]] = None,
        static_hints: Optional[List[Dict[str, Any]]] = None,
    ) -> List[Dict]:
        """Discover endpoints using multiple strategies.
        
        Args:
            custom_paths: Optional custom paths to probe in addition to patterns.
            static_hints: Optional endpoints discovered via static analysis.
            
        Returns:
            List of discovered endpoints.
        """
        logger.info(f"Starting endpoint discovery for project {self.project_id}")
        
        # Ensure CSRF token is available before making state-changing requests
        # This is critical for Django - we need the CSRF token even if auto-auth is skipped
        await self._ensure_csrf_token()
        
        discovered = []
        
        # Strategy 1: Use static analysis hints if available (most efficient)
        if static_hints:
            logger.info(f"Using {len(static_hints)} endpoints from static analysis")
            
            # Create probe tasks for all static hints (concurrent execution)
            async def probe_static_hint(hint):
                """Probe a single static hint endpoint."""
                hint_path = hint.get("path", "")
                # Normalize path - ensure it starts with / and handle trailing slashes
                if not hint_path.startswith("/"):
                    hint_path = f"/{hint_path}"
                
                hint_methods = hint.get("methods", ["GET"])
                results = []
                
                # Check if path contains URL pattern syntax (Django, REST, Express)
                if self.pattern_converter.is_pattern(hint_path):
                    # Convert pattern to concrete paths
                    concrete_paths = self.pattern_converter.convert_pattern_to_paths(hint_path, max_variations=3)
                    if not concrete_paths:
                        # If conversion failed, skip this hint
                        logger.warning(f"Failed to convert pattern {hint_path} to concrete paths - skipping")
                        return []
                    # Validate converted paths don't still contain patterns
                    valid_paths = [p for p in concrete_paths if not self.pattern_converter.is_pattern(p)]
                    if not valid_paths:
                        logger.warning(f"Pattern {hint_path} converted but all paths still contain patterns: {concrete_paths} - skipping")
                        return []
                    concrete_paths = valid_paths
                    logger.info(f"Converted pattern {hint_path} to {len(concrete_paths)} concrete paths: {concrete_paths}")
                else:
                    # Regular path - for Django, prefer trailing slash to avoid APPEND_SLASH issues
                    # If path already has trailing slash, use it; otherwise add it
                    if hint_path == "/":
                        concrete_paths = ["/"]
                    elif hint_path.endswith("/"):
                        # Path already has trailing slash - use it (Django prefers this)
                        concrete_paths = [hint_path]
                    else:
                        # Path without trailing slash - add it for Django compatibility
                        # Django's APPEND_SLASH will redirect GET but fail for POST
                        concrete_paths = [f"{hint_path}/"]
                
                # Log what we're probing (first few for debugging)
                if len(discovered) < 5:  # Only log first few to avoid spam
                    logger.debug(f"Probing static hint: {hint_path} -> {concrete_paths[:2]} with methods {hint_methods}")
                
                for method in hint_methods:
                    if method.upper() in self.methods:
                        try:
                            for path_variant in concrete_paths:
                                try:
                                    # Use timeout for each probe (use HTTP client's timeout + buffer)
                                    # The HTTP client already has its own timeout, but we add an extra buffer here
                                    probe_timeout = 15.0  # Give a bit more time than HTTP client timeout
                                    result = await asyncio.wait_for(
                                        self._probe_endpoint(method.upper(), path_variant),
                                        timeout=probe_timeout
                                    )
                                    if result:
                                        results.append(result)
                                        break  # Found valid endpoint, no need to try other variants
                                except asyncio.TimeoutError:
                                    # Log all timeouts for debugging - we need to see what's happening
                                    # But limit spam by only logging first few or if path looks suspicious
                                    if len(discovered) < 5 or self.pattern_converter.is_pattern(path_variant):
                                        logger.warning(f"Probe {method} {path_variant} timed out after {probe_timeout} seconds")
                                    continue
                                except Exception as e:
                                    logger.debug(f"Probe {method} {path_variant} error: {e}")
                                    continue
                        except Exception as e:
                            logger.debug(f"Probe {method} {hint_path} error: {e}")
                
                return results
            
            # Execute all static hint probes concurrently with progress logging
            total_hints = len(static_hints)
            logger.info(f"Probing {total_hints} static analysis endpoints concurrently...")
            
            # Process in batches to avoid overwhelming the server
            batch_size = 20
            for i in range(0, total_hints, batch_size):
                batch = static_hints[i:i + batch_size]
                batch_num = (i // batch_size) + 1
                total_batches = (total_hints + batch_size - 1) // batch_size
                logger.info(f"Processing batch {batch_num}/{total_batches} ({len(batch)} endpoints)")
                
                tasks = [probe_static_hint(hint) for hint in batch]
                batch_results = await asyncio.gather(*tasks, return_exceptions=True)
                
                # Flatten results
                for result in batch_results:
                    if isinstance(result, list):
                        for ep in result:
                            # Deduplicate by (method, path) before adding
                            ep_key = (ep.get("method"), ep.get("path"))
                            if not any(d.get("method") == ep.get("method") and d.get("path") == ep.get("path") for d in discovered):
                                discovered.append(ep)
                    elif isinstance(result, Exception):
                        logger.debug(f"Static hint probe exception: {result}")
            
            logger.info(f"Completed probing {total_hints} static analysis endpoints, found {len(discovered)} valid endpoints")
            
            # Log what was discovered
            if discovered:
                methods_count = {}
                for ep in discovered:
                    method = ep.get("method", "UNKNOWN")
                    methods_count[method] = methods_count.get(method, 0) + 1
                logger.info(f"Discovered endpoints by method: {methods_count}")
        
        # Strategy 2: Smart probing with hints (reduced scope)
        if not static_hints or len(discovered) < 10:  # If static analysis found few, do smart probing
            # Collect paths to probe (much smaller set)
            paths = []
            
            # Add custom paths if provided
            if custom_paths:
                paths.extend(custom_paths)
            
            # Add common paths only (not full expansion)
            common_paths = [
                "/",
                "/api/",
                "/api/v1/",
                "/health",
                "/status",
            ]
            paths.extend(common_paths)
            
            # If we have static hints, generate variations
            if static_hints:
                for hint in static_hints[:20]:  # Limit to first 20
                    base_path = hint.get("path", "")
                    if base_path:
                        # Normalize path
                        if not base_path.startswith("/"):
                            base_path = f"/{base_path}"
                        
                        # Check if path contains URL pattern syntax
                        if self.pattern_converter.is_pattern(base_path):
                            # Convert pattern to concrete paths
                            concrete_paths = self.pattern_converter.convert_pattern_to_paths(base_path, max_variations=3)
                            valid_paths = [p for p in concrete_paths if not self.pattern_converter.is_pattern(p)]
                            if valid_paths:
                                paths.extend(valid_paths)
                                logger.debug(f"Converted pattern {base_path} to {len(valid_paths)} concrete paths for smart probing")
                            # Skip adding the pattern itself
                            continue
                        else:
                            # Regular path - add as-is and with variations
                            paths.append(base_path)
                            # Add common variations
                            if not base_path.endswith("/"):
                                paths.append(f"{base_path}/")
                            if "/" in base_path:
                                # Try ID variations
                                parts = base_path.split("/")
                                if len(parts) > 1:
                                    paths.append(f"{'/'.join(parts[:-1])}/1")
            
            # Remove duplicates and filter out any remaining patterns
            paths = list(set([p for p in paths if not self.pattern_converter.is_pattern(p)]))
            
            # Limit total probes to reasonable number
            max_paths = 50  # Much smaller than before
            paths = paths[:max_paths]
            
            logger.info(f"Smart probing {len(paths)} paths with {len(self.methods)} methods ({len(paths) * len(self.methods)} total probes)")
            logger.debug(f"Paths to probe: {paths}")
            logger.debug(f"Methods to probe: {self.methods}")
            
            # Create probe tasks with timeout protection
            async def probe_with_timeout(method, path):
                """Probe endpoint with timeout."""
                try:
                    result = await asyncio.wait_for(
                        self._probe_endpoint(method, path),
                        timeout=15.0,  # 15 second timeout per probe (buffer over HTTP client timeout)
                    )
                    if result:
                        logger.info(f"✓ Discovered endpoint: {method} {path} (status: {result.get('status_code')})")
                    else:
                        logger.debug(f"✗ No endpoint found: {method} {path}")
                    return result
                except asyncio.TimeoutError:
                    logger.warning(f"Probe {method} {path} timed out after 15 seconds")
                    return None
                except Exception as e:
                    logger.debug(f"Probe {method} {path} failed: {type(e).__name__}: {str(e)}")
                    return None
            
            tasks = []
            for path in paths:
                for method in self.methods:
                    tasks.append(probe_with_timeout(method, path))
            
            # Execute probes concurrently
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # Filter successful discoveries
            for result in results:
                if isinstance(result, dict):
                    # Check if already discovered (deduplicate)
                    if not any(
                        d.get("method") == result.get("method") and d.get("path") == result.get("path")
                        for d in discovered
                    ):
                        discovered.append(result)
                elif isinstance(result, Exception):
                    logger.debug(f"Probe exception: {result}")
        
        logger.info(f"Discovered {len(discovered)} endpoints")
        
        # Log discovered endpoints for debugging
        if discovered:
            logger.info("Discovered endpoints:")
            for ep in discovered[:20]:  # Log first 20
                logger.info(f"  - {ep.get('method')} {ep.get('path')} (status: {ep.get('status_code')})")
            if len(discovered) > 20:
                logger.info(f"  ... and {len(discovered) - 20} more")
        else:
            logger.warning("No endpoints discovered! Check server connection and endpoint paths.")
            # Log some diagnostic info
            if static_hints:
                logger.info(f"Had {len(static_hints)} static hints but none resulted in discovered endpoints")
                logger.info("Sample static hints:")
                for hint in static_hints[:5]:
                    logger.info(f"  - {hint.get('path')} (methods: {hint.get('methods')})")
        
        # Store in database
        stored_endpoints = []
        for endpoint_info in discovered:
            try:
                endpoint = await self.endpoint_repo.get_or_create(
                    project_id=self.project_id,
                    method=endpoint_info["method"],
                    path=endpoint_info["path"],
                    full_url=endpoint_info["full_url"],
                    discovery_source=endpoint_info.get("discovery_source", "http_probing"),
                    discovery_metadata=endpoint_info.get("discovery_metadata"),
                )
                stored_endpoints.append(endpoint)
                logger.debug(f"Stored endpoint: {endpoint.method} {endpoint.path} (source: {endpoint.discovery_source})")
            except Exception as e:
                logger.error(f"Failed to store endpoint {endpoint_info.get('method')} {endpoint_info.get('path')}: {e}")
        
        logger.info(f"Stored {len(stored_endpoints)} endpoints in database")
        
        if len(stored_endpoints) != len(discovered):
            logger.warning(f"Mismatch: discovered {len(discovered)} endpoints but stored {len(stored_endpoints)}")
        
        return stored_endpoints
    
    async def discover_from_response(self, response: HttpResponse) -> List[str]:
        """Extract endpoint hints from response (HATEOAS, links).
        
        Args:
            response: HTTP response to analyze.
            
        Returns:
            List of discovered paths.
        """
        paths = []
        
        try:
            if isinstance(response.body, dict):
                # Look for common link patterns
                for key in ["links", "_links", "href", "url", "self"]:
                    if key in response.body:
                        value = response.body[key]
                        if isinstance(value, str) and value.startswith("/"):
                            paths.append(value)
                        elif isinstance(value, dict):
                            paths.extend(self._extract_paths_from_dict(value))
            
            # Check Link header
            if "link" in response.headers:
                # Parse Link header (simplified)
                link_header = response.headers["link"]
                # Basic extraction - could be improved
                if "href=" in link_header:
                    for part in link_header.split(","):
                        if "href=" in part:
                            href = part.split("href=")[1].strip().strip('"').strip("'")
                            if href.startswith("/"):
                                paths.append(href)
        
        except Exception as e:
            logger.debug(f"Failed to extract paths from response: {e}")
        
        return paths
    
    def _extract_paths_from_dict(self, data: Dict, max_depth: int = 3) -> List[str]:
        """Recursively extract paths from dictionary.
        
        Args:
            data: Dictionary to search.
            max_depth: Maximum recursion depth.
            
        Returns:
            List of paths found.
        """
        paths = []
        if max_depth <= 0:
            return paths
        
        for key, value in data.items():
            if isinstance(value, str) and value.startswith("/"):
                paths.append(value)
            elif isinstance(value, dict):
                paths.extend(self._extract_paths_from_dict(value, max_depth - 1))
            elif isinstance(value, list):
                for item in value:
                    if isinstance(item, dict):
                        paths.extend(self._extract_paths_from_dict(item, max_depth - 1))
        
        return paths

