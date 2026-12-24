const fs = require('fs');
const path = require('path');

const html = fs.readFileSync(path.resolve(__dirname, '..', 'LongShotStitch.html'), 'utf8');

const groups = ['hand','select','marquee','shape','pen','arrow','text','badge','mosaic','eraser','watermark'];
for (const group of groups) {
  if (!html.includes(`['${group}'`) && !html.includes(`data-tool-group="${group}"`)) {
    throw new Error(`missing annotation group: ${group}`);
  }
}
for (const mobileGroup of ['hand','select','marquee','shape','pen','arrow','text','badge','mosaic','eraser','watermark']) {
  if (!html.includes(`class="mobile-tool-group`) || !html.includes(`data-tool-group="${mobileGroup}"`)) {
    throw new Error(`mobile annotation group missing: ${mobileGroup}`);
  }
}

const createdTypes = ['box','boxFill','circle','circleFill','line','arrow','doubleArrow','text','badge','watermark','pen','highlight','mosaic','mosaicPen'];
for (const type of createdTypes) {
  if (!html.includes(`type === '${type}'`) && !html.includes(`type==='${type}'`)) {
    throw new Error(`annotation type not implemented: ${type}`);
  }
}

const requiredBehavior = [
  'function commitToolDraft',
  'applyActiveTool()',
  "if(type === 'text')",
  'openInlineTextEditor',
  'openMobileTextEditor',
  'annotationResizeHandles',
  'annotationRotate',
  'annotationLineStart',
  'annotationLineEnd',
  'deleteSelectedAnnotation',
  'duplicateSelectedAnnotation',
  'moveSelectedAnnotationLayer',
  'reverseSelectedArrow',
  'data-reverse-arrow',
  'copyPixelSelection',
  'cutPixelSelection',
  'pastePixelClipboard'
];
for (const token of requiredBehavior) {
  if (!html.includes(token)) throw new Error(`missing annotation behavior: ${token}`);
}

for (const token of [
  "mosaicKind:'mosaic', mosaicGrid:20, mosaicBlur:20, mosaicBrushWidth:64",
  "{id:'strong',label:'强',grid:20,blur:20",
  "chip('mosaicKind','free',s.mosaicKind==='free',icon('pencil'),'画笔')",
  "widthControl('mosaicBrushWidth',toolSize('mosaicBrushWidth'),20,600"
]) {
  if (!html.includes(token)) throw new Error(`strong or brush mosaic default missing: ${token}`);
}

if (html.includes('data-tool-setting="textBg"') || html.includes('data-ann="bg"')) {
  throw new Error('text background controls returned');
}
const popStart = html.indexOf('function annotationPopover');
const popEnd = html.indexOf('function updateAnnotationInput', popStart);
const popover = html.slice(popStart, popEnd);
const mosaicStart = popover.indexOf("if(a.type==='mosaic' || a.type==='mosaicPen')");
if (mosaicStart < 0) throw new Error('mosaic edit panel branch missing');
const mosaicEnd = popover.indexOf('return annotationPopover', mosaicStart);
const mosaicBlock = popover.slice(mosaicStart, mosaicEnd > mosaicStart ? mosaicEnd : undefined);
if (mosaicBlock.includes("colorPalette('color'")) {
  throw new Error('mosaic edit panel must not show an ineffective color control');
}
const duplicateStart = html.indexOf('function duplicateSelectedAnnotation');
if (!html.slice(duplicateStart, html.indexOf('\n  }\n', duplicateStart)).includes("['cutout','watermark'].includes(a.type)")) {
  throw new Error('single-watermark behavior must be preserved during duplication');
}

console.log('annotation_tool_matrix_check ok');
