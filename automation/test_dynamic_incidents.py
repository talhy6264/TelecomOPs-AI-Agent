
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from automation.dynamic_incidents import make_batch
from storage.database import TelecomDatabase


class DynamicIncidentTests(unittest.TestCase):

    def test_unique_alarm_ids(self):
        alarms = make_batch(50)

        ids = [a["alarm_id"] for a in alarms]

        self.assertEqual(
            len(ids),
            len(set(ids))
        )

    def test_source_matches_processor_contract(self):
        alarms = make_batch(5)

        # Match this value to your existing
        # processor's verified accepted source.
        expected_source = "simulator"

        for alarm in alarms:
            self.assertEqual(
                alarm["source"],
                expected_source
            )

    def test_severity_is_valid(self):
        alarms = make_batch(50)

        for alarm in alarms:
            self.assertIn(
                alarm["priority"],
                ("CRITICAL", "MAJOR", "MINOR", "WARNING")
            )

    def test_batch_is_accepted_by_telecom_database(self):
        with TemporaryDirectory() as temp_dir:
            database = TelecomDatabase(
                Path(temp_dir) / "dynamic-alarms.db"
            )
            results = [
                database.process_alarm(alarm)
                for alarm in make_batch(5)
            ]

        self.assertTrue(
            all(result["status"] == "PROCESSED" for result in results),
            results,
        )


if __name__ == "__main__":
    unittest.main()
