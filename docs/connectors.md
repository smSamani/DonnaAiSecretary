# Connectors (experimental)

Donna's connector registry is a small, typed interface for optional read-only
capabilities. It is not a generic MCP execution proxy. An operator must install
an adapter and bind it to a specific Telegram owner and chat. Each adapter
defines its own permissible targets and returns a limited result, never arbitrary
remote text, tool instructions, credential material, or raw backend errors.

## MCPVault

[MCPVault](https://github.com/smSamani/MCPVault) is a scoped credential manager
rather than a note vault. Donna's adapter answers one question: whether a saved
entry is visible for an explicitly configured exact site host. It does not fetch
a login, enumerate the vault, reveal passwords, return usernames or notes, or
make changes. The response is a small object with a status and an approved host.

The current implementation uses MCPVault's documented
[stateless Streamable HTTP transport](https://github.com/smSamani/MCPVault/blob/main/docs/transports/http.md)
and its [list_entries tool](https://github.com/smSamani/MCPVault/blob/main/docs/tools/list_entries.md).
It performs MCP initialization and a single bounded read. Only the exact host
is checked, not an arbitrary search query. A malformed, failed, truncated or
unavailable response is not interpreted as absence.

### Configuration

Disabled by default. In a local test environment, configure the vault operator's
own read-only HTTP client profile with an explicit site allowlist and no
clipboard access. Keep the bearer token private and use the server's loopback
endpoint. Donna's configuration requires:

| Setting | Purpose |
|---|---|
| `DONNA_ENABLE_MCPVAULT` | Explicit opt-in; defaults to false |
| `DONNA_MCPVAULT_PORT` | Local TCP port, defaults to 8765 |
| `DONNA_MCPVAULT_TOKEN` | Independently scoped read-only client token; never commit or share |
| `DONNA_MCPVAULT_ALLOWED_SITES` | Comma-separated exact hosts, no wildcard or URL |
| `DONNA_MCPVAULT_OWNER` | Exact authorized Telegram owner identifier |
| `DONNA_MCPVAULT_CHAT` | Exact authorized Telegram chat identifier |

In a private authorized Telegram chat, type `/vaultstatus example.com` for an approved host. The command bypasses the language model and its searchable conversation history.

A connector result exposes only:

- `present`: at least one visible entry has an exact matching host.
- `absent`: no entry for that exact host was returned and results were complete.
- `unknown`: the request failed or the result could not justify absence.
- `not_available`: connector disabled, scope mismatch or target not approved.

A presence response does **not** mean a login is valid or that all vault entries
are visible. Presence itself can be sensitive, so it should be requested explicitly
and not exposed to an autonomous model tool or stored in searchable memory.

The adapter never accepts a configurable remote host or URL, follows redirects,
uses environment proxies, or permits model-selected MCP tool names. It does
not manage the upstream service or its token. The vault and Donna must be on
the same machine for this local adapter, and no public HTTP service is needed.

## Extending the registry

Implement the `ReadOnlyConnector` protocol with a bounded asynchronous
`lookup(target)` returning the small typed `ConnectorResult` envelope. Register
the adapter using an operator-configured name and exact owner/chat tuple.
Additional adapters must define their own validation, least-privilege
configuration, and output filtering. This release does not allow automatic MCP
server or tool discovery.

## Verification

Run `python -m pytest -q tests/test_connectors.py`. The tests exercise synthetic
JSON-RPC responses using HTTPX's mock transport, including handshake and lookup,
scope denial without requests, exact host matching, error and oversized response
handling, disabled defaults, and credential-field redaction. No live vault,
actual credentials or production user data were accessed. Connection to an actual
operator-configured MCPVault instance has not yet been qualified.
