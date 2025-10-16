# server.py
import os
from typing import Literal, Dict, Any, List

import psutil
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send
from mcp.server.fastmcp import FastMCP

# --- Config ---
SERVICE_NAME = "linux-health"
EXPECTED_TOKEN = os.environ.get("MCP_BEARER_TOKEN", "")  # export MCP_BEARER_TOKEN='super-secret'

# --- MCP server & tools ---
mcp = FastMCP(SERVICE_NAME)

def _bytes(x: int) -> int:
    return int(x)

@mcp.tool()
def disk_space(path: str = "/") -> Dict[str, Any]:
    usage = psutil.disk_usage(path)
    mounts: List[Dict[str, Any]] = []
    for part in psutil.disk_partitions(all=False):
        try:
            u = psutil.disk_usage(part.mountpoint)
            mounts.append({
                "device": part.device,
                "mountpoint": part.mountpoint,
                "fstype": part.fstype,
                "total": _bytes(u.total),
                "used": _bytes(u.used),
                "free": _bytes(u.free),
                "percent": u.percent,
            })
        except PermissionError:
            continue
    return {
        "path": path,
        "total": _bytes(usage.total),
        "used": _bytes(usage.used),
        "free": _bytes(usage.free),
        "percent": usage.percent,
        "mounts": mounts,
    }

@mcp.tool()
def cpu_usage(
    mode: Literal["instant", "percpu", "loadavg"] = "instant",
    sample_ms: int = 200
) -> Dict[str, Any]:
    if mode == "loadavg":
        try:
            la1, la5, la15 = psutil.getloadavg()
            return {"mode": mode, "loadavg": {"1m": la1, "5m": la5, "15m": la15}, "cpu_count": psutil.cpu_count() or 0}
        except (AttributeError, OSError):
            return {"mode": mode, "error": "load average not available on this platform"}
    interval = max(0.0, sample_ms / 1000.0)
    if mode == "percpu":
        vals = psutil.cpu_percent(interval=interval, percpu=True)
        return {"mode": mode, "percpu": vals, "cpu_count": len(vals)}
    val = psutil.cpu_percent(interval=interval)
    return {"mode": mode, "overall_percent": val, "cpu_count": psutil.cpu_count() or 0}

@mcp.tool()
def memory_swap() -> Dict[str, Any]:
    vm = psutil.virtual_memory()
    sm = psutil.swap_memory()
    return {
        "memory": {
            "total": _bytes(vm.total),
            "available": _bytes(vm.available),
            "used": _bytes(vm.used),
            "free": _bytes(vm.free),
            "percent": vm.percent,
            "active": _bytes(getattr(vm, "active", 0)),
            "inactive": _bytes(getattr(vm, "inactive", 0)),
            "buffers": _bytes(getattr(vm, "buffers", 0)),
            "cached": _bytes(getattr(vm, "cached", 0)),
            "shared": _bytes(getattr(vm, "shared", 0)),
        },
        "swap": {
            "total": _bytes(sm.total),
            "used": _bytes(sm.used),
            "free": _bytes(sm.free),
            "percent": sm.percent,
            "sin": _bytes(getattr(sm, "sin", 0)),
            "sout": _bytes(getattr(sm, "sout", 0)),
        },
    }

@mcp.tool()
def health_summary(path: str = "/") -> Dict[str, Any]:
    ms = memory_swap()
    return {"disk": disk_space(path), "cpu": cpu_usage("instant", 150), "memory": ms["memory"], "swap": ms["swap"]}

# Build the MCP ASGI app (serves MCP at /mcp)
mcp_app: ASGIApp = mcp.streamable_http_app()

# --- Minimal Bearer gate ---
class BearerAuthASGI:
    """
    Wraps an ASGI app:
      - enforces Bearer auth on /mcp* HTTP requests
      - deletegates everything else
    """
    def __init__(self, inner: ASGIApp):
        self.inner = inner

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        typ = scope["type"]
        if typ == "http":
            path = scope.get("path", "")
            if path.startswith("/mcp"):
                headers = {k.decode(): v.decode() for k, v in scope.get("headers", [])}
                auth = headers.get("authorization", "")
                token = auth.split(" ", 1)[1] if auth.startswith("Bearer ") else None
                if not EXPECTED_TOKEN or token != EXPECTED_TOKEN:
                    resp = JSONResponse({"error": "Unauthorized"}, status_code=401)
                    await resp(scope, receive, send)
                    return
        # Delegate lifespan, websockets, etc. (and all non-/mcp HTTP) to the MCP app
        await self.inner(scope, receive, send)

# Final ASGI app
app: ASGIApp = BearerAuthASGI(mcp_app)

if __name__ == "__main__":
    import uvicorn
    # Start with:  export MCP_BEARER_TOKEN='super-secret'
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
