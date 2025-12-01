import asyncio
import click
from pathlib import Path
from devguardian.core import ProjectManager
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


async def _create_baseline(config_path, mode, import_file, route, viewport):
    """Async helper to create baseline."""
    project_manager = ProjectManager()
    try:
        await project_manager.initialize(config_path)
        
        if mode == "frontend":
            from devguardian.frontend.engine import FrontendEngine
            from devguardian.database.repositories import BaselineRepository
            
            frontend_engine = FrontendEngine(project_manager)
            project_id = await frontend_engine._get_project_id()
            
            async with project_manager.get_db_session() as session:
                baseline_repo = BaselineRepository(session)
                from devguardian.frontend.visual.baseline_manager import BaselineManager
                
                baseline_manager = BaselineManager(
                    baseline_repo=baseline_repo,
                    baseline_dir=frontend_engine.baseline_dir,
                    project_id=project_id,
                )
                
                if import_file:
                    # Import user-provided baseline
                    screenshot_file = Path(import_file)
                    if not screenshot_file.exists():
                        click.echo(f"Error: File not found: {import_file}", err=True)
                        return
                    
                    # Parse viewport if provided
                    viewport_dict = None
                    if viewport:
                        try:
                            width, height = map(int, viewport.split("x"))
                            viewport_dict = {"width": width, "height": height}
                        except ValueError:
                            click.echo(f"Error: Invalid viewport format. Use WIDTHxHEIGHT (e.g., 1920x1080)", err=True)
                            return
                    else:
                        # Default viewport
                        viewport_dict = {"width": 1920, "height": 1080}
                    
                    # Import baseline
                    result = await baseline_manager.import_baseline_from_file(
                        route=route or "/",
                        viewport=viewport_dict,
                        screenshot_file=screenshot_file,
                    )
                    
                    click.echo(f"✅ Imported baseline from {import_file}")
                    click.echo(f"   Route: {route or '/'}")
                    click.echo(f"   Viewport: {viewport_dict['width']}x{viewport_dict['height']}")
                    click.echo(f"   Saved to: {result['screenshot_path']}")
                else:
                    # Create baseline from current state
                    click.echo("Creating frontend baselines from current state...")
                    results = await frontend_engine.create_baselines()
                    click.echo(f"✅ Created {results.get('baselines_created', 0)} baselines")
        
        elif mode == "backend":
            click.echo("Backend baseline creation not yet implemented")
        else:
            click.echo(f"Baseline creation for {mode} mode not yet implemented")
    
    finally:
        await project_manager.close()


@click.command()
@click.option(
    "--mode",
    "-m",
    type=click.Choice(["backend", "frontend", "fullstack"], case_sensitive=False),
    required=True,
    help="Baseline mode",
)
@click.option(
    "--import",
    "import_file",
    type=click.Path(exists=True, path_type=Path),
    help="Import baseline from a screenshot file (frontend only)",
)
@click.option(
    "--route",
    "-r",
    type=str,
    help="Route path for imported baseline (default: /)",
)
@click.option(
    "--viewport",
    "-v",
    type=str,
    help="Viewport size for imported baseline (format: WIDTHxHEIGHT, e.g., 1920x1080)",
)
@click.pass_context
def baseline_command(ctx, mode, import_file, route, viewport):
    """Create baseline snapshots for regression testing.
    
    Examples:
    
    \b
    # Create baselines from current state
    devguardian baseline --mode frontend
    
    \b
    # Import a user-provided screenshot as baseline
    devguardian baseline --mode frontend --import ./my-screenshot.png --route /login --viewport 1920x1080
    """
    config_path = ctx.obj.get("config_path")
    asyncio.run(_create_baseline(config_path, mode, import_file, route, viewport))
