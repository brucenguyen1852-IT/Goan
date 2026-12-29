import { requireOptionalNativeModule } from "expo";
import { scanFromURLAsync } from "expo-camera";
import { dayToIso } from "@goan/mobile";

export interface CardInfo {
  national_id?: string; full_name?: string; date_of_birth?: string; gender?: "Nam" | "Nữ"; address?: string; national_id_issued_on?: string;
  license_number?: string; license_class?: string; license_issued_on?: string; license_expires_on?: string; license_name?: string; license_birth?: string;
}
export interface Found { info: CardInfo; exact: boolean; wrong?: boolean }
export type CardKind = "id_front" | "id_back" | "license";

const LENS = requireOptionalNativeModule<{ read(uri: string): Promise<string[]> }>("CardText");
const NOTHING: Found = { info: {}, exact: false };
const WAIT_MS = 12000;
const DATE = /(\d{2})\s?[/.-]\s?(\d{2})\s?[/.-]\s?(\d{4})/;
const DATE_LABEL = /BIRTH|NGAY SINH|DATE OF ISSUE|NGAY CAP|EXPIR|HET HAN|GIA TRI DEN/;
const CAR_CLASSES = ["E", "D", "C", "C1", "B2", "B", "B1"];

export const plain = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D").toUpperCase();
const packed = (s: string | undefined) => dayToIso((s ?? "").replace(/^(\d{2})(\d{2})(\d{4})$/, "$1/$2/$3")) ?? undefined;
const gender = (s: string | undefined) => (/^NAM\b/.test(plain(s ?? "")) ? "Nam" : /^NU\b/.test(plain(s ?? "")) ? "Nữ" : undefined);
const tidy = (info: CardInfo) => Object.fromEntries(Object.entries(info).filter(([, v]) => v)) as CardInfo;

export const sameCard = (qr: CardInfo, read: CardInfo) =>
  !read.national_id || read.national_id === qr.national_id || (!!read.full_name && plain(read.full_name) === plain(qr.full_name ?? ""));

export function readCccd(raw: string): CardInfo | null {
  const part = raw.trim().split("|").map((s) => s.trim());
  const [id, , name, born, sex, address, issued] = part;
  if (part.length < 6 || !id || !/^\d{12}$/.test(id) || !name) return null;
  return tidy({ national_id: id, full_name: name, date_of_birth: packed(born), gender: gender(sex), address: address?.slice(0, 255), national_id_issued_on: packed(issued) });
}

function printedName(lines: string[]): string | undefined {
  const at = lines.findIndex((l) => /HO\s?(VA\s?)?TEN|FULL NAME/.test(plain(l)));
  if (at < 0) return undefined;
  const same = lines[at]!.slice(Math.max(lines[at]!.lastIndexOf(":") + 1, plain(lines[at]!).lastIndexOf("NAME") + 4));
  return [same, lines[at + 1] ?? ""].map((s) => s.replace(/^[\s:.]+|[\s:.]+$/g, "")).find((s) => /^\p{Lu}+(\s+\p{Lu}+)+$/u.test(s))?.replace(/\s+/g, " ");
}

function dated(rows: string[], label: RegExp): string | undefined {
  const at = rows.findIndex((r) => label.test(r));
  if (at < 0) return undefined;
  const below = rows[at + 1] ?? "";
  const alone = rows.filter((r) => DATE_LABEL.test(r) && !DATE.test(r)).length === 1 && !DATE_LABEL.test(below);
  const m = DATE.exec(rows[at]!.slice(rows[at]!.search(label))) ?? (alone ? DATE.exec(below) : null);
  return (m && dayToIso(`${m[1]}/${m[2]}/${m[3]}`)) || undefined;
}

export function readPrinted(text: string[], kind: CardKind): CardInfo | null {
  if (kind === "id_back") return {};
  const lines = text.flatMap((l) => l.normalize("NFC").split("\n")).map((l) => l.trim()).filter(Boolean);
  const rows = lines.map(plain);
  const flat = rows.join("\n");
  const licence = /PHEP LAI XE|DRIVER.{0,3}LICEN/.test(flat), card = /CAN CUOC|IDENTITY CARD/.test(flat);
  if (kind === "license" ? card && !licence : licence && !card) return null;
  const labelled = /(?:SO ?\/ ?NO|SO GPLX)/.test(flat);
  const number = (labelled ? /(?:SO ?\/ ?NO|SO GPLX)[^\d\n]{0,14}\n?((?:\d ?){11}\d)(?!\d)/ : /(?:^|\D)((?:\d ?){11}\d)(?!\d)/).exec(flat)?.[1]?.replace(/ /g, "");
  const name = printedName(lines);
  const born = dated(rows, /BIRTH|NGAY SINH/);
  if (kind === "id_front") {
    const home = rows.findIndex((r) => /RESIDENCE/.test(r));
    const start = home < 0 ? "" : lines[home]!.replace(/^.*[Rr]esidence[\s:.]*/, "");
    const rest = home < 0 ? [] : lines.slice(home + 1, home + 4).filter((l) => !/:|GIA TRI|EXPIR|CONG HOA XA HOI|DOC LAP ?-|CAN CUOC|IDENTITY/.test(plain(l)) && !DATE.test(l) && /\p{L}{2}/u.test(l));
    const address = [start, ...rest.slice(0, start ? 1 : 2)].filter(Boolean).join(", ").slice(0, 255);
    return tidy({ national_id: number, full_name: name, address, date_of_birth: born, gender: gender(/SEX[^A-Z\n]*\n?([A-Z]+)/.exec(flat)?.[1]) });
  }
  const held = /(?:HANG|CLASS)[^A-Z0-9\n]*(?:(?:CLASS|GPLX|XE)[^A-Z0-9\n]*)*\n?((?:(?:[A-F][12]E?|[A-F]E?(?![A-Z0-9]))[ ,.;-]*)+)/.exec(flat)?.[1] ?? "";
  const classes: string[] = held.match(/[A-F][12]?E?/g) ?? [];
  const issued = /NGAY[^\d\n]{0,8}(\d{1,2})[^\d\n]{0,3}THANG[^\d\n]{0,8}(\d{1,2})[^\d\n]{0,3}NAM[^\d\n]{0,7}(\d{4})/.exec(flat);
  const issue = dated(rows, /DATE OF ISSUE|NGAY CAP/) ?? ((issued && dayToIso(`${issued[1]!.padStart(2, "0")}/${issued[2]!.padStart(2, "0")}/${issued[3]}`)) || undefined);
  const expiry = dated(rows, /EXPIR|HET HAN|GIA TRI DEN/);
  const order = [born, issue, expiry].filter(Boolean) as string[];
  const sane = order.every((d, i) => !i || order[i - 1]! < d);
  return tidy({
    license_number: number,
    license_class: CAR_CLASSES.find((c) => classes.includes(c)),
    license_name: name,
    ...(sane ? { license_birth: born, license_issued_on: issue, license_expires_on: expiry } : {}),
  });
}

async function look(uri: string, kind: CardKind): Promise<Found> {
  if (kind !== "license") {
    const codes = await scanFromURLAsync(uri, ["qr"]).catch(() => []);
    const info = codes.map((c) => readCccd(c.data)).find(Boolean);
    if (info) return { info, exact: true };
  }
  const info = LENS ? readPrinted(await LENS.read(uri), kind) : {};
  return { info: info ?? {}, exact: false, wrong: !info };
}

export const readPhoto = (uri: string, kind: CardKind): Promise<Found> =>
  Promise.race([look(uri, kind).catch(() => NOTHING), new Promise<Found>((done) => setTimeout(() => done(NOTHING), WAIT_MS))]);
