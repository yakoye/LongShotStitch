const fs = require('fs');
const path = require('path');

const root = path.resolve(__dirname, '..');
const html = fs.readFileSync(path.join(root, 'LongShotStitch.html'), 'utf8');

const required = [
  "const APP_VERSION = 'v2.0.0-rc1'",
  'const iconPack = Object.freeze({',
  'function icon(name, className=',
  'data-icon="folder-open"',
  'data-icon="undo-2"',
  'data-icon="upload"',
  'data-icon="mouse-pointer-2"',
  'data-icon="scan-dashed"',
  "'merge':'<rect width=\"18\" height=\"18\" x=\"3\" y=\"3\" rx=\"2\"/><path d=\"M3 12h18\"/>'",
  "'split':'<path d=\"M5 8V5c0-1 1-2 2-2h10c1 0 2 1 2 2v3\"/><path d=\"M19 16v3c0 1-1 2-2 2H7c-1 0-2-1-2-2v-3\"/><path d=\"M4 12h16\"/>'",
  "'mosaic-pixels':'<rect x=\"3\" y=\"3\" width=\"5\" height=\"5\" rx=\".7\" fill=\"currentColor\" stroke=\"none\"/>",
  "mosaic:'mosaic-pixels'",
  "icon('bring-to-front')",
  "icon('copy')",
  "icon('trash-2')"
];

for (const token of required) {
  if (!html.includes(token)) throw new Error(`missing icon pack token: ${token}`);
}

const forbidden = [
  '<span>📁</span>',
  '>↶</button>',
  '>↷</button>',
  '>⛶</span>',
  '>⬆</span>',
  '<span class="mi">⌖</span>',
  '<span class="mi">✎</span>',
  '<span class="mi">↗</span>',
  '<span class="mi">⌫</span>',
  "mosaic:'grid-2x2-x'"
];

for (const token of forbidden) {
  if (html.includes(token)) throw new Error(`legacy icon remains: ${token}`);
}

const registryBlock = html.slice(
  html.indexOf('const iconPack = Object.freeze({'),
  html.indexOf('function icon(name, className=')
);
const registered = new Set(
  [...registryBlock.matchAll(/^\s*'([^']+)':/gm)].map(match => match[1])
);
const referenced = new Set([
  ...[...html.matchAll(/data-icon="([^"]+)"/g)].map(match => match[1]),
  ...[...html.matchAll(/\bicon\('([^']+)'/g)].map(match => match[1])
]);

for (const name of referenced) {
  if (!registered.has(name)) throw new Error(`icon is referenced but not registered: ${name}`);
}

if ((html.match(/<svg\b/g) || []).length !== 2) {
  throw new Error('standalone SVG markup must be limited to favicon and the shared icon renderer');
}

console.log('iconpack_check ok');
