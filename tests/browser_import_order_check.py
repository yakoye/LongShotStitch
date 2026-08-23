#!/usr/bin/env python3
"""Verify image selection order survives async decoding, batches and projects."""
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
FILES = {
    name: ARTIFACT_DIR / name
    for name in ('A1-slow.png', 'A2-fast.png', 'A3-fast.png', 'B1-fast.png', 'B2-fast.png')
}
SCREENSHOT = ARTIFACT_DIR / 'mobile-import-order-v2.0.18.png'


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def read_project(page: Page) -> tuple[dict, Path]:
    menu = page.locator('#mobileFileBtn') if page.locator('#mobileFileBtn').is_visible() else page.locator('#fileMenuBtn')
    menu.click()
    with page.expect_download(timeout=10000) as download:
        page.locator('[data-mobile-file="saveProject"]').click()
    path = Path(download.value.path())
    return json.loads(path.read_text(encoding='utf-8')), path


def delay_first_file(page: Page) -> None:
    page.evaluate("""
      (() => {
        const original = window.createImageBitmap?.bind(window);
        if (!original) return;
        window.createImageBitmap = async (source, ...args) => {
          if (source instanceof File && source.name === 'A1-slow.png') {
            await new Promise(resolve => setTimeout(resolve, 520));
          }
          return original(source, ...args);
        };
      })();
    """)


def verify_project_order(project: dict, expected: list[str]) -> None:
    images = project['images']
    check([image['name'] for image in images] == expected,
          f'image order mismatch: {[image["name"] for image in images]}')
    check([image.get('importSequence') for image in images] == list(range(1, len(images) + 1)),
          f'global import sequence mismatch: {[image.get("importSequence") for image in images]}')
    first_batch = images[:3]
    second_batch = images[3:]
    check(len({image.get('importBatchId') for image in first_batch}) == 1,
          'first selection batch id was not preserved')
    check(len({image.get('importBatchId') for image in second_batch}) == 1,
          'second selection batch id was not preserved')
    check(first_batch[0].get('importBatchId') != second_batch[0].get('importBatchId'),
          'separate selections were merged into one import batch')
    check([image.get('importOrder') for image in first_batch] == [1, 2, 3],
          'first batch selection numbers were not recorded')
    check([image.get('importOrder') for image in second_batch] == [1, 2],
          'second batch selection numbers were not recorded')


colors = ('#dc2626', '#ea580c', '#ca8a04', '#16a34a', '#2563eb')
for index, (name, path) in enumerate(FILES.items()):
    image = Image.new('RGB', (420 + index * 17, 300 + index * 13), colors[index])
    draw = ImageDraw.Draw(image)
    draw.rectangle((18, 18, image.width - 18, image.height - 18), outline='white', width=6)
    draw.text((36, 36), name, fill='white')
    image.save(path)

expected = ['A1-slow.png', 'A2-fast.png', 'A3-fast.png', 'B1-fast.png', 'B2-fast.png']

with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    desktop_context = browser.new_context(viewport={'width': 1440, 'height': 900}, accept_downloads=True)
    desktop = desktop_context.new_page()
    errors: list[str] = []
    desktop.on('pageerror', lambda error: errors.append(str(error)))
    desktop.set_content(HTML, wait_until='load')
    delay_first_file(desktop)
    desktop.locator('#fileInput').set_input_files([str(FILES[name]) for name in expected[:3]])
    desktop.locator('#fileInput').set_input_files([str(FILES[name]) for name in expected[3:]])
    desktop.wait_for_function("document.querySelectorAll('[data-select-image]').length === 5", timeout=15000)
    desktop.locator('#undoBtn').click()
    desktop.wait_for_function("document.querySelectorAll('[data-select-image]').length === 3", timeout=10000)
    check(desktop.locator('.image-name').all_text_contents() == expected[:3],
          'one undo step did not remove the complete second import batch')
    desktop.locator('#redoBtn').click()
    desktop.wait_for_function("document.querySelectorAll('[data-select-image]').length === 5", timeout=10000)
    project, project_path = read_project(desktop)
    verify_project_order(project, expected)
    check(desktop.locator('.image-order').all_text_contents() == ['1', '2', '3', '4', '5'],
          f'desktop visible order badges mismatch: {desktop.locator(".image-order").all_text_contents()}')
    desktop.locator('[data-move-down="0"]').click()
    desktop.wait_for_function("document.querySelector('.image-name')?.textContent === 'A2-fast.png'", timeout=10000)
    check(desktop.locator('.image-order').all_text_contents() == ['1', '2', '3', '4', '5'],
          'visible composition numbers did not refresh after manual reorder')
    reordered_project, _ = read_project(desktop)
    check([image['name'] for image in reordered_project['images'][:2]] == ['A2-fast.png', 'A1-slow.png'],
          'manual image reorder did not change composition order')
    check([image.get('importOrder') for image in reordered_project['images'][:2]] == [2, 1],
          'manual reorder overwrote the original picker selection numbers')
    desktop.locator('#undoBtn').click()
    desktop.wait_for_function("document.querySelector('.image-name')?.textContent === 'A1-slow.png'", timeout=10000)

    restored = desktop_context.new_page()
    restored.set_content(HTML, wait_until='load')
    restored.locator('#projectInput').set_input_files(str(project_path))
    restored.wait_for_function("document.querySelectorAll('[data-select-image]').length === 5", timeout=15000)
    restored_project, _ = read_project(restored)
    verify_project_order(restored_project, expected)

    mobile_context = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True,
                                         is_mobile=True, accept_downloads=True)
    mobile = mobile_context.new_page()
    mobile.set_content(HTML, wait_until='load')
    mobile_order = ['B2-fast.png', 'A3-fast.png', 'A1-slow.png', 'B1-fast.png', 'A2-fast.png']
    mobile.locator('#fileInput').set_input_files([str(FILES[name]) for name in mobile_order])
    mobile.wait_for_function("document.querySelectorAll('[data-select-image]').length === 5", timeout=15000)
    mobile_project, _ = read_project(mobile)
    check([image['name'] for image in mobile_project['images']] == mobile_order,
          f'mobile selection order mismatch: {[image["name"] for image in mobile_project["images"]]}')
    check([image.get('importOrder') for image in mobile_project['images']] == [1, 2, 3, 4, 5],
          'mobile picker selection numbers were not recorded')
    check(mobile.locator('.image-order').all_text_contents() == ['1', '2', '3', '4', '5'],
          f'mobile visible order badges mismatch: {mobile.locator(".image-order").all_text_contents()}')
    mobile.screenshot(path=str(SCREENSHOT), full_page=True)

    check(not errors, f'page errors: {errors}')
    mobile_context.close()
    desktop_context.close()
    browser.close()

print('browser_import_order_check ok')
