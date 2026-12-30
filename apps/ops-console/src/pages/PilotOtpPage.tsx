import { useCallback, useEffect, useState } from "react";
import { api } from "@/api/client";
import { Head } from "@/components/Head";
import { Card, Empty, ErrorText, Table } from "@goan/ui";

interface Item { phone: string; code: string; issued_at: string; seconds_left: number }

export function PilotOtpPage() {
  const [data, setData] = useState<{ enabled: boolean; items: Item[] } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await api.get<{ enabled: boolean; items: Item[] }>("/ops/pilot/otps"));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);
  useEffect(() => {
    void load();
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, [load]);

  return (
    <>
      <Head note={data?.enabled ? (data.items.length ? `${data.items.length} người đang chờ mã` : "Không có ai đang chờ mã") : ""} />
      <ErrorText>{error}</ErrorText>
      <Card title="Mã đang chờ người dùng nhập">
        {!data ? (
          <Empty>Đang tải…</Empty>
        ) : !data.enabled ? (
          <Empty>Máy chủ đã tự gửi mã cho khách. Trang này không còn dùng nữa.</Empty>
        ) : !data.items.length ? (
          <Empty>Chưa có ai đang chờ mã. Khi tài xế hoặc khách bấm “Gửi mã”, mã sẽ hiện ở đây trong vài giây.</Empty>
        ) : (
          <Table head={["Số điện thoại", "Mã", "Còn hiệu lực"]}>
            {data.items.map((i) => (
              <tr key={i.phone}>
                <td className="mono nowrap">{i.phone}</td>
                <td><span className="otp-code">{i.code}</span></td>
                <td>{Math.floor(i.seconds_left / 60)} phút {i.seconds_left % 60} giây</td>
              </tr>
            ))}
          </Table>
        )}
        <p className="foot">Chỉ đọc mã cho đúng chủ số: gọi lại vào số đó rồi mới đọc. Mã đã dùng hoặc hết hạn tự biến mất.</p>
      </Card>
    </>
  );
}
