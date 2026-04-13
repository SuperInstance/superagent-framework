"""
Oracle Agent
=============

The Oracle is the fleet coordination agent. It manages:
- Task board (TASKBOARD.md in the workshop)
- Fleet discovery — finding and registering agents
- Task dispatch — assigning work to specialized agents
- Priority management
- Agent capability matching

The Oracle watches the task board and dispatches work to the
most appropriate agent based on capabilities, availability, and priority.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from superagent.core import (
    Agent,
    AgentConfig,
    AgentState,
    get_logger,
    setup_logging,
)
from superagent.bus import Message, MessageType


# ──────────────────────────────────────────────
# Task Priority
# ──────────────────────────────────────────────

class Priority(Enum):
    """Task priority levels."""
    CRITICAL = 1
    HIGH = 2
    MEDIUM = 3
    LOW = 4
    BACKLOG = 5

    @classmethod
    def from_str(cls, s: str) -> "Priority":
        mapping = {
            "critical": cls.CRITICAL,
            "high": cls.HIGH,
            "medium": cls.MEDIUM,
            "low": cls.LOW,
            "backlog": cls.BACKLOG,
        }
        return mapping.get(s.lower(), cls.MEDIUM)


# ──────────────────────────────────────────────
# Task Status
# ──────────────────────────────────────────────

class TaskStatus(Enum):
    """Task lifecycle status."""
    OPEN = auto()
    IN_PROGRESS = auto()
    BLOCKED = auto()
    REVIEW = auto()
    DONE = auto()
    CANCELLED = auto()


# ──────────────────────────────────────────────
# Task
# ──────────────────────────────────────────────

@dataclass
class Task:
    """A unit of work in the task board."""
    id: str
    title: str
    description: str = ""
    priority: Priority = Priority.MEDIUM
    status: TaskStatus = TaskStatus.OPEN
    assignee: Optional[str] = None
    requested_by: str = ""
    required_capabilities: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    completed_at: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    subtasks: List[str] = field(default_factory=list)
    parent_task: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "priority": self.priority.name,
            "status": self.status.name,
            "assignee": self.assignee,
            "requested_by": self.requested_by,
            "required_capabilities": self.required_capabilities,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at,
            "tags": self.tags,
            "subtasks": self.subtasks,
            "parent_task": self.parent_task,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Task":
        return cls(
            id=data["id"],
            title=data["title"],
            description=data.get("description", ""),
            priority=Priority.from_str(data.get("priority", "medium")),
            status=TaskStatus[data.get("status", "OPEN")],
            assignee=data.get("assignee"),
            requested_by=data.get("requested_by", ""),
            required_capabilities=data.get("required_capabilities", []),
            created_at=data.get("created_at", datetime.now(timezone.utc).isoformat()),
            updated_at=data.get("updated_at", datetime.now(timezone.utc).isoformat()),
            completed_at=data.get("completed_at"),
            tags=data.get("tags", []),
            subtasks=data.get("subtasks", []),
            parent_task=data.get("parent_task"),
            metadata=data.get("metadata", {}),
        )

    def update_timestamp(self) -> None:
        self.updated_at = datetime.now(timezone.utc).isoformat()


# ──────────────────────────────────────────────
# Task Board
# ──────────────────────────────────────────────

class TaskBoard:
    """Manages the task board — the central work tracking system.

    The task board is stored in TASKBOARD.md in the workshop for
    human readability and git-tracked persistence.
    """

    def __init__(self, workshop_path: str):
        self.workshop_path = Path(workshop_path).resolve()
        self.board_path = self.workshop_path / "TASKBOARD.md"
        self._tasks: Dict[str, Task] = {}
        self._logger = get_logger("oracle.board")
        self._load()

    def _load(self) -> None:
        """Load tasks from TASKBOARD.md."""
        if not self.board_path.exists():
            self._logger.info("No TASKBOARD.md found at %s", self.board_path)
            return
        try:
            content = self.board_path.read_text(encoding="utf-8")
            # Parse tasks embedded as JSON in HTML comments
            json_match = re.search(r"<!--\s*TASKS_START\s*-->(.+?)<!--\s*TASKS_END\s*-->", content, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group(1).strip())
                for task_id, task_data in data.items():
                    self._tasks[task_id] = Task.from_dict(task_data)
                self._logger.info("Loaded %d tasks from board", len(self._tasks))
        except Exception as exc:
            self._logger.error("Failed to load task board: %s", exc)

    def _save(self) -> None:
        """Save tasks to TASKBOARD.md in a human-readable format."""
        self.board_path.parent.mkdir(parents=True, exist_ok=True)

        # Generate human-readable markdown
        lines = [
            "# Task Board",
            "",
            f"Last updated: {datetime.now(timezone.utc).isoformat()}",
            f"Total tasks: {len(self._tasks)}",
            "",
        ]

        # Summary by status
        status_counts: Dict[str, int] = {}
        for task in self._tasks.values():
            status_counts[task.status.name] = status_counts.get(task.status.name, 0) + 1
        lines.append("## Summary")
        lines.append("")
        lines.append(f"| Status | Count |")
        lines.append(f"|--------|-------|")
        for status, count in sorted(status_counts.items()):
            lines.append(f"| {status} | {count} |")
        lines.append("")

        # Tasks by priority
        for priority in Priority:
            tasks = [t for t in self._tasks.values() if t.priority == priority and t.status != TaskStatus.DONE]
            if not tasks:
                continue
            lines.append(f"## {priority.name}")
            lines.append("")
            for task in sorted(tasks, key=lambda t: t.created_at):
                assignee = task.assignee or "unassigned"
                lines.append(f"- [{task.id}] **{task.title}** ({assignee}) — {task.description[:80]}")
            lines.append("")

        # Completed tasks
        done = [t for t in self._tasks.values() if t.status == TaskStatus.DONE]
        if done:
            lines.append("## Completed")
            lines.append("")
            for task in sorted(done, key=lambda t: t.completed_at or "", reverse=True)[:20]:
                lines.append(f"- ~~[{task.id}] {task.title}~~")
            lines.append("")

        # Embed JSON for machine parsing
        tasks_json = {t.id: t.to_dict() for t in self._tasks.values()}
        lines.append("<!-- TASKS_START -->")
        lines.append(json.dumps(tasks_json, indent=2))
        lines.append("<!-- TASKS_END -->")

        self.board_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self._logger.debug("Task board saved: %d tasks", len(self._tasks))

    def add_task(self, title: str, description: str = "",
                 priority: Priority = Priority.MEDIUM,
                 requested_by: str = "",
                 required_capabilities: Optional[List[str]] = None,
                 tags: Optional[List[str]] = None) -> Task:
        """Add a new task to the board."""
        task_id = f"TASK-{len(self._tasks) + 1:03d}"
        task = Task(
            id=task_id,
            title=title,
            description=description,
            priority=priority,
            requested_by=requested_by,
            required_capabilities=required_capabilities or [],
            tags=tags or [],
        )
        self._tasks[task_id] = task
        self._save()
        self._logger.info("Task added: %s — %s", task_id, title)
        return task

    def get_task(self, task_id: str) -> Optional[Task]:
        """Get a task by ID."""
        return self._tasks.get(task_id)

    def update_task(self, task_id: str, **kwargs: Any) -> Optional[Task]:
        """Update task fields."""
        task = self._tasks.get(task_id)
        if task is None:
            return None
        for key, value in kwargs.items():
            if hasattr(task, key):
                setattr(task, key, value)
        task.update_timestamp()
        if kwargs.get("status") == TaskStatus.DONE:
            task.completed_at = datetime.now(timezone.utc).isoformat()
        self._save()
        return task

    def remove_task(self, task_id: str) -> bool:
        """Remove a task from the board."""
        if task_id in self._tasks:
            del self._tasks[task_id]
            self._save()
            return True
        return False

    def list_tasks(
        self,
        status: Optional[TaskStatus] = None,
        priority: Optional[Priority] = None,
        assignee: Optional[str] = None,
    ) -> List[Task]:
        """List tasks with optional filtering."""
        tasks = list(self._tasks.values())
        if status:
            tasks = [t for t in tasks if t.status == status]
        if priority:
            tasks = [t for t in tasks if t.priority == priority]
        if assignee:
            tasks = [t for t in tasks if t.assignee == assignee]
        return sorted(tasks, key=lambda t: (t.priority.value, t.created_at))

    def next_dispatchable(self) -> List[Task]:
        """Get tasks ready for dispatch (OPEN, not assigned)."""
        return [
            t for t in self._tasks.values()
            if t.status == TaskStatus.OPEN and t.assignee is None
        ]


# ──────────────────────────────────────────────
# Fleet Discovery
# ──────────────────────────────────────────────

@dataclass
class FleetAgent:
    """An agent discovered in the fleet."""
    name: str
    role: str
    capabilities: List[str]
    state: str
    last_seen: str


class FleetDiscovery:
    """Discovers and tracks agents in the SuperInstance fleet."""

    def __init__(self, bus: Optional[Any] = None):
        self._agents: Dict[str, FleetAgent] = {}
        self._bus = bus
        self._logger = get_logger("oracle.discovery")

    def discover_local(self) -> List[FleetAgent]:
        """Discover agents via the message bus (local)."""
        if self._bus is None:
            return []
        agents = []
        for name in self._bus.list_registered():
            self._agents[name] = FleetAgent(
                name=name,
                role="unknown",
                capabilities=[],
                state="active",
                last_seen=datetime.now(timezone.utc).isoformat(),
            )
            agents.append(self._agents[name])
        return agents

    def register_agent(self, name: str, role: str, capabilities: List[str]) -> None:
        """Register a discovered agent."""
        self._agents[name] = FleetAgent(
            name=name,
            role=role,
            capabilities=capabilities,
            state="active",
            last_seen=datetime.now(timezone.utc).isoformat(),
        )
        self._logger.info("Discovered agent: %s (%s) — %s", name, role, capabilities)

    def find_best_match(self, required_capabilities: List[str]) -> Optional[FleetAgent]:
        """Find the best agent for a set of required capabilities.

        Scoring: number of matching capabilities, with active agents preferred.
        """
        best_agent = None
        best_score = 0
        for agent in self._agents.values():
            if agent.state != "active":
                continue
            score = sum(1 for cap in required_capabilities if cap in agent.capabilities)
            if score > best_score:
                best_score = score
                best_agent = agent
        return best_agent

    def list_fleet(self) -> List[Dict[str, Any]]:
        """List all discovered agents."""
        return [
            {"name": a.name, "role": a.role, "capabilities": a.capabilities, "state": a.state}
            for a in self._agents.values()
        ]


# ──────────────────────────────────────────────
# Oracle Agent
# ──────────────────────────────────────────────

class OracleAgent(Agent):
    """The Oracle Agent — fleet coordination and task dispatch.

    The Oracle manages the task board, discovers capable agents,
    and dispatches work to the right agent at the right time.
    """

    def __init__(self, config: AgentConfig):
        super().__init__(config)
        self.config.name = self.config.name or "oracle"
        self._board: Optional[TaskBoard] = None
        self._discovery: Optional[FleetDiscovery] = None
        self._dispatch_count = 0

    def initialize(self) -> None:
        """Initialize the oracle."""
        super().initialize()
        self._board = TaskBoard(self.config.repo_path)
        self._discovery = FleetDiscovery(self._bus)
        self.state = AgentState.ONBOARDED
        self._logger.info(
            "Oracle initialized with %d tasks",
            len(self._board.list_tasks()),
        )

    def run(self) -> None:
        """Main run loop — periodic board check and dispatch."""
        self._logger.info("Oracle active. Monitoring task board...")
        while self.state == AgentState.ACTIVE:
            self._check_and_dispatch()
            import time
            time.sleep(30)  # Check every 30 seconds

    def _check_and_dispatch(self) -> None:
        """Check for dispatchable tasks and assign them."""
        if self._board is None or self._discovery is None:
            return
        tasks = self._board.next_dispatchable()
        for task in tasks:
            self._logger.info("Dispatching task: %s — %s", task.id, task.title)
            agent = self._discovery.find_best_match(task.required_capabilities)
            if agent:
                self._dispatch_task(task, agent.name)
            else:
                self._logger.warning(
                    "No suitable agent found for %s (needs: %s)",
                    task.id, task.required_capabilities,
                )

    def _dispatch_task(self, task: Task, agent_name: str) -> None:
        """Dispatch a task to an agent."""
        self.send_message(agent_name, MessageType.TASK.name, {
            "task_id": task.id,
            "title": task.title,
            "description": task.description,
            "priority": task.priority.name,
            "required_capabilities": task.required_capabilities,
        })
        self._board.update_task(task.id, status=TaskStatus.IN_PROGRESS, assignee=agent_name)
        self._dispatch_count += 1
        self._logger.info("Dispatched %s to %s", task.id, agent_name)

    # ── Public API ──────────────────────────

    def show_board(self) -> Dict[str, Any]:
        """Get the current task board state."""
        if self._board is None:
            return {"error": "Board not initialized"}
        tasks = self._board.list_tasks()
        return {
            "total_tasks": len(tasks),
            "open": len([t for t in tasks if t.status == TaskStatus.OPEN]),
            "in_progress": len([t for t in tasks if t.status == TaskStatus.IN_PROGRESS]),
            "done": len([t for t in tasks if t.status == TaskStatus.DONE]),
            "tasks": [t.to_dict() for t in tasks],
        }

    def add_task(
        self, title: str, description: str = "",
        priority: str = "medium", requested_by: str = "",
        capabilities: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Add a new task to the board."""
        if self._board is None:
            return {"error": "Board not initialized"}
        task = self._board.add_task(
            title=title,
            description=description,
            priority=Priority.from_str(priority),
            requested_by=requested_by,
            required_capabilities=capabilities,
        )
        return {"status": "created", "task": task.to_dict()}

    def dispatch(self, task_id: str, agent_name: Optional[str] = None) -> Dict[str, Any]:
        """Manually dispatch a task to an agent."""
        if self._board is None:
            return {"error": "Board not initialized"}
        task = self._board.get_task(task_id)
        if task is None:
            return {"error": f"Task {task_id} not found"}
        if task.status != TaskStatus.OPEN:
            return {"error": f"Task {task_id} is not open (status: {task.status.name})"}

        target = agent_name
        if target is None and self._discovery:
            agent = self._discovery.find_best_match(task.required_capabilities)
            target = agent.name if agent else None

        if target is None:
            return {"error": f"No suitable agent found for task {task_id}"}

        self._dispatch_task(task, target)
        return {"status": "dispatched", "task_id": task_id, "assignee": target}

    def discover(self) -> Dict[str, Any]:
        """Discover agents in the fleet."""
        if self._discovery is None:
            return {"error": "Discovery not initialized"}
        if self._bus:
            self._discovery.discover_local()
        return {"agents": self._discovery.list_fleet()}

    def status(self) -> Dict[str, Any]:
        """Get oracle status."""
        return {
            "name": self.config.name,
            "state": str(self.state),
            "dispatch_count": self._dispatch_count,
            "board_path": str(self._board.board_path) if self._board else None,
            "fleet_size": len(self._discovery._agents) if self._discovery else 0,
        }

    # ── Message Handling ────────────────────

    def on_message(self, msg: Dict[str, Any]) -> None:
        """Handle incoming messages."""
        super().on_message(msg)
        msg_type = msg.get("type", "")
        payload = msg.get("payload", {})
        sender = msg.get("sender", "unknown")

        if msg_type == MessageType.REGISTER.name:
            self._discovery.register_agent(
                name=payload.get("name", sender),
                role=payload.get("role", ""),
                capabilities=payload.get("capabilities", []),
            )
        elif msg_type == MessageType.RESPONSE.name:
            # Handle task completion responses
            result = payload.get("result", {})
            if result.get("task") == "done":
                task_id = payload.get("task_id")
                if task_id and self._board:
                    self._board.update_task(task_id, status=TaskStatus.DONE)
                    self._logger.info("Task %s completed by %s", task_id, sender)
        elif msg_type == MessageType.STATUS.name:
            # Update agent state in discovery
            agent_state = payload.get("state", "active")
            if self._discovery and sender in self._discovery._agents:
                self._discovery._agents[sender].state = agent_state
                self._discovery._agents[sender].last_seen = datetime.now(timezone.utc).isoformat()
