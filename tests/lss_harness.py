"""Shared helpers for the v2.1 regression suites.

The shipped HTML is loaded unchanged except for one test-only line that exposes a
closure-level ``eval`` as ``window.__lss``, so a case can read real internal state
and call the real functions. Product code never contains that hook.
"""
from __future__ import annotations

import base64
import io
import json
import os
import subprocess
import sys
import traceback
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import Page, sync_playwright

from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ORIGIN = 'https://lss.test'
DESKTOP = {'width': 1440, 'height': 900}
MOBILE = {'width': 390, 'height': 844}


def hooked_html() -> str:
    html = (ROOT / 'LongShotStitch.html').read_text(encoding='utf-8')
    head, sep, tail = html.rpartition('})();')
    assert sep, 'application closure not found'
    return head + 'window.__lss = code => eval(code);\n' + sep + tail


def png(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, 'PNG')
    return out.getvalue()


def solid(width: int, height: int, color='#ffffff', marks=()) -> bytes:
    """Plain image with (x, y, w, h, colour) rectangles."""
    image = Image.new('RGB', (width, height), color)
    draw = ImageDraw.Draw(image)
    for x, y, w, h, fill in marks:
        draw.rectangle((x, y, x + w - 1, y + h - 1), fill=fill)
    return png(image)


def noise(width: int, height: int, seed=1, cell=4) -> Image.Image:
    import random
    rnd = random.Random(seed)
    small = Image.new('RGB', (width // cell + 1, height // cell + 1))
    small.putdata([(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)) for _ in range(small.width * small.height)])
    return small.resize((small.width * cell, small.height * cell), Image.NEAREST).crop((0, 0, width, height))


def count_color(image: Image.Image, predicate) -> int:
    return sum(n for n, c in (image.convert('RGB').getcolors(1 << 24) or []) if predicate(*c))


def is_green(r, g, b):
    return g > 150 and r < 110 and b < 110


def is_red(r, g, b):
    return r > 150 and g < 110 and b < 110


def check(value, message: str) -> None:
    if not value:
        raise AssertionError(message)


class App:
    def __init__(self, page: Page):
        self.page = page
        self.downloads = []
        self.errors = []
        page.on('download', lambda item: self.downloads.append(item))
        page.on('pageerror', lambda error: self.errors.append(str(error)))

    def js(self, code: str):
        return self.page.evaluate('code => window.__lss(code)', code)

    def settle(self, ms=60):
        self.page.wait_for_timeout(ms)

    def add(self, *images: bytes, names=None):
        before = self.js('state.images.length')
        self.page.locator('#fileInput').set_input_files([
            {'name': (names[i] if names else f'img{before + i + 1}.png'), 'mimeType': 'image/png', 'buffer': data}
            for i, data in enumerate(images)
        ])
        self.page.wait_for_function('n => window.__lss("state.images.length") === n', arg=before + len(images))
        self.settle(120)

    def mode(self, name: str):
        self.js(f"setMode('{name}')")
        self.settle()

    def tool(self, group: str, armed: str | None = None):
        self.mode('tools')
        self.js(f"setToolGroup('{group}')")
        self.settle()
        if armed:
            check(self.js('state.toolArmed') == armed, f"tool {group} armed {self.js('state.toolArmed')} instead of {armed}")

    def annotate(self, **fields):
        """Append an annotation directly, as if it had been drawn."""
        base = {'id': f"t{self.js('state.annotations.length')}", 'opacity': 1, 'lineWidth': 4, 'color': '#ff0000', 'fillColor': '#ff0000'}
        base.update(fields)
        self.js(f'state.annotations.push({json.dumps(base)}); requestRender();')
        self.settle()
        return base['id']

    def ann(self, index=-1):
        return self.js(f'JSON.parse(JSON.stringify(state.annotations.at({index}) || null))')

    def screen(self, x: float, y: float):
        box = self.page.locator('#stage').bounding_box()
        p = self.js(f'worldToScreen({x},{y})')
        return box['x'] + p['x'], box['y'] + p['y']

    def click(self, x, y, modifiers=(), **kw):
        for key in modifiers:
            self.page.keyboard.down(key)
        self.page.mouse.click(*self.screen(x, y), **kw)
        for key in modifiers:
            self.page.keyboard.up(key)
        self.settle()

    def drag(self, x1, y1, x2, y2, steps=10):
        self.page.mouse.move(*self.screen(x1, y1))
        self.page.mouse.down()
        self.page.mouse.move(*self.screen(x2, y2), steps=steps)
        self.page.mouse.up()
        self.settle(100)

    def key(self, combo: str):
        self.page.keyboard.press(combo)
        self.settle(80)

    def undo(self):
        self.js('undo()')
        self.settle(120)

    def exported(self, call='exportCurrent()', expected=1) -> list[Image.Image]:
        start = len(self.downloads)
        self.js(call)
        for _ in range(100):
            if len(self.downloads) >= start + expected:
                break
            self.page.wait_for_timeout(50)
        check(len(self.downloads) >= start + expected, f'expected {expected} download(s), got {len(self.downloads) - start}')
        images = []
        for item in self.downloads[start:]:
            image = Image.open(item.path())
            image.load()
            images.append(image)
        return images

    def composition(self) -> Image.Image:
        """Final full-resolution result, exactly what a normal export contains."""
        data = self.page.evaluate("async () => (await window.__lss('renderFinalCompositionCanvas()')).toDataURL('image/png')")
        image = Image.open(io.BytesIO(base64.b64decode(data.split(',', 1)[1])))
        image.load()
        return image

    def toast(self) -> str:
        return self.page.locator('#toast').inner_text()


def run_shards(title: str, total=3) -> None:
    """The cases are independent, so run them in a few processes at once."""
    jobs = [subprocess.Popen([sys.executable, *sys.argv], env={**os.environ, 'LSS_SHARD': f'{part}/{total}', 'PYTHONIOENCODING': 'utf-8'},
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for part in range(total)]
    output = [job.communicate()[0].decode('utf-8', 'replace') for job in jobs]
    lines = [line for text in output for line in text.splitlines()]
    print('\n'.join(sorted(line for line in lines if line.startswith('  '))))
    print('\n'.join(line for line in lines if not line.startswith('  ')))
    if any(job.returncode for job in jobs):
        raise SystemExit(1)


def run_cases(cases, title: str) -> None:
    """Run every case in its own page, report all of them, exit 1 on any failure."""
    wanted = [arg for arg in sys.argv[1:] if not arg.startswith('-')]
    cases = [case for case in cases if not wanted or any(word in case.__name__ for word in wanted)]
    shard = os.environ.get('LSS_SHARD')
    if shard is None and len(cases) > 6:
        return run_shards(title, 5 if len(cases) > 100 else 4 if len(cases) > 40 else 3)
    if shard is not None:
        part, total = map(int, shard.split('/'))
        cases = cases[part::total]
    html = hooked_html()
    failed = []
    with sync_playwright() as playwright:
        browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage'])
        for case in cases:
            mobile = getattr(case, 'mobile', False)
            context = browser.new_context(
                viewport=getattr(case, 'viewport', None) or (MOBILE if mobile else DESKTOP), accept_downloads=True,
                has_touch=mobile or getattr(case, 'touch', False), is_mobile=mobile, device_scale_factor=2 if mobile else 1,
            )
            context.grant_permissions(['clipboard-read', 'clipboard-write'], origin=ORIGIN)
            context.route('**/*', lambda route: route.fulfill(status=200, content_type='text/html; charset=utf-8', body=html)
                          if route.request.url.startswith(ORIGIN) else route.abort())
            page = context.new_page()
            page.set_default_timeout(6000)
            page.on('dialog', lambda dialog: dialog.accept())
            try:
                page.goto(f'{ORIGIN}/LongShotStitch.html', wait_until='load')
                app = App(page)
                case(app)
                check(not app.errors, f'page errors: {app.errors}')
                print(f'  ok   {case.__name__}')
            except Exception as error:  # report every case, then fail the suite
                failed.append(case.__name__)
                detail = str(error).strip().splitlines()[0][:220] if str(error).strip() else traceback.format_exc().splitlines()[-1]
                print(f'  FAIL {case.__name__}: {detail}')
            finally:
                context.close()
        browser.close()
    if failed:
        print(f'{title}: {len(failed)} failed')
        raise SystemExit(1)
    print(f'{title} ok')


def mobile_case(function):
    function.mobile = True
    return function
