"use strict";
// Old single-page addresses (#/project/x, #/post/x) still work.
const old = location.hash.match(/^#\/(project|projects|post|blog|research|changelog|roadmap)\/?([\w-]*)/);
if (old) {
  const to = { project: `projects/${old[2]}.html`, projects: "projects/index.html", post: "changelog.html", blog: "notes/index.html",
    research: "research/index.html", changelog: "changelog.html", roadmap: "projects/index.html" };
  location.replace(to[old[1]]);
}
document.getElementById("theme").onclick = () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  localStorage.setItem("theme", next);
};
// edit and manage links are for the owner; saving still needs the owner's GitHub token
if (localStorage.getItem("blog-owner") === "1" || localStorage.getItem("blog-token")) document.querySelectorAll(".owner").forEach((e) => { e.hidden = false; });
const search = document.querySelector("[data-filter]");
if (search) search.oninput = () => {
  const q = search.value.trim().toLowerCase();
  document.querySelectorAll("[data-find]").forEach((e) => { e.hidden = !e.dataset.find.toLowerCase().includes(q); });
};
// first page: one box over everything; the sections stay as they are until something is typed
const site = document.querySelector("[data-site]");
if (site) site.oninput = () => {
  const words = site.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const list = document.querySelector(".found");
  let shown = 0;
  list.querySelectorAll("[data-site-item]").forEach((e) => {
    e.hidden = !words.every((w) => e.dataset.siteItem.toLowerCase().includes(w));
    if (!e.hidden) shown += 1;
  });
  list.querySelector(".none").hidden = shown > 0;
  list.hidden = !words.length;
};
document.querySelectorAll(".map button[data-col]").forEach((button) => {
  button.onclick = () => {
    const open = button.getAttribute("aria-pressed") !== "true";
    button.setAttribute("aria-pressed", String(open));
    document.querySelectorAll(`.cell[data-col="${button.dataset.col}"]`).forEach((c) => c.classList.toggle("folded", !open));
  };
});
const flowNodes = document.querySelectorAll(".flow [data-id]");
const highlight = (id) => document.querySelectorAll(".flow svg > path").forEach((p) => {
  const mine = p.dataset.a === id || p.dataset.b === id;
  p.classList.toggle("on", Boolean(id) && mine);
  p.classList.toggle("off", Boolean(id) && !mine);
});
let picked = null, touched = false;
flowNodes.forEach((node) => {
  const id = node.dataset.id;
  node.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") highlight(id); });
  node.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") highlight(picked); });
  node.addEventListener("focus", () => highlight(id));
  node.addEventListener("pointerdown", (e) => { touched = e.pointerType !== "mouse"; });
  node.addEventListener("click", (e) => {
    if (touched && picked !== id) e.preventDefault();  // first tap: show the connections, do not leave the page
    picked = id;
    highlight(id);
  });
});
// a finger on the diagram, resting or sliding, shows the box under it at once
const under = (event) => {
  const t = event.touches[0], hit = t && document.elementFromPoint(t.clientX, t.clientY);
  const node = hit && hit.closest(".flow [data-id]");
  if (node) highlight(node.dataset.id);
};
document.querySelectorAll(".flow svg").forEach((svg) => {
  svg.addEventListener("touchstart", under, { passive: true });
  svg.addEventListener("touchmove", under, { passive: true });
});
document.addEventListener("click", (e) => {
  if (!e.target.closest(".flow [data-id]")) { picked = null; highlight(null); }
});

// GoatCounter: pages, countries and referrers for the owner's dashboard. No cookies. Not for previews or automated browsers.
if (location.hostname.endsWith("github.io") && !location.pathname.startsWith("/preview/")
    && !navigator.webdriver && !/HeadlessChrome/.test(navigator.userAgent)) {
  const counter = document.createElement("script");
  counter.async = true;
  counter.src = "https://gc.zgo.at/count.js";
  counter.dataset.goatcounter = "https://ggomuri-lab.goatcounter.com/count";
  document.head.appendChild(counter);
}

// The header shows GoatCounter's own numbers; reading them adds nothing (count.js above does the counting).
const visits = document.querySelector(".visits");
if (visits && location.hostname.endsWith("github.io")) {
  // The public counter counts whole UTC days (a day starts 09:00 in Korea) and keeps each answer for hours, per start/end pair.
  // The side of the range that does not matter moves every 10 minutes, so all visitors of those 10 minutes share one fresh answer.
  const shift = (from) => new Date(Date.parse(from) + (Math.floor(Date.now() / 600000) % 3000) * 86400000).toISOString().slice(0, 10);
  const day = new Date().toISOString().slice(0, 10);
  const count = (start, end) => fetch(`https://ggomuri-lab.goatcounter.com/counter/TOTAL.json?start=${start}&end=${end}`, { referrerPolicy: "no-referrer" })
    .then((r) => (r.ok ? r.json() : Promise.reject(r.status))).then((j) => j.count);
  Promise.all([count(day, shift("2031-01-01")), count(shift("2010-01-01"), "2040-01-01")])
    .then(([today, total]) => { visits.textContent = `오늘(9시~) ${today} / 전체 ${total}`; })
    .catch(() => {});
}

// Opened inside Telegram: without this the phone's back key closes the whole window instead of going back a page.
if (window.TelegramWebviewProxy || location.hash.includes("tgWebApp") || sessionStorage.getItem("in-telegram")) {
  sessionStorage.setItem("in-telegram", "1");  // later pages carry no sign of Telegram in their address
  const wire = () => {
    const button = window.Telegram && window.Telegram.WebApp && window.Telegram.WebApp.BackButton;
    if (!button) return;
    if (/^\/(index\.html)?$/.test(location.pathname)) { button.hide(); return; }  // first page: back closes, as before
    button.onClick(() => { if (history.length > 1) history.back(); else location.href = "/"; });
    button.show();
  };
  if (window.Telegram && window.Telegram.WebApp) wire();
  else {
    const script = document.createElement("script");
    script.src = "https://telegram.org/js/telegram-web-app.js";
    script.onload = wire;
    document.head.appendChild(script);
  }
  window.addEventListener("pageshow", (e) => { if (e.persisted) wire(); });  // restored from the back cache
}
// posts are not for copying: no selecting, copying, dragging or context menu (form fields and links keep working)
document.body.classList.add("nocopy");
["copy", "cut", "contextmenu", "dragstart", "selectstart"].forEach((type) => document.addEventListener(type, (e) => {
  const el = e.target instanceof Element ? e.target : e.target.parentElement;
  if (el && el.closest(type === "contextmenu" ? "input, textarea, a[href]" : "input, textarea")) return;
  e.preventDefault();
  e.stopPropagation();
}, true));
