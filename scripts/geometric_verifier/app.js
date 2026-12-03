"use strict";

const W = 574, H = 434;
const $ = id => document.getElementById(id);
const canvas = $("image"), ctx = canvas.getContext("2d");
const scratch = document.createElement("canvas");
scratch.width = W; scratch.height = H;
const scratchCtx = scratch.getContext("2d", {willReadFrequently: true});
const overlay = document.createElement("canvas");
overlay.width = W; overlay.height = H;
const overlayCtx = overlay.getContext("2d");
let session, frame = 0, mode = "add", zoom = 1, cursor = null;
let spaceDown = false, pan = null, saving = false;
const states = new Map();

function status(message, error = false) {
  $("status").textContent = message;
  $("status").classList.toggle("error", error);
}
function state() { return states.get(frame); }
function signature(s) { return JSON.stringify([s.baseURL, s.ops]); }
function storageKey(view) {
  return `manual-desk-v1:${session.object_id}:${view.frame}:${view.image_sha256}`;
}
function persist(s = state()) {
  try {
    localStorage.setItem(storageKey(s.view), JSON.stringify({
      baseURL: s.baseURL, ops: s.ops, draft: s.draft, mode: s.mode, savedSignature: s.savedSignature
    }));
  } catch (_) { status("Browser draft storage is unavailable. Save PNGs before closing this page.", true); }
}
function loadImage(url) {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error(`Could not load ${url}`));
    image.src = url;
  });
}
function validPoints(points) {
  return Array.isArray(points) && points.every(p => Array.isArray(p) && p.length === 2
    && p.every(Number.isFinite) && p[0] >= 0 && p[0] <= W && p[1] >= 0 && p[1] <= H);
}

// Rasterize each manually drawn polygon to binary pixels before union/subtraction.
// Antialiased canvas boundary pixels never enter the exported mask as gray values.
function rasterize(base, ops) {
  const mask = new Uint8Array(base);
  for (const op of ops) {
    if (op.mode === "reset") { mask.fill(0); continue; }
    scratchCtx.clearRect(0, 0, W, H);
    scratchCtx.beginPath();
    op.points.forEach(([x, y], i) => i ? scratchCtx.lineTo(x, y) : scratchCtx.moveTo(x, y));
    scratchCtx.closePath(); scratchCtx.fillStyle = "white"; scratchCtx.fill("evenodd");
    const pixels = scratchCtx.getImageData(0, 0, W, H).data;
    for (let i = 0; i < mask.length; i++) {
      if (pixels[4 * i + 3] >= 128) mask[i] = op.mode === "add" ? 255 : 0;
    }
  }
  return mask;
}
function rebuild(s = state()) {
  s.mask = rasterize(s.base, s.ops);
  s.count = s.mask.reduce((count, value) => count + (value === 255 ? 1 : 0), 0);
}
function binaryCanvas(mask) {
  const result = document.createElement("canvas");
  result.width = W; result.height = H;
  const context = result.getContext("2d"), pixels = context.createImageData(W, H);
  for (let i = 0; i < mask.length; i++) {
    const j = 4 * i;
    pixels.data[j] = pixels.data[j + 1] = pixels.data[j + 2] = mask[i];
    pixels.data[j + 3] = 255;
  }
  context.putImageData(pixels, 0, 0);
  return result;
}
function render() {
  const s = state();
  if (!s) return;
  ctx.clearRect(0, 0, W, H);
  if ($("mask-only").checked) ctx.drawImage(binaryCanvas(s.mask), 0, 0);
  else {
    ctx.drawImage(s.image, 0, 0);
    const pixels = overlayCtx.createImageData(W, H);
    const alpha = Math.round(Number($("opacity").value) * 2.55);
    for (let i = 0; i < s.mask.length; i++) if (s.mask[i]) {
      pixels.data[4 * i] = 48; pixels.data[4 * i + 1] = 220;
      pixels.data[4 * i + 2] = 144; pixels.data[4 * i + 3] = alpha;
    }
    overlayCtx.putImageData(pixels, 0, 0); ctx.drawImage(overlay, 0, 0);
  }
  if (s.draft.length) {
    ctx.beginPath();
    s.draft.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
    if (cursor) ctx.lineTo(cursor[0], cursor[1]);
    ctx.lineWidth = 2 / zoom;
    ctx.strokeStyle = mode === "add" ? "#5bffb1" : "#ff835c";
    ctx.stroke();
    for (const [i, [x, y]] of s.draft.entries()) {
      ctx.beginPath(); ctx.arc(x, y, (i === 0 ? 5 : 3) / zoom, 0, 2 * Math.PI);
      ctx.fillStyle = i === 0 ? "white" : ctx.strokeStyle; ctx.fill(); ctx.stroke();
    }
  }
}
function refresh() {
  const s = state();
  if (!s) return;
  $("foreground").textContent = `${s.count.toLocaleString()} foreground pixels`;
  $("close").disabled = s.draft.length < 3;
  $("cancel").disabled = s.draft.length === 0;
  $("undo").disabled = !s.draft.length && !s.ops.length;
  $("redo").disabled = !s.redo.length || Boolean(s.draft.length);
  $("save").disabled = !s.count || Boolean(s.draft.length) || saving;
  $("save").textContent = saving ? "Saving…" : `Save ${String(frame).padStart(6, "0")}.png`;
  $("download").hidden = !s.view.saved_mask;
  $("download").href = s.view.saved_mask || "#";
  $("download").download = `${String(frame).padStart(6, "0")}.png`;
  for (const tool of ["add", "erase"]) {
    $(tool).classList.toggle("active", tool === mode);
    $(tool).setAttribute("aria-pressed", String(tool === mode));
  }
  $("progress").replaceChildren();
  for (const [id, item] of states) {
    const changed = item.savedSignature !== signature(item) || Boolean(item.draft.length);
    const label = item.view.saved_mask ? (changed ? "Saved PNG · draft changed" : "Saved PNG") : "Not saved";
    const line = document.createElement("div");
    line.textContent = `${String(id).padStart(6, "0")}: ${label}`;
    $("progress").append(line);
    $(`frame-${id}`).querySelector("span").textContent = item.view.saved_mask ? (changed ? "•" : "✓") : "";
    $(`frame-${id}`).classList.toggle("active", id === frame);
    $(`frame-${id}`).setAttribute("aria-pressed", String(id === frame));
  }
  render();
}
function commit() {
  const s = state();
  if (s.draft.length < 3) return;
  const candidate = {mode, points: s.draft.map(p => [...p])};
  if (!rasterize(new Uint8Array(W * H), [{...candidate, mode: "add"}]).some(Boolean)) {
    status("That polygon has no pixel area. Add a wider region or cancel it.", true); return;
  }
  s.ops.push(candidate); s.redo = []; s.draft = []; cursor = null;
  rebuild(); persist(); refresh(); status("Polygon applied. Add another region, erase a region, or save this frame.");
}
function cancel() { state().draft = []; cursor = null; persist(); refresh(); }
function undo() {
  const s = state();
  if (s.draft.length) s.draft.pop();
  else if (s.ops.length) s.redo.push(s.ops.pop());
  rebuild(); persist(); refresh();
}
function redo() {
  const s = state();
  if (!s.draft.length && s.redo.length) s.ops.push(s.redo.pop());
  rebuild(); persist(); refresh();
}
function setMode(next) {
  if (state()?.draft.length) { status("Close or cancel the current polygon before changing tools.", true); return; }
  mode = next; state().mode = mode; persist();
  for (const tool of ["add", "erase"]) {
    $(tool).classList.toggle("active", tool === mode);
    $(tool).setAttribute("aria-pressed", String(tool === mode));
  }
  status(mode === "add" ? "Click vertices to add foreground." : "Click around a region to erase it from the mask.");
  render();
}
function setZoom(value, anchor) {
  const viewport = $("viewport"), old = zoom;
  zoom = Math.max(0.25, Math.min(8, value));
  canvas.style.width = `${W * zoom}px`; canvas.style.height = `${H * zoom}px`;
  $("zoom").value = String(zoom * 100); $("zoom-label").textContent = `${Math.round(zoom * 100)}%`;
  if (anchor) {
    viewport.scrollLeft = (viewport.scrollLeft + anchor[0] - 20) * zoom / old + 20 - anchor[0];
    viewport.scrollTop = (viewport.scrollTop + anchor[1] - 20) * zoom / old + 20 - anchor[1];
  }
  render();
}
function coordinates(event) {
  const rect = canvas.getBoundingClientRect();
  return [Math.max(0, Math.min(W, (event.clientX - rect.left) * W / rect.width)),
          Math.max(0, Math.min(H, (event.clientY - rect.top) * H / rect.height))];
}
canvas.addEventListener("pointerdown", event => {
  if (!state()) return;
  canvas.focus({preventScroll: true});
  if (spaceDown || event.button === 1) {
    event.preventDefault(); canvas.setPointerCapture(event.pointerId);
    pan = {x: event.clientX, y: event.clientY, left: $("viewport").scrollLeft, top: $("viewport").scrollTop}; return;
  }
  if (event.button !== 0) return;
  const p = coordinates(event), points = state().draft;
  if (points.length >= 3 && Math.hypot(p[0] - points[0][0], p[1] - points[0][1]) * zoom < 9) commit();
  else { points.push(p); persist(); refresh(); }
});
canvas.addEventListener("pointermove", event => {
  if (pan) {
    $("viewport").scrollLeft = pan.left - (event.clientX - pan.x);
    $("viewport").scrollTop = pan.top - (event.clientY - pan.y); return;
  }
  cursor = coordinates(event);
  $("coordinates").textContent = `x ${Math.min(W - 1, Math.floor(cursor[0]))} · y ${Math.min(H - 1, Math.floor(cursor[1]))} · 574 × 434`;
  if (state()?.draft.length) render();
});
canvas.addEventListener("pointerleave", () => { cursor = null; render(); });
canvas.addEventListener("pointerup", () => { pan = null; });
canvas.addEventListener("pointercancel", () => { pan = null; });
canvas.addEventListener("contextmenu", event => event.preventDefault());
$("viewport").addEventListener("wheel", event => {
  if (!event.ctrlKey && !event.metaKey) return;
  event.preventDefault();
  const rect = $("viewport").getBoundingClientRect();
  setZoom(zoom * Math.exp(-event.deltaY * 0.005), [event.clientX - rect.left, event.clientY - rect.top]);
}, {passive: false});
document.addEventListener("keydown", event => {
  if (!state() || ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) return;
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z") {
    event.preventDefault(); event.shiftKey ? redo() : undo(); return;
  }
  if (["BUTTON", "A"].includes(document.activeElement.tagName)) return;
  if (event.code === "Space") { spaceDown = true; canvas.classList.add("panning"); event.preventDefault(); }
  else if (event.key === "Enter") { event.preventDefault(); commit(); }
  else if (event.key === "Escape") { event.preventDefault(); cancel(); }
  else if (event.key === "Backspace") { event.preventDefault(); if (state().draft.length) { state().draft.pop(); persist(); refresh(); } }
});
document.addEventListener("keyup", event => {
  if (event.code === "Space") { spaceDown = false; canvas.classList.remove("panning"); }
});
window.addEventListener("blur", () => { spaceDown = false; pan = null; canvas.classList.remove("panning"); });
$("add").onclick = () => setMode("add"); $("erase").onclick = () => setMode("erase");
$("close").onclick = commit; $("cancel").onclick = cancel;
$("undo").onclick = undo; $("redo").onclick = redo;
$("reset").onclick = () => {
  if (!state() || !confirm(`Reset all annotations for frame ${frame}? Undo can restore them. The saved PNG stays until you save a replacement.`)) return;
  const s = state(); s.ops.push({mode: "reset"}); s.redo = []; s.draft = [];
  rebuild(); persist(); refresh(); status("Frame reset. Undo restores the previous annotations.");
};
$("zoom").oninput = () => setZoom(Number($("zoom").value) / 100);
$("zoom-in").onclick = () => setZoom(zoom * 1.25); $("zoom-out").onclick = () => setZoom(zoom / 1.25);
$("fit").onclick = () => setZoom(Math.min(($("viewport").clientWidth - 40) / W, ($("viewport").clientHeight - 40) / H));
$("opacity").oninput = render; $("mask-only").onchange = render;
for (const button of document.querySelectorAll("[data-frame]")) button.onclick = () => {
  if (!states.size) return;
  frame = Number(button.dataset.frame); mode = state().mode; cursor = null; refresh();
  status("Annotate visible source pixels. Each frame keeps its own polygons and undo history.");
};
$("save").onclick = async () => {
  const s = state(), id = s.view.frame;
  if (!s.count || s.draft.length || saving) return;
  const savedSignature = signature(s), exportCanvas = binaryCanvas(s.mask);
  saving = true; refresh();
  try {
    const blob = await new Promise(resolve => exportCanvas.toBlob(resolve, "image/png"));
    if (!blob) throw new Error("Browser could not encode PNG");
    const response = await fetch(`/api/masks/${String(id).padStart(6, "0")}`, {
      method: "POST", headers: {"Content-Type": "image/png", "X-Annotation-Token": session.token}, body: blob
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    s.savedSignature = savedSignature; s.view.saved_mask = result.download;
    persist(s); status(`Saved ${String(id).padStart(6, "0")}.png · ${result.foreground_pixels.toLocaleString()} foreground pixels. ${result.path}`);
  } catch (error) { status(`Save failed: ${error.message}`, true); }
  finally { saving = false; refresh(); }
};

async function init() {
  const response = await fetch("/api/session");
  if (!response.ok) throw new Error("Cannot load annotation session");
  session = await response.json();
  $("object-name").textContent = session.object_id; $("output-path").textContent = session.output_directory;
  if (session.image_size_wh[0] !== W || session.image_size_wh[1] !== H) throw new Error("Unexpected image resolution");
  for (const view of session.views) {
    const image = await loadImage(view.image);
    if (image.naturalWidth !== W || image.naturalHeight !== H) throw new Error("Source image size changed");
    const s = {view, image, base: new Uint8Array(W * H), baseURL: null, ops: [], redo: [], draft: [], mode: "add", savedSignature: null};
    let draft;
    try { draft = JSON.parse(localStorage.getItem(storageKey(view))); } catch (_) { /* Fresh browser session. */ }
    if (draft && Array.isArray(draft.ops) && validPoints(draft.draft)
        && draft.ops.every(op => op.mode === "reset" || (["add", "erase"].includes(op.mode) && validPoints(op.points) && op.points.length >= 3))) {
      s.baseURL = draft.baseURL; s.ops = draft.ops; s.draft = draft.draft; s.savedSignature = draft.savedSignature;
      s.mode = draft.mode === "erase" ? "erase" : "add";
    } else if (view.saved_mask) s.baseURL = view.saved_mask;
    if (s.baseURL) {
      const baseImage = await loadImage(s.baseURL);
      scratchCtx.clearRect(0, 0, W, H); scratchCtx.drawImage(baseImage, 0, 0);
      const pixels = scratchCtx.getImageData(0, 0, W, H).data;
      for (let i = 0; i < s.base.length; i++) s.base[i] = pixels[4 * i] >= 128 ? 255 : 0;
      s.baseURL = binaryCanvas(s.base).toDataURL("image/png");
    }
    if (!draft && view.saved_mask) s.savedSignature = signature(s);
    rebuild(s); states.set(view.frame, s);
  }
  mode = state().mode; setZoom(1); refresh();
  status("Click vertices to trace the desk, then close the polygon. No source masks are generated automatically.");
  document.body.dataset.ready = "true";
}
init().catch(error => { status(error.message, true); document.body.dataset.ready = "error"; });
