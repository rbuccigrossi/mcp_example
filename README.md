# MCP Linux Health Example

A minimal **Model Context Protocol (MCP)** example with:

* **`server.py`** — an MCP server exposing Linux health tools (disk, CPU, memory/swap)
* **`client.py`** — a Python client that connects over **Streamable HTTP**, lists tools, and calls `health_summary`

Auth is a simple shared **Bearer token** checked at the HTTP layer.

---

## What is this?

* **MCP** defines how agents/LLMs discover and call external **tools** over a consistent protocol.
* This example publishes three tools via MCP:
  * `disk_space(path="/")`
  * `cpu_usage(mode="instant"|"percpu"|"loadavg", sample_ms=200)`
  * `memory_swap()`
  * plus a convenience tool: `health_summary(path="/")`

The **client** shows how to connect, list tools, and call `health_summary`.

---

## Requirements

* Python 3.10+
* Linux (tools use `psutil` against Linux APIs; they’ll “mostly” work elsewhere but loadavg etc. are Linux-centric)

Install deps:

```bash
pip install "mcp[cli]" uvicorn psutil starlette
```

---

## Quick start

### 1) Set a shared token and run the server

```bash
export MCP_BEARER_TOKEN='super-secret'   # choose your own
uvicorn server:app --host 0.0.0.0 --port 8000
```

By default, the MCP endpoint is at **`/mcp`**.

### 2) Run the client

```bash
export MCP_URL="http://localhost:8000/mcp"
export MCP_BEARER_TOKEN="super-secret"
python client.py
```

You should see something like:

```
Available tools:
  • disk_space — Report disk usage...
  • cpu_usage — CPU usage...
  • memory_swap — Memory and swap usage...
  • health_summary — Convenience tool...

Calling health_summary…

== DISK ==
path: /  used: 42 GB / 100 GB  (42%)
mounts: 3 total

== CPU ==
overall: 7.3%  (cpus: 8)

== MEMORY ==
mem: used 6 GB / 31 GB  (22%)
swap: used 0 GB / 2 GB  (0%)
```

---

## Configuration

Environment variables:

* **`MCP_BEARER_TOKEN`** — required on both server and client.
* **`MCP_URL`** — client target (default: `http://localhost:8000/mcp`).

---

## How it works (in short)

* **JSON-RPC 2.0** is the base message format.
* **MCP** adds lifecycle (initialize, shutdown), tool discovery (`tools/list`), and tool invocation (`tools/call`) over that.
* We use the MCP SDK’s **Streamable HTTP** transport on both ends:

  * `server.py` exposes an ASGI app via `mcp.streamable_http_app()`.
  * `client.py` connects with `streamablehttp_client(...)` and a `ClientSession`.

**Auth:** A tiny ASGI wrapper checks the `Authorization: Bearer <token>` header for `/mcp*` requests and otherwise delegates directly to the MCP app. (All non-HTTP events, including **lifespan**, pass straight through so the MCP task group is properly initialized.)

---

## Customizing tools

All tools are decorated with `@mcp.tool()` and return JSON-serializable payloads.
Add your own functions the same way; they’ll automatically show up in `tools/list`.

Example (sketch):

```python
@mcp.tool()
def hostname() -> str:
    import socket
    return socket.gethostname()
```

---

## Troubleshooting

**500 on `POST /mcp` during `initialize()`**

* Ensure the server **isn’t** wrapped in middleware that consumes/blocks streaming bodies.
* This example avoids Starlette routing/mounting; we wrap only with a tiny ASGI gate that leaves lifespan intact.

**401 Unauthorized**

* Check the `MCP_BEARER_TOKEN` matches on both sides.
* Confirm your client is targeting the correct path: `MCP_URL=http://<host>:8000/mcp`.

**Windows client to Linux server**

* That’s fine. The server gathers metrics on the *server* host; the client can run anywhere that can reach it.

**Want TLS/JWT/OAuth2?**

* Put the MCP app behind a reverse proxy (Caddy/NGINX/API Gateway) and terminate TLS/auth there, or expand the ASGI gate.

---

## Production notes (optional)

* Run `uvicorn` behind a process manager (systemd, supervisord) and a TLS proxy.
* Consider rate limiting and structured logging.
* If you need more endpoints (e.g., `/healthz`), add a proxy/router in front of the MCP ASGI app rather than mounting inside it.



