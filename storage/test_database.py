
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from simulator.alarm_processor import make_alarm
from storage.database import TelecomDatabase


class TestTelecomDatabase(unittest.TestCase):

    def setUp(self):
        # Create an isolated temporary test directory.
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = (
            Path(self.temp_dir.name) / "test_telecomops.db"
        )

        self.database = TelecomDatabase(self.db_path)

        base_time = datetime(
            2026, 11, 19, 10, 0,
            tzinfo=timezone(timedelta(hours=5))
        )

        self.alarm = make_alarm(
            base_time,
            "TEST-1001",
            "PK-ISB-102",
            "POWER_FAILURE",
            "OFFLINE",
            12,
            1500
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_new_alarm_creates_incident(self):
        result = self.database.process_alarm(self.alarm)

        self.assertEqual(result["status"], "PROCESSED")
        self.assertEqual(result["priority"], "CRITICAL")
        self.assertEqual(self.database.get_alarm_count(), 1)
        self.assertEqual(self.database.get_incident_count(), 1)

    def test_duplicate_does_not_create_new_ticket(self):
        self.database.process_alarm(self.alarm)

        result = self.database.process_alarm(self.alarm.copy())

        self.assertEqual(result["status"], "DUPLICATE")
        self.assertEqual(self.database.get_alarm_count(), 1)
        self.assertEqual(self.database.get_incident_count(), 1)

    def test_restart_preserves_records(self):
        self.database.process_alarm(self.alarm)

        # Simulate a restarted application opening the same file.
        restarted_database = TelecomDatabase(self.db_path)

        self.assertEqual(restarted_database.get_alarm_count(), 1)

        result = restarted_database.process_alarm(self.alarm)

        self.assertEqual(result["status"], "DUPLICATE")
        self.assertEqual(restarted_database.get_incident_count(), 1)

    def test_conflicting_event_id(self):
        self.database.process_alarm(self.alarm)

        changed = self.alarm.copy()
        changed["impacted_subscribers"] = 300

        result = self.database.process_alarm(changed)

        self.assertEqual(result["status"], "CONFLICT")
        self.assertEqual(self.database.get_alarm_count(), 1)

    def test_invalid_alarm_not_saved(self):
        invalid = self.alarm.copy()
        invalid["duration_minutes"] = -10

        result = self.database.process_alarm(invalid)

        self.assertEqual(result["status"], "REJECTED")
        self.assertEqual(self.database.get_alarm_count(), 0)
        self.assertEqual(self.database.get_incident_count(), 0)

    def test_cleared_event_creates_no_ticket(self):
        cleared = self.alarm.copy()
        cleared["alarm_status"] = "CLEARED"

        result = self.database.process_alarm(cleared)

        self.assertEqual(result["status"], "PROCESSED")
        self.assertIsNone(result["incident_id"])
        self.assertEqual(self.database.get_alarm_count(), 1)
        self.assertEqual(self.database.get_incident_count(), 0)

    def test_transaction_rolls_back_on_ticket_failure(self):
        # Force the incident insert to fail.
        with closing(self.database.connect()) as conn:
            with conn:
                conn.execute("""
                    CREATE TRIGGER reject_test_incident
                    BEFORE INSERT ON incidents
                    BEGIN
                        SELECT RAISE(ABORT, 'simulated ticket failure');
                    END;
                """)

        with self.assertRaises(sqlite3.IntegrityError):
            self.database.process_alarm(self.alarm)

        # Neither the alarm nor its ticket should be committed.
        self.assertEqual(self.database.get_alarm_count(), 0)
        self.assertEqual(self.database.get_incident_count(), 0)


if __name__ == "__main__":
    unittest.main()
