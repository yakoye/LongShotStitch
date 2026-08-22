#!/usr/bin/env python3
"""Mobile touch regression for one-axis pan and pinch cleanup."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE = ARTIFACT_DIR / 'mobile-axis-lock-800x2400.png'

image = Image.new('RGB', (800, 2400), '#3aa76d')
draw = ImageDraw.Draw(image)
draw.rectangle((394, 0, 406, 2399), fill='#ef233c')
draw.rectangle((0, 1194, 799, 1206), fill='#ef233c')
image.save(SAMPLE)


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def red_axis(page, axis: str) -> float:
    return page.evaluate(
        """axis => {
          const canvas = document.querySelector('#editorCanvas');
          const context = canvas.getContext('2d');
          const {width,height} = canvas;
          const data = context.getImageData(0,0,width,height).data;
          const counts = new Array(axis === 'x' ? width : height).fill(0);
          for(let y=0;y<height;y+=2) for(let x=0;x<width;x+=2){
            const offset=(y*width+x)*4;
            if(data[offset] > 200 && data[offset+1] < 90 && data[offset+2] < 110){
              counts[axis === 'x' ? x : y]++;
            }
          }
          const peak=Math.max(...counts);
          return peak > 3 ? counts.indexOf(peak) : -1;
        }""",
        axis,
    )


def touch(cdp, kind: str, points: list[tuple[float, float]]) -> None:
    cdp.send('Input.dispatchTouchEvent', {
        'type': kind,
        'touchPoints': [{'x': x, 'y': y, 'radiusX': 4, 'radiusY': 4, 'force': 1} for x, y in points],
    })


with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage'])
    context = browser.new_context(
        viewport={'width': 390, 'height': 844},
        device_scale_factor=1,
        has_touch=True,
        is_mobile=True,
    )
    page = context.new_page()
    page.set_content((ROOT / 'LongShotStitch.html').read_text(encoding='utf-8'), wait_until='load')
    page.locator('#fileInput').set_input_files(str(SAMPLE))
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 1")
    page.wait_for_timeout(250)
    stage = page.locator('#stageWrap').bounding_box()
    check(stage is not None, 'mobile stage is missing')
    cdp = context.new_cdp_session(page)
    center_x = stage['x'] + stage['width'] / 2
    center_y = stage['y'] + stage['height'] / 2

    vertical_positions = [red_axis(page, 'x')]
    touch(cdp, 'touchStart', [(center_x, center_y + 120)])
    for dx, dy in ((18, 70), (-15, 15), (22, -55), (-12, -125)):
        touch(cdp, 'touchMove', [(center_x + dx, center_y + dy)])
        page.wait_for_timeout(55)
        vertical_positions.append(red_axis(page, 'x'))
    touch(cdp, 'touchEnd', [])
    check(min(vertical_positions) >= 0, f'vertical center line disappeared: {vertical_positions}')
    check(max(vertical_positions) - min(vertical_positions) <= 2,
          f'vertical pan moved horizontally: {vertical_positions}')

    # Pinch with a moving midpoint, then start a fresh one-finger drag.
    touch(cdp, 'touchStart', [(center_x - 55, center_y), (center_x + 55, center_y)])
    touch(cdp, 'touchMove', [(center_x - 90, center_y - 20), (center_x + 105, center_y + 20)])
    page.wait_for_timeout(90)
    touch(cdp, 'touchEnd', [])
    page.wait_for_timeout(80)
    after_pinch = red_axis(page, 'x')
    touch(cdp, 'touchStart', [(center_x, center_y + 90)])
    touch(cdp, 'touchMove', [(center_x + 24, center_y - 90)])
    page.wait_for_timeout(80)
    touch(cdp, 'touchEnd', [])
    after_fresh_drag = red_axis(page, 'x')
    check(abs(after_fresh_drag - after_pinch) <= 2,
          f'fresh vertical drag inherited horizontal pinch state: {after_pinch}/{after_fresh_drag}')

    page.evaluate("document.querySelector('#horizontalBtn')?.click()")
    page.evaluate("document.querySelector('#fitBtn')?.click()")
    page.wait_for_timeout(220)
    horizontal_positions = [red_axis(page, 'y')]
    touch(cdp, 'touchStart', [(center_x + 100, center_y)])
    for dx, dy in ((55, 18), (5, -16), (-55, 20), (-120, -14)):
        touch(cdp, 'touchMove', [(center_x + dx, center_y + dy)])
        page.wait_for_timeout(55)
        horizontal_positions.append(red_axis(page, 'y'))
    touch(cdp, 'touchEnd', [])
    check(min(horizontal_positions) >= 0, f'horizontal center line disappeared: {horizontal_positions}')
    check(max(horizontal_positions) - min(horizontal_positions) <= 2,
          f'horizontal pan moved vertically: {horizontal_positions}')

    page.screenshot(path=str(ARTIFACT_DIR / 'mobile-axis-lock.png'), full_page=True)
    browser.close()

print('browser_mobile_axis_lock_check ok')
