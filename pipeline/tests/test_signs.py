"""Offline gates for the approved legal extract, artwork and lesson model."""

import json
import unittest
from copy import deepcopy

from pipeline.signs import APPROVED, REFERENCE, diff, reference, validate


class SignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(APPROVED.read_text(encoding="utf-8"))
        cls.reference = json.loads(REFERENCE.read_text(encoding="utf-8"))

    def test_annex_inventory_and_all_decoded_images(self):
        report = validate(self.data, self.reference, APPROVED.parent)
        self.assertEqual(report["verified"], len(self.reference))
        self.assertEqual(report["images"], sum(len(c["art"]) for c in self.data["cards"]))

    def test_legal_or_artwork_change_requires_review(self):
        old = self.data["cards"]
        new = deepcopy(old)
        new[0]["legal"] += "?"
        new[1]["art"][0]["original"] = "0" * 64
        removed = new.pop()
        new.append(dict(removed, id="A999"))
        self.assertEqual(
            diff(reference(old), reference(new)),
            {
                "changed": sorted([old[0]["id"], old[1]["id"]]),
                "removed": [removed["id"]],
                "added": ["A999"],
            },
        )
        with self.assertRaises(ValueError):
            reference(old + [old[0]])
        with self.assertRaises(ValueError):
            validate(dict(self.data, cards=new), self.reference, APPROVED.parent)

    def test_rejects_bad_links_and_missing_art(self):
        for field, value in [
            ("similar", ["P6"]),
            ("similar", ["A999"]),
            ("source", "https://example.org"),
            ("code", "P6"),
            ("art", []),
            ("cue", ""),
        ]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                first, *rest = self.data["cards"]
                validate(
                    dict(self.data, cards=[{**first, field: value}, *rest]), self.reference, APPROVED.parent
                )
        for field, value in [
            ("path", "signs/Wrong.webp"),
            ("sha256", "1" * 64),
            ("url", "https://example.org"),
        ]:
            new = deepcopy(self.data)
            new["cards"][0]["art"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate(new, self.reference, APPROVED.parent)

    def test_official_links_match_reviewed_question_revisions(self):
        catalogue = json.loads((APPROVED.parent / "catalogue.json").read_text(encoding="utf-8"))
        playable = {q["id"]: q for q in catalogue["questions"] if q["status"] == "ready"}
        linked = set()
        for c in self.data["cards"]:
            for key, revision in c["related"].items():
                self.assertEqual(playable[key]["revision"], revision)
                self.assertIn("image", playable[key])
                self.assertNotIn(key, linked)
                linked.add(key)
        self.assertTrue(linked)
