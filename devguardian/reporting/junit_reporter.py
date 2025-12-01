"""JUnit XML report generator for CI integration."""
import asyncio
from pathlib import Path
from typing import Dict, Any, List
from datetime import datetime
from xml.etree import ElementTree as ET
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class JUnitReporter:
    """Generates JUnit XML reports for CI tools."""
    
    def __init__(self, output_dir: Path):
        """Initialize JUnit reporter.
        
        Args:
            output_dir: Output directory for reports.
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    async def generate_report(
        self,
        results: Dict[str, Any],
        report_name: str = "junit.xml",
    ) -> Path:
        """Generate JUnit XML report.
        
        Args:
            results: Test results dictionary.
            report_name: Report filename.
            
        Returns:
            Path to generated report.
        """
        testsuites = ET.Element("testsuites")
        
        # Add test suite for each mode
        for mode, mode_results in results.get("results", {}).items():
            testsuite = self._create_testsuite(mode, mode_results)
            testsuites.append(testsuite)
        
        # Convert to XML string
        xml_string = ET.tostring(testsuites, encoding="unicode")
        xml_string = '<?xml version="1.0" encoding="UTF-8"?>\n' + xml_string
        
        report_path = self.output_dir / report_name
        await asyncio.to_thread(report_path.write_text, xml_string, encoding="utf-8")
        
        logger.info(f"Generated JUnit report: {report_path}")
        return report_path
    
    def _create_testsuite(self, name: str, results: Dict[str, Any]) -> ET.Element:
        """Create a test suite element.
        
        Args:
            name: Test suite name.
            results: Test results.
            
        Returns:
            Test suite element.
        """
        testsuite = ET.Element("testsuite")
        testsuite.set("name", name)
        
        total = results.get("total_tests", 0) or results.get("total_flows", 0) or 0
        passed = results.get("passed", 0) or results.get("passed_flows", 0) or 0
        failed = results.get("failed", 0) or results.get("failed_flows", 0) or 0
        
        testsuite.set("tests", str(total))
        testsuite.set("failures", str(failed))
        testsuite.set("time", "0")
        
        return testsuite

