from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pipeline import pdf_audit


_PDF_URL = "https://etesty.md.gov.cz/binary_content_storage/Vestnik/fixture.pdf"


def candidate() -> dict:
    return {
        "release": "2026-10-08",
        "release_pdf": _PDF_URL,
        "questions": [
            {"id": "RP0000001", "category": "rules"},
            {"id": "RP0000002", "category": "signs"},
        ],
    }


class PdfAuditTests(unittest.TestCase):
    def test_exact_match_in_an_independently_parsed_order(self):
        report = pdf_audit.audit_candidate(
            candidate(), "PDF cover\f  [RP0000002]  Heading\n[A] Unrelated\n\f[RP0000001]"
        )
        self.assertTrue(report["identities_match"])
        self.assertEqual(report["matched_unique_id_count"], 2)
        self.assertEqual(
            report["pdf_id_locations"],
            {
                "RP0000001": [{"page": 3, "line": 1}],
                "RP0000002": [{"page": 2, "line": 1}],
            },
        )

    def test_non_header_ids_are_not_counted(self):
        report = pdf_audit.audit_candidate(
            candidate(),
            "The text references [RP0000002].\nRP0000002 [2 b.]\n[RP0000001]",
        )
        self.assertFalse(report["identities_match"])
        self.assertEqual(report["missing_from_pdf"], ["RP0000002"])
        self.assertEqual(
            report["candidate_categories"]["signs"], {"candidate_ids": 1, "found_in_pdf": 0}
        )

    def test_subset_and_unexpected_ids_are_reported(self):
        report = pdf_audit.audit_candidate(candidate(), "[RP0000001]\n[RP0000003]")
        self.assertFalse(report["identities_match"])
        self.assertEqual(report["missing_from_pdf"], ["RP0000002"])
        self.assertEqual(report["missing_from_candidate"], ["RP0000003"])

    def test_duplicates_prevent_match_even_when_sets_are_equal(self):
        duplicated = candidate()
        duplicated["questions"].append(duplicated["questions"][0])
        report = pdf_audit.audit_candidate(
            duplicated, "[RP0000001]\n[RP0000002]\f[RP0000001]"
        )
        self.assertFalse(report["identities_match"])
        self.assertEqual(report["duplicate_candidate_ids"], {"RP0000001": 2})
        self.assertEqual(
            report["duplicate_pdf_ids"],
            {"RP0000001": [{"line": 1, "page": 1}, {"line": 1, "page": 2}]},
        )

    def test_unknown_pdf_layout_fails_closed(self):
        report = pdf_audit.audit_candidate(candidate(), "[RP0000001\n[RP0000002]wrong")
        self.assertFalse(report["identities_match"])
        self.assertFalse(report["pdf_layout_recognized"])
        self.assertEqual(report["unexpected_pdf_markers"], [
            {"line": 1, "page": 1}, {"line": 2, "page": 1}
        ])

    def test_invalid_candidate_is_rejected(self):
        for invalid in (
            {"questions": []},
            {**candidate(), "release": "20261008"},
            {**candidate(), "release_pdf": "https://etesty.md.gov.cz@example.test/x.pdf"},
            {**candidate(), "questions": [{"id": "RP0000001", "category": []}]},
        ):
            with self.subTest(candidate=invalid):
                with self.assertRaises(ValueError):
                    pdf_audit.audit_candidate(invalid, "")

    @patch("pipeline.pdf_audit.subprocess.run")
    def test_cli_reports_checksums_for_exact_input_bytes(self, run):
        pdf_bytes = b"%PDF-1.7\nSynthetic fixture"
        candidate_bytes = json.dumps(candidate()).encode()
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=b"[RP0000001]\n[RP0000002]", stderr=b""
        )
        with TemporaryDirectory() as directory:
            candidate_path = Path(directory) / "candidate.json"
            pdf_path = Path(directory) / "bulletin.pdf"
            candidate_path.write_bytes(candidate_bytes)
            pdf_path.write_bytes(pdf_bytes)
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                code = pdf_audit.main(["--candidate", str(candidate_path), "--pdf", str(pdf_path)])

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stdout.getvalue())["evidence"], {
            "candidate_sha256": hashlib.sha256(candidate_bytes).hexdigest(),
            "pdf_sha256": hashlib.sha256(pdf_bytes).hexdigest(),
            "extraction_command": list(pdf_audit.PDF_TO_TEXT),
        })
        run.assert_called_once_with(
            pdf_audit.PDF_TO_TEXT, input=pdf_bytes, capture_output=True, timeout=60, check=False
        )

    @patch("pipeline.pdf_audit.subprocess.run")
    def test_invalid_pdf_and_extractor_warnings_block_comparison(self, run):
        with self.assertRaisesRegex(ValueError, "PDF header"):
            pdf_audit.extract_pdf_text(b"<html>")
        run.assert_not_called()
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=b"[RP0000001]", stderr=b"Syntax warning"
        )
        with self.assertRaisesRegex(ValueError, "error or warning"):
            pdf_audit.extract_pdf_text(b"%PDF-1.7")

    @patch("pipeline.pdf_audit.audit_files", side_effect=ValueError("extractor unavailable"))
    def test_cli_input_failure_is_distinct_from_id_mismatch(self, audit_files):
        arguments = ["--candidate", "candidate.json", "--pdf", "bulletin.pdf"]
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            self.assertEqual(pdf_audit.main(arguments), 2)
        self.assertIn("extractor unavailable", stderr.getvalue())

        audit_files.side_effect = None
        audit_files.return_value = {"identities_match": False}
        with redirect_stdout(io.StringIO()):
            self.assertEqual(pdf_audit.main(arguments), 1)


if __name__ == "__main__":
    unittest.main()


class StructuredChapters(unittest.TestCase):
    def test_scoped_points_and_answer_grid(self):
        data = candidate()
        for row in data["questions"]:
            row.update(points=2, choices=[{"id": "1"}, {"id": "2"}], correctId="2")
        text = ("Kapitola 1\nCvičný test - řidiči\nRP0000003 [1 b.] demo\n"
                "Kapitola 2\nRP0000001 [2 b.] x\nRP0000002 [2 b.] y\n" +
                "".join(f"Kapitola {n}\n" for n in range(3,10)) +
                "Odpovědi\nRP0000001 b) RP0000002 b) RP0000003 a)")
        result = pdf_audit.audit_candidate(data, text)
        self.assertTrue(result["identities_match"])
        self.assertEqual(result["checked_keys"], 2)
        self.assertEqual(result["demo_count"], 1)
        for bad in (text.replace("1 b)", "1 a)"), text.replace("2 b.", "4 b.")):
            self.assertFalse(pdf_audit.audit_candidate(data, bad)["identities_match"])
        for bad in (text.replace("1 b)", ""), text.replace("Kapitola 4",""), text+" RP0000001 b)"):
            with self.assertRaises(ValueError):
                pdf_audit.audit_candidate(data,bad)
