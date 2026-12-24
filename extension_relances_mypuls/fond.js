// Parle à youl4b.com avec la session déjà ouverte dans ce Chrome. Une page
// mypuls.app ne peut pas le faire elle-même (cookie SameSite, CORS).
const PERMIS = ["lire", "groupes", "prendre", "fait", "rate"];
chrome.runtime.onMessage.addListener((m, qui, repondre) => {
  if (!m || m.type !== "relances" || qui.id !== chrome.runtime.id || !PERMIS.includes(m.quoi)) return;
  (async () => {
    const coupe = new AbortController();
    const t = setTimeout(() => coupe.abort(), 20000);   // Chrome arrête le fond à 30 s
    try {
      const r = await fetch("https://youl4b.com/push-planning/extension/" + m.quoi, {
        method: "POST", credentials: "include", redirect: "manual", signal: coupe.signal,
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(m.corps || {}),
      });
      if (r.type === "opaqueredirect" || r.status === 401) return { erreur: "Connecte-toi à youl4b.com dans ce Chrome, puis reclique." };
      const j = await r.json().catch(() => null);
      return j || { erreur: "youl4b.com redémarre. Réessaie dans une minute.", attendre: true };
    } catch (e) {
      return { erreur: "youl4b.com ne répond pas. Réessaie dans une minute.", attendre: true };
    } finally { clearTimeout(t); }
  })().then(repondre);
  return true;
});
