"use strict";

const $ = (id) => document.getElementById(id);
const code = $("code"), gutter = $("gutter"), marks = $("marks");
const LINE_H = 21, PAD_TOP = 12;
let errorLines = new Set();
let lastResult = null;

// ---------- tiny DOM helper (textContent only: user code is never parsed as HTML) ----------
function el(tag, props = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") n.className = v;
    else if (k === "text") n.textContent = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v);
  }
  for (const c of kids.flat()) if (c != null) n.append(c.nodeType ? c : document.createTextNode(String(c)));
  return n;
}

// ---------- editor ----------
function renderGutter() {
  const n = code.value.split("\n").length;
  gutter.replaceChildren(...Array.from({ length: n }, (_, i) =>
    el("div", { class: errorLines.has(i + 1) ? "bad" : "", text: i + 1 })));
  syncScroll();
}
function renderMarks(flashLine) {
  marks.replaceChildren();
  for (const ln of errorLines) addMark(ln, "mark");
  if (flashLine) addMark(flashLine, "mark flash");
  syncScroll();
}
function addMark(ln, cls) {
  const m = el("div", { class: cls });
  m.style.top = (PAD_TOP + (ln - 1) * LINE_H) + "px";
  marks.append(m);
}
function syncScroll() {
  gutter.scrollTop = code.scrollTop;
  marks.style.transform = `translateY(${-code.scrollTop}px)`;
}
function updateCursor() {
  const before = code.value.slice(0, code.selectionStart).split("\n");
  $("cursorPos").textContent = `Ln ${before.length}, Col ${before[before.length - 1].length + 1}`;
}
function goToLine(ln) {
  const lines = code.value.split("\n");
  const start = lines.slice(0, ln - 1).reduce((a, l) => a + l.length + 1, 0);
  code.focus();
  code.setSelectionRange(start, start + (lines[ln - 1] || "").length);
  code.scrollTop = Math.max(0, (ln - 4) * LINE_H);
  updateCursor();
}

code.addEventListener("input", () => { errorLines = new Set(); renderGutter(); renderMarks(); });
code.addEventListener("scroll", syncScroll);
code.addEventListener("click", updateCursor);
code.addEventListener("keyup", updateCursor);
code.addEventListener("keydown", (e) => {
  if (e.key === "Tab") {
    e.preventDefault();
    const s = code.selectionStart;
    code.setRangeText("    ", s, code.selectionEnd, "end");
    code.dispatchEvent(new Event("input"));
  } else if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
    e.preventDefault();
    compile();
  } else if (e.key === "Enter") {
    // keep indentation
    const s = code.selectionStart;
    const lineStart = code.value.lastIndexOf("\n", s - 1) + 1;
    const indent = code.value.slice(lineStart, s).match(/^\s*/)[0];
    const extra = code.value[s - 1] === "{" ? "    " : "";
    e.preventDefault();
    code.setRangeText("\n" + indent + extra, s, code.selectionEnd, "end");
    code.dispatchEvent(new Event("input"));
  }
});

// ---------- tabs ----------
document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => showTab(t.dataset.tab)));
function showTab(name) {
  document.querySelectorAll(".tab").forEach((t) => {
    const on = t.dataset.tab === name;
    t.classList.toggle("active", on);
    t.setAttribute("aria-selected", on);
  });
  document.querySelectorAll(".tab-body").forEach((b) => b.classList.toggle("hidden", b.id !== "tab-" + name));
}

// ---------- API ----------
async function api(path, body) {
  const r = await fetch(path, {
    method: body ? "POST" : "GET",
    headers: body ? { "content-type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || `request failed (${r.status})`);
  return data;
}

async function compile() {
  const btn = $("compileBtn");
  btn.disabled = true;
  const old = btn.innerHTML;
  btn.replaceChildren(el("span", { class: "spinner" }), " Checking");
  try {
    const res = await api("/api/compile", { source: code.value, use_llm: $("useLlm").checked, run: true });
    lastResult = res;
    render(res);
  } catch (e) {
    $("tab-errors").replaceChildren(el("div", { class: "empty", text: "Error: " + e.message }));
    showTab("errors");
  } finally {
    btn.disabled = false;
    btn.innerHTML = old;
  }
}

async function fixAll() {
  const btn = $("fixAllBtn");
  btn.disabled = true;
  try {
    const res = await api("/api/fix-all", { source: code.value });
    if (res.applied > 0) {
      code.value = res.source;
      code.dispatchEvent(new Event("input"));
    }
    await compile();
    if (res.applied === 0) {
      const tab = $("tab-errors");
      tab.prepend(el("p", { class: "note", text: "No automatic fixes passed verification. Read the explanations below." }));
    }
  } catch (e) {
    alertBox(e.message);
  } finally {
    btn.disabled = false;
  }
}
function alertBox(msg) {
  $("tab-errors").prepend(el("p", { class: "note", text: msg }));
}

// ---------- rendering ----------
function render(res) {
  errorLines = new Set(res.errors.map((e) => e.line));
  renderGutter();
  renderMarks();

  const count = $("errCount");
  count.textContent = res.errors.length ? res.errors.length : "0";
  count.className = "count " + (res.errors.length ? "bad" : "good");

  const tab = $("tab-errors");
  tab.replaceChildren();
  if (res.note) tab.append(el("p", { class: "note", text: res.note }));

  if (res.ok) {
    tab.append(el("div", { class: "banner" }, el("b", { text: "✓ Compiled with 0 errors." }),
      el("span", { text: ` ${res.run && res.run.ok ? "Program ran — see Output." : ""}` })));
  } else {
    const phase = res.semantic_ran ? "semantic" : "syntax";
    tab.append(el("p", { class: "muted small", text:
      `${res.errors.length} error(s) found by the ${phase} phase${res.semantic_ran ? "" : " (type checks run once the syntax is fixed)"} · ${res.elapsed_ms} ms` }));
    res.items.forEach((it) => tab.append(errorCard(it, res)));
  }

  renderOutput(res);
  renderTokens(res.tokens || []);
  renderAst(res.ast);
  showTab(res.ok && res.run ? "output" : "errors");
}

function errorCard(it, res) {
  const e = it.error;
  const head = el("div", { class: "card-head" },
    el("span", { class: "code-chip", text: e.code }),
    el("span", { class: "card-title", text: e.title }),
    el("button", { class: "lineref", type: "button", text: `line ${e.line}:${e.col} →`, onclick: () => goToLine(e.line) }));

  const body = el("div", { class: "card-body" },
    el("p", { class: "label", text: "Compiler says" }),
    el("div", { class: "std", text: e.standard }));

  if (it.explanation) {
    body.append(el("p", { class: "label", text: "ClearCompile says" }), el("p", { class: "explain", text: it.explanation }));
  }
  if (it.fix) {
    const diff = el("div", { class: "diff" });
    for (const d of it.fix.diff) {
      if (d.before != null) diff.append(el("div", { class: "del" }, el("span", { class: "ln", text: "-" + d.line }), d.before));
      diff.append(el("div", { class: "add" }, el("span", { class: "ln", text: "+" + (d.op === "insert_after" ? d.line + 1 : d.line) }), d.after));
    }
    body.append(el("p", { class: "label", text: "Suggested fix" }), diff,
      el("div", { class: "fix-row" },
        el("button", { class: "btn small primary", type: "button", text: "Apply fix", onclick: () => applyFix(it.fix) }),
        el("span", { class: "verified", text: "Verified — " + it.fix.verification.reason })));
  } else if (it.explanation) {
    body.append(el("p", { class: "nofix", text: "No automatic fix: this one needs a decision only you can make." }));
  }

  const card = el("article", { class: "card" }, head, body);
  if (it.attempts) card.append(footer(it));
  return card;
}

function footer(it) {
  const who = it.explained_by === "llm"
    ? el("span", { class: "by-llm", text: "Explained by Claude" + (it.cached ? " (cached)" : "") })
    : el("span", { text: "Built-in explanation" });
  const list = el("ul");
  for (const a of it.attempts) {
    if (a.source === "llm") {
      list.append(el("li", { class: a.accepted ? "" : "rej",
        text: a.accepted ? "Claude's answer passed verification." : "Claude's answer rejected: " + a.reason }));
    } else {
      list.append(el("li", { text: "Built-in rules used." + (a.fix_rejected ? " Their fix was rejected: " + a.fix_rejected : "") }));
    }
  }
  if (it.llm_error) list.append(el("li", { class: "rej", text: "AI unavailable: " + it.llm_error }));
  return el("div", { class: "card-foot" },
    el("details", {}, el("summary", {}, who, " · how this was checked"), list));
}

function applyFix(fix) {
  const firstLine = fix.diff[0].op === "insert_after" ? fix.diff[0].line + 1 : fix.diff[0].line;
  code.value = fix.fixed_source;
  errorLines = new Set();
  renderGutter();
  renderMarks(firstLine);
  setTimeout(compile, 250);
}

function renderOutput(res) {
  const tab = $("tab-output");
  if (!res.run) {
    tab.replaceChildren(el("div", { class: "empty", text: "Fix the compile errors to run the program." }));
    return;
  }
  const pre = el("pre", { class: "out" });
  pre.append(res.run.output.length ? res.run.output.join("\n") : "(no output)");
  if (!res.run.ok) pre.append("\n", el("span", { class: "rt-err", text: `runtime error on line ${res.run.line}: ${res.run.error}` }));
  tab.replaceChildren(el("p", { class: "muted small", text: `Executed by the tree-walking interpreter · ${res.run.steps} steps` }), pre);
}

function renderTokens(tokens) {
  const tbody = el("tbody");
  tokens.forEach((t, i) => tbody.append(el("tr", {},
    el("td", { class: "muted", text: i + 1 }), el("td", { class: "k-" + t.kind, text: t.kind }),
    el("td", { class: "k-" + t.kind, text: t.kind === "STRING" ? `"${t.value}"` : t.value }),
    el("td", { class: "muted", text: `${t.line}:${t.col}` }))));
  $("tab-tokens").replaceChildren(
    el("p", { class: "muted small", text: `${tokens.length} tokens` }),
    el("table", { class: "tokens" }, el("thead", {}, el("tr", {}, el("th", { text: "#" }), el("th", { text: "kind" }),
      el("th", { text: "value" }), el("th", { text: "pos" }))), tbody));
}

function renderAst(ast) {
  const tab = $("tab-ast");
  if (!ast) { tab.replaceChildren(el("div", { class: "empty", text: "No tree." })); return; }
  tab.replaceChildren(el("div", { class: "tree" }, astNode(ast, "", 0)));
}
function astNode(node, label, depth) {
  if (node === null || typeof node !== "object") {
    return el("div", { class: "leaf" }, el("span", { class: "at", text: label ? label + ": " : "" }), JSON.stringify(node));
  }
  if (Array.isArray(node)) {
    const d = el("details", depth < 3 ? { open: "" } : {}, el("summary", {}, el("span", { class: "at", text: `${label} [${node.length}]` })));
    node.forEach((c, i) => d.append(astNode(c, String(i), depth + 1)));
    return d;
  }
  const scalars = Object.entries(node).filter(([k, v]) => k !== "node" && (v === null || typeof v !== "object"));
  const kids = Object.entries(node).filter(([k, v]) => v !== null && typeof v === "object");
  const summary = el("summary", {}, el("span", { class: "at", text: label ? label + ": " : "" }),
    el("span", { class: "nm", text: node.node || "" }), " ",
    el("span", { class: "at", text: scalars.map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(" ") }));
  const d = el("details", depth < 4 ? { open: "" } : {}, summary);
  kids.forEach(([k, v]) => d.append(astNode(v, k, depth + 1)));
  return d;
}

// ---------- boot ----------
$("compileBtn").addEventListener("click", compile);
$("fixAllBtn").addEventListener("click", fixAll);
$("langBtn").addEventListener("click", () => $("langDialog").showModal());

(async function boot() {
  try {
    const [health, examples] = await Promise.all([api("/api/health"), api("/api/examples")]);
    const pill = $("llmPill");
    if (health.llm_enabled) {
      pill.textContent = "AI on · " + health.model;
      pill.classList.add("on");
    } else {
      pill.textContent = "AI off · built-in rules";
      $("useLlm").checked = false;
      $("useLlm").disabled = true;
    }
    const sel = $("exampleSelect");
    examples.forEach((ex, i) => sel.append(el("option", { value: i, text: ex.title })));
    sel.addEventListener("change", () => {
      code.value = examples[sel.value].source;
      code.dispatchEvent(new Event("input"));
      compile();
    });
    code.value = examples[0].source;
  } catch (e) {
    code.value = "int age = 20\nprint(age);\n";
  }
  renderGutter();
  compile();
})();
