#!/bin/bash
# Start Android Jazzer MCP server in stdio mode
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

exec python -m android_jazzer_mcp.server start --transport stdio --skip-build "$@"
