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
})();
