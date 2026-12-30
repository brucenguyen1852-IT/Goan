import { vnd } from "@/lib";
import { num, type Auto, type Payslip } from "./types";

const TAX = { progressive: "tính theo bậc", flat: "khấu trừ 10%", commitment: "đã nộp cam kết, không khấu trừ", none: "chưa tới mức phải nộp" };

export function Receipt({ slip: s }: { slip: Payslip }) {
  const by = (k: Auto) => (s.manual.includes(k) ? <em>số gõ tay</em> : null);
  const lines = (payer: "worker" | "company") => (s.manual.includes(payer === "worker" ? "insurance" : "employer_insurance") ? [] : (s.calc?.lines ?? []).filter((l) => l.payer === payer && l.code !== "union"));
  const mine = lines("worker");
  const theirs = lines("company");
  const base = (code: string) => (code.startsWith("bhtn") ? s.calc?.bhtn_base : s.calc?.base);
  return (
    <table className="receipt">
      <tbody>
        <tr><td>Lương {num(s.work_days)} trên {num(s.standard_days)} ngày công của {vnd(s.base_salary)} {by("work_days") ?? by("standard_days")}</td><td>{vnd(Number(s.gross) - Number(s.allowance) - Number(s.exempt_pay))}</td></tr>
        {Number(s.allowance) ? <tr><td>Phụ cấp, thưởng</td><td>{vnd(s.allowance)}</td></tr> : null}
        {Number(s.exempt_pay) ? <tr><td>Làm thêm giờ, tiền ăn, không tính thuế</td><td>{vnd(s.exempt_pay)}</td></tr> : null}
      </tbody>
      <tbody>
        <tr className="sum"><td>Tổng lương</td><td>{vnd(s.gross)}</td></tr>
        {mine.length ? mine.map((l) => <tr key={l.code}><td>{l.label}, {num(l.rate)}% của {vnd(base(l.code))}</td><td>{vnd(0 - Number(l.amount))}</td></tr>) : <tr><td>Bảo hiểm nhân viên đóng {by("insurance")}</td><td>{vnd(0 - Number(s.insurance))}</td></tr>}
        <tr><td>Thuế thu nhập cá nhân{s.calc && !s.manual.includes("income_tax") ? `, ${TAX[s.calc.tax]}` : ""} {by("income_tax")}{s.calc?.tax === "progressive" && Number(s.calc.taxable) > 0 && !s.manual.includes("income_tax") ? <small>Thu nhập tính thuế {vnd(s.calc.taxable)}</small> : null}</td><td>{vnd(0 - Number(s.income_tax))}</td></tr>
        {Number(s.deduction) ? <tr><td>Trừ khác, tạm ứng</td><td>{vnd(0 - Number(s.deduction))}</td></tr> : null}
      </tbody>
      <tbody>
        <tr className="sum net"><td>Thực nhận</td><td>{vnd(s.net)}</td></tr>
      </tbody>
      <tbody className="over">
        <tr><td>Công ty đóng thêm bảo hiểm{theirs.length ? `: ${theirs.map((l) => `${l.label} ${num(l.rate)}%`).join(", ")}` : ""} {by("employer_insurance")}</td><td>{vnd(s.employer_insurance)}</td></tr>
        {Number(s.union_fee) || s.manual.includes("union_fee") ? <tr><td>Kinh phí công đoàn công ty đóng {by("union_fee")}</td><td>{vnd(s.union_fee)}</td></tr> : null}
      </tbody>
    </table>
  );
}
