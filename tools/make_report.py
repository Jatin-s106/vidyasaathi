"""Build the capstone report PDF from tools/report_template.html (via headless Chrome).

Usage:
  python tools/make_report.py --name "Your Name" --github https://github.com/you/vidyasaathi
Output: SDG_VidyaSaathi_<YourName>.pdf  (name format required by the submission rules)
"""
import argparse
import json
import re
import shutil
from datetime import date
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="Your Name")
    ap.add_argument("--github", default="https://github.com/YOUR-USERNAME/vidyasaathi")
    ap.add_argument("--out-dir", default=str(ROOT))
    a = ap.parse_args()

    ev = json.loads((ROOT / "docs" / "evaluation.json").read_text(encoding="utf-8"))
    tests = (ROOT / "docs" / "test_output.txt").read_text(encoding="utf-8").strip()
    html = (ROOT / "tools" / "report_template.html").read_text(encoding="utf-8")
    rep = {
        "__NAME__": a.name, "__GITHUB__": a.github,
        "__DATE__": date.today().strftime("%d %B %Y"),
        "__TESTS__": tests.replace("&", "&amp;").replace("<", "&lt;"),
        "__DEV__": f"{ev['dev']['top1_acc']:g}", "__HELD__": f"{ev['held_out']['top1_acc']:g}",
        "__HELD3__": f"{ev['held_out']['top3_acc']:g}", "__OOS__": f"{ev['out_of_scope']['rejected_pct']:g}",
    }
    for k, v in rep.items():
        html = html.replace(k, v)
    build = ROOT / "docs" / "_report_build.html"
    build.write_text(html, encoding="utf-8")

    safe = re.sub(r"[^A-Za-z0-9]+", "", a.name.title()) or "YourName"
    out = Path(a.out_dir) / f"SDG_VidyaSaathi_{safe}.pdf"
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        page = b.new_page()
        page.goto(build.as_uri())
        page.wait_for_load_state("networkidle")
        page.pdf(path=str(out), format="A4", print_background=True, prefer_css_page_size=True)
        b.close()
    build.unlink()
    print("wrote", out)


if __name__ == "__main__":
    main()
