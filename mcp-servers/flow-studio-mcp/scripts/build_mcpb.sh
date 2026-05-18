#!/usr/bin/env bash
# Build the Claude Desktop Extension package (.mcpb).
#
# Usage: bash scripts/build_mcpb.sh
# Output: dist/flow-studio-mcp.mcpb
#
# An .mcpb is just a zip archive containing the project + manifest.json.
# Claude Desktop reads manifest.json to discover the server command and
# user-configurable settings.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST="$ROOT/dist"
STAGING="$ROOT/build-mcpb"
OUT="$DIST/flow-studio-mcp.mcpb"

rm -rf "$STAGING" "$OUT"
mkdir -p "$STAGING" "$DIST"

# Copy only what's needed at runtime — keep the package lean.
cp -r "$ROOT/src" "$STAGING/"
cp "$ROOT/manifest.json" "$STAGING/"
cp "$ROOT/pyproject.toml" "$STAGING/"
cp "$ROOT/README.md" "$STAGING/" 2>/dev/null || true
[ -f "$ROOT/icon.png" ] && cp "$ROOT/icon.png" "$STAGING/" || true

# Strip __pycache__ if any leaked in.
find "$STAGING" -name __pycache__ -type d -prune -exec rm -rf {} \; 2>/dev/null || true

(cd "$STAGING" && zip -rq "$OUT" .)
rm -rf "$STAGING"

echo "Built $OUT"
echo
echo "Install in Claude Desktop:"
echo "  1. Open Claude Desktop → Settings → Extensions"
echo "  2. Drag $OUT into the window"
echo "  3. Fill in your tenant ID when prompted"
