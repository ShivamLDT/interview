import click
from pathlib import Path
from devguardian.config import ConfigManager
from devguardian.backend.discovery.framework_detector import FrameworkDetector
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


@click.command()
@click.option(
    "--project-name",
    "-n",
    prompt="Project name",
    help="Name of the project",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    default="devguardian.yaml",
    help="Output path for config file",
)
@click.option(
    "--non-interactive",
    is_flag=True,
    help="Skip interactive questions and use defaults",
)
def init_command(project_name, output, non_interactive):
    """Initialize a new DevGuardian project with interactive setup."""
    output_path = Path(output)
    
    if output_path.exists():
        if not click.confirm(f"Config file {output_path} already exists. Overwrite?"):
            click.echo("Cancelled.")
            return
    
    click.echo("\n" + "="*60)
    click.echo("  DevGuardian Project Initialization")
    click.echo("="*60 + "\n")
    
    # Detect framework automatically
    project_root = Path.cwd()
    framework_detector = FrameworkDetector(project_root)
    detected = framework_detector.detect_framework()
    
    config_data = {
        "project_name": project_name,
        "version": "1.0.0",
    }
    
    # Ask about testing modes
    if not non_interactive:
        click.echo("📋 Testing Modes")
        click.echo("-" * 60)
        test_backend = click.confirm("  Do you want to test Backend (API)?", default=True)
        test_frontend = click.confirm("  Do you want to test Frontend (UI)?", default=True)
        click.echo()
    else:
        test_backend = True
        test_frontend = True
    
    # Backend configuration
    if test_backend:
        config_data["backend"] = {}
        config_data["backend"]["framework"] = {}  # Initialize framework config early
        
        if not non_interactive:
            click.echo("🔧 Backend Configuration")
            click.echo("-" * 60)
            
            # Base URL
            base_url = click.prompt(
                "  Backend base URL",
                default="http://127.0.0.1:8000/",
                type=str,
            )
            config_data["backend"]["base_url"] = base_url
            
            # Framework detection
            if detected.get("framework"):
                click.echo(f"\n  ✅ Detected: {detected['language']} / {detected['framework']}")
                use_detected = click.confirm(
                    f"  Use detected framework ({detected['framework']})?",
                    default=True,
                )
                
                if use_detected:
                    config_data["backend"]["framework"] = {
                        "language": detected["language"],
                        "framework": detected["framework"],
                    }
                else:
                    language = click.prompt(
                        "  Programming language",
                        type=click.Choice(["python", "javascript", "typescript", "java", "go", "csharp", "ruby", "php", "other"]),
                        default=detected.get("language", "python"),
                    )
                    framework = click.prompt(
                        "  Framework name",
                        default=detected.get("framework", "flask"),
                        type=str,
                    )
                    config_data["backend"]["framework"] = {
                        "language": language,
                        "framework": framework,
                    }
            else:
                language = click.prompt(
                    "  Programming language",
                    type=click.Choice(["python", "javascript", "typescript", "java", "go", "csharp", "ruby", "php", "other"]),
                    default="python",
                )
                framework = click.prompt(
                    "  Framework name",
                    default="flask",
                    type=str,
                )
                config_data["backend"]["framework"] = {
                    "language": language,
                    "framework": framework,
                }
            
            # Source code location (ask after framework is set)
            click.echo("\n  📁 Source Code Location")
            click.echo("     How are your API routes organized?")
            route_organization = click.prompt(
                "     [1] Single routes file  [2] Multiple files in directory  [3] Skip",
                type=click.Choice(["1", "2", "3"]),
                default="2",
            )
            
            if route_organization == "1":
                # Single routes file
                routes_file = click.prompt(
                    "     Routes file path (e.g., app.py, routes.js, urls.py)",
                    default="",
                    type=str,
                )
                if routes_file:
                    routes_path = (project_root / routes_file).resolve()
                    if routes_path.exists():
                        click.echo(f"     ✅ Found: {routes_path}")
                        config_data["backend"]["framework"]["routes_file"] = routes_file
                    else:
                        click.echo(f"     ⚠️  File not found: {routes_file}")
                        if click.confirm("     Continue anyway?", default=True):
                            config_data["backend"]["framework"]["routes_file"] = routes_file
            
            elif route_organization == "2":
                # Directory with multiple files
                click.echo("     For Django: This will scan all 'urls.py' files recursively")
                click.echo("     For Flask: This will scan all '.py' files in the directory")
                source_dir = click.prompt(
                    "     Directory containing API source code",
                    default=".",
                    type=str,
                )
                # Validate directory exists
                source_path = Path(source_dir).resolve()
                if not source_path.exists():
                    click.echo(f"     ⚠️  Warning: Directory '{source_dir}' does not exist")
                    if not click.confirm("     Continue anyway?", default=True):
                        click.echo("Cancelled.")
                        return
                else:
                    click.echo(f"     ✅ Found: {source_path}")
                
                # Store relative path
                if source_path != project_root:
                    config_data["backend"]["framework"]["source_directory"] = str(source_path.relative_to(project_root))
                else:
                    config_data["backend"]["framework"]["source_directory"] = "."
            
            # Discovery preferences
            click.echo("\n  Discovery Options:")
            use_static = click.confirm("    Use static code analysis?", default=True)
            use_docs = click.confirm("    Parse OpenAPI/Swagger docs?", default=True)
            use_probing = click.confirm("    Use smart probing (with hints)?", default=True)
            
            config_data["backend"]["framework"]["use_static_analysis"] = use_static
            config_data["backend"]["framework"]["use_documentation"] = use_docs
            config_data["backend"]["framework"]["use_smart_probing"] = use_probing
            
            # Check if framework is supported for static analysis
            supported_frameworks = ["flask", "django", "fastapi", "express", "spring", "spring-boot", "gin", "echo"]
            framework_name = config_data["backend"]["framework"].get("framework", "").lower()
            framework_supported = framework_name in supported_frameworks
            
            # Ask for example endpoints if:
            # 1. Framework not supported, OR
            # 2. Static analysis disabled, OR
            # 3. User wants to provide examples anyway
            should_ask_examples = not framework_supported or not use_static
            
            if should_ask_examples:
                if not framework_supported:
                    click.echo(f"\n  ⚠️  Framework '{framework_name}' not fully supported for static analysis")
                    click.echo("     We'll use pattern-based discovery from example endpoints instead.")
                elif not use_static:
                    click.echo("\n  ℹ️  Static analysis is disabled")
                    click.echo("     Providing example endpoints will help discover more endpoints.")
                
                click.echo("\n  📝 Example Endpoints (Pattern-Based Discovery)")
                click.echo("     Provide 3-5 example endpoint paths (base URL is already set).")
                click.echo("     Format: Just the path, without base URL")
                click.echo("     Examples:")
                click.echo("       • /api/v1/users")
                click.echo("       • /api/v1/posts/123")
                click.echo("       • /api/v1/users/1/posts")
                click.echo("       • /api/v1/categories")
                click.echo("     (Base URL: " + config_data["backend"]["base_url"] + ")")
                
                example_input = click.prompt(
                    "     Example endpoint paths (comma-separated)",
                    default="",
                    type=str,
                )
                
                if example_input:
                    example_endpoints = [e.strip() for e in example_input.split(",") if e.strip()]
                    config_data["backend"]["framework"]["example_endpoints"] = example_endpoints
                    click.echo(f"     ✅ Added {len(example_endpoints)} example endpoints")
                    click.echo(f"     🔍 Will generate variations and discover similar endpoints")
            else:
                # Framework is supported, but still offer example endpoints as optional enhancement
                provide_examples = click.confirm(
                    "\n  📝 Provide example endpoints for enhanced discovery? (optional)",
                    default=False,
                )
                
                if provide_examples:
                    click.echo("     Provide a few example endpoint paths to enhance discovery:")
                    click.echo("     Format: Just the path (e.g., /api/v1/users, /api/v1/posts)")
                    click.echo("     (Base URL: " + config_data["backend"]["base_url"] + ")")
                    example_input = click.prompt(
                        "     Example endpoint paths (comma-separated)",
                        default="",
                        type=str,
                    )
                    
                    if example_input:
                        example_endpoints = [e.strip() for e in example_input.split(",") if e.strip()]
                        config_data["backend"]["framework"]["example_endpoints"] = example_endpoints
                        click.echo(f"     ✅ Added {len(example_endpoints)} example endpoints")
            
            # Token configuration
            if click.confirm("\n  Configure authentication tokens?", default=False):
                config_data["backend"]["tokens"] = {}
                config_data["backend"]["tokens"]["auto_detect"] = click.confirm(
                    "    Auto-detect tokens based on framework?",
                    default=True,
                )
                
                if not config_data["backend"]["tokens"]["auto_detect"]:
                    # Manual token configuration
                    if click.confirm("    Provide CSRF token manually?", default=False):
                        csrf_token = click.prompt("      CSRF token value", default="", type=str)
                        if csrf_token:
                            config_data["backend"]["tokens"]["csrf_token"] = csrf_token
                    
                    if click.confirm("    Provide JWT/Bearer token manually?", default=False):
                        jwt_token = click.prompt("      JWT/Bearer token value", default="", type=str)
                        if jwt_token:
                            config_data["backend"]["tokens"]["jwt_token"] = jwt_token
                    
                    if click.confirm("    Add custom token?", default=False):
                        custom_tokens = {}
                        while True:
                            token_name = click.prompt("      Token name (or Enter to finish)", default="", type=str)
                            if not token_name:
                                break
                            token_value = click.prompt(f"      {token_name} token value", type=str)
                            header_name = click.prompt(f"      Header name for {token_name}", default=f"X-{token_name}-Token", type=str)
                            expiry = click.prompt(f"      Expiry (seconds, 0 for no expiry)", type=int, default=3600)
                            custom_tokens[token_name] = {
                                "value": token_value,
                                "header": header_name,
                                "expiry_seconds": expiry if expiry > 0 else None,
                            }
                        if custom_tokens:
                            config_data["backend"]["tokens"]["custom_tokens"] = custom_tokens
            
            # AI
            use_ai = click.confirm("\n  Enable AI-powered schema inference?", default=False)
            if use_ai:
                config_data["ai"] = {
                    "enabled": True,
                    "provider": "openai",
                    "api_key": "${OPENAI_API_KEY}",
                    "model": "gpt-3.5-turbo",
                }
            
            click.echo()
        else:
            # Non-interactive defaults
            config_data["backend"]["base_url"] = "http://127.0.0.1:8000/"
            if detected.get("framework"):
                config_data["backend"]["framework"] = {
                    "language": detected["language"],
                    "framework": detected["framework"],
                }
            config_data["ai"] = {"enabled": False}
    
    # Frontend configuration
    if test_frontend:
        config_data["frontend"] = {}
        
        if not non_interactive:
            click.echo("🎨 Frontend Configuration")
            click.echo("-" * 60)
            
            base_url = click.prompt(
                "  Frontend base URL",
                default="http://127.0.0.1:3000/",
                type=str,
            )
            config_data["frontend"]["base_url"] = base_url
            
            # Browser visibility for frontend
            click.echo("\n  🎨 Frontend Browser Options:")
            headless = not click.confirm("    Run browser in visible mode? (see tests in real-time)", default=False)
            config_data["frontend"]["headless"] = headless
            if not headless:
                click.echo("     ✅ Browser will be visible during frontend tests")
            
            # Frontend framework
            frontend_framework = click.prompt(
                "  Frontend framework",
                type=click.Choice(["react", "vue", "angular", "svelte", "other", "none"]),
                default="react",
            )
            if frontend_framework != "none":
                config_data["frontend"]["framework"] = {
                    "framework": frontend_framework,
                }
            
            # Routes
            click.echo("\n  Routes to test (comma-separated, e.g., /, /login, /dashboard):")
            routes_input = click.prompt("  Routes", default="/", type=str)
            routes = [r.strip() for r in routes_input.split(",")]
            config_data["frontend"]["routes"] = routes
            
            click.echo()
        else:
            # Non-interactive defaults
            config_data["frontend"]["base_url"] = "http://127.0.0.1:3000/"
            config_data["frontend"]["routes"] = ["/"]
    
    # Generate config file
    config_manager = ConfigManager()
    config_manager.create_config_from_dict(config_data, output_path)
    
    click.echo("="*60)
    click.echo(f"✅ Created DevGuardian config: {output_path}")
    click.echo("="*60)
    click.echo("\n📝 Next steps:")
    click.echo("  1. Review and edit devguardian.yaml if needed")
    if test_backend:
        click.echo("  2. Make sure your backend server is running")
    if test_frontend:
        click.echo("  3. Make sure your frontend server is running")
    click.echo("  4. Run 'devguardian test' to start testing\n")

