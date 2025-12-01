import asyncio
from typing import List, Dict, Optional, Any
from pathlib import Path
from playwright.async_api import async_playwright, Browser, BrowserContext, Page
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class PlaywrightRunner:
    """Manages Playwright browser instances and page navigation."""
    
    def __init__(
        self,
        base_url: str,
        headless: bool = True,
        max_concurrent: int = 3,
    ):
        """Initialize Playwright runner.
        
        Args:
            base_url: Base URL for frontend application.
            headless: Run in headless mode.
            max_concurrent: Maximum concurrent pages.
        """
        self.base_url = base_url.rstrip("/")
        self.headless = headless
        self.max_concurrent = max_concurrent
        self.semaphore = asyncio.Semaphore(max_concurrent)
        self.playwright = None
        self.browser: Optional[Browser] = None
    
    async def initialize(self) -> None:
        """Initialize Playwright browser."""
        if self.playwright is None:
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(headless=self.headless)
            logger.info("Playwright browser initialized")
    
    async def create_context(
        self,
        viewport: Dict[str, int],
        user_agent: Optional[str] = None,
    ) -> BrowserContext:
        """Create a browser context with viewport settings.
        
        Args:
            viewport: Viewport dimensions {"width": int, "height": int}.
            user_agent: Optional user agent string.
            
        Returns:
            Browser context.
        """
        if self.browser is None:
            await self.initialize()
        
        context_options = {
            "viewport": {"width": viewport["width"], "height": viewport["height"]},
            "ignore_https_errors": True,  # Ignore SSL errors
        }
        
        if user_agent:
            context_options["user_agent"] = user_agent
        
        return await self.browser.new_context(**context_options)
    
    async def navigate_and_wait(
        self,
        page: Page,
        route: str,
        wait_selector: Optional[str] = None,
        wait_timeout: int = 30000,
        network_idle: bool = True,
    ) -> None:
        """Navigate to route and wait for page to be ready.
        
        Args:
            page: Playwright page.
            route: Route path to navigate to.
            wait_selector: Optional CSS selector to wait for.
            wait_timeout: Timeout in milliseconds.
            network_idle: Wait for network to be idle.
        """
        url = f"{self.base_url}{route}"
        logger.debug(f"Navigating to {url}")
        
        try:
            # Navigate to page
            await page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=wait_timeout,
            )
            
            # Wait for network to be idle (all resources loaded)
            if network_idle:
                try:
                    await asyncio.wait_for(
                        page.wait_for_load_state("networkidle", timeout=wait_timeout),
                        timeout=15.0,  # Max 15 seconds for network idle
                    )
                except (asyncio.TimeoutError, Exception) as e:
                    logger.debug(f"Network idle timeout for {url}: {e}")
            
            # Wait for all images to load
            await page.evaluate("""() => {
                return Promise.all(
                    Array.from(document.images).map(img => {
                        if (img.complete) return Promise.resolve();
                        return new Promise((resolve) => {
                            img.onload = resolve;
                            img.onerror = resolve;  // Continue even if image fails
                            setTimeout(resolve, 5000);  // Max 5 seconds per image
                        });
                    })
                );
            }""")
            
            # Wait for CSS to be fully applied
            await page.wait_for_function(
                "document.readyState === 'complete'",
                timeout=5000,
            )
            
            # Wait for animations/transitions to complete
            await asyncio.sleep(1.5)  # Give time for CSS animations and transitions
            
            # Wait for any pending JavaScript execution
            await page.evaluate("""() => {
                return new Promise(resolve => {
                    if (document.readyState === 'complete') {
                        setTimeout(resolve, 800);  // Delay for final renders
                    } else {
                        window.addEventListener('load', () => setTimeout(resolve, 800));
                    }
                });
            }""")
            
            # Wait for specific selector if provided
            if wait_selector:
                try:
                    await asyncio.wait_for(
                        page.wait_for_selector(wait_selector, timeout=wait_timeout),
                        timeout=10.0,
                    )
                except (asyncio.TimeoutError, Exception) as e:
                    logger.debug(f"Selector {wait_selector} not found for {url}: {e}")
        except Exception as e:
            logger.warning(f"Navigation error for {url}: {e}")
            # Don't raise - let the test continue and capture what we can
    
    async def capture_page_data(
        self,
        page: Page,
        route: str,
    ) -> Dict[str, Any]:
        """Capture all page data (screenshot, DOM, console, network, consistency).
        
        Args:
            page: Playwright page.
            route: Route path.
            
        Returns:
            Dictionary with captured data.
        """
        async with self.semaphore:
            # Capture console messages
            console_messages = []
            page.on("console", lambda msg: console_messages.append({
                "type": msg.type,
                "text": msg.text,
                "location": str(msg.location) if msg.location else None,
            }))
            
            # Capture network failures and API calls
            network_failures = []
            api_calls = []
            
            def handle_request_failed(request):
                network_failures.append({
                    "url": request.url,
                    "method": request.method,
                    "failure": request.failure.error_text if request.failure else None,
                })
            
            def handle_response(response):
                if '/api/' in response.url or response.url.startswith(self.base_url):
                    api_calls.append({
                        "url": response.url,
                        "status": response.status,
                        "method": response.request.method,
                    })
                    if response.status >= 400:
                        network_failures.append({
                            "url": response.url,
                            "status": response.status,
                            "status_text": response.status_text,
                        })
            
            page.on("requestfailed", handle_request_failed)
            page.on("response", handle_response)
            
            # Wait a bit to capture API calls
            await asyncio.sleep(1.0)
            
            # Capture DOM snapshot
            dom_snapshot = await page.content()
            
            # Capture screenshot
            await page.bring_to_front()
            screenshot_bytes = await page.screenshot(full_page=True, timeout=30000)
            
            # Check UI consistency (button sizes, colors, etc.)
            consistency_checks = await page.evaluate("""() => {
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
            
            return {
                "route": route,
                "dom": dom_snapshot,
                "screenshot": screenshot_bytes,
                "console_messages": console_messages,
                "network_failures": network_failures,
                "api_calls": api_calls,
                "consistency_checks": consistency_checks,
                "url": page.url,
            }
    
    async def test_route(
        self,
        route: str,
        viewport: Dict[str, int],
        wait_selector: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Test a single route.
        
        Args:
            route: Route path to test.
            viewport: Viewport dimensions.
            wait_selector: Optional selector to wait for.
            
        Returns:
            Test result with captured data.
        """
        if self.browser is None:
            await self.initialize()
        
        context = await self.create_context(viewport)
        page = await context.new_page()
        
        try:
            await self.navigate_and_wait(page, route, wait_selector)
            
            # Detect actual viewport from page (not use configured one)
            detected_viewport = await page.evaluate("""() => {
                return {
                    width: window.innerWidth || document.documentElement.clientWidth,
                    height: window.innerHeight || document.documentElement.clientHeight
                };
            }""")
            
            page_data = await self.capture_page_data(page, route)
            
            return {
                "route": route,
                "viewport": viewport,  # Keep configured for compatibility
                "detected_viewport": detected_viewport,  # Actual viewport from page
                "success": True,
                **page_data,
            }
        
        except Exception as e:
            logger.error(f"Failed to test route {route}: {e}")
            return {
                "route": route,
                "viewport": viewport,
                "success": False,
                "error": str(e),
            }
        
        finally:
            # Close page and context with error handling and timeout
            try:
                await asyncio.wait_for(page.close(), timeout=2.0)
            except (asyncio.TimeoutError, Exception) as e:
                logger.debug(f"Error closing page: {e}")
            
            try:
                await asyncio.wait_for(context.close(), timeout=2.0)
            except (asyncio.TimeoutError, Exception) as e:
                logger.debug(f"Error closing context: {e}")
    
    async def test_routes(
        self,
        routes: List[str],
        viewports: List[Dict[str, int]],
        wait_selectors: Optional[Dict[str, str]] = None,
    ) -> List[Dict[str, Any]]:
        """Test multiple routes with multiple viewports.
        
        Args:
            routes: List of routes to test.
            viewports: List of viewport configurations.
            wait_selectors: Optional dict mapping routes to wait selectors.
            
        Returns:
            List of test results.
        """
        logger.info(f"Testing {len(routes)} routes with {len(viewports)} viewports")
        
        if self.browser is None:
            await self.initialize()
        
        # Create all test tasks
        tasks = []
        for route in routes:
            for viewport in viewports:
                wait_selector = wait_selectors.get(route) if wait_selectors else None
                tasks.append(self.test_route(route, viewport, wait_selector))
        
        # Execute all tests concurrently
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results
        test_results = []
        for result in results:
            if isinstance(result, Exception):
                logger.error(f"Test execution error: {result}")
                test_results.append({
                    "success": False,
                    "error": str(result),
                })
            elif isinstance(result, dict):
                test_results.append(result)
        
        logger.info(f"Completed {len(test_results)} route tests")
        return test_results
    
    async def close(self) -> None:
        """Close browser and cleanup with timeout protection."""
        try:
            if self.browser:
                await asyncio.wait_for(self.browser.close(), timeout=3.0)
                self.browser = None
        except (asyncio.TimeoutError, Exception) as e:
            logger.warning(f"Error closing browser: {e}")
            # Force cleanup
            self.browser = None
        
        try:
            if self.playwright:
                await asyncio.wait_for(self.playwright.stop(), timeout=3.0)
                self.playwright = None
        except (asyncio.TimeoutError, Exception) as e:
            logger.warning(f"Error stopping Playwright: {e}")
            # Force cleanup
            self.playwright = None
        
        logger.debug("Playwright browser closed")

