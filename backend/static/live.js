// Input & Output, thinking process and the live 3D view (owner request 2026-12-30).
// Uses the page's authenticated API helper; values are written with textContent only.
(() => {
  const hub = window.MistyCareDashboard;
  if (!hub) return;
  const $ = (id) => document.getElementById(id);
  const el = (tag, text, cls) => { const n = document.createElement(tag); if (text !== undefined && text !== null) n.textContent = String(text); if (cls) n.className = cls; return n; };
  const INPUTS = ["voice", "microphone", "typed", "dashboard", "sensor", "camera"];
  const OUTPUTS = ["speech", "face", "light", "body", "wheels", "notification"];
  const DIRECTIONS = { IN: "Input", OUT: "Output", THINK: "Decision" };
  const MAX_ROWS = 400;
  let connected = false, run = 0, lastId = 0, events = [], channels = {}, paused = false, page = "overview";
  let traces = [], chosen = null, follow = true;
  const clock = (iso) => new Date(iso).toLocaleTimeString([], { hour12: false });

  // ---------- Ports ----------
  const ports = {};
  const makePorts = () => {
    for (const [target, list] of [["live-in", INPUTS], ["live-out", OUTPUTS]]) {
      $(target).replaceChildren(...list.map((key) => { const box = el("div", null, "port"), value = el("span", "nothing yet"); box.append(el("b", channels[key] || key), value); ports[`${target}:${key}`] = [box, value]; return box; }));
    }
  };
  const hit = (event) => {
    const port = ports[`${event.direction === "IN" ? "live-in" : "live-out"}:${event.channel}`];
    if (!port || event.direction === "THINK") return;
    const [box, value] = port, text = `${event.title}${event.detail ? ": " + event.detail : ""}`;
    value.textContent = text; box.title = text; box.classList.add("on");
    box.classList.remove("hit"); void box.offsetWidth; box.classList.add("hit");
  };

  // ---------- Stream ----------
  const matches = (e) => (!$("live-direction").value || e.direction === $("live-direction").value) && (!$("live-channel").value || e.channel === $("live-channel").value)
    && (!$("live-find").value || `${e.title} ${e.detail || ""}`.toLowerCase().includes($("live-find").value.toLowerCase()));
  const row = (e) => {
    const r = el("div", null, `ev ${e.direction}${e.ok ? "" : " bad"}`), what = el("div", null, "what");
    what.append(document.createTextNode(e.title + (e.ok ? "" : " (not done)")));
    if (e.detail) what.append(el("small", `  ${e.detail}`));
    if (e.repeats) what.append(el("small", `  (and ${e.repeats} more like it)`));
    r.append(el("time", clock(e.time)), el("span", DIRECTIONS[e.direction] || e.direction, "dir"), el("span", channels[e.channel] || e.channel, "ch"), what);
    return r;
  };
  const drawAll = () => { const shown = events.filter(matches).slice(-MAX_ROWS).reverse(); $("live-list").replaceChildren(...(shown.length ? shown.map(row) : [el("p", "Nothing to show yet.", "empty")])); };
  const addRows = (list) => {
    const box = $("live-list"), fresh = list.filter(matches);
    if (!fresh.length) return;
    const empty = box.querySelector(".empty"); if (empty) empty.remove();
    box.prepend(...fresh.reverse().map(row));
    while (box.children.length > MAX_ROWS) box.lastChild.remove();
  };
  for (const id of ["live-direction", "live-channel"]) $(id).addEventListener("change", drawAll);
  $("live-find").addEventListener("input", drawAll);
  $("live-pause").addEventListener("click", () => { paused = !paused; $("live-pause").textContent = paused ? "Continue" : "Pause"; if (!paused) drawAll(); });
  $("live-clear").addEventListener("click", async () => { try { await hub.api("/api/v1/live", { method: "DELETE" }); events = []; drawAll(); traces = []; chosen = null; drawTraces(); } catch (error) { hub.notice(error.message, true); } });

  // ---------- Live figure ----------
  const STATES = { IDLE: "Resting", WORKING: "Working", LISTENING: "Listening", GREETING: "Answering", STOPPED: "Stopped" };
  let speechAt = 0;
  const drawState = (state, assistant) => {
    if (window.Aisty3D) window.Aisty3D.set(state);
    const speech = state.speech, bubble = $("stage-speech");
    if (speech && speech.at !== speechAt) {
      speechAt = speech.at;
      const left = speech.seconds - (Date.now() / 1000 - speech.at);
      if (left > 0) {
        bubble.textContent = speech.text; bubble.hidden = false;
        if (window.Aisty3D) window.Aisty3D.talk(left);
        setTimeout(() => { if (speechAt === speech.at) bubble.hidden = true; }, left * 1000 + 800);
      }
    } else if (!speech) bubble.hidden = true;
    const wheels = state.wheels || {}, moving = wheels.linear || wheels.angular;
    const label = assistant ? (assistant.state === "IDLE" && assistant.awake ? "Awake" : STATES[assistant.state] || assistant.state) : "Assistant off";
    $("stage-state").replaceChildren(...[label, `Face: ${(state.expression || "neutral").toLowerCase()}`, moving ? "Wheels: moving" : "Wheels: still",
      state.arms ? `Arms: ${Math.round(state.arms.left)}° / ${Math.round(state.arms.right)}°` : "Arms: down", state.head ? `Head turn: ${Math.round(state.head.yaw)}°` : "Head: straight"].map((t) => el("span", t, "badge")));
    $("live-core-text").textContent = label;
  };

  // ---------- Polling: the server answers as soon as something happens ----------
  const poll = async (mine) => {
    while (connected && mine === run) {
      try {
        const data = await hub.api(`/api/v1/live?after=${lastId}&wait=${lastId ? 8 : 0}`);
        if (mine !== run) return;
        if (!Object.keys(channels).length) {
          channels = data.channels; makePorts();
          $("live-channel").append(...Object.entries(channels).map(([k, v]) => { const o = el("option", v); o.value = k; return o; }));
        }
        if (data.restarted) events = [];
        lastId = data.last_id;
        events = events.concat(data.events).slice(-1500);
        data.events.forEach(hit);
        if (!paused) addRows(data.events);
        $("live-core").classList.add("live");
        $("live-counts").textContent = `${data.counts.IN} in, ${data.counts.OUT} out`;
        drawState(data.state, data.assistant);
        window.dispatchEvent(new CustomEvent("aisty:live", { detail: data }));
        if (page === "thinking" && data.events.some((e) => e.trace_id !== null)) await loadTraces();
        await new Promise((r) => setTimeout(r, 250)); // several quick events come as one update
      } catch (error) {
        if (mine !== run || !connected) return;
        $("live-core").classList.remove("live"); $("live-core-text").textContent = "Not connected";
        if (/Administrator|read-only/.test(error.message)) { $("live-list").replaceChildren(el("p", "The live view needs the administrator token.", "empty")); $("think-list").replaceChildren(el("p", "The thinking view needs the administrator token.", "empty")); return; }
        await new Promise((r) => setTimeout(r, 4000));
      }
    }
  };

  // ---------- Thinking process ----------
  const drawDetail = () => {
    const trace = traces.find((t) => t.id === chosen), box = $("think-detail");
    if (!trace) { box.replaceChildren(el("p", "Pick a request on the left.", "empty")); return; }
    const opened = new Set([...box.querySelectorAll("details[open]")].map((d) => d.dataset.step)), before = Number(box.dataset.trace) === trace.id ? box.querySelectorAll(".chain li").length : 0;
    box.dataset.trace = trace.id;
    const chain = el("ol", null, "chain");
    trace.steps.forEach((s, index) => {
      const li = el("li", null, `${s.kind === "reasoning" ? "reasoning" : ""}${s.ok ? "" : " bad"}${index >= before ? " new" : ""}`);
      li.append(el("b", s.stage), document.createTextNode(s.text + " "), el("time", `${(s.at_ms / 1000).toFixed(1)} s`));
      if (s.detail) { const d = el("details"); d.dataset.step = index; d.open = opened.has(String(index)) || (s.kind === "reasoning" && index >= before); d.append(el("summary", s.kind === "reasoning" ? "AI's own words" : "Details"), el("pre", s.detail)); li.append(d); }
      chain.append(li);
    });
    const parts = [el("h3", trace.input ? `"${trace.input}"` : trace.trigger), chain];
    if (trace.result) { const p = el("p", null, "question"); p.append(el("b", "Result: "), document.createTextNode(trace.result)); parts.push(p); }
    box.replaceChildren(...parts);
  };
  const drawTraces = () => {
    const label = { RUNNING: "thinking now", DONE: "done", FAILED: "failed", WAITING: "waiting" };
    if (follow && traces.length) chosen = traces[0].id;
    $("think-list").replaceChildren(...(traces.length ? traces.map((t) => {
      const b = el("button", null, t.id === chosen ? "active" : ""); b.type = "button";
      b.append(el("b", t.input || t.trigger), el("small", `${clock(t.started)}, ${t.steps.length} steps, ${label[t.status] || t.status}`));
      b.addEventListener("click", () => { chosen = t.id; follow = t.id === traces[0].id; drawTraces(); });
      return b;
    }) : [el("p", "No requests yet. Ask Aisty something, by voice or under Talk.", "empty")]));
    drawDetail();
  };
  const loadTraces = async () => { const data = await hub.api("/api/v1/live/thinking?limit=30"); traces = data.traces; $("think-toggle").checked = data.ai_thinking; $("think-toggle").disabled = !data.ai_available; drawTraces(); };
  $("think-toggle").addEventListener("change", async (e) => { try { await hub.api("/api/v1/live/thinking", { method: "PUT", body: JSON.stringify({ enabled: e.target.checked }) }); hub.notice(e.target.checked ? "The AI thinks step by step." : "The AI answers straight away."); } catch (error) { hub.notice(error.message, true); } });

  window.addEventListener("aisty:page", (e) => { page = e.detail; if (page === "thinking" && connected) loadTraces().catch(() => {}); });
  window.addEventListener("mistycare:connected", () => { connected = true; lastId = 0; events = []; run += 1; page = location.hash.slice(1) || page; $("live-list").replaceChildren(); poll(run); loadTraces().catch(() => {}); });
  window.addEventListener("mistycare:disconnected", () => {
    connected = false; run += 1; events = []; traces = []; chosen = null; follow = true;
    $("live-list").replaceChildren(el("p", "Disconnected.", "empty")); $("think-list").replaceChildren(el("p", "Disconnected.", "empty")); $("think-detail").replaceChildren();
    $("live-core").classList.remove("live"); $("live-core-text").textContent = "Offline"; $("live-counts").textContent = ""; $("stage-speech").hidden = true; $("stage-state").replaceChildren();
    if (Object.keys(channels).length) makePorts();
  });
})();
