"use strict";

const get = id => document.getElementById(id);
const names = {
  brute_force: "Brute force",
  branch_bound_v1: "Branch and bound V1",
  branch_bound_v2: "Branch and bound V2",
  dp_bottom_up: "Dynamic programming (bottom-up)",
  dp_top_down: "Dynamic programming (top-down)",
  greedy: "Greedy",
  randomized_greedy: "Randomized greedy",
  local_search: "Local search"
};
const randomized = name => ["randomized_greedy", "local_search"].includes(name);
const runtime = t => t < 1 ? (1000*t).toFixed(3) + " ms" : t.toFixed(3) + " s";

let config, file, preview, latest, timer;
let mode = "manual";
let runs = [];
let revision = 0;
let inputError = "";

async function api(path, body) {
  const options = body ? {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body)
  } : {};
  const response = await fetch("/api/" + path, options);
  const data = await response.json();
  if (!response.ok) throw Error(data.error || "Request failed.");
  return data;
}

function input() {
  if (mode === "file") return file;
  return {mode, n: get("size").value, text: get("sets").value};
}

function updateControls(message = "") {
  const name = get("method").value;
  get("seed").hidden = get("seedLabel").hidden = !randomized(name);
  const cutoff = preview && name === "dp_bottom_up" && preview.n > config.limit;
  if (cutoff) message = "Bottom-up DP supports up to " + config.limit + " elements. Choose another method.";
  get("error").textContent = inputError || message;
  get("error").hidden = !get("error").textContent;
  get("run").disabled = !preview || !!cutoff || get("controls").classList.contains("busy");
}

function busy(label) {
  get("controls").classList.toggle("busy", !!label);
  for (const control of get("controls").querySelectorAll("button, input, select, textarea")) {
    if (control.id !== "run") control.disabled = !!label;
  }
  get("clear").disabled = !!label;
  if (label) get("run").disabled = true;
  else get("run").disabled = !preview || (get("method").value === "dp_bottom_up" && preview.n > config.limit);
  get("run").textContent = label || "Run algorithm";
}

// Ignore delayed responses if the user has edited the input again.
function refresh() {
  const current = ++revision;
  clearTimeout(timer);
  preview = null;
  inputError = "";
  render();
  updateControls();
  const data = input();
  if (!data) return;
  timer = setTimeout(async () => {
    try {
      const result = await api("preview", data);
      if (current !== revision) return;
      preview = result;
    } catch (error) {
      if (current !== revision) return;
      inputError = error.message;
    }
    updateControls();
    render();
  }, 180);
}

function switchMode(next) {
  mode = next;
  get("manual").hidden = mode !== "manual";
  get("upload").hidden = mode !== "file";
  get("manualTab").setAttribute("aria-pressed", mode === "manual");
  get("fileTab").setAttribute("aria-pressed", mode === "file");
  refresh();
}

async function upload(item) {
  if (!item || get("controls").classList.contains("busy")) return;
  busy("Reading file…");
  file = null;
  refresh();
  get("filename").textContent = item.name;
  try {
    if (item.size > config.maxBytes) throw Error("Choose a file up to 8 MiB.");
    file = {mode: "file", text: await item.text()};
    refresh();
  } catch (error) {
    inputError = error.message;
    updateControls();
  } finally {
    busy("");
  }
}

async function solve() {
  const algorithm = get("method").value;
  const seed = randomized(algorithm) ? get("seed").value : 42;
  busy("Running…");
  updateControls();
  try {
    const result = await api("solve", {...input(), algorithm, seed});
    if (!latest || result.key !== latest.key) runs = [];
    latest = result;
    // Keep only summary values for earlier runs, since covers can be large.
    const {size, seconds, peak, exact} = result;
    runs.unshift({algorithm, seed: result.seed, size, seconds, peak, exact});
    render();
  } catch (error) {
    updateControls(error.message);
  } finally {
    busy("");
  }
}

function reference() {
  const size = Math.min(...runs.map(r => r.size));
  const exact = runs.filter(r => r.exact);
  if (exact.some(r => r.size !== size)) return {type: "Conflicting results", size: null};
  return {type: exact.length ? "Optimal" : "Best observed", size};
}

function gap(run, ref) {
  return ref.size ? ((run.size / ref.size - 1) * 100).toFixed(1) + "%" : "Unavailable";
}

function drawMatrix(p, selected) {
  get("preview").classList.toggle("full", p.rows.length > 6);
  get("kind").textContent = p.kind;
  get("description").textContent = p.n.toLocaleString() + " elements · " +
    p.m.toLocaleString() + " subsets · " + (100*p.density).toFixed(1) + "% density";
  const table = get("grid");
  table.textContent = "";
  const header = table.createTHead().insertRow();
  for (const label of ["Set", ...p.elements]) {
    header.appendChild(document.createElement("th")).textContent = label;
  }
  const body = table.createTBody();
  p.rows.forEach((subset, i) => {
    const row = body.insertRow();
    if (selected.has(i)) row.className = "chosen";
    const label = "S" + (i+1);
    row.appendChild(document.createElement("th")).textContent = label;
    for (const x of p.elements) {
      const cell = row.insertCell();
      const member = subset.includes(x);
      cell.title = label + (member ? " contains " : " excludes ") + x;
      cell.appendChild(document.createElement("i")).className = member ? "dot" : "empty";
    }
  });
  get("limit").hidden = p.n === p.elements.length && p.m === p.rows.length;
  get("limit").textContent = "Showing the first " + p.rows.length + " sets × " + p.elements.length + " elements. Solver uses all data.";
}

function showSets(count) {
  const list = get("selected");
  const end = Math.min(latest.size, list.childElementCount + count);
  for (let i = list.childElementCount; i < end; i++) {
    const row = document.createElement("div");
    row.className = "set";
    row.appendChild(document.createElement("strong")).textContent = "S" + (latest.indices[i]+1);
    row.appendChild(document.createElement("code")).textContent = "{" + latest.cover[i].join(", ") + "}";
    list.appendChild(row);
  }
  get("more").hidden = end === latest.size;
}

function render() {
  const solved = preview && latest && latest.key === preview.key;
  get("solution").hidden = get("history").hidden = get("greenKey").hidden = !solved;
  get("intro").hidden = !!solved || mode === "file";

  document.querySelector(".columns").classList.toggle("solved", !!solved);
  get("matrix").hidden = get("kind").hidden = !preview;
  get("description").textContent = "Enter subsets or upload a file to preview the instance.";
  if (!preview) return;
  drawMatrix(preview, new Set(solved ? latest.indices : []));
  if (!solved) return;

  const r = latest;
  const ref = reference();
  get("methodName").textContent = names[r.algorithm] + (r.exact ? " · Exact" : " · Heuristic");
  get("count").textContent = r.size + (r.size === 1 ? " set" : " sets");
  get("time").textContent = runtime(r.seconds);
  get("memory").textContent = r.peak.toFixed(2) + " MiB";
  get("reference").textContent = ref.type + (ref.size ? " (" + ref.size + ")" : "");
  get("gap").textContent = gap(r, ref);
  get("coverage").textContent = "✓ " + r.n + " / " + r.n + " covered";
  get("selected").textContent = "";
  showSets(6);

  get("compareTip").hidden = runs.length > 1;
  get("compareTip").textContent = "Run another algorithm on this input to compare cover size, time and memory.";
  get("results").textContent = "";
  for (const run of runs) {
    const row = get("results").insertRow();
    const values = [names[run.algorithm], run.size, (1000*run.seconds).toFixed(3),
      run.peak.toFixed(2), gap(run, ref)];
    for (const value of values) row.insertCell().textContent = value;
    if (randomized(run.algorithm)) {
      row.cells[0].appendChild(document.createElement("small")).textContent = "Seed " + run.seed;
    }
  }
}

function exportResult() {
  const {algorithm, seed, n, m, key, kind, exact, seconds, peak, size, indices, cover} = latest;
  const ref = reference();
  const data = {algorithm, seed, n, m, key, kind, exact, seconds, peakMiB: peak,
    size, indicesZeroBased: indices, cover, reference: ref, gap: gap(latest, ref)};
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type:"application/json"}));
  link.download = algorithm + "-cover.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1500);
}

async function start() {
  config = await api("config");
  for (const exact of [true, false]) {
    const group = document.createElement("optgroup");
    group.label = exact ? "Exact algorithms" : "Heuristics";
    for (const name of config.methods) {
      if (config.exact.includes(name) === exact) group.appendChild(new Option(names[name], name));
    }
    get("method").appendChild(group);
  }
  get("method").value = "greedy";
  get("limits").textContent = "Each run times one solver call. Peak memory includes the Python worker. Limits are " +
    config.timeout + " seconds and " + config.memory + " MiB. Bottom-up DP supports up to " + config.limit + " elements.";
  get("manualTab").onclick = () => switchMode("manual");
  get("fileTab").onclick = () => switchMode("file");
  get("size").oninput = get("sets").oninput = refresh;
  get("example").onclick = () => {
    for (const id of ["size", "sets"]) get(id).value = get(id).defaultValue;
    refresh();
  };
  get("picker").onchange = e => {
    upload(e.target.files[0]);
    e.target.value = "";
  };
  get("drop").onclick = () => get("picker").click();
  get("drop").ondragover = e => e.preventDefault();
  get("drop").ondrop = e => {
    e.preventDefault();
    upload(e.dataTransfer.files[0]);
  };
  get("method").onchange = () => updateControls();
  get("run").onclick = solve;
  get("more").onclick = () => showSets(10);
  get("export").onclick = exportResult;
  get("clear").onclick = () => { runs = []; latest = null; render(); };
  get("help").onclick = () => get("guide").showModal();
  get("close").onclick = () => get("guide").close();
  refresh();
}

start().catch(() => updateControls("Start python ui/server.py and open the local address it prints."));
