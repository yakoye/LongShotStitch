#!/usr/bin/env python3
"""Browser regression for clipboard buttons and the Ctrl+V route."""
from __future__ import annotations

import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
SVG_DATA = 'data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMzIiIGhlaWdodD0iMzIiIGZpbGw9Im5vbmUiIHhtbG5zPSJodHRwOi8vd3d3LnczLm9yZy8yMDAwL3N2ZyI+PHJlY3Qgd2lkdGg9IjMyIiBoZWlnaHQ9IjMyIiByeD0iNCIvPjxwYXRoIGZpbGwtcnVsZT0iZXZlbm9kZCIgY2xpcC1ydWxlPSJldmVub2RkIiBkPSJNMjAuODY4IDI0aC05LjczM2ExLjMyNyAxLjMyNyAwIDAxLTEuMzI4LTEuMzI3di0zLjU0YzAtLjczMy41OTQtMS4zMjYgMS4zMjctMS4zMjZoOS43MzRjLjczMyAwIDEuMzI3LjU5MyAxLjMyNyAxLjMyN3YzLjU0YzAgLjczMy0uNTk0IDEuMzI2LTEuMzI3IDEuMzI2ek0xNiAxNS43ODZ2MS45NDctMy41NCAxLjU5M3oiIHN0cm9rZT0iIzFFMjAyNCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPjxwYXRoIGZpbGwtcnVsZT0iZXZlbm9kZCIgY2xpcC1ydWxlPSJldmVub2RkIiBkPSJNMjAuODY3IDE0LjE5NGgtOS43MzNhMS4zMjcgMS4zMjcgMCAwMS0xLjMyNy0xLjMyN3YtMy41NGMwLS43MzMuNTk0LTEuMzI3IDEuMzI3LTEuMzI3aDkuNzMzYy43MzQgMCAxLjMyOC41OTQgMS4zMjggMS4zMjd2My41NGMwIC43MzMtLjU5NCAxLjMyNy0xLjMyOCAxLjMyN3oiIHN0cm9rZT0iIzg4OCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIgc3Ryb2tlLWRhc2hhcnJheT0iMiA0Ii8+PC9zdmc+'


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, _format, *_args):
        pass


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def write_png_clipboard(page, color: str) -> None:
    page.evaluate(
        """async color => {
          const canvas=document.createElement('canvas');
          canvas.width=96; canvas.height=72;
          const c=canvas.getContext('2d');
          c.fillStyle=color; c.fillRect(0,0,96,72);
          c.fillStyle='#ffffff'; c.fillRect(12,12,30,18);
          const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
          await navigator.clipboard.write([new ClipboardItem({'image/png':blob})]);
        }""",
        color,
    )


def write_html_image_clipboard(page, color: str) -> None:
    page.evaluate(
        """async color => {
          const canvas=document.createElement('canvas');
          canvas.width=80; canvas.height=64;
          const c=canvas.getContext('2d');
          c.fillStyle=color; c.fillRect(0,0,80,64);
          const source=canvas.toDataURL('image/png');
          const html=`<p>clipboard image</p><img src="${source}">`;
          await navigator.clipboard.write([new ClipboardItem({
            'text/html':new Blob([html],{type:'text/html'}),
            'text/plain':new Blob(['clipboard image'],{type:'text/plain'})
          })]);
        }""",
        color,
    )


handler = functools.partial(QuietHandler, directory=str(ROOT))
server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
origin = f'http://127.0.0.1:{server.server_port}'

try:
    with sync_playwright() as playwright:
        browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
        context = browser.new_context(viewport={'width': 1280, 'height': 720})
        context.grant_permissions(['clipboard-read', 'clipboard-write'], origin=origin)
        page = context.new_page()
        page.goto(f'{origin}/LongShotStitch.html', wait_until='load')

        write_png_clipboard(page, '#2563eb')
        page.locator('#pasteEmpty .iconpack-slot').click()
        page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 1", timeout=5000)

        write_png_clipboard(page, '#dc2626')
        page.locator('#fileMenuBtn').click()
        page.locator('[data-mobile-file="paste"] .iconpack-slot').click()
        page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 2", timeout=5000)

        write_png_clipboard(page, '#16a34a')
        page.locator('#stage').click(position={'x': 700, 'y': 300})
        page.keyboard.press('Control+V')
        page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 3", timeout=5000)

        write_html_image_clipboard(page, '#7c3aed')
        page.locator('#fileMenuBtn').click()
        page.locator('[data-mobile-file="paste"]').click()
        page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 4", timeout=5000)

        page.evaluate("value => navigator.clipboard.writeText(value)", SVG_DATA)
        page.locator('#fileMenuBtn').click()
        page.locator('[data-mobile-file="paste"]').click()
        page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 5", timeout=5000)
        check('32×32' in page.locator('.image-meta').last.inner_text(), 'SVG data URL was not rasterized at 32x32')

        page.evaluate("value => navigator.clipboard.writeText(value)", SVG_DATA)
        page.locator('#stage').click(position={'x': 700, 'y': 300})
        page.keyboard.press('Control+V')
        page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 6", timeout=5000)

        check('6 张图' in page.locator('#statusbar').inner_text(), 'clipboard routes did not import all six images')
        browser.close()
finally:
    server.shutdown()
    server.server_close()

print('browser_clipboard_check ok')
