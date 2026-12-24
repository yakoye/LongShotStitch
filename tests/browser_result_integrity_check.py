#!/usr/bin/env python3
"""v2.1: nothing may be lost, leaked or misplaced (issue list group A)."""
from __future__ import annotations

import json

from PIL import Image

from lss_harness import check, count_color, is_green, is_red, noise, png, run_cases, solid

# A 60x40 green "secret" that a red cover annotation has to keep hidden.
SECRET = (120, 200, 60, 40, '#00c800')
COVER = dict(type='redact', x=110, y=190, w=80, h=60, color='#ff0000')


def with_secret(width=400, height=600):
    return solid(width, height, '#ffffff', [SECRET])


def greens(image):
    return count_color(image, is_green)


# --- A1 exports that ignored annotations -------------------------------------------------

def a01_cut_export_contains_annotations(app):
    app.add(with_secret())
    app.annotate(**COVER)
    app.mode('cut')
    parts = app.exported('exportCutImages()', 3)
    check(sum(p.height for p in parts) == 600, 'cut pieces must still add up to the source height')
    check(sum(greens(p) for p in parts) == 0, 'covered content leaked into the cut export')
    check(sum(count_color(p, is_red) for p in parts) >= 80 * 60 * .95, 'cover annotation is missing from the cut export')


def a01_crop_export_contains_annotations(app):
    app.add(with_secret())
    app.annotate(**COVER)
    app.js("state.images[0].crop={top:100,right:0,bottom:100,left:40}")
    app.settle()
    out = app.exported('exportCroppedImage()')[0]
    check(out.size == (360, 400), f'crop export size changed: {out.size}')
    check(greens(out) == 0, 'covered content leaked into the single image crop export')


def a01_extract_export_contains_annotations(app):
    app.add(with_secret())
    app.annotate(**COVER)
    app.mode('extract')
    app.js("state.extractRegions=[{id:'e1',imageId:state.images[0].id,x:100,y:150,w:200,h:150}]")
    out = app.exported('exportExtractedImage()')[0]
    check(out.size == (200, 150), f'extract export size changed: {out.size}')
    check(greens(out) == 0, 'covered content leaked into the extract export')


def a01_scaled_image_keeps_source_resolution(app):
    app.add(solid(200, 300), with_secret(400, 600))
    app.js("state.annotations.push({id:'c',type:'redact',x:55,y:395,w:40,h:30,color:'#ff0000',opacity:1})")
    app.mode('cut')
    app.js("state.selected={type:'image',index:1}; state.cutSettings={mode:'rows',rows:2,cols:1}; ensureCutLines(true)")
    parts = app.exported('exportCutImages()', 2)
    check([p.size for p in parts] == [(400, 300), (400, 300)], f'cut export lost source resolution: {[p.size for p in parts]}')
    check(sum(greens(p) for p in parts) == 0, 'covered content leaked for a scaled image')


# --- A2 annotations must follow the picture they were drawn on ---------------------------

def cover_second(app):
    app.add(solid(400, 500, '#eeeeee'), with_secret())
    app.annotate(**{**COVER, 'y': 690})
    check(greens(app.composition()) == 0, 'fixture: the cover must hide the secret')


def follows(app, action, message):
    cover_second(app)
    app.page.evaluate('code => window.__lss(code)', action)
    app.settle(250)
    image = app.composition()
    check(greens(image) == 0, message)
    check(count_color(image, is_red) > 500, message + ' (cover disappeared)')
    return image


def a02_follow_seam(app):
    follows(app, "pushHistory(); state.seams[0].afterCrop=90; renderProps(); requestRender()", 'seam change moved the picture away from its cover')


def a02_follow_before_seam(app):
    follows(app, "pushHistory(); state.seams[0].beforeCrop=130; renderProps(); requestRender()", 'seam change moved the picture away from its cover')


def a02_follow_image_crop(app):
    follows(app, "pushHistory(); state.images[0].crop.top=200; requestRender()", 'cropping the first picture uncovered the second')


def a02_follow_narrowing_crop(app):
    follows(app, "pushHistory(); state.images[0].crop.left=200; requestRender()", 'narrowing the layout uncovered the content')


def a02_follow_reorder(app):
    follows(app, "moveImage(1,-1)", 'reordering uncovered the content')


def a02_follow_remove(app):
    follows(app, "removeImage(0)", 'removing another picture uncovered the content')


def a02_follow_divider(app):
    follows(app, "toggleDivider(0)", 'inserting a divider uncovered the content')


def a02_follow_orientation(app):
    follows(app, "setOrientation('horizontal')", 'switching direction uncovered the content')


def a02_follow_split(app):
    follows(app, "splitImageAt(1,100); state.seams[1].afterCrop=30; requestRender()", 'splitting uncovered the content')


def a02_follow_canvas_crop_rescale(app):
    app.add(solid(200, 300, '#eeeeee'), with_secret(400, 600))
    app.annotate(**{**COVER, 'x': 55, 'y': 395, 'w': 40, 'h': 30})
    check(greens(app.composition()) == 0, 'fixture')
    app.js("setMode('canvasCrop'); state.canvasCrop={top:320,right:0,bottom:0,left:0}; commitCanvasCrop()")
    app.settle(200)
    check(app.js('state.images.length') == 1, 'fixture: the small image should be gone')
    check(greens(app.composition()) == 0, 'canvas crop rescaled the picture but not its cover')


def a02_follow_import_narrower(app):
    app.add(with_secret())
    app.annotate(**COVER)
    app.add(solid(200, 300, '#eeeeee'))
    check(app.js('computeLayout(true).fullWidth') == 200, 'fixture: layout should shrink')
    check(greens(app.composition()) == 0, 'importing a narrower picture uncovered the content')


def a02_undo_restores_positions(app):
    cover_second(app)
    before = app.ann()
    app.js("moveImage(1,-1)")
    app.settle(200)
    app.undo()
    after = app.ann()
    check([before[k] for k in 'xywh'] == [after[k] for k in 'xywh'], f'undo did not restore geometry: {before} {after}')
    app.js('redo()')
    app.settle(200)
    check(greens(app.composition()) == 0, 'redo uncovered the content')


def a02_mosaic_across_seam(app):
    app.add(solid(400, 300, '#ffffff', [(120, 260, 60, 40, '#00c800')]), solid(400, 300, '#ffffff', [(120, 0, 60, 40, '#00c800')]))
    app.annotate(type='redact', x=100, y=250, w=100, h=100, color='#ff0000')
    check(greens(app.composition()) == 0, 'fixture')
    app.js('moveImage(0,1)')
    app.settle(200)
    check(greens(app.composition()) == 0, 'a cover spanning two pictures must keep covering both halves')


def a02_drag_there_and_back(app):
    """Cropping past an annotation and back again must return it to its place."""
    cover_second(app)
    before = app.ann()
    for value in (40, 150, 260, 420, 260, 90, 0):
        app.js(f"state.seams[0].afterCrop={value}; requestRender()")
        app.settle(30)
    after = app.ann()
    check(all(abs(before[k] - after[k]) < .01 for k in 'xywh'), f'geometry drifted: {before} -> {after}')


# --- A3 clipboard ------------------------------------------------------------------------

COPY_IMAGE = """async color => {
  const canvas=document.createElement('canvas'); canvas.width=96; canvas.height=72;
  const c=canvas.getContext('2d'); c.fillStyle=color; c.fillRect(0,0,96,72);
  const blob=await new Promise(r=>canvas.toBlob(r,'image/png'));
  await navigator.clipboard.write([new ClipboardItem({'image/png':blob})]);
}"""


def a03_new_screenshot_wins_over_old_copy(app):
    app.add(solid(400, 600))
    app.tool('select')
    app.annotate(type='box', x=50, y=50, w=100, h=60)
    app.js("setSelectedAnnotation(0,true); renderProps(); requestRender()")
    app.key('Control+c')
    app.settle(200)
    app.page.evaluate(COPY_IMAGE, '#2563eb')
    app.key('Control+v')
    app.settle(400)
    check(app.ann()['type'] == 'patch', f"new screenshot was not pasted, got {app.ann()['type']}")


def a03_internal_copy_still_pastes(app):
    app.add(solid(400, 600))
    app.page.evaluate(COPY_IMAGE, '#2563eb')
    app.tool('select')
    app.annotate(type='box', x=50, y=50, w=100, h=60)
    app.js("setSelectedAnnotation(0,true); renderProps(); requestRender()")
    app.key('Control+c')
    app.settle(200)
    app.key('Control+v')
    app.settle(400)
    check(app.js('state.annotations.length') == 2 and app.ann()['type'] == 'box', 'a copied object must paste as an editable object')


def a03_paste_outside_tools_adds_picture(app):
    app.add(solid(400, 600))
    app.tool('select')
    app.annotate(type='box', x=50, y=50, w=100, h=60)
    app.js("setSelectedAnnotation(0,true)")
    app.key('Control+c')
    app.settle(200)
    app.mode('seam')
    app.page.evaluate(COPY_IMAGE, '#2563eb')
    app.key('Control+v')
    app.settle(400)
    check(app.js('state.images.length') == 2, 'pasting in stitch mode must add the screenshot as a picture')


# --- A4 overlap detection ----------------------------------------------------------------

def overlap_pair(overlap, width=360, height=500, seed=3):
    long = noise(width, height * 2 - overlap, seed, 6)
    return png(long.crop((0, 0, width, height))), png(long.crop((0, height - overlap, width, height * 2 - overlap)))


def a04_overlap_is_pixel_exact(app):
    for overlap in (101, 203):
        app.js("state.images=[]; state.seams=[]; requestRender()")
        app.add(*overlap_pair(overlap, seed=overlap))
        found = app.js('findOverlap(0)?.overlap')
        check(found == overlap, f'overlap {overlap} detected as {found}')


def a04_large_overlap(app):
    app.add(*overlap_pair(901, height=1300, seed=8))
    check(app.js('findOverlap(0)?.overlap') == 901, f"large overlap detected as {app.js('findOverlap(0)?.overlap')}")


def a04_blank_pages_do_not_overlap(app):
    a = solid(400, 600, '#ffffff', [(40, 60, 200, 14, '#333333'), (40, 300, 260, 14, '#333333')])
    b = solid(400, 600, '#ffffff', [(40, 200, 120, 14, '#333333'), (40, 420, 300, 14, '#333333')])
    app.add(a, b)
    check(app.js('findOverlap(0)') is None, f"unrelated white pages were matched: {app.js('findOverlap(0)')}")


def a04_different_pages_do_not_overlap(app):
    app.add(png(noise(360, 500, 11)), png(noise(360, 500, 12)))
    check(app.js('findOverlap(0)') is None, 'unrelated pictures were matched')


def a04_text_page_overlap(app):
    page = Image.new('RGB', (400, 1000), '#ffffff')
    from PIL import ImageDraw
    d = ImageDraw.Draw(page)
    import random
    rnd = random.Random(5)
    for y in range(20, 990, 26):
        x = 20
        while x < 340:
            w = rnd.randrange(8, 40)
            d.rectangle((x, y, x + w, y + 10), fill='#333333')
            x += w + rnd.randrange(5, 12)
    app.add(png(page.crop((0, 0, 400, 600))), png(page.crop((0, 463, 400, 1000))))
    check(app.js('findOverlap(0)?.overlap') == 137, f"text page overlap detected as {app.js('findOverlap(0)?.overlap')}")


def a04_auto_mode_keeps_manual_seams(app):
    a, b = overlap_pair(100)
    app.js('toggleAutoStitch()')
    app.add(a, b)
    app.js('pushHistory(); state.seams[0].afterCrop=133; requestRender()')
    app.add(png(noise(360, 500, 21)))
    check(app.js('state.seams[0].afterCrop') == 133, 'importing another picture overwrote a manually adjusted seam')


# --- A5 opening projects -----------------------------------------------------------------

def open_project(app, text):
    app.page.locator('#projectInput').set_input_files({'name': 'p.json', 'mimeType': 'application/json', 'buffer': text.encode('utf-8')})
    app.settle(400)


def a05_bad_projects_change_nothing(app):
    app.add(with_secret())
    app.annotate(**COVER)
    before = app.js('snapshot(true)')
    steps = app.js('history.length')
    broken = json.dumps({'images': [{'id': 'x', 'name': 'x', 'dataUrl': 'data:image/png;base64,AAAA'}], 'annotations': []})
    missing = json.dumps({'images': [{'id': 'nope', 'name': 'x'}], 'annotations': []})
    for label, text in (('empty object', '{}'), ('truncated', '{"images":['), ('other json', '{"name":"pkg","version":"1"}'), ('broken image', broken), ('missing image', missing)):
        app.js("dismissToast(); toastEl.textContent=''")
        open_project(app, text)
        check(app.js('snapshot(true)') == before, f'{label}: current work was changed')
        check(app.js('history.length') == steps, f'{label}: left an empty history step')
        check('工程' in app.toast() and '已打开' not in app.toast(), f'{label}: no error message, toast={app.toast()!r}')
    app.errors.clear()


def a05_project_round_trip(app):
    app.add(with_secret(), solid(400, 300, '#eeeeee'))
    app.annotate(**COVER)
    text = app.js('snapshot()')
    before = app.composition().tobytes()
    app.js("state.images=[]; state.annotations=[]; state.seams=[]; requestRender()")
    open_project(app, text)
    check(app.composition().tobytes() == before, 'reopened project renders differently')


# --- A6 undo keeps extracted pixels ------------------------------------------------------

def a06_undo_shrink_keeps_patch_pixels(app):
    app.add(with_secret())
    app.tool('marquee', 'marquee')
    app.js("state.selectionDraft={shape:'rect',x:0,y:180,w:400,h:90,points:[],ready:true}; finalizeSelectionAsTransform()")
    app.settle(400)
    check(greens(app.composition()) > 2000, 'fixture: extracted patch should show the green mark')
    app.js('deleteAndShrinkSelection()')
    app.settle(500)
    check(app.composition().height == 510, 'fixture: canvas should have shrunk')
    app.undo()
    check(greens(app.composition()) > 2000, 'the extracted object came back empty after undo')


# --- A7 erased parts belong to the object ------------------------------------------------

def erased_box(app):
    app.add(solid(600, 600))
    app.tool('select')
    app.annotate(type='boxFill', x=100, y=100, w=100, h=100, lineWidth=1)
    app.js("appendAnnotationErasure(state.annotations[0],{x:150,y:150},20); setSelectedAnnotation(0,true); renderProps(); requestRender()")
    app.settle()
    image = app.composition()
    check(image.getpixel((150, 150))[1] > 240, 'fixture: centre should be erased')


def a07_erasure_follows_move(app):
    erased_box(app)
    app.key('Shift+ArrowRight')
    app.key('Shift+ArrowRight')
    app.key('Shift+ArrowRight')
    image = app.composition()
    check(image.getpixel((180, 150))[1] > 240 and image.getpixel((142, 150))[1] < 80, 'erased hole stayed behind when the object moved')


def a07_erasure_follows_copy_and_scale(app):
    erased_box(app)
    app.js('duplicateSelectedAnnotation()')
    app.js("const c=state.annotations[1]; c.x=300; c.y=300; c.w=200; c.h=200; requestRender()")
    app.settle()
    image = app.composition()
    check(image.getpixel((400, 400))[1] > 240, 'erased hole did not follow a copied and enlarged object')
    check(image.getpixel((430, 400))[1] > 240, 'erased hole did not scale with the object')
    check(image.getpixel((150, 150))[1] > 240, 'original object changed')


# --- A8 export failure reporting ---------------------------------------------------------

def a08_encode_failure_is_reported(app):
    app.add(solid(300, 300))
    app.js("HTMLCanvasElement.prototype.toDataURL=()=>'data:,'; HTMLCanvasElement.prototype.toBlob=function(cb){setTimeout(()=>cb(null),0)}")
    app.js('exportImage()')
    app.settle(500)
    check('已导出' not in app.toast() and '失败' in app.toast(), f'failed export was reported as success: {app.toast()!r}')
    check(not app.downloads, 'an empty file was downloaded')


def a08_format_is_really_that_format(app):
    app.add(with_secret())
    for fmt, kind in (('png', 'PNG'), ('jpeg', 'JPEG'), ('webp', 'WEBP')):
        app.js(f"state.exportFormat='{fmt}'")
        image = app.exported('exportImage()')[0]
        check(image.format == kind and image.size == (400, 600), f'{fmt} export produced {image.format} {image.size}')


# --- A9 white border removal -------------------------------------------------------------

def a09_sparse_text_is_not_white(app):
    app.add(solid(800, 600, '#ffffff', [(380, 40, 20, 12, '#222222'), (100, 200, 600, 200, '#444444')]))
    crop = app.js('detectWhiteBorder(state.images[0].img)')
    check(crop['top'] <= 40, f'a short title line was treated as blank border: {crop}')


def a09_all_white_is_untouched(app):
    app.add(solid(500, 400))
    app.js('autoWhiteImage(0)')
    app.settle()
    check(app.js('state.images[0].crop.top') == 0 and app.js('state.images[0].crop.left') == 0, 'an all white picture was cropped to one pixel')


def a09_downsampled_edges_are_safe(app):
    app.add(solid(3000, 3700, '#ffffff', [(501, 703, 2000, 2000, '#444444')]))
    crop = app.js('detectWhiteBorder(state.images[0].img)')
    check(crop['top'] <= 703 and crop['left'] <= 501 and crop['bottom'] <= 3700 - 2703 and crop['right'] <= 3000 - 2501, f'content was cut: {crop}')
    check(crop['top'] >= 690 and crop['left'] >= 488, f'border was barely removed: {crop}')


def a09_existing_crop_is_kept(app):
    app.add(solid(500, 500, '#ffffff', [(0, 0, 500, 40, '#444444'), (100, 150, 300, 200, '#444444')]))
    app.js("state.images[0].crop={top:60,right:0,bottom:0,left:0}; autoWhiteImage(0)")
    app.settle()
    check(app.js('state.images[0].crop.top') == 150, f"existing crop was dropped: {app.js('JSON.stringify(state.images[0].crop)')}")


# --- A10 extraction is lossless ----------------------------------------------------------

def a10_extracted_pixels_are_lossless(app):
    source = noise(300, 300, 9, 2)
    app.add(png(source))
    app.tool('marquee', 'marquee')
    app.js("state.selectionDraft={shape:'rect',x:50,y:60,w:120,h:100,points:[],ready:true}; finalizeSelectionAsTransform()")
    app.settle(500)
    out = app.composition().convert('RGB')
    check(out.tobytes() == source.tobytes(), 'extracting an area changed its pixels')


# --- A11 crop limits ---------------------------------------------------------------------

def a11_nudge_and_inputs_are_limited(app):
    app.add(solid(200, 100, '#336699'), solid(200, 100, '#996633'))
    app.mode('canvasCrop')
    for _ in range(8):
        app.key('Control+ArrowUp')
    check(app.js('state.canvasCrop.top') <= 199, f"canvas crop left the picture: {app.js('state.canvasCrop.top')}")
    out = app.composition().convert('RGB')
    check(out.getpixel((0, 0)) == (0x99, 0x66, 0x33), 'over-cropped export is blank')
    app.js("state.canvasCrop={top:0,right:0,bottom:0,left:0}; setMode('seam')")
    app.js("state.selected={type:'seam',index:0}")
    for _ in range(6):
        app.key('Control+ArrowDown')
    check(app.js('state.seams[0].afterCrop') <= 99, f"seam crop left the picture: {app.js('state.seams[0].afterCrop')}")
    app.mode('imageCrop')
    app.js("state.selected={type:'image',index:0}")
    for _ in range(8):
        app.key('Control+ArrowLeft')
    check(app.js('state.images[0].crop.left') <= 199, f"image crop left the picture: {app.js('state.images[0].crop.left')}")


# --- A14 dropping a file next to the canvas ----------------------------------------------

def a14_drop_outside_canvas_is_safe(app):
    prevented = app.page.evaluate("""() => ['dragover','drop'].map(type => {
      const event = new DragEvent(type,{bubbles:true,cancelable:true,dataTransfer:new DataTransfer()});
      document.querySelector('.sidebar').dispatchEvent(event);
      return event.defaultPrevented;
    })""")
    check(prevented == [True, True], 'dropping a file on the sidebar makes the browser leave the page')


# --- A15 splitting keeps extraction areas ------------------------------------------------

def a15_split_keeps_extract_regions(app):
    app.add(with_secret())
    app.js("state.extractRegions=[{id:'e1',imageId:state.images[0].id,x:100,y:30,w:100,h:50},{id:'e2',imageId:state.images[0].id,x:100,y:400,w:100,h:50}]")
    app.js('splitImageAt(0,300)')
    app.settle()
    check(app.js('validExtractRegions().length') == 2, 'extraction areas were lost when the picture was split')


CASES = [value for name, value in list(globals().items()) if name.startswith('a') and name[1:3].isdigit() and callable(value)]

if __name__ == '__main__':
    run_cases(CASES, 'browser_result_integrity_check')
