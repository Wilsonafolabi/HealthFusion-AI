import { useEffect, useRef, useState } from "react";

// Adapted from the MIT-licensed Number Ticker on 21st.dev (@dillionverma); uses the browser animation frame instead of an extra package.
export function NumberTicker({ value, decimals = 0 }: { value: number; decimals?: number }) {
  const [display, setDisplay] = useState(0);
  const node = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!Number.isFinite(value)) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) { setDisplay(value); return; }
    const element = node.current;
    if (!element) return;
    let frame = 0;
    let observer: IntersectionObserver | undefined;
    const animate = () => {
      const start = performance.now();
      const tick = (now: number) => {
        const progress = Math.min(1, (now - start) / 1000);
        setDisplay(value * (1 - Math.pow(1 - progress, 3)));
        if (progress < 1) frame = requestAnimationFrame(tick);
      };
      frame = requestAnimationFrame(tick);
    };
    if ("IntersectionObserver" in window) {
      observer = new IntersectionObserver(([entry]) => { if (entry.isIntersecting) { animate(); observer?.disconnect(); } }, { threshold: 0.3 });
      observer.observe(element);
    } else animate();
    return () => { cancelAnimationFrame(frame); observer?.disconnect(); };
  }, [value]);

  return <span ref={node} className="tabular-nums">{Number.isFinite(value) ? display.toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }) : "—"}</span>;
}
