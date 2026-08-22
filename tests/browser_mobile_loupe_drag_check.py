#!/usr/bin/env python3
"""Mobile loupe preserves an arbitrary physical grab point without snapping."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE = ARTIFACT_DIR / 'mobile-loupe-drag-grid.png'

image = Image.new('RGB', (720, 1200), '#e0f2fe')
draw = ImageDraw.Draw(image)
for y in range(0, 1200, 60):
    draw.line((0, y, 719, y), fill='#334155', width=2)
for x in range(0, 720, 60):
    draw.line((x, 0, x, 1199), fill='#64748b', width=2)
draw.line((360, 0, 360, 1199), fill='#ef4444', width=5)
image.save(SAMPLE)


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def touch(cdp, kind: str, points: list[tuple[float, float]]) -> None:
    cdp.send('Input.dispatchTouchEvent', {
        'type': kind,
        'touchPoints': [
            {'x': x, 'y': y, 'radiusX': 18, 'radiusY': 18, 'force': 1}
            for x, y in points
        ],
    })


def geometry(page) -> dict:
    return page.evaluate(
        """() => {
          const lens=document.querySelector('#floatingLoupe').getBoundingClientRect();
          const stage=document.querySelector('#stageWrap').getBoundingClientRect();
          const canvas=document.querySelector('#floatingLoupeCanvas');
          const center=[...canvas.getContext('2d').getImageData(Math.floor(canvas.width/2),Math.floor(canvas.height/2),1,1).data];
          return {
            lens:{left:lens.left,top:lens.top,right:lens.right,bottom:lens.bottom,width:lens.width,height:lens.height},
            stage:{left:stage.left,top:stage.top,right:stage.right,bottom:stage.bottom},
            center,
          };
        }""",
    )


with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    context = browser.new_context(
        viewport={'width': 390, 'height': 844},
        device_scale_factor=1,
        has_touch=True,
        is_mobile=True,
    )
    page = context.new_page()
    page.set_content((ROOT / 'LongShotStitch.html').read_text(encoding='utf-8'), wait_until='load')
    page.locator('#fileInput').set_input_files(str(SAMPLE))
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 1", timeout=10000)
    page.locator('#mobileLoupeBtn').click()
    page.wait_for_timeout(120)
    lens = page.locator('#floatingLoupe').bounding_box()
    stage = page.locator('#stageWrap').bounding_box()
    check(lens is not None and stage is not None, 'mobile loupe or stage is missing')
    cdp = context.new_cdp_session(page)
    grab_offset = (18, 24)
    start = (lens['x'] + grab_offset[0], lens['y'] + grab_offset[1])
    before = geometry(page)
    touch(cdp, 'touchStart', [start])
    page.wait_for_timeout(80)
    started = geometry(page)
    check(abs(started['lens']['left'] - before['lens']['left']) <= 1 and
          abs(started['lens']['top'] - before['lens']['top']) <= 1,
          f'loupe snapped when touched away from its center: {before}/{started}')

    desired_positions = (
        (stage['x'] + 8, stage['y'] + 124),
        (stage['x'] + stage['width'] - lens['width'] - 8, stage['y'] + 214),
        (stage['x'] + 136, stage['y'] + 8),
        (stage['x'] + 192, stage['y'] + stage['height'] - lens['height'] - 8),
    )
    for desired_left, desired_top in desired_positions:
        target = (desired_left + grab_offset[0], desired_top + grab_offset[1])
        touch(cdp, 'touchMove', [target])
        page.wait_for_timeout(90)
        first = geometry(page)
        page.wait_for_timeout(180)
        settled = geometry(page)
        check(abs(first['lens']['left'] - desired_left) <= 1 and abs(first['lens']['top'] - desired_top) <= 1,
              f'loupe did not keep the original touch point at {target}: {first}')
        check(abs(target[0] - first['lens']['left'] - grab_offset[0]) <= 1 and
              abs(target[1] - first['lens']['top'] - grab_offset[1]) <= 1,
              f'touch point was moved to the loupe center at {target}: {first}')
        check(first['lens']['left'] >= first['stage']['left'] + 7 and first['lens']['right'] <= first['stage']['right'] - 7,
              f'loupe escaped horizontally at {target}: {first}')
        check(first['lens']['top'] >= first['stage']['top'] + 7 and first['lens']['bottom'] <= first['stage']['bottom'] - 7,
              f'loupe escaped vertically at {target}: {first}')
        check(abs(first['lens']['left'] - settled['lens']['left']) <= 1 and abs(first['lens']['top'] - settled['lens']['top']) <= 1,
              f'loupe rebounded while held at {target}: {first}/{settled}')

    touch(cdp, 'touchEnd', [])
    page.wait_for_timeout(80)

    lens = page.locator('#floatingLoupe').bounding_box()
    check(lens is not None, 'mobile loupe disappeared before edge drag')
    center_start = (lens['x'] + lens['width'] / 2, lens['y'] + lens['height'] / 2)
    touch(cdp, 'touchStart', [center_start])
    page.wait_for_timeout(60)
    edge_targets = (
        (stage['x'] + 1, stage['y'] + stage['height'] * .50),
        (stage['x'] + stage['width'] - 1, stage['y'] + stage['height'] * .50),
        (stage['x'] + stage['width'] * .50, stage['y'] + 1),
        (stage['x'] + stage['width'] * .50, stage['y'] + stage['height'] - 1),
        (stage['x'] + 1, stage['y'] + 1),
        (stage['x'] + stage['width'] - 1, stage['y'] + 1),
        (stage['x'] + 1, stage['y'] + stage['height'] - 1),
        (stage['x'] + stage['width'] - 1, stage['y'] + stage['height'] - 1),
    )
    for target in edge_targets:
        touch(cdp, 'touchMove', [target])
        page.wait_for_timeout(90)
        first = geometry(page)
        center_x = (first['lens']['left'] + first['lens']['right']) / 2
        center_y = (first['lens']['top'] + first['lens']['bottom']) / 2
        check(abs(center_x - target[0]) <= 1 and abs(center_y - target[1]) <= 1,
              f'loupe center could not reach the mobile edge at {target}: {first}')
        check(first['lens']['left'] >= first['stage']['left'] - first['lens']['width'] / 2 - 1 and
              first['lens']['right'] <= first['stage']['right'] + first['lens']['width'] / 2 + 1,
              f'loupe moved too far beyond the horizontal edge at {target}: {first}')
        check(first['lens']['top'] >= first['stage']['top'] - first['lens']['height'] / 2 - 1 and
              first['lens']['bottom'] <= first['stage']['bottom'] + first['lens']['height'] / 2 + 1,
              f'loupe moved too far beyond the vertical edge at {target}: {first}')

    before_release = geometry(page)
    touch(cdp, 'touchEnd', [])
    page.wait_for_timeout(220)
    after_release = geometry(page)
    check(abs(before_release['lens']['left'] - after_release['lens']['left']) <= 1 and
          abs(before_release['lens']['top'] - after_release['lens']['top']) <= 1,
          f'loupe rebounded after release: {before_release}/{after_release}')
    page.screenshot(path=str(ARTIFACT_DIR / 'mobile-loupe-drag.png'), full_page=True)
    context.close()
    browser.close()

print('browser_mobile_loupe_drag_check ok')
