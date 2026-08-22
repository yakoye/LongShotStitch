#!/usr/bin/env python3
"""Browser regression for the global draggable canvas loupe."""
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
SAMPLES: list[Path] = []
FINE_SAMPLE = ARTIFACT_DIR / 'loupe-fine-detail.png'

for index, color in enumerate(('#fff4d6', '#e6f2ff'), start=1):
    path = ARTIFACT_DIR / f'loupe-table-{index}.png'
    image = Image.new('RGB', (900, 520), color)
    draw = ImageDraw.Draw(image)
    for x in range(30, 871, 70):
        draw.line((x, 0, x, 520), fill='#334155', width=2)
    for y in range(20, 521, 42):
        draw.line((0, y, 900, y), fill='#64748b', width=2)
    draw.text((45, 35), f'LOUPE TABLE {index}', fill='#111827')
    image.save(path)
    SAMPLES.append(path)

fine = Image.new('RGB', (1200, 6000), '#f8fafc')
fine_draw = ImageDraw.Draw(fine)
for y in range(2910, 3090):
    for x in range(510, 690):
        value = '#111827' if (x + y) % 2 == 0 else '#f8fafc'
        fine_draw.point((x, y), fill=value)
fine.save(FINE_SAMPLE)


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def boot(page: Page) -> dict[str, float]:
    page.set_content(HTML, wait_until='load')
    page.locator('#fileInput').set_input_files([str(path) for path in SAMPLES])
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 2", timeout=10000)
    page.wait_for_timeout(250)
    stage = page.locator('#stageWrap').bounding_box()
    check(stage is not None, 'stage is missing')
    return stage


def save_project(page: Page, name: str) -> dict:
    page.locator('#fileMenuBtn').click()
    with page.expect_download(timeout=5000) as info:
        page.locator('[data-mobile-file="saveProject"]').click()
    target = ARTIFACT_DIR / name
    info.value.save_as(target)
    return json.loads(target.read_text(encoding='utf-8'))


def assert_compact_loupe(page: Page) -> dict[str, float]:
    loupe = page.locator('#floatingLoupe')
    check(loupe.is_visible(), 'global loupe is not visible')
    box = loupe.bounding_box()
    check(box is not None, 'global loupe has no bounds')
    check(abs(box['width'] - 100) <= 1 and abs(box['height'] - 100) <= 1, f'loupe is not 100px square: {box}')
    return box


def assert_loupe_axis_alignment(page: Page, axis: str) -> None:
    metrics = page.evaluate(
        """axis => {
          const editor=document.querySelector('#editorCanvas');
          const lens=document.querySelector('#floatingLoupeCanvas');
          const editorRect=editor.getBoundingClientRect();
          const lensRect=lens.getBoundingClientRect();
          const scan=(canvas,kind,axis)=>{
            const {width,height}=canvas;
            const data=canvas.getContext('2d').getImageData(0,0,width,height).data;
            const counts=new Array(axis==='row'?height:width).fill(0);
            for(let y=0;y<height;y++) for(let x=0;x<width;x++){
              const i=(y*width+x)*4,r=data[i],g=data[i+1],b=data[i+2];
              const match=kind==='gold' ? r>210&&g>120&&g<215&&b<110 : b>r+80&&b>g+40;
              if(match) counts[axis==='row'?y:x]++;
            }
            const max=Math.max(...counts);
            return {index:counts.indexOf(max),max,size:axis==='row'?height:width};
          };
          const scanAxis=axis==='y'?'row':'col';
          const outer=scan(editor,'gold',scanAxis);
          const inner=scan(lens,'blue',scanAxis);
          const outerPos=(axis==='y'?editorRect.top:editorRect.left)+outer.index/outer.size*(axis==='y'?editorRect.height:editorRect.width);
          const innerPos=(axis==='y'?lensRect.top:lensRect.left)+inner.index/inner.size*(axis==='y'?lensRect.height:lensRect.width);
          return {outer,inner,outerPos,innerPos,difference:Math.abs(outerPos-innerPos)};
        }""",
        axis,
    )
    check(metrics['outer']['max'] > 20 and metrics['inner']['max'] >= 1, f'loupe seam guides were not found: {metrics}')
    check(metrics['difference'] <= 2.0, f'loupe seam is not aligned with the outside seam: {metrics}')


def move_loupe_across_seam(page: Page, axis: str, center_offset: float = 0) -> None:
    seam_position = page.evaluate(
        """axis => {
          const canvas=document.querySelector('#editorCanvas');
          const rect=canvas.getBoundingClientRect();
          const {width,height}=canvas;
          const data=canvas.getContext('2d').getImageData(0,0,width,height).data;
          const counts=new Array(axis==='y'?height:width).fill(0);
          for(let y=0;y<height;y++) for(let x=0;x<width;x++){
            const i=(y*width+x)*4,r=data[i],g=data[i+1],b=data[i+2];
            if(r>210&&g>120&&g<215&&b<110) counts[axis==='y'?y:x]++;
          }
          const index=counts.indexOf(Math.max(...counts));
          return (axis==='y'?rect.top:rect.left)+index/(axis==='y'?height:width)*(axis==='y'?rect.height:rect.width);
        }""",
        axis,
    )
    box = page.locator('#floatingLoupe').bounding_box()
    check(box is not None, 'loupe is missing before seam placement')
    start_x = box['x'] + box['width'] / 2
    start_y = box['y'] + box['height'] / 2
    target_x = seam_position + center_offset if axis == 'x' else start_x
    target_y = seam_position + center_offset if axis == 'y' else start_y
    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(target_x, target_y, steps=8)
    page.mouse.up()
    page.wait_for_timeout(100)


def assert_loupe_content_meets_at_guide(page: Page, axis: str) -> None:
    metrics = page.evaluate(
        """axis => {
          const canvas=document.querySelector('#floatingLoupeCanvas');
          const editor=document.querySelector('#editorCanvas');
          const lensRect=canvas.getBoundingClientRect(),editorRect=editor.getBoundingClientRect();
          const {width,height}=canvas;
          const data=canvas.getContext('2d').getImageData(0,0,width,height).data;
          const lineScores=[];
          const span=axis==='y'?height:width;
          const cross=axis==='y'?width:height;
          for(let line=0;line<span;line++){
            let blue=0;
            for(let p=0;p<cross;p++){
              const x=axis==='y'?p:line,y=axis==='y'?line:p;
              const i=(y*width+x)*4,r=data[i],g=data[i+1],b=data[i+2];
              if(b>r+80&&b>g+40) blue++;
            }
            lineScores.push(blue);
          }
          const guide=lineScores.indexOf(Math.max(...lineScores));
          const pixel=(source,x,y)=>[...source.getContext('2d').getImageData(Math.max(0,Math.min(source.width-1,Math.round(x))),Math.max(0,Math.min(source.height-1,Math.round(y))),1,1).data.slice(0,3)];
          const compare=offset=>{
            const lensX=width/2+(axis==='y'?18:offset);
            const lensY=height/2+(axis==='y'?offset:18);
            const screenX=lensRect.left+lensRect.width/2+(lensX-width/2)/3/width*lensRect.width;
            const screenY=lensRect.top+lensRect.height/2+(lensY-height/2)/3/height*lensRect.height;
            const editorX=(screenX-editorRect.left)/editorRect.width*editor.width;
            const editorY=(screenY-editorRect.top)/editorRect.height*editor.height;
            const actual=pixel(canvas,lensX,lensY),expected=pixel(editor,editorX,editorY);
            return {actual,expected,difference:actual.reduce((sum,value,index)=>sum+Math.abs(value-expected[index]),0)};
          };
          return {guide,blue:lineScores[guide],before:compare(-18),after:compare(18)};
        }""",
        axis,
    )
    check(metrics['blue'] >= 1, f'loupe guide is missing: {metrics}')
    check(metrics['before']['difference'] < 70 and metrics['after']['difference'] < 70,
          f'final canvas content does not meet at the centered loupe crosshair: {metrics}')


def assert_direct_canvas_loupe(page: Page) -> None:
    page.set_content(HTML, wait_until='load')
    page.locator('#fileInput').set_input_files(str(FINE_SAMPLE))
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 1", timeout=10000)
    page.wait_for_timeout(260)
    mini_map = page.locator('#miniMapCanvas')
    check(mini_map.is_visible(), 'long-image navigator is not visible')
    mini_box = mini_map.bounding_box()
    check(mini_box is not None, 'long-image navigator has no bounds')
    page.mouse.click(mini_box['x'] + mini_box['width'] / 2, mini_box['y'] + mini_box['height'] / 2)
    page.wait_for_timeout(120)
    page.locator('#desktopLoupeBtn').click()
    page.wait_for_timeout(140)
    detail = page.evaluate("""() => {
      const lens=document.querySelector('#floatingLoupeCanvas');
      const editor=document.querySelector('#editorCanvas');
      const lr=lens.getBoundingClientRect(),er=editor.getBoundingClientRect();
      const pixel=(source,x,y)=>[...source.getContext('2d').getImageData(Math.max(0,Math.min(source.width-1,Math.round(x))),Math.max(0,Math.min(source.height-1,Math.round(y))),1,1).data.slice(0,3)];
      const differences=[];
      for(const oy of [-27,-15,15,27]) for(const ox of [-27,-15,15,27]){
        const lx=lens.width/2+ox,ly=lens.height/2+oy;
        const sx=lr.left+lr.width/2+ox/3/lens.width*lr.width;
        const sy=lr.top+lr.height/2+oy/3/lens.height*lr.height;
        const expected=pixel(editor,(sx-er.left)/er.width*editor.width,(sy-er.top)/er.height*editor.height);
        const actual=pixel(lens,lx,ly);
        differences.push(actual.reduce((sum,value,index)=>sum+Math.abs(value-expected[index]),0));
      }
      return {width:lens.width,height:lens.height,maxDifference:Math.max(...differences),averageDifference:differences.reduce((a,b)=>a+b,0)/differences.length};
    }""")
    check(detail['maxDifference'] < 100 and detail['averageDifference'] < 30,
          f'loupe is not a direct 3x sample of the final editor canvas: {detail}')
    page.screenshot(path=str(ARTIFACT_DIR / 'global-loupe-direct-screen.png'), full_page=True)


with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    context = browser.new_context(viewport={'width': 1440, 'height': 900}, accept_downloads=True)
    page = context.new_page()
    stage = boot(page)

    page.locator('#desktopLoupeBtn').click()
    page.wait_for_timeout(120)
    before_box = assert_compact_loupe(page)
    lens_pixels = page.evaluate("""() => {
      const canvas=document.querySelector('#floatingLoupeCanvas');
      const data=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data;
      let blue=0;
      for(let i=0;i<data.length;i+=4){
        if(data[i+2] > data[i] + 80 && data[i+2] > data[i+1] + 40) blue++;
      }
      return {blue,closeExists:!!document.querySelector('#floatingLoupeClose')};
    }""")
    check(lens_pixels['blue'] >= 1, f'loupe did not show its one-pixel center marker: {lens_pixels}')
    check(not lens_pixels['closeExists'], 'loupe still contains an internal close button')
    move_loupe_across_seam(page, 'y')
    assert_loupe_axis_alignment(page, 'y')
    assert_loupe_content_meets_at_guide(page, 'y')
    before_project = save_project(page, 'loupe-before.json')
    page.screenshot(path=str(ARTIFACT_DIR / 'global-loupe-vertical.png'), full_page=True)

    page.mouse.move(before_box['x'] + 35, before_box['y'] + 55)
    page.mouse.down()
    page.mouse.move(before_box['x'] + 135, before_box['y'] + 115, steps=8)
    page.mouse.up()
    moved_box = assert_compact_loupe(page)
    check(moved_box['x'] > before_box['x'] + 70 and moved_box['y'] > before_box['y'] + 35,
          f'loupe did not move freely: {before_box} -> {moved_box}')
    after_project = save_project(page, 'loupe-after-move.json')
    check(after_project['seams'] == before_project['seams'], 'moving the loupe changed seam data')

    page.locator('#horizontalBtn').click()
    page.wait_for_timeout(220)
    assert_compact_loupe(page)
    move_loupe_across_seam(page, 'x')
    assert_loupe_axis_alignment(page, 'x')
    assert_loupe_content_meets_at_guide(page, 'x')
    page.screenshot(path=str(ARTIFACT_DIR / 'global-loupe-horizontal.png'), full_page=True)
    page.locator('#desktopLoupeBtn').click()
    check(not page.locator('#floatingLoupe').is_visible(), 'outside loupe toggle did not hide it')
    check(page.locator('#desktopLoupeBtn').get_attribute('aria-pressed') == 'false', 'loupe toggle stayed active after close')

    mobile = browser.new_context(viewport={'width': 390, 'height': 844}, accept_downloads=True, has_touch=True, is_mobile=True)
    mobile_page = mobile.new_page()
    stage = boot(mobile_page)
    mobile_page.locator('#mobileLoupeBtn').click()
    box = assert_compact_loupe(mobile_page)
    mobile_page.locator('#floatingLoupe').dispatch_event('pointerdown', {
        'pointerId': 7, 'pointerType': 'touch', 'clientX': box['x'] + 30, 'clientY': box['y'] + 50
    })
    mobile_page.locator('#floatingLoupe').dispatch_event('pointermove', {
        'pointerId': 7, 'pointerType': 'touch', 'clientX': stage['x'] + stage['width'] + 200, 'clientY': stage['y'] + stage['height'] + 200
    })
    mobile_page.locator('#floatingLoupe').dispatch_event('pointerup', {
        'pointerId': 7, 'pointerType': 'touch', 'clientX': stage['x'] + stage['width'] + 200, 'clientY': stage['y'] + stage['height'] + 200
    })
    box = assert_compact_loupe(mobile_page)
    check(abs(box['x'] + box['width'] / 2 - (stage['x'] + stage['width'])) <= 1,
          f'mobile loupe center did not reach the right edge: {box}/{stage}')
    check(abs(box['y'] + box['height'] / 2 - (stage['y'] + stage['height'])) <= 1,
          f'mobile loupe center did not reach the bottom edge: {box}/{stage}')
    check(box['x'] >= stage['x'] - box['width'] / 2 - 1 and
          box['x'] + box['width'] <= stage['x'] + stage['width'] + box['width'] / 2 + 1,
          f'mobile loupe moved more than half outside horizontally: {box}/{stage}')
    check(box['y'] >= stage['y'] - box['height'] / 2 - 1 and
          box['y'] + box['height'] <= stage['y'] + stage['height'] + box['height'] / 2 + 1,
          f'mobile loupe moved more than half outside vertically: {box}/{stage}')
    metrics = mobile_page.evaluate("""() => ({
      scrollWidth: document.documentElement.scrollWidth,
      clientWidth: document.documentElement.clientWidth,
      scrollHeight: document.documentElement.scrollHeight,
      clientHeight: document.documentElement.clientHeight
    })""")
    check(metrics['scrollWidth'] <= metrics['clientWidth'] and metrics['scrollHeight'] <= metrics['clientHeight'],
          f'mobile loupe caused page overflow: {metrics}')
    mobile_page.screenshot(path=str(ARTIFACT_DIR / 'global-loupe-mobile.png'), full_page=True)
    mobile.close()
    assert_direct_canvas_loupe(page)
    browser.close()

print('browser_seam_loupe_check ok')
