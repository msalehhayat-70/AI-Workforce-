/** Chart ka hisaab (scales, ticks, number formatting). Koi React nahi, is liye seedha test hota hai. */

export interface Scale {
  min: number;
  max: number;
  step: number;
  ticks: number[];
}

/** Saaf ticks: 0, 10, 20 ... Hamesha 0 se shuru (bars ke liye) jab saara data >= 0 ho. `target` = taqreeban kitne ticks. */
export function niceScale(lo: number, hi: number, target = 4): Scale {
  let min = Math.min(lo, 0);
  let max = Math.max(hi, 0);
  if (!(Number.isFinite(min) && Number.isFinite(max))) return { min: 0, max: 1, step: 1, ticks: [0, 1] };
  if (min === max) max = min + 1;
  const raw = (max - min) / Math.max(1, target);
  const mag = 10 ** Math.floor(Math.log10(raw));
  const norm = raw / mag;
  const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10) * mag;
  const lowTick = Number((Math.floor(min / step + 1e-9) * step).toPrecision(12));
  const highTick = Number((Math.ceil(max / step - 1e-9) * step).toPrecision(12));
  const ticks: number[] = [];
  for (let v = lowTick; v <= highTick + step / 2; v += step) ticks.push(Number(v.toPrecision(12)));
  return { min: lowTick, max: highTick, step, ticks };
}

/** Axis ke liye: 10,000 se neeche poora (1,250), us ke upar compact (12K, 1.5M). */
export function formatAxis(v: number, compactFrom = 10_000): string {
  const a = Math.abs(v);
  if (a >= 1e9) return `${trim(v / 1e9)}B`;
  if (a >= 1e6) return `${trim(v / 1e6)}M`;
  if (a >= compactFrom) return `${trim(v / 1e3)}K`;
  return trim(v, 2).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

/** Tooltip/table ke liye poora number, 4 decimal tak, faltu zero nahi. */
export function formatFull(v: number): string {
  if (!Number.isFinite(v)) return "";
  const s = v.toLocaleString("en-US", { maximumFractionDigits: 4 });
  return s === "-0" ? "0" : s;
}

function trim(v: number, digits = 1): string {
  return String(Number(v.toFixed(digits)));
}

/** Lamba label kaat do (poora naam tooltip/table mein hota hai). */
export function shorten(label: string, max: number): string {
  const s = label.trim();
  return s.length <= max ? s : `${s.slice(0, Math.max(1, max - 1)).trimEnd()}…`;
}

/** Value ko [0, size] pixel mein badlo. */
export function project(v: number, scale: Scale, size: number, flip = false): number {
  const t = (v - scale.min) / (scale.max - scale.min || 1);
  return flip ? size - t * size : t * size;
}

/** x ke liye kitne labels dikhane hain (ek doosre par na chadhen): har `every`-wa label. */
export function labelEvery(count: number, slotPx: number, labelPx: number): number {
  if (count <= 1) return 1;
  return Math.max(1, Math.ceil(labelPx / Math.max(1, slotPx)));
}

/** Line ke points ke liye sab se qareeb index (crosshair). */
export function nearestIndex(x: number, xs: number[]): number {
  let best = 0;
  let d = Infinity;
  for (let i = 0; i < xs.length; i++) {
    const dd = Math.abs(xs[i]! - x);
    if (dd < d) {
      d = dd;
      best = i;
    }
  }
  return best;
}

/** Kaun se x labels dikhane hain: aakhri hamesha, baqi har `every`-wa, magar aakhri ke itne qareeb nahi ke chadh jayen. */
export function visibleLabels(count: number, every: number): number[] {
  const out: number[] = [];
  for (let i = 0; i < count; i++) {
    if (i === count - 1 || (i % every === 0 && count - 1 - i >= every)) out.push(i);
  }
  return out;
}
