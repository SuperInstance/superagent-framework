"""
Message Bus
============

In-process and TCP message bus for agent-to-agent communication
within the SuperInstance. Provides message types, routing,
topic pub/sub, and persistence.
"""

from __future__ import annotations

import json
import logging
import os
import socket
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

from superagent.core import get_logger


# ──────────────────────────────────────────────
# Message Types
# ──────────────────────────────────────────────

class MessageType(Enum):
    """Standard message types for inter-agent communication."""
    TASK = auto()       # Work assignment
    STATUS = auto()     # Status update
    QUERY = auto()      # Question / information request
    RESPONSE = auto()   # Reply to a query
    ALERT = auto()      # Important notification
    HEARTBEAT = auto()  # Liveness ping
    REGISTER = auto()   # Agent registration
    DISCOVERY = auto()  # Fleet discovery request
    SECRET_REQ = auto() # Secret access request
    ONBOARD = auto()    # Onboarding handshake
    RETIRE = auto()     # Agent shutdown notification


@dataclass
class Message:
    """A structured message on the bus.

    Attributes:
        sender: Name of the sending agent.
        target: Name of the target agent, or '*' for broadcast.
        msg_type: MessageType enum value.
        payload: Arbitrary message content.
        topic: Optional topic string for pub/sub routing.
        msg_id: Unique message identifier.
        timestamp: ISO 8601 timestamp of creation.
        in_reply_to: If this is a reply, the original message ID.
        ttl: Time-to-live in seconds (0 = no expiry).
    """
    sender: str
    target: str = "*"
    msg_type: MessageType = MessageType.STATUS
    payload: Dict[str, Any] = field(default_factory=dict)
    topic: Optional[str] = None
    msg_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    in_reply_to: Optional[str] = None
    ttl: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to a plain dictionary for transport."""
        return {
            "id": self.msg_id,
            "sender": self.sender,
            "target": self.target,
            "type": self.msg_type.name,
            "payload": self.payload,
            "topic": self.topic,
            "timestamp": self.timestamp,
            "in_reply_to": self.in_reply_to,
            "ttl": self.ttl,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Message":
        """Deserialize from a plain dictionary."""
        return cls(
            sender=data["sender"],
            target=data.get("target", "*"),
            msg_type=MessageType[data.get("type", "STATUS")],
            payload=data.get("payload", {}),
            topic=data.get("topic"),
            msg_id=data.get("id", str(uuid.uuid4())),
            timestamp=data.get("timestamp", datetime.now(timezone.utc).isoformat()),
            in_reply_to=data.get("in_reply_to"),
            ttl=data.get("ttl", 0),
        )

    def to_json(self) -> str:
        """Serialize to JSON string."""
        return json.dumps(self.to_dict())

    @classmethod
    def from_json(cls, raw: str) -> "Message":
        """Deserialize from JSON string."""
        return cls.from_dict(json.loads(raw))


@dataclass
class BusMessage:
    """A message that has been processed by the bus with metadata."""
    message: Message
    delivered: bool = False
    delivery_time: Optional[str] = None
    error: Optional[str] = None

    @classmethod
    def delivered_msg(cls, msg: Message) -> "BusMessage":
        return cls(message=msg, delivered=True, delivery_time=datetime.now(timezone.utc).isoformat())

    @classmethod
    def failed_msg(cls, msg: Message, error: str) -> "BusMessage":
        return cls(message=msg, delivered=False, error=error)


# ──────────────────────────────────────────────
# In-Process Bus
# ──────────────────────────────────────────────

class InProcessBus:
    """In-process message bus with direct agent routing and topic pub/sub.

    Thread-safe for use with multi-threaded agent implementations.
    """

    def __init__(self, persist_path: Optional[str] = None):
        self._handlers: Dict[str, Callable[[Message], BusMessage]] = {}
        self._subscribers: Dict[str, List[Callable[[Message], None]]] = {}
        self._lock = threading.RLock()
        self._history: List[BusMessage] = []
        self._persist_path = persist_path
        self._logger = get_logger("bus.inproc")
        self._max_history = 1000

    def register_handler(self, agent_name: str, handler: Callable[[Message], BusMessage]) -> None:
        """Register a message handler for an agent."""
        with self._lock:
            self._handlers[agent_name] = handler
            self._logger.debug("Handler registered: %s", agent_name)

    def unregister_handler(self, agent_name: str) -> None:
        """Unregister a message handler."""
        with self._lock:
            self._handlers.pop(agent_name, None)

    def send(self, message: Message) -> BusMessage:
        """Send a direct message to a target agent.

        Args:
            message: The Message to deliver.

        Returns:
            BusMessage with delivery status.
        """
        if message.target == "*":
            return self._broadcast(message)

        with self._lock:
            handler = self._handlers.get(message.target)
            if handler is None:
                bm = BusMessage.failed_msg(message, f"Agent '{message.target}' not registered")
                self._record(bm)
                return bm

        try:
            result = handler(message)
            bm = BusMessage.delivered_msg(message)
            self._record(bm)
            return bm
        except Exception as exc:
            bm = BusMessage.failed_msg(message, str(exc))
            self._record(bm)
            return bm

    def _broadcast(self, message: Message) -> BusMessage:
        """Broadcast to all registered handlers."""
        with self._lock:
            handlers = list(self._handlers.values())
        errors = []
        for handler in handlers:
            try:
                handler(message)
            except Exception as exc:
                errors.append(str(exc))
        bm = BusMessage(
            message=message,
            delivered=len(errors) < len(handlers),
            error=f"{len(errors)} failures" if errors else None,
        )
        self._record(bm)
        return bm

    def subscribe(self, topic: str, callback: Callable[[Message], None]) -> None:
        """Subscribe to a topic."""
        with self._lock:
            if topic not in self._subscribers:
                self._subscribers[topic] = []
            self._subscribers[topic].append(callback)

    def unsubscribe(self, topic: str, callback: Callable[[Message], None]) -> None:
        """Remove a topic subscription."""
        with self._lock:
            subs = self._subscribers.get(topic, [])
            if callback in subs:
                subs.remove(callback)

    def publish(self, topic: str, message: Message) -> int:
        """Publish a message to a topic. Returns subscriber count."""
        with self._lock:
            subs = list(self._subscribers.get(topic, []))
        for cb in subs:
            try:
                cb(message)
            except Exception as exc:
                self._logger.error("Topic subscriber error on %s: %s", topic, exc)
        self._record(BusMessage.delivered_msg(message))
        return len(subs)

    def list_registered(self) -> List[str]:
        """List registered agent handler names."""
        with self._lock:
            return list(self._handlers.keys())

    def get_history(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Return recent delivery history."""
        with self._lock:
            recent = self._history[-limit:]
        return [bm.message.to_dict() | {"delivered": bm.delivered} for bm in recent]

    def _record(self, bm: BusMessage) -> None:
        """Record a message to history and optionally persist."""
        with self._lock:
            self._history.append(bm)
            if len(self._history) > self._max_history:
                self._history = self._history[-self._max_history:]
        if self._persist_path:
            try:
                path = Path(self._persist_path)
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="utf-8") as fh:
                    fh.write(bm.message.to_json() + "\n")
            except Exception as exc:
                self._logger.error("Persistence error: %s", exc)


# ──────────────────────────────────────────────
# TCP Bus (Cross-Machine)
# ──────────────────────────────────────────────

class TCPBusServer:
    """Simple TCP socket server for cross-machine agent communication.

    Messages are newline-delimited JSON. Each connection handles
    one message at a time.
    """

    def __init__(self, host: str = "localhost", port: int = 7743, inproc_bus: Optional[InProcessBus] = None):
        self.host = host
        self.port = port
        self._inproc = inproc_bus or InProcessBus()
        self._server_socket: Optional[socket.socket] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._logger = get_logger("bus.tcp.server")

    def start(self) -> None:
        """Start the TCP bus server in a background thread."""
        self._server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server_socket.bind((self.host, self.port))
        self._server_socket.listen(16)
        self._server_socket.settimeout(1.0)
        self._running = True
        self._thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._thread.start()
        self._logger.info("TCP bus server listening on %s:%d", self.host, self.port)

    def stop(self) -> None:
        """Stop the TCP bus server."""
        self._running = False
        if self._server_socket:
            self._server_socket.close()
        if self._thread:
            self._thread.join(timeout=5)
        self._logger.info("TCP bus server stopped")

    def _accept_loop(self) -> None:
        """Accept connections and process messages."""
        while self._running:
            try:
                conn, addr = self._server_socket.accept()
                threading.Thread(
                    target=self._handle_connection,
                    args=(conn, addr),
                    daemon=True,
                ).start()
            except socket.timeout:
                continue
            except OSError:
                break

    def _handle_connection(self, conn: socket.socket, addr: tuple) -> None:
        """Handle a single TCP connection — read one message, respond."""
        try:
            data = b""
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                data += chunk
                if b"\n" in data:
                    break
            if not data.strip():
                conn.close()
                return

            raw = data.split(b"\n", 1)[0].decode("utf-8").strip()
            message = Message.from_json(raw)
            self._logger.debug("TCP message from %s: %s -> %s", addr, message.sender, message.target)

            bm = self._inproc.send(message)
            response = json.dumps({"delivered": bm.delivered, "error": bm.error})
            conn.sendall((response + "\n").encode("utf-8"))
        except Exception as exc:
            self._logger.error("TCP connection error from %s: %s", addr, exc)
        finally:
            conn.close()


class TCPBusClient:
    """TCP client for connecting to a remote TCPBusServer."""

    def __init__(self, host: str = "localhost", port: int = 7743):
        self.host = host
        self.port = port
        self._logger = get_logger("bus.tcp.client")

    def send(self, message: Message) -> Dict[str, Any]:
        """Send a message to the TCP bus server.

        Returns:
            Response dict with 'delivered' and optional 'error'.
        """
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(10)
            sock.connect((self.host, self.port))
            sock.sendall((message.to_json() + "\n").encode("utf-8"))
            response_data = b""
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                response_data += chunk
                if b"\n" in response_data:
                    break
            sock.close()
            raw = response_data.split(b"\n", 1)[0].decode("utf-8").strip()
            return json.loads(raw)
        except Exception as exc:
            self._logger.error("TCP send error: %s", exc)
            return {"delivered": False, "error": str(exc)}
