import uvicorn

from daily_reports.apps.mcp.server import app
from daily_reports.config import settings


def main() -> None:
    uvicorn.run(app, host="0.0.0.0", port=settings.mcp_port)


if __name__ == "__main__":
    main()
