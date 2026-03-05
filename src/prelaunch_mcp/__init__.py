"""prelaunch-mcp — Smarter pre-build reality check for AI agents."""

from .server import mcp
from . import tools  # noqa: F401 — registers @mcp.tool() decorators


def main():
    """Entry point for the MCP server."""
    mcp.run()

