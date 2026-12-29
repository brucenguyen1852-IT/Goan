(() => {
  const form = document.querySelector("#dang-ky form");
  if (!form) return;
  const say = form.querySelector(".say");
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const go = form.querySelector("button");
    go.disabled = true;
    say.className = "say full";
    say.textContent = "Đang gửi…";
    try {
      const r = await fetch("/api/v1/public/site/partner-lead", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.fromEntries(new FormData(form))),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error((j.error && j.error.message) || "Chưa gửi được. Kiểm tra lại thông tin.");
      form.replaceChildren(say);
      say.textContent = "Đã nhận thông tin. GoAn sẽ gọi cho bạn để hẹn đưa mã.";
      say.tabIndex = -1;
      say.focus();
    } catch (x) {
      say.className = "say bad full";
      say.textContent = x instanceof TypeError ? "Mất kết nối. Kiểm tra mạng rồi gửi lại." : x.message;
      go.disabled = false;
    }
  });
})();
