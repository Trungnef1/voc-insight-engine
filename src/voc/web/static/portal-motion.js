/**
 * SongNhat VoC Insight Engine — 60fps 3D Spatial Hero & Micro-Interactions
 * Zero-dependency Canvas 3D Orbital Core + Cursor Spotlight + Scroll Reveal
 */
(function () {
  "use strict";

  const reducedMotion =
    window.matchMedia &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* --------------------------------------------------------------------------
   * 1. Cinematic 3D Orbital Sphere + Signal Rings (MotionSites-inspired)
   * -------------------------------------------------------------------------- */
  function initHero3D() {
    const canvas = document.getElementById("voc-hero-canvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let width = 0;
    let height = 0;
    let dpr = Math.min(window.devicePixelRatio || 1, 2);

    function resize() {
      const rect = canvas.getBoundingClientRect();
      width = Math.max(260, rect.width || 460);
      height = Math.max(260, rect.height || 360);
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    resize();
    window.addEventListener("resize", resize, { passive: true });

    // Generate 68 Fibonacci sphere nodes representing VoC customer signals
    const N = 68;
    const nodes = [];
    const goldenAngle = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < N; i++) {
      const y = 1 - (i / (N - 1)) * 2;
      const r = Math.sqrt(Math.max(0, 1 - y * y));
      const theta = goldenAngle * i;
      const accent = i % 9 === 0 ? "red" : i % 4 === 0 ? "teal" : "blue";
      nodes.push({
        x: Math.cos(theta) * r,
        y,
        z: Math.sin(theta) * r,
        accent,
        phase: (i * 0.43) % (Math.PI * 2),
      });
    }

    // 3 Tilted 3D Orbital Rings
    const rings = [
      { radius: 1.36, tiltX: 0.92, tiltZ: 0.35, speed: 0.42, color: "rgba(96, 165, 250, 0.38)", dot: "#7dd3fc" },
      { radius: 1.56, tiltX: -0.78, tiltZ: 0.62, speed: -0.28, color: "rgba(248, 113, 113, 0.34)", dot: "#f87171" },
      { radius: 1.18, tiltX: 0.38, tiltZ: -0.84, speed: 0.56, color: "rgba(45, 212, 191, 0.36)", dot: "#2dd4bf" },
    ];

    let rotY = 0.4;
    let rotX = 0.22;
    let targetPointerX = 0;
    let targetPointerY = 0;
    let pointerX = 0;
    let pointerY = 0;
    let isDragging = false;
    let lastDragX = 0;
    let lastDragY = 0;

    canvas.addEventListener("pointerdown", (e) => {
      isDragging = true;
      lastDragX = e.clientX;
      lastDragY = e.clientY;
    });
    window.addEventListener("pointerup", () => {
      isDragging = false;
    });
    window.addEventListener(
      "pointermove",
      (e) => {
        const rect = canvas.getBoundingClientRect();
        if (isDragging) {
          rotY += (e.clientX - lastDragX) * 0.006;
          rotX += (e.clientY - lastDragY) * 0.005;
          lastDragX = e.clientX;
          lastDragY = e.clientY;
          return;
        }
        const nx = ((e.clientX - rect.left) / Math.max(1, rect.width) - 0.5) * 2;
        const ny = ((e.clientY - rect.top) / Math.max(1, rect.height) - 0.5) * 2;
        if (Math.abs(nx) < 1.6 && Math.abs(ny) < 1.6) {
          targetPointerX = Math.max(-1, Math.min(1, nx));
          targetPointerY = Math.max(-1, Math.min(1, ny));
        }
      },
      { passive: true }
    );

    function rotatePoint(x, y, z, rx, ry) {
      const cosY = Math.cos(ry);
      const sinY = Math.sin(ry);
      const x1 = x * cosY - z * sinY;
      const z1 = x * sinY + z * cosY;

      const cosX = Math.cos(rx);
      const sinX = Math.sin(rx);
      const y2 = y * cosX - z1 * sinX;
      const z2 = y * sinX + z1 * cosX;
      return { x: x1, y: y2, z: z2 };
    }

    function project(p, cx, cy, scale) {
      const fov = 3.6;
      const depth = fov / (fov + p.z + 1.15);
      return {
        x: cx + p.x * scale * depth,
        y: cy + p.y * scale * depth,
        z: p.z,
        depth,
      };
    }

    function drawFrame(now) {
      const t = now * 0.001;
      if (!reducedMotion && !isDragging) {
        rotY += 0.0042;
      }
      pointerX += (targetPointerX - pointerX) * 0.06;
      pointerY += (targetPointerY - pointerY) * 0.06;

      const rx = rotX + pointerY * 0.22;
      const ry = rotY + pointerX * 0.3;

      ctx.clearRect(0, 0, width, height);

      const cx = width * 0.5;
      const cy = height * 0.5;
      const sphereRadius = Math.min(width, height) * 0.285;

      // Ambient Core Glow
      const glow = ctx.createRadialGradient(
        cx,
        cy,
        sphereRadius * 0.08,
        cx,
        cy,
        sphereRadius * 1.55
      );
      glow.addColorStop(0, "rgba(96, 165, 250, 0.34)");
      glow.addColorStop(0.42, "rgba(31, 65, 155, 0.22)");
      glow.addColorStop(0.75, "rgba(234, 29, 37, 0.08)");
      glow.addColorStop(1, "rgba(6, 14, 36, 0)");
      ctx.fillStyle = glow;
      ctx.beginPath();
      ctx.arc(cx, cy, sphereRadius * 1.55, 0, Math.PI * 2);
      ctx.fill();

      // Draw 3D Orbital Rings + Orbiting Signal Pulses
      for (const ring of rings) {
        ctx.beginPath();
        const segs = 72;
        for (let s = 0; s <= segs; s++) {
          const a = (s / segs) * Math.PI * 2;
          let x = Math.cos(a) * ring.radius;
          let y = 0;
          let z = Math.sin(a) * ring.radius;

          // Local ring tilt
          const cy1 = y * Math.cos(ring.tiltX) - z * Math.sin(ring.tiltX);
          const cz1 = y * Math.sin(ring.tiltX) + z * Math.cos(ring.tiltX);
          const cx2 = x * Math.cos(ring.tiltZ) - cy1 * Math.sin(ring.tiltZ);
          const cy2 = x * Math.sin(ring.tiltZ) + cy1 * Math.cos(ring.tiltZ);

          const rp = rotatePoint(cx2, cy2, cz1, rx * 0.65, ry * 0.5);
          const pr = project(rp, cx, cy, sphereRadius);
          if (s === 0) ctx.moveTo(pr.x, pr.y);
          else ctx.lineTo(pr.x, pr.y);
        }
        ctx.strokeStyle = ring.color;
        ctx.lineWidth = 1.2;
        ctx.stroke();

        // Orbiting glowing pulse packet
        const pulseAngle = t * ring.speed;
        const px = Math.cos(pulseAngle) * ring.radius;
        const pz = Math.sin(pulseAngle) * ring.radius;
        const py1 = -pz * Math.sin(ring.tiltX);
        const pz1 = pz * Math.cos(ring.tiltX);
        const px2 = px * Math.cos(ring.tiltZ) - py1 * Math.sin(ring.tiltZ);
        const py2 = px * Math.sin(ring.tiltZ) + py1 * Math.cos(ring.tiltZ);
        const rpPulse = rotatePoint(px2, py2, pz1, rx * 0.65, ry * 0.5);
        const prPulse = project(rpPulse, cx, cy, sphereRadius);

        ctx.save();
        ctx.beginPath();
        ctx.arc(prPulse.x, prPulse.y, 4.2 * prPulse.depth, 0, Math.PI * 2);
        ctx.fillStyle = ring.dot;
        ctx.shadowColor = ring.dot;
        ctx.shadowBlur = 14;
        ctx.fill();
        ctx.restore();
      }

      // Project sphere nodes
      const projected = nodes.map((n) => {
        const rp = rotatePoint(n.x, n.y, n.z, rx, ry);
        return { ...project(rp, cx, cy, sphereRadius), accent: n.accent, phase: n.phase };
      });

      // Draw crisp neural lattice edges between nearby front-ish nodes
      for (let i = 0; i < projected.length; i++) {
        const a = projected[i];
        for (let j = i + 1; j < projected.length; j++) {
          const b = projected[j];
          const dx = a.x - b.x;
          const dy = a.y - b.y;
          const dist = Math.hypot(dx, dy);
          if (dist < sphereRadius * 0.52) {
            const alpha = (1 - dist / (sphereRadius * 0.52)) * 0.22 * Math.min(a.depth, b.depth);
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.strokeStyle = `rgba(147, 197, 253, ${alpha.toFixed(3)})`;
            ctx.lineWidth = 0.85;
            ctx.stroke();
          }
        }
      }

      // Sort back-to-front for true 3D depth occlusion
      projected.sort((a, b) => b.z - a.z);

      for (const p of projected) {
        const pulse = 1 + 0.18 * Math.sin(t * 2.4 + p.phase);
        const radius = (p.accent === "red" ? 3.5 : 2.5) * p.depth * pulse;
        const alpha = Math.max(0.2, Math.min(1, 0.32 + p.depth * 0.72));

        let fill = `rgba(191, 219, 254, ${alpha.toFixed(2)})`;
        if (p.accent === "red") fill = `rgba(248, 113, 113, ${alpha.toFixed(2)})`;
        else if (p.accent === "teal") fill = `rgba(94, 234, 212, ${alpha.toFixed(2)})`;

        ctx.beginPath();
        ctx.arc(p.x, p.y, radius, 0, Math.PI * 2);
        ctx.fillStyle = fill;
        ctx.fill();
      }

      // Inner luminous SongNhat Core Nucleus
      const nucleus = ctx.createRadialGradient(cx, cy, 2, cx, cy, sphereRadius * 0.42);
      nucleus.addColorStop(0, "rgba(255, 255, 255, 0.92)");
      nucleus.addColorStop(0.28, "rgba(96, 165, 250, 0.52)");
      nucleus.addColorStop(0.65, "rgba(31, 65, 155, 0.16)");
      nucleus.addColorStop(1, "rgba(31, 65, 155, 0)");
      ctx.fillStyle = nucleus;
      ctx.beginPath();
      ctx.arc(cx, cy, sphereRadius * 0.42, 0, Math.PI * 2);
      ctx.fill();
    }

    function loop(now) {
      if (!document.hidden) {
        drawFrame(now);
      }
      if (!reducedMotion) {
        window.requestAnimationFrame(loop);
      }
    }

    drawFrame(performance.now());
    if (!reducedMotion) {
      window.requestAnimationFrame(loop);
    }
  }

  /* --------------------------------------------------------------------------
   * 2. Tactile Cursor Spotlight on CTA Gallery & Bento Cards (60fps)
   * -------------------------------------------------------------------------- */
  function initSpotlights() {
    document.querySelectorAll(".cta-card, .bento-card").forEach((card) => {
      card.addEventListener(
        "pointermove",
        (e) => {
          const rect = card.getBoundingClientRect();
          const x = ((e.clientX - rect.left) / Math.max(1, rect.width)) * 100;
          const y = ((e.clientY - rect.top) / Math.max(1, rect.height)) * 100;
          card.style.setProperty("--mx", `${x.toFixed(1)}%`);
          card.style.setProperty("--my", `${y.toFixed(1)}%`);
        },
        { passive: true }
      );
    });
  }

  /* --------------------------------------------------------------------------
   * 3. Scroll Reveal & KPI Count-Up Animations
   * -------------------------------------------------------------------------- */
  function animateCounter(el) {
    if (el.dataset.animated === "1") return;
    el.dataset.animated = "1";
    const target = parseFloat(el.dataset.count || "0");
    const decimals = parseInt(el.dataset.decimals || "0", 10);
    const prefix = el.dataset.prefix || "";
    const suffix = el.dataset.suffix || "";

    if (reducedMotion || Number.isNaN(target)) {
      el.textContent = `${prefix}${target.toFixed(decimals)}${suffix}`;
      return;
    }

    const duration = 900;
    const start = performance.now();
    function tick(now) {
      const progress = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      const val = target * eased;
      el.textContent = `${prefix}${val.toFixed(decimals)}${suffix}`;
      if (progress < 1) {
        window.requestAnimationFrame(tick);
      } else {
        el.textContent = `${prefix}${target.toFixed(decimals)}${suffix}`;
      }
    }
    window.requestAnimationFrame(tick);
  }

  function initScrollReveal() {
    const revealEls = document.querySelectorAll(".reveal");
    const counterEls = document.querySelectorAll(".trust-num[data-count]");

    if (!("IntersectionObserver" in window) || reducedMotion) {
      revealEls.forEach((el) => el.classList.add("is-visible"));
      counterEls.forEach(animateCounter);
      return;
    }

    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            entry.target
              .querySelectorAll(".trust-num[data-count]")
              .forEach(animateCounter);
            if (entry.target.matches(".trust-num[data-count]")) {
              animateCounter(entry.target);
            }
            io.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12 }
    );

    revealEls.forEach((el) => io.observe(el));
    counterEls.forEach((el) => io.observe(el));
  }

  document.addEventListener("DOMContentLoaded", () => {
    initHero3D();
    initSpotlights();
    initScrollReveal();
  });
})();
