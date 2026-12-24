const fs = require('fs');
const path = require('path');

const file = path.resolve(__dirname, '..', 'LongShotStitch.html');
const html = fs.readFileSync(file, 'utf8');

const seamBranchStart = html.indexOf("if(['seamBefore','seamAfter','seamCenter'].includes(drag.type))");
if (seamBranchStart < 0) throw new Error('seam drag branch missing');

const seamBranchEnd = html.indexOf('\n    }\n  }\n\n  function onPointerUp', seamBranchStart);
const seamBranch = html.slice(seamBranchStart, seamBranchEnd);

if (!seamBranch.includes('drag.startScreen')) {
  throw new Error('seam drag must use pointer screen delta so pan compensation cannot cancel movement');
}

if (seamBranch.includes('w.y - drag.start.y') || seamBranch.includes('w.x - drag.start.x')) {
  throw new Error('seam drag must not compute movement from pan-adjusted world coordinates');
}

if (!html.includes("const side = h.type === 'activeDragAfter' ? 'after' : 'before';") || !html.includes('startScreen:') || !html.includes('sourceScale:seamDragSourceScale(h.index, side)')) {
  throw new Error('direct seam handle drags must capture startScreen and the affected image scale');
}

if (!html.includes('shouldFreezeViewportForActiveEdit')) {
  throw new Error('seam edit mode must expose a viewport-freeze guard');
}

if (!html.includes('if(!shouldFreezeViewportForActiveEdit()) clampPanToLayout(layoutCache);')) {
  throw new Error('render must skip pan clamping while seam/divider active edit is in progress');
}

if (!html.includes("state.activeHandle?.kind === 'seamCenter'")) {
  throw new Error('viewport freeze must cover active seam center editing until the done check is clicked');
}

if (!html.includes("['seamCenter','canvasCrop','imageCrop'].includes(state.activeHandle?.kind)")) {
  throw new Error('viewport freeze must cover active crop editing so pan compensation is not clamped away');
}

if (!html.includes("'canvasCrop','imageCrop'")) {
  throw new Error('viewport freeze must cover live canvas/image crop drags');
}

if (!html.includes('commitCanvasCrop') || !html.includes("finishedActive?.kind === 'canvasCrop'")) {
  throw new Error('canvas crop done must commit the cropped result before the next tool uses it');
}

if (!html.includes('applyCanvasCropToImages')) {
  throw new Error('canvas crop commit must distribute crop into original images instead of flattening');
}

const commitStart = html.indexOf('async function commitCanvasCrop');
const commitTail = html.slice(commitStart).search(/\r?\n\r?\n  async function generateSubtitleStitch/);
const commitEnd = commitTail < 0 ? -1 : commitStart + commitTail;
if (commitStart < 0 || commitEnd < 0) throw new Error('commitCanvasCrop block missing');
const commitBlock = html.slice(commitStart, commitEnd);
if (commitBlock.includes('state.images = [record]')) {
  throw new Error('canvas crop commit must not flatten all images into one record');
}

if (commitBlock.includes('fitToView(false)')) {
  throw new Error('canvas crop commit must preserve current zoom instead of forcing fit-to-view');
}

if (!html.includes('baseCropFromEffectiveCrop')) {
  throw new Error('canvas crop distribution must subtract seam crop before writing image.crop');
}

if (!html.includes('layoutDistanceToSourcePixels')) {
  throw new Error('divider insert must convert layout distance back to source pixels using image scale');
}

if (!html.includes("layoutDistanceToSourcePixels(pos - target.y, target, 'y')") || !html.includes("layoutDistanceToSourcePixels(pos - target.x, target, 'x')")) {
  throw new Error('divider insert must keep the inserted seam at the same visual position for vertical and horizontal layouts');
}

if (!html.includes('splitDraftHitPad')) {
  throw new Error('divider draft drag hit area must stay finger-sized at low zoom');
}

if (!html.includes("drag && ['splitDraft','seamBefore','seamAfter','seamCenter','canvasCrop','imageCrop'].includes(drag.type)")) {
  throw new Error('viewport freeze must cover split draft dragging');
}

if (!html.includes('seamDragSourceScale')) {
  throw new Error('seam dragging must convert screen movement through the affected image scale');
}

if (!html.includes('/ Math.max(0.0001, drag.sourceScale || 1)')) {
  throw new Error('seam dragging must divide movement by source scale so large images drag smoothly');
}

if (!html.includes('id="desktopLoupeBtn"') || !html.includes('id="mobileLoupeBtn"') || !html.includes('id="floatingLoupe"')) {
  throw new Error('the editor must expose matching desktop/mobile loupe toggles and one draggable lens');
}

if (!html.includes('.floating-loupe{') || !html.includes('width:100px;height:100px') || !html.includes('border-radius:14px')) {
  throw new Error('the global loupe must use the compact 100px rounded-square design');
}

if (!html.includes('function drawDirectScreenLoupe') || !html.includes('c.drawImage(canvas,x1,y1,x2-x1,y2-y1,dx,dy,dw,dh)')) {
  throw new Error('the global loupe must directly enlarge the final editor canvas under its center');
}

for (const token of [
  'focusX:0,focusY:0',
  'function positionFloatingLoupeForFocus',
  'grabX:e.clientX-lensRect.left',
  'grabY:e.clientY-lensRect.top',
  'floatingLoupeState.left = e.clientX-rect.left-floatingLoupeDrag.grabX',
  'const focusX = floatingLoupeState.left+lensWidth/2',
  'drawDirectScreenLoupe(lctx,pixelWidth,pixelHeight,focusX,focusY,cssWidth,cssHeight,magnification)'
]) {
  if (!html.includes(token)) throw new Error(`loupe physical-drag behavior missing: ${token}`);
}

if (!html.includes('function drawFloatingLoupeCrosshair') || !html.includes('const centerX = pixelWidth/2') || !html.includes('drawFloatingLoupeCrosshair(lctx,pixelWidth,pixelHeight,dpr)')) {
  throw new Error('the loupe must mark its exact center sample with a crosshair and point');
}

if (!html.includes('focusX-sourceCssWidth/2') || !html.includes('focusY-sourceCssHeight/2')) {
  throw new Error('loupe sampling must remain centered exactly under the lens without clamping its source');
}

if (!html.includes("floatingLoupe?.addEventListener('pointermove'") || !html.includes('clampFloatingLoupePosition()')) {
  throw new Error('the global loupe must support bounded free dragging on desktop and touch screens');
}

if (!html.includes("draggingSplit ? 1 : 2.5") || !html.includes('c.setLineDash([7/state.zoom,6/state.zoom])')) {
  throw new Error('divider dragging must retain a thin dashed placement guide');
}

if (!html.includes('function visibleLineCenter') || !html.includes("visibleLineCenter(line.x1,line.x2,'x')") || !html.includes("visibleLineCenter(line.y1,line.y2,'y')")) {
  throw new Error('active crop and seam controls must follow the visible part of long edges');
}

const mobilePanBlock = html.slice(html.indexOf("if(drag.type === 'pan')"), html.indexOf("if(['extractCreate'", html.indexOf("if(drag.type === 'pan')")));
if (!mobilePanBlock.includes("drag.axis = Math.abs(dx) > Math.abs(dy) ? 'x' : 'y'") ||
    !mobilePanBlock.includes("if(drag.axis === 'y') state.pan.y = drag.pan.y + dy * factor") ||
    !mobilePanBlock.includes("if(drag.axis === 'x') state.pan.x = drag.pan.x + dx * factor")) {
  throw new Error('one mobile pan stroke must move along one axis only');
}
if (!html.includes('pinchState = null;\n          activePointers.clear();') || !html.includes("stage.addEventListener('lostpointercapture'")) {
  throw new Error('mobile pinch must clear stale pointers before the next drag');
}

if (!html.includes("drawSeamPill(c, visibleLineCenter(0,layout.fullWidth,'x')") || !html.includes("drawPill(c, pos, visibleLineCenter(0,layout.fullHeight,'y')")) {
  throw new Error('seam and divider buttons must remain in the current long-image viewport');
}

console.log('drag_math_check ok');
