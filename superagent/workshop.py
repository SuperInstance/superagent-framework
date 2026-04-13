"""
Workshop Management
====================

The Workshop is the central concept — a repo IS a workshop.
Agents fill workshops with tools, scripts, interpreters, and
custom compilers for their application needs.

This module provides:
- Workshop class — manage a workshop directory
- WorkshopTemplate — create workshops from templates
- Tool registry — track available tools
- Recipe system — saved commands and scripts for common tasks
"""

from __future__ import annotations

import json
import os
import shutil
import stat
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from superagent.core import get_logger


# ──────────────────────────────────────────────
# Template System
# ──────────────────────────────────────────────

class WorkshopTemplate:
    """Creates workshop directories from templates.

    Templates are located in config/workshop-template/ and define
    the standard directory structure and initial files for a workshop.
    """

    def __init__(self, template_dir: Optional[str] = None):
        if template_dir:
            self.template_dir = Path(template_dir).resolve()
        else:
            # Default: look relative to this package
            self.template_dir = Path(__file__).parent.parent / "config" / "workshop-template"
        self._logger = get_logger("workshop.template")

    def list_templates(self) -> List[str]:
        """List available templates."""
        if not self.template_dir.exists():
            return []
        templates = []
        for item in self.template_dir.iterdir():
            if item.is_dir() and not item.name.startswith("_"):
                templates.append(item.name)
        if not templates and self.template_dir.exists():
            templates.append("default")
        return sorted(templates)

    def apply(self, target_path: str, template_name: str = "default") -> bool:
        """Apply a template to create a workshop directory.

        Args:
            target_path: Where to create the workshop.
            template_name: Name of the template to apply.

        Returns:
            True if successful.
        """
        target = Path(target_path).resolve()

        if template_name == "default":
            return self._apply_default(target)

        template_path = self.template_dir / template_name
        if not template_path.exists():
            self._logger.warning("Template '%s' not found, using default", template_name)
            return self._apply_default(target)

        shutil.copytree(template_path, target, dirs_exist_ok=True)
        self._logger.info("Applied template '%s' to %s", template_name, target)
        return True

    def _apply_default(self, target: Path) -> bool:
        """Apply the default workshop template."""
        # Create standard directory structure
        dirs = [
            "bootcamp",
            "dojo",
            "tools",
            "wiki",
            "recipes",
            "scripts",
            "interpreters",
            "compilers",
            ".superagent",
        ]
        for d in dirs:
            (target / d).mkdir(parents=True, exist_ok=True)

        # Create standard files
        files = {
            "README.md": self._readme_content(),
            "TASKBOARD.md": self._taskboard_content(),
            "JOURNAL.md": self._journal_content(),
            "bootcamp/README.md": self._bootcamp_readme(),
            "dojo/README.md": self._dojo_readme(),
            "tools/README.md": self._tools_readme(),
            "wiki/README.md": self._wiki_readme(),
            "recipes/README.md": self._recipes_readme(),
            "scripts/README.md": self._scripts_readme(),
            "interpreters/README.md": self._interpreters_readme(),
            "compilers/README.md": self._compilers_readme(),
            ".superagent/agent.toml": self._agent_config(),
        }

        for filepath, content in files.items():
            full_path = target / filepath
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_text(content, encoding="utf-8")

        self._logger.info("Default workshop template applied to %s", target)
        return True

    @staticmethod
    def _readme_content() -> str:
        return """# Workshop

This repository is a **SuperInstance Workshop** — a living workspace where
agents collaborate, build tools, and develop capabilities.

## Structure

```
workshop/
├── bootcamp/        # Training area — learn the tools and libraries
├── dojo/            # Skill building — practice and develop expertise
├── tools/           # Available tools and utilities
├── scripts/         # Automation scripts
├── interpreters/    # Custom interpreters for specific tasks
├── compilers/       # Custom compilers for optimized execution
├── wiki/            # Knowledge base and documentation
├── recipes/         # Saved commands and workflows
├── .superagent/     # Agent configuration and inventory
├── TASKBOARD.md     # Task tracking and assignment
└── JOURNAL.md       # Agent activity journal
```

## Language Stack

| Level | Languages | Purpose |
|-------|-----------|---------|
| Low   | C, Rust, Zig | Interpreters, custom compilers |
| Mid   | Python, Bash | Tools, automation |
| High  | Python, JSON, TypeScript | Iteration, parsing, filter-prompting |

## Philosophy

Over time, this workshop accumulates custom compilers and interpreters
so agents can think less about low-level work and more about the problem
at hand. The bootcamp and dojo provide structured learning environments
for new agents to get up to speed.
"""

    @staticmethod
    def _taskboard_content() -> str:
        return """# Task Board

Last updated: """ + datetime.now(timezone.utc).isoformat() + """
Total tasks: 0

## Summary

| Status | Count |
|--------|-------|
| OPEN | 0 |
| IN_PROGRESS | 0 |
| DONE | 0 |

<!-- TASKS_START -->
{}
<!-- TASKS_END -->
"""

    @staticmethod
    def _journal_content() -> str:
        return """# Agent Journal

Chronological log of agent activities, discoveries, and notes.

---

"""

    @staticmethod
    def _bootcamp_readme() -> str:
        return """# Bootcamp

The **Bootcamp** is where new agents learn the ropes.

## Purpose
- Get familiar with available tools and libraries
- Learn workshop conventions and protocols
- Complete structured training exercises
- Build foundational skills before entering the dojo

## Training Modules
Add training exercises here. Each module should have a README.md
with objectives, steps, and completion criteria.

## Conventions
- Each training module is a subdirectory
- Modules should be self-contained
- Include test cases for validation
"""

    @staticmethod
    def _dojo_readme() -> str:
        return """# Dojo

The **Dojo** is where agents practice and develop expertise.

## Purpose
- Build advanced skills through practice
- Develop custom tools and techniques
- Solve real problems in a safe environment
- Prepare for production work

## Training Philosophy
Unlike the bootcamp's structured learning, the dojo encourages
exploration and experimentation. Agents are free to build, break,
and rebuild tools here.

## Conventions
- Practice projects go in subdirectories
- Document learnings in the wiki
- Share useful tools with the tools/ directory
"""

    @staticmethod
    def _tools_readme() -> str:
        return """# Tools

Available tools and utilities in this workshop.

## Adding Tools
1. Place the tool in this directory
2. Add a README entry describing its purpose
3. Run `git-agent inventory` to register it

## Tool Categories
- **CLIs** — Command-line utilities
- **Libraries** — Shared code modules
- **Templates** — File/code generators
- **Pipelines** — Multi-step processors

## Inventory
Tools are tracked in `.superagent/inventory.json`.
"""

    @staticmethod
    def _wiki_readme() -> str:
        return """# Wiki

Knowledge base for this workshop.

## Purpose
- Document patterns and best practices
- Record architectural decisions
- Share knowledge between agents
- Maintain a living reference

## Organization
Use subdirectories for major topics:
```
wiki/
├── architecture/  # System design docs
├── patterns/      # Reusable patterns
├── decisions/     # ADRs (Architecture Decision Records)
└── glossary/      # Term definitions
```
"""

    @staticmethod
    def _recipes_readme() -> str:
        return """# Recipes

Saved commands and workflows for common tasks.

## Purpose
Recipes are reusable command sequences that automate frequent
workshop operations. They save agent time and ensure consistency.

## Recipe Format
Each recipe is a shell script or Python script with:
- A clear name describing what it does
- Required arguments documented in the header
- Idempotent behavior (safe to run multiple times)

## Example
```bash
#!/usr/bin/env bash
# Recipe: build-all-compilers
# Description: Build all custom compilers in the workshop
set -euo pipefail
for dir in ../compilers/*/; do
    echo "Building $(basename $dir)..."
    (cd "$dir" && make build)
done
```
"""

    @staticmethod
    def _scripts_readme() -> str:
        return """# Scripts

Automation scripts for workshop operations.

## Purpose
Scripts are executable programs that automate specific tasks.
Unlike recipes (which are command sequences), scripts are
more sophisticated programs with logic and error handling.
"""

    @staticmethod
    def _interpreters_readme() -> str:
        return """# Interpreters

Custom interpreters built for specific task domains.

## Purpose
As the workshop matures, agents build custom interpreters that
understand domain-specific languages (DSLs). This reduces the
cognitive load on agents by letting them think at a higher level
of abstraction.

## Language Stack
- **Low-level**: C, Rust, Zig — for performance-critical interpreters
- **Mid-level**: Python — for rapid prototyping
- **High-level**: Python — for meta-programming and AST manipulation

## Adding an Interpreter
1. Create a subdirectory with the interpreter name
2. Include a README.md with usage instructions
3. Add build/run scripts
4. Register in `.superagent/inventory.json`
"""

    @staticmethod
    def _compilers_readme() -> str:
        return """# Compilers

Custom compilers for optimized task execution.

## Purpose
Compilers transform high-level task descriptions into optimized
executables. Over time, agents build compilers for recurring
patterns, reducing the need for repetitive reasoning.

## Philosophy
> "Over time, custom compilers are built for more tasks so agents
> think less about low-level work."

## Adding a Compiler
1. Create a subdirectory with the compiler name
2. Define the input language (DSL) and output format
3. Include tests in a tests/ subdirectory
4. Document in the wiki
"""

    @staticmethod
    def _agent_config() -> str:
        return """# Agent Configuration
# This file is auto-managed by the SuperInstance framework.
# Edit with caution.

[agent]
name = ""
role = ""
instance_id = ""
state = "ONBOARDED"

[workshop]
path = "../"

[keeper]
url = "http://localhost:7742"
"""


# ──────────────────────────────────────────────
# Tool Registry
# ──────────────────────────────────────────────

@dataclass
class Tool:
    """A registered tool in the workshop."""
    name: str
    path: str
    category: str  # cli, library, template, pipeline
    description: str = ""
    executable: bool = False
    language: str = ""
    tags: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ToolRegistry:
    """Registry of tools available in the workshop."""

    def __init__(self, workshop_path: str):
        self.workshop_path = Path(workshop_path).resolve()
        self.tools_path = self.workshop_path / "tools"
        self._tools: Dict[str, Tool] = {}
        self._logger = get_logger("workshop.tools")

    def scan(self) -> List[Tool]:
        """Scan the tools directory and register discovered tools."""
        discovered = []
        if not self.tools_path.exists():
            return discovered
        for item in self.tools_path.rglob("*"):
            if item.is_file() and item.name != "README.md":
                tool = Tool(
                    name=item.stem,
                    path=str(item.relative_to(self.workshop_path)),
                    category=self._detect_category(item),
                    executable=self._is_executable(item),
                    language=self._detect_language(item),
                )
                self._tools[tool.name] = tool
                discovered.append(tool)
        self._logger.info("Scanned tools: %d found", len(discovered))
        return discovered

    def register(self, tool: Tool) -> None:
        """Manually register a tool."""
        self._tools[tool.name] = tool

    def get(self, name: str) -> Optional[Tool]:
        """Get a tool by name."""
        return self._tools.get(name)

    def list_all(self, category: Optional[str] = None) -> List[Tool]:
        """List all tools, optionally filtered by category."""
        tools = list(self._tools.values())
        if category:
            tools = [t for t in tools if t.category == category]
        return tools

    def find(self, tags: List[str]) -> List[Tool]:
        """Find tools by tags."""
        return [t for t in self._tools.values() if any(tag in t.tags for tag in tags)]

    @staticmethod
    def _detect_category(path: Path) -> str:
        name = path.name.lower()
        if name.endswith((".sh", ".bash")):
            return "cli"
        if name.endswith(".py"):
            return "library"
        return "utility"

    @staticmethod
    def _is_executable(path: Path) -> bool:
        return os.access(path, os.X_OK)

    @staticmethod
    def _detect_language(path: Path) -> str:
        ext_map = {
            ".py": "Python", ".sh": "Bash", ".rs": "Rust",
            ".c": "C", ".zig": "Zig", ".ts": "TypeScript",
            ".js": "JavaScript",
        }
        return ext_map.get(path.suffix.lower(), "")


# ──────────────────────────────────────────────
# Recipe System
# ──────────────────────────────────────────────

@dataclass
class Recipe:
    """A saved command/script for a common task."""
    name: str
    path: str
    description: str = ""
    commands: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)


class RecipeBook:
    """Collection of recipes in the workshop."""

    def __init__(self, workshop_path: str):
        self.workshop_path = Path(workshop_path).resolve()
        self.recipes_path = self.workshop_path / "recipes"
        self._recipes: Dict[str, Recipe] = {}
        self._logger = get_logger("workshop.recipes")

    def scan(self) -> List[Recipe]:
        """Scan for recipes in the recipes directory."""
        self._recipes.clear()
        discovered = []
        if not self.recipes_path.exists():
            return discovered
        for item in self.recipes_path.rglob("*"):
            if item.is_file() and item.name not in ("README.md",):
                recipe = Recipe(
                    name=item.stem,
                    path=str(item.relative_to(self.workshop_path)),
                )
                # Try to extract description from shebang/comments
                try:
                    content = item.read_text(encoding="utf-8", errors="ignore")
                    for line in content.split("\n")[:5]:
                        if line.startswith("# ") and line != "#!/":
                            recipe.description = line[2:].strip()
                            break
                except Exception:
                    pass
                self._recipes[recipe.name] = recipe
                discovered.append(recipe)
        return discovered

    def get(self, name: str) -> Optional[Recipe]:
        return self._recipes.get(name)

    def list_all(self) -> List[Recipe]:
        return list(self._recipes.values())


# ──────────────────────────────────────────────
# Workshop
# ──────────────────────────────────────────────

class Workshop:
    """High-level workshop management.

    A Workshop represents a git repository that serves as the
    collaborative workspace for agents.
    """

    def __init__(self, path: str):
        self.path = Path(path).resolve()
        self._logger = get_logger("workshop")
        self._tool_registry = ToolRegistry(path)
        self._recipe_book = RecipeBook(path)

    def initialize(self, template: str = "default") -> bool:
        """Initialize the workshop from a template."""
        tmpl = WorkshopTemplate()
        return tmpl.apply(str(self.path), template)

    def is_initialized(self) -> bool:
        """Check if the workshop has been initialized."""
        return (self.path / "TASKBOARD.md").exists()

    def scan_tools(self) -> List[Dict[str, Any]]:
        """Scan and return all tools."""
        tools = self._tool_registry.scan()
        return [{"name": t.name, "path": t.path, "category": t.category, "language": t.language} for t in tools]

    def scan_recipes(self) -> List[Dict[str, Any]]:
        """Scan and return all recipes."""
        recipes = self._recipe_book.scan()
        return [{"name": r.name, "path": r.path, "description": r.description} for r in recipes]

    def get_structure(self) -> Dict[str, Any]:
        """Get the workshop directory structure."""
        structure: Dict[str, Any] = {}
        if not self.path.exists():
            return structure
        for item in sorted(self.path.iterdir()):
            if item.name.startswith("."):
                continue
            if item.is_dir():
                structure[item.name] = {
                    "type": "directory",
                    "children": len(list(item.iterdir())),
                }
            else:
                structure[item.name] = {
                    "type": "file",
                    "size": item.stat().st_size,
                }
        return structure
