// Lit les posts affichés dans le fil MYM. Relevé sur la page le 23/12/2026 :
//   <article> … <button><i class="fa-heart"></i>34</button>
//   … <span><a href="/pseudo">pseudo</a> le texte #hashtags</span> <button>plus</button>
// MYM remanie ses classes à chaque version : on s'appuie sur la balise
// article, le cœur et le lien du pseudo, pas sur les classes générées.
(function (racine) {
  // « 1 234 », « 1,2 k » → nombre ; null si ce n'est pas un compte
  function likes(t) {
    const m = /^(\d[\d\s.,\u00a0\u202f]*)(k?)$/i.exec(String(t || "").trim());
    if (!m) return null;
    return m[2] ? Math.round(parseFloat(m[1].replace(/\s/g, "").replace(",", ".")) * 1000)
      : parseInt(m[1].replace(/\D/g, ""), 10);
  }

  // Sans les hashtags ni le « … plus » de fin : c'est l'accroche qui sert
  // d'exemple, et la génération n'écrit jamais de hashtag.
  function nettoyer(t) {
    return String(t || "").replace(/#[^\s#]+/g, " ").replace(/\s+/g, " ").replace(/\s*…\s*$/, "").trim();
  }

  function boutonPlus(a) {
    return Array.from(a.querySelectorAll("button")).find((b) => b.textContent.trim().toLowerCase() === "plus") || null;
  }

  // {compte, likes, texte, cache}, ou null si ce n'est pas un post lisible
  function lirePost(a) {
    const coeur = a.querySelector("i.fa-heart");
    const bouton = coeur && coeur.closest("button");
    const lien = a.querySelector('a[href^="/"], a[href^="https://mym.fans/"]');
    const n = bouton ? likes(bouton.textContent) : null;
    if (n === null || !lien) return null;
    const chemin = new URL(lien.href, "https://mym.fans").pathname;
    const compte = decodeURIComponent(chemin.split("/")[1] || "");
    let texte = "";
    for (const l of a.querySelectorAll("a")) {
      if (new URL(l.href, "https://mym.fans").pathname !== chemin || l.textContent.trim() !== compte) continue;
      const c = l.parentElement.cloneNode(true);
      c.querySelectorAll("button").forEach((b) => b.remove());
      const t = c.textContent.trim();
      if (t.startsWith(compte) && t.length > compte.length + 1) texte = nettoyer(t.slice(compte.length));
    }
    return { compte: compte, likes: n, texte: texte };
  }

  racine.LectureMym = { likes: likes, nettoyer: nettoyer, lirePost: lirePost, boutonPlus: boutonPlus };
})(globalThis);
