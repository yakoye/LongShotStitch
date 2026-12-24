"""Every change must be visible at once, not after clicking somewhere else.

The picture is compared right after a value is entered and again after leaving the field:
both must be the same, and both must differ from the picture before the change.
"""
from __future__ import annotations

import io

from PIL import Image

from lss_harness import check
from scenario_ui import KINDS, NAMES, POP, changed, page_image, run, same, scenario

CASES = []
ARROWS = 400  # pixels that the slowly moving hint arrows of the crop and seam modes may change


def add(title, **options):
    def mark(function):
        CASES.append(scenario(title, **options)(function))
        return function
    return mark


def picture(p):
    """What the canvas shows now, without the elements that lie on top of it."""
    p.page.wait_for_timeout(60)
    if not p.page.evaluate("!!document.querySelector('#onlyStage')"):
        p.page.add_style_tag(content='#stageWrap>:not(#stage),#inlineTextEditor,#toast,.mobile-bottom,.quick-bar{opacity:0!important}')
        p.page.evaluate("document.head.lastElementChild.id='onlyStage'")
    box = p.page.locator('#stage').bounding_box()
    return Image.open(io.BytesIO(p.page.screenshot(clip=box, animations='disabled'))).convert('RGB')


def crop_to(p, index=-1, pad=0):
    """The text's own rectangle on the canvas, in canvas pixels."""
    a, b = p.app.js(f'''(()=>{{const b=annotationBounds(state.annotations.at({index})),z=devicePixelRatio;
      const s=worldToScreen(b.x,b.y),e=worldToScreen(b.x+b.w,b.y+b.h);return [[s.x*z,s.y*z],[e.x*z,e.y*z]]}})()''')
    return tuple(round(v) for v in (a[0] - pad, a[1] - pad, b[0] + pad, b[1] + pad))


def editor_open(p):
    return p.page.locator('#inlineTextEditor').is_visible()


def retype(p, field, value):
    """Type into a field like a person: select what is there, then key by key. The focus stays in it."""
    field.click()
    field.press('Control+a')
    p.page.keyboard.type(str(value))


def leave(p):
    p.page.evaluate('document.activeElement.blur()')
    p.app.settle(80)


# --- text while it is being typed ---------------------------------------------------------------

def start_text(p, text='Hi 你好', big=True):
    p.open()
    p.tool('text')
    if big and not p.mobile:
        retype(p, p.panel().locator('input[data-tool-setting="textSize"]'), 48)
    p.click(150, 200)
    p.type(text, finish=False)
    p.app.settle()


def check_text_is_final(p, what):
    """The text on the picture during editing is exactly the finished text."""
    check(editor_open(p), f'{what}: editing ended by itself')
    area = crop_to(p, pad=-3)
    during = picture(p).crop(area)
    index = p.app.js('inlineTextIndex')
    p.app.js('closeInlineTextEditor(true); state.selected=null; renderProps(); requestRender();')
    after = picture(p).crop(area)
    same(during, after, f'{what}: looks different until editing ends')
    p.app.js(f"setSelectedAnnotation({index}, true); renderProps(); openInlineTextEditor({index}); requestRender();")
    p.app.settle(80)


@add('打字时，画面上就是最终的文字')
def a_text_typing(p):
    start_text(p)
    before = picture(p)
    p.page.keyboard.type('ABC')
    check(changed(before, picture(p))[1] > 100, 'typed letters are not on the picture')
    check_text_is_final(p, 'typing')


for key, title in (('outline', '描边'), ('vertical', '竖排')):
    def one(p, key=key, title=title):
        start_text(p)
        before = picture(p)
        p.tap(p.panel().locator(f'button[data-ann="{key}"]'))
        check(changed(before, picture(p))[1] > 60, f'{title} shows nothing while typing')
        check_text_is_final(p, title)
        p.tap(p.panel().locator(f'button[data-ann="{key}"]'))
        same(before, picture(p), f'{title} cannot be taken back')
    one.__name__ = f'a_text_{key}'
    add(f'打字时点“{title}”，马上显示')(one)


@add('打字时换颜色、字号、角度、位置，每一样都马上显示')
def a_text_style(p):
    start_text(p)
    pop = p.panel()
    steps = {
        '颜色': lambda: p.tap(pop.locator('button[data-ann="color"]').first),
        '自定义颜色': lambda: pop.locator('input[type="color"][data-ann="color"]').evaluate("el => { el.value='#8b5cf6'; el.dispatchEvent(new Event('input',{bubbles:true})); }"),
        '字号按钮': lambda: p.tap(pop.locator('button[data-ann-step="fontSize"]').last),
        '字号数字': lambda: retype(p, pop.locator('input[data-ann="fontSize"]'), 70),
        '角度': lambda: retype(p, pop.locator('input[data-ann="rotation"]'), 20),
        '横向位置': lambda: retype(p, pop.locator('input[data-ann="x"]'), 260),
        '纵向位置': lambda: retype(p, pop.locator('input[data-ann="y"]'), 300),
    }
    for name, do in steps.items():
        before = picture(p)
        do()
        check(changed(before, picture(p))[1] > 60, f'{name} shows nothing while typing')
        check_text_is_final(p, name)


@add('打字时在左侧“文字”框里改内容，画面和输入框一起变，结束后不还原')
def a_text_panel_field(p):
    start_text(p)
    before = picture(p)
    retype(p, p.panel().locator('input[data-ann="text"]'), '左侧改的')
    check(changed(before, picture(p))[1] > 100, 'the picture does not follow the text field')
    check(p.page.locator('#inlineTextEditor').input_value() == '左侧改的', 'the box on the picture keeps the old text')
    p.click(600, 520)
    p.app.settle(120)
    check(p.app.ann()['text'] == '左侧改的', f"the old text came back: {p.app.ann()['text']}")


@add('打字时左侧“文字”框和图层名字跟着变')
def a_text_panel_follows(p):
    start_text(p, 'abc')
    p.page.keyboard.type('def')
    p.app.settle()
    check(p.panel().locator('input[data-ann="text"]').input_value() == 'abcdef', 'the text field stays behind')
    check('abcdef' in p.page.locator('.layer-name').first.inner_text(), 'the layer name stays behind')


@add('文字压在别的对象下面时，打字时也显示在下面')
def a_text_below(p):
    start_text(p)
    p.page.keyboard.press('Control+Enter')
    p.draw('boxFill', 130, 180, 330, 270)
    p.app.js('state.annotations.at(-1).opacity=1; requestRender()')
    p.tool('select')
    p.app.js('setSelectedAnnotation(0,true); renderProps(); openInlineTextEditor(0); requestRender()')
    area = crop_to(p, 0, -3)
    during = picture(p).crop(area)
    p.app.js('closeInlineTextEditor(true); state.selected=null; renderProps(); requestRender()')
    same(during, picture(p).crop(area), 'the order is wrong while typing')


@add('没有打字时显示提示，提示不会留在图上')
def a_text_placeholder(p):
    p.open()
    before = p.result()
    p.tool('text')
    p.click(150, 200)
    check(p.page.locator('#inlineTextEditor').evaluate("el => el.placeholder && getComputedStyle(el,'::placeholder').webkitTextFillColor") not in ('', 'rgba(0, 0, 0, 0)'), 'the hint is invisible')
    p.click(600, 520)
    same(before, p.result(), 'the hint stayed on the picture')


@add('多行、长文字：光标和画面上的字对得上')
def a_text_caret(p):
    start_text(p, 'iiiiWWWW 你好，世界')
    p.page.keyboard.press('Enter')
    p.page.keyboard.type('第二行 mm')
    p.app.settle()
    lines, own = p.app.js('''(()=>{const e=inlineTextEditor,a=state.annotations[inlineTextIndex],m=measureTextAnnotation(a);
      return [[e.scrollWidth-e.clientWidth, e.scrollHeight-e.clientHeight], [parseFloat(getComputedStyle(e).fontSize)/state.zoom-m.fs, parseFloat(getComputedStyle(e).lineHeight)/state.zoom-m.lineHeight]]})()''')
    check(max(lines) <= 1, f'the text wraps or scrolls in the box: {lines}')
    check(max(abs(v) for v in own) < .1, f'the caret has another size than the text: {own}')


@add('竖排中英文混写：选中的正好是那几个字')
def a_text_vertical_caret(p):
    start_text(p, 'Hi 你好abc')
    p.tap(p.panel().locator('button[data-ann="vertical"]'))
    p.app.settle()
    over = p.app.js('inlineTextEditor.scrollHeight-inlineTextEditor.clientHeight')
    check(over <= 2, f'the caret drifts {over}px away from the letters')


@add('手机打字、改颜色和字号，马上显示', mobile=True)
def m_text(p):
    p.open()
    p.tool('text')
    p.click(150, 200)
    p.type('Hi 你好', finish=False)
    before = picture(p)
    p.page.keyboard.type('AB')
    check(changed(before, picture(p))[1] > 40, 'typed letters are not on the picture')
    check_text_is_final(p, 'typing')
    p.page.keyboard.press('Control+Enter')
    p.pick()
    pop = p.panel()
    for name, button in (('描边', 'button[data-ann="outline"]'), ('颜色', 'button[data-ann="color"]'), ('字号', '[data-mobile-number-step]:right-of(input[data-ann="fontSize"])')):
        before = picture(p)
        p.tap(pop.locator(button).first)
        check(changed(before, picture(p))[1] > 40, f'{name} shows nothing')


# --- every property of every object -------------------------------------------------------------

def try_every_control(p, kind):
    """Change each control of the selected object; compare at once and after leaving it."""
    pop = p.panel()
    controls = pop.evaluate("""pop => [...pop.querySelectorAll('[data-ann]')].filter(el=>el.getBoundingClientRect().width).map(el => ({
        key:el.dataset.ann, type:el.tagName==='INPUT'?el.type:'button', value:el.dataset.value ?? el.value, active:el.classList.contains('active'), title:el.title||el.getAttribute('aria-label')||''}))""")
    check(controls, 'no properties')
    silent = []
    for c in controls:
        if c['type'] == 'button' and c['active'] and c['value'] != 'toggle':
            continue
        key, name = c['key'], f"{NAMES.get(kind, kind)} {c['title'] or c['key']}"
        # The order of the controls can change after each step, so look the control up again.
        field = p.panel().locator(f'input[type="{c["type"]}"][data-ann="{key}"]' if c['type'] != 'button' else f'button[data-ann="{key}"][data-value="{c["value"]}"]').first
        if not field.count():
            continue
        before = picture(p)
        steps = p.app.js('history.length')
        if c['type'] == 'number':
            value = float(field.input_value())
            retype(p, field, round(value + (3 if key == 'text' else 25 if key not in ('repeatCount', 'seed') else 6)))
        elif c['type'] == 'text':
            retype(p, field, '改过')
        elif c['type'] == 'color':
            field.evaluate("el => { el.value='#8b5cf6'; el.dispatchEvent(new Event('input',{bubbles:true})); }")
        elif c['type'] == 'range':
            field.evaluate("el => { el.value='.4'; el.dispatchEvent(new Event('input',{bubbles:true})); }")
        else:
            p.tap(field)
        now = picture(p)
        if not changed(before, now, 1)[1]:
            silent.append(name)
        if c['type'] != 'button':
            leave(p)
            same(now, picture(p), f'{name} changes again after leaving the field')
        check(p.app.js('history.length') - steps <= 1, f'{name} takes more than one undo')
    check(not silent, f'no visible change: {silent}')


for kind in KINDS:
    def every(p, kind=kind):
        p.open()
        p.draw(kind)
        p.pick()
        try_every_control(p, kind)
    every.__name__ = f'b_{kind}'
    add(f'{NAMES[kind]}：每个属性一改就显示')(every)


for mode, title in (('single', '单个水印'), ('grid', '平铺水印'), ('random', '随机水印')):
    def watermark(p, mode=mode, title=title):
        p.open()
        p.tool('watermark')
        p.click(300, 250)
        if mode != 'single':
            p.tap(p.panel().locator(f'button[data-ann="layoutMode"][data-value="{mode}"]'))
        try_every_control(p, title)
    watermark.__name__ = f'b_watermark_{mode}'
    add(f'{title}：每个属性一改就显示')(watermark)


@add('抠出来的贴片：大小、位置、补底颜色一改就显示')
def b_patch(p):
    p.open()
    p.tool('marquee')
    p.drag(300, 100, 500, 260)
    p.app.settle(300)
    p.app.js("setSelectedAnnotation(state.annotations.findIndex(a=>a.type==='patch'),true); renderProps(); requestRender()") if p.count('patch') else p.drag(400, 180, 430, 330)
    p.app.settle(300)
    check(p.count('patch') == 1, 'no cut-out')
    try_every_control(p, '贴片')
    field = p.page.locator('[data-cutout-fill-color]')
    before = picture(p)
    field.evaluate("el => { el.value='#22c55e'; el.dispatchEvent(new Event('input',{bubbles:true})); }")
    check(changed(before, picture(p))[1] > 100, 'the fill colour shows only after closing the colour picker')


@add('滚轮调粗细，每格都马上显示')
def b_wheel(p):
    p.open()
    p.draw('box')
    p.pick()
    box = p.panel().locator('[data-ann-width]').bounding_box()
    p.page.mouse.move(box['x'] + 10, box['y'] + 10)
    for _ in range(3):
        before = picture(p)
        p.page.mouse.wheel(0, -100)
        check(changed(before, picture(p))[1] > 50, 'the wheel shows nothing')


# --- the numbers follow the mouse -----------------------------------------------------------------

def hold(p, start, end):
    """Drag without letting go."""
    p.page.mouse.move(*p.point(*start))
    p.page.mouse.down()
    p.page.mouse.move(*p.point(*end), steps=6)
    p.app.settle(80)


def shown(p, key):
    return p.page.locator(f'{POP} input[data-ann="{key}"]').input_value()


@add('拖动、改大小、旋转对象时，左侧数字跟着变，不用等松手')
def c_numbers_follow(p):
    p.open()
    p.draw('box')
    p.pick()
    p.panel()
    for what, spot, by, keys in (('move', p.middle(), (60, 40), 'xy'), ('resize', None, (50, 30), 'wh'), ('rotate', None, (70, 20), ['rotation'])):
        spot = spot or p.handle({'resize': 'annotationResize:se', 'rotate': 'annotationRotate'}[what])
        old = [shown(p, k) for k in keys]
        hold(p, spot, (spot[0] + by[0], spot[1] + by[1]))
        a = p.app.ann()
        now = [shown(p, k) for k in keys]
        p.page.mouse.up()
        p.app.settle(80)
        check(now != old and now == [str(round(a[k])) for k in keys], f'{what}: panel says {now}, object is {[a[k] for k in keys]}')


@add('拖文字的角改字号时，字号数字跟着变')
def c_font_size_follows(p):
    p.open()
    p.draw('text')
    p.pick()
    p.panel()
    x, y = p.handle('annotationResize:se')
    old = shown(p, 'fontSize')
    hold(p, (x, y), (x + 60, y + 60))
    now, size = shown(p, 'fontSize'), p.app.ann()['fontSize']
    p.page.mouse.up()
    check(now != old and float(now) == round(size), f'panel says {now}, text has {size}')


@add('正在输入的数字框不会被改写')
def c_typing_is_left_alone(p):
    p.open()
    p.draw('box')
    p.pick()
    field = p.panel().locator('input[data-ann="w"]')
    field.click()
    field.press('Control+a')
    field.press('Backspace')
    p.app.js('requestRender()')
    p.app.settle(80)
    check(field.input_value() == '', 'an emptied field is filled again while typing')
    p.page.keyboard.type('12')
    p.app.settle(80)
    check(field.input_value() == '12' and p.app.ann()['w'] == 12, 'typing is disturbed')


@add('画的时候就是最终样子：颜色、粗细、填充、马赛克都不用等松手')
def c_drawing_is_final(p):
    p.open()
    for kind in ('box', 'circle', 'boxFill', 'line', 'arrow', 'doubleArrow', 'pen', 'highlight', 'mosaic', 'mosaicPen'):
        p.kind(kind)
        hold(p, (150, 150), (420, 330))
        during = picture(p)
        p.page.mouse.up()
        p.app.js('state.selected=null; requestRender()')
        after = picture(p)
        area = p.app.js('''(()=>{const b=annotationBounds(state.annotations.at(-1)),z=devicePixelRatio,s=worldToScreen(b.x,b.y),e=worldToScreen(b.x+b.w,b.y+b.h);return [s.x*z,s.y*z,e.x*z,e.y*z].map(Math.round)})()''')
        same(during.crop(tuple(area)), after.crop(tuple(area)), f'{NAMES[kind]} looks different after letting go', 20)
        p.app.js('state.annotations=[]; requestRender()')


@add('橡皮擦到哪里，哪里马上消失')
def c_eraser(p):
    p.open()
    p.draw('boxFill', 100, 100, 400, 300)
    p.tool('eraser')
    before = picture(p)
    hold(p, (150, 200), (350, 200))
    during = picture(p)
    p.page.mouse.up()
    check(changed(before, during)[1] > 500, 'nothing disappears while erasing')


# --- the other modes ------------------------------------------------------------------------------

def mode_field(p, mode, selector, values):
    """Type into a field of another mode; the picture must follow without leaving it, in one undo step."""
    p.app.add(page_image(800, 700, 5), page_image(800, 700, 9))
    p.app.mode(mode)
    p.app.settle(150)
    for index, value in enumerate(values):
        field = p.page.locator(f'.sidebar {selector}').nth(index)
        before, steps = picture(p), p.app.js('history.length')
        retype(p, field, value)
        now = picture(p)
        check(changed(before, now)[1] > ARROWS, f'field {index + 1} of {mode} shows nothing until it is left')
        check(p.page.evaluate('document.activeElement.tagName') == 'INPUT' and field.input_value() == str(value), 'typing is interrupted')
        leave(p)
        same(now, picture(p), f'field {index + 1} of {mode} changes again after leaving it', ARROWS)
        check(p.app.js('history.length') - steps <= 1, 'more than one undo step')


@add('整体裁剪：输入上下左右，马上裁')
def d_canvas_crop(p):
    mode_field(p, 'canvasCrop', '[data-crop]', [120, 90, 60, 75])


@add('单图裁剪：输入上下左右，马上裁')
def d_image_crop(p):
    mode_field(p, 'imageCrop', '[data-crop]', [120, 90, 60, 75])


@add('拼接线：输入上图、下图，马上移动')
def d_seam(p):
    mode_field(p, 'seam', '[data-num]', [120, 90])


@add('分割线：输入位置，线马上移动')
def d_divider(p):
    mode_field(p, 'divider', '#splitDraftPos', [333])


@add('字幕区域：输入高度、位置，马上移动')
def d_subtitle(p):
    mode_field(p, 'subtitle', '[data-subtitle]', [35, 40])


@add('裁切：输入行数、列数，线马上出现')
def d_cut(p):
    mode_field(p, 'cut', '[data-cut]', [5, 4])


@add('扩图：输入四边、目标尺寸或换背景色，画面先显示扩出来的范围，点按钮才真的扩')
def d_expand(p):
    p.app.add(page_image(800, 700, 5))
    p.app.mode('canvasCrop')
    size = p.result().size
    for index in range(4):
        before = picture(p)
        retype(p, p.page.locator('[data-expand-side]').nth(index), 40)
        check(changed(before, picture(p))[1] > 100, f'side {index + 1} shows nothing')
    before = picture(p)
    p.page.locator('#canvasExpandBackground').evaluate("el => { el.value='#22c55e'; el.dispatchEvent(new Event('input',{bubbles:true})); }")
    check(changed(before, picture(p))[1] > 500, 'the background colour shows nothing')
    check(p.result().size == size, 'the picture was already enlarged')
    p.tap(p.page.locator('#applyCanvasSideExpansion'))
    p.app.settle(200)
    check(p.result().size == (880, 780), f'{p.result().size}')
    before = picture(p)
    retype(p, p.page.locator('#canvasTargetWidth'), 1000)
    check(changed(before, picture(p))[1] > 100, 'the target size shows nothing')
    p.app.mode('seam')
    p.app.mode('canvasCrop')
    same(before, picture(p), 'an old preview is left behind', ARROWS)


@add('拖裁剪边、拼接线、分割线、字幕框时，数字跟着变')
def d_mode_numbers_follow(p):
    p.app.add(page_image(800, 700, 5), page_image(800, 700, 9))
    drags = (
        ('imageCrop', "h=>h.type==='imageCrop'&&h.edge==='top'", '[data-crop="image.top"]', (0, -50)),
        ('seam', "h=>h.type==='seamCenter'", '[data-num="seam.beforeCrop"]', (0, 70)),
        ('divider', "h=>h.type==='splitDraftDrag'", '#splitDraftPos', (0, 70)),
        ('subtitle', "h=>h.type==='subtitleRegion'", '[data-subtitle="yRatio"]', (0, -70)),
        ('canvasCrop', "h=>h.type==='canvasCrop'&&h.edge==='top'", '[data-crop="canvas.top"]', (0, -60)),
    )
    for mode, find, selector, (dx, dy) in drags:
        p.app.mode(mode)
        p.app.settle(150)
        spot = p.app.js(f'(()=>{{const h=hitAreas.find({find});return h&&[h.x+h.w*{.2 if mode == 'divider' else .5},h.y+h.h/2]}})()')  # the middle of the dividing line is its + button
        check(spot, f'{mode}: nothing to drag')
        field = p.page.locator(f'.sidebar {selector}')
        x, y = p.point(*spot)
        old = field.input_value()
        p.page.mouse.move(x, y)
        p.page.mouse.down()
        if mode in ('canvasCrop', 'imageCrop', 'seam'):  # the first click only picks the edge
            p.page.mouse.up()
            p.app.settle(150)
            x, y = p.point(*p.app.js("(()=>{const h=hitAreas.find(h=>h.type.startsWith('activeDrag'));return [h.x+h.w/2,h.y+h.h/2]})()"))
            p.page.mouse.move(x, y)
            p.page.mouse.down()
        for i in range(1, 7):
            p.page.mouse.move(x + dx * i / 6, y + dy * i / 6)
        p.app.settle(80)
        now = field.input_value()
        p.page.mouse.up()
        p.app.settle(100)
        done = field.input_value()
        check(now != old, f'{mode}: the number stays {old} during the drag (then {done})')
        check(now == done, f'{mode}: {now} during the drag, {done} afterwards')


if __name__ == '__main__':
    run(CASES, 'browser_live_update_check')
