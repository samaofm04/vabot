// Envoie les posts à youl4b.com avec la session déjà ouverte dans ce Chrome.
// Une page mym.fans ne peut pas le faire elle-même (cookie SameSite, CORS).
chrome.runtime.onMessage.addListener((m, qui, repondre) => {
  if (!m || m.type !== "posts" || qui.id !== chrome.runtime.id) return;
  (async () => {
    const coupe = new AbortController();
    const t = setTimeout(() => coupe.abort(), 25000);   // Chrome arrête le fond à 30 s
    try {
      const r = await fetch("https://youl4b.com/posts-feed/api/mym", {
        method: "POST", credentials: "include", redirect: "manual", signal: coupe.signal,
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ posts: m.posts }),
      });
      if (r.type === "opaqueredirect") return { erreur: "Connecte-toi à youl4b.com, puis reclique." };
      const j = await r.json().catch(() => null);
      return j || { erreur: "youl4b.com a mal répondu (" + r.status + "). Réessaie dans une minute." };
    } catch (e) {
      return { erreur: "youl4b.com ne répond pas. Réessaie dans une minute." };
    } finally { clearTimeout(t); }
  })().then(repondre);
  return true;
});
