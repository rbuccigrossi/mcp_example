# client.py
import os
import json
import asyncio
from typing import Any

from mcp import ClientSession, types
from mcp.client.streamable_http import streamablehttp_client

MCP_URL = os.environ.get("MCP_URL", "http://localhost:8000/mcp")
MCP_TOKEN = os.environ.get("MCP_BEARER_TOKEN", "super-secret")  # set in your shell

async def main() -> None:
    # Attach bearer token via headers; supported by the Python SDK transport.
    # Example of passing headers has been discussed/confirmed in SDK issues.
    headers = {"Authorization": f"Bearer {MCP_TOKEN}"}

    async with streamablehttp_client(MCP_URL, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            # Initialize MCP session (negotiates capabilities, session id, etc.)
            await session.initialize()

            # 1) List tools
            tools = await session.list_tools()
            print("Available tools:")
            for t in tools.tools:
                # name + (optional) description if present
                desc = f" — {t.description}" if getattr(t, "description", None) else ""
                print(f"  • {t.name}{desc}")

            # 2) Call health_summary (adjust 'path' if you want a specific mount)
            print("\nCalling health_summary…\n")
            result = await session.call_tool("health_summary", arguments={"path": "/"})

            # Result can be structured JSON (preferred) or text blocks.
            # FastMCP returns JSON as `structuredContent` for typed tools.
            payload: Any = getattr(result, "structuredContent", None)
            if payload is None:
                # Fallback: try to extract text content
                for c in result.content:
                    if isinstance(c, types.TextContent):
                        print(c.text)
                return
            # print(json.dumps(payload,indent=2,sort_keys=True))

            # Pretty print a quick summary
            payload = payload["result"]
            disk = payload.get("disk", {})
            cpu = payload.get("cpu", {})
            mem = payload.get("memory", {})
            swp = payload.get("swap", {})

            def fmt_bytes(n: int | None) -> str:
                if not isinstance(n, int):
                    return "n/a"
                for unit in ["B", "KB", "MB", "GB", "TB"]:
                    if n < 1024:
                        return f"{n:.0f} {unit}"
                    n /= 1024
                return f"{n:.0f} PB"

            print("== DISK ==")
            print(f"path: {disk.get('path','/')}  used: {fmt_bytes(disk.get('used'))} / {fmt_bytes(disk.get('total'))}  ({disk.get('percent','?')}%)")
            if "mounts" in disk:
                print(f"mounts: {len(disk['mounts'])} total")

            print("\n== CPU ==")
            if "overall_percent" in cpu:
                print(f"overall: {cpu['overall_percent']}%  (cpus: {cpu.get('cpu_count', '?')})")
            elif "loadavg" in cpu:
                la = cpu["loadavg"]
                print(f"loadavg: 1m={la.get('1m')} 5m={la.get('5m')} 15m={la.get('15m')}  (cpus: {cpu.get('cpu_count','?')})")

            print("\n== MEMORY ==")
            print(f"mem: used {fmt_bytes(mem.get('used'))} / {fmt_bytes(mem.get('total'))}  ({mem.get('percent','?')}%)")
            print(f"swap: used {fmt_bytes(swp.get('used'))} / {fmt_bytes(swp.get('total'))}  ({swp.get('percent','?')}%)")

if __name__ == "__main__":
    asyncio.run(main())
