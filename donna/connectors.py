"""Explicit, read-only connector registry.

Connectors are operator-installed adapters, not arbitrary MCP tool bridges.
MCPVault is a password manager; this adapter reports entry presence only.
Neither the agent nor the caller receives vault metadata, usernames, handles,
passwords, notes, or credentials. The backend is fixed to local loopback.
"""
from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import httpx

from .types import Scope

Status = Literal["present", "absent", "unknown", "not_available"]
_HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")
_NAME = re.compile(r"[a-z][a-z0-9_-]{0,39}\Z")
_MAX_BODY = 65_536
_MAX_ENTRIES = 100


def _host(value: str) -> str | None:
    """Canonical exact DNS host; no URLs, userinfo, paths or wildcard scope."""
    if not isinstance(value, str) or not value.isascii():
        return None
    value = value.strip().lower().rstrip(".")
    if len(value) > 253 or "." not in value:
        return None
    return value if all(_HOST_LABEL.fullmatch(label) for label in value.split(".")) else None


@dataclass(frozen=True, slots=True)
class ConnectorResult:
    status: Status
    connector: str
    site: str | None = None

    def public(self) -> dict[str, str]:
        result = {"status": self.status, "connector": self.connector}
        if self.site is not None:
            result["site"] = self.site
        return result


class ReadOnlyConnector(Protocol):
    """A narrow, typed capability—not a generic remote tool execution API."""

    async def lookup(self, target: str) -> ConnectorResult:
        ...


@dataclass(frozen=True, slots=True)
class _Binding:
    connector: ReadOnlyConnector
    owner: str
    chat: str


class ConnectorRegistry:
    """An operator registers adapters for a specific owner/chat only."""

    def __init__(self) -> None:
        self._bindings: dict[str, _Binding] = {}

    def register(self, name: str, connector: ReadOnlyConnector, *, owner: str, chat: str) -> None:
        if not _NAME.fullmatch(name) or name in self._bindings or not owner or not chat:
            raise ValueError("Invalid connector binding")
        self._bindings[name] = _Binding(connector, owner, chat)

    async def lookup(self, scope: Scope, name: str, target: str) -> dict[str, str]:
        # Never echo model-supplied unknown connector names or unapproved targets.
        binding = self._bindings.get(name)
        if binding is None or (scope.owner, scope.chat) != (binding.owner, binding.chat):
            return ConnectorResult("not_available", "connector").public()
        try:
            result = await binding.connector.lookup(target)
            # Adaptors return a typed, deliberately small data envelope.
            if not isinstance(result, ConnectorResult) or result.connector != name:
                raise ValueError("Invalid connector response")
            if result.status not in ("present", "absent", "unknown", "not_available"):
                raise ValueError("Invalid connector status")
            return result.public()
        except Exception:
            # Don't propagate network exceptions or backend data into model/logs.
            return ConnectorResult("unknown", name).public()


@dataclass(frozen=True, slots=True)
class MCPVaultConfig:
    port: int
    token: str = field(repr=False)
    allowed_sites: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if type(self.port) is not int or not 1 <= self.port <= 65535:
            raise ValueError("Invalid MCPVault port")
        if not self.token or len(self.token) > 1024 or any(ord(c) < 33 or ord(c) > 126 for c in self.token):
            raise ValueError("Invalid MCPVault authorization configuration")
        if not self.allowed_sites or len(self.allowed_sites) > 100:
            raise ValueError("Configure 1–100 exact MCPVault site hosts")
        normalized = frozenset(_host(s) for s in self.allowed_sites)
        if None in normalized:
            raise ValueError("Invalid MCPVault site scope")
        object.__setattr__(self, "allowed_sites", normalized)


class MCPVaultConnector:
    """Read-only host-presence lookup over MCPVault's stateless local HTTP transport.

    Only list_entries for a configured exact host is called. Even though the
    upstream read tool returns metadata, this connector never exposes it.
    The client's vault token must independently be restricted to read and sites.
    """

    def __init__(self, config: MCPVaultConfig, *, transport: httpx.AsyncBaseTransport | None = None):
        self._config = config
        self._transport = transport

    async def _post(self, client: httpx.AsyncClient, payload: dict[str, Any], *, notification: bool = False) -> Any:
        # Hard bound streamed body even if Content-Length is absent or misleading.
        async with client.stream("POST", f"http://127.0.0.1:{self._config.port}/mcp", json=payload) as response:
            if notification:
                if response.status_code != 202:
                    raise ValueError("MCP notification rejected")
                return None
            if response.status_code != 200:
                raise ValueError("MCP request rejected")
            if response.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
                raise ValueError("Unexpected MCP response")
            body = bytearray()
            async for part in response.aiter_bytes():
                if len(body) + len(part) > _MAX_BODY:
                    raise ValueError("MCP response too large")
                body.extend(part)
        result = json.loads(body)
        if (
            not isinstance(result, dict)
            or result.get("jsonrpc") != "2.0"
            or result.get("id") != payload["id"]
            or "error" in result
            or not isinstance(result.get("result"), dict)
        ):
            raise ValueError("Invalid MCP result")
        return result["result"]

    async def _entries(self, site: str) -> tuple[int, list[dict]]:
        # Loopback only, no proxies, redirects, discovery or model-selected tools.
        headers = {
            "Authorization": f"Bearer {self._config.token}",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2025-11-25",
        }
        async with asyncio.timeout(8), httpx.AsyncClient(
            headers=headers, timeout=5.0, follow_redirects=False,
            trust_env=False, transport=self._transport,
        ) as client:
            initialized = await self._post(client, {
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25", "capabilities": {},
                    "clientInfo": {"name": "donna-readonly", "version": "1.0.0"},
                },
            })
            if initialized.get("protocolVersion") != "2025-11-25":
                raise ValueError("Unsupported MCP protocol")
            await self._post(client, {"jsonrpc": "2.0", "method": "notifications/initialized"}, notification=True)
            response = await self._post(client, {
                "jsonrpc": "2.0", "id": 2, "method": "tools/call",
                "params": {"name": "list_entries", "arguments": {"query": site, "limit": _MAX_ENTRIES}},
            })
        if response.get("isError"):
            raise ValueError("MCP lookup failed")
        # Current MCPVault emits JSON in one text content block.
        content = response.get("content")
        if not isinstance(content, list) or len(content) != 1 or not isinstance(content[0], dict):
            raise ValueError("Invalid MCP content")
        item = content[0]
        if item.get("type") != "text" or not isinstance(item.get("text"), str):
            raise ValueError("Invalid MCP content")
        data = json.loads(item["text"])
        if not isinstance(data, dict):
            raise ValueError("Invalid vault data")
        count, entries = data.get("count"), data.get("entries")
        if type(count) is not int or not isinstance(entries, list) or not (0 <= len(entries) <= _MAX_ENTRIES and len(entries) <= count):
            raise ValueError("Invalid vault data")
        if any(not isinstance(e, dict) or not isinstance(e.get("host"), str) for e in entries):
            raise ValueError("Invalid vault entry")
        return count, entries

    async def lookup(self, target: str) -> ConnectorResult:
        site = _host(target)
        if site is None or site not in self._config.allowed_sites:
            return ConnectorResult("not_available", "mcpvault")
        try:
            count, entries = await self._entries(site)
        except Exception:
            return ConnectorResult("unknown", "mcpvault", site)
        # The server searches substrings across multiple metadata fields; don't
        # mistake username/URL matches for a credential at the approved host.
        if any(_host(e["host"]) == site for e in entries):
            return ConnectorResult("present", "mcpvault", site)
        if count != len(entries):
            return ConnectorResult("unknown", "mcpvault", site)
        return ConnectorResult("absent", "mcpvault", site)


def build_registry(settings: Any) -> ConnectorRegistry:
    """Optional settings, compatible with stock Donna's disabled default."""
    registry = ConnectorRegistry()
    if not getattr(settings, "donna_enable_mcpvault", False):
        return registry
    token = getattr(settings, "donna_mcpvault_token", "")
    if hasattr(token, "get_secret_value"):
        token = token.get_secret_value()
    sites = frozenset(s.strip() for s in getattr(settings, "donna_mcpvault_allowed_sites", "").split(",") if s.strip())
    config = MCPVaultConfig(
        port=getattr(settings, "donna_mcpvault_port", 8765),
        token=token,
        allowed_sites=sites,
    )
    registry.register(
        "mcpvault", MCPVaultConnector(config),
        owner=getattr(settings, "donna_mcpvault_owner", ""),
        chat=getattr(settings, "donna_mcpvault_chat", ""),
    )
    return registry
