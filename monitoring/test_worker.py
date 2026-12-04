
import sqlite3
import tempfile
import unittest

from datetime import datetime, timedelta, timezone
from pathlib import Path

from monitoring.worker import TelecomMonitoringWorker
from simulator.alarm_simulator import generate_alarm
from storage.database import TelecomDatabase


class TestMonitoringWorker(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

        self.db_path = (
            Path(self.temp_dir.name) / "monitoring_test.db"
        )

        self.database = TelecomDatabase(self.db_path)

        self.alarm = generate_alarm()
        self.alarm["alarm_id"] = "TEST-MONITOR-001"

        self.alarm["timestamp"] = datetime(
            2026, 11, 19, 10, 0,
            tzinfo=timezone(timedelta(hours=5))
        ).isoformat()

    def tearDown(self):
        self.temp_dir.cleanup()

    def make_worker(self, source, cycles_interval=0):
        return TelecomMonitoringWorker(
            database=self.database,
            alarm_source=source,
            interval=cycles_interval,
            sleep_fn=lambda seconds: None,
        )

    def test_one_alarm_creates_ticket(self):
        worker = self.make_worker(
            lambda: self.alarm.copy()
        )

        worker.run(max_cycles=1)

        self.assertEqual(self.database.get_alarm_count(), 1)
        self.assertEqual(self.database.get_incident_count(), 1)

    def test_duplicate_does_not_create_second_ticket(self):
        worker = self.make_worker(
            lambda: self.alarm.copy()
        )

        worker.run(max_cycles=2)

        self.assertEqual(self.database.get_alarm_count(), 1)
        self.assertEqual(self.database.get_incident_count(), 1)

    def test_restart_preserves_duplicate_detection(self):
        first = self.make_worker(
            lambda: self.alarm.copy()
        )

        first.run(max_cycles=1)

        # Reopen the existing database file.
        restarted_database = TelecomDatabase(self.db_path)

        second = TelecomMonitoringWorker(
            database=restarted_database,
            alarm_source=lambda: self.alarm.copy(),
            interval=0,
            sleep_fn=lambda seconds: None,
        )

        second.run(max_cycles=1)

        self.assertEqual(restarted_database.get_alarm_count(), 1)
        self.assertEqual(restarted_database.get_incident_count(), 1)

    def test_invalid_alarm_does_not_create_ticket(self):
        invalid = self.alarm.copy()
        invalid["duration_minutes"] = -5

        worker = self.make_worker(lambda: invalid.copy())

        worker.run(max_cycles=1)

        self.assertEqual(self.database.get_alarm_count(), 0)
        self.assertEqual(self.database.get_incident_count(), 0)

    def test_database_failure_is_not_silently_ignored(self):
        class FailedDatabase:
            attempts = 0

            def process_alarm(self, alarm):
                self.attempts += 1
                raise sqlite3.OperationalError(
                    "simulated database failure"
                )

        failed_database = FailedDatabase()

        worker = TelecomMonitoringWorker(
            database=failed_database,
            alarm_source=lambda: self.alarm.copy(),
            interval=0,
            max_retries=3,
            retry_delay=0,
            sleep_fn=lambda seconds: None,
        )

        with self.assertRaises(sqlite3.OperationalError):
            worker.run(max_cycles=1)

        self.assertEqual(failed_database.attempts, 3)
        self.assertFalse(worker.running)

    def test_no_alarm_does_not_create_ticket(self):
        worker = self.make_worker(lambda: None)

        worker.run(max_cycles=3)

        self.assertEqual(self.database.get_alarm_count(), 0)
        self.assertEqual(self.database.get_incident_count(), 0)


if __name__ == "__main__":
    unittest.main()
