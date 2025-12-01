"""Flow-based frontend testing executor."""
import asyncio
from typing import Dict, List, Optional, Any
from pathlib import Path
from playwright.async_api import Browser, BrowserContext, Page
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class FlowExecutor:
    """Executes user flows through the frontend application."""
    
    def __init__(
        self,
        base_url: str,
        headless: bool = True,
        framework: Optional[str] = None,
    ):
        """Initialize flow executor.
        
        Args:
            base_url: Base URL for frontend application.
            headless: Run in headless mode.
            framework: Backend framework name (for CSRF token handling).
        """
        self.base_url = base_url.rstrip("/")
        self.headless = headless
        self.framework = framework
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.current_page: Optional[Page] = None
        self.csrf_token: Optional[str] = None
    
    async def initialize(self, playwright) -> None:
        """Initialize browser.
        
        Args:
            playwright: Playwright instance.
        """
        self.browser = await playwright.chromium.launch(headless=self.headless)
        # Create context without fixed viewport - will detect from page
        self.context = await self.browser.new_context(
            viewport=None,  # No fixed viewport - detect from page
        )
        logger.info("Flow executor initialized")
    
    async def detect_viewport(self, page: Page) -> Dict[str, int]:
        """Detect actual viewport from page.
        
        Args:
            page: Playwright page.
            
        Returns:
            Viewport dimensions.
        """
        viewport = await page.evaluate("""() => {
            return {
                width: window.innerWidth || document.documentElement.clientWidth,
                height: window.innerHeight || document.documentElement.clientHeight
            };
        }""")
        return viewport
    
    async def wait_for_full_load(
        self,
        page: Page,
        timeout: int = 30000,
    ) -> None:
        """Wait for page to fully load including CSS, animations, and dynamic content.
        
        Args:
            page: Playwright page.
            timeout: Maximum wait time in milliseconds.
        """
        # Wait for DOM to be ready
        await page.wait_for_load_state("domcontentloaded", timeout=timeout)
        
        # Wait for network to be idle (all resources loaded)
        try:
            await asyncio.wait_for(
                page.wait_for_load_state("networkidle", timeout=timeout),
                timeout=10.0,  # Max 10 seconds for network idle
            )
        except (asyncio.TimeoutError, Exception):
            logger.debug("Network idle timeout - continuing anyway")
        
        # Wait for all images to load
        await page.evaluate("""() => {
            return Promise.all(
                Array.from(document.images).map(img => {
                    if (img.complete) return Promise.resolve();
                    return new Promise((resolve, reject) => {
                        img.onload = resolve;
                        img.onerror = resolve;  // Continue even if image fails
                        setTimeout(resolve, 5000);  // Max 5 seconds per image
                    });
                })
            );
        }""")
        
        # Wait for CSS to be applied (check computed styles)
        await page.wait_for_function(
            "document.readyState === 'complete'",
            timeout=5000,
        )
        
        # Wait for CSS animations and transitions to complete
        await page.evaluate("""() => {
            return new Promise(resolve => {
                // Wait for all CSS animations and transitions to complete
                const checkAnimations = () => {
                    const elements = document.getElementsByTagName('*');
                    let hasAnimations = false;
                    
                    for (let el of elements) {
                        const style = window.getComputedStyle(el);
                        const animationName = style.animationName;
                        const transitionProperty = style.transitionProperty;
                        
                        if (animationName && animationName !== 'none') {
                            hasAnimations = true;
                            break;
                        }
                        if (transitionProperty && transitionProperty !== 'none') {
                            hasAnimations = true;
                            break;
                        }
                    }
                    
                    if (!hasAnimations) {
                        resolve();
                        return;
                    }
                    
                    // Wait for longest animation/transition duration
                    setTimeout(resolve, 2000);  // Max 2 seconds for animations
                };
                
                // Check after a short delay to let animations start
                setTimeout(checkAnimations, 100);
            });
        }""")
        
        # Wait for background images and styles to fully render
        await page.evaluate("""() => {
            return new Promise(resolve => {
                // Force a reflow to ensure all styles are computed
                document.body.offsetHeight;
                
                // Wait for any background images to load
                const bgImages = [];
                const allElements = document.getElementsByTagName('*');
                for (let el of allElements) {
                    const bgImage = window.getComputedStyle(el).backgroundImage;
                    if (bgImage && bgImage !== 'none') {
                        bgImages.push(bgImage);
                    }
                }
                
                // Small delay to ensure background rendering is complete
                setTimeout(resolve, 500);
            });
        }""")
        
        # Wait for any pending JavaScript
        await page.evaluate("""() => {
            return new Promise(resolve => {
                if (document.readyState === 'complete') {
                    setTimeout(resolve, 500);  // Small delay for any final renders
                } else {
                    window.addEventListener('load', () => setTimeout(resolve, 500));
                }
            });
        }""")
    
    async def start_flow(self, start_url: str = "/") -> Page:
        """Start a new flow from a starting URL.
        
        Args:
            start_url: Starting URL path.
            
        Returns:
            Page object.
        """
        if not self.context:
            raise RuntimeError("Flow executor not initialized")
        
        url = f"{self.base_url}{start_url}"
        self.current_page = await self.context.new_page()
        
        logger.info(f"Starting flow from {url}")
        
        # Navigate to starting page
        await self.current_page.goto(
            url,
            wait_until="domcontentloaded",
            timeout=30000,
        )
        
        # Wait for full load
        await self.wait_for_full_load(self.current_page)
        
        # Extract CSRF token if Django (for form submissions)
        if self.framework and self.framework.lower() == "django":
            await self._extract_csrf_token(self.current_page)
        
        # Detect actual viewport
        viewport = await self.detect_viewport(self.current_page)
        logger.info(f"Detected viewport: {viewport['width']}x{viewport['height']}")
        
        return self.current_page
    
    async def _extract_csrf_token(self, page: Page) -> None:
        """Extract CSRF token from page (Django).
        
        Args:
            page: Playwright page.
        """
        try:
            # First, ensure we have CSRF cookie by making a GET request
            # Django sets CSRF cookie on first GET request
            cookies = await self.context.cookies() if self.context else []
            csrf_cookie = next((c for c in cookies if c['name'] == 'csrftoken'), None)
            
            if not csrf_cookie:
                # Trigger a GET request to get CSRF cookie
                await page.reload(wait_until="domcontentloaded")
                await asyncio.sleep(0.5)  # Small delay for cookie to be set
                cookies = await self.context.cookies() if self.context else []
                csrf_cookie = next((c for c in cookies if c['name'] == 'csrftoken'), None)
            
            # Django CSRF token is usually in a meta tag or cookie
            csrf_token = await page.evaluate("""() => {
                // Try meta tag first
                const meta = document.querySelector('meta[name="csrf-token"]');
                if (meta) return meta.getAttribute('content');
                
                // Try cookie
                const cookies = document.cookie.split(';');
                for (let cookie of cookies) {
                    const [name, value] = cookie.trim().split('=');
                    if (name === 'csrftoken') return value;
                }
                
                // Try hidden input
                const input = document.querySelector('input[name="csrfmiddlewaretoken"]');
                if (input) return input.value;
                
                return null;
            }""")
            
            # Use cookie value if token not found in page
            if not csrf_token and csrf_cookie:
                csrf_token = csrf_cookie['value']
            
            if csrf_token:
                self.csrf_token = csrf_token
                logger.debug(f"Extracted CSRF token from page")
            else:
                logger.warning("CSRF token not found - form submissions may fail")
        except Exception as e:
            logger.debug(f"Failed to extract CSRF token: {e}")
    
    async def continue_flow(
        self,
        action: str,
        selector: Optional[str] = None,
        url: Optional[str] = None,
        value: Optional[str] = None,
    ) -> Page:
        """Continue flow by performing an action.
        
        Args:
            action: Action to perform ('click', 'navigate', 'fill', 'submit').
            selector: CSS selector for element (for click/fill).
            url: URL to navigate to (for navigate).
            value: Value to fill (for fill action).
            
        Returns:
            Current page after action.
        """
        if not self.current_page:
            raise RuntimeError("No active flow. Call start_flow() first.")
        
        if action == "navigate" and url:
            await self.current_page.goto(
                f"{self.base_url}{url}",
                wait_until="domcontentloaded",
                timeout=30000,
            )
            await self.wait_for_full_load(self.current_page)
            # Extract CSRF token if Django
            if self.framework and self.framework.lower() == "django":
                await self._extract_csrf_token(self.current_page)
        elif action == "click" and selector:
            await self.current_page.click(selector, timeout=10000)
            await self.wait_for_full_load(self.current_page)
        elif action == "fill" and selector and value:
            # Add CSRF token to form if Django (before filling, in case form is submitted)
            if self.framework and self.framework.lower() == "django":
                if not self.csrf_token:
                    await self._extract_csrf_token(self.current_page)
                
                if self.csrf_token:
                    # Ensure CSRF cookie is set in browser context
                    if self.context:
                        try:
                            domain = self.current_page.url.split('/')[2].split(':')[0]
                            await self.context.add_cookies([{
                                'name': 'csrftoken',
                                'value': self.csrf_token,
                                'domain': domain,
                                'path': '/',
                            }])
                        except Exception as e:
                            logger.debug(f"Could not set CSRF cookie: {e}")
                    
                    # Inject CSRF token into form
                    await self.current_page.evaluate(f"""() => {{
                        const form = document.querySelector('{selector}').closest('form');
                        if (form) {{
                            let csrfInput = form.querySelector('input[name="csrfmiddlewaretoken"]');
                            if (!csrfInput) {{
                                csrfInput = document.createElement('input');
                                csrfInput.type = 'hidden';
                                csrfInput.name = 'csrfmiddlewaretoken';
                                form.appendChild(csrfInput);
                            }}
                            csrfInput.value = '{self.csrf_token}';
                        }}
                    }}""")
            await self.current_page.fill(selector, value)
        elif action == "submit" and selector:
            # Add CSRF token to form if Django
            if self.framework and self.framework.lower() == "django":
                # Ensure we have CSRF token before submitting
                if not self.csrf_token:
                    await self._extract_csrf_token(self.current_page)
                
                if self.csrf_token:
                    # Ensure CSRF cookie is set in browser context
                    if self.context:
                        await self.context.add_cookies([{
                            'name': 'csrftoken',
                            'value': self.csrf_token,
                            'domain': self.current_page.url.split('/')[2].split(':')[0],
                            'path': '/',
                        }])
                    
                    await self.current_page.evaluate(f"""() => {{
                        const form = document.querySelector('{selector}').closest('form');
                        if (form) {{
                            let csrfInput = form.querySelector('input[name="csrfmiddlewaretoken"]');
                            if (!csrfInput) {{
                                csrfInput = document.createElement('input');
                                csrfInput.type = 'hidden';
                                csrfInput.name = 'csrfmiddlewaretoken';
                                form.appendChild(csrfInput);
                            }}
                            csrfInput.value = '{self.csrf_token}';
                        }}
                    }}""")
                else:
                    logger.warning("CSRF token not available - form submission may fail")
            
            await self.current_page.locator(selector).press("Enter")
            await self.wait_for_full_load(self.current_page)
            # Extract new CSRF token after form submission
            if self.framework and self.framework.lower() == "django":
                await self._extract_csrf_token(self.current_page)
        
        return self.current_page
    
    async def capture_page_state(self, page: Page) -> Dict[str, Any]:
        """Capture complete page state including consistency checks.
        
        Args:
            page: Playwright page.
            
        Returns:
            Page state dictionary.
        """
        # Get viewport
        viewport = await self.detect_viewport(page)
        
        # Capture DOM
        dom_content = await page.content()
        
        # Capture screenshot
        screenshot_bytes = await page.screenshot(full_page=True, timeout=30000)
        
        # Check for consistency issues
        consistency_checks = await self._check_consistency(page)
        
        # Check API integrations
        api_checks = await self._check_api_integrations(page)
        
        return {
            "viewport": viewport,
            "dom": dom_content,
            "screenshot": screenshot_bytes,
            "url": page.url,
            "consistency_checks": consistency_checks,
            "api_checks": api_checks,
        }
    
    async def _check_consistency(self, page: Page) -> Dict[str, Any]:
        """Check UI consistency (button sizes, colors, etc.).
        
        Args:
            page: Playwright page.
            
        Returns:
            Consistency check results.
        """
        checks = await page.evaluate("""() => {
            const results = {
                buttons: [],
                issues: []
            };
            
            // Find all buttons
            const buttons = document.querySelectorAll('button, [role="button"], input[type="button"], input[type="submit"]');
            buttons.forEach((btn, index) => {
                const styles = window.getComputedStyle(btn);
                const rect = btn.getBoundingClientRect();
                
                results.buttons.push({
                    index,
                    text: btn.textContent?.trim() || btn.value || '',
                    width: rect.width,
                    height: rect.height,
                    backgroundColor: styles.backgroundColor,
                    color: styles.color,
                    fontSize: styles.fontSize,
                    padding: styles.padding,
                });
            });
            
            // Check for consistency issues
            if (results.buttons.length > 1) {
                const firstBtn = results.buttons[0];
                results.buttons.slice(1).forEach((btn, idx) => {
                    if (btn.width !== firstBtn.width || btn.height !== firstBtn.height) {
                        results.issues.push({
                            type: 'size_inconsistency',
                            button_index: idx + 1,
                            expected: { width: firstBtn.width, height: firstBtn.height },
                            actual: { width: btn.width, height: btn.height }
                        });
                    }
                    if (btn.backgroundColor !== firstBtn.backgroundColor) {
                        results.issues.push({
                            type: 'color_inconsistency',
                            button_index: idx + 1,
                            expected: firstBtn.backgroundColor,
                            actual: btn.backgroundColor
                        });
                    }
                });
            }
            
            return results;
        }""")
        
        return checks
    
    async def _check_api_integrations(self, page: Page) -> Dict[str, Any]:
        """Check if API calls are working.
        
        Args:
            page: Playwright page.
            
        Returns:
            API check results.
        """
        # Listen to network requests
        api_calls = []
        failed_calls = []
        
        def handle_response(response):
            if response.url.startswith(self.base_url) or '/api/' in response.url:
                api_calls.append({
                    "url": response.url,
                    "status": response.status,
                    "method": response.request.method,
                })
                if response.status >= 400:
                    failed_calls.append({
                        "url": response.url,
                        "status": response.status,
                        "error": response.status_text,
                    })
        
        page.on("response", handle_response)
        
        # Wait a bit to capture any API calls
        await asyncio.sleep(2.0)
        
        return {
            "total_calls": len(api_calls),
            "failed_calls": failed_calls,
            "all_calls": api_calls,
        }
    
    async def close(self) -> None:
        """Close browser and cleanup."""
        try:
            if self.current_page:
                await asyncio.wait_for(self.current_page.close(), timeout=2.0)
        except Exception:
            pass
        
        try:
            if self.context:
                await asyncio.wait_for(self.context.close(), timeout=2.0)
        except Exception:
            pass
        
        try:
            if self.browser:
                await asyncio.wait_for(self.browser.close(), timeout=3.0)
        except Exception:
            pass
        
        logger.debug("Flow executor closed")

