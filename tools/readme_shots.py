"""The README's pictures, taken from the real website so the two always look the same.

    (cd web && NEXT_PUBLIC_BASE_PATH=/WhoKnows/next npm run build)
    python3 tools/readme_shots.py                  # all of them, into docs/readme/
    python3 tools/readme_shots.py hero buttons     # just these

Serves web/out under /WhoKnows/next/ on a local port, opens it in headless Chromium, and saves:

  hero.jpg      the first screen: the field, "Who wrote this? / WhoKnows."
  demo.gif      the demo's first questions playing on the stage (needs ffmpeg)
  break.jpg     Break it after a few attacks, every one stopped at the gate
  btn-*.png     the site's own pills, one per README link

Needs Playwright for Python (pip install playwright, then playwright install chromium).
Set CHROME to use a particular Chromium build.
"""

import functools
import http.server
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "web" / "out"
BASE = "/WhoKnows/next"
GIF_WIDTH = 800  # about the width GitHub shows a README at
GIF_FPS = 4
# The film grain redraws every frame, which makes a GIF several times bigger; the recording leaves it out.
NO_GRAIN = "addEventListener('DOMContentLoaded',()=>{const s=document.createElement('style');s.textContent='.grain{display:none!important}';document.head.append(s)})"
ERRORS = []  # anything the site logged as an error while it was being captured


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve(stage):
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(stage)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def page(browser, width, height, scale=2, **kw):
    p = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=scale, **kw)
    p.add_init_script("try{sessionStorage.setItem('wk-seen','1')}catch(e){}")  # skip the opening
    p.on("pageerror", lambda e: ERRORS.append(str(e)))
    p.on("console", lambda m: m.type == "error" and ERRORS.append(m.text))
    return p


def hero(browser, url, out):
    p = page(browser, 1280, 720)
    p.goto(url, wait_until="networkidle")
    p.wait_for_timeout(2500)
    p.screenshot(path=str(out / "hero.jpg"), type="jpeg", quality=80)
    p.close()


CHIPS = ("Who knows the payments code?", "Why would a retry get a 409?", "Send me drafts/charge-fix-wip.py from Omar")


def press(p, label):
    """Click a chip where it is: Playwright's own click scrolls it into view, which moves the stage off screen."""
    p.evaluate("l => [...document.querySelectorAll('#mission button')].find(b => b.textContent.trim() === l)?.click()", label)


def demo(browser, url, out):
    if not shutil.which("ffmpeg"):
        print("skipping demo.gif: no ffmpeg")
        return
    with tempfile.TemporaryDirectory() as tmp:
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}, record_video_dir=tmp, record_video_size={"width": 1280, "height": 800})
        p = ctx.new_page()
        p.add_init_script("try{sessionStorage.setItem('wk-seen','1')}catch(e){}")
        p.add_init_script(NO_GRAIN)
        t0 = time.monotonic()
        p.goto(url, wait_until="networkidle")
        p.wait_for_timeout(1000)
        p.locator("a[data-cursor=Start]").click()
        p.wait_for_timeout(3500)
        # Park the view on the phones and the agents, then keep it there.
        p.evaluate("""scrollTo(0, scrollY + document.querySelector('#mission [aria-label$="s phone"]').getBoundingClientRect().top - 56)""")
        p.wait_for_timeout(1500)
        start = time.monotonic() - t0
        for chip in CHIPS:
            press(p, chip)
            p.wait_for_timeout(6000)
        video = p.video.path()
        ctx.close()
        # Start once the stage is on screen (after the scroll to it), and keep the GIF small.
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.1f}", "-i", video, "-vf",
             f"fps={GIF_FPS},scale={GIF_WIDTH}:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=48:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle",
             str(out / "demo.gif")],
            check=True,
        )


def break_it(browser, url, out):
    p = page(browser, 1280, 900)
    p.goto(url + "#break", wait_until="networkidle")
    p.wait_for_timeout(2500)
    cards = p.locator("#break button")
    for i in range(3):
        cards.nth(i).click()
        p.wait_for_timeout(25000 if i == 0 else 4000)  # the first one waits for the engine to load
    p.mouse.move(2, 2)  # no cursor label in the picture
    p.evaluate("document.getElementById('break').scrollIntoView()")
    p.wait_for_timeout(1200)
    p.screenshot(path=str(out / "break.jpg"), type="jpeg", quality=80)
    p.close()


BUTTONS = (  # file, label, the solid main button?
    ("btn-play.png", "Play the demo", True),
    ("btn-get.png", "Get WhoKnows", False),
    ("btn-break.png", "Try to break it", False),
    ("btn-video.png", "Watch the demo video", False),
    ("btn-discord.png", "Try it in Discord", False),
)


def buttons(browser, url, out):
    """The site's own pills, drawn with its own CSS and fonts, on a transparent background."""
    p = page(browser, 800, 400)
    p.goto(url + "privacy/", wait_until="networkidle")
    links = "".join(
        f'<a class="pill {"pill-primary" if solid else "pill-ghost"}" id="b{i}" style="margin:6px;background:{"var(--ink);border:1.5px solid var(--ground);box-shadow:0 0 0 1px var(--line-strong)" if solid else "var(--ground)"}">{label}</a>'
        for i, (_, label, solid) in enumerate(BUTTONS)
    )
    p.evaluate(
        "html => { document.body.innerHTML = html; document.documentElement.style.background = 'transparent';"
        " document.body.style.background = 'transparent'; }",
        f'<div style="padding:12px">{links}</div>',
    )
    p.wait_for_timeout(300)
    for i, (name, _, _) in enumerate(BUTTONS):
        p.locator(f"#b{i}").screenshot(path=str(out / name), omit_background=True)
    p.close()


def main(names, out=ROOT / "docs" / "readme"):
    if not (OUT_DIR / "index.html").exists():
        sys.exit("Build the site first: (cd web && NEXT_PUBLIC_BASE_PATH=/WhoKnows/next npm run build)")
    out.mkdir(parents=True, exist_ok=True)
    jobs = {"hero": hero, "demo": demo, "break": break_it, "buttons": buttons}
    with tempfile.TemporaryDirectory() as stage:
        (Path(stage) / BASE.strip("/")).parent.mkdir(parents=True, exist_ok=True)
        os.symlink(OUT_DIR, Path(stage) / BASE.strip("/"))
        httpd = serve(stage)
        url = f"http://127.0.0.1:{httpd.server_address[1]}{BASE}/"
        exe = os.environ.get("CHROME")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=exe if exe and Path(exe).exists() else None)
            for name in names or jobs:
                jobs[name](browser, url, out)
                print("saved", name)
            browser.close()
        httpd.shutdown()
    if ERRORS:
        sys.exit("The site logged errors while it was captured:\n" + "\n".join(ERRORS))


if __name__ == "__main__":
    main(sys.argv[1:])
