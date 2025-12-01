import asyncio
import click
from devguardian.core import ProjectManager, DevGuardianOrchestrator, ExecutionMode
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


async def _watch_mode(config_path, mode, interval):
    """Async helper for watch mode."""
    from pathlib import Path
    from devguardian.frontend.analysis.git_analyzer import GitAnalyzer
    
    project_manager = ProjectManager()
    try:
        await project_manager.initialize(config_path)
        orchestrator = DevGuardianOrchestrator(project_manager)
        execution_mode = ExecutionMode(mode.lower())
        
        click.echo("Watch mode active - monitoring for changes...")
        
        git_analyzer = GitAnalyzer(repo_path=project_manager.project_root)
        last_changes = set()
        
        # Keep running until interrupted
        while True:
            await asyncio.sleep(interval)
            
            # Check for changes
            current_changes = await git_analyzer.get_frontend_changes()
            current_change_set = {str(f) for f in current_changes}
            
            if current_change_set != last_changes:
                if current_change_set:
                    click.echo(f"\n🔍 Changes detected! Running tests...")
                    results = await orchestrator.execute(execution_mode)
                    
                    # Print summary
                    status = results.get("status", "unknown")
                    if status == "completed":
                        click.echo("✅ Tests completed")
                    else:
                        click.echo(f"❌ Tests failed: {results.get('message', 'Unknown error')}")
                    
                    last_changes = current_change_set
                else:
                    click.echo("No changes detected")
    
    except KeyboardInterrupt:
        click.echo("\nStopped watching")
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
@click.option(
    "--interval",
    "-i",
    type=int,
    default=5,
    help="Watch interval in seconds",
)
@click.pass_context
def watch_command(ctx, mode, interval):
    """Watch for changes and run tests continuously."""
    config_path = ctx.obj.get("config_path")
    
    click.echo(f"Starting watch mode (interval: {interval}s)...")
    click.echo("Press Ctrl+C to stop")
    
    asyncio.run(_watch_mode(config_path, mode, interval))
