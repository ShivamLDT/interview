"""Async HTTP client for DevGuardian backend engine."""
import asyncio
from typing import Optional, Dict, Any, List
from dataclasses import dataclass
from datetime import datetime
import httpx
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class HttpResponse:
    """Structured HTTP response."""
    status_code: int
    headers: Dict[str, str]
    body: Any  # JSON or raw bytes
    text: Optional[str] = None
    duration_ms: float = 0.0
    error: Optional[str] = None


class AsyncHttpClient:
    """Async HTTP client with retry, timeout, and concurrency support."""
    
    def __init__(
        self,
        base_url: str,
        timeout: int = 30,
        max_retries: int = 3,
        retry_delay: float = 1.0,
        default_headers: Optional[Dict[str, str]] = None,
        max_concurrent: int = 10,
    ):
        """Initialize async HTTP client.
        
        Args:
            base_url: Base URL for API.
            timeout: Request timeout in seconds.
            max_retries: Maximum number of retries.
            retry_delay: Delay between retries in seconds.
            default_headers: Default headers for all requests.
            max_concurrent: Maximum concurrent requests.
        """
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        # Don't reduce timeout - use what's configured (default 30 seconds is reasonable)
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.default_headers = default_headers or {}
        self.max_concurrent = max_concurrent
        
        # Create semaphore for concurrency control
        self.semaphore = asyncio.Semaphore(max_concurrent)
        
        # CSRF token storage for Django
        self.csrf_token: Optional[str] = None
        self.session_cookies: Dict[str, str] = {}
        
        # Create HTTP client with limits
        # Use configured timeout, but ensure connect timeout is reasonable
        connect_timeout = min(10.0, timeout * 0.3)  # 30% of total timeout or 10s, whichever is smaller
        # Create httpx client with cookies enabled
        # httpx automatically handles cookies from Set-Cookie headers in its cookie jar
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout, connect=connect_timeout),
            headers=self.default_headers,
            limits=httpx.Limits(max_keepalive_connections=max_concurrent, max_connections=max_concurrent * 2),
            follow_redirects=True,
        )
    
    async def _get_csrf_token(self) -> Optional[str]:
        """Get CSRF token (uses TokenManager if available, otherwise legacy method).
        
        Returns:
            CSRF token if found, None otherwise.
        """
        # Use token manager if available
        if self.token_manager:
            return await self.token_manager.get_csrf_token()
        
        # Legacy method (backward compatibility)
        if self.csrf_token:
            return self.csrf_token
        
        try:
            # Try to get CSRF token from a GET request using our own get method
            # This ensures proper async handling
            response = await self.get("/")
            # Django sets CSRF token in cookies
            # Note: HttpResponse doesn't have .cookies, check headers instead
            if hasattr(response, 'headers'):
                set_cookie = response.headers.get("Set-Cookie", "")
                if isinstance(set_cookie, list):
                    set_cookie = ", ".join(set_cookie)
                
                if "csrftoken" in set_cookie:
                    # Extract token from Set-Cookie header
                    import re
                    match = re.search(r'csrftoken=([^;,\s]+)', set_cookie)
                    if match:
                        self.csrf_token = match.group(1)
                        return self.csrf_token
        except Exception as e:
            try:
                error_msg = str(e)[:200]
                logger.debug(f"Failed to get CSRF token: {error_msg}")
            except Exception:
                pass
        
        return None
    
    async def _make_request(
        self,
        method: str,
        path: str,
        **kwargs,
    ) -> HttpResponse:
        """Make HTTP request with retry logic.
        
        Args:
            method: HTTP method.
            path: Request path.
            **kwargs: Additional request arguments.
            
        Returns:
            HttpResponse instance.
        """
        url = f"{self.base_url}{path}" if not path.startswith("http") else path
        start_time = datetime.now()
        
        # Handle authentication tokens (CSRF, JWT, etc.)
        # Only get CSRF token for state-changing methods (POST, PUT, PATCH, DELETE)
        # GET requests don't need CSRF tokens, so don't trigger token retrieval
        if self.token_manager:
            # Use token manager for all token handling
            # Token manager only retrieves CSRF token for state-changing methods
            auth_headers = await self.token_manager.get_auth_headers(method)
            auth_cookies = await self.token_manager.get_auth_cookies(method)
            
            # Merge with existing headers and cookies
            headers = kwargs.get("headers", {})
            headers.update(auth_headers)
            kwargs["headers"] = headers
            
            cookies = kwargs.get("cookies", {})
            # Also include session cookies from HTTP client (CRITICAL for CSRF)
            cookies.update(self.session_cookies)
            cookies.update(auth_cookies)
            kwargs["cookies"] = cookies
            
            # CRITICAL: Also update httpx's cookie jar to ensure cookies are sent
            # httpx maintains its own cookie jar, and we need to sync our session_cookies to it
            # httpx.Cookies is dict-like, so we can set cookies directly
            if self.session_cookies:
                for cookie_name, cookie_value in self.session_cookies.items():
                    # Set cookie in httpx's cookie jar (httpx.Cookies supports dict-like assignment)
                    try:
                        self.client.cookies[cookie_name] = cookie_value
                    except Exception:
                        # Fallback: try using set() method if available
                        try:
                            self.client.cookies.set(cookie_name, cookie_value)
                        except Exception:
                            pass
            if auth_cookies:
                for cookie_name, cookie_value in auth_cookies.items():
                    # Set cookie in httpx's cookie jar
                    try:
                        self.client.cookies[cookie_name] = cookie_value
                    except Exception:
                        # Fallback: try using set() method if available
                        try:
                            self.client.cookies.set(cookie_name, cookie_value)
                        except Exception:
                            pass
        elif method in ["POST", "PUT", "PATCH", "DELETE"]:
            # Legacy CSRF handling (backward compatibility)
            # Only get CSRF token for state-changing methods
            csrf_token = await self._get_csrf_token()
            if csrf_token:
                # Add CSRF token to headers
                headers = kwargs.get("headers", {})
                headers["X-CSRFToken"] = csrf_token
                kwargs["headers"] = headers
                # Also set cookie
                cookies = kwargs.get("cookies", {})
                cookies["csrftoken"] = csrf_token
                kwargs["cookies"] = cookies
        
        for attempt in range(self.max_retries + 1):
            response_task = None
            try:
                async with self.semaphore:
                    # Add timeout to prevent hanging
                    # Create the request coroutine
                    request_coro = self.client.request(method, url, **kwargs)
                    # Wrap it in wait_for to ensure it's properly awaited
                    response_task = asyncio.create_task(
                        asyncio.wait_for(
                            request_coro,
                            timeout=self.timeout + 5.0,  # Add buffer to timeout
                        )
                    )
                    response = await response_task
                    
                    # CRITICAL: Extract and store cookies from response
                    # httpx automatically stores cookies from Set-Cookie headers in its cookie jar,
                    # but we also need to sync them to our session_cookies dict for manual access
                    # httpx response.cookies is a Cookies object that can be iterated
                    try:
                        # Method 1: Iterate over cookies (httpx.Cookies is iterable)
                        for cookie_name, cookie_value in response.cookies.items():
                            # Store in our session_cookies dict
                            self.session_cookies[cookie_name] = cookie_value
                            # Also update CSRF token if it's a CSRF cookie
                            if cookie_name == "csrftoken":
                                self.csrf_token = cookie_value
                                logger.debug(f"Extracted csrftoken from response cookies: {cookie_value[:10]}...")
                    except Exception as cookie_error:
                        # Fallback: try accessing via get() method
                        try:
                            csrf_value = response.cookies.get("csrftoken")
                            if csrf_value:
                                self.session_cookies['csrftoken'] = csrf_value
                                self.csrf_token = csrf_value
                                logger.debug(f"Extracted csrftoken via get(): {csrf_value[:10]}...")
                        except Exception:
                            logger.debug(f"Could not extract cookies from response: {cookie_error}")
                    
                    # Also check Set-Cookie headers (fallback if cookie jar access fails)
                    if hasattr(response, 'headers'):
                        set_cookie_headers = response.headers.get("Set-Cookie", "")
                        if isinstance(set_cookie_headers, list):
                            set_cookie_headers = ", ".join(set_cookie_headers)
                        if "csrftoken" in set_cookie_headers:
                            import re
                            match = re.search(r'csrftoken=([^;,\s]+)', set_cookie_headers)
                            if match:
                                csrf_value = match.group(1)
                                self.session_cookies['csrftoken'] = csrf_value
                                self.csrf_token = csrf_value
                                logger.debug(f"Extracted csrftoken from Set-Cookie header: {csrf_value[:10]}...")
                    
                    duration = (datetime.now() - start_time).total_seconds() * 1000
                    
                    # Try to parse JSON
                    body = None
                    text = None
                    try:
                        body = response.json()
                    except Exception:
                        text = response.text
                        body = text
                    
                    return HttpResponse(
                        status_code=response.status_code,
                        headers=dict(response.headers),
                        body=body,
                        text=text,
                        duration_ms=duration,
                    )
            
            except (httpx.TimeoutException, asyncio.TimeoutError) as e:
                # Cancel the task if it exists and wasn't completed
                if response_task and not response_task.done():
                    response_task.cancel()
                    try:
                        await response_task
                    except (asyncio.CancelledError, Exception):
                        pass
                
                if attempt < self.max_retries:
                    await asyncio.sleep(self.retry_delay * (attempt + 1))
                    continue
                duration = (datetime.now() - start_time).total_seconds() * 1000
                return HttpResponse(
                    status_code=0,
                    headers={},
                    body=None,
                    duration_ms=duration,
                    error=f"Timeout: {str(e)}",
                )
            
            except (httpx.ConnectError, httpx.ConnectTimeout, ConnectionError) as e:
                # Cancel the task if it exists and wasn't completed
                if response_task and not response_task.done():
                    response_task.cancel()
                    try:
                        await response_task
                    except (asyncio.CancelledError, Exception):
                        pass
                
                # Handle connection errors (broken pipe, connection refused, etc.)
                if attempt < self.max_retries:
                    await asyncio.sleep(self.retry_delay * (attempt + 1))
                    continue
                duration = (datetime.now() - start_time).total_seconds() * 1000
                return HttpResponse(
                    status_code=0,
                    headers={},
                    body=None,
                    duration_ms=duration,
                    error=f"Connection error: {str(e)}",
                )
            
            except Exception as e:
                # Cancel the task if it exists and wasn't completed
                if response_task and not response_task.done():
                    response_task.cancel()
                    try:
                        await response_task
                    except (asyncio.CancelledError, Exception):
                        pass
                
                if attempt < self.max_retries:
                    await asyncio.sleep(self.retry_delay * (attempt + 1))
                    continue
                duration = (datetime.now() - start_time).total_seconds() * 1000
                return HttpResponse(
                    status_code=0,
                    headers={},
                    body=None,
                    duration_ms=duration,
                    error=str(e),
                )
        
        # Should never reach here
        return HttpResponse(
            status_code=0,
            headers={},
            body=None,
            duration_ms=0.0,
            error="Max retries exceeded",
        )
    
    async def get(self, path: str, headers: Optional[Dict[str, str]] = None, **kwargs) -> HttpResponse:
        """Make GET request.
        
        Args:
            path: Request path.
            headers: Optional request headers.
            **kwargs: Additional request arguments.
            
        Returns:
            HttpResponse instance.
        """
        request_headers = {**self.default_headers, **(headers or {})}
        return await self._make_request("GET", path, headers=request_headers, **kwargs)
    
    async def post(self, path: str, json: Optional[Dict] = None, headers: Optional[Dict[str, str]] = None, **kwargs) -> HttpResponse:
        """Make POST request.
        
        Args:
            path: Request path.
            json: Optional JSON body.
            headers: Optional request headers.
            **kwargs: Additional request arguments.
            
        Returns:
            HttpResponse instance.
        """
        request_headers = {**self.default_headers, **(headers or {})}
        return await self._make_request("POST", path, json=json, headers=request_headers, **kwargs)
    
    async def put(self, path: str, json: Optional[Dict] = None, headers: Optional[Dict[str, str]] = None, **kwargs) -> HttpResponse:
        """Make PUT request.
        
        Args:
            path: Request path.
            json: Optional JSON body.
            headers: Optional request headers.
            **kwargs: Additional request arguments.
            
        Returns:
            HttpResponse instance.
        """
        request_headers = {**self.default_headers, **(headers or {})}
        return await self._make_request("PUT", path, json=json, headers=request_headers, **kwargs)
    
    async def patch(self, path: str, json: Optional[Dict] = None, headers: Optional[Dict[str, str]] = None, **kwargs) -> HttpResponse:
        """Make PATCH request.
        
        Args:
            path: Request path.
            json: Optional JSON body.
            headers: Optional request headers.
            **kwargs: Additional request arguments.
            
        Returns:
            HttpResponse instance.
        """
        request_headers = {**self.default_headers, **(headers or {})}
        return await self._make_request("PATCH", path, json=json, headers=request_headers, **kwargs)
    
    async def delete(self, path: str, headers: Optional[Dict[str, str]] = None, **kwargs) -> HttpResponse:
        """Make DELETE request.
        
        Args:
            path: Request path.
            headers: Optional request headers.
            **kwargs: Additional request arguments.
            
        Returns:
            HttpResponse instance.
        """
        request_headers = {**self.default_headers, **(headers or {})}
        return await self._make_request("DELETE", path, headers=request_headers, **kwargs)
    
    async def options(self, path: str, headers: Optional[Dict[str, str]] = None, **kwargs) -> HttpResponse:
        """Make OPTIONS request.
        
        Args:
            path: Request path.
            headers: Optional request headers.
            **kwargs: Additional request arguments.
            
        Returns:
            HttpResponse instance.
        """
        request_headers = {**self.default_headers, **(headers or {})}
        return await self._make_request("OPTIONS", path, headers=request_headers, **kwargs)
    
    async def request(self, method: str, path: str, **kwargs) -> HttpResponse:
        """Make generic HTTP request.
        
        Args:
            method: HTTP method.
            path: Request path.
            **kwargs: Additional request arguments.
            
        Returns:
            HttpResponse instance.
        """
        return await self._make_request(method.upper(), path, **kwargs)
    
    async def close(self):
        """Close HTTP client."""
        await self.client.aclose()
    
    async def __aenter__(self):
        """Async context manager entry."""
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()

