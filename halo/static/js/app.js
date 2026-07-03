/* Halo frontend — talks to the FastAPI backend, animates the guardian UI. */
"use strict";

const API = "/api";
const GAUGE_CIRCUMFERENCE = 2 * Math.PI * 82; // matches r=82 in the SVG

/* ---------------- state ---------------- */
let demoTimer = null;
let demoRunning = false;
let audioCtx = null;
let dangerAlerted = false;

/* ---------------- tiny helpers ---------------- */
const $ = (id) => document.getElementById(id);

function escapeHtml(s) {
  return s.replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function escapeRegex(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** Highlight matched scam phrases inside already-escaped text. */
function highlightHits(text, hits) {
  let html = escapeHtml(text);
  const phrases = [...new Set((hits || []).map((h) => h.phrase))]
    .sort((a, b) => b.length - a.length);
  for (const p of phrases) {
    html = html.replace(new RegExp(escapeRegex(escapeHtml(p)), "gi"), (m) => `<mark>${m}</mark>`);
  }
  return html;
}

/* ---------------- alarm beep (Web Audio API) ---------------- */
function ensureAudioCtx() {
  if (!audioCtx) {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (Ctx) audioCtx = new Ctx();
  }
  return audioCtx;
}

function playAlarm() {
  const ctx = ensureAudioCtx();
  if (!ctx) return;
  const t0 = ctx.currentTime;
  [[880, 0], [660, 0.28], [880, 0.56], [660, 0.84]].forEach(([freq, dt]) => {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "square";
    osc.frequency.value = freq;
    gain.gain.setValueAtTime(0.0001, t0 + dt);
    gain.gain.exponentialRampToValueAtTime(0.18, t0 + dt + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.0001, t0 + dt + 0.24);
    osc.connect(gain).connect(ctx.destination);
    osc.start(t0 + dt);
    osc.stop(t0 + dt + 0.26);
  });
}

/* ---------------- gauge + fusion rendering ---------------- */
function renderFusion(fusion) {
  const trust = fusion.trust_score;
  const offset = GAUGE_CIRCUMFERENCE * (1 - trust / 100);
  $("gauge-fill").style.strokeDashoffset = offset.toFixed(1);
  animateNumber($("gauge-number"), trust);
  $("level-chip").textContent = fusion.level;
  $("gauge-card").dataset.level = fusion.level;
  document.body.dataset.level = fusion.level;
  $("advice-box").textContent = fusion.advice;
  renderBreakdown(fusion.breakdown);
}

function animateNumber(el, target) {
  const start = parseInt(el.textContent, 10) || 0;
  const t0 = performance.now();
  const dur = 700;
  function tick(now) {
    const k = Math.min(1, (now - t0) / dur);
    el.textContent = Math.round(start + (target - start) * k);
    if (k < 1) requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
}

const SIGNAL_LABELS = {
  transcript_scam_intent: "Transcript scam intent",
  synthetic_voice: "Synthetic voice",
  escalation_trend: "Escalation trend",
};

function renderBreakdown(breakdown) {
  $("breakdown").innerHTML = (breakdown || []).map((b) => {
    const value = b.value === null || b.value === undefined ? null : b.value;
    const pct = value === null ? 0 : Math.round(value * 100);
    const label = SIGNAL_LABELS[b.name] || b.name;
    const valText = value === null ? "n/a" : `${pct}%`;
    return `<div class="bd-row ${pct >= 55 ? "hot" : ""}">
      <div class="bd-label"><span>${label} (w=${b.weight})</span><span>${valText}</span></div>
      <div class="bd-bar"><span style="width:${pct}%"></span></div>
    </div>`;
  }).join("");
}

/* ---------------- signals panel ---------------- */
let signalCount = 0;

function resetSignals() {
  signalCount = 0;
  $("signal-count").textContent = "0";
  $("signal-list").innerHTML = '<li class="signal-empty">No detections yet. Halo is listening…</li>';
}

function addSignals(record) {
  const list = $("signal-list");
  const items = [];
  for (const h of record.text_analysis.hits) {
    items.push(`<li class="signal-item">
      <span class="signal-cat">${escapeHtml(h.category)}</span>
      &ldquo;<mark>${escapeHtml(h.phrase)}</mark>&rdquo; <span class="desc">${escapeHtml(h.description)} (+${h.weight})</span>
    </li>`);
  }
  // LLM mode: reasons without rule hits
  if (!record.text_analysis.hits.length && record.text_analysis.score >= 0.35) {
    for (const r of record.text_analysis.reasons.slice(0, 3)) {
      items.push(`<li class="signal-item"><span class="signal-cat">llm</span>${escapeHtml(r)}</li>`);
    }
  }
  const va = record.voice_analysis;
  if (va && va.score !== null && va.score >= 0.4) {
    items.push(`<li class="signal-item">
      <span class="signal-cat">voice</span>
      Synthetic-voice likelihood <strong>${Math.round(va.score * 100)}%</strong>
      <span class="desc">${escapeHtml(va.grade === "simulated" ? "Simulated reading (scripted demo)" : va.reason)}</span>
    </li>`);
  }
  if (!items.length) return;
  if (signalCount === 0) list.innerHTML = "";
  signalCount += items.length;
  $("signal-count").textContent = String(signalCount);
  list.insertAdjacentHTML("afterbegin", items.join(""));
}

/* ---------------- transcript feed ---------------- */
function addBubble(container, record) {
  const ta = record.text_analysis;
  const flagged = ta.score >= 0.35;
  const riskCls = ta.score >= 0.6 ? "risk-hi" : ta.score >= 0.3 ? "risk-mid" : "";
  const who = record.speaker === "caller" ? "Caller" : "You";
  const va = record.voice_analysis;
  const voiceBit = va && va.score !== null
    ? ` &middot; voice ${Math.round(va.score * 100)}%${va.grade === "simulated" ? " (sim)" : ""}` : "";
  const div = document.createElement("div");
  div.className = `bubble ${record.speaker}${flagged ? " flagged" : ""}`;
  div.innerHTML = `<span class="who">${who}</span>${highlightHits(record.text, ta.hits)}
    <span class="meta">scam intent <span class="${riskCls}">${Math.round(ta.score * 100)}%</span>${voiceBit}</span>`;
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

/* ---------------- alert overlay ---------------- */
function showDangerOverlay(alert) {
  $("alert-title").textContent = alert.title;
  $("alert-message").textContent = alert.message;
  $("alert-overlay").classList.remove("hidden");
  playAlarm();
}

function handleAlert(alert) {
  if (!alert) return;
  if (alert.level === "DANGER" && !dangerAlerted) {
    dangerAlerted = true;
    showDangerOverlay(alert);
  }
}

/* ---------------- shared pipeline-result handling ---------------- */
function resetBoard() {
  dangerAlerted = false;
  renderFusion({ trust_score: 100, level: "SAFE", breakdown: [], advice: "Monitoring…" });
  resetSignals();
}

function consumeResult(container, result) {
  addBubble(container, result.utterance);
  addSignals(result.utterance);
  renderFusion(result.fusion);
  handleAlert(result.alert);
}

/* ---------------- demo player ---------------- */
async function runDemo(scenarioId) {
  stopDemo();
  ensureAudioCtx(); // create on user gesture so the alarm can sound later
  demoRunning = true;
  $("btn-stop-demo").disabled = false;
  $("btn-scam-demo").disabled = true;
  $("btn-safe-demo").disabled = true;
  const feed = $("transcript");
  feed.innerHTML = "";
  resetBoard();
  let sessionId = null;

  async function step() {
    if (!demoRunning) return;
    try {
      const resp = await fetch(`${API}/demo/${scenarioId}/step`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId }),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      sessionId = data.session_id;
      if (data.result) consumeResult(feed, data.result);
      $("demo-status").textContent = `Playing ${scenarioId} — line ${data.index + 1}/${data.total}`;
      if (data.done) {
        $("demo-status").textContent = `Call ended — final trust ${$("gauge-number").textContent}. ` +
          (scenarioId === "grandparent_scam" ? "Halo flagged this call." : "No alarm: normal call.");
        stopDemo();
        return;
      }
      const delay = data.utterance ? data.utterance.delay_ms : 2500;
      demoTimer = setTimeout(step, delay);
    } catch (err) {
      $("demo-status").textContent = `Demo error: ${err.message}`;
      stopDemo();
    }
  }
  step();
}

function stopDemo() {
  demoRunning = false;
  if (demoTimer) { clearTimeout(demoTimer); demoTimer = null; }
  $("btn-stop-demo").disabled = true;
  $("btn-scam-demo").disabled = false;
  $("btn-safe-demo").disabled = false;
}

/* ---------------- paste-transcript analyzer ---------------- */
function parseTranscript(raw) {
  const lines = raw.split("\n").map((l) => l.trim()).filter(Boolean);
  return lines.map((line) => {
    const m = line.match(/^(caller|scammer|them|me|user|you)\s*:\s*(.+)$/i);
    if (m) {
      const tag = m[1].toLowerCase();
      const speaker = ["me", "user", "you"].includes(tag) ? "user" : "caller";
      return { speaker, text: m[2] };
    }
    return { speaker: "caller", text: line };
  });
}

async function analyzePaste() {
  const utterances = parseTranscript($("paste-input").value);
  if (!utterances.length) {
    $("paste-status").textContent = "Paste a transcript first.";
    return;
  }
  ensureAudioCtx();
  const btn = $("btn-analyze-paste");
  btn.disabled = true;
  const feed = $("paste-transcript");
  feed.innerHTML = "";
  resetBoard();
  try {
    const sResp = await fetch(`${API}/session`, { method: "POST" });
    const { session_id } = await sResp.json();
    for (let i = 0; i < utterances.length; i++) {
      $("paste-status").textContent = `Analyzing line ${i + 1}/${utterances.length}…`;
      const resp = await fetch(`${API}/session/${session_id}/utterance`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(utterances[i]),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      consumeResult(feed, await resp.json());
      await new Promise((r) => setTimeout(r, 350)); // let the gauge animate
    }
    $("paste-status").textContent =
      `Done — final trust ${$("gauge-number").textContent} (${$("level-chip").textContent}).`;
  } catch (err) {
    $("paste-status").textContent = `Error: ${err.message}`;
  } finally {
    btn.disabled = false;
  }
}

/* ---------------- WAV upload analyzer ---------------- */
async function analyzeAudio() {
  const input = $("audio-file");
  if (!input.files.length) {
    $("audio-status").textContent = "Choose a .wav file first.";
    return;
  }
  const btn = $("btn-analyze-audio");
  btn.disabled = true;
  $("audio-status").textContent = "Analyzing…";
  try {
    const form = new FormData();
    form.append("file", input.files[0]);
    const resp = await fetch(`${API}/analyze/audio`, { method: "POST", body: form });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();
    renderAudioResult(data);
    $("audio-status").textContent = "";
  } catch (err) {
    $("audio-status").textContent = `Error: ${err.message}`;
  } finally {
    btn.disabled = false;
  }
}

function renderAudioResult(data) {
  const box = $("audio-result");
  const v = data.voice;
  const cls = data.verdict.includes("synthetic") ? "verdict-synthetic"
    : data.verdict.includes("human") ? "verdict-human" : "verdict-inconclusive";
  const scoreText = v.score === null ? "n/a" : `${Math.round(v.score * 100)}% synthetic likelihood`;
  const rows = Object.entries(v.features)
    .map(([k, val]) => `<tr><td>${escapeHtml(k)}</td><td>${val}</td></tr>`).join("");
  box.innerHTML = `
    <h3 class="${cls}">${escapeHtml(data.verdict.toUpperCase())}</h3>
    <div><strong>${scoreText}</strong> &middot; provider: ${escapeHtml(v.provider)}</div>
    <div class="small">${escapeHtml(v.reason)}</div>
    ${rows ? `<table>${rows}</table>` : ""}
    <div class="small">${escapeHtml(data.disclaimer)}</div>`;
  box.classList.remove("hidden");
}

/* ---------------- tabs + init ---------------- */
function initTabs() {
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      document.querySelectorAll(".tab-pane").forEach((p) => p.classList.remove("active"));
      tab.classList.add("active");
      $(`pane-${tab.dataset.tab}`).classList.add("active");
    });
  });
}

async function loadHealth() {
  try {
    const resp = await fetch(`${API}/health`);
    const data = await resp.json();
    const cb = $("badge-classifier");
    const vb = $("badge-voice");
    cb.textContent = `classifier: ${data.modes.scam_classifier}`;
    vb.textContent = `voice: ${data.modes.voice_detector}`;
    if (data.modes.scam_classifier === "real") cb.classList.add("real");
    if (data.modes.voice_detector === "real") vb.classList.add("real");
  } catch {
    $("badge-classifier").textContent = "classifier: offline?";
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initTabs();
  loadHealth();
  $("btn-scam-demo").addEventListener("click", () => runDemo("grandparent_scam"));
  $("btn-safe-demo").addEventListener("click", () => runDemo("family_checkin"));
  $("btn-stop-demo").addEventListener("click", stopDemo);
  $("btn-analyze-paste").addEventListener("click", analyzePaste);
  $("btn-analyze-audio").addEventListener("click", analyzeAudio);
  $("btn-dismiss-alert").addEventListener("click", () => $("alert-overlay").classList.add("hidden"));
  renderFusion({ trust_score: 100, level: "SAFE", breakdown: [],
    advice: "Start a demo call or paste a transcript to begin monitoring." });
});
