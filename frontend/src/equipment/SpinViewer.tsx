import { useEffect, useRef, useState, type PointerEvent } from 'react';
import { sportStudy } from '../catalogue/sportArtwork';
import type { Item } from './api';

type Point = [number, number, number];
type Face = { points: Point[]; rgb: Point };
type Mesh = { faces: Face[]; strings: [Point, Point][] };
const range = (count: number) => Array.from({ length: count }, (_, index) => index);
const radians = Math.PI / 180;

function surface(rings: Point[][], rgb: Point, close = false): Face[] {
  const sections = close ? rings.length : rings.length - 1;
  return range(sections).flatMap((row) => {
    const from = rings[row], to = rings[(row + 1) % rings.length];
    return from.map((point, index) => {
      const next = (index + 1) % from.length;
      return { points: [point, from[next], to[next], to[index]], rgb };
    });
  });
}

const cone: Mesh = {
  faces: surface([[.55, 1.45], [.50, 1.60], [.39, 1.60], [.22, 1.35], [-.42, .48], [-.53, .42], [-.57, .34], [-.44, .30]]
    .map(([y, radius]) => range(48).map((index) => {
      const angle = index * Math.PI / 24;
      return [Math.cos(angle) * radius, y, Math.sin(angle) * radius] as Point;
    })), [242, 135, 39], true), strings: [],
};

const racquet: Mesh = {
  faces: [
    ...surface(range(48).map((segment) => range(8).map((index) => {
      const angle = segment * Math.PI / 24, cross = index * Math.PI / 4;
      return [(1.02 + .065 * Math.cos(cross)) * Math.cos(angle),
        (.92 + .065 * Math.cos(cross)) * Math.sin(angle) - .55, .065 * Math.sin(cross)] as Point;
    })), [55, 123, 248], true),
    ...surface([[.34, .055], [1.05, .055], [1.1, .13], [1.7, .13], [1.78, .15], [1.79, .01]]
      .map(([y, radius]) => range(14).map((index) => [Math.cos(index * Math.PI / 7) * radius, y,
        Math.sin(index * Math.PI / 7) * radius] as Point)), [46, 72, 111]),
  ],
  strings: range(15).flatMap((index): [Point, Point][] => {
    const offset = (index - 7) / 8, radius = Math.sqrt(1 - offset * offset);
    return [[[offset, -.55 - .91 * radius, 0], [offset, -.55 + .91 * radius, 0]],
      [[-radius, -.55 + .91 * offset, 0], [radius, -.55 + .91 * offset, 0]]];
  }),
};

function draw(canvas: HTMLCanvasElement, mesh: Mesh, degrees: number) {
  const context = canvas.getContext('2d');
  if (!context) return;
  const angle = degrees * radians, c = Math.cos(angle), s = Math.sin(angle);
  const pitch = mesh === cone ? .55 : .24;
  const scale = mesh === cone ? 123 : 113;
  function rotate([x, y, z]: Point): Point {
    const depth = z * c - x * s;
    return [x * c + z * s, y * Math.cos(pitch) + depth * Math.sin(pitch), depth * Math.cos(pitch) - y * Math.sin(pitch)];
  }
  function project([x, y, z]: Point) {
    const perspective = 6 / (6 - z);
    return [canvas.width / 2 + x * scale * perspective, canvas.height / 2 + y * scale * perspective];
  }
  context.clearRect(0, 0, canvas.width, canvas.height);
  const layers = [
    ...mesh.faces.map(({ points, rgb }) => ({ points: points.map(rotate), rgb })),
    ...mesh.strings.map((points) => ({ points: points.map(rotate), rgb: null })),
  ].map((layer) => ({ ...layer, depth: layer.points.reduce((sum, value) => sum + value[2], 0) / layer.points.length }));
  layers.sort((a, b) => a.depth - b.depth);
  for (const { points, rgb } of layers) {
    context.beginPath();
    points.forEach((point, index) => {
      const [x, y] = project(point);
      if (index) context.lineTo(x, y); else context.moveTo(x, y);
    });
    if (rgb) {
      const [a, b, d] = points;
      const u = b.map((value, index) => value - a[index]);
      const v = d.map((value, index) => value - a[index]);
      const normal = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
      const shade = .66 + .45 * Math.abs((normal[0] * -.45 + normal[1] * -.3 + normal[2] * .7) / (Math.hypot(...normal) || 1));
      context.fillStyle = `rgb(${rgb.map((value) => Math.round(Math.min(255, shade * value))).join(' ')})`;
      context.closePath();
      context.fill();
      context.strokeStyle = context.fillStyle;
      context.stroke();
    } else {
      context.strokeStyle = '#8197bb';
      context.lineWidth = 1.5;
      context.stroke();
    }
  }
}

export function SpinViewer({ item, compact = false }: { item: Item; compact?: boolean }) {
  const mesh = item.slug === 'demo-training-racquet' ? racquet : item.slug === 'demo-marker-cones' ? cone : undefined;
  const canvas = useRef<HTMLCanvasElement>(null);
  const current = useRef(24);
  const pointer = useRef<{ id: number; x: number; angle: number } | undefined>(undefined);
  const [angle, setAngle] = useState(24);
  const [hotspot, setHotspot] = useState(0);
  useEffect(() => {
    if (!mesh || !canvas.current) return;
    const view = canvas.current;
    let frame = 0;
    const media = matchMedia('(prefers-reduced-motion: reduce)');
    const render = () => {
      const difference = angle - current.current;
      current.current = media.matches || pointer.current || Math.abs(difference) < .4 ? angle : current.current + difference * .24;
      draw(view, mesh, current.current);
      if (current.current !== angle) frame = requestAnimationFrame(render);
    };
    render();
    return () => cancelAnimationFrame(frame);
  }, [angle, mesh]);
  if (!mesh) {
    const study = item.isSynthetic && sportStudy(item.sports[0]?.slug ?? '');
    if (item.image || study) return <figure className="spin-stage"><img src={item.image || study || undefined} alt={item.image ? item.imageAlt : ''}
      loading={compact ? 'lazy' : 'eager'} decoding="async" />
      <figcaption>{item.image ? 'Equipment photograph' : 'Sport illustration · Demo inventory'}</figcaption></figure>;
    return <div className="spin-stage equipment-placeholder"><p>Equipment specifications are available below.</p></div>;
  }
  function drag(event: PointerEvent<HTMLCanvasElement>) {
    if (!pointer.current || event.pointerId !== pointer.current.id) return;
    setAngle(pointer.current.angle + (event.clientX - pointer.current.x) * .65);
  }
  return <section className="spin-viewer" aria-label={compact ? item.name + ' illustration' : 'Spin Viewer'}>
    <figure className="spin-stage">
      <canvas ref={canvas} width="660" height="450" aria-label={item.name + ' procedural 3D illustration'}
        onPointerDown={compact ? undefined : (event) => {
          if (!event.isPrimary || event.button !== 0) return;
          pointer.current = { id: event.pointerId, x: event.clientX, angle };
          event.currentTarget.setPointerCapture(event.pointerId);
        }} onPointerMove={compact ? undefined : drag} onLostPointerCapture={() => { pointer.current = undefined; }}>
        The equipment specifications and detail descriptions are available below.
      </canvas>
      <figcaption>Procedural equipment illustration</figcaption>
    </figure>
    {!compact && <>
      <div className="coaching-actions" aria-label="Rotation controls" onKeyDown={(event) => {
        if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
          event.preventDefault();
          setAngle((value) => value + (event.key === 'ArrowLeft' ? -24 : 24));
        }
      }}>
        <button className="button button--ghost" onClick={() => setAngle((value) => value - 45)}>Rotate left</button>
        <button className="button button--ghost" onClick={() => setAngle((value) => value + 45)}>Rotate right</button>
        <button className="button button--ghost" onClick={() => setAngle(24)}>Reset view</button>
        <output aria-label="Rotation">{Math.round((angle % 360 + 360) % 360)}°</output>
      </div>
      {item.hotspots.length > 0 && <div className="equipment-hotspots">
        <div className="coaching-actions">{item.hotspots.map((part, index) => <button type="button" className="button button--ghost"
          key={index} aria-pressed={hotspot === index} onClick={() => { setHotspot(index); setAngle(part.angle); }}>{part.label}</button>)}</div>
        <p aria-live="polite">{item.hotspots[hotspot].detail}</p>
      </div>}
    </>}
  </section>;
}
