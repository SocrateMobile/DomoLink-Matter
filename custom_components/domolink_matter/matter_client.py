"""Lightweight async WebSocket client for python-matter-server."""
from __future__ import annotations

import asyncio
import json
from typing import Any
import uuid

import aiohttp


class MatterClientError(Exception):
    """Error communicating with python-matter-server."""


class MatterServerClient:
    """Stateless-per-call WebSocket client for Home Assistant's Matter Server."""

    def __init__(self, session: aiohttp.ClientSession, ws_url: str) -> None:
        self._session = session
        self.ws_url = ws_url.strip()

    async def _call(
        self,
        command: str,
        args: dict[str, Any] | None = None,
        timeout: float = 12.0,
    ) -> tuple[dict[str, Any], Any]:
        """Open a short-lived WS connection, read ServerInfo, execute one command, and close."""
        msg_id = uuid.uuid4().hex[:10]
        try:
            async with self._session.ws_connect(
                self.ws_url,
                timeout=aiohttp.ClientTimeout(total=timeout),
                heartbeat=20.0,
            ) as ws:
                # 1. ServerInfo hello message
                first = await asyncio.wait_for(ws.receive(), timeout=timeout)
                if first.type != aiohttp.WSMsgType.TEXT:
                    raise MatterClientError(f"Unexpected Matter Server hello: {first.type}")
                server_info = json.loads(first.data)

                # 2. Send command
                payload: dict[str, Any] = {"message_id": msg_id, "command": command}
                if args:
                    payload["args"] = args
                await ws.send_json(payload)

                # 3. Wait for matching response
                while True:
                    reply = await asyncio.wait_for(ws.receive(), timeout=timeout)
                    if reply.type == aiohttp.WSMsgType.TEXT:
                        data = json.loads(reply.data)
                        if data.get("message_id") == msg_id:
                            if "error_code" in data:
                                raise MatterClientError(
                                    f"Matter Server error {data.get('error_code')}: {data.get('details', '')}"
                                )
                            return server_info, data.get("result")
                    elif reply.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                        raise MatterClientError("Matter Server WebSocket closed unexpectedly")
        except MatterClientError:
            raise
        except Exception as err:
            raise MatterClientError(f"Cannot reach Matter Server ({self.ws_url}): {err}") from err

    async def async_fetch_nodes(self) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Fetch ServerInfo and full list of commissioned Matter nodes."""
        info, result = await self._call("get_nodes", timeout=15.0)
        nodes = result if isinstance(result, list) else []
        return info, nodes

    async def async_interview_node(self, node_id: int) -> None:
        await self._call("interview_node", {"node_id": int(node_id)}, timeout=20.0)

    async def async_ping_node(self, node_id: int, attempts: int = 1) -> Any:
        _, res = await self._call(
            "ping_node",
            {"node_id": int(node_id), "attempts": int(attempts)},
            timeout=20.0,
        )
        return res

    async def async_remove_node(self, node_id: int) -> None:
        await self._call("remove_node", {"node_id": int(node_id)}, timeout=15.0)

    async def async_identify_node(
        self, node_id: int, endpoint_id: int = 1, identify_time: int = 10
    ) -> None:
        """Send Matter Identify cluster (3) command to flash the device LED."""
        await self._call(
            "device_command",
            {
                "node_id": int(node_id),
                "endpoint_id": int(endpoint_id),
                "cluster_id": 3,
                "command_name": "Identify",
                "payload": {"identifyTime": int(identify_time)},
            },
            timeout=15.0,
        )
