#!/usr/bin/env python3
"""Verify deterministic grid/random watermark layout through the public UI."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import Page, sync_playwright
from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
SAMPLES = [ARTIFACT_DIR / f'watermark-layout-base-{index}.png' for index in range(1, 4)]
MOBILE_LARGE_SAMPLE = ARTIFACT_DIR / 'watermark-mobile-large-base.jpg'
EXPORT_A = ARTIFACT_DIR / 'watermark-random-a.png'
EXPORT_B = ARTIFACT_DIR / 'watermark-random-b.png'
DESKTOP_PANEL = ARTIFACT_DIR / 'watermark-random-properties-desktop.png'
MOBILE_PANEL_TOP = ARTIFACT_DIR / 'watermark-random-properties-mobile-top.png'
MOBILE_PANEL_BOTTOM = ARTIFACT_DIR / 'watermark-random-properties-mobile-bottom.png'
MOBILE_VISIBLE = ARTIFACT_DIR / 'watermark-visible-mobile-v2.0.18.png'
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
    control.click()
    control.press('Control+A')
    control.press_sequentially(str(value), delay=18)
    page.wait_for_timeout(100)


def read_project(page: Page) -> dict:
    menu_button = page.locator('#mobileFileBtn') if page.locator('#mobileFileBtn').is_visible() else page.locator('#fileMenuBtn')
    menu_button.click()
    with page.expect_download(timeout=10000) as download:
        page.locator('[data-mobile-file="saveProject"]').click()
    return json.loads(Path(download.value.path()).read_text(encoding='utf-8'))


for index, (height, color) in enumerate(((420, '#f7fafc'), (560, '#eff6ff'), (360, '#f0fdf4'))):
    image = Image.new('RGB', (1000, height), color)
    draw = ImageDraw.Draw(image)
    draw.rectangle((50, 40, 950, height - 40), outline='#64748b', width=3)
    for y in range(80, height - 50, 45):
        draw.line((90, y, 910, y), fill='#94a3b8', width=2)
    draw.text((80, 52), f'WATERMARK MULTI IMAGE {index + 1}', fill='#0f172a')
    image.save(SAMPLES[index])

mobile_large = Image.new('RGB', (2400, 3200), '#e2e8f0')
mobile_draw = ImageDraw.Draw(mobile_large)
mobile_draw.rectangle((120, 120, 2280, 3080), fill='#f8fafc', outline='#475569', width=10)
for y in range(260, 3000, 120):
    mobile_draw.line((220, y, 2180, y), fill='#94a3b8', width=5)
mobile_draw.text((260, 180), 'HIGH RESOLUTION WATERMARK VISIBILITY', fill='#0f172a')
mobile_large.save(MOBILE_LARGE_SAMPLE, quality=88)

with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    context = browser.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1, accept_downloads=True)
    page = context.new_page()
    errors: list[str] = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.set_content(HTML, wait_until='load')
    page.locator('#fileInput').set_input_files([str(path) for path in SAMPLES])
    page.wait_for_function("document.querySelector('#dropHint').style.display === 'none'", timeout=10000)
    page.locator('.mode-btn[data-mode="tools"]').click()
    page.locator('#toolDock [data-tool-group="watermark"]').click()

    project = read_project(page)
    check(len(project['images']) == 3, 'watermark regression must run on a multi-image composition')
    check(len([item for item in project['annotations'] if item.get('type') == 'watermark']) == 1,
          'choosing watermark must immediately create one canvas-level watermark')
    first_desktop_watermark = next(item for item in project['annotations'] if item.get('type') == 'watermark')
    desktop_canvas = page.locator('#editorCanvas').bounding_box()
    check(desktop_canvas is not None, 'desktop editor canvas is missing')
    page.mouse.click(desktop_canvas['x'] + desktop_canvas['width'] * .68,
                     desktop_canvas['y'] + desktop_canvas['height'] * .34)
    moved_desktop_project = read_project(page)
    moved_desktop_watermark = next(item for item in moved_desktop_project['annotations'] if item.get('type') == 'watermark')
    check((moved_desktop_watermark.get('x'), moved_desktop_watermark.get('y')) !=
          (first_desktop_watermark.get('x'), first_desktop_watermark.get('y')),
          'desktop single watermark did not move to the clicked canvas position')
    page.locator('#undoBtn').click()
    restored_desktop_project = read_project(page)
    restored_desktop_watermark = next(item for item in restored_desktop_project['annotations'] if item.get('type') == 'watermark')
    check((restored_desktop_watermark.get('x'), restored_desktop_watermark.get('y')) ==
          (first_desktop_watermark.get('x'), first_desktop_watermark.get('y')),
          'watermark placement was not restored by one undo step')

    check(page.locator('[data-ann="layoutMode"]').count() == 3,
          'selected watermark must expose single, grid and random layouts')
    text_control = page.locator('input[data-ann="text"]')
    text_control.fill('LongShotStitch TEST')
    page.locator('[data-ann="layoutMode"][data-value="random"]').click()
    check(page.locator('[data-ann="areaMode"]').count() == 4,
          'random watermark must expose full, center, top and bottom areas')
    page.locator('[data-ann="areaMode"][data-value="center"]').click()
    set_number(page, '[data-ann="repeatCount"]', 13)
    set_number(page, '[data-ann="sizeMin"]', 18)
    set_number(page, '[data-ann="sizeMax"]', 42)
    set_number(page, '[data-ann="angleMin"]', -35)
    set_number(page, '[data-ann="angleMax"]', 25)
    set_number(page, '[data-ann="seed"]', 4242)
    page.locator('#toolPopover').screenshot(path=str(DESKTOP_PANEL))

    check(page.locator('[data-ann="layoutMode"][data-value="random"].active').count() == 1,
          'watermark did not switch to random layout')
    for field in ('repeatCount', 'sizeMin', 'sizeMax', 'angleMin', 'angleMax', 'seed'):
        check(page.locator(f'[data-ann="{field}"]').count() >= 1, f'random watermark property missing: {field}')

    project = read_project(page)
    watermark = next(item for item in project['annotations'] if item.get('type') == 'watermark')
    expected = {
        'text': 'LongShotStitch TEST', 'layoutMode': 'random', 'areaMode': 'center',
        'repeatCount': 13, 'sizeMin': 18, 'sizeMax': 42,
        'angleMin': -35, 'angleMax': 25, 'seed': 4242,
    }
    for key, value in expected.items():
        check(watermark.get(key) == value, f'watermark setting was not persisted: {key}={watermark.get(key)!r}')

    random_center = stable_digest(page)
    page.locator('[data-ann="areaMode"][data-value="bottom"]').click()
    random_bottom = stable_digest(page)
    check(random_bottom != random_center, 'changing watermark area did not change multi-image rendering')
    set_number(page, '[data-ann="repeatCount"]', 4)
    random_four = stable_digest(page)
    set_number(page, '[data-ann="repeatCount"]', 17)
    random_seventeen = stable_digest(page)
    check(random_four != random_seventeen, 'changing watermark count did not change multi-image rendering')
    page.locator('[data-ann="layoutMode"][data-value="grid"]').click()
    grid = stable_digest(page)
    check(grid != random_seventeen, 'grid and random watermark layouts rendered identically')
    page.locator('[data-ann="layoutMode"][data-value="random"]').click()
    page.locator('[data-ann="areaMode"][data-value="center"]').click()
    set_number(page, '[data-ann="repeatCount"]', 13)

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
    mobile.locator('#fileInput').set_input_files(str(MOBILE_LARGE_SAMPLE))
    mobile.wait_for_function("document.querySelector('#dropHint').style.display === 'none'", timeout=10000)
    mobile.locator('[data-mobile-section="annotate"]').click()
    watermark_button = mobile.locator('#mobileAnnotationTools [data-tool-group="watermark"]')
    watermark_button.click()
    mobile.wait_for_timeout(120)
    mobile_project = read_project(mobile)
    mobile_watermarks = [item for item in mobile_project['annotations'] if item.get('type') == 'watermark']
    check(len(mobile_watermarks) == 1, 'first mobile watermark tap must add one watermark')
    first_watermark = mobile_watermarks[0]
    check(first_watermark.get('fontSize', 0) >= 100,
          f'high-resolution mobile watermark is too small to see: {first_watermark.get("fontSize")}')
    check(first_watermark.get('sizeMin', 0) >= 70 and first_watermark.get('sizeMax', 0) >= 100,
          'repeated watermark defaults were not scaled for the visible preview')
    canvas_box = mobile.locator('#editorCanvas').bounding_box()
    check(canvas_box is not None, 'mobile editor canvas is missing')
    mobile.mouse.click(canvas_box['x'] + canvas_box['width'] * .72,
                       canvas_box['y'] + canvas_box['height'] * .38)
    mobile.wait_for_timeout(120)
    moved_project = read_project(mobile)
    moved_watermarks = [item for item in moved_project['annotations'] if item.get('type') == 'watermark']
    check(len(moved_watermarks) == 1, 'placing a watermark must preserve the single canvas-level object')
    moved_watermark = moved_watermarks[0]
    check((moved_watermark.get('x'), moved_watermark.get('y')) !=
          (first_watermark.get('x'), first_watermark.get('y')),
          'clicking the canvas in single-watermark mode did not place the watermark')
    mobile.screenshot(path=str(MOBILE_VISIBLE), full_page=True)
    watermark_button.click()
    size_control = mobile.locator('input[data-ann="fontSize"]')
    check(size_control.count() == 1 and int(size_control.get_attribute('max')) >= first_watermark.get('fontSize', 0),
          'watermark size control cannot represent the adaptive visible size')
    mobile.locator('[data-ann="layoutMode"][data-value="random"]').click()
    popover = mobile.locator('#toolPopover')
    box = popover.bounding_box()
    check(box is not None and box['x'] >= -1 and box['x'] + box['width'] <= 391 and
          box['y'] >= -1 and box['y'] + box['height'] <= 845,
          f'mobile random-watermark panel overflow: {box}')
    popover.evaluate('el => el.scrollTop = 0')
    popover.screenshot(path=str(MOBILE_PANEL_TOP))
    for field in ('watermarkRepeat', 'watermarkSizeMin', 'watermarkSizeMax',
                  'watermarkAngleMin', 'watermarkAngleMax', 'watermarkSeed'):
        annotation_field = {
            'watermarkRepeat': 'repeatCount', 'watermarkSizeMin': 'sizeMin',
            'watermarkSizeMax': 'sizeMax', 'watermarkAngleMin': 'angleMin',
            'watermarkAngleMax': 'angleMax', 'watermarkSeed': 'seed',
        }[field]
        control = mobile.locator(f'input[data-ann="{annotation_field}"]')
        check(control.count() == 1, f'mobile random-watermark control missing: {field}')
        control.scroll_into_view_if_needed()
    popover.screenshot(path=str(MOBILE_PANEL_BOTTOM))
    watermark_button.click()
    check(not popover.is_visible(), 'third mobile watermark tap must collapse properties')
    watermark_button.click()
    check(popover.is_visible(), 'fourth mobile watermark tap must reopen properties')
    mobile_context.close()
    browser.close()

print('browser_watermark_layout_check ok')
