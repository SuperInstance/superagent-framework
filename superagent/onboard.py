"""
Onboarding System
==================

The onboarding flow connects a new agent to the Keeper, registers it,
gets its secrets proxied, and joins the fleet.

Flow:
1. Display welcome banner
2. Collect agent configuration (name, role, capabilities)
3. Connect to Keeper (handshake protocol)
4. Register with Keeper
5. Initialize workshop from template
6. Assign to bootcamp
7. Activate the agent
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from superagent.core import (
    Agent,
    AgentConfig,
    AgentState,
    get_logger,
    setup_logging,
)
from superagent.tui import (
    TUI,
    ProgressDisplay,
    StatusPanel,
    show_banner,
    HAS_RICH,
)
from superagent.workshop import Workshop, WorkshopTemplate


# ──────────────────────────────────────────────
# Handshake Protocol
# ──────────────────────────────────────────────

class KeeperHandshake:
    """Handles the initial handshake between an agent and the Keeper.

    Protocol:
    1. Agent sends a REGISTER message with its identity
    2. Keeper validates and responds with registration confirmation
    3. Agent receives its assigned secrets proxy configuration
    4. Both sides establish the communication channel
    """

    def __init__(self, agent: Agent):
        self.agent = agent
        self._logger = get_logger("onboard.handshake")

    def perform(self) -> Dict[str, Any]:
        """Execute the handshake protocol.

        Returns:
            Dict with handshake result ('success', 'message', 'config').
        """
        self._logger.info("Initiating handshake with Keeper at %s", self.agent.config.keeper_url)

        # Try in-process first (for single-machine deployments)
        from superagent.keeper import KeeperAgent
        keeper = KeeperAgent.global_instance()

        if keeper is not None:
            return self._inproc_handshake(keeper)

        # Fall back to HTTP
        return self._http_handshake()

    def _inproc_handshake(self, keeper: "KeeperAgent") -> Dict[str, Any]:
        """Perform handshake with an in-process Keeper."""
        identity = self.agent.identity()
        result = keeper.register_agent(
            name=identity["name"],
            role=identity["role"],
            instance_id=identity["instance_id"],
            capabilities=identity.get("capabilities", []),
        )

        if result.get("status") == "registered":
            available_secrets = keeper.list_secrets_for_agent(identity["name"])
            return {
                "success": True,
                "message": "Handshake successful (in-process)",
                "agent": result.get("agent"),
                "available_secrets": available_secrets,
            }
        return {
            "success": False,
            "message": f"Registration failed: {result}",
        }

    def _http_handshake(self) -> Dict[str, Any]:
        """Perform handshake via HTTP with a remote Keeper."""
        try:
            import urllib.request
            import urllib.error

            identity = self.agent.identity()
            payload = json.dumps({
                "name": identity["name"],
                "role": identity["role"],
                "instance_id": identity["instance_id"],
                "capabilities": identity.get("capabilities", []),
            }).encode("utf-8")

            req = urllib.request.Request(
                f"{self.agent.config.keeper_url}/api/agents/register",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )

            with urllib.request.urlopen(req, timeout=10) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                return {
                    "success": result.get("status") == "registered",
                    "message": "Handshake successful (HTTP)",
                    "agent": result.get("agent"),
                }
        except Exception as exc:
            self._logger.error("HTTP handshake failed: %s", exc)
            return {
                "success": False,
                "message": f"Cannot reach Keeper: {exc}",
            }


# ──────────────────────────────────────────────
# Onboarding Flow
# ──────────────────────────────────────────────

class OnboardingFlow:
    """Interactive onboarding flow for new agents.

    Guides the user through:
    1. Agent identification
    2. Keeper connection
    3. Workshop initialization
    4. Bootcamp assignment
    5. Fleet activation
    """

    def __init__(self, agent: Agent):
        self.agent = agent
        self._tui = TUI()
        self._progress = ProgressDisplay(self._tui)
        self._status = StatusPanel(self._tui)
        self._logger = get_logger("onboard.flow")

    def run(self, interactive: bool = True) -> Dict[str, Any]:
        """Execute the full onboarding flow.

        Args:
            interactive: If True, prompt for user input. If False,
                        use config values only.

        Returns:
            Dict with onboarding results.
        """
        results: Dict[str, Any] = {"steps": []}

        # Step 0: Welcome
        show_banner(self._tui, version="0.1.0")
        self._tui.print("")
        self._tui.print_panel(
            "Onboarding",
            "Welcome to the SuperInstance Agent Framework.\n"
            "This wizard will help you set up your agent and connect to the fleet.",
        )
        results["steps"].append({"step": "welcome", "status": "ok"})

        # Step 1: Agent Configuration
        if interactive:
            self._configure_agent_interactive()
        else:
            self._configure_agent_from_config()
        results["steps"].append({"step": "configure", "status": "ok", "name": self.agent.config.name})

        # Step 2: Keeper Connection
        self._tui.print("")
        self._tui.print_info("Step 2: Connecting to Keeper...")
        handshake_result = self._connect_to_keeper()
        if not handshake_result.get("success"):
            self._tui.print_warning(
                f"Keeper connection failed: {handshake_result.get('message')}\n"
                "You can continue without the Keeper and connect later."
            )
        else:
            self._tui.print_success(f"Connected to Keeper ({handshake_result.get('message', '')})")
        results["steps"].append({"step": "keeper", **handshake_result})

        # Step 3: Workshop Initialization
        self._tui.print("")
        self._tui.print_info("Step 3: Initializing workshop...")
        workshop_result = self._initialize_workshop(interactive)
        if workshop_result.get("success"):
            self._tui.print_success(f"Workshop initialized at {self.agent.config.repo_path}")
        else:
            self._tui.print_warning(f"Workshop init skipped: {workshop_result.get('message', '')}")
        results["steps"].append({"step": "workshop", **workshop_result})

        # Step 4: Summary
        self._show_summary(results)

        self._tui.print_success("Onboarding complete!")
        return results

    def _configure_agent_interactive(self) -> None:
        """Configure the agent through interactive prompts."""
        self._tui.print("")
        self._tui.print_info("Step 1: Agent Configuration")

        # Agent name
        current_name = self.agent.config.name
        name = self._tui.prompt("Agent name", default=current_name or "my-agent")
        self.agent.config.name = name

        # Agent role
        current_role = self.agent.config.role
        role = self._tui.prompt("Agent role (e.g., researcher, builder, analyst)",
                               default=current_role or "general")
        self.agent.config.role = role

        # Capabilities
        caps_str = self._tui.prompt(
            "Capabilities (comma-separated, e.g., research,python,git)",
            default=", ".join(self.agent.config.capabilities) or "general",
        )
        self.agent.config.capabilities = [c.strip() for c in caps_str.split(",") if c.strip()]

        # Keeper URL
        keeper_url = self._tui.prompt("Keeper URL", default=self.agent.config.keeper_url)
        self.agent.config.keeper_url = keeper_url

        # Workshop path
        repo_path = self._tui.prompt("Workshop path", default=self.agent.config.repo_path)
        self.agent.config.repo_path = repo_path

        self.agent.state = AgentState.UNINITIALIZED

    def _configure_agent_from_config(self) -> None:
        """Configure agent from existing config values."""
        if not self.agent.config.name:
            self.agent.config.name = self.agent.__class__.__name__.lower().replace("agent", "-agent")
        if not self.agent.config.role:
            self.agent.config.role = "general"
        self.agent.state = AgentState.UNINITIALIZED

    def _connect_to_keeper(self) -> Dict[str, Any]:
        """Perform the Keeper handshake."""
        handshake = KeeperHandshake(self.agent)
        return handshake.perform()

    def _initialize_workshop(self, interactive: bool = True) -> Dict[str, Any]:
        """Initialize the workshop directory."""
        repo_path = Path(self.agent.config.repo_path).resolve()

        if repo_path.exists():
            # Check if already a workshop
            if (repo_path / "TASKBOARD.md").exists():
                return {"success": False, "message": "Workshop already exists"}

            if interactive:
                if not self._tui.confirm(f"Directory {repo_path} exists. Use it as workshop?", default=True):
                    return {"success": False, "message": "User declined"}

        template = "default"
        if interactive:
            template = self._tui.prompt("Workshop template", default="default")

        workshop = Workshop(str(repo_path))
        success = workshop.initialize(template)

        if success:
            return {"success": True, "path": str(repo_path), "template": template}
        return {"success": False, "message": "Failed to initialize workshop"}

    def _show_summary(self, results: Dict[str, Any]) -> None:
        """Display onboarding summary."""
        self._tui.print("")
        content = (
            f"[bold]Agent:[/] {self.agent.config.name}\n"
            f"[bold]Role:[/] {self.agent.config.role}\n"
            f"[bold]Capabilities:[/] {', '.join(self.agent.config.capabilities)}\n"
            f"[bold]Keeper:[/] {self.agent.config.keeper_url}\n"
            f"[bold]Workshop:[/] {self.agent.config.repo_path}\n"
            f"[bold]Instance ID:[/] {self.agent.instance_id}\n"
        )
        self._tui.print_panel("Onboarding Summary", content, style="green")
