
import unittest

from simulator.alarm_simulator import generate_alarm
from simulator.severity_engine import classify_severity


class TestSeverityEngine(unittest.TestCase):

    def setUp(self):
        self.alarm = generate_alarm()

    def check_priority(self, state, subscribers, duration, expected):
        alarm = self.alarm.copy()
        alarm["service_state"] = state
        alarm["impacted_subscribers"] = subscribers
        alarm["duration_minutes"] = duration

        result = classify_severity(alarm)

        self.assertTrue(result["success"])
        self.assertEqual(result["priority"], expected)

    def test_critical_high_impact(self):
        self.check_priority("OFFLINE", 1500, 12, "CRITICAL")

    def test_critical_long_outage(self):
        self.check_priority("OFFLINE", 0, 35, "CRITICAL")

    def test_major_offline(self):
        self.check_priority("OFFLINE", 200, 10, "MAJOR")

    def test_major_degraded(self):
        self.check_priority("DEGRADED", 1200, 5, "MAJOR")

    def test_minor(self):
        self.check_priority("DEGRADED", 400, 5, "MINOR")

    def test_warning(self):
        self.check_priority("OPERATIONAL", 0, 5, "WARNING")

    def test_unknown_impact(self):
        self.check_priority("OFFLINE", None, 10, "INDETERMINATE")

    def test_conflicting_information(self):
        self.check_priority("OPERATIONAL", 500, 5, "INDETERMINATE")

    def test_offline_without_confirmed_impact(self):
        self.check_priority("OFFLINE", 0, 5, "INDETERMINATE")

    def test_invalid_duration(self):
        alarm = self.alarm.copy()
        alarm["duration_minutes"] = -5

        result = classify_severity(alarm)

        self.assertFalse(result["success"])
        self.assertIsNone(result["priority"])

    def test_cleared_alarm(self):
        alarm = self.alarm.copy()
        alarm["alarm_status"] = "CLEARED"

        result = classify_severity(alarm)

        self.assertTrue(result["success"])
        self.assertIsNone(result["priority"])
        self.assertEqual(result["rule_id"], "ALARM_CLEARED")


if __name__ == "__main__":
    unittest.main()
