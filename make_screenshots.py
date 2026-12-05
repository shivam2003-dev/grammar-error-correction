"""Capture application screenshots with Playwright (uses the locally installed Chrome)."""
import os
import sys

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5000"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "screenshots")
os.makedirs(OUT, exist_ok=True)
ILLUSTRATIVE = ("She go to college every day. He have completed the assignment. They was playing cricket. "
                "I am interested on NLP. Each student have submitted the report. "
                "The results of the experiment is significant. She discussed about the research proposal. "
                "He bought an university book. I have seen him yesterday. The students completed their assignments.")


def check(page, text, mode="hybrid"):
    page.fill("#text", text)
    page.select_option("#mode", mode)
    page.click("#check")
    page.wait_for_selector("#check:not([disabled])", timeout=180000)
    page.wait_for_timeout(700)


with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")
    page = browser.new_page(viewport={"width": 1280, "height": 860}, device_scale_factor=2)
    page.goto(URL)
    page.screenshot(path=os.path.join(OUT, "01_home.png"))
    check(page, "She go to college every day. They was playing cricket.")
    page.screenshot(path=os.path.join(OUT, "02_basic_correction.png"), full_page=True)
    check(page, ILLUSTRATIVE)
    page.screenshot(path=os.path.join(OUT, "03_ten_illustrative_cases.png"), full_page=True)
    check(page, "I have seen him yesterday. I have seen him before. He bought an university book. She waited for an hour.")
    page.screenshot(path=os.path.join(OUT, "04_context_dependent.png"), full_page=True)
    check(page, "The students completed their assignments. If I were you, I would accept the offer. The police are investigating the case.")
    page.screenshot(path=os.path.join(OUT, "05_correct_sentences_unchanged.png"), full_page=True)
    check(page, "I think that the public transport will always be in the future. He is a honest man.", "hybrid")
    page.screenshot(path=os.path.join(OUT, "06_guard_blocks_model_edit.png"), full_page=True)
    page.click("#clear")
    page.click("#check")
    page.wait_for_timeout(300)
    page.screenshot(path=os.path.join(OUT, "07_empty_input_error.png"))
    page.route("**/correct", lambda route: route.abort())
    page.fill("#text", "She go to college every day.")
    page.click("#check")
    page.wait_for_timeout(600)
    page.screenshot(path=os.path.join(OUT, "08_backend_connection_error.png"))
    page.unroute("**/correct")
    page.set_viewport_size({"width": 390, "height": 800})
    check(page, "I am interested on NLP. She discussed about the research proposal.")
    page.screenshot(path=os.path.join(OUT, "09_mobile_responsive.png"), full_page=True)
    browser.close()
print("Saved screenshots to", OUT)
