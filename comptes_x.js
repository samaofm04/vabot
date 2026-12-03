// La page « Tes comptes » Twitter d'un VA (comptes_x.py) : le script de la
// page Instagram (va_portal), sur les routes de comptes_x.
function vpMsg(txt, err){
  var m = document.getElementById('msg');
  if(!m) return;
  m.textContent = txt;
  m.className = err ? 'err' : '';
  m.style.display = 'block';
  clearTimeout(window.__vpT);
  window.__vpT = setTimeout(function(){ m.style.display = 'none'; }, 4200);
}
function vpPose(html, total, pastilles){
  var z = document.getElementById('liste');
  if(z && typeof html === 'string') z.innerHTML = html;
  var c = document.getElementById('total');
  if(c && typeof total !== 'undefined') c.textContent = total;
  // Le bandeau du haut se refait avec la liste : sinon il continuait
  // d annoncer 23 actifs pendant que le tableau juste dessous en montrait 24.
  var m = document.getElementById('meta');
  if(m && typeof pastilles === 'string') m.innerHTML = pastilles;
}
function vpEnvoie(url, data, btn, libelle){
  var vieux = btn ? btn.textContent : '';
  if(btn){ btn.disabled = true; btn.textContent = '…'; }
  return fetch(url, {method:'POST', body:data, headers:{'Accept':'application/json'}})
    .then(function(r){ return r.json(); })
    .then(function(j){
      if(btn){ btn.disabled = false; btn.textContent = libelle || vieux; }
      if(j && j.liste !== undefined) vpPose(j.liste, j.total, j.pastilles);
      vpMsg((j && (j.msg || j.error)) || 'Erreur', !(j && j.ok));
      return j;
    })
    .catch(function(e){
      if(btn){ btn.disabled = false; btn.textContent = libelle || vieux; }
      vpMsg('Connexion perdue — reessaie', true);
    });
}
function vpAjouter(btn){
  var ta = document.getElementById('ajout');
  var txt = (ta && ta.value || '').trim();
  if(!txt){ vpMsg('Colle au moins un pseudo ou un lien x.com', true); return; }
  var fd = new FormData();
  fd.append('comptes', txt);
  vpEnvoie(window.__vpBase + '/ajouter', fd, btn, '+ Ajouter').then(function(j){
    if(j && j.ok && ta) ta.value = '';
  });
}
function vpAjouterUn(btn){
  var v = function(id){
    var e = document.getElementById(id);
    return (e && e.value || '').trim();
  };
  var pseudo = v('u-pseudo');
  if(!pseudo){ vpMsg('Il faut au moins le pseudo', true); return; }
  var fd = new FormData();
  fd.append('pseudo', pseudo);
  fd.append('mdp', v('u-mdp'));
  fd.append('deuxfa', v('u-2fa'));
  fd.append('mail', v('u-mail'));
  fd.append('note', v('u-note'));
  vpEnvoie(window.__vpBase + '/ajouter_un', fd, btn, '+ Ajouter ce compte')
    .then(function(j){
      // On ne vide les champs QUE si le compte est passe : sur un refus
      // (doublon, pseudo illisible), tout retaper serait la punition de trop.
      if(j && j.ok){
        ['u-pseudo','u-mdp','u-2fa','u-mail','u-note'].forEach(function(id){
          var e = document.getElementById(id);
          if(e) e.value = '';
        });
        var p = document.getElementById('u-pseudo');
        if(p) p.focus();
      }
    });
}
// Bascule entre la fiche detaillee et le collage en masse.
document.addEventListener('click', function(ev){
  var o = ev.target.closest ? ev.target.closest('.onglet') : null;
  if(!o) return;
  var vue = o.getAttribute('data-vue');
  document.querySelectorAll('.onglet').forEach(function(b){
    b.setAttribute('aria-selected', b.getAttribute('data-vue') === vue ? 'true' : 'false');
  });
  document.querySelectorAll('[data-vue]').forEach(function(z){
    if(z.classList.contains('onglet')) return;
    z.hidden = (z.getAttribute('data-vue') !== vue);
  });
});
// Entree valide la fiche, comme partout ailleurs.
document.addEventListener('keydown', function(ev){
  if(ev.key !== 'Enter') return;
  var c = ev.target.closest ? ev.target.closest('[data-vue="un"]') : null;
  if(!c || ev.target.tagName !== 'INPUT') return;
  ev.preventDefault();
  var b = c.querySelector('button.btn');
  if(b && !b.disabled) b.click();
});
// ---- Modifier un compte ----------------------------------------------
// Les champs partent VIDES et vides veut dire « ne change pas ». Preremplir
// reviendrait a afficher le mot de passe, ce que cette page ne fait jamais :
// on ecrit par cette porte, on ne relit pas par elle.
function vpFermeMod(){
  var v = document.getElementById('mod-voile');
  if(v) v.classList.remove('on');
}
function vpEtat(id, rempli){
  var e = document.getElementById(id);
  if(!e) return;
  e.textContent = rempli ? '(déjà enregistré)' : '(vide)';
  e.className = rempli ? 'deja' : 'deja vide';
}
document.addEventListener('click', function(ev){
  var b = ev.target.closest ? ev.target.closest('button.mod') : null;
  if(!b) return;
  var compte = b.getAttribute('data-compte') || '';
  window.__vpMod = b.getAttribute('data-id') || '';
  var q = document.getElementById('mod-qui');
  if(q) q.textContent = '@' + compte;
  var p = document.getElementById('m-pseudo');
  if(p) p.value = compte;
  ['m-mdp','m-2fa','m-mail','m-note'].forEach(function(id){
    var e = document.getElementById(id);
    if(e) e.value = '';
  });
  vpEtat('m-etat-mdp',  !!b.getAttribute('data-a-mdp'));
  vpEtat('m-etat-2fa',  !!b.getAttribute('data-a-2fa'));
  vpEtat('m-etat-mail', !!b.getAttribute('data-a-mail'));
  vpEtat('m-etat-note', !!b.getAttribute('data-a-note'));
  var v = document.getElementById('mod-voile');
  if(v) v.classList.add('on');
  setTimeout(function(){ if(p) p.focus(); }, 40);
});
document.addEventListener('click', function(ev){
  if(ev.target && ev.target.id === 'mod-voile') vpFermeMod();
});
document.addEventListener('keydown', function(ev){
  var v = document.getElementById('mod-voile');
  if(!v || !v.classList.contains('on')) return;
  if(ev.key === 'Escape'){ vpFermeMod(); return; }
  if(ev.key === 'Enter' && ev.target.tagName === 'INPUT'){
    ev.preventDefault();
    var b = v.querySelector('button.btn:not(.gris)');
    if(b && !b.disabled) b.click();
  }
});
function vpEnregistrerMod(btn){
  var id = window.__vpMod || '';
  if(!id){ vpMsg('Compte introuvable', true); return; }
  var v = function(x){
    var e = document.getElementById(x);
    return (e && e.value || '').trim();
  };
  var fd = new FormData();
  fd.append('compte_id', id);
  fd.append('pseudo', v('m-pseudo'));
  fd.append('mdp', v('m-mdp'));
  fd.append('deuxfa', v('m-2fa'));
  fd.append('mail', v('m-mail'));
  fd.append('note', v('m-note'));
  vpEnvoie(window.__vpBase + '/modifier', fd, btn, 'Enregistrer')
    .then(function(j){ if(j && j.ok) vpFermeMod(); });
}
document.addEventListener('click', function(ev){
  var b = ev.target.closest ? ev.target.closest('button.sup') : null;
  if(!b) return;
  var u = b.getAttribute('data-compte') || '';
  var id = b.getAttribute('data-id') || '';
  if(!id) return;
  if(!confirm('Retirer @' + u + ' de ta liste ?')) return;
  var fd = new FormData();
  fd.append('compte_id', id);
  vpEnvoie(window.__vpBase + '/retirer', fd, null, '');
});
