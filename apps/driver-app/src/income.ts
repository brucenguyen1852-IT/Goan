import { parseServerDate, type WalletTransaction } from "@goan/mobile";

export const DAY = 86_400_000;
const VN = 7 * 3_600_000;
export const vnDay = (ms = Date.now()) => Math.floor((ms + VN) / DAY);

export function earned(txs: WalletTransaction[], day: number) {
  const paid = txs.filter((t) => t.type === "trip_payout" && vnDay(parseServerDate(t.created_at).getTime()) === day);
  return { day, trips: paid.length, sum: paid.reduce((a, t) => a + Number(t.amount), 0) };
}
