"""
Android Jazzer MCP Server.

Provides MCP tools for Android device management and fuzzing via adb.
"""

import sys
import inspect
from pathlib import Path
from typing import Optional

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from loguru import logger
import click

# Initialize logging
logger.remove()
logger.add(
    sys.stderr,
    level="INFO",
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level}</level> | <level>{message}</level>",
)


def create_mcp_app():
    """Create FastMCP application."""
    try:
        from fastmcp import FastMCP

        mcp = FastMCP("AndroidJazzer")

        # Import tools after FastMCP is available
        from .server_tools import register_tools

        register_tools(mcp)

        return mcp

    except ImportError as e:
        logger.error(f"Failed to import FastMCP: {e}")
        logger.info("Installing dependencies: pip install fastmcp")
        raise


@click.group()
def cli():
    """Android Jazzer MCP Tools CLI."""
    pass


@cli.command()
@click.option("--config", type=click.Path(), help="Config file path")
@click.option("--host", default="localhost", help="Server host")
@click.option("--port", default=8002, help="Server port")
@click.option(
    "--transport",
    default="stdio",
    type=click.Choice(["stdio", "streamable-http", "http"], case_sensitive=False),
    help="MCP transport mode",
)
@click.option("--mcp-path", default="/mcp", help="HTTP MCP path for streamable-http mode")
def start(config: Optional[str], host: str, port: int, transport: str, mcp_path: str):
    """Start the MCP server."""
    from .config import get_config

    cfg = get_config()
    cfg.log_config()

    issues = cfg.validate()
    if issues:
        logger.warning(f"Configuration issues: {issues}")
        logger.warning("Some tools may not work correctly")

    # Create and run MCP server
    mcp = create_mcp_app()

    selected_transport = str(transport or "stdio").strip().lower()
    if selected_transport == "http":
        selected_transport = "streamable-http"

    if selected_transport == "stdio":
        logger.info("Starting Android Jazzer MCP server in stdio mode")
        mcp.run(transport="stdio")
        return

    logger.info(
        f"Starting Android Jazzer MCP server in {selected_transport} mode on {host}:{port}{mcp_path}"
    )
    kwargs = {
        "transport": selected_transport,
        "host": host,
        "port": int(port),
    }
    path_value = str(mcp_path or "/mcp").strip() or "/mcp"
    if not path_value.startswith("/"):
        path_value = f"/{path_value}"
    try:
        sig = inspect.signature(mcp.run)
        if "path" in sig.parameters:
            kwargs["path"] = path_value
        elif "mcp_path" in sig.parameters:
            kwargs["mcp_path"] = path_value
    except Exception:
        kwargs["path"] = path_value
    mcp.run(**kwargs)


@cli.command()
def check():
    """Check configuration and dependencies."""
    from .config import get_config

    cfg = get_config()
    cfg.log_config()

    issues = cfg.validate()
    if issues:
        logger.error("Configuration issues found:")
        for issue in issues:
            logger.error(f"  - {issue}")
        sys.exit(1)
    else:
        logger.success("All configuration checks passed")

    # Check adb
    import subprocess
    try:
        result = subprocess.run(["adb", "version"], capture_output=True, text=True, timeout=10)
        logger.success(f"adb: {result.stdout.strip()}")
    except Exception as e:
        logger.error(f"adb not available: {e}")


def main():
    """Main entry point."""
    cli()


if __name__ == "__main__":
    main()
