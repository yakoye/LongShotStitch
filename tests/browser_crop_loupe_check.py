#!/usr/bin/env python3
"""Browser regression for crop/cut interaction with the global loupe open."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import Page, sync_playwright

from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE = ARTIFACT_DIR / 'crop-loupe-grid.png'

image = Image.new('RGB', (900, 620), '#f8fafc')
draw = ImageDraw.Draw(image)
for x in range(20, 900, 45):
    draw.line((x, 0, x, 620), fill='#64748b', width=2)
for y in range(20, 620, 38):
    draw.line((0, y, 900, y), fill='#94a3b8', width=2)
draw.text((42, 42), 'PRECISION CROP LOUPE', fill='#111827')
image.save(SAMPLE)


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def boot(page: Page) -> dict[str, float]:
    page.set_content((ROOT / 'LongShotStitch.html').read_text(encoding='utf-8'), wait_until='load')
    page.locator('#fileInput').set_input_files(str(SAMPLE))
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 1", timeout=10000)
    page.wait_for_timeout(220)
    stage = page.locator('#stageWrap').bounding_box()
    check(stage is not None, 'stage is missing')
    return stage


def canvas_axis(page: Page, color: str, axis: str, first: bool | None = True) -> float:
    result = page.evaluate(
        """({color,axis,first}) => {
          const canvas=document.querySelector('#editorCanvas');
          const c=canvas.getContext('2d');
          const data=c.getImageData(0,0,canvas.width,canvas.height).data;
          const dpr=canvas.width/Math.max(1,canvas.getBoundingClientRect().width);
          const counts=new Array(axis==='row'?canvas.height:canvas.width).fill(0);
          for(let y=0;y<canvas.height;y++) for(let x=0;x<canvas.width;x++){
            const i=(y*canvas.width+x)*4, r=data[i], g=data[i+1], b=data[i+2];
            const match=color==='gold' ? r>220&&g>125&&g<215&&b<100 : r>220&&g<120&&b<120;
            if(match) counts[axis==='row'?y:x]++;
          }
          const max=Math.max(...counts);
          const threshold=Math.max(20,max*.82);
          const positions=counts.map((count,index)=>({count,index})).filter(value=>value.count>=threshold);
          const center=counts.length/2;
          const selected=first===null
            ? positions.sort((a,b)=>Math.abs(a.index-center)-Math.abs(b.index-center))[0]
            : (first?positions[0]:positions[positions.length-1]);
          const point=selected?.index;
          return {point:point/dpr,max};
        }""",
        {'color': color, 'axis': axis, 'first': first},
    )
    check(result['max'] > 20, f'{color} {axis} guide was not found: {result}')
    return result['point']


def assert_temporary_loupe(page: Page, stage: dict[str, float], start: tuple[float, float], end: tuple[float, float], name: str) -> None:
    page.mouse.move(stage['x'] + start[0], stage['y'] + start[1])
    page.mouse.down()
    page.mouse.move(stage['x'] + end[0], stage['y'] + end[1], steps=8)
    during = ARTIFACT_DIR / f'{name}-during.png'
    page.locator('#stageWrap').screenshot(path=str(during))
    during_box = page.locator('#floatingLoupe').bounding_box()
    page.mouse.up()
    page.wait_for_timeout(120)
    after = ARTIFACT_DIR / f'{name}-after.png'
    page.locator('#stageWrap').screenshot(path=str(after))
    after_box = page.locator('#floatingLoupe').bounding_box()
    check(during_box is not None and after_box is not None, f'{name} global loupe disappeared during editing')
    check(abs(during_box['width'] - 100) <= 1 and abs(during_box['height'] - 100) <= 1,
          f'{name} global loupe is not compact: {during_box}')
    check(abs(after_box['x'] - during_box['x']) <= 1 and abs(after_box['y'] - during_box['y']) <= 1,
          f'{name} edit moved the independent global loupe: {during_box}/{after_box}')


def assert_crop_edge(page: Page, mode: str, edge: str) -> None:
    stage = boot(page)
    page.locator(f'.mode-btn[data-mode="{mode}"]').click()
    page.wait_for_timeout(160)
    page.locator('#desktopLoupeBtn').click()
    top = canvas_axis(page, 'gold', 'row', True)
    bottom = canvas_axis(page, 'gold', 'row', False)
    left = canvas_axis(page, 'gold', 'col', True)
    right = canvas_axis(page, 'gold', 'col', False)
    center_x = (left + right) / 2
    center_y = (top + bottom) / 2
    points = {
        'top': ((center_x, top), (center_x + 150, top + 190), (center_x + 150, top + 145)),
        'bottom': ((center_x, bottom), (center_x + 150, bottom - 190), (center_x + 150, bottom - 145)),
        'left': ((left, center_y), (left + 190, center_y + 120), (left + 145, center_y + 120)),
        'right': ((right, center_y), (right - 190, center_y + 120), (right - 145, center_y + 120)),
    }
    activate, start, end = points[edge]
    page.mouse.click(stage['x'] + activate[0], stage['y'] + activate[1])
    page.wait_for_timeout(120)
    assert_temporary_loupe(page, stage, start, end, f'{mode}-{edge}-loupe')


with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    context = browser.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    page = context.new_page()

    # Overall and single-image crop cover all eight edge directions.
    for mode in ('canvasCrop', 'imageCrop'):
        for edge in ('top', 'bottom', 'left', 'right'):
            assert_crop_edge(page, mode, edge)

    # Horizontal cut line.
    stage = boot(page)
    page.locator('.mode-btn[data-mode="cut"]').click()
    page.wait_for_timeout(180)
    page.locator('#desktopLoupeBtn').click()
    red_row = canvas_axis(page, 'red', 'row', None)
    assert_temporary_loupe(page, stage, (stage['width'] * .58, red_row), (stage['width'] * .58, red_row + 34), 'cut-row-loupe')

    # Vertical cut line after switching to one row and three columns.
    page.locator('[data-cut="rows"]').fill('1')
    page.locator('[data-cut="rows"]').dispatch_event('change')
    page.locator('[data-cut="cols"]').fill('3')
    page.locator('[data-cut="cols"]').dispatch_event('change')
    page.wait_for_timeout(180)
    red_col = canvas_axis(page, 'red', 'col', None)
    assert_temporary_loupe(page, stage, (red_col, stage['height'] * .54), (red_col + 34, stage['height'] * .54), 'cut-column-loupe')

    mobile_context = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=1, has_touch=True, is_mobile=True)
    mobile_page = mobile_context.new_page()
    stage = boot(mobile_page)
    mobile_page.locator('.mobile-mode[data-mode="canvasCrop"]').click()
    mobile_page.wait_for_timeout(160)
    mobile_page.locator('#mobileLoupeBtn').click()
    top = canvas_axis(mobile_page, 'gold', 'row', True)
    left = canvas_axis(mobile_page, 'gold', 'col', True)
    right = canvas_axis(mobile_page, 'gold', 'col', False)
    center_x = (left + right) / 2
    mobile_page.mouse.click(stage['x'] + center_x, stage['y'] + top)
    mobile_page.wait_for_timeout(120)
    assert_temporary_loupe(mobile_page, stage, (center_x + 72, top + 110), (center_x + 72, top + 82), 'canvas-crop-loupe-mobile')
    overflow = mobile_page.evaluate("""() => ({
      x:document.documentElement.scrollWidth-document.documentElement.clientWidth,
      y:document.documentElement.scrollHeight-document.documentElement.clientHeight
    })""")
    check(overflow['x'] <= 0 and overflow['y'] <= 0, f'mobile crop loupe caused page overflow: {overflow}')
    mobile_context.close()

    browser.close()

print('browser_crop_loupe_check ok')
