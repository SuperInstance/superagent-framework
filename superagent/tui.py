"""
TUI Components
===============

Minimal Terminal User Interface components using the `rich` library.
Provides status panels, progress displays, interactive prompts,
log viewers, and task board viewers for CLI agents.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Union

from superagent.core import get_logger


# ──────────────────────────────────────────────
# Rich Imports (with fallback)
# ──────────────────────────────────────────────

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn
    from rich.table import Table
    from rich.text import Text
    from rich.tree import Tree
    from rich.prompt import Prompt, Confirm
    from rich.logging import RichHandler
    from rich.markdown import Markdown
    from rich.layout import Layout
    from rich.columns import Columns
    from rich import box

    HAS_RICH = True
except ImportError:
    HAS_RICH = False


# ──────────────────────────────────────────────
# Console Wrapper
# ──────────────────────────────────────────────

class TUI:
    """Thin wrapper around Rich Console for consistent output."""

    def __init__(self, theme: str = "dark"):
        self._logger = get_logger("tui")
        if HAS_RICH:
            self.console = Console(theme=theme)
        else:
            self.console = None
            self._logger.warning("rich library not found; TUI features limited to plain text")

    def print(self, *args, **kwargs) -> None:
        """Print styled output."""
        if self.console:
            self.console.print(*args, **kwargs)
        else:
            # Plain text fallback
            parts = []
            for arg in args:
                if isinstance(arg, str):
                    parts.append(arg)
                else:
                    parts.append(str(arg))
            print(" ".join(parts))

    def print_panel(self, title: str, content: str, style: str = "blue") -> None:
        """Print content in a bordered panel."""
        if self.console:
            self.console.print(Panel(content, title=title, border_style=style))
        else:
            print(f"\n┌─ {title} ─" + "─" * 40)
            for line in content.split("\n"):
                print(f"│ {line}")
            print("└" + "─" * (len(title) + 45) + "\n")

    def print_table(self, title: str, headers: List[str], rows: List[List[str]]) -> None:
        """Print a formatted table."""
        if self.console:
            table = Table(title=title, box=box.ROUNDED)
            for header in headers:
                table.add_column(header)
            for row in rows:
                table.add_row(*row)
            self.console.print(table)
        else:
            # Plain text table
            if headers:
                print(f"\n=== {title} ===")
                col_widths = [max(len(h), max((len(str(r[i])) for r in rows), default=0)) for i, h in enumerate(headers)]
                header_line = " | ".join(h.ljust(w) for h, w in zip(headers, col_widths))
                print(header_line)
                print("-+-".join("-" * w for w in col_widths))
                for row in rows:
                    row_line = " | ".join(str(r).ljust(w) for r, w in zip(row, col_widths))
                    print(row_line)
                print()

    def print_success(self, message: str) -> None:
        """Print a success message."""
        if self.console:
            self.console.print(f"[bold green]✓[/] {message}")
        else:
            print(f"✓ {message}")

    def print_error(self, message: str) -> None:
        """Print an error message."""
        if self.console:
            self.console.print(f"[bold red]✗[/] {message}")
        else:
            print(f"✗ {message}", file=sys.stderr)

    def print_warning(self, message: str) -> None:
        """Print a warning message."""
        if self.console:
            self.console.print(f"[bold yellow]⚠[/] {message}")
        else:
            print(f"⚠ {message}")

    def print_info(self, message: str) -> None:
        """Print an info message."""
        if self.console:
            self.console.print(f"[bold blue]ℹ[/] {message}")
        else:
            print(f"ℹ {message}")

    def prompt(self, question: str, default: str = "") -> str:
        """Ask the user a question and return the answer."""
        if self.console:
            return Prompt.ask(question, default=default)
        else:
            if default:
                answer = input(f"{question} [{default}]: ").strip()
                return answer or default
            return input(f"{question}: ").strip()

    def confirm(self, question: str, default: bool = True) -> bool:
        """Ask a yes/no question."""
        if self.console:
            return Confirm.ask(question, default=default)
        else:
            hint = "Y/n" if default else "y/N"
            answer = input(f"{question} ({hint}): ").strip().lower()
            if not answer:
                return default
            return answer in ("y", "yes")

    def clear(self) -> None:
        """Clear the terminal."""
        if self.console:
            self.console.clear()
        else:
            print("\033[2J\033[H", end="")


# ──────────────────────────────────────────────
# Status Panel
# ──────────────────────────────────────────────

class StatusPanel:
    """Displays agent status information in a panel."""

    def __init__(self, tui: Optional[TUI] = None):
        self.tui = tui or TUI()

    def show_agent_status(self, name: str, state: str, role: str,
                          instance_id: str, capabilities: List[str]) -> None:
        """Display an agent's status."""
        content = (
            f"[bold]Name:[/] {name}\n"
            f"[bold]Role:[/] {role}\n"
            f"[bold]State:[/] {state}\n"
            f"[bold]Instance:[/] {instance_id}\n"
            f"[bold]Capabilities:[/] {', '.join(capabilities) or 'none'}"
        )
        self.tui.print_panel(f"Agent: {name}", content)

    def show_system_status(self, agents: List[Dict[str, Any]], keeper_url: str) -> None:
        """Display overall system status."""
        content = (
            f"[bold]Keeper:[/] {keeper_url}\n"
            f"[bold]Registered Agents:[/] {len(agents)}\n"
        )
        for agent in agents:
            state_color = "green" if agent.get("state") == "ACTIVE" else "yellow"
            content += f"  • [bold]{agent['name']}[/] — [{state_color}]{agent.get('state', 'unknown')}[/]\n"
        self.tui.print_panel("SuperInstance Status", content)


# ──────────────────────────────────────────────
# Progress Display
# ──────────────────────────────────────────────

class ProgressDisplay:
    """Progress display for long-running operations."""

    def __init__(self, tui: Optional[TUI] = None):
        self.tui = tui or TUI()
        self._progress = None

    def __enter__(self) -> "ProgressDisplay":
        if HAS_RICH:
            self._progress = Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
                TimeElapsedColumn(),
                console=self.tui.console,
            )
            self._progress.start()
        return self

    def __exit__(self, *args) -> None:
        if self._progress:
            self._progress.stop()

    def add_task(self, description: str, total: int = 100) -> Any:
        """Add a progress task. Returns task ID."""
        if self._progress:
            return self._progress.add_task(description, total=total)
        return None

    def update(self, task_id: Any, advance: int = 1) -> None:
        """Update a progress task."""
        if self._progress and task_id is not None:
            self._progress.update(task_id, advance=advance)

    def step(self, message: str) -> None:
        """Show a simple step message (non-rich fallback)."""
        if not HAS_RICH or self._progress is None:
            self.tui.print_info(message)

    def spinner(self, message: str) -> None:
        """Show a spinner message."""
        if not HAS_RICH:
            self.tui.print_info(message)


# ──────────────────────────────────────────────
# Log Viewer
# ──────────────────────────────────────────────

class LogViewer:
    """Displays log entries in a formatted way."""

    def __init__(self, tui: Optional[TUI] = None):
        self.tui = tui or TUI()

    def show_entries(self, entries: List[Dict[str, Any]], max_entries: int = 20) -> None:
        """Display log entries in a table."""
        display = entries[-max_entries:]
        if not display:
            self.tui.print_info("No log entries.")
            return

        rows = []
        for entry in display:
            timestamp = entry.get("timestamp", "")[:19]
            level = entry.get("level", "INFO")
            requester = entry.get("requester", "unknown")
            key = entry.get("key", "")
            approved = entry.get("approved", "")
            rows.append([timestamp, level, requester, key, "✓" if approved else "✗"])

        self.tui.print_table("Audit Log", ["Time", "Level", "Requester", "Key", "Approved"], rows)

    def show_journal(self, entries: List[Dict[str, Any]]) -> None:
        """Display journal entries."""
        if not entries:
            self.tui.print_info("No journal entries.")
            return

        for entry in entries:
            self.tui.print_panel(
                f"{entry.get('agent', '')} — {entry.get('category', '')}",
                entry.get("content", ""),
                style="dim",
            )


# ──────────────────────────────────────────────
# Task Board Viewer
# ──────────────────────────────────────────────

class TaskBoardViewer:
    """Displays the task board in a formatted way."""

    def __init__(self, tui: Optional[TUI] = None):
        self.tui = tui or TUI()

    def show_board(self, tasks: List[Dict[str, Any]]) -> None:
        """Display all tasks grouped by status."""
        from collections import defaultdict
        groups: Dict[str, List[Dict]] = defaultdict(list)
        for task in tasks:
            groups[task.get("status", "OPEN")].append(task)

        for status_name in ("OPEN", "IN_PROGRESS", "REVIEW", "DONE", "BLOCKED"):
            group = groups.get(status_name, [])
            if not group:
                continue

            rows = []
            for task in sorted(group, key=lambda t: t.get("priority", "MEDIUM")):
                assignee = task.get("assignee", "—")
                priority = task.get("priority", "MED")
                rows.append([task.get("id", ""), task.get("title", "")[:40], priority, assignee])

            self.tui.print_table(f"Status: {status_name}", ["ID", "Title", "Priority", "Assignee"], rows)

    def show_task_detail(self, task: Dict[str, Any]) -> None:
        """Show detailed information about a single task."""
        content = (
            f"[bold]Title:[/] {task.get('title', '')}\n"
            f"[bold]Status:[/] {task.get('status', '')}\n"
            f"[bold]Priority:[/] {task.get('priority', '')}\n"
            f"[bold]Assignee:[/] {task.get('assignee', 'unassigned')}\n"
            f"[bold]Requested By:[/] {task.get('requested_by', '')}\n"
            f"[bold]Created:[/] {task.get('created_at', '')[:19]}\n"
            f"[bold]Capabilities:[/] {', '.join(task.get('required_capabilities', []))}\n"
            f"\n{task.get('description', '')}"
        )
        self.tui.print_panel(f"Task: {task.get('id', '')}", content)

    def show_summary(self, board_data: Dict[str, Any]) -> None:
        """Show a summary of the task board."""
        rows = [
            ["Open", str(board_data.get("open", 0))],
            ["In Progress", str(board_data.get("in_progress", 0))],
            ["Done", str(board_data.get("done", 0))],
            ["Total", str(board_data.get("total_tasks", 0))],
        ]
        self.tui.print_table("Task Board Summary", ["Status", "Count"], rows)


# ──────────────────────────────────────────────
# ASCII Art
# ──────────────────────────────────────────────

BANNER = r"""
██████╗ ███████╗ ██████╗ ██████╗ ███╗   ██╗
██╔══██╗██╔════╝██╔════╝██╔═══██╗████╗  ██║
██████╔╝█████╗  ██║     ██║   ██║██╔██╗ ██║
██╔═══╝ ██╔══╝  ██║     ██║   ██║██║╚██╗██║
██║     ███████╗╚██████╗╚██████╔╝██║ ╚████║
╚═╝     ╚══════╝ ╚═════╝ ╚═════╝ ╚═╝  ╚═══╝

     Agent Framework v{version}
"""

def show_banner(tui: Optional[TUI] = None, version: str = "0.1.0") -> None:
    """Display the SuperInstance banner."""
    t = tui or TUI()
    if HAS_RICH:
        t.console.print(BANNER.format(version=version), style="bold cyan")
    else:
        print(BANNER.format(version=version))
