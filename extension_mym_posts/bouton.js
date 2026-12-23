// Le bouton sur MYM. Rien ne part sans un clic, et rien n'est modifié sur
// MYM : on descend dans le fil, on déplie les textes coupés, on lit.
(function () {
  const L = globalThis.LectureMym;
  const MIN = 30;        // « plus de 30 likes »
  const BUT = 60;        // posts gardés avant de s'arrêter
  const DUREE = 90000;   // au plus 90 s
  let marche = false, stop = false;

  const hote = document.createElement("div");
  hote.style.cssText = "position:fixed;right:18px;bottom:18px;z-index:2147483000";
  const o = hote.attachShadow({ mode: "closed" });
  o.innerHTML = `<style>
    *{box-sizing:border-box}div{font:14px/1.45 Inter,-apple-system,sans-serif;color:#eee;display:grid;gap:8px;justify-items:end}
    p{margin:0;background:#252525;border:1px solid #373a3f;border-radius:12px;padding:10px 14px;max-width:280px}p:empty{display:none}p.err{color:#ff9d94}
    a{color:#6aa5ff;font-weight:600}
    button{font:inherit;font-weight:600;color:#fff;border:0;border-radius:999px;min-height:44px;padding:0 20px;cursor:pointer;background:linear-gradient(115deg,#176bef,#6442c9)}
    </style><div><p role="status"></p><button>Prendre les posts +30 likes</button></div>`;
  const p = o.querySelector("p"), b = o.querySelector("button");
  const pause = (ms) => new Promise((r) => setTimeout(r, ms));
  function dire(t, err, lien) {
    p.textContent = t;
    p.className = err ? "err" : "";
    if (lien) {
      const a = document.createElement("a");
      a.href = "https://youl4b.com/posts-feed"; a.target = "_blank"; a.rel = "noopener"; a.textContent = "Les valider";
      p.append(document.createElement("br"), a);
    }
  }

  async function ramasser() {
    const pris = new Map(), vus = new Set();
    const debut = Date.now();
    let hauteur = 0, immobile = 0, total = 0;
    while (!stop && pris.size < BUT && Date.now() - debut < DUREE && immobile < 5) {
      for (const a of document.querySelectorAll("article")) {
        let x = L.lirePost(a);
        if (!x) continue;
        const cle = x.compte + "|" + x.likes + "|" + x.texte.slice(0, 40);
        if (vus.has(cle)) continue;
        vus.add(cle); total++;
        if (x.likes <= MIN) continue;
        const plus = L.boutonPlus(a);
        if (plus) { plus.click(); await pause(120); x = L.lirePost(a) || x; vus.add(x.compte + "|" + x.likes + "|" + x.texte.slice(0, 40)); }
        pris.set(x.compte + "|" + x.texte, x);
      }
      dire(total + " posts lus, " + pris.size + " à plus de 30 likes…");
      const d = document.scrollingElement;
      immobile = d.scrollHeight === hauteur ? immobile + 1 : 0;
      hauteur = d.scrollHeight;
      window.scrollTo(0, d.scrollHeight);
      await pause(1300);
    }
    return { posts: Array.from(pris.values()), total: total };
  }

  const s = (n, mot) => n + " " + mot + (n > 1 ? "s" : "");
  b.addEventListener("click", async () => {
    if (marche) { stop = true; b.disabled = true; return; }
    marche = true; stop = false; b.textContent = "Arrêter et envoyer";
    try {
      const r = await ramasser();
      b.disabled = true;
      if (!r.total) dire("Aucun post lisible ici. Ouvre l’accueil de MYM, puis reclique.", true);
      else if (!r.posts.length) dire(s(r.total, "post") + " lus, aucun à plus de 30 likes.");
      else {
        dire("Envoi de " + s(r.posts.length, "post") + "…");
        const j = await chrome.runtime.sendMessage({ type: "posts", posts: r.posts });
        if (!j || !j.ok) dire((j && j.erreur) || "L’envoi a échoué. Reclique.", true);
        else {
          const cote = [[j.deja, "déjà vu"], [j.a_nous, "de tes comptes"], [j.sans_texte, "sans texte"], [j.ecartes, "écarté"]]
            .filter((c) => c[0]).map((c) => c[0] + " " + c[1]).join(", ");
          dire((j.nouveaux ? j.nouveaux + (j.nouveaux > 1 ? " nouveaux" : " nouveau") + ", dont " + j.rouges + " en rouge." : "Rien de nouveau.") + (cote ? " De côté : " + cote + "." : ""), false, true);
        }
      }
    } catch (e) {
      // extension rechargée pendant que la page était ouverte
      dire(/context invalidated/i.test(String(e)) ? "Recharge cette page MYM, puis reclique." : "Ça a bloqué : " + String(e && e.message || e).slice(0, 120), true);
    }
    marche = false; b.disabled = false; b.textContent = "Prendre les posts +30 likes";
  });

  // MYM change de page sans recharger : le bouton ne se montre que là où il y
  // a un fil, jamais sur les messages ni les réglages.
  function placer() {
    const ici = marche || /^\/app\/(feed|trends?|tendances|explore|discover)|^\/$/.test(location.pathname) || !!document.querySelector("article i.fa-heart");
    if (ici && !hote.isConnected) document.documentElement.append(hote);
    if (!ici && hote.isConnected) hote.remove();
  }
  placer();
  setInterval(placer, 1500);
})();
