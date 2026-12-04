"""Run the testing branch's core flow in real Chromium."""

from base64 import b64decode
from functools import partial
from hashlib import sha256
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
        dataset = json.loads((ROOT / "web/data/practice.json").read_text(encoding="utf-8"))
        cls.dataset = dataset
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
        expect(self.page.get_by_role("heading", level=1)).to_contain_text("Příprava na řidičák")

    def state(self):
        return self.page.evaluate("(key) => JSON.parse(localStorage.getItem(key))", STORAGE_KEY)

    def test_home_layout_and_assets_use_one_release(self):
        self.page.set_viewport_size({"width": 1365, "height": 850})
        state = self.page.evaluate("""() => {
            const paths = [
                document.querySelector('link[rel="stylesheet"]').href,
                document.querySelector('script[type="module"]').src,
                performance.getEntriesByType('resource').find(
                    (entry) => entry.name.endsWith('/data/practice.json')
                ).name,
            ];
            return {
                paths: paths.map((path) => new URL(path).pathname.split('/').slice(1, 3)),
                paper: getComputedStyle(document.body).backgroundColor,
                green: getComputedStyle(document.querySelector('.home-sign')).backgroundColor,
                nav: getComputedStyle(document.querySelector('.site-nav')).display,
                topics: getComputedStyle(document.querySelector('.topic-list')).listStyleType,
            };
        }""")
        self.assertEqual(state["paper"], "rgb(246, 244, 237)")
        self.assertEqual(state["green"], "rgb(25, 76, 59)")
        self.assertEqual(state["nav"], "flex")
        self.assertEqual(state["topics"], "none")
        self.assertEqual(state["paths"][0][0], "releases")
        self.assertRegex(state["paths"][0][1], r"^[a-f0-9]{16}$")
        self.assertTrue(all(path == state["paths"][0] for path in state["paths"]))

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
                expect(self.page.get_by_role("status")).to_contain_text("Chybná odpověď")
                self.page.reload()
                expect(self.page.get_by_role("status")).to_contain_text("Chybná odpověď")
            action = "Odevzdat" if index == 4 else "Další otázka"
            self.page.get_by_role("button", name=action, exact=True).click()
        expect(self.page.get_by_role("heading", name="Výsledek tréninku")).to_be_visible()
        self.assertEqual(self.state()["progress"]["history"][0]["correct"], 4)
        self.page.get_by_role("button", name="Přejít k chybným otázkám").click()
        expect(self.page.get_by_role("heading", name="Chybné otázky")).to_be_focused()
        self.page.get_by_role("button", name="Procvičit chyby", exact=True).click()
        self.assertEqual(len(self.state()["session"]["questionIds"]), 1)
        self.answer()
        self.page.get_by_role("button", name="Odevzdat", exact=True).click()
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
        self.page.get_by_role("link", name="Zkouška nanečisto", exact=True).click()
        self.page.get_by_role("button", name="Spustit časovaný trénink").click()
        expect(self.page.get_by_role("link", name="Co se změnilo")).to_be_hidden()
        self.answer()
        self.assertFalse(self.page.locator(".choice-state").count())
        self.page.get_by_role("button", name="Označit otázku").click()
        before = self.state()["session"]["deadline"]
        self.page.reload()
        expect(self.page.locator("[data-clock]")).to_be_visible()
        expect(self.page.get_by_role("button", name="Zrušit označení")).to_have_attribute("aria-pressed", "true")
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
        expect(self.page.get_by_role("heading", level=1)).to_contain_text("Příprava na řidičák")
        self.page.get_by_role("link", name="Co se změnilo").click()
        expect(self.page.get_by_role("heading", name="Co se změnilo")).to_be_visible()
        latest = self.page.locator(".release-entry").first
        expect(latest.locator("time")).to_be_visible()
        expect(latest.get_by_role("heading", name="Aplikace")).to_be_visible()
        expect(latest.get_by_role("heading", name="Sada otázek")).to_be_visible()
        self.page.get_by_role("link", name="Řidičák volně – domů").click()
        self.page.get_by_role("button", name="Začít procvičovat").click()
        self.answer()
        expect(self.page.get_by_role("status")).to_contain_text("Správná odpověď.")
        self.assertFalse(self.errors)

    def test_mobile_practice_fits_and_accepts_keyboard_input(self):
        self.page.set_viewport_size({"width": 320, "height": 640})
        self.page.keyboard.press("Tab")
        expect(self.page.get_by_role("link", name="Přeskočit na obsah")).to_be_focused()
        self.page.keyboard.press("Enter")
        expect(self.page.locator("main")).to_be_focused()
        primary = self.page.get_by_role("button", name="Začít procvičovat")
        primary.focus()
        self.page.keyboard.press("Enter")
        expect(self.page.get_by_role("heading", level=1)).to_be_focused()
        state = self.state()
        question = self.questions[state["session"]["questionIds"][0]]
        expect(self.page.locator(".choice")).to_have_count(len(question["choices"]))
        correct = self.page.locator(f'[data-action="answer"][data-value="{question["correctId"]}"]')
        correct.focus()
        self.page.keyboard.press("Space")
        expect(correct).to_be_focused()
        expect(self.page.get_by_role("status")).to_contain_text("Správná odpověď.")
        expect(self.page.get_by_role("button", name="Další otázka")).to_be_enabled()
        for width in (320, 390, 768, 1365):
            self.page.set_viewport_size({"width": width, "height": 640})
            self.assertTrue(self.page.evaluate(
                "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
            ), f"Practice overflows at {width}px")
        self.assertEqual(self.page.locator(".question-actions").evaluate(
            "(node) => getComputedStyle(node).position"
        ), "static")
        self.assertFalse(self.errors)

    def test_mobile_question_and_answer_image_zoom(self):
        image_bytes = b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a4xwAAAAASUVORK5CYII="
        )
        checksum = sha256(image_bytes).hexdigest()
        path = f"./media/{checksum}.png"
        image = {"src": path, "sha256": checksum, "width": 1, "height": 1}
        original = self.dataset["questions"][0]
        choices = [original["choices"][0], {**original["choices"][1], "text": "", "image": image}]
        question = {**original, "choices": choices, "correctId": choices[0]["id"], "image": image}
        context = self.browser.new_context(
            viewport={"width": 320, "height": 640}, service_workers="block",
        )
        self.addCleanup(context.close)
        context.route("**/data/practice.json", lambda route: route.fulfill(
            json={**self.dataset, "questions": [question]},
        ))
        context.route(f"**/{checksum}.png", lambda route: route.fulfill(body=image_bytes, content_type="image/png"))
        page = context.new_page()
        page.goto(self.origin)
        page.get_by_role("button", name="Začít procvičovat").click()
        expect(page.locator(".choice")).to_have_count(2)
        expect(page.get_by_role("button", name="B Obrázek k možnosti B")).to_be_visible()
        for label in ("Obrázek k zadání", "Obrázek k možnosti B"):
            trigger = page.get_by_role("button", name=f"Zvětšit · {label.lower()}")
            trigger.click()
            dialog = page.get_by_role("dialog", name="Zvětšený obrázek")
            expect(dialog).to_be_visible()
            expect(dialog.get_by_role("img", name=label)).to_be_visible()
            page.wait_for_function("document.querySelector('dialog img').naturalWidth > 0")
            expect(dialog.get_by_role("button", name="Zavřít")).to_be_focused()
            scale = dialog.get_by_role("button", name="Zvětšení 200 %")
            scale.click()
            expect(scale).to_have_attribute("aria-pressed", "true")
            frame = dialog.get_by_role("region", name="Detail obrázku")
            self.assertTrue(frame.evaluate("(node) => node.scrollWidth > node.clientWidth"))
            page.keyboard.press("Escape")
            expect(dialog).to_be_hidden()
            expect(trigger).to_be_focused()
        self.assertTrue(page.evaluate(
            "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
        ))

    def test_published_images_load_from_the_offline_cache(self):
        examples = {}
        for question in self.questions.values():
            if "image" in question:
                examples.setdefault("Obrázek k zadání", question["id"])
            for index, choice in enumerate(question["choices"]):
                if "image" in choice:
                    examples.setdefault(f"Obrázek k možnosti {chr(65 + index)}", question["id"])
        if not examples:
            self.skipTest("Practice set contains no approved question images")

        self.page.set_viewport_size({"width": 390, "height": 780})
        self.page.wait_for_function("navigator.serviceWorker.controller !== null")
        self.context.set_offline(True)
        self.page.reload()
        self.page.get_by_role("link", name="Otázky", exact=True).click()
        for label, question_id in examples.items():
            self.page.get_by_role("searchbox", name="Najít otázku").fill(question_id)
            details = self.page.locator(".catalogue-item")
            if details.get_attribute("open") is None:
                details.locator("summary").click()
            self.page.get_by_role("button", name=f"Zvětšit · {label.lower()}", exact=True).click()
            dialog = self.page.get_by_role("dialog", name="Zvětšený obrázek")
            expect(dialog).to_be_visible()
            self.page.wait_for_function("document.querySelector('dialog img').naturalWidth > 0")
            dialog.get_by_role("button", name="Zavřít").click()
            expect(dialog).to_be_hidden()
        self.assertFalse(self.errors)


if __name__ == "__main__":
    unittest.main(verbosity=2)
