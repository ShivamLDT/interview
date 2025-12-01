"""Codebase chunker for extracting route definitions from various frameworks."""
import ast
import re
from pathlib import Path
from typing import List, Optional, Dict, Any, Union
from dataclasses import dataclass
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class RouteChunk:
    """Represents a route definition chunk from code."""
    file_path: Path
    file_type: str  # python, javascript, typescript, etc.
    framework: str  # django, flask, fastapi, express, etc.
    code_content: str
    route_path: Optional[str] = None
    http_method: Optional[str] = None
    line_start: int = 0
    line_end: int = 0
    handler_name: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class CodeChunk:
    """Represents a general code chunk from the codebase (controllers, models, services, etc.)."""
    file_path: Path
    file_type: str  # python, javascript, typescript, java, etc.
    chunk_type: str  # route, controller, model, service, view, etc.
    code_content: str
    class_name: Optional[str] = None
    function_name: Optional[str] = None
    line_start: int = 0
    line_end: int = 0
    imports: List[str] = None
    metadata: Optional[Dict[str, Any]] = None
    
    def __post_init__(self):
        if self.imports is None:
            self.imports = []


class CodebaseChunker:
    """Extracts code structure from entire codebase by analyzing actual code, not file patterns."""
    
    # File extensions to process (all code files)
    CODE_EXTENSIONS = {
        "python": [".py"],
        "javascript": [".js", ".jsx"],
        "typescript": [".ts", ".tsx"],
        "java": [".java"],
        "go": [".go"],
        "ruby": [".rb"],
        "php": [".php"],
        "csharp": [".cs"],
    }
    
    # Directories to exclude
    EXCLUDE_DIRS = {
        "__pycache__", ".git", ".svn", ".hg", "node_modules", "venv", "env",
        ".venv", "vendor", "target", "build", "dist", ".devguardian", ".pytest_cache",
        ".mypy_cache", ".idea", ".vscode", "coverage", ".coverage", "htmlcov",
    }
    
    def __init__(self, project_root: Path):
        """Initialize codebase chunker.
        
        Args:
            project_root: Root directory of the project.
        """
        self.project_root = Path(project_root)
        # Cache for code relationships (imports, function calls, etc.)
        self.code_relationships: Dict[str, Dict[str, Any]] = {}
    
    def _should_exclude_file(self, file_path: Path) -> bool:
        """Check if file should be excluded from indexing."""
        # Check if in excluded directory
        for part in file_path.parts:
            if part in self.EXCLUDE_DIRS:
                return True
        
        # Check if hidden file
        if any(part.startswith('.') for part in file_path.parts if part != file_path.parts[0]):
            # Allow .py files even in hidden dirs if they're not in exclude list
            if file_path.suffix in ['.py', '.js', '.ts', '.java', '.go', '.rb']:
                # Check if parent is excluded
                for parent in file_path.parents:
                    if parent.name in self.EXCLUDE_DIRS:
                        return True
            else:
                return True
        
        return False
    
    def _get_all_code_files(self) -> List[Path]:
        """Get all code files in the project, excluding common build/cache directories."""
        code_files = []
        
        # Get all supported file extensions
        all_extensions = []
        for exts in self.CODE_EXTENSIONS.values():
            all_extensions.extend(exts)
        
        logger.info(f"Scanning entire codebase for code files (extensions: {all_extensions})...")
        
        # Walk through all files
        for ext in all_extensions:
            for file_path in self.project_root.rglob(f"*{ext}"):
                if not file_path.is_file():
                    continue
                
                if self._should_exclude_file(file_path):
                    continue
                
                code_files.append(file_path)
        
        logger.info(f"Found {len(code_files)} code files in codebase")
        return code_files
    
    async def extract_route_chunks(self, framework: Optional[str] = None) -> List[RouteChunk]:
        """Extract route definition chunks from entire codebase by analyzing code structure.
        
        This method scans ALL code files and uses AST/parsing to find route definitions,
        regardless of file naming conventions.
        
        Args:
            framework: Optional framework name (detected automatically if not provided).
            
        Returns:
            List of route chunks with handler mappings.
        """
        chunks = []
        
        # Detect framework if not provided
        if not framework:
            framework = self._detect_framework()
        
        logger.info(f"Extracting route chunks from entire codebase (framework: {framework})")
        
        # Get ALL code files (not just specific patterns)
        code_files = self._get_all_code_files()
        
        logger.info(f"Analyzing {len(code_files)} code files for route definitions...")
        
        # Extract routes from each file by analyzing code structure
        for file_path in code_files:
            try:
                file_type = self._get_file_type(file_path)
                if not file_type:
                    continue
                
                detected_framework = framework or self._detect_framework_from_file(file_path)
                
                # Extract routes by analyzing code structure
                if file_type == "python":
                    file_chunks = self._extract_python_routes(file_path, detected_framework)
                elif file_type in ["javascript", "typescript"]:
                    file_chunks = self._extract_js_routes(file_path, detected_framework)
                elif file_type == "java":
                    file_chunks = self._extract_java_routes(file_path, detected_framework)
                elif file_type == "go":
                    file_chunks = self._extract_go_routes(file_path, detected_framework)
                elif file_type == "ruby":
                    file_chunks = self._extract_ruby_routes(file_path, detected_framework)
                else:
                    file_chunks = []
                
                chunks.extend(file_chunks)
                
            except Exception as e:
                logger.debug(f"Error extracting routes from {file_path}: {e}")
        
        logger.info(f"Extracted {len(chunks)} route chunks from entire codebase")
        return chunks
    
    async def extract_codebase_structure(self, framework: Optional[str] = None) -> List[CodeChunk]:
        """Extract entire codebase structure by analyzing ALL code files.
        
        This method scans the entire codebase and extracts:
        - Classes (controllers, models, services, etc.)
        - Functions (handlers, utilities, etc.)
        - Imports and relationships
        - Code structure regardless of naming conventions
        
        Args:
            framework: Optional framework name (detected automatically if not provided).
            
        Returns:
            List of code chunks representing the entire codebase structure with relationships.
        """
        chunks = []
        
        # Detect framework if not provided
        if not framework:
            framework = self._detect_framework()
        
        logger.info(f"Extracting entire codebase structure (framework: {framework})")
        
        # Get ALL code files (not just specific patterns)
        code_files = self._get_all_code_files()
        
        logger.info(f"Analyzing {len(code_files)} code files for code structure...")
        
        # Extract structure from each file
        for file_path in code_files:
            try:
                file_type = self._get_file_type(file_path)
                if not file_type:
                    continue
                
                content = file_path.read_text(encoding="utf-8", errors="ignore")
                
                # Determine chunk type by analyzing code content, not file name
                chunk_type = self._detect_chunk_type_from_content(content, file_path, framework)
                
                if file_type == "python":
                    file_chunks = self._extract_python_structure(file_path, content, chunk_type, framework)
                elif file_type in ["javascript", "typescript"]:
                    file_chunks = self._extract_js_structure(file_path, content, chunk_type, framework)
                elif file_type == "java":
                    file_chunks = self._extract_java_structure(file_path, content, chunk_type, framework)
                else:
                    file_chunks = []
                
                chunks.extend(file_chunks)
                
            except Exception as e:
                logger.debug(f"Error extracting structure from {file_path}: {e}")
        
        logger.info(f"Extracted {len(chunks)} code chunks from entire codebase structure")
        return chunks
    
    def _detect_chunk_type_from_content(self, content: str, file_path: Path, framework: Optional[str]) -> str:
        """Detect code chunk type by analyzing content, not file name.
        
        Args:
            content: File content.
            file_path: Path to file.
            framework: Framework name.
            
        Returns:
            Chunk type: 'route', 'controller', 'model', 'service', 'view', etc.
        """
        content_lower = content.lower()
        
        # Detect by code patterns, not file names
        if any(pattern in content_lower for pattern in [
            '@app.route', 'router.', 'urlpatterns', 'path(', 're_path(',
            '@router.', '@get', '@post', '@put', '@delete', 'app.get', 'app.post',
            '@RequestMapping', '@GetMapping', '@PostMapping', 'router.get', 'router.post'
        ]):
            return "route"
        
        if any(pattern in content_lower for pattern in [
            'class.*view', 'def.*view', 'class.*controller', 'class.*handler',
            'handle_request', 'process_request'
        ]):
            return "controller"
        
        if any(pattern in content_lower for pattern in [
            'class.*model', 'class.*entity', 'class.*schema', 'db.model',
            'models.model', 'sequelize.define', '@entity', '@model'
        ]):
            return "model"
        
        if any(pattern in content_lower for pattern in [
            'class.*service', 'def.*service', 'class.*util', 'def.*util',
            'class.*helper', 'def.*helper'
        ]):
            return "service"
        
        # Default: generic code
        return "code"
    
    def _extract_python_structure(
        self, file_path: Path, content: str, chunk_type: str, framework: Optional[str]
    ) -> List[CodeChunk]:
        """Extract Python code structure (classes, functions, imports)."""
        chunks = []
        
        try:
            tree = ast.parse(content)
            imports = []
            
            # Extract imports
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imports.append(alias.name)
                elif isinstance(node, ast.ImportFrom):
                    if node.module:
                        imports.append(node.module)
            
            # Extract classes and functions
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    class_code = ast.get_source_segment(content, node) or ""
                    chunk = CodeChunk(
                        file_path=file_path,
                        file_type="python",
                        chunk_type=chunk_type,
                        code_content=class_code,
                        class_name=node.name,
                        line_start=node.lineno,
                        line_end=node.end_lineno or node.lineno,
                        imports=imports.copy(),
                        metadata={"framework": framework},
                    )
                    chunks.append(chunk)
                
                elif isinstance(node, ast.FunctionDef):
                    func_code = ast.get_source_segment(content, node) or ""
                    chunk = CodeChunk(
                        file_path=file_path,
                        file_type="python",
                        chunk_type=chunk_type,
                        code_content=func_code,
                        function_name=node.name,
                        line_start=node.lineno,
                        line_end=node.end_lineno or node.lineno,
                        imports=imports.copy(),
                        metadata={"framework": framework},
                    )
                    chunks.append(chunk)
        
        except Exception as e:
            logger.debug(f"Error parsing Python structure in {file_path}: {e}")
        
        return chunks
    
    def _extract_js_structure(
        self, file_path: Path, content: str, chunk_type: str, framework: Optional[str]
    ) -> List[CodeChunk]:
        """Extract JavaScript/TypeScript code structure."""
        chunks = []
        lines = content.split("\n")
        imports = []
        
        # Extract imports
        import_pattern = re.compile(r'^(import|require|from)\s+["\']([^"\']+)["\']', re.MULTILINE)
        for match in import_pattern.finditer(content):
            imports.append(match.group(2))
        
        # Extract classes
        class_pattern = re.compile(r'class\s+(\w+)[^{]*\{', re.MULTILINE)
        for match in class_pattern.finditer(content):
            class_name = match.group(1)
            line_num = content[:match.start()].count("\n")
            # Find class end (simplified)
            brace_count = 0
            start_pos = match.end()
            end_pos = start_pos
            for i, char in enumerate(content[start_pos:], start_pos):
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        end_pos = i + 1
                        break
            
            class_code = content[match.start():end_pos]
            line_end = content[:end_pos].count("\n")
            
            chunk = CodeChunk(
                file_path=file_path,
                file_type="javascript" if file_path.suffix == ".js" else "typescript",
                chunk_type=chunk_type,
                code_content=class_code,
                class_name=class_name,
                line_start=line_num,
                line_end=line_end,
                imports=imports.copy(),
                metadata={"framework": framework},
            )
            chunks.append(chunk)
        
        # Extract functions
        func_pattern = re.compile(r'(?:function\s+(\w+)|(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>|(?:async\s+)?function\s*(\w+))', re.MULTILINE)
        for match in func_pattern.finditer(content):
            func_name = match.group(1) or match.group(2) or match.group(3)
            line_num = content[:match.start()].count("\n")
            # Simple extraction - get next 20 lines
            line_end = min(len(lines), line_num + 20)
            func_code = "\n".join(lines[line_num:line_end])
            
            chunk = CodeChunk(
                file_path=file_path,
                file_type="javascript" if file_path.suffix == ".js" else "typescript",
                chunk_type=chunk_type,
                code_content=func_code,
                function_name=func_name,
                line_start=line_num,
                line_end=line_end,
                imports=imports.copy(),
                metadata={"framework": framework},
            )
            chunks.append(chunk)
        
        return chunks
    
    def _extract_java_structure(
        self, file_path: Path, content: str, chunk_type: str, framework: Optional[str]
    ) -> List[CodeChunk]:
        """Extract Java code structure."""
        chunks = []
        lines = content.split("\n")
        imports = []
        
        # Extract imports
        import_pattern = re.compile(r'^import\s+([^;]+);', re.MULTILINE)
        for match in import_pattern.finditer(content):
            imports.append(match.group(1).strip())
        
        # Extract classes
        class_pattern = re.compile(r'(?:public\s+)?(?:class|interface|enum)\s+(\w+)', re.MULTILINE)
        for match in class_pattern.finditer(content):
            class_name = match.group(1)
            line_num = content[:match.start()].count("\n")
            # Find class end (simplified)
            brace_count = 0
            start_pos = match.end()
            end_pos = start_pos
            for i, char in enumerate(content[start_pos:], start_pos):
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        end_pos = i + 1
                        break
            
            class_code = content[match.start():end_pos]
            line_end = content[:end_pos].count("\n")
            
            chunk = CodeChunk(
                file_path=file_path,
                file_type="java",
                chunk_type=chunk_type,
                code_content=class_code,
                class_name=class_name,
                line_start=line_num,
                line_end=line_end,
                imports=imports.copy(),
                metadata={"framework": framework},
            )
            chunks.append(chunk)
        
        return chunks
    
    def _detect_framework(self) -> Optional[str]:
        """Detect framework from project structure."""
        # Check for framework-specific files
        if (self.project_root / "manage.py").exists():
            return "django"
        if (self.project_root / "requirements.txt").exists():
            content = (self.project_root / "requirements.txt").read_text()
            if "flask" in content.lower():
                return "flask"
            if "fastapi" in content.lower():
                return "fastapi"
        if (self.project_root / "package.json").exists():
            content = (self.project_root / "package.json").read_text()
            if "express" in content.lower():
                return "express"
            if "nestjs" in content.lower() or "@nestjs" in content:
                return "nest"
        if (self.project_root / "pom.xml").exists() or (self.project_root / "build.gradle").exists():
            return "spring"
        if (self.project_root / "go.mod").exists():
            return "gin"
        if (self.project_root / "Gemfile").exists():
            return "rails"
        
        return None
    
    def _detect_framework_from_file(self, file_path: Path) -> Optional[str]:
        """Detect framework from file path and content."""
        path_str = str(file_path)
        
        if "urls.py" in path_str:
            return "django"
        if "routes" in path_str.lower() or "controller" in path_str.lower():
            if file_path.suffix in [".js", ".ts"]:
                return "express" if "nest" not in path_str.lower() else "nest"
            if file_path.suffix == ".java":
                return "spring"
            if file_path.suffix == ".rb":
                return "rails"
        
        return None
    
    def _get_file_type(self, file_path: Path) -> str:
        """Get file type from extension."""
        ext = file_path.suffix.lower()
        if ext == ".py":
            return "python"
        elif ext in [".js", ".jsx"]:
            return "javascript"
        elif ext in [".ts", ".tsx"]:
            return "typescript"
        elif ext == ".java":
            return "java"
        elif ext == ".go":
            return "go"
        elif ext == ".rb":
            return "ruby"
        return "unknown"
    
    def _extract_python_routes(self, file_path: Path, framework: Optional[str]) -> List[RouteChunk]:
        """Extract route definitions from Python file."""
        chunks = []
        
        try:
            content = file_path.read_text(encoding="utf-8")
            tree = ast.parse(content)
            
            if framework == "django":
                chunks.extend(self._extract_django_routes(file_path, tree, content))
            elif framework == "flask":
                chunks.extend(self._extract_flask_routes(file_path, tree, content))
            elif framework == "fastapi":
                chunks.extend(self._extract_fastapi_routes(file_path, tree, content))
            else:
                # Try all patterns
                chunks.extend(self._extract_django_routes(file_path, tree, content))
                chunks.extend(self._extract_flask_routes(file_path, tree, content))
                chunks.extend(self._extract_fastapi_routes(file_path, tree, content))
        
        except Exception as e:
            logger.debug(f"Error parsing Python file {file_path}: {e}")
        
        return chunks
    
    def _extract_django_routes(self, file_path: Path, tree: ast.AST, content: str) -> List[RouteChunk]:
        """Extract Django URL patterns."""
        chunks = []
        lines = content.split("\n")
        
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "urlpatterns":
                        if isinstance(node.value, ast.List):
                            for pattern in node.value.elts:
                                if isinstance(pattern, ast.Call):
                                    # Extract path
                                    if pattern.args:
                                        path_arg = pattern.args[0]
                                        if isinstance(path_arg, ast.Constant):
                                            route_path = path_arg.value
                                            
                                            # Get line numbers
                                            line_start = pattern.lineno - 1
                                            line_end = pattern.end_lineno if hasattr(pattern, "end_lineno") else line_start + 5
                                            
                                            # Get code content
                                            code_content = "\n".join(lines[line_start:line_end + 1])
                                            
                                            chunk = RouteChunk(
                                                file_path=file_path,
                                                file_type="python",
                                                framework="django",
                                                code_content=code_content,
                                                route_path=route_path,
                                                http_method="GET",  # Default for Django
                                                line_start=line_start,
                                                line_end=line_end,
                                            )
                                            chunks.append(chunk)
        
        return chunks
    
    def _extract_flask_routes(self, file_path: Path, tree: ast.AST, content: str) -> List[RouteChunk]:
        """Extract Flask route decorators."""
        chunks = []
        lines = content.split("\n")
        
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                for decorator in node.decorator_list:
                    if isinstance(decorator, ast.Call):
                        if isinstance(decorator.func, ast.Attribute):
                            if decorator.func.attr == "route":
                                # Extract path
                                if decorator.args:
                                    path_arg = decorator.args[0]
                                    if isinstance(path_arg, ast.Constant):
                                        route_path = path_arg.value
                                        
                                        # Extract methods
                                        methods = ["GET"]
                                        for keyword in decorator.keywords:
                                            if keyword.arg == "methods":
                                                if isinstance(keyword.value, ast.List):
                                                    methods = [
                                                        elt.value if isinstance(elt, ast.Constant) else str(elt)
                                                        for elt in keyword.value.elts
                                                    ]
                                        
                                        # Get line numbers
                                        line_start = node.lineno - 1
                                        line_end = node.end_lineno if hasattr(node, "end_lineno") else line_start + 10
                                        
                                        # Get code content
                                        code_content = "\n".join(lines[line_start:line_end + 1])
                                        
                                        for method in methods:
                                            chunk = RouteChunk(
                                                file_path=file_path,
                                                file_type="python",
                                                framework="flask",
                                                code_content=code_content,
                                                route_path=route_path,
                                                http_method=str(method).upper(),
                                                line_start=line_start,
                                                line_end=line_end,
                                                handler_name=node.name,
                                            )
                                            chunks.append(chunk)
        
        return chunks
    
    def _extract_fastapi_routes(self, file_path: Path, tree: ast.AST, content: str) -> List[RouteChunk]:
        """Extract FastAPI route decorators."""
        chunks = []
        lines = content.split("\n")
        
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                for decorator in node.decorator_list:
                    if isinstance(decorator, ast.Call):
                        if isinstance(decorator.func, ast.Attribute):
                            method = decorator.func.attr.upper()
                            if method in ["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"]:
                                # Extract path
                                if decorator.args:
                                    path_arg = decorator.args[0]
                                    if isinstance(path_arg, ast.Constant):
                                        route_path = path_arg.value
                                        
                                        # Get line numbers
                                        line_start = node.lineno - 1
                                        line_end = node.end_lineno if hasattr(node, "end_lineno") else line_start + 10
                                        
                                        # Get code content
                                        code_content = "\n".join(lines[line_start:line_end + 1])
                                        
                                        chunk = RouteChunk(
                                            file_path=file_path,
                                            file_type="python",
                                            framework="fastapi",
                                            code_content=code_content,
                                            route_path=route_path,
                                            http_method=method,
                                            line_start=line_start,
                                            line_end=line_end,
                                            handler_name=node.name,
                                        )
                                        chunks.append(chunk)
        
        return chunks
    
    def _extract_js_routes(self, file_path: Path, framework: Optional[str]) -> List[RouteChunk]:
        """Extract route definitions from JavaScript/TypeScript files."""
        chunks = []
        
        try:
            content = file_path.read_text(encoding="utf-8")
            lines = content.split("\n")
            
            # Express.js patterns
            express_patterns = [
                r'app\.(get|post|put|delete|patch|options)\s*\(\s*["\']([^"\']+)["\']',
                r'router\.(get|post|put|delete|patch|options)\s*\(\s*["\']([^"\']+)["\']',
            ]
            
            for pattern in express_patterns:
                for match in re.finditer(pattern, content, re.IGNORECASE):
                    method = match.group(1).upper()
                    route_path = match.group(2)
                    
                    # Get line number
                    line_num = content[:match.start()].count("\n")
                    line_start = max(0, line_num - 2)
                    line_end = min(len(lines), line_num + 10)
                    
                    code_content = "\n".join(lines[line_start:line_end])
                    
                    chunk = RouteChunk(
                        file_path=file_path,
                        file_type="javascript" if file_path.suffix == ".js" else "typescript",
                        framework=framework or "express",
                        code_content=code_content,
                        route_path=route_path,
                        http_method=method,
                        line_start=line_start,
                        line_end=line_end,
                    )
                    chunks.append(chunk)
        
        except Exception as e:
            logger.debug(f"Error parsing JS/TS file {file_path}: {e}")
        
        return chunks
    
    def _extract_java_routes(self, file_path: Path, framework: Optional[str]) -> List[RouteChunk]:
        """Extract route definitions from Java files (Spring)."""
        chunks = []
        
        try:
            content = file_path.read_text(encoding="utf-8")
            lines = content.split("\n")
            
            # Spring patterns
            spring_patterns = [
                r'@(GetMapping|PostMapping|PutMapping|DeleteMapping|PatchMapping|RequestMapping)\s*\([^)]*value\s*=\s*["\']([^"\']+)["\']',
                r'@RequestMapping\s*\([^)]*value\s*=\s*["\']([^"\']+)["\']',
            ]
            
            for pattern in spring_patterns:
                for match in re.finditer(pattern, content, re.IGNORECASE):
                    annotation = match.group(1) if len(match.groups()) > 1 else "RequestMapping"
                    route_path = match.group(2) if len(match.groups()) > 1 else match.group(1)
                    
                    # Map annotation to HTTP method
                    method_map = {
                        "GetMapping": "GET",
                        "PostMapping": "POST",
                        "PutMapping": "PUT",
                        "DeleteMapping": "DELETE",
                        "PatchMapping": "PATCH",
                        "RequestMapping": "GET",  # Default
                    }
                    method = method_map.get(annotation, "GET")
                    
                    # Get line number
                    line_num = content[:match.start()].count("\n")
                    line_start = max(0, line_num - 2)
                    line_end = min(len(lines), line_num + 10)
                    
                    code_content = "\n".join(lines[line_start:line_end])
                    
                    chunk = RouteChunk(
                        file_path=file_path,
                        file_type="java",
                        framework=framework or "spring",
                        code_content=code_content,
                        route_path=route_path,
                        http_method=method,
                        line_start=line_start,
                        line_end=line_end,
                    )
                    chunks.append(chunk)
        
        except Exception as e:
            logger.debug(f"Error parsing Java file {file_path}: {e}")
        
        return chunks
    
    def _extract_go_routes(self, file_path: Path, framework: Optional[str]) -> List[RouteChunk]:
        """Extract route definitions from Go files."""
        chunks = []
        
        try:
            content = file_path.read_text(encoding="utf-8")
            lines = content.split("\n")
            
            # Gin/Echo patterns
            go_patterns = [
                r'router\.(GET|POST|PUT|DELETE|PATCH|OPTIONS)\s*\(\s*["\']([^"\']+)["\']',
                r'\.(GET|POST|PUT|DELETE|PATCH|OPTIONS)\s*\(\s*["\']([^"\']+)["\']',
            ]
            
            for pattern in go_patterns:
                for match in re.finditer(pattern, content, re.IGNORECASE):
                    method = match.group(1).upper()
                    route_path = match.group(2)
                    
                    # Get line number
                    line_num = content[:match.start()].count("\n")
                    line_start = max(0, line_num - 2)
                    line_end = min(len(lines), line_num + 10)
                    
                    code_content = "\n".join(lines[line_start:line_end])
                    
                    chunk = RouteChunk(
                        file_path=file_path,
                        file_type="go",
                        framework=framework or "gin",
                        code_content=code_content,
                        route_path=route_path,
                        http_method=method,
                        line_start=line_start,
                        line_end=line_end,
                    )
                    chunks.append(chunk)
        
        except Exception as e:
            logger.debug(f"Error parsing Go file {file_path}: {e}")
        
        return chunks
    
    def _extract_ruby_routes(self, file_path: Path, framework: Optional[str]) -> List[RouteChunk]:
        """Extract route definitions from Ruby files (Rails)."""
        chunks = []
        
        try:
            content = file_path.read_text(encoding="utf-8")
            lines = content.split("\n")
            
            # Rails patterns
            rails_patterns = [
                r'get\s+["\']([^"\']+)["\']',
                r'post\s+["\']([^"\']+)["\']',
                r'put\s+["\']([^"\']+)["\']',
                r'delete\s+["\']([^"\']+)["\']',
                r'patch\s+["\']([^"\']+)["\']',
            ]
            
            for pattern in rails_patterns:
                method = pattern.split()[0].upper()
                for match in re.finditer(pattern, content, re.IGNORECASE):
                    route_path = match.group(1)
                    
                    # Get line number
                    line_num = content[:match.start()].count("\n")
                    line_start = max(0, line_num - 2)
                    line_end = min(len(lines), line_num + 5)
                    
                    code_content = "\n".join(lines[line_start:line_end])
                    
                    chunk = RouteChunk(
                        file_path=file_path,
                        file_type="ruby",
                        framework=framework or "rails",
                        code_content=code_content,
                        route_path=route_path,
                        http_method=method,
                        line_start=line_start,
                        line_end=line_end,
                    )
                    chunks.append(chunk)
        
        except Exception as e:
            logger.debug(f"Error parsing Ruby file {file_path}: {e}")
        
        return chunks

