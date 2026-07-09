# Local Runbook

This guide covers setting up and running JobHuntingAiSecretary V3 (Ai Secretary) in a local development environment.

## Prerequisites

- macOS/Linux/WSL
- Python 3.9+
- PostgreSQL 15+ (with `pgvector` extension installed)
- [uv](https://github.com/astral-sh/uv) (for ultra-fast dependency management)

## Clone & Setup

```bash
git clone https://github.com/your-org/jobhunting-ai-secretary.git
cd jobhunting-ai-secretary
```

## Install Dependencies with `uv`

```bash
uv venv
source .venv/bin/activate
uv pip install -e .
uv pip install -r requirements.txt  # Or however dependencies are defined
```

## Create `.env` from `.env.example`

```bash
cp .env.example .env
```
Edit `.env` and fill in the required variables. Refer to [RUNTIME_CONFIGURATION.md](./RUNTIME_CONFIGURATION.md) for details. Do not commit `.env`.

## PostgreSQL & pgvector Setup

Ensure PostgreSQL is running locally or via Docker.
If using Docker, start a Postgres container with pgvector:
```bash
docker run --name pgvector-db -e POSTGRES_PASSWORD=postgres -p 5432:5432 -d ankane/pgvector
```
Create a local database:
```bash
psql -U postgres -h localhost -c "CREATE DATABASE aisecondary;"
```
Connect and enable pgvector:
```bash
psql -U postgres -h localhost -d aisecondary -c "CREATE EXTENSION IF NOT EXISTS vector;"
```
Set your `DATABASE_URL` in `.env`:
```text
DATABASE_URL=postgresql+psycopg2://<postgres_user>:<postgres_pass>@localhost:5432/aisecondary
```

## Run Migrations

To initialize or upgrade your local database schema:
```bash
alembic upgrade head
```

## Run Tests

We use the standard `unittest` framework (though tests can be run via pytest if installed):
```bash
python3 -m unittest discover tests
```

## Run Debug Checks

The project includes a suite of safety and debug checks that you should run before starting the agent:
```bash
python3 scripts/run_all_debug_checks.py
```
*Note: Some checks safely skip if they cannot detect `langgraph` or database connectivity, ensuring the build doesn't break prematurely. Read the output closely.*

## Start Telegram Bot in Polling Mode

Once all tests pass, start the agent in polling mode to listen for messages from Telegram:
```bash
python3 -m app.main
```

## Common Issues

- **Database Connection Refused:** Make sure your Postgres container or service is actually running and the credentials in `.env` match.
- **pgvector Extension Missing:** Alembic migrations might fail if the `vector` extension is not created. Run `CREATE EXTENSION IF NOT EXISTS vector;` in psql.
- **Dependency Issues (e.g., langgraph not found):** Ensure you've activated the `uv` virtual environment and installed the dependencies.
- **Missing Token Error:** Ensure `TELEGRAM_BOT_TOKEN` is set.

## How to Switch Models Using Sprint Files

You can modify the LLM models used by the application by updating the following environment variables in your `.env` file:
- `LLM_MODEL_ROUTING`: Determines which model is used to categorize the request and pick a tool (e.g., `gpt-4o`).
- `LLM_MODEL_EXTRACTION`: Determines which model is used for data extraction (e.g., `gpt-4o-mini`).
- `LLM_MODEL_FINAL`: Determines which model is used to draft the final response to the user.
