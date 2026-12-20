// <inquiry-widget api-base=""> : self-contained engineering inquiry form (Shadow DOM, no deps).
(() => {
const T = {
  contact: "Your details", name: "Name", email: "Email", company: "Company", country: "Country",
  services: "What do you need?", standards: "Standards involved", inputs: "What can you send us?",
  deliverables: "Deliverables", urgency: "Timeline", description: "Describe your task",
  hint: "Component, loads, goal. At least 10 characters.", consent: "I agree that my data is used only to answer this inquiry. It is processed with an AI assistant (Google Gemini) and checked by our engineers.",
  submit: "Send inquiry", sending: "Sending...", missing: "Please send us:",
  loadErr: "The form could not be loaded. Please try again later.", netErr: "Could not send. Check your connection and try again.",
  rate: "Too many requests. Please try again in a minute.", fix: "Please check these fields:",
  pillars: { material: "Material", loads: "Loads", supports: "Supports and boundary conditions", standards: "Design basis", deliverable: "Deliverable level" },
  assume: "Not sure \u2014 engineer to propose", assumeNote: "Engineer will propose a value",
  ready: { INCOMPLETE: "Incomplete", BUDGETARY_READY: "Budgetary estimate possible", FIXED_QUOTE_READY: "Fixed quote possible" },
  sev: { blocker: "Needed", warning: "Check", suggestion: "Tip" },
  paste: "Describe it in your own words", pasteHint: "Paste an email or a short brief. We fill the form from it and you can correct everything.",
  pasteBtn: "Fill the form from my text", drawing: "Upload a drawing (PDF, PNG or JPG, up to 5.5 MB)",
  working: "Reading...", filled: "Form updated. Please check the highlighted fields.", parseErr: "Could not read that. Please fill the form by hand.",
  tooBig: "Drawing too large \u2014 max 5.5 MB", full: "Maximum of 10 scope items reached.", sug: (n) => `${n} suggestion${n === 1 ? "" : "s"}`, badType: "Please upload a PDF, PNG or JPG file.",
  fromText: "from your text", fromDrawing: "from drawing", hints: "Suggestions from your input:",
  adv: "Similar past projects", advHint: "Anonymised ideas from comparable work. Add what applies to your scope.",
  advEmpty: "Tick a service to see ideas from similar projects.", add: "+ Add to scope", added: "Added",
  assuming: "We will assume:", readiness: "Readiness", pct: "complete", needs: "What we still need", yes: "Yes", sel: "Select...",
  f: { name: "Name", email: "Email", description: "Description (10 to 3000 characters)", consent: "Consent is required", company: "Company", country: "Country" },
};

const CSS = `
:host{display:block;max-width:100%;box-sizing:border-box;color:#14241c;font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
*,*::before,*::after{box-sizing:border-box}
form{background:#fff;border:1px solid #d4e2da;border-top:5px solid #0f4d36;border-radius:12px;padding:24px;position:relative;box-shadow:0 10px 30px -18px rgba(11,42,31,.35)}
fieldset{border:0;margin:0 0 22px;padding:0;min-width:0}
legend{font-weight:700;font-size:15px;letter-spacing:.01em;color:#0f4d36;padding:0 0 8px;border-bottom:2px solid #e3efe8;width:100%;margin-bottom:12px}
.grid{display:grid;grid-template-columns:1fr;gap:12px 16px}
@media(min-width:640px){.grid{grid-template-columns:1fr 1fr}.opts{columns:2}}
label.f{display:block;font-size:14px;font-weight:500}
input[type=text],input[type=email],textarea{display:block;width:100%;margin-top:4px;padding:10px 12px;border:1px solid #b7c8be;border-radius:8px;font:inherit;color:inherit;background:#fff;transition:border-color .15s,box-shadow .15s}
textarea{min-height:120px;resize:vertical}
input:focus-visible,textarea:focus-visible,button:focus-visible{outline:3px solid #7cc4a0;outline-offset:1px}
input[type=text]:focus,input[type=email]:focus,textarea:focus,select:focus,input[type=number]:focus{border-color:#1f7a57;box-shadow:0 0 0 3px rgba(31,122,87,.15)}
input[type=checkbox],input[type=radio]{accent-color:#0f4d36}
.opt{display:flex;gap:8px;align-items:flex-start;padding:4px 0;font-size:15px;break-inside:avoid}
.opt input{margin-top:5px;flex:none}
.hint,.count{font-size:13px;color:#56675e}
.count{text-align:right}
.hp{position:absolute;left:-9999px;width:1px;height:1px;overflow:hidden}
button{font:inherit;cursor:pointer;border-radius:8px}
button.primary{background:#0f4d36;color:#fff;border:1px solid #0f4d36;padding:12px 26px;font-weight:600;box-shadow:0 6px 16px -8px rgba(15,77,54,.7)}
button.primary:hover{background:#0b3a29}
button:disabled{opacity:.6;cursor:wait}
.result{margin-top:16px;padding:16px 18px;border-radius:10px;border:1px solid #b5d8c4;background:#eef7f1}
.result.err{border-color:#e0b4b4;background:#fbf1f1}
.result h3{margin:10px 0 4px;font-size:15px}
.result p{margin:0}
.result ul{margin:4px 0 0;padding-left:20px}
input[type=number],select{display:block;width:100%;margin-top:4px;padding:10px 12px;border:1px solid #b7c8be;border-radius:8px;font:inherit;color:inherit;background:#fff}
input:disabled,select:disabled{background:#eef3f0;color:#6b7c72}
select:focus-visible,input[type=number]:focus-visible{outline:3px solid #7cc4a0;outline-offset:1px}
.layout{display:grid;grid-template-columns:minmax(0,1fr);gap:20px;align-items:start}
@media(min-width:1024px){.layout{grid-template-columns:minmax(0,1fr) 300px}.side{position:sticky;top:12px}}
.side{background:#f4f9f6;border:1px solid #d4e2da;border-top:5px solid #1f7a57;border-radius:12px;padding:16px 18px}
.side h2{margin:0 0 4px;font-size:15px;color:#0f4d36}
.side ul{list-style:none;margin:8px 0 0;padding:0}
.side li{padding:9px 0;border-top:1px solid #e3efe8;font-size:14px}
.side li button{display:block;margin-top:6px}
.meter{position:sticky;top:0;z-index:2;background:#fff;border:1px solid #d4e2da;border-radius:10px;padding:10px 14px;margin:-6px 0 12px;box-shadow:0 4px 12px -6px rgba(11,42,31,.25)}
.meter .row{display:flex;justify-content:space-between;gap:8px;font-size:14px;font-weight:600;flex-wrap:wrap}
.bar{height:8px;background:#e3efe8;border-radius:4px;margin-top:6px;overflow:hidden}
.bar i{display:block;height:100%;background:#b33;width:0;transition:width .3s}
.meter[data-readiness=BUDGETARY_READY] .bar i{background:#d08a00}
.meter[data-readiness=FIXED_QUOTE_READY] .bar i{background:#1f7a57}
.meter[data-readiness=INCOMPLETE] .lvl{color:#a02525}
.meter[data-readiness=BUDGETARY_READY] .lvl{color:#8a5a00}
.meter[data-readiness=FIXED_QUOTE_READY] .lvl{color:#14603f}
.needs{background:#f7faf8;border:1px solid #e3efe8;border-radius:10px;padding:8px 14px;margin:0 0 20px}
.needs:not(:has(li)){display:none}
.needs h3{margin:4px 0 2px;font-size:14px;color:#0f4d36}
.fb{list-style:none;margin:4px 0 0;padding:0;font-size:14px}
.fb li{padding:7px 0;border-top:1px solid #e9f1ec}
.sev{display:inline-block;font-size:12px;font-weight:700;padding:0 7px;border-radius:8px;margin-right:6px;background:#e3efe8}
.sev.blocker{background:#f8dcdc;color:#7a1b1b}.sev.warning{background:#fbeccb;color:#6b4700}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:5px}
button.chip{background:#fff;border:1px solid #1f7a57;color:#0f4d36;padding:3px 11px;font-size:13px;border-radius:999px}
button.chip:hover{background:#e8f3ed}
button.sec{background:#fff;border:1px solid #0f4d36;color:#0f4d36;padding:8px 16px;font-weight:600}
button.sec:hover{background:#e8f3ed}
.assume{display:flex;gap:6px;align-items:center;font-size:12px;color:#56675e;margin-top:3px}
.badge{display:inline-block;font-size:11px;font-weight:600;padding:0 7px;margin-left:6px;border-radius:8px;background:#dcefe4;color:#0b3a29;vertical-align:middle}
.unit{font-weight:400;color:#56675e}
.tell{background:#f4f9f6;border:1px solid #e3efe8;border-radius:10px;padding:14px;margin:0 0 22px}
.tell .stat{font-size:13px;color:#56675e;margin-top:6px}
.tell ul{margin:6px 0 0;padding-left:20px;font-size:14px}
.bad{border-color:#b33!important}
.opt.bad{outline:2px solid #b33;outline-offset:2px;padding:4px 6px}
`;

// el(tag, attrs|text|null, ...children). Text only, never innerHTML.
function el(tag, a, ...kids) {
  const n = document.createElement(tag);
  if (typeof a === "string") n.textContent = a;
  else if (a) for (const k in a) n.setAttribute(k, a[k]);
  n.append(...kids);
  return n;
}

class InquiryWidget extends HTMLElement {
  connectedCallback() {
    if (this.root) return;
    this.api = this.getAttribute("api-base") || "";
    this.s = { name: "", email: "", company: "", country: "", description: "", consent: false,
      urgency: "standard", v: {}, assume: new Set(), prov: {}, extra: [], services: new Set(), standards: new Set(), inputs: new Set(), deliverables: new Set() };
    this.result = null; this.sending = false; this.bad = new Set();
    this.val = null; this.sug = []; this.hints = []; this.parseMsg = ""; this.seq = 0; this.aseq = 0; this.invalid = [];
    this.root = this.attachShadow({ mode: "open" });
    this.load();
  }

  async load() {
    try {
      const r = await fetch(this.api + "/api/catalog");
      if (!r.ok) throw new Error(r.status);
      this.cat = await r.json();
      this.fields = this.cat.fields || [];
      this.render();
      this.validate(); this.advise();
    } catch {
      this.root.replaceChildren(el("style", CSS), el("form", null, el("p", T.loadErr)));
    }
  }

  group(key, title, items, prefix) {
    const box = el("div", { class: "opts" });
    for (const o of items) {
      const cb = el("input", { type: "checkbox", "data-testid": prefix + o.code });
      cb.checked = this.s[key].has(o.code);
      cb.onchange = () => {
        cb.checked ? this.s[key].add(o.code) : this.s[key].delete(o.code);
        if (key === "services") this.render();
        if (key !== "deliverables") this.advise();
        this.validate();
      };
      box.append(el("label", { class: "opt" }, cb, el("span", o.label)));
    }
    return el("fieldset", null, el("legend", title), box);
  }

  field(key, label, type, required) {
    const i = el("input", { type, "data-testid": "field-" + key, autocomplete: key === "email" ? "email" : "off" });
    i.value = this.s[key];
    if (required) i.setAttribute("aria-required", "true");
    if (this.bad.has(key)) { i.classList.add("bad"); i.setAttribute("aria-invalid", "true"); }
    i.oninput = () => (this.s[key] = i.value);
    return el("label", { class: "f" }, label + (required ? " *" : ""), i);
  }


  // ---- intake depth -------------------------------------------------
  visible(f) { return f.services === "all" || f.services.some((x) => this.s.services.has(x)); }

  get(f) {
    if (f.code === "pressure_standard") return (f.options.find((o) => this.s.standards.has(o.code)) || {}).code || "";
    const v = this.s.v[f.code];
    return v === undefined || v === null ? "" : v;
  }

  set(code, value) {
    const s = this.s, f = this.fields.find((x) => x.code === code);
    if (code === "pressure_standard" && f) {
      f.options.forEach((o) => s.standards.delete(o.code));
      if (value) s.standards.add(value);
    } else if (value === "" || value === null || value === undefined) delete s.v[code];
    else s.v[code] = value;
    s.prov[code] = "user_form";
    s.assume.delete(code);
  }

  toggleAssume(code, on) {
    on ? this.s.assume.add(code) : this.s.assume.delete(code);
    this.s.prov[code] = "user_form";
  }

  badge(code) {
    const p = this.s.prov[code];
    return p === "nl_text" ? el("span", { class: "badge" }, T.fromText) : p === "vision_drawing" ? el("span", { class: "badge" }, T.fromDrawing) : "";
  }

  fieldCtl(f) {
    const id = "fld-" + f.code, off = this.s.assume.has(f.code), cur = this.get(f);
    let ctl;
    if (f.kind === "select") {
      ctl = el("select", { id, "data-testid": "fld-" + f.code }, el("option", { value: "" }, T.sel), ...f.options.map((o) => el("option", { value: o.code }, o.label)));
      ctl.value = cur;
      ctl.onchange = () => { this.set(f.code, ctl.value); if (f.code === "pressure_standard") this.advise(); this.validate(); this.render(); };
    } else if (f.kind === "bool") {
      ctl = el("input", { id, type: "checkbox", "data-testid": "fld-" + f.code });
      ctl.checked = cur === true;
      ctl.onchange = () => { this.set(f.code, ctl.checked); this.validate(); this.render(); };
    } else {
      ctl = el("input", { id, type: f.kind === "number" ? "number" : "text", "data-testid": "fld-" + f.code, autocomplete: "off" });
      if (f.kind === "number") ctl.setAttribute("step", "any");
      ctl.value = cur;
      ctl.oninput = () => {
        const raw = ctl.value.trim();
        this.set(f.code, f.kind === "number" ? (raw === "" || isNaN(Number(raw)) ? "" : Number(raw)) : raw);
        if (f.code === "material_grade") this.advise();
        this.validate();
      };
    }
    ctl.disabled = off;
    const as = el("input", { type: "checkbox", id: "as-" + f.code, "data-testid": "assume-" + f.code });
    as.checked = off;
    as.onchange = () => { this.toggleAssume(f.code, as.checked); this.validate(); this.render(); };
    const lab = el("label", { for: id }, f.label, f.unit ? el("span", { class: "unit" }, ` (${f.unit})`) : "", this.badge(f.code));
    const note = el("div", { class: "assume" }, as, el("label", { for: "as-" + f.code }, off ? T.assumeNote : T.assume));
    if (f.kind === "bool") { lab.prepend(ctl); lab.removeAttribute("for"); return el("div", { class: "f" }, lab, note); }
    return el("div", { class: "f" }, lab, ctl, note);
  }

  pillars() {
    const out = [];
    for (const p of ["material", "loads", "supports", "standards", "deliverable"]) {
      const fs = this.fields.filter((f) => f.pillar === p && this.visible(f));
      if (fs.length) out.push(el("fieldset", { "data-testid": "pillar-" + p }, el("legend", T.pillars[p]), el("div", { class: "grid" }, ...fs.map((f) => this.fieldCtl(f)))));
    }
    return out;
  }

  payload() {
    const s = this.s, b = { company: s.company, country: s.country, description: s.description, urgency: s.urgency,
      services: [...s.services], standards: [...s.standards], inputs: [...s.inputs], deliverables: [...s.deliverables],
      assume: [...s.assume].filter((c) => this.fields.some((f) => f.code === c && this.visible(f))),
      provenance: { ...s.prov }, extra_scope: [...s.extra] };
    for (const f of this.fields) {
      if (f.code === "pressure_standard" || !this.visible(f) || s.assume.has(f.code)) continue;
      const v = s.v[f.code];
      if (v !== undefined && v !== "") b[f.code] = v;
    }
    return b;
  }

  debounced(key, fn) { clearTimeout(this[key]); this[key] = setTimeout(fn, 400); }

  validate() {
    this.debounced("vt", async () => {
      const n = ++this.seq;
      try {
        const r = await fetch(this.api + "/api/intake/validate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(this.payload()) });
        if (n !== this.seq) return;
        if (r.status === 422) this.invalid = badFields(await r.json().catch(() => ({})));
        else if (r.ok) { this.val = await r.json(); this.invalid = []; }
        else return;
        this.paintMeter();
      } catch { /* meter stays as is */ }
    });
  }

  advise() {
    this.debounced("at", async () => {
      const n = ++this.aseq;
      try {
        const r = await fetch(this.api + "/api/advisor", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(this.payload()) });
        if (!r.ok || n !== this.aseq) return;
        this.sug = (await r.json()).suggestions || [];
        this.paintAdvisor();
      } catch { /* panel stays as is */ }
    });
  }

  paintMeter() {
    const v = this.val || {}, m = this.meter, inv = this.invalid || [];
    if (!m || (!this.val && !inv.length)) return;
    if (this.val) {
      m.dataset.readiness = v.readiness;
      m.querySelector(".lvl").textContent = T.ready[v.readiness] || v.readiness;
      m.querySelector(".pct").textContent = `${v.completion_pct}% ${T.pct}`;
      const bar = m.querySelector(".bar");
      bar.setAttribute("aria-valuenow", String(v.completion_pct));
      bar.firstChild.style.width = v.completion_pct + "%";
    }
    this.root.querySelectorAll('[data-testid^="fld-"]').forEach((c) => {
      const bad = inv.includes(c.getAttribute("data-testid").slice(4));
      c.classList.toggle("bad", bad);
      bad ? c.setAttribute("aria-invalid", "true") : c.removeAttribute("aria-invalid");
    });
    const keep = this.root.activeElement && this.root.activeElement.getAttribute("data-testid");
    const bads = inv.map((c) => el("li", { "data-testid": "fb-invalid-" + c }, el("span", { class: "sev block blocker" }, T.sev.blocker), "Please check: " + ((this.fields.find((f) => f.code === c) || {}).label || T.f[c] || c)));
    this.fb.replaceChildren(...bads, ...(v.feedback || []).map((x) => {
      const li = el("li", { "data-testid": "fb-" + x.field }, el("span", { class: "sev " + x.severity }, T.sev[x.severity] || x.severity), x.message);
      const f = this.fields.find((f) => f.code === x.field);
      if ((x.quick_replies || []).length && (!f || this.visible(f))) { // chips for a hidden field would be dropped by payload()
        const chips = el("div", { class: "chips" });
        x.quick_replies.forEach((q, n) => {
          const b = el("button", { type: "button", class: "chip", "data-testid": `qr-${x.field}-${n}` }, q.label);
          b.onclick = () => this.quick(q);
          chips.append(b);
        });
        li.append(chips);
      }
      return li;
    }));
    if (keep && keep.startsWith("qr-")) { const n = this.root.querySelector(`[data-testid="${keep}"]`); if (n) n.focus(); }
  }

  quick(q) {
    if (q.assume) this.toggleAssume(q.field, true);
    else this.set(q.field, q.value);
    this.render();
    const t = this.root.querySelector(`[data-testid="${q.assume ? "assume-" : "fld-"}${q.field}"]`) || this.root.querySelector(`[data-testid="assume-${q.field}"]`);
    if (t) t.focus();
    this.validate(); this.advise();
  }

  paintAdvisor() {
    if (!this.adv) return;
    this.advN.textContent = this.sug.length ? T.sug(this.sug.length) : "";
    const full = this.s.extra.length >= 10;
    this.advNote.textContent = full ? T.full : "";
    this.adv.replaceChildren(...(this.sug.length ? this.sug.map((x, i) => {
      const text = x.text.slice(0, 200), done = this.s.extra.includes(text);
      const b = el("button", { type: "button", class: "chip", "data-testid": "advisor-add-" + i }, done ? T.added : T.add);
      b.disabled = done || full;
      b.onclick = () => {
        if (this.s.extra.length >= 10) return;
        this.s.extra.push(text);
        this.paintAdvisor();
      };
      return el("li", { "data-testid": "advisor-item" }, x.text, b);
    }) : [el("li", T.advEmpty)]));
  }

  applyParsed(d) {
    const s = this.s, st = d.state || {};
    for (const k of ["services", "standards", "inputs", "deliverables"]) if (Array.isArray(st[k])) st[k].forEach((c) => s[k].add(c));
    for (const k of ["company", "country", "description", "urgency"]) if (st[k] && (!s[k] || (k === "urgency" && s[k] === "standard"))) s[k] = st[k];
    // never overwrite what the user entered themselves
    const mine = (c) => s.prov[c] === "user_form";
    for (const f of this.fields) if (f.code !== "pressure_standard" && !mine(f.code) && st[f.code] !== undefined && st[f.code] !== null && st[f.code] !== "") s.v[f.code] = st[f.code];
    if (Array.isArray(st.assume)) st.assume.forEach((c) => { if (!mine(c) || s.assume.has(c)) s.assume.add(c); });
    if (Array.isArray(st.extra_scope)) s.extra = [...st.extra_scope];
    for (const [c, v] of Object.entries(d.provenance || {})) if (!mine(c)) s.prov[c] = v;
    this.hints = d.hints || [];
    this.parseMsg = T.filled;
    this.render();
    this.validate(); this.advise();
  }

  async parse(path, body) {
    this.parseMsg = T.working; this.hints = [];
    if (this.stat) this.stat.textContent = T.working;
    try {
      const r = await fetch(this.api + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...body, current: this.payload() }) });
      if (!r.ok) {
        const d = await r.json().catch(() => ({}));
        throw new Error(r.status === 413 && path.endsWith("parse-drawing") ? T.tooBig : typeof d.detail === "string" ? d.detail : "");
      }
      this.applyParsed(await r.json());
    } catch (e) { this.parseMsg = e.message || T.parseErr; if (this.stat) this.stat.textContent = this.parseMsg; }
  }

  tell() {
    const ta = el("textarea", { id: "paste", "data-testid": "paste-text", maxlength: "5000" });
    ta.value = this.pasteText || "";
    ta.oninput = () => (this.pasteText = ta.value);
    const go = el("button", { type: "button", class: "sec", "data-testid": "paste-fill" }, T.pasteBtn);
    go.onclick = () => {
      if (!ta.value.trim()) return;
      if (!this.s.description.trim()) { this.s.description = ta.value.trim().slice(0, 3000); this.s.prov.description = "nl_text"; }
      this.parse("/api/intake/parse-text", { text: ta.value });
    };
    const file = el("input", { type: "file", id: "drw", accept: ".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg", "data-testid": "drawing-file" });
    file.onchange = () => this.upload(file);
    this.stat = el("div", { class: "stat", role: "status", "aria-live": "polite", "data-testid": "parse-status" }, this.parseMsg);
    const box = el("div", { class: "tell" },
      el("label", { class: "f", for: "paste" }, el("strong", T.paste), el("span", { class: "hint" }, " " + T.pasteHint)), ta,
      el("div", { style: "margin-top:8px" }, go),
      el("label", { class: "f", for: "drw", style: "margin-top:10px" }, T.drawing), file, this.stat);
    if (this.hints.length) box.append(el("p", { class: "hint", style: "margin:8px 0 0" }, T.hints), el("ul", { "data-testid": "hints" }, ...this.hints.map((h) => el("li", h))));
    return box;
  }

  upload(input) {
    const f = input.files[0];
    if (!f) return;
    const mime = f.type || ({ pdf: "application/pdf", png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg" })[f.name.split(".").pop().toLowerCase()];
    const msg = (m) => { this.parseMsg = m; this.stat.textContent = m; input.value = ""; };
    if (!["application/pdf", "image/png", "image/jpeg"].includes(mime)) return msg(T.badType);
    if (f.size > 5_500_000) return msg(T.tooBig);
    const rd = new FileReader();
    rd.onload = () => this.parse("/api/intake/parse-drawing", { filename: f.name.slice(0, 120), mime, data_b64: String(rd.result).split(",")[1] || "" });
    rd.onerror = () => msg(T.parseErr);
    rd.readAsDataURL(f);
  }

  render() {
    const focused = this.root.activeElement && this.root.activeElement.getAttribute("data-testid");
    this.build();
    if (focused) { const n = this.root.querySelector(`[data-testid="${focused}"]`); if (n && !n.disabled) n.focus(); }
    if (this.result) { this.show(this.result); if (this.announce) { this.box.focus(); this.announce = false; } }
  }

  build() {
    const t = T, s = this.s, c = this.cat;
    const form = el("form", { novalidate: "" });
    this.fb = el("ul", { class: "fb", "data-testid": "feedback", "aria-live": "polite" });
    this.meter = el("div", { class: "meter", "data-testid": "readiness", "data-readiness": "INCOMPLETE" },
      el("div", { class: "row", "aria-live": "polite" }, el("span", null, t.readiness + ": ", el("span", { class: "lvl" }, "")), el("span", { class: "pct" }, "")),
      el("div", { class: "bar", role: "progressbar", "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": "0", "aria-label": t.readiness }, el("i")));
    // Only the slim meter is sticky; the needs list scrolls with the form so it never covers fields.
    form.append(this.meter, el("div", { class: "needs" }, el("h3", null, t.needs), this.fb), this.tell());
    form.append(
      el("fieldset", null, el("legend", t.contact),
        el("div", { class: "grid" },
          this.field("name", t.name, "text", true), this.field("email", t.email, "email", true),
          this.field("company", t.company, "text"), this.field("country", t.country, "text"))),
      this.group("services", t.services, c.services, "service-"),
      ...this.pillars(),
      this.group("standards", t.standards, c.standards, "standard-"),
      this.group("inputs", t.inputs, c.inputs, "input-"),
      this.group("deliverables", t.deliverables, c.deliverables, "deliverable-"));

    const urg = el("fieldset", null, el("legend", t.urgency));
    for (const o of c.urgency) {
      const r = el("input", { type: "radio", name: "urgency", "data-testid": "urgency-" + o.code });
      r.checked = s.urgency === o.code;
      r.onchange = () => (s.urgency = o.code);
      urg.append(el("label", { class: "opt" }, r, el("span", o.label)));
    }
    form.append(urg);

    const ta = el("textarea", { "data-testid": "field-description", maxlength: "3000" });
    ta.value = s.description;
    ta.setAttribute("aria-required", "true");
    if (this.bad.has("description")) { ta.classList.add("bad"); ta.setAttribute("aria-invalid", "true"); }
    const count = el("div", { class: "count" }, `${s.description.length} / 3000`);
    ta.oninput = () => { s.description = ta.value; count.textContent = `${ta.value.length} / 3000`; this.validate(); this.advise(); };
    form.append(el("fieldset", null, el("legend", t.description),
      el("label", { class: "f" }, el("span", { class: "hint" }, t.hint), ta), count));

    const cons = el("input", { type: "checkbox", "data-testid": "field-consent" });
    cons.checked = s.consent;
    cons.onchange = () => (s.consent = cons.checked);
    cons.setAttribute("aria-required", "true");
    if (this.bad.has("consent")) cons.setAttribute("aria-invalid", "true");
    form.append(el("label", { class: "opt" + (this.bad.has("consent") ? " bad" : "") }, cons, el("span", t.consent + " *")));

    this.hp = el("input", { type: "text", name: "website", tabindex: "-1", autocomplete: "off", "aria-hidden": "true" });
    form.append(el("div", { class: "hp" }, this.hp));

    const btn = el("button", { type: "submit", class: "primary", "data-testid": "submit" }, this.sending ? t.sending : t.submit);
    btn.disabled = this.sending;
    form.append(el("div", null, btn));

    this.box = el("div", { "data-testid": "result", role: "status", tabindex: "-1" });
    this.box.hidden = true;
    form.append(this.box);
    form.onsubmit = (e) => { e.preventDefault(); this.submit(); };

    this.adv = el("ul", { "data-testid": "advisor-list" });
    this.advN = el("div", { role: "status", "aria-live": "polite", style: "position:absolute;left:-9999px;width:1px;height:1px;overflow:hidden" });
    this.advNote = el("div", { class: "hint", "data-testid": "advisor-full" });
    const side = el("aside", { class: "side", "data-testid": "advisor", "aria-label": t.adv }, el("h2", t.adv), el("div", { class: "hint" }, t.advHint), this.advN, this.advNote, this.adv);
    this.root.replaceChildren(el("style", CSS), el("div", { class: "layout" }, form, side));
    this.paintMeter(); this.paintAdvisor();
  }

  async submit() {
    if (this.sending) return;
    const s = this.s;
    const body = { ...this.payload(), name: s.name, email: s.email, consent: s.consent, website: this.hp ? this.hp.value : "" };
    this.sending = true; this.bad = new Set(); this.result = null;
    this.render();
    try {
      const r = await fetch(this.api + "/api/inquiries", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (r.ok) this.result = { kind: "ok", data: await r.json() };
      else if (r.status === 422) {
        const d = await r.json().catch(() => ({}));
        const fields = badFields(d);
        this.bad = new Set(fields);
        this.result = { kind: "invalid", data: fields };
      } else this.result = { kind: r.status === 429 ? "rate" : "net" };
    } catch { this.result = { kind: "net" }; }
    this.sending = false; this.announce = true;
    this.render();
    this.box.scrollIntoView({ block: "nearest" });
  }

  show({ kind, data }) {
    const t = T, b = this.box;
    b.hidden = false;
    b.className = "result" + (kind === "ok" ? "" : " err");
    if (kind === "ok") {
      b.replaceChildren(el("p", { style: "white-space: pre-line" }, data.customer_message));
      if (data.readiness) b.append(el("p", { "data-testid": "result-readiness", style: "margin-top:8px;font-weight:600" }, `${t.readiness}: ${t.ready[data.readiness] || data.readiness}`));
      if (data.assumptions && data.assumptions.length)
        b.append(el("h3", t.assuming), el("ul", { "data-testid": "result-assumptions" }, ...data.assumptions.map((m) => el("li", m))));
      if (data.missing_inputs && data.missing_inputs.length)
        b.append(el("h3", t.missing), el("ul", null, ...data.missing_inputs.map((m) => el("li", m))));
    } else if (kind === "invalid") {
      b.replaceChildren(el("p", t.fix), el("ul", null, ...data.map((f) => el("li", t.f[f] || (this.fields.find((x) => x.code === f) || {}).label || f))));
    } else b.replaceChildren(el("p", kind === "rate" ? t.rate : t.netErr));
  }
}

function badFields(d) {
  return [...new Set((Array.isArray(d.detail) ? d.detail : []).map((x) => ((x.loc || []).filter((p) => typeof p === "string").pop())).filter((f) => f && f !== "body"))];
}

if (!customElements.get("inquiry-widget")) customElements.define("inquiry-widget", InquiryWidget);
})();
