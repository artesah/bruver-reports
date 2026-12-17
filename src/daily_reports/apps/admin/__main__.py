import uvicorn

from daily_reports.apps.admin.app import app


def main() -> None:
    uvicorn.run(app, host="0.0.0.0", port=8001, forwarded_allow_ips="*")


if __name__ == "__main__":
    main()
