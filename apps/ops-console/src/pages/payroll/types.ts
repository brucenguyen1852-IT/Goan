export interface Employee {
  id: string;
  full_name: string;
  department: string;
  position: string;
  phone: string | null;
  contract_type: string;
  start_on: string;
  contract_ends_on: string | null;
  left_on: string | null;
  base_salary: string | null;
  insurance_salary: string | null;
  dependants: number;
  insurance_exempt: string | null;
  tax_commitment: boolean;
  work_week: string;
  terms_since: string | null;
  updated_at: string;
  note: string | null;
  staff_id: string | null;
  files: number;
}

export type Leave = "paid" | "unpaid" | "sick" | "holiday";
export interface Mark { day: string; worked: string; leave: Leave | null; note: string | null; from_request: boolean }

export interface Line { code: string; label: string; rate: string; amount: string; payer: "worker" | "company" }
export interface Calc { rates_from: string; pay_on: string | null; insured: boolean; tax: "progressive" | "flat" | "commitment" | "none"; base: string; bhtn_base: string; lines: Line[]; taxable: string; notes: string[] }

export type Auto = "standard_days" | "work_days" | "insurance" | "income_tax" | "employer_insurance" | "union_fee";
export interface Payslip {
  id: string | null;
  employee_id: string;
  employee_name: string;
  period: string;
  base_salary: string;
  standard_days: string;
  work_days: string;
  allowance: string;
  exempt_pay: string;
  insurance: string;
  income_tax: string;
  deduction: string;
  employer_insurance: string;
  union_fee: string;
  gross: string;
  net: string;
  note: string | null;
  paid_on: string | null;
  voucher_no: string | null;
  calc: Calc | null;
  manual: Auto[];
}

export const CONTRACT = { probation: "Thử việc", fixed: "Có thời hạn", indefinite: "Không thời hạn", part_time: "Bán thời gian", service: "Khoán việc" };
export const LEAVE: Record<Leave, [string, string]> = { paid: ["P", "Nghỉ phép có lương"], sick: ["Ô", "Nghỉ ốm"], unpaid: ["KL", "Nghỉ không lương"], holiday: ["L", "Nghỉ lễ"] };
export const plain = (v: string | null | undefined) => (v == null ? "" : String(Number(v)));
export const num = (v: string | number) => Number(v).toLocaleString("vi-VN");
export const signOf = (m: Mark) => (Number(m.worked) === 1 ? "X" : Number(m.worked) === 0.5 ? `½${m.leave === "unpaid" || !m.leave ? "" : ` ${LEAVE[m.leave][0]}`}` : LEAVE[m.leave!][0]);
export const nameOf = (m: Mark) => (Number(m.worked) === 1 ? "Đủ công" : Number(m.worked) === 0.5 ? `Nửa ngày công, nửa ngày ${LEAVE[m.leave ?? "unpaid"][1].toLowerCase()}` : LEAVE[m.leave!][1]);
export const paidPart = (m: Mark) => Number(m.worked) + (m.leave === "paid" || m.leave === "holiday" ? 1 - Number(m.worked) : 0);
export const plus = (iso: string, n: number) => new Date(Date.parse(iso) + n * 86_400_000).toISOString().slice(0, 10);
export const weekday = (iso: string) => (new Date(iso).getUTCDay() + 6) % 7;
export const WEEK = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"];
export const monthDays = (period: string) => Array.from({ length: new Date(Date.UTC(Number(period.slice(0, 4)), Number(period.slice(5)), 0)).getUTCDate() }, (_, i) => `${period}-${String(i + 1).padStart(2, "0")}`);
