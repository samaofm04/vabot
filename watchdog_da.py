"""L'habillage des pages Watchdog du site : la DA YouLab, sur une grille.

Une seule feuille pour /watchdog/ et pour les petites pages de l'assistant (code
d'acces, resultat d'un import) : avant, chacune portait son propre style, d'un
bleu-gris qui n'etait ni celui du site ni celui de l'extension.

Les mesures sont celles relevees sur les pages du parc (theme « youlab ») et
reprises par le tableau du manager dans l'extension (watchdog_extension/tableau.css) :
rail de 240 px, titre de 26 px, champs plus sombres que la carte. Trois regles :

1. UNE grille de 12 colonnes, gouttiere de 16 px ; chaque bloc prend c-2 a c-12
   colonnes (m-N sous 1320 px, s-N sous 860 px), jamais une largeur en pixels.
2. Une seule echelle d'espacement : 4, 8, 12, 16, 20, 24, 40 px.
3. Un seul accent, le bleu. Vert, orange et rouge disent un etat, jamais un decor.

Aucun antislash ici : ces chaines partent telles quelles dans une page HTML.

page() assemble une page entiere (rail, en-tete, grille) : /watchdog/, la page
d'un chatteur et les reglages Discord ont ainsi la meme ossature.
"""

CSS = """
:root{--fond:#0f0f0f;--rail:#0a0a0a;--carte:#1a1a1a;--carte2:#1f1f1f;--entete:#252525;--creux:#0f0f0f;
--trait:#2a2a2a;--filet:#242424;--trait2:#3a3a3a;--trait-champ:#333;--texte:#eee;--texte2:#aaa;--doux:#888;
--bleu:#3b82f6;--bleu-clair:#60a5fa;--bleu-fonce:#2563eb;--vert:#4ade80;--orange:#fbbf24;--rouge:#f87171;--rouge-plein:#ef4444;
--e1:4px;--e2:8px;--e3:12px;--e4:16px;--e5:20px;--e6:24px;--e7:40px;--gouttiere:16px;
--ombre:0 6px 22px rgba(0,0,0,.28),0 1px 0 rgba(255,255,255,.03) inset;color-scheme:dark}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--fond);color:var(--texte);letter-spacing:-.01em;
font:14px/1.5 Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}
button,input,select,textarea{font:inherit;letter-spacing:inherit}
h1,h2,h3,p,ol{margin:0}
a{color:var(--bleu-clair);text-decoration:none}a:hover{text-decoration:underline;text-underline-offset:2px}
:focus-visible{outline:2px solid var(--bleu);outline-offset:2px}
.doux,.petit{color:var(--doux);font-size:12.5px}
b,strong{font-weight:600;color:var(--texte)}

/* la grille */
.grille{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:var(--gouttiere)}
.c-2{grid-column:span 2}.c-3{grid-column:span 3}.c-4{grid-column:span 4}.c-5{grid-column:span 5}.c-6{grid-column:span 6}
.c-7{grid-column:span 7}.c-8{grid-column:span 8}.c-12{grid-column:span 12}
/* Les tuiles reprennent les colonnes de la page : rien n'est mesure a part. */
.tuiles{grid-column:1 / -1;display:grid;grid-template-columns:subgrid;row-gap:var(--gouttiere);scroll-margin-top:var(--e6)}
.grille>.msg{margin:0}

/* le rail du site (240 px) et la page */
.app{display:grid;grid-template-columns:240px minmax(0,1fr);min-height:100vh}
.rail{background:var(--rail);border-right:1px solid var(--carte);padding:18px 12px;display:flex;flex-direction:column;gap:2px;
position:sticky;top:0;height:100vh;overflow-y:auto;scrollbar-width:thin;scrollbar-color:#333 transparent}
.marque{display:flex;gap:var(--e3);align-items:center;padding:0 var(--e2) var(--e3)}
.marque b{display:block;font-size:15px;font-weight:700;line-height:1.2}
.marque span{color:var(--doux);font-size:12px}
.logo{width:32px;height:32px;border-radius:8px;display:grid;place-items:center;flex:none;
background:linear-gradient(135deg,rgba(59,130,246,.15),rgba(168,85,247,.10));box-shadow:0 0 0 1px rgba(59,130,246,.2) inset}
.logo i{width:10px;height:10px;border-radius:50%;background:var(--bleu)}
.rail-titre{font-size:10px;font-weight:700;letter-spacing:1.5px;text-transform:uppercase;color:var(--doux);padding:14px 12px 6px}
.entree{display:flex;align-items:center;gap:12px;padding:9px 14px;border-radius:8px;color:var(--texte2);font-size:14px;
font-weight:600;line-height:1.4}
.entree:hover{color:var(--texte);background:#141414;text-decoration:none}
.entree[aria-current]{background:linear-gradient(135deg,rgba(59,130,246,.15),rgba(168,85,247,.10));color:var(--bleu);
box-shadow:0 0 0 1px rgba(59,130,246,.2) inset}
.rail-bas{margin-top:auto;padding-top:var(--e4);display:flex;flex-direction:column;gap:2px}
.entree.discret{font-weight:500;font-size:13px;color:var(--doux)}
.page{min-width:0;padding:var(--e7) 44px;max-width:1640px}
.page-tete{display:flex;flex-wrap:wrap;gap:var(--e4);align-items:flex-end;justify-content:space-between;margin-bottom:var(--e5)}
h1{font-size:26px;font-weight:800;letter-spacing:-.8px;line-height:1.2}
.page-sous{color:var(--texte2);font-size:14px;margin-top:6px}
.outils{display:flex;flex-wrap:wrap;gap:var(--e3);align-items:center}
.msg,.avis{margin-bottom:var(--e4);padding:var(--e3) var(--e4);border-radius:8px;background:rgba(59,130,246,.08);
border:1px solid rgba(59,130,246,.26);color:#bfdbfe}
.avis{background:rgba(251,191,36,.08);border-color:rgba(251,191,36,.26);color:#fcd980}
.avis.arret{display:flex;align-items:center;justify-content:space-between;gap:var(--e4);flex-wrap:wrap;background:rgba(248,113,113,.08);border-color:rgba(248,113,113,.32);color:#fca5a5}
.avis.arret b{color:#fecaca}.avis.arret form{margin:0;flex:none}

/* un groupe de cartes : son titre tient les 12 colonnes */
.groupe{grid-column:1 / -1;margin-top:var(--e4);scroll-margin-top:var(--e6)}
.groupe h2{display:flex;align-items:center;gap:var(--e3);font-size:18px;font-weight:700;letter-spacing:-.3px}
.groupe p{color:var(--texte2);margin-top:var(--e1);max-width:86ch}

/* les tuiles */
.tuile{background:var(--carte);border:1px solid var(--trait);border-radius:10px;padding:var(--e4);min-width:0}
.tuile b{display:block;font-size:28px;font-weight:700;line-height:1.15;color:var(--bleu);font-variant-numeric:tabular-nums;
white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tuile span{display:block;margin-top:var(--e1);color:var(--doux);font-size:13px;text-transform:uppercase;letter-spacing:.5px;
white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* La precision d'une tuile peut tenir sur deux lignes : coupee, elle ne disait plus rien. */
.tuile small{display:block;margin-top:var(--e2);color:var(--doux);font-size:12px;line-height:1.4}
.tuile.texte b{font-size:22px;line-height:1.46}
.tuile.vide b{color:var(--doux)}.tuile.vert b{color:var(--vert)}.tuile.orange b{color:var(--orange)}.tuile.rouge b{color:var(--rouge)}

/* la carte : un en-tete, puis des blocs separes par un filet */
.carte{background:var(--carte);border:1px solid var(--trait);border-radius:12px;min-width:0;box-shadow:var(--ombre);overflow:hidden;
scroll-margin-top:var(--e6)}
.carte>*+*{border-top:1px solid var(--trait)}
.carte-tete{display:flex;align-items:center;gap:var(--e2);min-height:52px;padding:var(--e3) var(--e5)}
.carte-tete h3{font-size:14px;font-weight:650;white-space:nowrap}
.carte-tete .doux{margin-left:auto;min-width:0;text-align:right}
.carte-corps{padding:var(--e4) var(--e5);display:flex;flex-direction:column;gap:var(--e3)}
.carte-corps>p,.carte-corps li{color:var(--texte2);font-size:13px}
.carte-corps ol{padding-left:var(--e5);display:flex;flex-direction:column;gap:var(--e1)}
.vide{color:var(--doux);padding:var(--e4) var(--e5);font-size:13px}
.deux{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:var(--e5)}
.deux>*+*{border-left:1px solid var(--trait);padding-left:var(--e5)}

/* les formulaires : chaque champ sous son intitule, sur une grille */
form{margin:0}
.champs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:var(--e3)}
.champs.seul{grid-template-columns:minmax(0,1fr)}
.champs .large{grid-column:1 / -1}
label{display:flex;flex-direction:column;gap:var(--e1);color:var(--texte2);font-size:12.5px;min-width:0}
label.coche{flex-direction:row;align-items:center;gap:var(--e2);font-size:13px}
/* Le champ est plus sombre que la carte qui le porte : il se lit comme un creux. */
input,select,textarea{width:100%;min-height:36px;background:var(--creux);color:var(--texte);border:1px solid var(--trait-champ);
border-radius:6px;padding:0 var(--e3)}
textarea{padding:var(--e2) var(--e3);resize:vertical;line-height:1.5}
input[type=checkbox]{width:16px;min-height:0;height:16px;padding:0;flex:none;accent-color:var(--bleu)}
input::placeholder,textarea::placeholder{color:#666}
input:focus,select:focus,textarea:focus{outline:none;border-color:var(--bleu);box-shadow:0 0 0 3px rgba(59,130,246,.15)}
.actions{display:flex;flex-wrap:wrap;gap:var(--e2);align-items:center}
button,.bouton{display:inline-flex;align-items:center;justify-content:center;height:36px;padding:0 14px;border-radius:8px;
border:1px solid var(--trait2);background:var(--carte2);color:var(--texte);font-weight:600;font-size:13px;line-height:1;
cursor:pointer;white-space:nowrap;transition:background .15s,border-color .15s,box-shadow .15s,transform .15s}
button:hover,.bouton:hover{border-color:#555;text-decoration:none}
button.fort,.bouton.fort{background:var(--bleu);border-color:var(--bleu);color:#fff}
button.fort:hover,.bouton.fort:hover{background:var(--bleu-fonce);border-color:var(--bleu-fonce);
box-shadow:0 4px 14px rgba(59,130,246,.3);transform:translateY(-1px)}
/* Le bouton destructif de YouLab est PLEIN. */
button.rouge{background:var(--rouge-plein);border-color:var(--rouge-plein);color:#fff}
button.rouge:hover{background:#dc2626;border-color:#dc2626}
button.petit,.bouton.petit{height:32px;padding:0 12px;font-size:12.5px}
.bouton.petit{color:var(--texte2)}
button.choisi,.bouton.choisi{border-color:rgba(59,130,246,.55);color:var(--bleu-clair);background:rgba(59,130,246,.12)}
.segment{display:inline-flex;gap:var(--e1)}

/* les tableaux */
.defile{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th{text-align:left;background:var(--entete);color:var(--texte2);font-weight:600;font-size:11.5px;text-transform:uppercase;
letter-spacing:.5px;padding:10px var(--e3);white-space:nowrap}
td{padding:var(--e3);border-top:1px solid var(--filet);vertical-align:middle;font-size:13.5px}
tr:first-child+tr td,tbody tr:first-child td{border-top:0}
th:first-child,td:first-child{padding-left:var(--e5)}th:last-child,td:last-child{padding-right:var(--e5)}
td:last-child form{display:flex;justify-content:flex-end}
.etat,.puce{display:inline-flex;align-items:center;gap:6px;font-size:11.5px;font-weight:650;padding:3px 9px;border-radius:999px;
background:rgba(136,136,136,.14);color:var(--texte2);white-space:nowrap;letter-spacing:0}
.etat::before,.puce::before{content:"";width:6px;height:6px;border-radius:50%;background:currentColor}
.oui{background:rgba(74,222,128,.12);color:var(--vert)}.mi{background:rgba(251,191,36,.12);color:var(--orange)}
.non{background:rgba(248,113,113,.14);color:var(--rouge)}
pre{margin:0;padding:var(--e4) var(--e5);white-space:pre-wrap;overflow-wrap:anywhere;
font:12.5px/1.6 ui-monospace,Consolas,monospace;color:var(--texte)}
pre.borne{max-height:420px;overflow:auto;scrollbar-width:thin;scrollbar-color:#333 transparent}
code{font:700 15px ui-monospace,Consolas,monospace;letter-spacing:.08em;color:var(--bleu-clair);user-select:all}

.corps-libre>p{padding:var(--e3) var(--e5);color:var(--texte2);font-size:13px}
.corps-libre>p.avis{margin:var(--e2) var(--e5);color:#fcd980}
.corps-libre>table{border-top:1px solid var(--trait)}

/* les petites pages : une carte seule, au centre */
body.seule{display:grid;place-items:center;min-height:100vh;padding:var(--e6)}
body.seule main{width:100%;max-width:460px}
body.seule main.large{max-width:820px}
body.seule h1{font-size:20px;letter-spacing:-.4px}
/* une ligne de tableau qu'on ouvre : toute la ligne se clique, le nom reste un vrai lien pour le clavier */
tr.lien{cursor:pointer}
tr.lien:hover td{background:rgba(255,255,255,.025)}
td.nom a{color:var(--texte);font-weight:600}
tr.lien:hover td.nom a{color:var(--bleu-clair);text-decoration:none}
td.nom b,td.nom a{white-space:nowrap}
td.nom small{display:block;white-space:nowrap;color:var(--doux);font-size:12px;font-weight:400}
th.num,td.num{text-align:right}
td.fin{width:1%;white-space:nowrap}
table.serre td{white-space:nowrap}
b.vif{color:var(--rouge)}
/* un intertitre dans un tableau : les memes colonnes, un autre groupe de personnes */
tr.sous td{color:var(--doux);font-size:10px;font-weight:700;letter-spacing:1.5px;text-transform:uppercase;
padding-top:var(--e5);padding-bottom:var(--e2)}
/* un long tableau garde ses en-tetes sous les yeux */
.haut{max-height:560px;overflow:auto;scrollbar-width:thin;scrollbar-color:#333 transparent}
.haut th{position:sticky;top:0;z-index:1}
/* des faits dates, les uns sous les autres : un point de couleur, pas une boite de plus */
.rangee{display:grid;grid-template-columns:8px minmax(0,1fr) auto;column-gap:var(--e3);align-items:start;padding:var(--e3) var(--e5)}
.rangee+.rangee{border-top:1px solid var(--filet)}
.point{width:8px;height:8px;border-radius:50%;background:var(--doux);margin-top:6px}
.rangee.n1 .point{background:var(--rouge)}.rangee.n2 .point,.rangee.n3 .point{background:var(--orange)}
.rangee.calme .point{background:var(--trait2)}
.rangee .qui{min-width:0}
.rangee .qui b{display:block;font-size:13.5px}
.rangee .qui span{display:block;color:var(--texte2);font-size:12.5px}
.rangee.calme .qui b{color:var(--texte2)}
.quand{text-align:right;white-space:nowrap}
.quand b{display:block;font-size:13px;font-variant-numeric:tabular-nums}
.quand span{display:block;color:var(--doux);font-size:11.5px}
/* un temps de reponse rapporte a la limite : la barre pleine, c'est la limite atteinte */
.temps{display:flex;align-items:center;justify-content:flex-end;gap:var(--e3)}
.barre{width:96px;height:4px;border-radius:2px;background:var(--trait);overflow:hidden;flex:none}
.barre i{display:block;height:100%;border-radius:2px;background:var(--vert)}
.barre.mi i{background:var(--orange)}.barre.hors i{background:var(--rouge)}
.fil{display:inline-flex;color:var(--doux);font-size:13px;margin-bottom:var(--e2)}
.fil:hover{color:var(--texte)}
.outils form{display:flex}

.code{font:700 34px/1.2 ui-monospace,Consolas,monospace;letter-spacing:.12em;color:var(--bleu-clair);user-select:all;
text-align:center;padding:var(--e4);border-radius:10px;background:rgba(59,130,246,.07);border:1px solid rgba(59,130,246,.24)}

/* la meme grille, moins de colonnes par bloc */
@media (max-width:1320px){.m-4{grid-column:span 4}.m-6{grid-column:span 6}.m-12{grid-column:span 12}.page{padding:var(--e6)}}
@media (max-width:860px){.s-6{grid-column:span 6}.s-12{grid-column:span 12}
.app{grid-template-columns:1fr}
.rail{position:static;height:auto;flex-direction:row;flex-wrap:wrap;align-items:center;gap:var(--e1);padding:var(--e2) var(--e3);
border-right:0;border-bottom:1px solid var(--carte)}
.marque{padding:0 var(--e3) 0 var(--e1)}.rail-titre{display:none}.entree{padding:var(--e2) var(--e3);font-size:13px}
.rail-bas{margin:0 0 0 auto;padding:0;flex-direction:row}
.page{padding:var(--e4)}.champs,.deux{grid-template-columns:minmax(0,1fr)}
.deux>*+*{border-left:0;padding-left:0;border-top:1px solid var(--trait);padding-top:var(--e4)}}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}button,.bouton{transition:none}
button.fort:hover,.bouton.fort:hover{transform:none}}
"""

# Deux gestes, pas davantage : le rail suit la lecture, et une ligne de tableau s'ouvre d'un clic.
SCRIPT = """
(function () {
  // Un formulaire qui porte data-confirme demande avant de partir (arret de la collecte).
  document.addEventListener('submit', function (envoi) {
    var question = envoi.target.getAttribute ? envoi.target.getAttribute('data-confirme') : null;
    if (question && !window.confirm(question)) envoi.preventDefault();
  });
  document.addEventListener('click', function (clic) {
    var cible = clic.target;
    if (!cible.closest || cible.closest('a,button,form,input,select,label')) return;
    var ligne = cible.closest('tr[data-href]');
    if (ligne) window.location.href = ligne.getAttribute('data-href');
  });
  if (!('IntersectionObserver' in window)) return;
  var liens = Array.prototype.slice.call(document.querySelectorAll('.rail a[href^="#"]'));
  if (!liens.length) return;
  var vus = {};
  function allumer() {
    var choisi = null;
    liens.forEach(function (a) { var id = a.getAttribute('href').slice(1); if (choisi === null && vus[id]) choisi = id; });
    // En bas de page, la derniere section ne monte jamais jusqu'a la bande observee : on l'allume quand meme.
    if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4)
      choisi = liens[liens.length - 1].getAttribute('href').slice(1);
    if (choisi === null) return;
    liens.forEach(function (a) {
      if (a.getAttribute('href').slice(1) === choisi) a.setAttribute('aria-current', 'true');
      else a.removeAttribute('aria-current');
    });
  }
  var guet = new IntersectionObserver(function (entrees) {
    entrees.forEach(function (x) { vus[x.target.id] = x.isIntersecting; });
    allumer();
  }, { rootMargin: '-8% 0px -50% 0px' });
  liens.forEach(function (a) { var cible = document.getElementById(a.getAttribute('href').slice(1)); if (cible) guet.observe(cible); });
  window.addEventListener('scroll', allumer, { passive: true });
})();
"""


def rail(groupes, bas):
    """Le rail de gauche. groupes : ((titre, ((adresse, libelle), ...)), ...) ; bas : les sorties de la page."""
    import html
    entrees = "".join('<p class="rail-titre">%s</p>%s' % (html.escape(titre), "".join(
        '<a class="entree" href="%s">%s</a>' % (html.escape(adresse), html.escape(libelle)) for adresse, libelle in liens))
        for titre, liens in groupes)
    return ('<aside class="rail" aria-label="Sections de la page"><div class="marque"><span class="logo"><i></i></span>'
            '<div><b>YouL4b</b><span>Watchdog</span></div></div>%s<div class="rail-bas">%s</div></aside>' % (
                entrees, "".join('<a class="entree discret" href="%s">%s</a>' % (html.escape(adresse), html.escape(libelle))
                                 for adresse, libelle in bas)))


def page(titre, rail_html, tete, corps, message=""):
    """Une page Watchdog entiere : le rail, l'en-tete, puis les blocs sur la grille de 12 colonnes.

    Assemblee par concatenation, jamais par gabarit : un texte venu des donnees (un pseudo de fan) ne peut
    pas etre relu comme un emplacement a remplir.
    """
    import html
    return ('<!doctype html><html lang="fr"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">'
            '<title>' + html.escape(titre) + '</title><style>' + CSS + '</style></head><body><div class="app">' + rail_html
            + '<div class="page"><header class="page-tete">' + tete + '</header>'
            + ('<p class="msg" role="status">' + html.escape(message) + '</p>' if message else '')
            + '<main class="grille">' + corps + '</main></div></div><script>' + SCRIPT + '</script></body></html>')


class RoutesAPart:
    """Le site, avec des noms de routes propres a Watchdog.

    Flask refuse deux fonctions du meme nom dans tout le site, et son refus interrompt le branchement : le 21/12, une
    page sans rapport a pris le nom « assistant_acces ». Toutes les routes declarees ensuite ici ont disparu (acces,
    retrait, codes, telechargement de l'extension), et la liste des acces des managers est restee vide.
    """

    def __init__(self, app):
        self._app = app

    def route(self, chemin, **options):
        def poser(fonction):
            options.setdefault("endpoint", "watchdog__" + fonction.__name__)
            return self._app.route(chemin, **options)(fonction)
        return poser

    def __getattr__(self, nom):
        return getattr(self._app, nom)
