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

if (!html.includes('function drawSeamLoupe') || !html.includes('function seamLoupeTrack')) {
  throw new Error('active seam editing must render a dedicated seam loupe');
}

if (!html.includes("hitAreas.push({type:'seamLoupe'") || !html.includes("drag?.type === 'seamLoupe'")) {
  throw new Error('seam loupe must expose an independent drag interaction');
}

if (!/state\.orientation === 'vertical'\s*\? \(p\.x - drag\.startScreen\.x\)[\s\S]*?: \(p\.y - drag\.startScreen\.y\)/.test(html)) {
  throw new Error('seam loupe must move along the seam axis for both orientations');
}

if (!html.includes('drawLoupeImageSample') || !html.includes('drawImageItem(c, {')) {
  throw new Error('seam loupe must reuse the progressive image/tile rendering path');
}

if (!html.includes('function drawSplitDraftLoupe') || !html.includes("drag?.type !== 'splitDraft'")) {
  throw new Error('divider loupe must only render during an active split-line drag');
}

if (!html.includes('interactive:false') || !html.includes('loupeFocus:state.orientation')) {
  throw new Error('divider loupe must follow the grabbed line position without becoming a separate draggable object');
}

if (!html.includes('showPlacementGuide:true') || !html.includes("draggingSplit ? 1 : 2.5") || !html.includes('c.setLineDash([7/state.zoom,6/state.zoom])')) {
  throw new Error('divider drag must show a thin dashed placement guide on the canvas and inside the loupe');
}

if (!html.includes('function drawCanvasCropLoupe') || !html.includes("drag?.type !== 'canvasCrop'")) {
  throw new Error('overall crop must show a temporary precision loupe only while its edge is dragged');
}

if (!html.includes('function drawImageCropLoupe') || !html.includes("drag?.type !== 'imageCrop'")) {
  throw new Error('single-image crop must show a temporary precision loupe only while its edge is dragged');
}

if (!html.includes('syntheticUncroppedImageItem') || !html.includes('uncropped:true')) {
  throw new Error('single-image crop loupe must sample the original pixels outside the current crop');
}

if (!html.includes('function drawCutLineLoupe') || !html.includes("drag?.type !== 'cutLine'")) {
  throw new Error('row and column cut lines must show a temporary precision loupe while dragged');
}

if (!html.includes("orientation:vertical?'vertical':'horizontal'")) {
  throw new Error('precision loupe orientation must follow the dragged edge instead of the stitch direction');
}

if (!html.includes("'canvasCrop','imageCrop','cutLine','seamBefore','seamAfter','seamCenter'].includes(finished.type)")) {
  throw new Error('crop and cut loupes must request a clean frame immediately after pointer release');
}

if (!html.includes('function visibleLineCenter') || !html.includes("visibleLineCenter(line.x1,line.x2,'x')") || !html.includes("visibleLineCenter(line.y1,line.y2,'y')")) {
  throw new Error('active crop and seam controls must follow the visible part of long edges');
}

if (!html.includes("drawSeamPill(c, visibleLineCenter(0,layout.fullWidth,'x')") || !html.includes("drawPill(c, pos, visibleLineCenter(0,layout.fullHeight,'y')")) {
  throw new Error('seam and divider buttons must remain in the current long-image viewport');
}

console.log('drag_math_check ok');
