// Records that Call or WhatsApp was opened. The link itself works without this script.
document.addEventListener("click", (event) => {
  const link = event.target.closest("a[data-record]");
  if (!link) return;
  const token = document.querySelector('meta[name="csrf-token"]')?.content || "";
  fetch(link.dataset.record, { method: "POST", headers: { "X-CSRFToken": token }, keepalive: true })
    .catch(() => {});
});
document.addEventListener("submit", (event) => {
  const msg = event.target.dataset.confirm;
  if (msg && !window.confirm(msg)) event.preventDefault();
});
document.addEventListener("click", (event) => {
  if (event.target.closest("[data-print]")) window.print();
});
