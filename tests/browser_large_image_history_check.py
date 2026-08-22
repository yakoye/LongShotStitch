#!/usr/bin/env python3
from pathlib import Path
import re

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


def gold_peak_row(page):
    return page.evaluate("""() => {
      const canvas=document.querySelector('#editorCanvas');
      const data=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data;
      const counts=new Array(canvas.height).fill(0);
      for(let y=0;y<canvas.height;y++) for(let x=0;x<canvas.width;x++){
        const i=(y*canvas.width+x)*4, r=data[i], g=data[i+1], b=data[i+2];
        if(r>220&&g>125&&g<215&&b<100) counts[y]++;
      }
      const from=Math.floor(canvas.height*.2), to=Math.ceil(canvas.height*.8);
      const middle=counts.slice(from,to);
      const count=Math.max(...middle), row=from+middle.indexOf(count);
      return {row:row/(canvas.height||1),count};
    }""")


with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    context = browser.new_context(viewport={'width': 1280, 'height': 720}, device_scale_factor=1)
    page = context.new_page()
    page.set_content((ROOT / 'LongShotStitch.html').read_text(encoding='utf-8'), wait_until='load')
    page.locator('#fileInput').set_input_files(str(SAMPLE))
    page.wait_for_function("document.querySelector('[data-proxy-status]')?.dataset.proxyStatus === 'ready'", timeout=15000)
    check('900×7000' in page.locator('.image-meta').inner_text(), 'long image dimensions missing')

    page.evaluate("""() => {
      const stage=document.querySelector('#stage');
      for(let i=0;i<5;i++) stage.dispatchEvent(new WheelEvent('wheel', {
        deltaY:-100, ctrlKey:true, clientX:700, clientY:360, bubbles:true, cancelable:true
      }));
    }""")
    page.wait_for_function("document.querySelector('#miniMap')?.classList.contains('show')", timeout=5000)
    minimap = page.evaluate("""() => {
      const stage=document.querySelector('#stageWrap').getBoundingClientRect();
      const map=document.querySelector('#miniMap').getBoundingClientRect();
      const canvas=document.querySelector('#miniMapCanvas').getBoundingClientRect();
      const viewport=document.querySelector('#miniViewport').getBoundingClientRect();
      return {
        stage:{top:stage.top,bottom:stage.bottom},
        map:{top:map.top,bottom:map.bottom},
        canvas:{width:canvas.width,height:canvas.height,bottom:canvas.bottom},
        viewport:{top:viewport.top,bottom:viewport.bottom}
      };
    }""")
    check(minimap['map']['top'] >= minimap['stage']['top'], f'minimap starts above stage: {minimap}')
    check(minimap['map']['bottom'] <= minimap['stage']['bottom'] + 1, f'minimap bottom is clipped: {minimap}')
    ratio = minimap['canvas']['height'] / max(1, minimap['canvas']['width'])
    check(abs(ratio - 7000 / 900) < .03, f'minimap distorted the full long image: {ratio}')
    check(minimap['viewport']['bottom'] <= minimap['canvas']['bottom'] + 2, f'minimap viewport exceeds full preview: {minimap}')
    page.screenshot(path=str(ARTIFACT_DIR / 'long-image-responsive-minimap.png'), full_page=True)

    map_box = page.locator('#miniMapCanvas').bounding_box()
    check(map_box is not None, 'minimap canvas is missing')
    page.mouse.click(map_box['x'] + map_box['width'] / 2, map_box['y'] + map_box['height'] * .22)
    page.wait_for_timeout(160)
    for mode in ('canvasCrop', 'imageCrop'):
        page.locator(f'.mode-btn[data-mode="{mode}"]').click()
        page.wait_for_timeout(160)
        peak = gold_peak_row(page)
        check(peak['count'] > 20, f'{mode} long-image controls are outside the viewport: {peak}')
        page.screenshot(path=str(ARTIFACT_DIR / f'long-image-{mode}-visible-controls.png'), full_page=True)
    page.locator('.mode-btn[data-mode="canvasCrop"]').click()
    page.wait_for_timeout(2200)
    page.evaluate("""() => {
      const stage=document.querySelector('#stage');
      for(let i=0;i<5;i++) stage.dispatchEvent(new WheelEvent('wheel', {
        deltaY:1000, clientX:760, clientY:620, bubbles:true, cancelable:true
      }));
    }""")
    page.wait_for_timeout(180)
    viewport_height = page.evaluate('window.innerHeight')
    stage_bottom = page.locator('#stageWrap').bounding_box()
    check(stage_bottom is not None and stage_bottom['y'] + stage_bottom['height'] <= viewport_height + 1,
          f'overall crop sidebar expanded the stage beyond the viewport: {stage_bottom}/{viewport_height}')
    page.screenshot(path=str(ARTIFACT_DIR / 'long-image-canvasCrop-bottom-control.png'), full_page=True)
    page.locator('#fitBtn').click()
    page.wait_for_timeout(180)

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

    # Comfortable long-image fitting starts at the top. Recenter through the navigator
    # before forcing detail zoom so the tile assertion samples actual image content.
    map_box = page.locator('#miniMapCanvas').bounding_box()
    check(map_box is not None, 'minimap canvas disappeared before tile test')
    page.mouse.click(map_box['x'] + map_box['width'] / 2, map_box['y'] + map_box['height'] / 2)
    page.wait_for_timeout(140)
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
    status = page.locator('#statusbar').inner_text()
    zoom_match = re.search(r'缩放\s+(\d+)%', status)
    check(zoom_match is not None and int(zoom_match.group(1)) >= 100,
          f'zoom did not reach the detailed tile range: {status}')

    page.once('dialog', lambda dialog: dialog.accept())
    page.locator('#clearBtn').click()
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 0")
    page.locator('#undoBtn').click()
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 1", timeout=15000)
    check('900×7000' in page.locator('.image-meta').inner_text(), 'undo after resource release did not restore the image')
    page.locator('#redoBtn').click()
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 0")
    page.locator('#undoBtn').click()
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 1", timeout=15000)

    page.set_viewport_size({'width': 390, 'height': 844})
    page.wait_for_timeout(300)
    check(page.locator('[data-mobile-cut-mode]').count() == 3, 'mobile cut tools must include extract')
    overflow = page.evaluate('document.documentElement.scrollWidth > document.documentElement.clientWidth + 1')
    check(not overflow, 'mobile page has horizontal overflow')

    # A vertical seam in a horizontally stitched tall composition keeps its button in view.
    seam_page = context.new_page()
    seam_page.set_content((ROOT / 'LongShotStitch.html').read_text(encoding='utf-8'), wait_until='load')
    seam_page.locator('#fileInput').set_input_files([str(SAMPLE), str(SAMPLE)])
    seam_page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 2", timeout=15000)
    seam_page.locator('#horizontalBtn').click()
    seam_page.wait_for_timeout(200)
    seam_page.evaluate("""() => {
      const stage=document.querySelector('#stage');
      for(let i=0;i<5;i++) stage.dispatchEvent(new WheelEvent('wheel', {
        deltaY:-100, ctrlKey:true, clientX:760, clientY:360, bubbles:true, cancelable:true
      }));
    }""")
    seam_page.wait_for_function("document.querySelector('#miniMap')?.classList.contains('show')", timeout=5000)
    seam_map = seam_page.locator('#miniMapCanvas').bounding_box()
    check(seam_map is not None, 'horizontal seam minimap is missing')
    seam_page.mouse.click(seam_map['x'] + seam_map['width'] / 2, seam_map['y'] + seam_map['height'] * .22)
    seam_page.wait_for_timeout(180)
    seam_peak = gold_peak_row(seam_page)
    check(seam_peak['count'] > 20, f'long-image seam button is outside the viewport: {seam_peak}')
    seam_page.screenshot(path=str(ARTIFACT_DIR / 'long-image-seam-visible-control.png'), full_page=True)
    seam_page.close()
    browser.close()

print('browser_large_image_history_check ok')
