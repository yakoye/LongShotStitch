"""Drives the page the way a person does: only clicks, drags, taps and keys.

Internal state is read to check results and to find where a handle is drawn, never written.
"""
from __future__ import annotations

import io
import sys

from PIL import Image, ImageChops, ImageDraw

import lss_harness as harness
from lss_harness import App, check, noise, png, solid

POP = '#toolPopover'
RED, BLUE = '#ef4444', '#3b82f6'


def scenario(title, mobile=False, size=None, touch=False):
    """Give a case the sentence that is printed in the scenario list."""
    def mark(function):
        function.title = title
        function.mobile = mobile
        if size:
            function.viewport = {'width': size[0], 'height': size[1]}
        function.touch = touch
        return function
    return mark


def page_image(width=800, height=600, seed=5):
    """Looks like a screenshot: white page, rows of black text-like marks, a photo at the right."""
    image = Image.new('RGB', (width, height), '#ffffff')
    draw = ImageDraw.Draw(image)
    for y in range(20, height - 10, 24):
        for x in range(20, int(width * .7), 12):
            if (x * 7 + y * 13 + seed) % 5:
                draw.rectangle((x, y, x + 7, y + 9), fill='#1f2937')
    image.paste(noise(int(width * .22), int(height * .3), seed, 8), (int(width * .75), int(height * .1)))
    return png(image)


def changed(before, after, floor=12):
    """(bounding box, number of pixels) that differ between two results."""
    check(before.size == after.size, f'size changed {before.size} -> {after.size}')
    diff = ImageChops.difference(before.convert('RGB'), after.convert('RGB')).convert('L').point(lambda v: 255 if v > floor else 0)
    return diff.getbbox(), diff.histogram()[255]


def same(before, after, message, allowed=0):
    box, count = changed(before, after)
    check(count <= allowed, f'{message}: {count} px differ in {box}')


class Person:
    def __init__(self, app: App, mobile=False):
        self.app, self.page, self.mobile = app, app.page, mobile

    # --- getting started ---
    def open(self, *images):
        self.app.add(*(images or (page_image(),)))
        self.go('annotate')
        return self

    def go(self, section):
        if self.mobile:
            self.tap(self.page.locator(f'#mobilePrimaryNav [data-mobile-section="{section}"]'))
        else:
            self.tap(self.page.locator(f'.sidebar [data-mode="{ {"annotate": "tools", "stitch": "seam", "cut": "cut"}.get(section, section) }"]'))
        self.app.settle()

    def tap(self, locator, **kw):
        (locator.tap if self.mobile else locator.click)(**kw)
        self.app.settle(50)

    # --- tools and properties ---
    def tool(self, group):
        dock = '#mobileAnnotationTools' if self.mobile else '#toolDock'
        button = self.page.locator(f'{dock} [data-tool-group="{group}"]')
        if self.app.js('state.toolSettings.group') != group or group == 'select':
            self.tap(button)
        check(self.app.js('state.toolArmed') is not None and self.app.js('state.toolSettings.group') == group, f'tool {group} is not active')
        return self

    def panel(self):
        """Make the properties visible, on a phone by tapping the tool or the object's button."""
        pop = self.page.locator(POP)
        if not pop.is_visible():
            if self.mobile and self.app.js('selectedAnnotationIndex()') >= 0 and self.page.locator('[data-quick="props"]').count():
                self.tap(self.page.locator('[data-quick="props"]'))
            else:
                dock = '#mobileAnnotationTools' if self.mobile else '#toolDock'
                self.tap(self.page.locator(f'{dock} [data-tool-group="{self.app.js("state.toolSettings.group")}"]'))
        check(pop.is_visible(), 'the properties do not open')
        return pop

    def choose(self, key, value):
        """Press the option `key`=`value`, whether it belongs to the tool or to the selected object."""
        pop = self.panel()
        self.tap(pop.locator(f'button[data-tool-setting="{key}"][data-value="{value}"], button[data-ann="{key}"][data-value="{value}"]').first)

    def width(self, value):
        self.tap(self.panel().locator('[data-width-picker]').first)
        self.tap(self.page.locator('.width-picker-option').filter(has=self.page.get_by_text(str(value), exact=True)))

    def kind(self, name):
        """Select the tool and variant that draws `name`."""
        group, key, value = KINDS[name][:3]
        self.tool(group)
        if key:
            self.choose(key, value)
        if name in ('boxFill', 'circleFill') and not self.app.js('state.toolSettings.shapeFill'):
            self.tap(self.panel().locator('button[data-tool-setting="shapeFill"]'))
        if self.mobile and self.page.locator(POP).is_visible():
            self.tap(self.page.locator(f'#mobileAnnotationTools [data-tool-group="{group}"]'))

    # --- on the picture ---
    def point(self, x, y):
        return self.app.screen(x, y)

    def click(self, x, y, **kw):
        if self.mobile:
            self.page.touchscreen.tap(*self.point(x, y))
            self.app.settle()
        else:
            self.app.click(x, y, **kw)

    def drag(self, x1, y1, x2, y2, steps=8):
        if not self.mobile:
            return self.app.drag(x1, y1, x2, y2, steps)
        (ax, ay), (bx, by) = self.point(x1, y1), self.point(x2, y2)
        self.touch([[(ax, ay)]] + [[(ax + (bx - ax) * i / steps, ay + (by - ay) * i / steps)] for i in range(1, steps + 1)])

    def touch(self, frames):
        """Real touch input. Every frame lists the positions of the fingers."""
        client = self.page.context.new_cdp_session(self.page)
        for i, frame in enumerate(frames):
            client.send('Input.dispatchTouchEvent', {'type': 'touchStart' if not i else 'touchMove', 'touchPoints': [{'x': x, 'y': y, 'id': n} for n, (x, y) in enumerate(frame)]})
            self.page.wait_for_timeout(8)
        client.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
        client.detach()
        self.app.settle(100)

    def draw(self, name, x1=200, y1=150, x2=400, y2=300):
        self.kind(name)
        if name == 'text':
            self.click(x1, y1)
            self.type('Hi 你好')
        elif name == 'badge':
            self.click(x1, y1)
        else:
            self.drag(x1, y1, x2, y2)
        self.app.settle(80)

    def type(self, text, finish=True):
        editor = self.page.locator('#inlineTextEditor')
        check(editor.is_visible(), 'no place to type')
        self.page.keyboard.type(text)
        if finish:
            self.page.keyboard.press('Control+Enter')
            self.app.settle()

    def middle(self, index=-1):
        """A point of the object that can be grabbed."""
        a = self.app.ann(index)
        b = self.app.js(f'annotationTransformBounds(state.annotations.at({index}))')
        if a['type'] in ('box', 'circle') and not self.mobile:  # a fingertip grabs the inside
            return (b['x'] + b['w'] * .25, b['y'] + 1) if a['type'] == 'box' else (b['x'] + b['w'] * .309, b['y'] + b['h'] * .038)
        return b['x'] + b['w'] / 2, b['y'] + b['h'] / 2

    def pick(self, index=-1):
        self.tool('select')
        self.click(*self.middle(index))
        want = self.app.js(f'state.annotations.length + ({index})') if index < 0 else index
        check(self.app.js('selectedAnnotationIndex()') == want, f'clicking the object did not select it ({self.app.js("selectedAnnotationIndex()")} instead of {want})')

    def handle(self, *kinds):
        """Position of a drawn handle, e.g. 'annotationResize:se'."""
        for kind in kinds:
            name, _, side = kind.partition(':')
            spot = self.app.js(f"(()=>{{const h=hitAreas.find(h=>h.type==='{name}'&&(!'{side}'||h.handle==='{side}'));return h&&[h.x+h.w/2,h.y+h.h/2]}})()")
            if spot:
                return spot
        return None

    def undo(self):
        self.tap(self.page.locator('#mobileUndoBtn' if self.mobile else '#undoBtn'))
        self.app.settle(80)

    def redo(self):
        self.tap(self.page.locator('#mobileRedoBtn' if self.mobile else '#redoBtn'))
        self.app.settle(80)

    def result(self):
        return self.app.composition().convert('RGB')

    def count(self, kind=None):
        return self.app.js('state.annotations.length' if not kind else f"state.annotations.filter(a=>a.type==='{kind}').length")

    def reopen(self):
        """Save the project with the menu and open the file again."""
        before = len(self.app.downloads)
        self.tap(self.page.locator('#mobileFileBtn' if self.mobile else '#fileMenuBtn'))
        self.tap(self.page.locator('[data-mobile-file="saveProject"]').locator('visible=true'))
        for _ in range(60):
            if len(self.app.downloads) > before:
                break
            self.page.wait_for_timeout(50)
        check(len(self.app.downloads) > before, 'saving the project produced no file')
        data = open(self.app.downloads[-1].path(), 'rb').read()
        self.page.reload()
        self.page.locator('#projectInput').set_input_files({'name': 'p.json', 'mimeType': 'application/json', 'buffer': data})
        self.page.wait_for_function('() => window.__lss("state.images.length") > 0')
        self.app.settle(250)


#            tool group, option key, option value
KINDS = {
    'box': ('shape', 'shapeKind', 'box'), 'circle': ('shape', 'shapeKind', 'circle'),
    'boxFill': ('shape', 'shapeKind', 'box'), 'line': ('arrow', 'arrowKind', 'line'),
    'arrow': ('arrow', 'arrowKind', 'arrow'), 'doubleArrow': ('arrow', 'arrowKind', 'doubleArrow'),
    'pen': ('pen', 'penKind', 'pen'), 'highlight': ('pen', 'penKind', 'highlight'),
    'text': ('text', None, None), 'badge': ('badge', None, None),
    'mosaic': ('mosaic', 'mosaicKind', 'mosaic'), 'mosaicPen': ('mosaic', 'mosaicKind', 'free'),
}
NAMES = {'box': '矩形框', 'circle': '圆形框', 'boxFill': '实心矩形', 'line': '直线', 'arrow': '箭头', 'doubleArrow': '双箭头', 'pen': '铅笔',
         'highlight': '荧光笔', 'text': '文字', 'badge': '标号', 'mosaic': '马赛克', 'mosaicPen': '马赛克画笔'}


def buttons_problem(page, roots):
    """Every visible control must be inside its panel and the window, reachable, big enough and named."""
    return page.evaluate("""roots => {
      const problems=[], phone=innerWidth<=760;
      for(const root of roots) for(const box of document.querySelectorAll(root)) for(const el of box.querySelectorAll('button,input,select')){
        if(el.closest('[hidden]')||el.classList.contains('selection-custom-color-input')) continue;
        let r=el.getBoundingClientRect(); const cs=getComputedStyle(el);
        if(!r.width||!r.height||cs.visibility==='hidden'||cs.display==='none') continue;
        const name=(el.getAttribute('aria-label')||el.title||el.textContent||el.closest('label')?.textContent||'').trim();
        const id=root+' '+(name||el.outerHTML.slice(0,90));
        if(!name) problems.push('no name: '+id);
        el.scrollIntoView({block:'nearest',inline:'nearest'}); r=el.getBoundingClientRect();
        const x=r.x+r.width/2, y=r.y+r.height/2, hit=document.elementFromPoint(x,y);
        if(!(hit&&(el===hit||el.contains(hit)||hit.contains(el)&&hit.tagName==='LABEL'))) problems.push('covered or outside: '+id+' by '+(hit?.className||hit?.tagName));
        for(let p=el.parentElement;p&&p!==document.body;p=p.parentElement){
          const s=getComputedStyle(p); if(s.overflowX==='visible'&&s.overflowY==='visible') continue;
          const q=p.getBoundingClientRect(); if(r.left<q.left-1||r.right>q.right+1){ problems.push('cut off: '+id+' '+Math.round(r.left)+'-'+Math.round(r.right)+' in '+Math.round(q.left)+'-'+Math.round(q.right)); break; }
        }
        if(r.left<-1||r.right>innerWidth+1) problems.push('off screen: '+id);
      }
      return [...new Set(problems)];
    }""", roots)


def hidden_sideways(page, roots):
    """Rows whose content is wider than the row: part of it is out of sight."""
    return page.evaluate("""roots => roots.flatMap(root=>[...document.querySelectorAll(root+' .pop-section-body')].filter(el=>el.getBoundingClientRect().width && el.scrollWidth>el.clientWidth+1).map(el=>(el.parentElement.title||'?')+' '+el.scrollWidth+'>'+el.clientWidth))""", roots)


def run(cases, title):
    if '--list' in sys.argv:
        sys.stdout.reconfigure(encoding='utf-8')
        for number, case in enumerate(cases, 1):
            print(f'{number}. {case.title}')
        return
    harness.run_cases([person(case) for case in cases], title)


def person(case):
    """Turn `case(p)` into a harness case that receives a Person."""
    def wrapped(app):
        case(Person(app, getattr(case, 'mobile', False)))
    wrapped.__name__ = case.__name__
    wrapped.__dict__.update(case.__dict__)
    return wrapped
