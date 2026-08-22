#!/usr/bin/env python3
"""The loupe behaves like a physical lens and keeps its arbitrary grab point."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE = ARTIFACT_DIR / 'loupe-anchor-grid.png'
SCREENSHOT = ARTIFACT_DIR / 'loupe-anchor-edge.png'
HTML = (ROOT / 'LongShotStitch.html').read_text(encoding='utf-8')


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


colors = [
    '#d62828', '#f77f00', '#fcbf49',
    '#2a9d8f', '#4361ee', '#8338ec',
    '#0077b6', '#38b000', '#9d4edd',
]
image = Image.new('RGB', (900, 600), '#111827')
draw = ImageDraw.Draw(image)
for row in range(3):
    for col in range(3):
        draw.rectangle((col * 300, row * 200, (col + 1) * 300 - 1, (row + 1) * 200 - 1), fill=colors[row * 3 + col])
image.save(SAMPLE)


with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    page = browser.new_page(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    page.set_content(HTML, wait_until='load')
    page.locator('#fileInput').set_input_files(str(SAMPLE))
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 1", timeout=10000)
    page.wait_for_timeout(180)
    bounds = page.evaluate("""() => {
      const canvas=document.querySelector('#editorCanvas');
      const rect=canvas.getBoundingClientRect();
      const {width,height}=canvas;
      const data=canvas.getContext('2d').getImageData(0,0,width,height).data;
      let minX=width,minY=height,maxX=-1,maxY=-1;
      for(let y=0;y<height;y++) for(let x=0;x<width;x++){
        const i=(y*width+x)*4,r=data[i],g=data[i+1],b=data[i+2],a=data[i+3];
        if(a>240 && Math.max(r,g,b)-Math.min(r,g,b)>55){
          minX=Math.min(minX,x); minY=Math.min(minY,y); maxX=Math.max(maxX,x); maxY=Math.max(maxY,y);
        }
      }
      return {
        left:rect.left+minX/width*rect.width, top:rect.top+minY/height*rect.height,
        right:rect.left+(maxX+1)/width*rect.width, bottom:rect.top+(maxY+1)/height*rect.height
      };
    }""")
    check(bounds['right'] > bounds['left'] and bounds['bottom'] > bounds['top'], f'image bounds missing: {bounds}')
    page.locator('#desktopLoupeBtn').click()
    page.wait_for_timeout(100)

    initial = page.locator('#floatingLoupe').bounding_box()
    check(initial is not None, 'loupe missing before physical drag check')
    grab_x = initial['x'] + 17
    grab_y = initial['y'] + 23
    page.mouse.move(grab_x, grab_y)
    page.mouse.down()
    page.wait_for_timeout(30)
    pressed = page.locator('#floatingLoupe').bounding_box()
    check(pressed is not None and abs(pressed['x'] - initial['x']) <= 1 and abs(pressed['y'] - initial['y']) <= 1,
          f'loupe snapped when grabbed away from its center: {initial}/{pressed}')
    page.mouse.move(grab_x + 90, grab_y + 70, steps=5)
    moved = page.locator('#floatingLoupe').bounding_box()
    check(moved is not None and abs(moved['x'] - initial['x'] - 90) <= 1 and abs(moved['y'] - initial['y'] - 70) <= 1,
          f'loupe did not preserve its physical grab offset: {initial}/{moved}')
    check(abs((grab_x + 90) - moved['x'] - 17) <= 1 and abs((grab_y + 70) - moved['y'] - 23) <= 1,
          f'pointer moved to the loupe center instead of keeping the grab point: {moved}')
    page.mouse.up()

    mid_x = (bounds['left'] + bounds['right']) / 2
    mid_y = (bounds['top'] + bounds['bottom']) / 2
    targets = {
        'top-left': (bounds['left'], bounds['top'], 1, 1),
        'top': (mid_x, bounds['top'], 1, 1),
        'top-right': (bounds['right'], bounds['top'], -1, 1),
        'left': (bounds['left'], mid_y, 1, 1),
        'right': (bounds['right'], mid_y, -1, 1),
        'bottom-left': (bounds['left'], bounds['bottom'], 1, -1),
        'bottom': (mid_x, bounds['bottom'], 1, -1),
        'bottom-right': (bounds['right'], bounds['bottom'], -1, -1),
    }
    results = {}
    for name, (target_x, target_y, interior_x, interior_y) in targets.items():
        box = page.locator('#floatingLoupe').bounding_box()
        check(box is not None, f'loupe missing at {name}')
        page.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
        page.mouse.down()
        page.mouse.move(target_x, target_y, steps=5)
        page.mouse.up()
        page.wait_for_timeout(40)
        result = page.evaluate("""({x,y,interiorX,interiorY}) => {
          const editor=document.querySelector('#editorCanvas');
          const er=editor.getBoundingClientRect();
          const screenOffset=18/3;
          const ex=Math.max(0,Math.min(editor.width-1,Math.floor((x-er.left+interiorX*screenOffset)/er.width*editor.width)));
          const ey=Math.max(0,Math.min(editor.height-1,Math.floor((y-er.top+interiorY*screenOffset)/er.height*editor.height)));
          const expected=[...editor.getContext('2d').getImageData(ex,ey,1,1).data.slice(0,3)];
          const lens=document.querySelector('#floatingLoupeCanvas');
          const lx=Math.floor(lens.width/2+interiorX*18),ly=Math.floor(lens.height/2+interiorY*18);
          const actual=[...lens.getContext('2d').getImageData(lx,ly,1,1).data.slice(0,3)];
          const context=lens.getContext('2d');
          const data=context.getImageData(0,0,lens.width,lens.height).data;
          let white=0;
          const columns=new Array(lens.width).fill(0),rows=new Array(lens.height).fill(0);
          for(let i=0;i<data.length;i+=4) if(data[i]>245&&data[i+1]>245&&data[i+2]>245) white++;
          for(let py=0;py<lens.height;py++) for(let px=0;px<lens.width;px++){
            const i=(py*lens.width+px)*4,r=data[i],g=data[i+1],b=data[i+2];
            if(r>=30&&r<=75&&g>=105&&g<=165&&b>=200){ columns[px]++; rows[py]++; }
          }
          const columnMax=Math.max(...columns),rowMax=Math.max(...rows);
          const centerX=Math.floor(lens.width/2),centerY=Math.floor(lens.height/2);
          let markerPixels=0;
          for(let py=centerY-3;py<=centerY+3;py++) for(let px=centerX-3;px<=centerX+3;px++){
            const i=(py*lens.width+px)*4;
            if(data[i]===29&&data[i+1]===78&&data[i+2]===216) markerPixels++;
          }
          const centerIndex=(centerY*lens.width+centerX)*4;
          const centerMarker=data[centerIndex]===29&&data[centerIndex+1]===78&&data[centerIndex+2]===216;
          const windowRect=document.querySelector('#floatingLoupe').getBoundingClientRect();
          const stageRect=document.querySelector('#stageWrap').getBoundingClientRect();
          return {expected,actual,difference:expected.reduce((sum,value,index)=>sum+Math.abs(value-actual[index]),0),whiteRatio:white/(data.length/4),verticalGuide:{index:columns.indexOf(columnMax),max:columnMax},horizontalGuide:{index:rows.indexOf(rowMax),max:rowMax},markerPixels,centerMarker,lensSize:{width:lens.width,height:lens.height},windowRect:{left:windowRect.left,top:windowRect.top,right:windowRect.right,bottom:windowRect.bottom},stageRect:{left:stageRect.left,top:stageRect.top,right:stageRect.right,bottom:stageRect.bottom}};
        }""", {'x': target_x, 'y': target_y, 'interiorX': interior_x, 'interiorY': interior_y})
        check(result['difference'] < 70, f'loupe center did not sample the pointer at {name}: {result}')
        check(result['centerMarker'] and result['markerPixels'] == 1,
              f'loupe center marker must be exactly one pixel at {name}: {result}')
        check(result['windowRect']['left'] >= result['stageRect']['left'] + 7 and result['windowRect']['right'] <= result['stageRect']['right'] - 7, f'loupe window escaped horizontally at {name}: {result}')
        check(result['windowRect']['top'] >= result['stageRect']['top'] + 7 and result['windowRect']['bottom'] <= result['stageRect']['bottom'] - 7, f'loupe window escaped vertically at {name}: {result}')
        results[name] = result

    page.screenshot(path=str(SCREENSHOT), full_page=True)
    browser.close()

check("c.lineWidth = Math.max(1,dpr);" in HTML, 'loupe crosshair must use a one-CSS-pixel stroke')
check("const marker = Math.max(1,dpr);" in HTML, 'loupe center marker must be one CSS pixel')

print('browser_loupe_anchor_edge_check ok')
