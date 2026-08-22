#!/usr/bin/env python3
"""Mobile export regression for formats, quality and cut workflows."""
from __future__ import annotations

import random
import re
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import Download, Page, sync_playwright

from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
HTML = (ROOT / 'LongShotStitch.html').read_text(encoding='utf-8')
SAMPLE = ARTIFACT_DIR / 'mobile-export-photo.png'

rng = random.Random(20260822)
image = Image.new('RGB', (480, 360))
pixels = image.load()
for y in range(image.height):
    for x in range(image.width):
        noise = rng.randrange(-24, 25)
        pixels[x, y] = (
            max(0, min(255, 35 + x * 180 // image.width + noise)),
            max(0, min(255, 55 + y * 150 // image.height + noise)),
            max(0, min(255, 175 - x * 90 // image.width + noise)),
        )
draw = ImageDraw.Draw(image)
draw.rectangle((12, 12, 467, 347), outline='#ffffff', width=4)
draw.text((30, 28), 'MOBILE EXPORT 2026', fill='#ffffff')
image.save(SAMPLE)


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def boot(page: Page, count: int = 1) -> None:
    page.set_content(HTML, wait_until='load')
    page.locator('#fileInput').set_input_files([str(SAMPLE)] * count)
    page.wait_for_function(
        "expected => document.querySelectorAll('[data-select-image]').length === expected",
        arg=count,
        timeout=10000,
    )
    page.wait_for_timeout(180)


def select_format(page: Page, image_format: str) -> None:
    if not page.locator('#exportMenu').is_visible():
        page.locator('#exportBtn').click()
    page.locator(f'[data-export-format="{image_format}"]').click()
    lossy = image_format in ('jpeg', 'webp')
    check(page.locator('#exportQualityPanel').is_visible() == lossy,
          f'{image_format}: quality panel visibility is wrong')
    check(page.locator('#exportLosslessHint').is_visible() != lossy,
          f'{image_format}: lossless hint visibility is wrong')


def save_download(download: Download, name: str) -> Path:
    target = ARTIFACT_DIR / name
    download.save_as(target)
    check(target.exists() and target.stat().st_size > 0, f'{name}: empty download')
    return target


def export_one(page: Page, image_format: str, name: str, quality: int | None = None) -> Path:
    page.locator('#exportBtn').click()
    select_format(page, image_format)
    if quality is not None:
        page.locator(f'[data-export-quality="{quality}"]').click()
        check(page.locator('#exportQualityValue').inner_text() == f'{quality}%',
              f'{image_format}: quality {quality} did not apply')
    with page.expect_download(timeout=10000) as info:
        page.locator('#exportDirectBtn').click()
    return save_download(info.value, name)


def open_cut_controls(page: Page, submode: str) -> None:
    button = page.locator(f'[data-mobile-cut-mode="{submode}"]')
    button.click()
    page.wait_for_timeout(60)
    if not page.locator('#mobileCutPopover').is_visible():
        button.click()
        page.wait_for_timeout(60)
    check(page.locator('#mobileCutPopover').is_visible(), f'{submode}: controls did not open')


def assert_raster(path: Path, size: tuple[int, int], image_format: str) -> None:
    with Image.open(path) as exported:
        check(exported.size == size, f'{image_format}: dimensions {exported.size} != {size}')
        expected = {'png': 'PNG', 'jpeg': 'JPEG', 'webp': 'WEBP'}[image_format]
        check(exported.format == expected, f'{image_format}: encoded as {exported.format}')


with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    context = browser.new_context(
        viewport={'width': 390, 'height': 844},
        device_scale_factor=1,
        has_touch=True,
        is_mobile=True,
        accept_downloads=True,
    )
    page = context.new_page()

    # Final composition: every supported format uses the same source dimensions.
    boot(page, 2)
    for image_format, extension in (('png', 'png'), ('jpeg', 'jpg'), ('webp', 'webp'), ('svg', 'svg')):
        target = export_one(page, image_format, f'mobile-composition.{extension}')
        if image_format == 'svg':
            svg = target.read_text(encoding='utf-8')
            check('<svg' in svg and 'width="480"' in svg and 'height="720"' in svg,
                  'SVG composition dimensions are wrong')
            check('data:image/' in svg, 'SVG composition has no embedded raster result')
        else:
            assert_raster(target, (480, 720), image_format)

    # Lossy settings must affect the actual encoder, not only the displayed number.
    low_jpeg = export_one(page, 'jpeg', 'mobile-quality-50.jpg', 50)
    high_jpeg = export_one(page, 'jpeg', 'mobile-quality-100.jpg', 100)
    check(low_jpeg.stat().st_size < high_jpeg.stat().st_size,
          f'JPEG quality did not change file size: {low_jpeg.stat().st_size}/{high_jpeg.stat().st_size}')
    low_webp = export_one(page, 'webp', 'mobile-quality-50.webp', 50)
    high_webp = export_one(page, 'webp', 'mobile-quality-100.webp', 100)
    check(low_webp.stat().st_size < high_webp.stat().st_size,
          f'WebP quality did not change file size: {low_webp.stat().st_size}/{high_webp.stat().st_size}')

    # Mobile split exports stable row/column names and the selected image only.
    boot(page)
    page.locator('[data-mobile-section="cut"]').click()
    open_cut_controls(page, 'split')
    page.locator('[data-mobile-cut-step="rows:-1"]').click()
    page.locator('[data-mobile-cut-step="cols:1"]').click()
    page.locator('[data-mobile-split="ok"]').click()
    downloads: list[Download] = []
    page.on('download', lambda download: downloads.append(download))
    page.locator('#exportBtn').click()
    select_format(page, 'png')
    page.locator('#exportDirectBtn').click()
    page.wait_for_timeout(1400)
    split_downloads = downloads[-4:]
    expected_names = [f'mobile-export-photo_{row:02d}_{col:02d}.png' for row in (1, 2) for col in (1, 2)]
    check([download.suggested_filename for download in split_downloads] == expected_names,
          f'mobile split names are unstable: {[download.suggested_filename for download in split_downloads]}')
    for index, download in enumerate(split_downloads, start=1):
        target = save_download(download, f'mobile-split-{index}.png')
        assert_raster(target, (240, 180), 'png')

    # Ratio crop becomes the active export source and produces a single file.
    boot(page)
    page.locator('[data-mobile-section="cut"]').click()
    open_cut_controls(page, 'crop')
    page.locator('#cropRatioPickerBtn').click()
    page.screenshot(path=str(ARTIFACT_DIR / 'mobile-crop-ratio-open.png'), full_page=True)
    ratio_debug = page.evaluate("""() => {
      const menu=document.querySelector('#cropRatioPopover');
      const button=document.querySelector('[data-mobile-ratio="1:1"]');
      const rect=button.getBoundingClientRect();
      const hit=document.elementFromPoint(rect.left+rect.width/2,rect.top+rect.height/2);
      return {menu:getComputedStyle(menu).cssText,menuRect:menu.getBoundingClientRect().toJSON(),buttonRect:rect.toJSON(),hit:hit?.id||hit?.className||hit?.tagName};
    }""")
    check('CANVAS' not in str(ratio_debug['hit']).upper(), f'crop ratio menu is blocked by canvas: {ratio_debug}')
    page.locator('[data-mobile-ratio="1:1"]').click()
    page.locator('[data-mobile-crop="ok"]').click()
    cropped = export_one(page, 'png', 'mobile-crop.png')
    assert_raster(cropped, (360, 360), 'png')

    # Extract mode exports the selected source regions as one numbered composition.
    boot(page)
    page.locator('[data-mobile-section="cut"]').click()
    page.locator('[data-mobile-cut-mode="extract"]').click()
    stage = page.locator('#stageWrap').bounding_box()
    check(stage is not None, 'extract stage is missing')
    page.mouse.move(stage['x'] + stage['width'] * .32, stage['y'] + stage['height'] * .36)
    page.mouse.down()
    page.mouse.move(stage['x'] + stage['width'] * .68, stage['y'] + stage['height'] * .62, steps=8)
    page.mouse.up()
    page.wait_for_timeout(100)
    page.screenshot(path=str(ARTIFACT_DIR / 'mobile-extract-drag.png'), full_page=True)
    open_cut_controls(page, 'extract')
    check(re.search(r'1\s*段', page.locator('#mobileExtractCount').inner_text()) is not None,
          'mobile extract region was not created')
    extracted = export_one(page, 'webp', 'mobile-extract.webp', 88)
    with Image.open(extracted) as result:
        check(result.format == 'WEBP' and result.width > 10 and result.height > 10,
              f'extract export is invalid: {result.format} {result.size}')

    context.close()
    browser.close()

print('browser_mobile_export_check ok')
