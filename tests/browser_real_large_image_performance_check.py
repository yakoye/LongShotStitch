#!/usr/bin/env python3
"""Manual benchmark using the user's real high-resolution photo set."""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
IMAGE_DIR = Path(r'C:\Users\color\Pictures\测试大图')
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ALL_IMAGES = '--all' in sys.argv
MOBILE = '--mobile' in sys.argv
REPORT_SUFFIX = ('-all' if ALL_IMAGES else '') + ('-mobile' if MOBILE else '')
REPORT = ARTIFACT_DIR / f'real-large-image-performance{REPORT_SUFFIX}.json'


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def percentile(values: list[float], ratio: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((len(ordered) - 1) * ratio)))
    return ordered[index]


def start_probe(page: Page) -> None:
    page.evaluate("""() => {
      window.__largeImageProbe = {frames: [], longTasks: []};
      let last = performance.now();
      const frame = now => {
        window.__largeImageProbe.frames.push({at: now, gap: now - last});
        if(window.__largeImageProbe.frames.length > 12000) window.__largeImageProbe.frames.shift();
        last = now;
        requestAnimationFrame(frame);
      };
      requestAnimationFrame(frame);
      if('PerformanceObserver' in window){
        try{
          new PerformanceObserver(list => {
            for(const entry of list.getEntries()){
              window.__largeImageProbe.longTasks.push({at: entry.startTime, duration: entry.duration});
            }
          }).observe({entryTypes:['longtask']});
        }catch(error){}
      }
    }""")


def begin_action(page: Page) -> float:
    return page.evaluate('performance.now()')


def action_stats(page: Page, start: float, settle_ms: int = 220) -> dict[str, float | int]:
    page.wait_for_timeout(settle_ms)
    end = page.evaluate('performance.now()')
    raw = page.evaluate(
        """({start,end}) => ({
          frames: window.__largeImageProbe.frames.filter(value => value.at >= start && value.at <= end).map(value => value.gap),
          longTasks: window.__largeImageProbe.longTasks.filter(value => value.at >= start && value.at <= end).map(value => value.duration)
        })""",
        {'start': start, 'end': end},
    )
    frames = [float(value) for value in raw['frames'] if value < 1000]
    tasks = [float(value) for value in raw['longTasks']]
    return {
        'duration_ms': round(end - start, 1),
        'frame_count': len(frames),
        'frame_gap_median_ms': round(statistics.median(frames), 1) if frames else 0,
        'frame_gap_p95_ms': round(percentile(frames, .95), 1),
        'frame_gap_max_ms': round(max(frames), 1) if frames else 0,
        'long_task_count': len(tasks),
        'long_task_total_ms': round(sum(tasks), 1),
        'long_task_max_ms': round(max(tasks), 1) if tasks else 0,
    }


def drag(page: Page, start_x: float, start_y: float, end_x: float, end_y: float, steps: int = 36) -> None:
    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(end_x, end_y, steps=steps)
    page.mouse.up()


def unique_images() -> list[Path]:
    if not IMAGE_DIR.is_dir():
        return []
    images = sorted(IMAGE_DIR.glob('*.jpg'))
    if ALL_IMAGES:
        return images
    return images[:9]


images = unique_images()
if not images:
    print(f'browser_real_large_image_performance_check skipped: {IMAGE_DIR} is missing')
    raise SystemExit(0)
check(len(images) >= 9 if ALL_IMAGES else len(images) == 9,
      f'expected {"at least 9" if ALL_IMAGES else "9 baseline"} large images, found {len(images)}')
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

with sync_playwright() as playwright:
    browser = launch_chromium(playwright, [
        '--no-sandbox',
        '--disable-dev-shm-usage',
        '--enable-precise-memory-info',
    ])
    viewport = {'width': 390, 'height': 844} if MOBILE else {'width': 1440, 'height': 900}
    context = browser.new_context(viewport=viewport, device_scale_factor=1)
    page = context.new_page()
    page.set_content((ROOT / 'LongShotStitch.html').read_text(encoding='utf-8'), wait_until='load')
    start_probe(page)

    load_started = time.perf_counter()
    page.locator('#fileInput').set_input_files([str(path) for path in images])
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length >= 1", timeout=120_000)
    first_editable_seconds = time.perf_counter() - load_started
    page.wait_for_function(
        "expected => document.querySelectorAll('[data-select-image]').length === expected",
        arg=len(images),
        timeout=240_000,
    )
    load_seconds = time.perf_counter() - load_started

    proxy_started = time.perf_counter()
    page.wait_for_function("""() => [...document.querySelectorAll('[data-select-image]')].every(item =>
      item.dataset.proxyStatus === 'ready' || item.dataset.proxyStatus === 'none' || /预览/.test(item.innerText)
    )""", timeout=120_000)
    proxy_seconds = time.perf_counter() - proxy_started
    page.wait_for_timeout(300)

    stage = page.locator('#stageWrap').bounding_box()
    check(stage is not None, 'stage is missing')
    cx = stage['x'] + stage['width'] / 2
    cy = stage['y'] + stage['height'] / 2

    start = begin_action(page)
    drag(page, cx + 160, cy - 120, cx + 160, cy + 180)
    pan = action_stats(page, start)

    start = begin_action(page)
    page.evaluate("""() => {
      const stage = document.querySelector('#stage');
      for(let index=0; index<8; index++) stage.dispatchEvent(new WheelEvent('wheel', {
        deltaY:-100, ctrlKey:true, clientX:760, clientY:430, bubbles:true, cancelable:true
      }));
      for(let index=0; index<8; index++) stage.dispatchEvent(new WheelEvent('wheel', {
        deltaY:100, ctrlKey:true, clientX:760, clientY:430, bubbles:true, cancelable:true
      }));
    }""")
    zoom = action_stats(page, start, 500)

    page.evaluate("document.querySelector('.mode-btn[data-mode=\"divider\"]')?.click()")
    page.wait_for_timeout(180)
    start = begin_action(page)
    drag(page, cx + 180, cy, cx + 180, cy + 150)
    divider = action_stats(page, start)

    page.evaluate("document.querySelector('.mode-btn[data-mode=\"seam\"]')?.click()")
    page.evaluate("document.querySelector('#fitBtn')?.click()")
    page.wait_for_timeout(180)
    seam_y = stage['y'] + stage['height'] * .38
    page.mouse.click(cx, seam_y)
    page.wait_for_timeout(120)
    start = begin_action(page)
    drag(page, cx + 220, seam_y - 48, cx + 220, seam_y + 54)
    seam = action_stats(page, start)

    page.evaluate("document.querySelector('#horizontalBtn')?.click()")
    page.evaluate("document.querySelector('#fitBtn')?.click()")
    page.wait_for_timeout(180)
    start = begin_action(page)
    drag(page, cx + 120, cy, cx - 180, cy)
    horizontal_pan = action_stats(page, start)

    page.evaluate("document.querySelector('.mode-btn[data-mode=\"divider\"]')?.click()")
    page.wait_for_timeout(180)
    start = begin_action(page)
    drag(page, cx, cy + 110, cx + 150, cy + 110)
    horizontal_divider = action_stats(page, start)

    page.evaluate("document.querySelector('#verticalBtn')?.click()")
    page.evaluate("document.querySelector('#fitBtn')?.click()")
    page.evaluate("document.querySelector('.mode-btn[data-mode=\"tools\"]')?.click()")
    page.wait_for_timeout(180)

    page.evaluate("document.querySelector('[data-tool-group=\"hand\"]')?.click()")
    start = begin_action(page)
    drag(page, cx + 120, cy - 80, cx + 120, cy + 150)
    annotation_hand_pan = action_stats(page, start)

    page.evaluate("document.querySelector('[data-tool-group=\"pen\"]')?.click()")
    start = begin_action(page)
    drag(page, cx - 130, cy - 60, cx + 130, cy + 70)
    annotation_pen = action_stats(page, start)

    page.evaluate("document.querySelector('[data-tool-group=\"marquee\"]')?.click()")
    start = begin_action(page)
    drag(page, cx - 70, cy - 45, cx + 70, cy + 45)
    annotation_marquee = action_stats(page, start, 500)

    memory = page.evaluate("""() => performance.memory ? {
      used_mb: Math.round(performance.memory.usedJSHeapSize / 1048576),
      total_mb: Math.round(performance.memory.totalJSHeapSize / 1048576)
    } : null""")
    visible_text = page.locator('body').inner_text()
    report = {
        'image_count': len(images),
        'viewport': 'mobile' if MOBILE else 'desktop',
        'compressed_input_mb': round(sum(path.stat().st_size for path in images) / 1048576, 1),
        'first_image_editable_seconds': round(first_editable_seconds, 2),
        'load_until_editable_seconds': round(load_seconds, 2),
        'background_preview_seconds_after_editable': round(proxy_seconds, 2),
        'pan': pan,
        'zoom_round_trip': zoom,
        'divider_drag': divider,
        'seam_drag': seam,
        'horizontal_pan': horizontal_pan,
        'horizontal_divider_drag': horizontal_divider,
        'annotation_hand_pan': annotation_hand_pan,
        'annotation_pen_draw': annotation_pen,
        'annotation_marquee_extract': annotation_marquee,
        'memory': memory,
        'preprocessing_message_visible': '优化预览中' in visible_text or '优化中' in visible_text or '排队' in visible_text,
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    screenshot_name = f'real-large-image-performance{REPORT_SUFFIX}.png'
    page.screenshot(path=str(ARTIFACT_DIR / screenshot_name), full_page=True)
    browser.close()

print(json.dumps(report, ensure_ascii=False, indent=2))
print('browser_real_large_image_performance_check ok')
