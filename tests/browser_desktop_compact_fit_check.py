#!/usr/bin/env python3
"""Desktop regression for compact annotation properties and comfortable long-image fit."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import Page, sync_playwright

from browser_runtime import launch_chromium


ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
HTML = (ROOT / 'LongShotStitch.html').read_text(encoding='utf-8')
SAMPLE = ARTIFACT_DIR / 'desktop-comfort-long.png'

image = Image.new('RGB', (900, 5000), '#e8f4ed')
draw = ImageDraw.Draw(image)
for y in range(0, 5000, 100):
    draw.line((0, y, 900, y), fill='#3f6852', width=2)
    draw.text((28, y + 18), f'LONG IMAGE {y // 100 + 1:02d}', fill='#19392a')
for x in range(0, 901, 150):
    draw.line((x, 0, x, 5000), fill='#91b5a0', width=1)
image.save(SAMPLE)


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def visible_canvas_bounds(page: Page) -> dict[str, float]:
    return page.evaluate("""() => {
      const canvas=document.querySelector('#editorCanvas');
      const rect=canvas.getBoundingClientRect();
      const {width,height}=canvas;
      const data=canvas.getContext('2d').getImageData(0,0,width,height).data;
      const cols=new Array(width).fill(0),rows=new Array(height).fill(0);
      for(let y=0;y<height;y++) for(let x=0;x<width;x++){
        if(data[(y*width+x)*4+3] > 8){ cols[x]++; rows[y]++; }
      }
      const xs=cols.map((count,index)=>count>80?index:-1).filter(index=>index>=0);
      const ys=rows.map((count,index)=>count>80?index:-1).filter(index=>index>=0);
      return {
        left:rect.left+Math.min(...xs)/width*rect.width,
        right:rect.left+(Math.max(...xs)+1)/width*rect.width,
        top:rect.top+Math.min(...ys)/height*rect.height,
        bottom:rect.top+(Math.max(...ys)+1)/height*rect.height
      };
    }""")


def assert_compact_tool_sections(page: Page) -> None:
    page.locator('[data-mode="tools"]').click()
    groups = ['marquee', 'shape', 'pen', 'arrow', 'text', 'badge', 'mosaic', 'eraser', 'watermark']
    for group in groups:
        page.locator(f'#toolDock [data-tool-group="{group}"]').click()
        sections = page.locator('#toolPopover .pop-section')
        check(sections.count() >= 2, f'{group} property sections are missing')
        metrics = sections.evaluate_all("""nodes => {
          const rects=nodes.map(node=>node.getBoundingClientRect());
          const styles=nodes.map(node=>getComputedStyle(node));
          return {
            maxGap:Math.max(0,...rects.slice(1).map((rect,index)=>rect.top-rects[index].bottom)),
            maxMargin:Math.max(...styles.map(style=>parseFloat(style.marginTop)+parseFloat(style.marginBottom))),
            maxPadding:Math.max(...styles.map(style=>parseFloat(style.paddingTop)+parseFloat(style.paddingBottom))),
            totalHeight:rects.at(-1).bottom-rects[0].top
          };
        }""")
        check(metrics['maxGap'] <= 1, f'{group} still has excessive gaps: {metrics}')
        check(metrics['maxMargin'] == 0, f'{group} still inherits vertical section margins: {metrics}')
        check(metrics['maxPadding'] <= 2, f'{group} section padding is too tall: {metrics}')
        check(metrics['totalHeight'] <= sections.count() * 32 + 2, f'{group} property panel is not compact: {metrics}')


with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    context = browser.new_context(viewport={'width': 1440, 'height': 900})
    page = context.new_page()
    page.set_content(HTML, wait_until='load')
    page.locator('#fileInput').set_input_files(str(SAMPLE))
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 1", timeout=10000)
    page.wait_for_timeout(260)

    stage = page.locator('#stageWrap').bounding_box()
    check(stage is not None, 'desktop stage is missing')
    bounds = visible_canvas_bounds(page)
    fit_width = stage['width'] - 144
    expected_width = min(max(fit_width * 0.62, min(360, fit_width)), min(760, fit_width))
    rendered_width = bounds['right'] - bounds['left']
    check(abs(rendered_width - expected_width) <= 3,
          f'long image did not use comfortable desktop width: {rendered_width}/{expected_width}/{bounds}')
    check(abs(bounds['top'] - (stage['y'] + 72)) <= 3,
          f'long image should start at the padded viewport top: {bounds}/{stage}')
    check(page.locator('#miniMap').is_visible(), 'long-image navigator should stay visible')

    assert_compact_tool_sections(page)
    page.screenshot(path=str(ARTIFACT_DIR / 'desktop-compact-properties-long-fit.png'), full_page=True)
    browser.close()

print('browser_desktop_compact_fit_check ok')
