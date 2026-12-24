#!/usr/bin/env python3
"""Capture and validate every annotation tool's default property layout."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import Page, sync_playwright
from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE = ARTIFACT_DIR / 'annotation-layout-base.png'
DESKTOP_SHEET = ARTIFACT_DIR / 'annotation-layout-desktop.png'
MOBILE_SHEET = ARTIFACT_DIR / 'annotation-layout-mobile.png'
DESKTOP_SELECTED_SHEET = ARTIFACT_DIR / 'annotation-selected-layout-desktop.png'
MOBILE_SELECTED_SHEET = ARTIFACT_DIR / 'annotation-selected-layout-mobile.png'
HTML = (ROOT / 'LongShotStitch.html').read_text(encoding='utf-8')

TOOLS = [
    ('marquee', 'Marquee'),
    ('shape', 'Shape'),
    ('pen', 'Pen'),
    ('arrow', 'Arrow'),
    ('text', 'Text'),
    ('badge', 'Badge'),
    ('mosaic', 'Mosaic'),
    ('eraser', 'Eraser'),
    ('watermark', 'Watermark'),
]
SELECTED_TOOLS = [
    ('shape', 'Shape object'),
    ('pen', 'Pen object'),
    ('arrow', 'Arrow object'),
    ('text', 'Text object'),
    ('badge', 'Badge object'),
    ('mosaic', 'Mosaic object'),
    ('watermark', 'Watermark object'),
    ('marquee', 'Selection patch'),
]


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def make_sample() -> None:
    image = Image.new('RGB', (900, 640), '#f8fafc')
    draw = ImageDraw.Draw(image)
    for y in range(28, 620, 38):
        draw.line((30, y, 870, y), fill='#dbe3ec', width=2)
    draw.rectangle((55, 60, 845, 580), outline='#64748b', width=3)
    draw.text((88, 84), 'Annotation property layout audit', fill='#172033')
    image.save(SAMPLE)


def boot(page: Page, mobile: bool) -> None:
    page.set_content(HTML, wait_until='load')
    page.locator('#fileInput').set_input_files(str(SAMPLE))
    page.wait_for_function("document.querySelector('#dropHint').style.display === 'none'", timeout=10000)
    if mobile:
        page.locator('[data-mobile-section="annotate"]').click()
    else:
        page.locator('.mode-btn[data-mode="tools"]').click()
    page.wait_for_timeout(160)


def capture_tools(page: Page, mobile: bool) -> list[tuple[str, Image.Image]]:
    captures: list[tuple[str, Image.Image]] = []
    for group, label in TOOLS:
        selector = (
            f'#mobileAnnotationTools [data-tool-group="{group}"]'
            if mobile else f'#toolDock [data-tool-group="{group}"]'
        )
        page.locator(selector).click()
        page.wait_for_timeout(70)
        popover = page.locator('#toolPopover')
        if mobile and not popover.is_visible():
            page.locator(selector).click()
            page.wait_for_timeout(90)
        check(popover.is_visible(), f'{label}: property panel is hidden')
        box = popover.bounding_box()
        viewport = page.viewport_size
        check(box is not None and viewport is not None, f'{label}: missing bounds')
        check(box['x'] >= -1 and box['x'] + box['width'] <= viewport['width'] + 1, f'{label}: horizontal overflow {box}')
        check(box['y'] >= -1 and box['y'] + box['height'] <= viewport['height'] + 1, f'{label}: vertical overflow {box}')
        controls = popover.locator('button,input,select').evaluate_all(
            "els => els.map(el => ({w:el.getBoundingClientRect().width,h:el.getBoundingClientRect().height}))"
        )
        check(all(item['h'] <= (44 if mobile else 36) for item in controls if item['h']), f'{label}: oversized property control {controls}')
        captures.append((label, Image.open(BytesIO(popover.screenshot())).convert('RGB')))
    return captures


def drag(page: Page, x1: float, y1: float, x2: float, y2: float) -> None:
    page.mouse.move(x1, y1)
    page.mouse.down()
    page.mouse.move(x2, y2, steps=8)
    page.mouse.up()
    page.wait_for_timeout(220)


def selected_tool_capture(page: Page, mobile: bool, group: str, label: str) -> tuple[str, Image.Image]:
    boot(page, mobile)
    selector = (
        f'#mobileAnnotationTools [data-tool-group="{group}"]'
        if mobile else f'#toolDock [data-tool-group="{group}"]'
    )
    page.locator(selector).click()
    page.wait_for_timeout(80)
    stage = page.locator('#stageWrap').bounding_box()
    check(stage is not None, f'{label}: stage missing')
    x1, y1 = stage['x'] + stage['width'] * .32, stage['y'] + stage['height'] * .38
    x2, y2 = stage['x'] + stage['width'] * .66, stage['y'] + stage['height'] * .58
    target_x, target_y = (x1 + x2) / 2, (y1 + y2) / 2

    if group in {'shape', 'pen', 'arrow', 'mosaic', 'marquee'}:
        drag(page, x1, y1, x2, y2)
        if group == 'marquee':
            page.wait_for_timeout(500)
    elif group == 'text':
        page.mouse.click(target_x, target_y)
        editor = page.locator('#inlineTextEditor')
        editor.wait_for(state='visible', timeout=3000)
        editor_box = editor.bounding_box()
        check(editor_box is not None, f'{label}: text editor bounds missing')
        target_x = editor_box['x'] + editor_box['width'] / 2
        target_y = editor_box['y'] + editor_box['height'] / 2
        editor.fill('Text')
        editor.press('Control+Enter')
        page.wait_for_timeout(180)
    elif group == 'watermark':
        if mobile:
            page.locator(selector).click()
            page.wait_for_timeout(100)
    else:
        page.mouse.click(target_x, target_y)
        page.wait_for_timeout(180)

    select_points = [(target_x, target_y)]
    if group == 'badge':
        # Point tools use their insertion point as the top-left world coordinate.
        # Keep the screen-space probe inside the object even when fit-to-view has
        # reduced a long image to a small mobile zoom.
        select_points = [(target_x + offset, target_y + offset) for offset in (8, 6, 10)]
    elif group == 'watermark':
        select_points = [(target_x + x, target_y + y) for x, y in ((14, 5), (10, 4), (18, 6))]

    popover = page.locator('#toolPopover')
    if mobile and group != 'watermark':
        select_button = page.locator('#mobileAnnotationTools [data-tool-group="select"]')
        if not select_button.evaluate("el => el.classList.contains('active')"):
            select_button.click()
            page.wait_for_timeout(70)
        for select_x, select_y in select_points:
            for _ in range(2):
                if popover.is_visible():
                    break
                page.mouse.click(select_x, select_y)
                page.wait_for_timeout(100)
            if popover.is_visible():
                break
    check(popover.is_visible(), f'{label}: selected properties are hidden')
    box = popover.bounding_box()
    viewport = page.viewport_size
    check(box is not None and viewport is not None, f'{label}: selected bounds missing')
    check(box['x'] >= -1 and box['x'] + box['width'] <= viewport['width'] + 1, f'{label}: selected panel overflow')
    return label, Image.open(BytesIO(popover.screenshot())).convert('RGB')


def capture_selected_tools(page: Page, mobile: bool) -> list[tuple[str, Image.Image]]:
    return [selected_tool_capture(page, mobile, group, label) for group, label in SELECTED_TOOLS]


def contact_sheet(captures: list[tuple[str, Image.Image]], path: Path) -> None:
    padding = 16
    label_height = 24
    cell_width = max(image.width for _, image in captures) + padding * 2
    cell_height = max(image.height for _, image in captures) + label_height + padding * 2
    columns = 3
    rows = (len(captures) + columns - 1) // columns
    sheet = Image.new('RGB', (cell_width * columns, cell_height * rows), '#edf2f7')
    draw = ImageDraw.Draw(sheet)
    for index, (label, image) in enumerate(captures):
        col, row = index % columns, index // columns
        x = col * cell_width + padding
        y = row * cell_height + padding
        draw.text((x, y), label, fill='#172033')
        sheet.paste(image, (x, y + label_height))
    sheet.save(path)


make_sample()
with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])

    desktop_context = browser.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    desktop_page = desktop_context.new_page()
    boot(desktop_page, False)
    contact_sheet(capture_tools(desktop_page, False), DESKTOP_SHEET)
    contact_sheet(capture_selected_tools(desktop_page, False), DESKTOP_SELECTED_SHEET)
    desktop_context.close()

    mobile_context = browser.new_context(
        viewport={'width': 390, 'height': 844}, device_scale_factor=1, has_touch=True, is_mobile=True
    )
    mobile_page = mobile_context.new_page()
    boot(mobile_page, True)
    contact_sheet(capture_tools(mobile_page, True), MOBILE_SHEET)
    contact_sheet(capture_selected_tools(mobile_page, True), MOBILE_SELECTED_SHEET)
    mobile_context.close()
    browser.close()

print('browser_annotation_layout_audit ok')
