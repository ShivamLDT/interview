import asyncio
import click
import sys
from devguardian.core import ProjectManager, DevGuardianOrchestrator, ExecutionMode
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


def _safe_exception_handler(loop, context):
    """Safe exception handler that prevents recursion errors in logging."""
    # Suppress all exception logging to prevent recursion errors
    # The actual exceptions will be caught and handled by our code
    pass


async def _run_tests(config_path, mode):
    """Async helper to run tests."""
    project_manager = ProjectManager()
    try:
        await project_manager.initialize(config_path)
        
        # Create orchestrator
        orchestrator = DevGuardianOrchestrator(project_manager)
        
        # Execute
        execution_mode = ExecutionMode(mode.lower())
        click.echo(f"Running DevGuardian in {mode} mode...")
        
        results = await orchestrator.execute(execution_mode)
        
        # Generate and display report
        from devguardian.reporting.terminal_reporter import TerminalReporter
        reporter = TerminalReporter()
        reporter.print_summary(results)
        
        # Display results
        if results.get("status") == "completed":
            click.echo("\n✓ Tests completed")
            for mode_name, mode_results in results.get("results", {}).items():
                status = mode_results.get("status", "unknown")
                click.echo(f"  {mode_name}: {status}")
        else:
            click.echo(f"\n✗ Error: {results.get('message', 'Unknown error')}")
            raise click.Abort()
    
    finally:
        await project_manager.close()


@click.command()
@click.option(
    "--mode",
    "-m",
    type=click.Choice(["backend", "frontend", "fullstack", "auto"], case_sensitive=False),
    default="auto",
    help="Execution mode",
)
@click.pass_context
def test_command(ctx, mode):
    """Run DevGuardian tests."""
    config_path = ctx.obj.get("config_path")
    
    # Create event loop with safe exception handler
    def run_with_handler():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.set_exception_handler(_safe_exception_handler)
        try:
            return loop.run_until_complete(_run_tests(config_path, mode))
        finally:
            loop.close()
    
    run_with_handler()
