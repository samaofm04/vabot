# -*- coding: utf-8 -*-
"""L'organigramme du marché français : qui est sous qui, combien de VA par model.

POURQUOI (propriétaire, 03/12/2026)
    « Mettre moi à la tête, avoir les managers, le rôle de chaque personne et
    voir directement il y a combien de VA pour chaque modèle … actuellement
    juste pour le marché français. » Il parlait d'une application de cartes à
    remplir à la main ; ici la carte se remplit seule depuis les rôles de
    POLE IG (ex You FR), là où les VA du marché français sont rangés.

CE QUE DISCORD DIT, ET CE QU'IL NE DIT PAS
    Les rôles disent : qui est TEAM LEADER, qui travaille sur quelle model
    (pseudo_model), qui est sur quel proxy (proxy_plein). Ils ne disent PAS
    quel VA dépend de quel team leader : c'est rangé à la main sur la page et
    gardé dans data/organigramme.json ({"equipes": {id du VA: id du leader}}).

    Personne n'est écarté en silence : un membre sans rôle de model ni rôle
    de leader est compté et nommé en bas de page, un VA sans leader aussi.

Un VA sur deux models apparaît sous chacune, mais compte une fois au total.
"""
from __future__ import annotations

import html as _h
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

import safe_json

FICHIER = Path(__file__).resolve().parent / "data" / "organigramme.json"
#: Le rôle des chefs d'équipe sur POLE IG, sans décor ni casse.
ROLE_LEADER = "team leader"


def etat() -> Dict[str, Any]:
    d = safe_json.load(FICHIER, default={})
    d = d if isinstance(d, dict) else {}
    if not isinstance(d.get("equipes"), dict):
        d["equipes"] = {}
    return d


def ranger(va: Any, leader: Any) -> bool:
    """Range un VA sous un leader (leader vide : le sortir de toute équipe)."""
    va, leader = str(va or "").strip(), str(leader or "").strip()
    if not va.isdigit() or (leader and not leader.isdigit()):
        return False
    d = etat()
    if leader:
        d["equipes"][va] = leader
    else:
        d["equipes"].pop(va, None)
    return bool(safe_json.write(FICHIER, d))


def _nom(m: Any) -> str:
    return str(getattr(m, "global_name", None) or getattr(m, "name", None) or "?")


def relever(guild: Any) -> Optional[Dict[str, Any]]:
    """Ce que les rôles du serveur disent, ou None sans serveur (bot pas prêt)."""
    if guild is None:
        return None
    import pseudo_model as pm
    import proxy_plein
    models = list(pm.models_du_serveur(guild))
    proxy_de: Dict[int, int] = {}
    for n, vas in proxy_plein.porteurs(guild).items():
        for uid, _nom_va in vas:
            proxy_de[uid] = n
    proprio = getattr(guild, "owner_id", None)
    leaders: List[Dict[str, Any]] = []
    vas: List[Dict[str, Any]] = []
    sans: List[str] = []
    tete = ""
    for m in sorted(list(getattr(guild, "members", None) or []), key=lambda x: _nom(x).casefold()):
        if getattr(m, "bot", False):
            continue
        uid = int(getattr(m, "id", 0) or 0)
        noms_roles = {str(getattr(r, "name", "") or "").strip().casefold()
                      for r in (getattr(m, "roles", None) or [])}
        mo = pm.models_du_membre(m, models)
        fiche = {"id": str(uid), "nom": _nom(m), "models": mo, "proxy": proxy_de.get(uid)}
        if uid == proprio:
            tete = fiche["nom"]
        elif ROLE_LEADER in noms_roles:
            leaders.append(fiche)
        elif mo:
            vas.append(fiche)
        else:
            sans.append(fiche["nom"])
    return {"serveur": str(getattr(guild, "name", "") or ""), "tete": tete, "models": models,
            "leaders": leaders, "vas": vas, "sans": sans,
            "proxys": len(proxy_plein.porteurs(guild))}


CSS = """
*{box-sizing:border-box}
body{margin:0;background:#0f0f0f;color:#f2f2f3;-webkit-font-smoothing:antialiased;letter-spacing:-.01em;
font-family:'Inter',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif}
main{max-width:1180px;margin:0 auto;padding:28px 20px 60px}
h1{font-size:22px;font-weight:650;margin:0}
.sous{color:#9d9d9f;font-size:13px;margin:4px 0 22px}
a.retour{color:#60a5fa;font-size:13px;text-decoration:none}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:26px}
.carte{background:#252525;border:1px solid #2a2a2a;border-radius:16px;padding:16px 18px}
.kpis .lab{font-size:13px;font-weight:500;color:#9d9d9f}
.kpis .val{font-size:26px;font-weight:650;margin-top:2px}
.tete{width:240px;margin:0 auto;text-align:center;border-color:#3b82f6}
.tete b,.leader b{display:block;font-size:15px;font-weight:650}
.role{font-size:12px;color:#9d9d9f}
.trait{width:1px;height:22px;background:#3a3a3a;margin:0 auto}
.rang{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}
.leader{text-align:center}
.puces{margin-top:10px;display:flex;flex-wrap:wrap;gap:6px;justify-content:center}
.model .puces{justify-content:flex-start}
.puce{background:#191b20;border:1px solid #2b2e35;border-radius:999px;padding:4px 10px;font-size:12px;color:#d6d6d8}
.puce i{font-style:normal;color:#9d9d9f;margin-left:5px}
.vide{font-size:12px;color:#9d9d9f}
.model .haut{display:flex;justify-content:space-between;align-items:baseline}
.model b{font-size:15px;font-weight:650}
.model .nb{font-size:13px;color:#60a5fa;font-weight:600}
h2{font-size:15px;font-weight:650;margin:30px 0 10px}
table{width:100%;border-collapse:collapse;font-size:13px}
td,th{padding:9px 10px;border-bottom:1px solid #2a2a2a;text-align:left}
th{color:#9d9d9f;font-weight:500}
select{background:#141414;color:#f2f2f3;border:1px solid #2a2a2a;border-radius:8px;padding:6px 8px;font-size:13px}
.note{font-size:12px;color:#9d9d9f;margin-top:14px}
.alerte{color:#fbbf24}

.tableau{position:relative;height:72vh;min-height:460px;border:1px solid #2a2a2a;border-radius:16px;overflow:hidden;
background-color:#161616;background-image:radial-gradient(#333 1px,transparent 1px);background-size:22px 22px;
cursor:grab;touch-action:none;user-select:none}
.tableau.prise{cursor:grabbing}
.plan{position:absolute;left:0;top:0;transform-origin:0 0;padding:40px;white-space:nowrap}
.outils{position:absolute;right:12px;bottom:12px;display:flex;gap:6px;z-index:2}
.outils button{background:#252525;color:#f2f2f3;border:1px solid #2a2a2a;border-radius:10px;min-width:36px;height:36px;
font-size:15px;cursor:pointer;padding:0 10px}
.outils button:hover{background:#363636}
.noeud{display:inline-block;background:#252525;border:1px solid #3a3a3a;border-radius:12px;padding:10px 14px;
min-width:150px;text-align:center;white-space:normal}
.noeud b{display:block;font-size:14px;font-weight:650}
.noeud.boss{border-color:#3b82f6;border-width:2px;min-width:190px}
.noeud.chef,.noeud.range{min-width:214px}
.noeud.chef{border-color:#60a5fa}
.noeud.range{border-style:dashed;border-color:#fbbf24}
.noeud.va{min-width:170px;text-align:left;padding:8px 12px}
.tag{display:inline-block;border-radius:999px;padding:1px 8px;font-size:11px;font-weight:600;margin:4px 4px 0 0;color:#111}
.tag.px{background:#191b20;color:#9d9d9f;border:1px solid #2b2e35}
.arbre,.arbre ul{list-style:none;margin:0;padding:0}
.arbre{display:flex;justify-content:center}
.arbre li{position:relative;text-align:center}
.arbre>li{display:flex;flex-direction:column;align-items:center}
.arbre ul.rangee{display:flex;justify-content:center;padding-top:26px;position:relative}
.arbre ul.rangee::before{content:"";position:absolute;top:0;left:50%;width:1px;height:26px;background:#555}
.arbre ul.rangee>li{padding:26px 14px 0;display:flex;flex-direction:column;align-items:stretch}
.arbre ul.rangee>li::before{content:"";position:absolute;top:0;left:0;right:0;height:1px;background:#555}
.arbre ul.rangee>li:first-child::before{left:50%}
.arbre ul.rangee>li:last-child::before{right:50%}
.arbre ul.rangee>li:only-child::before{display:none}
.arbre ul.rangee>li::after{content:"";position:absolute;top:0;left:50%;width:1px;height:26px;background:#555}
.arbre ul.pile{text-align:left;padding:14px 0 0 0;border-left:1px solid #555;margin-left:22px}
.arbre ul.pile>li{padding:0 0 10px 18px;text-align:left}
.arbre ul.pile>li::before{content:"";position:absolute;left:0;top:20px;width:18px;height:1px;background:#555}
.arbre ul.pile>li:last-child{padding-bottom:0}
"""

JS = """
(function(){
  var t=document.getElementById("tableau"),p=document.getElementById("plan");
  if(!t||!p)return;
  var x=0,y=0,z=1,prise=null;
  function poser(){p.style.transform="translate("+x+"px,"+y+"px) scale("+z+")";}
  function centrer(){
    var lt=t.clientWidth,ht=t.clientHeight,lp=p.offsetWidth,hp=p.offsetHeight;
    z=Math.min(1,lt/lp,ht/hp);if(z<0.25)z=0.25;
    x=(lt-lp*z)/2;y=Math.max(0,(ht-hp*z)/2);poser();
  }
  function zoomer(f,cx,cy){
    var n=Math.min(2.5,Math.max(0.25,z*f));
    x=cx-(cx-x)*(n/z);y=cy-(cy-y)*(n/z);z=n;poser();
  }
  t.addEventListener("pointerdown",function(e){
    if(e.target.closest(".outils"))return;
    prise={x:e.clientX-x,y:e.clientY-y};t.classList.add("prise");t.setPointerCapture(e.pointerId);
  });
  t.addEventListener("pointermove",function(e){if(!prise)return;x=e.clientX-prise.x;y=e.clientY-prise.y;poser();});
  function lacher(){prise=null;t.classList.remove("prise");}
  t.addEventListener("pointerup",lacher);t.addEventListener("pointercancel",lacher);
  t.addEventListener("wheel",function(e){
    e.preventDefault();var r=t.getBoundingClientRect();
    zoomer(e.deltaY<0?1.1:1/1.1,e.clientX-r.left,e.clientY-r.top);
  },{passive:false});
  document.getElementById("zplus").onclick=function(){zoomer(1.2,t.clientWidth/2,t.clientHeight/2);};
  document.getElementById("zmoins").onclick=function(){zoomer(1/1.2,t.clientWidth/2,t.clientHeight/2);};
  document.getElementById("zcentre").onclick=centrer;
  window.addEventListener("resize",centrer);
  centrer();
})();
"""

#: Une couleur par model, pour les etiquettes des VA sur le tableau.
COULEURS = {"amelia": "#f472b6", "emma": "#a78bfa", "lola": "#f87171", "alicia": "#34d399",
            "lia": "#fbbf24", "sarah": "#60a5fa", "julia": "#fb923c"}


def page_html(r: Optional[Mapping[str, Any]], d: Mapping[str, Any]) -> str:
    e = _h.escape
    haut = ('<!doctype html><html lang="fr"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Organigramme — marché français</title><style>' + CSS + '</style></head><body><main>'
            '<a class="retour" href="/">← Dashboard</a><h1>Organigramme</h1>')
    if not r:
        return (haut + '<p class="sous">Marché français</p><div class="carte">Le bot n’a pas encore '
                'chargé le serveur POLE IG. Recharge la page dans une minute.</div></main></body></html>')
    equipes = d.get("equipes") or {}
    ids_leaders = {l["id"] for l in r["leaders"]}
    sous: Dict[str, List[Dict[str, Any]]] = {l["id"]: [] for l in r["leaders"]}
    orphelins: List[Dict[str, Any]] = []
    for v in r["vas"]:
        lid = str(equipes.get(v["id"]) or "")
        (sous[lid] if lid in ids_leaders else orphelins).append(v)

    def puce(v: Mapping[str, Any]) -> str:
        p = f'<i>P{v["proxy"]}</i>' if v.get("proxy") else ""
        return f'<span class="puce">{e(v["nom"])}{p}</span>'

    kpis = [("VA", len(r["vas"])), ("Team leaders", len(r["leaders"])),
            ("Models avec VA", sum(1 for m in r["models"] if any(m in v["models"] for v in r["vas"]))),
            ("Proxys", r["proxys"])]
    out = [haut, f'<p class="sous">Marché français · rôles du serveur {e(r["serveur"])}, lus en direct</p>',
           '<div class="kpis">',
           "".join(f'<div class="carte"><div class="lab">{e(k)}</div><div class="val">{v}</div></div>'
                   for k, v in kpis),
           '</div>',
           '<div class="tableau" id="tableau"><div class="outils">'
           '<button type="button" id="zmoins" aria-label="Dézoomer">−</button>'
           '<button type="button" id="zplus" aria-label="Zoomer">+</button>'
           '<button type="button" id="zcentre">Recentrer</button></div>'
           '<div class="plan" id="plan"><ul class="arbre"><li>'
           f'<div class="noeud boss"><b>{e(r["tete"] or "Toi")}</b><span class="role">Boss</span></div>'
           '<ul class="rangee">']

    def noeud_va(v: Mapping[str, Any]) -> str:
        tags = "".join(f'<span class="tag" style="background:{COULEURS.get(m, "#d6d6d8")}">{e(m.capitalize())}</span>'
                       for m in v["models"])
        if v.get("proxy"):
            tags += f'<span class="tag px">Proxy {v["proxy"]}</span>'
        return f'<li><div class="noeud va"><b>{e(v["nom"])}</b>{tags}</div></li>'

    def pile(eq: List[Dict[str, Any]]) -> str:
        return ('<ul class="pile">' + "".join(noeud_va(v) for v in eq) + '</ul>') if eq else ""

    for l in r["leaders"]:
        eq = sous[l["id"]]
        out.append(f'<li><div class="noeud chef"><b>{e(l["nom"])}</b><span class="role">Team leader · '
                   f'{len(eq)} VA</span></div>{pile(eq)}</li>')
    if orphelins or not r["leaders"]:
        out.append(f'<li><div class="noeud range"><b>À ranger</b><span class="role">{len(orphelins)} VA sans '
                   f'team leader</span></div>{pile(orphelins)}</li>')
    out.append('</ul></li></ul></div></div>')
    out.append('<p class="note">Glisse pour te déplacer, molette pour zoomer. Les équipes se rangent dans '
               'le tableau « Équipes » plus bas.</p>')
    out.append('<h2>VA par model</h2><div class="rang">')
    for m in r["models"]:
        eq = [v for v in r["vas"] if m in v["models"]]
        out.append(f'<div class="carte model"><div class="haut"><b>{e(m.capitalize())}</b>'
                   f'<span class="nb">{len(eq)} VA</span></div>'
                   f'<div class="puces">{"".join(puce(v) for v in eq) or "<span class=vide>Personne</span>"}'
                   '</div></div>')
    out.append('</div><h2>Équipes</h2><div class="carte"><table><tr><th>VA</th><th>Models</th>'
               '<th>Proxy</th><th>Team leader</th></tr>')
    for v in r["vas"]:
        choisi = str(equipes.get(v["id"]) or "")
        opts = '<option value="">— à ranger —</option>' + "".join(
            f'<option value="{e(l["id"])}"{" selected" if l["id"] == choisi else ""}>{e(l["nom"])}</option>'
            for l in r["leaders"])
        out.append(f'<tr><td>{e(v["nom"])}</td><td>{e(", ".join(x.capitalize() for x in v["models"]))}</td>'
                   f'<td>{("Proxy " + str(v["proxy"])) if v.get("proxy") else "<span class=alerte>aucun</span>"}</td>'
                   f'<td><form method="post" action="/organigramme/equipe"><input type="hidden" name="va" '
                   f'value="{e(v["id"])}"><select name="leader" onchange="this.form.submit()">{opts}</select>'
                   '</form></td></tr>')
    out.append('</table>')
    if orphelins:
        out.append(f'<p class="note alerte">{len(orphelins)} VA sans team leader : '
                   f'{e(", ".join(v["nom"] for v in orphelins))}.</p>')
    if r["sans"]:
        out.append(f'<p class="note">{len(r["sans"])} membre(s) du serveur sans rôle de model ni de leader, '
                   f'hors de la carte : {e(", ".join(r["sans"]))}.</p>')
    out.append('<p class="note">Un VA sur deux models apparaît sous chacune et compte une fois au total. '
               'P3 = Proxy 3.</p></div></main><script>' + JS + '</script></body></html>')
    return "".join(out)
