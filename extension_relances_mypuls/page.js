// Dans la page MyPuls elle-même : ses réglages « Mass DM » (groupes, adresses)
// n'existent que là. On les recopie pour bouton.js, rien d'autre.
(function () {
  const donner = () => {
    const C = window.MESSAGE_STUDIO;
    if (!C || !C.urls) return;
    window.dispatchEvent(new CustomEvent("yl-studio", { detail: JSON.stringify({
      plateforme: C.platform, jeton: C.csrf, compter: C.urls.count, envoyer: C.urls.send,
      dates: !!(C.features && C.features.schedule), audiences: C.audiences || [],
      groupes: (C.groups || []).map((g) => ({ id: Number(g.id), name: String(g.name || "") })),
    }) }));
  };
  window.addEventListener("yl-studio?", donner);
  donner();
})();
