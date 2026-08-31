import unittest

from scripts.trace_e7_pass_root_cause import classify_late_pass


class E7PassRootCauseTests(unittest.TestCase):
    def test_classifies_scheduler_assignment_and_absence_separately(self):
        row = {"unit": 1, "pass_detail": "policy_excluded_visible_work"}
        self.assertEqual(classify_late_pass(row, None), "missing_scheduler_trace")
        self.assertEqual(classify_late_pass(row, {"generated_tasks": 0, "assigned_tasks": 0, "assignments": []}), "no_generated_task")
        self.assertEqual(classify_late_pass(row, {"generated_tasks": 3, "assigned_tasks": 0, "assignments": []}), "tasks_generated_none_assigned")
        self.assertEqual(classify_late_pass(row, {"generated_tasks": 3, "assigned_tasks": 1, "assignments": [{"unit": 1, "kind": "WATER"}]}), "assigned_but_pass")
        self.assertEqual(classify_late_pass(row, {"generated_tasks": 3, "assigned_tasks": 1, "assignments": [{"unit": 0, "kind": "WATER"}]}), "unassigned_with_tasks:policy_excluded_visible_work")


if __name__ == "__main__":
    unittest.main()
