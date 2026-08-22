#!/usr/bin/env python3
"""Verify pre-selection fill controls and automatic source-background sampling."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import Page, sync_playwright
from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE = ARTIFACT_DIR / 'selection-fill-base.png'
HTML = (ROOT / 'LongShotStitch.html').read_text(encoding='utf-8')
BACKGROUND = (220, 233, 242)


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def drag(page: Page, x1: float, y1: float, x2: float, y2: float) -> None:
    page.mouse.move(x1, y1)
    page.mouse.down()
    page.mouse.move(x2, y2, steps=10)
    page.mouse.up()
    page.wait_for_timeout(350)


def canvas_rgba(page: Page, screen_x: float, screen_y: float) -> list[int]:
    return page.evaluate(
        """([screenX, screenY]) => {
          const canvas = document.querySelector('#editorCanvas');
          const rect = canvas.getBoundingClientRect();
          const x = Math.max(0, Math.min(canvas.width - 1, Math.round((screenX - rect.left) * canvas.width / rect.width)));
          const y = Math.max(0, Math.min(canvas.height - 1, Math.round((screenY - rect.top) * canvas.height / rect.height)));
          return Array.from(canvas.getContext('2d').getImageData(x, y, 1, 1).data);
        }""",
        [screen_x, screen_y],
    )


image = Image.new('RGB', (900, 640), BACKGROUND)
draw = ImageDraw.Draw(image)
for y in range(170, 480, 32):
    draw.text((250, y), 'AUTO BACKGROUND SAMPLE 1234567890', fill='#111827')
draw.rectangle((180, 130, 720, 510), outline='#547087', width=3)
image.save(SAMPLE)

with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    context = browser.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    page = context.new_page()
    errors: list[str] = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.set_content(HTML, wait_until='load')
    page.locator('#fileInput').set_input_files(str(SAMPLE))
    page.wait_for_function("document.querySelector('#dropHint').style.display === 'none'", timeout=10000)
    page.locator('.mode-btn[data-mode="tools"]').click()
    page.locator('#toolDock [data-tool-group="marquee"]').click()

    modes = page.locator('[data-selection-fill-mode]')
    check(modes.count() == 5, 'selection tool must expose transparent, white, black, auto and custom fills')
    custom_input = page.locator('[data-selection-fill-color]')
    check(custom_input.count() == 1, 'selection tool must keep exactly one custom color input')
    custom_box = custom_input.bounding_box()
    check(custom_box is not None and custom_box['width'] <= 1 and custom_box['height'] <= 1,
          'custom color input must not occupy property-panel space')

    page.locator('[data-selection-fill-mode="custom"]').click()
    custom_input.fill('#7c3aed')
    custom_input.dispatch_event('change')
    page.wait_for_timeout(100)
    check(page.locator('[data-selection-fill-mode="custom"]').evaluate("el => el.classList.contains('active')"),
          'custom fill did not become active after choosing a color')

    page.locator('[data-selection-fill-mode="auto"]').click()
    page.wait_for_timeout(100)
    check(page.locator('[data-selection-fill-mode="auto"]').evaluate("el => el.classList.contains('active')"),
          'automatic fill did not become active before drawing')

    stage = page.locator('#stageWrap').bounding_box()
    check(stage is not None, 'stage missing')
    x1, y1 = stage['x'] + stage['width'] * .31, stage['y'] + stage['height'] * .31
    x2, y2 = stage['x'] + stage['width'] * .65, stage['y'] + stage['height'] * .67
    center_x, center_y = (x1 + x2) / 2, (y1 + y2) / 2
    drag(page, x1, y1, x2, y2)
    check(page.locator('[data-cutout-fill-mode="auto"].active').count() == 1,
          'new selection patch did not preserve automatic source fill')

    drag(page, center_x, center_y, center_x + 260, center_y + 35)
    sampled = canvas_rgba(page, center_x, center_y)
    distance = sum(abs(sampled[index] - BACKGROUND[index]) for index in range(3))
    check(sampled[3] > 247 and distance < 24,
          f'automatic source fill did not recover the background color: {sampled}')
    check(not errors, f'page errors: {errors}')
    browser.close()

print('browser_selection_fill_check ok')
