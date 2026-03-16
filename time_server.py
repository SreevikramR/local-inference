from datetime import datetime
from mcp.server.fastmcp import FastMCP

# Initialize a simple MCP server
mcp = FastMCP("TimeServer", host="0.0.0.0", port=3001)


@mcp.tool()
def get_current_time() -> str:
    """Get the current date and precise time."""
    # Returns the current time in ISO format (e.g., 2026-03-13T10:18:24)
    return datetime.now().isoformat()


if __name__ == "__main__":
    # Run the server over SSE so our microservice client can talk to it
    print("Starting Time MCP Server on port 3001...")
    mcp.run(transport="sse")
