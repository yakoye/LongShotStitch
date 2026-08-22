const fs = require('fs');
const path = require('path');

const html = fs.readFileSync(path.resolve(__dirname, '..', 'LongShotStitch.html'), 'utf8');

const required = [
  "const APP_VERSION = 'v2.0.15'",
  'const IMPORT_PIPELINE = {',
  'desktopConcurrency: 2',
  'mobileConcurrency: 1',
  'async function decodeImageFile(',
  'async function readImageFileRecord(',
  'let previewProxyWorkers = 0',
  'function releaseImageRenderResources(',
  "item.dataset.proxyStatus = im.proxyStatus || 'none'",
  'paintSignature !== miniMapPaintSignature',
  'screenScale <= previewScale * 1.08',
  'const TILE_RENDER = {',
  'const tileCache = new Map()',
  'const tileQueue = []',
  'const imageElementStore = new Map()',
  'const previewImageStore = new Map()',
  'let tileGeneration = 0',
  'mobileBudgetBytes: 72 * 1024 * 1024',
  'desktopBudgetBytes: 256 * 1024 * 1024',
  'function chooseTileLevel(',
  'function visibleWorldRect(',
  'function drawImageTiles(',
  'function enforceTileCacheBudget(',
  'createImageBitmap(im.img',
  'async function undo()',
  'async function redo()',
  'async function toggleAutoStitch()',
  'let historyRestoreBusy = false',
  'function beginHistoryTransaction(',
  'function commitHistoryTransaction(',
  'function cancelHistoryTransaction(',
  "mobileCutSubmode: 'split'",
  'extractRegions: []',
  'extractLockWidth: true',
  "data-mobile-cut-mode=\"extract\"",
  "data-mode=\"extract\"",
  'function drawExtractOverlay(',
  'function exportExtractedImage(',
  "if(state.mode === 'extract') exportExtractedImage()"
];

for (const token of required) {
  if (!html.includes(token)) throw new Error(`missing large-image/history token: ${token}`);
}

const forbidden = [
  'restoreFromSnapshot(last);',
  'restoreFromSnapshot(next);',
  "im.previewDataUrl = canvasEl.toDataURL('image/jpeg', 0.78)"
];

for (const token of forbidden) {
  if (html.includes(token)) throw new Error(`legacy behavior remains: ${token}`);
}

console.log('large_image_history_check ok');
