# Flow Studio MCP — In-House

A drop-in replacement for the hosted [Flow Studio](https://mcp.flowstudio.app)
Power Automate MCP server. Runs locally on each developer's machine,
authenticates with their **own** Microsoft work account via MSAL, and talks
**directly** to the Microsoft Power Automate REST API.

No tenant data ever leaves the user's machine. No third-party SaaS in the
loop.

## Why this exists

The three companion skills in this repo
(`flowstudio-power-automate-build`, `flowstudio-power-automate-debug`,
`flowstudio-power-automate-mcp`) document an extremely useful MCP surface for
Power Automate — but the original lives behind a hosted endpoint at
`https://mcp.flowstudio.app/mcp`. Many organisations' privacy or
security policy forbids sending tenant data through third-party SaaS.

This package implements the **14 Live Tools** documented at
`flowstudio-power-automate-mcp/SKILL.md` with **identical names and response
shapes**, so those existing skills (and any team helper scripts) keep working
unchanged — only the endpoint changes.

## Tool surface

| #  | Tool                                | Purpose                                       |
| -- | ----------------------------------- | --------------------------------------------- |
| 1  | `list_live_environments`            | List Power Platform environments              |
| 2  | `list_live_connections`             | List connections in an environment            |
| 3  | `list_live_flows`                   | List flows                                    |
| 4  | `get_live_flow`                     | Fetch a full flow definition                  |
| 5  | `get_live_flow_http_schema`         | Inspect HTTP trigger request/response schemas |
| 6  | `get_live_flow_trigger_url`         | Get a flow's signed callback URL              |
| 7  | `trigger_live_flow`                 | POST to an HTTP-triggered flow                |
| 8  | `update_live_flow`                  | Create or patch a flow (one call)             |
| 9  | `add_live_flow_to_solution`         | Migrate a flow into a Dataverse solution      |
| 10 | `get_live_flow_runs`                | Recent run history                            |
| 11 | `get_live_flow_run_error`           | Per-action failure breakdown                  |
| 12 | `get_live_flow_run_action_outputs`  | Inspect action inputs/outputs                 |
| 13 | `resubmit_live_flow_run`            | Re-run a failed run                           |
| 14 | `cancel_live_flow_run`              | Cancel a running execution                    |

Response shapes are locked to the Flow Studio contract by
`tests/test_response_shapes.py`. Tool set is locked to exactly these 14 names
by `tests/test_tool_parity.py`.

## Install — local development

Requires Python 3.11+ and [uv](https://github.com/astral-sh/uv).

```bash
git clone <your-fork>
cd flow-studio-mcp
uv sync
uv run pytest                                       # tests pass without network
uv run python scripts/verify_against_docs.py        # parity check
uv run python -m flow_studio_mcp                    # start stdio server
```

## Install — Claude Desktop (one-click MCPB)

```bash
bash scripts/build_mcpb.sh
# → dist/flow-studio-mcp.mcpb
```

1. Open Claude Desktop → **Settings → Extensions**
2. Drag `dist/flow-studio-mcp.mcpb` into the window
3. Fill in your **Azure AD tenant ID** when prompted (find it at
   `portal.azure.com → Microsoft Entra → Overview`)
4. Restart the conversation; the 14 tools become available. The first tool
   call triggers an interactive Microsoft sign-in. Subsequent calls use the
   cached token (`~/.flow-studio-mcp/`).

## Install — Claude Code / VS Code MCP

Add to your `.claude.json` or `.vscode/mcp.json`:

```json
{
  "mcpServers": {
    "flow-studio": {
      "command": "uv",
      "args": ["run", "--directory", "/abs/path/to/flow-studio-mcp", "python", "-m", "flow_studio_mcp"],
      "env": {
        "FLOW_STUDIO_TENANT_ID": "your-tenant-guid-or-organizations"
      }
    }
  }
}
```

## Configuration

| Env var                 | Default                                | Meaning                                                |
| ----------------------- | -------------------------------------- | ------------------------------------------------------ |
| `FLOW_STUDIO_TENANT_ID` | `organizations`                        | AAD tenant. Use a GUID to pin to a single tenant.      |
| `FLOW_STUDIO_CLIENT_ID` | `1950a258-227b-4e31-a9cf-717495945fc2` | Public AAD client (Microsoft Power Platform CLI app). |
| `FLOW_API_VERSION`      | `2016-11-01`                           | PA REST API version.                                   |
| `FLOW_HTTP_TIMEOUT`     | `120`                                  | HTTP timeout (s) for large action-output payloads.     |

The default client ID is Microsoft's first-party Power Platform CLI client,
already consented to in most tenants for delegated PA access. If your tenant
admin requires a custom AAD app registration, set `FLOW_STUDIO_CLIENT_ID` to
your app's client ID and ensure the app has the
`https://service.flow.microsoft.com/user_impersonation` delegated permission.

## Auth model

Per-user MSAL flow:

1. First call → opens a browser tab; user signs into their work account.
2. Successful token + `AuthenticationRecord` is persisted to
   `~/.flow-studio-mcp/cache.bin` and `~/.flow-studio-mcp/auth_record.json`.
3. Subsequent calls (and subsequent processes) re-use the cached token
   silently, refreshing in the background.
4. If no browser is available (SSH, headless container), the server falls
   back to device-code flow.

**Nothing in this codebase ever transmits the user's token or tenant data
anywhere except directly to Microsoft's public APIs.**

## Skill compatibility

The `flowstudio-power-automate-debug` and `flowstudio-power-automate-build`
skills both call a Python helper that POSTs to
`https://mcp.flowstudio.app/mcp` with an `x-api-key` header. With this MCP
server running locally, those skills work unchanged when invoked through any
MCP-aware client (Claude Desktop, Claude Code, VS Code MCP) — the MCP client
handles transport, and our tool names/shapes match the documented ones 1:1.

## Migration to your private repo

This package lives at
`microsoft-awesome-copilot/mcp-servers/flow-studio-mcp/` as a fully
**self-contained** subdirectory — no imports or paths reference anything
outside the subtree. When your destination repo is ready:

```bash
cp -r microsoft-awesome-copilot/mcp-servers/flow-studio-mcp/. <dest>/
cd <dest>
git init && git add . && git commit -m "import in-house flow-studio MCP"
```

## Out of scope (v1)

- **Store tools** (cached governance layer) — requires an Azure Table cache +
  scheduled sync job. Live Tools cover all build / debug / operate workflows.
- **HTTP transport** — stdio is the privacy-preferring transport. HTTP can be
  added behind a flag in v2.
- **Service-principal auth** — interactive per-user is sufficient for v1.
  Service-principal credentials can be added behind a flag in v2.

## License

MIT.
