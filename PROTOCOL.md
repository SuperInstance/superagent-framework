# SuperInstance Agent Protocol

## Overview

This document defines the inter-agent communication protocol used within
the SuperInstance ecosystem. All agents communicate through the MessageBus
using structured JSON messages.

## Message Format

Every message on the bus is a JSON object with the following fields:

```json
{
  "id": "abc123def456",
  "type": "task",
  "sender": "oracle",
  "recipient": "datum",
  "subject": "run workshop audit",
  "body": {
    "task_id": "TASK-001",
    "audit_type": "workshop"
  },
  "timestamp": 1713000000.0,
  "in_reply_to": ""
}
```

### Fields

| Field | Type | Description |
|-------|------|-------------|
| `id` | string | Unique message identifier (12-char hex) |
| `type` | string | Message type enum (see below) |
| `sender` | string | Name of the sending agent |
| `recipient` | string | Target agent name, or `*` for broadcast |
| `subject` | string | Short subject line |
| `body` | object | Arbitrary message payload |
| `timestamp` | float | Unix timestamp of creation |
| `in_reply_to` | string | ID of the message this replies to (empty if not a reply) |

## Message Types

### TASK — Work Assignment
Sent by Oracle to a thinking agent when dispatching a task.

```json
{
  "type": "task",
  "sender": "oracle",
  "recipient": "datum",
  "subject": "task:TASK-001",
  "body": {
    "task_id": "TASK-001",
    "title": "Audit workshop structure",
    "description": "Check all required directories exist",
    "priority": "HIGH"
  }
}
```

### STATUS — Status Update
Sent by any agent to report its current state.

```json
{
  "type": "status",
  "sender": "datum",
  "recipient": "*",
  "subject": "status update",
  "body": {
    "state": "active",
    "current_task": "TASK-001",
    "progress": 0.5
  }
}
```

### QUERY — Information Request
Sent to request data from another agent.

```json
{
  "type": "query",
  "sender": "oracle",
  "recipient": "datum",
  "subject": "query:audit_results",
  "body": {
    "query_type": "audit",
    "path": "./workshop"
  }
}
```

### RESPONSE — Reply to Query
Sent in reply to a QUERY message.

```json
{
  "type": "response",
  "sender": "datum",
  "recipient": "oracle",
  "subject": "response:abc123def456",
  "body": {
    "in_reply_to": "abc123def456",
    "query": "audit",
    "report": "# Audit Report\n..."
  }
}
```

### ALERT — Urgent Notification
Broadcast to all agents for important events.

```json
{
  "type": "alert",
  "sender": "keeper",
  "recipient": "*",
  "subject": "boundary violation attempt",
  "body": {
    "agent": "malicious-agent",
    "secret": "github_pat",
    "destination": "pastebin.com",
    "action": "denied"
  }
}
```

### HEARTBEAT — Liveness Ping
Sent periodically by agents to prove they're alive.

```json
{
  "type": "heartbeat",
  "sender": "datum",
  "recipient": "*",
  "subject": "heartbeat",
  "body": {
    "role": "datum",
    "capabilities": ["audit", "analyze", "journal"],
    "uptime": 3600
  }
}
```

### SECRET_REQ — Secret Request (Agent → Keeper)
Sent through the SecretProxy to request a secret.

```json
{
  "type": "secret_req",
  "sender": "datum",
  "recipient": "keeper",
  "subject": "secret request",
  "body": {
    "key": "github_pat",
    "purpose": "push commits to internal repo",
    "ttl": 300
  }
}
```

### SECRET_RES — Secret Response (Keeper → Agent)
Keeper's response to a secret request.

```json
{
  "type": "secret_res",
  "sender": "keeper",
  "recipient": "datum",
  "subject": "secret response",
  "body": {
    "approved": true,
    "value": "ghp_actual_token_value",
    "ttl": 300,
    "access_count": 5
  }
}
```

## Keeper HTTP API

The Keeper exposes an HTTP API on port 7742 (default).

### POST /api/agents/register
Register a new agent.

Request:
```json
{"agent_id": "abc", "name": "datum", "role": "datum", "capabilities": ["audit"]}
```

Response:
```json
{"ok": true, "registered": true, "agent_id": "abc"}
```

### POST /api/secrets/get
Request a secret (proxied through SecretProxy).

Request:
```json
{"agent": "datum", "key": "github_pat", "purpose": "git push", "ttl": 300}
```

Response:
```json
{"approved": true, "value": "ghp_token", "ttl": 300}
```

### POST /api/secrets/set
Store a secret (human/operator only).

Request:
```json
{"key": "github_pat", "value": "ghp_token", "description": "GitHub PAT"}
```

### POST /api/secrets/delete
Delete a secret.

### GET /api/secrets
List stored secret keys (values not included).

### GET /api/agents
List all registered agents.

### GET /api/audit/{n}
Get last `n` audit log entries.

### GET /api/health
Health check.

## Keeper Handshake Protocol

When an agent onboards:

1. Agent sends POST to `/api/agents/register` with its identity
2. Keeper validates the request and creates an AgentRecord
3. Keeper returns `{ok: true, registered: true}`
4. Agent transitions to ONBOARDED state
5. Agent can now request secrets via `/api/secrets/get`

If the Keeper is unreachable, the agent enters standalone mode and falls
back to environment variables for secrets (with audit warnings).

## Boundary Enforcement Rules

The Keeper enforces these rules on every secret request:

1. **Agent must be registered** — unregistered agents are denied
2. **Purpose must be stated** — empty purposes are denied
3. **TTL must be reasonable** — max 3600 seconds
4. **Destination must be internal** — checked against:
   - Internal domains: `localhost`, `127.0.0.1`, `::1`, `0.0.0.0`
   - Blocked patterns: `pastebin.com`, `gist.github.com/public`,
     `discord.com/api`, `slack.com/api`, `telegram.org`, `webhook.site`
5. **Fail-closed** — unknown destinations are denied by default

Every request (approved or denied) is recorded in the audit log.
