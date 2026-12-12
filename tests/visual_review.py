"""Capture four views of each state on a local build. Set AXE_PATH for WCAG checks."""

from playwright.sync_api import sync_playwright
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from threading import Thread
from pathlib import Path
import os, json


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kw):
        super().__init__(*args, directory="dist", **kw)

    def log_message(self, *args):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
Thread(target=server.serve_forever, daemon=True).start()
url = "http://127.0.0.1:" + str(server.server_port) + "/"
folder = Path(".work/screens")
folder.mkdir(exist_ok=True, parents=True)
axe_path = os.environ.get("AXE_PATH")
errors = []


def inject():
    if axe_path:
        p.add_script_tag(path=axe_path)


qs = json.loads(Path("web/data/catalogue.json").read_text())["questions"]
q = next(
    q for q in qs if q.get("image") and q["category"] == "traffic-situations" and q["image"]["width"] > 430
)
video = next(q for q in qs if q.get("videoPractice"))


def shot(name):
    p.evaluate("document.fonts.ready")
    p.wait_for_timeout(170)
    if name != "odpoved":
        p.evaluate("window.scrollTo(0,0)")
    p.screenshot(path=str(folder / f"{w}-{scheme}-{name}.png"))
    print(w, scheme, name, p.evaluate("document.documentElement.scrollWidth"), flush=True)
    if p.evaluate("document.documentElement.scrollWidth") > w:
        errors.append((w, scheme, name, "overflow"))
    if axe_path:
        issues = p.evaluate(
            """async()=> (await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})).violations.map(v=>[v.id,v.impact,v.nodes.length,v.nodes.map(n=>n.target[0]).slice(0,3)])"""
        )
        if issues:
            errors.append((w, scheme, name, issues))


def act(name):
    p.locator("[data-action=" + name + "]:visible").first.click()


def goto(name):
    p.goto(url + "#" + name)
    p.wait_for_timeout(100)


def select(code):
    goto("otazky")
    p.locator("#query").fill(code)
    p.locator(f'[data-action=one][data-value="{code}"]').click()
    p.wait_for_selector(".answers")


with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
    for w, h in [(390, 844), (1440, 900)]:
        for scheme in ["light", "dark"]:
            p = b.new_page(
                viewport={"width": w, "height": h},
                color_scheme=scheme,
                service_workers="allow",
                reduced_motion="reduce",
            )
            p.set_default_timeout(6000)
            p.on("pageerror", lambda err: errors.append(str(err)))
            p.goto(url)
            p.wait_for_selector("h1")
            p.wait_for_function("()=>!!navigator.serviceWorker.controller", timeout=20000)
            inject()
            for screen in [
                "domu",
                "trenink",
                "temata",
                "zkouska",
                "otazky",
                "chyby",
                "ulozene",
                "pokrok",
                "nastaveni",
                "projekt",
                "zmeny",
            ]:
                goto(screen)
                shot(screen)
            select(q["id"])
            p.locator(".picture img").first.evaluate("img=>img.decode()")
            act("save")
            shot("obrazek")
            act("zoom")
            shot("detail")
            act("close")
            p.locator(
                '[data-action=answer][data-value="'
                + next(c["id"] for c in q["choices"] if c["id"] != q["correctId"])
                + '"]'
            ).click()
            p.wait_for_selector(".feedback")
            shot("odpoved")
            act("finish")
            p.wait_for_selector(".score")
            shot("vysledek")
            goto("chyby")
            shot("oprava")
            goto("ulozene")
            shot("zalozky")
            select(video["id"])
            shot("video")
            act("answer")
            act("finish")
            p.wait_for_selector(".score")
            goto("zkouska")
            p.locator("#exam button").click()
            p.wait_for_selector(".answers")
            act("answer")
            act("mark")
            shot("test")
            act("finish")
            shot("odevzdani")
            act("submit")
            p.wait_for_selector(".score")
            shot("body")
            goto("pokrok")
            shot("historie")
            goto("domu")
            shot("po-treninku")
            p.context.set_offline(True)
            p.reload()
            p.wait_for_selector("h1")
            inject()
            shot("offline")
            p.close()
            p = b.new_page(viewport={"width": w, "height": h}, color_scheme=scheme, service_workers="block")
            p.route("**/data/catalogue.json", lambda route: route.fulfill(json={}))
            p.goto(url)
            p.wait_for_selector("h1")
            inject()
            shot("chyba-dat")
            p.close()

    b.close()
server.shutdown()
server.server_close()
if errors:
    raise SystemExit(errors)
