import ast
from pathlib import Path
from typing import Dict, List, Set, Optional 
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class ASTParser:
    """Parses frontend code to extract component dependencies."""
    
    def __init__(self):
        """Initialize AST parser."""
        pass
    
    def parse_file(self, file_path: Path) -> Dict[str, any]:
        """Parse a file and extract imports/exports.
        
        Args:
            file_path: Path to file to parse.
            
        Returns:
            Dictionary with imports, exports, and component info.
        """
        try:
            content = file_path.read_text(encoding="utf-8")
            
            # Try parsing as Python/TypeScript-like syntax
            if file_path.suffix in [".py", ".ts", ".tsx", ".js", ".jsx"]:
                return self._parse_js_like(content, file_path)
            elif file_path.suffix == ".vue":
                return self._parse_vue(content, file_path)
            else:
                return {"imports": [], "exports": [], "components": []}
        
        except Exception as e:
            logger.debug(f"Failed to parse {file_path}: {e}")
            return {"imports": [], "exports": [], "components": []}
    
    def _parse_js_like(self, content: str, file_path: Path) -> Dict[str, List[str]]:
        """Parse JavaScript/TypeScript-like syntax.
        
        Args:
            content: File content.
            file_path: File path.
            
        Returns:
            Parsed information.
        """
        imports = []
        exports = []
        components = []
        
        lines = content.split("\n")
        
        for line in lines:
            line = line.strip()
            
            # Extract imports
            if line.startswith("import "):
                # Extract from: import Component from './Component'
                parts = line.replace("import", "").strip().split("from")
                if len(parts) == 2:
                    import_name = parts[0].strip().split("{")[0].strip()
                    import_path = parts[1].strip().strip("'\"")
                    imports.append({
                        "name": import_name,
                        "path": import_path,
                        "type": "default" if "{" not in parts[0] else "named",
                    })
            
            # Extract exports
            elif line.startswith("export "):
                # Extract component names from exports
                if "default" in line:
                    # export default Component
                    component_name = line.replace("export default", "").strip().split()[0]
                    components.append(component_name)
                elif "function" in line or "const" in line:
                    # export function Component or export const Component
                    parts = line.split()
                    for i, part in enumerate(parts):
                        if part in ["function", "const", "class"] and i + 1 < len(parts):
                            components.append(parts[i + 1].split("(")[0].split("=")[0])
            
            # Extract React components
            elif "function" in line and any(c.isupper() for c in line):
                # function ComponentName() {
                func_name = line.split("function")[1].strip().split("(")[0].strip()
                if func_name and func_name[0].isupper():
                    components.append(func_name)
            elif "const" in line and "=" in line and "=>" in line:
                # const ComponentName = () => {
                const_part = line.split("const")[1].split("=")[0].strip()
                if const_part and const_part[0].isupper():
                    components.append(const_part)
        
        return {
            "imports": imports,
            "exports": exports,
            "components": components,
            "file_path": str(file_path),
        }
    
    def _parse_vue(self, content: str, file_path: Path) -> Dict[str, List[str]]:
        """Parse Vue single-file component.
        
        Args:
            content: File content.
            file_path: File path.
            
        Returns:
            Parsed information.
        """
        # Extract script section
        script_start = content.find("<script")
        script_end = content.find("</script>")
        
        if script_start != -1 and script_end != -1:
            script_content = content[script_start:script_end]
            return self._parse_js_like(script_content, file_path)
        
        return {"imports": [], "exports": [], "components": []}

