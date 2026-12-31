import { CARE, mine } from "./cute";
import { useEffect } from "react";
import { AppState } from "react-native";
import type { Api } from "./api";
import { tr } from "./i18n";
import type { IconName } from "./Icon";
import { create } from "./store";
import type { WeatherNow } from "./types";

export type DayPart = "night" | "dawn" | "morning" | "noon" | "afternoon" | "dusk";
export type Condition = NonNullable<WeatherNow["condition"]>;

export interface Sky {
  part: DayPart;
  condition: Condition;
  bg: string;
  ink: string;
  deep: boolean;
  lights: boolean;
  windy: boolean;
}

const NAVY = "#10243A", WHITE = "#FFFFFF";
const CLEAR: Record<DayPart, string> = {
  night: "#0C2745",
  dawn: "#FBCDB4",
  morning: "#BCE0FA",
  noon: "#A9D8F8",
  afternoon: "#BFDDF0",
  dusk: "#F8B993",
};
const DAY: Partial<Record<Condition, string>> = {
  cloudy: "#C3CFDA",
  fog: "#DADFE2",
  drizzle: "#B0C0CE",
  rain: "#9FB2C3",
  storm: "#44566E",
};
const NIGHT: Partial<Record<Condition, string>> = {
  cloudy: "#1B3552",
  fog: "#2C4562",
  drizzle: "#18324D",
  rain: "#142C46",
  storm: "#11263D",
};

const WINDY = 30;

export function dayPart(now: Date, w: WeatherNow | null): DayPart {
  const min = (ms: number) => Math.floor((ms / 60000 + 420) % 1440);
  const t = min(now.getTime());
  const rise = w?.sunrise ? min(w.sunrise * 1000) : 345;
  const set = w?.sunset ? min(w.sunset * 1000) : 1080;
  if (t < rise - 30 || t >= set + 30) return "night";
  if (t < rise + 40) return "dawn";
  if (t < 630) return "morning";
  if (t < 870) return "noon";
  if (t < set - 45) return "afternoon";
  return "dusk";
}

export function skyFor(part: DayPart, condition: Condition, windKmh = 0): Sky {
  const night = part === "night";
  const bg = (night ? NIGHT : DAY)[condition] ?? CLEAR[part];
  const deep = night || condition === "storm";
  return { part, condition, bg, deep, ink: deep ? WHITE : NAVY, lights: deep || part === "dusk" || condition === "fog" || condition === "rain", windy: windKmh >= WINDY };
}

interface SkyStore { weather: WeatherNow | null; tick: number }
export const useWeather = create<SkyStore>(() => ({ weather: null, tick: 0 }));

let last = { at: 0, cell: "" };
export async function syncWeather(api: Api, at: { lat: number; lng: number }): Promise<void> {
  const cell = `lat=${at.lat.toFixed(1)}&lng=${at.lng.toFixed(1)}`;
  if (cell === last.cell && Date.now() - last.at < 10 * 60_000) return;
  last = { at: Date.now(), cell };
  try {
    useWeather.setState({ weather: await api.get<WeatherNow>(`/weather?${cell}`) });
  } catch {
    last.at = 0;
  }
}

export function useSky(): Sky {
  const { weather } = useWeather();
  useEffect(() => {
    const bump = () => useWeather.setState((s) => ({ tick: s.tick + 1 }));
    const t = setInterval(bump, 60_000);
    const sub = AppState.addEventListener("change", (s) => { if (s === "active") bump(); });
    return () => { clearInterval(t); sub.remove(); };
  }, []);
  return skyFor(dayPart(new Date(), weather), weather?.condition ?? "clear", weather?.wind_kmh ?? 0);
}

export function useWeatherAt(api: Api, at: { lat: number; lng: number } | null | undefined): void {
  const tick = useWeather((s) => s.tick);
  const lat = at?.lat.toFixed(1), lng = at?.lng.toFixed(1);
  useEffect(() => { if (at) syncWeather(api, at); }, [lat, lng, Math.floor(tick / 5)]);
}

export function weatherLine(w: WeatherNow | null, part: DayPart): string | null {
  if (!w?.condition || w.temp_c == null) return null;
  const text: Record<Condition, string> = {
    clear: part === "morning" || part === "noon" || part === "afternoon" ? tr("Trời nắng") : tr("Trời quang"),
    partly: tr("Ít mây"),
    cloudy: tr("Nhiều mây"),
    fog: tr("Có sương mù"),
    drizzle: tr("Mưa phùn"),
    rain: tr("Có mưa"),
    storm: tr("Mưa dông"),
  };
  return `${text[w.condition]}, ${w.temp_c}°`;
}

export function weatherIcon(w: WeatherNow | null, part: DayPart): IconName | null {
  if (!w?.condition) return null;
  const night = part === "night", dry = w.condition === "clear" || w.condition === "partly" || w.condition === "cloudy";
  if (dry && (w.wind_kmh ?? 0) >= WINDY) return "wind";
  if (w.condition === "clear") return night ? "moon" : "sun";
  if (w.condition === "partly") return night ? "cloud-moon" : "cloud-sun";
  return w.condition === "cloudy" ? "cloud" : w.condition;
}

export function weatherCare(w: WeatherNow | null, part: DayPart, who: "rider" | "driver", now = new Date()): string | null {
  if (!w?.condition || w.temp_c == null) return null;
  const say = (k: keyof (typeof CARE)["rider"]) => mine(CARE[who][k], undefined, now);
  const mild = (k: keyof (typeof CARE)["driver"]) => mine(CARE.driver[k], undefined, now);
  const c = w.condition, h = now.getHours();
  const day = part === "morning" || part === "noon" || part === "afternoon";
  if (c === "storm" || c === "rain" || c === "fog" || c === "drizzle") return say(c);
  if ((w.wind_kmh ?? 0) >= WINDY) return say("wind");
  if (day && w.temp_c >= 35) return say("scorch");
  if (w.rain_soon) return say("soon");
  if (who === "rider") return null;
  if (w.temp_c <= 18) return mild("cold");
  if (h >= 22 || h < 5) return mild("late");
  if (day && w.temp_c >= 32) return mild("hot");
  return mild("nice");
}
