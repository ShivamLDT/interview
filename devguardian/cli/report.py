import asyncio
import click
from devguardian.core import ProjectManager
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


async def _generate_report(config_path, format, output):
    """Async helper to generate report."""
    from pathlib import Path
    from devguardian.core import DevGuardianOrchestrator, ExecutionMode
    
    project_manager = ProjectManager()
    try:
        await project_manager.initialize(config_path)
        
        click.echo(f"Generating {format} report...")
        
        # Run tests to get results
        orchestrator = DevGuardianOrchestrator(project_manager)
        results = await orchestrator.execute()
        
        # Generate report based on format
        output_dir = Path(output) if output else Path(".devguardian/reports")
        output_dir.mkdir(parents=True, exist_ok=True)
        
        if format == "html":
            from devguardian.reporting.html_reporter import HTMLReporter
            reporter = HTMLReporter(output_dir)
            report_path = await reporter.generate_report(results)
            click.echo(f"✅ HTML report generated: {report_path}")
        
        elif format == "json":
            from devguardian.reporting.json_reporter import JSONReporter
            reporter = JSONReporter(output_dir)
            report_path = await reporter.generate_report(results)
            click.echo(f"✅ JSON report generated: {report_path}")
        
        elif format == "junit":
            from devguardian.reporting.junit_reporter import JUnitReporter
            reporter = JUnitReporter(output_dir)
            report_path = await reporter.generate_report(results)
            click.echo(f"✅ JUnit report generated: {report_path}")
        
        else:  # terminal
            from devguardian.reporting.terminal_reporter import TerminalReporter
            reporter = TerminalReporter()
            reporter.print_summary(results)
    
    finally:
        await project_manager.close()


@click.command()
@click.option(
    "--format",
    "-f",
    type=click.Choice(["html", "json", "junit", "terminal"], case_sensitive=False),
    default="terminal",
    help="Report format",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    help="Output file path (for html/json/junit formats)",
)
@click.pass_context
def report_command(ctx, format, output):
    """Generate test reports."""
    config_path = ctx.obj.get("config_path")
    asyncio.run(_generate_report(config_path, format, output))
