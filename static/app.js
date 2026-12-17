// Oefentoets: startscherm, toets en uitslag. De toets in uitvoering staat in localStorage,
// zodat een herlaad van de pagina niets kwijtmaakt. Opslaan als notitie doet de server.
const KEY = "oefentoets-lopend";
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const fmt = s => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
let T = null;       // lopende toets: {vragen, ans, cur, gestart, klaar}
let subjects = [];

const save = () => { try { T ? localStorage.setItem(KEY, JSON.stringify(T)) : localStorage.removeItem(KEY); } catch (e) {} };
const api = async (path, body) => {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
  const data = await r.json();
  if (!r.ok) throw new Error(data.fout || "Er ging iets mis");
  return data;
};
function show(view) { for (const v of ["start", "toets", "uitslag"]) $(v).hidden = v !== view; $("score").hidden = view !== "toets"; }

async function showStart() {
  T = null; save(); show("start");
  const data = await api("/api/vakken");
  subjects = data.vakken;
  const pool = subjects.reduce((n, s) => n + s.pool, 0);
  $("sub").textContent = `${subjects.length} vakken · ${pool} vragen in de pool`;
  $("vakken").innerHTML = subjects.map(s =>
    `<div class="opt vak"><label for="aantal-${s.code}"><strong>${esc(s.naam)}</strong>
     <small>pool van ${s.pool} · ${s.nieuw} nog niet gehad · standaard ${s.aantal}</small></label>
     <input type="number" id="aantal-${s.code}" data-code="${s.code}" min="0" max="${s.pool}" step="1" value="${s.aantal}" inputmode="numeric"></div>`).join("");
  updateTotal();
  $("vaultmelding").className = data.vault_ok ? "note" : "note err";
  $("vaultmelding").textContent = data.vault_ok ? `Resultaten komen in ${data.resultaten}` : "De vault is niet gevonden. Controleer het pad in config.json.";
}

// Lees per vak het gekozen aantal; alles buiten 0..pool wordt teruggezet binnen die grenzen.
function chosenCounts() {
  const counts = {};
  for (const input of document.querySelectorAll("#vakken input")) {
    const n = Math.max(0, Math.min(+input.max, Math.floor(+input.value || 0)));
    if (n > 0) counts[input.dataset.code] = n;
  }
  return counts;
}
function updateTotal() {
  const total = Object.values(chosenCounts()).reduce((a, b) => a + b, 0);
  $("begin").textContent = total ? `Toets starten (${total} vragen)` : "Toets starten";
  $("begin").disabled = !total;
}
$("vakken").addEventListener("input", updateTotal);
$("begin").addEventListener("click", async () => {
  const counts = chosenCounts();
  if (!Object.keys(counts).length) return;
  const data = await api("/api/toets", { aantallen: counts });
  T = { vragen: data.vragen, ans: {}, cur: 0, gestart: Date.now(), klaar: false };
  $("stop").dataset.direct = "";
  render();
});

function renderTop() {
  const n = T.vragen.length, done = T.vragen.filter(q => T.ans[q.id] !== undefined), good = done.filter(q => T.ans[q.id] === q.juist);
  $("sub").textContent = [...new Set(T.vragen.map(q => q.vaknaam))].join(" · ") + ` — ${n} vragen`;
  $("goed").textContent = good.length; $("gedaan").textContent = done.length;
  $("pct").textContent = done.length ? `${Math.round(100 * good.length / done.length)}% goed · ${n - done.length} te gaan` : "nog niets beantwoord";
  $("barG").style.width = (100 * good.length / n) + "%";
  $("barB").style.width = (100 * (done.length - good.length) / n) + "%";
  $("grid").innerHTML = T.vragen.map((q, i) => {
    const a = T.ans[q.id], c = ["dot"];
    if (a !== undefined) c.push(a === q.juist ? "good" : "bad");
    if (i === T.cur) c.push("cur");
    return `<button class="${c.join(" ")}" data-i="${i}" aria-label="Vraag ${i + 1}">${i + 1}</button>`;
  }).join("");
  $("klaar").hidden = T.klaar; $("stop").textContent = T.klaar ? "Terug naar de uitslag" : "Toets weggooien";
}

function renderCard() {
  const q = T.vragen[T.cur], a = T.ans[q.id], locked = a !== undefined || T.klaar;
  let h = `<div class="eyebrow">${esc(q.vaknaam)} · vraag ${T.cur + 1} van ${T.vragen.length}</div><h2 class="q">${fmt(q.vraag)}</h2>`;
  if (q.beeld) h += `<figure><img src="${q.beeld}" alt="Figuur bij de vraag"></figure>`;
  if (q.code) h += `<pre>${esc(q.code)}</pre>`;
  h += `<div class="opts">` + q.opties.map((o, k) => {
    let c = "opt"; if (locked) { if (k === q.juist) c += " good"; else if (k === a) c += " bad"; }
    return `<button class="${c}" data-k="${k}" ${locked ? "disabled" : ""}><span class="l">${"ABCD"[k]}</span><span>${fmt(o)}</span></button>`;
  }).join("") + `</div>`;
  if (locked) {
    const ok = a === q.juist, verdict = a === undefined ? "Niet beantwoord" : ok ? "Goed" : "Fout";
    h += `<div class="fb"><strong class="v ${ok ? "good" : "bad"}">${verdict}${ok ? "" : " — het juiste antwoord is " + "ABCD"[q.juist]}</strong>
      <p>${fmt(q.uitleg)}</p><p class="bron">${esc(q.bron)} · kennisnotitie: ${q.kennis.map(esc).join(" · ")}</p></div>`;
  }
  h += `<div class="nav"><button class="btn" id="prev" ${T.cur === 0 ? "disabled" : ""}>← Vorige</button>
    <button class="btn pri" id="next" ${T.cur >= T.vragen.length - 1 ? "disabled" : ""}>Volgende →</button></div>`;
  $("card").innerHTML = h;
}
function render() { show("toets"); renderTop(); renderCard(); save(); }
function step(d) { const t = T.cur + d; if (t >= 0 && t < T.vragen.length) { T.cur = t; render(); } }
function answer(k) { const q = T.vragen[T.cur]; if (T.klaar || T.ans[q.id] !== undefined) return; T.ans[q.id] = k; render(); }

$("card").addEventListener("click", e => {
  const o = e.target.closest("button.opt"); if (o) return answer(+o.dataset.k);
  if (e.target.id === "prev") step(-1); if (e.target.id === "next") step(1);
});
$("grid").addEventListener("click", e => { const b = e.target.closest(".dot"); if (b) { T.cur = +b.dataset.i; render(); } });
document.addEventListener("keydown", e => {
  if (!T || $("toets").hidden || e.metaKey || e.ctrlKey || e.altKey) return;
  const k = e.key.toLowerCase();
  if (k === "arrowright") step(1); else if (k === "arrowleft") step(-1);
  else if (k.length === 1 && "abcd".includes(k)) answer("abcd".indexOf(k));
});

// Een knop die een tweede klik vraagt voordat hij iets onomkeerbaars doet.
function confirmClick(button, question, action) {
  let armed = 0; const label = button.textContent;
  button.addEventListener("click", () => {
    if (button.dataset.direct === "1") return action();
    if (!armed) { button.dataset.label = button.textContent; button.textContent = question();
      armed = setTimeout(() => { armed = 0; button.textContent = button.dataset.label || label; }, 4000); return; }
    clearTimeout(armed); armed = 0; button.textContent = button.dataset.label || label; action();
  });
}
confirmClick($("stop"), () => "Zeker weten? Klik nog een keer", () => { if (T.klaar) return showResult(T.uitslag); showStart(); });
confirmClick($("klaar"), () => {
  const open = T.vragen.filter(q => T.ans[q.id] === undefined).length;
  return open ? `Nog ${open} open — klik nog een keer om toch af te ronden` : "Klik nog een keer om op te slaan";
}, finish);

async function finish() {
  $("melding").textContent = "Opslaan…"; $("melding").className = "note";
  try {
    const uitslag = await api("/api/resultaat", {
      minuten: Math.round((Date.now() - T.gestart) / 60000),
      antwoorden: T.vragen.map(q => ({ id: q.id, gekozen: T.ans[q.id] === undefined ? null : q.opties[T.ans[q.id]] })),
    });
    T.klaar = true; T.uitslag = uitslag; save(); $("melding").textContent = ""; showResult(uitslag);
  } catch (err) { $("melding").textContent = "Opslaan mislukt: " + err.message; $("melding").className = "note err"; }
}

function showResult(u) {
  show("uitslag"); $("sub").textContent = "Uitslag";
  const pct = Math.round(100 * u.goed / u.totaal);
  let h = `<div class="eyebrow">Opgeslagen als notitie</div><div class="big">${u.goed} / ${u.totaal} <span style="font-weight:400;color:var(--muted)">(${pct}%)</span></div>
    <p class="note">Notitie: <a href="${u.url}">${esc(u.notitie)}</a> · <a href="${u.overzicht_url}">Aandachtspunten over alle toetsen</a></p>
    <h3>Score per vak</h3><div class="tablewrap"><table><tr><th>Vak</th><th class="n">Goed</th><th class="n">Vragen</th><th class="n">%</th></tr>` +
    u.per_vak.map(v => `<tr><td>${esc(v.naam)}</td><td class="n">${v.goed}</td><td class="n">${v.totaal}</td><td class="n">${Math.round(100 * v.goed / v.totaal)}%</td></tr>`).join("") + `</table></div>`;
  h += `<h3>Meer aandacht nodig</h3>`;
  h += u.aandacht.length ? `<div class="tablewrap"><table><tr><th>Kennisnotitie</th><th class="n">Fout</th><th class="n">Gevraagd</th></tr>` +
    u.aandacht.map(a => `<tr><td>${a.url ? `<a href="${a.url}">${esc(a.notitie)}</a>` : esc(a.notitie)}</td><td class="n">${a.fout}</td><td class="n">${a.gevraagd}</td></tr>`).join("") + `</table></div>`
    : `<p class="note">Geen fouten in deze toets.</p>`;
  h += `<div class="tools"><button class="btn" id="nakijken">Vragen nakijken</button><button class="btn pri" id="nieuw">Nieuwe toets</button></div>`;
  $("uitslag").innerHTML = h;
}
$("uitslag").addEventListener("click", e => {
  if (e.target.id === "nieuw") showStart();
  if (e.target.id === "nakijken") { const firstWrong = T.vragen.findIndex(q => T.ans[q.id] !== q.juist); T.cur = Math.max(0, firstWrong); $("stop").dataset.direct = "1"; render(); }
});

(async function boot() {
  try { T = JSON.parse(localStorage.getItem(KEY)); } catch (e) { T = null; }
  if (T && T.vragen && T.vragen.length) { $("stop").dataset.direct = T.klaar ? "1" : ""; T.klaar ? showResult(T.uitslag) : render(); }
  else showStart().catch(err => { $("sub").textContent = "Kan de server niet bereiken: " + err.message; });
})();
