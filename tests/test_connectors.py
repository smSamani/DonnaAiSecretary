import json
from types import SimpleNamespace

import httpx
import pytest

from donna.connectors import ConnectorRegistry, MCPVaultConfig, MCPVaultConnector, build_registry
from donna.types import Scope


OWNER = Scope(owner="100", chat="200")
OTHER = Scope(owner="100", chat="999")
OTHER_OWNER = Scope(owner="999", chat="200")


def fixture_vault(entries, *, count=None, fail=False, response_size=None):
    calls = []

    def handle(request):
        assert request.url == "http://127.0.0.1:8765/mcp"
        assert request.headers["Authorization"] == "Bearer synthetic-test-token"
        assert request.headers["Accept"] == "application/json, text/event-stream"
        payload = json.loads(request.content)
        calls.append(payload)
        method = payload["method"]
        if method == "initialize":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1,
                "result": {"protocolVersion": "2025-11-25", "capabilities": {"tools": {}},
                           "serverInfo": {"name": "mcp-vault", "version": "2.0.0"}}})
        if method == "notifications/initialized":
            return httpx.Response(202)
        assert method == "tools/call"
        assert payload["params"]["name"] == "list_entries"
        assert payload["params"]["arguments"] == {"query": "example.test", "limit": 100}
        if fail:
            return httpx.Response(403, text="sensitive fake server error")
        if response_size:
            return httpx.Response(200, content=b"x" * response_size, headers={"content-type": "application/json"})
        data = {"entries": entries, "count": len(entries) if count is None else count}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 2,
            "result": {"content": [{"type": "text", "text": json.dumps(data)}]}})

    connector = MCPVaultConnector(
        MCPVaultConfig(8765, "synthetic-test-token", frozenset({"example.test"})),
        transport=httpx.MockTransport(handle),
    )
    registry = ConnectorRegistry()
    registry.register("mcpvault", connector, owner="100", chat="200")
    return registry, calls


@pytest.mark.asyncio
async def test_presence_and_redaction():
    registry, calls = fixture_vault([{
        "id": "synthetic-private-id", "host": "example.test",
        "username": "synthetic-private-user", "notes": "synthetic-private-note",
        "password": "synthetic-private-password", "url": "https://example.test/private",
    }])
    result = await registry.lookup(OWNER, "mcpvault", "Example.TEST.")
    assert result == {"status": "present", "connector": "mcpvault", "site": "example.test"}
    assert [e["method"] for e in calls] == ["initialize", "notifications/initialized", "tools/call"]
    assert "synthetic" not in json.dumps(result)


@pytest.mark.asyncio
async def test_denied_scope_and_target_make_no_requests():
    registry, calls = fixture_vault([])
    for scope, target in [
        (OTHER, "example.test"), (OTHER_OWNER, "example.test"),
        (OWNER, "other.test"), (OWNER, "sub.example.test"),
        (OWNER, "example.test.evil.test"), (OWNER, "https://example.test"),
        (OWNER, "example.test@other.test"), (OWNER, "*"),
    ]:
        result = await registry.lookup(scope, "mcpvault", target)
        assert result["status"] == "not_available"
        assert "site" not in result
    assert not calls


@pytest.mark.asyncio
async def test_substring_metadata_match_not_presence():
    registry, _ = fixture_vault([{"host": "other.test", "username": "example.test"}])
    assert await registry.lookup(OWNER, "mcpvault", "example.test") == {
        "status": "absent", "connector": "mcpvault", "site": "example.test"
    }


@pytest.mark.asyncio
async def test_truncated_response_is_unknown_not_absent():
    registry, _ = fixture_vault([{"host": "other.test"}], count=101)
    assert (await registry.lookup(OWNER, "mcpvault", "example.test"))["status"] == "unknown"


@pytest.mark.asyncio
async def test_backend_error_never_returned():
    registry, _ = fixture_vault([], fail=True)
    result = await registry.lookup(OWNER, "mcpvault", "example.test")
    assert result == {"status": "unknown", "connector": "mcpvault", "site": "example.test"}


@pytest.mark.asyncio
async def test_oversized_response_rejected():
    registry, _ = fixture_vault([], response_size=70_000)
    assert (await registry.lookup(OWNER, "mcpvault", "example.test"))["status"] == "unknown"


@pytest.mark.asyncio
async def test_disabled_by_default():
    registry = build_registry(SimpleNamespace())
    assert await registry.lookup(OWNER, "mcpvault", "example.test") == {
        "status": "not_available", "connector": "connector"
    }


def test_config_is_explicit_and_token_repr_redacted():
    with pytest.raises(ValueError):
        MCPVaultConfig(8765, "synthetic-token", frozenset())
    with pytest.raises(ValueError):
        MCPVaultConfig(8765, "synthetic-token", frozenset({"https://example.test"}))
    with pytest.raises(ValueError):
        build_registry(SimpleNamespace(donna_enable_mcpvault=True))
    cfg = MCPVaultConfig(8765, "synthetic-token", frozenset({"example.test"}))
    assert "synthetic-token" not in repr(cfg)


@pytest.mark.asyncio
async def test_unknown_connector_not_echoed():
    registry, calls = fixture_vault([])
    assert await registry.lookup(OWNER, "reveal_password", "example.test") == {
        "status": "not_available", "connector": "connector"
    }
    assert not calls
