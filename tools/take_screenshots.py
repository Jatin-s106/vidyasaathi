"""Drive the REAL running app in headless Chrome and save screenshots.

Usage:  (terminal 1)  python app.py
        (terminal 2)  python tools/take_screenshots.py
Needs: pip install playwright   (and a Chrome/Chromium browser)
"""
import json
import shutil
import sys
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)
URL = "http://127.0.0.1:5000"
USER = "demo_student_01"
KB = json.loads((ROOT / "data" / "knowledge_base.json").read_text(encoding="utf-8"))
ANSWERS = {q["q"]: q["answer"] for t in KB["topics"] for q in t["questions"]}
CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")


def post(path, body):
    req = urllib.request.Request(URL + path, data=json.dumps({"user": USER, **body}).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))


def seed_progress():
    """Answer real questions through the real API so the dashboard has data."""
    plan = [  # (topic, question index, answer correctly?)
        ("photosynthesis", 0, True), ("photosynthesis", 1, True), ("photosynthesis", 2, True),
        ("fractions", 0, True), ("fractions", 1, True), ("fractions", 2, True),
        ("percentages", 0, True), ("percentages", 1, False), ("percentages", 1, True),
        ("what_is_ai", 0, True), ("what_is_ai", 1, True),
        ("water_cycle", 0, True), ("water_cycle", 1, False),
        ("linear_equations", 0, True),
    ]
    topics = {t["id"]: t for t in KB["topics"]}
    for tid, i, ok in plan:
        q = topics[tid]["questions"][i]
        post("/api/answer", {"qid": f"{tid}:{i}", "choice": q["answer"] if ok else "wrong answer"})


def click_answer(page, correct):
    page.wait_for_selector(".quiz .opt")
    qtext = page.locator(".quiz .q").last.inner_text()
    right = ANSWERS[qtext]
    opts = page.locator(".quiz").last.locator(".opt")
    for k in range(opts.count()):
        txt = opts.nth(k).inner_text()
        if (txt == right) == correct:
            opts.nth(k).click()
            break
    page.wait_for_selector(".quiz .feedback")


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        ctx = browser.new_context(viewport={"width": 430, "height": 900}, device_scale_factor=2,
                                  locale="en-IN")
        page = ctx.new_page()
        page.goto(f"{URL}/?user={USER}")
        page.wait_for_selector(".msg.bot")
        page.screenshot(path=str(OUT / "01_home.png"))

        def ask(text):
            page.fill("#chat-input", text)
            page.press("#chat-input", "Enter")
            page.wait_for_function("document.querySelectorAll('.msg.typing').length === 0")
            page.wait_for_timeout(300)

        ask("How do plants make food?")
        page.screenshot(path=str(OUT / "02_explain.png"))

        page.get_by_text("हिंदी में बताओ").click()
        page.wait_for_function("document.querySelectorAll('.msg.typing').length === 0")
        page.wait_for_timeout(300)
        page.screenshot(path=str(OUT / "03_hindi.png"))

        ask("Quiz me on photosynthesis")
        click_answer(page, True)
        page.wait_for_timeout(300)
        page.screenshot(path=str(OUT / "04_quiz_correct.png"))

        ask("quiz me on fractions")
        click_answer(page, False)
        page.wait_for_timeout(300)
        page.screenshot(path=str(OUT / "05_quiz_wrong.png"))

        ask("what is ohm's law")
        ask("show an example")
        page.screenshot(path=str(OUT / "06_example.png"))

        seed_progress()

        ask("What should I study next?")
        page.screenshot(path=str(OUT / "07_recommend.png"))

        page.click('.tabbar button[data-tab="progress"]')
        page.wait_for_selector(".bar-row")
        page.wait_for_timeout(900)
        page.screenshot(path=str(OUT / "08_progress.png"), full_page=False)
        page.evaluate("document.querySelector('#tab-progress').scrollTo(0, 9999)")
        page.wait_for_timeout(300)
        page.screenshot(path=str(OUT / "09_progress_bottom.png"))

        page.click('.tabbar button[data-tab="practice"]')
        page.wait_for_selector("#practice-card .opt")
        page.screenshot(path=str(OUT / "10_practice.png"))

        page.click('.tabbar button[data-tab="library"]')
        page.wait_for_selector(".lib-card")
        page.screenshot(path=str(OUT / "11_library.png"))

        # wider (laptop) view of the chat
        big = browser.new_context(viewport={"width": 1100, "height": 800}, device_scale_factor=1)
        bp = big.new_page()
        bp.goto(f"{URL}/?user={USER}")
        bp.wait_for_selector(".msg.bot")
        bp.fill("#chat-input", "explain neural networks")
        bp.press("#chat-input", "Enter")
        bp.wait_for_timeout(800)
        bp.screenshot(path=str(OUT / "12_desktop.png"))
        browser.close()
    print("saved", sorted(f.name for f in OUT.glob("*.png")))


if __name__ == "__main__":
    sys.exit(main())
