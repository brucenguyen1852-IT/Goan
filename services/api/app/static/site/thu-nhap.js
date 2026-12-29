(() => {
  const box = document.querySelector(".calc");
  const paint = () => {
    const [trips, nights, pay] = ["trips", "nights", "km"].map((n) => Number(box.querySelector(`[name=${n}]`).value));
    box.querySelector("#trips-out").textContent = `${trips} chuyến`;
    box.querySelector("#nights-out").textContent = `${nights} buổi`;
    const month = Math.round((pay * trips * nights * 52) / 12 / 10000) * 10000;
    box.querySelector("[data-i=month]").textContent = `${month.toLocaleString("vi-VN")}đ`;
    box.querySelector("[data-i=trip]").textContent = `${pay.toLocaleString("vi-VN")}đ`;
  };
  box.addEventListener("input", paint);
  paint();
})();
