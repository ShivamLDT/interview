"""Flow executor for executing user flows in browser."""
import asyncio
from typing import Dict, List, Any, Optional
from playwright.async_api import Page, BrowserContext
from devguardian.frontend.testing.playwright_runner import PlaywrightRunner
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class FlowExecutor:
    """Executes user flows in browser with API interception."""
    
    def __init__(
        self,
        playwright_runner: PlaywrightRunner,
        backend_url: str,
    ):
        """Initialize flow executor.
        
        Args:
            playwright_runner: Playwright runner instance.
            backend_url: Backend server URL for API interception.
        """
        self.playwright_runner = playwright_runner
        self.backend_url = backend_url.rstrip("/")
        self.captured_requests: List[Dict[str, Any]] = []
    
    async def execute_flow(
        self,
        flow: Dict[str, Any],
        viewport: Optional[Dict[str, int]] = None,
    ) -> Dict[str, Any]:
        """Execute a user flow.
        
        Args:
            flow: Flow definition.
            viewport: Optional viewport dimensions.
            
        Returns:
            Flow execution results.
        """
        flow_name = flow.get("name", "unknown")
        logger.info(f"Executing flow: {flow_name}")
        
        if viewport is None:
            viewport = {"width": 1920, "height": 1080}
        
        # Initialize browser if needed
        if self.playwright_runner.browser is None:
            await self.playwright_runner.initialize()
        
        # Create context and page
        context = await self.playwright_runner.create_context(viewport)
        page = await context.new_page()
        
        # Setup API interception
        self.captured_requests = []
        await self._setup_api_interception(page)
        
        try:
            steps = flow.get("steps", [])
            step_results = []
            errors = []
            
            for i, step in enumerate(steps):
                try:
                    step_result = await self._execute_step(page, step, i)
                    step_results.append(step_result)
                    
                    # Stop on critical failures
                    if step_result.get("status") == "failed" and step.get("critical", True):
                        errors.append(f"Step {i} failed: {step_result.get('error')}")
                        break
                
                except Exception as e:
                    logger.error(f"Flow '{flow_name}' step {i} error: {e}")
                    step_results.append({
                        "step_index": i,
                        "action": step.get("action"),
                        "status": "error",
                        "error": str(e),
                    })
                    errors.append(f"Step {i}: {str(e)}")
                    break
            
            # Determine overall flow status
            all_passed = all(
                result.get("status") == "passed"
                for result in step_results
            )
            
            return {
                "flow_name": flow_name,
                "status": "passed" if all_passed and not errors else "failed",
                "steps": step_results,
                "captured_requests": self.captured_requests,
                "errors": errors,
                "total_steps": len(steps),
                "passed_steps": len([r for r in step_results if r.get("status") == "passed"]),
            }
        
        finally:
            await page.close()
            await context.close()
    
    async def _setup_api_interception(self, page: Page) -> None:
        """Setup API request/response interception.
        
        Args:
            page: Playwright page.
        """
        async def handle_request(request):
            if self.backend_url in request.url:
                self.captured_requests.append({
                    "method": request.method,
                    "url": request.url,
                    "headers": request.headers,
                    "post_data": request.post_data,
                    "timestamp": asyncio.get_event_loop().time(),
                })
        
        async def handle_response(response):
            if self.backend_url in response.url:
                # Update existing request with response
                for req in self.captured_requests:
                    if req["url"] == response.url and req.get("response") is None:
                        try:
                            body = await response.body()
                            req["response"] = {
                                "status": response.status,
                                "status_text": response.status_text,
                                "headers": response.headers,
                                "body": body.decode("utf-8") if body else None,
                            }
                        except Exception as e:
                            logger.debug(f"Failed to capture response body: {e}")
        
        page.on("request", handle_request)
        page.on("response", handle_response)
    
    async def _execute_step(
        self,
        page: Page,
        step: Dict[str, Any],
        step_index: int,
    ) -> Dict[str, Any]:
        """Execute a single flow step.
        
        Args:
            page: Playwright page.
            step: Step definition.
            step_index: Step index.
            
        Returns:
            Step execution result.
        """
        action = step.get("action")
        
        try:
            if action == "navigate":
                url = step.get("url", "/")
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                await page.wait_for_load_state("networkidle", timeout=10000)
                return {"step_index": step_index, "action": action, "status": "passed"}
            
            elif action == "fill_form":
                fields = step.get("fields", {})
                for field_name, value in fields.items():
                    # Try by name first, then by selector
                    try:
                        await page.fill(f'input[name="{field_name}"]', str(value))
                    except Exception:
                        try:
                            await page.fill(f'#{field_name}', str(value))
                        except Exception:
                            await page.fill(field_name, str(value))
                return {"step_index": step_index, "action": action, "status": "passed"}
            
            elif action == "click":
                selector = step.get("selector")
                if selector:
                    await page.click(selector, timeout=10000)
                    await asyncio.sleep(0.5)  # Wait for action to complete
                return {"step_index": step_index, "action": action, "status": "passed"}
            
            elif action == "wait_for":
                wait_type = step.get("type", "selector")
                if wait_type == "selector":
                    selector = step.get("selector")
                    if selector:
                        await page.wait_for_selector(selector, timeout=10000)
                elif wait_type == "url":
                    expected_url = step.get("url")
                    if expected_url:
                        await page.wait_for_url(f"**{expected_url}", timeout=10000)
                elif wait_type == "time":
                    wait_time = step.get("time", 1)
                    await asyncio.sleep(wait_time)
                return {"step_index": step_index, "action": action, "status": "passed"}
            
            elif action == "assert_api":
                method = step.get("method", "GET")
                endpoint = step.get("endpoint")
                expected_status = step.get("expected_status", 200)
                
                # Find matching request
                matching_request = None
                for req in self.captured_requests:
                    if req["method"] == method and endpoint in req["url"]:
                        matching_request = req
                        break
                
                if not matching_request:
                    return {
                        "step_index": step_index,
                        "action": action,
                        "status": "failed",
                        "error": f"API call {method} {endpoint} not found",
                    }
                
                response = matching_request.get("response", {})
                actual_status = response.get("status")
                
                if isinstance(expected_status, list):
                    passed = actual_status in expected_status
                else:
                    passed = actual_status == expected_status
                
                return {
                    "step_index": step_index,
                    "action": action,
                    "status": "passed" if passed else "failed",
                    "expected_status": expected_status,
                    "actual_status": actual_status,
                }
            
            elif action == "assert_redirect":
                expected_url = step.get("expected_url")
                current_url = page.url
                
                passed = expected_url in current_url if expected_url else False
                return {
                    "step_index": step_index,
                    "action": action,
                    "status": "passed" if passed else "failed",
                    "expected_url": expected_url,
                    "actual_url": current_url,
                }
            
            elif action == "screenshot":
                screenshot_name = step.get("name", f"step_{step_index}")
                # Screenshot will be captured by caller if needed
                return {
                    "step_index": step_index,
                    "action": action,
                    "status": "passed",
                    "screenshot_name": screenshot_name,
                }
            
            elif action == "assert_text":
                selector = step.get("selector")
                expected_text = step.get("text")
                
                if selector and expected_text:
                    element = await page.query_selector(selector)
                    if element:
                        actual_text = await element.text_content()
                        passed = expected_text in (actual_text or "")
                        return {
                            "step_index": step_index,
                            "action": action,
                            "status": "passed" if passed else "failed",
                            "expected_text": expected_text,
                            "actual_text": actual_text,
                        }
                
                return {
                    "step_index": step_index,
                    "action": action,
                    "status": "failed",
                    "error": "Selector or text not provided",
                }
            
            elif action == "assert_visible":
                selector = step.get("selector")
                if selector:
                    try:
                        await page.wait_for_selector(selector, state="visible", timeout=5000)
                        return {"step_index": step_index, "action": action, "status": "passed"}
                    except Exception:
                        return {
                            "step_index": step_index,
                            "action": action,
                            "status": "failed",
                            "error": f"Element {selector} not visible",
                        }
            
            elif action == "assert_not_visible":
                selector = step.get("selector")
                if selector:
                    try:
                        await page.wait_for_selector(selector, state="hidden", timeout=5000)
                        return {"step_index": step_index, "action": action, "status": "passed"}
                    except Exception:
                        # Element is visible when it shouldn't be
                        return {
                            "step_index": step_index,
                            "action": action,
                            "status": "failed",
                            "error": f"Element {selector} is visible",
                        }
            
            else:
                return {
                    "step_index": step_index,
                    "action": action,
                    "status": "error",
                    "error": f"Unknown action: {action}",
                }
        
        except Exception as e:
            logger.error(f"Step execution error: {e}")
            return {
                "step_index": step_index,
                "action": action,
                "status": "error",
                "error": str(e),
            }
    
    def get_captured_requests(self) -> List[Dict[str, Any]]:
        """Get captured API requests.
        
        Returns:
            List of captured requests.
        """
        return self.captured_requests.copy()

