import tempfile
import unittest

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from automation.queue_operations import AnalysisQueue
from simulator.alarm_processor import make_alarm
from storage.database import TelecomDatabase


class TestAnalysisQueue(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "queue_test.db"
        self.database = TelecomDatabase(self.db_path)
        self.database.process_alarm(
            make_alarm(
                datetime(2026, 11, 19, 10, 0, tzinfo=timezone.utc),
                "QUEUE-TEST-001",
                "PK-ISB-102",
                "POWER_FAILURE",
                "OFFLINE",
                12,
                1500,
            )
        )

        with closing(self.database.connect()) as db:
            with db:
                db.execute(
                    """
                    CREATE TABLE ai_analysis_queue (
                        job_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        incident_id TEXT NOT NULL UNIQUE,
                        status TEXT NOT NULL DEFAULT 'PENDING',
                        attempts INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL DEFAULT (
                            strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                        )
                    )
                    """
                )

        self.queue = AnalysisQueue(self.db_path)
        self.queue.initialize()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_enqueue_accepts_formatted_incident_id_and_ignores_duplicate(self):
        self.assertTrue(self.queue.enqueue("INC-000001"))
        self.assertFalse(self.queue.enqueue("INC-000001"))

        jobs = self.queue.list_jobs()
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["incident_id"], "INC-000001")

    def test_enqueue_rejects_malformed_or_unknown_incident_ids(self):
        with self.assertRaises(ValueError):
            self.queue.enqueue("1")

        with self.assertRaises(ValueError):
            self.queue.enqueue("INC-999999")


if __name__ == "__main__":
    unittest.main()
