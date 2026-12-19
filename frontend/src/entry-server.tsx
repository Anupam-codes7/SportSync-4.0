import { renderToString } from 'react-dom/server';
import { StaticRouter } from 'react-router-dom';
import { App } from './App';
import { featuredEditorial } from './catalogue/data';
import expandedEditorial from './catalogue/editorial-expansion.json';
import { detailArtworkSizes, getSportArtwork } from './catalogue/sportArtwork';

export function getDetailImageHints() {
  const photographed = expandedEditorial.filter((sport) => sport.image.endsWith('-spotlight.webp'));
  return Object.fromEntries([...featuredEditorial, ...photographed].map((sport) => {
    const { src, srcSet } = getSportArtwork(sport, 'detail');
    return [sport.slug, { src, srcSet, sizes: detailArtworkSizes }];
  }));
}

export function renderHome() {
  return renderToString(<StaticRouter location="/"><App /></StaticRouter>);
}
