#!/usr/bin/env python3
"""Mobile viewport, touch navigation and control visibility regression."""
from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import Page, sync_playwright

from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
HTML = (ROOT / 'LongShotStitch.html').read_text(encoding='utf-8')
SAMPLES: list[Path] = []
VIEWPORTS = ((360, 800), (390, 844), (430, 932))

for index, color in enumerate(('#dbeafe', '#dcfce7', '#fef3c7', '#fce7f3'), start=1):
    path = ARTIFACT_DIR / f'mobile-regression-{index}.png'
    image = Image.new('RGB', (720, 1080), color)
    draw = ImageDraw.Draw(image)
    for y in range(0, 1080, 72):
        draw.line((0, y, 719, y), fill='#334155', width=2)
    draw.line((360, 0, 360, 1079), fill='#ef4444', width=5)
    draw.text((28, 28), f'MOBILE {index}', fill='#0f172a')
    image.save(path)
    SAMPLES.append(path)


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def boot(page: Page) -> None:
    page.set_content(HTML, wait_until='load')
    page.locator('#fileInput').set_input_files([str(path) for path in SAMPLES])
    page.wait_for_function(
        "expected => document.querySelectorAll('[data-select-image]').length === expected",
        arg=len(SAMPLES),
        timeout=15000,
    )
    page.wait_for_timeout(250)


def bounds(page: Page, selector: str) -> dict:
    box = page.locator(selector).bounding_box()
    check(box is not None, f'{selector} has no bounds')
    return box


def assert_in_viewport(page: Page, selector: str, label: str, tolerance: float = 1) -> None:
    box = bounds(page, selector)
    viewport = page.viewport_size
    check(viewport is not None, f'{label}: viewport missing')
    check(box['x'] >= -tolerance and box['y'] >= -tolerance,
          f'{label} starts outside viewport: {box}/{viewport}')
    check(box['x'] + box['width'] <= viewport['width'] + tolerance,
          f'{label} overflows horizontally: {box}/{viewport}')
    check(box['y'] + box['height'] <= viewport['height'] + tolerance,
          f'{label} overflows vertically: {box}/{viewport}')


def touch(cdp, kind: str, points: list[tuple[float, float]]) -> None:
    cdp.send('Input.dispatchTouchEvent', {
        'type': kind,
        'touchPoints': [
            {'x': x, 'y': y, 'radiusX': 4, 'radiusY': 4, 'force': 1}
            for x, y in points
        ],
    })


def zoom_percent(page: Page) -> int:
    text = page.locator('#statusbar').inner_text()
    match = re.search(r'缩放\s*(\d+)%', text)
    check(match is not None, f'zoom status is missing: {text}')
    return int(match.group(1))


def assert_topbar(page: Page, width: int) -> None:
    selectors = (
        '#mobileClearBtn', '#mobileFileBtn', '#mobileAutoBtn', '#mobileDirectionBtn',
        '#mobileUndoBtn', '#mobileRedoBtn', '#fitBtn', '#mobileInfoBtn', '#exportBtn',
    )
    rows = []
    for selector in selectors:
        check(page.locator(selector).is_visible(), f'{width}px: {selector} is hidden')
        assert_in_viewport(page, selector, f'{width}px {selector}')
        rows.append(round(bounds(page, selector)['y']))
    check(max(rows) - min(rows) <= 1, f'{width}px: top actions wrapped: {rows}')


def assert_menu(page: Page, button: str, menu: str, label: str) -> None:
    page.locator(button).click()
    page.wait_for_timeout(80)
    check(page.locator(menu).is_visible(), f'{label} did not open')
    assert_in_viewport(page, menu, label)
    page.locator(button).click()


with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    for width, height in VIEWPORTS:
        context = browser.new_context(
            viewport={'width': width, 'height': height},
            device_scale_factor=1,
            has_touch=True,
            is_mobile=True,
            accept_downloads=True,
        )
        page = context.new_page()
        boot(page)
        check(not page.evaluate('document.documentElement.scrollWidth > document.documentElement.clientWidth + 1'),
              f'{width}px: document has horizontal overflow')
        assert_topbar(page, width)
        assert_in_viewport(page, '#mobilePrimaryNav', f'{width}px primary navigation')
        assert_in_viewport(page, '#mobileContextBar', f'{width}px context navigation')

        assert_menu(page, '#mobileFileBtn', '#mobileFileMenu', f'{width}px file menu')
        assert_menu(page, '#mobileInfoBtn', '#mobileInfoMenu', f'{width}px info menu')
        assert_menu(page, '#exportBtn', '#exportMenu', f'{width}px export menu')

        # Every primary mode and every compact secondary panel must remain usable.
        for section in ('stitch', 'cut', 'annotate'):
            page.locator(f'[data-mobile-section="{section}"]').click()
            page.wait_for_timeout(100)
            panel = page.locator(f'[data-mobile-section-panel="{section}"]')
            check(panel.is_visible(), f'{width}px: {section} context panel is hidden')
            assert_in_viewport(page, f'[data-mobile-section-panel="{section}"]', f'{width}px {section} panel')

        page.locator('[data-mobile-section="cut"]').click()
        for submode in ('split', 'crop', 'extract'):
            button = page.locator(f'[data-mobile-cut-mode="{submode}"]')
            button.click()
            page.wait_for_timeout(60)
            if not page.locator('#mobileCutPopover').is_visible():
                button.click()
            page.wait_for_timeout(60)
            assert_in_viewport(page, '#mobileCutPopover', f'{width}px {submode} controls')
            active_line = page.locator('#mobileCutPopover .mobile-cut-line.active')
            check(active_line.count() == 1, f'{width}px: {submode} active controls missing')
            final_selector = {
                'split': '[data-mobile-split="ok"]',
                'crop': '[data-mobile-crop="ok"]',
                'extract': '#mobileExtractClear',
            }[submode]
            page.locator(final_selector).scroll_into_view_if_needed()
            assert_in_viewport(page, final_selector, f'{width}px {submode} final action')
            button.click()

        # Annotation tools may scroll horizontally, but each tool and its property panel
        # must be reachable without producing document-level overflow.
        page.locator('[data-mobile-section="annotate"]').click()
        tools = page.locator('#mobileAnnotationTools [data-tool-group]')
        for index in range(tools.count()):
            tool = tools.nth(index)
            tool.scroll_into_view_if_needed()
            box = tool.bounding_box()
            check(box is not None and box['x'] >= -1 and box['x'] + box['width'] <= width + 1,
                  f'{width}px annotation tool {index} is unreachable: {box}')
        for group in ('shape', 'pen', 'arrow', 'text', 'badge', 'mosaic', 'eraser', 'watermark'):
            tool = page.locator(f'#mobileAnnotationTools [data-tool-group="{group}"]')
            tool.scroll_into_view_if_needed()
            tool.click()
            page.wait_for_timeout(70)
            if not page.locator('#toolPopover').is_visible():
                tool.click()
                page.wait_for_timeout(70)
            check(page.locator('#toolPopover').is_visible(), f'{width}px {group} properties did not open')
            assert_in_viewport(page, '#toolPopover', f'{width}px {group} properties')

        # Fit, one-axis pan and pinch zoom stay functional at every target width.
        page.locator('[data-mobile-section="stitch"]').click()
        page.locator('#fitBtn').click()
        page.wait_for_timeout(140)
        stage = bounds(page, '#stageWrap')
        cdp = context.new_cdp_session(page)
        center_x = stage['x'] + stage['width'] / 2
        center_y = stage['y'] + stage['height'] / 2
        before_zoom = zoom_percent(page)
        touch(cdp, 'touchStart', [(center_x - 42, center_y), (center_x + 42, center_y)])
        touch(cdp, 'touchMove', [(center_x - 86, center_y - 8), (center_x + 86, center_y + 8)])
        page.wait_for_timeout(100)
        touch(cdp, 'touchEnd', [])
        page.wait_for_timeout(100)
        after_zoom = zoom_percent(page)
        check(after_zoom > before_zoom, f'{width}px pinch did not zoom: {before_zoom}/{after_zoom}')
        page.locator('#fitBtn').click()
        page.wait_for_timeout(100)
        check(abs(zoom_percent(page) - before_zoom) <= 1,
              f'{width}px fit did not restore zoom: {before_zoom}/{zoom_percent(page)}')

        page.screenshot(path=str(ARTIFACT_DIR / f'mobile-regression-{width}x{height}.png'), full_page=True)
        context.close()
    browser.close()

print('browser_mobile_regression_check ok')
