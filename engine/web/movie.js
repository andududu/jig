// A run as a film to keep: an MP4 made in the browser, picture by picture, from the same 3D view that stands on the page. It doesn't
// record the screen, so it runs smoothly however slow the computer is. No library: the browser packs the pictures (WebCodecs), the box around them is written below.
//   can                    whether this browser is able to
//   movie(runs, title, { views, sides, onprogress })   gives a Blob. views: a camera per run ([position, target, zoom]); sides: words for each half
import { filmNote } from "./file-notes.js";
import { offstage } from "./player.js";
import { named, catalog } from "./ui.js";

export const can = typeof VideoEncoder === "function";
const W = 1280, H = 720, FPS = 30, HOLD = 1.2;      // seconds the last picture stays, with the verdict

// ---- the box: ISO 14496-12, one video track, every picture as long as the next ----
const u32 = (...v) => new Uint8Array(v.flatMap((x) => [x >>> 24, x >>> 16 & 255, x >>> 8 & 255, x & 255])), u16 = (...v) => new Uint8Array(v.flatMap((x) => [x >> 8 & 255, x & 255])), txt = (s) => new TextEncoder().encode(s);
const join = (list) => { const out = new Uint8Array(list.reduce((n, a) => n + a.length, 0)); let at = 0; for (const a of list) { out.set(a, at); at += a.length; } return out; };
const box = (type, ...parts) => { const body = join(parts); return join([u32(body.length + 8), txt(type), body]); }, full = (type, flags, ...parts) => box(type, u32(flags), ...parts);
const EVEN = u32(65536, 0, 0, 0, 65536, 0, 0, 0, 0x40000000);
function mp4(pictures, setup, comment) {
  // iTunes-style comment atom. Its four-byte name begins with the single byte 0xa9.
  const dataBox = full("data", 1, u32(0), txt(comment));
  const tag = join([u32(dataBox.length + 8), new Uint8Array([0xa9]), txt("cmt"), dataBox]);
  const meta = box("udta", full("meta", 0, full("hdlr", 0, u32(0), txt("mdir"), new Uint8Array(13)), box("ilst", tag)));
  const n = pictures.length, data = join(pictures.map((p) => p.data)), keys = pictures.flatMap((p, i) => p.key ? [i + 1] : []), head = box("ftyp", txt("isom"), u32(512), txt("isomiso2avc1mp41"));
  const avc1 = box("avc1", new Uint8Array(6), u16(1), new Uint8Array(16), u16(W, H), u32(0x480000, 0x480000, 0), u16(1), new Uint8Array(32), u16(24, 0xffff), box("avcC", setup));
  const moov = (at) => box("moov", full("mvhd", 0, u32(0, 0, FPS, n, 65536), u16(256, 0), u32(0, 0), EVEN, new Uint8Array(24), u32(2)),
    meta, box("trak", full("tkhd", 3, u32(0, 0, 1, 0, n, 0, 0), u16(0, 0, 0, 0), EVEN, u32(W * 65536, H * 65536)),
      box("mdia", full("mdhd", 0, u32(0, 0, FPS, n), u16(0x55c4, 0)), full("hdlr", 0, u32(0), txt("vide"), new Uint8Array(12), txt("video\0")),
        box("minf", full("vmhd", 1, new Uint8Array(8)), box("dinf", full("dref", 0, u32(1), full("url ", 1))),
          box("stbl", full("stsd", 0, u32(1), avc1), full("stts", 0, u32(1, n, 1)), full("stss", 0, u32(keys.length, ...keys)), full("stsc", 0, u32(1, 1, n, 1)), full("stsz", 0, u32(0, n, ...pictures.map((p) => p.data.length))), full("stco", 0, u32(1, at)))))));
  const size = moov(0).length;      // the table says where the pictures start, which is after the table itself
  return new Blob([head, moov(head.length + size + 8), u32(data.length + 8), txt("mdat"), data], { type: "video/mp4" });
}

// ---- the pictures ----
const FONT = '-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif', color = (name) => { const e = document.createElement("i"); e.style.color = `var(${name})`; document.body.append(e); const c = getComputedStyle(e).color; e.remove(); return c; };
function pill(g, text, x, y, { size = 22, ink, back, right = false, low = false }) {
  if (!text) return; g.font = `600 ${size}px ${FONT}`; const w = g.measureText(text).width + size * 1.1, h = size * 1.7; if (right) x -= w; if (low) y -= h;
  g.fillStyle = back; g.beginPath(); g.roundRect(x, y, w, h, size * 0.4); g.fill(); g.fillStyle = ink; g.textBaseline = "middle"; g.fillText(text, x + size * 0.55, y + h / 2 + 1);
}
export async function movie(runs, title, { views = [], sides = [], onprogress = () => {} } = {}) {
  const wide = W / runs.length, stages = [], paper = Object.assign(document.createElement("canvas"), { width: W, height: H }), g = paper.getContext("2d"), pictures = []; let setup, broke;
  const ink = color("--ink"), panel = color("--panel"), good = color("--good-fill"), bad = color("--bad-fill"), white = color("--on-fill"), sims = [...new Set(runs.map((r) => named({ sim: r.config.sim ?? "mujoco" }, "sim")))].join(" and ");
  const pack = new VideoEncoder({ error: (e) => { broke = e; }, output: (chunk, info) => { if (info?.decoderConfig?.description) setup = new Uint8Array(info.decoderConfig.description.slice?.(0) ?? info.decoderConfig.description); const data = new Uint8Array(chunk.byteLength); chunk.copyTo(data); pictures.push({ data, key: chunk.type === "key" }); } });
  try {
    pack.configure({ codec: "avc1.640028", width: W, height: H, bitrate: 6e6, framerate: FPS, latencyMode: "realtime", avc: { format: "avc" } });
    for (const [i, r] of runs.entries()) stages.push(await offstage(r, wide, H, views[i]));
    const end = Math.max(...runs.map((r) => r.seconds)), all = Math.ceil((end + HOLD) * FPS);
    for (let k = 0, was = -1; k < all; k++) {
      const now = Math.min(end, k / FPS), still = now === was; was = now;      // the ending stands still: the paper already shows it
      if (!still) stages.forEach((s, i) => {
        s.draw(now); g.drawImage(s.canvas, i * wide, 0, wide, H); const r = runs[i], x = i * wide, over = now >= Math.min(r.seconds, end) - 1e-6;
        pill(g, sides[i] || (runs.length > 1 ? "" : title), x + 24, 24, { ink, back: panel }); pill(g, over ? r.passed ? "Passed" : "Failed" : s.step.textContent, x + 24, H - 24, { size: over ? 30 : 22, low: true, ink: over ? white : ink, back: over ? r.passed ? good : bad : panel });
      });
      if (!still && runs.length > 1) { g.fillStyle = panel; g.fillRect(wide - 1, 0, 2, H); }
      if (!still) pill(g, sims, W - 24, H - 24, { size: 16, right: true, low: true, ink, back: panel });
      const f = new VideoFrame(paper, { timestamp: Math.round(k * 1e6 / FPS), duration: Math.round(1e6 / FPS) }); pack.encode(f, { keyFrame: k % (2 * FPS) === 0 }); f.close();
      if (broke) throw broke;
      if (k % 4 === 0 || pack.encodeQueueSize > 6) { onprogress(k / all); do await new Promise((r) => setTimeout(r)); while (pack.encodeQueueSize > 6); }      // the page stays usable meanwhile
    }
    await pack.flush(); if (broke || !setup) throw broke ?? new Error("no film"); return mp4(pictures, setup, filmNote(runs));
  } finally { if (pack.state !== "closed") pack.close(); for (const s of stages) { s.renderer.dispose(); s.renderer.forceContextLoss(); } }
}
