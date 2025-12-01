"""Framework detection and static analysis for API discovery."""
import ast
import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Any, Set
try:
    import yaml
except ImportError:
    yaml = None
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class FrameworkDetector:
    """Detects framework and extracts endpoints from code."""
    
    SUPPORTED_FRAMEWORKS = {
        "python": ["flask", "django", "fastapi", "tornado", "bottle"],
        "javascript": ["express", "koa", "hapi", "nest"],
        "typescript": ["express", "nest", "fastify"],
        "java": ["spring", "spring-boot", "jax-rs"],
        "go": ["gin", "echo", "fiber", "chi"],
        "csharp": ["aspnet", "aspnet-core"],
        "ruby": ["rails", "sinatra"],
        "php": ["laravel", "slim", "symfony"],
    }
    
    def __init__(self, project_root: Path):
        """Initialize framework detector.
        
        Args:
            project_root: Root directory of the project.
        """
        self.project_root = Path(project_root)
        self.detected_framework: Optional[str] = None
        self.detected_language: Optional[str] = None
    
    def detect_framework(self) -> Dict[str, Any]:
        """Detect framework from project files.
        
        Returns:
            Dictionary with framework information.
        """
        result = {
            "language": None,
            "framework": None,
            "confidence": "low",
            "indicators": [],
        }
        
        # Check package files
        package_files = {
            "requirements.txt": self._check_python_framework,
            "package.json": self._check_js_framework,
            "pom.xml": self._check_java_framework,
            "go.mod": self._check_go_framework,
            "composer.json": self._check_php_framework,
            "Gemfile": self._check_ruby_framework,
        }
        
        for filename, checker in package_files.items():
            file_path = self.project_root / filename
            if file_path.exists():
                framework_info = checker(file_path)
                if framework_info:
                    result.update(framework_info)
                    break
        
        # Also check for common framework files
        framework_files = {
            "manage.py": {"language": "python", "framework": "django"},
            "app.py": {"language": "python", "framework": "flask"},
            "main.py": {"language": "python", "framework": "fastapi"},
            "server.js": {"language": "javascript", "framework": "express"},
            "app.js": {"language": "javascript", "framework": "express"},
        }
        
        for filename, info in framework_files.items():
            if (self.project_root / filename).exists():
                if not result["framework"]:
                    result.update(info)
                    result["confidence"] = "medium"
                break
        
        self.detected_framework = result["framework"]
        self.detected_language = result["language"]
        
        return result
    
    def _check_python_framework(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """Check Python framework from requirements.txt."""
        try:
            content = file_path.read_text()
            indicators = []
            
            if "flask" in content.lower():
                return {"language": "python", "framework": "flask", "indicators": ["flask in requirements"]}
            if "django" in content.lower():
                return {"language": "python", "framework": "django", "indicators": ["django in requirements"]}
            if "fastapi" in content.lower() or "uvicorn" in content.lower():
                return {"language": "python", "framework": "fastapi", "indicators": ["fastapi in requirements"]}
        except Exception:
            pass
        return None
    
    def _check_js_framework(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """Check JavaScript framework from package.json."""
        try:
            data = json.loads(file_path.read_text())
            deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
            
            if "express" in deps:
                return {"language": "javascript", "framework": "express", "indicators": ["express in package.json"]}
            if "koa" in deps:
                return {"language": "javascript", "framework": "koa", "indicators": ["koa in package.json"]}
            if "@nestjs/core" in deps:
                return {"language": "typescript", "framework": "nest", "indicators": ["nestjs in package.json"]}
        except Exception:
            pass
        return None
    
    def _check_java_framework(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """Check Java framework from pom.xml."""
        # Simplified - would need XML parsing
        try:
            content = file_path.read_text()
            if "spring-boot" in content.lower():
                return {"language": "java", "framework": "spring-boot", "indicators": ["spring-boot in pom.xml"]}
        except Exception:
            pass
        return None
    
    def _check_go_framework(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """Check Go framework from go.mod."""
        try:
            content = file_path.read_text()
            if "github.com/gin-gonic/gin" in content:
                return {"language": "go", "framework": "gin", "indicators": ["gin in go.mod"]}
            if "github.com/labstack/echo" in content:
                return {"language": "go", "framework": "echo", "indicators": ["echo in go.mod"]}
        except Exception:
            pass
        return None
    
    def _check_php_framework(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """Check PHP framework from composer.json."""
        try:
            data = json.loads(file_path.read_text())
            deps = {**data.get("require", {}), **data.get("require-dev", {})}
            
            if "laravel/framework" in deps:
                return {"language": "php", "framework": "laravel", "indicators": ["laravel in composer.json"]}
        except Exception:
            pass
        return None
    
    def _check_ruby_framework(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """Check Ruby framework from Gemfile."""
        try:
            content = file_path.read_text()
            if "rails" in content.lower():
                return {"language": "ruby", "framework": "rails", "indicators": ["rails in Gemfile"]}
        except Exception:
            pass
        return None


class StaticAnalyzer:
    """Extracts endpoints from source code using static analysis."""
    
    def __init__(self, project_root: Path, framework: Optional[str] = None, language: Optional[str] = None):
        """Initialize static analyzer.
        
        Args:
            project_root: Project root directory.
            framework: Detected framework.
            language: Detected language.
        """
        self.project_root = Path(project_root)
        self.framework = framework
        self.language = language
    
    def extract_endpoints(
        self,
        routes_file: Optional[Path] = None,
        source_directory: Optional[Path] = None,
    ) -> List[Dict[str, Any]]:
        """Extract endpoints from code.
        
        Args:
            routes_file: Optional specific routes file to analyze.
            source_directory: Optional source directory to scan.
            
        Returns:
            List of endpoint dictionaries.
        """
        endpoints = []
        
        if self.language == "python":
            endpoints.extend(self._extract_python_endpoints(routes_file, source_directory))
        elif self.language in ["javascript", "typescript"]:
            endpoints.extend(self._extract_js_endpoints(routes_file, source_directory))
        # Add more language extractors as needed
        
        return endpoints
    
    def _extract_python_endpoints(self, routes_file: Optional[Path] = None, source_directory: Optional[Path] = None) -> List[Dict[str, Any]]:
        """Extract endpoints from Python code.
        
        Args:
            routes_file: Optional specific routes file to analyze.
            source_directory: Optional source directory to scan.
            
        Returns:
            List of extracted endpoints.
        """
        endpoints = []
        
        # Determine search root
        if source_directory:
            search_root = Path(source_directory)
            if not search_root.is_absolute():
                search_root = self.project_root / search_root
        else:
            search_root = self.project_root
        
        # If specific routes file provided, analyze it
        if routes_file:
            if routes_file.is_absolute():
                files_to_analyze = [routes_file]
            else:
                files_to_analyze = [search_root / routes_file]
        else:
            # Find Python files based on framework and source directory
            if self.framework == "flask":
                # Flask: scan all Python files in directory
                files_to_analyze = list(search_root.rglob("*.py"))
                logger.info(f"Scanning {len(files_to_analyze)} Python files for Flask routes")
            elif self.framework == "django":
                # Django: scan all urls.py files recursively (handles multiple apps)
                # This finds urls.py in root, apps, and subdirectories
                files_to_analyze = list(search_root.rglob("urls.py"))
                logger.info(f"Found {len(files_to_analyze)} urls.py files for Django (scanning all apps)")
            elif self.framework == "fastapi":
                # FastAPI: scan all Python files
                files_to_analyze = list(search_root.rglob("*.py"))
                logger.info(f"Scanning {len(files_to_analyze)} Python files for FastAPI routes")
            else:
                # Default: scan all Python files
                files_to_analyze = list(search_root.rglob("*.py"))
                logger.info(f"Scanning {len(files_to_analyze)} Python files")
        
        for file_path in files_to_analyze[:50]:  # Limit to first 50 files
            try:
                if self.framework == "flask":
                    endpoints.extend(self._extract_flask_routes(file_path))
                elif self.framework == "django":
                    endpoints.extend(self._extract_django_routes(file_path))
                elif self.framework == "fastapi":
                    endpoints.extend(self._extract_fastapi_routes(file_path))
            except Exception as e:
                logger.debug(f"Error analyzing {file_path}: {e}")
        
        return endpoints
    
    def _extract_flask_routes(self, file_path: Path) -> List[Dict[str, Any]]:
        """Extract Flask routes from Python file."""
        endpoints = []
        
        try:
            tree = ast.parse(file_path.read_text())
            
            for node in ast.walk(tree):
                # Look for @app.route() decorators
                if isinstance(node, ast.FunctionDef):
                    for decorator in node.decorator_list:
                        if isinstance(decorator, ast.Call):
                            if isinstance(decorator.func, ast.Attribute):
                                if decorator.func.attr == "route":
                                    # Extract route path
                                    if decorator.args:
                                        path_arg = decorator.args[0]
                                        if isinstance(path_arg, ast.Constant):
                                            path = path_arg.value
                                            
                                            # Extract methods
                                            methods = ["GET"]
                                            for keyword in decorator.keywords:
                                                if keyword.arg == "methods":
                                                    if isinstance(keyword.value, ast.List):
                                                        methods = [
                                                            elt.value if isinstance(elt, ast.Constant) else str(elt)
                                                            for elt in keyword.value.elts
                                                        ]
                                            
                                            endpoints.append({
                                                "path": path,
                                                "methods": methods,
                                                "file": str(file_path.relative_to(self.project_root)),
                                            })
        except Exception as e:
            logger.debug(f"Error parsing Flask routes from {file_path}: {e}")
        
        return endpoints
    
    def _extract_django_routes(self, file_path: Path) -> List[Dict[str, Any]]:
        """Extract Django URL patterns from urls.py."""
        endpoints = []
        
        try:
            tree = ast.parse(file_path.read_text())
            
            for node in ast.walk(tree):
                # Look for urlpatterns
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name) and target.id == "urlpatterns":
                            # Parse URL patterns
                            if isinstance(node.value, ast.List):
                                for pattern in node.value.elts:
                                    if isinstance(pattern, ast.Call):
                                        # Extract path and view
                                        if pattern.args:
                                            path_arg = pattern.args[0]
                                            if isinstance(path_arg, ast.Constant):
                                                path = path_arg.value
                                                # For Django, ensure trailing slashes for non-root paths
                                                # This prevents APPEND_SLASH redirect issues for POST requests
                                                # Skip if path contains URL patterns (they'll be converted later)
                                                if path != "/" and not path.endswith("/") and "<" not in path and "{" not in path:
                                                    path = f"{path}/"
                                                endpoints.append({
                                                    "path": path,
                                                    "methods": ["GET", "POST"],  # Default for Django
                                                    "file": str(file_path.relative_to(self.project_root)),
                                                })
        except Exception as e:
            logger.debug(f"Error parsing Django routes from {file_path}: {e}")
        
        return endpoints
    
    def _extract_fastapi_routes(self, file_path: Path) -> List[Dict[str, Any]]:
        """Extract FastAPI routes from Python file."""
        endpoints = []
        
        try:
            tree = ast.parse(file_path.read_text())
            
            for node in ast.walk(tree):
                # Look for @app.get(), @app.post(), etc.
                if isinstance(node, ast.FunctionDef):
                    for decorator in node.decorator_list:
                        if isinstance(decorator, ast.Call):
                            if isinstance(decorator.func, ast.Attribute):
                                method = decorator.func.attr.upper()
                                if method in ["GET", "POST", "PUT", "DELETE", "PATCH"]:
                                    # Extract route path
                                    if decorator.args:
                                        path_arg = decorator.args[0]
                                        if isinstance(path_arg, ast.Constant):
                                            path = path_arg.value
                                            endpoints.append({
                                                "path": path,
                                                "methods": [method],
                                                "file": str(file_path.relative_to(self.project_root)),
                                            })
        except Exception as e:
            logger.debug(f"Error parsing FastAPI routes from {file_path}: {e}")
        
        return endpoints
    
    def _extract_js_endpoints(self, routes_file: Optional[Path] = None, source_directory: Optional[Path] = None) -> List[Dict[str, Any]]:
        """Extract endpoints from JavaScript/TypeScript code."""
        endpoints = []
        
        # Determine search root
        if source_directory:
            search_root = Path(source_directory)
            if not search_root.is_absolute():
                search_root = self.project_root / search_root
        else:
            search_root = self.project_root
        
        # If specific routes file provided, analyze it
        if routes_file:
            if routes_file.is_absolute():
                files_to_analyze = [routes_file]
            else:
                files_to_analyze = [search_root / routes_file]
        else:
            # Find JavaScript/TypeScript files in source directory
            files_to_analyze = []
            if search_root.exists():
                files_to_analyze.extend(list(search_root.rglob("*.js")))
                files_to_analyze.extend(list(search_root.rglob("*.ts")))
                # Exclude node_modules
                files_to_analyze = [f for f in files_to_analyze if "node_modules" not in str(f)]
            logger.info(f"Scanning {len(files_to_analyze)} JS/TS files for Express routes")
        
        # Express.js patterns (same as codebase_chunker)
        express_patterns = [
            r'app\.(get|post|put|delete|patch|options)\s*\(\s*["\']([^"\']+)["\']',
            r'router\.(get|post|put|delete|patch|options)\s*\(\s*["\']([^"\']+)["\']',
        ]
        
        for file_path in files_to_analyze[:100]:  # Limit to first 100 files
            try:
                content = file_path.read_text(encoding="utf-8")
                
                for pattern in express_patterns:
                    for match in re.finditer(pattern, content, re.IGNORECASE):
                        method = match.group(1).upper()
                        route_path = match.group(2)
                        
                        # Normalize path
                        if route_path and not route_path.startswith("/"):
                            route_path = f"/{route_path}"
                        
                        endpoints.append({
                            "path": route_path,
                            "methods": [method],
                            "file": str(file_path.relative_to(self.project_root)),
                        })
            except Exception as e:
                logger.debug(f"Error parsing JS/TS routes from {file_path}: {e}")
        
        return endpoints


class DocumentationParser:
    """Parses API documentation files (OpenAPI, Postman, etc.)."""
    
    def __init__(self, project_root: Path):
        """Initialize documentation parser.
        
        Args:
            project_root: Project root directory.
        """
        self.project_root = Path(project_root)
    
    def find_documentation_files(self) -> List[Path]:
        """Find API documentation files in project.
        
        Returns:
            List of documentation file paths.
        """
        files = []
        
        patterns = [
            "**/openapi.{json,yaml,yml}",
            "**/swagger.{json,yaml,yml}",
            "**/api-docs.{json,yaml,yml}",
            "**/*.postman_collection.json",
            "**/schema.graphql",
        ]
        
        for pattern in patterns:
            files.extend(self.project_root.glob(pattern))
        
        return files
    
    def parse_openapi(self, file_path: Path) -> List[Dict[str, Any]]:
        """Parse OpenAPI/Swagger specification.
        
        Args:
            file_path: Path to OpenAPI file.
            
        Returns:
            List of endpoint dictionaries.
        """
        endpoints = []
        
        try:
            content = file_path.read_text()
            
            # Try YAML first
            if yaml:
                try:
                    spec = yaml.safe_load(content)
                except:
                    # Try JSON
                    spec = json.loads(content)
            else:
                # No yaml module, try JSON only
                spec = json.loads(content)
            
            for path, methods in spec.get("paths", {}).items():
                for method, details in methods.items():
                    if method.upper() in ["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"]:
                        endpoints.append({
                            "path": path,
                            "method": method.upper(),
                            "parameters": details.get("parameters", []),
                            "request_body": details.get("requestBody"),
                            "responses": details.get("responses"),
                            "description": details.get("summary") or details.get("description"),
                            "source": "openapi",
                        })
        except Exception as e:
            logger.error(f"Error parsing OpenAPI file {file_path}: {e}")
        
        return endpoints

