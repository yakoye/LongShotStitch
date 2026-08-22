const fs = require('fs');
const path = require('path');

const html = fs.readFileSync(path.resolve(__dirname, '..', 'LongShotStitch.html'), 'utf8');
const required = [
  "watermarkLayout:'single'",
  'watermarkSizeMin:24',
  'watermarkSizeMax:48',
  'watermarkAngleMin:-24',
  'watermarkAngleMax:-12',
  "watermarkArea:'full'",
  'watermarkSeed:137',
  'function stableWatermarkRandom',
  'function watermarkAreaBounds',
  'function watermarkInstances',
  'function selectOrCreateWatermark',
  'function rememberWatermarkSettings',
  "const isLiveInputEdit = inp.tagName === 'INPUT'",
  "['single','grid','random']",
  "['full','center','top','bottom']",
  'layoutMode:watermarkLayoutMode(s,true)',
  'seed:s.watermarkSeed || 137',
];
for (const token of required) {
  if (!html.includes(token)) throw new Error(`watermark layout contract missing: ${token}`);
}

const start = html.indexOf('function stableWatermarkRandom');
const end = html.indexOf('function watermarkAreaBounds', start);
const source = html.slice(start, end).trim();
const stableWatermarkRandom = new Function(`${source}; return stableWatermarkRandom;`)();
const first = stableWatermarkRandom(4242);
const second = stableWatermarkRandom(4242);
const a = Array.from({length:12}, () => first());
const b = Array.from({length:12}, () => second());
if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error('same watermark seed must produce the same sequence');
const third = stableWatermarkRandom(4243);
const c = Array.from({length:12}, () => third());
if (JSON.stringify(a) === JSON.stringify(c)) throw new Error('different watermark seeds must produce different sequences');
if (a.some(value => value < 0 || value >= 1)) throw new Error('watermark random values must stay in [0, 1)');

console.log('watermark_layout_check ok');
