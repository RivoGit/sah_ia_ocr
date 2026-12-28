/** Petits outils d'animation. Toutes les animations s'effacent si l'appareil demande moins de mouvement. */
import { useEffect, useRef, useState } from "react";

export const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Vrai quand l'élément est à l'écran. once : reste vrai après la première apparition. */
export function useInView(ref: { current: Element | null }, { once = false, threshold = 0.35 } = {}) {
  const [inView, setInView] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(
      ([e]) => {
        setInView(e.isIntersecting);
        if (e.isIntersecting && once) io.disconnect();
      },
      { threshold },
    );
    io.observe(el);
    return () => io.disconnect();
  }, [ref, once, threshold]);
  return inView;
}

/** Nombre qui défile jusqu'à sa valeur, à l'ouverture puis à chaque changement réel. */
export function useCountUp(value: number, duration = 900) {
  const [shown, setShown] = useState(() => (reducedMotion() || document.hidden ? value : 0));
  const from = useRef(shown);
  useEffect(() => {
    const start = from.current;
    if (start === value) return;
    if (reducedMotion() || document.hidden) {
      from.current = value;
      setShown(value);
      return;
    }
    let raf = 0;
    const t0 = performance.now();
    const step = (now: number) => {
      const p = Math.min(1, Math.max(0, (now - t0) / duration));
      const v = Math.round(start + (value - start) * (1 - Math.pow(1 - p, 4)));
      from.current = v;
      setShown(v);
      if (p < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    // onglet mis en arrière-plan pendant l'animation : la vraie valeur s'affiche quand même
    const end = window.setTimeout(() => {
      from.current = value;
      setShown(value);
    }, duration + 200);
    return () => {
      cancelAnimationFrame(raf);
      clearTimeout(end);
    };
  }, [value, duration]);
  return shown;
}
