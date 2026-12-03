/* AI 运动视频教练 · Frontend Studio & Sci-Fi HUD Renderer */

const STORAGE_KEY = "ai_motion_coach_cfg_v1";

const state = {
  demoAssets: {
    stage1: "/assets/stage1_original.png",
    stage2: "/assets/stage2_reconstructed.png",
    stage3: "/assets/stage3_scifi_coach.png",
  },
  styles: [],
  selectedStyle: "nike_dramatic",
  demoAnalysis: null,

  // Studio working state
  keyframes: [], // [{ label, timestamp, needs_coaching, image_base64 }]
  activeKfIndex: 0,
  originalImageSrc: null,
  reconstructedImageSrc: null,
  originalImgEl: null,
  reconstructedImgEl: null,
  analysis: null,
  dragJointKey: null,
  sliderPct: 50,
  pulsePhase: 0,

  // MiniMax-H3 Real Video Demo state
  h3Demo: null,
  h3SyncVideos: [],
  h3SyncPlaying: false,
  h3SyncSeeking: false,

  // V2 2-Minute Dual-Mode & V3 Realistic state
  v2Demo: null,
  v3Demo: null,
  v3CoachSeg: "all",
  v3CoachMergedMode: false,
  v3CoachSeeking: false,
};

const $ = (id) => document.getElementById(id);

function showToast(msg) {
  const box = $("toastBox");
  box.textContent = msg;
  box.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => box.classList.add("hidden"), 2800);
}

function getApiConfig() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
  } catch {
    return {};
  }
}

function saveApiConfig(cfg) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(cfg));
  updateApiModePill();
}

function updateApiModePill() {
  const cfg = getApiConfig();
  const pill = $("apiModePill");
  if (cfg.apiKey && cfg.apiKey.trim()) {
    pill.textContent = `实时 API (${cfg.visionModel || "gpt-4o"})`;
    pill.classList.add("live");
  } else {
    pill.textContent = "本地演示模式";
    pill.classList.remove("live");
  }
}

function loadImage(src) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => resolve(img);
    img.onerror = reject;
    img.src = src;
  });
}

function computeJointAngleDeg(a, b, c) {
  if (!a || !b || !c) return null;
  const v1x = a.x - b.x;
  const v1y = a.y - b.y;
  const v2x = c.x - b.x;
  const v2y = c.y - b.y;
  const dot = v1x * v2x + v1y * v2y;
  const mag1 = Math.hypot(v1x, v1y);
  const mag2 = Math.hypot(v2x, v2y);
  if (mag1 < 1e-5 || mag2 < 1e-5) return null;
  const cos = Math.max(-1, Math.min(1, dot / (mag1 * mag2)));
  return Math.round((Math.acos(cos) * 180) / Math.PI);
}

/* ==================== SCI-FI HUD VECTOR RENDERER ==================== */
function drawSciFiHud(ctx, width, height, analysis, options = {}) {
  if (!analysis || !analysis.joints) return;
  const {
    showSkeleton = true,
    showProtractor = true,
    showTrajectory = true,
    showCallouts = true,
    pulse = 0.5,
    interactiveHints = false,
  } = options;

  const j = analysis.joints;
  const toPx = (pt) => ({ x: pt.x * width, y: pt.y * height });
  const scale = width / 1280;

  ctx.save();

  // 1. Subtle corner viewfinder brackets + top-left HUD pill
  const pad = 20 * scale;
  const brk = 22 * scale;
  ctx.strokeStyle = "rgba(0, 240, 255, 0.55)";
  ctx.lineWidth = 2 * scale;
  const corners = [
    [pad, pad + brk, pad, pad, pad + brk, pad],
    [width - pad - brk, pad, width - pad, pad, width - pad, pad + brk],
    [pad, height - pad - brk, pad, height - pad, pad + brk, height - pad],
    [width - pad - brk, height - pad, width - pad, height - pad, width - pad, height - pad - brk],
  ];
  corners.forEach(([x1, y1, x2, y2, x3, y3]) => {
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.lineTo(x3, y3);
    ctx.stroke();
  });

  // Top-left status pill
  const pillW = 305 * scale;
  const pillH = 34 * scale;
  ctx.fillStyle = "rgba(6, 11, 24, 0.72)";
  ctx.strokeStyle = "rgba(0, 240, 255, 0.55)";
  ctx.lineWidth = 1.2 * scale;
  roundRect(ctx, pad + 10 * scale, pad + 8 * scale, pillW, pillH, 17 * scale);
  ctx.fill();
  ctx.stroke();

  ctx.fillStyle = "#00F0FF";
  ctx.beginPath();
  ctx.arc(pad + 27 * scale, pad + 25 * scale, 4.2 * scale, 0, Math.PI * 2);
  ctx.fill();

  ctx.fillStyle = "#E2E8F0";
  ctx.font = `600 ${Math.round(12.5 * scale)}px "PingFang SC", sans-serif`;
  ctx.textBaseline = "middle";
  ctx.fillText(
    `AI 运动教练 // ${analysis.sport || "动作指导"}`,
    pad + 39 * scale,
    pad + 25.5 * scale
  );

  // 2. Ballistic Shot Trajectory Arcs
  if (showTrajectory && analysis.trajectory) {
    const drawCurve = (pts, color, dash, lw, glow) => {
      if (!pts || pts.length < 3) return;
      const p0 = toPx(pts[0]);
      const p1 = toPx(pts[1]);
      const p2 = toPx(pts[2]);
      ctx.save();
      ctx.strokeStyle = color;
      ctx.lineWidth = lw * scale;
      ctx.setLineDash(dash.map((d) => d * scale));
      if (glow) {
        ctx.shadowColor = color;
        ctx.shadowBlur = 12 * scale;
      }
      ctx.beginPath();
      ctx.moveTo(p0.x, p0.y);
      ctx.quadraticCurveTo(p1.x, p1.y, p2.x, p2.y);
      ctx.stroke();
      ctx.restore();
    };

    drawCurve(analysis.trajectory.current_pts, "rgba(255, 107, 0, 0.72)", [6, 7], 2.2, false);
    drawCurve(analysis.trajectory.optimal_pts, "#00F0FF", [10, 7], 3.2, true);
  }

  // 3. Holographic Skeletal Wireframe + Reticles
  if (showSkeleton) {
    const chains = [
      ["shoulder", "elbow", "wrist"],
      ["shoulder", "hip", "knee", "ankle"],
    ];
    ctx.save();
    ctx.strokeStyle = "#00F0FF";
    ctx.lineWidth = 2.6 * scale;
    ctx.shadowColor = "#00F0FF";
    ctx.shadowBlur = 12 * scale;
    chains.forEach((chain) => {
      const pts = chain.map((k) => j[k]).filter(Boolean).map(toPx);
      if (pts.length < 2) return;
      ctx.beginPath();
      ctx.moveTo(pts[0].x, pts[0].y);
      for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i].x, pts[i].y);
      ctx.stroke();
    });
    ctx.restore();

    // Draw joint reticles (skip face/head center to never cover face)
    Object.entries(j).forEach(([key, pt]) => {
      if (!pt || key === "head") return;
      const p = toPx(pt);
      const isWarn = key === "elbow";
      const col = isWarn ? "#FF6B00" : "#00F0FF";
      const rOuter = (11 + 2.5 * Math.sin(pulse * Math.PI * 2)) * scale;

      ctx.save();
      ctx.strokeStyle = col;
      ctx.lineWidth = 1.6 * scale;
      ctx.shadowColor = col;
      ctx.shadowBlur = 10 * scale;
      ctx.beginPath();
      ctx.arc(p.x, p.y, rOuter, 0, Math.PI * 2);
      ctx.stroke();

      ctx.fillStyle = "#FFFFFF";
      ctx.beginPath();
      ctx.arc(p.x, p.y, (interactiveHints ? 4.8 : 3.5) * scale, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    });
  }

  // 4. Neon Amber Warning Angle Protractor at Elbow
  const liveElbowDeg = computeJointAngleDeg(j.shoulder, j.elbow, j.wrist) || 108;
  if (showProtractor && j.elbow && j.shoulder && j.wrist) {
    const pe = toPx(j.elbow);
    const ps = toPx(j.shoulder);
    const pw = toPx(j.wrist);
    const a1 = Math.atan2(ps.y - pe.y, ps.x - pe.x);
    const a2 = Math.atan2(pw.y - pe.y, pw.x - pe.x);

    const radius = 56 * scale;
    ctx.save();
    ctx.strokeStyle = "#FF6B00";
    ctx.fillStyle = "rgba(255, 107, 0, 0.14)";
    ctx.lineWidth = 2.4 * scale;
    ctx.shadowColor = "#FF6B00";
    ctx.shadowBlur = 12 * scale;

    // Choose shorter sweep direction
    let diff = a2 - a1;
    while (diff > Math.PI) diff -= Math.PI * 2;
    while (diff < -Math.PI) diff += Math.PI * 2;
    const anticlockwise = diff < 0;

    ctx.beginPath();
    ctx.moveTo(pe.x, pe.y);
    ctx.arc(pe.x, pe.y, radius, a1, a2, anticlockwise);
    ctx.closePath();
    ctx.fill();

    ctx.beginPath();
    ctx.arc(pe.x, pe.y, radius + 12 * scale, -Math.PI * 0.45, Math.PI * 0.48);
    ctx.stroke();

    // Tick marks along outer protractor
    for (let t = -4; t <= 4; t++) {
      const ang = t * 0.18;
      const rIn = (radius + 6) * scale;
      const rOut = (radius + 14) * scale;
      ctx.beginPath();
      ctx.moveTo(pe.x + Math.cos(ang) * rIn, pe.y + Math.sin(ang) * rIn);
      ctx.lineTo(pe.x + Math.cos(ang) * rOut, pe.y + Math.sin(ang) * rOut);
      ctx.stroke();
    }

    // Angle readout badge
    ctx.fillStyle = "#FF8C38";
    ctx.font = `700 ${Math.round(19 * scale)}px ui-monospace, Menlo, monospace`;
    ctx.fillText(`${liveElbowDeg}° → 90°`, pe.x + 82 * scale, pe.y + 4 * scale);
    ctx.restore();
  }

  // 5. Crisp Vector Chinese Coaching Callout Panels
  if (showCallouts && Array.isArray(analysis.callouts)) {
    analysis.callouts.forEach((c) => {
      const anchorPt = j[c.anchor_joint];
      if (!anchorPt || !c.box_pos) return;
      const anchor = toPx(anchorPt);
      const boxX = c.box_pos.x * width;
      const boxY = c.box_pos.y * height;
      const boxW = 330 * scale;
      const boxH = 92 * scale;
      const isWarn = c.status === "warn";
      const accent = isWarn ? "#FF6B00" : "#00F0FF";

      // Leader line
      ctx.save();
      ctx.strokeStyle = accent;
      ctx.lineWidth = 1.6 * scale;
      ctx.beginPath();
      ctx.moveTo(anchor.x + 12 * scale, anchor.y);
      ctx.lineTo(boxX - 18 * scale, boxY + 24 * scale);
      ctx.lineTo(boxX, boxY + 24 * scale);
      ctx.stroke();

      ctx.fillStyle = accent;
      ctx.beginPath();
      ctx.arc(boxX, boxY + 24 * scale, 3.5 * scale, 0, Math.PI * 2);
      ctx.fill();

      // Translucent glass card
      ctx.fillStyle = "rgba(6, 12, 26, 0.80)";
      ctx.strokeStyle = isWarn ? "rgba(255, 107, 0, 0.65)" : "rgba(0, 240, 255, 0.55)";
      ctx.lineWidth = 1.4 * scale;
      roundRect(ctx, boxX, boxY, boxW, boxH, 10 * scale);
      ctx.fill();
      ctx.stroke();

      // Left accent stripe
      ctx.fillStyle = accent;
      roundRect(ctx, boxX, boxY + 8 * scale, 4 * scale, boxH - 16 * scale, 2 * scale);
      ctx.fill();

      // Title + metric
      ctx.fillStyle = accent;
      ctx.font = `700 ${Math.round(13 * scale)}px "PingFang SC", sans-serif`;
      ctx.fillText(c.title || "动作指导", boxX + 14 * scale, boxY + 22 * scale);

      const metricText =
        c.id === "elbow_fix" ? `当前 ${liveElbowDeg}° → 目标 90°` : c.metric || "";
      ctx.fillStyle = "#F8FAFC";
      ctx.font = `700 ${Math.round(12 * scale)}px ui-monospace, "PingFang SC", sans-serif`;
      ctx.fillText(metricText, boxX + 14 * scale, boxY + 45 * scale);

      ctx.fillStyle = "#CBD5E1";
      ctx.font = `400 ${Math.round(11.5 * scale)}px "PingFang SC", sans-serif`;
      const cueText = truncateText(c.cue || c.detail || "", 26);
      ctx.fillText(cueText, boxX + 14 * scale, boxY + 69 * scale);
      ctx.restore();
    });
  }

  ctx.restore();
}

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function truncateText(str, maxLen) {
  if (!str) return "";
  return str.length > maxLen ? `${str.slice(0, maxLen)}…` : str;
}

/* ==================== SHOWCASE COMPARE VIEW ==================== */
const LAYER_LABELS = {
  stage1: "Stage 1 · 手机原片帧",
  stage2: "Stage 2 · 保姿美图重构",
  stage3_ai: "Stage 3 · 科幻特效 (AI生图版)",
  stage3_hud: "Stage 3+ · 矢量科幻 HUD (中文版)",
};

function renderCompareHudOverlay(side, mode) {
  const canvas = $(side === "left" ? "leftHudCanvas" : "rightHudCanvas");
  const rect = $("compareViewport").getBoundingClientRect();
  const w = Math.max(640, Math.round(rect.width || 1280));
  const h = Math.round((w * 9) / 16);
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, w, h);
  if (mode === "stage3_hud" && state.demoAnalysis) {
    drawSciFiHud(ctx, w, h, state.demoAnalysis, { pulse: state.pulsePhase });
  }
}

function updateCompareSide(side, mode) {
  const img = $(side === "left" ? "leftLayerImg" : "rightLayerImg");
  const tag = $(side === "left" ? "leftLayerTag" : "rightLayerTag");
  tag.textContent = LAYER_LABELS[mode] || mode;

  let src = state.demoAssets.stage1;
  if (mode === "stage2" || mode === "stage3_hud") src = state.demoAssets.stage2;
  if (mode === "stage3_ai") src = state.demoAssets.stage3;
  img.onload = () => renderCompareHudOverlay(side, mode);
  img.src = src;
  if (img.complete) renderCompareHudOverlay(side, mode);
}

function setSliderPercent(pct) {
  const clamped = Math.max(2, Math.min(98, pct));
  state.sliderPct = clamped;
  $("compareLeftLayer").style.clipPath = `inset(0 ${100 - clamped}% 0 0)`;
  $("compareDivider").style.left = `${clamped}%`;
}

function initCompareSlider() {
  const viewport = $("compareViewport");
  let dragging = false;

  const updateFromClientX = (clientX) => {
    const rect = viewport.getBoundingClientRect();
    if (!rect.width) return;
    const pct = ((clientX - rect.left) / rect.width) * 100;
    setSliderPercent(pct);
  };

  viewport.addEventListener("mousedown", (e) => {
    dragging = true;
    updateFromClientX(e.clientX);
  });
  window.addEventListener("mousemove", (e) => {
    if (dragging) updateFromClientX(e.clientX);
  });
  window.addEventListener("mouseup", () => {
    dragging = false;
  });

  viewport.addEventListener(
    "touchstart",
    (e) => {
      dragging = true;
      if (e.touches[0]) updateFromClientX(e.touches[0].clientX);
    },
    { passive: true }
  );
  window.addEventListener(
    "touchmove",
    (e) => {
      if (dragging && e.touches[0]) updateFromClientX(e.touches[0].clientX);
    },
    { passive: true }
  );
  window.addEventListener("touchend", () => {
    dragging = false;
  });

  $("leftLayerSelect").addEventListener("change", (e) => updateCompareSide("left", e.target.value));
  $("rightLayerSelect").addEventListener("change", (e) => updateCompareSide("right", e.target.value));
}

/* ==================== STUDIO WORKSPACE ==================== */
function renderStyleOptions() {
  const grid = $("styleOptionGrid");
  grid.innerHTML = "";
  state.styles.forEach((st) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `style-option ${state.selectedStyle === st.id ? "active" : ""}`;
    btn.innerHTML = `
      <div class="style-opt-top">
        <span>${st.name}</span>
        <span class="style-opt-tag">${st.tag}</span>
      </div>
      <div class="style-opt-desc">${st.description}</div>
    `;
    btn.addEventListener("click", () => {
      state.selectedStyle = st.id;
      renderStyleOptions();
    });
    grid.appendChild(btn);
  });
}

function renderDiagnosisCards(analysis) {
  if (!analysis) return;
  $("diagSportTitle").textContent = `${analysis.sport || "运动动作"} · ${analysis.phase || "关键帧"}`;
  $("diagScoreBadge").textContent = `${analysis.score ?? "--"} / 100`;
  $("diagSummaryText").textContent = analysis.summary || "";

  const liveDeg = analysis.joints
    ? computeJointAngleDeg(analysis.joints.shoulder, analysis.joints.elbow, analysis.joints.wrist)
    : null;

  const container = $("diagCalloutsContainer");
  container.innerHTML = "";
  (analysis.callouts || []).forEach((c) => {
    const card = document.createElement("div");
    card.className = `diag-card ${c.status === "warn" ? "warn" : ""}`;
    const metric = c.id === "elbow_fix" && liveDeg ? `ELBOW: ${liveDeg}° → 90°` : c.metric || "";
    card.innerHTML = `
      <div class="diag-card-top">
        <span>${c.title}</span>
        <span class="diag-metric">${metric}</span>
      </div>
      <p class="diag-detail">${c.detail || ""}</p>
      <div class="diag-cue">${c.cue || ""}</div>
    `;
    container.appendChild(card);
  });
}

function renderStudioCanvas() {
  const canvas = $("studioCanvas");
  const ctx = canvas.getContext("2d");
  const useReconstructed = $("chkShowBaseReconstructed").checked && state.reconstructedImgEl;
  const baseImg = useReconstructed ? state.reconstructedImgEl : state.originalImgEl;

  const targetW = 1280;
  const targetH = 720;
  if (canvas.width !== targetW || canvas.height !== targetH) {
    canvas.width = targetW;
    canvas.height = targetH;
  }

  ctx.fillStyle = "#030610";
  ctx.fillRect(0, 0, targetW, targetH);

  if (baseImg) {
    // Letterbox-fit image inside 16:9 canvas while keeping aspect ratio
    const imgRatio = baseImg.naturalWidth / Math.max(1, baseImg.naturalHeight);
    const canvasRatio = targetW / targetH;
    let drawW = targetW;
    let drawH = targetH;
    let offX = 0;
    let offY = 0;
    if (imgRatio > canvasRatio) {
      drawH = targetW / imgRatio;
      offY = (targetH - drawH) / 2;
    } else {
      drawW = targetH * imgRatio;
      offX = (targetW - drawW) / 2;
    }
    ctx.drawImage(baseImg, offX, offY, drawW, drawH);
  } else {
    ctx.fillStyle = "#64748B";
    ctx.font = '600 22px "PingFang SC", sans-serif';
    ctx.textAlign = "center";
    ctx.fillText("请上传视频 / 图片，或点击左侧「加载演示篮球跳投样本」", targetW / 2, targetH / 2);
    ctx.textAlign = "left";
    return;
  }

  if (state.analysis) {
    drawSciFiHud(ctx, targetW, targetH, state.analysis, {
      showSkeleton: $("chkHudSkeleton").checked,
      showProtractor: $("chkHudProtractor").checked,
      showTrajectory: $("chkHudTrajectory").checked,
      showCallouts: $("chkHudCallouts").checked,
      pulse: state.pulsePhase,
      interactiveHints: true,
    });
  }
}

async function setStudioBaseImages(originalSrc, reconstructedSrc = null) {
  state.originalImageSrc = originalSrc;
  state.reconstructedImageSrc = reconstructedSrc;
  state.originalImgEl = originalSrc ? await loadImage(originalSrc) : null;
  state.reconstructedImgEl = reconstructedSrc ? await loadImage(reconstructedSrc) : null;
  renderStudioCanvas();
}

function renderKeyframeStrip() {
  const strip = $("keyframeStrip");
  const list = $("keyframeList");
  if (!state.keyframes.length) {
    strip.classList.add("hidden");
    return;
  }
  strip.classList.remove("hidden");
  list.innerHTML = "";
  state.keyframes.forEach((kf, idx) => {
    const item = document.createElement("div");
    item.className = `kf-item ${idx === state.activeKfIndex ? "active" : ""}`;
    item.innerHTML = `
      <img src="${kf.image_base64}" alt="${kf.label}" />
      <div class="kf-meta">
        <span class="kf-label">${kf.label}</span>
        <button type="button" class="kf-coach-toggle ${kf.needs_coaching ? "flagged" : ""}">
          ${kf.needs_coaching ? "★ 需教练指导" : "标记为指导帧"}
        </button>
      </div>
    `;
    item.querySelector("img").addEventListener("click", async () => {
      state.activeKfIndex = idx;
      renderKeyframeStrip();
      await setStudioBaseImages(kf.image_base64, null);
      $("studioStatusText").textContent = `已切换至 ${kf.label}，可点击「AI 动作诊断」或「保姿美图重构」`;
    });
    item.querySelector(".kf-coach-toggle").addEventListener("click", (e) => {
      e.stopPropagation();
      kf.needs_coaching = !kf.needs_coaching;
      renderKeyframeStrip();
    });
    list.appendChild(item);
  });
}

async function extractVideoFramesClientFallback(file) {
  const url = URL.createObjectURL(file);
  const video = document.createElement("video");
  video.muted = true;
  video.playsInline = true;
  video.src = url;
  await new Promise((resolve, reject) => {
    video.onloadedmetadata = resolve;
    video.onerror = reject;
  });

  const duration = Math.max(0.5, video.duration || 3);
  const frames = [];
  const count = 6;
  const c = document.createElement("canvas");
  c.width = Math.min(1280, video.videoWidth || 1280);
  c.height = Math.round((c.width * (video.videoHeight || 720)) / Math.max(1, video.videoWidth || 1280));
  const ctx = c.getContext("2d");

  for (let i = 0; i < count; i++) {
    const t = (duration * (i + 0.5)) / count;
    video.currentTime = t;
    await new Promise((r) => {
      video.onseeked = r;
    });
    ctx.drawImage(video, 0, 0, c.width, c.height);
    frames.push({
      index: i,
      timestamp: Number(t.toFixed(2)),
      label: `关键帧 #${String(i + 1).padStart(2, "0")} (${t.toFixed(1)}s)`,
      needs_coaching: i === 2 || i === 3,
      image_base64: c.toDataURL("image/png"),
    });
  }
  URL.revokeObjectURL(url);
  return { duration: Number(duration.toFixed(2)), frames };
}

async function handleFileUpload(file) {
  if (!file) return;
  if (file.type.startsWith("image/")) {
    const reader = new FileReader();
    reader.onload = async () => {
      state.keyframes = [];
      renderKeyframeStrip();
      state.analysis = null;
      await setStudioBaseImages(reader.result, null);
      $("studioStatusText").textContent = `已导入图片：${file.name}（点击「AI 动作诊断」与「保姿美图重构」）`;
      showToast("图片已导入工作台");
    };
    reader.readAsDataURL(file);
    return;
  }

  if (file.type.startsWith("video/") || /\.(mp4|mov|webm|m4v)$/i.test(file.name)) {
    $("studioStatusText").textContent = `正在抽取视频关键帧：${file.name} ...`;
    try {
      const buf = await file.arrayBuffer();
      const resp = await fetch("/api/extract-frames", {
        method: "POST",
        headers: {
          "Content-Type": "application/octet-stream",
          "X-Filename": encodeURIComponent(file.name),
        },
        body: buf,
      });
      if (!resp.ok) throw new Error(await resp.text());
      const data = await resp.json();
      state.keyframes = data.frames || [];
      $("videoDurationLabel").textContent = `时长 ${data.duration}s · 共 ${state.keyframes.length} 帧`;
    } catch {
      const fallback = await extractVideoFramesClientFallback(file);
      state.keyframes = fallback.frames;
      $("videoDurationLabel").textContent = `时长 ${fallback.duration}s · 本地抽帧 ${state.keyframes.length} 帧`;
    }

    if (state.keyframes.length) {
      const coachIdx = Math.max(0, state.keyframes.findIndex((k) => k.needs_coaching));
      state.activeKfIndex = coachIdx;
      state.analysis = null;
      renderKeyframeStrip();
      await setStudioBaseImages(state.keyframes[coachIdx].image_base64, null);
      $("studioStatusText").textContent = `抽帧完成，已自动定位至「${state.keyframes[coachIdx].label}」`;
      showToast("视频关键帧提取成功");
    }
    return;
  }

  showToast("请上传常见视频（MP4/MOV/WebM）或图片（PNG/JPG）");
}

async function loadBasketballSample() {
  state.keyframes = [];
  renderKeyframeStrip();
  state.analysis = JSON.parse(JSON.stringify(state.demoAnalysis));
  await setStudioBaseImages(state.demoAssets.stage1, state.demoAssets.stage2);
  renderDiagnosisCards(state.analysis);
  $("studioStatusText").textContent = "已加载篮球跳投演示样本（Stage 1 原片 + Stage 2 保姿美图 + 矢量 HUD）";
  showToast("演示样本已加载，可拖动关节点微调");
}

async function runAnalyze() {
  const src = state.originalImageSrc;
  if (!src) {
    showToast("请先导入图片/视频或加载演示样本");
    return;
  }
  const btn = $("btnAnalyze");
  btn.disabled = true;
  btn.textContent = "AI 诊断分析中...";

  try {
    // Convert relative asset URL to data URL if needed
    const dataUrl = await ensureDataUrl(src);
    const cfg = getApiConfig();
    const resp = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        image_base64: dataUrl,
        sport_hint: $("sportHintInput").value.trim() || null,
        api_key: cfg.apiKey || null,
        base_url: cfg.baseUrl || null,
        model: cfg.visionModel || null,
      }),
    });
    const data = await resp.json();
    state.analysis = data.analysis;
    renderDiagnosisCards(state.analysis);
    renderStudioCanvas();
    if (data.warning) {
      showToast(data.warning);
    } else {
      showToast(data.mode === "live" ? "实时多模态动作诊断完成" : "本地 Demo 动作诊断完成");
    }
    $("studioStatusText").textContent = `动作诊断完成（${data.mode === "live" ? "Live VLM" : "Demo 引擎"}）`;
  } catch (err) {
    showToast(`分析失败: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "① AI 动作诊断（识别关节点与问题）";
  }
}

async function runReconstruct() {
  const src = state.originalImageSrc;
  if (!src) {
    showToast("请先导入图片/视频或加载演示样本");
    return;
  }
  const btn = $("btnReconstruct");
  btn.disabled = true;
  btn.textContent = "保姿美图重构中...";

  try {
    const dataUrl = await ensureDataUrl(src);
    const cfg = getApiConfig();
    const resp = await fetch("/api/reconstruct", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        image_base64: dataUrl,
        style_preset: state.selectedStyle,
        api_key: cfg.apiKey || null,
        base_url: cfg.baseUrl || null,
        image_model: cfg.imageModel || null,
      }),
    });
    const data = await resp.json();
    await setStudioBaseImages(state.originalImageSrc, data.image_base64);
    $("chkShowBaseReconstructed").checked = true;
    renderStudioCanvas();
    if (data.warning) {
      showToast(data.warning);
    } else {
      showToast(data.mode === "live" ? "AI 保姿美图重构完成" : "本地电影级保姿光影重构完成");
    }
    $("studioStatusText").textContent = `美图重构完成（${data.mode === "live" ? "Live 图像编辑" : "本地保姿光影引擎"}）`;
  } catch (err) {
    showToast(`重构失败: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "② 保姿美图重构（生成 Stage 2）";
  }
}

async function ensureDataUrl(src) {
  if (src.startsWith("data:")) return src;
  const img = await loadImage(src);
  const c = document.createElement("canvas");
  c.width = img.naturalWidth;
  c.height = img.naturalHeight;
  c.getContext("2d").drawImage(img, 0, 0);
  return c.toDataURL("image/png");
}

function initJointDragging() {
  const canvas = $("studioCanvas");

  const getNormCoords = (clientX, clientY) => {
    const rect = canvas.getBoundingClientRect();
    return {
      x: Math.max(0.02, Math.min(0.98, (clientX - rect.left) / rect.width)),
      y: Math.max(0.02, Math.min(0.98, (clientY - rect.top) / rect.height)),
    };
  };

  canvas.addEventListener("mousedown", (e) => {
    if (!state.analysis || !state.analysis.joints) return;
    const pos = getNormCoords(e.clientX, e.clientY);
    let bestKey = null;
    let bestDist = 0.035;
    Object.entries(state.analysis.joints).forEach(([key, pt]) => {
      if (!pt || key === "head") return;
      const d = Math.hypot(pt.x - pos.x, pt.y - pos.y);
      if (d < bestDist) {
        bestDist = d;
        bestKey = key;
      }
    });
    state.dragJointKey = bestKey;
  });

  window.addEventListener("mousemove", (e) => {
    if (!state.dragJointKey || !state.analysis) return;
    const pos = getNormCoords(e.clientX, e.clientY);
    state.analysis.joints[state.dragJointKey] = pos;
    if (state.dragJointKey === "ball" && state.analysis.trajectory) {
      if (state.analysis.trajectory.current_pts?.[0]) {
        state.analysis.trajectory.current_pts[0] = { ...pos };
      }
      if (state.analysis.trajectory.optimal_pts?.[0]) {
        state.analysis.trajectory.optimal_pts[0] = { ...pos };
      }
    }
    renderStudioCanvas();
    renderDiagnosisCards(state.analysis);
  });

  window.addEventListener("mouseup", () => {
    state.dragJointKey = null;
  });
}

function exportPng(withHud) {
  const useReconstructed = $("chkShowBaseReconstructed").checked && state.reconstructedImgEl;
  const baseImg = useReconstructed ? state.reconstructedImgEl : state.originalImgEl;
  if (!baseImg) {
    showToast("当前画布没有可导出的画面");
    return;
  }

  const c = document.createElement("canvas");
  c.width = baseImg.naturalWidth || 1280;
  c.height = baseImg.naturalHeight || 720;
  const ctx = c.getContext("2d");
  ctx.drawImage(baseImg, 0, 0, c.width, c.height);

  if (withHud && state.analysis) {
    drawSciFiHud(ctx, c.width, c.height, state.analysis, {
      showSkeleton: $("chkHudSkeleton").checked,
      showProtractor: $("chkHudProtractor").checked,
      showTrajectory: $("chkHudTrajectory").checked,
      showCallouts: $("chkHudCallouts").checked,
      pulse: 0.25,
    });
  }

  const link = document.createElement("a");
  link.download = withHud ? "ai_coach_scifi_hud.png" : "ai_coach_clean_reconstructed.png";
  link.href = c.toDataURL("image/png");
  link.click();
  showToast(withHud ? "已导出科幻指导帧 PNG" : "已导出纯净美图帧 PNG（可直接用于视频生成）");
}

async function copyVideoBundle() {
  const analysis = state.analysis || state.demoAnalysis;
  if (!analysis) {
    showToast("暂无动作分析数据");
    return;
  }
  const bundle = {
    sport: analysis.sport,
    phase: analysis.phase,
    score: analysis.score,
    restyle_prompt: analysis.restyle_prompt,
    video_gen_prompt: analysis.video_gen_prompt,
    coaching_callouts: analysis.callouts,
    joints: analysis.joints,
  };
  await navigator.clipboard.writeText(JSON.stringify(bundle, null, 2));
  showToast("已复制下游视频生成 Prompt 与关键帧 JSON");
}

/* ==================== MINIMAX-H3 REAL VIDEO DEMO ==================== */
function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function updateH3AudioMuteState() {
  const audioKey = $("h3AudioSourceSelect").value;
  state.h3SyncVideos.forEach((v) => {
    v.muted = audioKey === "muted" || v.dataset.assetKey !== audioKey;
  });
}

function updateH3SyncPlayBtn() {
  const btn = $("btnH3SyncPlay");
  if (!btn) return;
  btn.textContent = state.h3SyncPlaying ? "⏸ 同步暂停" : "▶ 同步播放";
}

function pauseAllH3SyncVideos() {
  state.h3SyncPlaying = false;
  state.h3SyncVideos.forEach((v) => {
    if (!v.paused) v.pause();
  });
  updateH3SyncPlayBtn();
}

async function toggleH3SyncPlay() {
  if (!state.h3SyncVideos.length) return;
  if (state.h3SyncPlaying) {
    pauseAllH3SyncVideos();
    return;
  }

  const rate = Number($("h3PlaybackRate").value || 1);
  const masterTime = state.h3SyncVideos[0].currentTime || 0;
  state.h3SyncVideos.forEach((v) => {
    v.playbackRate = rate;
    if (Math.abs(v.currentTime - masterTime) > 0.12) {
      v.currentTime = masterTime;
    }
  });
  updateH3AudioMuteState();

  state.h3SyncPlaying = true;
  updateH3SyncPlayBtn();
  await Promise.allSettled(state.h3SyncVideos.map((v) => v.play()));
}

function resetH3SyncVideos() {
  pauseAllH3SyncVideos();
  state.h3SyncVideos.forEach((v) => {
    v.currentTime = 0;
  });
  $("h3SyncScrubber").value = "0";
  $("h3TimeCurrent").textContent = "0.00s";
}

function renderH3SyncPlayers(assets) {
  const grid = $("h3SyncGrid");
  grid.innerHTML = "";
  state.h3SyncVideos = [];
  state.h3SyncPlaying = false;
  updateH3SyncPlayBtn();

  const specs = [
    {
      key: "source_clip",
      title: "原始个人拍摄",
      badge: "Before · 原片",
      badgeClass: "source",
      desc: "未经 AI 处理的真实社区夜场手机拍摄片段（1280×720 截取）",
      highlight: false,
    },
    {
      key: "h3_ref2va_v2v",
      title: "MiniMax-H3 Ref2VA V2V",
      badge: "After · 视频参考生成",
      badgeClass: "",
      desc: "以原片动作 + Stage 2/3 关键帧参考，生成动作连续的商业大片教练视频",
      highlight: true,
    },
    {
      key: "h3_fl2va_keyframe",
      title: "MiniMax-H3 FL2VA 首尾帧",
      badge: "After · 首尾帧插值",
      badgeClass: "fl2va",
      desc: "以 Stage 2 蓄力首帧 → Stage 3 HUD 尾帧插值生成慢动作锁帧效果",
      highlight: true,
    },
    {
      key: "h3_ref2va_hybrid",
      title: "MiniMax-H3 Hybrid 混合参考",
      badge: "After · 混合加强版",
      badgeClass: "",
      desc: "同时约束原片动态与尾帧科幻 HUD 锁定，兼顾运球连续性与特效锁定",
      highlight: true,
    },
  ];

  const availableSpecs = specs.filter((s) => Boolean(assets[s.key]));
  const audioSel = $("h3AudioSourceSelect");
  const hasHybrid = Boolean(assets.h3_ref2va_hybrid);
  const hybridOpt = audioSel.querySelector('option[value="h3_ref2va_hybrid"]');
  if (hybridOpt) hybridOpt.hidden = !hasHybrid;
  if (!hasHybrid && audioSel.value === "h3_ref2va_hybrid") {
    audioSel.value = "h3_ref2va_v2v";
  }

  availableSpecs.forEach((spec, idx) => {
    const card = document.createElement("div");
    card.className = `h3-video-card ${spec.highlight ? "highlight" : ""}`;
    card.innerHTML = `
      <div class="h3-video-head">
        <span class="h3-video-title">${escapeHtml(spec.title)}</span>
        <span class="h3-video-badge ${spec.badgeClass}">${escapeHtml(spec.badge)}</span>
      </div>
      <video playsinline controls preload="metadata" loop data-asset-key="${escapeHtml(spec.key)}"></video>
      <div class="h3-video-foot">${escapeHtml(spec.desc)}</div>
    `;
    const video = card.querySelector("video");
    video.src = assets[spec.key];
    video.playbackRate = Number($("h3PlaybackRate").value || 1);

    if (idx === 0) {
      video.addEventListener("loadedmetadata", () => {
        const dur = Number.isFinite(video.duration) && video.duration > 0 ? video.duration : 5;
        $("h3SyncScrubber").max = dur.toFixed(2);
        $("h3TimeDuration").textContent = `${dur.toFixed(2)}s`;
      });
      video.addEventListener("timeupdate", () => {
        if (state.h3SyncSeeking) return;
        const cur = video.currentTime || 0;
        $("h3SyncScrubber").value = cur.toFixed(2);
        $("h3TimeCurrent").textContent = `${cur.toFixed(2)}s`;
        if (state.h3SyncPlaying) {
          state.h3SyncVideos.slice(1).forEach((other) => {
            if (Math.abs(other.currentTime - cur) > 0.22) {
              other.currentTime = cur;
            }
          });
        }
      });
    }

    grid.appendChild(card);
    state.h3SyncVideos.push(video);
  });

  updateH3AudioMuteState();
}

function renderH3Keyframes(assets) {
  const stagesGrid = $("h3StagesGrid");
  stagesGrid.innerHTML = "";
  const stages = [
    {
      key: "frame_apex",
      step: "STAGE 01 · 原片峰值帧",
      title: "起跳出手瞬间（原始拍摄）",
      desc: "从真实短视频截取的最清晰腾空出手帧，锁定人物外貌、球衣与发力骨骼姿态。",
    },
    {
      key: "reconstructed_apex",
      step: "STAGE 02 · 保姿美图重构",
      title: "暗场商业聚光灯升级",
      desc: "严格保留同一人物与出手姿态，剔除水印与杂乱夜场背景，重塑电影级聚光轮廓光。",
    },
    {
      key: "scifi_coach_apex",
      step: "STAGE 03 · 科幻特效 HUD",
      title: "全息生物力学教练标注",
      desc: "依据 VLM 真实诊断在关节锚点叠加青色骨骼、异常角量角器与最优弹道弧线。",
    },
  ];

  stages.forEach((st) => {
    if (!assets[st.key]) return;
    const card = document.createElement("div");
    card.className = "h3-stage-card";
    card.innerHTML = `
      <img src="${escapeHtml(assets[st.key])}" alt="${escapeHtml(st.title)}" loading="lazy" />
      <div class="h3-stage-body">
        <span class="h3-stage-tag">${escapeHtml(st.step)}</span>
        <h4>${escapeHtml(st.title)}</h4>
        <p>${escapeHtml(st.desc)}</p>
      </div>
    `;
    stagesGrid.appendChild(card);
  });

  const extra = $("h3ExtraKeyframes");
  extra.innerHTML = "";
  const extraItems = [
    {
      key: "frame_start",
      step: "KEYFRAME START · 原片蓄力帧",
      title: "屈膝蓄力起跳前夕（原片）",
      desc: "FL2VA 首尾帧生成流程的动作起点参考。",
    },
    {
      key: "reconstructed_start",
      step: "STAGE 02 START · 保姿蓄力首帧",
      title: "蓄力起跳美图重构（FL2VA 首帧）",
      desc: "与 Stage 2 峰值帧保持同一赛馆光影风格，作为首尾帧视频起点。",
    },
  ].filter((item) => Boolean(assets[item.key]));

  if (extraItems.length) {
    extra.classList.remove("hidden");
    extraItems.forEach((item) => {
      const card = document.createElement("div");
      card.className = "h3-stage-card";
      card.innerHTML = `
        <img src="${escapeHtml(assets[item.key])}" alt="${escapeHtml(item.title)}" loading="lazy" />
        <div class="h3-stage-body">
          <span class="h3-stage-tag">${escapeHtml(item.step)}</span>
          <h4>${escapeHtml(item.title)}</h4>
          <p>${escapeHtml(item.desc)}</p>
        </div>
      `;
      extra.appendChild(card);
    });
  } else {
    extra.classList.add("hidden");
  }

  // Storyboards
  const sbCard = $("h3StoryboardsCard");
  const sbGrid = $("h3StoryboardGrid");
  sbGrid.innerHTML = "";
  const storyboards = [
    { key: "storyboard_ref2va", label: "MiniMax-H3 Ref2VA V2V · 6帧抽帧时序图" },
    { key: "storyboard_fl2va", label: "MiniMax-H3 FL2VA 首尾帧 · 6帧抽帧时序图" },
    { key: "storyboard_hybrid", label: "MiniMax-H3 Hybrid 混合参考 · 6帧抽帧时序图" },
  ].filter((s) => Boolean(assets[s.key]));

  if (storyboards.length) {
    sbCard.classList.remove("hidden");
    storyboards.forEach((sb) => {
      const card = document.createElement("div");
      card.className = "h3-storyboard-card";
      card.innerHTML = `
        <img src="${escapeHtml(assets[sb.key])}" alt="${escapeHtml(sb.label)}" loading="lazy" />
        <div class="h3-storyboard-cap">${escapeHtml(sb.label)}</div>
      `;
      sbGrid.appendChild(card);
    });
  } else {
    sbCard.classList.add("hidden");
  }
}

function renderH3Diagnosis(analysis) {
  if (!analysis) {
    $("h3DiagTitle").textContent = "等待 VLM 生物力学分析 JSON...";
    $("h3DiagScore").textContent = "-- / 100";
    $("h3DiagSummary").textContent = "未检测到 vlm_analysis.json，请待推理管线完成后刷新。";
    $("h3DiagAngles").innerHTML = "";
    $("h3DiagCallouts").innerHTML = "";
    $("h3PromptsRow").classList.add("hidden");
    return;
  }

  $("h3DiagTitle").textContent = `${analysis.sport || "运动动作"} · ${analysis.phase || "关键峰值帧"}`;
  $("h3DiagScore").textContent = `动作评分 ${analysis.score ?? "--"} / 100`;
  $("h3DiagSummary").textContent = analysis.summary || "";

  const anglesRow = $("h3DiagAngles");
  anglesRow.innerHTML = "";
  (analysis.angles || []).forEach((ang) => {
    const pill = document.createElement("div");
    pill.className = `h3-angle-pill ${ang.status === "warn" ? "warn" : ""}`;
    const label = ang.short_label || `${ang.current_deg ?? "--"}° → ${ang.target_deg ?? "--"}°`;
    pill.innerHTML = `
      <span>${escapeHtml(ang.name || ang.joint || "关节角度")}</span>
      <span class="h3-angle-val">${escapeHtml(label)}</span>
    `;
    anglesRow.appendChild(pill);
  });

  const calloutsEl = $("h3DiagCallouts");
  calloutsEl.innerHTML = "";
  (analysis.callouts || []).forEach((c) => {
    const card = document.createElement("div");
    card.className = `diag-card ${c.status === "warn" ? "warn" : ""}`;
    card.innerHTML = `
      <div class="diag-card-top">
        <span>${escapeHtml(c.title || "动作指导")}</span>
        <span class="diag-metric">${escapeHtml(c.metric || "")}</span>
      </div>
      <p class="diag-detail">${escapeHtml(c.detail || "")}</p>
      <div class="diag-cue">${escapeHtml(c.cue || "")}</div>
    `;
    calloutsEl.appendChild(card);
  });

  if (analysis.restyle_prompt || analysis.video_gen_prompt) {
    $("h3PromptsRow").classList.remove("hidden");
    $("h3RestylePrompt").textContent = analysis.restyle_prompt || "—";
    $("h3VideoGenPrompt").textContent = analysis.video_gen_prompt || "—";
  } else {
    $("h3PromptsRow").classList.add("hidden");
  }
}

async function loadH3Demo(showNotify = false) {
  try {
    const resp = await fetch("/api/h3-demo");
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();
    state.h3Demo = data;
    const assets = data.assets || {};
    const hasAnyAsset = Object.keys(assets).length > 0;

    const chip = $("h3ReadyChip");
    if (data.ready) {
      chip.textContent = "实测视频已就绪";
      chip.className = "chip chip-cyan";
      $("h3PendingBanner").classList.add("hidden");
    } else if (hasAnyAsset) {
      chip.textContent = "部分资产已就绪";
      chip.className = "chip chip-warn";
      $("h3PendingBanner").classList.add("hidden");
    } else {
      chip.textContent = "等待 H3 生成中";
      chip.className = "chip chip-warn";
      $("h3PendingBanner").classList.remove("hidden");
    }

    const compCard = $("h3ComparisonCard");
    const compVideo = $("h3ComparisonVideo");
    if (assets.comparison_before_after) {
      compCard.classList.remove("hidden");
      if (compVideo.getAttribute("src") !== assets.comparison_before_after) {
        compVideo.src = assets.comparison_before_after;
      }
    } else {
      compCard.classList.add("hidden");
    }

    const syncCard = $("h3SyncCard");
    if (assets.source_clip || assets.h3_ref2va_v2v || assets.h3_fl2va_keyframe) {
      syncCard.classList.remove("hidden");
      renderH3SyncPlayers(assets);
    } else {
      syncCard.classList.add("hidden");
    }

    const kfCard = $("h3KeyframesCard");
    if (assets.frame_apex || assets.reconstructed_apex || assets.scifi_coach_apex) {
      kfCard.classList.remove("hidden");
      renderH3Keyframes(assets);
    } else {
      kfCard.classList.add("hidden");
    }

    renderH3Diagnosis(data.analysis);
    if (showNotify) {
      showToast(data.ready ? "MiniMax-H3 实测视频资产已刷新" : "资产已刷新（部分仍在生成）");
    }
  } catch (err) {
    $("h3ReadyChip").textContent = "加载失败";
    $("h3ReadyChip").className = "chip chip-warn";
    if (showNotify) showToast(`H3 实测资产加载失败: ${err.message}`);
  }
}

/* ==================== V2 & V3 LONG-VIDEO DUAL-MODE DEMO ==================== */
function formatSecLabel(sec) {
  const s = Math.max(0, Number(sec) || 0);
  const mins = Math.floor(s / 60);
  const rem = Math.floor(s % 60);
  return `${mins}:${String(rem).padStart(2, "0")}`;
}

function findDemoAssetUrl(assets, candidates) {
  if (!assets) return null;
  for (const cand of candidates) {
    if (!cand) continue;
    if (assets[cand]) return assets[cand];
    const clean = String(cand).replace(/\.png$|\.mp4$/i, "");
    if (assets[clean]) return assets[clean];
    const norm = clean.toLowerCase();
    const matchedKey = Object.keys(assets).find((k) => k.toLowerCase().includes(norm));
    if (matchedKey) return assets[matchedKey];
  }
  return null;
}

const LONG_DEMO_CONFIGS = {
  v2: {
    key: "v2",
    endpoint: "/api/h3-v2-demo",
    stateKey: "v2Demo",
    readyText: "V2 双模式成片已就绪",
    partialText: "部分 V2 资产已就绪",
    pendingText: "等待 V2 生成中",
    notifyReady: "V2 双模式资产已刷新",
    notifyPartial: "V2 资产已刷新（部分仍在生成）",
    errPrefix: "V2 资产加载失败",
    hlReelKey: "highlight_reel",
    hlReelLabel: "当前播放：完整集锦混剪 (highlight_reel.mp4)",
    coachReelKey: "coaching_breakdown",
    coachReelLabel: "当前播放：完整特写指导串烧 (coaching_breakdown.mp4)",
    hlEventPrefix: "🌟",
    coachEventPrefix: "🎯",
    coachTitleLabel: "ISSUE",
    triptychCaps: ["① 原片远景峰值帧", "② 英雄机位起势（Stage 2 首帧）", "③ 局部关节点特写 HUD（Stage 3 尾帧）"],
    showShowcaseBadge: false,
    ids: {
      readyChip: "v2ReadyChip",
      refreshBtn: "btnRefreshV2Demo",
      pendingBanner: "v2PendingBanner",
      timelineSection: "v2TimelineSection",
      durationChip: "v2SessionDurationChip",
      fullVideo: "v2FullSessionVideo",
      timelineTrack: "v2TimelineTrack",
      timelineProgress: "v2TimelineProgress",
      timelineEndLabel: "v2TimelineEndLabel",
      eventPills: "v2EventPills",
      hlSection: "v2HighlightSection",
      hlVideo: "v2HighlightReelVideo",
      hlNowPlaying: "v2HighlightNowPlaying",
      hlResetBtn: "btnV2ResetHighlightReel",
      hlCards: "v2HighlightCards",
      coachSection: "v2CoachingSection",
      coachVideo: "v2CoachingBreakdownVideo",
      coachNowPlaying: "v2CoachingNowPlaying",
      coachResetBtn: "btnV2ResetCoachingReel",
      coachCards: "v2CoachingCards",
      sbCard: "v2StoryboardsCard",
      sbGrid: "v2StoryboardGrid",
    },
    hlClipCandidates: (hl, idKey, compactKey) => [hl.video_url, hl.clip_file, idKey, compactKey],
    hlStartCandidates: (compactKey) => [`${compactKey}_start`, `${compactKey}_hero_start`, `${compactKey}_stage2_start`, `${compactKey}_src_peak`, `${compactKey}_src_start`],
    hlPeakCandidates: (compactKey) => [`${compactKey}_peak`, `${compactKey}_finish`, `${compactKey}_hero_ref`, `${compactKey}_hero_peak`, `${compactKey}_stage2_peak`, `${compactKey}_src_peak`],
    coachClipCandidates: (pt, idKey, compactKey) => [pt.video_url, pt.clip_file, `${idKey}_closeup`, `${compactKey}_closeup`, idKey],
    coachSrcCandidates: (pt, idKey, compactKey) => [pt.src_frame, `${compactKey}_src_apex`, `${compactKey}_src_start`, `${idKey}_src_apex`],
    coachHeroCandidates: (pt, idKey, compactKey) => [pt.hero_frame, `${compactKey}_hero_start`, `${compactKey}_stage2_start`, `${compactKey}_reconstructed_start`, `${idKey}_hero_start`],
    coachHudCandidates: (pt, idKey, compactKey) => [pt.hud_frame, `${compactKey}_closeup_hud`, `${compactKey}_scifi_closeup`, `${compactKey}_hud`, `${idKey}_closeup_hud`],
  },
  v3: {
    key: "v3",
    endpoint: "/api/h3-v3-demo",
    stateKey: "v3Demo",
    readyText: "V5 导演级成片已就绪",
    partialText: "部分 V5 资产已就绪",
    pendingText: "等待 V5 生成中",
    notifyReady: "V5 变机位导演实拍资产已刷新",
    notifyPartial: "V5 资产已刷新（部分仍在生成）",
    errPrefix: "V5 资产加载失败",
    hlReelKey: "v3_highlight_reel",
    hlReelLabel: "当前播放：真实感完整集锦 (v3_highlight_reel.mp4)",
    coachReelKey: "v3_coaching_breakdown",
    coachReelLabel: "当前播放：完整 3 错误特写诊断串烧 (v3_coaching_breakdown.mp4)",
    hlEventPrefix: "🌟",
    coachEventPrefix: "🎯",
    coachTitleLabel: "错误点",
    triptychCaps: ["① 原片远景", "② 真实场边起势", "③ 真实局部特写 AR"],
    showShowcaseBadge: true,
    enableBeforeAfterCompare: true,
    ids: {
      readyChip: "v3ReadyChip",
      refreshBtn: "btnRefreshV3Demo",
      pendingBanner: "v3PendingBanner",
      timelineSection: "v3TimelineSection",
      durationChip: "v3SessionDurationChip",
      fullVideo: "v3FullSessionVideo",
      timelineTrack: "v3TimelineTrack",
      timelineProgress: "v3TimelineProgress",
      timelineEndLabel: "v3TimelineEndLabel",
      eventPills: "v3EventPills",
      hlSection: "v3HighlightSection",
      hlVideo: "v3HighlightReelVideo",
      hlNowPlaying: "v3HighlightNowPlaying",
      hlResetBtn: "btnV3ResetHighlightReel",
      hlCards: "v3HighlightCards",
      coachSection: "v3CoachingSection",
      coachVideo: "v3CoachingBreakdownVideo",
      coachNowPlaying: "v3CoachingNowPlaying",
      coachResetBtn: "btnV3ResetCoachingReel",
      coachCards: "v3CoachingCards",
      sbCard: "v3StoryboardsCard",
      sbGrid: "v3StoryboardGrid",
    },
    hlClipCandidates: (hl, idKey, compactKey) => [hl.video_url, hl.clip_file, `v3_${idKey}`, `v3_${compactKey}`, idKey, compactKey],
    hlStartCandidates: (compactKey) => [`v3_${compactKey}_start`, `v3_${compactKey}_hero_start`, `${compactKey}_start`, `${compactKey}_hero_start`, `${compactKey}_src_peak`, `${compactKey}_src_start`],
    hlPeakCandidates: (compactKey) => [`v3_${compactKey}_peak`, `v3_${compactKey}_finish`, `v3_${compactKey}_ref`, `v3_${compactKey}_hero_ref`, `${compactKey}_peak`, `${compactKey}_finish`, `${compactKey}_hero_ref`, `${compactKey}_src_peak`],
    coachClipCandidates: (pt, idKey, compactKey) => [pt.video_url, pt.clip_file, `v3_${idKey}`, `v3_${compactKey}`, `${idKey}_closeup`, `${compactKey}_closeup`, idKey],
    coachSrcCandidates: (pt, idKey, compactKey) => [pt.src_frame, `v3_${compactKey}_src_apex`, `${compactKey}_src_apex`, `${compactKey}_src_start`, `${idKey}_src_apex`],
    coachHeroCandidates: (pt, idKey, compactKey) => [pt.hero_frame, `v3_${compactKey}_start`, `v3_${compactKey}_hero_start`, `${compactKey}_hero_start`, `${compactKey}_stage2_start`, `${idKey}_hero_start`],
    coachHudCandidates: (pt, idKey, compactKey) => [pt.hud_frame, `v3_${compactKey}_hud`, `v3_${compactKey}_closeup_hud`, `v3_${compactKey}_ar`, `${compactKey}_closeup_hud`, `${compactKey}_ar`, `${compactKey}_hud`, `${idKey}_closeup_hud`],
  },
};

function seekLongFullSession(cfg, sec, label) {
  const video = $(cfg.ids.fullVideo);
  if (!video || !video.getAttribute("src")) {
    showToast("2分钟原片尚未就绪");
    return;
  }
  video.currentTime = Math.max(0, Number(sec) || 0);
  video.play().catch(() => {});
  if (label) showToast(`已跳转至原片 ${formatSecLabel(sec)}：${label}`);
}

function pauseLongVideos(cfg) {
  [cfg.ids.fullVideo, cfg.ids.hlVideo, cfg.ids.coachVideo].forEach((id) => {
    const v = $(id);
    if (v && !v.paused) v.pause();
  });
  if (cfg.key === "v3") {
    ["v3CoachSrcVideo", "v3CoachMergedVideo"].forEach((id) => {
      const v = $(id);
      if (v && !v.paused) v.pause();
    });
    document.querySelectorAll(".v3-mini-src-vid, .v3-mini-coach-vid").forEach((v) => {
      if (!v.paused) v.pause();
    });
    if ($("btnV3CoachSyncPlay")) {
      $("btnV3CoachSyncPlay").textContent = "▶ 同步对比播放";
    }
  }
}

function setLongVideoSource(videoId, labelId, resetBtnId, url, label, isSubClip) {
  const video = $(videoId);
  if (!video || !url) return;
  video.src = url;
  $(labelId).textContent = label;
  $(resetBtnId).classList.toggle("hidden", !isSubClip);
  if (isSubClip) {
    video.play().catch(() => {});
  }
}

function renderLongTimeline(cfg, timeline, assets) {
  const fullVideo = $(cfg.ids.fullVideo);
  if (assets.full_session_2min && fullVideo.getAttribute("src") !== assets.full_session_2min) {
    fullVideo.src = assets.full_session_2min;
  }

  const duration = Number(timeline?.duration_seconds || 120);
  $(cfg.ids.durationChip).textContent = `总时长 ${duration}s`;
  $(cfg.ids.timelineEndLabel).textContent = formatSecLabel(duration);

  const track = $(cfg.ids.timelineTrack);
  track.querySelectorAll(".v2-timeline-marker").forEach((el) => el.remove());

  const pillsBox = $(cfg.ids.eventPills);
  pillsBox.innerHTML = "";

  const highlights = Array.isArray(timeline?.highlights) ? timeline.highlights : [];
  const coachingPoints = Array.isArray(timeline?.coaching_points) ? timeline.coaching_points : [];

  const events = [
    ...highlights.map((h, i) => ({
      kind: "hl",
      icon: cfg.hlEventPrefix,
      id: h.id || `hl_0${i + 1}`,
      title: h.title || `精彩镜头 #${i + 1}`,
      start: Number(h.start_sec ?? h.start ?? 0),
      end: Number(h.end_sec ?? h.end ?? Number(h.start_sec ?? 0) + 4),
    })),
    ...coachingPoints.map((c, i) => ({
      kind: "coach",
      icon: cfg.coachEventPrefix,
      id: c.id || `coach_0${i + 1}`,
      title: c.title || `错误特写 #${i + 1}`,
      start: Number(c.start_sec ?? c.start ?? 0),
      end: Number(c.end_sec ?? c.end ?? Number(c.start_sec ?? 0) + 5),
    })),
  ].sort((a, b) => a.start - b.start);

  events.forEach((ev) => {
    const leftPct = Math.max(0, Math.min(97, (ev.start / Math.max(1, duration)) * 100));
    const widthPct = Math.max(2.5, ((ev.end - ev.start) / Math.max(1, duration)) * 100);

    const marker = document.createElement("button");
    marker.type = "button";
    marker.className = `v2-timeline-marker ${ev.kind}`;
    marker.style.left = `${leftPct.toFixed(2)}%`;
    marker.style.width = `${widthPct.toFixed(2)}%`;
    marker.title = `${ev.icon} ${ev.title} (${formatSecLabel(ev.start)} - ${formatSecLabel(ev.end)})`;
    marker.textContent = ev.icon;
    marker.addEventListener("click", (e) => {
      e.stopPropagation();
      seekLongFullSession(cfg, ev.start, ev.title);
    });
    track.appendChild(marker);

    const pill = document.createElement("button");
    pill.type = "button";
    pill.className = `v2-event-pill ${ev.kind}`;
    pill.innerHTML = `<span>${ev.icon}</span><span>${escapeHtml(ev.title)}</span><span class="muted">(${formatSecLabel(ev.start)})</span>`;
    pill.addEventListener("click", () => seekLongFullSession(cfg, ev.start, ev.title));
    pillsBox.appendChild(pill);
  });
}

function renderLongHighlights(cfg, timeline, assets) {
  const reelUrl = assets[cfg.hlReelKey];
  if (reelUrl) {
    setLongVideoSource(cfg.ids.hlVideo, cfg.ids.hlNowPlaying, cfg.ids.hlResetBtn, reelUrl, cfg.hlReelLabel, false);
  }

  const grid = $(cfg.ids.hlCards);
  grid.innerHTML = "";
  const highlights = Array.isArray(timeline?.highlights) ? timeline.highlights : [];

  highlights.forEach((hl, i) => {
    const idKey = hl.id || `hl_0${i + 1}`;
    const compactKey = idKey.replace("_", "");
    const startSec = Number(hl.start_sec ?? hl.start ?? 0);
    const endSec = Number(hl.end_sec ?? hl.end ?? startSec + 4);
    const score = hl.excitement_score ?? hl.score ?? 94;
    const camStyle = hl.camera_style || hl.camera || hl.cinematography || "场边电影机位重构";
    const reason = hl.reason || hl.why || hl.description || "";
    const clipUrl = findDemoAssetUrl(assets, cfg.hlClipCandidates(hl, idKey, compactKey));
    const startThumb = findDemoAssetUrl(assets, cfg.hlStartCandidates(compactKey));
    const peakThumb = findDemoAssetUrl(assets, cfg.hlPeakCandidates(compactKey));

    const card = document.createElement("div");
    card.className = "v2-hl-card";
    card.innerHTML = `
      <div class="v2-hl-top">
        <div class="v2-hl-title">🌟 ${escapeHtml(hl.title || `精彩进球 #${i + 1}`)}</div>
        <span class="chip chip-cyan">高光指数 ${escapeHtml(score)}</span>
      </div>
      <div class="v2-hl-meta">
        <span class="v2-meta-tag">原片 ${formatSecLabel(startSec)} - ${formatSecLabel(endSec)}</span>
        <span class="v2-meta-tag cam">${escapeHtml(camStyle)}</span>
      </div>
      <p class="v2-hl-reason">${escapeHtml(reason)}</p>
      ${
        startThumb || peakThumb
          ? `<div class="v2-hl-thumbs">
              ${startThumb ? `<img src="${escapeHtml(startThumb)}" alt="Start frame" loading="lazy" />` : ""}
              ${peakThumb ? `<img src="${escapeHtml(peakThumb)}" alt="Peak frame" loading="lazy" />` : ""}
            </div>`
          : ""
      }
      <div class="v2-hl-actions">
        <button type="button" class="btn btn-sm btn-cyan v2-btn-replay-hl" ${clipUrl ? "" : "disabled"}>▶ 重播该集锦片段</button>
        <button type="button" class="btn btn-sm btn-ghost v2-btn-jump-src">定位原片 ${formatSecLabel(startSec)}</button>
      </div>
    `;

    const replayBtn = card.querySelector(".v2-btn-replay-hl");
    if (clipUrl) {
      replayBtn.addEventListener("click", () => {
        setLongVideoSource(
          cfg.ids.hlVideo,
          cfg.ids.hlNowPlaying,
          cfg.ids.hlResetBtn,
          clipUrl,
          `当前单段重播：${hl.title || idKey}`,
          true
        );
        $(cfg.ids.hlSection).scrollIntoView({ behavior: "smooth", block: "nearest" });
      });
    }
    card.querySelector(".v2-btn-jump-src").addEventListener("click", () => {
      seekLongFullSession(cfg, startSec, hl.title || idKey);
      $(cfg.ids.timelineSection).scrollIntoView({ behavior: "smooth", block: "start" });
    });
    grid.appendChild(card);
  });
}

function renderLongCoachingCards(cfg, timeline, assets) {
  const breakdownUrl = assets[cfg.coachReelKey];
  if (cfg.enableBeforeAfterCompare) {
    setV3CoachSegment(state.v3CoachSeg || "all", false);
  } else if (breakdownUrl) {
    setLongVideoSource(cfg.ids.coachVideo, cfg.ids.coachNowPlaying, cfg.ids.coachResetBtn, breakdownUrl, cfg.coachReelLabel, false);
  }

  const list = $(cfg.ids.coachCards);
  list.innerHTML = "";
  const points = Array.isArray(timeline?.coaching_points) ? timeline.coaching_points : [];

  points.forEach((pt, idx) => {
    const idKey = pt.id || `coach_0${idx + 1}`;
    const compactKey = idKey.replace("_", "");
    const startSec = Number(pt.start_sec ?? pt.start ?? 0);
    const endSec = Number(pt.end_sec ?? pt.end ?? startSec + 5);
    const focusLabel = pt.target || pt.focus || (idx === 0 ? "上肢出手特写" : "下肢起跳特写");
    const issueTitle = pt.title || `动作问题诊断 #${idx + 1}`;
    const summaryText = pt.issue || pt.summary || pt.detail || "";
    const cueText = pt.cue || pt.coaching_cue || "";
    const voiceover = pt.voiceover || pt.voiceover_text || "";
    const showcaseSec = pt.showcase_seconds ?? 3.0;

    const vlm = pt.vlm_analysis || pt;
    const angles = Array.isArray(vlm.angles) ? vlm.angles : [];
    const callouts = Array.isArray(vlm.callouts) ? vlm.callouts : [];
    const metricBadges = [];
    if (vlm.score !== undefined) metricBadges.push(`评分 ${vlm.score}/100`);
    if (typeof pt.metrics === "string" && pt.metrics.trim()) {
      pt.metrics.split("|").forEach((m) => {
        const trimmed = m.trim();
        if (trimmed) metricBadges.push(trimmed);
      });
    }
    angles.forEach((a) => {
      metricBadges.push(`${a.name || a.joint}: ${a.short_label || `${a.current_deg ?? "--"}°→${a.target_deg ?? "--"}°`}`);
    });
    if (!metricBadges.length && pt.metric) metricBadges.push(pt.metric);

    const clipUrl = findDemoAssetUrl(assets, cfg.coachClipCandidates(pt, idKey, compactKey));
    const srcClipUrl = findDemoAssetUrl(assets, [`v3_${idKey}_src`, `${idKey}_src`]);
    const srcImg = findDemoAssetUrl(assets, cfg.coachSrcCandidates(pt, idKey, compactKey));
    const heroImg = findDemoAssetUrl(assets, cfg.coachHeroCandidates(pt, idKey, compactKey));
    const hudImg = findDemoAssetUrl(assets, cfg.coachHudCandidates(pt, idKey, compactKey));

    const miniCompareHtml =
      cfg.enableBeforeAfterCompare && (srcClipUrl || clipUrl)
        ? `<div class="v3-card-video-compare">
            <div class="v3-card-vid-box">
              ${
                srcClipUrl
                  ? `<video class="v3-mini-src-vid" controls playsinline muted preload="metadata" src="${escapeHtml(srcClipUrl)}"></video>`
                  : `<div class="muted" style="padding:24px;text-align:center;">原片片段待生成</div>`
              }
              <div class="v3-card-vid-cap">
                <span>Before · 原片对应实拍 (${formatSecLabel(startSec)}–${formatSecLabel(endSec)})</span>
                <span class="muted">静音对照</span>
              </div>
            </div>
            <div class="v3-card-vid-box after">
              ${
                clipUrl
                  ? `<video class="v3-mini-coach-vid" controls playsinline preload="metadata" src="${escapeHtml(clipUrl)}"></video>`
                  : `<div class="muted" style="padding:24px;text-align:center;">指导特写待生成</div>`
              }
              <div class="v3-card-vid-cap">
                <span>After · V5 动态机位 + 3 秒特写指导</span>
                <span style="color:#ff9c52;">含中文配音</span>
              </div>
            </div>
          </div>`
        : "";

    const actionButtonsHtml = cfg.enableBeforeAfterCompare
      ? `${cfg.showShowcaseBadge ? `<span class="chip chip-cyan">${escapeHtml(Number(showcaseSec).toFixed(1))}s 展示时长</span>` : ""}
         <button type="button" class="btn btn-sm btn-amber v2-btn-sync-card" ${srcClipUrl && clipUrl ? "" : "disabled"}>▶ 同步对比本段</button>
         <button type="button" class="btn btn-sm btn-cyan v2-btn-replay-coach" ${clipUrl ? "" : "disabled"}>顶部大屏对比</button>
         <button type="button" class="btn btn-sm btn-ghost v2-btn-jump-coach-src">定位原片 ${formatSecLabel(startSec)}</button>`
      : `${cfg.showShowcaseBadge ? `<span class="chip chip-cyan">${escapeHtml(Number(showcaseSec).toFixed(1))}s 展示时长</span>` : ""}
         <button type="button" class="btn btn-sm btn-amber v2-btn-replay-coach" ${clipUrl ? "" : "disabled"}>▶ 重播${cfg.showShowcaseBadge ? " 3 秒" : ""}特写视频</button>
         <button type="button" class="btn btn-sm btn-ghost v2-btn-jump-coach-src">定位原片 ${formatSecLabel(startSec)}</button>`;

    const card = document.createElement("div");
    card.className = "v2-coach-card";
    card.innerHTML = `
      <div class="v2-coach-header">
        <div>
          <span class="eyebrow">${escapeHtml(cfg.coachTitleLabel)} 0${idx + 1} · ${escapeHtml(focusLabel)} · 原片 ${formatSecLabel(startSec)} - ${formatSecLabel(endSec)}</span>
          <div class="v2-coach-title">🎯 ${escapeHtml(issueTitle)}</div>
        </div>
        <div class="h3-header-actions">${actionButtonsHtml}</div>
      </div>

      ${
        metricBadges.length
          ? `<div class="v2-coach-metrics">
              ${metricBadges.map((m) => `<span class="chip chip-warn">${escapeHtml(m)}</span>`).join("")}
            </div>`
          : ""
      }

      ${summaryText ? `<p class="diagnosis-summary" style="margin-bottom:0"><strong>原片问题：</strong>${escapeHtml(summaryText)}</p>` : ""}

      ${miniCompareHtml}

      <div class="v2-coach-triptych">
        <div class="v2-triptych-item">
          ${srcImg ? `<img src="${escapeHtml(srcImg)}" alt="${escapeHtml(cfg.triptychCaps[0])}" loading="lazy" />` : `<div class="muted" style="padding:24px;text-align:center;">原片帧待生成</div>`}
          <div class="v2-triptych-cap">${escapeHtml(cfg.triptychCaps[0])}</div>
        </div>
        <div class="v2-triptych-item">
          ${heroImg ? `<img src="${escapeHtml(heroImg)}" alt="${escapeHtml(cfg.triptychCaps[1])}" loading="lazy" />` : `<div class="muted" style="padding:24px;text-align:center;">起势帧待生成</div>`}
          <div class="v2-triptych-cap">${escapeHtml(cfg.triptychCaps[1])}</div>
        </div>
        <div class="v2-triptych-item">
          ${hudImg ? `<img src="${escapeHtml(hudImg)}" alt="${escapeHtml(cfg.triptychCaps[2])}" loading="lazy" />` : `<div class="muted" style="padding:24px;text-align:center;">特写帧待生成</div>`}
          <div class="v2-triptych-cap">${escapeHtml(cfg.triptychCaps[2])}</div>
        </div>
      </div>

      ${
        callouts.length
          ? `<div class="diag-cards-grid">
              ${callouts
                .map(
                  (c) => `
                  <div class="diag-card ${c.status === "warn" ? "warn" : ""}">
                    <div class="diag-card-top">
                      <span>${escapeHtml(c.title || "生物力学指标")}</span>
                      <span class="diag-metric">${escapeHtml(c.metric || "")}</span>
                    </div>
                    <p class="diag-detail">${escapeHtml(c.detail || "")}</p>
                    <div class="diag-cue">${escapeHtml(c.cue || "")}</div>
                  </div>`
                )
                .join("")}
            </div>`
          : ""
      }

      ${
        cueText || voiceover
          ? `<div class="v2-coach-cue-box">
              ${cueText ? `<div><strong>纠正建议：</strong>${escapeHtml(cueText)}</div>` : ""}
              ${voiceover ? `<div><strong>H3 同步中文配音：</strong>「${escapeHtml(voiceover)}」</div>` : ""}
            </div>`
          : ""
      }
    `;

    const syncCardBtn = card.querySelector(".v2-btn-sync-card");
    if (syncCardBtn) {
      const miniSrc = card.querySelector(".v3-mini-src-vid");
      const miniCoach = card.querySelector(".v3-mini-coach-vid");
      syncCardBtn.addEventListener("click", async () => {
        if (!miniSrc || !miniCoach) return;
        const rate = Number($("v3CoachSyncRate")?.value || 1);
        miniSrc.currentTime = 0;
        miniCoach.currentTime = 0;
        miniSrc.playbackRate = rate;
        miniCoach.playbackRate = rate;
        await Promise.allSettled([miniSrc.play(), miniCoach.play()]);
      });
    }

    const replayBtn = card.querySelector(".v2-btn-replay-coach");
    if (clipUrl) {
      replayBtn.addEventListener("click", () => {
        if (cfg.enableBeforeAfterCompare) {
          setV3CoachSegment(idKey, true);
        } else {
          setLongVideoSource(
            cfg.ids.coachVideo,
            cfg.ids.coachNowPlaying,
            cfg.ids.coachResetBtn,
            clipUrl,
            `当前单段特写：${issueTitle}`,
            true
          );
        }
        $(cfg.ids.coachSection).scrollIntoView({ behavior: "smooth", block: "nearest" });
      });
    }
    card.querySelector(".v2-btn-jump-coach-src").addEventListener("click", () => {
      seekLongFullSession(cfg, startSec, issueTitle);
      $(cfg.ids.timelineSection).scrollIntoView({ behavior: "smooth", block: "start" });
    });

    list.appendChild(card);
  });
}

function renderLongStoryboards(cfg, storyboards) {
  const card = $(cfg.ids.sbCard);
  const grid = $(cfg.ids.sbGrid);
  grid.innerHTML = "";
  const entries = Object.entries(storyboards || {});
  if (!entries.length) {
    card.classList.add("hidden");
    return;
  }
  card.classList.remove("hidden");
  entries.forEach(([key, url]) => {
    const el = document.createElement("div");
    el.className = "h3-storyboard-card";
    el.innerHTML = `
      <img src="${escapeHtml(url)}" alt="${escapeHtml(key)}" loading="lazy" />
      <div class="h3-storyboard-cap">${escapeHtml(key)}</div>
    `;
    grid.appendChild(el);
  });
}

async function loadLongDemo(cfg, showNotify = false) {
  try {
    const resp = await fetch(cfg.endpoint);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();
    state[cfg.stateKey] = data;

    const assets = data.assets || {};
    const timeline = data.timeline || null;
    const hasAny = Boolean(timeline) || Object.keys(assets).length > 0;

    const chip = $(cfg.ids.readyChip);
    if (data.ready) {
      chip.textContent = cfg.readyText;
      chip.className = "chip chip-cyan";
      $(cfg.ids.pendingBanner).classList.add("hidden");
    } else if (hasAny) {
      chip.textContent = cfg.partialText;
      chip.className = "chip chip-warn";
      $(cfg.ids.pendingBanner).classList.add("hidden");
    } else {
      chip.textContent = cfg.pendingText;
      chip.className = "chip chip-warn";
      $(cfg.ids.pendingBanner).classList.remove("hidden");
    }

    renderLongTimeline(cfg, timeline, assets);
    renderLongHighlights(cfg, timeline, assets);
    renderLongCoachingCards(cfg, timeline, assets);
    renderLongStoryboards(cfg, data.storyboards);

    if (showNotify) {
      showToast(data.ready ? cfg.notifyReady : cfg.notifyPartial);
    }
  } catch (err) {
    $(cfg.ids.readyChip).textContent = "加载失败";
    $(cfg.ids.readyChip).className = "chip chip-warn";
    if (showNotify) showToast(`${cfg.errPrefix}: ${err.message}`);
  }
}

function bindLongDemo(cfg) {
  $(cfg.ids.refreshBtn).addEventListener("click", () => loadLongDemo(cfg, true));
  $(cfg.ids.hlResetBtn).addEventListener("click", () => {
    const reelUrl = state[cfg.stateKey]?.assets?.[cfg.hlReelKey];
    if (reelUrl) {
      setLongVideoSource(cfg.ids.hlVideo, cfg.ids.hlNowPlaying, cfg.ids.hlResetBtn, reelUrl, cfg.hlReelLabel, false);
      $(cfg.ids.hlVideo).play().catch(() => {});
    }
  });
  $(cfg.ids.coachResetBtn).addEventListener("click", () => {
    if (cfg.enableBeforeAfterCompare) {
      setV3CoachSegment("all", true);
      return;
    }
    const breakdownUrl = state[cfg.stateKey]?.assets?.[cfg.coachReelKey];
    if (breakdownUrl) {
      setLongVideoSource(cfg.ids.coachVideo, cfg.ids.coachNowPlaying, cfg.ids.coachResetBtn, breakdownUrl, cfg.coachReelLabel, false);
      $(cfg.ids.coachVideo).play().catch(() => {});
    }
  });
  $(cfg.ids.fullVideo).addEventListener("timeupdate", () => {
    const vid = $(cfg.ids.fullVideo);
    const dur = Number(state[cfg.stateKey]?.timeline?.duration_seconds || vid.duration || 120);
    const pct = Math.max(0, Math.min(100, ((vid.currentTime || 0) / Math.max(1, dur)) * 100));
    $(cfg.ids.timelineProgress).style.width = `${pct.toFixed(2)}%`;
  });
  $(cfg.ids.timelineTrack).addEventListener("click", (e) => {
    const rect = $(cfg.ids.timelineTrack).getBoundingClientRect();
    if (!rect.width) return;
    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const vid = $(cfg.ids.fullVideo);
    const dur = Number(state[cfg.stateKey]?.timeline?.duration_seconds || vid.duration || 120);
    seekLongFullSession(cfg, ratio * dur, `时间轴 ${formatSecLabel(ratio * dur)}`);
  });
}

function setV3CoachSegment(segKey, autoplay = false) {
  const assets = state.v3Demo?.assets || {};
  state.v3CoachSeg = segKey;
  const isAll = segKey === "all";
  const srcUrl = isAll ? assets.v3_coaching_src_all : assets[`v3_${segKey}_src`];
  const coachUrl = isAll ? assets.v3_coaching_breakdown : assets[`v3_${segKey}`];
  const mergedUrl = isAll ? assets.v3_coaching_compare_all : assets[`v3_${segKey}_compare`];

  const srcVid = $("v3CoachSrcVideo");
  const coachVid = $("v3CoachingBreakdownVideo");
  const mergedVid = $("v3CoachMergedVideo");

  if (srcVid && srcUrl) {
    srcVid.src = srcUrl;
    srcVid.load();
  }
  if (coachVid && coachUrl) {
    coachVid.src = coachUrl;
    coachVid.load();
  }
  if (mergedVid && mergedUrl) {
    mergedVid.src = mergedUrl;
    mergedVid.load();
  }

  const segLabelMap = {
    all: "完整 3 错误原片 vs 3秒特写指导",
    coach_01: "错误点 01 · 上肢出手原片 vs 3秒特写",
    coach_02: "错误点 02 · 下肢蓄力原片 vs 3秒特写",
    coach_03: "错误点 03 · 近景压腕与辅助手原片 vs 3秒特写",
  };
  const srcBadgeMap = {
    all: "原片 3 段串联",
    coach_01: "原片 0:34–0:38",
    coach_02: "原片 1:03–1:07",
    coach_03: "原片 1:40–1:44",
  };
  $("v3CoachingNowPlaying").textContent = `当前对比：${segLabelMap[segKey] || segKey}`;
  $("v3CoachSrcBadge").textContent = srcBadgeMap[segKey] || "原片实拍";
  $("btnV3ResetCoachingReel").classList.toggle("hidden", isAll);

  document.querySelectorAll("#v3CoachSegPills .v3-seg-btn").forEach((btn) => {
    const active = btn.dataset.seg === segKey;
    btn.classList.toggle("active", active);
    btn.classList.toggle("btn-cyan", active);
    btn.classList.toggle("btn-ghost", !active);
  });

  $("v3CoachTimeCurrent").textContent = "0.00s";
  $("v3CoachSyncScrubber").value = "0";
  if (autoplay) {
    playV3CoachSync();
  } else {
    $("btnV3CoachSyncPlay").textContent = "▶ 同步对比播放";
  }
}

async function playV3CoachSync() {
  const rate = Number($("v3CoachSyncRate")?.value || 1);
  if (state.v3CoachMergedMode) {
    const mv = $("v3CoachMergedVideo");
    if (!mv) return;
    mv.playbackRate = rate;
    mv.currentTime = 0;
    await mv.play().catch(() => {});
    $("btnV3CoachSyncPlay").textContent = "⏸ 暂停对比";
    return;
  }
  const v1 = $("v3CoachSrcVideo");
  const v2 = $("v3CoachingBreakdownVideo");
  if (!v1 || !v2) return;
  v1.currentTime = 0;
  v2.currentTime = 0;
  v1.playbackRate = rate;
  v2.playbackRate = rate;
  await Promise.allSettled([v1.play(), v2.play()]);
  $("btnV3CoachSyncPlay").textContent = "⏸ 暂停对比";
}

function bindV3CoachCompare() {
  const v1 = $("v3CoachSrcVideo");
  const v2 = $("v3CoachingBreakdownVideo");
  const mv = $("v3CoachMergedVideo");
  const scrubber = $("v3CoachSyncScrubber");
  const playBtn = $("btnV3CoachSyncPlay");
  if (!v1 || !v2 || !mv || !scrubber || !playBtn) return;

  document.querySelectorAll("#v3CoachSegPills .v3-seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => setV3CoachSegment(btn.dataset.seg, true));
  });

  playBtn.addEventListener("click", async () => {
    if (state.v3CoachMergedMode) {
      if (mv.paused) {
        mv.playbackRate = Number($("v3CoachSyncRate").value || 1);
        await mv.play().catch(() => {});
        playBtn.textContent = "⏸ 暂停对比";
      } else {
        mv.pause();
        playBtn.textContent = "▶ 同步对比播放";
      }
      return;
    }
    const anyPlaying = !v1.paused || !v2.paused;
    if (anyPlaying) {
      v1.pause();
      v2.pause();
      playBtn.textContent = "▶ 同步对比播放";
    } else {
      const rate = Number($("v3CoachSyncRate").value || 1);
      const t = v2.currentTime || 0;
      if (Math.abs((v1.currentTime || 0) - t) > 0.15) v1.currentTime = t;
      v1.playbackRate = rate;
      v2.playbackRate = rate;
      await Promise.allSettled([v1.play(), v2.play()]);
      playBtn.textContent = "⏸ 暂停对比";
    }
  });

  $("btnV3CoachSyncReset").addEventListener("click", () => {
    v1.pause();
    v2.pause();
    mv.pause();
    v1.currentTime = 0;
    v2.currentTime = 0;
    mv.currentTime = 0;
    scrubber.value = "0";
    $("v3CoachTimeCurrent").textContent = "0.00s";
    playBtn.textContent = "▶ 同步对比播放";
  });

  $("v3CoachSyncRate").addEventListener("change", (e) => {
    const rate = Number(e.target.value || 1);
    v1.playbackRate = rate;
    v2.playbackRate = rate;
    mv.playbackRate = rate;
  });

  $("btnV3CoachToggleMerged").addEventListener("click", () => {
    state.v3CoachMergedMode = !state.v3CoachMergedMode;
    v1.pause();
    v2.pause();
    mv.pause();
    $("v3CoachDualGrid").classList.toggle("hidden", state.v3CoachMergedMode);
    $("v3CoachMergedWrap").classList.toggle("hidden", !state.v3CoachMergedMode);
    $("btnV3CoachToggleMerged").textContent = state.v3CoachMergedMode ? "切回双屏独立同步" : "切换合成对比成片";
    const activeVid = state.v3CoachMergedMode ? mv : v2;
    const dur = Number.isFinite(activeVid.duration) && activeVid.duration > 0 ? activeVid.duration : 16.54;
    scrubber.max = dur.toFixed(2);
    $("v3CoachTimeDuration").textContent = `${dur.toFixed(2)}s`;
    playBtn.textContent = "▶ 同步对比播放";
  });

  v2.addEventListener("loadedmetadata", () => {
    if (state.v3CoachMergedMode) return;
    const dur = Number.isFinite(v2.duration) && v2.duration > 0 ? v2.duration : 16.54;
    scrubber.max = dur.toFixed(2);
    $("v3CoachTimeDuration").textContent = `${dur.toFixed(2)}s`;
  });
  v2.addEventListener("timeupdate", () => {
    if (state.v3CoachSeeking || state.v3CoachMergedMode) return;
    const cur = v2.currentTime || 0;
    scrubber.value = cur.toFixed(2);
    $("v3CoachTimeCurrent").textContent = `${cur.toFixed(2)}s`;
    if (!v2.paused && Math.abs((v1.currentTime || 0) - cur) > 0.22) {
      v1.currentTime = cur;
    }
  });
  v2.addEventListener("ended", () => {
    if (!state.v3CoachMergedMode) {
      v1.pause();
      playBtn.textContent = "▶ 同步对比播放";
    }
  });
  mv.addEventListener("loadedmetadata", () => {
    if (!state.v3CoachMergedMode) return;
    const dur = Number.isFinite(mv.duration) && mv.duration > 0 ? mv.duration : 16.51;
    scrubber.max = dur.toFixed(2);
    $("v3CoachTimeDuration").textContent = `${dur.toFixed(2)}s`;
  });
  mv.addEventListener("timeupdate", () => {
    if (state.v3CoachSeeking || !state.v3CoachMergedMode) return;
    const cur = mv.currentTime || 0;
    scrubber.value = cur.toFixed(2);
    $("v3CoachTimeCurrent").textContent = `${cur.toFixed(2)}s`;
  });

  scrubber.addEventListener("input", (e) => {
    state.v3CoachSeeking = true;
    const t = Number(e.target.value || 0);
    $("v3CoachTimeCurrent").textContent = `${t.toFixed(2)}s`;
    v1.currentTime = t;
    v2.currentTime = t;
    mv.currentTime = t;
  });
  scrubber.addEventListener("change", () => {
    state.v3CoachSeeking = false;
  });
}

/* ==================== INIT & NAVIGATION ==================== */
function switchTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tabName);
  });
  $("viewV3Real").classList.toggle("active", tabName === "v3real");
  $("viewV2Dual").classList.toggle("active", tabName === "v2dual");
  $("viewShowcase").classList.toggle("active", tabName === "showcase");
  $("viewStudio").classList.toggle("active", tabName === "studio");
  $("viewH3Demo").classList.toggle("active", tabName === "h3demo");
  if (tabName === "studio") renderStudioCanvas();
  if (tabName === "v3real") {
    if (!state.v3Demo || !state.v3Demo.ready) loadLongDemo(LONG_DEMO_CONFIGS.v3, false);
  } else {
    pauseLongVideos(LONG_DEMO_CONFIGS.v3);
  }
  if (tabName === "v2dual") {
    if (!state.v2Demo || !state.v2Demo.ready) loadLongDemo(LONG_DEMO_CONFIGS.v2, false);
  } else {
    pauseLongVideos(LONG_DEMO_CONFIGS.v2);
  }
  if (tabName === "h3demo") {
    if (!state.h3Demo || !state.h3Demo.ready) loadH3Demo(false);
  } else {
    pauseAllH3SyncVideos();
  }
}

async function init() {
  updateApiModePill();
  initCompareSlider();
  initJointDragging();

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  $("btnJumpToStudio").addEventListener("click", async () => {
    switchTab("studio");
    if (!state.originalImageSrc) await loadBasketballSample();
  });

  // Load demo metadata from backend
  try {
    const resp = await fetch("/api/demo-data");
    const data = await resp.json();
    state.demoAssets = data.assets;
    state.styles = data.styles || [];
    state.demoAnalysis = data.analysis;
  } catch (err) {
    showToast(`初始化数据加载失败: ${err.message}`);
  }

  // Populate Showcase view
  updateCompareSide("left", $("leftLayerSelect").value);
  updateCompareSide("right", $("rightLayerSelect").value);
  setSliderPercent(50);

  if (state.demoAnalysis) {
    $("showcaseScoreChip").textContent = `动作评分 ${state.demoAnalysis.score} / 100`;
    $("showcaseSummary").textContent = state.demoAnalysis.summary;
    $("showcaseVideoPrompt").textContent = state.demoAnalysis.video_gen_prompt;
    const list = $("showcaseCalloutList");
    list.innerHTML = "";
    (state.demoAnalysis.callouts || []).forEach((c) => {
      const el = document.createElement("div");
      el.className = `callout-mini ${c.status === "warn" ? "warn" : ""}`;
      el.innerHTML = `
        <div class="callout-mini-head">
          <span>${c.title}</span>
          <span>${c.metric}</span>
        </div>
        <p>${c.detail}</p>
      `;
      list.appendChild(el);
    });
  }

  renderStyleOptions();

  // Bind studio actions
  const dropzone = $("uploadDropzone");
  const mediaInput = $("mediaInput");
  dropzone.addEventListener("click", () => mediaInput.click());
  mediaInput.addEventListener("change", (e) => handleFileUpload(e.target.files[0]));
  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    if (e.dataTransfer.files[0]) handleFileUpload(e.dataTransfer.files[0]);
  });

  $("btnLoadSample").addEventListener("click", loadBasketballSample);
  $("btnAnalyze").addEventListener("click", runAnalyze);
  $("btnReconstruct").addEventListener("click", runReconstruct);
  $("btnExportHudPng").addEventListener("click", () => exportPng(true));
  $("btnExportCleanPng").addEventListener("click", () => exportPng(false));
  $("btnCopyVideoBundle").addEventListener("click", copyVideoBundle);
  $("btnCopyShowcasePrompt").addEventListener("click", async () => {
    await navigator.clipboard.writeText($("showcaseVideoPrompt").textContent);
    showToast("已复制视频生成 Prompt");
  });

  [
    "chkShowBaseReconstructed",
    "chkHudSkeleton",
    "chkHudProtractor",
    "chkHudTrajectory",
    "chkHudCallouts",
  ].forEach((id) => {
    $(id).addEventListener("change", renderStudioCanvas);
  });

  // Settings Modal
  $("btnOpenSettings").addEventListener("click", () => {
    const cfg = getApiConfig();
    $("cfgBaseUrl").value = cfg.baseUrl || "https://api.openai.com/v1";
    $("cfgApiKey").value = cfg.apiKey || "";
    $("cfgVisionModel").value = cfg.visionModel || "gpt-4o";
    $("cfgImageModel").value = cfg.imageModel || "gpt-image-1";
    $("settingsModal").classList.remove("hidden");
  });
  $("btnCloseSettings").addEventListener("click", () => $("settingsModal").classList.add("hidden"));
  $("btnSaveSettings").addEventListener("click", () => {
    saveApiConfig({
      baseUrl: $("cfgBaseUrl").value.trim(),
      apiKey: $("cfgApiKey").value.trim(),
      visionModel: $("cfgVisionModel").value.trim(),
      imageModel: $("cfgImageModel").value.trim(),
    });
    $("settingsModal").classList.add("hidden");
    showToast("API 配置已保存");
  });
  $("btnClearSettings").addEventListener("click", () => {
    saveApiConfig({});
    $("settingsModal").classList.add("hidden");
    showToast("已切换回本地演示模式");
  });

  // MiniMax-H3 Real Video Demo bindings
  $("btnRefreshH3Demo").addEventListener("click", () => loadH3Demo(true));
  $("btnH3SyncPlay").addEventListener("click", toggleH3SyncPlay);
  $("btnH3SyncReset").addEventListener("click", resetH3SyncVideos);
  $("h3PlaybackRate").addEventListener("change", (e) => {
    const rate = Number(e.target.value || 1);
    state.h3SyncVideos.forEach((v) => {
      v.playbackRate = rate;
    });
  });
  $("h3AudioSourceSelect").addEventListener("change", updateH3AudioMuteState);

  const scrubber = $("h3SyncScrubber");
  scrubber.addEventListener("input", (e) => {
    state.h3SyncSeeking = true;
    const t = Number(e.target.value || 0);
    $("h3TimeCurrent").textContent = `${t.toFixed(2)}s`;
    state.h3SyncVideos.forEach((v) => {
      v.currentTime = t;
    });
  });
  scrubber.addEventListener("change", () => {
    state.h3SyncSeeking = false;
  });

  // V3 Realistic & V2 Dual-Mode bindings
  bindLongDemo(LONG_DEMO_CONFIGS.v3);
  bindV3CoachCompare();
  bindLongDemo(LONG_DEMO_CONFIGS.v2);

  // Preload V3 realistic, V2 dual-mode, basketball sample & H3 demo in background
  loadLongDemo(LONG_DEMO_CONFIGS.v3, false);
  loadLongDemo(LONG_DEMO_CONFIGS.v2, false);
  loadBasketballSample();
  loadH3Demo(false);
  initV5DirectorPanel();

  // Gentle reticle pulse animation
  setInterval(() => {
    state.pulsePhase = (state.pulsePhase + 0.05) % 1;
    if ($("viewShowcase").classList.contains("active")) {
      if ($("leftLayerSelect").value === "stage3_hud") renderCompareHudOverlay("left", "stage3_hud");
      if ($("rightLayerSelect").value === "stage3_hud") renderCompareHudOverlay("right", "stage3_hud");
    } else if ($("viewStudio").classList.contains("active") && state.originalImgEl && !state.dragJointKey) {
      renderStudioCanvas();
    }
  }, 90);
}

/* ==================== V5 NORMALIZED DIRECTOR COMPILER & ATTRIBUTION ==================== */

const v5DirectorState = {
  catalog: null,
  shotsConfig: null,
  selectedSymptomId: null,
};

function _fillSelect(selectEl, itemsObj, preferId) {
  if (!selectEl) return;
  selectEl.innerHTML = "";
  Object.values(itemsObj || {}).forEach((item) => {
    const opt = document.createElement("option");
    opt.value = item.id;
    opt.textContent = item.label || item.title || item.id;
    selectEl.appendChild(opt);
  });
  if (preferId && itemsObj && itemsObj[preferId]) {
    selectEl.value = preferId;
  }
}

async function compileV5DirectorSelection() {
  const shotId = $("v5ShotSelect")?.value || "hl01";
  const topologyId = $("v5TopologySelect")?.value;
  const angleId = $("v5AngleSelect")?.value;
  const motionId = $("v5MotionSelect")?.value;
  const lensId = $("v5LensSelect")?.value;
  const ballId = $("v5BallSelect")?.value;

  const topoObj = v5DirectorState.catalog?.conditioning_topologies?.[topologyId];
  if ($("v5TopologyNote") && topoObj) {
    $("v5TopologyNote").innerHTML = `<strong>${escapeHtml(topoObj.label)}</strong>：${escapeHtml(topoObj.summary)}`;
  }

  try {
    const res = await fetch("/api/director-compile", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        shot_id: shotId,
        conditioning_topology: topologyId,
        camera_angle: angleId,
        camera_motion: motionId,
        lens_grade: lensId,
        ball_physics: ballId,
      }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const compiled = await res.json();
    $("v5CompiledPromptPre").textContent = compiled.payload?.prompt || "";
    $("v5CompiledPayloadPre").textContent = JSON.stringify(compiled.payload || {}, null, 2);
    $("v5DirectorStatusChip").textContent = `已编译 ${shotId} · ${topologyId}`;
  } catch (err) {
    $("v5DirectorStatusChip").textContent = `编译失败: ${err.message}`;
  }
}

function renderV5AttributionDetail(symptomId) {
  const matrix = v5DirectorState.catalog?.attribution_matrix || [];
  const item = matrix.find((m) => m.symptom_id === symptomId) || matrix[0];
  if (!item) return;
  v5DirectorState.selectedSymptomId = item.symptom_id;

  document.querySelectorAll("#v5SymptomTabs .v5-symptom-btn").forEach((btn) => {
    const active = btn.dataset.sid === item.symptom_id;
    btn.classList.toggle("btn-amber", active);
    btn.classList.toggle("btn-ghost", !active);
  });

  const rec = item.recommended_slot || {};
  const canApply = Boolean(rec.conditioning_topology || rec.ball_physics || rec.lens_grade);
  const fixItems = (item.single_var_fix || []).map((s) => `<li>${escapeHtml(s)}</li>`).join("");

  $("v5AttrDetailCard").innerHTML = `
    <div class="v5-attr-row"><strong>问题症状：</strong>${escapeHtml(item.symptom)}</div>
    <div class="v5-attr-row"><strong>归因层级：</strong><span class="chip chip-warn">${escapeHtml(item.root_layer)}</span></div>
    <div class="v5-attr-row"><strong>因果机制：</strong>${escapeHtml(item.mechanism)}</div>
    <div class="v5-attr-row"><strong>V1–V5 实证：</strong>${escapeHtml(item.evidence)}</div>
    <div class="v5-attr-row"><strong>最小单变量修复：</strong><ul class="v5-attr-fix-list">${fixItems}</ul></div>
    ${
      canApply
        ? `<div><button type="button" class="btn btn-sm btn-cyan" id="btnV5ApplyAttrFix">一键应用单变量修复参数并重编译</button></div>`
        : ""
    }
  `;

  const applyBtn = $("btnV5ApplyAttrFix");
  if (applyBtn) {
    applyBtn.addEventListener("click", () => {
      if (rec.conditioning_topology && $("v5TopologySelect")) $("v5TopologySelect").value = rec.conditioning_topology;
      if (rec.ball_physics && $("v5BallSelect")) $("v5BallSelect").value = rec.ball_physics;
      if (rec.lens_grade && $("v5LensSelect")) $("v5LensSelect").value = rec.lens_grade;
      compileV5DirectorSelection();
      showToast("已按逻辑归因矩阵应用最小单变量修复参数");
    });
  }
}

function applyShotPresetToControls(shotId) {
  const shot = v5DirectorState.shotsConfig?.shots?.[shotId];
  if (!shot) return;
  if ($("v5TopologySelect")) $("v5TopologySelect").value = shot.conditioning_topology;
  if ($("v5AngleSelect")) $("v5AngleSelect").value = shot.camera_angle;
  if ($("v5MotionSelect")) $("v5MotionSelect").value = shot.camera_motion;
  if ($("v5LensSelect")) $("v5LensSelect").value = shot.lens_grade;
  if ($("v5BallSelect")) $("v5BallSelect").value = shot.ball_physics;
  compileV5DirectorSelection();
}

async function initV5DirectorPanel() {
  if (!$("v5DirectorSection")) return;
  try {
    const res = await fetch("/api/director-config");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    v5DirectorState.catalog = data.catalog;
    v5DirectorState.shotsConfig = data.shots_config;

    const shots = data.shots_config?.shots || {};
    const shotSelect = $("v5ShotSelect");
    shotSelect.innerHTML = "";
    Object.values(shots).forEach((s) => {
      const opt = document.createElement("option");
      opt.value = s.id;
      opt.textContent = `${s.id} · ${s.title}`;
      shotSelect.appendChild(opt);
    });

    const cat = data.catalog;
    _fillSelect($("v5TopologySelect"), cat.conditioning_topologies, "ref_v2v_free_camera");
    _fillSelect($("v5AngleSelect"), cat.camera_angles, "courtside_low_angle_wide");
    _fillSelect($("v5MotionSelect"), cat.camera_motions, "dolly_push_in_follow_arc");
    _fillSelect($("v5LensSelect"), cat.lens_grades, "sony_fx3_24mm_low_hero");
    _fillSelect($("v5BallSelect"), cat.ball_physics_presets, "single_ball_pure_swish");

    shotSelect.addEventListener("change", () => applyShotPresetToControls(shotSelect.value));
    ["v5TopologySelect", "v5AngleSelect", "v5MotionSelect", "v5LensSelect", "v5BallSelect"].forEach((id) => {
      $(id)?.addEventListener("change", compileV5DirectorSelection);
    });
    $("btnV5ResetShotSlot")?.addEventListener("click", () => {
      applyShotPresetToControls(shotSelect.value);
      showToast("已恢复当前镜头的规范化推荐槽位");
    });
    $("btnV5CopyPayload")?.addEventListener("click", async () => {
      const text = $("v5CompiledPayloadPre")?.textContent || "";
      try {
        await navigator.clipboard.writeText(text);
        showToast("已复制 MiniMax-H3 结构化 Payload JSON");
      } catch (_) {
        showToast("Payload 已展开，可手动复制");
      }
    });

    const tabsBox = $("v5SymptomTabs");
    tabsBox.innerHTML = "";
    (cat.attribution_matrix || []).forEach((row, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `btn btn-sm ${idx === 0 ? "btn-amber" : "btn-ghost"} v5-symptom-btn`;
      btn.dataset.sid = row.symptom_id;
      btn.textContent = row.symptom.split("（")[0];
      btn.addEventListener("click", () => renderV5AttributionDetail(row.symptom_id));
      tabsBox.appendChild(btn);
    });

    applyShotPresetToControls("hl01");
    renderV5AttributionDetail(cat.attribution_matrix?.[0]?.symptom_id);
  } catch (err) {
    if ($("v5DirectorStatusChip")) {
      $("v5DirectorStatusChip").textContent = `待重启服务加载 (${err.message})`;
    }
  }
}

window.addEventListener("DOMContentLoaded", init);
