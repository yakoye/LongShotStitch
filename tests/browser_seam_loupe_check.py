#!/usr/bin/env python3
"""Browser regression for the draggable, progressively rendered seam loupe."""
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
SAMPLES: list[Path] = []

for index, offset in enumerate((0, 8), start=1):
    path = ARTIFACT_DIR / f'loupe-table-{index}.png'
    image = Image.new('RGB', (900, 520), '#fffef7')
    draw = ImageDraw.Draw(image)
    for x in range(30 + offset, 871, 70):
        draw.line((x, 0, x, 520), fill='#64748b', width=2)
    for y in range(20, 521, 42):
        draw.line((0, y, 900, y), fill='#94a3b8', width=2)
    draw.text((45, 35), f'SEAM LOUPE {index}', fill='#111827')
    image.save(path)
    SAMPLES.append(path)


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def gold_pixels(path: Path, box: tuple[float, float, float, float]) -> int:
    image = Image.open(path).convert('RGB')
    x1, y1, x2, y2 = (max(0, int(value)) for value in box)
    region = image.crop((x1, y1, min(image.width, x2), min(image.height, y2)))
    pixels = region.get_flattened_data() if hasattr(region, 'get_flattened_data') else region.getdata()
    return sum(1 for red, green, blue in pixels if red > 220 and 125 < green < 210 and blue < 90)


def boot(page: Page) -> dict[str, float]:
    page.set_content(HTML, wait_until='load')
    page.locator('#fileInput').set_input_files([str(path) for path in SAMPLES])
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 2", timeout=10000)
    page.wait_for_timeout(250)
    stage = page.locator('#stageWrap').bounding_box()
    check(stage is not None, 'stage is missing')
    return stage


def save_project(page: Page, name: str) -> dict:
    page.locator('#fileMenuBtn').click()
    with page.expect_download(timeout=5000) as info:
        page.locator('[data-mobile-file="saveProject"]').click()
    target = ARTIFACT_DIR / name
    info.value.save_as(target)
    return json.loads(target.read_text(encoding='utf-8'))


def activate_center_seam(page: Page, stage: dict[str, float]) -> tuple[float, float]:
    cx = stage['x'] + stage['width'] / 2
    cy = stage['y'] + stage['height'] / 2
    page.mouse.click(cx, cy)
    page.wait_for_timeout(220)
    return cx, cy


with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    context = browser.new_context(viewport={'width': 1440, 'height': 900}, accept_downloads=True)
    page = context.new_page()

    # Vertical: the loupe sits above the seam and only travels horizontally.
    stage = boot(page)
    cx, cy = activate_center_seam(page, stage)
    page.screenshot(path=str(ARTIFACT_DIR / 'seam-loupe-vertical.png'), full_page=True)
    before = save_project(page, 'loupe-before.json')['seams'][0]
    page.mouse.move(cx, cy - 122)
    page.mouse.down()
    page.mouse.move(cx + 120, cy - 122, steps=8)
    page.mouse.up()
    page.wait_for_timeout(120)
    after_loupe = save_project(page, 'loupe-after-move.json')['seams'][0]
    check(after_loupe['beforeCrop'] == before['beforeCrop'] and after_loupe['afterCrop'] == before['afterCrop'],
          'dragging the vertical loupe changed seam crop values')

    page.mouse.move(cx + 260, cy - 55)
    page.mouse.down()
    page.mouse.move(cx + 260, cy - 20, steps=8)
    page.mouse.up()
    page.wait_for_timeout(140)
    after_image = save_project(page, 'loupe-after-image-drag.json')['seams'][0]
    check(after_image['beforeCrop'] > before['beforeCrop'], 'vertical image drag did not adjust the seam')
    page.screenshot(path=str(ARTIFACT_DIR / 'seam-loupe-vertical-adjusted.png'), full_page=True)

    # Horizontal: the same loupe travels vertically and image drag changes the left image edge.
    stage = boot(page)
    page.locator('#horizontalBtn').click()
    page.wait_for_timeout(260)
    cx, cy = activate_center_seam(page, stage)
    page.screenshot(path=str(ARTIFACT_DIR / 'seam-loupe-horizontal.png'), full_page=True)
    before = save_project(page, 'loupe-horizontal-before.json')['seams'][0]
    page.mouse.move(cx - 164, cy)
    page.mouse.down()
    page.mouse.move(cx - 164, cy + 100, steps=8)
    page.mouse.up()
    page.wait_for_timeout(120)
    after_loupe = save_project(page, 'loupe-horizontal-after-move.json')['seams'][0]
    check(after_loupe['beforeCrop'] == before['beforeCrop'] and after_loupe['afterCrop'] == before['afterCrop'],
          'dragging the horizontal loupe changed seam crop values')

    page.mouse.move(cx - 100, cy - 120)
    page.mouse.down()
    page.mouse.move(cx - 65, cy - 120, steps=8)
    page.mouse.up()
    page.wait_for_timeout(140)
    after_image = save_project(page, 'loupe-horizontal-after-image-drag.json')['seams'][0]
    check(after_image['beforeCrop'] > before['beforeCrop'], 'horizontal image drag did not adjust the seam')

    # Divider loupe exists only while the vertical split line is actively held.
    stage = boot(page)
    page.locator('.mode-btn[data-mode="divider"]').click()
    page.wait_for_timeout(220)
    cx = stage['x'] + stage['width'] / 2
    cy = stage['y'] + stage['height'] / 2
    focus_x = cx + 220
    line_y = cy + 42
    page.mouse.move(focus_x, cy)
    page.mouse.down()
    page.mouse.move(focus_x, line_y, steps=8)
    vertical_during = ARTIFACT_DIR / 'divider-loupe-vertical-during.png'
    page.screenshot(path=str(vertical_during), full_page=True)
    page.mouse.up()
    page.wait_for_timeout(120)
    vertical_after = ARTIFACT_DIR / 'divider-loupe-vertical-after.png'
    page.screenshot(path=str(vertical_after), full_page=True)
    vertical_roi = (focus_x - 116, line_y - 196, focus_x + 116, line_y - 48)
    during_gold = gold_pixels(vertical_during, vertical_roi)
    after_gold = gold_pixels(vertical_after, vertical_roi)
    check(during_gold > 80, f'vertical divider loupe was not visible while dragging: {during_gold}')
    check(after_gold < during_gold * .25, f'vertical divider loupe remained after release: {during_gold}/{after_gold}')

    # Horizontal split line uses the same hold-to-show lifecycle.
    stage = boot(page)
    page.locator('#horizontalBtn').click()
    page.wait_for_timeout(220)
    page.locator('.mode-btn[data-mode="divider"]').click()
    page.wait_for_timeout(220)
    cx = stage['x'] + stage['width'] / 2
    cy = stage['y'] + stage['height'] / 2
    focus_y = cy + 120
    line_x = cx + 42
    page.mouse.move(cx, focus_y)
    page.mouse.down()
    page.mouse.move(line_x, focus_y, steps=8)
    horizontal_during = ARTIFACT_DIR / 'divider-loupe-horizontal-during.png'
    page.screenshot(path=str(horizontal_during), full_page=True)
    page.mouse.up()
    page.wait_for_timeout(120)
    horizontal_after = ARTIFACT_DIR / 'divider-loupe-horizontal-after.png'
    page.screenshot(path=str(horizontal_after), full_page=True)
    horizontal_roi = (line_x - 294, focus_y - 76, line_x - 48, focus_y + 76)
    during_gold = gold_pixels(horizontal_during, horizontal_roi)
    after_gold = gold_pixels(horizontal_after, horizontal_roi)
    check(during_gold > 80, f'horizontal divider loupe was not visible while dragging: {during_gold}')
    check(after_gold < during_gold * .25, f'horizontal divider loupe remained after release: {during_gold}/{after_gold}')

    # Mobile sizing: the loupe remains inside the stage and does not create page overflow.
    mobile = browser.new_context(viewport={'width': 390, 'height': 844}, accept_downloads=True)
    mobile_page = mobile.new_page()
    stage = boot(mobile_page)
    activate_center_seam(mobile_page, stage)
    metrics = mobile_page.evaluate("""() => ({
      scrollWidth: document.documentElement.scrollWidth,
      clientWidth: document.documentElement.clientWidth,
      scrollHeight: document.documentElement.scrollHeight,
      clientHeight: document.documentElement.clientHeight
    })""")
    check(metrics['scrollWidth'] <= metrics['clientWidth'], f'mobile loupe caused horizontal overflow: {metrics}')
    check(metrics['scrollHeight'] <= metrics['clientHeight'], f'mobile loupe caused vertical overflow: {metrics}')
    mobile_page.screenshot(path=str(ARTIFACT_DIR / 'seam-loupe-mobile.png'), full_page=True)
    mobile.close()
    browser.close()

print('browser_seam_loupe_check ok')
