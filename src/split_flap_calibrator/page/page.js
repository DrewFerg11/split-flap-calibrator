"use strict";

const $ = (id) => document.getElementById(id);
const me = crypto.getRandomValues(new Uint32Array(2)).join("-"); // the page that starts a run sends its pictures
const LAG = 250; // ms: longer than a webcam's own delay, so a picture never shows the flaps from before a move
let demo = false, track = null, places = [], sending = 0, last = null;
let kept = {}; // camera settings that are held

async function call(path, body) {
  const reply = await fetch(path, {
    method: "POST", headers: { "X-Sfcal": "1", "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}),
  });
  const answer = await reply.json();
  if (!reply.ok) throw new Error(answer.error);
  return answer;
}

function say(text, kind = "error") {
  $("message").textContent = text ? text[0].toUpperCase() + text.slice(1) : "";
  $("message").dataset.kind = kind;
}

async function attempt(button, work) {
  say("");
  button.disabled = true;
  try { await work(); } catch (error) { say(error.message); } finally { button.disabled = false; }
}

// Camera

async function openCamera(id) {
  if (!navigator.mediaDevices) throw new Error("the browser only allows the camera at http://localhost or over HTTPS");
  track?.stop();
  kept = {};
  const size = { width: { ideal: 1920 }, height: { ideal: 1080 } };
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: id ? { ...size, deviceId: { exact: id } } : size });
  } catch (error) {
    const why = { NotAllowedError: "the browser wasn't allowed to use the camera", NotFoundError: "there is no camera",
      NotReadableError: "another program is using the camera" };
    throw new Error(why[error.name] ?? `the camera didn't open: ${error.message}`);
  }
  track = stream.getVideoTracks()[0];
  $("video").srcObject = stream;
  await $("video").play();
  track.addEventListener("ended", () => say("the camera was unplugged or turned off"));
  const cameras = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput");
  $("cameras").replaceChildren(...cameras.map((c, i) => new Option(c.label || `Camera ${i + 1}`, c.deviceId)));
  $("cameras").value = track.getSettings().deviceId;
  $("video").hidden = $("camera-controls").hidden = false;
  $("no-camera").hidden = true;
  await holdStill();
}

/**
 * Keep exposure and focus as they are now. A camera that adjusts itself looks like flaps changing.
 * White balance stays automatic: a webcam reported a wrong value for it, and holding that turned the picture blue.
 */
async function holdStill() {
  const can = track.getCapabilities?.() ?? {}, held = [];
  // Cameras remember what was held the last time, also when that was wrong.
  for (const mode of ["whiteBalanceMode", "exposureMode", "focusMode"]) {
    if (!can[mode]?.includes("continuous")) continue;
    try {
      await track.applyConstraints({ advanced: [{ ...kept, [mode]: "continuous" }] });
      kept = { ...kept, [mode]: "continuous" };
    } catch { /* it stays as it is */ }
  }
  await new Promise((done) => setTimeout(done, 1500)); // let it adjust to the room
  const now = track.getSettings();
  for (const [mode, value, name] of [["exposureMode", "exposureTime", "exposure"], ["focusMode", "focusDistance", "focus"]]) {
    if (!can[mode]?.includes("manual")) continue;
    const fixed = { [mode]: "manual" };
    if (now[value] !== undefined) fixed[value] = now[value];
    try {
      await track.applyConstraints({ advanced: [{ ...kept, ...fixed }] });
      held.push(name);
      kept = { ...kept, ...fixed };
    } catch { /* this one stays automatic */ }
  }
  const { width, height } = track.getSettings();
  const range = held.includes("exposure") && can.exposureTime;
  $("exposure-label").hidden = !range;
  if (range) $("exposure").value = 100 * Math.log(now.exposureTime / range.min) / Math.log(range.max / range.min);
  $("camera-note").textContent = `${width} × ${height}. ` + (held.includes("exposure")
    ? `Held still: ${held.join(", ")}.`
    : "This camera's exposure can't be held from the browser, so keep the light in the room steady during a run.");
}

async function setExposure() {
  const range = track.getCapabilities().exposureTime;
  kept.exposureTime = range.min * (range.max / range.min) ** ($("exposure").value / 100);
  await track.applyConstraints({ advanced: [kept] });
}

/** A frame that the camera took after now. */
function freshFrame() {
  const from = performance.now() + LAG, video = $("video");
  return new Promise((done) => {
    const look = (now) => (now >= from ? done(video) : video.requestVideoFrameCallback(look));
    video.requestVideoFrameCallback(look);
  });
}

async function demoFrame() {
  const picture = $("demo-picture");
  picture.src = `api/demo.jpg?${performance.now()}`;
  await picture.decode();
  return picture;
}

async function sendPicture(number) {
  const source = await (demo ? demoFrame() : freshFrame());
  const canvas = document.createElement("canvas");
  canvas.width = source.videoWidth ?? source.naturalWidth;
  canvas.height = source.videoHeight ?? source.naturalHeight;
  canvas.getContext("2d").drawImage(source, 0, 0);
  const picture = await new Promise((done) => canvas.toBlob(done, "image/jpeg", 0.95));
  await fetch(`api/picture?owner=${me}&number=${number}`, {
    method: "POST", headers: { "X-Sfcal": "1", "Content-Type": "image/jpeg" }, body: picture,
  });
}

// Display

function target() { return { controller: $("controller").value.trim(), password: $("password").value || null }; }

function showFlaps(flaps) {
  $("flaps-state").textContent = flaps.error ? `can't be used: ${flaps.error}`
    : flaps.drums.length ? `${flaps.drums.join(", ")}${flaps.outlines.length ? "" : " (icons and arrows not included)"}`
    : "none yet, choose one";
  $("flaps").open = !flaps.drums.length;
}

function showBoard(modules) {
  places = modules;
  const rows = Map.groupBy ? Map.groupBy(modules, (m) => m.row ?? 0) : modules.reduce((all, m) => all.set(m.row ?? 0, [...(all.get(m.row ?? 0) ?? []), m]), new Map());
  $("board").replaceChildren(...[...rows].map(([row, members]) => {
    const shelf = document.createElement("div");
    shelf.className = "shelf";
    for (const m of members) {
      const tile = document.createElement("label"), box = document.createElement("input"), face = document.createElement("span");
      tile.className = "tile";
      tile.dataset.address = box.value = face.textContent = m.address;
      box.type = "checkbox";
      box.checked = true;
      box.setAttribute("aria-label", `Module ${m.address}`);
      tile.append(box, face);
      shelf.append(tile);
    }
    const all = document.createElement("button");
    all.type = "button";
    all.textContent = row ? `Row ${row}` : "All";
    all.title = "Choose all or none of this row";
    all.addEventListener("click", () => {
      const boxes = [...shelf.querySelectorAll("input")], on = !boxes.every((b) => b.checked);
      for (const box of boxes) box.checked = on;
    });
    shelf.append(all);
    return shelf;
  }));
  $("modules").hidden = $("actions").hidden = false;
}

const GUIDES = "https://github.com/DrewFerg11/split-flap-calibrator/blob/main/docs/";
const NOT_CONNECTED = $("project-name").textContent;

/** Which project the display belongs to: their names are easy to mix up. Without one: not connected. */
function showProject(display, size = "") {
  $("project").toggleAttribute("data-connected", Boolean(display));
  $("project-name").textContent = display ?? NOT_CONNECTED;
  $("project-size").textContent = size;
  $("guide").hidden = !display;
  if (display) $("guide").href = `${GUIDES}${display.toLowerCase()}.md`;
  for (const part of document.querySelectorAll("[data-display]")) part.hidden = part.dataset.display !== display;
}

/** Another address may be another display: nothing can start there before it is connected. */
function disconnect() {
  showProject();
  $("modules").hidden = $("actions").hidden = $("report").hidden = true;
  $("boxes").replaceChildren();
}

async function connect() {
  const asked = target();
  const { display, modules, flaps, undo } = await call("api/connect", asked);
  if (target().controller !== asked.controller) throw new Error("the address was changed meanwhile: connect again");
  if (!modules.length) throw new Error("the controller doesn't know any modules yet: use Scan on its page");
  localStorage.setItem("controller", asked.controller);
  showProject(display, `${modules.length} modules`);
  if (demo) $("flaps").hidden = true;
  if (flaps) showFlaps(flaps);
  showBoard(modules);
  $("undo").hidden = !undo;
}

const readJson = async (file) => {
  try { return JSON.parse(await file.text()); } catch { throw new Error(`${file.name} isn't a JSON file`); }
};

function askDrums() {
  $("outline-drums").replaceChildren(...[...$("outline-files").files].map((file) => {
    const label = document.createElement("label"), name = document.createElement("input");
    label.textContent = `Which drum is ${file.name} for?`;
    name.value = file.name.match(/^(header-)?(name|digit)/)?.[0].replace("-", "_") ?? "";
    name.placeholder = "digit";
    label.append(name);
    return label;
  }));
}

async function saveFlaps() {
  const [file] = $("list-file").files;
  if (!file) throw new Error("choose the app's flap-sets.json first");
  const outlines = {}, names = [...$("outline-drums").querySelectorAll("input")].map((i) => i.value.trim());
  for (const [i, outline] of [...$("outline-files").files].entries()) outlines[names[i]] = await readJson(outline);
  showFlaps(await call("api/flaps", { list: await readJson(file), outlines }));
}

// Runs

async function start() {
  if (!demo && track?.readyState !== "live") throw new Error("turn on the camera first");
  const modules = [...document.querySelectorAll(".tile input:checked")].map((box) => Number(box.value));
  if (!modules.length) throw new Error("choose the modules in view");
  const command = document.querySelector("[name=command]:checked").value;
  $("report").hidden = true;
  $("boxes").replaceChildren();
  for (const tile of document.querySelectorAll(".tile")) delete tile.dataset.result;
  const { pictures } = await call("api/start", { ...target(), command, modules, owner: me });
  $("bar").dataset.pictures = pictures;
}

function verdict(m) {
  if (m.verdict) return m.verdict;
  if (m.problem) return ["bad", m.problem];
  if (m.change) return m.change.saved
    ? ["good", `New offset saved (${m.change.old} → ${m.change.new}), now ${flaps(m.change.after)}`]
    : ["bad", `Not changed: ${m.change.text}`];
  const wrong = m.faults.filter((f) => f.kind === "fault").length;
  if (wrong) return ["bad", `${wrong} ${wrong === 1 ? "flap looks" : "flaps look"} wrong`];
  if (last.flaps_known && !m.recognized) return ["bad", "Its flaps weren't recognized, so it was left alone"];
  if (m.left) return [m.left === "already in the middle" ? "good" : "bad", m.left[0].toUpperCase() + m.left.slice(1)];
  if (m.early !== null && Math.abs(m.early) >= 0.25) return ["change", "Calibrate it"];
  if (!last.flaps_known) return ["change", "In the middle of a flap, but maybe not the right one"];
  return ["good", "Fine"];
}

const flaps = (value) => (value === null ? "" : `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(value).toFixed(2)} flap`);

function showReport(result) {
  last = result;
  let fine = 0, measured = 0;
  $("off").textContent = result.off ?? "Stops early by";
  $("rows").replaceChildren(...result.modules.map((m) => {
    const [kind, text] = verdict(m), row = document.createElement("tr");
    fine += kind === "good";
    measured += kind !== "bad";
    row.dataset.result = kind;
    const tile = document.querySelector(`.tile[data-address="${m.address}"]`);
    if (tile) tile.dataset.result = kind;
    for (const [value, name] of [[m.address, ""], [m.off ?? flaps(m.early), "number"], [text, "result"]]) {
      const cell = row.insertCell();
      cell.textContent = value;
      cell.className = name;
    }
    const list = document.createElement("ul"), unknown = m.faults.filter((f) => f.kind === "unknown");
    const lines = m.faults.filter((f) => f.kind === "fault")
      .map((f) => `Flap ${f.flap}${f.name === undefined ? "" : ` (${f.name})`}${f.half === "both" ? "" : `, ${f.half} half`}: ${f.problem}`);
    if (unknown.length) lines.push(`No artwork to compare with: ${[...new Set(unknown.map((f) => f.flap))].join(", ")}`);
    list.replaceChildren(...lines.map((line) => Object.assign(document.createElement("li"), { textContent: line })));
    const cell = row.insertCell();
    if (m.checked) cell.append(`${m.checked} checked`);
    if (lines.length) cell.append(list);
    return row;
  }));
  const all = result.modules.length;
  const [count, are] = result.flaps_known ? [fine, "are fine"] : [measured, "were measured"];
  $("verdict").textContent = (count === all ? `All ${all} modules ${are}.` : `${count} of ${all} modules ${are}.`)
    + (result.command === "calibrate" ? "" : " No settings were saved.")
    + (result.flaps_known ? "" : " Choose the flap list and measure again to see whether they show the right flap.")
    + (result.note ? ` ${result.note}` : "");
  $("report").hidden = false;
  showBoxes(result.modules);
  if (result.backup) $("undo").hidden = false;
}

function showBoxes(modules) {
  const source = demo ? $("demo-picture") : $("video"), svg = $("boxes"), ns = "http://www.w3.org/2000/svg";
  svg.setAttribute("viewBox", `0 0 ${source.videoWidth ?? source.naturalWidth} ${source.videoHeight ?? source.naturalHeight}`);
  svg.replaceChildren(...modules.filter((m) => m.box).flatMap((m) => {
    const [x, y, width, height] = m.box, color = `var(--${verdict(m)[0]})`;
    const box = document.createElementNS(ns, "rect"), text = document.createElementNS(ns, "text");
    for (const [name, value] of Object.entries({ x, y, width, height })) box.setAttribute(name, value);
    box.style.stroke = color;
    text.setAttribute("x", x);
    text.setAttribute("y", y - 6);
    text.style.fontSize = `${Math.max(16, height / 4)}px`;
    text.style.strokeWidth = "4px";
    text.style.fill = "#fff";
    text.textContent = m.address;
    return [box, text];
  }));
}

function show(state) {
  const mine = state.owner === me;
  $("start").disabled = $("controller").disabled = state.running;
  $("undo").disabled = state.running;
  $("stop").hidden = !state.running || !state.owner; // an undo has no owner and takes a moment only
  $("progress").hidden = !state.running;
  $("doing").textContent = state.doing + (state.running && state.owner && !mine ? " (started from another page)" : "");
  $("bar").value = Math.min(0.97, state.pictures / ($("bar").dataset.pictures ?? 150));
  if (state.error && mine) say(state.error);
  if (state.result && state.result !== last && !state.running) showReport(state.result);
  if (mine && state.wanted && state.wanted !== sending) {
    sending = state.wanted;
    sendPicture(sending).catch((error) => say(`a picture didn't arrive: ${error.message}`));
  }
  if (!state.running) sending = 0;
}

async function follow() {
  let seen = "";
  for (;;) {
    try {
      const reply = await fetch(`api/state${seen === "" ? "" : `?seen=${seen}`}`);
      const { version, ...state } = await reply.json();
      if (version !== seen) show(state);
      seen = version;
    } catch {
      say("the calibrator doesn't answer: is it still running?");
      seen = "";
      await new Promise((done) => setTimeout(done, 2000));
    }
  }
}

document.addEventListener("visibilitychange", () => {
  if (document.hidden && !$("progress").hidden) say("keep this page in front during a run: a hidden page gets no camera pictures");
});
$("open-camera").addEventListener("click", (e) => attempt(e.target, () => openCamera()));
$("cameras").addEventListener("change", (e) => attempt(e.target, () => openCamera(e.target.value)));
$("exposure").addEventListener("change", (e) => attempt(e.target, setExposure));
$("connect").addEventListener("submit", (e) => { e.preventDefault(); attempt(e.submitter ?? $("start"), connect); });
$("controller").addEventListener("input", disconnect);
$("outline-files").addEventListener("change", askDrums);
$("save-flaps").addEventListener("click", (e) => attempt(e.target, saveFlaps));
$("start").addEventListener("click", (e) => attempt(e.target, start));
$("stop").addEventListener("click", (e) => attempt(e.target, () => call("api/stop")));
$("undo").addEventListener("click", (e) => attempt(e.target, async () => {
  const { modules } = await call("api/undo", target());
  $("report").hidden = true;
  $("boxes").replaceChildren();
  for (const tile of document.querySelectorAll(".tile")) delete tile.dataset.result;
  say(modules.map((m) => `Module ${m.address ?? m.uid}: ${m.text}`).join(". ") + ".", "news");
}));

(async () => {
  const about = await (await fetch("api/about")).json();
  demo = about.demo;
  $("controller").value = localStorage.getItem("controller") ?? "";
  if (demo) {
    $("demo").hidden = $("demo-picture").hidden = false;
    $("no-camera").hidden = $("connect").hidden = true;
    await demoFrame();
    await connect();
  }
  follow();
})();
