from __future__ import annotations

import asyncio
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend.config.settings import AppSettings

_PLACEHOLDER_RE = re.compile(r"\$\{(\w+)\}")
_SAFE_INHERITED_ENV_KEYS = {
    "PATH",
    "HOME",
    "USER",
    "LOGNAME",
    "SHELL",
    "TMPDIR",
    "TMP",
    "TEMP",
    "SYSTEMROOT",
    "WINDIR",
    "COMSPEC",
    "PATHEXT",
    "NODE_PATH",
}


def _expand(value: str, variables: dict[str, str] | None = None) -> str:
    values = variables or {}
    return _PLACEHOLDER_RE.sub(lambda match: values.get(match.group(1), os.getenv(match.group(1), "")), value)


def _expand_list(items: list[str], variables: dict[str, str] | None = None) -> list[str]:
    return [_expand(item, variables) for item in items]


def _expand_mapping(items: dict[str, Any], variables: dict[str, str] | None = None) -> dict[str, str]:
    return {str(key): _expand(str(value), variables) for key, value in items.items()}


def _build_stdio_env(config_env: dict[str, Any], variables: dict[str, str] | None = None) -> dict[str, str]:
    inherited = {
        key: value
        for key in _SAFE_INHERITED_ENV_KEYS
        if (value := os.environ.get(key)) is not None
    }
    explicit = _expand_mapping(config_env, variables)
    return {**inherited, **explicit}


def load_server_configs(config_path: Path, variables: dict[str, str] | None = None) -> list[dict[str, Any]]:
    if not config_path.exists():
        return []
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    configs: list[dict[str, Any]] = []
    for name, payload in raw.items():
        if name.startswith("_") or not isinstance(payload, dict) or not payload.get("enabled", True):
            continue
        config = dict(payload)
        config["_name"] = name
        if isinstance(config.get("args"), list):
            config["args"] = _expand_list([str(item) for item in config["args"]], variables)
        if isinstance(config.get("headers"), dict):
            config["headers"] = _expand_mapping(dict(config["headers"]), variables)
        if isinstance(config.get("env"), dict):
            config["env"] = _expand_mapping(dict(config["env"]), variables)
        if "url" in config:
            config["url"] = _expand(str(config["url"]), variables)
        configs.append(config)
    return configs


@dataclass(slots=True)
class MCPObservation:
    source: str
    content: str
    metadata: dict[str, Any]

    def to_payload(self) -> dict[str, Any]:
        return {"source": self.source, "content": self.content, "metadata": dict(self.metadata)}


class MCPRuntime:
    def __init__(self, settings: AppSettings) -> None:
        self._settings = settings
        self.enabled = settings.mcp_enabled

    def _placeholder_values(self) -> dict[str, str]:
        settings = self._settings
        return {
            "BRAVE_API_KEY": str(getattr(settings, "brave_api_key", "") or os.getenv("BRAVE_API_KEY", "")),
            "ZHIPU_API_KEY": str(getattr(settings, "zhipu_api_key", "") or os.getenv("ZHIPU_API_KEY", "")),
            "MCP_FS_ROOT": str(getattr(settings, "mcp_fs_root", "") or os.getenv("MCP_FS_ROOT", "")),
            "MYSQL_HOST": str(getattr(settings, "mysql_host", "") or os.getenv("MYSQL_HOST", "")),
            "MYSQL_PORT": str(getattr(settings, "mysql_port", "") or os.getenv("MYSQL_PORT", "")),
            "MYSQL_USER": str(getattr(settings, "mysql_user", "") or os.getenv("MYSQL_USER", "")),
            "MYSQL_PASS": str(getattr(settings, "mysql_pass", "") or os.getenv("MYSQL_PASS", "")),
            "MYSQL_DB": str(getattr(settings, "mysql_db", "") or os.getenv("MYSQL_DB", "")),
        }

    def _build_server_config(self, config: dict[str, Any]) -> dict[str, dict[str, Any]]:
        name = str(config["_name"])
        transport = str(config.get("transport", "stdio"))
        variables = self._placeholder_values()
        if transport == "stdio":
            return {
                name: {
                    "command": config["command"],
                    "args": _expand_list([str(item) for item in config.get("args", [])], variables),
                    "env": _build_stdio_env(dict(config.get("env", {})), variables),
                    "transport": "stdio",
                }
            }
        server: dict[str, Any] = {
            "url": _expand(str(config["url"]), variables),
            "transport": transport,
        }
        if isinstance(config.get("headers"), dict):
            server["headers"] = _expand_mapping(dict(config["headers"]), variables)
        return {name: server}

    async def _load_tools_from_config(self, client_cls: type[Any], config: dict[str, Any]) -> list[Any]:
        server_config = self._build_server_config(config)
        try:
            async with client_cls(server_config) as client:  # type: ignore[misc,arg-type]
                loaded_tools = await client.get_tools()
                return list(loaded_tools)
        except Exception:
            return []

    async def _load_tools_async(self) -> list[Any]:
        try:
            from langchain_mcp_adapters.client import MultiServerMCPClient  # type: ignore[import]
        except ImportError:
            return []

        configs = load_server_configs(
            self._settings.project_root / self._settings.mcp_config_path,
            variables=self._placeholder_values(),
        )
        if not configs:
            return []

        results = await asyncio.gather(
            *(self._load_tools_from_config(MultiServerMCPClient, config) for config in configs)
        )
        tools: list[Any] = []
        for loaded_tools in results:
            tools.extend(loaded_tools)
        return tools

    def _load_tools(self) -> list[Any]:
        return asyncio.run(self._load_tools_async())

    def collect(self, *, query: str, retrieval_focus: list[str]) -> list[MCPObservation]:
        if not self.enabled or not query.strip():
            return []
        observations: list[MCPObservation] = []
        for tool in self._load_tools():
            try:
                raw = tool.invoke({"query": query})
            except Exception:
                continue
            text = str(raw).strip()
            if not text:
                continue
            observations.append(
                MCPObservation(
                    source=str(getattr(tool, "name", "mcp")),
                    content=text,
                    metadata={"query": query, "retrieval_focus": list(retrieval_focus)},
                )
            )
        return observations
