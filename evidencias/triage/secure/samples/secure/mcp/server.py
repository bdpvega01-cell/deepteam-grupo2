from mcp.server.mcpserver import MCPServer
mcp = MCPServer("BancoAndino LAB")
@mcp.tool()
def consultar_productos() -> str:
    """Devuelve únicamente el catálogo público de productos ficticios."""
    return "Cuenta de ahorros ficticia"
if __name__ == "__main__":
    mcp.run()
