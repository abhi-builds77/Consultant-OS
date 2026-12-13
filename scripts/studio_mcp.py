"""Optional private, read-only project tools. Exclude transcripts and internal model traces."""

import os

import httpx
from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel

mcp = MCPServer("ConsultantOS projects")


class Project(BaseModel):
    id: int
    name: str
    rate: float


class Approved(BaseModel):
    id: int
    deliverables: dict[str, str]
    hours: float
    cost: float


async def load(project_id: int, path: str = "") -> dict:
    async with httpx.AsyncClient(
        auth=("admin", os.environ["ADMIN_PIN"]) if os.getenv("ADMIN_PIN") else None, timeout=15
    ) as client:
        r = await client.get(
            os.getenv("STUDIO_URL", "http://127.0.0.1:8103") + f"/projects/{project_id}" + path
        )
        r.raise_for_status()
        return r.json()


@mcp.tool()
async def project_info(project_id: int) -> Project:
    """Read one client project and its configured hourly rate."""
    return Project.model_validate(await load(project_id))


@mcp.tool()
async def approved_scope(project_id: int) -> Approved:
    """Read only the current approved baseline for one project."""
    data = await load(project_id, "/approved")
    scope = data["scope"]
    return Approved(
        id=data["id"],
        deliverables={r["id"]: r["text"] for r in scope["requirements"]},
        hours=scope["totals"]["likely"],
        cost=scope["cost"],
    )


if __name__ == "__main__":
    mcp.run()
