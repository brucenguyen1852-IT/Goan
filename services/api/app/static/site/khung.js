(() => {
  const menu = document.querySelector(".top details");
  const drops = [...document.querySelectorAll(".top .drop")];
  document.addEventListener("click", (e) => {
    if (menu.open && (!menu.contains(e.target) || e.target.closest("a"))) menu.open = false;
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (menu.open) {
      menu.open = false;
      menu.querySelector("summary").focus();
    }
    drops.forEach((drop) => drop.classList.add("shut"));
  });
  drops.forEach((drop) => {
    const open = () => drop.classList.remove("shut");
    drop.addEventListener("pointerenter", open);
    drop.addEventListener("focusin", (e) => drop.contains(e.relatedTarget) || open());
    drop.querySelector("button").addEventListener("click", open);
  });

  const bar = (title, body, href) => {
    const box = document.createElement(href ? "a" : "div");
    box.className = "tin";
    if (href) box.href = href;
    const main = document.createElement("b");
    main.textContent = title;
    box.append(main);
    if (body) {
      const more = document.createElement("span");
      more.textContent = body;
      box.append(more);
    }
    document.querySelector(".top").before(box);
  };
  const query = new URLSearchParams(location.search);
  const code = query.get("ma");
  if (code && /^[^\s<>]{3,32}$/.test(code)) bar(`Mã voucher: ${code.toUpperCase()}`, "Nhập mã này khi đặt chuyến trong app GoAn.");

  let from = query.get("l") || "";
  try {
    if (/^[0-9a-f]{8}$/.test(from)) sessionStorage.setItem("goan-link", from);
    from = sessionStorage.getItem("goan-link") || "";
  } catch {
    from = /^[0-9a-f]{8}$/.test(from) ? from : "";
  }
  if (from) document.querySelectorAll('a[href^="/t/a/"]').forEach((a) => (a.search = `?l=${from}`));

  const names = { facebook: "Facebook", google: "Google", tiktok: "TikTok" };
  fetch("/api/v1/public/site/links")
    .then((r) => (r.ok ? r.json() : []))
    .then((links) => {
      const at = document.querySelector(".foot .about");
      links.forEach((l) => {
        const a = document.createElement("a");
        a.href = l.url;
        a.rel = "me noopener";
        a.textContent = `GoAn trên ${names[l.key]}`;
        at.append(a);
      });
    })
    .catch(() => undefined);

  fetch("/api/v1/public/site/notice")
    .then((r) => (r.ok ? r.json() : null))
    .then((n) => n && bar(n.title, n.body, n.page))
    .catch(() => undefined);
})();
