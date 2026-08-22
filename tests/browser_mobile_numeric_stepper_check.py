#!/usr/bin/env python3
"""Verify mobile numeric inputs retain focus and expose press-and-hold steppers."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import Page, sync_playwright
from browser_runtime import launch_chromium

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'tests' / 'artifacts'
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE = ARTIFACT_DIR / 'mobile-number-stepper-base.png'
SCREENSHOT = ARTIFACT_DIR / 'mobile-number-stepper-v2.0.16.png'
HTML = (ROOT / 'LongShotStitch.html').read_text(encoding='utf-8')


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def open_group(page: Page, group: str) -> None:
    button = page.locator(f'#mobileAnnotationTools [data-tool-group="{group}"]')
    button.click()
    page.wait_for_timeout(60)
    if not page.locator('#toolPopover').is_visible():
        button.click()
        page.wait_for_timeout(100)
    check(page.locator('#toolPopover').is_visible(), f'{group}: property panel did not open')


image = Image.new('RGB', (900, 640), '#f8fafc')
draw = ImageDraw.Draw(image)
draw.rectangle((40, 40, 860, 600), outline='#64748b', width=4)
draw.text((75, 75), 'Mobile numeric stepper', fill='#0f172a')
image.save(SAMPLE)

with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    context = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=1,
                                  has_touch=True, is_mobile=True)
    page = context.new_page()
    errors: list[str] = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.set_content(HTML, wait_until='load')
    page.locator('#fileInput').set_input_files(str(SAMPLE))
    page.wait_for_function("document.querySelector('#dropHint').style.display === 'none'", timeout=10000)
    page.locator('[data-mobile-section="annotate"]').click()

    open_group(page, 'watermark')
    page.locator('[data-ann="layoutMode"][data-value="random"]').click()
    number = page.locator('input[data-ann="repeatCount"]')
    check(number.count() == 1, 'watermark count input missing')
    check(number.locator('xpath=..').get_attribute('class') and
          'mobile-number-stepper' in number.locator('xpath=..').get_attribute('class'),
          'watermark count input is not wrapped by a mobile stepper')

    number.focus()
    page.set_viewport_size({'width': 390, 'height': 560})
    page.wait_for_timeout(180)
    check(number.evaluate('el => document.activeElement === el && el.isConnected'),
          'numeric input lost focus when the mobile viewport resized')
    number.press('Control+A')
    number.press_sequentially('37', delay=80)
    check(number.input_value() == '37', f'multi-digit numeric input was interrupted: {number.input_value()}')

    plus = number.locator('xpath=../button[@data-mobile-number-step="1"]')
    check(plus.count() == 1, 'watermark count plus button missing')
    plus.dispatch_event('pointerdown', {'pointerId': 7, 'pointerType': 'touch', 'isPrimary': True})
    page.wait_for_timeout(620)
    plus.dispatch_event('pointerup', {'pointerId': 7, 'pointerType': 'touch', 'isPrimary': True})
    held_value = int(number.input_value())
    check(held_value >= 40, f'press-and-hold did not continuously increase the value: {held_value}')
    page.locator('#mobileUndoBtn').click()
    page.wait_for_timeout(120)
    number = page.locator('input[data-ann="repeatCount"]')
    check(number.input_value() == '37', f'press-and-hold must undo as one edit: {number.input_value()}')

    page.set_viewport_size({'width': 390, 'height': 844})
    page.wait_for_timeout(120)
    for group in ('shape', 'pen', 'arrow', 'text', 'badge', 'mosaic', 'eraser', 'watermark'):
        open_group(page, group)
        if group == 'mosaic':
            page.locator('#toolPopover [data-tool-setting="mosaicKind"][data-value="free"]').click()
            page.wait_for_timeout(60)
        inputs = page.locator('#toolPopover input[type="number"]')
        if inputs.count():
            coverage = inputs.evaluate_all("""inputs => inputs.map(input => ({
              wrapped: !!input.closest('.mobile-number-stepper'),
              buttons: input.closest('.mobile-number-stepper')?.querySelectorAll('[data-mobile-number-step]').length || 0
            }))""")
            check(all(item['wrapped'] and item['buttons'] == 2 for item in coverage),
                  f'{group}: numeric stepper coverage incomplete: {coverage}')
        else:
            check(page.locator('#toolPopover [data-width-picker]').count() == 1,
                  f'{group}: expected a numeric stepper or compact width menu')

    page.locator('#toolPopover').screenshot(path=str(SCREENSHOT))
    check(not errors, f'page errors: {errors}')
    context.close()
    browser.close()

print('browser_mobile_numeric_stepper_check ok')
