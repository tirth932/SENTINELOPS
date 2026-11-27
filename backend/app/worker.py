"""arq worker. Incident graphs run here, not inside the API process."""

from arq.connections import RedisSettings

from app.config import get_settings
from app.logging import setup_logging
from app.services.runs import close_checkpointer, execute_run, open_checkpointer, resume_run


async def startup(ctx: dict) -> None:
    import redis.asyncio as redis

    setup_logging()
    ctx["redis"] = redis.from_url(get_settings().redis_url, decode_responses=True)
    ctx["graph_ready"] = await open_checkpointer()


async def shutdown(ctx: dict) -> None:
    client = ctx.get("redis")
    if client is not None:
        await client.aclose()
    await close_checkpointer()


async def run_investigation(ctx: dict, run_id: str) -> None:
    await execute_run(run_id, redis=ctx.get("redis"))


async def resume_investigation(ctx: dict, run_id: str, decision: dict) -> None:
    await resume_run(run_id, decision, redis=ctx.get("redis"))


async def process_attachment(ctx: dict, attachment_id: str) -> None:
    from app.services.uploads import extract_attachment

    await extract_attachment(attachment_id, redis=ctx.get("redis"))


class WorkerSettings:
    functions = [run_investigation, resume_investigation, process_attachment]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    on_startup = startup
    on_shutdown = shutdown
    job_timeout = get_settings().run_timeout_seconds
    max_jobs = 4
