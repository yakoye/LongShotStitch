#!/usr/bin/env python3
"""Every kind of annotation x every operation, on the desktop and on a phone. `--list` prints the scenarios."""
from scenario_ui import NAMES, changed, check, run, same, scenario

CASES = []
DEVICES = ((False, '电脑'), (True, '手机'))


def each(title, operation, kinds=NAMES, devices=DEVICES):
    def register(function):
        for mobile, device in devices:
            for name in kinds:
                @scenario(f'{device}：{title.format(NAMES[name])}', mobile=mobile)
                def case(p, name=name):
                    p.open()
                    function(p, name)
                case.__name__ = f'{"m" if mobile else "d"}_{operation}_{name}'
                CASES.append(case)
        return function
    return register


def inside(box, area, message, margin=46):
    check(box, f'{message}: nothing changed')
    check(box[0] >= area[0] - margin and box[1] >= area[1] - margin and box[2] <= area[2] + margin and box[3] <= area[3] + margin, f'{message}: {box} is not within {area}')


@each('画{}，位置和导出结果正确，撤销后原样', 'draw')
def draw(p, name):
    clean = p.result()
    p.draw(name)
    check(p.count() == 1, f'{p.count()} objects instead of 1')
    drawn = p.result()
    box, count = changed(clean, drawn)
    check(count > 150, f'only {count} px were drawn')
    if name in ('text', 'badge'):
        inside(box, (200, 150, 420, 230), 'drawn in the wrong place', 60)
    else:
        inside(box, (200, 150, 400, 300), 'drawn in the wrong place', p.app.ann()['lineWidth'] / 2 + 18 if name == 'mosaicPen' else 30)
    p.undo()
    same(clean, p.result(), 'undo left something')
    p.redo()
    same(drawn, p.result(), 'redo differs')


@each('点中{}拖到别处，撤销重做', 'move')
def move(p, name):
    clean = p.result()
    p.draw(name)
    first = p.result()
    p.pick()
    x, y = p.middle()
    before = p.app.ann()
    p.drag(x, y, x + 100, y + 80)
    after = p.app.ann()
    check(abs(after['x'] - before['x'] - 100) <= 2 and abs(after['y'] - before['y'] - 80) <= 2, f"moved by {after['x'] - before['x']},{after['y'] - before['y']}")
    moved = p.result()
    old, new = changed(clean, first)[0], changed(clean, moved)[0]
    check(abs(new[0] - old[0] - 100) <= 14 and abs(new[1] - old[1] - 80) <= 14, f'picture moved from {old} to {new}')
    p.undo()
    same(first, p.result(), 'undo differs')
    p.redo()
    same(moved, p.result(), 'redo differs')


@each('拉{}的控制点改大小', 'resize')
def resize(p, name):
    p.draw(name)
    first = p.result()
    p.pick()
    spot = p.handle('annotationResize:se', 'annotationLineEnd', 'annotationPathEnd')
    check(spot, 'no handle is shown')
    p.drag(spot[0], spot[1], spot[0] + 70, spot[1] + 60)
    grown = p.result()
    check(changed(first, grown)[1] > 60, 'nothing changed')
    check(p.count() == 1, 'dragging a handle created an object')
    p.undo()
    same(first, p.result(), 'undo differs')


@each('旋转{}', 'rotate', [n for n in NAMES if n not in ('line', 'arrow', 'doubleArrow', 'badge')], DEVICES[:1])
def rotate(p, name):
    p.draw(name)
    first = p.result()
    p.pick()
    spot = p.handle('annotationRotate')
    if not spot:  # strokes show their two ends; the angle is a number in the panel
        field = p.panel().locator('input[data-ann="rotation"]')
        check(field.count() == 1, 'no way to rotate')
        field.fill('30')
        field.press('Tab')
    else:
        a = p.app.js('(()=>{const b=annotationTransformBounds(state.annotations[0]);return [b.x+b.w/2,b.y+b.h/2]})()')
        p.drag(spot[0], spot[1], a[0] + 110, a[1] - 40)
    check(abs(p.app.ann().get('rotation') or 0) > 10, f"rotation is {p.app.ann().get('rotation')}")
    check(changed(first, p.result())[1] > 60, 'the picture did not change')
    p.undo()
    same(first, p.result(), 'undo differs')


@each('改{}的颜色和粗细', 'style')
def style(p, name):
    p.draw(name)
    first = p.result()
    p.pick()
    if name.startswith('mosaic'):
        pop = p.panel()
        p.tap(pop.locator('[data-ann-mosaic-preset][data-grid="8"]'))
        check(changed(first, p.result())[1] > 100, 'the strength does nothing')
    else:
        p.choose('color', '#22c55e')
        green = sum(n for n, (r, g, b) in p.result().getcolors(1 << 24) if g > 150 and r < 120 and b < 150)
        check(green > 60 or name == 'highlight' and changed(first, p.result())[1] > 100, f'only {green} green px')
        if name not in ('text', 'badge', 'boxFill'):
            second = p.result()
            values = p.panel().locator('[data-width-picker]').first.get_attribute('data-width-values').split(',')
            p.width(values[-1])
            check(changed(second, p.result())[1] > 60, 'the width does nothing')
            p.undo()
        p.undo()
    if name.startswith('mosaic'):
        p.undo()
    same(first, p.result(), 'undo differs')
    check(p.count() == 1, 'the object is gone')


@each('复制再删除{}', 'copy')
def copy(p, name):
    p.draw(name)
    first = p.result()
    p.pick()
    p.tap(p.panel().locator('#duplicateAnnotationBtnFloat'))
    check(p.count() == 2, 'no copy')
    check(changed(first, p.result())[1] > 40, 'the copy cannot be seen')
    p.tap(p.panel().locator('#deleteAnnotationBtnFloat'))
    check(p.count() == 1, 'the copy was not deleted')
    same(first, p.result(), 'deleting the copy changed the original')


@each('{}压在实心块下面再提到最上面', 'layer', [n for n in NAMES if n != 'boxFill' and not n.startswith('mosaic')], DEVICES[:1])
def layer(p, name):
    p.draw(name)
    p.draw('boxFill', 150, 100, 480, 360)
    covered = p.result()
    p.tool('select')
    p.tap(p.page.locator('#layerCard .layer-name').last)
    check(p.app.js('selectedAnnotationIndex()') == 0, 'the list did not select it')
    p.tap(p.panel().locator('[data-layer-action="front"]'))
    check(changed(covered, p.result())[1] > 60, 'still hidden after bringing it to the front')
    p.tap(p.panel().locator('[data-layer-action="back"]'))
    same(covered, p.result(), 'sending it back differs')


@each('带{}的工程保存后重开，还能接着改', 'reopen')
def reopen(p, name):
    p.draw(name)
    first = p.result()
    p.reopen()
    same(first, p.result(), 'the reopened picture differs', 3)
    p.go('annotate')
    p.pick()
    x, y = p.middle()
    p.drag(x, y, x + 60, y + 60)
    check(changed(first, p.result())[1] > 60, 'it can no longer be moved')


if __name__ == '__main__':
    run(CASES, 'browser_scenarios_matrix_check')
