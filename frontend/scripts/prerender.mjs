import { readFile, writeFile } from 'node:fs/promises';
import { getDetailImageHints, renderHome } from '../.prerender/entry-server.js';

const entry = new URL('../dist/index.html', import.meta.url);
const detailImages = JSON.stringify(getDetailImageHints()).replaceAll('<', '\\u003c');
const app = await renderHome();
const document = await readFile(entry, 'utf8');
await writeFile(entry, document
  .replace('{} /* sport-detail-images */', () => detailImages)
  .replace('<div id="root"></div>', () => '<div id="root">' + app + '</div>'));
