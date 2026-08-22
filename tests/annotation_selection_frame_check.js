const fs = require('fs');
const path = require('path');

const html = fs.readFileSync(path.resolve(__dirname, '..', 'LongShotStitch.html'), 'utf8');

const required = [
  "c.strokeStyle = '#3370ff';",
  'c.setLineDash([]);',
  'const handleRadius = (isMobileLayout() ? 5.5 : 4.5) / state.zoom;',
  'const hs = (isMobileLayout() ? 18 : 12) / state.zoom;',
  'c.arc(hp.x,hp.y,handleRadius,0,Math.PI*2);',
  "c.fillStyle = '#ffffff';",
  'drawLineSelectionHandles(c, a, i, hs);',
  'drawFreePathSelectionHandles(c,a,i,hs);',
  "type:'annotationPathStart'",
  "type:'annotationPathEnd'",
];

for (const token of required) {
  if (!html.includes(token)) throw new Error(`selection frame contract missing: ${token}`);
}

const overlayStart = html.indexOf('function drawToolsOverlay(c, layout)');
const overlayEnd = html.indexOf('function drawLoupeOverlay', overlayStart);
const overlay = html.slice(overlayStart, overlayEnd > overlayStart ? overlayEnd : overlayStart + 12000);

if (/setLineDash\(\[[^\]]*[1-9][^\]]*\]\)/.test(overlay)) {
  throw new Error('selected annotation frame must not use a dashed outline');
}
if (overlay.includes('fillRect(hp.x-hs/2')) {
  throw new Error('selected annotation resize handles must be round, not square');
}
const freeBranchStart = overlay.indexOf('if(isFreePathAnnotation(a)){');
const freeBranchEnd = overlay.indexOf('} else if(!isLineAnnotation(a)){', freeBranchStart);
if (freeBranchStart < 0 || freeBranchEnd < 0 || !overlay.slice(freeBranchStart, freeBranchEnd).includes('drawFreePathSelectionHandles')) {
  throw new Error('free paths must use their dedicated endpoint-only selection branch');
}

console.log('annotation_selection_frame_check ok');
