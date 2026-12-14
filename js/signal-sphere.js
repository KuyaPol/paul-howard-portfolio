/*
  SIGNAL hero — canvas signal sphere.
  Plain Canvas 2D, no dependencies, one requestAnimationFrame loop.
*/

const PROJECTS = [
  {
    tag: "P—01 / TOOL",
    name: "Browser Tracker",
    desc: "A local-first MV3 extension and dashboard bridge that estimates active browsing time and reports per-domain totals only when sharing is enabled.",
    stack: "JavaScript · MV3 · Chrome APIs",
    url: "projects/browser-tracker.html"
  },
  {
    tag: "P—02 / CONCEPT",
    name: "Live Voice to Text",
    desc: "A labelled concept for turning live voice input into text, with no transcription engine in this repository.",
    stack: "Python · Claude API · Concept",
    url: "projects/live-voice-to-text.html"
  },
  {
    tag: "P—03 / LAB",
    name: "Interactive Experiments",
    desc: "Ongoing studies in motion, generative fields, and accessible interaction techniques.",
    stack: "Three.js · Canvas · JavaScript",
    url: "projects/interactive-experiments.html"
  },
  {
    tag: "P—04 / CASE STUDY",
    name: "SEREIN",
    desc: "A local-first software engineering orchestrator coordinating multi-stage workflows through external AI agents.",
    stack: "Python · SQLite · Windows Job Objects",
    url: "projects/serein.html"
  },
  {
    tag: "P—05 / SITE",
    name: "Café Common Ground",
    desc: "An Astro café site preview with a menu filtered by category and temperature; prices here are illustrative.",
    stack: "Astro · HTML · CSS",
    url: "projects/cafe.html"
  }
];

const mount = document.querySelector("[data-signal-sphere]");
if (mount) init(mount);

function init(mount) {
  const canvas = mount.querySelector("canvas");
  const card = mount.querySelector(".signal-sphere__card");
  const hero = mount.closest(".scene-hero") || mount.parentElement;
  const ctx = canvas?.getContext("2d");
  if (!canvas || !ctx || !card || !hero) return;

  const fields = {
    tag: card.querySelector(".signal-sphere__tag"),
    name: card.querySelector(".signal-sphere__name"),
    desc: card.querySelector(".signal-sphere__desc"),
    stack: card.querySelector(".signal-sphere__stack")
  };
  if (!fields.tag || !fields.name || !fields.desc || !fields.stack) return;

  document.documentElement.classList.add("has-signal-sphere");

  const reducedQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
  let reduced = reducedQuery.matches;

  const NODE_COUNT = 130;
  const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5));
  const TILT = 0.35;
  const BASE_SPEED = 0.16;
  const HOVER_SPEED = 0.12;
  const HOVER_RADIUS = 22;
  const TOUCH_RADIUS = 30;
  const CYAN = [120, 190, 205];
  const LIME = [196, 242, 90];

  const nodes = [];
  for (let i = 0; i < NODE_COUNT; i += 1) {
    const y = 1 - (i / (NODE_COUNT - 1)) * 2;
    const ring = Math.sqrt(Math.max(0, 1 - y * y));
    const theta = GOLDEN_ANGLE * i;
    nodes.push({
      x: Math.cos(theta) * ring,
      y,
      z: Math.sin(theta) * ring,
      project: -1,
      nextBlip: 0,
      flashUntil: 0
    });
  }

  const projectIndices = [];
  const claimed = new Set();
  for (let projectIndex = 0; projectIndex < PROJECTS.length; projectIndex += 1) {
    const target = (projectIndex / PROJECTS.length) * Math.PI * 2;
    let best = -1;
    let bestScore = Infinity;
    for (let i = 0; i < NODE_COUNT; i += 1) {
      if (claimed.has(i)) continue;
      const azimuth = Math.atan2(nodes[i].z, nodes[i].x);
      const diff = Math.abs(
        ((azimuth - target + Math.PI * 3) % (Math.PI * 2)) - Math.PI
      );
      const score = diff + Math.abs(nodes[i].y) * 1.2;
      if (score < bestScore) {
        bestScore = score;
        best = i;
      }
    }
    claimed.add(best);
    projectIndices.push(best);
  }
  projectIndices.forEach((nodeIndex, projectIndex) => {
    nodes[nodeIndex].project = projectIndex;
  });

  const edgeKeys = new Set();
  const edges = [];
  const addEdge = (a, b) => {
    if (a === b) return;
    const key = a < b ? `${a}:${b}` : `${b}:${a}`;
    if (edgeKeys.has(key)) return;
    edgeKeys.add(key);
    edges.push([a, b]);
  };

  for (let i = 0; i < NODE_COUNT; i += 1) {
    const near = [];
    for (let j = 0; j < NODE_COUNT; j += 1) {
      if (i === j) continue;
      const dx = nodes[i].x - nodes[j].x;
      const dy = nodes[i].y - nodes[j].y;
      const dz = nodes[i].z - nodes[j].z;
      near.push([dx * dx + dy * dy + dz * dz, j]);
    }
    near.sort((a, b) => a[0] - b[0]);
    for (let k = 0; k < 3; k += 1) addEdge(i, near[k][1]);
  }

  let width = 1;
  let height = 1;
  let radius = 0;
  let centerX = 0;
  let centerY = 0;
  let angle = 0;
  let speed = reduced ? 0 : 1;
  let hovered = -1;
  let pointerX = 0;
  let pointerY = 0;
  let lastPointerType = "mouse";
  let lastTime = 0;
  let frameId = 0;
  let suppressClickUntil = 0;
  let blips = [];
  const projected = new Array(NODE_COUNT);

  const seconds = () => performance.now() / 1000;

  const scheduleBlip = (node, at) => {
    node.nextBlip = at + (node.project >= 0
      ? 2 + Math.random()
      : 2.5 + Math.random() * 6.5);
  };

  const now = seconds();
  nodes.forEach((node) => {
    scheduleBlip(node, now + 0.25 + Math.random() * (node.project >= 0 ? 2 : 6.5));
  });

  function resize() {
    const rect = mount.getBoundingClientRect();
    width = Math.max(1, rect.width);
    height = Math.max(1, rect.height);
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    canvas.style.width = "100%";
    canvas.style.height = "100%";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const compact = width < 700;
    radius = Math.min(width * (compact ? 0.42 : 0.28), height * 0.44);
    centerX = width * 0.75;
    centerY = height * (compact ? 0.6 : 0.52);
    if (hovered >= 0) positionCard(pointerX, pointerY);
  }

  function positionCard(x, y) {
    if (hovered < 0) return;
    const cardWidth = card.offsetWidth;
    const cardHeight = card.offsetHeight;
    const margin = 12;
    const offset = 20;
    let left = x + offset;
    let top = y + offset;

    if (left + cardWidth > width - margin) left = x - cardWidth - offset;
    if (top + cardHeight > height - margin) top = y - cardHeight - offset;

    left = Math.max(margin, Math.min(left, width - cardWidth - margin));
    top = Math.max(margin, Math.min(top, height - cardHeight - margin));
    card.style.transform = `translate3d(${left}px, ${top}px, 0)`;
  }

  function fillCard(nodeIndex) {
    const project = PROJECTS[nodes[nodeIndex].project];
    if (!project) return;
    fields.tag.textContent = project.tag;
    fields.name.textContent = project.name;
    fields.desc.textContent = project.desc;
    fields.stack.textContent = project.stack;
  }

  function showCard(nodeIndex, x, y) {
    fillCard(nodeIndex);
    card.classList.add("is-visible");
    card.setAttribute("aria-hidden", "false");
    positionCard(x, y);
  }

  function hideCard() {
    card.classList.remove("is-visible");
    card.setAttribute("aria-hidden", "true");
    hovered = -1;
    hero.style.cursor = "";
  }

  function setHovered(nodeIndex, x, y) {
    if (nodeIndex === hovered) {
      if (nodeIndex >= 0) positionCard(x, y);
      return;
    }
    hovered = nodeIndex;
    if (nodeIndex >= 0) {
      showCard(nodeIndex, x, y);
      hero.style.cursor = "pointer";
    } else {
      hideCard();
    }
  }

  function findProject(x, y, threshold) {
    let best = -1;
    let bestDistance = threshold * threshold;
    for (const index of projectIndices) {
      const point = projected[index];
      if (!point || point.z <= 0.02) continue;
      const dx = point.x - x;
      const dy = point.y - y;
      const distance = dx * dx + dy * dy;
      if (distance < bestDistance) {
        bestDistance = distance;
        best = index;
      }
    }
    return best;
  }

  function openProject(nodeIndex) {
    const project = PROJECTS[nodes[nodeIndex]?.project];
    if (!project) return;
    window.open(project.url, "_blank", "noopener");
  }

  function updateHover(x, y, type) {
    const threshold = type === "touch" ? TOUCH_RADIUS : HOVER_RADIUS;
    const next = findProject(x, y, threshold);
    if (next === hovered) {
      if (next >= 0) positionCard(x, y);
      return;
    }
    setHovered(next, x, y);
  }

  function draw(time) {
    ctx.clearRect(0, 0, width, height);
    if (radius <= 0) return;

    const cosY = Math.cos(angle);
    const sinY = Math.sin(angle);
    const cosTilt = Math.cos(TILT);
    const sinTilt = Math.sin(TILT);

    for (let i = 0; i < NODE_COUNT; i += 1) {
      const node = nodes[i];
      const x1 = node.x * cosY + node.z * sinY;
      const z1 = -node.x * sinY + node.z * cosY;
      const y1 = node.y * cosTilt - z1 * sinTilt;
      const z2 = node.y * sinTilt + z1 * cosTilt;
      const perspective = 1 + z2 * 0.16;
      projected[i] = {
        x: centerX + x1 * radius * perspective,
        y: centerY + y1 * radius * perspective,
        z: z2,
        depth: (z2 + 1) / 2
      };
    }

    const glow = ctx.createRadialGradient(
      centerX, centerY, radius * 0.12,
      centerX, centerY, radius * 1.45
    );
    glow.addColorStop(0, "rgba(120,190,205,0.11)");
    glow.addColorStop(0.5, "rgba(120,190,205,0.045)");
    glow.addColorStop(1, "rgba(120,190,205,0)");
    ctx.fillStyle = glow;
    ctx.fillRect(
      centerX - radius * 1.45,
      centerY - radius * 1.45,
      radius * 2.9,
      radius * 2.9
    );

    for (const [a, b] of edges) {
      const pointA = projected[a];
      const pointB = projected[b];
      if (!pointA || !pointB) continue;
      const depth = (pointA.depth + pointB.depth) * 0.5;
      ctx.strokeStyle = `rgba(120,190,205,${(0.012 + depth * 0.1).toFixed(3)})`;
      ctx.lineWidth = 0.5 + depth * 0.7;
      ctx.beginPath();
      ctx.moveTo(pointA.x, pointA.y);
      ctx.lineTo(pointB.x, pointB.y);
      ctx.stroke();
    }

    if (hovered >= 0) {
      const point = projected[hovered];
      if (point) {
        ctx.strokeStyle = "rgba(196,242,90,0.28)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(point.x, point.y);
        ctx.lineTo(pointerX, pointerY);
        ctx.stroke();
      }
    }

    const order = nodes.map((_, index) => index)
      .sort((a, b) => projected[a].z - projected[b].z);

    for (const index of order) {
      const node = nodes[index];
      const point = projected[index];
      if (!point) continue;
      const isProject = node.project >= 0;
      const depth = point.depth;
      let alpha = isProject ? 0.45 + depth * 0.55 : 0.045 + depth * 0.4;
      let size = isProject ? 1.5 + depth * 2.6 : 0.55 + depth * 1.1;

      if (isProject) {
        const flicker = reduced ? 1 : 1 + Math.sin(time * 2.2 + index * 1.7) * 0.16;
        alpha *= flicker;
        size *= flicker;
      }

      if (node.flashUntil > time) {
        const flash = Math.max(0, 1 - (node.flashUntil - time) / 0.18);
        alpha = Math.min(1, alpha + 0.55 * flash);
        size *= 1 + 0.7 * flash;
      }

      if (index === hovered) {
        alpha = 1;
        size *= 1.2;
      }

      const color = isProject ? LIME : CYAN;
      const nodeAlpha = Math.max(0.02, Math.min(1, alpha));

      if (isProject) {
        ctx.fillStyle = `rgba(${color[0]},${color[1]},${color[2]},${(nodeAlpha * 0.12).toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(point.x, point.y, size * 2.6, 0, Math.PI * 2);
        ctx.fill();
      }

      ctx.fillStyle = `rgba(${color[0]},${color[1]},${color[2]},${nodeAlpha.toFixed(3)})`;
      ctx.beginPath();
      ctx.arc(point.x, point.y, Math.max(0.4, size), 0, Math.PI * 2);
      ctx.fill();
    }

    for (let i = blips.length - 1; i >= 0; i -= 1) {
      const blip = blips[i];
      const age = time - blip.start;
      if (age < 0 || age > blip.duration) {
        blips.splice(i, 1);
        continue;
      }
      const point = projected[blip.index];
      if (!point || point.z < -0.15) continue;
      const progress = age / blip.duration;
      const ringRadius = blip.maxRadius * (0.18 + progress * 0.82);
      const alpha = (1 - progress) * (blip.project ? 0.62 : 0.32) * (0.35 + point.depth * 0.65);
      const color = blip.project ? LIME : CYAN;
      ctx.strokeStyle = `rgba(${color[0]},${color[1]},${color[2]},${alpha.toFixed(3)})`;
      ctx.lineWidth = blip.project ? 1.4 : 1;
      ctx.beginPath();
      ctx.arc(point.x, point.y, ringRadius, 0, Math.PI * 2);
      ctx.stroke();
    }

    if (hovered >= 0) {
      const point = projected[hovered];
      if (point) {
        const pulse = reduced ? 16 : 15 + Math.sin(time * 5) * 3;
        const alpha = reduced ? 0.7 : 0.55 + Math.sin(time * 5) * 0.15;
        ctx.strokeStyle = `rgba(196,242,90,${alpha.toFixed(3)})`;
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.arc(point.x, point.y, pulse, 0, Math.PI * 2);
        ctx.stroke();
      }
    }
  }

  function scheduleBlips(time) {
    nodes.forEach((node, index) => {
      if (time < node.nextBlip) return;
      scheduleBlip(node, time);
      node.flashUntil = time + 0.18;
      blips.push({
        index,
        start: time,
        duration: 1.5,
        maxRadius: node.project >= 0 ? 26 : 14,
        project: node.project >= 0
      });
    });
  }

  function frame(timestamp) {
    frameId = requestAnimationFrame(frame);
    if (document.hidden) {
      lastTime = timestamp;
      return;
    }

    const hasScenes = document.documentElement.classList.contains("has-scenes");
    if (hasScenes && !hero.classList.contains("is-active")) {
      lastTime = timestamp;
      return;
    }

    const time = timestamp / 1000;
    const dt = lastTime ? Math.min(0.05, (timestamp - lastTime) / 1000) : 0;
    lastTime = timestamp;

    if (!reduced) {
      const target = hovered >= 0 ? HOVER_SPEED : 1;
      speed += (target - speed) * Math.min(1, dt * 6);
      angle += dt * BASE_SPEED * speed;
      scheduleBlips(time);
    }

    draw(time);
  }

  function onPointerMove(event) {
    if (event.pointerType === "touch") return;
    if (event.target instanceof Element && event.target.closest("a, button, input, textarea, select, [contenteditable]")) {
      if (hovered >= 0) hideCard();
      return;
    }
    lastPointerType = event.pointerType || "mouse";
    const rect = mount.getBoundingClientRect();
    pointerX = event.clientX - rect.left;
    pointerY = event.clientY - rect.top;
    updateHover(pointerX, pointerY, "mouse");
  }

  function onPointerDown(event) {
    if (event.target instanceof Element && event.target.closest("a, button, input, textarea, select, [contenteditable]")) {
      hideCard();
      return;
    }
    lastPointerType = event.pointerType || "mouse";
    const rect = mount.getBoundingClientRect();
    pointerX = event.clientX - rect.left;
    pointerY = event.clientY - rect.top;

    if (lastPointerType === "touch") {
      const next = findProject(pointerX, pointerY, TOUCH_RADIUS);
      if (next >= 0 && next === hovered) {
        suppressClickUntil = performance.now() + 500;
        openProject(next);
        hideCard();
      } else if (next >= 0) {
        setHovered(next, pointerX, pointerY);
      } else {
        hideCard();
      }
      return;
    }

    const next = findProject(pointerX, pointerY, HOVER_RADIUS);
    if (next >= 0) setHovered(next, pointerX, pointerY);
  }

  function onClick(event) {
    if (lastPointerType === "touch" || performance.now() < suppressClickUntil) return;
    if (event.target.closest?.("a, button, input, textarea, select, [contenteditable]")) return;
    if (hovered >= 0) {
      openProject(hovered);
      event.preventDefault();
    }
  }

  function onPointerLeave(event) {
    if (event.pointerType === "touch") return;
    hideCard();
  }

  function onKeyDown(event) {
    if (event.key === "Escape" && hovered >= 0) {
      hideCard();
      event.preventDefault();
    }
  }

  function onReducedChange() {
    reduced = reducedQuery.matches;
    speed = reduced ? 0 : hovered >= 0 ? HOVER_SPEED : 1;
    if (reduced) {
      blips = [];
    } else {
      const at = seconds();
      nodes.forEach((node) => scheduleBlip(node, at + Math.random() * 2));
    }
    resize();
  }

  window.__signalSphere = {
    projectPoints() {
      return projectIndices.map((index) => {
        const point = projected[index];
        return point ? {
          index,
          project: nodes[index].project,
          x: point.x,
          y: point.y,
          z: point.z
        } : null;
      });
    },
    hovered: () => hovered,
    angle: () => angle,
    speed: () => speed
  };

  resize();
  if (reduced) speed = 0;
  frameId = requestAnimationFrame(frame);

  hero.addEventListener("pointermove", onPointerMove, { passive: true });
  hero.addEventListener("pointerdown", onPointerDown, { passive: true });
  hero.addEventListener("click", onClick);
  hero.addEventListener("pointerleave", onPointerLeave, { passive: true });
  hero.addEventListener("pointercancel", () => hideCard(), { passive: true });
  window.addEventListener("keydown", onKeyDown);
  window.addEventListener("blur", hideCard);
  window.addEventListener("resize", resize, { passive: true });
  window.addEventListener("prototype:scene", hideCard);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) hideCard();
  });
  if (typeof reducedQuery.addEventListener === "function") {
    reducedQuery.addEventListener("change", onReducedChange);
  } else {
    reducedQuery.addListener(onReducedChange);
  }
  if (typeof ResizeObserver === "function") {
    new ResizeObserver(resize).observe(mount);
  }
}
