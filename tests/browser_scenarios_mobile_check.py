#!/usr/bin/env python3
"""What people do with a screenshot on a phone. Real touches only. `--list` prints the scenarios."""
import io

from PIL import Image

from scenario_ui import BLUE, NAMES, POP, buttons_problem, changed, check, hidden_sideways, page_image, run, same, scenario, solid

SIZES = {'小屏手机': (360, 640), '普通手机': (390, 844), '大屏手机': (430, 932)}
TOOLS = ['hand', 'select', 'marquee', 'shape', 'pen', 'arrow', 'text', 'badge', 'mosaic', 'eraser', 'watermark']
CASES = []


def add(title, **kw):
    def mark(function):
        CASES.append(scenario('手机：' + title, mobile=True, **kw)(function))
        return function
    return mark


def quick(p, name):
    p.tap(p.page.locator(f'[data-quick="{name}"]'))


def box(p, selector):
    return p.page.locator(selector).first.bounding_box()


def overlap(a, b):
    return a and b and a['x'] < b['x'] + b['width'] and b['x'] < a['x'] + a['width'] and a['y'] < b['y'] + b['height'] and b['y'] < a['y'] + a['height']


def object_box(p, index=-1):
    b = p.app.js(f'annotationTransformBounds(state.annotations.at({index}))')
    (x1, y1), (x2, y2) = p.point(b['x'], b['y']), p.point(b['x'] + b['w'], b['y'] + b['h'])
    return {'x': x1, 'y': y1, 'width': x2 - x1, 'height': y2 - y1}


def small(p, selector, least=40):
    """Buttons a thumb cannot hit reliably."""
    return p.page.evaluate("""([selector,least])=>[...document.querySelectorAll(selector)].map(e=>[e.getAttribute('aria-label')||e.title||e.textContent.trim(),e.getBoundingClientRect()]).filter(([n,r])=>r.width&&(r.height<least-4||r.width<34)).map(([n,r])=>n+' '+Math.round(r.width)+'x'+Math.round(r.height))""", [selector, least])


# --- every button ---------------------------------------------------------------------------

for label, size in SIZES.items():
    def tools(p, size=size):
        p.open()
        found = buttons_problem(p.page, ['.topbar', '#mobilePrimaryNav', '#mobileAnnotationTools'])
        found += [f'too small: {x}' for x in small(p, '.topbar button, #mobileAnnotationTools button', 38)]
        for group in TOOLS[2:]:
            p.tool(group)
            p.panel()
            found += [f'{group}: {x}' for x in buttons_problem(p.page, [POP]) + hidden_sideways(p.page, [POP]) + small(p, f'{POP} button')]
        for option in ('polygon', 'wand'):
            p.tool('marquee')
            p.tap(p.panel().locator(f'[data-selection-shape="{option}"]'))
            found += [f'{option}: {x}' for x in buttons_problem(p.page, [POP]) + hidden_sideways(p.page, [POP])]
        check(not found, f'{len(found)} problems, e.g. {found[:4]}')
    tools.__name__ = f'a_tool_buttons_{size[0]}'
    add(f'{label}（{size[0]}×{size[1]}）每个工具的每个按钮都看得全、按得准', size=size)(tools)

    def objects(p, size=size):
        p.open(page_image(), page_image(800, 500, 9))
        found = []
        for name in NAMES:
            p.draw(name, 200, 150, 320, 230)
            p.pick()
            found += [f'{name}: {x}' for x in buttons_problem(p.page, ['#quickBar']) + small(p, '#quickBar button', 44)]
            p.panel()
            found += [f'{name}: {x}' for x in buttons_problem(p.page, [POP]) + hidden_sideways(p.page, [POP]) + small(p, f'{POP} button')]
            p.tap(p.page.locator('#deleteAnnotationBtnFloat'))
            check(p.count() == 0, f'{name} was not deleted')
        check(not found, f'{len(found)} problems, e.g. {found[:4]}')
    objects.__name__ = f'a_object_buttons_{size[0]}'
    add(f'{label}选中每种对象后，每个按钮都看得全、按得准', size=size)(objects)

for mode, title in (('single', '单个'), ('grid', '平铺'), ('random', '随机')):
    def watermark(p, mode=mode):
        p.open()
        p.tool('watermark')
        p.choose('layoutMode', mode)
        found = buttons_problem(p.page, [POP]) + hidden_sideways(p.page, [POP]) + small(p, f'{POP} button')
        check(not found, f'{found[:4]}')
    watermark.__name__ = f'a_watermark_{mode}'
    add(f'水印“{title}”的全部设置都看得全、按得准', size=(360, 640))(watermark)


# --- nothing in the way ---------------------------------------------------------------------

@add('打开属性时不挡住选中的对象')
def b_panel_keeps_object(p):
    p.open()
    for name, y in (('box', 60), ('arrow', 300), ('boxFill', 460)):
        p.draw(name, 200, y, 400, y + 90)
        p.pick()
        p.panel()
        p.app.settle(150)
        check(not overlap(object_box(p), box(p, POP)), f'{name} at {y} is under its properties')


@add('选中屏幕底部的对象，快捷栏自动让开')
def b_quick_bar_moves(p):
    p.open(page_image(800, 1500))
    y = p.app.js('screenToWorld(0,stageWrap.clientHeight-60).y')
    p.draw('boxFill', 200, y - 80, 500, y)
    p.pick()
    check(not overlap(object_box(p), box(p, '#quickBar')), 'the quick bar covers the object')


@add('横屏时上下没空间，快捷栏让到对象旁边', size=(740, 360))
def b_quick_bar_beside(p):
    p.open(page_image(800, 1500))
    for x in (40, 440):
        p.draw('boxFill', x, 40, x + 300, 200)
        p.pick()
        check(not overlap(object_box(p), box(p, '#quickBar')), f'the quick bar covers the object at {x}')


@add('长图标注时没有小地图挡住图片，移动画面时才出现')
def b_navigator(p):
    p.open(page_image(800, 4000))
    p.tool('shape')
    check(not p.page.locator('#miniMap').is_visible(), 'the navigator hides the picture')
    p.kind('box')
    clean = p.result()
    p.drag(640, 60, 780, 160)
    check(p.count('box') == 1 and changed(clean, p.result())[1] > 100, 'cannot draw at the top right')
    p.tool('hand')
    p.app.settle(100)
    check(p.page.locator('#miniMap').is_visible(), 'no navigator while moving around')


@add('提示文字不挡底部工具栏和快捷栏')
def b_toast(p):
    p.open()
    p.draw('box')
    p.pick()
    quick(p, 'copy')
    p.app.js("toast('一条比较长的提示文字，看看会不会挡住下面的按钮')")
    p.app.settle(300)
    for part in ('#mobileContextBar', '#quickBar', '.topbar'):
        check(not overlap(box(p, '#toast'), box(p, part)), f'the message covers {part}')


@add('底部当前工具始终在可见范围内')
def b_active_tool_visible(p):
    p.open()
    for group in TOOLS + TOOLS[::-1]:
        p.tool(group)
        p.app.settle(450)
        b = box(p, f'#mobileAnnotationTools [data-tool-group="{group}"]')
        check(b['x'] >= 0 and b['x'] + b['width'] <= 390, f'{group} is at {b["x"]}')


@add('打字框在屏幕里，打完能收起')
def b_typing_visible(p):
    p.open()
    p.tool('text')
    p.click(100, 500)
    b = box(p, '#inlineTextEditor')
    check(b['x'] >= 0 and b['y'] > 90 and b['x'] + b['width'] <= 391 and b['y'] + b['height'] < 780, f'{b}')
    p.type('手机打字', finish=False)
    p.click(600, 100)
    check(not p.page.locator('#inlineTextEditor').is_visible() and p.app.ann()['text'] == '手机打字', 'typing did not end')


@add('粗细菜单在屏幕里，每一项都按得到', size=(360, 640))
def b_width_menu(p):
    p.open()
    for group in ('shape', 'pen', 'arrow', 'eraser'):
        p.tool(group)
        p.tap(p.panel().locator('[data-width-picker]'))
        found = buttons_problem(p.page, ['.width-picker-menu'])
        b = box(p, '.width-picker-menu')
        check(not found and b['y'] >= 0 and b['y'] + b['height'] <= 640, f'{group}: {found[:2]} {b}')
        p.tap(p.page.locator('.width-picker-option').first)


@add('导出菜单在屏幕里，按钮都按得到', size=(360, 640))
def b_export_menu(p):
    p.open()
    p.tap(p.page.locator('#exportBtn'))
    found = buttons_problem(p.page, ['#exportMenu'])
    check(not found, f'{found[:4]}')


# --- typical jobs ---------------------------------------------------------------------------

@add('轻点对象出快捷栏，不弹大面板；点“属性”才打开')
def c_tap_object(p):
    p.open()
    p.draw('boxFill')
    p.pick()
    check(not p.page.locator(POP).is_visible() and p.page.locator('#quickBar').is_visible(), 'wrong thing opened')
    quick(p, 'props')
    check(p.page.locator(POP).is_visible() and not p.page.locator('#quickBar').is_visible(), 'the properties did not open')
    p.tap(p.page.locator('#hideToolPopoverBtnFloat'))
    check(not p.page.locator(POP).is_visible() and p.page.locator('#quickBar').is_visible(), 'cannot be closed')


@add('再点一次对象也能打开属性')
def c_second_tap(p):
    p.open()
    p.draw('boxFill')
    p.pick()
    p.app.settle(400)
    p.click(*p.middle())
    check(p.page.locator(POP).is_visible(), 'the second tap does nothing')


@add('快捷栏删除，再撤销')
def c_quick_delete(p):
    p.open()
    p.draw('box')
    before = p.result()
    p.pick()
    quick(p, 'delete')
    check(p.count() == 0 and not p.page.locator('#quickBar').is_visible(), 'not deleted')
    p.undo()
    same(before, p.result(), 'undo differs')


@add('快捷栏复制，再拖走副本')
def c_quick_copy(p):
    p.open()
    p.draw('boxFill', 100, 100, 200, 160)
    p.pick()
    quick(p, 'copy')
    check(p.count() == 2, 'no copy')
    x, y = p.middle()
    p.drag(x, y, x + 200, y + 200)
    check(p.app.js('state.annotations.map(a=>a.x)')[0] == 100 and p.app.ann()['x'] > 250, 'the wrong one moved')


@add('快捷栏“改字”，直接改文字')
def c_quick_edit(p):
    p.open()
    p.draw('text')
    p.pick()
    quick(p, 'edit')
    p.app.settle(80)
    p.page.keyboard.press('Control+a')
    p.type('改好了')
    check(p.app.ann()['text'] == '改好了', p.app.ann()['text'])


@add('点空白处取消选中，快捷栏消失')
def c_deselect(p):
    p.open()
    p.draw('box')
    p.pick()
    p.click(700, 560)
    check(p.app.js('selectedAnnotationIndex()') == -1 and not p.page.locator('#quickBar').is_visible(), 'still selected')


@add('打码、圈重点、写字，再导出')
def c_whole_job(p):
    p.open()
    clean = p.result()
    p.draw('mosaic', 60, 60, 260, 120)
    p.draw('box', 300, 200, 480, 300)
    p.draw('text', 300, 340)
    p.tap(p.page.locator('#exportBtn'))
    p.tap(p.page.locator('#exportDirectBtn'))
    for _ in range(80):
        if p.app.downloads:
            break
        p.page.wait_for_timeout(50)
    check(p.app.downloads, 'nothing exported')
    out = Image.open(io.BytesIO(open(p.app.downloads[-1].path(), 'rb').read())).convert('RGB')
    check(out.size == clean.size and changed(clean, out)[1] > 5000, f'{out.size}')


@add('双指放大后画框，位置准')
def c_pinch(p):
    p.open()
    x, y = p.point(400, 300)
    p.touch([[(x - 40, y), (x + 40, y)]] + [[(x - 40 - i * 8, y), (x + 40 + i * 8, y)] for i in range(1, 9)])
    p.app.settle(150)
    check(p.app.js('state.zoom') > .6, f'zoom {p.app.js("state.zoom")}')
    p.kind('box')
    p.drag(360, 260, 440, 330)
    a = p.app.ann()
    check(max(abs(a['x'] - 360), abs(a['y'] - 260), abs(a['w'] - 80), abs(a['h'] - 70)) <= 2, f"{a['x']},{a['y']} {a['w']}x{a['h']}")


@add('放大后能左右拖动，看得到图片两边')
def c_zoomed_pan(p):
    p.open(page_image(800, 3000))
    x, y = p.point(400, 300)
    p.touch([[(x - 40, y), (x + 40, y)]] + [[(x - 40 - i * 9, y), (x + 40 + i * 9, y)] for i in range(1, 12)])
    p.tool('hand')
    for edge, move in ((0, 300), (800, -300)):
        for _ in range(4):
            p.touch([[(195 + move / 8 * i / 2, 400)] for i in range(9)])
        shown = p.point(edge, 0)[0]
        check(-1 <= shown <= 391, f'the edge at {edge} stays off screen at {shown:.0f}')


@add('刚画完马上点别的工具，第一下就有反应')
def c_quick_tool_change(p):
    p.open()
    p.tool('shape')
    for i in range(6):
        p.drag(100, 60 + i * 60, 500, 100 + i * 60)
        want = 'shape' if i % 2 else 'arrow'
        p.page.locator(f'#mobileAnnotationTools [data-tool-group="{want}"]').tap()
        p.app.settle(500)
        check(p.app.js('state.toolSettings.group') == want, f'tap {i + 1} was lost')


@add('正在画时放下第二根手指缩放，不留半截图形')
def c_pinch_while_drawing(p):
    p.open()
    clean = p.result()
    p.kind('box')
    (x, y), one = p.point(200, 200), []
    one = [[(x + i * 5, y + i * 5)] for i in range(6)]
    two = [[(x + 25 - i * 4, y + 25), (x + 120 + i * 4, y + 60)] for i in range(8)]
    client = p.page.context.new_cdp_session(p.page)
    send = lambda kind, frame: client.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': a, 'y': b, 'id': n} for n, (a, b) in enumerate(frame)]})
    send('touchStart', one[0])
    for frame in one[1:]:
        send('touchMove', frame)
    send('touchStart', two[0])
    for frame in two[1:]:
        send('touchMove', frame)
    send('touchEnd', [])
    p.app.settle(200)
    check(p.count() == 0, 'half a box is left')
    same(clean, p.result(), 'something was drawn')


@add('用“移动”工具拖长图，再接着画')
def c_pan_then_draw(p):
    p.open(page_image(800, 4000))
    p.tool('hand')
    start = p.app.js('state.pan.y')
    p.drag(400, 1000, 400, 500)
    check(p.app.js('state.pan.y') < start - 50, 'the picture did not move')
    y = p.app.js('screenToWorld(0,200).y')
    p.draw('box', 100, y, 300, y + 100)
    check(abs(p.app.ann()['y'] - y) <= 2, 'drawn elsewhere')


@add('多边形抠图：退一点、完成都有按钮')
def c_polygon(p):
    p.open(solid(800, 600, '#ff0000'))
    p.tool('marquee')
    p.tap(p.panel().locator('[data-selection-shape="polygon"]'))
    p.tap(p.page.locator('#mobileAnnotationTools [data-tool-group="marquee"]'))
    for spot in ((100, 100), (400, 100), (700, 550)):
        p.click(*spot)
    quick(p, 'back')
    p.click(100, 400)
    quick(p, 'done')
    p.app.settle(500)
    check(p.count('patch') == 1 and abs(p.app.ann()['w'] - 300) <= 4, 'wrong shape')


@add('多边形画到一半点“取消”，什么都不留')
def c_polygon_cancel(p):
    p.open()
    clean = p.result()
    p.tool('marquee')
    p.tap(p.panel().locator('[data-selection-shape="polygon"]'))
    p.click(100, 100)
    p.click(400, 100)
    quick(p, 'cancel')
    same(clean, p.result(), 'something stays')
    check(not p.page.locator('#quickBar').is_visible(), 'the buttons stay')


@add('魔棒点一下抠出色块并移走')
def c_wand(p):
    p.open(solid(800, 600, '#ffffff', [(100, 100, 200, 160, '#ff0000')]))
    p.tool('marquee')
    p.tap(p.panel().locator('[data-selection-shape="wand"]'))
    p.tap(p.page.locator('#mobileAnnotationTools [data-tool-group="marquee"]'))
    p.click(200, 180)
    p.app.settle(500)
    p.drag(200, 180, 500, 400)
    out = p.result()
    check(out.getpixel((500, 400)) == (255, 0, 0) and out.getpixel((200, 180)) != (255, 0, 0), 'the area did not move')


@add('矩形选区抠一块，拖到别处')
def c_marquee(p):
    p.open(solid(800, 600, '#ffffff', [(100, 100, 200, 160, '#ff0000')]))
    p.tool('marquee')
    p.drag(100, 100, 300, 260)
    p.app.settle(500)
    p.drag(200, 180, 500, 400)
    check(p.result().getpixel((500, 400)) == (255, 0, 0), 'the piece did not move')


@add('按住“＋”连续加大字号')
def c_hold_plus(p):
    p.open()
    p.draw('text')
    p.pick()
    p.panel()
    before = p.app.ann()['fontSize']
    b = box(p, f'{POP} [data-ann-step="fontSize"][data-delta="2"]')
    x, y = b['x'] + b['width'] / 2, b['y'] + b['height'] / 2
    p.touch([[(x, y)]] * 90)
    grown = p.app.ann()['fontSize']
    check(grown >= before + 6, f'{before} -> {grown}')
    p.undo()
    check(p.app.ann()['fontSize'] == before, 'one press takes several undo steps')


@add('拖滑块调透明度')
def c_opacity(p):
    p.open()
    p.draw('boxFill')
    p.pick()
    p.panel()
    b = box(p, f'{POP} .opacity-range')
    y = b['y'] + b['height'] / 2
    p.touch([[(b['x'] + b['width'] - 8, y)]] + [[(b['x'] + b['width'] - 8 - i * 9, y)] for i in range(1, 11)])
    check(.2 < p.app.ann()['opacity'] < .8, f"{p.app.ann()['opacity']}")


@add('先选颜色和粗细，之后画的都用它')
def c_defaults(p):
    p.open()
    p.tool('arrow')
    p.choose('color', BLUE)
    p.width(24)
    p.draw('arrow')
    a = p.app.ann()
    check((a['color'], a['lineWidth']) == (BLUE, 24), f"{a['color']} {a['lineWidth']}")


@add('面板开着直接在图上画，面板自动收起，第一笔不丢')
def c_draw_with_open_panel(p):
    p.open()
    p.tool('shape')
    p.panel()
    p.drag(200, 60, 400, 160)
    check(p.count('box') == 1 and not p.page.locator(POP).is_visible(), f'{p.count()} boxes')


@add('图层面板：选中、隐藏、锁定')
def c_layers(p):
    p.open()
    p.draw('boxFill', 100, 60, 250, 140)
    p.draw('circle', 300, 60, 450, 140)
    drawn = p.result()
    p.tap(p.page.locator('[data-mobile-layers]'))
    check(not (buttons_problem(p.page, [POP]) + small(p, f'{POP} .layer-btn', 44)), 'buttons are hard to press')
    p.tap(p.page.locator(f'{POP} [data-layer-hide]').last)
    check(changed(drawn, p.result())[1] > 100, 'not hidden')
    p.tap(p.page.locator(f'{POP} [data-layer-hide]').last)
    p.tap(p.page.locator(f'{POP} [data-layer-lock]').last)
    p.tap(p.page.locator('[data-mobile-layers]'))
    p.tool('select')
    p.click(170, 100)
    p.drag(170, 100, 170, 400)
    same(drawn, p.result(), 'the locked object moved')


@add('锁定的对象，快捷栏给“解锁”')
def c_unlock(p):
    p.open()
    p.draw('boxFill', 100, 60, 250, 140)
    p.tap(p.page.locator('[data-mobile-layers]'))
    p.tap(p.page.locator(f'{POP} [data-layer-lock]'))
    p.tap(p.page.locator(f'{POP} .layer-name'))
    p.tap(p.page.locator('[data-mobile-layers]'))
    quick(p, 'unlock')
    check(not p.app.ann().get('locked'), 'still locked')


@add('多选两个对象再一起删除')
def c_multi(p):
    p.open()
    p.draw('boxFill', 100, 60, 250, 140)
    p.draw('boxFill', 300, 60, 450, 140)
    p.tap(p.page.locator('[data-mobile-layers]'))
    p.tap(p.page.locator(f'{POP} [data-layer-multi]'))
    for i in range(2):
        p.tap(p.page.locator(f'{POP} .layer-name').nth(i))
    check(len(p.app.js('pickedIndices()')) == 2, 'two are not selected')
    p.tap(p.page.locator('[data-mobile-layers]'))
    quick(p, 'delete')
    check(p.count() == 0, f'{p.count()} left')


@add('连续标 1、2、3，撤销最后一个')
def c_badges(p):
    p.open()
    p.tool('badge')
    for x in (100, 300, 500):
        p.click(x, 200)
        p.app.settle(300)
    check(p.app.js('state.annotations.map(a=>+a.text)') == [1, 2, 3], str(p.app.js('state.annotations.map(a=>a.text)')))
    p.undo()
    check(p.count() == 2, f'{p.count()}')


@add('橡皮擦掉一段铅笔线')
def c_erase(p):
    p.open()
    p.draw('pen', 100, 200, 600, 200)
    before = p.result()
    p.tool('eraser')
    p.drag(350, 160, 350, 240)
    check(p.count() == 1 and changed(before, p.result())[1] > 20, 'nothing erased')


@add('荧光笔、马赛克涂抹各来一笔')
def c_brushes(p):
    p.open()
    for name in ('highlight', 'mosaicPen'):
        before = p.result()
        p.draw(name, 100, 150, 500, 150)
        check(changed(before, p.result())[1] > 1000, f'{name} does nothing')


@add('拖一个角改大小，手指粗也按得中')
def c_resize(p):
    p.open()
    p.draw('box', 200, 150, 400, 300)
    p.pick()
    x, y = p.handle('annotationResize:se')
    p.drag(x + 14, y + 14, x + 134, y + 114)
    check(p.app.ann()['w'] > 280, f"{p.app.ann()['w']}")


@add('加铺满水印，换随机，再删掉')
def c_watermark(p):
    p.open()
    clean = p.result()
    p.tool('watermark')
    p.choose('layoutMode', 'grid')
    grid = p.result()
    check(changed(clean, grid)[1] > 1000, 'no watermark')
    p.choose('layoutMode', 'random')
    check(changed(grid, p.result())[1] > 1000, 'nothing changed')
    p.tap(p.panel().locator('#deleteAnnotationBtnFloat'))
    same(clean, p.result(), 'the watermark stays')


@add('切到拼接再回到标注，都还在')
def c_sections(p):
    p.open(page_image(), page_image(800, 500, 9))
    p.draw('box')
    before = p.result()
    p.go('stitch')
    p.go('annotate')
    same(before, p.result(), 'the annotation changed')


@add('清空后撤销，全部回来')
def c_clear(p):
    p.open()
    p.draw('box')
    before = p.result()
    p.tap(p.page.locator('#mobileClearBtn'))
    check(p.app.js('state.images.length') == 0, 'not cleared')
    p.undo()
    p.app.settle(300)
    same(before, p.result(), 'not everything came back')


@add('只轻点不拖，不留小碎片')
def c_tap_only(p):
    p.open()
    for name in ('box', 'arrow', 'mosaic'):
        p.kind(name)
        p.click(300, 200)
        p.app.settle(300)
    check(p.count() == 0, f'{p.count()} left')


@add('连点两下文字，直接改字')
def c_double_tap(p):
    p.open()
    p.draw('text')
    p.tool('select')
    x, y = p.point(*p.middle())
    p.page.touchscreen.tap(x, y)
    p.page.touchscreen.tap(x, y)
    p.app.settle(200)
    check(p.page.locator('#inlineTextEditor').is_visible(), 'double tap does not edit the text')


for size, name in (((844, 390), '普通手机'), ((740, 360), '小屏手机')):
    def landscape(p, size=size):
        p.app.add(page_image())
        phone = p.page.locator('#mobilePrimaryNav').is_visible()
        p.mobile = phone
        p.go('annotate')
        stage = box(p, '#stageWrap')
        check(stage['height'] > 200 or stage['height'] > size[1] * .5, f'only {stage["height"]} px are left for the picture')
        p.draw('box', 200, 150, 400, 300)
        p.draw('text', 450, 60)
        p.pick(0)
        roots = [POP, '#quickBar'] if phone else ['#desktopToolPanel']
        found = buttons_problem(p.page, roots)
        check(not found, f'{found[:4]}')
    landscape.__name__ = f'd_landscape_{size[0]}'
    add(f'{name}横过来（{size[0]}×{size[1]}）也能画、能选、能改', size=size)(landscape)


if __name__ == '__main__':
    run(CASES, 'browser_scenarios_mobile_check')
