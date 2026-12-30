export const IN: Record<string, string> = { other_income: "Thu khác", capital: "Vốn góp, tiền vay" };
export const OUT: Record<string, string> = {
  tech: "Máy chủ, tin nhắn, phần mềm",
  office: "Văn phòng, điện thoại",
  marketing: "Quảng cáo, in ấn",
  legal: "Luật sư, kế toán thuê ngoài",
  insurance: "Bảo hiểm xe và chuyến",
  incident: "Đền bù sự cố",
  payroll_tax: "Bảo hiểm xã hội và thuế của lương",
  tax: "Thuế, phí nộp nhà nước",
  loan_repay: "Trả vốn, trả nợ gốc",
  other_expense: "Chi khác",
};
export const LABEL: Record<string, string> = { ...IN, ...OUT, salary: "Lương thực trả" };
