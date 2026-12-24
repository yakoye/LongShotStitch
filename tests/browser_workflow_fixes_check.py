#!/usr/bin/env python3
"""v2.1: remaining workflow defects (issue list group C)."""
from __future__ import annotations

import json

from PIL import Image

from lss_harness import check, mobile_case, png, run_cases, solid




@mobile_case
def c01_pinch_interrupts_drag_cleanly(app):
    app.add(solid(600, 900, '#336699'), solid(600, 900, '#996633'))
    app.js("setMode('imageCrop'); state.selected={type:'image',index:0}; state.activeHandle={kind:'imageCrop',index:0,edge:'top'}; requestRender()")
    app.settle()
    steps = app.js('history.length')
    app.js("""startActiveDrag({x:0,y:0},{x:100,y:100});
      onPointerMove({pointerId:1,clientX:100,clientY:120,shiftKey:false,preventDefault(){}});
      activePointers.set(1,{x:100,y:100}); activePointers.set(2,{x:200,y:300}); beginPinchZoom(); activePointers.clear(); pinchState=null;""")
    app.settle(200)
    changed = app.js('state.images[0].crop.top') != 0
    check(not changed or app.js('history.length') == steps + 1, 'a pinch left a change that cannot be undone')


def c02_no_gap_line_between_scaled_pictures(app):
    app.js("state.canvasBackground='#00ff00'")
    app.add(solid(301, 407, '#202020'), solid(500, 333, '#202020'), solid(777, 611, '#202020'))
    image = app.composition()
    worst = max(max(image.getpixel((150, y))[:3]) for y in range(image.height))
    check(worst <= 40, f'a light line shows between pictures of different width (level {worst})')


def c03_failed_import_leaves_no_step(app):
    app.add(solid(300, 300))
    steps = app.js('history.length')
    app.page.locator('#fileInput').set_input_files([{'name': 'x.png', 'mimeType': 'image/png', 'buffer': b'not an image'}])
    app.settle(400)
    check(app.js('history.length') == steps, 'a failed import added an empty undo step')
    check('失败' in app.toast(), f'no failure message: {app.toast()!r}')


def c03_failed_paste_is_reported(app):
    app.add(solid(300, 300))
    app.tool('select')
    steps = app.js('history.length')
    app.page.evaluate("""() => window.__lss("pasteExternalImageAsAnnotation([new File(['x'],'x.png',{type:'image/png'})])").catch(()=>{})""")
    app.settle(300)
    check(app.js('history.length') == steps and '失败' in app.toast(), f'failed paste: toast={app.toast()!r}')


def c04_paste_in_text_field_stays_there(app):
    app.add(solid(400, 400))
    app.tool('text')
    app.click(100, 100)
    app.settle(100)
    app.page.evaluate("""async () => {
      const c=document.createElement('canvas'); c.width=c.height=20;
      await navigator.clipboard.write([new ClipboardItem({
        'text/html':new Blob([`<b>hi</b><img src="${c.toDataURL()}">`],{type:'text/html'}),
        'text/plain':new Blob(['hi'],{type:'text/plain'})})]);
    }""")
    app.key('Control+v')
    app.settle(300)
    check(app.js('state.images.length') == 1 and app.js("state.annotations.filter(a=>a.type==='patch').length") == 0, 'pasting text into the editor imported a picture')
    check('hi' in app.page.locator('#inlineTextEditor').input_value(), 'pasted text is missing')


def c05_ctrl_s_exports_current_mode(app):
    app.add(solid(300, 300))
    app.mode('cut')
    start = len(app.downloads)
    app.key('Control+s')
    for _ in range(40):
        app.settle(100)
        if len(app.downloads) - start >= 3:
            break
    check(len(app.downloads) - start == 3, f'Ctrl+S in cut mode exported {len(app.downloads) - start} file(s) instead of 3')


def c06_useless_keys_add_no_steps(app):
    app.add(solid(300, 300), solid(300, 300))
    app.js("setMode('seam'); state.selected={type:'seam',index:0}")
    steps = app.js('history.length')
    app.key('ArrowLeft')
    app.key('ArrowRight')
    app.js("state.selected={type:'image',index:0}; setMode('extract')")
    app.key('ArrowUp')
    check(app.js('history.length') == steps, 'keys that change nothing still add undo steps')


@mobile_case
def c07_loupe_button_keeps_mode(app):
    app.add(solid(600, 900))
    app.page.locator('[data-mobile-section="annotate"]').click()
    app.page.locator('#mobileLoupeBtn').click()
    app.settle()
    check(app.js('state.mode') == 'tools', f"opening the magnifier switched to {app.js('state.mode')}")
    check(app.js('state.mobileSection') == 'annotate', 'opening the magnifier lost the active section')


def c08_minimap_shows_current_look(app):
    app.add(solid(400, 4000))
    app.tool('select')
    app.annotate(type='box', x=20, y=20, w=360, h=3900, lineWidth=2)
    app.settle(100)
    before = app.js('miniMapPaintSignature')
    app.js('state.annotations[0].lineWidth=90; requestRender()')
    app.settle(200)
    check(app.js('miniMapPaintSignature') != before, 'the overview map keeps showing the old line width')


def c09_project_strings_are_escaped(app):
    app.add(solid(300, 300))
    data = json.loads(app.js('snapshot()'))
    evil = '#ff0000"><img src=x onerror="window.__pwned=1">'
    data['mode'] = 'tools'
    data['toolArmed'] = 'select'
    data['annotations'] = [{'id': 'a', 'type': 'box', 'x': 10, 'y': 10, 'w': 50, 'h': 50, 'color': evil, 'opacity': 1, 'lineWidth': 4}]
    data['selected'] = {'type': 'annotation', 'index': 0, 'id': 'a'}
    data['toolSettings'].update({'color': evil, 'textColor': evil, 'group': 'select'})
    app.page.locator('#projectInput').set_input_files({'name': 'p.json', 'mimeType': 'application/json', 'buffer': json.dumps(data).encode()})
    app.settle(400)
    app.js("setMode('tools'); setSelectedAnnotation(0,true); renderToolDock()")
    app.settle(200)
    for group in ('shape', 'text'):
        app.js(f"setToolGroup('{group}')")
        app.settle(100)
    check(not app.page.evaluate('() => window.__pwned'), 'a project file can run code in the page')


def c10_same_picture_in_two_formats_once(app):
    app.page.evaluate("""() => {
      const make = type => { const c=document.createElement('canvas'); c.width=60; c.height=40; const b=atob(c.toDataURL(type).split(',')[1]); return new File([Uint8Array.from(b,x=>x.charCodeAt(0))],'image',{type}); };
      const items=[make('image/png'),make('image/jpeg')].map(file=>({type:file.type,kind:'file',getAsFile:()=>file}));
      const event=new Event('paste',{bubbles:true,cancelable:true});
      Object.defineProperty(event,'clipboardData',{value:{items,files:[],types:['Files'],getData:()=>''}});
      document.dispatchEvent(event);
    }""")
    app.settle(400)
    check(app.js('state.images.length') == 1, f"one copied picture was added {app.js('state.images.length')} times")


def c11_drop_without_mime_type(app):
    data = solid(60, 40)
    app.page.evaluate("bytes => window.__lss('handleDroppedFiles')([new File([Uint8Array.from(bytes)],'photo.png')])", list(data))
    app.settle(400)
    check(app.js('state.images.length') == 1, 'a dropped picture without a MIME type was refused')


def c12_continuous_paste_keeps_order(app):
    app.page.evaluate("""async () => {
      for(const [w,h] of [[90,40],[91,40],[92,40],[93,40],[94,40]]){
        const c=document.createElement('canvas'); c.width=w; c.height=h;
        const blob=await new Promise(r=>c.toBlob(r));
        const file=new File([blob],'s.png',{type:'image/png'});
        const event=new Event('paste',{bubbles:true,cancelable:true});
        Object.defineProperty(event,'clipboardData',{value:{items:[{type:'image/png',kind:'file',getAsFile:()=>file}],types:['Files'],getData:()=>''}});
        document.dispatchEvent(event);
      }
    }""")
    app.settle(700)
    check(app.js('state.images.map(i=>i.width).join()') == '90,91,92,93,94', f"paste order: {app.js('state.images.map(i=>i.width).join()')}")


def c13_pasted_objects_keep_order(app):
    app.add(solid(800, 800))
    app.tool('select')
    app.page.evaluate("""async () => {
      for(const [w,h] of [[90,40],[91,40],[92,40]]){
        const c=document.createElement('canvas'); c.width=w; c.height=h;
        const blob=await new Promise(r=>c.toBlob(r));
        const file=new File([blob],'s.png',{type:'image/png'});
        const event=new Event('paste',{bubbles:true,cancelable:true});
        Object.defineProperty(event,'clipboardData',{value:{items:[{type:'image/png',kind:'file',getAsFile:()=>file}],types:['Files'],getData:()=>''}});
        document.dispatchEvent(event);
      }
    }""")
    app.settle(700)
    check(app.js('state.annotations.map(i=>i.w).join()') == '90,91,92', f"paste order: {app.js('state.annotations.map(i=>i.w).join()')}")
    app.undo()
    check(app.js('state.annotations.map(i=>i.w).join()') == '90,91', 'each paste must be its own undo step')


CASES = [value for name, value in list(globals().items()) if name.startswith('c') and name[1:3].isdigit() and callable(value)]

if __name__ == '__main__':
    run_cases(CASES, 'browser_workflow_fixes_check')
