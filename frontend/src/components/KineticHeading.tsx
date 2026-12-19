import './kinetic-heading.css';

export function KineticHeading({ id, lines }: { id: string; lines: readonly string[] }) {
  return <h1 id={id} className="kinetic-heading">
    {lines.map((line, index) => <span className="kinetic-line" key={line}>
      {index > 0 && ' '}<span>{line}</span>
    </span>)}
  </h1>;
}
