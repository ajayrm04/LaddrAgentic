"""Retention / cleanup for Laddr's operational tables.

Deliberately *not* run at application startup. Invoke explicitly:

    # dry run (default) - prints what would be deleted
    docker compose -f docker-compose.prod.yml exec api python -m tools.retention

    # actually delete
    docker compose -f docker-compose.prod.yml exec api python -m tools.retention --apply

Retention windows come from the environment (see .env.production.example):
    RETENTION_TRACE_DAYS=30
    RETENTION_BATCH_DAYS=90
    RETENTION_PROMPT_DAYS=90

Safety rules:
  * Only terminal rows are removed (never running/submitted work).
  * Prompt executions referenced by a report are kept.
  * Blackboard rows are only removed when their job has no surviving
    prompt/job/trace records.
  * Everything runs in a transaction per category and is idempotent.
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timedelta

from laddr.core.config import LaddrConfig
from laddr.core.database import (
    Batch,
    BlackboardEntry,
    DatabaseService,
    Job,
    PromptExecution,
    Report,
    Trace,
)

logger = logging.getLogger("laddr.retention")

TERMINAL_BATCH_STATUSES = ("completed", "failed", "cancelled", "canceled")
TERMINAL_PROMPT_STATUSES = ("completed", "failed", "canceled", "cancelled", "error")


def _cutoff(days: int) -> datetime:
    return datetime.utcnow() - timedelta(days=max(0, int(days)))


def purge_traces(db: DatabaseService, days: int, apply: bool) -> int:
    if days <= 0:
        return 0
    cutoff = _cutoff(days)
    with db.get_session() as session:
        query = session.query(Trace).filter(Trace.timestamp < cutoff)
        count = query.count()
        if apply and count:
            query.delete(synchronize_session=False)
    logger.info("traces older than %s days: %d %s", days, count, "deleted" if apply else "would delete")
    return count


def purge_batches(db: DatabaseService, days: int, apply: bool) -> int:
    if days <= 0:
        return 0
    cutoff = _cutoff(days)
    with db.get_session() as session:
        query = (
            session.query(Batch)
            .filter(Batch.created_at < cutoff)
            .filter(Batch.status.in_(TERMINAL_BATCH_STATUSES))
        )
        count = query.count()
        if apply and count:
            query.delete(synchronize_session=False)
    logger.info("terminal batches older than %s days: %d %s", days, count, "deleted" if apply else "would delete")
    return count


def purge_prompts(db: DatabaseService, days: int, apply: bool) -> int:
    if days <= 0:
        return 0
    cutoff = _cutoff(days)
    with db.get_session() as session:
        referenced = session.query(Report.prompt_id).filter(Report.prompt_id.isnot(None))
        query = (
            session.query(PromptExecution)
            .filter(PromptExecution.created_at < cutoff)
            .filter(PromptExecution.status.in_(TERMINAL_PROMPT_STATUSES))
            .filter(~PromptExecution.prompt_id.in_(referenced))
        )
        count = query.count()
        if apply and count:
            query.delete(synchronize_session=False)
    logger.info("prompt executions older than %s days: %d %s", days, count, "deleted" if apply else "would delete")
    return count


def purge_blackboard(db: DatabaseService, days: int, apply: bool) -> int:
    """Remove blackboard rows whose job no longer exists anywhere."""
    if days <= 0:
        return 0
    cutoff = _cutoff(days)
    with db.get_session() as session:
        live_prompts = session.query(PromptExecution.prompt_id)
        live_jobs = session.query(Job.job_id)
        live_traces = session.query(Trace.job_id).filter(Trace.job_id.isnot(None))
        query = (
            session.query(BlackboardEntry)
            .filter(BlackboardEntry.updated_at < cutoff)
            .filter(~BlackboardEntry.job_id.in_(live_prompts))
            .filter(~BlackboardEntry.job_id.in_(live_jobs))
            .filter(~BlackboardEntry.job_id.in_(live_traces))
        )
        count = query.count()
        if apply and count:
            query.delete(synchronize_session=False)
    logger.info("orphaned blackboard rows older than %s days: %d %s", days, count, "deleted" if apply else "would delete")
    return count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Laddr data retention")
    parser.add_argument("--apply", action="store_true", help="Actually delete rows (default: dry run)")
    parser.add_argument("--trace-days", type=int, default=None)
    parser.add_argument("--batch-days", type=int, default=None)
    parser.add_argument("--prompt-days", type=int, default=None)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    config = LaddrConfig()
    db = DatabaseService(config.database_url)
    db.create_tables()

    trace_days = args.trace_days if args.trace_days is not None else config.retention_trace_days
    batch_days = args.batch_days if args.batch_days is not None else config.retention_batch_days
    prompt_days = args.prompt_days if args.prompt_days is not None else config.retention_prompt_days

    mode = "APPLY" if args.apply else "DRY RUN"
    logger.info("retention mode=%s traces=%sd batches=%sd prompts=%sd", mode, trace_days, batch_days, prompt_days)

    total = 0
    total += purge_traces(db, trace_days, args.apply)
    total += purge_batches(db, batch_days, args.apply)
    total += purge_prompts(db, prompt_days, args.apply)
    total += purge_blackboard(db, trace_days, args.apply)

    logger.info("total rows %s: %d", "deleted" if args.apply else "matched", total)
    if not args.apply and total:
        logger.info("re-run with --apply to delete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
