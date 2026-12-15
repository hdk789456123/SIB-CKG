from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.config.settings import AppSettings
from backend.infrastructure.integrations.mcp import MCPRuntime, load_server_configs


def test_mcp_runtime_returns_empty_when_disabled() -> None:
    runtime = MCPRuntime(AppSettings(_env_file=None, mcp_enabled=False))

    observations = runtime.collect(query="Na cathode", retrieval_focus=["text"])

    assert observations == []


def test_mcp_runtime_returns_empty_when_enabled_but_no_tools_load() -> None:
    runtime = MCPRuntime(AppSettings(_env_file=None, mcp_enabled=True))

    observations = runtime.collect(query="Na cathode", retrieval_focus=["web", "text"])

    assert observations == []


def test_load_server_configs_filters_disabled_entries_and_expands_env(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PROJECT_ROOT", "/workspace/project")
    monkeypatch.setenv("ZHIPU_API_KEY", "zhipu-secret")
    config_path = tmp_path / "mcp_servers.json"
    config_path.write_text(
        "{"
        '"_comment": {"enabled": true, "note": "metadata should be ignored"},'
        '"local_fs": {"enabled": true, "transport": "stdio", "command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "${PROJECT_ROOT}"]},'
        '"zhipu": {"enabled": true, "transport": "streamable_http", "url": "https://api.z.ai/api/mcp/web_search_prime/mcp", "headers": {"Authorization": "Bearer ${ZHIPU_API_KEY}"}},'
        '"off": {"enabled": false, "transport": "stdio", "command": "ignored"}'
        "}",
        encoding="utf-8",
    )

    configs = load_server_configs(config_path)

    assert len(configs) == 2
    assert configs[0]["_name"] == "local_fs"
    assert configs[0]["args"] == ["-y", "@modelcontextprotocol/server-filesystem", "/workspace/project"]
    assert configs[1]["_name"] == "zhipu"
    assert configs[1]["headers"] == {"Authorization": "Bearer zhipu-secret"}


def test_mcp_streamable_http_server_config_passes_expanded_headers(monkeypatch) -> None:
    monkeypatch.setenv("ZHIPU_API_KEY", "zhipu-secret")
    runtime = MCPRuntime(AppSettings(_env_file=None, mcp_enabled=True))

    server_config = runtime._build_server_config(
        {
            "_name": "zhipu-web-search",
            "transport": "streamable_http",
            "url": "https://api.z.ai/api/mcp/web_search_prime/mcp",
            "headers": {"Authorization": "Bearer ${ZHIPU_API_KEY}"},
        }
    )

    assert server_config == {
        "zhipu-web-search": {
            "url": "https://api.z.ai/api/mcp/web_search_prime/mcp",
            "transport": "streamable_http",
            "headers": {"Authorization": "Bearer zhipu-secret"},
        }
    }


def test_mcp_stdio_server_env_does_not_inherit_process_secrets(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "secret-openai-key")
    monkeypatch.setenv("MYSQL_PASS", "secret-mysql-pass")
    monkeypatch.setenv("PATH", "/usr/local/bin")
    monkeypatch.setenv("BRAVE_API_KEY", "brave-key")
    runtime = MCPRuntime(AppSettings(_env_file=None, mcp_enabled=True))

    server_config = runtime._build_server_config(
        {
            "_name": "brave-search",
            "transport": "stdio",
            "command": "npx",
            "args": ["-y", "server"],
            "env": {"BRAVE_API_KEY": "${BRAVE_API_KEY}"},
        }
    )

    env = server_config["brave-search"]["env"]
    assert env["PATH"] == "/usr/local/bin"
    assert env["BRAVE_API_KEY"] == "brave-key"
    assert "OPENAI_API_KEY" not in env
    assert "MYSQL_PASS" not in env


def test_default_mcp_uses_zhipu_and_keeps_sensitive_servers_disabled() -> None:
    config_path = Path(__file__).resolve().parents[3] / "mcp_servers.json"

    payload = json.loads(config_path.read_text(encoding="utf-8"))

    assert payload["zhipu-web-search"]["enabled"] is True
    assert payload["zhipu-web-search"]["transport"] == "streamable_http"
    assert payload["zhipu-web-search"]["headers"] == {"Authorization": "Bearer ${ZHIPU_API_KEY}"}
    assert payload["brave-search"]["enabled"] is False
    assert payload["filesystem"]["enabled"] is False
    assert payload["mysql"]["enabled"] is False


def test_mcp_runtime_collect_invokes_loaded_tools(monkeypatch) -> None:
    class FakeTool:
        def __init__(self, name: str, result: str) -> None:
            self.name = name
            self.result = result

        def invoke(self, payload: dict[str, object]) -> str:
            assert payload == {"query": "Na cathode"}
            return self.result

    runtime = MCPRuntime(AppSettings(_env_file=None, mcp_enabled=True))
    monkeypatch.setattr(runtime, "_load_tools", lambda: [FakeTool("brave-search", "hit-a"), FakeTool("papers", "hit-b")])

    observations = runtime.collect(query="Na cathode", retrieval_focus=["web", "text"])

    assert [item.source for item in observations] == ["brave-search", "papers"]
    assert [item.content for item in observations] == ["hit-a", "hit-b"]


@pytest.mark.skipif(importlib.util.find_spec("pytest_asyncio") is None, reason="requires pytest-asyncio (project dev extra)")
@pytest.mark.asyncio
async def test_mcp_runtime_loads_multiple_servers_concurrently(monkeypatch) -> None:
    settings = AppSettings(_env_file=None, mcp_enabled=True, project_root=Path("/tmp"))
    runtime = MCPRuntime(settings)
    monkeypatch.setattr(
        "backend.infrastructure.integrations.mcp.load_server_configs",
        lambda path, variables=None: [
            {"_name": "alpha", "transport": "stdio", "command": "alpha", "args": []},
            {"_name": "beta", "transport": "stdio", "command": "beta", "args": []},
        ],
    )

    active = 0
    max_active = 0

    class FakeClient:
        def __init__(self, server_config):
            self.name = next(iter(server_config))

        async def __aenter__(self):
            nonlocal active, max_active
            active += 1
            max_active = max(max_active, active)
            return self

        async def __aexit__(self, exc_type, exc, tb):
            nonlocal active
            active -= 1

        async def get_tools(self):
            await asyncio.sleep(0.01)
            return [SimpleNamespace(name=f"tool-{self.name}")]

    package = types.ModuleType("langchain_mcp_adapters")
    client_module = types.ModuleType("langchain_mcp_adapters.client")
    client_module.MultiServerMCPClient = FakeClient
    package.client = client_module
    monkeypatch.setitem(sys.modules, "langchain_mcp_adapters", package)
    monkeypatch.setitem(sys.modules, "langchain_mcp_adapters.client", client_module)

    tools = await runtime._load_tools_async()

    assert [tool.name for tool in tools] == ["tool-alpha", "tool-beta"]
    assert max_active == 2


@pytest.mark.skipif(importlib.util.find_spec("pytest_asyncio") is None, reason="requires pytest-asyncio (project dev extra)")
@pytest.mark.asyncio
async def test_mcp_runtime_ignores_single_server_failure_during_async_load(monkeypatch) -> None:
    settings = AppSettings(_env_file=None, mcp_enabled=True, project_root=Path("/tmp"))
    runtime = MCPRuntime(settings)
    monkeypatch.setattr(
        "backend.infrastructure.integrations.mcp.load_server_configs",
        lambda path, variables=None: [
            {"_name": "broken", "transport": "stdio", "command": "broken", "args": []},
            {"_name": "healthy", "transport": "stdio", "command": "healthy", "args": []},
        ],
    )

    class FakeClient:
        def __init__(self, server_config):
            self.name = next(iter(server_config))

        async def __aenter__(self):
            if self.name == "broken":
                raise RuntimeError("boom")
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def get_tools(self):
            return [SimpleNamespace(name=f"tool-{self.name}")]

    package = types.ModuleType("langchain_mcp_adapters")
    client_module = types.ModuleType("langchain_mcp_adapters.client")
    client_module.MultiServerMCPClient = FakeClient
    package.client = client_module
    monkeypatch.setitem(sys.modules, "langchain_mcp_adapters", package)
    monkeypatch.setitem(sys.modules, "langchain_mcp_adapters.client", client_module)

    tools = await runtime._load_tools_async()

    assert [tool.name for tool in tools] == ["tool-healthy"]
