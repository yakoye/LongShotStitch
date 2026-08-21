#!/usr/bin/env python3
"""Cross-mode browser regression for state hand-off and final downloads."""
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

for index, color in enumerate(('#e0f2fe', '#dcfce7', '#fef3c7'), start=1):
    path = ARTIFACT_DIR / f'combo-{index}.png'
    image = Image.new('RGB', (600, 360), color)
    draw = ImageDraw.Draw(image)
    draw.rectangle((18, 18, 581, 341), outline='#334155', width=4)
    draw.text((45, 45), f'COMBO {index}', fill='#0f172a')
    image.save(path)
    SAMPLES.append(path)

EXTRA_SAMPLE = ARTIFACT_DIR / 'combo-4.png'
extra_image = Image.new('RGB', (600, 360), '#fce7f3')
extra_draw = ImageDraw.Draw(extra_image)
extra_draw.rectangle((18, 18, 581, 341), outline='#334155', width=4)
extra_draw.text((45, 45), 'COMBO 4', fill='#0f172a')
extra_image.save(EXTRA_SAMPLE)


def check(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def boot(page: Page, samples: list[Path] | None = None) -> None:
    samples = samples or SAMPLES
    page.set_content(HTML, wait_until='load')
    page.locator('#fileInput').set_input_files([str(path) for path in samples])
    page.wait_for_function(
        "expected => document.querySelectorAll('[data-select-image]').length === expected",
        arg=len(samples),
        timeout=10000,
    )
    page.wait_for_timeout(200)


def set_number(page: Page, selector: str, value: int) -> None:
    field = page.locator(selector)
    field.fill(str(value))
    field.press('Tab')
    page.wait_for_timeout(80)


def set_canvas_crop(page: Page, top: int, right: int, bottom: int, left: int) -> None:
    for edge, value in (('top', top), ('right', right), ('bottom', bottom), ('left', left)):
        set_number(page, f'[data-crop="canvas.{edge}"]', value)


def save_project(page: Page, name: str) -> dict:
    menu = page.locator('#mobileFileBtn') if page.locator('#mobileFileBtn').is_visible() else page.locator('#fileMenuBtn')
    menu.click()
    with page.expect_download(timeout=5000) as info:
        page.locator('[data-mobile-file="saveProject"]').click()
    target = ARTIFACT_DIR / name
    info.value.save_as(target)
    return json.loads(target.read_text(encoding='utf-8'))


def open_project(page: Page, path: Path) -> None:
    page.locator('#projectInput').set_input_files(str(path))
    page.wait_for_function("document.querySelector('#toast').textContent.includes('工程已打开')", timeout=5000)
    page.wait_for_timeout(180)


def export_one(page: Page, image_format: str, name: str) -> Path:
    page.locator('#exportBtn').click()
    page.locator(f'[data-export-format="{image_format}"]').click()
    with page.expect_download(timeout=7000) as info:
        page.locator('#exportDirectBtn').click()
    target = ARTIFACT_DIR / name
    info.value.save_as(target)
    return target


def assert_distributed_crop(
    project: dict,
    label: str,
    top: int = 30,
    right: int = 25,
    bottom: int = 40,
    left: int = 20,
) -> None:
    check(project['canvasCrop'] == {'top': 0, 'right': 0, 'bottom': 0, 'left': 0}, f'{label}: canvas crop was not committed')
    check(len(project['images']) == 3, f'{label}: crop unexpectedly removed an image')
    crops = [image['crop'] for image in project['images']]
    check(crops[0] == {'top': top, 'right': right, 'bottom': 0, 'left': left}, f'{label}: first crop mismatch: {crops[0]}')
    check(crops[1] == {'top': 0, 'right': right, 'bottom': 0, 'left': left}, f'{label}: middle crop mismatch: {crops[1]}')
    check(crops[2] == {'top': 0, 'right': right, 'bottom': bottom, 'left': left}, f'{label}: last crop mismatch: {crops[2]}')


with sync_playwright() as playwright:
    browser = launch_chromium(playwright, ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    context = browser.new_context(viewport={'width': 1440, 'height': 900}, accept_downloads=True)
    page = context.new_page()

    # Pending whole-canvas crop must commit before an image-list click enters single-image crop.
    boot(page)
    page.locator('.mode-btn[data-mode="canvasCrop"]').click()
    set_canvas_crop(page, 30, 25, 40, 20)
    page.locator('[data-select-image="0"]').click()
    page.wait_for_function("document.querySelector('.mode-btn[data-mode=\"imageCrop\"]').classList.contains('active')")
    assert_distributed_crop(save_project(page, 'combo-list-transition.json'), 'image-list transition')

    # Pending whole-canvas crop must also commit before changing composition direction.
    boot(page)
    page.locator('.mode-btn[data-mode="canvasCrop"]').click()
    set_canvas_crop(page, 30, 25, 40, 20)
    page.locator('#horizontalBtn').click()
    page.wait_for_function("document.querySelector('#horizontalBtn').classList.contains('active')")
    direction_project = save_project(page, 'combo-direction-transition.json')
    assert_distributed_crop(direction_project, 'direction transition')
    check(direction_project['orientation'] == 'horizontal', 'direction transition: orientation did not change')

    # Appending images must not reinterpret a pending crop against the new last image.
    boot(page)
    page.locator('.mode-btn[data-mode="canvasCrop"]').click()
    set_canvas_crop(page, 30, 25, 40, 20)
    page.locator('#fileInput').set_input_files(str(EXTRA_SAMPLE))
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 4", timeout=5000)
    appended = save_project(page, 'combo-append-after-crop.json')
    check(appended['canvasCrop'] == {'top': 0, 'right': 0, 'bottom': 0, 'left': 0},
          'append transition left whole crop pending')
    check(appended['images'][0]['crop'] == {'top': 30, 'right': 25, 'bottom': 0, 'left': 20},
          'append transition changed the original first image crop')
    check(appended['images'][2]['crop'] == {'top': 0, 'right': 25, 'bottom': 40, 'left': 20},
          'append transition moved the original bottom crop')
    check(appended['images'][3]['crop'] == {'top': 0, 'right': 0, 'bottom': 0, 'left': 0},
          'newly appended image inherited an old whole crop')

    # Reordering from the crop screen keeps committed crop data attached to each source image.
    boot(page)
    page.locator('.mode-btn[data-mode="canvasCrop"]').click()
    set_canvas_crop(page, 30, 25, 40, 20)
    page.locator('[data-move-down="0"]').click()
    page.wait_for_timeout(250)
    reordered = save_project(page, 'combo-reorder-after-crop.json')
    check([image['name'] for image in reordered['images']] == ['combo-2.png', 'combo-1.png', 'combo-3.png'],
          f'reorder sequence mismatch: {[image["name"] for image in reordered["images"]]}')
    crop_by_name = {image['name']: image['crop'] for image in reordered['images']}
    check(crop_by_name['combo-1.png']['top'] == 30 and crop_by_name['combo-2.png']['top'] == 0,
          'reordering detached crop data from its source image')
    check(crop_by_name['combo-3.png']['bottom'] == 40, 'reordering lost the original bottom crop')

    # Stitch -> divider -> whole crop -> annotation -> project restore -> undo/redo.
    boot(page)
    set_number(page, '[data-num="seam.beforeCrop"]', 12)
    set_number(page, '[data-num="seam.afterCrop"]', 8)
    seam_project = save_project(page, 'combo-seam.json')
    check(seam_project['seams'][0]['beforeCrop'] == 12 and seam_project['seams'][0]['afterCrop'] == 8,
          'seam values did not persist')

    page.locator('.mode-btn[data-mode="divider"]').click()
    set_number(page, '#splitDraftPos', 180)
    page.locator('#commitSplitDraft').click()
    page.wait_for_timeout(220)
    split_project = save_project(page, 'combo-divider.json')
    check(len(split_project['images']) == 4 and len(split_project['seams']) == 3,
          'divider did not create four stable image segments')

    page.locator('.mode-btn[data-mode="canvasCrop"]').click()
    set_canvas_crop(page, 10, 15, 20, 12)
    page.locator('.mode-btn[data-mode="tools"]').click()
    page.wait_for_function("document.querySelector('.mode-btn[data-mode=\"tools\"]').classList.contains('active')")
    stage = page.locator('#stageWrap').bounding_box()
    check(stage is not None, 'combined annotation stage is missing')
    page.locator('#toolDock [data-tool-group="shape"]').click()
    page.mouse.move(stage['x'] + 420, stage['y'] + 260)
    page.mouse.down()
    page.mouse.move(stage['x'] + 590, stage['y'] + 350, steps=8)
    page.mouse.up()
    page.wait_for_timeout(180)
    combined = save_project(page, 'combo-full-project.json')
    combined_path = ARTIFACT_DIR / 'combo-full-project.json'
    check(combined['mode'] == 'tools', 'combined project did not remain in annotation mode')
    check(len(combined['annotations']) == 1, f'combined project annotation mismatch: {len(combined["annotations"])}')
    check(combined['canvasCrop'] == {'top': 0, 'right': 0, 'bottom': 0, 'left': 0},
          'combined whole crop remained pending')

    page.locator('#horizontalBtn').click()
    page.wait_for_function("document.querySelector('#horizontalBtn').classList.contains('active')")
    open_project(page, combined_path)
    restored = save_project(page, 'combo-restored.json')
    check(restored['orientation'] == combined['orientation'], 'project restore lost orientation')
    check(len(restored['images']) == len(combined['images']), 'project restore lost split images')
    check(restored['annotations'] == combined['annotations'], 'project restore lost annotation data')
    page.locator('#undoBtn').click()
    page.wait_for_function("!document.querySelector('#redoBtn').disabled", timeout=5000)
    undone = save_project(page, 'combo-open-undone.json')
    check(undone['orientation'] == 'horizontal', 'undo after opening a project did not restore prior workspace')
    page.locator('#redoBtn').click()
    page.wait_for_function("document.querySelector('#redoBtn').disabled", timeout=5000)
    redone = save_project(page, 'combo-open-redone.json')
    check(redone['annotations'] == combined['annotations'], 'redo after opening a project did not restore project annotations')

    # Manual subtitle generation remains reversible after earlier stitching work.
    boot(page)
    page.locator('#props [data-stitch-action="manualSubtitle"]').click()
    set_number(page, '[data-subtitle="heightRatio"]', 20)
    set_number(page, '[data-subtitle="yRatio"]', 70)
    page.locator('#generateSubtitleBtn').click()
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 1", timeout=5000)
    subtitle = save_project(page, 'combo-subtitle.json')
    check(subtitle['images'][0]['width'] == 600 and subtitle['images'][0]['height'] == 216,
          f'subtitle output dimensions are wrong: {subtitle["images"][0]["width"]}x{subtitle["images"][0]["height"]}')
    page.locator('#undoBtn').click()
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 3", timeout=5000)
    page.locator('#redoBtn').click()
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 1", timeout=5000)

    # Ratio crop can feed a later 2x2 split; split export uses the effective crop.
    boot(page, [SAMPLES[0]])
    page.locator('.mode-btn[data-mode="cut"]').click()
    page.locator('#cropRatioSelectDesktop').select_option('1:1')
    page.locator('#applyCropRatioBtn').click()
    page.wait_for_function("document.querySelector('.mode-btn[data-mode=\"imageCrop\"]').classList.contains('active')")
    ratio_project = save_project(page, 'combo-ratio-crop.json')
    ratio_crop = ratio_project['images'][0]['crop']
    check(ratio_crop['left'] == 120 and ratio_crop['right'] == 120 and ratio_crop['top'] == 0 and ratio_crop['bottom'] == 0,
          f'1:1 ratio crop mismatch: {ratio_crop}')
    page.locator('.mode-btn[data-mode="cut"]').click()
    set_number(page, '[data-cut="rows"]', 2)
    set_number(page, '[data-cut="cols"]', 2)
    downloads = []
    page.on('download', lambda download: downloads.append(download))
    page.locator('#exportBtn').click()
    page.locator('[data-export-format="png"]').click()
    page.locator('#exportDirectBtn').click()
    page.wait_for_timeout(1200)
    split_downloads = downloads[-4:]
    expected_names = [f'combo-1_{row:02d}_{col:02d}.png' for row in (1, 2) for col in (1, 2)]
    check([download.suggested_filename for download in split_downloads] == expected_names,
          f'2x2 export names mismatch: {[download.suggested_filename for download in split_downloads]}')
    for index, download in enumerate(split_downloads, start=1):
        target = ARTIFACT_DIR / f'combo-grid-{index}.png'
        download.save_as(target)
        with Image.open(target) as exported:
            check(exported.size == (180, 180), f'2x2 export size mismatch: {exported.size}')

    # The same composed result exports in all supported formats and exact target size.
    page.locator('.mode-btn[data-mode="tools"]').click()
    page.locator('#exportBtn').click()
    page.locator('[data-photo-preset="icon-128"]').click()
    page.locator('#exportBtn').click()
    for image_format, extension in (('png', 'png'), ('jpeg', 'jpg'), ('webp', 'webp'), ('svg', 'svg')):
        target = export_one(page, image_format, f'combo-export.{extension}')
        if image_format == 'svg':
            text = target.read_text(encoding='utf-8')
            check('<svg' in text and 'width="128"' in text and 'height="128"' in text,
                  'SVG export does not preserve target dimensions')
        else:
            with Image.open(target) as exported:
                check(exported.size == (128, 128), f'{image_format} target size mismatch: {exported.size}')

    # Auto stitch and auto subtitle stay operational after repeated destructive flows.
    boot(page)
    page.locator('#props [data-stitch-action="autoStitch"]').click()
    auto_stitch = save_project(page, 'combo-auto-stitch.json')
    check(auto_stitch['autoStitchEnabled'] and len(auto_stitch['seams']) == 2,
          'automatic stitching did not leave editable seams')
    boot(page)
    page.locator('#props [data-stitch-action="autoSubtitle"]').click()
    page.wait_for_function("document.querySelectorAll('[data-select-image]').length === 1", timeout=5000)
    auto_subtitle = save_project(page, 'combo-auto-subtitle.json')
    check(auto_subtitle['images'][0]['height'] > 0, 'automatic subtitle output is empty')

    context.close()

    # Mobile mode hand-off, compact secondary controls and crop commit.
    mobile_context = browser.new_context(
        viewport={'width': 390, 'height': 844},
        device_scale_factor=1,
        has_touch=True,
        is_mobile=True,
        accept_downloads=True,
    )
    mobile = mobile_context.new_page()
    boot(mobile)
    mobile.locator('.mobile-mode[data-mode="canvasCrop"]').click()
    for _ in range(2):
        mobile.locator('body').press('Shift+ArrowUp')
    mobile.locator('#mobileAutoBtn').click()
    mobile.wait_for_timeout(500)
    auto_after_crop = save_project(mobile, 'combo-mobile-auto-crop.json')
    check(auto_after_crop['canvasCrop'] == {'top': 0, 'right': 0, 'bottom': 0, 'left': 0},
          'mobile automatic stitch did not commit pending whole crop')
    check(auto_after_crop['images'][0]['crop']['top'] == 20 and auto_after_crop['autoStitchEnabled'],
          'mobile automatic stitch lost crop data or enabled state')
    mobile.locator('#mobileUndoBtn').click()
    mobile.wait_for_function("!document.querySelector('#mobileRedoBtn').disabled", timeout=5000)
    auto_undone = save_project(mobile, 'combo-mobile-auto-undone.json')
    check(not auto_undone['autoStitchEnabled'], 'undo did not restore the automatic stitch toggle')

    boot(mobile)
    mobile.locator('.mobile-mode[data-mode="canvasCrop"]').click()
    for key, count in (('ArrowUp', 3), ('ArrowRight', 2), ('ArrowDown', 4), ('ArrowLeft', 2)):
        for _ in range(count):
            mobile.locator('body').press(f'Shift+{key}')
    mobile.locator('[data-mobile-section="cut"]').click()
    mobile.wait_for_function("document.querySelector('[data-mobile-section=\"cut\"]').classList.contains('active')")
    assert_distributed_crop(
        save_project(mobile, 'combo-mobile-transition.json'),
        'mobile section transition',
        right=20,
    )
    for submode in ('split', 'crop', 'extract'):
        button = mobile.locator(f'[data-mobile-cut-mode="{submode}"]')
        button.click()
        mobile.wait_for_timeout(100)
        popover = mobile.locator('#mobileCutPopover')
        if not popover.is_visible():
            button.click()
            mobile.wait_for_timeout(100)
        check(popover.is_visible(), f'mobile {submode} controls did not open')
        bounds = popover.bounding_box()
        check(bounds is not None and bounds['x'] >= 0 and bounds['x'] + bounds['width'] <= 390,
              f'mobile {submode} controls overflow: {bounds}')
        check(mobile.locator('#props .image-list').count() == 0,
              f'mobile {submode} unexpectedly shows the image list')
        button.click()
    mobile.locator('[data-mobile-section="annotate"]').click()
    layout = mobile.evaluate("({scrollWidth:document.documentElement.scrollWidth,innerWidth,toolWidth:document.querySelector('#mobileAnnotationTools').scrollWidth})")
    check(layout['scrollWidth'] <= layout['innerWidth'], f'mobile combined workflow caused page overflow: {layout}')
    mobile.screenshot(path=str(ARTIFACT_DIR / 'combo-mobile-final.png'), full_page=True)
    mobile_context.close()

    browser.close()

print('browser_combination_workflows_check ok')
