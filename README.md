# Daily reports

A Telegram bot that collects daily work reports from employees, checks them with an LLM and stores them in Postgres. The manager reads the reports from Claude through an MCP server.

## Services

| Service | Purpose |
| --- | --- |
| `bot` | Telegram bot (polling), report collection and checks |
| `mcp` | MCP server on `/mcp`, token auth |
| `admin` | Admin panel, tokens and data |
| `migrate` | Applies Alembic migrations, then exits |
| `postgres` | Database |
| `caddy` | HTTPS reverse proxy for `mcp` |
| `backup` | Daily `pg_dump` |

## Run locally

```
cp .env.example .env
```

Fill in `BOT_TOKEN`, `OPENROUTER_API_KEY` and `MANAGER_TELEGRAM_ID`, then:

```
docker compose up -d --build
```

The admin panel is at https://<ADMIN_DOMAIN>/admin behind a login and password (locally https://admin.localhost/admin), and without a password at http://127.0.0.1:8001/admin. The MCP server is at http://127.0.0.1:8000/mcp and, through Caddy, at https://<MCP_DOMAIN>/mcp (locally https://mcp.localhost/mcp).

Caddy checks `ADMIN_USER` and `ADMIN_PASSWORD` with basic auth and hashes the password itself on start.

Use a long random password: the admin panel can delete data and issue MCP tokens. On a server the direct port 8001 stays bound to localhost and is still reachable through an SSH tunnel: `ssh -L 8001:127.0.0.1:8001 user@server`.

## Environment variables

All settings are in `.env`. Defaults are in `.env.example`.

| Variable | Meaning |
| --- | --- |
| `BOT_TOKEN` | Telegram bot token |
| `MANAGER_TELEGRAM_ID` | Telegram ID of the manager |
| `OPENROUTER_API_KEY` | OpenRouter key |
| `OPENROUTER_BASE_URL` | OpenRouter API URL |
| `LLM_MAX_TOKENS` | Token limit per LLM call |
| `MODEL_TRANSCRIBE`, `MODEL_FILTER`, `MODEL_CHECK`, `MODEL_COMPOSE` | Models for transcribing voice, filtering, checking and composing |
| `REASONING_FILTER`, `REASONING_CHECK`, `REASONING_COMPOSE` | Reasoning effort per step, empty means off |
| `S3_ENDPOINT_URL`, `S3_REGION` | S3-compatible storage for voice files, endpoint can stay empty for AWS |
| `S3_BUCKET` | Bucket for voice files, empty means voice files are not stored |
| `S3_PREFIX` | Base folder inside the bucket, files go to `<prefix>/voice/<date>/<employee_id>/<fragment_id>.ogg` |
| `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | S3 credentials |
| `TIMEZONE` | Time zone for deadlines |
| `WEEKEND_DAYS` | Days without reports, 0 is Monday |
| `MCP_DOMAIN` | Domain of the MCP server behind Caddy, `mcp.localhost` for local runs |
| `ADMIN_DOMAIN`, `ADMIN_USER`, `ADMIN_PASSWORD` | Domain, login and password for the admin panel behind Caddy |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Database credentials |

Compose builds `DATABASE_URL` from the `POSTGRES_*` variables. Outside compose, set `DATABASE_URL` yourself.

## Migrations

```
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "message"
```

## Tests and formatting

```
uv run pytest
uv run pytest -m live
uv run black .
```

`pytest` needs Docker (it starts a Postgres container) unless `TEST_DATABASE_URL` is set. `-m live` makes real OpenRouter calls and an upload to the configured S3 bucket.

## Deploy

Changes reach the server through pull requests into `main`. A pull request runs the tests. A merge into `main` runs the tests again, then GitHub Actions connects to the server over SSH and runs `git pull --ff-only origin main`, `docker compose build`, `docker compose run --rm migrate`, `docker compose up -d` and `docker image prune -f` in `/root/bruver-reports`.

Secrets: `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_SSH_KEY`. The `.env` file lives only on the server. To roll back, revert the pull request on GitHub and merge the revert.

## Backups

The `backup` service writes `backups/reports-YYYY-MM-DD.sql` next to `docker-compose.yml` once a day. Old files are not removed.

## Connect Claude

In Claude, add a custom connector with the URL `https://<MCP_DOMAIN>/mcp` and put `Authorization: Bearer <token>` in Request headers. Issue the token in the admin panel. It is shown once.
