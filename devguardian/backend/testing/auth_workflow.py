"""Authentication workflow testing for login/signup flows."""
import asyncio
from typing import Dict, List, Optional, Any
from devguardian.utils.http_client import AsyncHttpClient, HttpResponse
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class AuthWorkflowTester:
    """Tests authentication workflows (login, signup, logout)."""
    
    def __init__(
        self,
        http_client: AsyncHttpClient,
        login_endpoint: Optional[str] = None,
        signup_endpoint: Optional[str] = None,
        logout_endpoint: Optional[str] = None,
    ):
        """Initialize authentication workflow tester.
        
        Args:
            http_client: Async HTTP client.
            login_endpoint: Login endpoint path (e.g., "/api/auth/login").
            signup_endpoint: Signup endpoint path (e.g., "/api/auth/signup").
            logout_endpoint: Logout endpoint path (e.g., "/api/auth/logout").
        """
        self.http_client = http_client
        self.login_endpoint = login_endpoint or "/api/auth/login"
        self.signup_endpoint = signup_endpoint or "/api/auth/signup"
        self.logout_endpoint = logout_endpoint or "/api/auth/logout"
        self.auth_token: Optional[str] = None
        self.session_cookies: Dict[str, str] = {}
    
    async def test_signup_flow(
        self,
        user_data: Dict[str, Any],
        expected_status: int = 201,
    ) -> Dict[str, Any]:
        """Test user signup flow.
        
        Args:
            user_data: User registration data (email, password, etc.).
            expected_status: Expected HTTP status code.
            
        Returns:
            Signup test results.
        """
        logger.info(f"Testing signup flow for user: {user_data.get('email', 'unknown')}")
        
        try:
            response = await self.http_client.post(
                self.signup_endpoint,
                json=user_data,
            )
            
            success = response.status_code == expected_status
            
            # Extract auth token if present
            if success and isinstance(response.body, dict):
                self.auth_token = response.body.get("token") or response.body.get("access_token")
                # Update headers with token
                if self.auth_token:
                    self.http_client.default_headers["Authorization"] = f"Bearer {self.auth_token}"
            
            # Extract cookies if present
            if response.headers:
                set_cookie = response.headers.get("Set-Cookie", "")
                if set_cookie:
                    # Parse cookies (simplified)
                    for cookie in set_cookie.split(";"):
                        if "=" in cookie:
                            key, value = cookie.split("=", 1)
                            self.session_cookies[key.strip()] = value.strip()
            
            return {
                "status": "passed" if success else "failed",
                "endpoint": self.signup_endpoint,
                "status_code": response.status_code,
                "expected_status": expected_status,
                "response": response.body if isinstance(response.body, dict) else {"text": response.text},
                "auth_token_received": self.auth_token is not None,
                "cookies_received": len(self.session_cookies) > 0,
            }
        
        except Exception as e:
            logger.error(f"Signup flow test failed: {e}")
            return {
                "status": "error",
                "endpoint": self.signup_endpoint,
                "error": str(e),
            }
    
    async def test_login_flow(
        self,
        credentials: Dict[str, str],
        expected_status: int = 200,
    ) -> Dict[str, Any]:
        """Test user login flow.
        
        Args:
            credentials: Login credentials (email/username, password).
            expected_status: Expected HTTP status code.
            
        Returns:
            Login test results.
        """
        logger.info(f"Testing login flow for user: {credentials.get('email') or credentials.get('username', 'unknown')}")
        
        try:
            response = await self.http_client.post(
                self.login_endpoint,
                json=credentials,
            )
            
            success = response.status_code == expected_status
            
            # Extract auth token if present
            if success and isinstance(response.body, dict):
                self.auth_token = response.body.get("token") or response.body.get("access_token")
                # Update headers with token
                if self.auth_token:
                    self.http_client.default_headers["Authorization"] = f"Bearer {self.auth_token}"
            
            # Extract cookies if present
            if response.headers:
                set_cookie = response.headers.get("Set-Cookie", "")
                if set_cookie:
                    for cookie in set_cookie.split(";"):
                        if "=" in cookie:
                            key, value = cookie.split("=", 1)
                            self.session_cookies[key.strip()] = value.strip()
            
            return {
                "status": "passed" if success else "failed",
                "endpoint": self.login_endpoint,
                "status_code": response.status_code,
                "expected_status": expected_status,
                "response": response.body if isinstance(response.body, dict) else {"text": response.text},
                "auth_token_received": self.auth_token is not None,
                "cookies_received": len(self.session_cookies) > 0,
            }
        
        except Exception as e:
            logger.error(f"Login flow test failed: {e}")
            return {
                "status": "error",
                "endpoint": self.login_endpoint,
                "error": str(e),
            }
    
    async def test_logout_flow(
        self,
        expected_status: int = 200,
    ) -> Dict[str, Any]:
        """Test user logout flow.
        
        Args:
            expected_status: Expected HTTP status code.
            
        Returns:
            Logout test results.
        """
        logger.info("Testing logout flow")
        
        if not self.auth_token and not self.session_cookies:
            return {
                "status": "skipped",
                "message": "No active session to logout",
            }
        
        try:
            response = await self.http_client.post(
                self.logout_endpoint,
            )
            
            success = response.status_code == expected_status
            
            # Clear auth token on successful logout
            if success:
                self.auth_token = None
                self.http_client.default_headers.pop("Authorization", None)
                self.session_cookies = {}
            
            return {
                "status": "passed" if success else "failed",
                "endpoint": self.logout_endpoint,
                "status_code": response.status_code,
                "expected_status": expected_status,
                "session_cleared": self.auth_token is None,
            }
        
        except Exception as e:
            logger.error(f"Logout flow test failed: {e}")
            return {
                "status": "error",
                "endpoint": self.logout_endpoint,
                "error": str(e),
            }
    
    async def test_full_auth_workflow(
        self,
        signup_data: Dict[str, Any],
        login_credentials: Dict[str, str],
    ) -> Dict[str, Any]:
        """Test complete authentication workflow: signup -> login -> logout.
        
        Args:
            signup_data: User registration data.
            login_credentials: Login credentials.
            
        Returns:
            Complete workflow test results.
        """
        logger.info("Testing full authentication workflow")
        
        results = {
            "signup": None,
            "login": None,
            "logout": None,
            "overall_status": "pending",
        }
        
        # 1. Test signup
        signup_result = await self.test_signup_flow(signup_data)
        results["signup"] = signup_result
        
        if signup_result.get("status") != "passed":
            results["overall_status"] = "failed"
            results["failure_reason"] = "Signup failed"
            return results
        
        # 2. Test login (with new credentials)
        login_result = await self.test_login_flow(login_credentials)
        results["login"] = login_result
        
        if login_result.get("status") != "passed":
            results["overall_status"] = "failed"
            results["failure_reason"] = "Login failed"
            return results
        
        # 3. Test logout
        logout_result = await self.test_logout_flow()
        results["logout"] = logout_result
        
        # Determine overall status
        all_passed = all(
            r.get("status") == "passed"
            for r in [signup_result, login_result, logout_result]
            if r is not None
        )
        
        results["overall_status"] = "passed" if all_passed else "failed"
        
        return results
    
    def get_auth_headers(self) -> Dict[str, str]:
        """Get current authentication headers.
        
        Returns:
            Dictionary of auth headers.
        """
        headers = {}
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"
        return headers
    
    def clear_session(self):
        """Clear current authentication session."""
        self.auth_token = None
        self.http_client.default_headers.pop("Authorization", None)
        self.session_cookies = {}

