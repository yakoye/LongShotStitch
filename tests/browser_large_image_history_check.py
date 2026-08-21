#!/usr/bin/env python3
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE = ARTIFACT_DIR / 'long-image-900x7000.png'

if not SAMPLE.exists():
    image = Image.new('RGB', (900, 7000), 'white')
    draw = ImageDraw.Draw(image)
    for row, y in enumerate(range(30, 6980, 54), start=1):
        draw.line((30, y, 870, y), fill=(205, 214, 226), width=2)
        draw.text((50, y + 10), f'Long image row {row:03d}', fill=(24, 37, 56))
    image.save(SAMPLE)


def check(value, message):
    if not value:
        raise AssertionError(message)


with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    context = browser.new_context(viewport={'width': 1280, 'height': 720}, device_scale_factor=1)
    page = context.new_page()
    page.set_content((ROOT / 'LongShotStitch.html').read_text(encoding='utf-8'), wait_until='load')
    page.locator('#fileInput').set_input_files(str(SAMPLE))
    page.wait_for_function("document.querySelector('.image-meta')?.textContent.includes('预览')", timeout=15000)
    check('900×7000' in page.locator('.image-meta').inner_text(), 'long image dimensions missing')

    page.locator('.mode-btn[data-mode="extract"]').click()
    stage = page.locator('#stageWrap').bounding_box()
    check(stage is not None, 'stage missing')
    center_x = stage['x'] + stage['width'] / 2
    page.mouse.move(center_x - 26, stage['y'] + 150)
    page.mouse.down()
    page.mouse.move(center_x + 26, stage['y'] + 225, steps=8)
    page.mouse.up()
    check('1 段' in page.locator('#props').inner_text(), 'extract region was not created')

    page.locator('#undoBtn').click()
    page.wait_for_function("document.querySelector('#props')?.innerText.includes('0 段')")
    page.locator('#redoBtn').click()
    page.wait_for_function("document.querySelector('#props')?.innerText.includes('1 段')")

    page.locator('#exportBtn').click()
    with page.expect_download(timeout=15000) as download_info:
        page.locator('#exportDirectBtn').click()
    download = download_info.value
    check('_extract.png' in download.suggested_filename, f'unexpected extract filename: {download.suggested_filename}')
    exported = ARTIFACT_DIR / download.suggested_filename
    download.save_as(exported)
    with Image.open(exported) as result:
        check(result.width > 10 and result.height > 10, 'extract export is empty')

    page.evaluate("""() => {
      window.__tileCreateCount = 0;
      const original = window.createImageBitmap.bind(window);
      window.createImageBitmap = (...args) => {
        window.__tileCreateCount++;
        return original(...args);
      };
      const stage = document.querySelector('#stage');
      for(let i=0;i<22;i++) stage.dispatchEvent(new WheelEvent('wheel', {
        deltaY:-100, ctrlKey:true, clientX:700, clientY:360, bubbles:true, cancelable:true
      }));
    }""")
    page.wait_for_function('window.__tileCreateCount > 0', timeout=15000)
    check('缩放 4' in page.locator('#statusbar').inner_text(), 'zoom did not reach the detailed tile range')

    page.set_viewport_size({'width': 390, 'height': 844})
    page.wait_for_timeout(300)
    check(page.locator('[data-mobile-cut-mode]').count() == 3, 'mobile cut tools must include extract')
    overflow = page.evaluate('document.documentElement.scrollWidth > document.documentElement.clientWidth + 1')
    check(not overflow, 'mobile page has horizontal overflow')
    browser.close()

print('browser_large_image_history_check ok')
