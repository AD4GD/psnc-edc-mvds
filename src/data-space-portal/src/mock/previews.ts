/** Preview images of the mock offerings: SVG sketches of the data, deterministic per seed. */

export type PreviewKind = "series" | "raster" | "parcels" | "bars" | "track" | "stations" | "area";
export type Ramp = "vegetation" | "water" | "soil";

const W = 400;
const H = 225;
const BLUE = "#0067a4";
const TEAL = "#1f8a8a";
const AMBER = "#c98a1b";
const GRID = "#dfe5ee";

const RAMPS: Record<Ramp, string[]> = {
  vegetation: ["#8c6d31", "#c9b26b", "#e6e2a3", "#a6d96a", "#5aae61", "#1b7837"],
  water: ["#f1e7cf", "#d4e6ee", "#a6cde3", "#6baed6", "#3182bd", "#1d5f9e"],
  soil: ["#f6eedd", "#ead2a8", "#d9a86c", "#bf7f45", "#965a2c", "#6b3d1d"],
};

function random(seed: string): () => number {
  let h = 1779033703 ^ seed.length;
  for (let i = 0; i < seed.length; i++) {
    h = Math.imul(h ^ seed.charCodeAt(i), 3432918353);
    h = (h << 13) | (h >>> 19);
  }
  return () => {
    h = Math.imul(h ^ (h >>> 16), 2246822507);
    h = Math.imul(h ^ (h >>> 13), 3266489909);
    h ^= h >>> 16;
    return (h >>> 0) / 4294967296;
  };
}

const f = (v: number) => v.toFixed(1);

function grid(): string {
  return [1, 2, 3, 4].map((i) => `<line x1="0" x2="${W}" y1="${i * 45}" y2="${i * 45}" stroke="${GRID}"/>`).join("");
}

function seasonal(rnd: () => number, count: number, mid: number, amp: number): [number, number][] {
  const period = 18 + rnd() * 25;
  const phase = rnd() * 6.28;
  let noise = 0;
  return Array.from({ length: count }, (_, i) => {
    noise = noise * 0.85 + (rnd() - 0.5) * 7;
    return [(i / (count - 1)) * W, mid + amp * Math.sin((i / period) * 6.28 + phase) + noise];
  });
}

const points = (pts: [number, number][]) => pts.map(([x, y]) => `${f(x)},${f(y)}`).join(" ");

function series(rnd: () => number): string {
  const colours = [BLUE, TEAL, AMBER].slice(0, 2 + Math.floor(rnd() * 2));
  return (
    grid() +
    colours
      .map((colour, k) => {
        const pts = points(seasonal(rnd, 64, 75 + k * 38 + rnd() * 15, 16 + rnd() * 22));
        const fill = k === 0 ? `<polygon points="0,${H} ${pts} ${W},${H}" fill="${colour}" opacity="0.08"/>` : "";
        return `${fill}<polyline points="${pts}" fill="none" stroke="${colour}" stroke-width="2.5" stroke-linejoin="round" opacity="${k ? 0.8 : 1}"/>`;
      })
      .join("")
  );
}

function area(rnd: () => number): string {
  const lower = seasonal(rnd, 48, 165, 18);
  const upper = lower.map(([x, y], i): [number, number] => [x, y - 40 - 14 * Math.sin(i / 6 + 1) - rnd() * 6]);
  const base = `0,${H} ${points(lower)} ${W},${H}`;
  const band = `${points(upper)} ${points([...lower].reverse())}`;
  return (
    grid() +
    `<polygon points="${base}" fill="${TEAL}" opacity="0.35"/><polygon points="${band}" fill="${BLUE}" opacity="0.22"/>` +
    `<polyline points="${points(upper)}" fill="none" stroke="${BLUE}" stroke-width="2"/><polyline points="${points(lower)}" fill="none" stroke="${TEAL}" stroke-width="2"/>`
  );
}

function bars(rnd: () => number, colour: string): string {
  const count = 14;
  const gap = 8;
  const left = 22;
  const width = (W - 2 * left - gap * (count - 1)) / count;
  let v = 0.45 + rnd() * 0.3;
  const rects = Array.from({ length: count }, (_, i) => {
    v = Math.min(0.95, Math.max(0.15, v + (rnd() - 0.45) * 0.28));
    const h = v * (H - 55);
    return `<rect x="${f(left + i * (width + gap))}" y="${f(H - 22 - h)}" width="${f(width)}" height="${f(h)}" rx="2" fill="${colour}" opacity="${i === count - 1 ? 1 : 0.72}"/>`;
  });
  return grid() + rects.join("") + `<line x1="12" x2="${W - 12}" y1="${H - 22}" y2="${H - 22}" stroke="#4d5b6e"/>`;
}

function raster(rnd: () => number, ramp: Ramp): string {
  const colours = RAMPS[ramp];
  const cols = 40;
  const rows = 22;
  const cw = W / cols;
  const ch = H / rows;
  const waves = Array.from({ length: 4 }, () => ({ fx: 0.08 + rnd() * 0.22, fy: 0.08 + rnd() * 0.22, p: rnd() * 6.28 }));
  let cells = "";
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const v = waves.reduce((s, w) => s + Math.sin(c * w.fx + r * w.fy + w.p), 0) / waves.length;
      const fill = rnd() < 0.025 ? "#e3e8ef" : colours[Math.min(colours.length - 1, Math.floor(((v + 1) / 2) * colours.length))];
      cells += `<rect x="${f(c * cw)}" y="${f(r * ch)}" width="${f(cw + 0.6)}" height="${f(ch + 0.6)}" fill="${fill}"/>`;
    }
  }
  return cells;
}

function parcels(rnd: () => number): string {
  const fills = ["#cfe3b4", "#e9dfa8", "#b9d89a", "#e3c98f", "#9fcf8a", "#d7e8c4", "#efe6bf"];
  const cols = 7;
  const rows = 4;
  const vertex = Array.from({ length: rows + 1 }, (_, r) =>
    Array.from({ length: cols + 1 }, (_, c): [number, number] => {
      const edgeX = c === 0 || c === cols;
      const edgeY = r === 0 || r === rows;
      return [(c / cols) * W + (edgeX ? 0 : (rnd() - 0.5) * 30), (r / rows) * H + (edgeY ? 0 : (rnd() - 0.5) * 26)];
    }),
  );
  let shapes = "";
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const quad: [number, number][] = [vertex[r][c], vertex[r][c + 1], vertex[r + 1][c + 1], vertex[r + 1][c]];
      shapes += `<polygon points="${points(quad)}" fill="${fills[Math.floor(rnd() * fills.length)]}" stroke="#ffffff" stroke-width="3"/>`;
    }
  }
  const y = 60 + rnd() * 100;
  return shapes + `<path d="M0,${f(y)} C120,${f(y - 40)} 260,${f(y + 50)} ${W},${f(y - 10)}" fill="none" stroke="#f4f7fb" stroke-width="9"/>`;
}

function track(rnd: () => number): string {
  const passes = 9;
  const top = 36;
  const step = (H - 2 * top) / (passes - 1);
  let d = `M60,${top}`;
  for (let i = 0; i < passes; i++) {
    const y = top + i * step;
    const toRight = i % 2 === 0;
    for (let k = 1; k <= 4; k++) d += ` L${f(toRight ? 60 + k * 70 : 340 - k * 70)},${f(y + (rnd() - 0.5) * 4)}`;
    if (i < passes - 1) d += ` A${f(step / 2)},${f(step / 2)} 0 0 ${toRight ? 1 : 0} ${toRight ? 340 : 60},${f(y + step)}`;
  }
  return (
    `<polygon points="40,20 ${W - 34},14 ${W - 22},${H - 16} 30,${H - 22}" fill="#dcebc8" stroke="#b9d89a" stroke-width="2"/>` +
    `<path d="${d}" fill="none" stroke="${BLUE}" stroke-width="2.2" stroke-linejoin="round"/>` +
    `<circle cx="60" cy="${top}" r="5" fill="${AMBER}" stroke="#ffffff" stroke-width="1.5"/>`
  );
}

function stations(rnd: () => number): string {
  const outline = Array.from({ length: 28 }, (_, i): [number, number] => {
    const a = (i / 28) * 6.283;
    return [W / 2 + Math.cos(a) * (150 + (rnd() - 0.5) * 30), H / 2 + Math.sin(a) * (86 + (rnd() - 0.5) * 18)];
  });
  const dots = Array.from({ length: 26 }, () => {
    const a = rnd() * 6.283;
    const r = Math.sqrt(rnd()) * 0.85;
    return `<circle cx="${f(W / 2 + Math.cos(a) * 140 * r)}" cy="${f(H / 2 + Math.sin(a) * 78 * r)}" r="${f(3 + rnd() * 4)}" fill="${BLUE}" fill-opacity="0.85" stroke="#ffffff" stroke-width="1.5"/>`;
  });
  return `<polygon points="${points(outline)}" fill="#e7f1f8" stroke="#b7cfe3" stroke-width="1.5"/>` + dots.join("");
}

export function preview(kind: PreviewKind, seed: string, ramp: Ramp = "vegetation"): string {
  const rnd = random(seed);
  const colour = [BLUE, TEAL, AMBER][Math.floor(rnd() * 3)];
  const body =
    kind === "series"
      ? series(rnd)
      : kind === "area"
        ? area(rnd)
        : kind === "bars"
          ? bars(rnd, colour)
          : kind === "raster"
            ? raster(rnd, ramp)
            : kind === "parcels"
              ? parcels(rnd)
              : kind === "track"
                ? track(rnd)
                : stations(rnd);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid slice"><rect width="${W}" height="${H}" fill="#f4f7fb"/>${body}</svg>`;
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}
