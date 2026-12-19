/**
 * Bộ minh hoạ có khối của GoAn, vẽ tay bằng SVG (khung 100×100).
 *
 * Quy tắc chung để cả bộ nhất quán:
 *  - Ánh sáng từ trên-trái. Mỗi vật có mặt trên (chuyển sáng→đậm) và mặt bên dày 4–5 đơn vị
 *    (cùng hình, dịch xuống, màu tối hơn) — đó là thứ tạo cảm giác khối, không dùng hiệu ứng mờ.
 *  - Một vệt phản sáng mảnh ở mép trên-trái, một bóng tiếp đất mềm dưới chân.
 *  - Chỉ ba chất liệu: navy và xanh lá của logo, trắng ngà cho bề mặt sáng. Không màu thứ tư.
 *
 * Chuỗi dùng `$` làm tiền tố id gradient; khi vẽ, `$` được thay bằng id riêng của từng hình để
 * nhiều hình trên cùng màn không dùng nhầm gradient của nhau.
 */

export const ILLO_DEFS = `
<linearGradient id="$nv" x1="0.2" y1="0" x2="0.6" y2="1"><stop offset="0" stop-color="#4B78B4"/><stop offset="1" stop-color="#1B4380"/></linearGradient>
<linearGradient id="$nvs" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#173B6E"/><stop offset="1" stop-color="#0C2547"/></linearGradient>
<linearGradient id="$gn" x1="0.2" y1="0" x2="0.6" y2="1"><stop offset="0" stop-color="#6CCB90"/><stop offset="1" stop-color="#1F9350"/></linearGradient>
<linearGradient id="$gns" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#187A40"/><stop offset="1" stop-color="#0E582D"/></linearGradient>
<linearGradient id="$pl" x1="0.2" y1="0" x2="0.6" y2="1"><stop offset="0" stop-color="#FFFFFF"/><stop offset="1" stop-color="#E2E9E5"/></linearGradient>
<linearGradient id="$pls" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#C9D4CE"/><stop offset="1" stop-color="#A9B8B0"/></linearGradient>
<linearGradient id="$gl" x1="0.1" y1="0" x2="0.7" y2="1"><stop offset="0" stop-color="#E4EEF8"/><stop offset="1" stop-color="#9EB8D6"/></linearGradient>
<radialGradient id="$sh" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#10281E" stop-opacity="0.26"/><stop offset="1" stop-color="#10281E" stop-opacity="0"/></radialGradient>
<radialGradient id="$sp" cx="0.35" cy="0.3" r="0.65"><stop offset="0" stop-color="#FFFFFF" stop-opacity="0.75"/><stop offset="1" stop-color="#FFFFFF" stop-opacity="0"/></radialGradient>`;

const shadow = (cx = 50, cy = 88, rx = 34, ry = 6) => `<ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" fill="url(#$sh)"/>`;
/** Hình có độ dày: mặt bên (dịch xuống `d`) rồi mặt trên. */
const solid = (shape: (fill: string, extra?: string) => string, top: string, side: string, d = 4.5) =>
  `<g transform="translate(0 ${d})">${shape(`url(#$${side})`)}</g>${shape(`url(#$${top})`)}`;
const shine = (d: string, w = 3, o = 0.6) => `<path d="${d}" fill="none" stroke="#FFFFFF" stroke-opacity="${o}" stroke-width="${w}" stroke-linecap="round"/>`;

export const ILLO_ART = {
  steering: () => `
${shadow(50, 88, 33, 6)}
${solid((f) => `<path fill-rule="evenodd" d="M50 12a34 34 0 1 0 0.01 0zM50 22a24 24 0 1 1 -0.01 0z" fill="${f}"/>`, "nv", "nvs", 5)}
${solid((f) => `<path d="M17 46.5c9-5.5 21-8.5 33-8.5s24 3 33 8.5v8.5c-8.5-3-16.5-3.2-22 0-4.2 2.4-6.2 8-6.6 17.5h-8.8c-.4-9.5-2.4-15.1-6.6-17.5-5.5-3.2-13.5-3-22 0z" fill="${f}"/>`, "nv", "nvs", 4)}
${solid((f) => `<circle cx="50" cy="49" r="10.5" fill="${f}"/>`, "pl", "pls", 3)}
<circle cx="50" cy="49" r="5" fill="url(#$gn)"/>
<circle cx="47.5" cy="46.5" r="3" fill="#FFFFFF" opacity="0.55"/>
${shine("M22 36a30 30 0 0 1 20-20")}`,

  car: () => `
${shadow(50, 89, 38, 6)}
${solid((f) => `<rect x="17" y="68" width="15" height="15" rx="5" fill="${f}"/><rect x="68" y="68" width="15" height="15" rx="5" fill="${f}"/>`, "nv", "nvs", 2)}
${solid((f) => `<path d="M26 47l7-19c1.2-3.2 3.6-5 7-5h20c3.4 0 5.8 1.8 7 5l7 19z" fill="${f}"/>`, "gn", "gns", 3)}
${solid((f) => `<rect x="11" y="44" width="78" height="30" rx="12" fill="${f}"/>`, "gn", "gns", 5)}
<path d="M32.5 45l5.4-14.4c.6-1.8 2-2.8 3.9-2.8h16.4c1.9 0 3.3 1 3.9 2.8L67.5 45z" fill="url(#$gl)"/>
<path d="M38 43l4.4-11.5" stroke="#FFFFFF" stroke-opacity="0.7" stroke-width="2.4" stroke-linecap="round"/>
${solid((f) => `<ellipse cx="24" cy="56" rx="7" ry="5" fill="${f}"/><ellipse cx="76" cy="56" rx="7" ry="5" fill="${f}"/>`, "pl", "pls", 1.5)}
<rect x="37" y="56" width="26" height="8" rx="4" fill="url(#$gns)"/>
<rect x="40" y="67" width="20" height="5" rx="1.6" fill="url(#$pl)"/>
${shine("M17 50c3-3 7-4.5 12-4.5", 2.6, 0.55)}`,

  calendar: () => `
${shadow(50, 89, 34, 6)}
${solid((f) => `<rect x="14" y="20" width="72" height="62" rx="13" fill="${f}"/>`, "pl", "pls", 5)}
<path d="M14 33c0-7.2 5.8-13 13-13h46c7.2 0 13 5.8 13 13v5H14z" fill="url(#$gn)"/>
${solid((f) => `<rect x="29" y="12" width="8" height="17" rx="4" fill="${f}"/><rect x="63" y="12" width="8" height="17" rx="4" fill="${f}"/>`, "nv", "nvs", 2)}
${[0, 1, 2].map((r) => [0, 1, 2, 3].map((c) => `<rect x="${24 + c * 14}" y="${46 + r * 10}" width="9" height="6" rx="2" fill="#1B4380" opacity="${r === 2 && c === 3 ? 0 : 0.16}"/>`).join("")).join("")}
${solid((f) => `<circle cx="72" cy="72" r="13" fill="${f}"/>`, "nv", "nvs", 3.5)}
<path d="M66.5 72.2l3.8 3.8 7.2-7.4" fill="none" stroke="#FFFFFF" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/>
${shine("M20 28c2-3 5-4.5 8.5-4.5", 2.6, 0.7)}`,

  people: () => `
${shadow(48, 89, 36, 6)}
${solid((f) => `<path d="M46 80c0-13 8-22 19-22s19 9 19 22c0 3-2 4.5-4.5 4.5h-29C48 84.5 46 83 46 80z" fill="${f}"/>`, "gn", "gns", 3)}
${solid((f) => `<circle cx="65" cy="42" r="11" fill="${f}"/>`, "gn", "gns", 2.5)}
${solid((f) => `<path d="M14 82c0-15 9.5-25 22-25s22 10 22 25c0 3.2-2.2 5-5 5H19c-2.8 0-5-1.8-5-5z" fill="${f}"/>`, "nv", "nvs", 3.5)}
${solid((f) => `<circle cx="36" cy="38" r="13" fill="${f}"/>`, "nv", "nvs", 3)}
<circle cx="31.5" cy="33" r="7" fill="url(#$sp)"/>
<circle cx="61.5" cy="38" r="5.5" fill="url(#$sp)"/>
${solid((f) => `<circle cx="78" cy="24" r="11" fill="${f}"/>`, "pl", "pls", 3)}
<path d="M78 18.5v11M72.5 24h11" stroke="#1B4380" stroke-width="3.2" stroke-linecap="round"/>
${shine("M21 72c1.5-5 4.5-8.5 8-10.5", 2.6, 0.45)}`,

  ticket: () => `
${shadow(50, 88, 36, 6)}
<g transform="rotate(-12 50 50)">
${solid((f) => `<path d="M14 30c0-3.3 2.7-6 6-6h60c3.3 0 6 2.7 6 6v9a8 8 0 0 0 0 16v9c0 3.3-2.7 6-6 6H20c-3.3 0-6-2.7-6-6v-9a8 8 0 0 0 0-16z" fill="${f}"/>`, "gn", "gns", 5)}
<path d="M62 27v40" stroke="#FFFFFF" stroke-opacity="0.75" stroke-width="2.4" stroke-dasharray="4 4"/>
<circle cx="31" cy="38" r="5" fill="url(#$pl)"/><circle cx="45" cy="56" r="5" fill="url(#$pl)"/>
<path d="M45 35L30 59" stroke="url(#$pl)" stroke-width="4.4" stroke-linecap="round"/>
<rect x="68" y="38" width="10" height="4" rx="2" fill="#0E582D" opacity="0.45"/><rect x="68" y="46" width="10" height="4" rx="2" fill="#0E582D" opacity="0.45"/><rect x="68" y="54" width="10" height="4" rx="2" fill="#0E582D" opacity="0.45"/>
${shine("M19 33c1-3 3-4.5 6-4.5", 2.4, 0.65)}
</g>`,

  card: () => `
${shadow(50, 88, 37, 6)}
<g transform="rotate(-8 50 50)">
${solid((f) => `<rect x="10" y="22" width="76" height="50" rx="10" fill="${f}"/>`, "nv", "nvs", 5)}
<rect x="10" y="33" width="76" height="9" fill="#0C2547" opacity="0.55"/>
<rect x="18" y="49" width="14" height="10" rx="2.5" fill="url(#$pl)"/>
<rect x="18" y="63" width="26" height="3.6" rx="1.8" fill="#FFFFFF" opacity="0.45"/>
${shine("M16 27c2-1.6 4.5-2.2 7.5-2.2", 2.4, 0.55)}
</g>
${solid((f) => `<circle cx="74" cy="70" r="14" fill="${f}"/>`, "gn", "gns", 4)}
<path d="M68 70.3l4.2 4.2 8-8.2" fill="none" stroke="#FFFFFF" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"/>
<circle cx="69" cy="64" r="4.5" fill="url(#$sp)"/>`,

  headset: () => `
${shadow(50, 89, 32, 6)}
${solid((f) => `<path d="M20 56v-8c0-16.6 13.4-30 30-30s30 13.4 30 30v8" fill="none" stroke="${f}" stroke-width="7" stroke-linecap="round"/>`, "nv", "nvs", 2.5)}
${solid((f) => `<rect x="12" y="48" width="19" height="30" rx="9.5" fill="${f}"/><rect x="69" y="48" width="19" height="30" rx="9.5" fill="${f}"/>`, "gn", "gns", 4)}
<path d="M78.5 78c0 6-5 9.5-12 9.5h-6" fill="none" stroke="url(#$nvs)" stroke-width="4" stroke-linecap="round"/>
${solid((f) => `<rect x="46" y="83" width="15" height="8" rx="4" fill="${f}"/>`, "nv", "nvs", 2)}
${shine("M17 53v12", 3, 0.6)}${shine("M74 53v12", 3, 0.45)}
${shine("M27 34a26 26 0 0 1 13-11", 2.4, 0.5)}`,

  home: () => `
${shadow(50, 89, 35, 6)}
${solid((f) => `<path d="M21 46L50 22l29 24v32c0 3.3-2.7 6-6 6H27c-3.3 0-6-2.7-6-6z" fill="${f}"/>`, "pl", "pls", 4)}
${solid((f) => `<path d="M13.5 47.5L46 19.4a6 6 0 0 1 8 0l32.5 28.1c2 1.7.8 5-1.9 5h-5.2L50 27.2 20.6 52.5h-5.2c-2.7 0-3.9-3.3-1.9-5z" fill="${f}"/>`, "gn", "gns", 4.5)}
${solid((f) => `<rect x="43" y="58" width="15" height="26" rx="4" fill="${f}"/>`, "nv", "nvs", 0.01)}
<circle cx="54" cy="72" r="1.6" fill="#FFFFFF"/>
<rect x="27" y="58" width="11" height="10" rx="2.5" fill="url(#$gl)"/>
${solid((f) => `<rect x="65" y="27" width="8" height="14" rx="2" fill="${f}"/>`, "nv", "nvs", 2)}
${shine("M19 45L44 23.5", 2.4, 0.6)}`,

  shield: () => `
${shadow(50, 89, 30, 6)}
${solid((f) => `<path d="M50 12l29 10.5v20C79 63 66.6 78 50 85 33.4 78 21 63 21 42.5v-20z" fill="${f}"/>`, "gn", "gns", 5)}
<path d="M50 20l22 8v15c0 15.6-9.4 27-22 32.6C37.4 70 28 58.6 28 43V28z" fill="#FFFFFF" opacity="0.14"/>
<path d="M50 12l29 10.5v20C79 63 66.6 78 50 85z" fill="#0E582D" opacity="0.16"/>
${solid((f) => `<path d="M36 47l9.5 9.5 18.5-19" fill="none" stroke="${f}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>`, "pl", "pls", 2.5)}
${shine("M27 27l15-5.5", 2.6, 0.65)}`,

  gift: () => `
${shadow(50, 89, 34, 6)}
${solid((f) => `<rect x="19" y="46" width="62" height="38" rx="8" fill="${f}"/>`, "gn", "gns", 4)}
${solid((f) => `<rect x="14" y="34" width="72" height="16" rx="7" fill="${f}"/>`, "gn", "gns", 3.5)}
<rect x="14" y="34" width="72" height="8" rx="7" fill="#FFFFFF" opacity="0.18"/>
<rect x="44" y="34" width="12" height="54" fill="url(#$nv)"/>
${solid((f) => `<path d="M50 34c-4-11-18-14-18-5 0 5 6.5 5.6 18 5zM50 34c4-11 18-14 18-5 0 5-6.5 5.6-18 5z" fill="${f}"/>`, "nv", "nvs", 2.5)}
${shine("M25 56v16", 2.8, 0.5)}`,

  medal: () => `
${shadow(50, 90, 26, 5)}
${solid((f) => `<path d="M33 10h12l6 22H39zM67 10H55l-6 22h12z" fill="${f}"/>`, "nv", "nvs", 1.5)}
${solid((f) => `<circle cx="50" cy="56" r="26" fill="${f}"/>`, "gn", "gns", 6)}
<circle cx="50" cy="56" r="19" fill="none" stroke="#FFFFFF" stroke-opacity="0.28" stroke-width="2"/>
${solid((f) => `<path d="M50 41.5l4.3 8.8 9.7 1.4-7 6.8 1.6 9.6L50 63.6l-8.6 4.5 1.6-9.6-7-6.8 9.7-1.4z" fill="${f}"/>`, "pl", "pls", 2)}
<circle cx="40" cy="44" r="9" fill="url(#$sp)"/>`,

  chat: () => `
${shadow(50, 89, 34, 6)}
${solid((f) => `<path d="M38 16h36c8.3 0 15 6.7 15 15v13c0 8.3-6.7 15-15 15h-3l-9 9v-9H38c-8.3 0-15-6.7-15-15V31c0-8.3 6.7-15 15-15z" fill="${f}"/>`, "gn", "gns", 4)}
${solid((f) => `<path d="M12 48c0-6.6 5.4-12 12-12h24c6.6 0 12 5.4 12 12v12c0 6.6-5.4 12-12 12H29l-9 8v-8.6C15.2 70 12 65.4 12 60z" fill="${f}"/>`, "pl", "pls", 4)}
<circle cx="26" cy="54" r="3.4" fill="url(#$nv)"/><circle cx="36" cy="54" r="3.4" fill="url(#$nv)"/><circle cx="46" cy="54" r="3.4" fill="url(#$nv)"/>
${shine("M30 22c2-2 4.6-3 7.5-3", 2.4, 0.6)}`,

  doc: () => `
${shadow(50, 89, 30, 6)}
${solid((f) => `<path d="M24 16c0-3.3 2.7-6 6-6h27l19 19v52c0 3.3-2.7 6-6 6H30c-3.3 0-6-2.7-6-6z" fill="${f}"/>`, "pl", "pls", 4.5)}
<path d="M57 10l19 19H63c-3.3 0-6-2.7-6-6z" fill="url(#$gn)"/>
<rect x="33" y="40" width="32" height="4.4" rx="2.2" fill="#1B4380" opacity="0.22"/>
<rect x="33" y="50" width="25" height="4.4" rx="2.2" fill="#1B4380" opacity="0.22"/>
<path d="M33 70c5-5 8-5 9.5 0s5 5 10-1.4" fill="none" stroke="url(#$nv)" stroke-width="3.4" stroke-linecap="round"/>
${shine("M29.5 17v20", 2.4, 0.7)}`,

  clock: () => `
${shadow(50, 89, 31, 6)}
${solid((f) => `<circle cx="50" cy="48" r="34" fill="${f}"/>`, "gn", "gns", 5)}
${solid((f) => `<circle cx="50" cy="48" r="25" fill="${f}"/>`, "pl", "pls", -2.5)}
<path d="M50 32v16l11 6.5" fill="none" stroke="url(#$nv)" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
<circle cx="50" cy="48" r="3.4" fill="#1B4380"/>
${shine("M24 34a30 30 0 0 1 15-15", 2.8, 0.6)}`,

  coins: () => `
${shadow(48, 89, 36, 6)}
${solid((f) => `<ellipse cx="38" cy="72" rx="23" ry="9" fill="${f}"/>`, "nv", "nvs", 8)}
${solid((f) => `<ellipse cx="38" cy="62" rx="23" ry="9" fill="${f}"/>`, "nv", "nvs", 8)}
<ellipse cx="38" cy="62" rx="15" ry="5.4" fill="none" stroke="#FFFFFF" stroke-opacity="0.25" stroke-width="1.6"/>
${solid((f) => `<circle cx="64" cy="40" r="22" fill="${f}"/>`, "gn", "gns", 6)}
<circle cx="64" cy="40" r="15.5" fill="none" stroke="#FFFFFF" stroke-opacity="0.3" stroke-width="2"/>
<circle cx="61.5" cy="44" r="6" fill="none" stroke="#FFFFFF" stroke-width="3.2"/>
<path d="M67.5 29v21M63 32.5h9" fill="none" stroke="#FFFFFF" stroke-width="3.2" stroke-linecap="round"/>
<circle cx="56" cy="31" r="7" fill="url(#$sp)"/>`,

  pin: () => `
${shadow(50, 89, 20, 4.5)}
${solid((f) => `<path d="M50 86S24 63 24 40a26 26 0 0 1 52 0c0 23-26 46-26 46z" fill="${f}"/>`, "gn", "gns", 4)}
${solid((f) => `<circle cx="50" cy="40" r="10" fill="${f}"/>`, "pl", "pls", -2)}
${shine("M32 30c2-5 6-8.5 11-10", 2.8, 0.6)}`,

  gear: () => `
${shadow(50, 89, 31, 6)}
${solid((f) => `<path d="M44.6 12h10.8l1.8 9a28 28 0 0 1 7.1 4.1l8.7-3 5.4 9.4-6.9 6a28 28 0 0 1 0 8.2l6.9 6-5.4 9.4-8.7-3a28 28 0 0 1-7.1 4.1l-1.8 9H44.6l-1.8-9a28 28 0 0 1-7.1-4.1l-8.7 3-5.4-9.4 6.9-6a28 28 0 0 1 0-8.2l-6.9-6 5.4-9.4 8.7 3a28 28 0 0 1 7.1-4.1z" fill="${f}"/>`, "nv", "nvs", 5)}
${solid((f) => `<circle cx="50" cy="45.5" r="11" fill="${f}"/>`, "pl", "pls", -2)}
<circle cx="50" cy="45.5" r="5" fill="url(#$gn)"/>
${shine("M30 30l5 3", 2.4, 0.5)}`,

  phone: () => `
${shadow(50, 89, 30, 6)}
${solid((f) => `<rect x="27" y="8" width="46" height="76" rx="10" fill="${f}"/>`, "nv", "nvs", 5)}
<rect x="31.5" y="15" width="37" height="58" rx="5" fill="url(#$gl)"/>
<rect x="44" y="77" width="12" height="3" rx="1.5" fill="#FFFFFF" opacity="0.5"/>
${solid((f) => `<circle cx="70" cy="66" r="13" fill="${f}"/>`, "gn", "gns", 3.5)}
<path d="M70 59.5v8.5M70 72v.4" stroke="#FFFFFF" stroke-width="3.6" stroke-linecap="round"/>
${shine("M35 20v20", 2.4, 0.6)}`,

  logout: () => `
${shadow(50, 89, 28, 5.5)}
${solid((f) => `<path d="M22 18c0-3.3 2.7-6 6-6h28c3.3 0 6 2.7 6 6v62c0 3.3-2.7 6-6 6H28c-3.3 0-6-2.7-6-6z" fill="${f}"/>`, "pl", "pls", 4)}
<rect x="29" y="19" width="26" height="60" rx="3" fill="url(#$gl)" opacity="0.6"/>
${solid((f) => `<path d="M48 49h30M68 38l11 11-11 11" fill="none" stroke="${f}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>`, "nv", "nvs", 2.5)}
<circle cx="47" cy="52" r="2.6" fill="#1B4380"/>`,
} as const;

export type IlloName = keyof typeof ILLO_ART;

export function illoXml(name: IlloName, id: string): string {
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><defs>${ILLO_DEFS}</defs>${ILLO_ART[name]()}</svg>`.replace(/\$/g, id);
}
