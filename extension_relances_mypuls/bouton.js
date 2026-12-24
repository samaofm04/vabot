// Le bouton sur « Mass DM ». Rien ne part sans « Oui, programmer ».
// Un message à la fois : réservé sur youl4b, créé dans MyPuls, programmé, noté.
(function () {
  const PAGE = (location.pathname.match(/^\/c\/([^/]+)\//) || [])[1];
  let S = null, D = null, G = { limiter: [], exclure: [] }, marche = false, stop = false, fans = null, tour = 0;
  window.addEventListener("yl-studio", (e) => { try { S = JSON.parse(e.detail); } catch (x) { S = null; } });
  const studio = () => { window.dispatchEvent(new CustomEvent("yl-studio?")); return S; };
  // MyPuls ne garde ses adresses que pour le compte ouvert : jamais ailleurs
  const sure = (u) => { const x = new URL(String(u), location.origin); return x.origin === location.origin && x.pathname.startsWith("/c/" + PAGE + "/message/") ? x.href : null; };
  const pause = (ms) => new Promise((r) => setTimeout(r, ms));
  const s = (n, mot) => n.toLocaleString("fr-FR") + " " + mot + (n > 1 ? "s" : "");

  const hote = document.createElement("div");
  hote.style.cssText = "position:fixed;right:18px;bottom:18px;z-index:1040";
  const o = hote.attachShadow({ mode: "closed" });
  o.innerHTML = `<style>
    *{box-sizing:border-box}:host{color-scheme:dark}.t{font:14px/1.45 Inter,-apple-system,sans-serif;color:#eee;display:grid;gap:10px;justify-items:end}
    [hidden]{display:none!important}.c{background:#242424;border:1px solid #444;border-radius:18px;padding:16px 18px;width:min(380px,calc(100vw - 36px));max-height:min(620px,calc(100vh - 110px));overflow:auto;box-shadow:0 18px 60px rgba(0,0,0,.45)}
    h3{margin:0 0 4px;font-size:16px}p{margin:0 0 10px;color:#a6a6aa}p.f{color:#eee;font-weight:600}p.e{color:#ff9d94}p:empty{display:none}
    details{border-top:1px solid #3a3a3a;padding:8px 0}summary{cursor:pointer;font-weight:600;min-height:32px;display:flex;align-items:center;justify-content:space-between;gap:8px}summary small{color:#a6a6aa;font-weight:500}
    label{display:flex;gap:10px;align-items:center;min-height:36px;cursor:pointer}input{width:19px;height:19px;accent-color:#1677ff;flex:none}label span{overflow-wrap:anywhere;min-width:0}
    ul{margin:4px 0 0;padding:0;list-style:none}li{padding:6px 0;border-top:1px solid #333;overflow-wrap:anywhere}li small{display:block;color:#a6a6aa}
    button{font:inherit;font-weight:600;color:#fff;border:0;border-radius:999px;min-height:44px;padding:0 20px;cursor:pointer;background:linear-gradient(115deg,#176bef,#6442c9)}button.g{background:#3a3a3d}button:disabled{opacity:.5;cursor:default}
    .b{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}.b button{flex:1 1 auto}</style>
    <div class="t"><div class="c" role="dialog" aria-label="Programmer mes relances" hidden></div><button id="o">Programmer mes relances</button></div>`;
  const c = o.querySelector(".c"), bo = o.querySelector("#o");
  const el = (t, k, x) => { const e = document.createElement(t); if (k) e.className = k; if (x != null) e.textContent = x; return e; };
  const bouton = (t, f, k) => { const b = el("button", k, t); b.onclick = f; return b; };

  async function site(quoi, corps) {
    try { return (await chrome.runtime.sendMessage({ type: "relances", quoi, corps: { page: PAGE, ...corps } })) || { erreur: "Pas de réponse. Réessaie." }; }
    catch (e) { return { erreur: "Recharge cette page MyPuls, puis reclique." }; }
  }
  // youl4b coupe une minute à chaque mise en ligne : ce qui est fait doit être noté
  async function noter(quoi, corps) {
    for (let n = 0; ; n++) { const r = await site(quoi, corps); if (!r.attendre || n >= 11) return r; await pause(8000); }
  }

  const demande = (mid) => ({ message_id: mid, audiences: ["active", "inactive"], ai: false, ai_include_unprofiled: false, interested_paid_only: false,
    group_ids: G.limiter.slice(), excluded_group_ids: G.exclure.slice(), new_subs_hours: 0, recent_chat_hours: 0, min_spent: "", max_spent: "",
    pricing: "fixed", price_min: "", price_max: "" });
  // {ok, j} si MyPuls a répondu ; {coupe} si on ne sait pas ce qu'il a fait
  // 429 = trop vite, rien n'a été pris : on attend et on renvoie
  async function mypuls(url, o) {
    for (let n = 0; ; n++) { const r = await un_essai(url, o); if (!r.limite || n >= 3) return r; await pause(20000); }
  }
  async function un_essai(url, o) {
    const a = new AbortController(), t = setTimeout(() => a.abort(), 60000);
    try {
      const r = await fetch(url, { method: "POST", credentials: "same-origin", redirect: "manual", signal: a.signal, ...o });
      const j = await r.json().catch(() => null);
      if (r.type === "opaqueredirect") return { ok: false, erreur: "MyPuls demande de te reconnecter." };
      if (r.ok && j && !j.error) return { ok: true, j };
      // 5xx, ou une réponse illisible : il a pu le prendre quand même
      if (r.status >= 500 || r.ok && !j) return { coupe: true, erreur: "MyPuls a mal répondu (" + r.status + ")." };
      return { ok: false, limite: r.status === 429, erreur: String(j && j.error || "MyPuls a refusé (" + r.status + ").").slice(0, 200) };
    } catch (e) { return { coupe: true, erreur: "MyPuls n’a pas répondu." }; } finally { clearTimeout(t); }
  }
  const envoyer = (url, corps) => mypuls(url, { headers: { "Content-Type": "application/json", Accept: "application/json", "X-Requested-With": "XMLHttpRequest", "X-CSRF-Token": S.jeton }, body: JSON.stringify(corps) });

  async function compter() {
    const n = ++tour; fans = null; montrer();
    const r = await envoyer(sure(S.compter), demande(0));
    if (n !== tour) return;
    fans = r.ok && Number.isInteger(r.j.count) ? { n: r.j.count } : { erreur: "Nombre de fans illisible. " + (r.erreur || "") };
    montrer();
  }

  let garde, enreg = Promise.resolve();
  function groupes(titre, cle, autre) {
    const d = el("details"), m = el("summary", "", titre), n = el("small");
    const dit = () => { n.textContent = G[cle].length ? s(G[cle].length, "groupe") : "aucun"; };
    dit(); m.append(n); d.append(m); d.open = ouverts.has(cle); d.ontoggle = () => { d.open ? ouverts.add(cle) : ouverts.delete(cle); };
    if (!S.groupes.length) d.append(el("p", "", "Ce compte n’a pas de groupe dans MyPuls."));
    for (const g of S.groupes) {
      const l = el("label"), i = el("input"); i.type = "checkbox"; i.checked = G[cle].includes(g.id);
      i.onchange = () => {
        G[cle] = i.checked ? G[cle].concat(g.id) : G[cle].filter((x) => x !== g.id);
        if (i.checked) G[autre] = G[autre].filter((x) => x !== g.id);
        tour++; fans = null; montrer(); clearTimeout(garde);
        garde = setTimeout(() => { enreg = site("groupes", G).then((r) => { if (r.erreur) erreur = "Groupes pas retenus : " + r.erreur; }); compter(); }, 500);
      };
      l.append(i, el("span", "", g.name || "Groupe " + g.id)); d.append(l);
    }
    return d;
  }

  const ouverts = new Set();
  let erreur = "", confirmer = 0;
  function montrer() {
    if (marche) return;
    c.replaceChildren(el("h3", "", "Relances" + (D ? " · " + D.nom : "")));
    if (erreur) c.append(el("p", "e", erreur));
    if (!D) return;
    const M = D.messages, cotes = Object.entries(D.cotes).map(([k, n]) => n + " " + k).join(", ");
    if (!M.length) {
      c.append(el("p", "f", D.programmes ? s(D.programmes, "message") + " déjà programmé" + (D.programmes > 1 ? "s" : "") + "." : "Aucun message validé."), el("p", "", (D.programmes ? "" : "Valide d’abord la semaine dans Push Planning. ") + (cotes ? "De côté : " + cotes + "." : "")));
      if (D.incertains) c.append(el("p", "e", s(D.incertains, "message") + " à vérifier dans Push Planning."));
      return;
    }
    if (confirmer) {
      const L = M.slice(0, confirmer);
      c.append(el("p", "f", s(L.length, "message") + (L.length > 1 ? " à " : " à ") + s(fans.n, "fan") + (L.length > 1 ? " chacun" : "") + "."),
        el("p", "", L.length > 1 ? "Ils partiront tout seuls, du « " + L[0].titre + " » au « " + L[L.length - 1].titre + " »." : "« " + L[0].texte + " » partira tout seul : " + L[0].titre + "."));
      const b = el("div", "b"); b.append(bouton("Retour", () => { confirmer = 0; montrer(); }, "g"), bouton("Oui, programmer", () => programmer(L))); c.append(b); return;
    }
    c.append(el("p", "f", s(M.length, "message") + " validé" + (M.length > 1 ? "s" : "")),
      el("p", fans && fans.erreur ? "e" : "", "Abonnés et anciens abonnés" + (fans ? fans.erreur ? ". " + fans.erreur : " : " + s(fans.n, "fan") : " : je compte…")));
    if (cotes) c.append(el("p", "", "De côté : " + cotes + "."));
    if (D.incertains) c.append(el("p", "e", s(D.incertains, "message") + " à vérifier dans Push Planning."));
    c.append(groupes("Limiter à des groupes", "limiter", "exclure"), groupes("Exclure des groupes", "exclure", "limiter"));
    const d = el("details"), u = el("ul"); d.append(el("summary", "", "Voir les messages"), u); d.open = ouverts.has("m"); d.ontoggle = () => { d.open ? ouverts.add("m") : ouverts.delete("m"); };
    for (const x of M) { const l = el("li", "", x.texte); l.prepend(el("small", "", x.titre)); u.append(l); } c.append(d);
    const b = el("div", "b"), pret = !!(fans && fans.n);
    const a = bouton("Essayer avec 1", () => { confirmer = 1; montrer(); }, "g"), t = bouton("Programmer " + (M.length > 1 ? "les " + M.length : "le message"), () => { confirmer = M.length; montrer(); });
    a.disabled = t.disabled = !pret; if (M.length > 1) b.append(a); b.append(t); c.append(b);
  }

  async function un(x) {
    const p = await site("prendre", { id: x.id });
    if (p.erreur) return { saute: p.erreur, arret: p.attendre };
    let mid = p.mid;
    if (!mid) {
      const f = new FormData();
      f.set("type", "groupe"); f.set("title", p.titre); f.set("content", p.texte); f.set("price", "");
      const r = await mypuls(sure("/c/" + PAGE + "/message/create"), { headers: { "X-Requested-With": "XMLHttpRequest", Accept: "application/json" }, body: f });
      mid = r.ok ? Number(r.j.id) : 0;
      // créé ou pas, un modèle seul n'envoie rien : on peut toujours reprendre
      if (!mid) { await noter("rate", { id: x.id }); return { rate: r.erreur || "MyPuls n’a pas créé le message.", arret: true }; }
      await pause(700);
    }
    const r = await envoyer(sure(S.envoyer), { ...demande(mid), schedule_at: p.ts });
    if (r.ok) { const n = await noter("fait", { id: x.id, mid }); return n.erreur ? { doute: "Programmé, mais pas noté sur youl4b. " + n.erreur, arret: true } : { fait: 1 }; }
    if (r.coupe) return { doute: r.erreur, arret: true };
    await noter("rate", { id: x.id, mid });
    return { rate: r.erreur, arret: true };
  }

  async function programmer(L) {
    if (marche) return; marche = true; stop = false; confirmer = 0; bo.disabled = true;
    await enreg;
    let faits = 0, fin = "";
    const sautes = [];
    for (const x of L) {
      if (stop) { fin = "Arrêté."; break; }
      const b = bouton("Arrêter", () => { stop = true; b.disabled = true; }, "g");
      c.replaceChildren(el("h3", "", "Relances · " + D.nom), el("p", "f", (faits + 1) + " sur " + L.length + "…"), el("p", "", x.titre), el("p", "", "Laisse cette page ouverte."), b);
      const r = await un(x);
      if (r.fait) faits++;
      else if (r.saute) sautes.push(x.titre + " : " + r.saute);
      if (r.arret) { fin = r.doute ? "Je m’arrête : « " + x.titre + " » est à vérifier. " + r.doute : "Je m’arrête : " + (r.rate || r.saute); break; }
      await pause(1500);   // MyPuls répond 429 si on va trop vite
    }
    marche = false; bo.disabled = false;
    erreur = [fin, ...sautes].filter(Boolean).join(" ");
    const r = await site("lire", { noms: S.groupes }); if (!r.erreur) D = r; else D = null, erreur += " " + r.erreur;
    montrer();
    c.querySelector("h3").after(el("p", "f", s(faits, "message") + " programmé" + (faits > 1 ? "s" : "") + " dans MyPuls." + (faits ? " Recharge la page pour les voir." : "")));
  }
  window.addEventListener("beforeunload", (e) => { if (marche) e.preventDefault(); });

  bo.onclick = async () => {
    if (!c.hidden) { c.hidden = true; bo.textContent = "Programmer mes relances"; return; }
    c.hidden = false; bo.textContent = "Fermer"; erreur = ""; confirmer = 0; D = null; montrer();
    studio();
    if (!S || !sure(S.compter) || !sure(S.envoyer)) erreur = "MyPuls a changé sa page. Dis-le-moi, je corrige.";
    else if (S.plateforme !== "mym" || !S.dates) erreur = "Seulement sur MYM : sur OnlyFans, MyPuls enverrait tout de suite.";
    else if (!["active", "inactive"].every((a) => S.audiences.includes(a))) erreur = "Abonnés et anciens abonnés ne sont pas tous les deux proposés ici.";
    if (erreur) return montrer();
    bo.disabled = true; const r = await site("lire", { noms: S.groupes }); bo.disabled = false;
    if (r.erreur) { erreur = r.erreur; return montrer(); }
    const la = new Set(S.groupes.map((g) => g.id)), garder = (L) => (L || []).filter((i) => la.has(i));
    // un groupe supprimé dans MyPuls : si on s'y limitait, tout le monde recevrait
    if ((r.groupes.limiter || []).length !== garder(r.groupes.limiter).length) erreur = "Un groupe choisi n’existe plus dans MyPuls. Vérifie « Limiter ».";
    D = r; G = { limiter: garder(r.groupes.limiter), exclure: garder(r.groupes.exclure) };
    if (D.messages.length) compter(); else montrer();
  };
  document.documentElement.append(hote);
})();
