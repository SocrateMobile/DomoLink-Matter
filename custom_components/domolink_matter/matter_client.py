"""Lightweight async WebSocket client for python-matter-server (v2.0)."""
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
                first = await asyncio.wait_for(ws.receive(), timeout=timeout)
                if first.type != aiohttp.WSMsgType.TEXT:
                    raise MatterClientError(f"Unexpected Matter Server hello: {first.type}")
                server_info = json.loads(first.data)

                payload: dict[str, Any] = {"message_id": msg_id, "command": command}
                if args:
                    payload["args"] = args
                await ws.send_json(payload)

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
            {"node_id": int(node_id), "attempts": max(1, min(10, int(attempts)))},
            timeout=25.0,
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

    async def async_set_on_off(
        self, node_id: int, endpoint_id: int = 1, action: str = "Toggle"
    ) -> None:
        """Send Matter OnOff cluster (6) command directly (On / Off / Toggle)."""
        cmd = action if action in ("On", "Off", "Toggle") else "Toggle"
        await self._call(
            "device_command",
            {
                "node_id": int(node_id),
                "endpoint_id": int(endpoint_id),
                "cluster_id": 6,
                "command_name": cmd,
                "payload": {},
            },
            timeout=15.0,
        )

    async def async_open_commissioning_window(
        self, node_id: int, timeout_s: int = 300
    ) -> dict[str, Any]:
        """Open a Multi-Admin commissioning window and return manual/QR pairing codes."""
        _, res = await self._call(
            "open_commissioning_window",
            {
                "node_id": int(node_id),
                "timeout": max(180, min(900, int(timeout_s))),
            },
            timeout=20.0,
        )
        return res if isinstance(res, dict) else {"raw": res}

    async def async_remove_fabric(self, node_id: int, fabric_index: int) -> None:
        """Remove a specific Matter fabric index from a node (Cluster 0/62 RemoveFabric)."""
        await self._call(
            "device_command",
            {
                "node_id": int(node_id),
                "endpoint_id": 0,
                "cluster_id": 62,
                "command_name": "RemoveFabric",
                "payload": {"fabricIndex": int(fabric_index)},
            },
            timeout=15.0,
        )

    async def async_check_node_update(self, node_id: int) -> dict[str, Any] | None:
        """Check if an OTA firmware update is available for a Matter node."""
        _, res = await self._call(
            "check_node_update",
            {"node_id": int(node_id)},
            timeout=20.0,
        )
        return res if isinstance(res, dict) else None

    async def async_update_node(self, node_id: int, software_version: int | str) -> Any:
        """Trigger a Matter OTA firmware update on a node."""
        _, res = await self._call(
            "update_node",
            {
                "node_id": int(node_id),
                "software_version": software_version,
            },
            timeout=30.0,
        )
        return res
