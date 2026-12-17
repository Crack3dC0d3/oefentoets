// Oefentoets (HBO-i): startscherm met profiel per beroepstaak, toets en uitslag.
// De toets in uitvoering staat in localStorage, zodat een herlaad van de pagina niets
// kwijtmaakt. Opslaan als notitie doet de server.
const KEY = "oefentoets-hboi-lopend";
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const fmt = s => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
const pct = (part, whole) => whole ? Math.round(100 * part / whole) : 0;
let T = null;        // lopende toets: {vragen, ans, cur, gestart, klaar}
let S = null;        // startscherm: antwoord van /api/vakken
let acts = new Set(); // gekozen activiteiten

const save = () => { try { T ? localStorage.setItem(KEY, JSON.stringify(T)) : localStorage.removeItem(KEY); } catch (e) {} };
const api = async (path, body) => {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
  const data = await r.json();
  if (!r.ok) throw new Error(data.fout || "Er ging iets mis");
  return data;
};
function show(view) { for (const v of ["start", "toets", "uitslag"]) $(v).hidden = v !== view; $("score").hidden = view !== "toets"; }

// Kleur van een cel: rood onder de voldoende-grens, oranje daarboven, groen vanaf 'goed'.
// Bij te weinig vragen krijgt de cel een stippelrand: het percentage is dan nog toeval.
function tone(part, whole, g) {
  if (!whole) return "";
  const p = pct(part, whole);
  return (p < g.voldoende ? "bad" : p < g.goed ? "mid" : "good") + (whole < g.minimum ? " dun" : "");
}

// Bouw de tabel laag x activiteit; `cell(code, activiteit)` levert de HTML van één cel.
function matrixTable(rows, activities, emptyRows, cell) {
  let h = `<table class="matrix"><thead><tr><th>Architectuurlaag</th>${activities.map(a => `<th>${esc(a)}</th>`).join("")}</tr></thead><tbody>`;
  for (const row of rows) h += `<tr><td>${esc(row.naam)}</td>${activities.map(a => `<td>${cell(row.code, a)}</td>`).join("")}</tr>`;
  for (const name of emptyRows) h += `<tr class="geen"><td>${esc(name)}</td>${activities.map(() => `<td><div class="cel leeg"><small>geen vragen</small></div></td>`).join("")}</tr>`;
  return h + `</tbody></table>`;
}

function legend(g, partLabel) {
  return `<span><i class="good"></i>${g.goed}% of meer</span><span><i class="mid"></i>${g.voldoende}–${g.goed - 1}%</span>
    <span><i class="bad"></i>onder ${g.voldoende}%</span><span><i class="dun"></i>minder dan ${g.minimum} vragen: zegt nog weinig</span><span>${partLabel}</span>`;
}

function renderProfile() {
  const sel = acts.size === 1 ? [...acts][0] : null;
  $("profiel").innerHTML = matrixTable(S.vakken, S.activiteiten, S.lege_lagen, (code, a) => {
    const c = S.matrix[code][a], tip = esc((S.taken[code] || {})[a] || "");
    if (!c.pool) return `<div class="cel leeg" title="${tip}"><small>geen vragen</small></div>`;
    const picked = sel === a && +$("aantal-" + code).value > 0 ? " sel" : "";
    const body = c.gezien ? `<b>${pct(c.beheerst, c.gezien)}%</b><small>${c.beheerst}/${c.gezien} · pool ${c.pool}</small>`
      : `<b>nieuw</b><small>pool ${c.pool}</small>`;
    return `<button class="cel ${tone(c.beheerst, c.gezien, S.grenzen)}${picked}" data-code="${code}" data-act="${esc(a)}" title="${tip}"
      aria-label="${esc(code)} ${esc(a)}: oefen deze beroepstaak">${body}</button>`;
  });
  $("legenda").innerHTML = legend(S.grenzen, "per cel: laatste keer goed / gezien");
}

function renderSchool() {
  const rows = S.vakken.filter(s => S.school[s.code]);
  $("schoolblok").hidden = !rows.length;
  $("school").innerHTML = matrixTable(rows, S.activiteiten, [], (code, a) => {
    const c = S.school[code][a];
    if (!c || !c.totaal) return `<div class="cel leeg"><small>niet gevraagd</small></div>`;
    return `<div class="cel ${tone(c.goed, c.totaal, S.grenzen)}"><b>${pct(c.goed, c.totaal)}%</b><small>${c.goed}/${c.totaal}</small></div>`;
  });
}

function renderWeak() {
  $("zwakblok").hidden = !S.zwak.length;
  $("zwak").innerHTML = S.zwak.map(z => `<li><div><strong>${esc(z.laag)} · ${esc(z.activiteit)}</strong><small>${esc(z.taak)}</small></div>
    <span class="cijfer ${tone(z.goed, z.totaal, S.grenzen).split(" ")[0]}">${z.percentage}% <small>${z.goed}/${z.totaal}</small></span>
    <button class="btn" data-code="${z.vak}" data-act="${esc(z.activiteit)}">Oefen</button></li>`).join("");
}

// Hoeveel vragen een laag heeft binnen de gekozen activiteiten.
const available = code => S.activiteiten.filter(a => acts.has(a)).reduce((n, a) => n + S.matrix[code][a].pool, 0);

function renderChips() {
  $("chips").innerHTML = S.activiteiten.map(a => `<button class="chip" data-act="${esc(a)}" aria-pressed="${acts.has(a)}">${esc(a)}</button>`).join("");
}
function refreshInputs() {
  const all = acts.size === S.activiteiten.length;
  for (const s of S.vakken) {
    const input = $("aantal-" + s.code), n = available(s.code);
    input.max = n; if (+input.value > n) input.value = n;
    $("info-" + s.code).textContent = all ? `pool van ${s.pool} · ${s.nieuw} nog niet gehad · standaard ${s.aantal}` : `${n} van ${s.pool} vragen binnen deze activiteiten`;
  }
  renderChips(); renderProfile(); updateTotal();
}
function resetChoice() {
  acts = new Set(S.activiteiten);
  for (const s of S.vakken) $("aantal-" + s.code).value = s.aantal;
  document.querySelector('input[name="verdeling"][value="pool"]').checked = true;
  refreshInputs();
}
// Zet de keuze op één beroepstaak: die laag, die activiteit.
function focusCell(code, activity) {
  acts = new Set([activity]);
  for (const s of S.vakken) $("aantal-" + s.code).value = s.code === code ? Math.min(s.aantal, S.matrix[code][activity].pool) : 0;
  refreshInputs();
  $("begin").scrollIntoView({ behavior: "smooth", block: "center" });
}

async function showStart() {
  T = null; save(); show("start");
  S = await api("/api/vakken");
  const pool = S.vakken.reduce((n, s) => n + s.pool, 0);
  $("sub").textContent = `${S.vakken.length} architectuurlagen · ${S.activiteiten.length} activiteiten · ${pool} vragen in de pool`;
  $("vakken").innerHTML = S.vakken.map(s =>
    `<div class="opt vak"><label for="aantal-${s.code}"><strong>${esc(s.naam)}</strong><small id="info-${s.code}"></small></label>
     <input type="number" id="aantal-${s.code}" data-code="${s.code}" min="0" max="${s.pool}" step="1" value="${s.aantal}" inputmode="numeric"></div>`).join("");
  document.querySelector('input[name="verdeling"][value="school"]').closest("label").hidden = !Object.keys(S.school).length;
  renderSchool(); renderWeak(); resetChoice();
  $("vaultmelding").className = S.vault_ok ? "note" : "note err";
  $("vaultmelding").textContent = S.vault_ok ? `Resultaten komen in ${S.resultaten}` : "De vault is niet gevonden. Controleer het pad in config.json.";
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
$("vakken").addEventListener("input", () => { updateTotal(); renderProfile(); });
$("chips").addEventListener("click", e => {
  const chip = e.target.closest(".chip"); if (!chip) return;
  const a = chip.dataset.act;
  acts.has(a) ? acts.delete(a) : acts.add(a);
  if (!acts.size) acts = new Set(S.activiteiten);  // niets gekozen betekent alles
  refreshInputs();
});
$("alles").addEventListener("click", resetChoice);
for (const id of ["profiel", "zwak"]) $(id).addEventListener("click", e => {
  const b = e.target.closest("button[data-act]"); if (b) focusCell(b.dataset.code, b.dataset.act);
});
$("begin").addEventListener("click", async () => {
  const counts = chosenCounts();
  if (!Object.keys(counts).length) return;
  try {
    const data = await api("/api/toets", { aantallen: counts, activiteiten: [...acts], verdeling: document.querySelector('input[name="verdeling"]:checked').value });
    T = { vragen: data.vragen, ans: {}, cur: 0, gestart: Date.now(), klaar: false };
    $("stop").dataset.direct = "";
    render();
  } catch (err) { $("vaultmelding").textContent = err.message; $("vaultmelding").className = "note err"; }
});

function renderTop() {
  const n = T.vragen.length, done = T.vragen.filter(q => T.ans[q.id] !== undefined), good = done.filter(q => T.ans[q.id] === q.juist);
  $("sub").textContent = [...new Set(T.vragen.map(q => q.vaknaam))].join(" · ") + ` — ${n} vragen`;
  $("goed").textContent = good.length; $("gedaan").textContent = done.length;
  $("pct").textContent = done.length ? `${pct(good.length, done.length)}% goed · ${n - done.length} te gaan` : "nog niets beantwoord";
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
  if (locked) {  // de activiteit staat pas bij de feedback: vooraf zou ze een hint zijn
    const ok = a === q.juist, verdict = a === undefined ? "Niet beantwoord" : ok ? "Goed" : "Fout";
    h += `<div class="fb"><strong class="v ${ok ? "good" : "bad"}">${verdict}${ok ? "" : " — het juiste antwoord is " + "ABCD"[q.juist]}</strong>
      <p>${fmt(q.uitleg)}</p><p class="bron">Beroepstaak: ${esc(q.vaknaam)} · ${esc(q.activiteit)}</p>
      <p class="bron">${esc(q.bron)} · kennisnotitie: ${q.kennis.map(esc).join(" · ")}</p></div>`;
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
  let h = `<div class="eyebrow">Opgeslagen als notitie</div><div class="big">${u.goed} / ${u.totaal} <span style="font-weight:400;color:var(--muted)">(${pct(u.goed, u.totaal)}%)</span></div>
    <p class="note">${u.klas ? `Opgeslagen als <strong>${esc(u.notitie)}.md</strong> in ${esc(u.map)}. Daar staan ook Beroepstakenprofiel.md en Aandachtspunten.md.`
      : `Notitie: <a href="${u.url}">${esc(u.notitie)}</a> · <a href="${u.profiel_url}">Beroepstakenprofiel</a> · <a href="${u.overzicht_url}">Aandachtspunten</a>`}</p>
    <h3>Score per beroepstaak</h3><div class="tablewrap">` +
    matrixTable(u.vakken, u.activiteiten, [], (code, a) => {
      const c = (u.matrix[code] || {})[a], tip = esc((u.taken[code] || {})[a] || "");
      if (!c) return `<div class="cel leeg" title="${tip}"><small>niet gevraagd</small></div>`;
      return `<div class="cel ${tone(c.goed, c.totaal, u.grenzen)}" title="${tip}"><b>${c.goed}/${c.totaal}</b><small>${pct(c.goed, c.totaal)}%</small></div>`;
    }) + `</div><p class="legenda">${legend(u.grenzen, "per cel: goed / gevraagd in deze toets")}</p>`;
  h += `<h3>Waar ging je de fout in?</h3>`;
  h += u.zwak.length ? `<ul class="zwak">` + u.zwak.map(z => `<li><div><strong>${esc(z.laag)} · ${esc(z.activiteit)}</strong><small>${esc(z.taak)}</small></div>
      <span class="cijfer ${tone(z.goed, z.totaal, u.grenzen).split(" ")[0]}">${z.totaal - z.goed} fout <small>van ${z.totaal}</small></span></li>`).join("") + `</ul>`
    : `<p class="note">Geen fouten in deze toets.</p>`;
  h += `<h3>Score per architectuurlaag</h3><div class="tablewrap"><table><tr><th>Laag</th><th class="n">Goed</th><th class="n">Vragen</th><th class="n">%</th></tr>` +
    u.per_vak.map(v => `<tr><td>${esc(v.naam)}</td><td class="n">${v.goed}</td><td class="n">${v.totaal}</td><td class="n">${pct(v.goed, v.totaal)}%</td></tr>`).join("") + `</table></div>`;
  h += `<h3>${u.klas ? "Onderwerpen om terug te lezen" : "Kennisnotities om terug te lezen"}</h3>`;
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
