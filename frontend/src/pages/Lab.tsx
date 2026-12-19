import { useState } from 'react';
import { motion, useMotionValue, useReducedMotion, useSpring } from 'motion/react';
import { Link } from 'react-router-dom';
import { featuredEditorial } from '../catalogue/data';
import { Icon } from '../components/Icon';
import './lab.css';

const steps = ['Pick a sport', 'Check the format', 'See what to bring'];

export default function Lab() {
  const [index, setIndex] = useState(0);
  const [step, setStep] = useState(0);
  const reduced = useReducedMotion();
  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const rotateX = useSpring(x, { stiffness: 250, damping: 22 });
  const rotateY = useSpring(y, { stiffness: 250, damping: 22 });
  const sport = featuredEditorial[index];

  function move(delta: number) {
    setIndex((current) => (current + delta + featuredEditorial.length) % featuredEditorial.length);
  }

  return (
    <section className="wrap lab">
      <header><p className="eyebrow">Development</p><h1>Motion lab</h1><p>Try the controls and compare behavior with reduced motion enabled.</p></header>
      <Link to="/lab/brand" className="text-link">Brand specimen <Icon name="diagonal" /></Link>
      <div className="lab-grid">
        <section className="lab-demo">
          <h2>Perspective gallery</h2>
          <motion.div className="lab-carousel" drag={reduced ? false : 'x'} dragConstraints={{ left: 0, right: 0 }} dragElastic={.3}
            onDragEnd={(_, info) => { if (Math.abs(info.offset.x) > 36) move(info.offset.x < 0 ? 1 : -1); }}>
            {[-1, 0, 1].map((offset) => {
              const item = featuredEditorial[(index + offset + featuredEditorial.length) % featuredEditorial.length];
              return <motion.img alt={offset ? '' : item.imageAlt} key={item.slug} src={item.image}
                animate={{ x: offset * 94, rotateY: reduced ? 0 : offset * -34, scale: offset ? .77 : 1 }}
                style={{ zIndex: offset ? 'var(--layer-base)' : 'var(--layer-content)' }} transition={{ duration: reduced ? 0 : .35 }} draggable={false} />;
            })}
          </motion.div>
          <div className="lab-controls">
            <button type="button" className="button button--ghost" onClick={() => move(-1)}>Previous</button>
            <span role="status">{sport.name}</span>
            <button type="button" className="button button--ghost" onClick={() => move(1)}>Next</button>
          </div>
        </section>
        <section className="lab-demo">
          <h2>Tilt and spotlight</h2>
          <div className="lab-tilt" onPointerMove={(event) => {
            if (reduced || event.pointerType !== 'mouse') return;
            const bounds = event.currentTarget.getBoundingClientRect();
            const horizontal = (event.clientX - bounds.left) / bounds.width;
            const vertical = (event.clientY - bounds.top) / bounds.height;
            y.set((horizontal - .5) * 18);
            x.set((.5 - vertical) * 18);
            event.currentTarget.style.setProperty('--spot-x', horizontal * 100 + '%');
            event.currentTarget.style.setProperty('--spot-y', vertical * 100 + '%');
          }} onPointerLeave={() => { x.set(0); y.set(0); }}>
            <motion.div style={reduced ? {} : { rotateX, rotateY }}>
              <img src={sport.image} alt={sport.imageAlt} />
              <span>{sport.name}</span>
            </motion.div>
          </div>
        </section>
        <section className="lab-demo">
          <h2>Onboarding stepper</h2>
          <div className="lab-progress" aria-label="Progress">
            {steps.map((label, position) => <button type="button" key={label} onClick={() => setStep(position)} aria-current={step === position ? 'step' : undefined}>{label}</button>)}
          </div>
          <motion.p key={step} initial={reduced ? false : { opacity: 0, x: 10 }} animate={{ opacity: 1, x: 0 }} role="status">
            {[sport.summary, sport.format + ' · ' + sport.setting, sport.equipment.join(', ')][step]}
          </motion.p>
          {step < steps.length - 1 && <button type="button" className="button button--ghost" onClick={() => setStep(step + 1)}>Next step <Icon name="arrow" /></button>}
        </section>
      </div>
    </section>
  );
}
