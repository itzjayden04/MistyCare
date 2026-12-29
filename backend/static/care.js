// Daily care pages: water, records, routines, exercise, games, family and lists
// (owner request 2026-12-30). Values are written with textContent only.
(() => {
  const hub = window.MistyCareDashboard;
  if (!hub) return;
  const $ = (id) => document.getElementById(id);
  const el = (tag, text, cls) => { const n = document.createElement(tag); if (text !== undefined && text !== null) n.textContent = String(text); if (cls) n.className = cls; return n; };
  const svg = (tag, attrs, text) => { const n = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); if (text !== undefined) n.textContent = text; return n; };
  const run = async (fn, ok) => { try { await fn(); if (ok) hub.notice(ok); } catch (error) { hub.notice(error.message, true); } };
  const post = (path, body, method = "POST") => hub.api(path, { method, body: JSON.stringify(body || {}) });
  const button = (label, cls, fn) => { const b = el("button", label, cls); b.type = "button"; b.addEventListener("click", fn); return b; };
  const time = (iso) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  let connected = false, kinds = {}, routinesLoaded = false;

  const start = (what, choice, label) => run(async () => { await post("/api/v1/care/start", { what, choice: choice || null }); }, `Aisty starts: ${label}.`);
  const addEntry = (body, ok) => run(async () => { await post("/api/v1/care/entries", body); await load(); }, ok);

  // ---------- Water ring ----------
  const drawWater = (w) => {
    const r = 58, length = 2 * Math.PI * r, s = svg("svg", { viewBox: "0 0 148 148", role: "img", "aria-label": `${w.glasses} of ${w.goal} glasses` });
    s.append(svg("circle", { cx: 74, cy: 74, r, fill: "none", stroke: "#dfe7f6", "stroke-width": 14 }),
      svg("circle", { cx: 74, cy: 74, r, fill: "none", stroke: "#1991ee", "stroke-width": 14, "stroke-linecap": w.percent ? "round" : "butt", "stroke-dasharray": length, "stroke-dashoffset": length * (1 - w.percent / 100), transform: "rotate(-90 74 74)", class: "ring" }),
      svg("text", { x: 74, y: 76, "text-anchor": "middle", "font-size": 30, "font-weight": 700, fill: "#0b1b45" }, String(w.glasses)),
      svg("text", { x: 74, y: 98, "text-anchor": "middle", "font-size": 13, fill: "#52607d" }, `of ${w.goal} glasses`));
    $("water-ring").replaceChildren(s);
  };
  document.querySelectorAll("[data-water]").forEach((b) => b.addEventListener("click", () => addEntry({ kind: "WATER", value: Number(b.dataset.water) }, "Water added.")));
  document.querySelectorAll("[data-start]").forEach((b) => b.addEventListener("click", () => start(b.dataset.start, null, b.dataset.start === "MESSAGES" ? "reading messages" : "the check-in")));

  // ---------- Week charts: one small chart per measure ----------
  const chart = (title, days, key, max, unit) => {
    const box = el("div"), s = svg("svg", { viewBox: "0 0 320 150", role: "img", "aria-label": `${title}, last 7 days` });
    const top = Math.max(max, ...days.map((d) => d[key] || 0)), height = (v) => (v / top) * 100;
    s.append(svg("line", { x1: 0, x2: 320, y1: 124, y2: 124, stroke: "#b9c5de" }));
    days.forEach((d, i) => {
      const x = 8 + i * 45, v = d[key], g = svg("g", {});
      g.append(svg("title", {}, `${d.date}: ${v === null ? "no record" : `${v} ${unit}`}`), svg("rect", { x: x - 4, y: 0, width: 42, height: 148, fill: "transparent" }));
      if (v) g.append(svg("rect", { x: x + 5, y: 124 - height(v), width: 24, height: height(v), rx: 4, fill: "#24428d" }), svg("text", { x: x + 17, y: 118 - height(v), "text-anchor": "middle", class: "val" }, String(v)));
      g.append(svg("text", { x: x + 17, y: 141, "text-anchor": "middle" }, new Date(`${d.date}T12:00`).toLocaleDateString([], { weekday: "short" })));
      s.append(g);
    });
    box.append(el("h3", title), s);
    return box;
  };

  // ---------- Routines ----------
  const ROUTINES = [["water", "Remind me to drink water", [["goal", "Glasses a day", "number"], ["every_minutes", "Every (minutes)", "number"], ["start", "From", "time"], ["end", "Until", "time"]]],
    ["move", "Invite me to move", [["every_minutes", "Every (minutes)", "number"], ["start", "From", "time"], ["end", "Until", "time"]]],
    ["checkin", "Daily check-in (mood, sleep, pain, water)", [["at", "Time", "time"]]], ["morning", "Morning briefing", [["at", "Time", "time"]]], ["evening", "Evening summary", [["at", "Time", "time"]]]];
  const drawRoutines = (settings) => {
    $("routine-rows").replaceChildren(...ROUTINES.map(([name, label, fields]) => {
      const row = el("div", null, "routine"), sw = el("label", null, "switch"), box = el("input"); box.type = "checkbox"; box.name = `${name}.remind`; box.checked = settings[name].remind; sw.append(box, el("span", label)); row.append(sw);
      fields.forEach(([key, text, type]) => { const l = el("label", text), i = el("input"); i.type = type; i.name = `${name}.${key}`; i.value = settings[name][key]; i.required = true; l.append(i); row.append(l); });
      return row;
    }));
  };
  $("routine-form").addEventListener("submit", (e) => { e.preventDefault(); const settings = {}; e.target.querySelectorAll("input").forEach((i) => { const [name, key] = i.name.split("."); (settings[name] ||= {})[key] = i.type === "checkbox" ? i.checked : i.type === "number" ? Number(i.value) : i.value; }); run(async () => { const r = await post("/api/v1/care/settings", { settings }, "PUT"); drawRoutines(r.settings); await load(); }, "Routines saved."); });

  // ---------- Record form ----------
  const HINT = { WATER: "Glasses", MOOD: "1 bad to 5 great", SLEEP: "Hours", PAIN: "0 none to 10 worst", BLOOD_PRESSURE: "Higher number", TEMPERATURE: "°C", GLUCOSE: "mmol/L", OXYGEN: "%", WEIGHT: "kg", HEART_RATE: "Beats a minute", EXERCISE: "Minutes" };
  const form = $("care-form");
  const fitForm = () => { const kind = form.elements.kind.value; $("care-value-label").hidden = kind === "MEAL"; form.elements.value.required = kind !== "MEAL"; form.elements.text.required = kind === "MEAL"; $("care-value-label").firstElementChild.textContent = HINT[kind] || "Value"; $("care-value2-label").hidden = kind !== "BLOOD_PRESSURE"; form.elements.value2.required = kind === "BLOOD_PRESSURE"; };
  form.elements.kind.addEventListener("change", fitForm);
  form.addEventListener("submit", (e) => { e.preventDefault(); const f = form.elements, kind = f.kind.value; run(async () => { await post("/api/v1/care/entries", { kind, value: kind === "MEAL" ? null : Number(f.value.value), value2: kind === "BLOOD_PRESSURE" ? Number(f.value2.value) : null, text: f.text.value || null }); f.value.value = f.value2.value = f.text.value = ""; await load(); }, "Record saved."); });

  // ---------- Exercise and games ----------
  const ABOUT = { STRETCH: "Shoulders, neck and hands, seated.", BREATHING: "Three slow breaths together.", ARMS: "Follow Aisty's arms, seated.", MATHS: "Easy sums.", MEMORY: "Repeat the numbers you hear.", WORDS: "What is the opposite?" };
  const cards = (target, list, what) => $(target).replaceChildren(...list.map((x) => { const c = el("div", null, "card"); c.append(el("b", x.title), el("p", ABOUT[x.id] || ""), button("Start", "", () => start(what, x.id, x.title.toLowerCase()))); return c; }));
  const drawCompanion = (c) => {
    if (!c) return;
    $("care-question").hidden = !c.asking; $("care-question-text").textContent = c.asking || "";
    $("exercise-state").textContent = c.exercising ? `Now: ${c.exercising}` : "";
  };
  $("care-answer").addEventListener("submit", (e) => { e.preventDefault(); const t = e.target.elements.text, text = t.value; t.value = ""; run(() => post("/api/v1/assistant/request", { text })); });

  // ---------- Messages, lists, card ----------
  const loadNotes = async () => {
    const notes = (await hub.api("/api/v1/care/notes")).notes;
    const change = (n, done) => run(async () => { await post(`/api/v1/care/notes/${n.id}`, { done }, "PATCH"); await loadNotes(); });
    const remove = (n) => run(async () => { await hub.api(`/api/v1/care/notes/${n.id}`, { method: "DELETE" }); await loadNotes(); }, "Deleted.");
    const line = (n, small, action) => { const d = el("div", null, `note${n.status === "DONE" && !small ? " done" : ""}`), words = el("div", n.text); if (small) words.append(el("small", small)); d.append(words, button(action, "secondary", () => change(n, n.status !== "DONE")), button("Delete", "secondary", () => remove(n))); return d; };
    const messages = notes.filter((n) => n.kind.endsWith("FAMILY"));
    $("message-list").replaceChildren(...(messages.length ? messages.map((n) => line(n, `${n.kind === "FROM_FAMILY" ? `From ${n.sender || "family"} to Aisty's person` : "From Aisty's person to the family"}, ${new Date(n.created_at).toLocaleString()}, ${n.status === "DONE" ? "read" : "not read yet"}`, n.status === "DONE" ? "Mark unread" : "Mark read")) : [el("p", "No messages yet.", "empty")]));
    for (const kind of ["SHOPPING", "TODO"]) { const items = notes.filter((n) => n.kind === kind).sort((a, b) => a.status === b.status ? 0 : a.status === "OPEN" ? -1 : 1); $(`list-${kind}`).replaceChildren(...(items.length ? items.map((n) => line(n, null, n.status === "DONE" ? "Undo" : "Done")) : [el("p", "Empty.", "empty")])); }
  };
  $("message-form").addEventListener("submit", (e) => { e.preventDefault(); const f = e.target.elements; run(async () => { await post("/api/v1/care/notes", { kind: "FROM_FAMILY", text: f.text.value, sender: f.sender.value || null }); f.text.value = ""; await loadNotes(); }, "Message left. Aisty will announce it."); });
  $("list-form").addEventListener("submit", (e) => { e.preventDefault(); const f = e.target.elements; run(async () => { await post("/api/v1/care/notes", { kind: f.kind.value, text: f.text.value }); f.text.value = ""; await loadNotes(); }, "Added."); });
  const loadCard = async () => { const card = (await hub.api("/api/v1/care/card")).card; for (const [k, v] of Object.entries(card)) $("card-form").elements[k].value = v; };
  $("card-form").addEventListener("submit", (e) => { e.preventDefault(); run(() => post("/api/v1/care/card", Object.fromEntries(new FormData(e.target)), "PUT"), "Emergency card saved."); });

  // ---------- Load ----------
  const ACTIONS = [["Good morning briefing", () => start("BRIEFING", "morning", "the briefing")], ["Daily check-in", () => start("CHECK_IN", null, "the check-in")], ["Stretch together", () => start("EXERCISE", "STRETCH", "a stretch")], ["Play a memory game", () => start("GAME", "MEMORY", "the memory game")], ["Drank a glass of water", () => addEntry({ kind: "WATER", value: 1 }, "Water added.")]];
  $("quick-actions").replaceChildren(...ACTIONS.map(([label, fn]) => button(label, "secondary", fn)));
  const load = async () => {
    const d = await hub.api("/api/v1/care");
    if (!Object.keys(kinds).length) { kinds = d.kinds; form.elements.kind.replaceChildren(...Object.entries(kinds).filter(([k]) => k !== "GAME").map(([k, v]) => { const o = el("option", v.label); o.value = k; return o; })); fitForm(); }
    drawWater(d.water);
    const mood = d.today.filter((e) => e.kind === "MOOD").pop(), next = d.reminders_today[0];
    const tiles = [["Water", `${d.water.glasses} of ${d.water.goal} glasses`], ["Mood", mood ? mood.shown : "not asked yet"], ["Next reminder", next ? `${time(next.at)} ${next.title}` : "none today"], ["Records today", d.today.length]];
    $("glance").replaceChildren(...tiles.map(([k, v]) => { const t = el("div", null, "tile"); t.append(el("strong", k), el("span", v)); return t; }));
    const table = el("table");
    d.today.slice().reverse().forEach((e) => { const tr = el("tr"), last = el("td"); last.append(button("Delete", "secondary", () => run(async () => { await hub.api(`/api/v1/care/entries/${e.id}`, { method: "DELETE" }); await load(); }, "Record deleted."))); tr.append(el("td", time(e.occurred_at)), el("td", e.label), el("td", e.text && e.text !== e.shown ? `${e.shown} (${e.text})` : e.shown), last); table.append(tr); });
    $("care-today").replaceChildren(d.today.length ? table : el("p", "Nothing recorded yet today.", "empty"));
    $("care-readings").replaceChildren(...(d.readings.length ? d.readings.map((e) => { const t = el("div", null, "tile"); t.append(el("strong", e.label), el("span", e.shown), el("small", new Date(e.occurred_at).toLocaleString(), "subtle")); return t; }) : [el("p", "No readings yet.", "empty")]));
    $("care-trends").replaceChildren(chart("Water (glasses)", d.days, "water", d.water.goal, "glasses"), chart("Mood (1 bad to 5 great)", d.days, "mood", 5, "of 5"), chart("Sleep (hours)", d.days, "sleep", 8, "hours"), chart("Exercise (minutes)", d.days, "exercise", 10, "minutes"));
    if (!routinesLoaded) { drawRoutines(d.settings); routinesLoaded = true; }
    if (d.companion && !$("exercise-cards").children.length) { cards("exercise-cards", d.companion.routines, "EXERCISE"); cards("game-cards", d.companion.games, "GAME"); }
    drawCompanion(d.companion);
    const games = (await hub.api("/api/v1/care/entries?kind=GAME&days=30&limit=10")).entries, scores = el("table");
    games.forEach((e) => { const tr = el("tr"); tr.append(el("td", new Date(e.occurred_at).toLocaleString()), el("td", e.text), el("td", `${Math.round(e.value / 20)} of 5`)); scores.append(tr); });
    $("game-scores").replaceChildren(games.length ? scores : el("p", "No games played yet.", "empty"));
  };
  const loadAll = () => { load().catch((e) => hub.notice(e.message, true)); loadNotes().catch(() => {}); };
  let pending = null;
  window.addEventListener("aisty:live", (e) => {
    if (e.detail.assistant) drawCompanion(e.detail.assistant.care);
    if (connected && pending === null && e.detail.events.some((x) => x.channel === "care" || x.channel === "speech")) pending = setTimeout(() => { pending = null; if (connected) loadAll(); }, 1200);
  });
  window.addEventListener("mistycare:connected", () => { connected = true; routinesLoaded = false; loadAll(); loadCard().catch(() => {}); });
  window.addEventListener("mistycare:refresh", loadAll);
  window.addEventListener("mistycare:disconnected", () => {
    connected = false;
    for (const id of ["glance", "care-today", "care-readings", "care-trends", "game-scores", "message-list", "list-SHOPPING", "list-TODO", "routine-rows", "water-ring"]) $(id).replaceChildren(el("p", "Disconnected.", "empty"));
    for (const id of ["card-form", "care-form", "message-form", "list-form"]) $(id).reset();
    $("care-question").hidden = true;
  });
})();
