
import argparse
import json
import logging
import sqlite3
import time
import uuid

from datetime import datetime, timezone, timedelta
from monitoring.heartbeat import write_heartbeat

from simulator.alarm_simulator import (
    generate_alarm,
)
from storage.database import TelecomDatabase


logger = logging.getLogger("telecomops.monitoring")


class TelecomMonitoringWorker:
    """Poll a source and save alarms to SQLite."""

    def __init__(
        self,
        database,
        alarm_source,
        interval=5,
        max_retries=3,
        retry_delay=1,
        sleep_fn=time.sleep,
    ):
        if interval < 0:
            raise ValueError("Interval cannot be negative")

        if max_retries < 1:
            raise ValueError("max_retries must be at least 1")

        self.database = database
        self.alarm_source = alarm_source
        self.interval = interval
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.sleep_fn = sleep_fn
        self.running = False

    def process_with_retry(self, alarm):
        """Retry transient database failures using the same event."""

        for attempt in range(1, self.max_retries + 1):
            try:
                result = self.database.process_alarm(alarm)

                logger.info(
                    "alarm=%s status=%s",
                    alarm.get("alarm_id"),
                    result["status"],
                )

                return result

            except sqlite3.OperationalError:
                logger.exception(
                    "Database operation failed: attempt %s/%s",
                    attempt,
                    self.max_retries,
                )

                if attempt == self.max_retries:
                    raise

                self.sleep_fn(self.retry_delay)

    def run(self, max_cycles=None):
        """Run the monitoring loop."""

        if max_cycles is not None and max_cycles < 1:
            raise ValueError("max_cycles must be positive")

        self.running = True
        completed = 0

        try:
            while self.running:
                # Fetch one alarm from the configured source.
                alarm = self.alarm_source()
                result = None

                if alarm is not None:
                    result = self.process_with_retry(alarm)

                    print(json.dumps(result, indent=2))

                    if result["status"] in (
                        "REJECTED",
                        "CONFLICT",
                    ):
                        logger.warning(
                            "Alarm needs review: %s",
                            result,
                        )

                completed += 1
                write_heartbeat(result)

                if max_cycles is not None:
                    if completed >= max_cycles:
                        break

                if self.running:
                    self.sleep_fn(self.interval)

        except KeyboardInterrupt:
            logger.info("Monitoring stopped by user")

        finally:
            self.running = False
            logger.info(
                "Monitoring stopped after %s completed cycles",
                completed,
            )


def simulated_alarm_source():
    """Generate one new synthetic telecom alarm."""

    alarm = generate_alarm()

    # A new alarm event must receive a new identifier.
    alarm["alarm_id"] = f"ALM-{uuid.uuid4().hex[:12]}"

    alarm["timestamp"] = datetime.now(
        timezone(timedelta(hours=5))
    ).isoformat()

    return alarm


def main():
    parser = argparse.ArgumentParser(
        description="TelecomOps continuous alarm worker"
    )

    parser.add_argument(
        "--interval",
        type=float,
        default=5,
        help="Seconds between monitoring cycles",
    )

    parser.add_argument(
        "--cycles",
        type=int,
        default=None,
        help="Number of cycles; omit for continuous mode",
    )

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    database = TelecomDatabase()

    worker = TelecomMonitoringWorker(
        database=database,
        alarm_source=simulated_alarm_source,
        interval=args.interval,
    )

    logger.info("Starting TelecomOps monitoring worker")

    worker.run(max_cycles=args.cycles)


if __name__ == "__main__":
    main()
