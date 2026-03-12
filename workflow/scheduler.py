"""APScheduler daemon that runs the IPO analysis pipeline on a cron schedule."""
import asyncio
import logging

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from workflow.graph import run_pipeline

logger = logging.getLogger(__name__)


def run_now() -> None:
    """Synchronous wrapper — run the full pipeline immediately."""
    asyncio.run(run_pipeline())


def main() -> None:
    scheduler = BlockingScheduler(timezone="UTC")

    # Monday (0) and Thursday (3) at 01:30 UTC = 07:00 IST
    scheduler.add_job(
        run_now,
        trigger=CronTrigger(day_of_week="mon,thu", hour=1, minute=30, timezone="UTC"),
        id="ipo_analysis",
        name="IPO Analysis Pipeline",
        replace_existing=True,
    )

    logger.info("Scheduler started — next runs: Mon/Thu at 07:00 IST (01:30 UTC)")
    logger.info("Press Ctrl+C to stop")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    )
    main()
