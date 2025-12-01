from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, field_validator


class AuthWorkflowConfig(BaseModel):
    """Authentication workflow testing configuration."""
    enabled: bool = Field(default=False, description="Enable auth workflow testing")
    login_endpoint: Optional[str] = Field(default=None, description="Login endpoint path")
    signup_endpoint: Optional[str] = Field(default=None, description="Signup endpoint path")
    logout_endpoint: Optional[str] = Field(default=None, description="Logout endpoint path")
    test_signup: bool = Field(default=True, description="Test signup flow")
    test_login: bool = Field(default=True, description="Test login flow")
    test_logout: bool = Field(default=True, description="Test logout flow")
    test_full_workflow: bool = Field(default=True, description="Test complete auth workflow")


class OTPConfig(BaseModel):
    """OTP testing configuration."""
    enabled: bool = Field(default=False, description="Enable OTP testing")
    signup_endpoint: Optional[str] = Field(default=None, description="Signup endpoint that sends OTP")
    verify_otp_endpoint: Optional[str] = Field(default=None, description="OTP verification endpoint")
    resend_otp_endpoint: Optional[str] = Field(default=None, description="Resend OTP endpoint")
    email_timeout: int = Field(default=60, description="Timeout for waiting for OTP email (seconds)")
    use_yopmail: bool = Field(default=True, description="Use Yopmail disposable email")


class RateLimitConfig(BaseModel):
    """Rate limiting testing configuration."""
    enabled: bool = Field(default=False, description="Enable rate limit testing")
    test_endpoints: List[str] = Field(default_factory=list, description="Endpoints to test for rate limiting")
    expected_limits: Dict[str, int] = Field(default_factory=dict, description="Expected rate limits per endpoint")
    test_recovery: bool = Field(default=True, description="Test rate limit recovery")


class FrameworkConfig(BaseModel):
    """Framework and discovery configuration."""
    language: Optional[str] = Field(default=None, description="Programming language (python, javascript, java, go, etc.)")
    framework: Optional[str] = Field(default=None, description="Framework name (flask, django, express, spring, etc.)")
    routes_file: Optional[str] = Field(default=None, description="Path to routes/URLs file if all routes in one file (e.g., app.py, routes.js, urls.py)")
    source_directory: Optional[str] = Field(default=None, description="Directory containing API source code (for scanning multiple files)")
    routes_directory: Optional[str] = Field(default=None, description="Directory containing route files (deprecated, use source_directory)")
    use_static_analysis: bool = Field(default=True, description="Use static code analysis for discovery")
    use_documentation: bool = Field(default=True, description="Parse OpenAPI/Swagger docs if available")
    use_runtime_inspection: bool = Field(default=False, description="Use runtime inspection (requires running app)")
    use_smart_probing: bool = Field(default=True, description="Use intelligent probing with hints")
    example_endpoints: List[str] = Field(default_factory=list, description="Example endpoints to use as patterns for discovery (for unsupported frameworks)")


class FrontendFrameworkConfig(BaseModel):
    """Frontend framework configuration."""
    framework: Optional[str] = Field(default=None, description="Frontend framework (react, vue, angular, svelte, etc.)")
    routes_file: Optional[str] = Field(default=None, description="Path to routes file (e.g., App.jsx, router.js)")
    routes_directory: Optional[str] = Field(default=None, description="Directory containing route definitions")
    build_output: Optional[str] = Field(default=None, description="Build output directory (dist, build, etc.)")


class TokenConfig(BaseModel):
    """Token configuration for authentication."""
    csrf_token: Optional[str] = Field(default=None, description="Manual CSRF token (auto-detected if not provided)")
    jwt_token: Optional[str] = Field(default=None, description="Manual JWT token")
    bearer_token: Optional[str] = Field(default=None, description="Manual Bearer token")
    custom_tokens: Dict[str, Dict[str, Any]] = Field(
        default_factory=dict,
        description="Custom tokens: {token_name: {value: '...', header: 'X-Custom-Header', expiry_seconds: 3600}}"
    )
    auto_detect: bool = Field(default=True, description="Auto-detect tokens based on framework")
    token_refresh: bool = Field(default=True, description="Automatically refresh expired tokens")


class BackendConfig(BaseModel):
    """Backend testing configuration."""
    base_url: str = Field(..., description="Base URL for API endpoints")
    timeout: int = Field(default=30, description="Request timeout in seconds")
    headers: Dict[str, str] = Field(default_factory=dict, description="Default headers")
    discovery: Dict[str, Any] = Field(default_factory=dict, description="Discovery settings")
    framework: Optional[FrameworkConfig] = Field(default_factory=FrameworkConfig, description="Framework and discovery settings")
    ai_enabled: bool = Field(default=False, description="Enable AI-assisted features")
    auth_workflow: Optional[AuthWorkflowConfig] = Field(default_factory=AuthWorkflowConfig, description="Auth workflow testing")
    otp: Optional[OTPConfig] = Field(default_factory=OTPConfig, description="OTP testing")
    rate_limiting: Optional[RateLimitConfig] = Field(default_factory=RateLimitConfig, description="Rate limiting testing")
    tokens: Optional[TokenConfig] = Field(default_factory=TokenConfig, description="Token configuration for authentication")

    

class StorageRetentionConfig(BaseModel):
    """Storage retention configuration."""
    keep_last_n_runs: int = Field(default=5, description="Keep last N test run directories")
    keep_days: Optional[int] = Field(default=None, description="Keep runs for N days (None = no time limit)")
    keep_failed_only: bool = Field(default=False, description="Only keep screenshots for failed tests")
    auto_cleanup: bool = Field(default=True, description="Automatically cleanup old runs after tests")


class VisualTestingConfig(BaseModel):
    """Visual testing configuration."""
    ssim_threshold: float = Field(default=0.85, description="SSIM similarity threshold")
    phash_threshold: int = Field(default=10, description="pHash difference threshold")
    ignore_regions: List[str] = Field(default_factory=list, description="CSS selectors to ignore")


class FrontendConfig(BaseModel):
    """Frontend testing configuration."""
    base_url: str = Field(..., description="Base URL for frontend application")
    routes: List[Any] = Field(default_factory=list, description="Routes to test")
    framework: Optional[FrontendFrameworkConfig] = Field(default_factory=FrontendFrameworkConfig, description="Frontend framework settings")
    browsers: List[str] = Field(default=["chromium"], description="Browsers to test")
    viewports: List[Dict[str, int]] = Field(
        default=[{"width": 1920, "height": 1080}],
        description="Viewport sizes to test"
    )
    screenshot_dir: str = Field(default=".devguardian/screenshots", description="Screenshot storage")
    git_analysis: bool = Field(default=True, description="Enable git diff analysis")
    use_dependency_graph: bool = Field(default=False, description="Use dependency graph for change detection")
    headless: bool = Field(default=True, description="Run browser in headless mode (set False to see tests in browser)")
    max_concurrent: Optional[int] = Field(default=3, description="Maximum concurrent pages")
    visual_testing: Optional[VisualTestingConfig] = Field(default_factory=VisualTestingConfig, description="Visual testing settings")
    storage_retention: Optional[StorageRetentionConfig] = Field(default_factory=StorageRetentionConfig, description="Storage retention settings")


class FullStackConfig(BaseModel):
    """Full-stack testing configuration."""
    frontend_url: str = Field(..., description="Frontend base URL")
    backend_url: str = Field(..., description="Backend base URL")
    flows: List[Dict[str, Any]] = Field(default_factory=list, description="E2E flow definitions")
    contracts: List[Dict[str, Any]] = Field(default_factory=list, description="Frontend-backend contracts")
    run_backend_tests: bool = Field(default=True, description="Run backend tests as part of full-stack")
    run_frontend_tests: bool = Field(default=True, description="Run frontend tests as part of full-stack")


class DatabaseConfig(BaseModel):
    """Database configuration."""
    url: str = Field(default="sqlite:///.devguardian/devguardian.db", description="Database URL")
    echo: bool = Field(default=False, description="Echo SQL queries")


class StorageConfig(BaseModel):
    """Storage configuration."""
    type: str = Field(default="local", description="Storage type: local or s3")
    local_path: str = Field(default=".devguardian/artifacts", description="Local storage path")
    s3_bucket: Optional[str] = Field(default=None, description="S3 bucket name")
    s3_region: Optional[str] = Field(default=None, description="S3 region")


class AIConfig(BaseModel):
    """AI integration configuration."""
    provider: str = Field(default="openai", description="AI provider")
    api_key: Optional[str] = Field(default=None, description="API key")
    model: str = Field(default="gpt-4", description="Model to use")
    enabled: bool = Field(default=False, description="Enable AI features")


class DevGuardianConfig(BaseModel):
    """Main DevGuardian configuration schema."""
    project_name: str = Field(..., description="Project name")
    version: str = Field(default="1.0.0", description="Project version")
    
    # Mode configuration
    backend: Optional[BackendConfig] = None
    frontend: Optional[FrontendConfig] = None
    fullstack: Optional[FullStackConfig] = None
    
    # Shared subsystems
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)
    ai: AIConfig = Field(default_factory=AIConfig)
    
    # General settings
    output_dir: str = Field(default=".devguardian", description="Output directory")
    verbose: bool = Field(default=False, description="Verbose logging")

    @field_validator("backend", "frontend", "fullstack", mode="before")
    @classmethod
    def validate_mode_config(cls, v):
        """Allow None for optional mode configs."""
        return v

    def get_active_modes(self) -> List[str]:
        """Get list of active testing modes."""
        modes = []
        if self.backend:
            modes.append("backend")
        if self.frontend:
            modes.append("frontend")
        if self.fullstack:
            modes.append("fullstack")
        return modes

