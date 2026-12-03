// Ecran « Virtual Assistants » de Twitter Analytics (comptes_x.ecran_complet).
// Filtre les VA au marche choisi dans le dashboard (vault_market : '' = tout,
// 'fr', 'us') et recharge la liste quand l'ecran est ouvert : un compte
// ajoute par un VA apparait sans recharger le site.
(function(){
  if(window.__twxPret) return;
  window.__twxPret = true;
  function marche(){
    try{ return localStorage.getItem('vault_market') || ''; }catch(e){ return ''; }
  }
  function filtre(){
    var m = marche(), nva = 0, nc = 0;
    document.querySelectorAll('#twx-zone .twx-va').forEach(function(b){
      var vu = !m || b.getAttribute('data-twm') === m;
      b.hidden = !vu;
      if(vu){ nva++; nc += parseInt(b.getAttribute('data-twn') || '0', 10) || 0; }
    });
    var a = document.getElementById('twx-nva'), c = document.getElementById('twx-ncomptes'),
        v = document.getElementById('twx-vide');
    if(a) a.textContent = nva;
    if(c) c.textContent = nc;
    if(v) v.hidden = nva > 0;
  }
  function visible(){
    var f = document.getElementById('form-twjailbreak');
    return !!f && f.style.display !== 'none' && f.offsetParent !== null;
  }
  var enCours = false;
  function charge(){
    if(enCours) return;
    enCours = true;
    fetch('/twitter/comptes', {credentials:'same-origin', cache:'no-store',
                               headers:{'Accept':'application/json'}})
      .then(function(r){ return r.json(); })
      .then(function(j){
        var z = document.getElementById('twx-zone');
        if(z && j && j.ok && typeof j.html === 'string'){ z.innerHTML = j.html; filtre(); }
      })
      .catch(function(){})
      .then(function(){ enCours = false; });
  }
  // Un clic peut avoir change le marche ou ouvert l'ecran : on relit apres.
  document.addEventListener('click', function(ev){
    var ouvre = ev.target.closest ? ev.target.closest('#tab-twjailbreak') : null;
    setTimeout(function(){ filtre(); if(ouvre) charge(); }, 60);
  });
  setInterval(function(){ if(visible() && !document.hidden) charge(); }, 30000);
  // Ecran deja ouvert a l'arrivee (onglet restaure) : pas de clic a attendre.
  setTimeout(function(){ if(visible()) charge(); }, 400);
})();
