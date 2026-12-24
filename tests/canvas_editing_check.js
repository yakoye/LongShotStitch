const fs = require('fs');
const path = require('path');
const html = fs.readFileSync(path.resolve(__dirname, '..', 'LongShotStitch.html'), 'utf8');

function blockBetween(startToken, endToken) {
  const start = html.indexOf(startToken);
  const end = html.indexOf(endToken, start + startToken.length);
  if (start < 0 || end < 0) throw new Error(`missing block: ${startToken}`);
  return html.slice(start, end);
}

const required = [
  "const APP_VERSION = 'v2.3.1'",
  "canvasPadding: { top: 0, right: 0, bottom: 0, left: 0 }",
  "canvasBackground: '#ffffff'",
  "eraserMode:'local'",
  'pointInsideAnnotationErasure',
  'drawAnnotationWithErasures',
  'applyCanvasExpansion',
  'classifyCanvasShrinkSelection',
  'deleteAndShrinkSelection',
  'computeExportTargetSize',
  'exportResizeEnabled',
  'data-photo-preset="one-inch"',
  'data-photo-preset="two-inch"',
  'data-selection-action="shrink"'
];
for (const token of required) {
  if (!html.includes(token)) throw new Error(`missing canvas editing token: ${token}`);
}

const drawBlock = blockBetween('function drawAnnotations', 'function annotationRawBounds');
if (html.includes("inlineTextIndex === i && a.type === 'text') continue") || !/\.inline-text-editor\{[^}]*-webkit-text-fill-color:transparent/.test(html)) {
  throw new Error('while editing, the Canvas must draw the real text and the editor must only show the caret');
}

const commitBlock = blockBetween('function commitToolDraft', 'function cancelToolDraft');
if (!commitBlock.includes('state.selected = null') || !commitBlock.includes('applyActiveTool()') || commitBlock.includes('setSelectedAnnotation(finished.index')) {
  throw new Error('drawing tools must stay active without selecting the completed stroke');
}
const overlayBlock = blockBetween('function drawToolsOverlay', 'function measureTextAnnotation');
if (!overlayBlock.includes("drag?.type === 'toolCreate'") || !overlayBlock.includes('!activeToolDraft')) {
  throw new Error('active freehand drawing must not show a selection frame before pointer-up');
}

const setToolBlock = blockBetween('function setToolGroup', 'function mobileToolGroupTap');
if (!setToolBlock.includes("sameGroup && group === 'select'") || !setToolBlock.includes('state.selected = null')) {
  throw new Error('clicking the active select tool must clear the selection');
}

const shrinkSource = blockBetween('function classifyCanvasShrinkSelection', 'async function deleteAndShrinkSelection').trim();
const classifyCanvasShrinkSelection = new Function(`return (${shrinkSource});`)();
const full = {fullWidth:100, fullHeight:80};
let result = classifyCanvasShrinkSelection({shape:'rect',x:0,y:0,w:100,h:10,ready:true}, full);
if (result?.axis !== 'y' || result.start !== 0 || result.end !== 10) throw new Error('top full-width strip must be shrinkable');
result = classifyCanvasShrinkSelection({shape:'rect',x:0,y:25,w:100,h:10,ready:true}, full);
if (result?.axis !== 'y' || result.start !== 25 || result.end !== 35) throw new Error('internal full-width strip must be shrinkable');
result = classifyCanvasShrinkSelection({shape:'rect',x:20,y:0,w:30,h:10,ready:true}, full);
if (result?.axis !== 'y' || result.start !== 0 || result.end !== 10) throw new Error('single-edge selection must map to an edge band');
result = classifyCanvasShrinkSelection({shape:'rect',x:20,y:20,w:30,h:10,ready:true}, full);
if (result !== null) throw new Error('ordinary internal rectangle must not shrink the canvas');
result = classifyCanvasShrinkSelection({shape:'ellipse',x:0,y:0,w:100,h:10,ready:true}, full);
if (result !== null) throw new Error('non-rectangular selections must not shrink the canvas');

const exportSource = blockBetween('function computeExportTargetSize', 'function exportTargetSettings').trim();
const computeExportTargetSize = new Function(`return (${exportSource});`)();
result = computeExportTargetSize(256, 256, {enabled:true,width:128,height:128,lockRatio:true});
if (result.width !== 128 || result.height !== 128) throw new Error('exact icon export size failed');
result = computeExportTargetSize(400, 300, {enabled:true,width:200,height:0,lockRatio:true});
if (result.width !== 200 || result.height !== 150) throw new Error('locked export aspect ratio failed');

console.log('canvas_editing_check ok');
