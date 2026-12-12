"""Run the testing branch's core flow in real Chromium."""

from base64 import b64decode
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
from pathlib import Path
from threading import Thread
import unittest

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
STORAGE_KEY = "ridicak-volne-preview-v1"


class QuietHandler(SimpleHTTPRequestHandler):
    offline = False
    update = False

    def do_GET(self):
        if self.offline:
            self.send_error(503)
            return
        if self.update and self.path == "/sw.js":
            body = (
                (ROOT / "dist/sw.js")
                .read_text()
                .replace("ridicak-volne-preview-", "ridicak-volne-preview-update-")
                .encode()
            )
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def log_message(self, _format, *args):
        pass


class BrowserSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = ROOT / "dist"
        dataset = json.loads((ROOT / "web/data/practice.json").read_text(encoding="utf-8"))
        cls.dataset = dataset
        catalogue_path = ROOT / "web/data/catalogue.json"
        cls.catalogue = (
            json.loads(catalogue_path.read_text(encoding="utf-8")) if catalogue_path.exists() else None
        )
        playable = (
            [q for q in cls.catalogue["questions"] if q["status"] == "ready"]
            if cls.catalogue
            else dataset["questions"]
        )
        cls.questions = {question["id"]: question for question in playable}
        handler = partial(QuietHandler, directory=directory)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.origin = f"http://127.0.0.1:{cls.server.server_port}"
        cls.playwright = sync_playwright().start()
        engine = os.environ.get("BROWSER", "chromium")
        cls.browser = getattr(cls.playwright, engine).launch(
            executable_path=os.environ.get("CHROMIUM_PATH") if engine == "chromium" else None
        )
        cls.video = {q["id"]: q for q in cls.catalogue["questions"] if "videoPractice" in q}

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
        self.page.set_default_timeout(5000)
        self.page.goto(self.origin)
        expect(self.page.get_by_role("heading", level=1)).to_contain_text("Přehled")

    def state(self):
        return self.page.evaluate("(key) => JSON.parse(localStorage.getItem(key))", STORAGE_KEY)

    def answer(self, *, correctly=True):
        state = self.state()
        question = self.questions[state["session"]["questionIds"][state["index"]]]
        option = next(
            choice for choice in question["choices"] if (choice["id"] == question["correctId"]) == correctly
        )
        self.page.locator(f'[data-action="answer"][data-value="{option["id"]}"]').click()

    def click(self, action, value=None, page=None):
        target = page or self.page
        selector = f'[data-action="{action}"]'
        if value is not None:
            selector += f'[data-value="{value}"]'
        target.locator(selector + ":visible").first.click()

    def screen(self, name):
        self.page.goto(self.origin + "/#" + name)
        self.page.wait_for_function("() => !!document.querySelector('main h1')")

    def ready(self):
        self.page.wait_for_function("() => !!navigator.serviceWorker?.controller", timeout=20000)

    def one(self, code, page=None):
        p = page or self.page
        p.goto(self.origin + "/#otazky")
        p.locator("#query").fill(code)
        self.click("one", code, p)
        expect(p.locator(".answers")).to_be_visible()

    def exam(self):
        self.screen("zkouska")
        self.page.locator("#exam .primary").click()
        expect(self.page.locator("[data-clock]")).to_be_visible()
        expect(self.page.locator(".spot")).to_have_count(25)

    def test_home_layout_and_assets_use_one_release(self):
        state = self.page.evaluate("""async () => {
          await document.fonts.ready;
          return {paths:performance.getEntriesByType('resource').map(e=>new URL(e.name).pathname)
            .filter(p=>/\\.(mjs|json|woff2|ttf|css|svg)$/.test(p)&&!p.includes('icons/')),
            font:document.fonts.check('16px "Atkinson Hyperlegible Next"'),
            loaded:document.fonts.check('700 16px "Plus Jakarta Sans Variable"')};
        }""")
        self.assertTrue(state["font"] and state["loaded"])
        paths = {path.split("/")[2] for path in state["paths"]}
        self.assertEqual(len(paths), 1)
        self.assertRegex(paths.pop(), r"^[a-f0-9]{16}$")
        expect(self.page.locator(".topics .tile")).to_have_count(7)
        for width, height in [(320, 568), (390, 844), (430, 932), (768, 1024), (1440, 900)]:
            self.page.set_viewport_size({"width": width, "height": height})
            self.assert_fits(self.page)
            if width < 1000:
                self.assertLess(self.page.locator("nav").bounding_box()["height"], 100)
            expect(self.page.locator(".drive .primary")).to_be_in_viewport()
        self.click("theme")
        expect(self.page.locator("html")).to_have_attribute("data-theme", "dark")
        self.page.reload()
        expect(self.page.locator("html")).to_have_attribute("data-theme", "dark")

    def test_practice_results_mistakes_and_restored_progress(self):
        self.screen("trenink")
        self.click("start", "random:10")
        expect(self.page.locator(".answers")).to_be_visible()
        ids = self.state()["session"]["questionIds"]
        for index in range(10):
            if index == 2:
                self.click("mark")
            wrong = index in (2, 4)
            self.answer(correctly=not wrong)
            expect(self.page.locator(".feedback")).to_contain_text("Chybná" if wrong else "Správná")
            expect(self.page.locator(".spot").nth(index)).to_have_class(
                re.compile("wrong" if wrong else "right")
            )
            if index < 9:
                self.click("forward")
                expect(self.page.locator(".qmeta b")).to_contain_text(f"{index+2} /")
        self.click("finish")
        expect(self.page.locator(".score .ring")).to_contain_text("80 %")
        expect(self.page.locator("details[open] article")).to_have_count(2)
        expect(self.page.locator("details[open] article").first).to_contain_text(ids[2])
        expect(self.page.locator("details[open] article").last).to_contain_text(ids[4])
        expect(self.page.locator("details[open] .wrong")).to_have_count(2)
        history = self.state()["progress"]["history"]
        self.assertEqual(history[0]["correct"], 8)
        self.page.reload()
        self.click("repeat")
        expect(self.page.locator(".spot")).to_have_count(2)
        self.assertCountEqual(self.state()["session"]["questionIds"], [ids[2], ids[4]])
        self.answer()
        self.click("forward")
        expect(self.page.locator(".qmeta b")).to_contain_text("2 /")
        self.answer()
        self.click("finish")
        expect(self.page.locator(".score")).to_contain_text("100 %")
        self.screen("chyby")
        expect(self.page.locator(".empty")).to_be_visible()
        self.assertEqual(len(self.state()["progress"]["history"]), 2)
        self.assertFalse(self.errors)

    def test_perfect_and_incomplete_practice_results(self):
        self.click("start")
        for index in range(10):
            expect(self.page.locator(".qmeta b")).to_contain_text(f"{index+1} /")
            self.answer()
            self.click("forward" if index < 9 else "finish")
        expect(self.page.locator(".score")).to_contain_text("100 %")
        expect(self.page.locator("[data-action=repeat]")).to_have_count(0)
        expect(self.page.locator("summary")).to_have_text("Správně (10)")
        self.screen("trenink")
        self.click("start", "random:5")
        expect(self.page.locator(".answers")).to_be_visible()
        self.answer(correctly=False)
        self.click("finish")
        expect(self.page.locator("dialog")).to_contain_text("Bez odpovědi 4")
        self.click("submit")
        expect(self.page.locator("details:not([open]) summary")).to_have_text("Bez odpovědi (4)")
        self.click("repeat")
        expect(self.page.locator(".spot")).to_have_count(1)

    def test_explanation_preference_and_timed_feedback(self):
        image_question = next(q for q in self.questions.values() if q.get("image") and "B" in q["groups"])
        text_question = next(q for q in self.questions.values() if not q.get("image"))
        wrong = next(
            choice for choice in image_question["choices"] if choice["id"] != image_question["correctId"]
        )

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
            context.route(
                "**/assets/explanations.mjs",
                lambda route: route.fulfill(
                    body=(
                        approval_module if approvals_available else "export const approvedExplanations = {};"
                    ),
                    content_type="application/javascript",
                ),
            )
            page = context.new_page()
            page.set_default_timeout(5000)
            page.goto(self.origin + "/#nastaveni")
            setting = page.locator("#show-explanations")
            expect(page.locator("h1")).to_have_text("Nastavení")
            expect(setting).to_have_count(0)
            approvals_available = True
            page.reload()
            expect(setting).to_be_checked()
            setting.uncheck()
            page.wait_for_function(
                "key=>JSON.parse(localStorage.getItem(key))?.showExplanations===false", arg=STORAGE_KEY
            )
            page.reload()
            expect(setting).not_to_be_checked()
            self.one(image_question["id"], page)
            self.click("answer", wrong["id"], page)
            expect(page.locator(".feedback")).to_be_visible()
            expect(page.locator(".explanation")).to_have_count(0)
            self.click("finish", page=page)
            expect(page.locator(".score")).to_be_visible()
            expect(page.locator(".explanation")).to_have_count(0)
            page.goto(self.origin + "/#nastaveni")
            setting.check()
            page.wait_for_function(
                "key=>JSON.parse(localStorage.getItem(key))?.showExplanations===true", arg=STORAGE_KEY
            )
            self.one(image_question["id"], page)
            self.click("answer", wrong["id"], page)
            expect(page.locator(".explanation")).to_contain_text("Testovací rozbor této možnosti.")
            expect(page.locator(".explanation")).to_contain_text("Testovací vodítko k obrázku.")
            self.click("finish", page=page)
            expect(page.locator(".review .explanation")).to_be_visible()
            page.evaluate(
                """key=>{
              const data=JSON.parse(localStorage.getItem(key));
              Object.assign(data.session,{mode:'timed',id:'legacy',status:'active',finishedAt:null,deadline:Date.now()+60000});
              localStorage.setItem(key,JSON.stringify(data));
            }""",
                STORAGE_KEY,
            )
            page.reload()
            expect(page.locator("[data-clock]")).to_be_visible()
            expect(page.locator(".explanation,.feedback,.right,.wrong")).to_have_count(0)

    def test_mobile_catalogue_and_responsive_widths(self):
        for width, height in [(320, 568), (390, 844), (430, 932), (768, 1024), (1440, 900)]:
            self.page.set_viewport_size({"width": width, "height": height})
            for name in (
                "trenink",
                "temata",
                "zkouska",
                "pokrok",
                "nastaveni",
                "projekt",
                "zmeny",
                "chyby",
                "ulozene",
                "otazky",
            ):
                self.screen(name)
                self.page.wait_for_timeout(35)
                self.assert_fits(self.page)
            self.page.locator("#query").fill(self.dataset["questions"][0]["id"])
            expect(self.page.locator(".result-row")).to_have_count(1)
            self.page.locator(".catalogue-detail summary").click()
            expect(self.page.locator(".catalogue-detail")).to_contain_text("Správná odpověď")
            self.assert_fits(self.page)

    def test_timed_session_does_not_pause_and_expires_on_reload(self):
        self.exam()
        self.answer()
        self.click("mark")
        before = self.state()["session"]["deadline"]
        expect(self.page.locator(".feedback,.wrong,.right,.explanation")).to_have_count(0)
        self.screen("pokrok")
        expect(self.page.locator("[data-clock]")).to_be_visible()
        self.assertEqual(self.state()["session"]["deadline"], before)
        self.page.reload()
        expect(self.page.locator(".spot.selected")).to_have_count(1)
        self.assertEqual(self.state()["session"]["deadline"], before)
        self.page.add_init_script(f"Date.now=()=>{before+100}")
        self.page.reload()
        expect(self.page.locator("h1")).to_contain_text("Výsledek orientační zkoušky")
        self.assertEqual(self.state()["session"]["status"], "expired")
        self.assertEqual(len(self.state()["progress"]["history"]), 1)
        self.assertFalse(self.errors)

    def test_two_tabs_keep_answers_and_submit_only_once(self):
        self.exam()
        other = self.context.new_page()
        other.goto(self.origin)
        before = self.state()["session"]["deadline"]
        expect(other.locator("[data-clock]")).to_be_visible()
        self.answer()
        expect(other.locator(".answer.selected")).to_have_count(1)
        self.click("forward", page=other)
        expect(self.page.locator(".qmeta b")).to_contain_text("2 /")
        self.answer(correctly=False)
        self.click("finish")
        self.click("finish", page=other)
        self.click("submit")
        expect(other.locator("dialog")).not_to_be_visible()
        self.assertEqual(self.state()["session"]["deadline"], before)
        self.assertEqual(len(self.state()["progress"]["history"]), 1)
        self.assertEqual(self.state()["progress"]["history"][0]["points"], 2)

    def disconnect(self):
        # Playwright WebKit aborts reload before dispatching the worker when
        # set_offline is on. Make the actual server unavailable instead.
        QuietHandler.offline = True
        self.addCleanup(setattr, QuietHandler, "offline", False)
        if os.environ.get("BROWSER") != "webkit":
            self.context.set_offline(True)

    def test_first_install_does_not_prompt_for_an_update(self):
        self.ready()
        self.screen("nastaveni")
        expect(self.page.locator("#cache-status")).to_contain_text("připravena")
        expect(self.page.locator("body")).not_to_contain_text("Nová verze je připravena")
        expect(self.page.locator("#toast")).not_to_contain_text("Aktualizace je připravena")

    def test_update_waits_and_resumes_active_exam(self):
        self.ready()
        self.exam()
        self.answer()
        expect(self.page.locator(".answer.selected")).to_be_visible()
        before = self.state()["session"]
        QuietHandler.update = True
        self.addCleanup(setattr, QuietHandler, "update", False)
        self.page.evaluate("async()=>{const r=await navigator.serviceWorker.ready;await r.update()}")
        self.page.wait_for_function("async()=>!!(await navigator.serviceWorker.ready).waiting", timeout=20000)
        expect(self.page.locator("[data-clock]")).to_be_visible()
        self.page.close()
        self.page = self.context.new_page()
        self.page.goto(self.origin)
        self.page.wait_for_function(
            "async()=> (await caches.keys()).some(k=>k.includes('preview-update-'))", timeout=15000
        )
        expect(self.page.locator(".answer.selected")).to_be_visible()
        after = self.state()["session"]
        for key in ["id", "deadline", "answers", "questionIds"]:
            self.assertEqual(before[key], after[key])

    def test_after_first_load_practice_works_offline(self):
        self.ready()
        self.disconnect()
        self.page.reload()
        if os.environ.get("BROWSER") != "webkit":
            expect(self.page.locator(".notice")).to_contain_text("offline")
        else:
            expect(self.page.locator("h1")).to_have_text("Přehled")
        self.screen("zmeny")
        expect(self.page.locator("main")).to_contain_text("Databáze otázek")
        self.screen("domu")
        self.click("start")
        expect(self.page.locator(".answers")).to_be_visible()
        self.answer()
        expect(self.page.locator(".feedback.right")).to_be_visible()
        self.assertFalse(self.errors)

    def test_mobile_practice_fits_and_accepts_keyboard_input(self):
        self.page.set_viewport_size({"width": 320, "height": 568})
        self.page.keyboard.press("Tab")
        self.page.keyboard.press("Enter")
        expect(self.page.locator("main")).to_be_focused()
        self.click("start")
        expect(self.page.locator(".answers")).to_be_visible()
        question = self.questions[self.state()["session"]["questionIds"][0]]
        expect(self.page.locator(".choice")).to_have_count(len(question["choices"]))
        index = [q["id"] for q in question["choices"]].index(question["correctId"])
        self.page.keyboard.press(str(index + 1))
        expect(self.page.locator(".feedback.right")).to_be_visible()
        self.page.keyboard.press("f")
        expect(self.page.locator(".spot svg[width='12']")).to_have_count(1)
        self.page.keyboard.press("ArrowRight")
        expect(self.page.locator(".qmeta b")).to_contain_text("2 /")
        self.assert_fits(self.page)
        self.assertEqual(
            self.page.locator(".question-actions").evaluate("(e)=>getComputedStyle(e).position"), "static"
        )
        self.assertFalse(self.errors)

    def test_mobile_question_and_answer_image_zoom(self):
        image_bytes = b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAC0lEQVR4nGNgQAYAAA4AAamRc7EAAAAASUVORK5CYII="
        )
        checksum = sha256(image_bytes).hexdigest()
        path = f"./media/{checksum}.png"
        image = {"src": path, "sha256": checksum, "width": 2, "height": 2}
        original = self.dataset["questions"][0]
        choices = [original["choices"][0], {**original["choices"][1], "text": "", "image": image}]
        question = {**original, "choices": choices, "correctId": choices[0]["id"], "image": image}
        context = self.browser.new_context(
            viewport={"width": 320, "height": 640},
            service_workers="block",
        )
        self.addCleanup(context.close)
        context.route(
            "**/data/practice.json",
            lambda route: route.fulfill(
                json={**self.dataset, "questions": [question]},
            ),
        )
        context.route(
            "**/data/catalogue.json",
            lambda route: route.fulfill(body="null", content_type="application/json"),
        )
        context.route(
            f"**/{checksum}.png", lambda route: route.fulfill(body=image_bytes, content_type="image/png")
        )
        page = context.new_page()
        page.set_default_timeout(5000)
        page.goto(self.origin)
        page.get_by_role("button", name="Začít trénink").click()
        expect(page.locator(".choice")).to_have_count(2)
        for label in ("Obrázek k zadání", "Obrázek k možnosti B"):
            page.get_by_role("button", name=f"Zvětšit · {label}").click()
            frame = page.locator(".zoom-frame")
            expect(frame).to_be_visible()
            self.click("scale", page=page)
            expect(frame).to_have_class("zoom-frame double")
            page.wait_for_function(
                "()=>{const e=document.querySelector('.zoom-frame');return e.scrollWidth>e.clientWidth}"
            )
            page.keyboard.press("Escape")
            expect(frame).not_to_be_visible()
        self.assert_fits(page)

    def test_published_images_load_from_the_offline_cache(self):
        self.ready()
        self.disconnect()
        self.page.reload()
        images = {
            item["image"]["src"]
            for q in self.dataset["questions"]
            for item in [q, *q["choices"]]
            if "image" in item
        }
        self.assertTrue(images)
        self.assertTrue(
            self.page.evaluate(
                """paths=>Promise.all(paths.map(async path=>{
            const img=new Image();img.src=path;await img.decode();return img.naturalWidth>0;
        })).then(results=>results.every(Boolean))""",
                list(images),
            )
        )
        self.assertFalse(self.errors)

    def test_catalogue_distinguishes_group_and_source_only_entries(self):
        self.screen("otazky")
        self.page.locator("#group").select_option("B")
        expected = sum("B" in row["groups"] for row in self.catalogue["questions"])
        expect(self.page.locator("#listing .line p")).to_contain_text(str(expected))
        self.page.locator("#group").select_option("")
        self.page.locator("#query").fill("RP0605025")
        expect(self.page.locator(".result-row")).to_contain_text("Mimo trénink")
        expect(self.page.locator("#listing button")).to_have_count(0)
        self.page.locator("#type").select_option("video")
        expect(self.page.locator("#listing .line p")).to_contain_text("0")

    def test_catalogue_video_answers_use_an_external_clip(self):
        q = next(iter(self.video.values()))
        self.one(q["id"])
        expect(self.page.locator("video,iframe")).to_have_count(0)
        expect(self.page.locator(".clip a")).to_have_attribute("href", q["media"][0]["url"])
        video = q["videoPractice"]
        wrong = next(c["id"] for c in video["choices"] if c["id"] != video["correctId"])
        self.click("answer", wrong)
        expect(self.page.locator(".feedback.wrong")).to_be_visible()
        self.click("finish")
        expect(self.page.locator(".review .clip a")).to_be_visible()
        self.screen("pokrok")
        expect(self.page.locator(".summary")).to_contain_text("1 /")
        self.screen("chyby")
        expect(self.page.locator(".result-row")).to_have_count(1)
        self.click("list")
        self.click("answer", video["correctId"])
        self.click("finish")
        expect(self.page.locator(".score")).to_contain_text("100 %")
        self.screen("chyby")
        expect(self.page.locator(".empty")).to_be_visible()
        self.assertEqual(self.state()["progress"]["questions"][q["id"]]["correctCount"], 1)

    def test_image_question_and_review_at_supported_widths(self):
        q = next(q for q in self.questions.values() if q.get("image") and "B" in q["groups"])
        self.one(q["id"])
        self.answer(correctly=False)
        for width in (320, 390, 430, 768, 1440):
            self.page.set_viewport_size({"width": width, "height": 844})
            expect(self.page.locator(".picture img").first).to_be_visible()
            self.assert_fits(self.page)
        self.click("finish")
        expect(self.page.locator(".review img").first).to_be_visible()
        for width in (320, 390, 430, 768, 1440):
            self.page.set_viewport_size({"width": width, "height": 844})
            self.assert_fits(self.page)

    def test_other_catalogue_images_are_cached_on_demand(self):
        self.ready()
        visited = set(
            self.page.evaluate(
                "async()=> (await (await caches.open((await caches.keys())[0])).keys()).map(r=>r.url)"
            )
        )
        q = next(
            q
            for q in self.questions.values()
            if q.get("image")
            and self.origin + q["image"]["src"][1:] not in visited
            and q["image"]["src"].endswith(".gif")
        )
        self.one(q["id"])
        self.page.wait_for_function("()=>document.querySelector('.picture img')?.naturalWidth>0")
        self.page.wait_for_function(
            "async path=>Boolean(await caches.match(new URL(path,location.href)))", arg=q["image"]["src"]
        )
        self.assertTrue(
            self.page.evaluate(
                "async path=>!!(await caches.match(new URL(path,location.href)))", q["image"]["src"]
            )
        )
        self.disconnect()
        self.page.reload()
        self.page.wait_for_function("()=>document.querySelector('.picture img')?.naturalWidth>0")
        self.page.locator(".picture img").first.evaluate("img=>img.decode()")
        self.assertFalse(self.errors)

    def test_export_import_reset_and_saved_questions(self):
        self.screen("otazky")
        self.click("save")
        self.screen("nastaveni")
        self.page.locator('[name="daily"]').fill("23")
        self.page.locator("#goals button").click()
        expect(self.page.locator("#toast")).to_contain_text("uloženy")
        with self.page.expect_download() as downloaded:
            self.click("export")
        path = downloaded.value.path()
        self.click("reset")
        self.click("close")
        self.assertEqual(len(self.state()["saved"]), 1)
        self.click("reset")
        self.click("replace")
        expect(self.page.locator("dialog")).not_to_be_visible()
        self.assertFalse(self.state()["saved"])
        self.click("import")
        self.page.locator("#file").set_input_files(
            {"name": "bad.json", "mimeType": "application/json", "buffer": b"{}"}
        )
        expect(self.page.locator("#toast")).to_contain_text("Neplatná")
        self.page.locator("#file").set_input_files(path)
        expect(self.page.locator("dialog")).to_be_visible()
        self.click("replace")
        expect(self.page.locator("dialog")).not_to_be_visible()
        self.assertEqual(self.state()["daily"], 23)
        self.screen("ulozene")
        expect(self.page.locator(".result-row")).to_have_count(1)

    def test_failed_data_download_keeps_progress(self):
        with self.browser.new_context(service_workers="block", color_scheme="dark") as context:
            page = context.new_page()
            page.goto(self.origin)
            self.click("start", page=page)
            expect(page.locator(".answers")).to_be_visible()
            old = page.evaluate("k=>localStorage.getItem(k)", STORAGE_KEY)
            context.route("**/data/catalogue.json", lambda route: route.fulfill(json={"questions": []}))
            page.reload()
            expect(page.locator("h1")).to_contain_text("nepodařilo načíst")
            expect(page.locator("html")).to_have_attribute("data-theme", "dark")
            self.assertEqual(old, page.evaluate("k=>localStorage.getItem(k)", STORAGE_KEY))

    def test_optional_media_and_offline_exam(self):
        self.ready()
        self.screen("nastaveni")
        self.click("download")
        self.page.wait_for_function(
            """()=>{
            const m = document.querySelector('#cache-status')?.textContent.match(/(\\d+) z (\\d+)/);
            return m && m[1]===m[2] && !document.querySelector('[data-action=download]').disabled;
        }""",
            timeout=45000,
        )
        self.disconnect()
        self.page.reload()
        self.exam()
        self.assertEqual(len(self.state()["session"]["questionIds"]), 25)

    def test_large_text_and_keyboard_focus(self):
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.page.evaluate("document.documentElement.style.fontSize='200%'")
        for route in ["domu", "trenink", "temata", "otazky", "pokrok", "nastaveni", "zkouska"]:
            self.screen(route)
            self.page.wait_for_timeout(60)
            with self.subTest(route=route):
                self.assert_fits(self.page)
        self.screen("domu")
        self.click("start")
        expect(self.page.locator("h1")).to_be_focused()
        self.assert_fits(self.page)

    def test_custom_topics_and_extended_exam(self):
        self.screen("temata")
        self.click("toggle")
        self.page.locator('[name=topic][value="first-aid"]').check()
        self.page.locator("[name=count]").fill("3")
        self.page.locator("#custom .primary").click()
        expect(self.page.locator(".spot")).to_have_count(3)
        for code in self.state()["session"]["questionIds"]:
            self.assertEqual(self.questions[code]["category"], "first-aid")
        self.click("finish")
        self.click("submit")
        expect(self.page.locator(".score")).to_be_visible()
        self.screen("zkouska")
        self.page.locator("[name=minutes][value='60']").check()
        self.page.locator("#exam .primary").click()
        expect(self.page.locator(".spot")).to_have_count(25)
        s = self.state()["session"]
        self.assertEqual(s["deadline"] - s["startedAt"], 3600000)

    def test_existing_progress_and_session_restore_in_catalogue_release(self):
        if not self.catalogue:
            self.skipTest("Full catalogue has not been generated")
        previous = self.dataset["questions"][0]
        code = previous["id"]
        self.page.evaluate(
            """([key, version, question]) => {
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
        }""",
            [STORAGE_KEY, self.dataset["version"], previous],
        )
        self.page.goto(self.origin + "/#lekce")
        self.page.reload()
        expect(self.page.locator(".feedback")).to_contain_text("Správná odpověď")
        expect(self.page.get_by_role("button", name="Zrušit označení")).to_be_visible()
        self.page.get_by_role("button", name="Odevzdat", exact=True).click()
        expect(self.page.get_by_role("heading", name="Výsledek tréninku")).to_be_visible()
        self.assertEqual(self.state()["progress"]["questions"][code]["correctCount"], 2)

    def test_sign_catalogue_filter_favourite_and_official_link(self):
        page = self.page
        self.screen("znacky/katalog")
        page.locator("#sg-query").fill("p 6")
        expect(page.locator(".sg-card")).to_have_count(1)
        page.locator(".sg-card").click()
        self.click("sign", "save:P6")
        expect(page.locator('[data-value="save:P6"]')).to_have_attribute("aria-pressed", "true")
        page.reload()
        expect(page.locator('[data-value="save:P6"]')).to_have_attribute("aria-pressed", "true")
        self.screen("znacky/katalog")
        self.click("sign", "saved")
        expect(page.locator(".sg-card")).to_have_count(1)
        self.click("sign", "clear")
        page.locator("#sg-category").select_option("V")
        expect(page.locator(".sg-card").first).to_contain_text("V ")
        self.click("sign", "filtered")
        expect(page.locator(".sg-choices")).to_be_visible()
        self.screen("znacky/detail/P6")
        self.click("sign", "official:P6")
        expect(page.locator(".answers")).to_be_visible()
        self.assertEqual(self.state()["session"]["questionIds"], ["RP1601012"])
        self.assertEqual(self.errors, [])

    def test_sign_lessons_and_quiz_modes(self):
        page = self.page
        page.locator("main .sg-shortcut").click()
        self.click("sign", "continue")
        expect(page.locator(".sg-copy")).to_contain_text("Stůj")
        page.keyboard.press("ArrowRight")
        expect(page.locator(".sg-copy")).to_contain_text("P 4")
        self.click("sign", "quiz")
        expect(page.locator(".sg-choices")).to_be_visible()
        page.keyboard.press("1")
        expect(page.locator(".sg-feedback")).to_be_visible()
        page.keyboard.press("ArrowRight")
        expect(page.locator('[data-value="answer:1:0"]')).to_be_visible()
        for mode in ("name", "picture", "pair", "scene", "review", "mixed"):
            self.screen("znacky/trenink")
            self.click("sign", "run:" + mode)
            expect(page.locator(".sg-choice")).to_have_count(2 if mode == "pair" else 3)
            if mode in ("picture", "pair"):
                expect(page.locator(".sg-pictures")).to_be_visible()
            page.locator(".sg-choice").first.click()
            expect(page.locator(".sg-feedback")).to_be_visible()
            if mode == "pair":
                expect(page.locator(".sg-feedback img")).to_have_count(2)
        self.assertEqual(len(self.state()["signs"]["days"]), 1)
        self.assertEqual(page.locator("main > .notice").count(), 0)
        page.reload()
        expect(page.locator(".sg-daily")).to_contain_text("7 / 10")
        self.assertFalse(self.state()["progress"]["questions"])
        self.assertEqual(self.errors, [])

    def test_sign_full_test_placement_feedback_and_sprint(self):
        page = self.page
        self.screen("znacky/uroven/1")
        self.click("sign", "check:1:0")
        expect(page.locator(".sg-choices")).to_be_visible()
        self.screen("znacky/detail/B29")
        self.click("sign", "one:B29")
        page.locator(".sg-choice").first.click()
        expect(page.locator(".sg-feedback")).to_be_visible()
        self.click("sign", "forward")
        expect(page.locator(".sg-result")).to_be_visible()
        self.screen("znacky/test")
        self.click("sign", "exam:all")
        size = len(json.loads((ROOT / "web/data/signs.json").read_text())["cards"])
        expect(page.locator(".sg-lesson")).to_contain_text(f"1 / {size}")
        self.screen("znacky/test")
        self.click("sign", "exam:seen")
        page.locator(".sg-choice").first.click()
        expect(page.locator(".sg-result")).to_be_visible()
        self.screen("znacky/trenink")
        self.click("sign", "run:sprint")
        page.locator(".sg-choice").first.click()
        expect(page.locator('[data-value="answer:1:0"]')).to_be_visible()
        page.evaluate("()=>{const t=Date.now();Date.now=()=>t+61000}")
        expect(page.locator(".sg-result")).to_be_visible()
        self.assertIn(self.state()["signs"]["best"], [0, 1])
        self.assertEqual(self.errors, [])

    def test_sign_complete_catalogue_on_mobile(self):
        page = self.page
        page.set_viewport_size({"width": 390, "height": 844})
        self.screen("znacky/test")
        self.click("sign", "exam:all")
        expect(page.locator(".sg-choice").first).to_be_visible()
        size = len(json.loads((ROOT / "web/data/signs.json").read_text())["cards"])
        # Exercise the actual button handlers, including the storage lock on every answer.
        answered = page.evaluate(
            """async size => {
                for (let i=0; i<size; i++) {
                    const button=document.querySelector(".sg-choice");
                    if (!button || document.documentElement.scrollWidth>innerWidth) {
                        throw Error("Missing or overflowing choices at " + i);
                    }
                    button.click();
                    const start=performance.now();
                    while(button.isConnected){
                        if(performance.now()-start>5000) throw Error("Stuck at " + i);
                        await new Promise(resolve=>setTimeout(resolve,5));
                    }
                }
                return document.querySelector(".sg-result strong").textContent;
            }""",
            size,
        )
        self.assertTrue(answered.endswith(f"/ {size}"))
        self.assertEqual(len(self.state()["signs"]["cards"]), size)
        self.assertFalse(self.state()["progress"]["questions"])
        self.assert_fits(page)
        self.click("sign", "retry")
        expect(page.locator(".sg-choices")).to_be_visible()
        page.reload()
        expect(page.locator(".sg-daily")).to_contain_text(f"{size} / 10")
        self.assertEqual(self.errors, [])

    def test_sign_offline_catalogue_and_images(self):
        self.ready()
        self.disconnect()
        self.screen("znacky/katalog")
        self.page.reload()
        expect(self.page.locator(".sg-grid")).to_be_visible()
        count = self.page.evaluate("""async()=>{
          const base=new URL("../data/",document.querySelector("script[type=module]").src);
          const data=await (await fetch(new URL("signs.json",base))).json();
          const images=data.cards.flatMap(c=>c.art);
          for(let offset=0;offset<images.length;offset+=25){
            await Promise.all(images.slice(offset,offset+25).map(async a=>{
              const img=new Image();img.src=new URL(a.path,base);
              await img.decode();
              if(!img.naturalWidth)throw Error(a.path);
            }));
          }
          return images.length;
        }""")
        self.assertEqual(count, len(list((ROOT / "web/data/signs").glob("*.webp"))))
        self.click("sign", "filtered")
        self.page.locator(".sg-choice").first.click()
        expect(self.page.locator(".sg-feedback")).to_be_visible()
        self.assertEqual(self.errors, [])

    def test_sign_layouts_and_accessibility_controls(self):
        page = self.page
        for width, theme in [(320, "light"), (390, "dark"), (768, "light"), (1024, "dark"), (1440, "light")]:
            page.set_viewport_size({"width": width, "height": 850})
            page.emulate_media(color_scheme=theme, reduced_motion="reduce")
            for route, selector in [
                ("znacky", ".sg-board"),
                ("znacky/katalog", ".sg-grid"),
                ("znacky/detail/B3", ".sg-study"),
                ("znacky/trenink", ".sg-modes"),
            ]:
                self.screen(route)
                expect(page.locator(selector)).to_be_visible()
                expect(page.locator("html")).to_have_attribute("data-theme", theme)
                self.assert_fits(page)
            self.click("sign", "run:picture")
            expect(page.locator(".sg-pictures")).to_be_visible()
            self.assert_fits(page)
        self.screen("znacky")
        page.locator("#sign-explanations").uncheck()
        self.click("sign", "run:name")
        expect(page.locator(".sg-choice")).to_have_count(3)
        page.keyboard.press("1")
        expect(page.locator(".sg-feedback")).to_be_visible()
        expect(page.locator(".sg-feedback")).not_to_contain_text("Podle čeho")
        self.assertEqual(self.errors, [])

    def assert_fits(self, page):
        self.assertTrue(
            page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
