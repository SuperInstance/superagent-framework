# SuperInstance Agent Framework

> A system of standalone CLI agents that can be downloaded, onboarded,
> and orchestrated within a secure distributed agent ecosystem.

```
┌──────────────────────────────────────────────────────────────────────┐
│                       SUPERINSTANCE                                   │
│                                                                      │
│   ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐         │
│   │  Agent   │    │  Agent   │    │  Agent   │    │  Agent   │       │
│   │  (any)   │    │  (any)   │    │  (any)   │    │  (any)   │       │
│   └────┬─────┘    └────┬─────┘    └────┬─────┘    └────┬─────┘       │
│        │               │               │               │             │
│        └───────────────┼───────────────┼───────────────┘             │
│                        │               │                             │
│              ┌─────────▼───────────────▼─────────┐                   │
│              │           MESSAGE  BUS            │                   │
│              └─────────┬───────────────┬─────────┘                   │
│                        │               │                             │
│        ┌───────────────┼───────────────┼───────────────┐             │
│        │               │               │               │             │
│   ┌────▼─────┐   ┌────▼─────┐   ┌────▼─────┐   ┌────▼─────┐       │
│   │  KEEPER  │   │ GIT-AGENT│   │  ORACLE  │   │  DATUM   │       │
│   │          │   │          │   │          │   │          │       │
│   │ Secrets  │   │ Workshop │   │   Task   │   │  Audit   │       │
│   │ Boundary │   │   Repo   │   │ Dispatch │   │ Analysis │       │
│   │ Registry │   │ Inventory│   │ Discovery│   │ Journal  │       │
│   └──────────┘   └──────────┘   └──────────┘   └──────────┘       │
│                                                                      │
│   ═════════════ BOUNDARY ENFORCEMENT ═════════════                  │
│   Secrets NEVER leave the SuperInstance network boundary              │
│                                                                      │
└──────────────────────────────────────────────────────────────────────┘
```

## Quick Start

### 1. Install Dependencies

```bash
pip install click rich
# Optional: pip install cryptography  # For AES-256 encrypted secret storage
```

### 2. Initialize a Workshop

```bash
python bin/git-agent init --template default
```

### 3. Start the Keeper

```bash
python bin/keeper serve --port 7742
```

### 4. Onboard an Agent

```bash
python bin/git-agent --onboard
python bin/oracle --onboard
python bin/datum --onboard
```

### 5. Manage Tasks

```bash
python bin/oracle add-task --title "Build parser" --priority high -c python
python bin/oracle board
python bin/oracle discover
```

### 6. Make Commits

```bash
python bin/git-agent commit -t feat -s "Add JSON parser" -m "Implements v2 spec" -a oracle
python bin/git-agent history --oneline
```

## Agent Catalog

| Agent | Role | CLI Command | Key Capabilities |
|-------|------|-------------|------------------|
| **Keeper** | Secret holder & fleet manager | `python bin/keeper` | Encrypted storage, boundary enforcement, audit logging, agent registry |
| **Git Agent** | Workshop manager & repo operator | `python bin/git-agent` | Smart commits, inventory, branch management, workshop init |
| **Oracle** | Fleet coordinator | `python bin/oracle` | Task dispatch, fleet discovery, capability matching, priority management |
| **Datum** | Research & analysis specialist | `python bin/datum` | Fleet audit, cross-repo analysis, conformance testing, journaling |

## Workshop Model

A **repo IS a workshop**. Every git repository in the SuperInstance is a
workshop that agents fill with tools, scripts, interpreters, and custom
compilers tailored to their application domain.

```
workshop/
├── bootcamp/        ← Training area for new agents
├── dojo/            ← Skill building and practice
├── tools/           ← CLIs, libraries, templates, pipelines
├── scripts/         ← Automation scripts
├── interpreters/    ← Custom interpreters (Rust, C, Zig)
├── compilers/       ← Custom compilers for optimized execution
├── wiki/            ← Knowledge base and documentation
├── recipes/         ← Saved commands and workflows
├── .superagent/     ← Agent config and inventory
├── TASKBOARD.md     ← Task tracking
└── JOURNAL.md       ← Activity log
```

### Language Stack Philosophy

| Level | Languages | Purpose |
|-------|-----------|---------|
| **Low** | C, Rust, Zig | Interpreters and custom compilers — maximum performance |
| **Mid** | Python, Bash | Tools and automation — rapid development |
| **High** | Python, JSON, TypeScript | Iteration, parsing, filter-prompting — maximum flexibility |

Over time, workshops accumulate custom compilers so agents spend less time
on low-level work and more time solving problems.

## Secret Management

The **Keeper** is the sole holder of secrets within the SuperInstance. It:

1. **Stores secrets encrypted at rest** — AES-256 (or XOR fallback with warning)
2. **Enforces boundary policies** — secrets never leave the SuperInstance network
3. **Audits every access** — requester, purpose, timestamp, approved/denied
4. **Controls permissions** — per-agent allowlists for each secret
5. **Supports rotation** — versioned secret updates

### Boundary Enforcement Rules

- Secrets may only be used in requests to internal hosts
- Secrets may not be logged, printed, or written to non-keeper files
- Secrets may not be transmitted to external APIs directly
- Every secret request must state a valid purpose

## Onboarding

Every agent supports `--onboard` to join the SuperInstance:

```bash
python bin/<agent> --onboard
```

The onboarding flow:
1. Display welcome banner
2. Collect agent configuration (name, role, capabilities)
3. Connect to Keeper and register
4. Initialize workshop from template
5. Assign to bootcamp
6. Activate the agent

## Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/my-feature`
3. Write code with type hints and docstrings
4. Add tests: `python -m pytest tests/`
5. Commit with conventional commits: `python bin/git-agent commit -t feat -s "Add feature"`
6. Push and open a pull request

## License

MIT
