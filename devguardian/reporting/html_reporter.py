"""HTML report generator."""
import asyncio
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class HTMLReporter:
    """Generates HTML reports for test results."""
    
    def __init__(self, output_dir: Optional[Path] = None):
        """Initialize HTML reporter.
        
        Args:
            output_dir: Output directory for reports. If None, uses default runs directory.
        """
        self.output_dir = Path(output_dir) if output_dir else None
    
    async def generate_report(
        self,
        results: Dict[str, Any],
        report_name: str = "report.html",
        run_dir: Optional[Path] = None,
    ) -> Path:
        """Generate HTML report.
        
        Args:
            results: Test results dictionary.
            report_name: Report filename.
            run_dir: Optional timestamped run directory. If provided, saves report there.
            
        Returns:
            Path to generated report.
        """
        html_content = self._generate_html(results)
        
        # Determine output directory
        if run_dir:
            output_path = Path(run_dir)
            output_path.mkdir(parents=True, exist_ok=True)
        elif self.output_dir:
            output_path = Path(self.output_dir)
            output_path.mkdir(parents=True, exist_ok=True)
        else:
            # Default: create timestamped run directory
            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            output_path = Path(".devguardian") / "runs" / f"run-{timestamp}"
            output_path.mkdir(parents=True, exist_ok=True)
        
        report_path = output_path / report_name
        
        await asyncio.to_thread(report_path.write_text, html_content, encoding="utf-8")
        logger.info(f"Generated HTML report: {report_path}")
        
        return report_path
    
    def _generate_html(self, results: Dict[str, Any]) -> str:
        """Generate HTML content with highlighted summary.
        
        Args:
            results: Test results.
            
        Returns:
            HTML content string.
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Calculate summary statistics
        summary_stats = self._calculate_summary(results)
        
        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>DevGuardian Test Report</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ 
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: #f5f7fa;
            color: #2c3e50;
            line-height: 1.6;
        }}
        .container {{ max-width: 1200px; margin: 0 auto; padding: 20px; }}
        .header {{ 
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 30px;
            border-radius: 10px;
            margin-bottom: 30px;
            box-shadow: 0 4px 6px rgba(0,0,0,0.1);
        }}
        .header h1 {{ font-size: 2.5em; margin-bottom: 10px; }}
        .header p {{ opacity: 0.9; font-size: 1.1em; }}
        .summary-cards {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }}
        .card {{
            background: white;
            padding: 25px;
            border-radius: 10px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            text-align: center;
        }}
        .card-value {{
            font-size: 2.5em;
            font-weight: bold;
            margin: 10px 0;
        }}
        .card-label {{
            color: #7f8c8d;
            font-size: 0.9em;
            text-transform: uppercase;
            letter-spacing: 1px;
        }}
        .card.passed .card-value {{ color: #27ae60; }}
        .card.failed .card-value {{ color: #e74c3c; }}
        .card.errors .card-value {{ color: #f39c12; }}
        .card.total .card-value {{ color: #3498db; }}
        .section {{
            background: white;
            padding: 25px;
            border-radius: 10px;
            margin-bottom: 20px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }}
        .section h2 {{
            color: #2c3e50;
            margin-bottom: 20px;
            padding-bottom: 10px;
            border-bottom: 2px solid #ecf0f1;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 15px;
        }}
        th, td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #ecf0f1;
        }}
        th {{
            background: #34495e;
            color: white;
            font-weight: 600;
            text-transform: uppercase;
            font-size: 0.85em;
            letter-spacing: 0.5px;
        }}
        tr:hover {{ background: #f8f9fa; }}
        .status-badge {{
            display: inline-block;
            padding: 5px 12px;
            border-radius: 20px;
            font-size: 0.85em;
            font-weight: 600;
        }}
        .status-passed {{
            background: #d4edda;
            color: #155724;
        }}
        .status-failed {{
            background: #f8d7da;
            color: #721c24;
        }}
        .status-error {{
            background: #fff3cd;
            color: #856404;
        }}
        .endpoint-row {{
            font-family: 'Courier New', monospace;
            font-size: 0.9em;
        }}
        .progress-bar {{
            width: 100%;
            height: 30px;
            background: #ecf0f1;
            border-radius: 15px;
            overflow: hidden;
            margin: 10px 0;
        }}
        .progress-fill {{
            height: 100%;
            background: linear-gradient(90deg, #27ae60 0%, #2ecc71 100%);
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-weight: bold;
            transition: width 0.3s ease;
        }}
        .mode-section {{
            margin-top: 30px;
        }}
        .mode-header {{
            display: flex;
            align-items: center;
            gap: 10px;
            margin-bottom: 15px;
        }}
        .mode-icon {{
            font-size: 1.5em;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🛡️ DevGuardian Test Report</h1>
            <p>Generated: {timestamp}</p>
        </div>
        
        <div class="summary-cards">
            <div class="card total">
                <div class="card-label">Total Tests</div>
                <div class="card-value">{summary_stats['total_tests']}</div>
            </div>
            <div class="card passed">
                <div class="card-label">Passed</div>
                <div class="card-value">{summary_stats['passed']}</div>
            </div>
            <div class="card failed">
                <div class="card-label">Failed</div>
                <div class="card-value">{summary_stats['failed']}</div>
            </div>
            <div class="card errors">
                <div class="card-label">Errors</div>
                <div class="card-value">{summary_stats['errors']}</div>
            </div>
        </div>
        
        {self._generate_progress_bar(summary_stats)}
        
        {self._generate_mode_sections(results)}
        
    </div>
</body>
</html>"""
        
        return html
    
    def _calculate_summary(self, results: Dict[str, Any]) -> Dict[str, int]:
        """Calculate summary statistics from results.
        
        Args:
            results: Test results.
            
        Returns:
            Summary statistics dictionary.
        """
        total_tests = 0
        passed = 0
        failed = 0
        errors = 0
        
        if "results" in results:
            for mode, mode_results in results["results"].items():
                if isinstance(mode_results, dict):
                    # Backend results
                    if "results" in mode_results:
                        backend_results = mode_results["results"]
                        if "test_execution" in backend_results:
                            test_exec = backend_results["test_execution"]
                            total_tests += test_exec.get("total_tests", 0)
                            passed += test_exec.get("passed", 0)
                            failed += test_exec.get("failed", 0)
                            errors += test_exec.get("errors", 0)
                    
                    # Frontend results
                    elif "test_results" in mode_results:
                        frontend_results = mode_results["test_results"]
                        if isinstance(frontend_results, dict):
                            total_tests += frontend_results.get("total_tests", 0)
                            passed += frontend_results.get("successful", 0)
                            failed += frontend_results.get("failed", 0)
        
        return {
            "total_tests": total_tests,
            "passed": passed,
            "failed": failed,
            "errors": errors,
        }
    
    def _generate_progress_bar(self, stats: Dict[str, int]) -> str:
        """Generate progress bar HTML.
        
        Args:
            stats: Summary statistics.
            
        Returns:
            Progress bar HTML string.
        """
        total = stats["total_tests"]
        if total == 0:
            percentage = 0
        else:
            percentage = int((stats["passed"] / total) * 100)
        
        return f"""
        <div class="section">
            <h2>Test Success Rate</h2>
            <div class="progress-bar">
                <div class="progress-fill" style="width: {percentage}%">
                    {percentage}%
                </div>
            </div>
            <p style="margin-top: 10px; color: #7f8c8d;">
                {stats['passed']} of {total} tests passed
            </p>
        </div>
        """
    
    def _generate_mode_sections(self, results: Dict[str, Any]) -> str:
        """Generate sections for each test mode.
        
        Args:
            results: Test results.
            
        Returns:
            HTML string for mode sections.
        """
        sections = []
        
        if "results" in results:
            for mode, mode_results in results["results"].items():
                mode_icon = "🔧" if mode == "backend" else "🎨" if mode == "frontend" else "🌐"
                status = mode_results.get("status", "unknown")
                status_class = "status-passed" if status == "completed" else "status-failed"
                
                section_html = f"""
                <div class="section mode-section">
                    <div class="mode-header">
                        <span class="mode-icon">{mode_icon}</span>
                        <h2>{mode.upper()} Mode</h2>
                        <span class="status-badge {status_class}">{status}</span>
                    </div>
                """
                
                # Backend details
                if mode == "backend" and "results" in mode_results:
                    backend_results = mode_results["results"]
                    section_html += self._generate_backend_details(backend_results)
                
                # Frontend details
                elif mode == "frontend" and "test_results" in mode_results:
                    frontend_results = mode_results["test_results"]
                    section_html += self._generate_frontend_details(frontend_results)
                
                if status == "error":
                    section_html += f'<p style="color: #e74c3c; margin-top: 15px;">Error: {mode_results.get("error", "Unknown error")}</p>'
                
                section_html += "</div>"
                sections.append(section_html)
        
        return "\n".join(sections)
    
    def _generate_backend_details(self, backend_results: Dict[str, Any]) -> str:
        """Generate backend test details table.
        
        Args:
            backend_results: Backend test results.
            
        Returns:
            HTML table string.
        """
        html = ""
        
        # Endpoint discovery
        if "endpoint_discovery" in backend_results:
            disc = backend_results["endpoint_discovery"]
            html += f'<p><strong>Endpoints Discovered:</strong> {disc.get("count", 0)}</p>'
            
            # Show discovery sources breakdown
            if "discovery_sources" in disc:
                sources = disc["discovery_sources"]
                html += '<div style="margin-top: 10px;"><strong>Discovery Sources:</strong><ul style="margin-left: 20px;">'
                for source, count in sources.items():
                    source_name = source.replace("_", " ").title()
                    html += f'<li>{source_name}: {count}</li>'
                html += '</ul></div>'
        
        # Test execution
        if "test_execution" in backend_results:
            test_exec = backend_results["test_execution"]
            html += f"""
            <table>
                <thead>
                    <tr>
                        <th>Metric</th>
                        <th>Value</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td>Endpoints Tested</td>
                        <td>{test_exec.get('total_endpoints', 0)}</td>
                    </tr>
                    <tr>
                        <td>Total Tests</td>
                        <td>{test_exec.get('total_tests', 0)}</td>
                    </tr>
                    <tr>
                        <td>Passed</td>
                        <td><span class="status-badge status-passed">{test_exec.get('passed', 0)}</span></td>
                    </tr>
                    <tr>
                        <td>Failed</td>
                        <td><span class="status-badge status-failed">{test_exec.get('failed', 0)}</span></td>
                    </tr>
                    <tr>
                        <td>Errors</td>
                        <td><span class="status-badge status-error">{test_exec.get('errors', 0)}</span></td>
                    </tr>
                </tbody>
            </table>
            """
        
        return html
    
    def _generate_frontend_details(self, frontend_results: Dict[str, Any]) -> str:
        """Generate frontend test details.
        
        Args:
            frontend_results: Frontend test results.
            
        Returns:
            HTML string.
        """
        if not isinstance(frontend_results, dict):
            return ""
        
        html = f"""
        <table>
            <thead>
                <tr>
                    <th>Metric</th>
                    <th>Value</th>
                </tr>
            </thead>
            <tbody>
                <tr>
                    <td>Routes Tested</td>
                    <td>{frontend_results.get('total_tests', 0)}</td>
                </tr>
                <tr>
                    <td>Successful</td>
                    <td><span class="status-badge status-passed">{frontend_results.get('successful', 0)}</span></td>
                </tr>
                <tr>
                    <td>Failed</td>
                    <td><span class="status-badge status-failed">{frontend_results.get('failed', 0)}</span></td>
                </tr>
            </tbody>
        </table>
        """
        
        return html

