// <inquiry-widget api-base="" lang="en"> : self-contained engineering inquiry form (Shadow DOM, no deps).
(() => {
const T = {
  en: {
    contact: "Your details", name: "Name", email: "Email", company: "Company", country: "Country",
    services: "What do you need?", standards: "Standards involved", inputs: "What can you send us?",
    deliverables: "Deliverables", urgency: "Timeline", description: "Describe your task",
    hint: "Component, loads, goal. At least 10 characters.", consent: "I agree that my data is used only to answer this inquiry. It is processed with an AI assistant (Google Gemini) and checked by our engineers.",
    submit: "Send inquiry", sending: "Sending...", toggle: "Deutsch", missing: "Please send us:",
    loadErr: "The form could not be loaded. Please try again later.", netErr: "Could not send. Check your connection and try again.",
    rate: "Too many requests. Please try again in a minute.", fix: "Please check these fields:",
    f: { name: "Name", email: "Email", description: "Description (10 to 3000 characters)", consent: "Consent is required", company: "Company", country: "Country" },
  },
  de: {
    contact: "Ihre Angaben", name: "Name", email: "E-Mail", company: "Firma", country: "Land",
    services: "Was benötigen Sie?", standards: "Beteiligte Normen", inputs: "Was können Sie uns senden?",
    deliverables: "Ergebnisse", urgency: "Zeitrahmen", description: "Beschreiben Sie Ihre Aufgabe",
    hint: "Bauteil, Lasten, Ziel. Mindestens 10 Zeichen.", consent: "Ich stimme zu, dass meine Daten nur zur Beantwortung dieser Anfrage verwendet werden. Sie werden mit einem KI-Assistenten (Google Gemini) verarbeitet und von unseren Ingenieuren geprüft.",
    submit: "Anfrage senden", sending: "Wird gesendet...", toggle: "English", missing: "Bitte senden Sie uns:",
    loadErr: "Das Formular konnte nicht geladen werden. Bitte später erneut versuchen.", netErr: "Senden fehlgeschlagen. Verbindung prüfen und erneut versuchen.",
    rate: "Zu viele Anfragen. Bitte in einer Minute erneut versuchen.", fix: "Bitte prüfen Sie diese Felder:",
    f: { name: "Name", email: "E-Mail", description: "Beschreibung (10 bis 3000 Zeichen)", consent: "Einwilligung erforderlich", company: "Firma", country: "Land" },
  },
};

const CSS = `
:host{display:block;max-width:100%;box-sizing:border-box;color:#1d2733;font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
*,*::before,*::after{box-sizing:border-box}
form{background:#fff;border:1px solid #cfd8e3;border-top:4px solid #1f4e79;border-radius:4px;padding:20px;position:relative}
.bar{display:flex;justify-content:flex-end;margin-bottom:4px}
fieldset{border:0;margin:0 0 20px;padding:0;min-width:0}
legend{font-weight:600;font-size:15px;color:#1f4e79;padding:0 0 8px;border-bottom:1px solid #e3e9f0;width:100%;margin-bottom:10px}
.grid{display:grid;grid-template-columns:1fr;gap:12px 16px}
@media(min-width:640px){.grid{grid-template-columns:1fr 1fr}.opts{columns:2}}
label.f{display:block;font-size:14px;font-weight:500}
input[type=text],input[type=email],textarea{display:block;width:100%;margin-top:4px;padding:9px 10px;border:1px solid #9aa9ba;border-radius:3px;font:inherit;color:inherit;background:#fff}
textarea{min-height:120px;resize:vertical}
input:focus-visible,textarea:focus-visible,button:focus-visible{outline:3px solid #7aa7d6;outline-offset:1px}
.opt{display:flex;gap:8px;align-items:flex-start;padding:4px 0;font-size:15px;break-inside:avoid}
.opt input{margin-top:5px;flex:none}
.hint,.count{font-size:13px;color:#566579}
.count{text-align:right}
.hp{position:absolute;left:-9999px;width:1px;height:1px;overflow:hidden}
button{font:inherit;cursor:pointer;border-radius:3px}
button.primary{background:#1f4e79;color:#fff;border:1px solid #1f4e79;padding:11px 22px;font-weight:600}
button.primary:hover{background:#173b5c}
button:disabled{opacity:.6;cursor:wait}
button.link{background:none;border:0;color:#1f4e79;text-decoration:underline;padding:4px}
.result{margin-top:16px;padding:14px 16px;border-radius:3px;border:1px solid #b9d3b9;background:#f0f7f0}
.result.err{border-color:#e0b4b4;background:#fbf1f1}
.result h3{margin:10px 0 4px;font-size:15px}
.result p{margin:0}
.result ul{margin:4px 0 0;padding-left:20px}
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
    this.lang = this.getAttribute("lang") === "de" ? "de" : "en";
    this.s = { name: "", email: "", company: "", country: "", description: "", consent: false,
      urgency: "standard", services: new Set(), standards: new Set(), inputs: new Set(), deliverables: new Set() };
    this.result = null; this.sending = false; this.bad = new Set();
    this.root = this.attachShadow({ mode: "open" });
    this.load();
  }

  async load() {
    try {
      const r = await fetch(this.api + "/api/catalog");
      if (!r.ok) throw new Error(r.status);
      this.cat = await r.json();
      this.render();
    } catch {
      this.root.replaceChildren(el("style", CSS), el("form", null, el("p", T[this.lang].loadErr)));
    }
  }

  lbl(o) { return o.label || o[this.lang]; }

  group(key, title, items, prefix) {
    const box = el("div", { class: "opts" });
    for (const o of items) {
      const cb = el("input", { type: "checkbox", "data-testid": prefix + o.code });
      cb.checked = this.s[key].has(o.code);
      cb.onchange = () => (cb.checked ? this.s[key].add(o.code) : this.s[key].delete(o.code));
      box.append(el("label", { class: "opt" }, cb, el("span", this.lbl(o))));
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

  render() {
    const focused = this.root.activeElement && this.root.activeElement.getAttribute("data-testid");
    this.build();
    if (focused) { const n = this.root.querySelector(`[data-testid="${focused}"]`); if (n && !n.disabled) n.focus(); }
    if (this.result) { this.show(this.result); if (this.announce) { this.box.focus(); this.announce = false; } }
  }

  build() {
    const t = T[this.lang], s = this.s, c = this.cat;
    const form = el("form", { novalidate: "" });
    const toggle = el("button", { type: "button", class: "link", "data-testid": "lang-toggle" }, t.toggle);
    toggle.onclick = () => { this.lang = this.lang === "en" ? "de" : "en"; this.render(); };
    form.append(el("div", { class: "bar" }, toggle));

    form.append(
      el("fieldset", null, el("legend", t.contact),
        el("div", { class: "grid" },
          this.field("name", t.name, "text", true), this.field("email", t.email, "email", true),
          this.field("company", t.company, "text"), this.field("country", t.country, "text"))),
      this.group("services", t.services, c.services, "service-"),
      this.group("standards", t.standards, c.standards, "standard-"),
      this.group("inputs", t.inputs, c.inputs, "input-"),
      this.group("deliverables", t.deliverables, c.deliverables, "deliverable-"));

    const urg = el("fieldset", null, el("legend", t.urgency));
    for (const o of c.urgency) {
      const r = el("input", { type: "radio", name: "urgency", "data-testid": "urgency-" + o.code });
      r.checked = s.urgency === o.code;
      r.onchange = () => (s.urgency = o.code);
      urg.append(el("label", { class: "opt" }, r, el("span", this.lbl(o))));
    }
    form.append(urg);

    const ta = el("textarea", { "data-testid": "field-description", maxlength: "3000" });
    ta.value = s.description;
    ta.setAttribute("aria-required", "true");
    if (this.bad.has("description")) { ta.classList.add("bad"); ta.setAttribute("aria-invalid", "true"); }
    const count = el("div", { class: "count" }, `${s.description.length} / 3000`);
    ta.oninput = () => { s.description = ta.value; count.textContent = `${ta.value.length} / 3000`; };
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

    this.root.replaceChildren(el("style", CSS), form);
  }

  async submit() {
    if (this.sending) return;
    const s = this.s;
    const body = { name: s.name, email: s.email, company: s.company, country: s.country,
      services: [...s.services], standards: [...s.standards], inputs: [...s.inputs], deliverables: [...s.deliverables],
      urgency: s.urgency, description: s.description, consent: s.consent, language: this.lang,
      website: this.hp ? this.hp.value : "" };
    this.sending = true; this.bad = new Set(); this.result = null;
    this.render();
    try {
      const r = await fetch(this.api + "/api/inquiries", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (r.ok) this.result = { kind: "ok", data: await r.json() };
      else if (r.status === 422) {
        const d = await r.json().catch(() => ({}));
        const fields = [...new Set((Array.isArray(d.detail) ? d.detail : []).map((x) => ((x.loc || []).filter((p) => typeof p === "string").pop())).filter((f) => f && f !== "body"))];
        this.bad = new Set(fields);
        this.result = { kind: "invalid", data: fields };
      } else this.result = { kind: r.status === 429 ? "rate" : "net" };
    } catch { this.result = { kind: "net" }; }
    this.sending = false; this.announce = true;
    this.render();
    this.box.scrollIntoView({ block: "nearest" });
  }

  show({ kind, data }) {
    const t = T[this.lang], b = this.box;
    b.hidden = false;
    b.className = "result" + (kind === "ok" ? "" : " err");
    if (kind === "ok") {
      b.replaceChildren(el("p", { style: "white-space: pre-line" }, data.customer_message));
      if (data.missing_inputs && data.missing_inputs.length)
        b.append(el("h3", t.missing), el("ul", null, ...data.missing_inputs.map((m) => el("li", m))));
    } else if (kind === "invalid") {
      b.replaceChildren(el("p", t.fix), el("ul", null, ...data.map((f) => el("li", t.f[f] || f))));
    } else b.replaceChildren(el("p", kind === "rate" ? t.rate : t.netErr));
  }
}

if (!customElements.get("inquiry-widget")) customElements.define("inquiry-widget", InquiryWidget);
})();
