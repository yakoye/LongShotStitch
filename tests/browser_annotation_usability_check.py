#!/usr/bin/env python3
"""v2.1: annotation tools must behave predictably (issue list group B)."""
from __future__ import annotations

from PIL import Image

from lss_harness import MOBILE, check, count_color, is_red, mobile_case, png, run_cases, solid

PATCH = """async color => {
  const canvas=document.createElement('canvas'); canvas.width=96; canvas.height=72;
  const c=canvas.getContext('2d'); c.fillStyle=color; c.fillRect(0,0,96,72);
  const blob=await new Promise(r=>canvas.toBlob(r,'image/png'));
  await navigator.clipboard.write([new ClipboardItem({'image/png':blob})]);
}"""


def ready(app, width=800, height=600, group='select'):
    app.add(solid(width, height))
    app.tool(group)


def pick(app, index):
    app.js(f'setSelectedAnnotation({index},true); renderProps(); requestRender()')
    app.settle()


# --- mosaic: nothing may shine through -----------------------------------------------------

def stripes(width=600, height=400):
    image = Image.new('RGB', (width, height), '#ffffff')
    for x in range(0, width, 6):
        image.paste('#000000', (x, 0, x + 3, height))
    return image


def mosaic_is_opaque(app, grid, blur, kind='mosaic'):
    app.add(png(stripes()))
    app.tool('mosaic')
    if kind == 'mosaic':
        app.annotate(type='mosaic', x=100, y=100, w=300, h=160, gridSize=grid, blurRadius=blur)
        box = (102, 102, 398, 258)
    else:
        app.annotate(type='mosaicPen', x=100, y=150, w=0, h=0, lineWidth=80, points=[{'x': 0, 'y': 0}, {'x': 300, 'y': 0}], gridSize=grid, blurRadius=blur)
        box = (100, 125, 400, 175)
    region = app.composition().convert('L').crop(box)
    low, high = region.getextrema()
    check(low > 70 and high < 200, f'original stripes are still visible through the mosaic: {low}..{high}')


def b01_mosaic_box_hides_everything(app):
    mosaic_is_opaque(app, 20, 20)


def b01_mosaic_fine_hides_everything(app):
    mosaic_is_opaque(app, 12, 8)


def b01_mosaic_brush_hides_everything(app):
    mosaic_is_opaque(app, 20, 20, 'mosaicPen')


def b01_mosaic_hides_large_text(app):
    """On high resolution captures the default cell has to grow with the text."""
    app.add(solid(2560, 1440))
    app.tool('mosaic')
    app.drag(300, 300, 900, 420)
    check(app.ann()['gridSize'] >= 32, f"default mosaic cell is only {app.ann()['gridSize']}px on a 2560px capture")


# --- selecting -----------------------------------------------------------------------------

def b02_handles_win_over_objects_above(app):
    ready(app)
    app.annotate(type='boxFill', x=100, y=100, w=200, h=150)
    app.annotate(type='boxFill', x=250, y=200, w=200, h=150, color='#0000ff', fillColor='#0000ff')
    pick(app, 0)
    app.drag(300, 250, 340, 290)
    a, b = app.ann(0), app.ann(1)
    check(a['w'] == 240 and a['h'] == 190, f'bottom object was not resized: {a}')
    check((b['x'], b['y']) == (250, 200), 'the object above was moved instead')


def b03_hollow_shape_does_not_block(app):
    ready(app)
    app.annotate(type='badge', x=200, y=200, fontSize=34, text='1')
    app.annotate(type='box', x=100, y=100, w=300, h=250)
    app.click(220, 220)
    check(app.js('selectedAnnotationIndex()') == 0, 'the object inside a hollow box cannot be selected')
    app.js('state.selected=null; requestRender()')
    app.click(100, 200)
    check(app.js('selectedAnnotationIndex()') == 1, 'clicking the outline must select the box')
    app.js('state.selected=null; requestRender()')
    app.settle()
    app.click(330, 300)
    check(app.js('selectedAnnotationIndex()') == 1, 'the empty interior should still select the box as a fallback')


def b04_click_does_not_move(app):
    ready(app)
    app.annotate(type='boxFill', x=100, y=100, w=200, h=150)
    steps = app.js('history.length')
    x, y = app.screen(200, 180)
    app.page.mouse.move(x, y)
    app.page.mouse.down()
    app.page.mouse.move(x + 2, y + 1)
    app.page.mouse.up()
    app.settle()
    check((app.ann(0)['x'], app.ann(0)['y']) == (100, 100), 'a click with a shaky hand moved the object')
    check(app.js('history.length') == steps, 'a click added an undo step')


def b05_click_existing_with_drawing_tool(app):
    ready(app, group='shape')
    app.annotate(type='boxFill', x=100, y=100, w=200, h=150)
    app.click(200, 180)
    check(app.js('selectedAnnotationIndex()') == 0 and app.js('state.annotations.length') == 1, 'clicking an object with a drawing tool should select it')
    app.tool('shape')
    app.drag(150, 130, 260, 220)
    check(app.js('state.annotations.length') == 2, 'dragging with a drawing tool over an object must still draw')


def b05_click_text_with_text_tool_edits(app):
    ready(app, group='text')
    app.annotate(type='text', x=100, y=100, text='hello world', fontSize=40, color='#111827')
    app.click(150, 120)
    app.settle(100)
    check(app.js('state.annotations.length') == 1 and app.js('inlineTextIndex') == 0, 'the text tool should edit the text that was clicked')


# --- text ----------------------------------------------------------------------------------

def b06_untouched_text_leaves_nothing(app):
    ready(app, group='text')
    steps = app.js('history.length')
    app.click(200, 200)
    app.settle(100)
    app.key('Escape')
    check(app.js('state.annotations.length') == 0, 'placeholder text was left on the picture')
    check(app.js('history.length') == steps, 'an empty undo step was left behind')


def b06_placeholder_is_not_exported_while_editing(app):
    ready(app, group='text')
    app.click(200, 200)
    app.settle(100)
    check(count_color(app.composition(), lambda r, g, b: r < 200) == 0, 'placeholder text is part of the export')


def b06_blank_click_only_commits(app):
    ready(app, group='text')
    app.click(200, 200)
    app.settle(100)
    app.page.keyboard.type('first')
    app.click(500, 420)
    app.settle(150)
    check(app.js('state.annotations.length') == 1, 'finishing a text created a second one')
    check(app.ann(0)['text'] == 'first' and app.js('inlineTextIndex') == -1, 'text was not committed')
    app.click(500, 420)
    app.settle(100)
    app.page.keyboard.type('second')
    app.key('Escape')
    check(app.js('state.annotations.length') == 2, 'the next click should start a new text')


def b06_text_undo_is_one_step(app):
    ready(app, group='text')
    steps = app.js('history.length')
    app.click(200, 200)
    app.settle(100)
    app.page.keyboard.type('abc')
    app.key('Escape')
    check(app.js('history.length') == steps + 1, 'creating a text must be exactly one undo step')
    app.undo()
    check(app.js('state.annotations.length') == 0, 'undo did not remove the text')


def b06_cancelled_text_keeps_other_selection(app):
    ready(app)
    app.annotate(type='text', x=60, y=60, text='gone', fontSize=30)
    app.annotate(type='boxFill', x=300, y=100, w=120, h=100)
    app.annotate(type='boxFill', x=300, y=300, w=120, h=100, color='#0000ff')
    app.js('openInlineTextEditor(0,true)')
    app.settle(100)
    app.key('Backspace')
    app.click(360, 150)
    app.settle(150)
    picked = app.js('selectedAnnotation()')
    check(app.js('state.annotations.length') == 2, 'emptied text should disappear')
    check(picked and picked['y'] == 100, f'the wrong object got selected: {picked}')


def b06_editor_stays_on_object_near_edge(app):
    ready(app, 3000, 3000, 'text')
    app.js("state.zoom=1; state.pan={x:-1500,y:-1000}; requestRender()")
    app.annotate(type='text', x=2550, y=1300, text='long text near the edge', fontSize=40)
    app.js('openInlineTextEditor(0,true)')
    app.settle(150)
    edit = app.page.locator('#inlineTextEditor').bounding_box()
    wanted = app.screen(2545, 1297)
    check(abs(edit['x'] - wanted[0]) < 2 and abs(edit['y'] - wanted[1]) < 2, f'editor {edit} is not on top of the text {wanted}')


# --- properties ----------------------------------------------------------------------------

def b07_selected_object_has_custom_colour(app):
    ready(app)
    app.annotate(type='box', x=100, y=100, w=200, h=150)
    pick(app, 0)
    color = app.page.locator('#toolPopover input[type=color][data-ann="color"]')
    check(color.count() == 1, 'a selected object offers no custom colour')
    color.evaluate("el => { for (const v of ['#123456','#abcdef']) { el.value=v; el.dispatchEvent(new Event('input',{bubbles:true})); } el.dispatchEvent(new Event('change',{bubbles:true})); }")
    check(app.ann(0)['color'] == '#abcdef', 'custom colour was not applied')


def b08_shape_opacity_stays_with_shapes(app):
    ready(app, group='shape')
    app.js("state.toolSettings.opacity=.3")
    for group, armed in (('text', 'text'), ('arrow', 'arrow'), ('badge', 'badge'), ('pen', 'pen')):
        made = app.js(f"makeAnnotation('{armed}',{{x:10,y:10}}).opacity")
        check(made == 1, f'{group} silently inherited the shape opacity: {made}')
    check(app.js("makeAnnotation('box',{x:10,y:10}).opacity") == .3, 'shapes must keep their own opacity')


def b09_highlighter_is_yellow(app):
    ready(app, group='pen')
    app.js("state.toolSettings.penKind='highlight'; applyActiveTool(); renderToolDock()")
    app.drag(100, 200, 400, 200)
    check(app.ann()['type'] == 'highlight' and app.ann()['color'].lower() == '#facc15', f"highlighter drew {app.ann()['color']}")
    app.js("state.toolSettings.penKind='pen'; applyActiveTool(); renderToolDock()")
    app.drag(100, 300, 400, 300)
    check(app.ann()['color'].lower() == '#ef4444', 'pen colour changed with the highlighter')


def b10_arrow_tip_is_sharp(app):
    ready(app)
    app.annotate(type='arrow', x=100, y=300, w=400, h=0, lineWidth=12)
    image = app.composition()
    beyond = image.crop((502, 280, 540, 320))
    check(count_color(beyond, is_red) == 0, 'the shaft sticks out beyond the arrow tip')
    near = image.crop((497, 280, 500, 320))
    check(count_color(near, is_red) < 3 * 9, 'the arrow tip is blunt')
    check(image.getpixel((485, 300))[1] < 90, 'the arrow head is missing')


def b10_short_arrow_keeps_proportions(app):
    ready(app)
    app.annotate(type='arrow', x=100, y=300, w=30, h=0, lineWidth=12)
    image = app.composition()
    spread = image.crop((60, 240, 100, 360))
    check(count_color(spread, is_red) < 12 * 14, 'the head of a short arrow is larger than the arrow')


def b11_default_sizes_fit_resolution(app):
    app.add(solid(2560, 1440))
    app.tool('text')
    app.click(600, 600)
    app.settle(100)
    app.page.keyboard.type('note')
    app.key('Escape')
    zoom = app.js('state.zoom')
    check(app.ann()['fontSize'] * zoom >= 14, f"new text is {app.ann()['fontSize'] * zoom:.1f}px on screen")
    app.tool('arrow')
    app.drag(300, 300, 900, 500)
    check(app.ann()['lineWidth'] * zoom >= 2.5, f"new arrow is {app.ann()['lineWidth'] * zoom:.1f}px wide on screen")
    app.tool('badge')
    app.click(1200, 900)
    check(app.ann()['fontSize'] * zoom >= 15, f"new badge number is {app.ann()['fontSize'] * zoom:.1f}px on screen")


def b11_chosen_size_is_respected(app):
    app.add(solid(2560, 1440))
    app.tool('text')
    app.page.locator('#toolPopover input[data-tool-setting="textSize"]').fill('20')
    app.click(600, 600)
    app.settle(100)
    app.page.keyboard.type('note')
    app.key('Escape')
    check(app.ann()['fontSize'] == 20, f"chosen text size was ignored: {app.ann()['fontSize']}")


def b12_copy_selection_without_hole(app):
    app.add(solid(800, 600, '#ffffff', [(100, 100, 100, 100, '#ff0000')]))
    app.tool('marquee')
    keep = app.page.locator('[data-selection-keep]')
    check(keep.count() == 1, 'there is no way to lift a copy without punching a hole')
    if app.js('state.toolSettings.selectionKeepSource') is not True:
        keep.click()
    app.drag(90, 90, 210, 210)
    app.settle(400)
    check(app.ann()['type'] == 'patch' and app.js("state.annotations.filter(a=>a.type==='cutout').length") == 0, 'the original area was punched out')
    app.drag(150, 150, 450, 150)
    check(count_color(app.composition(), is_red) > 19000, 'original and copy should both be visible')


def b13_paste_lands_in_view(app):
    ready(app, 600, 6000)
    app.annotate(type='boxFill', x=100, y=100, w=120, h=80)
    pick(app, 0)
    app.key('Control+c')
    app.js("setViewportCenter(300,5000)")
    app.settle()
    app.key('Control+v')
    app.settle(300)
    a = app.ann()
    check(app.js('state.annotations.length') == 2 and 4300 < a['y'] < 5700, f"pasted object is off screen at y={a['y']}")


def b14_wheel_is_one_undo_step(app):
    ready(app)
    app.annotate(type='box', x=100, y=100, w=200, h=150)
    pick(app, 0)
    steps = app.js('history.length')
    box = app.page.locator('[data-ann-width]').bounding_box()
    app.page.mouse.move(box['x'] + 10, box['y'] + 10)
    for _ in range(6):
        app.page.mouse.wheel(0, -100)
        app.settle(30)
    app.settle(200)
    check(app.ann(0)['lineWidth'] == 10, f"wheel did not change the width: {app.ann(0)['lineWidth']}")
    check(app.js('history.length') == steps + 1, f"one wheel gesture made {app.js('history.length') - steps} undo steps")


def b14_empty_number_field_does_not_jump(app):
    ready(app)
    app.annotate(type='box', x=100, y=120, w=200, h=150)
    pick(app, 0)
    field = app.page.locator('#toolPopover input[data-ann="x"]')
    field.fill('')
    app.settle()
    check(app.ann(0)['x'] == 100, 'clearing the X field moved the object to 0')
    field.fill('140')
    check(app.ann(0)['x'] == 140, 'typing a value must still work')


def b15_watermark_angle_zero(app):
    ready(app, group='watermark')
    app.js("state.selected=null; state.toolSettings.watermarkLayout='grid'; normalizeWatermarkConfig(state.toolSettings,true); renderToolDock()")
    app.settle()
    field = app.page.locator('#toolPopover input[data-tool-setting="watermarkAngleMax"]')
    if field.count() == 0:
        app.js("state.toolSettings.watermarkLayoutMode='grid'; renderToolDock()")
        app.settle()
    field.fill('0')
    check(app.js('state.toolSettings.watermarkAngleMax') == 0, f"angle 0 became {app.js('state.toolSettings.watermarkAngleMax')}")


def b15_watermark_stays_single(app):
    ready(app, group='watermark')
    app.tool('select')
    pick(app, 0)
    app.key('Control+c')
    app.key('Control+v')
    app.settle(300)
    check(app.js("state.annotations.filter(a=>a.type==='watermark').length") == 1, 'copy and paste made a second watermark')


def b16_undo_keeps_tool_choices(app):
    ready(app, group='shape')
    app.drag(100, 100, 200, 200)
    app.js("state.toolSettings.color='#22c55e'; state.exportFormat='webp'; setToolGroup('arrow')")
    app.settle()
    app.undo()
    check(app.js('state.annotations.length') == 0, 'undo must remove the shape')
    check(app.js('state.toolArmed') == 'arrow', f"undo switched the tool to {app.js('state.toolArmed')}")
    check(app.js('state.toolSettings.color') == '#22c55e', 'undo reverted the chosen colour')
    check(app.js('state.exportFormat') == 'webp', 'undo reverted the export format')


def b17_ctrl_shift_z_redoes(app):
    ready(app, group='shape')
    app.drag(100, 100, 200, 200)
    app.key('Control+z')
    app.settle(150)
    check(app.js('state.annotations.length') == 0, 'undo failed')
    app.key('Control+Shift+Z')
    app.settle(150)
    check(app.js('state.annotations.length') == 1, 'Ctrl+Shift+Z did not redo')


def b18_nudge_off_canvas_objects(app):
    ready(app)
    app.annotate(type='boxFill', x=-50, y=-40, w=200, h=150)
    pick(app, 0)
    app.key('ArrowRight')
    check((app.ann(0)['x'], app.ann(0)['y']) == (-49, -40), f"one arrow key press jumped to {app.ann(0)['x']}")


def b19_geometry_fields_are_readable(app):
    ready(app, 2560, 1440)
    app.annotate(type='box', x=1060, y=1300, w=1140, h=1120)
    pick(app, 0)
    panel = app.page.locator('#toolPopover').bounding_box()
    for key in ('x', 'y', 'w', 'h', 'rotation'):
        field = app.page.locator(f'#toolPopover input[data-ann="{key}"]')
        box = field.bounding_box()
        check(box['x'] + box['width'] <= panel['x'] + panel['width'], f'{key} is cut off by the panel')
        check(field.evaluate('el => el.scrollWidth <= el.clientWidth + 1'), f'{key} value does not fit its field')


def b20_erased_parts_can_be_restored(app):
    ready(app)
    app.annotate(type='boxFill', x=100, y=100, w=200, h=150)
    app.js("appendAnnotationErasure(state.annotations[0],{x:200,y:170},30)")
    pick(app, 0)
    button = app.page.locator('#toolPopover [data-restore-erased]')
    check(button.count() == 1, 'erased parts of an object cannot be restored after later edits')
    button.click()
    app.settle()
    check(not app.ann(0).get('erasures'), 'erased parts were not restored')


@mobile_case
def b21_mobile_draw_and_reselect(app):
    app.add(solid(1080, 2400))
    app.page.locator('[data-mobile-section="annotate"]').click()
    app.page.locator('.mobile-tool-group[data-tool-group="shape"]').click()
    app.drag(200, 400, 600, 700)
    check(app.js('state.annotations.length') == 1, 'mobile drawing failed')
    check(app.ann()['lineWidth'] * app.js('state.zoom') >= 2, 'mobile default line is too thin to see')
    x, y = app.screen(200, 550)
    app.page.touchscreen.tap(x, y)
    app.settle(150)
    check(app.js('selectedAnnotationIndex()') == 0, 'tapping the drawn shape should select it')


@mobile_case
def b21_mobile_minimap_does_not_block_drawing(app):
    app.add(solid(1080, 4800))
    app.page.locator('[data-mobile-section="annotate"]').click()
    app.page.locator('.mobile-tool-group[data-tool-group="shape"]').click()
    app.drag(700, 300, 1040, 700)
    check(app.js('state.annotations.length') == 1, 'the overview map blocks drawing on the right part of the picture')


CASES = [value for name, value in list(globals().items()) if name.startswith('b') and name[1:3].isdigit() and callable(value)]

if __name__ == '__main__':
    run_cases(CASES, 'browser_annotation_usability_check')
