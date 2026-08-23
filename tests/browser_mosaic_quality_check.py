#!/usr/bin/env python3
"""Verify that mosaic uses underlying pixels and suppresses fine detail."""
from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path
from statistics import mean

from PIL import Image, ImageDraw
from playwright.sync_api import Page, sync_playwright
from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE = ARTIFACT_DIR / 'mosaic-quality-base.png'
PREVIEW = ARTIFACT_DIR / 'mosaic-quality-preview.png'
EXPORTED = ARTIFACT_DIR / 'mosaic-quality-export.png'
BRUSH_UI = ARTIFACT_DIR / 'mosaic-brush-properties-v2.0.18.png'
HTML = (ROOT / 'LongShotStitch.html').read_text(encoding='utf-8')


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def make_sample() -> None:
    image = Image.new('RGB', (900, 640), 'white')
    draw = ImageDraw.Draw(image)
    colors = ['#ef4444', '#2563eb', '#16a34a', '#f59e0b']
    for index, x in enumerate(range(80, 820, 40)):
        draw.rectangle((x, 120, x + 39, 520), fill=colors[index % len(colors)])
    for y in range(132, 510, 16):
        draw.text((105, y), 'PRIVATE 1234567890 PRIVATE 1234567890', fill='#111827')
    image.save(SAMPLE)


def drag(page: Page, x1: float, y1: float, x2: float, y2: float) -> None:
    page.mouse.move(x1, y1)
    page.mouse.down()
    page.mouse.move(x2, y2, steps=10)
    page.mouse.up()
    page.wait_for_timeout(250)


def region_metrics(image: Image.Image, box: tuple[int, int, int, int]) -> tuple[float, float]:
    region = image.convert('RGB').crop(box)
    pixels = list(region.get_flattened_data()) if hasattr(region, 'get_flattened_data') else list(region.getdata())
    saturation = mean(max(pixel) - min(pixel) for pixel in pixels)
    width, height = region.size
    gray = [sum(pixel) / 3 for pixel in pixels]
    differences = []
    for y in range(height):
        row = y * width
        differences.extend(abs(gray[row + x] - gray[row + x - 1]) for x in range(1, width))
    for y in range(1, height):
        row, previous = y * width, (y - 1) * width
        differences.extend(abs(gray[row + x] - gray[previous + x]) for x in range(width))
    return mean(differences), saturation


make_sample()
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
    page.wait_for_timeout(160)
    stage = page.locator('#stageWrap').bounding_box()
    check(stage is not None, 'stage missing')

    canvas = page.locator('#editorCanvas')
    before = Image.open(BytesIO(canvas.screenshot())).convert('RGB')
    x1, y1 = stage['x'] + stage['width'] * .32, stage['y'] + stage['height'] * .30
    x2, y2 = stage['x'] + stage['width'] * .68, stage['y'] + stage['height'] * .70
    local_box = (
        round(x1 - stage['x'] + 18), round(y1 - stage['y'] + 18),
        round(x2 - stage['x'] - 18), round(y2 - stage['y'] - 18),
    )
    before_detail, _ = region_metrics(before, local_box)

    page.locator('#toolDock [data-tool-group="mosaic"]').click()
    check(page.locator('[data-tool-mosaic-preset].active').text_content() == '强', 'strong mosaic preset is not the default')
    check(page.locator('[data-tool-setting="mosaicKind"][data-value="free"]').get_attribute('title') == '画笔', 'brush mosaic option is not explicit')
    drag(page, x1, y1, x2, y2)
    check(not errors, f'page errors while drawing mosaic: {errors}')
    after = Image.open(BytesIO(canvas.screenshot())).convert('RGB')
    after.save(PREVIEW)
    after_detail, after_saturation = region_metrics(after, local_box)
    check(after_detail < before_detail * .72, f'mosaic leaked too much fine detail: before={before_detail:.2f}, after={after_detail:.2f}')
    check(after_saturation > 20, f'mosaic no longer reflects source colors: saturation={after_saturation:.2f}')

    page.locator('#toolDock [data-tool-group="select"]').click()
    page.mouse.click((x1 + x2) / 2, (y1 + y2) / 2)
    page.wait_for_timeout(120)
    selected = page.locator('[data-ann-mosaic-preset]')
    check(selected.count() == 3, 'selected mosaic presets are incomplete')
    selected.filter(has_text='强').click()
    page.wait_for_timeout(180)
    check(page.locator('[data-ann-mosaic-preset].active').text_content() == '强', 'strong preset did not apply')

    page.locator('#exportBtn').click()
    page.locator('[data-export-format="png"]').click()
    with page.expect_download(timeout=10000) as info:
        page.locator('#exportDirectBtn').click()
    info.value.save_as(EXPORTED)
    exported = Image.open(EXPORTED).convert('RGB')
    export_box = (
        round(exported.width * .30), round(exported.height * .28),
        round(exported.width * .70), round(exported.height * .72),
    )
    export_detail, export_saturation = region_metrics(exported, export_box)
    check(export_detail < before_detail * .75, f'exported mosaic leaked fine detail: {export_detail:.2f}')
    check(export_saturation > 20, f'exported mosaic lost source colors: {export_saturation:.2f}')

    page.locator('#toolDock [data-tool-group="mosaic"]').click()
    page.locator('[data-tool-setting="mosaicKind"][data-value="free"]').click()
    brush_size = page.locator('[data-width-picker][data-width-key="mosaicBrushWidth"]')
    check(brush_size.is_visible(), 'brush mosaic size menu is missing')
    brush_size.click()
    page.locator('body > .width-picker-menu .width-picker-option', has_text='96').click()
    page.screenshot(path=str(BRUSH_UI), full_page=True)
    free_before = hashlib.sha256(canvas.screenshot()).hexdigest()
    drag(page, stage['x'] + stage['width'] * .24, stage['y'] + stage['height'] * .24,
         stage['x'] + stage['width'] * .74, stage['y'] + stage['height'] * .58)
    free_after = hashlib.sha256(canvas.screenshot()).hexdigest()
    check(free_after != free_before, 'free mosaic did not alter the composed pixels')
    page.locator('#toolDock [data-tool-group="select"]').click()
    page.mouse.click(stage['x'] + stage['width'] * .49, stage['y'] + stage['height'] * .41)
    page.wait_for_timeout(120)
    check(page.locator('[data-ann-mosaic-preset]').count() == 3, 'free mosaic lost its editable privacy presets')
    check(page.locator('[data-width-picker][data-width-scope="annotation"] .width-menu-value').text_content() == '96', 'free mosaic did not preserve its brush size')

    page.locator('#toolDock [data-tool-group="eraser"]').click()
    erase_before = hashlib.sha256(canvas.screenshot()).hexdigest()
    drag(page, stage['x'] + stage['width'] * .48, stage['y'] + stage['height'] * .38,
         stage['x'] + stage['width'] * .55, stage['y'] + stage['height'] * .44)
    erase_after = hashlib.sha256(canvas.screenshot()).hexdigest()
    check(erase_after != erase_before, 'local eraser did not restore pixels through a mosaic stroke')
    check(not errors, f'page errors after export: {errors}')

    browser.close()

print('browser_mosaic_quality_check ok')
