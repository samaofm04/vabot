/* Changer de periode SANS recharger tout le site.

   Proprietaire, 22/12/2026 : « je clique sur Previous fortnight, ca prend
   beaucoup de temps pour charger ». Mesure le meme jour : le clic rechargeait
   la page entiere (3,7 Mo, 8 a 15 s) pour changer cette seule section, que le
   serveur sait rendre seule en 0,2 a 2 s (?lazy=revenus).

   Ce morceau est pose EN PREMIER dans la section, et __mpFinScripts() appele
   en dernier. Entre les deux, les ecouteurs que les scripts de la section
   posent sur `document` sont rattaches a un signal : au remplacement suivant
   ils partent avec l'ancienne section. Sans ca, chaque clic aurait ajoute un
   jeu d'ecouteurs, et un « coller » aurait envoye la capture deux fois.
   DOMContentLoaded ne revient jamais apres le premier chargement : ces
   fonctions-la sont lancees par __mpFinScripts(). */
(function () {
  if (window.__mpCtl) window.__mpCtl.abort();
  var ctl = window.__mpCtl = new AbortController(), prets = [];
  document.addEventListener = function (type, fn, opt) {
    if (type === 'DOMContentLoaded' && document.readyState !== 'loading') { prets.push(fn); return; }
    var o = (opt && typeof opt === 'object') ? Object.assign({}, opt) : { capture: !!opt };
    if (type !== 'DOMContentLoaded') o.signal = ctl.signal;
    EventTarget.prototype.addEventListener.call(document, type, fn, o);
  };
  window.__mpFinScripts = function () {
    delete document.addEventListener;
    prets.forEach(function (fn) { try { fn.call(document, new Event('DOMContentLoaded')); } catch (e) { console.error(e); } });
    prets = [];
  };

  function fragment(href) {
    var q = new URLSearchParams(new URL(href, location.href).search);
    q.delete('tab'); q.set('lazy', 'revenus');
    return fetch('/?' + q.toString(), { headers: { 'X-Tab-Ajax': '1' }, credentials: 'same-origin' });
  }

  window.mpAllerPeriode = function (href) {
    var sec = document.getElementById('form-revenus'), u = new URL(href, location.href);
    if (!sec) { location.href = u.href; return; }
    if (typeof mpShowPeriodLoader === 'function') mpShowPeriodLoader();
    var tour = window.__mpTour = (window.__mpTour || 0) + 1;
    fragment(u.href).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.text();
    }).then(function (html) {
      if (tour !== window.__mpTour) return;                 // un autre clic est passe devant
      // page de connexion, erreur : on retombe sur le vrai chargement
      if (html.indexOf('__mpFinScripts') < 0) throw new Error('fragment inattendu');
      sec.querySelectorAll('canvas').forEach(function (c) {
        var g = window.Chart && window.Chart.getChart && window.Chart.getChart(c); if (g) g.destroy();
      });
      // L'ancien graphique est detruit : plus personne ne doit le redessiner
      // avant que le nouveau soit pose (« Script error » a chaque clic).
      window.mpRefreshRevenueChart = null;
      // mpRecompute aussi le met a jour : garde, il plantait sur le graphique
      // detruit et la suite du script (messages, PPV, posts) n'etait jamais lue.
      window.__mypulsChart = null;
      if (new URLSearchParams(location.search).get('tab') === 'revenus') history.replaceState(null, '', u.href);
      try { localStorage.setItem('mpRevenusPeriod', u.searchParams.get('mp_start') + '|' + u.searchParams.get('mp_end')); } catch (e) { /* prive */ }
      sec.style.minHeight = sec.offsetHeight + 'px';        // sinon la page remonte toute seule
      sec.innerHTML = html;
      sec.querySelectorAll('script').forEach(function (vieux) {
        var s = document.createElement('script');
        Array.prototype.forEach.call(vieux.attributes, function (a) { s.setAttribute(a.name, a.value); });
        s.textContent = vieux.textContent;
        vieux.parentNode.replaceChild(s, vieux);
      });
      setTimeout(function () { sec.style.minHeight = ''; }, 400);
    }).catch(function (e) {
      if (tour !== window.__mpTour) return;
      console.error('periode :', e); location.href = u.href;
    });
  };

  // Les raccourcis (Quinzaine precedente, Hier, Mois…) et le bouton Filtrer.
  document.addEventListener('click', function (e) {
    var a = e.target && e.target.closest && e.target.closest('#form-revenus a.mp-period-preset');
    if (!a || e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
    e.preventDefault(); window.mpAllerPeriode(a.href);
  });
  document.addEventListener('submit', function (e) {
    var f = e.target;
    if (!f || !f.matches || !f.matches('#form-revenus .mypuls-period form')) return;
    e.preventDefault();
    window.mpAllerPeriode('?' + new URLSearchParams(new FormData(f)).toString());
  });

  // L'autre quinzaine est preparee d'avance : le clic la trouve prete. On ne
  // garde PAS la reponse ici (un % change entre-temps la rendrait fausse) :
  // c'est le serveur qui la garde, et il l'oublie a chaque ecriture.
  setTimeout(function () {
    if (ctl.signal.aborted || new URLSearchParams(location.search).get('tab') !== 'revenus') return;
    document.querySelectorAll('#form-revenus a[data-period$="_fortnight"]:not([aria-current])').forEach(function (a) {
      fragment(a.href).then(function (r) { return r.text(); }).catch(function () { /* le clic la demandera */ });
    });
  }, 3500);
})();
