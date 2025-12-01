"""OTP testing with disposable email integration (yopmail)."""
import asyncio
import re
import random
import string
from typing import Dict, Optional, Any
from devguardian.utils.http_client import AsyncHttpClient, HttpResponse
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class YopmailClient:
    """Client for interacting with Yopmail disposable email service."""
    
    YOPMAIL_BASE_URL = "https://yopmail.com"
    YOPMAIL_INBOX_API = "https://yopmail.com/inbox"
    
    def __init__(self, http_client: AsyncHttpClient):
        """Initialize Yopmail client.
        
        Args:
            http_client: Async HTTP client.
        """
        self.http_client = http_client
        self.email_address: Optional[str] = None
    
    def generate_email(self, prefix: Optional[str] = None) -> str:
        """Generate a random Yopmail email address.
        
        Args:
            prefix: Optional prefix for email (defaults to random string).
            
        Returns:
            Yopmail email address.
        """
        if prefix is None:
            prefix = ''.join(random.choices(string.ascii_lowercase + string.digits, k=8))
        
        self.email_address = f"{prefix}@yopmail.com"
        logger.info(f"Generated Yopmail email: {self.email_address}")
        return self.email_address
    
    async def get_inbox_messages(self, email: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get messages from Yopmail inbox.
        
        Args:
            email: Email address to check. If None, uses generated email.
            
        Returns:
            List of message dictionaries.
        """
        email_to_check = email or self.email_address
        if not email_to_check:
            raise ValueError("No email address provided or generated")
        
        # Extract username from email (before @)
        username = email_to_check.split("@")[0]
        
        try:
            # Yopmail inbox API endpoint
            inbox_url = f"{self.YOPMAIL_INBOX_API}?login={username}"
            
            # Note: Yopmail uses iframe-based content, so we need to parse HTML
            # For now, we'll use a simplified approach
            response = await self.http_client.get(inbox_url)
            
            if response.status_code != 200:
                logger.warning(f"Failed to fetch Yopmail inbox: {response.status_code}")
                return []
            
            # Parse HTML to extract messages (simplified)
            messages = self._parse_inbox_html(response.text)
            return messages
        
        except Exception as e:
            logger.error(f"Error fetching Yopmail inbox: {e}")
            return []
    
    def _parse_inbox_html(self, html: str) -> List[Dict[str, Any]]:
        """Parse Yopmail inbox HTML to extract messages.
        
        Args:
            html: HTML content from inbox page.
            
        Returns:
            List of message dictionaries.
        """
        messages = []
        
        # Simple regex-based parsing (Yopmail structure may vary)
        # Look for message links or content
        message_pattern = r'<a[^>]*href="([^"]*)"[^>]*>([^<]*)</a>'
        matches = re.findall(message_pattern, html)
        
        for href, subject in matches:
            if "mail" in href.lower() or "message" in href.lower():
                messages.append({
                    "subject": subject.strip(),
                    "link": href,
                })
        
        return messages
    
    async def wait_for_otp_email(
        self,
        email: Optional[str] = None,
        timeout: int = 60,
        check_interval: int = 3,
        sender_filter: Optional[str] = None,
    ) -> Optional[str]:
        """Wait for OTP email and extract code.
        
        Args:
            email: Email address to check.
            timeout: Maximum time to wait in seconds.
            check_interval: Interval between checks in seconds.
            sender_filter: Optional sender email to filter by.
            
        Returns:
            OTP code if found, None otherwise.
        """
        email_to_check = email or self.email_address
        if not email_to_check:
            raise ValueError("No email address provided or generated")
        
        logger.info(f"Waiting for OTP email at {email_to_check} (timeout: {timeout}s)")
        
        start_time = asyncio.get_event_loop().time()
        
        while (asyncio.get_event_loop().time() - start_time) < timeout:
            messages = await self.get_inbox_messages(email_to_check)
            
            for message in messages:
                # Check if message is from expected sender
                if sender_filter and sender_filter.lower() not in message.get("subject", "").lower():
                    continue
                
                # Try to extract OTP from message
                # This would require fetching the actual email content
                # For now, we'll return a placeholder
                otp = self._extract_otp_from_message(message)
                if otp:
                    logger.info(f"OTP found: {otp}")
                    return otp
            
            await asyncio.sleep(check_interval)
        
        logger.warning(f"OTP email not received within {timeout} seconds")
        return None
    
    def _extract_otp_from_message(self, message: Dict[str, Any]) -> Optional[str]:
        """Extract OTP code from message.
        
        Args:
            message: Message dictionary.
            
        Returns:
            OTP code if found, None otherwise.
        """
        # Look for OTP patterns in subject or content
        text = message.get("subject", "") + " " + message.get("content", "")
        
        # Common OTP patterns: 4-8 digit codes
        otp_patterns = [
            r'\b\d{4}\b',  # 4 digits
            r'\b\d{5}\b',  # 5 digits
            r'\b\d{6}\b',  # 6 digits (most common)
            r'\b\d{8}\b',  # 8 digits
            r'OTP[:\s]+(\d+)',  # "OTP: 123456"
            r'code[:\s]+(\d+)',  # "code: 123456"
            r'verification[:\s]+(\d+)',  # "verification: 123456"
        ]
        
        for pattern in otp_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1) if match.groups() else match.group(0)
        
        return None


class OTPTester:
    """Tests OTP-based authentication flows."""
    
    def __init__(
        self,
        http_client: AsyncHttpClient,
        signup_endpoint: Optional[str] = None,
        verify_otp_endpoint: Optional[str] = None,
        resend_otp_endpoint: Optional[str] = None,
    ):
        """Initialize OTP tester.
        
        Args:
            http_client: Async HTTP client.
            signup_endpoint: Signup endpoint that sends OTP.
            verify_otp_endpoint: OTP verification endpoint.
            resend_otp_endpoint: Optional resend OTP endpoint.
        """
        self.http_client = http_client
        self.signup_endpoint = signup_endpoint or "/api/auth/signup"
        self.verify_otp_endpoint = verify_otp_endpoint or "/api/auth/verify-otp"
        self.resend_otp_endpoint = resend_otp_endpoint or "/api/auth/resend-otp"
        
        # Initialize Yopmail client
        self.yopmail = YopmailClient(http_client)
    
    async def test_otp_signup_flow(
        self,
        user_data: Dict[str, Any],
        timeout: int = 60,
    ) -> Dict[str, Any]:
        """Test OTP-based signup flow.
        
        Args:
            user_data: User registration data (will use Yopmail email).
            timeout: Timeout for waiting for OTP email.
            
        Returns:
            OTP signup test results.
        """
        logger.info("Testing OTP-based signup flow")
        
        # Generate disposable email
        email = self.yopmail.generate_email()
        user_data["email"] = email
        
        results = {
            "email": email,
            "signup": None,
            "otp_received": False,
            "otp_code": None,
            "verification": None,
            "overall_status": "pending",
        }
        
        try:
            # 1. Signup request (should trigger OTP email)
            signup_response = await self.http_client.post(
                self.signup_endpoint,
                json=user_data,
            )
            
            results["signup"] = {
                "status_code": signup_response.status_code,
                "response": signup_response.body if isinstance(signup_response.body, dict) else {"text": signup_response.text},
            }
            
            if signup_response.status_code not in [200, 201, 202]:
                results["overall_status"] = "failed"
                results["failure_reason"] = "Signup request failed"
                return results
            
            # 2. Wait for OTP email
            otp_code = await self.yopmail.wait_for_otp_email(
                email=email,
                timeout=timeout,
            )
            
            if not otp_code:
                results["overall_status"] = "failed"
                results["failure_reason"] = "OTP email not received"
                return results
            
            results["otp_received"] = True
            results["otp_code"] = otp_code
            
            # 3. Verify OTP
            verify_response = await self.http_client.post(
                self.verify_otp_endpoint,
                json={
                    "email": email,
                    "otp": otp_code,
                },
            )
            
            results["verification"] = {
                "status_code": verify_response.status_code,
                "response": verify_response.body if isinstance(verify_response.body, dict) else {"text": verify_response.text},
            }
            
            success = verify_response.status_code in [200, 201]
            results["overall_status"] = "passed" if success else "failed"
            
            return results
        
        except Exception as e:
            logger.error(f"OTP signup flow test failed: {e}")
            results["overall_status"] = "error"
            results["error"] = str(e)
            return results
    
    async def test_otp_login_flow(
        self,
        email: Optional[str] = None,
        timeout: int = 60,
    ) -> Dict[str, Any]:
        """Test OTP-based login flow.
        
        Args:
            email: Email address. If None, generates new Yopmail email.
            timeout: Timeout for waiting for OTP email.
            
        Returns:
            OTP login test results.
        """
        logger.info("Testing OTP-based login flow")
        
        # Use provided email or generate new one
        if not email:
            email = self.yopmail.generate_email()
        
        results = {
            "email": email,
            "login_request": None,
            "otp_received": False,
            "otp_code": None,
            "verification": None,
            "overall_status": "pending",
        }
        
        try:
            # 1. Request OTP for login
            login_response = await self.http_client.post(
                self.signup_endpoint,  # Or separate login endpoint
                json={"email": email},
            )
            
            results["login_request"] = {
                "status_code": login_response.status_code,
                "response": login_response.body if isinstance(login_response.body, dict) else {"text": login_response.text},
            }
            
            if login_response.status_code not in [200, 201, 202]:
                results["overall_status"] = "failed"
                results["failure_reason"] = "OTP request failed"
                return results
            
            # 2. Wait for OTP email
            otp_code = await self.yopmail.wait_for_otp_email(
                email=email,
                timeout=timeout,
            )
            
            if not otp_code:
                results["overall_status"] = "failed"
                results["failure_reason"] = "OTP email not received"
                return results
            
            results["otp_received"] = True
            results["otp_code"] = otp_code
            
            # 3. Verify OTP
            verify_response = await self.http_client.post(
                self.verify_otp_endpoint,
                json={
                    "email": email,
                    "otp": otp_code,
                },
            )
            
            results["verification"] = {
                "status_code": verify_response.status_code,
                "response": verify_response.body if isinstance(verify_response.body, dict) else {"text": verify_response.text},
            }
            
            success = verify_response.status_code in [200, 201]
            results["overall_status"] = "passed" if success else "failed"
            
            return results
        
        except Exception as e:
            logger.error(f"OTP login flow test failed: {e}")
            results["overall_status"] = "error"
            results["error"] = str(e)
            return results

