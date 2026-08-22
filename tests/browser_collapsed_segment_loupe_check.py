#!/usr/bin/env python3
"""Regression: a nearly removed split segment must not leave half the loupe blank."""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
HTML = (ROOT / 'LongShotStitch.html').read_text(encoding='utf-8')
PROJECT = ARTIFACT_DIR / 'collapsed-segment-loupe.json'


def image_data_url(color: str, label: str) -> str:
    image = Image.new('RGB', (720, 260), color)
    draw = ImageDraw.Draw(image)
    for x in range(20, 701, 40):
        draw.line((x, 0, x, 260), fill='#172033', width=3)
    draw.text((32, 24), label, fill='#172033')
    stream = io.BytesIO()
    image.save(stream, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(stream.getvalue()).decode('ascii')


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


images = []
for index, (color, label) in enumerate((('#ffd166', 'TOP'), ('#06d6a0', 'SPLIT'), ('#118ab2', 'BOTTOM'))):
    images.append({
        'id': f'image-{index}', 'sourceToken': f'source-{index}', 'name': f'{label}.png',
        'fileSize': 1000, 'width': 720, 'height': 260, 'sourceWidth': 720, 'sourceHeight': 260,
        'crop': {'top': 0, 'right': 0, 'bottom': 259 if index == 1 else 0, 'left': 0},
        'dataUrl': image_data_url(color, label),
    })

project = {
    'orientation': 'vertical', 'mode': 'seam', 'selected': {'type': 'seam', 'index': 1},
    'images': images,
    'seams': [
        {'id': 'seam-0', 'beforeImageId': 'image-0', 'afterImageId': 'image-1', 'beforeCrop': 0, 'afterCrop': 0, 'locked': True, 'divider': None},
        {'id': 'seam-1', 'beforeImageId': 'image-1', 'afterImageId': 'image-2', 'beforeCrop': 0, 'afterCrop': 0, 'locked': True, 'divider': None},
    ],
    'canvasCrop': {'top': 0, 'right': 0, 'bottom': 0, 'left': 0},
    'canvasPadding': {'top': 0, 'right': 0, 'bottom': 0, 'left': 0},
    'canvasBackground': '#ffffff', 'annotations': [], 'toolSettings': {'group': 'select'},
}
PROJECT.write_text(json.dumps(project), encoding='utf-8')

with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    page = browser.new_page(viewport={'width': 1440, 'height': 900})
    page.set_content(HTML, wait_until='load')
    page.locator('#projectInput').set_input_files(str(PROJECT))
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 3", timeout=10000)
    page.locator('#fitBtn').click()
    page.wait_for_timeout(180)
    seam_y = page.evaluate("""() => {
      const canvas=document.querySelector('#editorCanvas');
      const rect=canvas.getBoundingClientRect();
      const {width,height}=canvas;
      const data=canvas.getContext('2d').getImageData(0,0,width,height).data;
      const rows=[];
      for(let y=0;y<height;y++){
        let gold=0;
        for(let x=0;x<width;x++){
          const i=(y*width+x)*4,r=data[i],g=data[i+1],b=data[i+2];
          if(r>210&&g>120&&g<220&&b<120) gold++;
        }
        if(gold>width*.08) rows.push(y);
      }
      const row=rows.length ? rows[rows.length-1] : Math.round(height*.5);
      return rect.top+row/height*rect.height;
    }""")
    page.locator('#desktopLoupeBtn').click()
    box = page.locator('#floatingLoupe').bounding_box()
    check(box is not None, 'loupe did not open')
    page.mouse.move(box['x'] + box['width']/2, box['y'] + box['height']/2)
    page.mouse.down()
    page.mouse.move(box['x'] + box['width']/2, seam_y - 8, steps=8)
    page.mouse.up()
    page.wait_for_timeout(120)
    pixels = page.evaluate("""() => {
      const canvas=document.querySelector('#floatingLoupeCanvas');
      const data=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data;
      let white=0,opaque=0;
      for(let i=0;i<data.length;i+=4){
        if(data[i+3]<240) continue;
        opaque++;
        if(data[i]>245&&data[i+1]>245&&data[i+2]>245) white++;
      }
      return {white,opaque,ratio:white/Math.max(1,opaque)};
    }""")
    check(pixels['ratio'] < 0.12, f'collapsed split segment left a blank loupe half: {pixels}')
    page.screenshot(path=str(ARTIFACT_DIR / 'collapsed-segment-loupe.png'), full_page=True)
    browser.close()

print('browser_collapsed_segment_loupe_check ok')
