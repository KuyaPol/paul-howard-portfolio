/* Interaction-only layer over the existing WebGL instances / static SVG nodes.
   Project nodes are real links: click, tap, or Enter opens immediately.
   Hover / focus preview is an optional enhancement, never a gate.
   On narrow screens the same five links dock in document flow below the hero copy
   so every node is labelled and discoverable without covering CTA controls. */
const hero = document.querySelector("#scene-hero");
if (hero) init().catch((error) => console.warn("Project previews unavailable:", error));

async function init() {
  const response = await fetch(new URL("../beyond-the-portfolio/", import.meta.url));
  if (!response.ok) throw new Error(`Project data: ${response.status}`);
  const source = new DOMParser().parseFromString(await response.text(), "text/html");
  const records = [...source.querySelectorAll("[data-network-node][data-destination]")];
  // Café Common Ground is foregrounded as the flagship using the existing
  // Project Network record as the single source of truth for destination copy.
  const technologies = {
    cafe: "Astro · React · Separate CCG codebase",
    browser: "JavaScript · Manifest V3 · Chrome APIs",
    voice: "Python · Local prototype",
    experiments: "Three.js · JavaScript · Canvas",
    serein: "Python · SQLite · Local-first"
  };
  const previews = {
    cafe: new URL("../assets/cafe.jpg", import.meta.url).href,
    browser: new URL("../assets/projects/browser-page.jpg", import.meta.url).href,
    voice: new URL("../assets/projects/voice-page.jpg", import.meta.url).href,
    experiments: new URL("../assets/projects/experiments-page.jpg", import.meta.url).href,
    serein: new URL("../assets/projects/serein-page.jpg", import.meta.url).href
  };
  const accents = { cafe: "#c7f36b", serein: "#22D3EE", experiments: "#A78BFA", browser: "#38BDF8", voice: "#C4F25A" };
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const layer = document.createElement("nav");
  layer.className = "project-orbs";
  layer.setAttribute("aria-label", "Featured projects on the Signal Sphere");
  const preview = document.createElement("aside");
  preview.className = "orb-preview";
  preview.id = "orb-preview";
  preview.setAttribute("aria-hidden", "true");
  preview.innerHTML = '<img alt=""><p class="orb-preview__caption">PROJECT PAGE CAPTURE</p><strong></strong><p class="orb-preview__tech"></p><p class="orb-preview__status"></p><p class="orb-preview__hint"></p>';
  document.body.append(layer, preview);
  let active = null, mode = "", navigating = false, overlay = false;
  let pointer = null, down = null, cancelled = false;
  const entries = records
    .map((record) => ({
      nodeId: record.dataset.nodeId,
      title: record.dataset.previewTitle,
      status: record.dataset.previewMeta,
      destination: new URL(record.dataset.destination, response.url).href
    }))
    .sort((a, b) => (a.nodeId === "cafe" ? -1 : b.nodeId === "cafe" ? 1 : 0));
  const links = entries.map((entry) => {
    const link = document.createElement("a");
    link.className = entry.nodeId === "cafe" ? "project-orb project-orb--flagship" : "project-orb";
    link.href = entry.destination;
    link.dataset.project = entry.nodeId;
    link.dataset.title = entry.title;
    link.dataset.status = entry.status;
    link.style.setProperty("--project-accent", accents[entry.nodeId]);
    link.setAttribute("aria-label", `${entry.title}. Open project page.`);
    link.setAttribute("data-page-fade", "");
    const thumb = document.createElement("img");
    thumb.className = "project-orb__thumb";
    thumb.src = previews[entry.nodeId] || "";
    thumb.alt = "";
    thumb.loading = "lazy";
    const meta = document.createElement("span");
    meta.className = "project-orb__meta";
    const title = document.createElement("span");
    title.className = "project-orb__title";
    title.textContent = entry.title;
    const status = document.createElement("span");
    status.className = "project-orb__status";
    status.textContent = entry.status;
    meta.append(title, status);
    link.append(thumb, meta);
    layer.append(link);
    return link;
  });

  const docked = () => layer.classList.contains("is-docked");
  const dockHost = hero.querySelector(".scene__inner");

  function notify(isActive) {
    window.dispatchEvent(new CustomEvent("prototype:hero-project-hover", {
      detail: { active: isActive, project: isActive ? active?.dataset.project || null : null, accent: isActive ? accents[active?.dataset.project] : null }
    }));
  }
  function dismiss() {
    const wasActive = Boolean(active);
    active?.removeAttribute("aria-describedby");
    active = null;
    mode = "";
    preview.classList.remove("is-visible");
    preview.style.removeProperty("--project-accent");
    preview.setAttribute("aria-hidden", "true");
    if (wasActive) notify(false);
  }
  function enabled() {
    return !overlay && !document.hidden && !document.querySelector("dialog[open]") &&
      (!document.documentElement.classList.contains("has-scenes") || hero.classList.contains("is-active"));
  }
  function place(x, y) {
    const width = preview.offsetWidth, height = preview.offsetHeight;
    const left = x + 22 + width <= innerWidth - 12 ? x + 22 : x - width - 22;
    preview.style.left = `${Math.max(12, Math.min(left, innerWidth - width - 12))}px`;
    preview.style.top = `${Math.max(12, Math.min(y - 24, innerHeight - height - 12))}px`;
  }
  function show(link, nextMode, x, y) {
    if (!enabled() || navigating || docked()) return;
    if (active === link && mode === nextMode) {
      place(x, y);
      return;
    }
    dismiss();
    active = link;
    mode = nextMode;
    preview.style.setProperty("--project-accent", accents[link.dataset.project]);
    link.style.setProperty("--project-accent", accents[link.dataset.project]);
    link.setAttribute("aria-describedby", preview.id);
    notify(true);
    const image = preview.querySelector("img");
    image.src = previews[link.dataset.project] || "";
    image.alt = `${link.dataset.title} project documentation page`;
    preview.querySelector("strong").textContent = link.dataset.title;
    preview.querySelector(".orb-preview__tech").textContent = technologies[link.dataset.project];
    preview.querySelector(".orb-preview__status").textContent = link.dataset.status;
    preview.querySelector(".orb-preview__hint").textContent = "Click, tap, or press Enter to open · Hover or focus to preview";
    preview.setAttribute("aria-hidden", "false");
    void preview.offsetWidth;
    preview.classList.add("is-visible");
    preview.dataset.mode = nextMode;
    place(x, y);
  }
  function hit(x, y) {
    if (docked()) return null;
    return document.elementFromPoint(x, y)?.closest(".project-orb") || null;
  }
  function checkHover() {
    if (docked() || !pointer || down || cancelled || !enabled()) return;
    const link = hit(pointer.x, pointer.y);
    if (link) show(link, "hover", pointer.x, pointer.y);
    else if (mode === "hover") dismiss();
  }
  function position(points) {
    layer.hidden = !enabled();
    if (docked()) return;
    const safe = document.querySelector(".hero-copy")?.getBoundingClientRect();
    const pad = 10;
    links.forEach((link, i) => {
      const p = points[i];
      if (!p) return;
      link.style.left = `${p.x}px`;
      link.style.top = `${p.y}px`;
      const blocked = safe && p.visible && p.x >= safe.left - pad && p.x <= safe.right + pad && p.y >= safe.top - pad && p.y <= safe.bottom + pad;
      link.hidden = !p.visible || blocked;
      link.style.pointerEvents = link.hidden ? "none" : "";
      if (blocked && active === link) dismiss();
    });
    checkHover();
    if (active && mode === "keyboard") {
      const r = active.getBoundingClientRect();
      place(r.right, r.top);
    }
  }
  // Exact existing SVG node centres; flagship is the prominent upper-right lime node.
  const FALLBACK_NODES = [[505.6,212.9],[447.7,160.5],[520.4,273.5],[430.8,364.4],[231.7,353]]
    .map(([a, b]) => [a / 640, b / 640]);
  function fallback() {
    if (docked()) { layer.hidden = !enabled(); return; }
    if (document.documentElement.classList.contains("has-webgl")) return;
    const box = document.querySelector('[data-fallback="hero"]').getBoundingClientRect();
    const safe = document.querySelector(".hero-copy")?.getBoundingClientRect();
    const pad = 10;
    const minX = FALLBACK_NODES.reduce((m, [a]) => Math.min(m, a), 1);
    const maxX = FALLBACK_NODES.reduce((m, [a]) => Math.max(m, a), 0);
    const minY = FALLBACK_NODES.reduce((m, [, b]) => Math.min(m, b), 1);
    const maxY = FALLBACK_NODES.reduce((m, [, b]) => Math.max(m, b), 0);
    const medium = innerWidth <= 1000;
    const base = Math.min(innerWidth * (medium ? .84 : .58), medium ? 620 : 760);
    let chosen = null;
    for (const size of [base, base * .82, base * .68, base * .56, 380]) {
      if (size < 340) continue;
      const w = (maxX - minX) * size, h = (maxY - minY) * size;
      const anchors = [
        [box.left + (box.width - size) * (medium ? .70 : .75), box.top + (box.height - size) * (medium ? .68 : .54)],
        [safe ? safe.right + pad + 18 : innerWidth - w - 24, (innerHeight - h) / 2 - minY * size],
        [(innerWidth - w) / 2 - minX * size, safe ? safe.bottom + pad + 18 : innerHeight - h - 24],
        [(innerWidth - w) / 2 - minX * size, Math.max(72, (safe ? safe.top : innerHeight / 2) - pad - 18) - maxY * size]
      ];
      for (const [x, y] of anchors) {
        const points = FALLBACK_NODES.map(([a, b]) => ({ x: x + a * size, y: y + b * size, visible: true }));
        const inside = points.every((p) => p.x >= 28 && p.x <= innerWidth - 28 && p.y >= 72 && p.y <= innerHeight - 28);
        const clear = !safe || points.every((p) =>
          p.x < safe.left - pad || p.x > safe.right + pad || p.y < safe.top - pad || p.y > safe.bottom + pad);
        const separated = points.every((p, i) => points.every((q, j) =>
          i === j || Math.hypot(p.x - q.x, p.y - q.y) >= 44));
        if (inside && clear && separated) { chosen = points; break; }
      }
      if (chosen) break;
    }
    if (!chosen) { syncMode(true); return; }
    position(chosen);
  }
  function syncMode(forceDock = false) {
    const useDock = forceDock || innerWidth <= 760;
    if (useDock === docked()) return;
    if (useDock) {
      layer.classList.add("is-docked");
      dockHost?.append(layer);
      links.forEach((link) => {
        link.style.removeProperty("left");
        link.style.removeProperty("top");
        link.style.removeProperty("pointer-events");
        link.hidden = false;
        link.style.removeProperty("--project-accent");
      });
      dismiss();
      layer.hidden = !enabled();
    } else {
      layer.classList.remove("is-docked");
      document.body.append(layer);
    }
    // Let the scene controller recompute overflow/scrollability after the move.
    window.dispatchEvent(new Event("resize"));
  }
  links.forEach((link) => {
    link.addEventListener("focus", () => {
      if (down || docked()) return;
      cancelled = false;
      pointer = null;
      const r = link.getBoundingClientRect();
      show(link, "keyboard", r.right, r.top);
    });
    link.addEventListener("blur", () => { if (mode === "keyboard") dismiss(); });
    link.addEventListener("click", (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) { dismiss(); return; }
      if (navigating) { event.preventDefault(); return; }
      if ((cancelled && event.detail !== 0) || !enabled()) {
        event.preventDefault();
        return;
      }
      dismiss();
      navigating = true;
    });
  });
  window.addEventListener("pointermove", (event) => {
    if (down && Math.hypot(event.clientX - down.x, event.clientY - down.y) > 8) {
      cancelled = true;
      dismiss();
    }
    if (event.pointerType !== "mouse") return;
    pointer = { x: event.clientX, y: event.clientY };
    if (!down) cancelled = false;
    checkHover();
  }, { passive: true });
  window.addEventListener("pointerdown", (event) => {
    down = { x: event.clientX, y: event.clientY, link: hit(event.clientX, event.clientY) };
    cancelled = false;
    if (!down.link) dismiss();
  }, { passive: true });
  window.addEventListener("pointerup", (event) => {
    const start = down;
    down = null;
    if (event.pointerType === "mouse" || !start?.link || cancelled) return;
    if (hit(event.clientX, event.clientY) !== start.link) return;
    // The native click opens the project immediately on tap.
    dismiss();
  }, { passive: true });
  const cancel = () => { down = null; pointer = null; cancelled = true; dismiss(); };
  window.addEventListener("pointercancel", cancel);
  document.addEventListener("pointerleave", (event) => {
    if (event.pointerType === "mouse") cancel();
  });
  window.addEventListener("blur", cancel);
  window.addEventListener("pagehide", cancel);
  document.addEventListener("visibilitychange", cancel);
  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape") { cancel(); return; }
    if (event.target.closest?.(".project-orb") && ["ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp"].includes(event.key)) {
      event.preventDefault();
      event.stopImmediatePropagation();
      const step = ["ArrowRight", "ArrowDown"].includes(event.key) ? 1 : -1;
      links[(links.indexOf(event.target) + step + links.length) % links.length].focus();
    }
  }, true);
  window.addEventListener("prototype:hero-orbs", (event) => position(event.detail));
  window.addEventListener("prototype:overlay", (event) => {
    overlay = Boolean(event.detail?.active);
    cancel();
    layer.hidden = !enabled();
  });
  new MutationObserver(() => {
    layer.hidden = !enabled();
    if (!enabled()) cancel();
    syncMode();
    fallback();
  }).observe(hero, { attributes: true, attributeFilter: ["class"] });
  window.addEventListener("resize", () => { cancel(); syncMode(); fallback(); });
  window.addEventListener("pageshow", () => { navigating = false; cancel(); fallback(); });
  reduced.addEventListener("change", cancel);
  syncMode();
  fallback();
}
