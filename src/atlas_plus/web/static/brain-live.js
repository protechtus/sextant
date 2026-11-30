/* Brain, visible: the drawing half of the dashboard's live Brain view.
 *
 * One idea carried through: Brain as an instrument. A pulse (the lease heartbeat, drawn at the
 * moment each one really arrived), a dial (the scheduler's next 24 hours) and a river (what just
 * ran). Every number comes from /api/brain-live/stream; nothing here invents or smooths data.
 * All text goes in with textContent, never as markup.
 *
 * No dependency. Honors prefers-reduced-motion (no animation loop, the trace redraws only when new
 * data arrives). The stream closes while the tab or the page is hidden.
 */
(function () {
  "use strict";
  const tab = document.getElementById("tab-brain");
  const root = document.getElementById("bl-root");
  if (!tab || !root) return;

  const NS = "http://www.w3.org/2000/svg";
  const PULSE_WINDOW = 300;            // seconds shown on the trace
  const STALE_AFTER_MS = 15000;        // no snapshot for this long: the view says it is stale
  const S = { snap: null, skew: 0, lastAt: 0, firstAt: 0, es: null, marks: [], hb: {}, lastProbe: null,
              sig: {}, sizes: {}, grew: {}, sel: null, colors: null, raf: 0, timer: 0, lastFrame: 0,
              dialBuilt: false, retry: 0 };
  const reduce = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : { matches: false };

  // ---- tiny DOM helpers ----
  const $ = (id) => document.getElementById(id);
  function h(tag, cls, text, attrs) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    if (attrs) for (const k in attrs) if (attrs[k] !== null && attrs[k] !== undefined) n.setAttribute(k, attrs[k]);
    return n;
  }
  function sv(tag, attrs, text) {
    const n = document.createElementNS(NS, tag);
    if (attrs) for (const k in attrs) n.setAttribute(k, attrs[k]);
    if (text !== undefined) n.textContent = String(text);
    return n;
  }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  function changed(key, value) {
    const s = JSON.stringify(value);
    if (S.sig[key] === s) return false;
    S.sig[key] = s;
    return true;
  }

  // ---- time and number formatting (the reader's local time, ISO dates) ----
  const now = () => Date.now() + S.skew;   // the server's clock, so a skewed browser clock does not lie
  const ms = (iso) => (iso ? Date.parse(iso) : NaN);
  const p2 = (n) => (n < 10 ? "0" + n : "" + n);
  function isoDate(t) { const d = new Date(t); return d.getFullYear() + "-" + p2(d.getMonth() + 1) + "-" + p2(d.getDate()); }
  function hm(t) { const d = new Date(t); return p2(d.getHours()) + ":" + p2(d.getMinutes()); }
  function hms(t) { const d = new Date(t); return hm(t) + ":" + p2(d.getSeconds()); }
  function stamp(t) {
    if (!isFinite(t)) return "an unknown time";
    return isoDate(t) === isoDate(now()) ? hm(t) : isoDate(t) + " " + hm(t);
  }
  function age(sec) {   // a rough span: "12 s", "3 min", "2 h 14 min", "3 d 4 h"
    if (sec === null || sec === undefined || !isFinite(sec)) return "unknown";
    sec = Math.max(0, Math.floor(sec));
    if (sec < 60) return sec + " s";
    if (sec < 3600) return Math.floor(sec / 60) + " min";
    if (sec < 86400) { const m = Math.floor((sec % 3600) / 60); return Math.floor(sec / 3600) + " h" + (m ? " " + m + " min" : ""); }
    const hrs = Math.floor((sec % 86400) / 3600);
    return Math.floor(sec / 86400) + " d" + (hrs ? " " + hrs + " h" : "");
  }
  function dur(sec) {   // an exact run time: "under 1 s", "12 s", "3 min 04 s", "2 h 14 min"
    if (sec === null || sec === undefined || !isFinite(sec)) return "unknown time";
    if (sec < 1) return "under 1 s";
    sec = Math.floor(sec);
    if (sec < 60) return sec + " s";
    if (sec < 3600) return Math.floor(sec / 60) + " min " + p2(sec % 60) + " s";
    return Math.floor(sec / 3600) + " h " + p2(Math.floor((sec % 3600) / 60)) + " min";
  }
  function clock(sec) { // a ticking counter: "02:14:07", "1 d 02:14:07"
    sec = Math.max(0, Math.floor(sec));
    const d = Math.floor(sec / 86400), r = sec % 86400;
    return (d ? d + " d " : "") + p2(Math.floor(r / 3600)) + ":" + p2(Math.floor((r % 3600) / 60)) + ":" + p2(r % 60);
  }
  function bytes(n) {
    if (n === null || n === undefined) return "";
    if (n < 1024) return n + " B";
    if (n < 1048576) return (n / 1024).toFixed(1) + " kB";
    if (n < 1073741824) return (n / 1048576).toFixed(1) + " MB";
    return (n / 1073741824).toFixed(1) + " GB";
  }
  function count(n) {
    if (n === null || n === undefined) return "?";
    if (n < 10000) return String(n);
    if (n < 1e6) return (n / 1e3).toFixed(1) + "k";
    return (n / 1e6).toFixed(2) + "M";
  }
  const plural = (n, one, many) => n + " " + (n === 1 ? one : many);
  function every(sec) { return sec % 3600 === 0 ? "every " + (sec / 3600) + " h" : "every " + Math.round(sec / 60) + " min"; }

  // ---- colours from the dashboard's tokens (dark and light) ----
  function colors() {
    if (S.colors) return S.colors;
    const cs = getComputedStyle(tab);
    const v = (name, fallback) => (cs.getPropertyValue(name) || "").trim() || fallback;
    S.colors = { ok: v("--bl-ok", "#4ade80"), run: v("--bl-run", "#fbbf24"), bad: v("--bl-bad", "#f87171"),
                 accent: v("--bl-accent", "#22d3ee"), glow: v("--bl-glow", "rgba(34,211,238,.35)"),
                 faint: v("--text-d", "#475569"), grid: v("--border", "#334155"), dim: v("--text-m", "#94a3b8") };
    return S.colors;
  }

  // =========================================================================
  // the stream
  // =========================================================================
  function setLink(kind, text) { const l = $("bl-link"); l.dataset.link = kind; l.textContent = text; }
  function visible() { return tab.classList.contains("active") && !document.hidden; }
  function openStream() {
    if (S.es) return;
    setLink("waiting", "connecting");
    const es = new EventSource("/api/brain-live/stream");
    S.es = es;
    es.onmessage = (e) => { let d; try { d = JSON.parse(e.data); } catch (err) { return; } onSnapshot(d); };
    es.onerror = () => {
      if (es.readyState === 2) {       // closed for good (a refused session, a server that is gone)
        setLink("off", "stream closed");
        if (S.es === es) S.es = null;
        clearTimeout(S.retry);
        S.retry = setTimeout(() => { if (visible()) openStream(); }, 5000);
      } else {
        setLink("waiting", "reconnecting");
      }
    };
  }
  function closeStream() { if (S.es) { S.es.close(); S.es = null; } clearTimeout(S.retry); }
  function sync() {
    if (visible()) {
      openStream();
      if (!S.timer) S.timer = setInterval(tick, 1000);
      if (!reduce.matches && !S.raf) S.raf = requestAnimationFrame(frame);
      tick();
    } else {
      closeStream();
      clearInterval(S.timer); S.timer = 0;
      cancelAnimationFrame(S.raf); S.raf = 0;
    }
  }
  function onSnapshot(d) {
    S.snap = d;
    S.skew = ms(d.generated_at) - Date.now();
    S.lastAt = Date.now();
    if (!S.firstAt) S.firstAt = now();
    setLink("live", "live");
    feedPulse(d);
    try { render(d); } catch (err) { if (window.console) console.error("brain-live render", err); }
    root.dataset.ready = "1";
    tick();
    drawPulse();
  }

  // =========================================================================
  // header, banner
  // =========================================================================
  const STATE_WORD = { working: "working", idle: "idle", stale: "stale", unreachable: "unreachable",
                       no_store: "no job store", loading: "connecting" };
  function renderHead(d) {
    root.dataset.state = d.state;
    $("bl-stateword").textContent = STATE_WORD[d.state] || d.state;
    let line = d.headline;
    const nj = d.now.next_job;
    if (d.state === "idle" && nj && !d.now.pending_count) line += " It fires at " + stamp(ms(nj.next_run)) + ".";
    if (changed("headline", line)) $("bl-headline").textContent = line;
  }
  function renderBanner() {
    const d = S.snap, b = $("bl-banner");
    let text = "", level = "warn";
    const quietFor = S.lastAt ? Date.now() - S.lastAt : 0;
    if (d && quietFor > STALE_AFTER_MS) {
      text = "This view is stale: the last update arrived at " + hms(S.lastAt) + " (" + age(quietFor / 1000) +
             " ago). The dashboard has stopped answering; this page keeps trying to reconnect.";
      level = "bad";
    } else if (d && d.brain.reachable === false) {
      const b0 = d.brain;
      text = "Brain server unreachable since " + stamp(ms(b0.unreachable_since)) +
             (b0.never_seen ? ", when this dashboard first looked for it" : " (it last answered at " + stamp(ms(b0.last_ok_at)) + ")") +
             ". Tasks, proposals and history below are read from the job store on disk. Only the server knows the " +
             "schedule, so the dial shows the last recorded runs instead of the next ones.";
      level = "bad";
    } else if (d && d.brain.reachable && d.brain.backend === "unreachable") {
      text = "The Brain server answers, but its model backend does not. Jobs that need the model will fail until it is back.";
    } else if (d && d.state === "stale") {
      text = d.store.last_scheduler_write
        ? "The scheduler last recorded a run at " + stamp(ms(d.store.last_scheduler_write)) + " (" + age(d.store.scheduler_quiet_seconds) + " ago)."
        : "The scheduler has never recorded a run in this job store.";
    } else if (d && d.brain.reachable && d.brain.error) {
      text = "The Brain server answers, but " + d.brain.error + ". Next run times are unknown until it does.";
    }
    root.classList.toggle("bl-old", !!(d && quietFor > STALE_AFTER_MS));
    if (text) { if (b.textContent !== text) b.textContent = text; b.dataset.level = level; b.hidden = false; }
    else if (!b.hidden) { b.hidden = true; b.textContent = ""; }
  }

  // =========================================================================
  // NOW: the pulse
  // =========================================================================
  function feedPulse(d) {
    const probeAt = d.brain && d.brain.checked_at;
    if (probeAt && probeAt !== S.lastProbe && d.brain.reachable !== null) {
      S.lastProbe = probeAt;
      S.marks.push({ t: ms(probeAt), k: d.brain.reachable ? "ok" : "miss" });
    }
    const seen = {};
    for (const t of d.now.running) {
      seen[t.task_id] = 1;
      if (t.heartbeat_at && S.hb[t.task_id] !== t.heartbeat_at) {
        S.hb[t.task_id] = t.heartbeat_at;
        S.marks.push({ t: ms(t.heartbeat_at), k: "hb" });
      }
    }
    for (const k of Object.keys(S.hb)) if (!seen[k]) delete S.hb[k];
    const cut = now() - (PULSE_WINDOW + 30) * 1000;
    S.marks = S.marks.filter((m) => m.t >= cut).sort((a, b) => a.t - b.t);
  }
  function leased() {   // the running task whose lease the trace follows: the one in the worst state
    if (!S.snap) return null;
    const order = { lost: 0, late: 1, on_time: 2, none: 3, unleased: 4 };
    const list = S.snap.now.running.filter((t) => t.heartbeat_at).slice();
    list.sort((a, b) => order[livePulse(a).state] - order[livePulse(b).state]);
    return list[0] || null;
  }
  function livePulse(t) {   // the pulse state this second (the snapshot's own state ages between snapshots)
    const p = t.pulse, hb = ms(t.heartbeat_at);
    const a = isFinite(hb) ? (now() - hb) / 1000 : null;
    let state = p.state;
    if (state === "on_time" || state === "late") {
      const exp = ms(t.lease_expires_at);
      if ((isFinite(exp) && exp <= now()) || (a !== null && a > p.lease_seconds)) state = "lost";
      else if (a !== null && a > p.late_after_seconds) state = "late";
      else state = "on_time";
    }
    return { state: state, age: a };
  }
  function drawPulse() {
    const c = $("bl-pulse");
    const rect = c.getBoundingClientRect();
    if (rect.width < 10 || rect.height < 10) return;
    const dpr = window.devicePixelRatio || 1;
    const pw = Math.round(rect.width * dpr), ph = Math.round(rect.height * dpr);
    if (c.width !== pw || c.height !== ph) { c.width = pw; c.height = ph; }
    const g = c.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const W = rect.width, H = rect.height, col = colors(), tNow = now();
    g.clearRect(0, 0, W, H);
    const head = W - 14, base = Math.round(H * 0.66) + 0.5;
    const X = (t) => head - ((tNow - t) / 1000 / PULSE_WINDOW) * head;

    // minute grid
    g.font = "10px ui-monospace, monospace";
    g.lineWidth = 1;
    for (let m = 1; m * 60 < PULSE_WINDOW; m++) {
      const x = Math.round(X(tNow - m * 60000)) + 0.5;
      g.strokeStyle = col.grid; g.globalAlpha = 0.5;
      g.beginPath(); g.moveTo(x, 6); g.lineTo(x, H - 16); g.stroke();
      g.globalAlpha = 0.8; g.fillStyle = col.dim;
      g.fillText("-" + m + " min", x + 3, H - 5); g.globalAlpha = 1;
    }
    g.fillStyle = col.dim; g.textAlign = "right"; g.fillText("now", head + 10, H - 5); g.textAlign = "left";

    const d = S.snap;
    if (!d) return;
    const t0 = leased();
    let state = "idle", tone = col.accent;
    if (d.brain.reachable === false) { state = "down"; tone = col.faint; }
    if (t0) {
      state = livePulse(t0).state;
      tone = state === "lost" ? col.bad : state === "late" ? col.run : col.ok;
      // the late and expired zones: the flat line after the last heartbeat, coloured as it grows
      const hb = ms(t0.heartbeat_at);
      const lateT = hb + t0.pulse.late_after_seconds * 1000;
      const exp = ms(t0.lease_expires_at);
      const lostT = isFinite(exp) ? exp : hb + t0.pulse.lease_seconds * 1000;
      if (tNow > lateT) {
        const x0 = Math.max(0, X(lateT)), x1 = X(Math.min(tNow, lostT));
        g.fillStyle = col.run; g.globalAlpha = 0.13; g.fillRect(x0, 4, Math.max(0, x1 - x0), H - 22);
        g.globalAlpha = 1; g.fillStyle = col.run; if (x1 - x0 > 60) g.fillText("heartbeat late", x0 + 4, 14);
      }
      if (tNow > lostT) {
        const x0 = Math.max(0, X(lostT));
        g.fillStyle = col.bad; g.globalAlpha = 0.16; g.fillRect(x0, 4, head - x0, H - 22);
        g.globalAlpha = 1; g.fillStyle = col.bad; if (head - x0 > 70) g.fillText("lease expired", x0 + 4, 14);
      }
    }

    // the trace: dotted for the time before this page had any reading, solid after
    const marks = S.marks.filter((m) => X(m.t) > -20 && m.t <= tNow + 500);
    const known = Math.min(S.firstAt || tNow, marks.length ? marks[0].t : tNow);
    const xKnown = Math.max(0, X(known) - (marks.length && marks[0].k === "hb" ? 12 : 0));
    g.strokeStyle = col.dim; g.setLineDash([2, 5]); g.globalAlpha = 0.6;
    g.beginPath(); g.moveTo(0, base); g.lineTo(xKnown, base); g.stroke();
    g.setLineDash([]); g.globalAlpha = 1;

    g.strokeStyle = tone; g.lineWidth = 1.7; g.lineJoin = "round"; g.lineCap = "round";
    if (!reduce.matches) { g.shadowColor = tone; g.shadowBlur = 7; }
    g.beginPath(); g.moveTo(xKnown, base);
    const amp = Math.min(H * 0.5, 46);
    const misses = [];
    for (const m of marks) {
      const x = X(m.t);
      if (m.k === "ok") {
        g.lineTo(x - 2.5, base); g.lineTo(x, base - 7); g.lineTo(x + 2.5, base);
      } else if (m.k === "hb") {
        g.lineTo(x - 11, base);
        g.quadraticCurveTo(x - 8.5, base - 6, x - 6, base);       // P
        g.lineTo(x - 3.5, base); g.lineTo(x - 2, base + 5);       // Q
        g.lineTo(x, base - amp);                                  // R
        g.lineTo(x + 2.2, base + 9); g.lineTo(x + 4, base);       // S
        g.lineTo(x + 7, base);
        g.quadraticCurveTo(x + 10.5, base - 10, x + 14, base);    // T
      } else {
        g.lineTo(Math.max(xKnown, x - 5), base); g.stroke();
        g.beginPath(); g.moveTo(x + 5, base);
        misses.push(x);
      }
    }
    g.lineTo(head, base); g.stroke();
    g.shadowBlur = 0;
    g.strokeStyle = col.bad; g.lineWidth = 1.4;
    for (const x of misses) { g.beginPath(); g.moveTo(x - 3, base - 3); g.lineTo(x + 3, base + 3); g.moveTo(x + 3, base - 3); g.lineTo(x - 3, base + 3); g.stroke(); }

    // the write head: it flashes when a beat has just landed
    const last = marks.length ? marks[marks.length - 1] : null;
    const since = last ? tNow - last.t : 1e9;
    if (!reduce.matches && since >= 0 && since < 1400 && last.k !== "miss") {
      const k = since / 1400;
      g.globalAlpha = (1 - k) * 0.6; g.fillStyle = tone;
      g.beginPath(); g.arc(head, base, 4 + k * (last.k === "hb" ? 16 : 8), 0, Math.PI * 2); g.fill();
      g.globalAlpha = 1;
    }
    g.fillStyle = tone; g.beginPath(); g.arc(head, base, 3.2, 0, Math.PI * 2); g.fill();

    const label = t0 ? "Heartbeat trace. Last heartbeat " + age(livePulse(t0).age) + " ago, " + PULSE_WORD[state] + "."
                     : state === "down" ? "Heartbeat trace. The Brain server does not answer."
                                        : "Heartbeat trace. No task is running; the small ticks are the Brain server answering.";
    if (c.getAttribute("aria-label") !== label) c.setAttribute("aria-label", label);
  }
  function frame(ts) {
    S.raf = 0;
    if (!visible() || reduce.matches) return;
    if (ts - S.lastFrame > 66) { S.lastFrame = ts; drawPulse(); }
    S.raf = requestAnimationFrame(frame);
  }

  const PULSE_WORD = { on_time: "on time", late: "late", lost: "lost: the lease has run out",
                       none: "none on record", unleased: "not kept: this task runs inside the Brain server" };
  const STUCK_WHY = { heartbeat_lost: "its heartbeat has stopped", waiting_long: "has waited more than 30 min for a worker",
                      blocked: "is blocked", retries_used_up: "failed and has used every attempt" };

  function modelLine(d) {
    const m = d.model;
    if (m.reachable === null || m.reachable === undefined) return "Model in memory: not checked.";
    if (!m.reachable) return "Model in memory: unknown. Ollama does not answer" + (m.error ? " (" + m.error + ")" : "") + ".";
    if (!m.loaded.length) return "Model in memory: none. Ollama answers and holds no model right now.";
    return "Model in memory: " + m.loaded.map((x) => {
      const bits = [];
      if (x.vram_bytes) bits.push(bytes(x.vram_bytes) + " on the GPU");
      else if (x.bytes) bits.push(bytes(x.bytes));
      if (x.expires_at) bits.push("held until " + stamp(ms(x.expires_at)));
      return x.name + (bits.length ? " (" + bits.join(", ") + ")" : "");
    }).join("; ") + ".";
  }

  function renderNow(d) {
    const body = $("bl-now-body");
    const frag = document.createDocumentFragment();
    const run = d.now.running;
    $("bl-now-sub").textContent = run.length ? "the lease heartbeat, as it arrives" : "no task holds a lease; the trace shows the server answering";

    for (const t of run) {
      const lp = livePulse(t);
      const card = h("div", "bl-task", null, { "data-pulse": lp.state, "data-task": t.task_id });
      const top = h("div", "bl-task-top");
      top.appendChild(h("span", "bl-kind", t.kind));
      top.appendChild(h("span", "bl-dim", (t.agent ? "agent " + t.agent : "no agent set") + ", attempt " + t.attempts + " of " + t.max_attempts));
      const el = h("span", "bl-elapsed", clock((now() - ms(t.started_at)) / 1000), { "data-bl-since": ms(t.started_at), title: "running since " + stamp(ms(t.started_at)) });
      top.appendChild(el);
      card.appendChild(top);
      card.appendChild(h("div", "bl-instr", t.instruction || "(no instruction text)"));
      const facts = h("div", "bl-facts");
      const beat = h("span", "bl-beat", null, { "data-pulse": lp.state, "data-bl-beat": t.task_id });
      beat.appendChild(h("b", null, "heartbeat"));
      beat.appendChild(document.createTextNode(beatText(t, lp)));
      facts.appendChild(beat);
      if (t.lease_owner) {
        const w = h("span"); w.appendChild(h("b", null, "worker")); w.appendChild(document.createTextNode(t.lease_owner)); facts.appendChild(w);
      }
      if (t.lease_expires_at) {
        const l = h("span"); l.appendChild(h("b", null, "lease until")); l.appendChild(document.createTextNode(hms(ms(t.lease_expires_at)))); facts.appendChild(l);
      }
      const idb = h("span"); idb.appendChild(h("b", null, "task")); idb.appendChild(document.createTextNode(t.task_id)); facts.appendChild(idb);
      card.appendChild(facts);

      // what is honestly live: the artifact folder
      const a = t.artifact, files = h("div", "bl-files");
      if (!a.exists || !a.files.length) {
        files.appendChild(h("div", "bl-faint", "No file in its artifact folder yet. This kind of job writes its artifact when it finishes, so there is no live output to show."));
      } else {
        for (const f of a.files.slice(0, 5)) {
          const key = t.task_id + "/" + f.name, prev = S.sizes[key];
          if (prev !== undefined && f.bytes > prev) S.grew[key] = { by: f.bytes - prev, at: Date.now() };
          S.sizes[key] = f.bytes;
          const row = h("div", "bl-file");
          row.appendChild(h("span", null, f.name));
          row.appendChild(h("span", "bl-dim", bytes(f.bytes)));
          const gr = S.grew[key];
          if (gr && Date.now() - gr.at < 12000) row.appendChild(h("span", "bl-grew", "grew " + bytes(gr.by)));
          else row.appendChild(h("span", "bl-faint", "written " + age(f.age_seconds) + " ago"));
          files.appendChild(row);
        }
        if (a.files.length > 5) files.appendChild(h("div", "bl-faint", "and " + (a.files.length - 5) + " more files"));
      }
      card.appendChild(files);
      if (a.tail && a.tail.lines.length) {
        card.appendChild(h("div", "bl-sub", "last lines of " + a.tail.file));
        card.appendChild(h("pre", "bl-tail", a.tail.lines.join("\n")));
      }
      frag.appendChild(card);
    }

    if (!run.length) {
      const nj = d.now.next_job, njT = nj ? ms(nj.next_run) : NaN;
      frag.appendChild(h("p", "bl-idle-big", d.state === "no_store" ? "There is no job store to read." : "Nothing is running."));
      if (d.now.pending_count) {
        frag.appendChild(h("p", "bl-dim", plural(d.now.pending_count, "task waits", "tasks wait") + " for a worker; the oldest has waited " + age(d.now.oldest_pending_seconds) + "."));
        for (const t of d.now.pending.slice(0, 4)) frag.appendChild(h("p", "bl-faint", t.kind + ": " + t.instruction));
      }
      if (nj && isFinite(njT)) {
        frag.appendChild(h("p", "bl-dim", "Waiting for " + nj.id + ", scheduled for " + stamp(njT) + "."));
        frag.appendChild(h("div", "bl-idle-count", clock((njT - now()) / 1000), { "data-bl-until": njT, "aria-label": "time until " + nj.id }));
      } else if (d.brain.reachable === false) {
        frag.appendChild(h("p", "bl-dim", "When the next job fires is not known: only the Brain server holds the schedule, and it does not answer."));
      } else if (d.state !== "no_store") {
        frag.appendChild(h("p", "bl-dim", "No job is scheduled."));
      }
    }

    if (d.now.stuck.length) {
      frag.appendChild(h("div", "bl-sub", "stuck"));
      for (const s of d.now.stuck.slice(0, 5)) {
        const b = h("button", "bl-fail", null, { type: "button" });
        b.appendChild(h("span", "bl-x", "!"));
        b.appendChild(h("span", "bl-cause", s.kind + " " + (STUCK_WHY[s.why] || s.why)));
        b.appendChild(h("span", "bl-when", "since " + stamp(ms(s.since))));
        b.addEventListener("click", () => openTask(s.task_id));
        frag.appendChild(b);
      }
      if (d.now.stuck.length > 5) frag.appendChild(h("div", "bl-faint", "and " + (d.now.stuck.length - 5) + " more"));
    }
    frag.appendChild(h("p", "bl-faint", modelLine(d)));
    clear(body); body.appendChild(frag);
  }
  function beatText(t, lp) {
    if (lp.state === "unleased") return PULSE_WORD.unleased;
    if (lp.age === null) return PULSE_WORD.none;
    return age(lp.age) + " ago, " + PULSE_WORD[lp.state] + (lp.state === "on_time" ? " (one every " + t.pulse.interval_seconds + " s)" : "");
  }

  // =========================================================================
  // NEXT: the 24 hour dial
  // =========================================================================
  const CX = 150, CY = 150, R = 118;
  function angleOf(t) { const d = new Date(t); return ((d.getHours() * 60 + d.getMinutes() + d.getSeconds() / 60) / 1440) * Math.PI * 2; }
  function pt(r, a) { return [CX + r * Math.sin(a), CY - r * Math.cos(a)]; }
  function arcPath(r, a0, a1) {
    let sweep = a1 - a0; while (sweep < 0) sweep += Math.PI * 2;
    if (sweep < 0.002) return "";
    const p0 = pt(r, a0), p1 = pt(r, a0 + sweep);
    return "M" + p0[0].toFixed(2) + " " + p0[1].toFixed(2) + " A" + r + " " + r + " 0 " + (sweep > Math.PI ? 1 : 0) + " 1 " + p1[0].toFixed(2) + " " + p1[1].toFixed(2);
  }
  function buildDial() {
    const d = $("bl-dial");
    clear(d);
    d.appendChild(sv("circle", { cx: CX, cy: CY, r: R, class: "bl-dial-track" }));
    for (let hr = 0; hr < 24; hr++) {
      const a = (hr / 24) * Math.PI * 2, big = hr % 6 === 0;
      const p0 = pt(R + 10, a), p1 = pt(R + (big ? 17 : 13), a);
      d.appendChild(sv("line", { x1: p0[0], y1: p0[1], x2: p1[0], y2: p1[1], class: "bl-dial-hour" }));
      if (big) { const pl = pt(R + 25, a); d.appendChild(sv("text", { x: pl[0], y: pl[1], class: "bl-dial-label" }, p2(hr))); }
    }
    d.appendChild(sv("path", { id: "bl-dial-wait", class: "bl-dial-wait", d: "" }));
    d.appendChild(sv("g", { id: "bl-dial-jobs" }));
    d.appendChild(sv("line", { id: "bl-dial-hand", x1: CX, y1: CY - (R - 11), x2: CX, y2: CY - (R + 11), class: "bl-dial-hand" }));
    d.appendChild(sv("text", { id: "bl-dial-c1", x: CX, y: CY - 34, class: "bl-dial-c1" }, ""));
    d.appendChild(sv("text", { id: "bl-dial-c2", x: CX, y: CY + 2, class: "bl-dial-c2" }, ""));
    d.appendChild(sv("text", { id: "bl-dial-c3", x: CX, y: CY + 22, class: "bl-dial-c3" }, ""));
    d.appendChild(sv("text", { id: "bl-dial-c4", x: CX, y: CY + 37, class: "bl-dial-c4" }, ""));
    S.dialBuilt = true;
  }
  const OUTCOME_WORD = { ok: "last run fine", failed: "last run failed", running: "running now", never: "has not run yet" };
  function hot(jobId, on) {
    root.querySelectorAll('[data-job="' + (window.CSS && CSS.escape ? CSS.escape(jobId) : jobId) + '"]').forEach((n) => n.classList.toggle("bl-hot", on));
  }
  function renderNext(d) {
    if (!S.dialBuilt) buildDial();
    const jobs = d.next.jobs, t = now(), horizon = t + 86400000;
    const fromBrain = d.next.source === "brain";
    const upcoming = jobs.filter((j) => j.next_run && ms(j.next_run) <= horizon && ms(j.next_run) >= t - 5000);
    const events = upcoming.filter((j) => !j.every_seconds), repeaters = upcoming.filter((j) => j.every_seconds);
    const later = jobs.filter((j) => j.next_run && ms(j.next_run) > horizon);
    const lastRuns = jobs.filter((j) => j.last_run_at && t - ms(j.last_run_at) < 8 * 86400000)
                         .sort((a, b) => ms(b.last_run_at) - ms(a.last_run_at));
    $("bl-next-sub").textContent = fromBrain ? "the next 24 hours, your local time" : "the Brain server does not answer: last recorded runs";
    if (!changed("next", [fromBrain, jobs.map((j) => [j.id, j.next_run, j.outcome, j.every_seconds, j.last_run_at])])) return;

    const g = $("bl-dial-jobs"); clear(g);
    const list = $("bl-joblist"); clear(list);
    function row(job, left, right, extraClass, until) {
      const li = h("li", extraClass || "", null, { tabindex: "0", "data-job": job.id, "data-outcome": job.outcome,
        title: job.id + ": " + (OUTCOME_WORD[job.outcome] || job.outcome) + (job.last_run_at ? ", " + stamp(ms(job.last_run_at)) : "") + (job.last_error ? ". " + job.last_error : "") });
      li.appendChild(h("span", "bl-jt", left));
      li.appendChild(h("span", "bl-jn", job.id));
      const r = h("span", "bl-jc", right);
      if (until) r.setAttribute("data-bl-in", until);
      li.appendChild(r);
      li.addEventListener("mouseenter", () => hot(job.id, true));
      li.addEventListener("mouseleave", () => hot(job.id, false));
      li.addEventListener("focus", () => hot(job.id, true));
      li.addEventListener("blur", () => hot(job.id, false));
      if (job.last_task) {
        li.style.cursor = "pointer";
        const go = () => openTask(job.last_task.task_id);
        li.addEventListener("click", go);
        li.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
      }
      list.appendChild(li);
    }
    if (fromBrain) {
      for (const j of events) {
        const a = angleOf(ms(j.next_run)), p0 = pt(R - 12, a), p1 = pt(R + 12, a);
        const ln = sv("line", { x1: p0[0], y1: p0[1], x2: p1[0], y2: p1[1], class: "bl-job-tick", "data-job": j.id, "data-outcome": j.outcome });
        ln.appendChild(sv("title", null, j.id + " at " + hm(ms(j.next_run)) + ", " + (OUTCOME_WORD[j.outcome] || j.outcome)));
        g.appendChild(ln);
      }
      for (const j of repeaters) {
        const p = pt(R - 24, angleOf(ms(j.next_run)));
        const c = sv("circle", { cx: p[0], cy: p[1], r: 2.6, class: "bl-job-dot", "data-job": j.id, "data-outcome": j.outcome });
        c.appendChild(sv("title", null, j.id + ", " + every(j.every_seconds) + ", next at " + hm(ms(j.next_run))));
        g.appendChild(c);
      }
      events.forEach((j, i) => row(j, hm(ms(j.next_run)), "", i === 0 ? "bl-first" : "", ms(j.next_run)));
      for (const j of repeaters) row(j, "again", every(j.every_seconds));
      for (const j of later) row(j, isoDate(ms(j.next_run)).slice(5), "at " + hm(ms(j.next_run)));
      if (!upcoming.length && !later.length) list.appendChild(h("li", "bl-dim", d.next.scheduler_running === false ? "The scheduler is not running." : "No job is scheduled."));
    } else {
      for (const j of lastRuns) {
        const a = angleOf(ms(j.last_run_at)), p0 = pt(R - 9, a), p1 = pt(R + 9, a);
        const ln = sv("line", { x1: p0[0], y1: p0[1], x2: p1[0], y2: p1[1], class: "bl-job-last", "data-job": j.id });
        ln.appendChild(sv("title", null, j.id + " last ran " + stamp(ms(j.last_run_at))));
        g.appendChild(ln);
        row(j, hm(ms(j.last_run_at)), isoDate(ms(j.last_run_at)) === isoDate(t) ? "last run" : "last run " + isoDate(ms(j.last_run_at)).slice(5));
      }
      if (!lastRuns.length) list.appendChild(h("li", "bl-dim", "The ledger holds no recent run."));
    }
    const retired = jobs.filter((j) => j.registered === false).length;
    const foot = [];
    if (fromBrain) foot.push("Colour is how the last run went. A dot on the inner ring is a housekeeping job that repeats.");
    if (retired) foot.push(plural(retired, "older job name", "older job names") + " in the ledger " + (retired === 1 ? "is" : "are") + " not registered now.");
    $("bl-next-foot").textContent = foot.join(" ");
    $("bl-dial").setAttribute("aria-label", fromBrain
      ? "Scheduler dial: " + plural(events.length, "job", "jobs") + " in the next 24 hours" + (events[0] ? ", the next is " + events[0].id + " at " + hm(ms(events[0].next_run)) : "") + "."
      : "Scheduler dial: the Brain server does not answer; the marks are last recorded runs.");
  }
  function tickDial() {
    if (!S.dialBuilt || !S.snap) return;
    const d = S.snap, t = now(), a = angleOf(t), tail = pt(R - 11, a), tip = pt(R + 11, a);
    const hand = $("bl-dial-hand");
    hand.setAttribute("x1", tail[0].toFixed(2)); hand.setAttribute("y1", tail[1].toFixed(2));
    hand.setAttribute("x2", tip[0].toFixed(2)); hand.setAttribute("y2", tip[1].toFixed(2));
    const nj = d.now.next_job, njT = nj ? ms(nj.next_run) : NaN;
    if (d.next.source === "brain" && nj && isFinite(njT) && njT - t < 86400000) {
      $("bl-dial-wait").setAttribute("d", arcPath(R, a, angleOf(njT)));
      $("bl-dial-c1").textContent = "NEXT IN";
      $("bl-dial-c2").textContent = clock((njT - t) / 1000);
      $("bl-dial-c3").textContent = nj.id.length > 22 ? nj.id.slice(0, 21) + "..." : nj.id;
      $("bl-dial-c4").textContent = "at " + hm(njT);
    } else {
      $("bl-dial-wait").setAttribute("d", "");
      $("bl-dial-c1").textContent = d.next.source === "brain" ? "SCHEDULE" : "SERVER";
      $("bl-dial-c2").textContent = d.next.source === "brain" ? "empty" : "silent";
      $("bl-dial-c3").textContent = d.next.source === "brain" ? "no job in the next 24 h" : "next runs unknown";
      $("bl-dial-c4").textContent = hm(t);
    }
  }

  // =========================================================================
  // JUST HAPPENED: the river
  // =========================================================================
  function taskTime(t) { return ms(t.finished_at || t.started_at || t.created_at); }
  function taskLine(t) {
    const when = stamp(taskTime(t));
    if (t.status === "running") return t.kind + ", running for " + dur((now() - ms(t.started_at)) / 1000) + ", attempt " + t.attempts + " of " + t.max_attempts;
    if (t.status === "pending") return t.kind + ", waiting since " + stamp(ms(t.created_at));
    const ran = t.duration_seconds === null ? "" : (t.status === "done" ? " in " : " after ") + dur(t.duration_seconds);
    return t.kind + ", " + t.status + ran + ", " + when + " (attempt " + t.attempts + " of " + t.max_attempts + ")" +
           (t.cause ? ": " + t.cause : "");
  }
  function pebbleWidth(t) {
    const secs = t.status === "running" ? (now() - ms(t.started_at)) / 1000 : (t.duration_seconds || 0);
    return Math.round(8 + 21 * Math.log10(1 + Math.max(0, secs)));
  }
  function openTask(id) {
    S.sel = id;
    root.querySelectorAll(".bl-peb").forEach((n) => n.classList.toggle("bl-sel", n.dataset.task === id));
    const box = $("bl-detail");
    box.textContent = "Loading task " + id + "...";
    const url = "/api/tasks/" + encodeURIComponent(id) + "/detail";
    if (window.htmx && htmx.ajax) {
      htmx.ajax("GET", url, { target: "#bl-detail", swap: "innerHTML" });
    } else {
      fetch(url).then((r) => r.text()).then((html) => { box.innerHTML = html; })   // the dashboard's own escaped fragment
                .catch(() => { box.textContent = "The task detail did not load."; });
    }
    if (box.scrollIntoView) box.scrollIntoView({ block: "nearest", behavior: reduce.matches ? "auto" : "smooth" });
  }
  function renderRiver(d) {
    const tasks = d.river.tasks, live = d.now.running.concat(d.now.pending);
    if (!changed("river", [d.store.ok, tasks.map((t) => [t.task_id, t.status, t.finished_at]), live.map((t) => [t.task_id, t.status])])) return;
    const flow = $("bl-river"); clear(flow);
    const readout = $("bl-readout");
    if (!d.store.ok) { flow.appendChild(h("span", "bl-dim", "The job store could not be read, so there is no history to show.")); $("bl-fails").textContent = ""; return; }
    flow.appendChild(h("span", "bl-nowmark", "now"));
    const seenIds = {};
    function pebble(t) {
      if (seenIds[t.task_id]) return; seenIds[t.task_id] = 1;
      const b = h("button", "bl-peb" + (S.sel === t.task_id ? " bl-sel" : ""), null,
                  { type: "button", "data-task": t.task_id, "data-status": t.status, "aria-label": taskLine(t), title: taskLine(t) });
      b.style.width = pebbleWidth(t) + "px";
      const show = () => { readout.textContent = taskLine(t); };
      b.addEventListener("mouseenter", show); b.addEventListener("focus", show);
      b.addEventListener("click", () => { show(); openTask(t.task_id); });
      flow.appendChild(b);
    }
    live.forEach(pebble);
    let prev = now(), prevDay = isoDate(now()), first = true;
    for (const t of tasks) {
      const tt = taskTime(t);
      if (!isFinite(tt)) continue;
      const gap = (prev - tt) / 1000, day = isoDate(tt);
      if (day !== prevDay) { flow.appendChild(h("span", "bl-day", day)); prevDay = day; }
      if (gap > 1800) {
        const chip = h("span", "bl-gap", first ? "quiet for " + age(gap) : age(gap) + " quiet");
        if (first && !live.length) chip.setAttribute("data-bl-quiet", tt);
        flow.appendChild(chip);
      }
      pebble(t);
      prev = ms(t.started_at || t.created_at) || tt; first = false;
    }
    if (!tasks.length && !live.length) flow.appendChild(h("span", "bl-dim", "No task has run in the last " + d.river.hours + " hours."));
    else {
      const done = tasks.filter((t) => t.status === "done").length;
      readout.textContent = plural(tasks.length, "task", "tasks") + " in " + d.river.hours + " hours: " + done + " done, " + (tasks.length - done) + " not. Point at a pill, or press Tab, to read it; click to open it.";
    }

    const fails = $("bl-fails"); clear(fails);
    const groups = d.river.failure_groups;
    if (!groups.length) { if (tasks.length) fails.appendChild(h("div", "bl-faint", "No failure in the last " + d.river.hours + " hours.")); return; }
    fails.appendChild(h("div", "bl-sub", "failures by cause"));
    for (const gr of groups.slice(0, 8)) {
      const b = h("button", "bl-fail", null, { type: "button", title: "Open the newest task of this group" });
      b.appendChild(h("span", "bl-x", "x" + gr.count));
      b.appendChild(h("span", "bl-cause", gr.kinds.join(", ") + ": " + gr.cause));
      const span = gr.count > 1 ? stamp(ms(gr.first_at)) + " to " + stamp(ms(gr.last_at)) : stamp(ms(gr.last_at));
      b.appendChild(h("span", "bl-when", span + (gr.attempts > gr.count ? ", " + gr.attempts + " attempts" : "")));
      b.addEventListener("click", () => openTask(gr.latest_task_id));
      fails.appendChild(b);
    }
    if (groups.length > 8) fails.appendChild(h("div", "bl-faint", "and " + (groups.length - 8) + " more causes"));
  }

  // =========================================================================
  // WANTS YOU
  // =========================================================================
  function goTab(name) { if (typeof window.switchTab === "function") window.switchTab(name); }
  function renderWants(d) {
    const w = d.wants;
    if (!changed("wants", w)) return;
    const body = $("bl-wants-body");
    const open = {};
    body.querySelectorAll("details[data-key]").forEach((n) => { open[n.dataset.key] = n.open; });
    const frag = document.createDocumentFragment();
    const asks = h("div", "bl-asks");
    function ask(n, label, tabName, unknown) {
      const known = n !== null && n !== undefined;
      const b = h(tabName ? "button" : "div", "bl-ask", null, tabName ? { type: "button", "data-hot": known && n > 0 ? "yes" : "no" } : null);
      b.appendChild(h("strong", null, known ? n : "?"));
      b.appendChild(h("span", null, known ? label : unknown));
      if (tabName) b.addEventListener("click", () => goTab(tabName));
      asks.appendChild(b);
    }
    ask(w.proposals.pending, w.proposals.pending === 1 ? "proposal waits for your click" : "proposals wait for your click", "memory", "proposals: this job store has no proposal table");
    ask(w.operator ? w.operator.count : null, w.operator ? "operator steps open, " + w.operator.ready + " verified ready" : "", "operator", "operator steps: the ticket store could not be read");
    ask(w.pending_facts, w.pending_facts === 1 ? "suggested fact to review" : "suggested facts to review", "memory", "suggested facts: no table here");
    frag.appendChild(asks);

    if (w.proposals.newest.length) {
      frag.appendChild(h("div", "bl-sub", "newest proposals"));
      const ul = h("ul", "bl-props");
      for (const p of w.proposals.newest) {
        const li = h("li");
        li.appendChild(h("div", "bl-pt", p.title));
        li.appendChild(h("div", "bl-pr", p.reason));
        li.appendChild(h("div", "bl-pm", p.kind + " from " + p.source + ", " + stamp(ms(p.created_at))));
        ul.appendChild(li);
      }
      frag.appendChild(ul);
    } else if (w.proposals.pending === 0) {
      frag.appendChild(h("p", "bl-faint", "Nothing waits for a decision."));
    }

    frag.appendChild(h("div", "bl-sub", "what Brain wrote last"));
    const names = [["digest", "Session digest"], ["dream", "Dream"], ["supervisor", "Supervisor report"]];
    for (const [key, label] of names) {
      const x = w[key];
      if (!x) { frag.appendChild(h("div", "bl-faint", label + ": none written yet.")); continue; }
      const det = h("details", "bl-ex", null, { "data-key": key });
      if (open[key]) det.open = true;
      const sum = h("summary");
      sum.appendChild(document.createTextNode(label));
      sum.appendChild(h("span", null, x.name + ", " + stamp(ms(x.modified_at))));
      det.appendChild(sum);
      det.appendChild(h("pre", null, x.excerpt + (x.truncated ? "\n\n[cut here; the full text is in " + x.name + "]" : "")));
      frag.appendChild(det);
    }
    clear(body); body.appendChild(frag);
  }

  // =========================================================================
  // HEALTH
  // =========================================================================
  function renderHealth(d) {
    const hl = d.health;
    if (!changed("health", [hl, d.now.pending_count, d.now.running.length, d.store.ok])) return;
    const body = $("bl-health-body");
    const frag = document.createDocumentFragment();
    if (!d.store.ok) { clear(body); body.appendChild(h("p", "bl-dim", "No job store, so nothing to add up.")); return; }
    const kpis = h("div", "bl-kpis");
    function kpi(value, label, level) { const k = h("div", "bl-kpi", null, level ? { "data-level": level } : null); k.appendChild(h("strong", null, value)); k.appendChild(h("span", null, label)); kpis.appendChild(k); }
    const sc = hl.success;
    if (sc && sc.rate !== null) kpi(Math.round(sc.rate * 100) + "%", sc.done + " of " + (sc.done + sc.not_done) + " tasks done in " + sc.days + " days", sc.rate < 0.8 ? "bad" : sc.rate < 0.95 ? "warn" : null);
    else kpi("none", "no task settled in " + (sc ? sc.days : 7) + " days");
    kpi(d.now.pending_count + " / " + d.now.running.length, "waiting / running now");
    kpi(String(hl.workers.length), hl.workers.length === 1 ? "worker holds a lease" : "workers hold a lease");
    kpi(String(hl.stale_leases), hl.stale_leases === 1 ? "lease has run out" : "leases have run out", hl.stale_leases ? "bad" : null);
    frag.appendChild(kpis);

    const q = hl.queue_series;
    if (q) {
      frag.appendChild(h("div", "bl-sub", "queue depth, last " + q.hours + " hours"));
      const n = q.waiting.length, top = Math.max(q.peak, 1), HH = 24;
      const svg = sv("svg", { class: "bl-spark", viewBox: "0 0 " + n + " " + HH, preserveAspectRatio: "none", role: "img",
        "aria-label": "Queue depth over " + q.hours + " hours. Peak " + q.peak + " at one time." });
      for (let i = 0; i < n; i++) {
        const wv = q.waiting[i], rv = q.running[i];
        const scale = (HH - 2) / Math.max(top, wv + rv);
        if (rv) svg.appendChild(sv("rect", { x: i + 0.1, y: HH - 1 - rv * scale, width: 0.8, height: rv * scale, class: "bl-s-run" }));
        if (wv) svg.appendChild(sv("rect", { x: i + 0.1, y: HH - 1 - (rv + wv) * scale, width: 0.8, height: wv * scale, class: "bl-s-wait" }));
      }
      svg.appendChild(sv("line", { x1: 0, y1: HH - 0.5, x2: n, y2: HH - 0.5, class: "bl-s-base", "vector-effect": "non-scaling-stroke" }));
      frag.appendChild(svg);
      const ax = h("div", "bl-axis");
      ax.appendChild(h("span", null, q.hours + " h ago"));
      ax.appendChild(h("span", null, q.peak ? "peak " + q.peak + " at one time, per half hour; rebuilt from task timestamps" : "the queue stayed empty"));
      ax.appendChild(h("span", null, "now"));
      frag.appendChild(ax);
    }

    if (hl.by_kind.length) {
      frag.appendChild(h("div", "bl-sub", "outcomes by kind, " + (sc ? sc.days : 7) + " days"));
      const box = h("div", "bl-kinds");
      const shown = hl.by_kind.slice(0, 10);
      for (const k of shown) {
        const row = h("div", "bl-krow");
        row.appendChild(h("span", "bl-kn", k.kind, { title: k.kind }));
        const bar = h("span", "bl-kbar", null, { role: "img", "aria-label": k.done + " done, " + k.failed + " failed, " + k.blocked + " blocked, " + k.open + " open" });
        for (const part of ["done", "failed", "blocked", "open"]) {
          if (!k[part]) continue;
          const seg = h("i", "bl-b-" + part); seg.style.width = (k[part] / k.total * 100) + "%"; bar.appendChild(seg);
        }
        row.appendChild(bar);
        row.appendChild(h("span", "bl-kv", k.done + " of " + k.total + " done"));
        box.appendChild(row);
      }
      frag.appendChild(box);
      const rest = hl.by_kind.slice(10);
      if (rest.length) {
        const bad = rest.reduce((a, k) => a + k.failed + k.blocked, 0);
        frag.appendChild(h("div", "bl-faint", "and " + plural(rest.length, "more kind", "more kinds") + (bad ? ", with " + bad + " not done" : ", all done")));
      }
    }

    const sp = hl.spend;
    if (sp && sp.by_day.length) {
      frag.appendChild(h("div", "bl-sub", "tokens through Brain, " + sp.days + " days"));
      const bars = h("div", "bl-spend", null, { role: "img", "aria-label": "Tokens per day" });
      const top = Math.max.apply(null, sp.by_day.map((x) => x.prompt_tokens + x.completion_tokens).concat([1]));
      for (const x of sp.by_day) {
        const tot = x.prompt_tokens + x.completion_tokens;
        const bar = h("i", null, null, { title: x.day + ": " + count(tot) + " tokens, " + plural(x.turns, "call", "calls") });
        bar.style.height = Math.max(2, tot / top * 100) + "%";
        bars.appendChild(bar);
      }
      frag.appendChild(bars);
      frag.appendChild(h("div", "bl-faint", count(sp.prompt_tokens) + " tokens in, " + count(sp.completion_tokens) + " out, over " + plural(sp.turns, "model call", "model calls") + " (" + sp.by_day[0].day + " to " + sp.by_day[sp.by_day.length - 1].day + ")."));
    } else if (sp) {
      frag.appendChild(h("div", "bl-faint", "No model call went through Brain's token ledger in " + sp.days + " days."));
    }
    clear(body); body.appendChild(frag);
  }

  // =========================================================================
  // render and the one second tick
  // =========================================================================
  function render(d) {
    renderHead(d);
    renderNow(d);
    renderNext(d);
    renderRiver(d);
    renderWants(d);
    renderHealth(d);
  }
  function tick() {
    const t = now();
    const zone = (() => { try { const m = new Date(t).toLocaleTimeString("en-US", { timeZoneName: "short" }).split(" "); return m[m.length - 1]; } catch (e) { return ""; } })();
    $("bl-clock").textContent = isoDate(t) + " " + hms(t) + (zone ? " " + zone : "");
    renderBanner();
    if (!S.snap) return;
    root.querySelectorAll("[data-bl-since]").forEach((n) => { n.textContent = clock((t - Number(n.dataset.blSince)) / 1000); });
    root.querySelectorAll("[data-bl-until]").forEach((n) => { n.textContent = clock((Number(n.dataset.blUntil) - t) / 1000); });
    root.querySelectorAll("[data-bl-in]").forEach((n) => { const left = (Number(n.dataset.blIn) - t) / 1000; n.textContent = left > 0 ? "in " + age(left) : "due"; });
    root.querySelectorAll("[data-bl-quiet]").forEach((n) => { n.textContent = "quiet for " + age((t - Number(n.dataset.blQuiet)) / 1000); });
    for (const task of S.snap.now.running) {
      const lp = livePulse(task);
      const beat = root.querySelector('[data-bl-beat="' + task.task_id + '"]');
      if (beat) { beat.dataset.pulse = lp.state; beat.lastChild.textContent = beatText(task, lp); }
      const card = root.querySelector('.bl-task[data-task="' + task.task_id + '"]');
      if (card) card.dataset.pulse = lp.state;
    }
    tickDial();
    if (reduce.matches) drawPulse();
  }

  // ---- wiring: run only while the tab is shown and the page is visible ----
  new MutationObserver(sync).observe(tab, { attributes: true, attributeFilter: ["class"] });
  new MutationObserver(() => { S.colors = null; drawPulse(); }).observe(document.body, { attributes: true, attributeFilter: ["class"] });
  document.addEventListener("visibilitychange", sync);
  window.addEventListener("resize", drawPulse);
  if (reduce.addEventListener) reduce.addEventListener("change", () => { S.colors = null; sync(); });
  sync();
})();
