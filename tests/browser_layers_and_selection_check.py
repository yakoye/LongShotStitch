#!/usr/bin/env python3
"""v2.2: layer list, groups, merging, copying between pictures, polygon/wand/feather."""
from __future__ import annotations

import json

from PIL import Image, ImageDraw

from lss_harness import check, count_color, is_green, is_red, mobile_case, png, run_cases, solid


def ready(app, width=800, height=600, marks=()):
    app.add(solid(width, height, '#ffffff', marks))
    app.tool('select')


def three(app):
    ready(app)
    app.annotate(type='boxFill', x=100, y=100, w=100, h=80, color='#ff0000', fillColor='#ff0000')
    app.annotate(type='boxFill', x=300, y=100, w=100, h=80, color='#00ff00', fillColor='#00ff00')
    app.annotate(type='text', x=500, y=100, text='hello', fontSize=30, color='#0000ff')
    app.js('renderProps()')
    app.settle()


def row(app, index):
    """List row of annotation `index`."""
    return app.page.locator(f"[data-layer-id=\"{app.ann(index)['id']}\"]")


def ids(app):
    return app.js('state.annotations.map(a=>a.id)')


# --- layer list ----------------------------------------------------------------------------

def d01_list_shows_top_object_first(app):
    three(app)
    shown = app.page.locator('[data-layer-id]').evaluate_all('els => els.map(el => el.dataset.layerId)')
    check(shown == list(reversed(ids(app))), f'wrong order: {shown}')
    check('hello' in row(app, 2).inner_text(), 'a text layer should show its content')
    row(app, 0).locator('.layer-name').click()
    check(app.js('selectedAnnotationIndex()') == 0, 'clicking a row must select the object')


def d01_hide_object(app):
    three(app)
    steps = app.js('history.length')
    row(app, 0).locator('[data-layer-hide]').click()
    app.settle()
    check(count_color(app.composition(), is_red) == 0, 'a hidden object is still exported')
    app.click(150, 140)
    check(app.js('selectedAnnotationIndex()') != 0, 'a hidden object can be clicked')
    app.undo()
    check(count_color(app.composition(), is_red) > 7000 and app.js('history.length') == steps, 'hiding cannot be undone')


def d01_lock_object(app):
    three(app)
    row(app, 0).locator('[data-layer-lock]').click()
    app.settle()
    app.drag(150, 140, 250, 300)
    check((app.ann(0)['x'], app.ann(0)['y']) == (100, 100), 'a locked object was moved')
    check(count_color(app.composition(), is_red) > 7000, 'a locked object must stay visible')
    row(app, 0).locator('.layer-name').click()
    app.key('ArrowRight')
    app.key('Delete')
    check(app.js('state.annotations.length') == 3 and app.ann(0)['x'] == 100, 'keys changed a locked object')
    app.tool('eraser')
    app.js("state.toolSettings.eraserMode='object'")
    app.drag(150, 140, 180, 150)
    check(app.js('state.annotations.length') == 3, 'the eraser removed a locked object')


def d01_locked_object_survives_everything(app):
    three(app)
    app.js('state.annotations[0].locked=true; renderProps()')
    before = app.ann(0)
    row(app, 0).locator('.layer-name').click()
    app.key('Control+x')
    app.settle(200)
    app.tool('eraser')
    app.js("state.toolSettings.eraserMode='pixel'")
    app.drag(110, 140, 190, 150)
    check(app.js('state.annotations.length') == 3 and app.ann(0) == before, f'a locked object changed: {app.ann(0)}')


def d01_rename_object(app):
    three(app)
    row(app, 1).locator('.layer-name').dblclick()
    app.page.keyboard.press('Control+a')
    app.page.keyboard.type('green <b>box</b>')
    app.page.keyboard.press('Enter')
    app.settle()
    check(app.ann(1).get('name') == 'green <b>box</b>', f"name not stored: {app.ann(1).get('name')}")
    check('green <b>box</b>' in row(app, 1).inner_text(), 'name is not shown literally')


def d01_short_window_keeps_properties_usable(app):
    app.page.set_viewport_size({'width': 1280, 'height': 640})
    three(app)
    app.click(150, 140)
    app.js('props.scrollTop=0')
    panel, layers = app.page.locator('#toolPopover').bounding_box(), app.page.locator('#layerCard').bounding_box()
    check(layers['y'] >= panel['y'] + panel['height'], f'the layer list covers the properties: {panel} {layers}')
    app.click(600, 500)
    row(app, 0).scroll_into_view_if_needed()
    box = row(app, 0).locator('.layer-name').bounding_box()
    app.page.mouse.dblclick(box['x'] + 10, box['y'] + 8)
    app.settle()
    check(app.page.locator('.layer-name-input').count() == 1, 'double click missed the row in a short window')


def d01_reorder_by_dragging(app):
    three(app)
    before = ids(app)
    grip = row(app, 0).locator('[data-layer-grip]').bounding_box()
    top = row(app, 2).bounding_box()
    app.page.mouse.move(grip['x'] + 5, grip['y'] + grip['height'] / 2)
    app.page.mouse.down()
    app.page.mouse.move(grip['x'] + 5, top['y'] + 2, steps=8)
    app.page.mouse.up()
    app.settle()
    check(ids(app) == [before[1], before[2], before[0]], f'dragging did not bring the object to the front: {ids(app)}')
    app.undo()
    check(ids(app) == before, 'reordering cannot be undone')


def d01_cutout_can_be_restored(app):
    ready(app, marks=[(100, 100, 100, 100, '#ff0000')])
    app.tool('marquee')
    app.drag(90, 90, 210, 210)
    app.settle(400)
    app.drag(150, 150, 450, 150)
    check(app.js("state.annotations.filter(a=>a.type==='cutout').length") == 1, 'setup failed')
    row(app, 0).locator('[data-layer-hide]').click()
    app.settle()
    check(count_color(app.composition(), is_red) > 19000, 'hiding the hole must bring the original back')


@mobile_case
def d01_mobile_layer_panel(app):
    app.add(solid(1080, 2400))
    app.page.locator('[data-mobile-section="annotate"]').click()
    app.annotate(type='boxFill', x=100, y=300, w=300, h=200)
    app.annotate(type='boxFill', x=500, y=300, w=300, h=200)
    app.page.locator('[data-mobile-layers]').click()
    app.settle(150)
    rows = app.page.locator('#toolPopover [data-layer-id]')
    check(rows.count() == 2 and rows.first.is_visible(), 'the layer panel did not open on mobile')
    for selector in ('[data-layer-hide]', '[data-layer-lock]', '[data-layer-grip]'):
        box = rows.first.locator(selector).bounding_box()
        check(box['width'] >= 40 and box['height'] >= 40, f'{selector} is too small for a finger: {box}')
    panel = app.page.locator('#toolPopover').bounding_box()
    check(panel['x'] >= 0 and panel['x'] + panel['width'] <= 391, f'panel overflows: {panel}')
    rows.nth(1).locator('.layer-name').click()
    check(app.js('selectedAnnotationIndex()') == 0, 'tapping a row must select the object')


@mobile_case
def d02_mobile_multi_select(app):
    app.add(solid(1080, 2400))
    app.page.locator('[data-mobile-section="annotate"]').click()
    for i in range(3):
        app.annotate(type='boxFill', x=100, y=300 + 300 * i, w=300, h=200)
    app.page.locator('[data-mobile-layers]').click()
    app.settle(150)
    panel = app.page.locator('#toolPopover')
    panel.locator('[data-layer-multi]').click()
    for i in (0, 1):
        panel.locator('[data-layer-id]').nth(i).locator('.layer-name').click()
        app.settle()
    check(sorted(app.js('pickedIndices()')) == [1, 2], f"picked {app.js('pickedIndices()')}")
    panel.locator('[data-list-action="group"]').click()
    app.settle()
    check(app.js('state.annotations.map(a=>a.id)') == ['t0', 't1', 't2'], 'grouping changed the stacking order')
    check(app.ann(1).get('groupId') and app.ann(1)['groupId'] == app.ann(2)['groupId'], 'grouping failed on mobile')


# --- several objects at once ---------------------------------------------------------------

def d02_shift_click_moves_several(app):
    three(app)
    steps = app.js('history.length')
    app.click(150, 140)
    app.click(350, 140, modifiers=['Shift'])
    check(sorted(app.js('pickedIndices()')) == [0, 1], f"picked {app.js('pickedIndices()')}")
    app.drag(150, 140, 170, 240)
    check((app.ann(0)['x'], app.ann(0)['y']) == (120, 200) and (app.ann(1)['x'], app.ann(1)['y']) == (320, 200), 'both must move together')
    check(app.ann(2)['x'] == 500, 'an object that is not selected moved')
    check(app.js('history.length') == steps + 1, 'moving several objects must be one undo step')
    app.undo()
    check(app.ann(0)['x'] == 100 and app.ann(1)['x'] == 300, 'undo did not restore both')


def d02_shift_click_removes_again(app):
    three(app)
    app.click(150, 140)
    app.click(350, 140, modifiers=['Shift'])
    app.click(350, 140, modifiers=['Shift'])
    check(app.js('pickedIndices()') == [0], f"picked {app.js('pickedIndices()')}")


def d02_group_acts_as_one(app):
    three(app)
    app.click(150, 140)
    app.click(350, 140, modifiers=['Shift'])
    app.key('Control+g')
    app.click(600, 500)
    app.click(150, 140)
    check(sorted(app.js('pickedIndices()')) == [0, 1], 'clicking a member must select the whole group')
    app.key('Delete')
    check(app.js('state.annotations.length') == 1, 'deleting must remove the whole group')
    app.undo()
    app.click(150, 140)
    app.key('Control+Shift+G')
    app.click(600, 500)
    app.click(150, 140)
    check(app.js('pickedIndices()') == [0], 'ungrouping failed')


def d02_scale_group(app):
    three(app)
    app.click(150, 140)
    app.click(350, 140, modifiers=['Shift'])
    app.settle()
    corner = app.js('pickedFrame()')
    app.drag(corner['x'] + corner['w'], corner['y'] + corner['h'], corner['x'] + corner['w'] * 1.5, corner['y'] + corner['h'] * 1.5)
    a, b = app.ann(0), app.ann(1)
    check(abs(a['w'] - 150) <= 3 and abs(b['w'] - 150) <= 3, f"not scaled: {a['w']} {b['w']}")
    check(abs((b['x'] - a['x']) - 300) <= 4, f"distance not scaled: {b['x'] - a['x']}")


def d02_merge_objects(app):
    three(app)
    before = app.composition()
    app.click(150, 140)
    app.click(350, 140, modifiers=['Shift'])
    app.key('Control+e')
    app.settle(300)
    check(app.js("state.annotations.map(a=>a.type)") == ['patch', 'text'], f"merge gave {app.js('state.annotations.map(a=>a.type)')}")
    after = app.composition()
    check(abs(count_color(after, is_red) - count_color(before, is_red)) < 250 and abs(count_color(after, is_green) - count_color(before, is_green)) < 250, 'merging changed the picture')
    app.drag(150, 140, 150, 300)
    moved = app.composition()
    check(moved.getpixel((150, 300))[0] > 200 and moved.getpixel((350, 300))[1] > 200, 'the merged object does not move as one')
    app.undo()
    app.undo()
    check(app.js('state.annotations.length') == 3, 'merging cannot be undone')


def d02_merged_mosaic_stays_opaque(app):
    image = Image.new('RGB', (600, 400), '#ffffff')
    for x in range(0, 600, 6):
        image.paste('#000000', (x, 0, x + 3, 400))
    app.add(png(image))
    app.tool('select')
    app.annotate(type='mosaic', x=100, y=100, w=200, h=100, gridSize=20, blurRadius=20)
    app.annotate(type='boxFill', x=400, y=100, w=50, h=50, color='#ff0000', fillColor='#ff0000')
    app.key('Control+a')
    app.key('Control+e')
    app.settle(300)
    result = app.composition().convert('L')
    low, high = result.crop((102, 102, 298, 198)).getextrema()
    check(low > 70 and high < 200, f'the merged mosaic shows the original: {low}..{high}')
    low, high = result.crop((310, 102, 390, 198)).getextrema()
    check(low < 10 and high > 245, 'merging covered the area between the objects')


# --- between two pictures ------------------------------------------------------------------

def two(app):
    app.add(solid(600, 400), solid(600, 400, '#eeeeee'))
    app.tool('select')
    app.annotate(type='boxFill', x=100, y=100, w=80, h=60, color='#ff0000', fillColor='#ff0000')


def d03_paste_at_pointer_on_other_picture(app):
    two(app)
    app.click(140, 130)
    app.key('Control+c')
    app.settle(200)
    x, y = app.screen(400, 650)
    app.page.mouse.move(x, y)
    app.key('Control+v')
    app.settle(300)
    a = app.ann()
    check(app.js('state.annotations.length') == 2 and abs(a['x'] + 40 - 400) <= 3 and abs(a['y'] + 30 - 650) <= 3, f"pasted at {a['x']},{a['y']}")


def d03_copy_to_next_picture(app):
    app.add(solid(600, 400), solid(1200, 800, '#eeeeee'))
    app.tool('select')
    app.annotate(type='boxFill', x=100, y=100, w=80, h=60)
    app.js('setSelectedAnnotation(0,true); renderProps()')
    app.settle()
    app.page.locator('#toolPopover [data-copy-to-next]').click()
    app.settle(150)
    a = app.ann()
    check(app.js('state.annotations.length') == 2 and (round(a['x']), round(a['y'])) == (100, 500), f"copied to {a['x']},{a['y']}")
    app.js('moveImage(1,-1)')
    app.settle(200)
    check(round(app.ann()['y']) == 100, 'the copy does not belong to the second picture')


def d03_paste_group(app):
    two(app)
    app.annotate(type='badge', x=200, y=100, fontSize=30, text='1')
    app.key('Control+a')
    app.key('Control+g')
    app.key('Control+c')
    app.settle(200)
    app.key('Control+v')
    app.settle(300)
    groups = app.js('state.annotations.map(a=>a.groupId)')
    check(len(groups) == 4 and groups[0] == groups[1] and groups[2] == groups[3] and groups[0] != groups[2], f'pasted groups: {groups}')
    check(app.ann(3)['x'] - app.ann(2)['x'] == 100, 'the pasted objects lost their arrangement')


# --- selections ----------------------------------------------------------------------------

def d04_polygon_selection(app):
    ready(app, marks=[(100, 100, 200, 200, '#ff0000')])
    app.tool('marquee')
    app.page.locator('[data-selection-shape="polygon"]').click()
    for point in ((100, 100), (300, 100), (100, 300)):
        app.click(*point)
    app.click(100, 100)
    app.settle(400)
    check(app.js('state.annotations.map(a=>a.type)') == ['cutout', 'patch'], 'closing the polygon did not lift the area')
    app.drag(150, 150, 550, 150)
    image = app.composition()
    check(is_red(*image.getpixel((550, 150))[:3]) and is_red(*image.getpixel((280, 280))[:3]), 'wrong area lifted')
    check(not is_red(*image.getpixel((120, 120))[:3]), 'the lifted area was not removed')


def d04_polygon_keys(app):
    ready(app)
    app.tool('marquee')
    app.page.locator('[data-selection-shape="polygon"]').click()
    for point in ((100, 100), (300, 100), (500, 500), (100, 300)):
        app.click(*point)
        if point == (500, 500):
            app.key('Backspace')
    app.key('Enter')
    app.settle(400)
    check(app.js('state.annotations.length') == 2 and app.ann()['w'] == 200, 'Backspace or Enter did not work')
    app.undo()
    app.tool('marquee')
    app.click(100, 100)
    app.click(300, 100)
    app.key('Escape')
    check(app.js('state.selectionDraft') is None and app.js('state.toolArmed') == 'marquee', 'Escape must cancel the polygon only')


def blob():
    image = Image.new('RGB', (600, 400), '#ffffff')
    draw = ImageDraw.Draw(image)
    draw.ellipse((100, 100, 300, 300), fill='#ff0000')
    draw.ellipse((400, 100, 500, 200), fill='#ff0000')
    return png(image)


def d04_wand_selects_connected_colour(app):
    app.add(blob())
    app.tool('marquee')
    app.page.locator('[data-selection-shape="wand"]').click()
    app.click(200, 200)
    app.settle(500)
    patch = app.ann()
    check(patch['type'] == 'patch' and abs(patch['w'] - 201) <= 4 and abs(patch['h'] - 201) <= 4, f"wand took {patch.get('w')}x{patch.get('h')}")
    app.drag(200, 200, 200, 300)
    image = app.composition()
    check(is_red(*image.getpixel((450, 150))[:3]), 'a separate area of the same colour was taken')
    check(not is_red(*image.getpixel((200, 120))[:3]), 'the original area is still there')


def d04_wand_inverse_removes_background(app):
    app.add(blob())
    app.tool('marquee')
    app.page.locator('[data-selection-shape="wand"]').click()
    app.page.locator('[data-wand-inverse]').click()
    app.js("state.toolSettings.selectionKeepSource=true")
    app.click(50, 50)
    app.settle(500)
    patch = app.ann()
    check(patch['type'] == 'patch' and abs(patch['w'] - 401) <= 4, f"inverse wand took width {patch.get('w')}")
    alpha = app.page.evaluate("""async url => { const i=new Image(); i.src=url; await i.decode(); const c=document.createElement('canvas'); c.width=i.width; c.height=i.height; const x=c.getContext('2d'); x.drawImage(i,0,0); return [x.getImageData(2,2,1,1).data[3], x.getImageData(100,100,1,1).data[3]]; }""", patch['dataUrl'])
    check(alpha[0] == 0 and alpha[1] == 255, f'background is not transparent: {alpha}')


@mobile_case
def d04_wand_and_polygon_on_mobile(app):
    app.add(blob())
    app.page.locator('[data-mobile-section="annotate"]').click()
    app.page.locator('#mobileAnnotationTools [data-tool-group="marquee"]').click()
    app.js("state.toolSettings.selectionShape='wand'; state.mobileToolPopoverOpen=false; renderToolDock()")
    app.page.touchscreen.tap(*app.screen(200, 200))
    app.settle(600)
    check(app.ann() and app.ann()['type'] == 'patch' and abs(app.ann()['w'] - 201) <= 4, 'tapping with the wand did nothing')
    app.undo()
    app.page.locator('#mobileAnnotationTools [data-tool-group="marquee"]').click()
    app.js("state.toolSettings.selectionShape='polygon'; state.mobileToolPopoverOpen=false; renderToolDock()")
    for point in ((60, 60), (340, 60), (200, 340), (62, 62)):
        app.page.touchscreen.tap(*app.screen(*point))
        app.settle()
    app.settle(500)
    check(app.ann() and app.ann()['type'] == 'patch' and app.ann()['w'] == 280, f'polygon by touch failed: {app.ann() and app.ann().get("w")}')


def d04_feather_softens_edges(app):
    ready(app, marks=[(0, 0, 800, 600, '#ff0000')])
    app.tool('marquee')
    app.js("state.toolSettings.selectionKeepSource=false; state.toolSettings.selectionFillMode='white'; state.toolSettings.selectionFeather=20; renderToolDock()")
    check(app.page.locator('[data-tool-setting="selectionFeather"]').count() == 1, 'no feather setting')
    app.drag(200, 200, 400, 400)
    app.settle(500)
    app.js("state.annotations=state.annotations.filter(a=>a.type==='cutout'); requestRender()")
    image = app.composition()
    greens = [image.getpixel((x, 300))[1] for x in (150, 200, 300)]
    check(greens[0] < 10 and 60 < greens[1] < 200 and greens[2] > 245, f'edge is not soft: {greens}')


def d04_mask_cutout_survives_undo_and_project(app):
    app.add(blob())
    app.tool('marquee')
    app.page.locator('[data-selection-shape="wand"]').click()
    app.click(200, 200)
    app.settle(500)
    check(app.js('state.annotations.map(a=>a.shape||a.type)') == ['mask', 'patch'], 'the wand did not make a mask')
    app.drag(200, 200, 200, 300)
    want = count_color(app.composition(), is_red)
    app.undo()
    app.key('Control+y')
    app.settle(200)
    check(count_color(app.composition(), is_red) == want, 'undo and redo changed the hole')
    project = app.js('snapshot()')
    app.js('state.annotations=[]; patchDataStore.clear(); patchImageCache.clear(); requestRender()')
    app.page.locator('#projectInput').set_input_files({'name': 'p.json', 'mimeType': 'application/json', 'buffer': project.encode()})
    app.settle(500)
    check(count_color(app.composition(), is_red) == want, 'the reopened project looks different')


def d05_new_fields_round_trip(app):
    three(app)
    app.js("Object.assign(state.annotations[0],{hidden:true,name:'a'}); Object.assign(state.annotations[1],{locked:true,groupId:'g'}); state.annotations[2].groupId='g'")
    data = json.loads(app.js('snapshot()'))
    app.page.locator('#projectInput').set_input_files({'name': 'p.json', 'mimeType': 'application/json', 'buffer': json.dumps(data).encode()})
    app.settle(400)
    a, b, c = (app.ann(i) for i in range(3))
    check(a['hidden'] and a['name'] == 'a' and b['locked'] and b['groupId'] == c['groupId'] == 'g', 'layer data was lost')


CASES = [value for name, value in list(globals().items()) if name.startswith('d0') and callable(value)]

if __name__ == '__main__':
    run_cases(CASES, 'browser_layers_and_selection_check')
