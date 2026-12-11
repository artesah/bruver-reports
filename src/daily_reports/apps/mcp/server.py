from fastmcp import FastMCP

from daily_reports.apps.mcp.auth import DbTokenVerifier
from daily_reports.apps.mcp.tools import read
from daily_reports.config import settings

mcp = FastMCP(
    "daily-reports",
    instructions=(
        "Read-only access to the daily work reports of one department's employees: "
        "who submitted a report on which day, the report text, and the reglament."
    ),
    auth=DbTokenVerifier(base_url=f"https://{settings.mcp_domain}"),
)
read.register(mcp)

app = mcp.http_app(
    path="/mcp",
    stateless_http=True,
    allowed_hosts=[settings.mcp_domain, "localhost", "127.0.0.1"],
)
