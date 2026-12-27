import { Component, type ReactNode } from "react";

/** Một trang lỗi lúc vẽ không được làm trắng cả Console: người trực còn SOS và ticket phải xem. */
export class CrashBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <main role="alert" style={{ maxWidth: 480, margin: "15vh auto", padding: 24 }}>
        <h1>Trang này vừa gặp lỗi</h1>
        <p>Dữ liệu trên máy chủ không bị ảnh hưởng. Tải lại trang, nếu vẫn lỗi thì mở mục khác từ trang đầu.</p>
        <p>
          <button type="button" onClick={() => window.location.reload()}>Tải lại trang</button>{" "}
          <a href="/">Về trang đầu</a>
        </p>
      </main>
    );
  }
}
