// Universal deterministic HyperFrames kinetic stage (pure function renderAt(t) — ZERO Math.random, ZERO rAF).
// Drives 3-layer parallax starfield + streak velocity, continuous camera drift/push/shake, spring-eased transitions,
// real NASA/ESA/Webb plates with scrims & subtle rim glow, bare high-contrast editorial typography (ZERO ugly pill boxes!),
// animated reusable widgets, word-pop foveal captions, pre-twist blackout, flash bloom, vignette & seeded grain tiles.
(() => {
  const S = window.STORY;
  const W = S.W, H = S.H, FPS = S.fps, DUR = S.duration;
  const SCENES = S.scenes, CAPS = S.captions, ENV = S.audio_env || {};
  const ACCENT = S.accent || "#FFAE33";
  const ACCENT2 = S.accent2 || "#38BDF8";
  const BG_STYLE = S.bg_style || "space";
  const HL = new Set((S.highlights || []).map(x => x.toLowerCase()));
  const SAFE_R = 160; // keep clear of YouTube Shorts right action rail
  const CX = (W - SAFE_R * 0.35) / 2;

  const bgC = document.getElementById("bg").getContext("2d");
  const stC = document.getElementById("stage").getContext("2d");
  const hudC = document.getElementById("hud").getContext("2d");
  const flashEl = document.getElementById("flash");
  const blackEl = document.getElementById("blackout");

  // Seeded PRNG (mulberry32) — deterministic across arbitrary seek order
  function mulberry32(a) {
    return () => {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  const rng = mulberry32(S.seed || 2026);
  const lerp = (a, b, t) => a + (b - a) * Math.max(0, Math.min(1, t));
  const clamp = (v, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, v));
  const easeOut3 = t => { t = clamp(t); return 1 - Math.pow(1 - t, 3); };
  const easeOutBack = t => { t = clamp(t); const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2); };
  const easeInOut = t => { t = clamp(t); return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; };

  // Pre-build 3 parallax star layers
  const STARS = [];
  for (let layer = 0; layer < 3; layer++) {
    const n = layer === 0 ? 180 : layer === 1 ? 110 : 55;
    for (let i = 0; i < n; i++) {
      const bv = rng();
      STARS.push({
        x: rng() * W, y: rng() * H,
        r: (layer === 0 ? 0.9 : layer === 1 ? 1.5 : 2.3) * (0.6 + rng() * 0.7),
        d: layer === 0 ? 0.25 : layer === 1 ? 0.6 : 1.0,
        tw: rng() * Math.PI * 2,
        b: 0.35 + rng() * 0.65,
        col: bv < 0.3 ? [190, 220, 255] : bv < 0.75 ? [245, 248, 255] : [255, 218, 175],
      });
    }
  }

  // Pre-build 4 seeded grain tiles (192x192) — cheap authentic film texture, zero per-frame noise gen!
  const GRAIN_TILES = [];
  for (let k = 0; k < 4; k++) {
    const gc = document.createElement("canvas");
    gc.width = 192; gc.height = 192;
    const gx = gc.getContext("2d");
    const id = gx.createImageData(192, 192);
    const gr = mulberry32((S.seed || 2026) + k * 997);
    for (let p = 0; p < id.data.length; p += 4) {
      const v = Math.floor(gr() * 255);
      id.data[p] = v; id.data[p + 1] = v; id.data[p + 2] = v; id.data[p + 3] = 4;
    }
    gx.putImageData(id, 0, 0);
    GRAIN_TILES.push(gc);
  }

  // Loaded plate images
  const IMGS = {};

  function envAt(arr, t) {
    if (!arr || !arr.length) return 0;
    const idx = Math.max(0, Math.min(arr.length - 1, Math.round(t * FPS)));
    return arr[idx] || 0;
  }

  function sceneAt(t) {
    for (let i = 0; i < SCENES.length; i++) {
      if (t >= SCENES[i].t0 && t < SCENES[i].t1) return [SCENES[i], i];
    }
    return [SCENES[SCENES.length - 1], SCENES.length - 1];
  }

  function hexToRgb(hex) {
    const h = (hex || "#0a1020").replace("#", "");
    return [parseInt(h.slice(0, 2), 16) || 10, parseInt(h.slice(2, 4), 16) || 14, parseInt(h.slice(4, 6), 16) || 26];
  }

  function drawCover(ctx, img, x, y, w, h, zoom = 1, fx = 0.5, fy = 0.5) {
    const iw = img.naturalWidth || img.width, ih = img.naturalHeight || img.height;
    if (!iw || !ih) return;
    const ar = w / h;
    let cw, ch;
    if (iw / ih > ar) { ch = ih / zoom; cw = ch * ar; }
    else { cw = iw / zoom; ch = cw / ar; }
    const sx = clamp(iw * fx - cw / 2, 0, iw - cw);
    const sy = clamp(ih * fy - ch / 2, 0, ih - ch);
    ctx.drawImage(img, sx, sy, cw, ch, x, y, w, h);
  }

  function roundRectPath(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.lineTo(x + w - r, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + r);
    ctx.lineTo(x + w, y + h - r);
    ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    ctx.lineTo(x + r, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - r);
    ctx.lineTo(x, y + r);
    ctx.quadraticCurveTo(x, y, x + r, y);
    ctx.closePath();
  }

  function drawTextFitted(ctx, text, x, y, maxW, fontSize, fontFam, color, align = "center", shadow = true) {
    let sz = fontSize;
    ctx.font = `${sz}px "${fontFam}"`;
    while (ctx.measureText(text).width > maxW && sz > 20) {
      sz -= 2;
      ctx.font = `${sz}px "${fontFam}"`;
    }
    ctx.textAlign = align;
    ctx.textBaseline = "middle";
    if (shadow) {
      ctx.save();
      ctx.shadowColor = "rgba(0,0,0,0.88)";
      ctx.shadowBlur = 24;
      ctx.shadowOffsetY = 5;
      ctx.fillStyle = color;
      ctx.fillText(text, x, y);
      ctx.restore();
    } else {
      ctx.fillStyle = color;
      ctx.fillText(text, x, y);
    }
  }

  function drawHeader(ctx, sc, local, bass) {
    const kIn = easeOut3(local / 0.34);
    const yOff = (1 - kIn) * -36;
    const xCenter = CX;
    ctx.save();
    ctx.globalAlpha = kIn;
    if (sc.kicker) {
      ctx.font = `700 28px "Bold"`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillStyle = sc.accent || ACCENT;
      ctx.letterSpacing = "4px";
      ctx.shadowColor = "rgba(0,0,0,0.9)";
      ctx.shadowBlur = 14;
      ctx.fillText(sc.kicker.toUpperCase(), xCenter, 238 + yOff);
      ctx.letterSpacing = "0px";
    }
    if (sc.headline) {
      const pop = 1 + bass * 0.018;
      ctx.translate(xCenter, 314 + yOff);
      ctx.scale(pop, pop);
      drawTextFitted(ctx, sc.headline.toUpperCase(), 0, 0, W - 140, 74, "Disp", "#FFFFFF", "center", true);
    }
    ctx.restore();
  }

  function drawCredit(ctx, credit) {
    if (!credit) return;
    ctx.save();
    ctx.font = `400 22px "Body"`;
    ctx.textAlign = "center";
    ctx.fillStyle = "rgba(218, 228, 245, 0.72)";
    ctx.shadowColor = "rgba(0,0,0,0.95)";
    ctx.shadowBlur = 10;
    ctx.fillText(credit, CX, 1285);
    ctx.restore();
  }

  function drawTag(ctx, x, y, text) {
    ctx.save();
    ctx.font = `700 20px "Bold"`;
    const tw = ctx.measureText(text).width + 24;
    ctx.fillStyle = "rgba(8, 10, 18, 0.80)";
    roundRectPath(ctx, x - tw, y, tw, 34, 7);
    ctx.fill();
    ctx.strokeStyle = "rgba(255,210,130,0.45)";
    ctx.lineWidth = 1.5;
    ctx.stroke();
    ctx.fillStyle = "#F5E2C4";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, x - tw / 2, y + 17);
    ctx.restore();
  }

  function renderBackground(t, sc, whipVel, bass) {
    const [r, g, b] = hexToRgb(sc.bg_tint || "#0A1020");
    // Deep radial atmosphere gradient breathing gently with bass
    const grad = bgC.createRadialGradient(CX, H * 0.43, 60, CX, H * 0.45, 1180);
    const pulse = 1 + bass * 0.25;
    grad.addColorStop(0, `rgb(${Math.min(255, Math.round(r * 2.2 * pulse))},${Math.min(255, Math.round(g * 2.1 * pulse))},${Math.min(255, Math.round(b * 2.2 * pulse))})`);
    grad.addColorStop(0.55, `rgb(${r},${g},${b})`);
    grad.addColorStop(1, "#04050A");
    bgC.fillStyle = grad;
    bgC.fillRect(0, 0, W, H);

    // Subtle horizon glow ring behind focal area
    const halo = bgC.createRadialGradient(CX, 760, 40, CX, 760, 560);
    const [ar, ag, ab] = hexToRgb(sc.accent || ACCENT);
    halo.addColorStop(0, `rgba(${ar},${ag},${ab},${(0.08 + bass * 0.08).toFixed(3)})`);
    halo.addColorStop(1, "rgba(0,0,0,0)");
    bgC.fillStyle = halo;
    bgC.fillRect(0, 0, W, H);

    if (BG_STYLE === "studio") {
      // Clean SaaS/creator-studio architectural grid + subtle ambient light drift (zero stars)
      const [r2, g2, b2] = hexToRgb(ACCENT2);
      const orbX = CX + Math.sin(t * 0.28) * 140;
      const orbY = 660 + Math.cos(t * 0.22) * 90;
      const orb = bgC.createRadialGradient(orbX, orbY, 30, orbX, orbY, 640);
      orb.addColorStop(0, `rgba(${r2},${g2},${b2},${(0.06 + bass * 0.05).toFixed(3)})`);
      orb.addColorStop(1, "rgba(0,0,0,0)");
      bgC.fillStyle = orb;
      bgC.fillRect(0, 0, W, H);

      const step = 64;
      const offX = ((t * 10) % step + step) % step;
      const offY = ((t * 14) % step + step) % step;
      bgC.strokeStyle = `rgba(180,205,240,${(0.045 + clamp(whipVel, 0, 1) * 0.04).toFixed(3)})`;
      bgC.lineWidth = 1;
      bgC.beginPath();
      for (let x = offX - step; x <= W + step; x += step) { bgC.moveTo(x, 0); bgC.lineTo(x, H); }
      for (let y = offY - step; y <= H + step; y += step) { bgC.moveTo(0, y); bgC.lineTo(W, y); }
      bgC.stroke();

      // Subtle crosshair intersections
      bgC.fillStyle = `rgba(${ar},${ag},${ab},0.16)`;
      for (let x = offX - step; x <= W + step; x += step * 2) {
        for (let y = offY - step; y <= H + step; y += step * 2) {
          bgC.fillRect(x - 1.5, y - 1.5, 3, 3);
        }
      }
      if (whipVel > 0.08) {
        const sAlpha = clamp(whipVel, 0, 1) * 0.16;
        bgC.strokeStyle = `rgba(${ar},${ag},${ab},${sAlpha.toFixed(3)})`;
        bgC.lineWidth = 2;
        for (let i = 0; i < 12; i++) {
          const sx = ((i * 97 + t * 240) % W + W) % W;
          const sy = ((i * 173 + t * 620) % H + H) % H;
          bgC.beginPath(); bgC.moveTo(sx, sy); bgC.lineTo(sx, sy + 140 * clamp(whipVel, 0, 1)); bgC.stroke();
        }
      }
      return;
    }

    // 3-layer deterministic parallax starfield + streak blur on whip/zoom!
    const driftX = t * 14, driftY = t * 22;
    const streak = clamp(whipVel, 0, 1);
    for (const s of STARS) {
      const sx = ((s.x + driftX * s.d) % W + W) % W;
      const sy = ((s.y + driftY * s.d) % H + H) % H;
      const tw = 0.72 + 0.28 * Math.sin(t * 2.6 + s.tw);
      const alpha = s.b * tw;
      bgC.fillStyle = `rgba(${s.col[0]},${s.col[1]},${s.col[2]},${alpha.toFixed(3)})`;
      if (streak > 0.08) {
        const len = 10 + streak * 110 * s.d;
        bgC.strokeStyle = `rgba(${s.col[0]},${s.col[1]},${s.col[2]},${(alpha * 0.85).toFixed(3)})`;
        bgC.lineWidth = s.r * 1.1;
        bgC.beginPath();
        bgC.moveTo(sx, sy);
        bgC.lineTo(sx, sy + len);
        bgC.stroke();
      } else {
        bgC.beginPath();
        bgC.arc(sx, sy, s.r, 0, Math.PI * 2);
        bgC.fill();
      }
    }
  }

  function renderSceneContent(ctx, sc, t, local, prog, bass) {
    const camZ0 = (sc.zoom && sc.zoom[0]) || 1.0;
    const camZ1 = (sc.zoom && sc.zoom[1]) || 1.14;
    const zoom = lerp(camZ0, camZ1, easeInOut(prog));
    const fx = (sc.focus && sc.focus[0]) ?? 0.5;
    const fy = (sc.focus && sc.focus[1]) ?? 0.5;
    const driftX = Math.sin(t * 0.85) * 9;
    const driftY = Math.cos(t * 0.65) * 7;

    if (sc.layout === "plate_full") {
      const img = IMGS[sc.asset];
      if (img) {
        ctx.save();
        ctx.translate(driftX * 0.6, driftY * 0.6);
        drawCover(ctx, img, -20, -20, W + 40, H + 40, zoom, fx, fy);
        ctx.restore();
      }
      // Editorial top & bottom scrims (never harsh flat bars!)
      const tg = ctx.createLinearGradient(0, 0, 0, 520);
      tg.addColorStop(0, "rgba(4,5,10,0.88)");
      tg.addColorStop(1, "rgba(4,5,10,0)");
      ctx.fillStyle = tg; ctx.fillRect(0, 0, W, 520);
      const bg = ctx.createLinearGradient(0, 1020, 0, H);
      bg.addColorStop(0, "rgba(4,5,10,0)");
      bg.addColorStop(0.45, "rgba(4,5,10,0.72)");
      bg.addColorStop(1, "rgba(4,5,10,0.92)");
      ctx.fillStyle = bg; ctx.fillRect(0, 1020, W, H - 1020);
      if (sc.tag) drawTag(ctx, W - 46, 404, sc.tag);
      drawHeader(ctx, sc, local, bass);
      if (sc.sub_badge) {
        const ka = easeOut3((local - 0.35) / 0.35);
        ctx.save(); ctx.globalAlpha = ka;
        drawTextFitted(ctx, sc.sub_badge.toUpperCase(), CX, 1185, W - 130, 28, "Bold", "#FFD98A", "center", true);
        ctx.restore();
      }
      drawCredit(ctx, sc.credit);
    }

    else if (sc.layout === "plate_card") {
      const img = IMGS[sc.asset];
      const cw = sc.card_w || 880, ch = sc.card_h || 540;
      const cx0 = CX + driftX * 0.4, cy0 = (sc.card_y || 740) + driftY * 0.4;
      const kIn = easeOutBack(local / 0.42);
      ctx.save();
      ctx.translate(cx0, cy0);
      ctx.scale(lerp(0.88, 1.0, clamp(kIn, 0, 1.08)), lerp(0.88, 1.0, clamp(kIn, 0, 1.08)));
      // Outer soft glow matching accent
      ctx.shadowColor = sc.accent || ACCENT;
      ctx.shadowBlur = 36 + bass * 26;
      roundRectPath(ctx, -cw / 2, -ch / 2, cw, ch, 22);
      ctx.fillStyle = "#080b14";
      ctx.fill();
      ctx.shadowBlur = 0;
      ctx.save();
      roundRectPath(ctx, -cw / 2, -ch / 2, cw, ch, 22);
      ctx.clip();
      if (img) drawCover(ctx, img, -cw / 2, -ch / 2, cw, ch, zoom, fx, fy);
      ctx.restore();
      // Subtle luminous rim border
      ctx.strokeStyle = sc.accent || ACCENT;
      ctx.lineWidth = 3;
      roundRectPath(ctx, -cw / 2, -ch / 2, cw, ch, 22);
      ctx.stroke();
      if (sc.tag) drawTag(ctx, cw / 2 - 14, -ch / 2 + 14, sc.tag);
      ctx.restore();

      if (sc.note) {
        const kn = easeOut3((local - 0.3) / 0.35);
        ctx.save(); ctx.globalAlpha = kn;
        drawTextFitted(ctx, sc.note, CX, cy0 + ch / 2 + 68, W - 130, 34, "Bold", "#FFE099", "center", true);
        ctx.restore();
      }
      drawHeader(ctx, sc, local, bass);
      drawCredit(ctx, sc.credit);
    }

    else if (sc.layout === "scale_exact") {
      // Iconic mathematically exact 700 px glowing sphere vs 2 px white dot ("not a dead pixel")!
      const k = easeOutBack(local / 0.55);
      const rBig = (sc.big_px || 700) / 2;
      const smallPx = Math.max(2, sc.small_px || 2);
      const bx = 408 + driftX * 0.4, by = 785 + driftY * 0.3;
      ctx.save();
      ctx.translate(bx, by);
      ctx.scale(lerp(0.6, 1.0, k) * (1 + bass * 0.025), lerp(0.6, 1.0, k) * (1 + bass * 0.025));
      // Atmospheric limb halo
      const halo = ctx.createRadialGradient(0, 0, rBig * 0.65, 0, 0, rBig * 1.18);
      halo.addColorStop(0, "rgba(255, 115, 58, 0.72)");
      halo.addColorStop(0.55, "rgba(255, 70, 35, 0.32)");
      halo.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = halo;
      ctx.beginPath(); ctx.arc(0, 0, rBig * 1.18, 0, Math.PI * 2); ctx.fill();
      // Shaded 3D-feel supergiant sphere
      const sg = ctx.createRadialGradient(-rBig * 0.28, -rBig * 0.28, rBig * 0.08, 0, 0, rBig);
      sg.addColorStop(0, "#FFD59A");
      sg.addColorStop(0.35, "#FF7F42");
      sg.addColorStop(0.78, "#CC3B24");
      sg.addColorStop(1, "#521210");
      ctx.fillStyle = sg;
      ctx.beginPath(); ctx.arc(0, 0, rBig, 0, Math.PI * 2); ctx.fill();
      drawTextFitted(ctx, sc.big_label || "", 0, -14, 420, 68, "Disp", "#FFF5E4", "center", true);
      drawTextFitted(ctx, `${sc.big_px || 700} px`, 0, 46, 260, 34, "Bold", "rgba(255,228,195,0.9)", "center", false);
      ctx.restore();

      // Exact 2 px dot + animated SVG-style leader line!
      const px = 834, py = 785;
      const kp = easeOut3((local - 0.55) / 0.4);
      if (kp > 0) {
        ctx.save();
        ctx.globalAlpha = kp;
        // Faint radar pulse around tiny dot so human eyes locate it (actual dot stays exact 2 px!)
        const pulseR = 12 + ((t * 28) % 28);
        const pulseA = 1 - ((t * 28) % 28) / 28;
        ctx.strokeStyle = `rgba(56, 189, 248, ${(pulseA * 0.7).toFixed(3)})`;
        ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(px + 1, py + 1, pulseR, 0, Math.PI * 2); ctx.stroke();
        // Exact 2 px white dot
        ctx.fillStyle = "#FFFFFF";
        ctx.fillRect(px, py, smallPx, smallPx);
        // Animated leader line drawing upward
        ctx.strokeStyle = "#9AD8FF";
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.moveTo(px + 8, py - 8);
        ctx.lineTo(lerp(px + 8, px + 46, kp), lerp(py - 8, py - 92, kp));
        ctx.stroke();
        if (kp > 0.45) {
          drawTextFitted(ctx, sc.small_label || "", 880, 650, 260, 30, "Bold", "#FFD86B", "center", true);
          drawTextFitted(ctx, sc.small_sub || "", 880, 684, 260, 22, "Body", "#C8DCF8", "center", true);
        }
        ctx.restore();
      }
      drawHeader(ctx, sc, local, bass);
      drawCredit(ctx, sc.credit);
    }

    else if (sc.layout === "mini_compare") {
      // Framed B2.1 plate above + crisp animated side-by-side Sun vs Little Bao comparison below!
      const img = IMGS[sc.asset];
      const cw = 860, ch = 480, cy0 = 670;
      const kIn = easeOutBack(local / 0.4);
      ctx.save();
      ctx.translate(CX, cy0 + driftY * 0.3);
      ctx.scale(lerp(0.9, 1.0, clamp(kIn, 0, 1.06)), lerp(0.9, 1.0, clamp(kIn, 0, 1.06)));
      roundRectPath(ctx, -cw / 2, -ch / 2, cw, ch, 20);
      ctx.save(); ctx.clip();
      if (img) drawCover(ctx, img, -cw / 2, -ch / 2, cw, ch, zoom, fx, fy);
      ctx.restore();
      roundRectPath(ctx, -cw / 2, -ch / 2, cw, ch, 20);
      ctx.strokeStyle = sc.accent || ACCENT; ctx.lineWidth = 3; ctx.stroke();
      if (sc.tag) drawTag(ctx, cw / 2 - 14, -ch / 2 + 14, sc.tag);
      ctx.restore();

      const kc = easeOutBack((local - 0.28) / 0.42);
      const yRow = 1090;
      ctx.save();
      ctx.globalAlpha = clamp(kc);
      // Left: item A
      const left = sc.left || { title: "", sub: "", color: "#FFB830", r: 54 };
      const right = sc.right || { title: "", sub: "", color: "#D1864E", r: 41 };
      const sr1 = (left.r || 54) * clamp(kc, 0, 1.08);
      const g1 = ctx.createRadialGradient(320, yRow, 6, 320, yRow, sr1 * 1.4);
      g1.addColorStop(0, "#FFF4BA"); g1.addColorStop(0.55, left.color || "#FFB830"); g1.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = g1; ctx.beginPath(); ctx.arc(320, yRow, sr1 * 1.4, 0, Math.PI * 2); ctx.fill();
      drawTextFitted(ctx, left.title || "", 320, yRow + 84, 240, 32, "Bold", "#FFE299", "center", true);
      if (left.sub) drawTextFitted(ctx, left.sub, 320, yRow + 116, 260, 22, "Body", "#BFD0EB", "center", true);
      // Right: item B
      const sr2 = (right.r || 41) * clamp(kc, 0, 1.08);
      const g2 = ctx.createRadialGradient(710, yRow, 4, 710, yRow, sr2 * 1.35);
      g2.addColorStop(0, "#FFD8AD"); g2.addColorStop(0.55, right.color || "#D1864E"); g2.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = g2; ctx.beginPath(); ctx.arc(710, yRow, sr2 * 1.35, 0, Math.PI * 2); ctx.fill();
      drawTextFitted(ctx, right.title || "", 710, yRow + 78, 260, 32, "Bold", "#F5BA8C", "center", true);
      if (right.sub) drawTextFitted(ctx, right.sub, 710, yRow + 112, 280, 22, "Body", "#BFD0EB", "center", true);
      ctx.restore();
      drawHeader(ctx, sc, local, bass);
      drawCredit(ctx, sc.credit);
    }

    else if (sc.layout === "orbit_counter") {
      // Dynamic shrinking spiral orbit + animated 1..7 luminous tick pips + real progress ring!
      const ocx = CX, ocy = 760;
      const totalTicks = sc.total || 7;
      const count = Math.min(totalTicks, 1 + Math.floor(prog * totalTicks));
      const unitLabel = sc.unit || "STEPS";
      const rr = lerp(290, 128, easeInOut(prog));
      // Glow center star (Big Bao)
      const coreG = ctx.createRadialGradient(ocx, ocy, 10, ocx, ocy, 175 + bass * 20);
      coreG.addColorStop(0, "#FFBC70");
      coreG.addColorStop(0.52, "#DF4C2D");
      coreG.addColorStop(0.75, "rgba(220,70,40,0.28)");
      coreG.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = coreG;
      ctx.beginPath(); ctx.arc(ocx, ocy, 175 + bass * 20, 0, Math.PI * 2); ctx.fill();
      // Faint spiral trail
      ctx.strokeStyle = "rgba(255, 198, 95, 0.45)";
      ctx.lineWidth = 3;
      ctx.beginPath();
      for (let i = 0; i <= 120; i++) {
        const u = i / 120 * prog;
        const r = lerp(290, 128, easeInOut(u));
        const a = u * Math.PI * 2 * 3.5;
        const x = ocx + Math.cos(a) * r, y = ocy + Math.sin(a) * r;
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.stroke();
      // Current orbit ring + Little Bao orb
      ctx.strokeStyle = "rgba(255, 210, 120, 0.72)";
      ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(ocx, ocy, rr, 0, Math.PI * 2); ctx.stroke();
      const ang = prog * Math.PI * 2 * 3.5;
      const px = ocx + Math.cos(ang) * rr, py = ocy + Math.sin(ang) * rr;
      ctx.save(); ctx.shadowColor = "#FFE8A8"; ctx.shadowBlur = 24;
      ctx.fillStyle = "#FFF0CE"; ctx.beginPath(); ctx.arc(px, py, 20, 0, Math.PI * 2); ctx.fill();
      ctx.restore();
      // N crisp pips below
      const pipSpan = Math.min(540, (totalTicks - 1) * 90);
      const pipGap = totalTicks > 1 ? pipSpan / (totalTicks - 1) : 0;
      for (let k = 0; k < totalTicks; k++) {
        const dx = (CX - pipSpan / 2) + k * pipGap;
        const on = k < count;
        const kp = on ? easeOutBack(clamp((prog * totalTicks - k) * 2.5)) : 1;
        ctx.save();
        ctx.translate(dx, 1135);
        ctx.scale(on ? lerp(0.7, 1.08, clamp(kp, 0, 1.15)) : 1, on ? lerp(0.7, 1.08, clamp(kp, 0, 1.15)) : 1);
        if (on) { ctx.shadowColor = ACCENT; ctx.shadowBlur = 18; }
        ctx.fillStyle = on ? ACCENT : "rgba(38, 48, 72, 0.85)";
        ctx.beginPath(); ctx.arc(0, 0, 26, 0, Math.PI * 2); ctx.fill();
        ctx.shadowBlur = 0;
        ctx.fillStyle = on ? "#141008" : "#7E90B0";
        ctx.font = `700 28px "Bold"`; ctx.textAlign = "center"; ctx.textBaseline = "middle";
        ctx.fillText(String(k + 1), 0, 1);
        ctx.restore();
      }
      if (sc.note) drawTextFitted(ctx, sc.note, CX, 1210, W - 140, 28, "Bold", "#FFD98A", "center", true);
      // Dynamic headline updating with count!
      drawHeader(ctx, { ...sc, headline: `${count} / ${totalTicks} ${unitLabel}` }, local, bass);
      drawCredit(ctx, sc.credit);
    }

    else if (sc.layout === "calendar_blast") {
      // Real SPHEREx eruption plate + calm EXPECTED: YEARS card blasted rotating off-screen -> glowing 7 DAYS!
      const hitT = sc.hit_t ?? (sc.t0 + 1.4);
      const after = t >= hitT;
      const blastP = after ? easeOut3((t - hitT) / 0.55) : 0;
      const img = IMGS[after ? (sc.asset_after || sc.asset) : sc.asset];
      const cw = 600, ch = 460, cy0 = 675;
      ctx.save();
      ctx.translate(CX, cy0 + driftY * 0.3);
      if (after) {
        const scBump = 1 + (1 - blastP) * 0.14;
        ctx.scale(scBump, scBump);
      }
      ctx.shadowColor = after ? "#FFAA28" : "#6A82B5";
      ctx.shadowBlur = after ? 50 * (1 + bass * 0.5) : 22;
      roundRectPath(ctx, -cw / 2, -ch / 2, cw, ch, 22);
      ctx.save(); ctx.clip();
      if (img) drawCover(ctx, img, -cw / 2, -ch / 2, cw, ch, after ? lerp(1.0, 1.24, blastP) : zoom, fx, fy);
      ctx.restore();
      ctx.strokeStyle = after ? "#FFC642" : "#7E94C4"; ctx.lineWidth = 4; ctx.stroke();
      if (after && sc.tag_after) drawTag(ctx, cw / 2 - 14, -ch / 2 + 14, sc.tag_after);
      else if (!after && sc.tag) drawTag(ctx, cw / 2 - 14, -ch / 2 + 14, sc.tag);
      ctx.restore();

      // Revealed "after" card underneath as "before" card blasts away!
      if (after) {
        const kp = easeOutBack((t - hitT) / 0.42);
        ctx.save();
        ctx.translate(CX, 1075);
        ctx.scale(lerp(0.65, 1.0, clamp(kp, 0, 1.12)), lerp(0.65, 1.0, clamp(kp, 0, 1.12)));
        ctx.shadowColor = "#FF8C24"; ctx.shadowBlur = 42;
        roundRectPath(ctx, -220, -90, 440, 180, 20);
        ctx.fillStyle = "#FFF4DA"; ctx.fill();
        ctx.shadowBlur = 0;
        ctx.save(); roundRectPath(ctx, -220, -90, 440, 180, 20); ctx.clip();
        ctx.fillStyle = "#DC3C20"; ctx.fillRect(-220, -90, 440, 52); ctx.restore();
        ctx.strokeStyle = "#FF8F22"; ctx.lineWidth = 4; roundRectPath(ctx, -220, -90, 440, 180, 20); ctx.stroke();
        drawTextFitted(ctx, sc.after_label || "ACTUAL", 0, -64, 380, 26, "Bold", "#FFF7EB", "center", false);
        drawTextFitted(ctx, sc.after_value || "", 0, 22, 380, 82, "Disp", "#1D1310", "center", false);
        ctx.restore();
      }
      // Flying "before" card blasting rightward with spin!
      if (blastP < 0.98) {
        ctx.save();
        ctx.translate(CX + blastP * 760, 1075 - blastP * 220);
        ctx.rotate(blastP * 0.65);
        ctx.globalAlpha = 1 - blastP;
        roundRectPath(ctx, -240, -82, 480, 164, 18);
        ctx.fillStyle = "#E6EAF2"; ctx.fill();
        ctx.save(); roundRectPath(ctx, -240, -82, 480, 164, 18); ctx.clip();
        ctx.fillStyle = "#485878"; ctx.fillRect(-240, -82, 480, 48); ctx.restore();
        drawTextFitted(ctx, sc.before_label || "EXPECTED", 0, -58, 420, 24, "Bold", "#F0F4FF", "center", false);
        drawTextFitted(ctx, sc.before_value || "", 0, 18, 420, 62, "Disp", "#283248", "center", false);
        ctx.restore();
      }
      const aftHdr = after ? { ...sc, kicker: sc.kicker_after || sc.kicker, headline: sc.headline_after || sc.headline, accent: sc.accent_after || sc.accent } : sc;
      drawHeader(ctx, aftHdr, after ? 1.0 : local, bass);
      drawCredit(ctx, sc.credit);
    }

    else if (sc.layout === "quote_card") {
      // Dramatic framed eruption plate + glowing editorial pull-quote (verbatim + accurate affiliation!)
      const img = IMGS[sc.asset];
      const cw = 900, ch = 500, cy0 = 670;
      ctx.save();
      ctx.translate(CX, cy0 + driftY * 0.35);
      ctx.shadowColor = "#FF6D2E"; ctx.shadowBlur = 45 + bass * 30;
      roundRectPath(ctx, -cw / 2, -ch / 2, cw, ch, 22);
      ctx.save(); ctx.clip();
      if (img) drawCover(ctx, img, -cw / 2, -ch / 2, cw, ch, zoom, fx, fy);
      ctx.restore();
      ctx.strokeStyle = "#FF8C42"; ctx.lineWidth = 3.5; ctx.stroke();
      if (sc.tag) drawTag(ctx, cw / 2 - 14, -ch / 2 + 14, sc.tag);
      ctx.restore();

      const kq = easeOut3((local - 0.18) / 0.42);
      ctx.save();
      ctx.globalAlpha = kq;
      ctx.translate(0, (1 - kq) * 28);
      // Glowing left quote accent bar (NO heavy box!)
      ctx.fillStyle = "#FFAE33";
      roundRectPath(ctx, 98, 998, 8, 170, 4); ctx.fill();
      const lines = sc.quote_lines || [];
      lines.forEach((ql, idx) => drawTextFitted(ctx, ql, 132, 1038 + idx * 52, W - 260, 42, "Bold", "#FFF2DA", "left", true));
      if (sc.author) drawTextFitted(ctx, sc.author, 132, 1148, W - 260, 26, "Body", "#FFC678", "left", true);
      ctx.restore();
      drawHeader(ctx, sc, local, bass);
      drawCredit(ctx, sc.credit);
    }

    else {
      // title layout — pure kinetic display type over parallax starfield
      drawHeader(ctx, sc, local, bass);
      if (sc.note) drawTextFitted(ctx, sc.note, CX, 780, W - 150, 48, "Bold", ACCENT, "center", true);
      drawCredit(ctx, sc.credit);
    }
  }

  function renderCaptions(ctx, t) {
    const ch = CAPS.find(c => t >= c.t0 - 0.04 && t <= c.t1 + 0.05);
    if (!ch) return;
    const words = ch.words;
    const fontSize = 60;
    ctx.font = `900 ${fontSize}px "Disp"`;
    const spaceW = ctx.measureText("M").width * 0.44;
    const widths = words.map(w => ctx.measureText(w.w.toUpperCase()).width);
    const totalW = widths.reduce((a, b) => a + b, 0) + spaceW * (words.length - 1);
    const maxW = W - 180;
    const fitScale = totalW > maxW ? maxW / totalW : 1.0;

    let x = CX - (totalW * fitScale) / 2;
    const y = 1438;
    ctx.save();
    ctx.textBaseline = "middle";
    ctx.textAlign = "center";
    for (let i = 0; i < words.length; i++) {
      const w = words[i];
      const active = t >= w.s - 0.02 && t <= w.e + 0.08;
      const done = t > w.e + 0.08;
      const clean = w.w.toLowerCase().replace(/[^a-z0-9]/g, "");
      const isNum = /\d/.test(clean);
      const isHl = HL.has(clean) || isNum;
      const ww = widths[i] * fitScale;
      const cx = x + ww / 2;
      const popAmt = fitScale < 0.85 ? 0.03 : 0.06;
      const pop = active ? 1 + popAmt * easeOut3(Math.min(1, (t - w.s + 0.02) / 0.08)) : 1.0;

      ctx.save();
      ctx.translate(cx, y);
      ctx.scale(fitScale * pop, fitScale * pop);
      ctx.font = `900 ${fontSize}px "Disp"`;
      ctx.shadowColor = active ? (isHl ? "rgba(255,174,51,0.75)" : "rgba(0,0,0,0.95)") : "rgba(0,0,0,0.92)";
      ctx.shadowBlur = active ? 22 : 12;
      ctx.shadowOffsetY = 4;
      ctx.fillStyle = active ? (isHl ? ACCENT : "#FFFFFF") : (done ? (isHl ? "#FFD68A" : "#E5ECF6") : "rgba(220,230,245,0.68)");
      ctx.fillText(w.w.toUpperCase(), 0, 0);
      ctx.restore();
      x += ww + spaceW * fitScale;
    }
    ctx.restore();
  }

  function renderAt(t) {
    t = clamp(t, 0, DUR);
    const frameIdx = Math.round(t * FPS);
    const bass = envAt(ENV.bass, t);
    const [sc, idx] = sceneAt(t);
    const local = t - sc.t0;
    const prog = clamp(local / Math.max(0.05, sc.t1 - sc.t0));

    // Whip/transition energy (first 0.28s of scene)
    const trDur = sc.transition === "cut" ? 0 : 0.28;
    const trP = trDur > 0 ? clamp(local / trDur) : 1;
    const whipVel = trP < 1 && (sc.transition === "whip_up" || sc.transition === "whip_left" || sc.transition === "zoom_through")
      ? Math.sin(trP * Math.PI) : 0;

    // Impact shake on scene twist/flash/hit_t
    let shakeX = 0, shakeY = 0;
    const hits = [0.02, S.twist_t, sc.hit_t].filter(v => v != null && t >= v && t - v < 0.34);
    for (const h of hits) {
      const d = t - h;
      const amp = 14 * Math.exp(-d * 11);
      shakeX += Math.sin(d * 88) * amp;
      shakeY += Math.cos(d * 73) * amp;
    }

    renderBackground(t, sc, whipVel, bass);

    stC.clearRect(0, 0, W, H);
    stC.save();
    stC.translate(shakeX, shakeY);
    if (trP < 1) {
      const e = easeOut3(trP);
      if (sc.transition === "whip_up") stC.translate(0, (1 - e) * 180);
      else if (sc.transition === "whip_left") stC.translate((1 - e) * 240, 0);
      else if (sc.transition === "zoom_through") {
        const zs = lerp(1.18, 1.0, e);
        stC.translate(CX, H / 2); stC.scale(zs, zs); stC.translate(-CX, -H / 2);
      }
      stC.globalAlpha = lerp(0.15, 1.0, e);
    }
    renderSceneContent(stC, sc, t, local, prog, bass);
    stC.restore();

    // HUD: kinetic word-pop captions + crisp vignette + seeded film grain tile
    hudC.clearRect(0, 0, W, H);
    renderCaptions(hudC, t);

    // Vignette
    const vig = hudC.createRadialGradient(CX, H * 0.48, H * 0.32, CX, H * 0.48, H * 0.72);
    vig.addColorStop(0, "rgba(0,0,0,0)");
    vig.addColorStop(1, "rgba(0,0,0,0.46)");
    hudC.fillStyle = vig;
    hudC.fillRect(0, 0, W, H);

    // Seeded grain tile (deterministic offset per frame!)
    const tile = GRAIN_TILES[frameIdx % 4];
    const gx0 = ((frameIdx * 37) % 192), gy0 = ((frameIdx * 53) % 192);
    const pat = hudC.createPattern(tile, "repeat");
    hudC.save();
    hudC.translate(-gx0, -gy0);
    hudC.fillStyle = pat;
    hudC.fillRect(gx0, gy0, W, H);
    hudC.restore();

    // Subtle thin progress bar along very top
    hudC.fillStyle = "rgba(255,255,255,0.14)";
    hudC.fillRect(0, 0, W, 6);
    hudC.fillStyle = ACCENT;
    hudC.fillRect(0, 0, W * (t / DUR), 6);

    // Pre-twist (230ms) & pre-climax (280ms) true silent blackouts synced 1:1 with studio/mixer.py!
    let blk = 0;
    if (S.twist_t != null && t >= S.twist_t - 0.23 && t < S.twist_t - 0.01) blk = 0.96;
    if (S.climax_t != null && t >= S.climax_t - 0.28 && t < S.climax_t - 0.01) blk = 0.96;
    blackEl.style.opacity = blk.toFixed(3);

    // Flash bloom on hook + twist + hit_t
    let fl = 0;
    if (t < 0.16) fl = Math.max(fl, (1 - t / 0.16) * 0.45);
    if (S.twist_t != null && t >= S.twist_t && t - S.twist_t < 0.26) fl = Math.max(fl, (1 - (t - S.twist_t) / 0.26) * 0.72);
    if (sc.hit_t != null && t >= sc.hit_t && t - sc.hit_t < 0.22) fl = Math.max(fl, (1 - (t - sc.hit_t) / 0.22) * 0.62);
    flashEl.style.opacity = fl.toFixed(3);
  }

  // Register readiness + paused GSAP master timeline for HyperFrames hf-seek protocol
  window.__hf = window.__hf || {};
  window.__hf.buildReady = window.__hf.buildReady || {};
  let ready = false;
  const imgPromises = Object.entries(S.assets || {}).map(([id, rel]) => new Promise((ok, bad) => {
    const im = new Image();
    im.onload = () => { IMGS[id] = im; ok(); };
    im.onerror = () => bad(new Error("asset failed: " + rel));
    im.src = rel;
  }));
  window.__hf.buildReady["short"] = Promise.all([
    Promise.all(imgPromises),
    document.fonts.load('72px "Disp"'),
    document.fonts.load('36px "Bold"'),
    document.fonts.load('24px "Body"'),
  ]).then(([, fD, fB]) => {
    if (!fD.length || !fB.length) throw new Error("short stage fonts failed to load");
    ready = true;
    renderAt(0);
    const tl = gsap.timeline({ paused: true });
    tl.to({}, { duration: DUR, ease: "none" }, 0);
    window.__timelines = window.__timelines || {};
    window.__timelines["root"] = tl;
  });
  window.addEventListener("hf-seek", (e) => { if (ready) renderAt(e.detail.time); });
})();
