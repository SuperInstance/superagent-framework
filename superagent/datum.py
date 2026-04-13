"""
Datum Agent
============

The Datum Agent is the research and analysis specialist. It provides:
- Fleet audit capabilities (verify agent health, capabilities, conformance)
- Cross-repo analysis (compare workshops, tools, patterns)
- Conformance testing (ensure agents follow protocols)
- Journal/log management (agent journal in JOURNAL.md)
- Report generation

Datum is the observer and analyst — it doesn't act, it inspects
and reports, helping maintain quality across the SuperInstance.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from superagent.core import (
    Agent,
    AgentConfig,
    AgentState,
    get_logger,
    setup_logging,
)
from superagent.bus import Message, MessageType


# ──────────────────────────────────────────────
# Audit Types
# ──────────────────────────────────────────────

class AuditSeverity(Enum):
    """Severity levels for audit findings."""
    INFO = auto()
    WARNING = auto()
    ERROR = auto()
    CRITICAL = auto()


@dataclass
class AuditFinding:
    """A single finding from an audit."""
    severity: AuditSeverity
    category: str
    agent: str
    message: str
    details: Dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "severity": self.severity.name,
            "category": self.category,
            "agent": self.agent,
            "message": self.message,
            "details": self.details,
            "timestamp": self.timestamp,
        }


class AuditReport:
    """A collection of audit findings with summary statistics."""

    def __init__(self, title: str = "Audit Report"):
        self.title = title
        self.findings: List[AuditFinding] = []
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.completed_at: Optional[str] = None

    def add_finding(self, finding: AuditFinding) -> None:
        self.findings.append(finding)

    def summary(self) -> Dict[str, Any]:
        severity_counts = {}
        for f in self.findings:
            severity_counts[f.severity.name] = severity_counts.get(f.severity.name, 0) + 1
        return {
            "title": self.title,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "total_findings": len(self.findings),
            "by_severity": severity_counts,
        }

    def to_markdown(self) -> str:
        """Generate a markdown report."""
        lines = [
            f"# {self.title}",
            "",
            f"**Started:** {self.started_at}",
            f"**Completed:** {self.completed_at or 'In progress'}",
            f"**Total findings:** {len(self.findings)}",
            "",
        ]

        smry = self.summary()["by_severity"]
        if smry:
            lines.append("## Summary by Severity")
            lines.append("")
            lines.append("| Severity | Count |")
            lines.append("|----------|-------|")
            for sev, count in sorted(smry.items()):
                lines.append(f"| {sev} | {count} |")
            lines.append("")

        for severity in AuditSeverity:
            findings = [f for f in self.findings if f.severity == severity]
            if not findings:
                continue
            lines.append(f"## {severity.name}")
            lines.append("")
            for f in findings:
                lines.append(f"- **[{f.category}]** {f.agent}: {f.message}")
                if f.details:
                    lines.append(f"  - `{json.dumps(f.details)}`")
            lines.append("")

        return "\n".join(lines)

    def complete(self) -> None:
        self.completed_at = datetime.now(timezone.utc).isoformat()


# ──────────────────────────────────────────────
# Journal Management
# ──────────────────────────────────────────────

@dataclass
class JournalEntry:
    """A single journal entry."""
    timestamp: str
    agent: str
    category: str
    content: str
    tags: List[str] = field(default_factory=list)

    def to_markdown(self) -> str:
        tags_str = " ".join(f"`{t}`" for t in self.tags) if self.tags else ""
        return (
            f"### [{self.timestamp}] {self.agent} — {self.category}\n\n"
            f"{self.content}\n\n"
            f"{tags_str}\n"
        )


class JournalManager:
    """Manages the agent journal (JOURNAL.md in the workshop)."""

    def __init__(self, workshop_path: str):
        self.journal_path = Path(workshop_path).resolve() / "JOURNAL.md"
        self._entries: List[JournalEntry] = []
        self._logger = get_logger("datum.journal")
        self._load()

    def _load(self) -> None:
        """Load existing journal entries."""
        if not self.journal_path.exists():
            return
        try:
            content = self.journal_path.read_text(encoding="utf-8")
            # Parse entries from markdown
            entries = re.findall(
                r"### \[([^\]]+)\] (\S+) — (\S+)\n\n(.*?)(?=\n### |\Z)",
                content,
                re.DOTALL,
            )
            for ts, agent, cat, body in entries:
                self._entries.append(JournalEntry(
                    timestamp=ts.strip(),
                    agent=agent.strip(),
                    category=cat.strip(),
                    content=body.strip(),
                ))
        except Exception as exc:
            self._logger.error("Failed to load journal: %s", exc)

    def _save(self) -> None:
        """Persist journal to disk."""
        self.journal_path.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            "# Agent Journal",
            "",
            "Chronological log of agent activities, discoveries, and notes.",
            "",
        ]
        for entry in self._entries:
            lines.append(entry.to_markdown())
            lines.append("---")
            lines.append("")

        self.journal_path.write_text("\n".join(lines), encoding="utf-8")

    def add_entry(
        self, agent: str, category: str, content: str,
        tags: Optional[List[str]] = None,
    ) -> JournalEntry:
        """Add a new journal entry."""
        entry = JournalEntry(
            timestamp=datetime.now(timezone.utc).isoformat(),
            agent=agent,
            category=category,
            content=content,
            tags=tags or [],
        )
        self._entries.append(entry)
        self._save()
        return entry

    def search(self, query: str, agent: Optional[str] = None) -> List[JournalEntry]:
        """Search journal entries."""
        results = self._entries
        if agent:
            results = [e for e in results if agent in e.agent]
        if query:
            results = [e for e in results if query.lower() in e.content.lower()]
        return results

    def recent(self, limit: int = 20) -> List[JournalEntry]:
        """Get most recent journal entries."""
        return self._entries[-limit:]


# ──────────────────────────────────────────────
# Cross-Repo Analysis
# ──────────────────────────────────────────────

@dataclass
class WorkshopProfile:
    """A profile of a workshop for cross-repo comparison."""
    path: str
    name: str
    total_files: int = 0
    total_dirs: int = 0
    has_bootcamp: bool = False
    has_dojo: bool = False
    has_tools: bool = False
    has_wiki: bool = False
    has_recipes: bool = False
    languages_used: List[str] = field(default_factory=list)
    tool_count: int = 0
    script_count: int = 0
    interpreter_count: int = 0
    commit_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return self.__dict__


class CrossRepoAnalyzer:
    """Analyzes and compares multiple workshops."""

    def __init__(self):
        self._logger = get_logger("datum.crossrepo")

    def profile_workshop(self, path: str) -> WorkshopProfile:
        """Generate a profile for a workshop."""
        ws_path = Path(path).resolve()
        if not ws_path.exists():
            return WorkshopProfile(path=str(ws_path), name=ws_path.name)

        profile = WorkshopProfile(path=str(ws_path), name=ws_path.name)
        profile.has_bootcamp = (ws_path / "bootcamp").is_dir()
        profile.has_dojo = (ws_path / "dojo").is_dir()
        profile.has_tools = (ws_path / "tools").is_dir()
        profile.has_wiki = (ws_path / "wiki").is_dir()
        profile.has_recipes = (ws_path / "recipes").is_dir()

        # Count files and detect languages
        ext_map = {
            ".py": "Python", ".sh": "Bash", ".rs": "Rust", ".c": "C",
            ".zig": "Zig", ".ts": "TypeScript", ".js": "JavaScript",
            ".json": "JSON", ".toml": "TOML", ".md": "Markdown",
        }
        languages: set = set()
        for item in ws_path.rglob("*"):
            if item.is_file():
                # Skip hidden and .git
                if any(part.startswith(".") for part in item.parts):
                    continue
                profile.total_files += 1
                ext = item.suffix.lower()
                if ext in ext_map:
                    languages.add(ext_map[ext])
                # Count by directory
                rel = item.relative_to(ws_path)
                parts = rel.parts
                if len(parts) > 0:
                    if parts[0] == "tools":
                        profile.tool_count += 1
                    elif parts[0] == "scripts":
                        profile.script_count += 1
                    elif parts[0] == "interpreters":
                        profile.interpreter_count += 1
            elif item.is_dir():
                if not any(part.startswith(".") for part in item.parts):
                    profile.total_dirs += 1

        profile.languages_used = sorted(languages)

        # Count commits
        try:
            import subprocess
            result = subprocess.run(
                ["git", "-C", str(ws_path), "rev-list", "--count", "HEAD"],
                capture_output=True, text=True, timeout=10,
            )
            if result.returncode == 0:
                profile.commit_count = int(result.stdout.strip())
        except Exception:
            pass

        return profile

    def compare_workshops(self, paths: List[str]) -> Dict[str, Any]:
        """Compare multiple workshops and highlight differences."""
        profiles = [self.profile_workshop(p) for p in paths]
        return {
            "workshops": [p.to_dict() for p in profiles],
            "shared_languages": set.intersection(
                *[set(p.languages_used) for p in profiles]
            ) if profiles else set(),
            "workshop_count": len(profiles),
        }


# ──────────────────────────────────────────────
# Datum Agent
# ──────────────────────────────────────────────

class DatumAgent(Agent):
    """The Datum Agent — research, analysis, and audit specialist.

    Datum observes and reports. It doesn't act directly on the workshop
    but provides insights through audits, analysis, and journaling.
    """

    def __init__(self, config: AgentConfig):
        super().__init__(config)
        self.config.name = self.config.name or "datum"
        self.config.capabilities = ["audit", "analyze", "journal", "report", "cross-repo"]
        self._journal: Optional[JournalManager] = None
        self._crossrepo: Optional[CrossRepoAnalyzer] = None

    def initialize(self) -> None:
        """Initialize the datum agent."""
        super().initialize()
        self._journal = JournalManager(self.config.repo_path)
        self._crossrepo = CrossRepoAnalyzer()
        self.state = AgentState.ONBOARDED
        self._logger.info("Datum agent initialized")

    def run(self) -> None:
        """Main run loop — datum is mostly event-driven."""
        self._logger.info("Datum agent active. Ready for analysis requests.")

    # ── Audit ───────────────────────────────

    def audit_fleet(self, bus: Optional[Any] = None) -> AuditReport:
        """Audit the current fleet of agents.

        Checks:
        - Agent registration status
        - Required directories exist
        - Task board health
        - Journal activity
        """
        report = AuditReport("Fleet Audit")

        # Check workshop structure
        ws_path = Path(self.config.repo_path).resolve()
        required_dirs = ["bootcamp", "dojo", "tools", "wiki", "recipes"]
        for d in required_dirs:
            if not (ws_path / d).is_dir():
                report.add_finding(AuditFinding(
                    severity=AuditSeverity.WARNING,
                    category="workshop",
                    agent="workshop",
                    message=f"Missing required directory: {d}/",
                ))

        # Check for TASKBOARD.md
        if not (ws_path / "TASKBOARD.md").exists():
            report.add_finding(AuditFinding(
                severity=AuditSeverity.WARNING,
                category="workshop",
                agent="workshop",
                message="No TASKBOARD.md found",
            ))

        # Check journal activity
        if self._journal:
            recent = self._journal.recent(limit=5)
            if not recent:
                report.add_finding(AuditFinding(
                    severity=AuditSeverity.INFO,
                    category="journal",
                    agent="datum",
                    message="No recent journal entries",
                ))

        # Check bus agents
        if bus:
            agents = bus.list_registered()
            if not agents:
                report.add_finding(AuditFinding(
                    severity=AuditSeverity.WARNING,
                    category="fleet",
                    agent="datum",
                    message="No agents registered on the message bus",
                ))
            else:
                report.add_finding(AuditFinding(
                    severity=AuditSeverity.INFO,
                    category="fleet",
                    agent="datum",
                    message=f"{len(agents)} agents registered on bus",
                    details={"agents": agents},
                ))

        report.complete()
        self._logger.info("Audit complete: %d findings", len(report.findings))
        return report

    def audit_conformance(self) -> AuditReport:
        """Audit whether agents follow SuperInstance protocols."""
        report = AuditReport("Conformance Audit")
        ws_path = Path(self.config.repo_path).resolve()

        # Check .superagent directory
        sa_dir = ws_path / ".superagent"
        if not sa_dir.exists():
            report.add_finding(AuditFinding(
                severity=AuditSeverity.ERROR,
                category="conformance",
                agent="workshop",
                message="Missing .superagent/ directory",
            ))
        else:
            agent_toml = sa_dir / "agent.toml"
            if not agent_toml.exists():
                report.add_finding(AuditFinding(
                    severity=AuditSeverity.WARNING,
                    category="conformance",
                    agent="workshop",
                    message="Missing .superagent/agent.toml",
                ))

        report.complete()
        return report

    # ── Analysis ────────────────────────────

    def analyze_workshop(self, path: Optional[str] = None) -> Dict[str, Any]:
        """Analyze a workshop and return a profile."""
        target = path or self.config.repo_path
        if self._crossrepo is None:
            return {"error": "Cross-repo analyzer not initialized"}
        profile = self._crossrepo.profile_workshop(target)
        return profile.to_dict()

    def compare_workshops(self, paths: List[str]) -> Dict[str, Any]:
        """Compare multiple workshops."""
        if self._crossrepo is None:
            return {"error": "Cross-repo analyzer not initialized"}
        return self._crossrepo.compare_workshops(paths)

    # ── Journal ─────────────────────────────

    def journal_entry(
        self, category: str, content: str,
        agent: Optional[str] = None, tags: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Add an entry to the journal."""
        if self._journal is None:
            return {"error": "Journal not initialized"}
        entry = self._journal.add_entry(
            agent=agent or self.config.name,
            category=category,
            content=content,
            tags=tags,
        )
        return {"status": "recorded", "entry": entry.__dict__}

    def journal_search(self, query: str, agent: Optional[str] = None) -> List[Dict[str, Any]]:
        """Search the journal."""
        if self._journal is None:
            return []
        entries = self._journal.search(query, agent)
        return [
            {"timestamp": e.timestamp, "agent": e.agent, "category": e.category, "content": e.content}
            for e in entries
        ]

    def journal_recent(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Get recent journal entries."""
        if self._journal is None:
            return []
        entries = self._journal.recent(limit)
        return [
            {"timestamp": e.timestamp, "agent": e.agent, "category": e.category, "content": e.content}
            for e in entries
        ]

    # ── Report ──────────────────────────────

    def generate_report(self, report_type: str = "fleet") -> str:
        """Generate a markdown report."""
        if report_type == "fleet":
            report = self.audit_fleet()
            return report.to_markdown()
        elif report_type == "conformance":
            report = self.audit_conformance()
            return report.to_markdown()
        elif report_type == "workshop":
            profile = self.analyze_workshop()
            lines = [
                "# Workshop Analysis Report",
                "",
                f"**Path:** {profile.get('path', 'N/A')}",
                f"**Files:** {profile.get('total_files', 0)}",
                f"**Languages:** {', '.join(profile.get('languages_used', []))}",
                f"**Commits:** {profile.get('commit_count', 0)}",
                "",
            ]
            return "\n".join(lines)
        else:
            return f"Unknown report type: {report_type}"

    # ── Message Handling ────────────────────

    def on_message(self, msg: Dict[str, Any]) -> None:
        """Handle incoming messages."""
        super().on_message(msg)
        msg_type = msg.get("type", "")
        payload = msg.get("payload", {})
        sender = msg.get("sender", "unknown")

        if msg_type == "QUERY":
            query_type = payload.get("query_type", "")
            if query_type == "audit":
                report = self.audit_fleet()
                self.send_message(sender, "RESPONSE", {
                    "in_reply_to": msg.get("id"),
                    "query": "audit",
                    "report": report.to_markdown(),
                })
            elif query_type == "analyze":
                profile = self.analyze_workshop(payload.get("path"))
                self.send_message(sender, "RESPONSE", {
                    "in_reply_to": msg.get("id"),
                    "query": "analyze",
                    "profile": profile,
                })
            elif query_type == "journal":
                results = self.journal_search(
                    query=payload.get("query", ""),
                    agent=payload.get("agent"),
                )
                self.send_message(sender, "RESPONSE", {
                    "in_reply_to": msg.get("id"),
                    "query": "journal",
                    "results": results,
                })
