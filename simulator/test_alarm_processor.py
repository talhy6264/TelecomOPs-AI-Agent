
import unittest
from datetime import datetime, timedelta, timezone

from simulator.alarm_processor import (
    AlarmProcessor,
    are_correlated,
    make_alarm,
)


class TestAlarmProcessor(unittest.TestCase):

    def setUp(self):
        self.base_time = datetime(
            2026, 11, 19, 10, 0,
            tzinfo=timezone(timedelta(hours=5))
        )
        self.processor = AlarmProcessor()

        self.power = make_alarm(
            self.base_time, "ALM-1001", "PK-ISB-102",
            "POWER_FAILURE", "OFFLINE", 12, 1500
        )

        self.link = make_alarm(
            self.base_time, "ALM-1002", "PK-ISB-102",
            "LINK_DOWN", "OFFLINE", 3, 1500,
            minute_offset=3
        )

    def test_new_alarm(self):
        result = self.processor.process(self.power)

        self.assertEqual(result["status"], "PROCESSED")
        self.assertEqual(result["priority"], "CRITICAL")

    def test_duplicate_alarm(self):
        self.processor.process(self.power)

        result = self.processor.process(self.power.copy())

        self.assertEqual(result["status"], "DUPLICATE")
        self.assertEqual(len(self.processor.accepted_alarms), 1)

    def test_event_id_conflict(self):
        self.processor.process(self.power)

        modified = self.power.copy()
        modified["impacted_subscribers"] = 200

        result = self.processor.process(modified)

        self.assertEqual(result["status"], "CONFLICT")

    def test_related_alarms(self):
        self.processor.process(self.power)

        result = self.processor.process(self.link)

        self.assertEqual(
            result["correlation_status"],
            "POTENTIALLY_RELATED"
        )
        self.assertEqual(
            result["related_alarm_ids"],
            ["ALM-1001"]
        )

    def test_different_towers_not_correlated(self):
        other = self.link.copy()
        other["tower_id"] = "PK-LHR-205"

        self.assertFalse(are_correlated(self.power, other))

    def test_outside_time_window(self):
        late_link = self.link.copy()
        late_link["timestamp"] = (
            self.base_time + timedelta(minutes=20)
        ).isoformat()

        self.assertFalse(
            are_correlated(self.power, late_link)
        )

    def test_invalid_alarm_rejected(self):
        invalid = self.power.copy()
        invalid["duration_minutes"] = -10

        result = self.processor.process(invalid)

        self.assertEqual(result["status"], "REJECTED")
        self.assertEqual(len(self.processor.accepted_alarms), 0)


if __name__ == "__main__":
    unittest.main()
