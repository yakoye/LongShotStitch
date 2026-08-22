#!/usr/bin/env python3
"""Mobile loupe stays clear of the finger and stable at viewport edges."""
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


def geometry(page, touch_x: float, touch_y: float) -> dict:
    return page.evaluate(
        """({touchX,touchY}) => {
          const lens=document.querySelector('#floatingLoupe').getBoundingClientRect();
          const stage=document.querySelector('#stageWrap').getBoundingClientRect();
          const canvas=document.querySelector('#floatingLoupeCanvas');
          const center=[...canvas.getContext('2d').getImageData(Math.floor(canvas.width/2),Math.floor(canvas.height/2),1,1).data];
          const fingerClear = touchY <= lens.top-20 || touchY >= lens.bottom+20 || touchX <= lens.left-20 || touchX >= lens.right+20;
          return {
            lens:{left:lens.left,top:lens.top,right:lens.right,bottom:lens.bottom,width:lens.width,height:lens.height},
            stage:{left:stage.left,top:stage.top,right:stage.right,bottom:stage.bottom},
            fingerClear,
            center,
          };
        }""",
        {'touchX': touch_x, 'touchY': touch_y},
    )


def image_screen_bounds(page) -> dict:
    return page.evaluate("""() => {
      const canvas=document.querySelector('#editorCanvas');
      const rect=canvas.getBoundingClientRect();
      const {width,height}=canvas;
      const data=canvas.getContext('2d').getImageData(0,0,width,height).data;
      let minX=width,minY=height,maxX=-1,maxY=-1;
      for(let y=0;y<height;y++) for(let x=0;x<width;x++){
        const i=(y*width+x)*4,r=data[i],g=data[i+1],b=data[i+2],a=data[i+3];
        if(a>200 && (b-r>12 || Math.max(r,g,b)-Math.min(r,g,b)>25)){
          minX=Math.min(minX,x); minY=Math.min(minY,y); maxX=Math.max(maxX,x); maxY=Math.max(maxY,y);
        }
      }
      return {
        left:rect.left+minX/width*rect.width,
        top:rect.top+minY/height*rect.height,
        right:rect.left+(maxX+1)/width*rect.width,
        bottom:rect.top+(maxY+1)/height*rect.height,
      };
    }""")


def edge_half_metrics(page, outside: str) -> dict:
    return page.evaluate("""outside => {
      const canvas=document.querySelector('#floatingLoupeCanvas');
      const {width,height}=canvas;
      const data=canvas.getContext('2d').getImageData(0,0,width,height).data;
        const splitX=Math.floor(width/2),splitY=Math.floor(height/2);
      let outsideTotal=0,outsideWhite=0,insideTotal=0,insideColored=0;
      for(let y=5;y<height-5;y++) for(let x=5;x<width-5;x++){
        if(Math.abs(x-width/2)<4 || Math.abs(y-height/2)<4) continue;
        const i=(y*width+x)*4,r=data[i],g=data[i+1],b=data[i+2];
        const isOutside=outside==='left' ? x<splitX
          : outside==='right' ? x>=splitX
          : outside==='top' ? y<splitY
          : y>=splitY;
        if(isOutside){ outsideTotal++; if(r>245&&g>245&&b>245) outsideWhite++; }
        else { insideTotal++; if(b-r>12 || Math.max(r,g,b)-Math.min(r,g,b)>25) insideColored++; }
      }
      return {whiteRatio:outsideWhite/Math.max(1,outsideTotal),coloredRatio:insideColored/Math.max(1,insideTotal)};
    }""", outside)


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
    start = (lens['x'] + lens['width'] / 2, lens['y'] + lens['height'] / 2)
    touch(cdp, 'touchStart', [start])
    page.wait_for_timeout(80)
    started = geometry(page, *start)
    check(started['fingerClear'], f'loupe stayed under the finger after touch start: {started}')

    targets = (
        (stage['x'] + stage['width'] - 3, stage['y'] + stage['height'] * .72),
        (stage['x'] + 3, stage['y'] + stage['height'] * .48),
        (stage['x'] + stage['width'] * .62, stage['y'] + 3),
        (stage['x'] + stage['width'] * .38, stage['y'] + stage['height'] - 3),
    )
    for target in targets:
        touch(cdp, 'touchMove', [target])
        page.wait_for_timeout(90)
        first = geometry(page, *target)
        page.wait_for_timeout(180)
        settled = geometry(page, *target)
        check(first['fingerClear'], f'loupe covered the finger at {target}: {first}')
        check(first['lens']['left'] >= first['stage']['left'] + 7 and first['lens']['right'] <= first['stage']['right'] - 7,
              f'loupe escaped horizontally at {target}: {first}')
        check(first['lens']['top'] >= first['stage']['top'] + 7 and first['lens']['bottom'] <= first['stage']['bottom'] - 7,
              f'loupe escaped vertically at {target}: {first}')
        check(abs(first['lens']['left'] - settled['lens']['left']) <= 1 and abs(first['lens']['top'] - settled['lens']['top']) <= 1,
              f'loupe rebounded while held at {target}: {first}/{settled}')

    image_bounds = image_screen_bounds(page)
    edge_y = (image_bounds['top'] + image_bounds['bottom']) / 2
    edge_x = (image_bounds['left'] + image_bounds['right']) / 2
    for edge, target, outside in (
        ('left', (image_bounds['left'], edge_y), 'left'),
        ('right', (image_bounds['right'], edge_y), 'right'),
        ('top', (edge_x, image_bounds['top']), 'top'),
        ('bottom', (edge_x, image_bounds['bottom']), 'bottom'),
    ):
        touch(cdp, 'touchMove', [target])
        page.wait_for_timeout(120)
        metrics = edge_half_metrics(page, outside)
        check(metrics['whiteRatio'] >= .72, f'{edge} edge outside half is not canvas white: {metrics}')
        check(metrics['coloredRatio'] >= .25, f'{edge} edge inside half lost image content: {metrics}')

    final_target = (edge_x, image_bounds['bottom'])
    before_release = geometry(page, *final_target)
    touch(cdp, 'touchEnd', [])
    page.wait_for_timeout(220)
    after_release = geometry(page, *final_target)
    check(abs(before_release['lens']['left'] - after_release['lens']['left']) <= 1 and
          abs(before_release['lens']['top'] - after_release['lens']['top']) <= 1,
          f'loupe rebounded after release: {before_release}/{after_release}')
    page.screenshot(path=str(ARTIFACT_DIR / 'mobile-loupe-drag.png'), full_page=True)
    context.close()
    browser.close()

print('browser_mobile_loupe_drag_check ok')
