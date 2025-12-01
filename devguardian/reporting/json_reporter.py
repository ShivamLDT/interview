"""JSON report generator."""
import asyncio
import json
from pathlib import Path
from typing import Dict, Any
from datetime import datetime
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class JSONReporter:
    """Generates JSON reports for test results."""
    
    def __init__(self, output_dir: Path):
        """Initialize JSON reporter.
        
        Args:
            output_dir: Output directory for reports.
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    async def generate_report(
        self,
        results: Dict[str, Any],
        report_name: str = "report.json",
    ) -> Path:
        """Generate JSON report.
        
        Args:
            results: Test results dictionary.
            report_name: Report filename.
            
        Returns:
            Path to generated report.
        """
        # Add metadata
        report_data = {
            "timestamp": datetime.now().isoformat(),
            "results": results,
        }
        
        report_path = self.output_dir / report_name
        
        json_content = json.dumps(report_data, indent=2, default=str)
        await asyncio.to_thread(report_path.write_text, json_content, encoding="utf-8")
        
        logger.info(f"Generated JSON report: {report_path}")
        return report_path

