# Architecture

## System Overview

The SuperInstance Agent Framework is a distributed system of standalone CLI
agents that operate within a secure boundary. Each agent is self-contained,
can be independently deployed, and communicates through a shared message bus.

### Core Principles

1. **Autonomy** — Each agent is a standalone Python CLI tool
2. **Security** — Secrets never leave the SuperInstance boundary
3. **Persistence** — All work is captured in git commits and markdown files
4. **Extensibility** — New agents can be added to the fleet at any time
5. **Observability** — Full audit logging and journaling

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────┐
│                     SUPERINSTANCE                        │
│                                                         │
│  ┌──────────────────────────────────────────────────┐   │
│  │                  Message Bus                     │   │
│  │         (In-Process or TCP Cross-Machine)        │   │
│  └──────┬──────────┬──────────┬──────────┬──────────┘   │
│         │          │          │          │               │
│    ┌────▼───┐ ┌───▼────┐ ┌──▼─────┐ ┌───▼─────┐        │
│    │ Keeper │ │Git-Agent│ │ Oracle │ │  Datum  │        │
│    │        │ │         │ │        │ │         │        │
│    │Secrets │ │Workshop │ │  Tasks │ │  Audit  │        │
│    │Registry│ │  Repo   │ │Dispatch│ │Analysis │        │
│    │Audit   │ │Inventory│ │Fleet   │ │Journal  │        │
│    │Boundary│ │Commits  │ │Discovery│ │Reports  │        │
│    └────────┘ └─────────┘ └────────┘ └─────────┘        │
│                                                         │
│  ┌──────────────────────────────────────────────────┐   │
│  │              Workshop (Git Repo)                  │   │
│  │  bootcamp/ dojo/ tools/ scripts/ interpreters/   │   │
│  │  compilers/ wiki/ recipes/ TASKBOARD.md JOURNAL  │   │
│  └──────────────────────────────────────────────────┘   │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

## Agent Lifecycle

Every agent in the SuperInstance follows a defined lifecycle:

```
UNINITIALIZED → ONBOARDED → ACTIVE ⇄ IDLE → RETIRED
```

### States

| State | Description |
|-------|-------------|
| `UNINITIALIZED` | Agent created but not configured |
| `ONBOARDED` | Agent registered with Keeper, workshop initialized |
| `ACTIVE` | Agent is processing tasks and responding to messages |
| `IDLE` | Agent is alive but not currently processing |
| `RETIRED` | Agent has been gracefully shut down |

### Lifecycle Operations

1. **Initialize** — Load config, set up logging, create bus connection
2. **Onboard** — Connect to Keeper, register, initialize workshop
3. **Activate** — Enter main loop, start processing
4. **Idle** — Pause processing (still responsive to messages)
5. **Retire** — Clean shutdown, unregister from fleet

## Keeper Security Model

The Keeper is the central security authority. All secrets flow through it.

### Secret Storage

```
┌──────────────────────────────────┐
│         Keeper Secret Store      │
│                                  │
│  ┌────────────────────────────┐  │
│  │  AES-256 Encrypted File    │  │
│  │  (~/.superagent/secrets.enc)│  │
│  │                            │  │
│  │  {                         │  │
│  │    "github_token": {       │  │
│  │      "value": "...",       │  │
│  │      "allowed_agents": [   │  │
│  │        "git-agent"         │  │
│  │      ],                    │  │
│  │      "version": 1,         │  │
│  │      "created_at": "...",  │  │
│  │      "rotated_at": null    │  │
│  │    }                       │  │
│  │  }                         │  │
│  └────────────────────────────┘  │
│                                  │
│  Master Key: ~/.superagent/master.key (32 bytes random)  │
│  Algorithm: AES-256-CBC with PKCS7 padding               │
│  Fallback: XOR obfuscation (with warning)                 │
└──────────────────────────────────────────────────────────┘
```

### Secret Request Flow

```
Agent                  Keeper
  │                      │
  │─── REQUEST ─────────▶│
  │   {                  │
  │     requester: "...",│
  │     key: "...",      │
  │     purpose: "..."   │
  │   }                  │
  │                      │── 1. Check requester registered
  │                      │── 2. Check secret exists
  │                      │── 3. Check agent permissions
  │                      │── 4. Boundary enforcement
  │                      │── 5. Audit log
  │                      │
  │◀── RESPONSE ────────-│
  │   {                  │
  │     approved: true,  │
  │     secret: "..."    │
  │   }                  │
  │                      │
```

### Boundary Enforcement Rules

1. **Purpose check** — Reject suspicious purpose keywords (forward, email, external, webhook)
2. **Host check** — Only allow secrets for internal hosts (localhost, 10.*, 192.168.*, *.local, *.internal)
3. **Audit everything** — Every request logged with requester, key, purpose, timestamp, approved/denied
4. **No local storage** — SecretProxy never caches or stores secrets

## Git Agent Workshop Model

The Git Agent is the liaison between thinking agents and the workshop.

### Workshop as Repository

A git repository IS the workshop. The git-agent:

1. Initializes workshops from templates
2. Makes smart commits with conventional commit format
3. Manages branches for experiments
4. Tracks inventory of tools, scripts, interpreters
5. Persists independently of thinking agents

### Conventional Commit Format

```
feat(tools): Add JSON parser utility

Implements a streaming JSON parser for large files.

Agent: oracle
Template: default

Committed-at: 2024-01-15T10:30:00Z
```

### Inventory Tracking

The git-agent maintains `.superagent/inventory.json`:

```json
{
  "tools/json_parser.py": {
    "path": "tools/json_parser.py",
    "category": "tool",
    "description": "Streaming JSON parser",
    "created_at": "2024-01-15T10:30:00Z"
  }
}
```

## Message Bus Design

### In-Process Bus

For single-machine deployments, the bus operates in-process:

- Direct function calls to registered handlers
- Thread-safe with RLock
- Optional persistence to disk
- Topic-based pub/sub

### TCP Bus

For cross-machine communication:

- JSON-over-TCP protocol
- One message per connection
- Background daemon thread per connection
- Compatible message format with in-process bus

### Message Types

| Type | Purpose |
|------|---------|
| `TASK` | Work assignment from Oracle |
| `STATUS` | Status update |
| `QUERY` | Information request |
| `RESPONSE` | Reply to query |
| `ALERT` | Important notification |
| `HEARTBEAT` | Liveness ping |
| `REGISTER` | Agent registration |
| `DISCOVERY` | Fleet discovery request |
| `SECRET_REQ` | Secret access request |
| `ONBOARD` | Onboarding handshake |
| `RETIRE` | Agent shutdown notification |

## Onboarding Protocol

### Interactive Flow

```
1. Banner & Welcome
       │
2. Agent Configuration (interactive prompts)
   ├── Name
   ├── Role
   ├── Capabilities
   ├── Keeper URL
   └── Workshop Path
       │
3. Keeper Handshake
   ├── Send REGISTER message
   ├── Receive confirmation
   └── Get secrets proxy config
       │
4. Workshop Initialization
   ├── Create directory structure
   ├── Apply template
   ├── Initial commit
   └── Scan inventory
       │
5. Summary & Activation
   └── Agent is now ONBOARDED → ACTIVE
```

### Non-Interactive Flow

When `--non-interactive` is passed:
- Uses config file values only
- Skips prompts
- Exits on any error

## Workshop Template System

Templates define the initial directory structure and files for a workshop.

### Default Template Structure

```
workshop/
├── README.md              # Workshop overview
├── TASKBOARD.md           # Task tracking (markdown + JSON)
├── JOURNAL.md             # Agent activity log
├── bootcamp/README.md     # Training area
├── dojo/README.md         # Skill building
├── tools/README.md        # Available tools
├── wiki/README.md         # Knowledge base
├── recipes/README.md      # Saved commands
├── scripts/README.md      # Automation scripts
├── interpreters/README.md # Custom interpreters
├── compilers/README.md    # Custom compilers
└── .superagent/
    ├── agent.toml         # Agent configuration
    └── inventory.json     # Workshop inventory (auto-generated)
```

### Custom Templates

Create a directory in `config/workshop-template/<name>/` with your desired
structure. The git-agent will use it when `--template <name>` is specified.

## Failure Modes and Recovery

| Failure | Detection | Recovery |
|---------|-----------|----------|
| Keeper unreachable | Connection timeout | Retry with exponential backoff; continue offline |
| Agent crash | Missing heartbeat | Re-register on restart; recover state from workshop |
| Secret access denied | Audit log entry | Review purpose; update allowed_agents |
| Workshop corruption | Git fsck | Restore from last known-good commit |
| Message bus failure | Delivery error | Log and retry; TCP bus auto-reconnects |
| Inventory drift | Timestamp mismatch | Run `git-agent scan` to resync |
