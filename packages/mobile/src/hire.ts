interface Parts { minutes: number; price: string; overtime_per_minute: string; overtime_max_minutes: number; round_to: string }

export function hireBill(hire: Parts, used: number, waiting: number): { over: number; fee: number; total: number } {
  const over = Math.max(0, Math.min(used - hire.minutes, hire.overtime_max_minutes));
  const fee = over * Number(hire.overtime_per_minute);
  const step = Number(hire.round_to) || 1;
  return { over, fee, total: Math.round((Number(hire.price) + fee + waiting) / step) * step };
}
