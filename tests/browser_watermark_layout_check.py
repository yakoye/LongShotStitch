#!/usr/bin/env python3
"""Verify deterministic grid/random watermark layout through the public UI."""
from __future__ import annotations

import hashlib
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import Page, sync_playwright
from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE = ARTIFACT_DIR / 'watermark-layout-base.png'
EXPORT_A = ARTIFACT_DIR / 'watermark-random-a.png'
EXPORT_B = ARTIFACT_DIR / 'watermark-random-b.png'
DESKTOP_PANEL = ARTIFACT_DIR / 'watermark-random-properties-desktop.png'
MOBILE_PANEL_TOP = ARTIFACT_DIR / 'watermark-random-properties-mobile-top.png'
MOBILE_PANEL_BOTTOM = ARTIFACT_DIR / 'watermark-random-properties-mobile-bottom.png'
HTML = (ROOT / 'LongShotStitch.html').read_text(encoding='utf-8')


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def digest_canvas(page: Page) -> str:
    return hashlib.sha256(page.locator('#editorCanvas').screenshot()).hexdigest()


def stable_digest(page: Page) -> str:
    previous = ''
    for _ in range(12):
        page.wait_for_timeout(90)
        current = digest_canvas(page)
        if current == previous:
            return current
        previous = current
    return previous


def set_number(page: Page, selector: str, value: int) -> None:
    control = page.locator(f'input{selector}')
    check(control.count() == 1, f'missing number control: {selector}')
    control.fill(str(value))
    page.wait_for_timeout(100)


image = Image.new('RGB', (1000, 700), '#f7fafc')
draw = ImageDraw.Draw(image)
draw.rectangle((50, 50, 950, 650), outline='#94a3b8', width=3)
for y in range(100, 620, 55):
    draw.line((90, y, 910, y), fill='#d7dee7', width=2)
image.save(SAMPLE)

with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    context = browser.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1, accept_downloads=True)
    page = context.new_page()
    errors: list[str] = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.set_content(HTML, wait_until='load')
    page.locator('#fileInput').set_input_files(str(SAMPLE))
    page.wait_for_function("document.querySelector('#dropHint').style.display === 'none'", timeout=10000)
    page.locator('.mode-btn[data-mode="tools"]').click()
    page.locator('#toolDock [data-tool-group="watermark"]').click()

    check(page.locator('[data-tool-setting="watermarkLayout"]').count() == 3,
          'watermark must expose single, grid and random layouts')
    page.locator('[data-tool-setting="watermarkLayout"][data-value="random"]').click()
    check(page.locator('[data-tool-setting="watermarkArea"]').count() == 4,
          'random watermark must expose full, center, top and bottom areas')
    page.locator('[data-tool-setting="watermarkArea"][data-value="center"]').click()
    set_number(page, '[data-tool-setting="watermarkRepeat"]', 13)
    set_number(page, '[data-tool-setting="watermarkSizeMin"]', 18)
    set_number(page, '[data-tool-setting="watermarkSizeMax"]', 42)
    set_number(page, '[data-tool-setting="watermarkAngleMin"]', -35)
    set_number(page, '[data-tool-setting="watermarkAngleMax"]', 25)
    set_number(page, '[data-tool-setting="watermarkSeed"]', 4242)
    page.locator('#toolPopover').screenshot(path=str(DESKTOP_PANEL))

    stage = page.locator('#stageWrap').bounding_box()
    check(stage is not None, 'stage missing')
    page.mouse.click(stage['x'] + stage['width'] * .5, stage['y'] + stage['height'] * .5)
    page.wait_for_timeout(300)
    check(page.locator('[data-ann="layoutMode"][data-value="random"].active').count() == 1,
          'created watermark did not preserve random layout')
    for field in ('repeatCount', 'sizeMin', 'sizeMax', 'angleMin', 'angleMax', 'seed'):
        check(page.locator(f'[data-ann="{field}"]').count() >= 1, f'random watermark property missing: {field}')

    page.wait_for_function("!document.querySelector('#toast').classList.contains('show')", timeout=4000)
    original = stable_digest(page)
    set_number(page, '[data-ann="seed"]', 4243)
    changed = stable_digest(page)
    check(changed != original, 'changing the random seed did not change watermark placement')
    set_number(page, '[data-ann="seed"]', 4242)
    restored = stable_digest(page)
    check(restored == original, f'restoring the random seed did not restore the same preview: {original} != {restored}')

    page.locator('#exportBtn').click()
    page.locator('[data-export-format="png"]').click()
    with page.expect_download(timeout=10000) as first:
        page.locator('#exportDirectBtn').click()
    first.value.save_as(EXPORT_A)
    page.locator('#exportBtn').click()
    with page.expect_download(timeout=10000) as second:
        page.locator('#exportDirectBtn').click()
    second.value.save_as(EXPORT_B)
    check(hashlib.sha256(EXPORT_A.read_bytes()).hexdigest() == hashlib.sha256(EXPORT_B.read_bytes()).hexdigest(),
          'same watermark seed produced different PNG exports')
    check(not errors, f'page errors: {errors}')

    mobile_context = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=1,
                                         has_touch=True, is_mobile=True)
    mobile = mobile_context.new_page()
    mobile.set_content(HTML, wait_until='load')
    mobile.locator('#fileInput').set_input_files(str(SAMPLE))
    mobile.wait_for_function("document.querySelector('#dropHint').style.display === 'none'", timeout=10000)
    mobile.locator('[data-mobile-section="annotate"]').click()
    watermark_button = mobile.locator('#mobileAnnotationTools [data-tool-group="watermark"]')
    watermark_button.click()
    watermark_button.click()
    mobile.locator('[data-tool-setting="watermarkLayout"][data-value="random"]').click()
    popover = mobile.locator('#toolPopover')
    box = popover.bounding_box()
    check(box is not None and box['x'] >= -1 and box['x'] + box['width'] <= 391 and
          box['y'] >= -1 and box['y'] + box['height'] <= 845,
          f'mobile random-watermark panel overflow: {box}')
    popover.evaluate('el => el.scrollTop = 0')
    popover.screenshot(path=str(MOBILE_PANEL_TOP))
    for field in ('watermarkRepeat', 'watermarkSizeMin', 'watermarkSizeMax',
                  'watermarkAngleMin', 'watermarkAngleMax', 'watermarkSeed'):
        control = mobile.locator(f'input[data-tool-setting="{field}"]')
        check(control.count() == 1, f'mobile random-watermark control missing: {field}')
        control.scroll_into_view_if_needed()
    popover.screenshot(path=str(MOBILE_PANEL_BOTTOM))
    mobile_context.close()
    browser.close()

print('browser_watermark_layout_check ok')
