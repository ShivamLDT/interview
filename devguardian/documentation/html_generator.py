"""HTML documentation generator."""
import asyncio
from pathlib import Path
from typing import Dict, Any
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class HTMLDocumentationGenerator:
    """Generates HTML documentation."""
    
    def __init__(self, output_dir: Path):
        """Initialize HTML documentation generator.
        
        Args:
            output_dir: Output directory.
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    async def generate_documentation(
        self,
        content: Dict[str, Any],
        filename: str = "documentation.html",
    ) -> Path:
        """Generate HTML documentation.
        
        Args:
            content: Documentation content.
            filename: Output filename.
            
        Returns:
            Path to generated file.
        """
        html = self._generate_html(content)
        output_path = self.output_dir / filename
        
        await asyncio.to_thread(output_path.write_text, html, encoding="utf-8")
        logger.info(f"Generated HTML documentation: {output_path}")
        
        return output_path
    
    def _generate_html(self, content: Dict[str, Any]) -> str:
        """Generate HTML content.
        
        Args:
            content: Documentation content.
            
        Returns:
            HTML string.
        """
        return f"""<!DOCTYPE html>
<html>
<head>
    <title>API Documentation</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 20px; }}
        .endpoint {{ margin: 20px 0; padding: 15px; border: 1px solid #ddd; }}
    </style>
</head>
<body>
    <h1>API Documentation</h1>
    <pre>{content}</pre>
</body>
</html>"""

