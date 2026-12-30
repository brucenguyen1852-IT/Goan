export const IN: Record<string, string> = { other_income: "Thu khác", capital: "Vốn góp", loan: "Tiền vay" };
export const OUT: Record<string, string> = {
  tech: "Máy chủ, tin nhắn, phần mềm",
  office: "Văn phòng, điện thoại",
  marketing: "Quảng cáo, in ấn",
  legal: "Luật sư, kế toán thuê ngoài",
  insurance: "Bảo hiểm xe và chuyến",
  incident: "Đền bù sự cố",
  payroll_tax: "Bảo hiểm xã hội và thuế của lương",
  vat_tax: "Nộp thuế GTGT",
  cit_tax: "Nộp thuế thu nhập doanh nghiệp",
  tax: "Thuế, phí khác",
  loan_interest: "Lãi tiền vay",
  loan_repay: "Trả nợ gốc tiền vay",
  capital_out: "Trả lại vốn góp",
  other_expense: "Chi khác",
};
const NO_VAT = ["capital", "loan", "vat_tax", "cit_tax", "loan_repay", "capital_out"];
export const hasVat = (category: string) => !NO_VAT.includes(category);
const only = (from: Record<string, string>, keep: (k: string) => boolean) => Object.fromEntries(Object.entries(from).filter(([k]) => keep(k)));
export const COST = only(OUT, hasVat);
export const EARN = only(IN, hasVat);

export interface Entry {
  id: string;
  voucher_no: string;
  occurred_on: string;
  category: string;
  label: string;
  income: boolean;
  amount: string;
  vat_rate: string | null;
  vat_amount: string | null;
  fund_id: string;
  fund_name: string;
  description: string;
  counterparty: string | null;
  invoice_no: string | null;
  channel: string | null;
  bill_id: string | null;
  request_id: string | null;
  pair_id: string | null;
  adjusts_id: string | null;
  created_by_name: string | null;
  voided_at: string | null;
  void_reason: string | null;
  warning: string | null;
  can_void: boolean;
  files: number;
}

export const signed = (e: Entry) => Number(e.amount) * (e.income ? 1 : -1);
export const needsFile = (e: Entry) => !e.files && !e.voided_at && !e.adjusts_id && !e.request_id && (e.category in OUT);
