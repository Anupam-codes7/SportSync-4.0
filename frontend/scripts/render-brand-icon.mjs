import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { chromium } from '@playwright/test';
import { symbolBox, symbolPaths, wordmarkBox, wordmarkPaths, wordmarkTransform } from '../src/components/brandGeometry.ts';

const publicDir = new URL('../public/', import.meta.url);
const brandDir = new URL('media/brand/', publicDir);
const tokens = await readFile(new URL('../src/styles/tokens.css', import.meta.url), 'utf8');
const brandStyles = await readFile(new URL('../src/components/brand.css', import.meta.url), 'utf8');

function value(property, stylesheet = tokens) {
  const match = stylesheet.match(new RegExp(property + ':\\s*(#[a-f0-9]+)', 'i'));
  if (!match) throw new Error('Missing colour ' + property);
  return match[1];
}

const obsidian = value('--obsidian');
const chalk = value('--chalk-white');
const volt = value('--electric-volt');
const dark = {
  arc: volt,
  green: value('--brand-green', brandStyles),
  blue: value('--kinetic-blue'),
  runner: chalk,
  runnerShade: value('--blue-light'),
  sport: chalk,
  sync: volt,
};
const lightStyles = brandStyles.split(":root[data-theme='light']")[1];
const light = {
  ...dark,
  arc: value('--brand-arc', lightStyles),
  green: value('--brand-green', lightStyles),
  runner: obsidian,
  runnerShade: value('--blue-ink'),
  sport: obsidian,
  sync: value('--brand-sync', lightStyles),
};
const mono = Object.fromEntries(Object.keys(dark).map((part) => [part, obsidian]));

function svg(box, label, content) {
  return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="' + box + '"><title>' + label + '</title>' + content + '</svg>\n';
}
function paths(parts, palette) {
  return parts.map(([part, d, offset]) => '<path fill="' + palette[part] + '" d="' + d + '"' +
    (offset ? ' transform="translate(' + offset + ' 0)"' : '') + '/>').join('');
}
function mark(x, y, width, height, palette) {
  return '<svg x="' + x + '" y="' + y + '" width="' + width + '" height="' + height + '" viewBox="' + symbolBox + '">' +
    paths(symbolPaths, palette) + '</svg>';
}
function lettering(x, y, width, height, palette) {
  return '<svg x="' + x + '" y="' + y + '" width="' + width + '" height="' + height + '" viewBox="' + wordmarkBox + '">' +
    '<g transform="' + wordmarkTransform + '">' + paths(wordmarkPaths, palette) + '</g></svg>';
}

function horizontal(palette) {
  return svg('0 0 418 88', 'SportSync', mark(2, 2, 120, 84, palette) + lettering(128, 26, 290, 36, palette));
}
function stacked(palette) {
  return svg('0 0 560 384', 'SportSync — Your Sporting Hub',
    mark(91, 0, 378, 264, palette) + lettering(0, 269, 560, 70, palette) +
    '<path d="M14 365H62M498 365H546" stroke="' + palette.arc + '"/>' +
    '<text x="280" y="372" fill="' + palette.sport + '" font-family="Arial,sans-serif" font-size="19" font-weight="700" ' +
    'letter-spacing="5" text-anchor="middle">YOUR SPORTING HUB</text>');
}

await mkdir(brandDir, { recursive: true });
const vectorAssets = {
  'sportsync-logo-horizontal-dark.svg': horizontal(dark),
  'sportsync-logo-horizontal-light.svg': horizontal(light),
  'sportsync-logo-stacked-dark.svg': stacked(dark),
  'sportsync-logo-stacked-light.svg': stacked(light),
  'sportsync-logo-icon.svg': svg(symbolBox, 'SportSync runner', paths(symbolPaths, dark)),
  'sportsync-logo-icon-light.svg': svg(symbolBox, 'SportSync runner', paths(symbolPaths, light)),
  'sportsync-logo-monochrome.svg': horizontal(mono),
};
await Promise.all(Object.entries(vectorAssets).map(([name, content]) => writeFile(new URL(name, brandDir), content)));

const favicon = svg('0 0 128 128', 'SportSync runner',
  '<rect width="128" height="128" rx="23" fill="' + obsidian + '"/>' + mark(3, 14, 122, 100, dark));
await writeFile(new URL('favicon.svg', publicDir), favicon);

const browser = await chromium.launch({ channel: 'chrome' });
try {
  const page = await browser.newPage({ deviceScaleFactor: 1 });
  await page.setContent('<style>body { margin: 0; background:' + obsidian + ' } body > svg { display:block;width:100vw;height:100vh }</style>' + favicon);
  const rasters = new Map();
  for (const size of [16, 32, 48, 180, 192, 512]) {
    await page.setViewportSize({ width: size, height: size });
    rasters.set(size, await page.screenshot());
  }
  for (const [name, size] of [['apple-touch-icon.png', 180], ['icon-192.png', 192], ['icon-512.png', 512]]) {
    await writeFile(new URL(name, publicDir), rasters.get(size));
  }
  const sizes = [16, 32, 48];
  const directory = Buffer.alloc(6 + sizes.length * 16);
  directory.writeUInt16LE(1, 2);
  directory.writeUInt16LE(sizes.length, 4);
  let imageOffset = directory.length;
  for (const [index, size] of sizes.entries()) {
    const offset = 6 + index * 16;
    directory[offset] = directory[offset + 1] = size;
    directory.writeUInt16LE(1, offset + 4);
    directory.writeUInt16LE(32, offset + 6);
    directory.writeUInt32LE(rasters.get(size).length, offset + 8);
    directory.writeUInt32LE(imageOffset, offset + 12);
    imageOffset += rasters.get(size).length;
  }
  await writeFile(new URL('favicon.ico', publicDir), Buffer.concat([directory, ...sizes.map((size) => rasters.get(size))]));
} finally {
  await browser.close();
}
