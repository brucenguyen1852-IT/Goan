import { useState, type FormEvent } from "react";
import { useAuth } from "@/auth/useAuth";
import { Button, ErrorText } from "@goan/ui";
import { hereRoom, roomById } from "@/rooms";

export function LoginPage() {
  const { login } = useAuth();
  const room = roomById(hereRoom());
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totp, setTotp] = useState("");
  const [remember, setRemember] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(email, password, totp, remember);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Đăng nhập thất bại");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login">
      <div className="login-side">
        <img className="word" src="/wordmark-white.png" alt="GoAn" />
        <div>
          <img className="big" src={`/rooms/${room?.id ?? "dieuhanh"}.webp`} alt="" />
          <h2>{room ? room.name : "Cả công ty ở một nơi"}</h2>
          <p>{room ? room.note : "Mỗi phòng một giao diện, chung một lần đăng nhập."}</p>
        </div>
        <small>Chỉ dành cho nhân sự nội bộ GoAn. Mọi thao tác đều được ghi nhật ký kèm tên người thực hiện.</small>
      </div>
      <div className="login-form">
      <form className="login-box" onSubmit={submit}>
        <h1>Đăng nhập</h1>
        <p className="muted" style={{ margin: 0 }}>Dùng email công ty và mã từ ứng dụng xác thực.</p>

        <label>
          Email công ty
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="username"
            required
          />
        </label>
        <label>
          Mật khẩu
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
            required
          />
        </label>
        <label>
          Mã xác thực hai lớp
          <input
            value={totp}
            onChange={(e) => setTotp(e.target.value.replace(/\D/g, "").slice(0, 6))}
            inputMode="numeric"
            placeholder="6 chữ số"
            autoComplete="one-time-code"
            required
          />
        </label>

        <label className="inline">
          <input
            type="checkbox"
            checked={remember}
            onChange={(e) => setRemember(e.target.checked)}
          />
          Nhớ máy này 30 ngày
        </label>

        <ErrorText>{error}</ErrorText>
        <Button type="submit" kind="primary" disabled={busy}>
          {busy ? "Đang kiểm tra…" : "Đăng nhập"}
        </Button>
        <p className="hint">
          Sai 5 lần liên tiếp thì tài khoản bị khoá 15 phút. Nhớ máy chỉ bỏ qua bước nhập mã, mật khẩu vẫn phải gõ mỗi lần.
        </p>
      </form>
      </div>
    </div>
  );
}
