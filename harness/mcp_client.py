"""MCP client helpers for the PLE harness.

Thin wrapper over taskbridge.MCPClient: connect to every MCP server the task
declares, list its tools once, and expose a small call interface the worker
can use. No model logic here — the worker decides which tool to call; this
module only speaks the protocol.

Usage inside serve.py:
    mcp = await connect_all(session)
    # mcp.servers: {name: {"client": MCPClient, "tools": [tool, ...]}}
    result = await mcp.call("apps", "read_document", {"path": "..."})
"""

import taskbridge


class MCPHub:
    def __init__(self, session):
        self.session = session
        self.servers = {}

    async def connect_all(self):
        """Initialize every declared MCP server and list its tools."""
        for server in self.session.mcp_servers:
            name = server.get("name") or "server"
            url = server.get("url") or ""
            if not url:
                continue
            try:
                client = taskbridge.MCPClient(self.session, url)
                await client.initialize()
                tools = await client.list_tools()
                self.servers[name] = {"client": client, "tools": tools, "url": url}
                await self.session.log(
                    f"mcp: {name} connected, {len(tools)} tools"
                )
            except Exception as exc:  # noqa: BLE001 - one dead server must not kill the run
                await self.session.log(f"mcp: {name} failed: {exc}")
        return self

    def tool_catalog(self):
        """One-line-per-tool catalog, sized for a system prompt."""
        lines = []
        for name, entry in self.servers.items():
            lines.append(f"server {name}: {entry['url']}")
            for tool in entry["tools"]:
                schema = tool.get("inputSchema") or {}
                props = list((schema.get("properties") or {}).keys())
                lines.append(
                    f"  {name}.{tool['name']}({', '.join(props)}): "
                    f"{tool.get('description', '')[:200]}"
                )
        return lines

    async def call(self, server_name, tool_name, arguments):
        """Call one MCP tool. Returns the raw tools/call result dict."""
        entry = self.servers.get(server_name)
        if entry is None:
            raise taskbridge.TaskError(f"no MCP server named {server_name!r}")
        return await entry["client"].call_tool(tool_name, arguments)


async def connect_all(session):
    """Connect to all of the task's MCP servers; returns an MCPHub."""
    hub = MCPHub(session)
    return await hub.connect_all()
