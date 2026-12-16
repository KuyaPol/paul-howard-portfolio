/* Interaction-only layer over the existing WebGL instances / static SVG nodes. */
const hero = document.querySelector("#scene-hero");
if (hero) init().catch((error) => console.warn("Project previews unavailable:", error));

async function init() {
  const response = await fetch(new URL("../beyond-the-portfolio/", import.meta.url));
  if (!response.ok) throw new Error(`Project data: ${response.status}`);
  const source = new DOMParser().parseFromString(await response.text(), "text/html");
  const records = [...source.querySelectorAll("[data-network-node][data-destination]")];
  const technologies = {
    browser: "JavaScript · Manifest V3 · Chrome APIs",
    voice: "Python · Concept",
    experiments: "Three.js · JavaScript · Canvas",
    serein: "Python · SQLite · Local-first"
  };
  const accents = { serein: "#22D3EE", experiments: "#A78BFA", browser: "#38BDF8", voice: "#C4F25A" };
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const layer = document.createElement("nav");
  layer.className = "project-orbs";
  layer.setAttribute("aria-label", "Globe projects");
  const preview = document.createElement("aside");
  preview.className = "orb-preview";
  preview.id = "orb-preview";
  preview.setAttribute("aria-hidden", "true");
  preview.innerHTML = '<img alt=""><p class="orb-preview__caption">PROJECT PAGE CAPTURE</p><strong></strong><p class="orb-preview__tech"></p><p class="orb-preview__status"></p><p class="orb-preview__hint"></p><span class="orb-preview__progress" aria-hidden="true"><i></i></span>';
  document.body.append(layer, preview);
  let active = null, mode = "", timer = 0, navigating = false, activating = false, overlay = false;
  let pointer = null, down = null, cancelled = false;
  const links = records.map((record) => {
    const link = document.createElement("a");
    link.className = "project-orb";
    link.href = new URL(record.dataset.destination, response.url).href;
    link.dataset.project = record.dataset.nodeId;
    link.dataset.title = record.dataset.previewTitle;
    link.dataset.status = record.dataset.previewMeta;
    link.setAttribute("aria-label", `${record.dataset.previewTitle}. Preview on focus; Enter to open.`);
    link.setAttribute("data-page-fade", "");
    layer.append(link);
    return link;
  });

  function notify(isActive) {
    window.dispatchEvent(new CustomEvent("prototype:hero-project-hover", {
      detail: { active: isActive, project: isActive ? active?.dataset.project || null : null, accent: isActive ? accents[active?.dataset.project] : null }
    }));
  }
  function dismiss() {
    const wasActive = Boolean(active);
    clearTimeout(timer);
    active?.removeAttribute("aria-describedby");
    active = null;
    mode = "";
    preview.classList.remove("is-visible", "is-dwelling");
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
  function open(link) {
    if (navigating || !enabled()) return;
    dismiss();
    navigating = true;
    // Native anchor activation reuses site-fade.js and preserves real URLs.
    activating = true;
    link.click();
    activating = false;
  }
  function show(link, nextMode, x, y) {
    if (!enabled() || navigating) return;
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
    image.src = new URL(`../assets/projects/${link.dataset.project}-page.jpg`, import.meta.url);
    image.alt = `${link.dataset.title} project documentation page`;
    preview.querySelector("strong").textContent = link.dataset.title;
    preview.querySelector(".orb-preview__tech").textContent = technologies[link.dataset.project];
    preview.querySelector(".orb-preview__status").textContent = link.dataset.status;
    preview.querySelector(".orb-preview__hint").textContent = nextMode === "hover"
      ? "Hold for 3 seconds to open · Move away or Esc to cancel"
      : nextMode === "touch" ? "Tap this orb again to open · Tap outside to dismiss" : "Press Enter to open · Esc to dismiss";
    preview.setAttribute("aria-hidden", "false");
    // Establish the hidden opacity before the entrance transition begins.
    void preview.offsetWidth;
    preview.classList.add("is-visible");
    preview.dataset.mode = nextMode;
    place(x, y);
    if (nextMode === "hover") {
      // The visual entrance is brief; the navigation timer runs independently.
      preview.classList.add("is-dwelling");
      timer = setTimeout(() => {
        if (active === link && mode === "hover" && pointer && hit(pointer.x, pointer.y) === link) open(link);
        else dismiss();
      }, 3000);
    }
  }
  function hit(x, y) {
    return document.elementFromPoint(x, y)?.closest(".project-orb") || null;
  }
  function checkHover() {
    if (!pointer || down || cancelled || !enabled()) return;
    const link = hit(pointer.x, pointer.y);
    if (link) show(link, "hover", pointer.x, pointer.y);
    else if (mode === "hover") dismiss();
  }
  function position(points) {
    layer.hidden = !enabled();
    links.forEach((link, i) => {
      const p = points[i];
      if (!p) return;
      link.style.left = `${p.x}px`;
      link.style.top = `${p.y}px`;
      link.hidden = !p.visible;
    });
    checkHover(); // Rotation can move an orb away from a stationary cursor.
    if (active && mode === "keyboard") {
      const r = active.getBoundingClientRect();
      place(r.right, r.top);
    }
  }
  function fallback() {
    if (document.documentElement.classList.contains("has-webgl")) return;
    const box = document.querySelector('[data-fallback="hero"]').getBoundingClientRect();
    const small = innerWidth <= 760, medium = innerWidth <= 1000;
    const size = Math.min(innerWidth * (small ? 1.04 : medium ? .84 : .58), small ? 520 : medium ? 620 : 760);
    const x = box.left + (box.width - size) * (small ? .68 : medium ? .70 : .75);
    const y = box.top + (box.height - size) * (small ? .72 : medium ? .68 : .54);
    // Exact existing SVG node centres; no replacement mobile globe.
    position([[447.7,160.5],[520.4,273.5],[430.8,364.4],[231.7,353]].map(([a,b]) => ({
      x: x + a / 640 * size, y: y + b / 640 * size, visible: true
    })));
  }
  links.forEach((link) => {
    link.addEventListener("focus", () => {
      if (down || mode === "touch") return;
      cancelled = false;
      pointer = null;
      const r = link.getBoundingClientRect();
      show(link, "keyboard", r.right, r.top);
    });
    link.addEventListener("blur", () => { if (mode === "keyboard") dismiss(); });
    link.addEventListener("click", (event) => {
      if (activating) return;
      if (navigating) { event.preventDefault(); return; }
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) { dismiss(); return; }
      if ((cancelled && event.detail !== 0) || (cancelled && mode === "touch") || !enabled()) {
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
    clearTimeout(timer);
    if (!down.link) dismiss();
  }, { passive: true });
  window.addEventListener("pointerup", (event) => {
    const start = down;
    down = null;
    if (event.pointerType === "mouse" || !start?.link || cancelled) return;
    if (hit(event.clientX, event.clientY) !== start.link) return;
    // Consume the compatibility click: first tap previews, second opens.
    cancelled = true;
    if (active === start.link && mode === "touch") open(start.link);
    else show(start.link, "touch", event.clientX, event.clientY);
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
    fallback();
  }).observe(hero, { attributes: true, attributeFilter: ["class"] });
  window.addEventListener("resize", () => { cancel(); fallback(); });
  window.addEventListener("pageshow", () => { navigating = false; cancel(); fallback(); });
  reduced.addEventListener("change", cancel);
  fallback();
}
