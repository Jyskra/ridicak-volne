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
        catalogue_path = ROOT / "web/data/catalogue.json"
        cls.catalogue = json.loads(catalogue_path.read_text(encoding="utf-8")) if catalogue_path.exists() else None
        playable = [q for q in cls.catalogue["questions"] if q["status"] == "ready"] if cls.catalogue else dataset["questions"]
        cls.questions = {question["id"]: question for question in playable}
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
        self.page.evaluate('document.fonts.ready')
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
                canvas: getComputedStyle(document.body).backgroundColor,
                primary: getComputedStyle(document.querySelector('.home-actions .primary')).backgroundColor,
                font: getComputedStyle(document.body).fontFamily,
                fontLoaded: [...document.fonts].some((font) => font.family.includes('Atkinson Hyperlegible Next') && font.status === 'loaded'),
                nav: getComputedStyle(document.querySelector('.site-nav')).display,
                topics: getComputedStyle(document.querySelector('.topic-list')).listStyleType,
            };
        }""")
        self.assertEqual(state["canvas"], "rgb(241, 247, 250)")
        self.assertEqual(state["primary"], "rgb(20, 85, 121)")
        self.assertIn("Atkinson Hyperlegible Next", state["font"])
        self.assertTrue(state["fontLoaded"])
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
        self.page.get_by_role("button", name="10 otázek", exact=True).click()
        for index in range(10):
            self.answer(correctly=index not in (2, 4))
            if index == 2:
                expect(self.page.get_by_role("status")).to_contain_text("Chybná odpověď")
                self.page.get_by_role("button", name="Označit otázku").click()
                self.page.reload()
                expect(self.page.get_by_role("status")).to_contain_text("Chybná odpověď")
            if index != 9:
                self.page.get_by_role("button", name="Další otázka", exact=True).click()

        third = self.page.get_by_role("button", name="Otázka 3, chybně, označená")
        fifth = self.page.get_by_role("button", name="Otázka 5, chybně")
        for mistake in (third, fifth):
            expect(mistake).to_contain_text("×")
            expect(mistake).to_have_css("background-color", "rgb(249, 234, 229)")
            mistake.click()
            expect(mistake).to_have_attribute("aria-current", "step")
            expect(mistake).to_have_css("outline-color", "rgb(20, 85, 121)")
            expect(mistake).to_have_css("background-color", "rgb(249, 234, 229)")
            expect(self.page.get_by_role("status")).to_contain_text("Chybná odpověď")
        expect(self.page.get_by_role("button", name="Otázka 1, správně", exact=True)).to_contain_text("✓")
        ids = self.state()["session"]["questionIds"]
        self.page.get_by_role("button", name="Ukončit a vyhodnotit").click()
        expect(self.page.get_by_role("heading", name="Výsledek tréninku")).to_be_visible()
        expect(self.page.locator(".result-score")).to_have_text("8 z 10 správně")
        expect(self.page.locator(".result-counts")).to_have_text("2 chybně · 0 bez odpovědi")
        expect(self.page.get_by_role("heading", name="Chybné otázky (2)")).to_be_visible()
        expect(self.page.locator(".result-errors summary .result-question-number")).to_have_text(["Otázka 3", "Otázka 5"])
        expect(self.page.locator(".result-group")).to_have_count(1)
        expect(self.page.locator(".result-group[open]")).to_have_count(0)

        repeat = self.page.get_by_role("button", name="Zopakovat 2 chyby")
        self.page.keyboard.press("Tab")
        expect(repeat).to_be_focused()
        self.page.keyboard.press("Tab")
        expect(self.page.get_by_role("link", name="Další trénink")).to_be_focused()
        self.page.keyboard.press("Tab")
        detail = self.page.locator(".result-errors summary").first
        expect(detail).to_be_focused()
        expect(detail).to_have_css("outline-style", "solid")
        self.page.keyboard.press("Enter")
        expect(self.page.get_by_role("heading", name="Tvoje odpověď")).to_be_visible()
        expect(self.page.get_by_role("heading", name="Správná odpověď")).to_be_visible()
        self.page.keyboard.press("Space")
        expect(self.page.locator(".result-question[open]")).to_have_count(0)

        captures = os.environ.get("RESULT_SCREENSHOTS")
        for width, name in ((1440, "desktop"), (360, "mobil")):
            self.page.set_viewport_size({"width": width, "height": 900})
            self.assert_fits(self.page)
            actions = self.page.locator(".result-actions")
            expect(actions).to_have_css("flex-direction", "column" if width == 360 else "row")
            if captures:
                directory = Path(captures)
                directory.mkdir(parents=True, exist_ok=True)
                self.page.locator("h1").focus()
                self.page.evaluate("document.fonts.ready")
                self.page.screenshot(path=directory / f"Ridicak-volne-vysledky-{name}.png", full_page=True)

        history = self.state()["progress"]["history"]
        self.assertEqual(history[0]["correct"], 8)
        repeat.click()
        self.assertCountEqual(self.state()["session"]["questionIds"], [ids[2], ids[4]])
        self.assertEqual(self.state()["progress"]["history"], history)
        self.answer()
        self.page.get_by_role("button", name="Další otázka", exact=True).click()
        self.answer()
        self.page.get_by_role("button", name="Odevzdat", exact=True).click()
        self.page.get_by_role("link", name="Pokrok", exact=True).click()
        self.page.reload()
        expect(self.page.get_by_role("heading", name="Historie tréninků")).to_be_visible()
        self.assertEqual(len(self.state()["progress"]["history"]), 2)
        self.assertFalse(self.errors)

    def test_perfect_and_incomplete_practice_results(self):
        self.page.get_by_role("button", name="Začít procvičovat").click()
        for index in range(10):
            self.answer()
            self.page.get_by_role("button", name="Odevzdat" if index == 9 else "Další otázka", exact=True).click()
        expect(self.page.locator(".result-score")).to_have_text("10 z 10 správně")
        expect(self.page.locator(".result-actions .primary")).to_have_text("Další trénink")
        expect(self.page.locator('.result-actions [data-action="repeat-mistakes"]')).to_have_count(0)
        expect(self.page.locator(".result-group > summary")).to_have_text("Správné otázky (10)")
        self.page.get_by_role("link", name="Další trénink").click()
        self.page.get_by_role("button", name="5 otázek", exact=True).click()
        self.answer(correctly=False)
        mistake_id = self.state()["session"]["questionIds"][0]
        expect(self.page.get_by_role("button", name="Otázka 2, nezodpovězená")).to_be_visible()
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.get_by_role("button", name="Ukončit a vyhodnotit").click()
        expect(self.page.locator(".result-counts")).to_have_text("1 chybně · 4 bez odpovědi")
        expect(self.page.locator(".result-group > summary")).to_have_text("Nezodpovězené otázky (4)")
        expect(self.page.locator(".result-group[open]")).to_have_count(0)
        self.page.get_by_role("button", name="Zopakovat 1 chybu").click()
        self.assertEqual(self.state()["session"]["questionIds"], [mistake_id])

    def test_explanation_preference_and_timed_feedback(self):
        image_question = next(q for q in self.questions.values() if q.get("image"))
        text_question = next(q for q in self.questions.values() if not q.get("image"))
        other_question = next(q for q in self.questions.values() if q not in (image_question, text_question))
        wrong = next(choice for choice in image_question["choices"] if choice["id"] != image_question["correctId"])
        approval_module = f"""
            import {{ explanationEvidence }} from "./model.mjs";
            const image = {json.dumps(image_question)};
            const text = {json.dumps(text_question)};
            const review = {{ verified: true, reviewedBy: "Browser test fixture", reviewedOn: "2026-12-05" }};
            export const approvedExplanations = {{
              [image.id]: {{ ...review, evidence: explanationEvidence(image), byChoice: {{
                [{json.dumps(wrong["id"])}]: {{
                    why: "Testovací rozbor této možnosti.", tip: "Testovací vodítko k obrázku.",
                    sourceUrl: image.sourceUrl,
                }},
              }} }},
              [text.id]: {{ ...review, evidence: explanationEvidence(text), general: {{
                text: "Testovací obecné vysvětlení.", sourceUrl: text.sourceUrl,
              }} }},
            }};
        """
        with self.browser.new_context(service_workers="block") as context:
            approvals_available = False
            context.route("**/assets/explanations.mjs", lambda route: route.fulfill(
                body=approval_module if approvals_available else "export const approvedExplanations = {};",
                content_type="application/javascript",
            ))
            page = context.new_page()
            page.goto(self.origin + "/#trenink")
            setting = page.get_by_role("checkbox", name="Zobrazovat vysvětlení a tipy")
            expect(page.get_by_role("heading", name="Procvičování skupiny B")).to_be_visible()
            expect(setting).to_have_count(0)
            approvals_available = True
            page.reload()
            expect(setting).to_be_checked()
            setting.focus()
            page.keyboard.press("Space")
            page.reload()
            expect(setting).not_to_be_checked()
            page.get_by_role("link", name="Otázky", exact=True).click()
            search = page.get_by_role("searchbox", name="Najít otázku")
            search.fill(image_question["id"])
            page.locator(".catalogue-item > summary").click()
            page.get_by_role("button", name="Procvičit otázku").click()
            answer = page.locator(f'[data-action="answer"][data-value="{wrong["id"]}"]')
            answer.click()
            expect(page.get_by_role("status")).to_contain_text("Chybná odpověď")
            expect(page.locator(".explanation")).to_have_count(0)
            page.get_by_role("button", name="Odevzdat", exact=True).click()
            page.locator(".result-question > summary").click()
            expect(page.locator(".explanation")).to_have_count(0)

            page.get_by_role("link", name="Další trénink").click()
            setting.check()
            page.goto(self.origin + "/#vysledek")
            page.get_by_role("button", name="Zopakovat 1 chybu").click()
            answer.click()
            expect(page.get_by_text("Proč tahle odpověď neplatí")).to_be_visible()
            expect(page.get_by_text("Podle čeho to příště poznáš")).to_be_visible()
            expect(page.get_by_role("link", name="Zdroj vysvětlení")).to_have_attribute("href", image_question["sourceUrl"])

            page.evaluate("""(key) => {
                const state = JSON.parse(localStorage.getItem(key));
                state.session.mode = "timed";
                state.session.deadline = Date.now() + 900000;
                state.session.answers = {};
                localStorage.setItem(key, JSON.stringify(state));
            }""", STORAGE_KEY)
            page.reload()
            answer.click()
            expect(page.locator(".explanation, .choice-state")).to_have_count(0)
            page.get_by_role("button", name="Odevzdat", exact=True).click()
            page.locator(".result-question > summary").click()
            expect(page.get_by_role("heading", name="Proč", exact=True)).to_be_visible()
            expect(page.get_by_text("Testovací rozbor této možnosti.")).to_be_visible()

            page.get_by_role("link", name="Otázky", exact=True).click()
            search.fill(text_question["id"])
            page.locator(".catalogue-item > summary").click()
            expect(page.get_by_text("Proč je správná odpověď tahle")).to_be_visible()
            search.fill(other_question["id"])
            page.locator(".catalogue-item > summary").click()
            expect(page.locator(".explanation")).to_have_count(0)

    def test_mobile_catalogue_and_responsive_widths(self):
        item = next(iter(self.questions.values()))
        self.page.get_by_role("link", name="Otázky", exact=True).click()
        self.page.get_by_role("searchbox", name="Najít otázku").fill(item["id"].lower())
        expect(self.page.locator("#catalogue-count")).to_have_text("1–1 z 1 otázek")
        self.page.locator(".catalogue-item > summary").click()
        expect(self.page.locator(".catalogue-item")).to_contain_text("Správná odpověď")
        for width in (320, 390, 768, 1024, 1440):
            self.page.set_viewport_size({"width": width, "height": 780})
            self.assertTrue(self.page.evaluate(
                "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
            ), f"Catalogue overflows at {width}px")
        self.assertFalse(self.errors)

    def test_timed_session_does_not_pause_and_expires_on_reload(self):
        self.page.get_by_role("link", name="Trénink na čas", exact=True).click()
        self.page.get_by_role("button", name="Spustit časovaný trénink").click()
        expect(self.page.get_by_role("link", name="Co se změnilo")).to_be_hidden()
        if self.catalogue:
            for code in self.state()["session"]["questionIds"]:
                self.assertIn("B", self.questions[code]["groups"])
                self.assertEqual(self.questions[code]["category"], "safe-driving")
        self.answer(correctly=False)
        self.assertFalse(self.page.locator(".choice-state").count())
        tile = self.page.get_by_role("button", name="Otázka 1, zodpovězená", exact=True)
        expect(tile).to_have_text("1")
        expect(tile).to_have_css("background-color", "rgb(223, 239, 243)")
        expect(self.page.locator(".map-button.is-correct, .map-button.is-incorrect, .explanation")).to_have_count(0)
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
        expect(self.page.locator(".release-entry").nth(1).get_by_role("heading", name="Sada otázek")).to_be_visible()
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
        context.route("**/data/catalogue.json", lambda route: route.fulfill(body="null", content_type="application/json"))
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
        for question in self.dataset["questions"]:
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

    def test_catalogue_distinguishes_group_and_source_only_entries(self):
        if not self.catalogue:
            self.skipTest("Full catalogue has not been generated")
        unknown = next(q for q in self.catalogue["questions"] if q["status"] == "ready" and not q["groups"])
        unavailable = next(q for q in self.catalogue["questions"] if q["status"] != "ready")
        self.page.get_by_role("link", name="Katalog všech otázek", exact=False).click()
        query = self.page.get_by_role("searchbox", name="Najít otázku")
        self.page.get_by_label("Ověřená skupina").select_option("unknown")
        query.fill(unknown["id"])
        self.page.locator(".catalogue-item > summary").click()
        expect(self.page.get_by_text("Skupina neověřená", exact=True).last).to_be_visible()
        expect(self.page.get_by_role("button", name="Procvičit otázku")).to_be_enabled()
        self.page.get_by_label("Ověřená skupina").select_option("B")
        expect(self.page.locator("#catalogue-count")).to_have_text("0 otázek")
        self.page.get_by_label("Ověřená skupina").select_option("all")
        query.fill(unavailable["id"])
        self.page.locator(".catalogue-item > summary").click()
        expect(self.page.get_by_role("link", name="Otevřít v oficiálních eTestech")).to_be_visible()
        expect(self.page.get_by_role("button", name="Procvičit z výběru")).to_be_disabled()
        expect(self.page.get_by_role("button", name="Procvičit otázku")).to_have_count(0)

    def test_catalogue_video_answers_use_an_external_clip(self):
        if not self.catalogue:
            self.skipTest("Full catalogue has not been generated")
        video = next((q for q in self.catalogue["questions"] if q.get("videoPractice")), None)
        if not video:
            self.skipTest("The current build has no catalogue video practice")

        self.page.get_by_role("link", name="Otázky", exact=True).click()
        self.page.get_by_role("searchbox", name="Najít otázku").fill(video["id"])
        self.page.locator(".catalogue-item > summary").click()
        expect(self.page.get_by_role("link", name="Přehrát video na eTestech")).to_have_attribute(
            "href", video["media"][0]["url"],
        )
        expect(self.page.get_by_role("link", name="Otevřít v oficiálních eTestech")).to_have_attribute(
            "href", video["sourceUrl"] + "#:~:text=" + video["id"],
        )
        expect(self.page.get_by_role("button", name="Procvičit z výběru")).to_be_disabled()
        expect(self.page.locator("video, iframe")).to_have_count(0)
        self.page.get_by_text("Odpovědět po přehrání videa", exact=True).click()
        practice = video["videoPractice"]
        wrong = next(choice for choice in practice["choices"] if choice["id"] != practice["correctId"])
        self.page.locator(f'[data-action="video-answer"][data-value="{wrong["id"]}"]').click()
        expect(self.page.locator(".video-practice [role=status]")).to_contain_text("Chybná odpověď")
        expect(self.page.locator(".video-practice .choice.is-correct")).to_have_attribute(
            "data-value", practice["correctId"],
        )
        entries = self.catalogue["questions"]
        total = sum(q["status"] == "ready" or bool(q.get("videoPractice")) for q in entries)
        total_label = f"{total:,}".replace(",", " ")

        def stat(label):
            return self.page.locator(".progress-row").filter(has_text=label).locator("dd")

        self.page.get_by_role("link", name="Pokrok", exact=True).click()
        self.page.reload()
        expect(stat("Probrané otázky")).to_have_text(f"1 / {total_label}")
        expect(stat("K zopakování")).to_have_text("1")
        expect(stat("Denní cíl")).to_have_text("1 / 10")
        self.page.get_by_role("link", name="Řidičák volně – domů").click()
        expect(self.page.get_by_role("progressbar", name="Probrané otázky")).to_have_attribute("max", str(total))
        expect(self.page.locator(".home-catalogue strong")).to_have_text(f"{len(entries):,}".replace(",", " "))
        self.page.get_by_role("link", name="Procvičit chyby", exact=True).click()
        expect(self.page.get_by_role("button", name="Začít opakování")).to_have_count(0)
        self.page.get_by_role("link", name="Zopakovat videootázky").click()
        expect(self.page.locator("#question-filter")).to_have_value("video-mistakes")
        expect(self.page.locator("#catalogue-count")).to_have_text("1–1 z 1 otázek")
        row = self.page.locator(".catalogue-item > summary")
        expect(row).to_contain_text(video["id"])
        row.click()
        self.page.get_by_text("Odpovědět po přehrání videa", exact=True).click()
        self.page.locator(f'[data-action="video-answer"][data-value="{practice["correctId"]}"]').click()
        expect(self.page.locator(".video-practice [role=status]")).to_contain_text("Správná odpověď")
        row.click()
        expect(self.page.locator("#catalogue-count")).to_have_text("0 otázek")
        self.page.get_by_role("link", name="Pokrok", exact=True).click()
        expect(stat("Probrané otázky")).to_have_text(f"1 / {total_label}")
        expect(stat("K zopakování")).to_have_text("0")
        expect(stat("Naposledy správně")).to_have_text("1")

        self.page.get_by_role("link", name="Řidičák volně – domů").click()
        self.page.get_by_role("button", name="Pokračovat v procvičování").click()
        self.answer()
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.get_by_role("button", name="Ukončit a vyhodnotit").click()
        self.page.get_by_role("link", name="Pokrok", exact=True).click()
        expect(stat("Probrané otázky")).to_have_text(f"2 / {total_label}")

    def test_image_question_and_review_at_supported_widths(self):
        question = next((q for q in self.questions.values() if q.get("image")), None)
        if question is None:
            self.skipTest("The current build has no real question images")
        wrong = next(choice for choice in question["choices"] if choice["id"] != question["correctId"])
        captures = os.environ.get("CATALOGUE_SCREENSHOTS")
        for width in (360, 390, 768, 1440):
            with self.subTest(width=width), self.browser.new_context(
                viewport={"width": width, "height": 900}, service_workers="block",
            ) as context:
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(self.origin)
                expect(page.get_by_role("heading", level=1)).to_contain_text("Příprava na řidičák")
                if captures and width in (390, 1440):
                    path = Path(captures)
                    path.mkdir(parents=True, exist_ok=True)
                    suffix = "mobil" if width == 390 else "desktop"
                    page.screenshot(path=path / f"Ridicak-volne-{suffix}.png", full_page=True)
                self.assert_fits(page)
                page.get_by_role("link", name="Otázky", exact=True).click()
                page.get_by_role("searchbox", name="Najít otázku").fill(question["id"])
                page.locator(".catalogue-item > summary").click()
                expect(page.get_by_role("button", name="Procvičit otázku")).to_be_visible()
                self.assert_fits(page)
                page.get_by_role("button", name="Procvičit otázku").click()
                image = page.get_by_role("img", name="Obrázek k zadání")
                expect(image).to_be_visible()
                page.wait_for_function("document.querySelector('.question-media img').naturalWidth > 0")
                page.get_by_role("button", name="Zvětšit · obrázek k zadání").click()
                expect(page.get_by_role("dialog")).to_be_visible()
                page.keyboard.press("Escape")
                page.locator(f'[data-action="answer"][data-value="{wrong["id"]}"]').click()
                expect(page.get_by_role("status")).to_contain_text("Chybná odpověď")
                self.assert_fits(page)
                page.get_by_role("button", name="Odevzdat", exact=True).click()
                expect(page.get_by_role("heading", name="Výsledek tréninku")).to_be_visible()
                expect(page.get_by_role("heading", name="Chybné otázky (1)")).to_be_visible()
                page.locator(".result-question > summary").click()
                expect(page.get_by_role("img", name="Obrázek k zadání")).to_be_visible()
                expect(page.get_by_role("heading", name="Tvoje odpověď")).to_be_visible()
                self.assert_fits(page)
                self.assertFalse(errors)

    def test_other_catalogue_images_are_cached_on_demand(self):
        if not self.catalogue:
            self.skipTest("Full catalogue has not been generated")
        b_images = {
            entry["image"]["src"] for question in self.questions.values() if "B" in question["groups"]
            for entry in [question, *question["choices"]] if "image" in entry
        }
        catalogue_images = [
            question for question in self.questions.values()
            if question.get("image") and question["image"]["src"] not in b_images
        ]
        question = next(
            (question for question in catalogue_images if question["image"]["src"].endswith(".gif")),
            catalogue_images[0] if catalogue_images else None,
        )
        if question is None:
            self.skipTest("The current build has no catalogue-only prompt images")
        image_path = question["image"]["src"]
        self.page.wait_for_function("navigator.serviceWorker.controller !== null")
        self.assertFalse(self.page.evaluate(
            "async (path) => Boolean(await caches.match(new URL(path, location.href)))", image_path,
        ))
        self.page.get_by_role("link", name="Otázky", exact=True).click()
        self.page.get_by_role("searchbox", name="Najít otázku").fill(question["id"])
        self.page.locator(".catalogue-item > summary").click()
        self.page.wait_for_function(
            "async (path) => Boolean(await caches.match(new URL(path, location.href)))", arg=image_path,
        )
        self.context.set_offline(True)
        self.page.reload()
        self.page.get_by_role("searchbox", name="Najít otázku").fill(question["id"])
        self.page.locator(".catalogue-item > summary").click()
        self.page.wait_for_function("document.querySelector('.question-media img').naturalWidth > 0")

    def test_existing_progress_and_session_restore_in_catalogue_release(self):
        if not self.catalogue:
            self.skipTest("Full catalogue has not been generated")
        previous = self.dataset["questions"][0]
        code = previous["id"]
        self.page.evaluate("""([key, version, question]) => {
            const progress = { schema: 1, history: [], questions: {} };
            progress.questions[question.id] = {
                revision: question.revision, correctCount: 1, incorrectCount: 0, lastCorrect: true,
            };
            const session = {
                schema: 1, id: "stored-attempt", datasetVersion: version, mode: "practice",
                questionIds: [question.id], answers: { [question.id]: question.correctId },
                startedAt: Date.now() - 180000, deadline: null, status: "active", finishedAt: null,
            };
            localStorage.setItem(key, JSON.stringify({ progress, session, index: 0, marked: [question.id] }));
        }""", [STORAGE_KEY, self.dataset["version"], previous])
        self.page.goto(self.origin + "/#lekce")
        self.page.reload()
        expect(self.page.get_by_role("status")).to_contain_text("Správná odpověď")
        expect(self.page.get_by_role("button", name="Zrušit označení")).to_be_visible()
        self.page.get_by_role("button", name="Odevzdat", exact=True).click()
        expect(self.page.get_by_role("heading", name="Výsledek tréninku")).to_be_visible()
        self.assertEqual(self.state()["progress"]["questions"][code]["correctCount"], 2)

    def assert_fits(self, page):
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
