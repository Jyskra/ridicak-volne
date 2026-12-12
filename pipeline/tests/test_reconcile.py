import unittest
from pipeline.reconcile import matches


class ReconcileTests(unittest.TestCase):
    def test_comparison_respects_choice_order_and_key_for_both_formats(self):
        row = dict(text="Q", answers=[dict(id="1", text="A"), dict(id="2", text="B")], correct_answer_id="1")
        item = dict(text="Q", choices=[dict(id="3", text="A"), dict(id="4", text="B")], correctId="3")
        self.assertTrue(matches(row, item))
        self.assertTrue(matches(row, dict(text="Q", videoPractice=item)))
        self.assertFalse(matches(row, dict(item, correctId="4")))
        self.assertFalse(matches(row, dict(item, choices=item["choices"][::-1])))
        self.assertFalse(matches(row, dict(item, text="Edited")))
