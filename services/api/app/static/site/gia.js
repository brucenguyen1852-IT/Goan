(() => {
  const box = document.querySelector(".book");
  if (!box) return;
  const $ = (name) => box.querySelector(`[data-i=${name}]`);
  const form = box.querySelector("form");
  const vnd = (value) => `${Math.round(Number(value)).toLocaleString("vi-VN")}đ`;
  const km = (value) => Number(value).toLocaleString("vi-VN", { maximumFractionDigits: 1 });
  const picked = { from: null, to: null };
  const finding = { from: null, to: null };
  const token = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
  let errand = box.dataset.kind === "errand";
  let turn = 0;
  let wanted = false;
  const go = form.querySelector("button");

  const say = (text, bad) => {
    $("say").textContent = text;
    $("say").className = bad ? "say bad" : "say";
  };
  const reset = () => {
    turn += 1;
    wanted = false;
    go.disabled = false;
    $("price").hidden = true;
    say("");
    view?.route([]);
  };

  let view = null;
  let opening = null;
  let broken = false;
  let tries = 0;
  const HINTS = {
    exact: "Kéo ghim nếu chưa đúng cửa.",
    near: "Vị trí gần đúng. Kéo ghim tới đúng cửa.",
    street: "Mới tìm được tên đường. Kéo ghim tới đúng chỗ.",
  };
  const hint = () => {
    const spots = Object.values(picked).filter((p) => p && !p.moved);
    const worst = ["street", "near", "exact"].find((l) => spots.some((p) => p.level === l));
    $("hint").textContent = worst ? HINTS[worst] : "Đã đặt ghim theo chỗ bạn chọn.";
  };
  const move = (key, at) => {
    const again = wanted;
    picked[key] = { ...picked[key], ...at, moved: true };
    reset();
    hint();
    if (again) form.requestSubmit();
  };
  const fail = () => {
    broken = true;
    view = null;
    $("map").hidden = true;
  };
  const locate = async (key) => {
    if (broken) return;
    hint();
    $("map").hidden = false;
    opening ??= import(`${box.dataset.map}${tries ? `&lan=${tries}` : ""}`).then((m) =>
      m.openMap($("canvas"), { lib: box.dataset.lib, worker: box.dataset.worker, key: box.dataset.key, style: box.dataset.style, onMove: move, onFail: fail }),
    );
    try {
      const opened = await opening;
      if (broken) return;
      view = opened;
      view.put(key, picked[key]);
    } catch {
      opening = null;
      tries += 1;
      $("map").hidden = true;
    }
  };

  const DAY = 86400000;
  const HALF = 1800000;
  const VN = 7 * 3600000;
  const slots = () => {
    const now = Date.now();
    const midnight = Math.floor((now + VN) / DAY) * DAY - VN;
    const [open, close] = [Number(box.dataset.open), Number(box.dataset.close)];
    const hour = (now - midnight) / 3600000;
    const canNow = !errand || (hour >= open && hour < close);
    const select = $("when");
    const keep = select.value;
    select.replaceChildren();
    if (canNow) select.append(new Option("Đi ngay", ""));
    ["Hôm nay", "Ngày mai"].forEach((name, day) => {
      const group = document.createElement("optgroup");
      group.label = name;
      for (let i = 0; i < 48; i += 1) {
        const at = midnight + day * DAY + i * HALF;
        if (at < now + HALF || (errand && (i / 2 < open || i / 2 >= close))) continue;
        const clock = `${String(Math.floor(i / 2)).padStart(2, "0")}:${i % 2 ? "30" : "00"}`;
        group.append(new Option(`${clock} ${name.toLowerCase()}`, new Date(at).toISOString()));
      }
      if (group.children.length) select.append(group);
    });
    if ([...select.options].some((o) => o.value === keep)) select.value = keep;
  };

  const combo = (key) => {
    const input = $(key);
    const list = $(`${key}-list`);
    const items = list.querySelector("ul");
    const note = list.querySelector("p");
    let found = [];
    let at = -1;
    let timer = 0;
    let ask = 0;
    let session = "";
    const show = (open) => {
      list.hidden = !open;
      input.setAttribute("aria-expanded", String(open));
      if (!open) input.removeAttribute("aria-activedescendant");
    };
    const mark = (next) => {
      at = next;
      [...items.children].forEach((li, i) => li.setAttribute("aria-selected", String(i === at)));
      if (at >= 0) {
        input.setAttribute("aria-activedescendant", items.children[at].id);
        items.children[at].scrollIntoView({ block: "nearest" });
      }
    };
    const drop = () => {
      ask += 1;
      clearTimeout(timer);
      found = [];
    };
    const choose = async (place) => {
      drop();
      input.value = [place.name, place.address].filter(Boolean).join(", ");
      show(false);
      reset();
      let spot = place;
      if (place.place_id) {
        const params = new URLSearchParams({ place_id: place.place_id, session, name: place.name });
        session = "";
        say("Đang lấy vị trí…");
        const job = fetch(`/api/v1/public/site/places/spot?${params}`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
        finding[key] = job;
        const found = await job;
        if (finding[key] !== job) return;
        finding[key] = null;
        if (!found) return say("Chưa lấy được vị trí này. Chọn lại địa chỉ.", true);
        spot = { ...place, ...found };
        input.value = [spot.name, spot.address].filter(Boolean).join(", ");
        say("");
      }
      picked[key] = spot;
      locate(key);
    };
    const search = async () => {
      const mine = (ask += 1);
      const q = input.value.trim();
      if (q.length < 2) return show(false);
      session ||= token();
      try {
        const r = await fetch(`/api/v1/public/site/places?${new URLSearchParams({ q, session })}`);
        if (!r.ok) throw new Error();
        found = await r.json();
      } catch {
        if (mine === ask) {
          show(false);
          say("Chưa tìm được địa chỉ. Kiểm tra mạng rồi gõ lại.", true);
        }
        return;
      }
      if (mine !== ask || document.activeElement !== input) return;
      items.replaceChildren(
        ...found.map((place, i) => {
          const li = document.createElement("li");
          const name = document.createElement("b");
          const where = document.createElement("span");
          li.id = `${key}-${i}`;
          li.setAttribute("role", "option");
          name.textContent = place.name;
          where.textContent = place.address;
          li.append(name, where);
          li.addEventListener("pointerdown", (e) => e.preventDefault());
          li.addEventListener("click", () => choose(place));
          return li;
        }),
      );
      note.textContent = found.length
        ? found.some((p) => p.place_id) ? "Địa chỉ từ Google" : "Địa chỉ © OpenStreetMap, Overture Maps"
        : "Không tìm thấy. Chọn tên đường gần đó rồi kéo ghim trên bản đồ.";
      mark(-1);
      show(true);
      const narrow = innerWidth <= 860;
      (narrow ? input.parentElement : list).scrollIntoView({ block: narrow ? "start" : "nearest" });
    };
    input.addEventListener("input", () => {
      picked[key] = null;
      finding[key] = null;
      reset();
      view?.put(key, null);
      if (!picked.from && !picked.to) $("map").hidden = true;
      drop();
      mark(-1);
      timer = setTimeout(search, 220);
    });
    input.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        drop();
        show(false);
      }
      if (list.hidden || !found.length) return;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        const step = e.key === "ArrowDown" ? 1 : -1;
        mark((at + step + found.length) % found.length);
      }
      if (e.key === "Enter") {
        e.preventDefault();
        choose(found[Math.max(at, 0)]);
      }
    });
    input.addEventListener("blur", () => {
      show(false);
      drop();
    });
    input.addEventListener("focus", () => {
      if (!picked[key] && !finding[key] && input.value.trim().length > 1) search();
    });
  };
  combo("from");
  combo("to");

  const paint = () => {
    box.querySelectorAll(".kind button").forEach((b) => b.setAttribute("aria-pressed", String((b.value === "errand") === errand)));
    $("from-label").textContent = errand ? "Lấy và trả xe ở đâu" : "Đón ở đâu";
    $("to-label").textContent = errand ? "Đưa xe tới đâu" : "Về đâu";
    $("to").placeholder = errand ? "Gara, trạm đăng kiểm, chỗ rửa xe" : "Địa chỉ nhà bạn";
    slots();
  };
  box.querySelectorAll(".kind button").forEach((b) =>
    b.addEventListener("click", () => {
      errand = b.value === "errand";
      reset();
      paint();
    }),
  );
  $("when").addEventListener("change", reset);
  $("when").addEventListener("focus", slots);
  paint();
  if (box.dataset.later) {
    const later = [...$("when").options].filter((o) => o.value);
    $("when").value = (later.find((o) => o.text >= "21:00") || later[0]).value;
  }

  const lines = (r) => {
    const b = r.breakdown;
    const lowest = Number(b.final_fare) - Number(b.rounding) - Number(b.subtotal);
    const rows = errand
      ? [[`Trọn gói ${km(r.included_km)} km cả đi và về`, b.base_fee], ["Quãng đường thêm", b.distance_fee]]
      : [["Cước mở", b.base_fee], [`Quãng đường ${km(r.distance_km)} km`, b.distance_fee], [`Thời gian ${r.duration_minutes} phút`, b.time_fee]];
    return [...rows, ["Bù cho đủ giá tối thiểu", lowest], ["Làm tròn", b.rounding]].filter(([, v]) => Math.round(Number(v)) !== 0);
  };
  const BANDS = {
    normal: "Giá ban ngày.",
    night: "Giá ban đêm, từ 21 giờ tới 6 giờ.",
    peak: "Đang là giờ cao điểm hoặc ngày lễ.",
  };

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    await Promise.all([finding.from, finding.to]);
    const missing = ["from", "to"].find((key) => !picked[key]);
    if (missing) {
      say("Chọn một địa chỉ trong danh sách gợi ý.", true);
      return $(missing).focus();
    }
    if (picked.from.lat === picked.to.lat && picked.from.lng === picked.to.lng) return say("Hai địa chỉ đang trùng nhau. Chọn lại một trong hai.", true);
    const slot = $("when").value;
    slots();
    if ($("when").value !== slot) {
      reset();
      say("Giờ vừa chọn đã qua. Xem lại giờ rồi bấm Xem giá.", true);
      return $("when").focus();
    }
    reset();
    const mine = turn;
    const point = ({ lat, lng }) => ({ lat, lng });
    wanted = true;
    go.disabled = true;
    say("Đang tính giá…");
    try {
      const body = { pickup: point(picked.from), [errand ? "stop" : "dropoff"]: point(picked.to) };
      if ($("when").value) body.requested_at = $("when").value;
      const r = await fetch(`/api/v1/rider/pricing/${errand ? "errand-estimate" : "estimate"}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (r.status === 429) throw new Error("Bạn xem giá nhiều lần liên tiếp. Đợi một phút rồi thử lại.");
      const quote = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error((r.status === 400 && quote.error && quote.error.message) || "Chưa tính được giá. Thử lại sau ít phút.");
      if (mine !== turn) return;
      say("");
      $("sum").textContent = vnd(quote.breakdown.final_fare);
      $("trip").textContent = `${errand ? "Cả đi và về " : ""}${km(quote.distance_km)} km, khoảng ${quote.duration_minutes} phút`;
      $("lines").replaceChildren(
        ...lines(quote).flatMap(([name, value]) => {
          const dt = document.createElement("dt");
          const dd = document.createElement("dd");
          dt.textContent = name;
          dd.textContent = vnd(value);
          return [dt, dd];
        }),
      );
      $("band").textContent = errand ? box.dataset.errandNote : `${BANDS[quote.time_band] || ""} ${box.dataset.rideNote}`.trim();
      view?.route((quote.route_polyline || "").split(";").map((p) => p.split(",").map(Number).reverse()).filter((p) => p.length === 2 && p.every(Number.isFinite)));
      $("price").hidden = false;
      $("price").scrollIntoView({ block: "nearest" });
    } catch (x) {
      if (mine === turn) say(x instanceof TypeError ? "Mất kết nối. Kiểm tra mạng rồi bấm lại." : x.message, true);
    } finally {
      if (mine === turn) go.disabled = false;
    }
  });
})();
