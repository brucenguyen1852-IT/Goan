import { useSearchParams } from "react-router-dom";
import { useAuth } from "@/auth/useAuth";
import { Payroll } from "./payroll/Payroll";
import { People } from "./payroll/People";
import { Timesheet } from "./payroll/Timesheet";

const VIEWS = { luong: "Bảng lương", cong: "Chấm công", "ho-so": "Hồ sơ" };

export function PayrollPage() {
  const { can } = useAuth();
  const [params, setParams] = useSearchParams();
  const keys = (Object.keys(VIEWS) as (keyof typeof VIEWS)[]).filter((k) => k !== "luong" || can("company:payroll:read"));
  const view = keys.find((k) => k === params.get("xem")) ?? keys[0];
  return (
    <>
      <div className="segmented fit" role="group" aria-label="Xem">
        {keys.map((k) => <button key={k} type="button" aria-pressed={view === k} onClick={() => setParams({ xem: k })}>{VIEWS[k]}</button>)}
      </div>
      {view === "luong" ? <Payroll /> : view === "cong" ? <Timesheet /> : <People />}
    </>
  );
}
