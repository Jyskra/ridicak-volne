"""Run the testing branch's core flow in real Chromium."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from threading import Thread
import unittest

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
STORAGE_KEY = "ridicak-volne-preview-v1"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, _format, *args):
        pass


class BrowserSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = ROOT / "dist"
        dataset = json.loads((directory / "data/practice.json").read_text(encoding="utf-8"))
        cls.questions = {question["id"]: question for question in dataset["questions"]}
        handler = partial(QuietHandler, directory=directory)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.origin = f"http://127.0.0.1:{cls.server.server_port}"
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.context = self.browser.new_context(viewport={"width": 1365, "height": 850})
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.addCleanup(self.context.close)
        self.page.goto(self.origin)
        expect(self.page.get_by_role("heading", level=1)).to_contain_text("Připrav se")

    def state(self):
        return self.page.evaluate("(key) => JSON.parse(localStorage.getItem(key))", STORAGE_KEY)

    def answer(self, *, correctly=True):
        state = self.state()
        question = self.questions[state["session"]["questionIds"][state["index"]]]
        option = next(choice for choice in question["choices"] if (choice["id"] == question["correctId"]) == correctly)
        self.page.locator(f'[data-action="answer"][data-value="{option["id"]}"]').click()

    def test_practice_results_mistakes_and_restored_progress(self):
        self.page.get_by_role("link", name="Procvičování", exact=True).click()
        self.page.get_by_role("button", name="5 otázek", exact=True).click()
        for index in range(5):
            self.answer(correctly=index != 0)
            if index == 0:
                expect(self.page.get_by_role("status")).to_contain_text("není správná")
                self.page.reload()
                expect(self.page.get_by_role("status")).to_contain_text("není správná")
            action = "Vyhodnotit" if index == 4 else "Další otázka"
            self.page.get_by_role("button", name=action, exact=True).click()
        expect(self.page.get_by_role("heading", name="Výsledek tréninku")).to_be_visible()
        self.assertEqual(self.state()["progress"]["history"][0]["correct"], 4)
        self.page.get_by_role("button", name="Zopakovat chyby", exact=True).click()
        self.assertEqual(len(self.state()["session"]["questionIds"]), 1)
        self.answer()
        self.page.get_by_role("button", name="Vyhodnotit", exact=True).click()
        self.page.get_by_role("link", name="Pokrok", exact=True).click()
        self.page.reload()
        expect(self.page.get_by_role("heading", name="Historie tréninků")).to_be_visible()
        self.assertEqual(len(self.state()["progress"]["history"]), 2)
        self.assertFalse(self.errors)

    def test_mobile_catalogue_and_responsive_widths(self):
        item = next(iter(self.questions.values()))
        self.page.get_by_role("link", name="Otázky", exact=True).click()
        self.page.get_by_role("searchbox", name="Najít otázku").fill(item["id"].lower())
        expect(self.page.locator("#catalogue-count")).to_have_text("1–1 z 1 otázek")
        self.page.locator(".catalogue-item summary").click()
        expect(self.page.locator(".catalogue-item")).to_contain_text("Správná odpověď")
        for width in (320, 390, 768, 1024, 1440):
            self.page.set_viewport_size({"width": width, "height": 780})
            self.assertTrue(self.page.evaluate(
                "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
            ), f"Catalogue overflows at {width}px")
        self.assertFalse(self.errors)

    def test_timed_session_does_not_pause_and_expires_on_reload(self):
        self.page.get_by_role("link", name="Procvičování", exact=True).click()
        self.page.get_by_role("button", name="Spustit trénink na čas").click()
        self.answer()
        self.assertFalse(self.page.get_by_text("Správná odpověď.", exact=True).count())
        before = self.state()["session"]["deadline"]
        self.page.reload()
        expect(self.page.locator("[data-clock]")).to_be_visible()
        self.assertEqual(self.state()["session"]["deadline"], before)
        self.page.evaluate("""(key) => {
            const state = JSON.parse(localStorage.getItem(key));
            state.session.startedAt -= 16 * 60 * 1000;
            state.session.deadline -= 16 * 60 * 1000;
            localStorage.setItem(key, JSON.stringify(state));
        }""", STORAGE_KEY)
        self.page.reload()
        expect(self.page.get_by_role("heading", name="Výsledek tréninku")).to_be_visible()
        expect(self.page.get_by_text("Čas vypršel.", exact=False)).to_be_visible()
        self.assertEqual(self.state()["session"]["status"], "expired")
        self.assertEqual(len(self.state()["progress"]["history"]), 1)
        self.assertFalse(self.errors)

    def test_after_first_load_practice_works_offline(self):
        self.page.wait_for_function("navigator.serviceWorker.controller !== null")
        self.context.set_offline(True)
        self.page.reload()
        expect(self.page.get_by_role("heading", level=1)).to_contain_text("Připrav se")
        self.page.get_by_role("button", name="Začít 10 otázkami").click()
        self.answer()
        expect(self.page.get_by_role("status")).to_contain_text("Správná odpověď.")
        self.assertFalse(self.errors)


if __name__ == "__main__":
    unittest.main(verbosity=2)
