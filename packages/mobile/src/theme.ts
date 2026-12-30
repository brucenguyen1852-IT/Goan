import { Appearance } from "react-native";
import { readThemePref } from "./prefs";

export type Scheme = "light" | "dark";

const LIGHT = {
  ink: "#0B3A63",
  primary: "#1770B6",
  primaryDeep: "#125A94",
  primarySoft: "#DDECF8",
  navySoft: "#E6EFF9",
  amberSoft: "#FDF1CF",
  roseSoft: "#FDE9E7",
  text: "#10243A",
  paper: "#FFFFFF",
  canvas: "#F2F6FA",
  field: "#E8EFF6",
  fog: "#F6F9FC",
  line: "#DCE5EE",
  border: "#BDCCDB",
  muted: "#42566A",
  disabled: "#758CA2",
  hint: "#5F7488",
  danger: "#C93B33",
  positive: "#1C7547",
  positiveSoft: "#E3F5EA",
  warning: "#8A5A00",
  water: "#CFE3F3",
  map: "#EEF1F4",
  scrim: "rgba(9,28,48,0.45)",
  onColor: "#FFFFFF",
  accent: "#F87121",
  onPrimary: "#FFFFFF",
  onInk: "#FFFFFF",
  brand: "#1465A6",
  sun: "#FCD34D",
  outline: "#0A2D4E",
  shadow: "rgba(16,24,40,0.10)",
};

const DARK: typeof LIGHT = {
  ink: "#CFE4F7",
  primary: "#FB8A45",
  primaryDeep: "#FFB48A",
  primarySoft: "#43301F",
  navySoft: "#17395A",
  amberSoft: "#40351F",
  roseSoft: "#4A2A2F",
  text: "#EAF2FA",
  paper: "#12273D",
  canvas: "#0A1828",
  field: "#1B3652",
  fog: "#16304A",
  line: "#223F5C",
  border: "#3B5C7C",
  muted: "#A3B7CA",
  disabled: "#66809A",
  hint: "#8CA3BA",
  danger: "#FF8A84",
  positive: "#7FE0AB",
  positiveSoft: "#1B4540",
  warning: "#FCD34D",
  water: "#163D60",
  map: "#0F2338",
  scrim: "rgba(3,10,20,0.64)",
  onColor: "#FFFFFF",
  accent: "#FB8A45",
  onPrimary: "#2A1303",
  onInk: "#0A2036",
  brand: "#145A94",
  sun: "#FCD34D",
  outline: "#061220",
  shadow: "rgba(2,8,16,0.5)",
};

const resolveScheme = (): Scheme => {
  const pref = readThemePref();
  if (pref !== "system") return pref;
  return Appearance.getColorScheme() === "dark" ? "dark" : "light";
};

export const color: { -readonly [K in keyof typeof LIGHT]: string } = { ...LIGHT };
let current: Scheme = "light";
export const scheme = (): Scheme => current;

export const radius = { control: 16, card: 22, sheet: 26, pill: 999 } as const;

export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 20, xxl: 28 } as const;

export const font = {
  regular: "Nunito_500Medium",
  medium: "Nunito_600SemiBold",
  semibold: "Nunito_700Bold",
  bold: "Nunito_800ExtraBold",
} as const;

const makeType = () => ({
  display: { fontFamily: font.bold, fontSize: 25, lineHeight: 31, letterSpacing: -0.6, color: color.text },
  title: { fontFamily: font.semibold, fontSize: 17, lineHeight: 23, letterSpacing: -0.2, color: color.text },
  body: { fontFamily: font.regular, fontSize: 15, lineHeight: 22, color: color.text },
  bodyStrong: { fontFamily: font.semibold, fontSize: 15, lineHeight: 21, color: color.text },
  caption: { fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: color.muted },
  money: { fontFamily: font.bold, fontSize: 20, letterSpacing: -0.3, color: color.text, fontVariant: ["tabular-nums"] as "tabular-nums"[] },
  big: { fontFamily: font.bold, fontSize: 30, lineHeight: 36, letterSpacing: -0.9, color: color.text, fontVariant: ["tabular-nums"] as "tabular-nums"[] },
});
export const type = makeType();

const listeners: (() => void)[] = [];
export const onSchemeChange = (fn: () => void) => listeners.push(fn);

export function applyScheme(next: Scheme): void {
  current = next;
  Object.assign(color, next === "dark" ? DARK : LIGHT);
  Object.assign(type, makeType());
  listeners.forEach((fn) => fn());
}
applyScheme(resolveScheme());
export { resolveScheme };

export const elevation = () => (current === "dark"
  ? { shadowColor: "#000000", shadowOpacity: 0.35, shadowRadius: 14, shadowOffset: { width: 0, height: 6 }, elevation: 3 }
  : { shadowColor: "#0A2D4E", shadowOpacity: 0.06, shadowRadius: 10, shadowOffset: { width: 0, height: 4 }, elevation: 2 });

export const HIT = 44;
