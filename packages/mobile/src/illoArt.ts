/**
 * Bộ minh hoạ GoAn, vẽ bằng SVG (khung 100×100). Cả bộ theo một luật:
 *  - Mảng phẳng, không chuyển màu, không bóng đổ, không vệt sáng. Khối được tạo bằng MỘT mảng đậm
 *    cắt chéo cùng góc với đầu chữ G trong logo.
 *  - Navy và xanh lá của logo làm thân; vàng "đèn pha" chỉ dùng cho thứ phát sáng hoặc cần gọi mắt.
 *  - Nét chỉ đường đứt đoạn (vạch kẻ đường) là hoạ tiết duy nhất.
 * Chuỗi SVG thuần để xem trước được trong trình duyệt.
 */
export interface IlloPalette { navy: string; navyDark: string; green: string; greenDark: string; mint: string; pale: string; white: string; lamp: string; lampDark: string; skin: string; gap: string }

/** `gap` là màu nền phía sau, dùng làm khe tách hai vật chồng nhau. */
export const illoPalette = (dark: boolean, gap: string): IlloPalette => ({
  navy: dark ? "#4F7DBA" : "#13386B", navyDark: dark ? "#35609A" : "#0C2749",
  green: "#23A052", greenDark: "#16733A", mint: "#BCE3CA", pale: "#DDE7F1", white: "#FFFFFF",
  lamp: "#FFB81C", lampDark: "#E0930A", skin: "#F3C7A0", gap,
});

const ART = {
  /** Đầu xe nhìn thẳng, tài xế GoAn áo xanh ngồi sau vô lăng, đèn pha sáng. */
  car: (p) => `
<rect x="17" y="70" width="14" height="17" rx="5" fill="${p.navyDark}"/><rect x="69" y="70" width="14" height="17" rx="5" fill="${p.navyDark}"/>
<path d="M25 47 32.5 23.5C34 19 37 17 41.5 17h17C63 17 66 19 67.5 23.5L75 47z" fill="${p.navy}"/>
<path d="M31.5 47 37.8 26.5C38.5 24 40 23 42.5 23h15c2.5 0 4 1 4.7 3.5L68.5 47z" fill="${p.pale}"/>
<path d="M46 47c.6-5.2 4-8 9-8s8.4 2.8 9 8z" fill="${p.green}"/><circle cx="55" cy="33.5" r="5.6" fill="${p.skin}"/><path d="M48.8 32.5a6.3 6.3 0 0 1 12.4 0z" fill="${p.greenDark}"/>
<path d="M12 41h9v7h-9a3.5 3.5 0 0 1 0-7zM88 41h-9v7h9a3.5 3.5 0 0 0 0-7z" fill="${p.navy}"/>
<rect x="11" y="46" width="78" height="33" rx="10" fill="${p.navy}"/>
<path d="M89 56v13a10 10 0 0 1-10 10H52L85 47.5c2.5 1.8 4 4.9 4 8.5z" fill="${p.navyDark}"/>
<path d="M17 54h16l-4.5 9H21a4 4 0 0 1-4-4zM83 54H67l4.5 9H79a4 4 0 0 0 4-4z" fill="${p.lamp}"/>
<rect x="37" y="65" width="26" height="8.5" rx="2" fill="${p.white}"/><path d="M41 69.3h5M49 69.3h10" stroke="${p.navy}" stroke-width="2.6"/>`,

  steering: (p) => `
<circle cx="50" cy="50" r="35" fill="none" stroke="${p.navy}" stroke-width="13"/>
<path d="M74.7 25.3A35 35 0 0 1 25.3 74.7" fill="none" stroke="${p.navyDark}" stroke-width="13"/>
<path d="M40.9 16.2a35 35 0 0 1 18.2 0" fill="none" stroke="${p.gap}" stroke-width="13.5"/>
<path d="M43 15.7a35 35 0 0 1 14 0" fill="none" stroke="${p.green}" stroke-width="13"/>
<path d="M19 47c10-4 20.5-6 31-6s21 2 31 6v10c-6-1.5-11.5-1.3-15.5.8-5 2.6-8 7.2-8.5 13.2l-1 10H44l-1-10c-.5-6-3.5-10.6-8.5-13.2-4-2.1-9.5-2.3-15.5-.8z" fill="${p.navy}"/>
<circle cx="50" cy="52.5" r="7.5" fill="${p.lamp}"/>`,

  calendar: (p) => `
<path d="M12 36h62v36a9 9 0 0 1-9 9H21a9 9 0 0 1-9-9z" fill="${p.pale}"/>
<path d="M21 18h44a9 9 0 0 1 9 9v11H12V27a9 9 0 0 1 9-9z" fill="${p.green}"/><path d="M65 18a9 9 0 0 1 9 9v11H46l20-20z" fill="${p.greenDark}"/>
<rect x="24" y="10" width="8" height="17" rx="4" fill="${p.navy}"/><rect x="54" y="10" width="8" height="17" rx="4" fill="${p.navy}"/>
<path d="M21 46h10v9H21zM37 46h10v9H37zM21 62h10v9H21z" fill="${p.navy}" opacity="0.28"/>
<circle cx="67" cy="67" r="25" fill="${p.gap}"/><circle cx="67" cy="67" r="20.5" fill="${p.navy}"/><path d="M81.5 52.5A20.5 20.5 0 0 1 52.5 81.5z" fill="${p.navyDark}"/>
<path d="M67 54v13.5l9 6" fill="none" stroke="${p.white}" stroke-width="5" stroke-linejoin="round"/><circle cx="67" cy="67" r="3.8" fill="${p.lamp}"/>`,

  /** Đặt hộ: người con đặt xe cho bố mẹ. */
  people: (p) => `
<path d="M45 85c.8-15 9-24 22-24s21.2 9 22 24z" fill="${p.green}"/><path d="M89 85H68l13-19.5c4.7 4 7.6 10.7 8 19.5z" fill="${p.greenDark}"/>
<circle cx="67" cy="42" r="13.5" fill="${p.skin}"/><path d="M53 42a14 14 0 0 1 28 0c-7 1-10-2-12-5-3 3.5-8 5.5-16 5z" fill="${p.pale}"/>
<path d="M4 90c.8-20 11-31 28-31s27.2 11 28 31z" fill="${p.gap}"/>
<path d="M9 85c.8-16 9.5-25 23-25s22.2 9 23 25z" fill="${p.navy}"/><path d="M55 85H33l14-20c4.8 4.2 7.6 11 8 20z" fill="${p.navyDark}"/>
<circle cx="32" cy="38" r="15" fill="${p.skin}"/><path d="M16.5 39C15 28 22 21.5 32 21.5S49 28 47.5 39C44 35 42 32 41 29c-6 4-14 5-20 4.5-2 1.5-3.5 3-4.5 5.5z" fill="${p.navyDark}"/>
<path d="M50.5 24.5c-6.5-4.7-9-7.7-9-11.3 0-3 2.2-5 4.8-5 1.8 0 3.3.9 4.2 2.4.9-1.5 2.4-2.4 4.2-2.4 2.6 0 4.8 2 4.8 5 0 3.6-2.5 6.6-9 11.3z" fill="${p.lamp}"/>`,

  ticket: (p) => `
<g transform="rotate(-14 50 50)">
<path d="M14 26h46v48H14a7 7 0 0 1-7-7v-7.5a9.5 9.5 0 0 0 0-19V33a7 7 0 0 1 7-7z" fill="${p.green}"/><path d="M60 26v48H18z" fill="${p.greenDark}"/>
<path d="M65 26h21a7 7 0 0 1 7 7v7.5a9.5 9.5 0 0 0 0 19V67a7 7 0 0 1-7 7H65z" fill="${p.lamp}"/>
<path d="M62.5 29v42" stroke="${p.gap}" stroke-width="5" stroke-dasharray="7 5"/>
<circle cx="29" cy="42" r="5.5" fill="none" stroke="${p.white}" stroke-width="4.5"/><circle cx="45" cy="58" r="5.5" fill="none" stroke="${p.white}" stroke-width="4.5"/><path d="M47.5 36.5 26.5 63.5" stroke="${p.white}" stroke-width="4.5"/>
</g>`,

  gift: (p) => `
<path d="M18 48h64v31a7 7 0 0 1-7 7H25a7 7 0 0 1-7-7z" fill="${p.navy}"/><path d="M82 48v31a7 7 0 0 1-7 7H41z" fill="${p.navyDark}"/>
<rect x="11" y="32" width="78" height="19" rx="6" fill="${p.green}"/><path d="M83 32a6 6 0 0 1 6 6v7a6 6 0 0 1-6 6H62z" fill="${p.greenDark}"/>
<path d="M43 32h14v54H43z" fill="${p.lamp}"/>
<path d="M50 32C34 33 24 28 25 20c1-9 17-10 25 12zM50 32c16 1 26-4 25-12-1-9-17-10-25 12z" fill="none" stroke="${p.lamp}" stroke-width="7" stroke-linejoin="round"/>`,

  chat: (p) => `
<path d="M44 14h40a9 9 0 0 1 9 9v26a9 9 0 0 1-9 9h-2v12L69 58H44a9 9 0 0 1-9-9V23a9 9 0 0 1 9-9z" fill="${p.green}"/>
<path d="M16 32h43a13 13 0 0 1 13 13v21a13 13 0 0 1-13 13H42L23 95V79h-7A13 13 0 0 1 3 66V45a13 13 0 0 1 13-13z" fill="${p.gap}"/>
<path d="M16 37h43a8 8 0 0 1 8 8v21a8 8 0 0 1-8 8H40L28 85V74H16a8 8 0 0 1-8-8V45a8 8 0 0 1 8-8z" fill="${p.navy}"/><path d="M67 45v21a8 8 0 0 1-8 8H35l31.5-31.8c.3.9.5 1.8.5 2.8z" fill="${p.navyDark}"/>
<path d="M18 55.5h10M33 55.5h10" stroke="${p.white}" stroke-width="6"/><path d="M48 55.5h9" stroke="${p.lamp}" stroke-width="6"/>`,

  doc: (p) => `
<path d="M24 10h33l21 21v50a8 8 0 0 1-8 8H24a8 8 0 0 1-8-8V18a8 8 0 0 1 8-8z" fill="${p.pale}"/><path d="M57 10v13a8 8 0 0 0 8 8h13z" fill="${p.navy}"/>
<path d="M27 34h20M27 47h34M27 60h20" stroke="${p.navy}" stroke-width="6" opacity="0.75"/>
<circle cx="68" cy="70" r="24" fill="${p.gap}"/><circle cx="68" cy="70" r="19.5" fill="${p.green}"/><path d="M81.8 56.2a19.5 19.5 0 0 1-27.6 27.6z" fill="${p.greenDark}"/>
<path d="M59 70.5l6.5 6.5 12-13" fill="none" stroke="${p.white}" stroke-width="5.5"/>`,

  coins: (p) => `
<path d="M14 24h66a5 5 0 0 1 5 5v31H9V29a5 5 0 0 1 5-5z" fill="${p.green}"/><path d="M85 29v31H40l38-36h2a5 5 0 0 1 5 5z" fill="${p.greenDark}"/><circle cx="42" cy="42" r="9" fill="${p.mint}"/>
<path d="M50 60h42v21c0 4-9 7-21 7s-21-3-21-7z" fill="${p.lampDark}"/><ellipse cx="71" cy="60" rx="21" ry="8" fill="${p.lamp}"/>
<path d="M50 70c1 4 10 6.5 21 6.5S91 74 92 70" fill="none" stroke="${p.lamp}" stroke-width="3.5"/>
<path d="M14 70h34v11c0 3.5-7.5 6-17 6s-17-2.5-17-6z" fill="${p.lampDark}"/><ellipse cx="31" cy="70" rx="17" ry="6.5" fill="${p.lamp}"/>`,
} satisfies Record<string, (p: IlloPalette) => string>;

export type IlloName = keyof typeof ART;
export const ILLO_NAMES = Object.keys(ART) as IlloName[];
export const illoXml = (name: IlloName, p: IlloPalette) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">${ART[name](p)}</svg>`;
