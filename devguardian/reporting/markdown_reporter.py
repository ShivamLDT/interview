"""Markdown report generator for easy-to-read test reports."""
import asyncio
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class MarkdownReporter:
    """Generates Markdown reports for test results."""
    
    def __init__(self, output_dir: Optional[Path] = None):
        """Initialize Markdown reporter.
        
        Args:
            output_dir: Output directory for reports. If None, uses default runs directory.
        """
        self.output_dir = Path(output_dir) if output_dir else None
    
    async def generate_report(
        self,
        results: Dict[str, Any],
        report_name: str = "report.md",
        run_dir: Optional[Path] = None,
    ) -> Path:
        """Generate Markdown report.
        
        Args:
            results: Test results dictionary.
            report_name: Report filename.
            run_dir: Optional timestamped run directory. If provided, saves report there.
            
        Returns:
            Path to generated report.
        """
        markdown_content = self._generate_markdown(results)
        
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
        
        await asyncio.to_thread(report_path.write_text, markdown_content, encoding="utf-8")
        logger.info(f"Generated Markdown report: {report_path}")
        
        return report_path
    
    def _generate_markdown(self, results: Dict[str, Any]) -> str:
        """Generate Markdown content.
        
        Args:
            results: Test results.
            
        Returns:
            Markdown content string.
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Calculate summary statistics
        summary_stats = self._calculate_summary(results)
        
        md = f"""# 🛡️ DevGuardian Test Report

**Generated:** {timestamp}

---

## 📊 Executive Summary

| Metric | Value |
|--------|-------|
| **Total Tests** | {summary_stats['total_tests']} |
| **✅ Passed** | {summary_stats['passed']} |
| **❌ Failed** | {summary_stats['failed']} |
| **⚠️ Errors** | {summary_stats['errors']} |
| **Success Rate** | {self._calculate_success_rate(summary_stats)}% |

"""
        
        # Overall status
        overall_status = results.get("status", "unknown")
        status_icon = "✅" if overall_status == "completed" else "❌"
        md += f"### Overall Status: {status_icon} {overall_status.upper()}\n\n"
        
        # Progress bar (text-based)
        md += self._generate_progress_bar_md(summary_stats)
        
        # Mode sections
        md += self._generate_mode_sections_md(results)
        
        # Issues summary
        issues = self._extract_issues(results)
        if issues:
            md += self._generate_issues_section(issues)
        
        # Recommendations
        md += self._generate_recommendations(summary_stats, issues, results)
        
        return md
    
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
    
    def _calculate_success_rate(self, stats: Dict[str, int]) -> float:
        """Calculate success rate percentage.
        
        Args:
            stats: Summary statistics.
            
        Returns:
            Success rate as float.
        """
        total = stats["total_tests"]
        if total == 0:
            return 0.0
        return round((stats["passed"] / total) * 100, 1)
    
    def _generate_progress_bar_md(self, stats: Dict[str, int]) -> str:
        """Generate text-based progress bar.
        
        Args:
            stats: Summary statistics.
            
        Returns:
            Markdown progress bar string.
        """
        total = stats["total_tests"]
        if total == 0:
            percentage = 0
        else:
            percentage = int((stats["passed"] / total) * 100)
        
        # Create visual progress bar
        bar_length = 50
        filled = int(bar_length * percentage / 100)
        bar = "█" * filled + "░" * (bar_length - filled)
        
        return f"""### Test Success Rate

```
{bar} {percentage}%
```

**{stats['passed']} of {total} tests passed**

---
"""
    
    def _generate_mode_sections_md(self, results: Dict[str, Any]) -> str:
        """Generate sections for each test mode.
        
        Args:
            results: Test results.
            
        Returns:
            Markdown string for mode sections.
        """
        sections = []
        
        if "results" in results:
            for mode, mode_results in results["results"].items():
                mode_icon = "🔧" if mode == "backend" else "🎨" if mode == "frontend" else "🌐"
                status = mode_results.get("status", "unknown")
                status_icon = "✅" if status == "completed" else "❌"
                
                section_md = f"""## {mode_icon} {mode.upper()} Mode - {status_icon} {status.upper()}

"""
                
                # Backend details
                if mode == "backend" and "results" in mode_results:
                    backend_results = mode_results["results"]
                    section_md += self._generate_backend_details_md(backend_results)
                
                # Frontend details
                elif mode == "frontend" and "test_results" in mode_results:
                    frontend_results = mode_results["test_results"]
                    section_md += self._generate_frontend_details_md(frontend_results)
                
                if status == "error":
                    section_md += f"\n**❌ Error:** `{mode_results.get('error', 'Unknown error')}`\n\n"
                
                section_md += "---\n\n"
                sections.append(section_md)
        
        return "\n".join(sections)
    
    def _generate_backend_details_md(self, backend_results: Dict[str, Any]) -> str:
        """Generate backend test details in Markdown.
        
        Args:
            backend_results: Backend test results.
            
        Returns:
            Markdown string.
        """
        md = ""
        
        # Endpoint discovery
        if "endpoint_discovery" in backend_results:
            disc = backend_results["endpoint_discovery"]
            md += f"### 📍 Endpoint Discovery\n\n"
            md += f"- **Endpoints Discovered:** {disc.get('count', 0)}\n\n"
        
        # Test execution
        if "test_execution" in backend_results:
            test_exec = backend_results["test_execution"]
            md += f"### 🧪 Test Execution\n\n"
            md += f"| Metric | Value |\n"
            md += f"|--------|-------|\n"
            md += f"| Endpoints Tested | {test_exec.get('total_endpoints', 0)} |\n"
            md += f"| Total Tests | {test_exec.get('total_tests', 0)} |\n"
            md += f"| ✅ Passed | {test_exec.get('passed', 0)} |\n"
            md += f"| ❌ Failed | {test_exec.get('failed', 0)} |\n"
            if test_exec.get('errors', 0) > 0:
                md += f"| ⚠️ Errors | {test_exec.get('errors', 0)} |\n"
            md += "\n"
        
        # Auth workflow
        if "auth_workflow" in backend_results:
            auth = backend_results["auth_workflow"]
            md += self._generate_auth_workflow_md(auth)
        
        # OTP testing
        if "otp_testing" in backend_results:
            otp = backend_results["otp_testing"]
            md += self._generate_otp_testing_md(otp)
        
        # Rate limiting
        if "rate_limiting" in backend_results:
            rate_limit = backend_results["rate_limiting"]
            md += self._generate_rate_limiting_md(rate_limit)
        
        return md
    
    def _generate_frontend_details_md(self, frontend_results: Dict[str, Any]) -> str:
        """Generate frontend test details in Markdown.
        
        Args:
            frontend_results: Frontend test results.
            
        Returns:
            Markdown string.
        """
        if not isinstance(frontend_results, dict):
            return ""
        
        md = f"### 🎨 Visual Regression Tests\n\n"
        md += f"| Metric | Value |\n"
        md += f"|--------|-------|\n"
        md += f"| Routes Tested | {frontend_results.get('total_tests', 0)} |\n"
        md += f"| ✅ Successful | {frontend_results.get('successful', 0)} |\n"
        md += f"| ❌ Failed | {frontend_results.get('failed', 0)} |\n\n"
        
        return md
    
    def _generate_auth_workflow_md(self, auth_results: Dict[str, Any]) -> str:
        """Generate auth workflow test details.
        
        Args:
            auth_results: Auth workflow test results.
            
        Returns:
            Markdown string.
        """
        md = "### 🔐 Authentication Workflow Tests\n\n"
        
        for test_name, test_result in auth_results.items():
            if not isinstance(test_result, dict):
                continue
            
            status = test_result.get("status", "unknown")
            status_icon = "✅" if status == "passed" else "❌" if status == "failed" else "⚠️"
            
            md += f"#### {status_icon} {test_name.replace('_', ' ').title()}\n\n"
            
            if status == "passed":
                md += f"- Status Code: `{test_result.get('status_code', 'N/A')}`\n"
                if test_result.get("auth_token_received"):
                    md += "- ✅ Auth token received\n"
                if test_result.get("cookies_received"):
                    md += "- ✅ Session cookies received\n"
            else:
                md += f"- Status Code: `{test_result.get('status_code', 'N/A')}`\n"
                if test_result.get("error"):
                    md += f"- ❌ Error: `{test_result.get('error')}`\n"
            
            md += "\n"
        
        return md
    
    def _generate_otp_testing_md(self, otp_results: Dict[str, Any]) -> str:
        """Generate OTP testing details.
        
        Args:
            otp_results: OTP test results.
            
        Returns:
            Markdown string.
        """
        md = "### 📧 OTP Testing\n\n"
        
        for test_name, test_result in otp_results.items():
            if not isinstance(test_result, dict):
                continue
            
            status = test_result.get("overall_status", "unknown")
            status_icon = "✅" if status == "passed" else "❌" if status == "failed" else "⚠️"
            
            md += f"#### {status_icon} {test_name.replace('_', ' ').title()}\n\n"
            md += f"- Email: `{test_result.get('email', 'N/A')}`\n"
            md += f"- OTP Received: {'✅' if test_result.get('otp_received') else '❌'}\n"
            
            if test_result.get("otp_code"):
                md += f"- OTP Code: `{test_result.get('otp_code')}`\n"
            
            if status == "failed":
                md += f"- ❌ Failure Reason: `{test_result.get('failure_reason', 'Unknown')}`\n"
            
            md += "\n"
        
        return md
    
    def _generate_rate_limiting_md(self, rate_limit_results: Dict[str, Any]) -> str:
        """Generate rate limiting test details.
        
        Args:
            rate_limit_results: Rate limiting test results.
            
        Returns:
            Markdown string.
        """
        md = "### 🚦 Rate Limiting Tests\n\n"
        
        for endpoint, result in rate_limit_results.items():
            if not isinstance(result, dict):
                continue
            
            if endpoint.endswith("_recovery"):
                continue  # Skip recovery results, handled separately
            
            detected = result.get("rate_limit_detected", False)
            status_icon = "✅" if detected else "⚠️"
            
            md += f"#### {status_icon} {endpoint}\n\n"
            
            if detected:
                threshold = result.get("rate_limit_threshold")
                md += f"- **Rate Limit Detected:** ✅\n"
                md += f"- **Threshold:** {threshold} requests\n"
                
                if result.get("expected_limit"):
                    expected = result.get("expected_limit")
                    match = result.get("limit_match", False)
                    match_icon = "✅" if match else "❌"
                    md += f"- **Expected Limit:** {expected} {match_icon}\n"
            else:
                md += f"- **Rate Limit Detected:** ❌\n"
                if result.get("warning"):
                    md += f"- ⚠️ {result.get('warning')}\n"
            
            md += "\n"
        
        return md
    
    def _extract_issues(self, results: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract issues from test results.
        
        Args:
            results: Test results.
            
        Returns:
            List of issue dictionaries.
        """
        issues = []
        
        if "results" in results:
            for mode, mode_results in results["results"].items():
                if not isinstance(mode_results, dict):
                    continue
                
                # Backend issues
                if mode == "backend" and "results" in mode_results:
                    backend_results = mode_results["results"]
                    
                    # Failed tests
                    if "test_execution" in backend_results:
                        test_exec = backend_results["test_execution"]
                        failed = test_exec.get("failed", 0)
                        if failed > 0:
                            issues.append({
                                "type": "backend_test_failure",
                                "mode": "backend",
                                "count": failed,
                                "severity": "high",
                            })
                    
                    # Auth workflow issues
                    if "auth_workflow" in backend_results:
                        auth = backend_results["auth_workflow"]
                        for test_name, test_result in auth.items():
                            if isinstance(test_result, dict) and test_result.get("status") != "passed":
                                issues.append({
                                    "type": "auth_workflow_failure",
                                    "mode": "backend",
                                    "test": test_name,
                                    "severity": "high",
                                })
                    
                    # OTP issues
                    if "otp_testing" in backend_results:
                        otp = backend_results["otp_testing"]
                        for test_name, test_result in otp.items():
                            if isinstance(test_result, dict) and test_result.get("overall_status") != "passed":
                                issues.append({
                                    "type": "otp_failure",
                                    "mode": "backend",
                                    "test": test_name,
                                    "severity": "high",
                                })
                
                # Frontend issues
                elif mode == "frontend" and "test_results" in mode_results:
                    frontend_results = mode_results["test_results"]
                    if isinstance(frontend_results, dict):
                        failed = frontend_results.get("failed", 0)
                        if failed > 0:
                            issues.append({
                                "type": "frontend_test_failure",
                                "mode": "frontend",
                                "count": failed,
                                "severity": "medium",
                            })
        
        return issues
    
    def _generate_issues_section(self, issues: List[Dict[str, Any]]) -> str:
        """Generate issues section.
        
        Args:
            issues: List of issues.
            
        Returns:
            Markdown string.
        """
        if not issues:
            return ""
        
        md = "## 🚨 Issues Found\n\n"
        
        # Group by severity
        high_severity = [i for i in issues if i.get("severity") == "high"]
        medium_severity = [i for i in issues if i.get("severity") == "medium"]
        low_severity = [i for i in issues if i.get("severity") == "low"]
        
        if high_severity:
            md += "### 🔴 High Priority Issues\n\n"
            for issue in high_severity:
                md += f"- **{issue.get('type', 'Unknown').replace('_', ' ').title()}**\n"
                if issue.get("count"):
                    md += f"  - Count: {issue.get('count')}\n"
                if issue.get("test"):
                    md += f"  - Test: {issue.get('test')}\n"
                md += "\n"
        
        if medium_severity:
            md += "### 🟡 Medium Priority Issues\n\n"
            for issue in medium_severity:
                md += f"- **{issue.get('type', 'Unknown').replace('_', ' ').title()}**\n"
                if issue.get("count"):
                    md += f"  - Count: {issue.get('count')}\n"
                md += "\n"
        
        if low_severity:
            md += "### 🟢 Low Priority Issues\n\n"
            for issue in low_severity:
                md += f"- **{issue.get('type', 'Unknown').replace('_', ' ').title()}**\n"
                md += "\n"
        
        md += "---\n\n"
        
        return md
    
    def _generate_recommendations(self, stats: Dict[str, int], issues: List[Dict[str, Any]], results: Dict[str, Any]) -> str:
        """Generate recommendations based on results.
        
        Args:
            stats: Summary statistics.
            issues: List of issues.
            
        Returns:
            Markdown string.
        """
        md = "## 💡 Recommendations\n\n"
        
        recommendations = []
        
        # Success rate recommendations
        success_rate = self._calculate_success_rate(stats)
        if success_rate < 50:
            recommendations.append("🔴 **Critical:** Less than 50% of tests passed. Review failing tests immediately.")
        elif success_rate < 80:
            recommendations.append("🟡 **Warning:** Success rate below 80%. Investigate failing tests.")
        
        # Error recommendations
        if stats["errors"] > 0:
            recommendations.append(f"⚠️ **Errors:** {stats['errors']} test errors detected. Check system health and configuration.")
        
        # Issue-specific recommendations
        for issue in issues:
            if issue.get("type") == "auth_workflow_failure":
                recommendations.append("🔐 **Authentication:** Review auth workflow configuration and endpoints.")
            elif issue.get("type") == "otp_failure":
                recommendations.append("📧 **OTP:** Check email delivery and OTP verification endpoints.")
            elif issue.get("type") == "rate_limiting":
                recommendations.append("🚦 **Rate Limiting:** Verify rate limit configuration matches expected values.")
        
        if not recommendations:
            recommendations.append("✅ **All Good:** No critical issues found. Continue monitoring.")
        
        for rec in recommendations:
            md += f"- {rec}\n"
        
        md += "\n---\n\n"
        
        # Add Postman collection info if available
        if "results" in results:
            backend_results = results["results"].get("backend", {})
            if isinstance(backend_results, dict) and "results" in backend_results:
                backend_data = backend_results["results"]
                if "postman_collection" in backend_data:
                    postman_info = backend_data["postman_collection"]
                    if postman_info.get("generated"):
                        md += "## 📮 Postman Collection\n\n"
                        md += f"✅ **Postman collection generated successfully!**\n\n"
                        md += f"**Location:** `{postman_info.get('path', 'N/A')}`\n\n"
                        md += "You can import this collection into Postman to test your API endpoints.\n\n"
                        md += "---\n\n"
        
        md += "*Report generated by DevGuardian*\n"
        
        return md

