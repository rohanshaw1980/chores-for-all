/* Chores for All - panel and card for Home Assistant. Plain JS, no build step. */
(() => {
  if (customElements.get("chores-for-all-panel")) return;

  const VERSION = "0.1.0";
  const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const STATUS_LABEL = {
    upcoming: "Coming up", open: "To do", late: "Late", pending: "Waiting for approval",
    completed: "Done", missed: "Missed",
  };
  const REQ_LABEL = {
    completion: "Finished a chore", extend: "Wants more time", early: "Wants to do it early", missed: "Wants to redo a missed chore",
  };

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const pad = (n) => String(n).padStart(2, "0");
  const ymd = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };
  const fmtTime = (iso) => new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  const fmtDate = (s) => new Date(s.length === 10 ? s + "T00:00:00" : s).toLocaleDateString([], { weekday: "short", day: "numeric", month: "short" });
  const fmtDateTime = (iso) => `${fmtDate(iso)} ${fmtTime(iso)}`;
  const countdown = (ms) => {
    if (ms <= 0) return "0m";
    const s = Math.floor(ms / 1000), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
    if (h >= 24) return `${Math.floor(h / 24)}d ${h % 24}h`;
    if (h) return `${h}h ${pad(m)}m`;
    return `${m}m ${pad(sec)}s`;
  };
  const disp = (i, now = Date.now()) => {
    if (i.status !== "todo") return i.status;
    if (now < Date.parse(i.start)) return "upcoming";
    if (now < Date.parse(i.due)) return "open";
    return "late";
  };

  const CSS = `
  :host { display:block; color: var(--primary-text-color); font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif);
    --c-upcoming:#78909c; --c-open:#1e88e5; --c-late:#fb8c00; --c-pending:#8e24aa; --c-completed:#43a047; --c-missed:#e53935; }
  :host([mode=panel]) { min-height:100vh; background: var(--primary-background-color); }
  * { box-sizing: border-box; }
  header { display:flex; align-items:center; gap:8px; height:56px; padding:0 12px; background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff); position:sticky; top:0; z-index:2; }
  header h1 { font-size:20px; font-weight:400; margin:0; flex:1; }
  header .who { font-size:14px; opacity:.9; }
  nav { display:flex; gap:4px; padding:8px 12px 0; flex-wrap:wrap; border-bottom:1px solid var(--divider-color); background: var(--card-background-color); }
  nav button { background:none; border:none; padding:10px 14px; font-size:15px; color: var(--secondary-text-color); cursor:pointer; border-bottom:3px solid transparent; }
  nav button.on { color: var(--primary-color); border-bottom-color: var(--primary-color); font-weight:500; }
  main { padding:16px; max-width:1100px; margin:0 auto; }
  :host([mode=card]) main { padding:12px; }
  h2 { font-size:17px; font-weight:500; margin:20px 0 8px; }
  h2:first-child { margin-top:0; }
  .muted { color: var(--secondary-text-color); font-size:13px; }
  .card { background: var(--card-background-color); border-radius: var(--ha-card-border-radius, 12px); box-shadow: var(--ha-card-box-shadow, 0 1px 3px rgba(0,0,0,.2)); padding:16px; margin-bottom:12px; }
  .row { display:flex; gap:12px; align-items:center; flex-wrap:wrap; }
  .grow { flex:1; min-width:0; }
  .chores { display:grid; gap:8px; }
  .chore { display:flex; align-items:center; gap:12px; padding:12px 14px; border-radius:10px; color:#fff; border:none; width:100%; text-align:left; font:inherit; }
  .chore .name { font-size:16px; font-weight:500; }
  .chore .sub { font-size:13px; opacity:.92; }
  .chore .pts { font-weight:600; white-space:nowrap; }
  .chore.tap { cursor:pointer; }
  .chore.tap:active { transform: scale(.98); }
  .s-upcoming { background: var(--c-upcoming); } .s-open { background: var(--c-open); } .s-late { background: var(--c-late); }
  .s-pending { background: var(--c-pending); } .s-completed { background: var(--c-completed); } .s-missed { background: var(--c-missed); }
  .chip { display:inline-block; padding:2px 8px; border-radius:10px; font-size:12px; color:#fff; white-space:nowrap; }
  .btn { background: var(--primary-color); color: var(--text-primary-color, #fff); border:none; border-radius:8px; padding:8px 14px; font-size:14px; cursor:pointer; font:inherit; }
  .btn.small { padding:5px 10px; font-size:13px; }
  .btn.ghost { background:transparent; color: var(--primary-color); border:1px solid var(--primary-color); }
  .btn.light { background: rgba(255,255,255,.25); color:#fff; }
  .btn.danger { background: var(--error-color, #db4437); }
  .btn.ok { background: var(--success-color, #43a047); }
  .btn[disabled] { opacity:.5; cursor:default; }
  .avatar { width:44px; height:44px; border-radius:50%; display:flex; align-items:center; justify-content:center; color:#fff; font-weight:600; font-size:20px; flex:none; }
  .avatar.big { width:64px; height:64px; font-size:28px; }
  .points { font-size:28px; font-weight:600; }
  table { width:100%; border-collapse: collapse; font-size:14px; }
  th, td { text-align:left; padding:8px 6px; border-bottom:1px solid var(--divider-color); vertical-align:middle; }
  th { color: var(--secondary-text-color); font-weight:500; font-size:13px; }
  td.num, th.num { text-align:right; white-space:nowrap; }
  .plus { color: var(--success-color, #43a047); font-weight:600; } .minus { color: var(--error-color, #db4437); font-weight:600; }
  .seg { display:inline-flex; border:1px solid var(--divider-color); border-radius:8px; overflow:hidden; }
  .seg button { background:none; border:none; padding:6px 12px; cursor:pointer; color: var(--primary-text-color); font:inherit; font-size:13px; }
  .seg button.on { background: var(--primary-color); color: var(--text-primary-color,#fff); }
  .grid { display:grid; gap:12px; grid-template-columns: repeat(auto-fill, minmax(280px,1fr)); }
  .empty { padding:12px; color: var(--secondary-text-color); font-style: italic; }
  .filters { display:flex; gap:8px; flex-wrap:wrap; align-items:end; margin-bottom:12px; }
  label { display:flex; flex-direction:column; gap:4px; font-size:13px; color: var(--secondary-text-color); }
  label.inline { flex-direction:row; align-items:center; gap:6px; color: var(--primary-text-color); font-size:14px; }
  input, select, textarea { font:inherit; font-size:15px; padding:8px; border-radius:6px; border:1px solid var(--divider-color); background: var(--card-background-color); color: var(--primary-text-color); }
  input[type=checkbox] { width:18px; height:18px; }
  .form { display:grid; gap:12px; }
  .form .two { display:grid; grid-template-columns: 1fr 1fr; gap:12px; }
  .overlay { position:fixed; inset:0; background: rgba(0,0,0,.45); display:flex; align-items:center; justify-content:center; z-index:10; padding:12px; }
  .modal { background: var(--card-background-color); border-radius:14px; padding:20px; width:min(560px,100%); max-height:92vh; overflow:auto; }
  .modal h3 { margin:0 0 14px; font-weight:500; }
  .actions { display:flex; justify-content:flex-end; gap:8px; margin-top:16px; }
  .toast { position:fixed; left:50%; bottom:24px; transform:translateX(-50%); background:#323232; color:#fff; padding:12px 18px; border-radius:8px; z-index:20; max-width:90vw; }
  .kidcol { min-width:0; }
  .shared { display:grid; gap:16px; grid-template-columns: repeat(auto-fit, minmax(260px,1fr)); }
  .badge { background: var(--error-color,#db4437); color:#fff; border-radius:10px; padding:0 7px; font-size:12px; margin-left:4px; }
  .legend { display:flex; gap:6px; flex-wrap:wrap; margin-bottom:10px; }
  @media (max-width: 600px) { .form .two { grid-template-columns:1fr; } main { padding:10px; } .hide-narrow { display:none; } }
  `;

  class ChoresApp extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this.d = null;
      this.tab = null;
      this.sub = "family";
      this.filters = { status: "", member: "", from: ymd(addDays(new Date(), -7)), to: ymd(addDays(new Date(), 2)) };
      this.stmt = { range: "30", member: "" };
      this.modal = null;
      this._lastSig = "";
    }

    set hass(h) {
      this._hass = h;
      if (this._menu) { this._menu.hass = h; }
      if (!this._subscribed && h?.connection) this._subscribe();
    }
    get hass() { return this._hass; }
    set narrow(n) { this._narrow = n; if (this._menu) this._menu.narrow = n; }
    set panel(p) { this._panel = p; }

    connectedCallback() {
      if (!this.getAttribute("mode")) this.setAttribute("mode", "panel");
      this.shadowRoot.innerHTML = `<style>${CSS}</style><div id="main"></div><div id="modal"></div><div id="toast"></div>`;
      this.shadowRoot.addEventListener("click", (e) => this._click(e));
      this.shadowRoot.addEventListener("change", (e) => this._change(e));
      this._timer = setInterval(() => this._tick(), 1000);
      if (this._hass && !this._subscribed) this._subscribe();
      this._render();
    }

    disconnectedCallback() {
      clearInterval(this._timer);
      if (this._unsub) { this._unsub.then((u) => u()).catch(() => {}); this._unsub = null; }
      this._subscribed = false;
    }

    _subscribe() {
      if (!this.isConnected) return;
      this._subscribed = true;
      this._unsub = this._hass.connection.subscribeMessage((msg) => {
        this.d = msg;
        this._render();
      }, { type: "chores_for_all/subscribe" });
      this._unsub.catch((err) => {
        this._subscribed = false;
        this._error = err?.message || "Could not connect to Chores for All. Is the integration set up?";
        this._render();
      });
    }

    async _act(action, data = {}) {
      try {
        const res = await this._hass.callWS({ type: "chores_for_all/action", action, data });
        return res || {};
      } catch (err) {
        this._toast(err?.message || String(err));
        throw err;
      }
    }

    _toast(text) {
      const t = this.shadowRoot.getElementById("toast");
      t.innerHTML = `<div class="toast">${esc(text)}</div>`;
      clearTimeout(this._toastT);
      this._toastT = setTimeout(() => (t.innerHTML = ""), 3500);
    }

    // ------------------------------------------------------------ helpers

    member(id) { return (this.d?.members || []).find((m) => m.id === id); }
    kids() { return (this.d?.members || []).filter((m) => m.role === "kid"); }
    avatar(m, big = false) {
      const n = (m?.name || "?").trim();
      return `<div class="avatar ${big ? "big" : ""}" style="background:${esc(m?.color || "#888")}">${esc(n[0]?.toUpperCase() || "?")}</div>`;
    }
    chip(status) { return `<span class="chip s-${status}">${STATUS_LABEL[status] || status}</span>`; }

    _sig() {
      const now = Date.now();
      return (this.d?.instances || []).map((i) => i.id + disp(i, now)).join();
    }

    _tick() {
      if (!this.d) return;
      const sig = this._sig();
      if (sig !== this._lastSig) { this._render(); return; }
      const now = Date.now();
      this.shadowRoot.querySelectorAll("[data-cd]").forEach((el) => {
        el.textContent = countdown(Date.parse(el.dataset.cd) - now);
      });
    }

    // ------------------------------------------------------------ render

    _tabs() {
      const r = this.d?.role;
      if (r === "parent") return [["approvals", "Today"], ["chores", "All chores"], ["points", "Points"], ["settings", "Settings"]];
      if (r === "kid") return [["mine", "My jobs"], ["ahead", "Next days"], ["statement", "Statement"]];
      return [];
    }

    _render() {
      const main = this.shadowRoot?.getElementById("main");
      if (!main) return;
      const isCard = this.getAttribute("mode") === "card";
      if (!this.d) {
        main.innerHTML = `${isCard ? "" : this._header("")}<main><div class="card">${esc(this._error || "Loading chores…")}</div></main>`;
        this._mountMenu();
        return;
      }
      this._lastSig = this._sig();
      const tabs = this._tabs();
      if (!tabs.find((t) => t[0] === this.tab)) this.tab = tabs[0]?.[0];
      if (isCard && this.d.role === "kid") this.tab = "mine";
      if (isCard && this.d.role === "parent") this.tab = "approvals";

      const me = this.member(this.d.me);
      const pending = (this.d.requests || []).length;
      const nav = isCard || tabs.length < 2 ? "" : `<nav>${tabs.map(([k, l]) => `<button class="${k === this.tab ? "on" : ""}" data-act="tab" data-v="${k}">${l}${k === "approvals" && pending ? `<span class="badge">${pending}</span>` : ""}</button>`).join("")}</nav>`;

      let body = "";
      const role = this.d.role;
      if (role === "shared") body = this._shared();
      else if (role === "none") body = `<div class="card">This login isn't linked to anyone yet. A parent can link it in Chores → Settings → Family, or add it as a shared screen.</div>`;
      else if (this.tab === "mine") body = this._mine();
      else if (this.tab === "ahead") body = this._ahead();
      else if (this.tab === "statement") body = this._statement(this.d.me, false);
      else if (this.tab === "approvals") body = this._approvals();
      else if (this.tab === "chores") body = this._allChores();
      else if (this.tab === "points") body = this._points();
      else if (this.tab === "settings") body = this._settings();

      const who = me ? esc(me.name) : role === "shared" ? "Shared screen" : "";
      main.innerHTML = `${isCard ? "" : this._header(who)}${nav}<main>${body}</main>`;
      this._mountMenu();
    }

    _header(who) {
      return `<header><span id="menu"></span><h1>Chores</h1><span class="who">${who}</span></header>`;
    }

    _mountMenu() {
      const slot = this.shadowRoot.getElementById("menu");
      if (!slot) return;
      if (!this._menu) this._menu = document.createElement("ha-menu-button");
      this._menu.hass = this._hass;
      this._menu.narrow = this._narrow;
      slot.appendChild(this._menu);
    }

    _choreRow(i, opts = {}) {
      const s = disp(i);
      const now = Date.now();
      let sub = "", btns = "";
      const req = i.request;
      if (s === "upcoming") {
        sub = `Starts in <b data-cd="${i.start}">${countdown(Date.parse(i.start) - now)}</b> · ${fmtTime(i.start)}–${fmtTime(i.due)}`;
        if (opts.requests) btns = req === "early" ? `<span class="btn light small" disabled>Asked to start early</span>` : `<button class="btn light small" data-act="early" data-id="${i.id}">Do it early</button>`;
      } else if (s === "open" || s === "late") {
        const grace = (this.d.settings?.grace_minutes ?? 60) * 60000;
        sub = s === "open"
          ? `Due in <b data-cd="${i.due}">${countdown(Date.parse(i.due) - now)}</b> · by ${fmtTime(i.due)}`
          : `Late! Worth ${this.d.settings?.late_percent ?? 50}% · gone in <b data-cd="${new Date(Date.parse(i.due) + grace).toISOString()}">${countdown(Date.parse(i.due) + grace - now)}</b>`;
        if (opts.requests) btns = req === "extend" ? `<span class="btn light small" disabled>More time asked</span>` : `<button class="btn light small" data-act="moretime" data-id="${i.id}">More time</button>`;
      } else if (s === "pending") {
        sub = `Ticked off ${i.completed_at ? fmtTime(i.completed_at) : ""}${i.late ? " (late)" : ""}`;
      } else if (s === "completed") {
        sub = `Done${i.completed_at ? " at " + fmtTime(i.completed_at) : ""}`;
      } else if (s === "missed") {
        sub = `Was due ${fmtTime(i.due)}`;
        if (opts.requests && Date.now() - Date.parse(i.due) < 86400000) {
          btns = req === "missed" ? `<span class="btn light small" disabled>Redo asked</span>` : `<button class="btn light small" data-act="redo" data-id="${i.id}">Ask to redo</button>`;
        }
      }
      const tappable = (s === "open" || s === "late") && opts.tap;
      const pts = s === "completed" ? `+${i.points_awarded ?? 0}` : `${i.points} pts`;
      const who = opts.showWho ? `${esc(this.member(i.member_id)?.name || "")} · ` : "";
      return `<div class="chore s-${s} ${tappable ? "tap" : ""}" ${tappable ? `data-act="done" data-id="${i.id}" role="button"` : ""}>
        <div class="grow"><div class="name">${esc(i.name)}</div><div class="sub">${who}${sub}</div></div>
        ${btns}<div class="pts">${pts}</div></div>`;
    }

    _list(items, opts, empty) {
      if (!items.length) return `<div class="empty">${empty}</div>`;
      return `<div class="chores">${items.map((i) => this._choreRow(i, opts)).join("")}</div>`;
    }

    _byTime(a, b) { return Date.parse(a.start) - Date.parse(b.start) || a.name.localeCompare(b.name); }

    _kidBuckets(memberId) {
      const today = ymd(new Date());
      const now = Date.now();
      const mine = (this.d.instances || []).filter((i) => i.member_id === memberId);
      const by = (f) => mine.filter(f).sort((a, b) => this._byTime(a, b));
      return {
        now: by((i) => ["open", "late"].includes(disp(i, now))),
        upcoming: by((i) => disp(i, now) === "upcoming" && i.date === today),
        pending: by((i) => i.status === "pending"),
        done: by((i) => i.status === "completed" && (i.completed_at || "").slice(0, 10) === today),
        missed: by((i) => i.status === "missed" && (i.date === today || now - Date.parse(i.due) < 86400000)),
      };
    }

    _mine() {
      const me = this.member(this.d.me);
      const b = this._kidBuckets(this.d.me);
      const o = { tap: true, requests: true };
      return `
        <div class="card row">${this.avatar(me, true)}<div class="grow"><div style="font-size:20px">${esc(me?.name)}</div><div class="muted">Tap a chore when it's done</div></div>
          <div style="text-align:right"><div class="points">${me?.points ?? 0}</div><div class="muted">points</div></div></div>
        <h2>To do now</h2>${this._list(b.now, o, "Nothing to do right now 🎉")}
        <h2>Coming up today</h2>${this._list(b.upcoming, o, "Nothing else today")}
        ${b.pending.length ? `<h2>Waiting for approval</h2>${this._list(b.pending, o, "")}` : ""}
        ${b.done.length ? `<h2>Done today</h2>${this._list(b.done, o, "")}` : ""}
        ${b.missed.length ? `<h2>Missed</h2>${this._list(b.missed, o, "")}` : ""}`;
    }

    _ahead() {
      const today = new Date();
      const days = this.d.settings?.lookahead_days ?? 2;
      let html = "";
      for (let n = 0; n <= days; n++) {
        const day = ymd(addDays(today, n));
        const items = (this.d.instances || []).filter((i) => i.date === day).sort((a, b) => this._byTime(a, b));
        html += `<h2>${n === 0 ? "Today" : n === 1 ? "Tomorrow" : fmtDate(day)}</h2>${this._list(items, { tap: true, requests: true }, "No chores")}`;
      }
      return html;
    }

    _shared() {
      const kids = this.kids();
      if (!kids.length) return `<div class="card">No kids set up yet.</div>`;
      const o = { tap: true, requests: false };
      return `<div class="shared">${kids.map((k) => {
        const b = this._kidBuckets(k.id);
        return `<div class="kidcol card">
          <div class="row" style="margin-bottom:10px">${this.avatar(k)}<div class="grow" style="font-size:18px;font-weight:500">${esc(k.name)}</div><div class="points" style="font-size:22px">${k.points}</div></div>
          ${this._list([...b.now, ...b.upcoming, ...b.pending, ...b.done, ...b.missed], o, "No chores today")}
        </div>`;
      }).join("")}</div>`;
    }

    _statement(memberId, parentView) {
      const r = this.stmt.range;
      const cutoff = r === "all" ? 0 : Date.now() - Number(r) * 86400000;
      const rows = (this.d.ledger || []).filter((e) => e.member_id === memberId && Date.parse(e.ts) >= cutoff).slice().reverse();
      const m = this.member(memberId);
      const seg = `<div class="seg">${[["7", "Last 7 days"], ["30", "Last 30 days"], ["all", "All"]].map(([v, l]) => `<button class="${r === v ? "on" : ""}" data-act="stmt-range" data-v="${v}">${l}</button>`).join("")}</div>`;
      const earned = rows.filter((e) => e.delta > 0).reduce((s, e) => s + e.delta, 0);
      const lost = rows.filter((e) => e.delta < 0).reduce((s, e) => s - e.delta, 0);
      return `<div class="card">
        <div class="row" style="margin-bottom:12px"><div class="grow"><div style="font-size:18px">${parentView ? esc(m?.name) + "'s statement" : "My points statement"}</div>
          <div class="muted">Balance <b>${m?.points ?? 0}</b> · earned ${earned} · removed ${lost} in this period</div></div>${seg}</div>
        ${rows.length ? `<table><thead><tr><th>Date</th><th>Description</th><th class="num">Points</th><th class="num">Balance</th></tr></thead><tbody>
          ${rows.map((e) => `<tr><td style="white-space:nowrap">${fmtDateTime(e.ts)}</td><td>${esc(e.reason)}${e.kind === "bonus" ? ' <span class="muted">(bonus)</span>' : ""}</td>
            <td class="num ${e.delta >= 0 ? "plus" : "minus"}">${e.delta >= 0 ? "+" : ""}${e.delta}</td><td class="num">${e.balance}</td></tr>`).join("")}
        </tbody></table>` : `<div class="empty">No points in this period</div>`}</div>`;
    }

    // ------------------------------------------------------------ parent views

    _approvals() {
      const reqs = (this.d.requests || []).slice().sort((a, b) => a.created.localeCompare(b.created));
      const inst = (id) => (this.d.instances || []).find((i) => i.id === id);
      const reqHtml = reqs.length ? reqs.map((r) => {
        const i = inst(r.instance_id) || {};
        const m = this.member(r.member_id);
        let detail = "";
        if (r.type === "extend") detail = ` · +${r.minutes} min (due ${i.due ? fmtTime(i.due) : "?"})`;
        if (r.type === "completion") detail = i.late ? ` · late, worth ${Math.round(((i.points || 0) * (this.d.settings.late_percent ?? 50)) / 100)} pts` : ` · ${i.points ?? 0} pts`;
        return `<div class="card row">${this.avatar(m)}<div class="grow"><div><b>${esc(m?.name)}</b> · ${REQ_LABEL[r.type]}</div>
          <div class="muted">${esc(i.name || "")}${detail} · ${fmtTime(r.created)}</div></div>
          <button class="btn ok small" data-act="approve" data-id="${r.id}">Approve</button>
          <button class="btn danger small" data-act="reject" data-id="${r.id}">Reject</button></div>`;
      }).join("") : `<div class="empty">Nothing waiting for you</div>`;

      const kids = this.kids();
      const board = kids.map((k) => {
        const b = this._kidBuckets(k.id);
        const live = [...b.now, ...b.upcoming];
        return `<div class="card"><div class="row" style="margin-bottom:10px">${this.avatar(k)}<div class="grow"><b>${esc(k.name)}</b><div class="muted">${b.done.length} done · ${b.pending.length} waiting · ${b.missed.length} missed today</div></div><div class="points" style="font-size:22px">${k.points}</div></div>
          ${live.length ? `<div class="chores">${live.map((i) => this._parentRow(i)).join("")}</div>` : `<div class="empty">Nothing left today</div>`}</div>`;
      }).join("");
      return `<h2>Waiting for approval</h2>${reqHtml}<h2>Today's jobs</h2><div class="grid">${board || `<div class="empty">Add kids in Settings → Family</div>`}</div>`;
    }

    _parentRow(i) {
      const s = disp(i);
      const now = Date.now();
      const sub = s === "upcoming" ? `Starts in <b data-cd="${i.start}">${countdown(Date.parse(i.start) - now)}</b>` : s === "open" ? `Due in <b data-cd="${i.due}">${countdown(Date.parse(i.due) - now)}</b>` : `Late · was due ${fmtTime(i.due)}`;
      return `<div class="chore s-${s}"><div class="grow"><div class="name">${esc(i.name)}</div><div class="sub">${sub}</div></div>
        <button class="btn light small" data-act="extend" data-id="${i.id}">+ Time</button>
        ${s !== "upcoming" ? `<button class="btn light small" data-act="parent-done" data-id="${i.id}">Done</button>` : ""}</div>`;
    }

    _allChores() {
      const f = this.filters;
      const now = Date.now();
      let rows = (this.d.instances || []).filter((i) => (!f.member || i.member_id === f.member) && (!f.status || disp(i, now) === f.status) && (!f.from || i.date >= f.from) && (!f.to || i.date <= f.to));
      rows.sort((a, b) => b.date.localeCompare(a.date) || this._byTime(a, b));
      const opt = (v, l, cur) => `<option value="${v}" ${v === cur ? "selected" : ""}>${l}</option>`;
      return `<div class="filters">
          <label>Status<select data-filter="status">${opt("", "All", f.status)}${Object.entries(STATUS_LABEL).map(([k, l]) => opt(k, l, f.status)).join("")}</select></label>
          <label>Person<select data-filter="member">${opt("", "Everyone", f.member)}${(this.d.members || []).map((m) => opt(m.id, esc(m.name), f.member)).join("")}</select></label>
          <label>From<input type="date" data-filter="from" value="${f.from}"></label>
          <label>To<input type="date" data-filter="to" value="${f.to}"></label>
          <span class="muted">${rows.length} chores</span></div>
        <div class="card" style="overflow:auto">${rows.length ? `<table><thead><tr><th>Day</th><th>Person</th><th>Chore</th><th class="hide-narrow">Window</th><th>Status</th><th class="num">Pts</th><th></th></tr></thead><tbody>
        ${rows.map((i) => {
          const s = disp(i, now);
          const canExtend = ["upcoming", "open", "late", "missed"].includes(s);
          return `<tr><td style="white-space:nowrap">${fmtDate(i.date)}</td><td>${esc(this.member(i.member_id)?.name || "(removed)")}</td><td>${esc(i.name)}</td>
          <td class="hide-narrow" style="white-space:nowrap">${fmtTime(i.start)}–${fmtTime(i.due)}</td><td>${this.chip(s)}</td>
          <td class="num">${s === "completed" ? i.points_awarded : i.points}</td><td>${canExtend ? `<button class="btn ghost small" data-act="extend" data-id="${i.id}">+ Time</button>` : ""}</td></tr>`;
        }).join("")}</tbody></table>` : `<div class="empty">No chores match</div>`}</div>`;
    }

    _points() {
      const kids = this.kids();
      if (!kids.length) return `<div class="card">Add kids in Settings → Family first.</div>`;
      if (!this.stmt.member || !this.member(this.stmt.member)) this.stmt.member = kids[0].id;
      return `<div class="grid">${kids.map((k) => `<div class="card row">${this.avatar(k)}<div class="grow"><b>${esc(k.name)}</b><div class="points">${k.points}</div></div>
          <div style="display:grid;gap:6px"><button class="btn ok small" data-act="bonus" data-id="${k.id}">+ Bonus</button><button class="btn danger small" data-act="deduct" data-id="${k.id}">− Deduct</button>
          <button class="btn ghost small" data-act="stmt-member" data-id="${k.id}">Statement</button></div></div>`).join("")}</div>
        ${this._statement(this.stmt.member, true)}`;
    }

    _settings() {
      const subs = [["family", "Family"], ["chores", "Chores"], ["general", "General"]];
      const seg = `<div class="seg" style="margin-bottom:14px">${subs.map(([k, l]) => `<button class="${this.sub === k ? "on" : ""}" data-act="sub" data-v="${k}">${l}</button>`).join("")}</div>`;
      if (this.sub === "family") return seg + this._family();
      if (this.sub === "chores") return seg + this._choreDefs();
      return seg + this._general();
    }

    _family() {
      const users = this.d.users || [];
      const uname = (id) => users.find((u) => u.id === id)?.name;
      const shared = this.d.settings.shared_users || [];
      const members = this.d.members || [];
      return `<div class="card">
        <div class="row" style="margin-bottom:8px"><div class="grow"><b>Family members</b><div class="muted">Link each person to their Home Assistant login and the phone that gets their notifications.</div></div>
        <button class="btn" data-act="member-edit" data-id="">+ Add person</button></div>
        ${members.length ? `<table><thead><tr><th></th><th>Name</th><th>Role</th><th>Login</th><th class="hide-narrow">Notifications go to</th><th></th></tr></thead><tbody>
        ${members.map((m) => `<tr><td>${this.avatar(m)}</td><td>${esc(m.name)}</td><td>${m.role === "parent" ? "Parent" : "Kid"}</td><td>${esc(uname(m.user_id) || "—")}</td>
          <td class="hide-narrow">${esc(m.notify_service || "—")}</td><td><button class="btn ghost small" data-act="member-edit" data-id="${m.id}">Edit</button></td></tr>`).join("")}
        </tbody></table>` : `<div class="empty">No one yet. Start by adding yourself as a parent.</div>`}</div>
        <div class="card"><b>Shared screens</b><div class="muted" style="margin:4px 0 10px">Logins used by shared screens such as the lounge tablet or a wall panel. They show every kid's jobs for today, can tick jobs off, and can't request rewards.</div>
        ${users.filter((u) => !members.some((m) => m.user_id === u.id)).map((u) => `<label class="inline"><input type="checkbox" data-shared="${u.id}" ${shared.includes(u.id) ? "checked" : ""}> ${esc(u.name)}</label>`).join("") || `<div class="empty">All logins are linked to family members</div>`}
        <div class="actions"><button class="btn" data-act="save-shared">Save shared screens</button></div></div>`;
    }

    _choreDefs() {
      const chores = (this.d.chores || []).slice().sort((a, b) => a.start_time.localeCompare(b.start_time) || a.name.localeCompare(b.name));
      const freq = (c) => c.frequency === "daily" ? "Every day" : c.frequency === "weekly" ? (c.weekdays || []).map((d) => DAYS[d]).join(", ") : c.frequency === "monthly" ? `Monthly on day ${c.month_day}` : `Once on ${fmtDate(c.start_date)}`;
      const win = (c) => c.window_type === "duration" ? `${c.start_time} + ${c.duration_minutes} min` : `${c.start_time}–${c.due_time}`;
      return `<div class="card">
        <div class="row" style="margin-bottom:8px"><div class="grow"><b>Chores</b><div class="muted">Changes apply to chores that haven't started yet.</div></div>
        <button class="btn" data-act="chore-edit" data-id="" ${this.kids().length || (this.d.members || []).length ? "" : "disabled"}>+ Add chore</button></div>
        ${chores.length ? `<table><thead><tr><th>Chore</th><th>Who</th><th class="hide-narrow">When</th><th class="hide-narrow">Time</th><th class="num">Pts</th><th></th></tr></thead><tbody>
        ${chores.map((c) => `<tr style="${c.active ? "" : "opacity:.5"}"><td>${esc(c.name)}${c.active ? "" : " (paused)"}</td><td>${c.assignees.map((a) => esc(this.member(a)?.name || "?")).join(", ")}</td>
          <td class="hide-narrow">${freq(c)}</td><td class="hide-narrow">${win(c)}</td><td class="num">${c.points}</td>
          <td><button class="btn ghost small" data-act="chore-edit" data-id="${c.id}">Edit</button></td></tr>`).join("")}</tbody></table>`
        : `<div class="empty">No chores yet</div>`}</div>`;
    }

    _general() {
      const s = this.d.settings;
      const f = (k, label, help, max) => `<label>${label}<input type="number" min="0" ${max ? `max="${max}"` : ""} name="${k}" value="${s[k]}"><span class="muted">${help}</span></label>`;
      return `<div class="card"><form class="form" id="general">
        <div class="two">
          ${f("late_percent", "Late chores are worth (%)", "Points for a chore ticked off after its due time. Rounded to whole points.", 100)}
          ${f("grace_minutes", "Late window (minutes)", "How long after the due time a chore can still be ticked off before it's missed.")}
          ${f("warning_minutes", "Warning before due (minutes)", "Kids get a reminder on their device this long before a chore is due.")}
          ${f("extend_minutes", "\"More time\" asks for (minutes)", "How much extra time a kid's request asks for.")}
          ${f("redo_minutes", "Redo deadline (minutes)", "When you reject a chore, its deadline moves out by this much.")}
          ${f("lookahead_days", "Days ahead kids can see", "Kids see today plus this many days.", 7)}
        </div>
        <div class="actions"><button class="btn" type="button" data-act="save-general">Save</button></div></form></div>
        <div class="muted">Chores for All ${VERSION}</div>`;
    }

    // ------------------------------------------------------------ modals

    _openModal(html) {
      const m = this.shadowRoot.getElementById("modal");
      m.innerHTML = `<div class="overlay" data-act="close-bg"><div class="modal">${html}</div></div>`;
      const first = m.querySelector("input:not([type=checkbox]),select,textarea");
      if (first) setTimeout(() => first.focus(), 30);
    }
    _closeModal() { this.shadowRoot.getElementById("modal").innerHTML = ""; this.modal = null; }
    _val(name) { const el = this.shadowRoot.querySelector(`#modal [name="${name}"], #main [name="${name}"]`); return el ? (el.type === "checkbox" ? el.checked : el.value) : undefined; }

    _memberModal(id) {
      const m = (this.d.members || []).find((x) => x.id === id) || { name: "", role: this.d.members?.length ? "kid" : "parent", user_id: "", notify_service: "", color: "#4f8cff" };
      const users = this.d.users || [];
      const shared = this.d.settings.shared_users || [];
      const taken = new Set((this.d.members || []).filter((x) => x.id !== id).map((x) => x.user_id).filter(Boolean));
      this.modal = { kind: "member", id };
      this._openModal(`<h3>${id ? "Edit" : "Add"} person</h3><div class="form">
        <label>Name<input name="name" value="${esc(m.name)}"></label>
        <div class="two"><label>Role<select name="role"><option value="parent" ${m.role === "parent" ? "selected" : ""}>Parent</option><option value="kid" ${m.role === "kid" ? "selected" : ""}>Kid</option></select></label>
        <label>Colour<input type="color" name="color" value="${esc(m.color || "#4f8cff")}" style="height:40px;padding:2px"></label></div>
        <label>Home Assistant login<select name="user_id"><option value="">— none —</option>
          ${users.filter((u) => !taken.has(u.id) && !shared.includes(u.id)).map((u) => `<option value="${u.id}" ${u.id === m.user_id ? "selected" : ""}>${esc(u.name)}</option>`).join("")}</select>
          <span class="muted">The login they use in the HA app. It decides what they see in Chores.</span></label>
        <label>Send notifications to<select name="notify_service"><option value="">— none —</option>
          ${(this.d.notify_services || []).map((s) => `<option value="${s}" ${s === (m.notify_service || "").replace(/^notify\./, "") ? "selected" : ""}>${esc(s)}</option>`).join("")}</select>
          <span class="muted">Usually mobile_app_&lt;their phone or tablet&gt;.</span></label>
      </div><div class="actions">${id ? `<button class="btn danger" data-act="member-delete" style="margin-right:auto">Remove</button>` : ""}
        <button class="btn ghost" data-act="close">Cancel</button><button class="btn" data-act="member-save">Save</button></div>`);
    }

    _choreModal(id) {
      const today = ymd(new Date());
      const c = (this.d.chores || []).find((x) => x.id === id) || {
        name: "", description: "", points: 5, assignees: [], frequency: "daily", weekdays: [], month_day: new Date().getDate(),
        start_date: today, start_time: "07:00", window_type: "due_time", due_time: "08:00", duration_minutes: 60, requires_approval: true, active: true,
      };
      this.modal = { kind: "chore", id };
      const members = this.d.members || [];
      this._openModal(`<h3>${id ? "Edit" : "Add"} chore</h3><div class="form">
        <label>Chore<input name="name" value="${esc(c.name)}" placeholder="e.g. Make bed"></label>
        <label>Description (optional)<input name="description" value="${esc(c.description)}"></label>
        <div class="two"><label>Points<input type="number" min="0" name="points" value="${c.points}"></label>
        <label>How often<select name="frequency" data-act-change="freq">${[["daily", "Every day"], ["weekly", "Weekly (pick days)"], ["monthly", "Monthly"], ["once", "Once (specific date)"]].map(([v, l]) => `<option value="${v}" ${c.frequency === v ? "selected" : ""}>${l}</option>`).join("")}</select></label></div>
        <div id="f-weekly" style="${c.frequency === "weekly" ? "" : "display:none"}"><span class="muted">Days</span><div class="row">${DAYS.map((d, n) => `<label class="inline"><input type="checkbox" name="wd${n}" ${(c.weekdays || []).includes(n) ? "checked" : ""}>${d}</label>`).join("")}</div></div>
        <div id="f-monthly" style="${c.frequency === "monthly" ? "" : "display:none"}"><label>Day of month<input type="number" min="1" max="31" name="month_day" value="${c.month_day}"></label></div>
        <label><span id="l-date">${c.frequency === "once" ? "Date" : "Starts from"}</span><input type="date" name="start_date" value="${c.start_date}"></label>
        <div class="two"><label>Appears at (start time)<input type="time" name="start_time" value="${c.start_time}"></label>
        <label>Deadline<select name="window_type" data-act-change="win"><option value="due_time" ${c.window_type !== "duration" ? "selected" : ""}>Due by a set time</option><option value="duration" ${c.window_type === "duration" ? "selected" : ""}>Time allowed</option></select></label></div>
        <div id="f-due" style="${c.window_type !== "duration" ? "" : "display:none"}"><label>Due by<input type="time" name="due_time" value="${c.due_time}"></label></div>
        <div id="f-dur" style="${c.window_type === "duration" ? "" : "display:none"}"><label>Time allowed (minutes)<input type="number" min="1" name="duration_minutes" value="${c.duration_minutes}"></label></div>
        <div><span class="muted">Assigned to (each person ticks off their own)</span><div class="row">${members.map((m) => `<label class="inline"><input type="checkbox" name="as_${m.id}" ${c.assignees.includes(m.id) ? "checked" : ""}>${esc(m.name)}</label>`).join("")}</div></div>
        <div class="row"><label class="inline"><input type="checkbox" name="requires_approval" ${c.requires_approval ? "checked" : ""}>Needs parent approval</label>
        <label class="inline"><input type="checkbox" name="active" ${c.active ? "checked" : ""}>Active</label></div>
      </div><div class="actions">${id ? `<button class="btn danger" data-act="chore-delete" style="margin-right:auto">Delete</button>` : ""}
        <button class="btn ghost" data-act="close">Cancel</button><button class="btn" data-act="chore-save">Save</button></div>`);
    }

    _pointsModal(kind, memberId) {
      const m = this.member(memberId);
      this.modal = { kind, id: memberId };
      this._openModal(`<h3>${kind === "bonus" ? "Bonus points for" : "Remove points from"} ${esc(m?.name)}</h3><div class="form">
        <label>Points<input type="number" min="1" name="points" value="${kind === "bonus" ? 5 : 5}"></label>
        <label>${kind === "bonus" ? "What for?" : "Why? (required)"}<input name="reason" placeholder="${kind === "bonus" ? "e.g. Helped without being asked" : "e.g. Left bike in driveway"}"></label>
        ${kind === "deduct" ? `<span class="muted">Points can't go below zero (balance ${m?.points ?? 0}).</span>` : ""}
      </div><div class="actions"><button class="btn ghost" data-act="close">Cancel</button><button class="btn ${kind === "bonus" ? "ok" : "danger"}" data-act="points-save">${kind === "bonus" ? "Give points" : "Remove points"}</button></div>`);
    }

    _extendModal(instId) {
      const i = (this.d.instances || []).find((x) => x.id === instId);
      this.modal = { kind: "extend", id: instId };
      this._openModal(`<h3>More time for ${esc(i?.name)}</h3><div class="muted">${esc(this.member(i?.member_id)?.name)} · currently due ${i ? fmtDateTime(i.due) : ""}</div>
        <div class="row" style="margin:14px 0">${[15, 30, 60, 120].map((n) => `<button class="btn ghost" data-act="extend-quick" data-v="${n}">+${n < 60 ? n + " min" : n / 60 + " h"}</button>`).join("")}</div>
        <label>Or minutes<input type="number" min="1" name="minutes" value="30"></label>
        <div class="actions"><button class="btn ghost" data-act="close">Cancel</button><button class="btn" data-act="extend-save">Extend</button></div>`);
    }

    _rejectModal(reqId) {
      const r = (this.d.requests || []).find((x) => x.id === reqId);
      const i = (this.d.instances || []).find((x) => x.id === r?.instance_id);
      this.modal = { kind: "reject", id: reqId };
      this._openModal(`<h3>Reject: ${esc(i?.name || "")}</h3>
        ${r?.type === "completion" ? `<div class="muted">It goes back on their list with the deadline pushed out ${this.d.settings.redo_minutes ?? 60} minutes.</div>` : ""}
        <div class="form" style="margin-top:12px"><label>Message to ${esc(this.member(r?.member_id)?.name)} (optional)<input name="comment" placeholder="e.g. Bin lid was left open"></label></div>
        <div class="actions"><button class="btn ghost" data-act="close">Cancel</button><button class="btn danger" data-act="reject-save">Reject</button></div>`);
    }

    // ------------------------------------------------------------ events

    _change(e) {
      const t = e.target;
      if (t.dataset.filter) { this.filters[t.dataset.filter] = t.value; this._render(); return; }
      const ac = t.dataset.actChange;
      const root = this.shadowRoot;
      if (ac === "freq") {
        root.getElementById("f-weekly").style.display = t.value === "weekly" ? "" : "none";
        root.getElementById("f-monthly").style.display = t.value === "monthly" ? "" : "none";
        root.getElementById("l-date").textContent = t.value === "once" ? "Date" : "Starts from";
      }
      if (ac === "win") {
        root.getElementById("f-due").style.display = t.value === "duration" ? "none" : "";
        root.getElementById("f-dur").style.display = t.value === "duration" ? "" : "none";
      }
    }

    async _click(e) {
      const el = e.target.closest("[data-act]");
      if (!el || el.hasAttribute("disabled")) return;
      const act = el.dataset.act, id = el.dataset.id, v = el.dataset.v;
      if (act === "close-bg") { if (e.target === el) this._closeModal(); return; }
      e.stopPropagation();
      const busy = async (fn, ok) => {
        if (this._busy) return;
        this._busy = true;
        try { await fn(); if (ok) this._toast(ok); } catch (_) { /* toast shown */ } finally { this._busy = false; }
      };
      switch (act) {
        case "tab": this.tab = v; this._render(); break;
        case "sub": this.sub = v; this._render(); break;
        case "stmt-range": this.stmt.range = v; this._render(); break;
        case "stmt-member": this.stmt.member = id; this._render(); break;
        case "close": this._closeModal(); break;
        case "done": {
          el.classList.remove("s-open", "s-late"); el.classList.add("s-pending");
          await busy(() => this._act("complete", { instance_id: id }), "Nice work! Sent for approval");
          break;
        }
        case "parent-done": await busy(() => this._act("complete", { instance_id: id }), "Marked done"); break;
        case "moretime": await busy(() => this._act("request_extend", { instance_id: id }), "Asked for more time"); break;
        case "early": await busy(() => this._act("request_early", { instance_id: id }), "Asked to do it early"); break;
        case "redo": await busy(() => this._act("request_missed", { instance_id: id }), "Asked to redo it"); break;
        case "approve": await busy(() => this._act("approve_request", { request_id: id }), "Approved"); break;
        case "reject": this._rejectModal(id); break;
        case "reject-save": await busy(async () => { await this._act("reject_request", { request_id: this.modal.id, comment: this._val("comment") || "" }); this._closeModal(); }, "Rejected"); break;
        case "extend": this._extendModal(id); break;
        case "extend-quick": await busy(async () => { await this._act("extend", { instance_id: this.modal.id, minutes: Number(v) }); this._closeModal(); }, "Time extended"); break;
        case "extend-save": await busy(async () => { await this._act("extend", { instance_id: this.modal.id, minutes: Number(this._val("minutes")) }); this._closeModal(); }, "Time extended"); break;
        case "bonus": this._pointsModal("bonus", id); break;
        case "deduct": this._pointsModal("deduct", id); break;
        case "points-save": await busy(async () => {
          await this._act(this.modal.kind, { member_id: this.modal.id, points: Number(this._val("points")), reason: this._val("reason") || "" });
          this._closeModal();
        }, "Points updated"); break;
        case "member-edit": this._memberModal(id); break;
        case "member-save": await busy(async () => {
          await this._act("save_member", { id: this.modal.id || undefined, name: this._val("name"), role: this._val("role"), user_id: this._val("user_id"), notify_service: this._val("notify_service"), color: this._val("color") });
          this._closeModal();
        }, "Saved"); break;
        case "member-delete":
          if (confirm("Remove this person? Their history stays but their chores are removed.")) await busy(async () => { await this._act("delete_member", { id: this.modal.id }); this._closeModal(); }, "Removed");
          break;
        case "save-shared": {
          const ids = [...this.shadowRoot.querySelectorAll("[data-shared]")].filter((x) => x.checked).map((x) => x.dataset.shared);
          await busy(() => this._act("save_settings", { shared_users: ids }), "Saved");
          break;
        }
        case "save-general": {
          const keys = ["late_percent", "grace_minutes", "warning_minutes", "extend_minutes", "redo_minutes", "lookahead_days"];
          const data = {}; keys.forEach((k) => (data[k] = Number(this._val(k))));
          await busy(() => this._act("save_settings", data), "Settings saved");
          break;
        }
        case "chore-edit": this._choreModal(id); break;
        case "chore-save": await busy(async () => {
          const members = this.d.members || [];
          const data = {
            id: this.modal.id || undefined, name: this._val("name"), description: this._val("description"), points: Number(this._val("points")),
            frequency: this._val("frequency"), weekdays: DAYS.map((_, n) => n).filter((n) => this._val("wd" + n)), month_day: Number(this._val("month_day")),
            start_date: this._val("start_date"), start_time: this._val("start_time"), window_type: this._val("window_type"), due_time: this._val("due_time"),
            duration_minutes: Number(this._val("duration_minutes")), assignees: members.filter((m) => this._val("as_" + m.id)).map((m) => m.id),
            requires_approval: this._val("requires_approval"), active: this._val("active"),
          };
          await this._act("save_chore", data);
          this._closeModal();
        }, "Chore saved"); break;
        case "chore-delete":
          if (confirm("Delete this chore? Past history is kept.")) await busy(async () => { await this._act("delete_chore", { id: this.modal.id }); this._closeModal(); }, "Deleted");
          break;
      }
    }
  }

  customElements.define("chores-for-all-panel", ChoresApp);

  // Dashboard card: same app, compact, no tabs. Shows the logged-in person's view.
  class ChoresCard extends HTMLElement {
    setConfig(config) { this._config = config || {}; }
    set hass(h) {
      if (!this._app) {
        this._app = document.createElement("chores-for-all-panel");
        this._app.setAttribute("mode", "card");
        const card = document.createElement("ha-card");
        if (this._config?.title) card.setAttribute("header", this._config.title);
        card.appendChild(this._app);
        this.appendChild(card);
      }
      this._app.hass = h;
    }
    getCardSize() { return 6; }
    static getStubConfig() { return {}; }
  }
  if (!customElements.get("chores-for-all-card")) customElements.define("chores-for-all-card", ChoresCard);
  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === "chores-for-all-card")) {
    window.customCards.push({ type: "chores-for-all-card", name: "Chores for All", description: "Today's chores for whoever is logged in (or every kid on a shared screen)." });
  }
})();
