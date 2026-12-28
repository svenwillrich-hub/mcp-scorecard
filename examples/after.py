"""The same server, written for a reader that knows nothing but these texts."""

from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

mcp = MCPServer("orders-after")
READ = ToolAnnotations(read_only_hint=True)
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True)
CANCEL = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True)

OrderId = Annotated[str, Field(description="Order number, for example O-2026-0042")]


@mcp.tool(annotations=READ)
def search_orders(
    text: Annotated[str, Field(description="Customer name or product, partial words are fine")],
    limit: Annotated[int, Field(ge=1, le=50, description="Maximum number of results")] = 10,
) -> list[str]:
    """Find order numbers when the user only knows a customer or a product. Newest first."""
    return []


@mcp.tool(annotations=READ)
def get_order(order_id: OrderId) -> dict[str, str]:
    """Show status, positions and delivery date of one order whose number is known."""
    return {}


@mcp.tool(annotations=WRITE)
def set_delivery_option(
    order_id: OrderId, option: Literal["standard", "express", "pickup"]
) -> str:
    """Change how an order is delivered. Possible until the parcel is handed over."""
    return "ok"


@mcp.tool(annotations=CANCEL)
def cancel_order(order_id: OrderId) -> str:
    """Cancel an order for good. Confirm the number with the user first, it cannot be undone."""
    return "ok"


if __name__ == "__main__":
    mcp.run()
