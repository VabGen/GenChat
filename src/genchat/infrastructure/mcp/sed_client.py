# src/genchat/infrastructure/mcp/sed_client.py

import logging
from datetime import timedelta

import httpx
from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from mcp.shared.exceptions import McpError

from genchat.domain import AccessContext
from genchat.infrastructure.auth import SedAuthService

logger = logging.getLogger(__name__)


class SedMcpToolkitProvider:
    """Провайдер инструментов MCP-сервера СЭД (транспорт Streamable HTTP)."""

    def __init__(
        self,
        *,
        mcp_url: str,
        enabled: bool = True,
        timeout_sec: float = 15.0,
        auth_service: SedAuthService | None = None,
    ) -> None:
        raw_url = mcp_url.strip().rstrip("/")
        if raw_url and not raw_url.endswith("/mcp"):
            raw_url = f"{raw_url}/mcp"
        self._mcp_url = raw_url
        self._enabled = enabled and bool(self._mcp_url)
        self._timeout_sec = timeout_sec
        self._auth_service = auth_service

    @property
    def is_enabled(self) -> bool:
        return self._enabled

    async def get_tools_for_user(
        self,
        access: AccessContext | None = None,
        session_cookie: str | None = None,
    ) -> list[BaseTool]:
        """Загружает инструменты MCP-сервера СЭД с пробросом ACL и Bearer-токена."""
        if not self._enabled:
            return []

        headers: dict[str, str] = {}
        if access is not None:
            headers["X-User-Id"] = access.user_id
            if access.department_ids:
                headers["X-Department-Ids"] = ",".join(access.department_ids)
            if access.roles:
                headers["X-User-Roles"] = ",".join(access.roles)

        if self._auth_service is not None and session_cookie:
            session = await self._auth_service.get_valid_session(session_cookie)
            if session is not None and session.access_token:
                headers["Authorization"] = f"Bearer {session.access_token}"

        client = MultiServerMCPClient(
            {
                "sed": {
                    "transport": "streamable_http",
                    "url": self._mcp_url,
                    "headers": headers,
                    "timeout": timedelta(seconds=self._timeout_sec),
                }
            }
        )

        try:
            tools = await client.get_tools()
            logger.debug(
                "Загружено %d MCP-инструментов СЭД (%s): %s",
                len(tools),
                self._mcp_url,
                [t.name for t in tools],
            )
            return tools
        except* (httpx.HTTPError, McpError, OSError, TimeoutError) as exc_group:
            logger.warning(
                "MCP-сервер СЭД (%s) недоступен, продолжаем без инструментов СЭД: %s",
                self._mcp_url,
                exc_group.exceptions[0],
            )

        return []
