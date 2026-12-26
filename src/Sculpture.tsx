import { memo, useEffect, useRef } from "react";

// Parallel rings follow a closed curve. Depth sorting keeps the crossings legible.
export const Sculpture = memo(function Sculpture({ variant }: { variant: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const ctx = ref.current?.getContext("2d");
    if (!ctx) return;
    const { sin, cos, PI } = Math;
    const lobes = [3, 5, 4][variant % 3];
    const turns = lobes === 4 ? 1 : 2;
    const phase = variant * 0.43;
    function center(t: number) {
      const angle = turns * t + phase;
      const radius = 53 + 18 * cos(lobes * t);
      const y = radius * sin(angle);
      const z = 29 * sin(lobes * t);
      return { x: radius * cos(angle), y: y * .92 - z * .39, z: z * .92 + y * .39 };
    }

    const rings = Array.from({ length: 270 }, (_, i) => {
      const t = i * 2 * PI / 270;
      const p = center(t);
      const next = center(t + .001);
      const dx = next.x - p.x, dy = next.y - p.y, dz = next.z - p.z;
      const tilt = Math.abs(dz / Math.hypot(dx, dy, dz));
      return { ...p, angle: Math.atan2(dy, dx), tilt, width: 20 + 3 * cos(lobes * t + .8) };
    });
    ctx.setTransform(3, 0, 0, 3, 300, 300);
    ctx.clearRect(-100, -100, 200, 200);
    for (const ring of rings.sort((a, b) => a.z - b.z)) {
      const { x, y, z, width, tilt, angle } = ring;
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(angle);
      const direction = cos(angle + .7);
      const g = ctx.createLinearGradient(0, -width, 0, width);
      const highlight = .47 - .24 * direction;
      g.addColorStop(0, "#342184");
      g.addColorStop(highlight - .15, "#8164fa");
      g.addColorStop(highlight, "#e5dcff");
      g.addColorStop(highlight + .14, "#977aff");
      g.addColorStop(.9, "#42258b");
      g.addColorStop(1, "#a09bff");
      ctx.beginPath();
      ctx.ellipse(0, 0, Math.max(2.1, width * tilt), width, 0, 0, 2 * PI);
      ctx.fillStyle = g;
      ctx.fill();
      ctx.fillStyle = "rgba(11,7,33," + Math.max(0, .28 - z * .008) + ")";
      ctx.fill();
      ctx.strokeStyle = "rgba(15,9,47,.66)";
      ctx.lineWidth = .65;
      ctx.stroke();
      ctx.restore();
    }
  }, [variant]);
  return <canvas aria-hidden className="sculpture" width="600" height="600" ref={ref} />;
});
