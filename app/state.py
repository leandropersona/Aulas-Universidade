"""In-memory presentation state and WebSocket connection manager."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any
from fastapi import WebSocket


@dataclass
class PresentationState:
    """Only the slide number/version need to be shared by all participants."""
    page: int = 1
    version: int = 0
    has_pdf: bool = False


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[WebSocket, str] = {}
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, role: str) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[websocket] = role

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.pop(websocket, None)

    async def broadcast(self, message: dict[str, Any]) -> None:
        """Send to everyone; remove sockets that disappeared meanwhile."""
        async with self._lock:
            connections = list(self._connections)
        failed: list[WebSocket] = []
        for connection in connections:
            try:
                await connection.send_json(message)
            except Exception:  # websocket already closed or network dropped
                failed.append(connection)
        if failed:
            async with self._lock:
                for connection in failed:
                    self._connections.pop(connection, None)

    async def students_count(self) -> int:
        async with self._lock:
            return sum(role == "student" for role in self._connections.values())
