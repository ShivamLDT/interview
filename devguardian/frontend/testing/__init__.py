"""Frontend testing module."""
from devguardian.frontend.testing.playwright_runner import PlaywrightRunner
from devguardian.frontend.testing.screenshot_capture import ScreenshotCapture
from devguardian.frontend.testing.dom_capture import DOMCapture

__all__ = ["PlaywrightRunner", "ScreenshotCapture", "DOMCapture"]

