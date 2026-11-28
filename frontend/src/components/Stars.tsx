import { useEffect, useRef } from "react";

export function Stars() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const context = canvas.getContext("2d");
    if (!context) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0;
    let alive = true;
    const stars = Array.from({ length: 80 }, () => ({
      x: Math.random(),
      y: Math.random(),
      r: Math.random() * 1.4 + 0.3,
      p: Math.random() * Math.PI * 2,
    }));
    const draw = () => {
      if (!alive) return;
      const width = window.innerWidth;
      const height = window.innerHeight;
      const ratio = window.devicePixelRatio || 1;
      canvas.width = width * ratio;
      canvas.height = height * ratio;
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      context.clearRect(0, 0, width, height);
      stars.forEach((star) => {
        const alpha = reduce ? 0.7 : 0.35 + Math.sin(frame / 40 + star.p) * 0.35;
        context.fillStyle = `rgba(246, 241, 231, ${alpha})`;
        context.beginPath();
        context.arc(star.x * width, star.y * height, star.r, 0, Math.PI * 2);
        context.fill();
      });
      frame += 1;
      if (!reduce) requestAnimationFrame(draw);
    };
    draw();
    return () => {
      alive = false;
    };
  }, []);
  return <canvas ref={ref} className="stars" aria-hidden="true" />;
}
