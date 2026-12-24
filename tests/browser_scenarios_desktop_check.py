#!/usr/bin/env python3
"""What people do with a screenshot at the computer. Real clicks and keys only. `--list` prints the scenarios."""
import io
import re

from PIL import Image

from scenario_ui import (BLUE, KINDS, NAMES, POP, buttons_problem, changed, check, hidden_sideways, noise, page_image, png, run, same,
                         scenario, solid)

SIZES = {'大窗口': (1440, 900), '远程桌面小窗口': (1280, 640), '窄窗口': (1000, 700)}
CASES = []


def add(title, **kw):
    def mark(function):
        CASES.append(scenario('电脑：' + title, **kw)(function))
        return function
    return mark


def pixel(p, x, y):
    return p.result().getpixel((x, y))


def near(colour, want, slack=40):
    return all(abs(a - b) <= slack for a, b in zip(colour, want))


def export(p, kind=None):
    before = len(p.app.downloads)
    p.tap(p.page.locator('#exportBtn'))
    if kind:
        p.tap(p.page.locator(f'[data-export-format="{kind}"]'))
    p.tap(p.page.locator('#exportDirectBtn'))
    for _ in range(80):
        if len(p.app.downloads) > before:
            break
        p.page.wait_for_timeout(50)
    check(len(p.app.downloads) > before, 'nothing was exported')
    return open(p.app.downloads[-1].path(), 'rb').read()


# --- every button ---------------------------------------------------------------------------

for label, size in SIZES.items():
    def tools(p, size=size):
        p.open()
        found = []
        for group in ['hand', 'select', 'marquee', 'shape', 'pen', 'arrow', 'text', 'badge', 'mosaic', 'eraser', 'watermark']:
            p.tool(group)
            found += [f'{group}: {x}' for x in buttons_problem(p.page, ['#desktopToolPanel', '#layerCard']) + hidden_sideways(p.page, [POP])]
        for option in ('polygon', 'wand'):
            p.tool('marquee')
            p.tap(p.page.locator(f'[data-selection-shape="{option}"]'))
            found += [f'{option}: {x}' for x in buttons_problem(p.page, ['#desktopToolPanel']) + hidden_sideways(p.page, [POP])]
        check(not found, f'{len(found)} problems, e.g. {found[:4]}')
    tools.__name__ = f'a_tool_buttons_{size[0]}'
    add(f'{label}里每个工具的每个按钮都看得全、点得到、有名称', size=size)(tools)

    def objects(p, size=size):
        p.open(page_image(), page_image(800, 500, 9))
        found = []
        for name in NAMES:
            p.draw(name, 200, 150, 320, 230)
            p.pick()
            found += [f'{name}: {x}' for x in buttons_problem(p.page, ['#desktopToolPanel', '#layerCard']) + hidden_sideways(p.page, [POP])]
            p.app.key('Delete')
            check(p.count() == 0, f'{name} was not deleted')
        check(not found, f'{len(found)} problems, e.g. {found[:4]}')
    objects.__name__ = f'a_object_buttons_{size[0]}'
    add(f'{label}里选中每种对象后，每个按钮都看得全、点得到', size=size)(objects)


@add('顶部和左侧所有按钮都看得全、点得到、有名称')
def a_top_buttons(p):
    p.open()
    found = buttons_problem(p.page, ['.topbar, header', '.mode-panel'])
    check(not found, f'{found[:4]}')


@add('同一个图标在标注界面里只有一种意思')
def a_icons_are_unique(p):
    p.open(page_image(), page_image(800, 500, 9))
    seen = {}

    def note():
        for path, name in p.page.evaluate("""()=>[...document.querySelectorAll('.topbar button,header button,.sidebar button,#toolPopover .pop-section-icon')].filter(b=>b.getBoundingClientRect().width&&b.querySelector('svg')).map(b=>[b.querySelector('svg').innerHTML,(b.closest('.pop-section-icon')?'行：'+b.closest('.pop-section').title:b.getAttribute('aria-label')||b.title||b.textContent).trim().split(/[：（(]/)[0]])"""):
            seen.setdefault(re.sub(r'\s+', ' ', path), set()).add(re.sub(r' \d+$', '', name))
    for group in ['marquee', 'shape', 'pen', 'arrow', 'text', 'badge', 'mosaic', 'eraser', 'watermark']:
        p.tool(group)
        note()
    p.app.key('Delete')
    for name in NAMES:
        p.draw(name, 200, 150, 320, 230)
        p.pick()
        note()
        p.app.key('Delete')
    allowed = [{'矩形', '矩形选区'}, {'圆形', '椭圆选区'}, {'铅笔 / 荧光笔', '铅笔'}, {'直线 / 箭头', '单箭头'}, {'复制', '复制对象'}]
    twice = [names for names in seen.values() if len(names) > 1 and not any(names <= pair for pair in allowed)]
    check(not twice, f'one icon, several meanings: {twice}')


@add('选中颜色只有一个高亮，自选颜色时预设不高亮')
def a_one_colour_is_marked(p):
    p.open()
    p.tool('shape')
    marked = lambda: p.page.evaluate("()=>[...document.querySelectorAll('#toolPopover .color-strip > *')].filter(e=>{const s=getComputedStyle(e);return e.classList.contains('active')}).length")
    check(marked() == 1, f'{marked()} colours look selected')
    p.panel().locator('.color-strip input[type=color]').fill('#7c3aed')
    p.page.locator('#toolDock [data-tool-group="pen"]').click()
    p.page.locator('#toolDock [data-tool-group="shape"]').click()
    check(marked() == 1, f'{marked()} colours look selected after choosing a custom one')
    p.draw('box')
    check(any(near(c, (124, 58, 237), 12) for _, c in p.result().getcolors(1 << 24)), 'the custom colour was not used')


@add('再点一次当前工具，属性不会消失')
def a_tool_twice(p):
    p.open()
    for group in ('shape', 'text', 'mosaic', 'watermark'):
        p.tool(group)
        p.tap(p.page.locator(f'#toolDock [data-tool-group="{group}"]'))
        check(p.page.locator(POP).is_visible(), f'the properties of {group} vanished')


# --- typical jobs ---------------------------------------------------------------------------

@add('截图打码再导出 PNG：码下的字看不出来，别处一点没变')
def b_hide_and_export(p):
    source = page_image()
    p.open(source)
    p.draw('mosaic', 100, 100, 300, 200)
    out = Image.open(io.BytesIO(export(p, 'png'))).convert('RGB')
    box, count = changed(Image.open(io.BytesIO(source)).convert('RGB'), out, 0)
    check(box[0] >= 99 and box[1] >= 99 and box[2] <= 301 and box[3] <= 201 and count > 9000, f'changed {box} {count}')


for kind in ('jpeg', 'webp', 'svg'):
    def exported(p, kind=kind):
        p.open()
        p.draw('boxFill', 200, 150, 400, 300)
        data = export(p, kind)
        if kind == 'svg':
            check(b'<svg' in data[:200] and len(data) > 2000, 'not an SVG')
        else:
            check(near(Image.open(io.BytesIO(data)).convert('RGB').getpixel((300, 220)), (254, 226, 226), 12), 'the annotation is missing')
    exported.__name__ = f'b_export_{kind}'
    add(f'加标注后导出 {kind.upper()}，标注在里面')(exported)


@add('圈重点＋箭头＋文字说明，一次做完')
def b_box_arrow_text(p):
    p.open()
    p.draw('box', 100, 100, 260, 180)
    p.draw('arrow', 420, 300, 270, 190)
    p.draw('text', 430, 300)
    check(p.app.js('state.annotations.map(a=>a.type)') == ['box', 'arrow', 'text'], 'something is missing')
    check(p.app.ann()['text'] == 'Hi 你好', p.app.ann()['text'])


@add('连续点标步骤 1、2、3，删掉 2 再标一个')
def b_steps(p):
    p.open()
    p.tool('badge')
    for x in (100, 200, 300):
        p.click(x, 100)
    check([a for a in p.app.js('state.annotations.map(a=>+a.text)')] == [1, 2, 3], 'numbers do not count up')
    p.pick(1)
    p.app.key('Delete')
    p.tool('badge')
    p.click(400, 100)
    check(p.app.js('state.annotations.map(a=>+a.text)') in ([1, 3, 4], [1, 3, 2]), str(p.app.js('state.annotations.map(a=>a.text)')))


@add('连续画三个框不用重选工具')
def b_three_boxes(p):
    p.open()
    p.kind('box')
    for i in range(3):
        p.drag(60 + i * 150, 60, 160 + i * 150, 140)
    check(p.count('box') == 3, f'{p.count()} boxes')


@add('输入两行文字，再双击改成别的')
def b_edit_text(p):
    p.open()
    p.tool('text')
    p.click(200, 200)
    p.page.keyboard.type('one')
    p.page.keyboard.press('Shift+Enter')
    p.page.keyboard.type('two')
    p.click(600, 450)
    check(p.app.ann()['text'].split('\n') == ['one', 'two'], repr(p.app.ann()['text']))
    p.tool('select')
    x, y = p.middle()
    p.page.mouse.dblclick(*p.point(x, y))
    p.app.settle()
    p.page.keyboard.press('Control+a')
    p.type('three')
    check(p.count() == 1 and p.app.ann()['text'] == 'three', repr(p.app.ann()['text']))


@add('打字时改颜色和字号，光标不丢，字接着打')
def b_style_while_typing(p):
    p.open()
    p.tool('text')
    p.click(200, 200)
    p.page.keyboard.type('ab')
    p.choose('color', BLUE)
    p.tap(p.panel().locator('[data-ann-step="fontSize"][data-delta="2"]'))
    p.type('cd')
    a = p.app.ann()
    check(a['text'] == 'abcd' and a['color'] == BLUE, f"{a['text']} {a['color']}")


@add('打完字直接点别的工具，字还在')
def b_text_then_tool(p):
    p.open()
    p.tool('text')
    p.click(200, 200)
    p.type('kept', finish=False)
    p.tool('arrow')
    check(p.count() == 1 and p.app.ann()['text'] == 'kept', 'the text was lost')


@add('打完字直接导出，字在图里')
def b_text_then_export(p):
    p.open()
    clean = p.result()
    p.tool('text')
    p.click(200, 200)
    p.type('kept', finish=False)
    out = Image.open(io.BytesIO(export(p, 'png'))).convert('RGB')
    check(changed(clean, out)[1] > 100, 'the exported picture has no text')


@add('打字时按 Delete、方向键、字母，只影响文字')
def b_keys_while_typing(p):
    p.open()
    p.draw('box')
    p.tool('text')
    p.click(500, 400)
    p.page.keyboard.type('vraxt')
    p.page.keyboard.press('ArrowLeft')
    p.page.keyboard.press('Delete')
    p.page.keyboard.press('Control+Enter')
    p.app.settle()
    check(p.app.ann()['text'] == 'vrax' and p.count() == 2 and p.app.js('state.toolArmed') == 'text', f"{p.app.ann()['text']} {p.count()} {p.app.js('state.toolArmed')}")


@add('点了文字工具又不想写了，不留空对象')
def b_no_empty_text(p):
    p.open()
    p.tool('text')
    p.click(200, 200)
    p.click(500, 400)
    p.tool('select')
    check(p.count() == 0, 'an empty text stays behind')


@add('画错了连撤三步再重做两步，再画新的')
def b_undo_redo(p):
    p.open()
    p.kind('box')
    for i in range(3):
        p.drag(60 + i * 150, 60, 160 + i * 150, 140)
    for _ in range(3):
        p.app.key('Control+z')
    check(p.count() == 0, f'{p.count()} left')
    p.app.key('Control+y')
    p.app.key('Control+Shift+Z')
    check(p.count() == 2, f'{p.count()} after redo')
    p.draw('arrow', 100, 300, 300, 400)
    check(p.count() == 3 and p.page.locator('#redoBtn').is_disabled(), 'redo should be over after drawing')


@add('选中后按 Delete 删除，方向键微调，Shift 加速')
def b_keys(p):
    p.open()
    p.draw('box')
    p.pick()
    p.app.key('ArrowRight')
    p.app.key('Shift+ArrowDown')
    check((p.app.ann()['x'], p.app.ann()['y']) == (201, 160), f"{p.app.ann()['x']},{p.app.ann()['y']}")
    p.app.key('Delete')
    check(p.count() == 0, 'not deleted')


@add('复制后连粘三次，三份错开不重叠')
def b_paste_three(p):
    p.open()
    p.draw('box', 100, 100, 200, 160)
    p.pick()
    p.app.key('Control+c')
    p.app.settle(200)
    for _ in range(3):
        p.app.key('Control+v')
        p.app.settle(350)
    spots = {tuple(v) for v in p.app.js('state.annotations.map(a=>[a.x,a.y])')}
    check(p.count() == 4 and len(spots) == 4, f'{p.count()} objects at {spots}')


@add('剪切再粘贴，还是一个')
def b_cut_paste(p):
    p.open()
    p.draw('box', 100, 100, 200, 160)
    p.pick()
    p.app.key('Control+x')
    p.app.settle(200)
    check(p.count() == 0, 'cut left it there')
    p.app.key('Control+v')
    p.app.settle(900)
    check(p.count() == 1, f'{p.count()} after pasting')


@add('Ctrl+D 原地再来一个')
def b_ctrl_d(p):
    p.open()
    p.draw('box', 100, 100, 200, 160)
    p.pick()
    p.app.key('Control+d')
    check(p.count() == 2, f'{p.count()} objects')


@add('按住 Alt 拖出一个副本')
def b_alt_drag(p):
    p.open()
    p.draw('boxFill', 100, 100, 200, 160)
    p.pick()
    p.page.keyboard.down('Alt')
    p.drag(150, 130, 350, 330)
    p.page.keyboard.up('Alt')
    check(sorted(p.app.js('state.annotations.map(a=>a.x)')) == [100, 300], str(p.app.js('state.annotations.map(a=>a.x)')))


@add('按住 Shift 画正方形、正圆、水平线')
def b_shift(p):
    p.open()
    for name in ('box', 'circle', 'line'):
        p.kind(name)
        p.page.keyboard.down('Shift')
        p.drag(100, 100, 300, 130 if name == 'line' else 220)
        p.page.keyboard.up('Shift')
        a = p.app.ann()
        check(a['h'] == 0 if name == 'line' else abs(a['w']) == abs(a['h']), f"{name}: {a['w']}x{a['h']}")
        p.app.key('Control+z')


@add('放大看细节时画的框，位置照样准')
def b_zoom_then_draw(p):
    p.open()
    p.page.mouse.move(*p.point(300, 200))
    p.page.keyboard.down('Control')
    for _ in range(8):
        p.page.mouse.wheel(0, -120)
    p.page.keyboard.up('Control')
    p.app.settle()
    p.draw('box', 260, 180, 340, 240)
    a = p.app.ann()
    check(max(abs(a['x'] - 260), abs(a['y'] - 180), abs(a['w'] - 80), abs(a['h'] - 60)) <= 1, f"{a['x']},{a['y']} {a['w']}x{a['h']}")


@add('按住空格临时拖动画面，松开继续画')
def b_space_pan(p):
    p.open(page_image(800, 3000))
    p.kind('box')
    start = p.app.js('({...state.pan})')
    p.page.keyboard.down('Space')
    p.drag(300, 500, 300, 300)
    p.page.keyboard.up('Space')
    check(p.count() == 0 and p.app.js('state.pan.y') < start['y'] - 60, 'space did not pan')
    p.drag(100, 500, 200, 600)
    check(p.count('box') == 1, 'the tool was lost')


@add('按住鼠标中键拖动画面')
def b_middle_pan(p):
    p.open(page_image(800, 3000))
    p.kind('box')
    start = p.app.js('({...state.pan})')
    x, y = p.point(300, 500)
    p.page.mouse.move(x, y)
    p.page.mouse.down(button='middle')
    p.page.mouse.move(x, y - 80, steps=4)
    p.page.mouse.up(button='middle')
    p.app.settle()
    check(p.count() == 0 and abs(p.app.js('state.pan.y') - start['y'] + 80) <= 2, 'the middle button did not pan')


@add('用手形工具拖动画面后再画，位置准')
def b_hand(p):
    p.open()
    p.tool('hand')
    p.drag(300, 200, 260, 160)
    p.draw('box', 260, 180, 340, 240)
    check((p.app.ann()['x'], p.app.ann()['y']) == (260, 180), 'wrong place')


@add('按字母键快速换工具')
def b_letter_keys(p):
    p.open()
    for key, group in {'r': 'shape', 'a': 'arrow', 't': 'text', 'p': 'pen', 'n': 'badge', 'm': 'mosaic', 'e': 'eraser', 'h': 'hand', 's': 'marquee', 'v': 'select'}.items():
        p.app.key(key)
        check(p.app.js('state.toolSettings.group') == group, f'{key} gives {p.app.js("state.toolSettings.group")}')


@add('抠出 A 图一块，盖到 B 图上')
def b_patch_across(p):
    p.open(solid(600, 400, '#ffffff', [(100, 100, 100, 80, '#ff0000')]), solid(600, 400, '#dbeafe'))
    p.tool('marquee')
    p.drag(100, 100, 200, 180)
    p.app.settle(500)
    p.drag(150, 140, 300, 640)
    check(near(pixel(p, 300, 640), (255, 0, 0), 5), 'the piece is not on the second picture')
    check(not near(pixel(p, 150, 140), (255, 0, 0), 5), 'the original is still there')


@add('抠图选“复制一份”，原图不动')
def b_keep_source(p):
    p.open(solid(600, 400, '#ffffff', [(100, 100, 100, 80, '#ff0000')]))
    p.tool('marquee')
    p.tap(p.page.locator('[data-selection-keep]'))
    p.drag(100, 100, 200, 180)
    p.app.settle(500)
    p.drag(150, 140, 400, 300)
    check(near(pixel(p, 400, 300), (255, 0, 0), 5) and near(pixel(p, 150, 140), (255, 0, 0), 5), 'not two copies')


@add('魔棒抠一块色块移走')
def b_wand(p):
    p.open(solid(600, 400, '#ffffff', [(100, 100, 100, 80, '#ff0000')]))
    p.tool('marquee')
    p.tap(p.page.locator('[data-selection-shape="wand"]'))
    p.click(150, 140)
    p.app.settle(500)
    p.drag(150, 140, 400, 300)
    check(near(pixel(p, 400, 300), (255, 0, 0), 5) and not near(pixel(p, 150, 140), (255, 0, 0), 5), 'the area did not move')


@add('多边形抠图，点错退一步')
def b_polygon(p):
    p.open(solid(600, 400, '#ff0000'))
    p.tool('marquee')
    p.tap(p.page.locator('[data-selection-shape="polygon"]'))
    for spot in ((100, 100), (300, 100), (550, 390), (100, 300)):
        p.click(*spot)
        if spot == (550, 390):
            p.app.key('Backspace')
    p.click(100, 100)
    p.app.settle(500)
    check(p.count('patch') == 1 and p.app.ann()['w'] == 200, f"{p.app.ann() and p.app.ann().get('w')}")


@add('抠图后把原位补成白色')
def b_fill_hole(p):
    p.open(solid(600, 400, '#ff0000'))
    p.tool('marquee')
    p.drag(100, 100, 200, 180)
    p.app.settle(500)
    p.tap(p.panel().locator('[data-cutout-fill-mode="black"]'))
    p.drag(150, 140, 400, 300)
    check(near(pixel(p, 150, 140), (17, 24, 39), 6), f'{pixel(p, 150, 140)}')


@add('荧光笔划过文字，字仍然看得清')
def b_highlight(p):
    p.open(solid(600, 400, '#ffffff', [(100, 190, 200, 20, '#111111')]))
    p.kind('highlight')
    p.width(32)
    p.drag(80, 200, 320, 200)
    dark, light = pixel(p, 200, 200), pixel(p, 90, 200)
    check(sum(light) - sum(dark) > 300, f'text {dark} on {light}')


@add('局部擦掉一段铅笔线，再恢复')
def b_erase(p):
    p.open()
    p.draw('pen', 100, 200, 500, 200)
    first = p.result()
    p.tool('eraser')
    p.drag(300, 180, 300, 220)
    check(p.count() == 1 and changed(first, p.result())[1] > 20, 'nothing was erased')
    p.tool('select')
    p.click(150, 200)
    p.tap(p.panel().locator('[data-restore-erased]'))
    same(first, p.result(), 'not restored')


@add('整个擦掉一个对象')
def b_erase_object(p):
    p.open()
    p.draw('box')
    p.draw('arrow', 450, 400, 600, 500)
    p.tool('eraser')
    p.choose('eraserMode', 'object')
    p.drag(190, 220, 210, 230)
    check(p.app.js('state.annotations.map(a=>a.type)') == ['arrow'], 'wrong object erased')


@add('加铺满水印，再改回单个，再删掉')
def b_watermark(p):
    p.open()
    clean = p.result()
    p.tool('watermark')
    p.choose('layoutMode', 'grid')
    check(changed(clean, p.result())[1] > 1000, 'no watermark')
    p.choose('layoutMode', 'single')
    p.app.key('Delete')
    if p.count():
        p.tap(p.panel().locator('#deleteAnnotationBtnFloat'))
    same(clean, p.result(), 'the watermark stays')


@add('水印随机排布，点“换一种”就变')
def b_watermark_random(p):
    p.open()
    p.tool('watermark')
    p.choose('layoutMode', 'random')
    first = p.result()
    p.tap(p.panel().locator('[data-watermark-shuffle]'))
    check(changed(first, p.result())[1] > 200, 'the arrangement did not change')


@add('用滑块改透明度')
def b_opacity(p):
    p.open(solid(600, 400))
    p.draw('boxFill')
    p.pick()
    slider = p.panel().locator('input[type=range][data-ann="opacity"]')
    box = slider.bounding_box()
    p.page.mouse.click(box['x'] + box['width'] * .5, box['y'] + box['height'] / 2)
    p.app.settle()
    a = p.app.ann()['opacity']
    check(.35 < a < .7, f'opacity {a}')
    colour = pixel(p, 300, 220)
    p.app.key('Escape')
    p.undo()
    check(p.app.ann()['opacity'] == 1 and colour[1] > 110, f'{p.app.ann()["opacity"]} {colour}')


@add('在数字框里填坐标、宽高、角度')
def b_numbers(p):
    p.open()
    p.draw('box')
    p.pick()
    for key, value in (('x', 50), ('y', 60), ('w', 300), ('h', 120), ('rotation', 15)):
        field = p.panel().locator(f'input[data-ann="{key}"]')
        field.fill(str(value))
        field.press('Tab')
    a = p.app.ann()
    check([round(a[k]) for k in ('x', 'y', 'w', 'h', 'rotation')] == [50, 60, 300, 120, 15], str(a))


@add('方框改圆形、改实心，再改回来')
def b_change_shape(p):
    p.open()
    p.draw('box')
    first = p.result()
    p.pick()
    p.choose('type', 'circle')
    check(p.app.ann()['type'] == 'circle', p.app.ann()['type'])
    p.choose('type', 'circleFill')
    check(p.app.ann()['type'] == 'circleFill', p.app.ann()['type'])
    p.choose('type', 'circle')
    p.choose('type', 'box')
    same(first, p.result(), 'not the same box again')


@add('箭头反向，改成直线，再改成双箭头')
def b_change_arrow(p):
    p.open()
    p.draw('arrow')
    first = p.result()
    p.pick()
    p.tap(p.panel().locator('[data-reverse-arrow]'))
    check(changed(first, p.result())[1] > 40, 'the arrow did not turn round')
    p.choose('type', 'line')
    p.choose('type', 'doubleArrow')
    check(p.app.ann()['type'] == 'doubleArrow', p.app.ann()['type'])


@add('文字竖排加描边，再关掉')
def b_text_style(p):
    p.open()
    p.draw('text')
    first = p.result()
    p.pick()
    for title in ('竖排',):
        p.tap(p.panel().locator(f'button[title^="{title}"]'))
        check(changed(first, p.result())[1] > 40, f'{title} does nothing')
        p.tap(p.panel().locator(f'button[title^="{title}"]'))
        same(first, p.result(), f'{title} cannot be turned off')


@add('黑底上的黑字加白描边，变得看得清')
def b_text_outline(p):
    p.open(solid(600, 400, '#222222'))
    p.draw('text')
    first = p.result()
    p.pick()
    p.tap(p.panel().locator('button[title="描边"]'))
    check(changed(first, p.result())[1] > 100, 'no outline')
    p.tap(p.panel().locator('button[title="描边"]'))
    same(first, p.result(), 'the outline cannot be turned off')


@add('改标号的数字')
def b_badge_number(p):
    p.open()
    p.draw('badge')
    first = p.result()
    p.pick()
    p.panel().locator('input[data-ann="text"]').fill('27')
    p.app.settle()
    check(str(p.app.ann()['text']) == '27' and changed(first, p.result())[1] > 20, str(p.app.ann()['text']))


@add('选好颜色和粗细，之后画的都用它')
def b_defaults(p):
    p.open()
    p.tool('shape')
    p.choose('color', BLUE)
    p.width(12)
    p.draw('box', 100, 100, 200, 160)
    p.draw('circle', 300, 100, 400, 160)
    check(p.app.js('state.annotations.map(a=>[a.color,a.lineWidth])') == [[BLUE, 12], [BLUE, 12]], str(p.app.js('state.annotations.map(a=>[a.color,a.lineWidth])')))


@add('选“填充”后能直接挑填充颜色，画出来就是它')
def b_fill_colour(p):
    p.open(solid(600, 400))
    p.tool('shape')
    p.choose('shapeFill', 'toggle')
    p.choose('fillColor', '#dbeafe')
    p.drag(100, 100, 300, 200)
    check(near(pixel(p, 200, 150), (219, 234, 254), 6), f'{pixel(p, 200, 150)}')


@add('先调透明度再画，画出来就是半透明')
def b_tool_opacity(p):
    p.open(solid(600, 400))
    p.tool('shape')
    p.choose('shapeFill', 'toggle')
    p.choose('fillColor', '#111827')
    box = p.panel().locator('.opacity-range').bounding_box()
    p.page.mouse.click(box['x'] + box['width'] * .5, box['y'] + box['height'] / 2)
    p.drag(100, 100, 300, 200)
    check(90 < pixel(p, 200, 150)[0] < 190, f'{pixel(p, 200, 150)}')


@add('多选、成组、一起移动，再解组单独移动')
def b_group(p):
    p.open()
    p.draw('boxFill', 100, 100, 180, 160)
    p.draw('boxFill', 300, 100, 380, 160)
    p.tool('select')
    p.click(140, 130)
    p.click(340, 130, modifiers=['Shift'])
    p.tap(p.page.locator('#toolPopover [data-group-action="group"]'))
    p.click(600, 500)
    p.drag(140, 130, 140, 330)
    check(p.app.js('state.annotations.map(a=>a.y)') == [300, 300], str(p.app.js('state.annotations.map(a=>a.y)')))
    p.tap(p.page.locator('#toolPopover [data-group-action="ungroup"]'))
    p.click(600, 500)
    p.drag(140, 330, 140, 130)
    check(p.app.js('state.annotations.map(a=>a.y)') == [100, 300], str(p.app.js('state.annotations.map(a=>a.y)')))


@add('隐藏一个标注再导出，图里没有它')
def b_hide(p):
    p.open()
    clean = p.result()
    p.draw('boxFill')
    p.tap(p.page.locator('[data-layer-hide]'))
    out = Image.open(io.BytesIO(export(p, 'png'))).convert('RGB')
    same(clean, out, 'the hidden object was exported')


@add('大框里的小对象点得中，不会总选到外面的大框')
def b_hollow(p):
    p.open()
    p.draw('box', 200, 200, 300, 260)
    p.draw('box', 100, 100, 500, 400)
    p.tool('select')
    p.click(250, 230)
    check(p.app.js('selectedAnnotationIndex()') == 0, 'the small one inside cannot be selected')
    p.click(400, 350)
    check(p.app.js('selectedAnnotationIndex()') == 1, 'the big one cannot be selected')


@add('去调拼接线再回来，标注和工具都还在')
def b_modes(p):
    p.open(page_image(), page_image(800, 500, 9))
    p.draw('box')
    before = p.result()
    p.go('stitch')
    p.go('annotate')
    same(before, p.result(), 'the annotation changed')
    check(p.app.js('state.toolArmed') not in (None, ''), 'no tool')
    p.drag(500, 300, 600, 400)
    check(p.count() == 2, 'the tool was lost')


@add('箭头从第一张图指到第二张图')
def b_across(p):
    p.open(page_image(600, 400), page_image(600, 400, 9))
    p.draw('arrow', 100, 300, 300, 600)
    a = p.app.ann()
    check((a['x'], a['y'], a['w'], a['h']) == (100, 300, 200, 300), str(a))


@add('清空后反悔，一次撤销全回来')
def b_clear_undo(p):
    p.open()
    p.draw('box')
    before = p.result()
    p.tap(p.page.locator('#clearBtn'))
    check(p.app.js('state.images.length') == 0, 'not cleared')
    p.undo()
    p.app.settle(300)
    same(before, p.result(), 'not everything came back')


@add('标注模式下粘贴截图，变成可以移动的贴片')
def b_paste_picture(p):
    p.open()
    p.page.evaluate("""async()=>{const c=document.createElement('canvas');c.width=120;c.height=80;const x=c.getContext('2d');x.fillStyle='#00aa00';x.fillRect(0,0,120,80);const b=await new Promise(r=>c.toBlob(r));await navigator.clipboard.write([new ClipboardItem({'image/png':b})])}""")
    p.app.key('Control+v')
    p.app.settle(500)
    check(p.count('patch') == 1, 'no patch')
    x, y = p.middle()
    p.drag(x, y, x - 100, y - 50)
    check(near(pixel(p, int(x - 100), int(y - 50)), (0, 170, 0), 8), 'the patch did not move')


@add('粘贴一段文字，直接变成文字标注')
def b_paste_text(p):
    p.open()
    p.page.evaluate("navigator.clipboard.writeText('粘贴的文字')")
    p.app.key('Control+v')
    p.app.settle(500)
    check(p.count('text') == 1 and p.app.ann()['text'] == '粘贴的文字', f'{p.count()} objects')


@add('剪贴板里有旧文字时，复制标注后立刻粘贴，出来的是标注')
def b_paste_right_after_copy(p):
    p.open()
    p.page.evaluate("navigator.clipboard.writeText('旧文字')")
    p.draw('boxFill', 100, 100, 200, 160)
    p.pick()
    p.app.key('Control+c')
    p.app.key('Control+v')
    p.app.settle(900)
    check(p.app.js('state.annotations.map(a=>a.type)') == ['boxFill', 'boxFill'], str(p.app.js('state.annotations.map(a=>a.type)')))


@add('画完马上滚轮翻页，对象跟着图走')
def b_scroll(p):
    p.open(page_image(800, 3000))
    p.draw('box', 200, 150, 400, 300)
    before = p.app.ann()
    p.page.mouse.move(*p.point(300, 300))
    p.page.mouse.wheel(0, 300)
    p.app.settle()
    check(p.app.ann() == before, 'scrolling changed the object')
    p.draw('arrow', 200, 700, 400, 800)
    check((p.app.ann()['x'], p.app.ann()['y']) == (200, 700), 'drawn in the wrong place after scrolling')


# --- interrupted, clumsy or odd -------------------------------------------------------------

def half_drawn(p, name='box'):
    p.kind(name)
    p.page.mouse.move(*p.point(200, 150))
    p.page.mouse.down()
    p.page.mouse.move(*p.point(400, 300), steps=5)


for key, title in (('Escape', '按 Esc'), ('Control+z', '按撤销')):
    def stop(p, key=key):
        p.open()
        p.draw('circle', 500, 100, 600, 200)
        clean = p.result()
        half_drawn(p)
        p.page.keyboard.press(key)
        p.page.mouse.move(*p.point(450, 350), steps=3)
        p.page.mouse.up()
        p.app.settle()
        same(clean, p.result(), 'the unfinished box stays or the finished one is gone')
        check(p.count() == 1, f'{p.count()} objects')
        p.drag(100, 300, 200, 400)
        check(p.count() == 2, 'drawing no longer works')
    stop.__name__ = f'c_stop_{key.replace("+", "_")}'
    add(f'画到一半{title}，这一笔作废，之前的还在')(stop)


@add('拖对象到一半按 Esc，回到原处')
def c_escape_move(p):
    p.open()
    p.draw('boxFill')
    first = p.result()
    p.pick()
    p.page.mouse.move(*p.point(300, 220))
    p.page.mouse.down()
    p.page.mouse.move(*p.point(500, 400), steps=5)
    p.page.keyboard.press('Escape')
    p.page.mouse.up()
    p.app.settle()
    same(first, p.result(), 'it stayed moved')


@add('用绘制工具只点一下不拖，不留小碎片')
def c_click_only(p):
    p.open()
    clean = p.result()
    for name in ('box', 'arrow', 'mosaic', 'line'):
        p.kind(name)
        p.click(300, 200)
    check(p.count() == 0, f'{p.app.js("state.annotations.map(a=>a.type)")} left')
    same(clean, p.result(), 'something was drawn')


@add('铅笔点一下，留一个点')
def c_dot(p):
    p.open()
    clean = p.result()
    p.kind('pen')
    p.click(300, 200)
    check(changed(clean, p.result())[1] > 8, 'no dot')


@add('从图外拖到图里画框，不出错')
def c_from_outside(p):
    p.open()
    p.kind('box')
    p.drag(-30, -30, 200, 150)
    check(p.count() == 1, 'nothing drawn')


@add('反方向拖（右下到左上）画框和箭头')
def c_backwards(p):
    p.open()
    for name in ('box', 'arrow'):
        clean = p.result()
        p.draw(name, 400, 300, 200, 150)
        box, _ = changed(clean, p.result())
        check(box and box[0] >= 185 and box[2] <= 415, f'{name}: {box}')
        p.pick()
        p.app.key('Delete')
        check(p.count() == 0, f'{name} cannot be selected')


@add('右键点画布，不会画东西')
def c_right_click(p):
    p.open()
    p.kind('box')
    x, y = p.point(200, 150)
    p.page.mouse.move(x, y)
    p.page.mouse.down(button='right')
    p.page.mouse.move(x + 80, y + 60)
    p.page.mouse.up(button='right')
    check(p.count() == 0, 'the right button draws')


@add('画的时候鼠标跑出窗口再回来松开')
def c_leave_window(p):
    p.open()
    p.kind('box')
    p.page.mouse.move(*p.point(200, 150))
    p.page.mouse.down()
    p.page.mouse.move(1439, 899, steps=4)
    p.page.mouse.move(*p.point(400, 300), steps=4)
    p.page.mouse.up()
    p.app.settle()
    check(p.count() == 1 and abs(p.app.ann()['w'] - 200) <= 2, f"{p.count()}")


@add('双击图形不会多出对象')
def c_double_click(p):
    p.open()
    p.draw('boxFill')
    p.tool('select')
    p.page.mouse.dblclick(*p.point(300, 220))
    p.app.settle()
    check(p.count() == 1, f'{p.count()}')


@add('选中对象时把窗口拉小，按钮仍然都点得到')
def c_resize_window(p):
    p.open()
    p.draw('box')
    p.pick()
    p.page.set_viewport_size({'width': 1100, 'height': 620})
    p.app.settle(200)
    found = buttons_problem(p.page, ['#desktopToolPanel', '#layerCard'])
    check(not found and p.app.js('selectedAnnotationIndex()') == 0, f'{found[:3]}')


@add('在图层改名框里打字母，不会换工具也不会删对象')
def c_rename_keys(p):
    p.open()
    p.draw('box')
    p.tool('select')
    p.page.locator('.layer-name').dblclick()
    p.page.keyboard.press('Control+a')
    p.page.keyboard.type('hot mat')
    p.page.keyboard.press('Backspace')
    p.page.keyboard.press('Enter')
    p.app.settle()
    check(p.count() == 1 and p.app.ann().get('name') == 'hot ma' and p.app.js('state.toolArmed') == 'select', f"{p.app.ann().get('name')} {p.app.js('state.toolArmed')}")


@add('填完数字框后按 Ctrl+Z，撤销的是这次修改')
def c_undo_from_number(p):
    p.open()
    p.draw('box')
    p.pick()
    field = p.panel().locator('input[data-ann="x"]')
    field.fill('50')
    field.press('Enter')
    p.app.key('Control+z')
    check(p.app.ann()['x'] == 200, f"x is {p.app.ann()['x']}")


@add('粗细菜单打开时点画布，菜单收起')
def c_menu_closes(p):
    p.open()
    p.tool('shape')
    p.tap(p.panel().locator('[data-width-picker]'))
    check(p.page.locator('.width-picker-menu').is_visible(), 'no menu')
    p.click(600, 500)
    check(p.page.locator('.width-picker-menu').count() == 0, 'the menu stays')


@add('打开放大镜时照样能画')
def c_loupe(p):
    p.open()
    p.tap(p.page.locator('#desktopLoupeBtn'))
    p.draw('box', 100, 350, 200, 450)
    check(p.count() == 1, 'cannot draw')


@add('30 个对象时，选中、撤销都正常')
def c_many(p):
    p.open()
    p.tool('badge')
    for i in range(30):
        p.page.mouse.click(*p.point(60 + (i % 10) * 70, 60 + (i // 10) * 120))
    p.app.settle(200)
    check(p.count() == 30, f'{p.count()}')
    p.pick(12)
    p.app.key('Delete')
    p.undo()
    check(p.count() == 30 and p.app.ann(12)['text'] in ('13', 13), 'undo put it elsewhere')


if __name__ == '__main__':
    run(CASES, 'browser_scenarios_desktop_check')
