#!/usr/bin/env python3
"""Regression for hand/select separation and sticky annotation tool defaults."""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import Page, sync_playwright

from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
HTML = (ROOT / 'LongShotStitch.html').read_text(encoding='utf-8')
SAMPLE = ARTIFACT_DIR / 'annotation-tool-lock-base.jpg'

image = Image.new('RGB', (1800, 1200), '#f8fafc')
draw = ImageDraw.Draw(image)
for x in range(0, 1800, 60):
    draw.line((x, 0, x, 1200), fill='#cbd5e1', width=2)
for y in range(0, 1200, 60):
    draw.line((0, y, 1800, y), fill='#cbd5e1', width=2)
image.save(SAMPLE, quality=92)


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def drag(page: Page, x1: float, y1: float, x2: float, y2: float) -> None:
    page.mouse.move(x1, y1)
    page.mouse.down()
    page.mouse.move(x2, y2, steps=14)
    page.mouse.up()
    page.wait_for_timeout(120)


def save_project(page: Page, filename: str) -> dict:
    page.locator('#fileMenuBtn').click()
    with page.expect_download(timeout=5000) as info:
        page.locator('[data-mobile-file="saveProject"]').click()
    path = ARTIFACT_DIR / filename
    info.value.save_as(path)
    return json.loads(path.read_text(encoding='utf-8'))


with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage'])
    page = browser.new_page(viewport={'width': 1440, 'height': 900}, accept_downloads=True)
    page.set_content(HTML, wait_until='load')
    page.locator('#fileInput').set_input_files(str(SAMPLE))
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 1", timeout=10000)
    page.locator('.mode-btn[data-mode="tools"]').click()
    page.wait_for_timeout(120)
    check(page.locator('#toolDock [data-tool-group="hand"]').count() == 1, 'desktop hand tool is missing')
    check(page.locator('#mobileAnnotationTools [data-tool-group="hand"]').count() == 1, 'mobile hand tool is missing')

    stage = page.locator('#stageWrap').bounding_box()
    check(stage is not None, 'stage is missing')
    x = stage['x'] + stage['width']*.48
    y = stage['y'] + stage['height']*.45

    page.locator('#toolDock [data-tool-group="pen"]').click()
    drag(page, x-130, y-55, x+130, y+35)
    check(page.locator('#toolDock [data-tool-group="pen"]').evaluate("el=>el.classList.contains('active')"), 'pen tool did not stay active')
    check(page.locator('#toolPopover [data-width-picker][data-width-key="penWidth"]').count() > 0, 'pen defaults were replaced by selected-object properties')
    check(page.locator('#toolPopover [data-width-picker][data-width-scope="annotation"]').count() == 0, 'finished pen stroke still shows a selection frame/property panel')

    page.locator('#toolPopover [data-width-picker][data-width-key="penWidth"]').click()
    page.locator('body > .width-picker-menu .width-picker-option', has_text='12').click()
    drag(page, x-130, y+75, x+130, y+145)
    project = save_project(page, 'annotation-tool-lock.json')
    pen_widths = [item.get('lineWidth') for item in project['annotations'] if item.get('type') == 'pen']
    # the default grows with the picture; the chosen 12 must be used exactly
    check(pen_widths[0] >= 4 and pen_widths[1] == 12, f'pen width default did not persist: {pen_widths}')
    check(project['toolSettings']['penWidth'] == 12 and project['toolArmed'] == 'pen', 'saved sticky pen state is incorrect')

    before = [(item.get('id'), item.get('x'), item.get('y')) for item in project['annotations']]
    page.locator('#toolDock [data-tool-group="hand"]').click()
    drag(page, x, y, x+150, y+90)
    moved = save_project(page, 'annotation-hand-pan.json')
    after = [(item.get('id'), item.get('x'), item.get('y')) for item in moved['annotations']]
    check(before == after, 'hand tool moved an annotation instead of the canvas')
    check(moved['toolArmed'] == 'hand', 'hand tool did not remain active')
    browser.close()

print('browser_annotation_tool_lock_check ok')
