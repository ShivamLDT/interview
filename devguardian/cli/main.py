import click
from pathlib import Path
from devguardian.core import ProjectManager, DevGuardianOrchestrator, ExecutionMode
from devguardian.cli.init import init_command
from devguardian.cli.test import test_command
from devguardian.cli.watch import watch_command
from devguardian.cli.baseline import baseline_command
from devguardian.cli.report import report_command
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


@click.group()
@click.version_option(version="0.1.0")
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=True),
    help="Path to config file",
)
@click.option(
    "--verbose",
    "-v",
    is_flag=True,
    help="Enable verbose logging",
)
@click.pass_context
def cli(ctx, config, verbose):
    """DevGuardian - Universal testing and documentation framework."""
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config
    ctx.obj["verbose"] = verbose
    
    if verbose:
        import logging
        logging.getLogger("devguardian").setLevel(logging.DEBUG)


# Register commands
cli.add_command(init_command, name="init")
cli.add_command(test_command, name="test")
cli.add_command(watch_command, name="watch")
cli.add_command(baseline_command, name="baseline")
cli.add_command(report_command, name="report")


def main():
    """Main entry point."""
    cli()


if __name__ == "__main__":
    main()

