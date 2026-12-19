// Geometry is authored in a common 800 × 500 arena coordinate system.
const arenaArt: Record<string, { guides: string; trajectory: string }> = {
  athletics: {
    guides: 'M-20 487C111 366 219 342 396 399S675 453 838 282M-20 456C109 335 230 318 400 373S662 420 838 250M-20 427C111 308 242 292 405 347S654 390 838 220',
    trajectory: 'M-20 456C109 335 230 318 400 373S662 420 838 250',
  },
  football: {
    guides: 'M-10 424H325L443 489M-10 377H224L315 424M106 377 23 424M-10 453H370M69 424Q133 385 201 424',
    trajectory: 'M11 451Q164 315 343 390',
  },
  badminton: {
    guides: 'M-42 482 248 287H725M-42 450 233 264H722M-42 415 217 240H698M156 482 397 287',
    trajectory: 'M56 392Q123 212 351 131',
  },
  swimming: {
    guides: 'M-20 422Q58 386 132 413T272 413 412 413 552 413 692 413 833 413M-20 448Q58 412 132 439T272 439 412 439 552 439 692 439 833 439M-20 474Q58 438 132 465T272 465 412 465 552 465 692 465 833 465',
    trajectory: 'M-20 448Q58 412 132 439T272 439 412 439 552 439 692 439 833 439',
  },
};

export function getArenaArt(slug: string) {
  return Object.hasOwn(arenaArt, slug) ? arenaArt[slug] : undefined;
}
