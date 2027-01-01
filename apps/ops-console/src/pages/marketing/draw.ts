const SITE = "/static/site/";
const NIGHT = "#071b2f";
const INK = "#10243a";
const BLUE = "#1770b6";
const BLUE_DEEP = "#125a94";
const ORANGE = "#f87121";
const ON_ORANGE = "#1c0d03";
const SKY: [number, string][] = [[0, NIGHT], [450, "#0b2644"], [600, "#0e2b4d"], [700, "#133557"], [800, "#1a4169"], [1056, "#1a4169"]];
const MARGIN = 72;
const PANEL = 350;
const MAX_BYTES = 4 * 1024 * 1024;

export type Size = "square" | "story" | "a5";
export type Layout = "night" | "road" | "paper";
export type Thing = "car" | "home" | "calendar" | "steering" | "ticket" | "users";
export const SIZES: Record<Size, { label: string; w: number; h: number; top: number; low: number; head: number }> = {
  square: { label: "Vuông, đăng Facebook và Google", w: 1080, h: 1080, top: 64, low: 0, head: 124 },
  story: { label: "Dọc, TikTok và Story", w: 1080, h: 1920, top: 170, low: 250, head: 170 },
  a5: { label: "Tờ rơi A5 có mã QR", w: 1748, h: 2480, top: 72, low: PANEL, head: 140 },
};
export const LAYOUTS: Record<Layout, string> = { night: "Cầu Rồng về đêm", road: "Đường về nhà", paper: "Nền trắng" };
export const THINGS: Record<Thing, string> = { car: "Ô tô", home: "Ngôi nhà", calendar: "Tờ lịch", steering: "Vô lăng", ticket: "Vé ưu đãi", users: "Hai người" };

export interface Poster { size: Size; layout: Layout; thing: Thing; headline: string; line: string; code: string; host: string; qr: HTMLImageElement | null }
export type Art = Record<Thing | "bg" | "near" | "sedan" | "logo" | "logoWhite", HTMLImageElement>;
type Pen = CanvasRenderingContext2D;
interface Block { size: number; lines: string[]; height: number }

export const picture = (src: string) => new Promise<HTMLImageElement>((done, fail) => {
  const img = new Image();
  img.onload = () => done(img);
  img.onerror = () => fail(new Error("mạng chập chờn"));
  img.src = src;
});

let art: Promise<Art> | null = null;
export function loadArt() {
  art ??= gather().catch((e: unknown) => { art = null; throw e; });
  return art;
}

async function gather(): Promise<Art> {
  const things = Object.keys(THINGS) as Thing[];
  const files: [keyof Art, string][] = [
    ["bg", `${SITE}canh-bg.webp`], ["near", `${SITE}canh-near.webp`], ["sedan", `${SITE}canh-car.webp`],
    ["logo", "/wordmark.png"], ["logoWhite", "/wordmark-white.png"],
    ...things.map((t): [Thing, string] => [t, `${SITE}hinh-${t}.webp`]),
  ];
  const [images] = await Promise.all([
    Promise.all(files.map(async ([key, src]) => [key, await picture(src)] as const)),
    ...[500, 700, 800].map(async (w) => document.fonts.add(await new FontFace("GoAn Nunito", `url(${SITE}nunito-${w}.woff)`, { weight: String(w) }).load())),
  ]);
  return Object.fromEntries(images) as Art;
}

function face(pen: Pen, weight: number, size: number) {
  pen.font = `${weight} ${size}px "GoAn Nunito", sans-serif`;
  pen.letterSpacing = weight === 800 ? `${-size * 0.015}px` : "0px";
}

function wrap(pen: Pen, rows: string[][], w: number, breakWords: boolean): string[] | null {
  const lines: string[] = [];
  for (const row of rows) {
    const next = wrapRow(pen, row, w, breakWords);
    if (!next) return null;
    lines.push(...next);
  }
  return lines;
}

function wrapRow(pen: Pen, words: string[], w: number, breakWords: boolean) {
  const lines: string[] = [];
  let line = "";
  for (let word of words) {
    const next = line ? `${line} ${word}` : word;
    if (pen.measureText(next).width <= w) { line = next; continue; }
    if (line) lines.push(line);
    while (pen.measureText(word).width > w) {
      if (!breakWords) return null;
      let n = 1;
      while (pen.measureText(word.slice(0, n + 1)).width <= w) n++;
      lines.push(word.slice(0, n));
      word = word.slice(n);
    }
    line = word;
  }
  return line ? [...lines, line] : lines;
}

function fit(pen: Pen, text: string, weight: number, lead: number, max: number, min: number, w: number, h: number): Block {
  const rows = text.normalize("NFC").split("\n").map((row) => row.split(/\s+/).filter(Boolean)).filter((row) => row.length);
  if (!rows.length) return { size: 0, lines: [], height: 0 };
  for (let size = max; size > min; size *= 0.96) {
    face(pen, weight, size);
    const lines = wrap(pen, rows, w, false);
    if (!lines || lines.length * size * lead > h) continue;
    let [low, high] = [w * 0.5, w];
    while (high - low > 4) {
      const mid = (low + high) / 2;
      if (wrap(pen, rows, mid, false)?.length === lines.length) high = mid;
      else low = mid;
    }
    return { size, lines: wrap(pen, rows, high, false) ?? lines, height: lines.length * size * lead };
  }
  face(pen, weight, min);
  const lines = wrap(pen, rows, w, true) ?? [];
  const room = Math.max(1, Math.floor(h / (min * lead)));
  if (lines.length > room) {
    let last = lines[room - 1] ?? "";
    while (last && pen.measureText(`${last}…`).width > w) last = last.slice(0, -1);
    lines.splice(room - 1, lines.length, `${last}…`);
  }
  return { size: min, lines, height: lines.length * min * lead };
}

function write(pen: Pen, block: Block, weight: number, lead: number, x: number, y: number, color: string) {
  face(pen, weight, block.size);
  pen.fillStyle = color;
  pen.textBaseline = "alphabetic";
  block.lines.forEach((line, i) => pen.fillText(line, x, y + block.size * (0.98 + i * lead)));
}

function label(pen: Pen, text: string, weight: number, size: number, x: number, middle: number, color: string, w = Infinity) {
  face(pen, weight, size);
  while (size > 12 && pen.measureText(text).width > w) face(pen, weight, (size *= 0.95));
  pen.fillStyle = color;
  pen.textBaseline = "alphabetic";
  pen.fillText(text, x, middle + size * 0.35);
  return pen.measureText(text).width;
}

function ticket(pen: Pen, code: string, x: number, y: number, w: number) {
  const h = 104;
  face(pen, 800, 52);
  const full = pen.measureText(code).width;
  const stacked = 176 + full + 72 > w;
  const left = stacked ? 0 : 176;
  const width = Math.min(w, left + full + 72);
  pen.beginPath();
  pen.roundRect(x, y, width, h, 16);
  if (left) for (const edge of [y, y + h]) {
    pen.moveTo(x + left + 13, edge);
    pen.arc(x + left, edge, 13, 0, Math.PI, edge > y);
    pen.closePath();
  }
  pen.fillStyle = ORANGE;
  pen.fill("evenodd");
  label(pen, "Nhập mã", 700, left ? 31 : 25, x + 28, y + (left ? h / 2 : 27), ON_ORANGE);
  label(pen, code, 800, left ? 52 : 46, x + left + 28, y + (left ? h / 2 : 68), ON_ORANGE, width - left - 56);
  if (!left) return;
  pen.setLineDash([8, 9]);
  pen.lineWidth = 3;
  pen.strokeStyle = "rgba(28,13,3,.45)";
  pen.beginPath();
  pen.moveTo(x + left, y + 22);
  pen.lineTo(x + left, y + h - 20);
  pen.stroke();
  pen.setLineDash([]);
}

interface Room { top: number; headBottom: number; bottom: number; lineWidth: number; ink: string; soft: string }

function words(pen: Pen, p: Poster, room: Room) {
  const { head: max } = SIZES[p.size];
  const w = 1080 - MARGIN * 2;
  const code = p.code.trim().toUpperCase();
  const tail = code ? 104 + 34 : 0;
  const set = (width: number, bottom: number) => {
    const all = bottom - room.top;
    const line = fit(pen, p.line, 500, 1.36, p.size === "story" ? 46 : 42, 24, width, all * 0.42);
    const gap = line.lines.length ? 24 : 0;
    return { line, gap, width, head: fit(pen, p.headline, 800, 1.17, max, 34, w, Math.min(room.headBottom - room.top, all - line.height - gap)) };
  };
  const narrow = set(room.lineWidth, room.bottom - tail);
  const wide = set(w, Math.min(room.headBottom, room.bottom - tail));
  const { head, line, gap, width } = wide.head.size > narrow.head.size * 0.85 ? wide : narrow;
  write(pen, head, 800, 1.17, MARGIN, room.top, room.ink);
  if (line.lines.length) write(pen, line, 500, 1.36, MARGIN, room.top + head.height + gap, room.soft);
  const y = room.top + head.height + gap + line.height + 34;
  if (code) ticket(pen, code, MARGIN, y, y + 104 < room.headBottom ? w : Math.min(width, room.lineWidth));
  return y + (code ? 104 : 0);
}

function header(pen: Pen, img: HTMLImageElement, top: number, ink: string) {
  const h = 66;
  const w = (h * img.width) / img.height;
  pen.drawImage(img, MARGIN, top, w, h);
  label(pen, "Lái hộ ở Đà Nẵng", 700, 32, MARGIN + w + 24, top + h / 2, ink);
  return top + h + 40;
}

function layer(w: number, h: number) {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  return { c, pen: c.getContext("2d")! };
}

function night(pen: Pen, art: Art, p: Poster, H: number) {
  const { top, low } = SIZES[p.size];
  const base = H - low;
  const z = p.size === "a5" ? 0.86 : 1;
  const at = (y: number) => base - (1056 - y) * z;
  const sky = pen.createLinearGradient(0, Math.min(0, at(0)), 0, base);
  const [from, span] = [Math.min(0, at(0)), base - Math.min(0, at(0))];
  for (const [y, color] of SKY) sky.addColorStop(y ? (at(y) - from) / span : 0, color);
  pen.fillStyle = sky;
  pen.fillRect(0, 0, 1080, base);

  const strip = layer(Math.ceil(1080 / z), 606);
  strip.pen.drawImage(art.bg, 2340 - strip.c.width, 450, strip.c.width, 606, 0, 0, strip.c.width, 606);
  const fade = strip.pen.createLinearGradient(0, 0, 0, 200);
  fade.addColorStop(0, "transparent");
  fade.addColorStop(1, "#000");
  strip.pen.globalCompositeOperation = "destination-in";
  strip.pen.fillStyle = fade;
  strip.pen.fillRect(0, 0, strip.c.width, 606);
  pen.drawImage(strip.c, 0, at(450), 1080, 606 * z);

  const tree = 145 * z;
  const wide = (art.near.width / art.near.height) * tree;
  pen.drawImage(art.near, -180 * z, base - 68 * z - tree, wide, tree);
  if (low && p.size !== "a5") {
    pen.fillStyle = "#0c1b2b";
    pen.fillRect(0, base, 1080, low);
    pen.fillStyle = "rgba(255,255,255,.75)";
    for (let x = -40; x < 1080; x += 190) pen.fillRect(x, base + 40, 110, 10);
  }
  const car = 610 * z;
  pen.drawImage(art.sedan, 60, base - 22 * z - car * 0.234, car, car * 0.234);

  const y = header(pen, art.logoWhite, top, "#fff");
  const end = words(pen, p, { top: y, headBottom: at(655), bottom: at(655), lineWidth: 936, ink: "#fff", soft: "#dce9f5" });

  const moon = { x: 950, y: p.size === "story" ? (end + at(640)) / 2 : top + 40, r: p.size === "story" ? 62 : 44 };
  if (p.size !== "story" || at(640) - end > 190) {
    const glow = pen.createRadialGradient(moon.x, moon.y, moon.r, moon.x, moon.y, moon.r * 2.3);
    glow.addColorStop(0, "rgba(251,240,207,.32)");
    glow.addColorStop(1, "rgba(251,240,207,0)");
    pen.fillStyle = glow;
    pen.fillRect(moon.x - 160, moon.y - 160, 320, 320);
    disc(pen, moon.x, moon.y, moon.r, "#fbf0cf");
    disc(pen, moon.x - moon.r * 0.35, moon.y - moon.r * 0.25, moon.r * 0.2, "#e3d4a8");
    disc(pen, moon.x + moon.r * 0.35, moon.y + moon.r * 0.35, moon.r * 0.13, "#e3d4a8");
  }
  let seed = 7;
  const chance = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < 90; i++) {
    const [x, sy, r] = [chance() * 1080, chance() * at(620), 1 + chance() * 1.6];
    if (sy > top - 20 && sy < end + 20) continue;
    if (Math.hypot(x - moon.x, sy - moon.y) > moon.r * 2) disc(pen, x, sy, r, "rgba(255,255,255,.8)");
  }
}

function disc(pen: Pen, x: number, y: number, r: number, color: string) {
  pen.fillStyle = color;
  pen.beginPath();
  pen.arc(x, y, r, 0, Math.PI * 2);
  pen.fill();
}

function lane(pen: Pen, path: Path2D, w: number) {
  pen.lineCap = "round";
  pen.lineJoin = "round";
  for (const [width, color] of [[w + 26, BLUE_DEEP], [w, ORANGE]] as const) {
    pen.lineWidth = width;
    pen.strokeStyle = color;
    pen.stroke(path);
  }
  pen.lineCap = "butt";
  pen.lineWidth = 9;
  pen.strokeStyle = "#fff";
  pen.setLineDash([44, 34]);
  pen.stroke(path);
  pen.setLineDash([]);
}

function road(pen: Pen, art: Art, p: Poster, H: number) {
  const { top, low } = SIZES[p.size];
  const base = H - low;
  pen.fillStyle = BLUE;
  pen.fillRect(0, 0, 1080, H);
  const y0 = base - (p.size === "square" ? 118 : 150);
  const door = y0 - (p.size === "square" ? 250 : p.size === "story" ? 560 : 400);
  const path = new Path2D();
  path.moveTo(-120, y0);
  path.lineTo(640, y0);
  path.arcTo(850, y0, 850, door, 190);
  path.lineTo(850, door);
  lane(pen, path, 124);
  pen.drawImage(art.home, 850 - 150, door - 190, 300, 300);
  pen.drawImage(art.car, 110, y0 - 215, 330, 330);
  const y = header(pen, art.logoWhite, top, "#fff");
  words(pen, p, { top: y, headBottom: door - 190, bottom: y0 - 190, lineWidth: 590, ink: "#fff", soft: "#e8f2fb" });
}

function paper(pen: Pen, art: Art, p: Poster, H: number) {
  const { top, low } = SIZES[p.size];
  const base = H - low;
  pen.fillStyle = "#f7fafd";
  pen.fillRect(0, 0, 1080, H);
  const crest = base - (p.size === "square" ? 150 : 210);
  const hill = new Path2D();
  hill.arc(700, crest + 1900, 1900, Math.PI, Math.PI * 2);
  pen.fillStyle = BLUE;
  pen.fill(hill);
  pen.lineWidth = 30;
  pen.strokeStyle = ORANGE;
  pen.stroke(hill);
  const side = p.size === "square" ? 380 : p.size === "story" ? 580 : 470;
  pen.drawImage(art[p.thing], 1080 - MARGIN - side, crest - side * (p.thing === "car" ? 0.8 : 0.96), side, side);
  const y = header(pen, art.logo, top, INK);
  words(pen, p, { top: y, headBottom: crest - side * (p.thing === "car" ? 0.78 : 0.98), bottom: crest - 60, lineWidth: 1080 - MARGIN * 2 - side - 20, ink: INK, soft: "#3b5066" });
}

function scan(pen: Pen, p: Poster, H: number) {
  pen.fillStyle = "#fff";
  pen.fillRect(0, H - PANEL, 1080, PANEL);
  if (p.qr) {
    const u = SIZES.a5.w / 1080;
    const side = (Math.floor((290 * u) / (p.qr.width / 6)) * (p.qr.width / 6)) / u;
    pen.imageSmoothingEnabled = false;
    pen.drawImage(p.qr, MARGIN - 12, H - PANEL + (PANEL - side) / 2, side, side);
    pen.imageSmoothingEnabled = true;
  }
  label(pen, "Quét mã bằng camera", 800, 50, 410, H - PANEL / 2 - 34, INK, 598);
  label(pen, p.host, 700, 36, 410, H - PANEL / 2 + 34, BLUE_DEEP, 598);
}

export function draw(canvas: HTMLCanvasElement, art: Art, p: Poster) {
  const { w, h } = SIZES[p.size];
  canvas.width = w;
  canvas.height = h;
  const pen = canvas.getContext("2d")!;
  pen.scale(w / 1080, w / 1080);
  pen.imageSmoothingQuality = "high";
  const H = (h * 1080) / w;
  ({ night, road, paper })[p.layout](pen, art, p, H);
  if (p.size === "a5") scan(pen, p, H);
}

export async function jpeg(canvas: HTMLCanvasElement) {
  for (const quality of [0.92, 0.82, 0.7, 0.5]) {
    const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/jpeg", quality));
    if (blob && blob.size <= MAX_BYTES) return blob;
  }
  throw new Error("Ảnh vẫn quá 4 MB sau khi nén. Chọn ảnh khác");
}

export async function lighter(file: File, max = MAX_BYTES, side = 2048) {
  if (file.size <= max) return file;
  const image = await createImageBitmap(file).catch(() => { throw new Error("Không đọc được ảnh này. Chọn ảnh JPG hoặc PNG"); });
  const scale = Math.min(1, side / Math.max(image.width, image.height));
  const { c, pen } = layer(Math.round(image.width * scale), Math.round(image.height * scale));
  pen.fillStyle = "#fff";
  pen.fillRect(0, 0, c.width, c.height);
  pen.drawImage(image, 0, 0, c.width, c.height);
  image.close();
  return jpeg(c);
}
