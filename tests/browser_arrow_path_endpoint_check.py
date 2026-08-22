#!/usr/bin/env python3
"""Arrow reversal and endpoint-only pen/highlighter selection regression."""
from __future__ import annotations

import json
from collections import deque
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import Page, sync_playwright

from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE = ARTIFACT_DIR / 'arrow-path-endpoint-base.png'
HTML = (ROOT / 'LongShotStitch.html').read_text(encoding='utf-8')

image = Image.new('RGB', (1000, 700), '#fafafa')
draw = ImageDraw.Draw(image)
for y in range(40, 680, 40):
    draw.line((25, y, 975, y), fill='#d7dce3', width=2)
image.save(SAMPLE)


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def boot(page: Page) -> tuple[dict[str, float], tuple[float, float]]:
    page.set_content(HTML, wait_until='load')
    page.locator('#fileInput').set_input_files(str(SAMPLE))
    page.wait_for_function("document.querySelector('#dropHint').style.display === 'none'", timeout=10000)
    page.locator('.mode-btn[data-mode="tools"]').click()
    page.wait_for_timeout(150)
    stage = page.locator('#stageWrap').bounding_box()
    check(stage is not None, 'stage missing')
    return stage, (stage['x'] + stage['width'] * .52, stage['y'] + stage['height'] * .52)


def drag(page: Page, start: tuple[float, float], end: tuple[float, float], bend: float = 0) -> None:
    page.mouse.move(*start)
    page.mouse.down()
    for index in range(1, 9):
        ratio = index / 8
        page.mouse.move(start[0] + (end[0]-start[0])*ratio, start[1] + (end[1]-start[1])*ratio + bend * (1-abs(ratio*2-1)))
    page.mouse.up()
    page.wait_for_timeout(120)


def save_project(page: Page, name: str) -> dict:
    page.locator('#fileMenuBtn').click()
    with page.expect_download(timeout=5000) as info:
        page.locator('[data-mobile-file="saveProject"]').click()
    path = ARTIFACT_DIR / name
    info.value.save_as(path)
    return json.loads(path.read_text(encoding='utf-8'))


def blue_components(page: Page) -> list[dict[str, float]]:
    canvas = page.locator('#editorCanvas')
    box = canvas.bounding_box()
    check(box is not None, 'canvas missing')
    image = Image.open(BytesIO(canvas.screenshot())).convert('RGB')
    width, height = image.size
    pixels = image.load()
    mask = bytearray(width * height)
    for y in range(height):
        for x in range(width):
            r, g, b = pixels[x, y]
            if b > 210 and 55 < g < 175 and r < 110:
                mask[y * width + x] = 1
    components = []
    for y in range(height):
        for x in range(width):
            offset = y * width + x
            if not mask[offset]:
                continue
            mask[offset] = 0
            queue = deque([(x, y)])
            points = []
            while queue:
                px, py = queue.popleft()
                points.append((px, py))
                for nx, ny in ((px-1, py-1), (px, py-1), (px+1, py-1), (px-1, py), (px+1, py), (px-1, py+1), (px, py+1), (px+1, py+1)):
                    if 0 <= nx < width and 0 <= ny < height and mask[ny * width + nx]:
                        mask[ny * width + nx] = 0
                        queue.append((nx, ny))
            if len(points) >= 5:
                components.append({
                    'size': len(points),
                    'x': box['x'] + sum(point[0] for point in points) / len(points),
                    'y': box['y'] + sum(point[1] for point in points) / len(points),
                })
    merged: list[dict[str, float]] = []
    for component in components:
        nearby = next((item for item in merged if (item['x']-component['x'])**2 + (item['y']-component['y'])**2 < 14**2), None)
        if nearby is None:
            merged.append(component)
            continue
        total = nearby['size'] + component['size']
        nearby['x'] = (nearby['x'] * nearby['size'] + component['x'] * component['size']) / total
        nearby['y'] = (nearby['y'] * nearby['size'] + component['y'] * component['size']) / total
        nearby['size'] = total
    return merged


with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    context = browser.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1, accept_downloads=True)
    page = context.new_page()

    # Pen: exactly two endpoint handles, and moving one endpoint changes no middle points.
    _, center = boot(page)
    start = (center[0] - 150, center[1] - 60)
    end = (center[0] + 155, center[1] + 75)
    page.locator('#toolDock [data-tool-group="pen"]').click()
    drag(page, start, end, 45)
    before_pen = save_project(page, 'path-endpoints-before.json')
    page.locator('#toolDock [data-tool-group="select"]').click()
    page.mouse.click(center[0], center[1] + 52)
    page.wait_for_timeout(100)
    components = blue_components(page)
    check(len(components) == 2, f'pen selection must show only two endpoint handles: {components}')
    first = components[0]
    drag(page, (first['x'], first['y']), (first['x'] - 35, first['y'] + 25))
    after_pen = save_project(page, 'path-endpoints-after.json')
    old_points = next(item for item in before_pen['annotations'] if item['type'] == 'pen')['points']
    new_points = next(item for item in after_pen['annotations'] if item['type'] == 'pen')['points']
    check(old_points[1:-1] == new_points[1:-1], 'dragging a pen endpoint changed middle trajectory points')
    changed_ends = int(old_points[0] != new_points[0]) + int(old_points[-1] != new_points[-1])
    check(changed_ends == 1, f'pen endpoint drag must change exactly one end: {old_points} -> {new_points}')

    # Highlighter uses the same endpoint-only selection, without an eight-way frame.
    _, center = boot(page)
    start = (center[0] - 140, center[1] - 45)
    end = (center[0] + 145, center[1] + 65)
    page.locator('#toolDock [data-tool-group="pen"]').click()
    page.locator('[data-tool-setting="penKind"][data-value="highlight"]').click()
    drag(page, start, end, -35)
    page.locator('#toolDock [data-tool-group="select"]').click()
    page.mouse.click(center[0], center[1] - 25)
    page.wait_for_timeout(100)
    components = blue_components(page)
    check(len(components) == 2, f'highlighter selection must show only two endpoint handles: {components}')

    # A selected single arrow exposes one standard reverse command and swaps geometry exactly.
    _, center = boot(page)
    start = (center[0] - 135, center[1] - 80)
    end = (center[0] + 150, center[1] + 90)
    page.locator('#toolDock [data-tool-group="arrow"]').click()
    drag(page, start, end)
    before_arrow = save_project(page, 'arrow-reverse-before.json')
    page.locator('#toolDock [data-tool-group="select"]').click()
    page.mouse.click(center[0], center[1])
    page.wait_for_timeout(100)
    reverse = page.locator('[data-reverse-arrow]')
    check(reverse.count() == 1 and reverse.is_visible(), 'selected arrow reverse command is missing')
    reverse.click()
    page.wait_for_timeout(100)
    after_arrow = save_project(page, 'arrow-reverse-after.json')
    old = next(item for item in before_arrow['annotations'] if item['type'] == 'arrow')
    new = next(item for item in after_arrow['annotations'] if item['type'] == 'arrow')
    check(new['x'] == old['x'] + old['w'] and new['y'] == old['y'] + old['h'], f'arrow start did not move to the old end: {old} -> {new}')
    check(new['w'] == -old['w'] and new['h'] == -old['h'], f'arrow vector was not reversed: {old} -> {new}')
    page.locator('#undoBtn').click()
    page.wait_for_timeout(80)
    undone_project = save_project(page, 'arrow-reverse-undone.json')
    undone = next(item for item in undone_project['annotations'] if item['type'] == 'arrow')
    check(all(undone[key] == old[key] for key in ('x', 'y', 'w', 'h')), f'arrow reverse was not restored by one undo: {old} -> {undone}')
    page.locator('#redoBtn').click()
    page.wait_for_timeout(80)
    redone_project = save_project(page, 'arrow-reverse-redone.json')
    redone = next(item for item in redone_project['annotations'] if item['type'] == 'arrow')
    check(all(redone[key] == new[key] for key in ('x', 'y', 'w', 'h')), f'arrow reverse was not restored by one redo: {new} -> {redone}')

    page.screenshot(path=str(ARTIFACT_DIR / 'arrow-path-endpoints.png'), full_page=True)
    browser.close()

print('browser_arrow_path_endpoint_check ok')
