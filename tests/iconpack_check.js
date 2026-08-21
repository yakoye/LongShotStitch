const fs = require('fs');
const path = require('path');

const root = path.resolve(__dirname, '..');
const html = fs.readFileSync(path.join(root, 'LongShotStitch.html'), 'utf8');

const required = [
  "const APP_VERSION = 'v1.49.0'",
  'const iconPack = Object.freeze({',
  'function icon(name, className=',
  'data-icon="folder-open"',
  'data-icon="undo-2"',
  'data-icon="upload"',
  'data-icon="mouse-pointer-2"',
  'data-icon="scan-dashed"',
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
  '<span class="mi">⌫</span>'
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
