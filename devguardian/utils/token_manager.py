"""Token management for different authentication frameworks."""
import asyncio
from typing import Dict, Optional, Any, List
from datetime import datetime, timedelta
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class TokenManager:
    """Manages authentication tokens for different frameworks."""
    
    def __init__(
        self,
        framework: Optional[str] = None,
        base_url: str = "",
        http_client=None,
    ):
        """Initialize token manager.
        
        Args:
            framework: Framework name (django, flask, fastapi, express, etc.).
            base_url: Base URL for API.
            http_client: HTTP client instance for token requests.
        """
        self.framework = framework or ""
        self.base_url = base_url.rstrip("/")
        self.http_client = http_client
        
        # Token storage
        self.csrf_token: Optional[str] = None
        self.csrf_token_expiry: Optional[datetime] = None
        
        # Lock to prevent concurrent CSRF token retrieval
        self._csrf_lock = asyncio.Lock()
        self.jwt_token: Optional[str] = None
        self.jwt_token_expiry: Optional[datetime] = None
        self.bearer_token: Optional[str] = None
        self.bearer_token_expiry: Optional[datetime] = None
        self.oauth2_token: Optional[str] = None
        self.oauth2_token_expiry: Optional[datetime] = None
        self.session_token: Optional[str] = None
        self.session_token_expiry: Optional[datetime] = None
        self.api_key: Optional[str] = None
        self.api_key_expiry: Optional[datetime] = None
        
        # Framework-specific token storage
        self.rails_authenticity_token: Optional[str] = None
        self.aspnet_antiforgery_token: Optional[str] = None
        
        # Manual token configuration
        self.manual_tokens: Dict[str, Dict[str, Any]] = {}
        
        # Framework-specific token header names
        self.FRAMEWORK_CSRF_HEADERS = {
            "django": "X-CSRFToken",
            "flask": "X-CSRFToken",
            "fastapi": "X-CSRF-Token",
            "express": "X-CSRF-Token",
            "rails": "X-CSRF-Token",
            "aspnet": "X-CSRF-TOKEN",
            "laravel": "X-CSRF-TOKEN",
            "spring": "X-CSRF-TOKEN",
        }
        
        # Framework-specific CSRF cookie names
        self.FRAMEWORK_CSRF_COOKIES = {
            "django": "csrftoken",
            "flask": "csrf_token",
            "fastapi": "csrf_token",
            "express": "_csrf",
            "rails": "csrf-token",
            "aspnet": "__RequestVerificationToken",
            "laravel": "XSRF-TOKEN",
            "spring": "XSRF-TOKEN",
        }
    
    def configure_manual_token(
        self,
        token_type: str,
        token_value: str,
        header_name: str,
        expiry_seconds: Optional[int] = None,
    ) -> None:
        """Configure a manual token.
        
        Args:
            token_type: Token type (csrf, jwt, bearer, custom).
            token_value: Token value.
            header_name: Header name to use (e.g., 'X-CSRFToken', 'Authorization').
            expiry_seconds: Optional expiry time in seconds.
        """
        expiry = None
        if expiry_seconds:
            expiry = datetime.now() + timedelta(seconds=expiry_seconds)
        
        self.manual_tokens[token_type] = {
            "value": token_value,
            "header_name": header_name,
            "expiry": expiry,
        }
        
        logger.info(f"Configured manual {token_type} token")
    
    async def get_csrf_token(self) -> Optional[str]:
        """Get CSRF token (framework-specific).
        
        Uses a lock to prevent concurrent GET / requests when multiple
        requests try to retrieve the token at the same time.
        
        Returns:
            CSRF token if available, None otherwise.
        """
        # Check manual token first
        if "csrf" in self.manual_tokens:
            token_config = self.manual_tokens["csrf"]
            if token_config["expiry"] and datetime.now() > token_config["expiry"]:
                logger.warning("Manual CSRF token expired")
                return None
            return token_config["value"]
        
        # Check cached token (avoid repeated GET / requests)
        if self.csrf_token and self.csrf_token_expiry:
            if datetime.now() < self.csrf_token_expiry:
                logger.debug("Using cached CSRF token (no GET / request needed)")
                return self.csrf_token
            else:
                # Token expired, clear it
                logger.debug("CSRF token expired, will refresh")
                self.csrf_token = None
                self.csrf_token_expiry = None
        
        # Use lock to prevent concurrent token retrieval
        async with self._csrf_lock:
            # Double-check cache after acquiring lock (another request might have fetched it)
            if self.csrf_token and self.csrf_token_expiry:
                if datetime.now() < self.csrf_token_expiry:
                    logger.debug("CSRF token was fetched by another request while waiting for lock")
                    return self.csrf_token
            
            # Framework-specific token retrieval
            framework_lower = self.framework.lower() if self.framework else ""
            
            if framework_lower == "django":
                return await self._get_django_csrf_token()
            elif framework_lower == "flask":
                return await self._get_flask_csrf_token()
            elif framework_lower == "rails":
                return await self._get_rails_csrf_token()
            elif framework_lower in ["aspnet", "asp.net"]:
                return await self._get_aspnet_csrf_token()
            elif framework_lower == "laravel":
                return await self._get_laravel_csrf_token()
            elif framework_lower == "express":
                return await self._get_express_csrf_token()
            elif framework_lower in ["fastapi", "spring", "springboot"]:
                return await self._get_generic_csrf_token()
            else:
                # Try generic method for unknown frameworks
                return await self._get_generic_csrf_token()
    
    async def _get_django_csrf_token(self) -> Optional[str]:
        """Get Django CSRF token.
        
        Returns:
            CSRF token if found, None otherwise.
        """
        if not self.http_client:
            return None
        
        try:
            # Django sets CSRF token in cookies on GET requests
            response = await self.http_client.get("/")
            
            # Check response cookies (httpx response.cookies is a Cookies object, not a dict)
            # Try to get csrftoken from cookies using .get() method
            if hasattr(response, 'cookies'):
                try:
                    # Method 1: Try .get() method (works for httpx Cookies)
                    csrf_value = response.cookies.get("csrftoken")
                    if csrf_value:
                        self.csrf_token = csrf_value
                        self.csrf_token_expiry = datetime.now() + timedelta(hours=1)
                        logger.debug(f"Retrieved Django CSRF token from response.cookies.get(): {self.csrf_token[:10]}...")
                        # CRITICAL: Set the cookie in the HTTP client's session_cookies
                        if self.http_client and hasattr(self.http_client, 'session_cookies'):
                            self.http_client.session_cookies['csrftoken'] = self.csrf_token
                            logger.debug("Set csrftoken cookie in HTTP client session_cookies")
                        return self.csrf_token
                except Exception:
                    # Method 2: Try iterating over cookies
                    try:
                        for cookie_name, cookie_value in response.cookies.items():
                            if cookie_name == "csrftoken":
                                self.csrf_token = cookie_value
                                self.csrf_token_expiry = datetime.now() + timedelta(hours=1)
                                logger.debug(f"Retrieved Django CSRF token from response.cookies.items(): {self.csrf_token[:10]}...")
                                # CRITICAL: Set the cookie in the HTTP client's session_cookies
                                if self.http_client and hasattr(self.http_client, 'session_cookies'):
                                    self.http_client.session_cookies['csrftoken'] = self.csrf_token
                                    logger.debug("Set csrftoken cookie in HTTP client session_cookies")
                                return self.csrf_token
                    except Exception:
                        pass
            
            # Check Set-Cookie header (fallback method)
            if hasattr(response, 'headers'):
                # Check all Set-Cookie headers (can be a list)
                set_cookie_headers = response.headers.get("Set-Cookie", "")
                if isinstance(set_cookie_headers, list):
                    set_cookie_headers = ", ".join(set_cookie_headers)
                
                if "csrftoken" in set_cookie_headers:
                    import re
                    # Match csrftoken=value (before semicolon)
                    match = re.search(r'csrftoken=([^;,\s]+)', set_cookie_headers)
                    if match:
                        self.csrf_token = match.group(1)
                        self.csrf_token_expiry = datetime.now() + timedelta(hours=1)
                        logger.debug(f"Retrieved Django CSRF token from Set-Cookie header: {self.csrf_token[:10]}...")
                        
                        # CRITICAL: Set the cookie in the HTTP client's session_cookies
                        # Django requires the csrftoken cookie to be present in requests, not just the header
                        if self.http_client and hasattr(self.http_client, 'session_cookies'):
                            self.http_client.session_cookies['csrftoken'] = self.csrf_token
                            logger.debug("Set csrftoken cookie in HTTP client session_cookies")
                        
                        return self.csrf_token
        except Exception as e:
            # Use safe string conversion to prevent recursion errors
            try:
                error_msg = str(e)[:200]  # Limit length to prevent issues
                logger.debug(f"Failed to get Django CSRF token: {error_msg}")
            except Exception:
                # If even logging fails, just pass silently
                pass
        
        return None
    
    async def _get_flask_csrf_token(self) -> Optional[str]:
        """Get Flask CSRF token (Flask-WTF).
        
        Returns:
            CSRF token if found, None otherwise.
        """
        if not self.http_client:
            return None
        
        try:
            response = await self.http_client.get("/")
            
            # Flask-WTF uses 'csrf_token' cookie
            if hasattr(response, 'headers'):
                set_cookie = response.headers.get("Set-Cookie", "")
                if isinstance(set_cookie, list):
                    set_cookie = ", ".join(set_cookie)
                
                # Try Flask cookie names
                for cookie_name in ['csrf_token', 'csrf-token']:
                    import re
                    pattern = rf'{cookie_name}=([^;,\s]+)'
                    match = re.search(pattern, set_cookie, re.IGNORECASE)
                    if match:
                        self.csrf_token = match.group(1)
                        self.csrf_token_expiry = datetime.now() + timedelta(hours=1)
                        return self.csrf_token
        except Exception as e:
            try:
                error_msg = str(e)[:200]
                logger.debug(f"Failed to get Flask CSRF token: {error_msg}")
            except Exception:
                pass
        
        return None
    
    async def _get_rails_csrf_token(self) -> Optional[str]:
        """Get Rails authenticity token.
        
        Returns:
            CSRF token if found, None otherwise.
        """
        if not self.http_client:
            return None
        
        try:
            response = await self.http_client.get("/")
            
            # Rails uses 'csrf-token' in meta tag or cookie
            if hasattr(response, 'headers'):
                set_cookie = response.headers.get("Set-Cookie", "")
                if isinstance(set_cookie, list):
                    set_cookie = ", ".join(set_cookie)
                
                import re
                # Try Rails cookie name
                match = re.search(r'csrf-token=([^;,\s]+)', set_cookie, re.IGNORECASE)
                if match:
                    self.csrf_token = match.group(1)
                    self.csrf_token_expiry = datetime.now() + timedelta(hours=1)
                    return self.csrf_token
        except Exception as e:
            try:
                error_msg = str(e)[:200]
                logger.debug(f"Failed to get Rails CSRF token: {error_msg}")
            except Exception:
                pass
        
        return None
    
    async def _get_aspnet_csrf_token(self) -> Optional[str]:
        """Get ASP.NET Core anti-forgery token.
        
        Returns:
            CSRF token if found, None otherwise.
        """
        if not self.http_client:
            return None
        
        try:
            response = await self.http_client.get("/")
            
            # ASP.NET uses '__RequestVerificationToken' cookie
            if hasattr(response, 'headers'):
                set_cookie = response.headers.get("Set-Cookie", "")
                if isinstance(set_cookie, list):
                    set_cookie = ", ".join(set_cookie)
                
                import re
                match = re.search(r'__RequestVerificationToken=([^;,\s]+)', set_cookie, re.IGNORECASE)
                if match:
                    self.csrf_token = match.group(1)
                    self.csrf_token_expiry = datetime.now() + timedelta(hours=1)
                    return self.csrf_token
        except Exception as e:
            try:
                error_msg = str(e)[:200]
                logger.debug(f"Failed to get ASP.NET CSRF token: {error_msg}")
            except Exception:
                pass
        
        return None
    
    async def _get_laravel_csrf_token(self) -> Optional[str]:
        """Get Laravel CSRF token.
        
        Returns:
            CSRF token if found, None otherwise.
        """
        if not self.http_client:
            return None
        
        try:
            response = await self.http_client.get("/")
            
            # Laravel uses 'XSRF-TOKEN' cookie
            if hasattr(response, 'headers'):
                set_cookie = response.headers.get("Set-Cookie", "")
                if isinstance(set_cookie, list):
                    set_cookie = ", ".join(set_cookie)
                
                import re
                match = re.search(r'XSRF-TOKEN=([^;,\s]+)', set_cookie, re.IGNORECASE)
                if match:
                    self.csrf_token = match.group(1)
                    self.csrf_token_expiry = datetime.now() + timedelta(hours=1)
                    return self.csrf_token
        except Exception as e:
            try:
                error_msg = str(e)[:200]
                logger.debug(f"Failed to get Laravel CSRF token: {error_msg}")
            except Exception:
                pass
        
        return None
    
    async def _get_express_csrf_token(self) -> Optional[str]:
        """Get Express.js CSRF token (csurf middleware).
        
        Returns:
            CSRF token if found, None otherwise.
        """
        if not self.http_client:
            return None
        
        try:
            response = await self.http_client.get("/")
            
            # Express uses '_csrf' cookie
            if hasattr(response, 'headers'):
                set_cookie = response.headers.get("Set-Cookie", "")
                if isinstance(set_cookie, list):
                    set_cookie = ", ".join(set_cookie)
                
                import re
                match = re.search(r'_csrf=([^;,\s]+)', set_cookie, re.IGNORECASE)
                if match:
                    self.csrf_token = match.group(1)
                    self.csrf_token_expiry = datetime.now() + timedelta(hours=1)
                    return self.csrf_token
        except Exception as e:
            try:
                error_msg = str(e)[:200]
                logger.debug(f"Failed to get Express CSRF token: {error_msg}")
            except Exception:
                pass
        
        return None
    
    async def _get_generic_csrf_token(self) -> Optional[str]:
        """Get generic CSRF token (for unknown frameworks).
        
        Returns:
            CSRF token if found, None otherwise.
        """
        if not self.http_client:
            return None
        
        try:
            response = await self.http_client.get("/")
            
            # Check for common CSRF token patterns
            if hasattr(response, 'headers'):
                set_cookie = response.headers.get("Set-Cookie", "")
                if isinstance(set_cookie, list):
                    set_cookie = ", ".join(set_cookie)
                
                import re
                # Try all common CSRF cookie names
                csrf_patterns = [
                    r'csrf[_-]?token=([^;,\s]+)',
                    r'XSRF[_-]?TOKEN=([^;,\s]+)',
                    r'_csrf=([^;,\s]+)',
                ]
                
                for pattern in csrf_patterns:
                    match = re.search(pattern, set_cookie, re.IGNORECASE)
                    if match:
                        self.csrf_token = match.group(1)
                        self.csrf_token_expiry = datetime.now() + timedelta(hours=1)
                        return self.csrf_token
        except Exception as e:
            # Use safe string conversion to prevent recursion errors
            try:
                error_msg = str(e)[:200]  # Limit length to prevent issues
                logger.debug(f"Failed to get generic CSRF token: {error_msg}")
            except Exception:
                # If even logging fails, just pass silently
                pass
        
        return None
    
    async def get_jwt_token(
        self,
        login_endpoint: Optional[str] = None,
        credentials: Optional[Dict[str, str]] = None,
    ) -> Optional[str]:
        """Get JWT token (from login endpoint or manual config).
        
        Args:
            login_endpoint: Optional login endpoint to get token from.
            credentials: Optional login credentials.
            
        Returns:
            JWT token if available, None otherwise.
        """
        # Check manual token first
        if "jwt" in self.manual_tokens:
            token_config = self.manual_tokens["jwt"]
            if token_config["expiry"] and datetime.now() > token_config["expiry"]:
                logger.warning("Manual JWT token expired")
                return None
            return token_config["value"]
        
        # Check cached token
        if self.jwt_token and self.jwt_token_expiry:
            if datetime.now() < self.jwt_token_expiry:
                return self.jwt_token
        
        # Get token from login endpoint if provided
        if login_endpoint and credentials and self.http_client:
            try:
                response = await self.http_client.post(
                    login_endpoint,
                    json=credentials,
                )
                
                if response.status_code == 200:
                    # Try to extract JWT from response
                    body = response.body if hasattr(response, 'body') else {}
                    if isinstance(body, dict):
                        # Common JWT token field names
                        for field in ['token', 'access_token', 'jwt_token', 'jwt']:
                            if field in body:
                                self.jwt_token = body[field]
                                # Default JWT expiry: 1 hour
                                self.jwt_token_expiry = datetime.now() + timedelta(hours=1)
                                return self.jwt_token
            except Exception as e:
                logger.debug(f"Failed to get JWT token from login: {e}")
        
        return None
    
    async def extract_tokens_from_response(self, response: Any) -> Dict[str, Any]:
        """Extract all possible tokens from a login/authentication response.
        
        Args:
            response: HTTP response object.
            
        Returns:
            Dictionary of extracted tokens.
        """
        extracted = {}
        
        if not hasattr(response, 'body') and not hasattr(response, 'headers'):
            return extracted
        
        # Extract from response body
        if hasattr(response, 'body') and isinstance(response.body, dict):
            body = response.body
            
            # JWT/OAuth2 tokens
            token_fields = [
                'token', 'access_token', 'jwt_token', 'jwt', 'accessToken',
                'auth_token', 'authToken', 'bearer_token', 'bearerToken',
                'oauth_token', 'oauthToken', 'id_token', 'idToken'
            ]
            
            for field in token_fields:
                if field in body:
                    token_value = body[field]
                    if isinstance(token_value, str) and len(token_value) > 10:  # Valid token
                        if 'jwt' in field.lower() or field == 'token':
                            extracted['jwt_token'] = token_value
                        elif 'oauth' in field.lower():
                            extracted['oauth2_token'] = token_value
                        elif 'bearer' in field.lower():
                            extracted['bearer_token'] = token_value
                        else:
                            extracted['jwt_token'] = token_value  # Default to JWT
            
            # API keys
            if 'api_key' in body or 'apikey' in body:
                extracted['api_key'] = body.get('api_key') or body.get('apikey')
        
        # Extract from headers
        if hasattr(response, 'headers'):
            headers = response.headers
            
            # Authorization header
            auth_header = headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                extracted['bearer_token'] = auth_header[7:]
            elif auth_header.startswith("Token "):
                extracted['api_key'] = auth_header[6:]
            
            # X-API-Key header
            if "X-API-Key" in headers:
                extracted['api_key'] = headers["X-API-Key"]
        
        # Extract from Set-Cookie headers
        if hasattr(response, 'headers'):
            set_cookie = response.headers.get("Set-Cookie", "")
            if isinstance(set_cookie, list):
                set_cookie = ", ".join(set_cookie)
            
            import re
            
            # CSRF tokens
            csrf_patterns = [
                (r'csrftoken=([^;,\s]+)', 'csrf_token'),
                (r'csrf[_-]?token=([^;,\s]+)', 'csrf_token'),
                (r'XSRF[_-]?TOKEN=([^;,\s]+)', 'csrf_token'),
                (r'_csrf=([^;,\s]+)', 'csrf_token'),
                (r'__RequestVerificationToken=([^;,\s]+)', 'csrf_token'),
            ]
            
            for pattern, token_type in csrf_patterns:
                match = re.search(pattern, set_cookie, re.IGNORECASE)
                if match:
                    extracted[token_type] = match.group(1)
                    break
            
            # Session tokens
            session_patterns = [
                (r'sessionid=([^;,\s]+)', 'session_token'),
                (r'session[_-]?id=([^;,\s]+)', 'session_token'),
                (r'PHPSESSID=([^;,\s]+)', 'session_token'),
                (r'JSESSIONID=([^;,\s]+)', 'session_token'),
            ]
            
            for pattern, token_type in session_patterns:
                match = re.search(pattern, set_cookie, re.IGNORECASE)
                if match:
                    extracted[token_type] = match.group(1)
                    break
        
        return extracted
    
    async def get_auth_headers(self, method: str = "GET") -> Dict[str, str]:
        """Get authentication headers for a request.
        
        Args:
            method: HTTP method (POST, PUT, DELETE need CSRF).
            
        Returns:
            Dictionary of headers to add.
        """
        headers = {}
        framework_lower = self.framework.lower() if self.framework else ""
        
        # Add CSRF token for state-changing methods
        if method in ["POST", "PUT", "PATCH", "DELETE"]:
            # Always try to get CSRF token (it will check cache first, then retrieve if needed)
            csrf_token = await self.get_csrf_token()
            if csrf_token:
                # Framework-specific header names
                csrf_header = self.FRAMEWORK_CSRF_HEADERS.get(framework_lower, "X-CSRF-Token")
                headers[csrf_header] = csrf_token
                logger.debug(f"Added CSRF token to {csrf_header} header for {method} request")
        
        # Add JWT/Bearer token (prefer JWT, fallback to bearer)
        jwt_token = await self.get_jwt_token() if self.jwt_token or "jwt" in self.manual_tokens else None
        if jwt_token:
            headers["Authorization"] = f"Bearer {jwt_token}"
        elif self.bearer_token:
            headers["Authorization"] = f"Bearer {self.bearer_token}"
        elif self.oauth2_token:
            headers["Authorization"] = f"Bearer {self.oauth2_token}"
        
        # Add API key if available
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        
        # Add manual tokens
        for token_type, token_config in self.manual_tokens.items():
            if token_type not in ["csrf", "jwt", "bearer"]:  # Already handled
                header_name = token_config["header_name"]
                if token_config["expiry"] and datetime.now() > token_config["expiry"]:
                    continue  # Skip expired tokens
                headers[header_name] = token_config["value"]
        
        return headers
    
    async def get_auth_cookies(self, method: str = "GET") -> Dict[str, str]:
        """Get authentication cookies.
        
        Args:
            method: HTTP method (GET, POST, etc.). Only retrieves CSRF token for state-changing methods.
        
        Returns:
            Dictionary of cookies to add.
        """
        cookies = {}
        framework_lower = self.framework.lower() if self.framework else ""
        
        # Add CSRF cookie with framework-specific name
        # Only get CSRF token for state-changing methods (POST, PUT, PATCH, DELETE)
        # GET requests don't need CSRF tokens, avoiding unnecessary GET / requests
        if method in ["POST", "PUT", "PATCH", "DELETE"]:
            csrf_token = await self.get_csrf_token()
            if csrf_token:
                csrf_cookie_name = self.FRAMEWORK_CSRF_COOKIES.get(framework_lower, "csrf_token")
                cookies[csrf_cookie_name] = csrf_token
                logger.debug(f"Added CSRF token to {csrf_cookie_name} cookie for {method} request")
        
        # Add session cookie if available (framework-specific names)
        if self.session_token:
            session_cookie_names = {
                "django": "sessionid",
                "flask": "session",
                "rails": "_session_id",
                "aspnet": ".AspNetCore.Session",
                "laravel": "laravel_session",
                "express": "connect.sid",
            }
            cookie_name = session_cookie_names.get(framework_lower, "sessionid")
            cookies[cookie_name] = self.session_token
        
        return cookies

