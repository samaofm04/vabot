"""La feuille de paiement des VA TRUST : /trust/liens/paie.

La page /trust/liens calcule déjà ce que chaque VA a gagné, et montre son
adresse USDC. Il manquait le compte : qui est payé, combien il reste, et la
liste à copier (sur la quinzaine du 1er au 15/12/2026 : 71 VA avec un montant
parmi 381, dont 35 sans adresse).

- Rien n'est recalculé : les montants sont le « Gagné » de la page de la
  direction (stats_trust), les adresses celles de suivi_va. Deux calculs
  auraient fini par donner deux totaux.
- Seule une quinzaine FINIE se paie, et seulement avec une lecture faite APRÈS
  sa fin : une lecture du 15 à midi donne un montant qui bouge encore.
- Aucun virement ne part d'ici : il paie lui-même, la page tient le compte.
- Au moment de cocher, le montant, l'adresse et le compte sont gardés : si les
  subs bougent ensuite, la page dit l'écart au lieu de réécrire ce qui a été
  versé.
- Un compte admin et rien d'autre : aucune clé de manager ne l'ouvre, et
  trust-ofm.com ne la sert pas (domaines.CHEMINS_TRUST ne la liste pas).
  Tant qu'elle est en essai : le propriétaire seul, un autre admin est refusé.
- MODE ESSAI par défaut : les cases cochées vont dans un fichier à part, le
  vrai registre commence vide le jour où data/paie_va_trust_mode.json porte
  {"mode": "reel"}.
"""
from __future__ import annotations

import datetime as dt
import json
import threading
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple
from urllib.parse import urlencode

import safe_json
import stats_trust as st
import stats_va as sv

CHEMIN = st.CHEMIN + "/paie"
MODE_FICHIER = sv.DATA_DIR / "paie_va_trust_mode.json"
REGISTRE = sv.DATA_DIR / "paie_va_trust.json"
REGISTRE_ESSAI = sv.DATA_DIR / "paie_va_trust_essai.json"
#: Quinzaines finies proposées. Chacune fait relire tous les VA : pas plus.
QUINZAINES = 4
#: Une quinzaine finie ne bouge presque plus : inutile de relire tous les VA
#: toutes les 10 min (st.CACHE_S) pendant qu'il paie.
RELIRE_S = 2 * 3600
#: Lignes gardées dans le journal des cases (décocher ne doit rien effacer
#: sans trace : c'est de l'argent versé).
JOURNAL_MAX = 2000
VUES = (("reste", "Reste à payer"), ("payes", "Payés"), ("tous", "Tous"))
_VERROU = threading.Lock()
_e = sv._e


class Refus(Exception):
    """Une case refusée ; le texte est montré tel quel."""


# ─── le mode et le registre ──────────────────────────────────────────────
def mode() -> str:
    """« reel » seulement si le fichier le dit ; absent ou abîmé : « essai »."""
    try:
        d = safe_json.load_reglages(MODE_FICHIER, {})        # jamais de la copie .prev
    except Exception as e:                                   # noqa: BLE001
        print(f"[paie-va] mode illisible, essai : {type(e).__name__}: {e}", flush=True)
        d = {}
    return "reel" if isinstance(d, dict) and d.get("mode") == "reel" else "essai"


def visible(proprietaire: bool) -> bool:
    """Le lien et la page s'ouvrent-ils à ce compte admin ? En essai, au
    propriétaire seul."""
    return bool(proprietaire) or mode() == "reel"


def _fichier():
    return REGISTRE if mode() == "reel" else REGISTRE_ESSAI


def registre() -> Optional[Dict[str, Any]]:
    """{quinzaines: {« du|au » : {« gid:uid » : versement}}, journal: []}.
    None quand le fichier EXISTE mais ne se lit pas : le prendre pour vide
    remettrait « à payer » des VA déjà payés."""
    f = _fichier()
    try:
        d = safe_json.load(f, None)
    except Exception as e:                                   # noqa: BLE001
        print(f"[paie-va] registre illisible : {type(e).__name__}: {e}", flush=True)
        d = None
    if d is None and not f.exists():
        return {"quinzaines": {}, "journal": []}
    if (not isinstance(d, dict) or not isinstance(d.get("quinzaines"), dict)
            or not isinstance(d.setdefault("journal", []), list)
            or not all(isinstance(q, dict) and all(isinstance(v, dict) for v in q.values())
                       for q in d["quinzaines"].values())):
        return None
    return d


def payes(du: str, au: str) -> Optional[Dict[str, Dict[str, Any]]]:
    d = registre()
    return None if d is None else dict(d["quinzaines"].get(f"{du}|{au}") or {})


# ─── les quinzaines et leur lecture ──────────────────────────────────────
def quinzaines(jour: dt.date) -> List[Tuple[str, str]]:
    """Les dernières quinzaines FINIES, la plus récente d'abord."""
    import podium_discord as pod
    out = []
    debut = pod.saison_en_cours(jour)[0]
    for _i in range(QUINZAINES):
        a, b = pod.saison_en_cours(debut - dt.timedelta(days=1))
        out.append((a.isoformat(), b.isoformat()))
        debut = a
    return out


def _lue_apres(lot: Mapping[str, Any], au: str) -> bool:
    """COMMENCÉE après la fin de la quinzaine : une lecture lancée à 23 h 55 et
    finie à 0 h 05 a lu ses premiers VA avant minuit. Et CACHE_S de plus : la
    liste MyPuls commune à tous est gardée ce temps-là."""
    debut = lot.get("debut")
    t = sv._paris(float(debut) - st.CACHE_S) if isinstance(debut, (int, float)) else None
    return bool(t) and t.date().isoformat() > au


def lecture(du: str, au: str) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """(lot utilisable ou None, lot en lecture ou None) de stats_trust."""
    st._charger_lots()
    with st._VERROU:
        e = dict(st._LOTS.get((du, au)) or {})
    fait = e.get("fait")
    return (fait if fait and _lue_apres(fait, au) else None), e.get("encours")


# ─── les lignes ──────────────────────────────────────────────────────────
def _cents(v: Any) -> int:
    return int(round(float(v) * 100))


def _sans_tracking(gid: str, uid: str) -> bool:
    """Aucun tracking à lui : rien à payer au sub, et non un montant illisible
    (la règle de stats_va.paie_au_sub). Threads est payé aux clics : non."""
    if gid in sv.GRILLE_CLICS_ICI:
        return False
    try:
        import subs_va
        return not subs_va.trackings_du_va(gid, uid)
    except Exception as e:                                   # noqa: BLE001
        print(f"[paie-va] trackings illisibles : {type(e).__name__}: {e}", flush=True)
        return False


def lignes(lot: Mapping[str, Any], faits: Mapping[str, Mapping[str, Any]],
           adresses: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Un VA par ligne, le plus gros montant d'abord : ceux qui ont gagné
    quelque chose, ceux dont le montant est illisible (cents None), et ceux
    déjà cochés, même partis du serveur depuis."""
    out, vus = [], set()
    for p in lot.get("gens") or []:
        k = f"{p['gid']}:{p['uid']}"
        x = st._ligne(p, (lot.get("lignes") or {}).get(k), sv.paiement_de(adresses, p["gid"], p["uid"]))
        cents = None if x["gagne"] is None else _cents(x["gagne"])
        if cents == 0 and k not in faits:
            continue
        vus.add(k)
        out.append({"k": k, "gid": x["gid"], "uid": x["uid"], "code": x["code"], "nom": x["nom"],
                    "pseudo": x["pseudo"], "subs": x["subs"], "cents": cents,
                    "paiement": x["paiement"], "paye": faits.get(k),
                    "sans_tracking": cents is None and k not in faits and _sans_tracking(x["gid"], x["uid"])})
    for k, f in faits.items():
        if k in vus:
            continue
        gid, _s, uid = k.partition(":")
        out.append({"k": k, "gid": gid, "uid": uid, "code": st._PAR_GID.get(gid, ("", ""))[0],
                    "nom": str(f.get("nom") or k), "pseudo": str(f.get("pseudo") or ""), "subs": None,
                    "cents": None, "paiement": sv.paiement_de(adresses, gid, uid), "paye": f,
                    "sans_tracking": False})
    return sorted(out, key=lambda x: -((x["cents"] if x["cents"] is not None
                                        else (x["paye"] or {}).get("cents")) or 0))


def resume(ls: List[Mapping[str, Any]]) -> Dict[str, Any]:
    """Le compte : payé, reste, et tout ce qui ne peut pas être copié."""
    reste = [x for x in ls if not x["paye"] and x["cents"]]
    faits = [x for x in ls if x["paye"]]
    return {"reste": reste, "reste_cents": sum(x["cents"] for x in reste),
            "payes": len(faits), "payes_cents": sum(int(x["paye"].get("cents") or 0) for x in faits),
            "copiables": [x for x in reste if (x["paiement"] or {}).get("adresse")],
            # {} : on sait qu'il n'en a pas ; None : le fichier ne se lit pas
            "sans_adresse": [x for x in reste if x["paiement"] == {}],
            "illisibles": [x for x in ls if not x["paye"] and x["cents"] is None and not x["sans_tracking"]],
            "sans_tracking": [x for x in ls if x["sans_tracking"]],
            "ecarts": [x for x in faits if x["cents"] is not None
                       and x["cents"] != int(x["paye"].get("cents") or 0)]}


def _propre(s: Any) -> str:
    """Un pseudo avec une tabulation ou un retour décalerait toute la liste."""
    return " ".join(str(s or "").split())


def _montant(cents: int) -> str:
    return f"{cents // 100},{cents % 100:02d}"


def texte_liste(copiables: List[Mapping[str, Any]]) -> str:
    """Nom, adresse, réseau, montant, séparés par des tabulations : se colle
    dans un tableur, une colonne chacun. Le nom commence par le serveur : un
    pseudo en « = » ou « @ » serait pris pour une formule."""
    import suivi_va
    return "\n".join("\t".join((
        _propre(x["nom"] + (f" {x['pseudo']}" if x["pseudo"] else "")), str(x["paiement"]["adresse"]),
        suivi_va.RESEAUX.get(str(x["paiement"].get("reseau")), "Solana"), _montant(x["cents"])))
        for x in copiables)


def partis_depuis(du: str, lot: Optional[Mapping[str, Any]], s: str) -> Tuple[int, bool]:
    """(VA du serveur `s` partis depuis le début de la quinzaine et absents du
    lot, tout a été lu). Ils ne sont plus dans la lecture de stats_trust : sans ce compte, un VA parti le 14
    avec de l'argent à toucher disparaissait sans un mot."""
    import liens_va
    import tickets_discord as tk
    try:
        fiches = liens_va._etat().get("liens") or {}
        la = {f"{p['gid']}:{p['uid']}" for p in (lot or {}).get("gens") or []}
        from zoneinfo import ZoneInfo
        # minuit à Paris : le serveur est à l'heure UTC
        seuil = dt.datetime.fromisoformat(du).replace(tzinfo=ZoneInfo("Europe/Paris")).timestamp()
        return sum(1 for g, c, _n in st.SERVEURS if s not in st._PAR_CODE or c == s
                   for u, quand in tk.partis(g).items()
                   if quand >= seuil and f"{g}:{u}" in fiches and f"{g}:{u}" not in la), True
    except Exception as e:                                   # noqa: BLE001
        print(f"[paie-va] départs illisibles : {type(e).__name__}: {e}", flush=True)
        return 0, False


# ─── cocher, décocher ────────────────────────────────────────────────────
def _demandes(brut: Any) -> List[Tuple[str, Optional[int], str]]:
    try:
        d = json.loads(str(brut or ""))
        out = [(str(k), None if c is None else int(c), str(a or "")) for k, c, a in d]
    except (ValueError, TypeError, OverflowError):           # Infinity : OverflowError
        raise Refus("Demande illisible.")
    if not out or len(out) > 1000:
        raise Refus("Demande illisible.")
    return out


def cocher(du: str, au: str, demandes: List[Tuple[str, Optional[int], str]], paye: bool, par: str,
           jour: dt.date) -> Dict[str, Any]:
    """Coche ou décoche des VA. Rend {faits: n, refus: [texte]}.

    `demandes` : [(« gid:uid », montant VU en centimes, adresse VUE)]. Le
    montant et l'adresse enregistrés sont ceux du serveur ; si l'un a changé
    depuis l'affichage, la case est refusée : il vient de payer autre chose
    (un VA change son adresse lui-même, dans son ticket). Une case déjà cochée n'est
    pas réécrite : la date et le montant du vrai versement restent."""
    if (du, au) not in quinzaines(jour):
        raise Refus("Cette quinzaine n'est pas finie, ou trop ancienne.")
    lot, _encours = lecture(du, au)
    if paye and lot is None:
        raise Refus("Les montants ne sont pas encore lus.")
    adresses = sv.paiements()
    n, refus, maintenant = 0, [], int(time.time())
    with _VERROU:
        d = registre()
        if d is None:
            raise Refus("Le registre des paiements est illisible : rien n'a été changé.")
        q = d["quinzaines"].setdefault(f"{du}|{au}", {})
        par_cle = {x["k"]: x for x in lignes(lot or {}, q, adresses)}
        for k, vu, adresse_vue in demandes:
            x = par_cle.get(k)
            if x is None:
                refus.append(f"VA introuvable ({k[:60]})")
                continue
            if not paye:
                avant = q.pop(k, None)
                if avant:
                    n += 1
                    d["journal"].append({"quand": maintenant, "par": par, "quoi": "decoche", "va": k,
                                         "quinzaine": f"{du}|{au}", "avant": avant})
                continue
            if k in q:
                continue
            if not x["cents"]:
                refus.append(f"{x['nom']} : montant illisible")
                continue
            if vu != x["cents"]:
                refus.append(f"{x['nom']} : le montant a changé, {_montant(x['cents'])} $ maintenant")
                continue
            a = x["paiement"] or {}
            if adresses is not None and adresse_vue != (a.get("adresse") or ""):
                refus.append(f"{x['nom']} : l'adresse a changé depuis l'affichage, vérifie où tu as payé")
                continue
            q[k] = {"cents": x["cents"], "le": maintenant, "par": par, "nom": x["nom"], "pseudo": x["pseudo"],
                    "adresse": a.get("adresse") or "", "reseau": a.get("reseau") or ""}
            n += 1
            d["journal"].append({"quand": maintenant, "par": par, "quoi": "coche", "va": k,
                                 "quinzaine": f"{du}|{au}", "cents": x["cents"]})
        if n:
            d["journal"] = d["journal"][-JOURNAL_MAX:]
            if not safe_json.write(_fichier(), d):
                raise Refus("Le registre n'a pas pu être écrit : rien n'a été changé.")
    return {"faits": n, "refus": refus}


# ─── la page ─────────────────────────────────────────────────────────────
_STYLE = """<style>
body{max-width:860px}
.retour{display:inline-block;color:var(--faible);text-decoration:none;font-size:13px;margin:0 0 10px}
.essai{border:1px dashed var(--ambre);color:var(--ambre);border-radius:10px;padding:8px 12px;margin:0 0 12px;font-size:13px}
.compte{display:flex;flex-wrap:wrap;gap:10px;margin:0 0 12px}
.compte div{flex:1 1 150px;background:var(--carte);border:1px solid var(--bord);border-radius:12px;padding:12px 14px;color:var(--faible);font-size:12px}
.compte b{display:block;color:var(--texte);font-size:22px;font-variant-numeric:tabular-nums}
.compte .r b{color:var(--acc)}
.gestes{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 12px}
.gestes button{background:var(--acc);color:#1c0a02;border:0;border-radius:8px;padding:10px 16px;font:inherit;font-weight:700;cursor:pointer}
.gestes button.b2{background:var(--carte);color:var(--texte);border:1px solid var(--bord)}
.gestes button:disabled{opacity:.4;cursor:default}
.alerte{color:var(--ambre);font-size:13px;margin:0 0 6px;overflow-wrap:anywhere}
#dit{min-height:18px;font-size:13px;font-weight:600;color:#4ade80;margin:0 0 8px} #dit.ko{color:#f87171}
td.case{width:1%;text-align:center} td.case input{width:24px;height:24px;accent-color:#4ade80;cursor:pointer}
tr.paye td.nom,tr.paye td.m{color:var(--faible)}
#liste{position:fixed;left:-9999px;top:0;width:10px;height:10px}
</style>"""

#: Le serveur rend lui-même le compte et les lignes après chaque case : aucun
#: total n'est recalculé ici, les deux finiraient par se contredire.
_SCRIPT = """<script>
(function(){
  var page=document.getElementById("paie");
  var occupe=0;
  function dire(t,ko){
    var d=document.getElementById("dit");
    d.textContent=t;
    d.className=ko?"ko":"";
  }
  function envoyer(va,paye,annuler){
    occupe++;
    var corps=new URLSearchParams();
    corps.set("q",page.getAttribute("data-q"));
    corps.set("s",page.getAttribute("data-s"));
    corps.set("paye",paye?"1":"0");
    corps.set("va",JSON.stringify(va));
    fetch(page.getAttribute("data-url"),{method:"POST",body:corps,credentials:"same-origin"}).then(function(r){
      return r.json();
    }).then(function(j){
      if(!j.ok){dire(j.erreur||"Pas enregistré.",true);if(annuler){annuler();}return;}
      document.getElementById("haut").innerHTML=j.haut;
      Object.keys(j.lignes).forEach(function(k){
        var tr=document.getElementById("va-"+k);
        if(tr){tr.outerHTML=j.lignes[k];}
      });
      if(j.refus.length){dire(j.refus.join(" · "),true);}else{dire(j.dit,false);}
    }).catch(function(){
      dire("Pas enregistré : le site ne répond pas.",true);
      if(annuler){annuler();}
    }).then(function(){occupe--;});
  }
  document.addEventListener("change",function(ev){
    var c=ev.target;
    if(!c||!c.matches||!c.matches("td.case input")){return;}
    var remettre=function(){c.checked=!c.checked;c.disabled=false;};
    if(!c.checked&&!confirm("Remettre ce VA dans le reste à payer ?")){remettre();return;}
    c.disabled=true;
    envoyer([[c.getAttribute("data-k"),Number(c.getAttribute("data-c")),c.getAttribute("data-a")]],c.checked,remettre);
  });
  document.addEventListener("click",function(ev){
    var b=ev.target&&ev.target.closest?ev.target.closest("button[data-geste]"):null;
    if(!b){return;}
    if(b.getAttribute("data-geste")==="copier"){
      var t=document.getElementById("liste");
      var fini=function(ok){dire(ok?"Liste copiée ✓":"La copie n'a pas marché.",!ok);};
      var secours=function(){t.select();var ok=false;try{ok=document.execCommand("copy");}catch(e){ok=false;}fini(ok);};
      if(navigator.clipboard&&navigator.clipboard.writeText){
        navigator.clipboard.writeText(t.value).then(function(){fini(true);},secours);
      }else{secours();}
      return;
    }
    if(occupe||!confirm(b.textContent+" ?")){return;}
    b.disabled=true;
    envoyer(JSON.parse(b.getAttribute("data-va")),true,function(){b.disabled=false;});
  });
})();
</script>"""


def _lien(du: str, au: str, s: str = "tous", vue: str = "reste") -> str:
    q = {"q": f"{du}|{au}"}
    if s != "tous":
        q["s"] = s
    if vue != "reste":
        q["vue"] = vue
    return _e(CHEMIN + "?" + urlencode(q))


def _quand(ts: Any) -> str:
    t = sv._paris(ts)
    return t.strftime("%d/%m à %H:%M") if t else "?"


def _noms(ls: List[Mapping[str, Any]], n: int = 8) -> str:
    return " · ".join(x["nom"] for x in ls[:n]) + (f" · et {len(ls) - n} autres" if len(ls) > n else "")


def ligne_html(x: Mapping[str, Any]) -> str:
    import adresse_usdc
    f = x["paye"]
    qui = ("@" + _e(x["pseudo"])) if x["pseudo"] else _e(x["nom"])
    det = [x["nom"]] if x["pseudo"] else []
    if x["subs"] is not None:
        det.append(f"{sv._nb(x['subs'])} subs")
    if f:
        montant = st._argent(int(f.get("cents") or 0) / 100)
        sous = f"payé le {_quand(f.get('le'))}"
        if x["cents"] is not None and x["cents"] != int(f.get("cents") or 0):
            sous += f" · maintenant {st._argent(x['cents'] / 100)}"
    else:
        montant, sous = st._argent(None if x["cents"] is None else x["cents"] / 100), ""
    # un montant illisible ne se coche pas : on ne saurait pas quoi noter
    case = "" if not f and x["cents"] is None else (
        f'<input type="checkbox" data-k="{_e(x["k"])}" data-c="{x["cents"] or 0}" '
        f'data-a="{_e((x["paiement"] or {}).get("adresse") or "")}"{" checked" if f else ""} '
        f'aria-label="Payé : {_e(x["nom"])}">')
    return (f'<tr id="va-{_e(x["k"])}"{" class=paye" if f else ""}><td class="case">{case}</td>'
            f'<td class="nom">{qui}<span class="det">{_e(" · ".join(det))}</span></td>'
            f'<td class="m">{montant}' + (f'<span class="det">{_e(sous)}</span>' if sous else "") + "</td>"
            + sv.cellule_adresse(x["paiement"], adresse_usdc.lien(x["gid"], x["uid"])) + "</tr>")


def haut_html(ls: List[Mapping[str, Any]], partis: Tuple[int, bool] = (0, True),
              adresses_lues: bool = True) -> str:
    """Le compte, les deux boutons et ce qui manque : tout ce qui change
    quand une case bouge, en un seul morceau."""
    r = resume(ls)
    cop, sans = r["copiables"], r["sans_adresse"]
    va = json.dumps([[x["k"], x["cents"], x["paiement"]["adresse"]] for x in cop], separators=(",", ":"))
    off = "" if cop else " disabled"
    alertes = []
    if not adresses_lues:
        alertes.append("Adresses USDC illisibles (data/suivi_va.json) : rien à copier.")
    if sans:
        alertes.append(f"{len(sans)} sans adresse, pas dans la liste : "
                       f"{st._argent(sum(x['cents'] for x in sans) / 100)} ({_noms(sans)})")
    if r["illisibles"]:
        alertes.append(f"{len(r['illisibles'])} montant(s) illisible(s) : {_noms(r['illisibles'])}")
    if r["sans_tracking"]:
        alertes.append(f"{len(r['sans_tracking'])} VA sans tracking : pas de subs comptés, rien à payer.")
    if r["ecarts"]:
        alertes.append(f"{len(r['ecarts'])} payé(s) avec un autre montant que celui d'aujourd'hui : "
                       f"{_noms(r['ecarts'])}")
    if partis[0]:
        alertes.append(f"{partis[0]} VA parti(s) depuis le début de la quinzaine, pas dans ce compte : regarde s'il leur est dû quelque chose.")
    if not partis[1]:
        alertes.append("Départs illisibles : un VA parti peut manquer.")
    return ('<div class="compte">'
            f'<div class="r"><b>{st._argent(r["reste_cents"] / 100)}</b>reste à payer · {len(r["reste"])} VA</div>'
            f'<div><b>{st._argent(r["payes_cents"] / 100)}</b>payé · {r["payes"]} VA</div></div>'
            f'<div class="gestes"><button type="button" data-geste="copier"{off}>Copier la liste ({len(cop)})</button>'
            f'<button type="button" class="b2" data-geste="payes" data-va="{_e(va)}"{off}>'
            f'Marquer ces {len(cop)} VA payés</button></div>'
            f'<textarea id="liste" readonly tabindex="-1" aria-hidden="true">{_e(texte_liste(cop))}</textarea>'
            + "".join(f'<p class="alerte">{_e(a)}</p>' for a in alertes))


def _choix(args: Any, jour: dt.date) -> Tuple[str, str, str, str]:
    """(du, au, serveur, vue) demandés ; une quinzaine inconnue : la dernière finie."""
    du, _s, au = str(args.get("q") or "").partition("|")
    if (du, au) not in quinzaines(jour):
        du, au = quinzaines(jour)[0]
    s, vue = str(args.get("s") or "tous"), str(args.get("vue") or "reste")
    return du, au, s if s in st._PAR_CODE else "tous", vue if vue in dict(VUES) else "reste"


def page(args: Any, jour: Optional[dt.date] = None) -> str:
    import podium_discord as pod
    jour = jour or pod._aujourdhui()
    du, au, s, vue = _choix(args or {}, jour)
    lot, encours = lecture(du, au)
    souci = ""
    if lot is None or lot.get("incomplet") or time.time() - float(lot["fin"]) > RELIRE_S:
        try:
            st._compter_periode(du, au, jour)
            st.demander(du, au)
        except st.TropDePeriodes:
            souci = "Trop de quinzaines lues aujourd'hui, réessaie demain."
        _lot, encours = lecture(du, au)
    faits, adresses = payes(du, au), sv.paiements()
    tete = (f'<a class="retour" href="{_e(st.CHEMIN)}">← Tous les VA</a><h1>💸 Paie des VA TRUST</h1>'
            f'<p class="sous"><b>Du {sv._jj_mm(du)} au {sv._jj_mm(au)}</b> · primes du podium non comprises'
            + (f' · montants lus le {_quand(lot["fin"])}' if lot else "") + "</p>"
            + ('<div class="essai">Essai : les cases cochées ici ne comptent pas.</div>' if mode() == "essai" else "")
            + '<nav class="raccourcis" aria-label="Quinzaines">'
            + "".join(f'<a href="{_lien(a, b, s, vue)}"{" class=on" if (a, b) == (du, au) else ""}>'
                      f'{sv._jj_mm(a)} → {sv._jj_mm(b)}</a>' for a, b in quinzaines(jour)) + "</nav>")
    recharge = False
    if faits is None:
        # surtout pas de tableau : tout le monde y serait « à payer »
        corps = '<div class="err"><b>Registre des paiements illisible.</b> Ne paie personne d\'après cette page.</div>'
    elif lot is None:
        e = encours or {}
        n, total = len(e.get("lignes") or {}), len(e.get("gens") or [])
        recharge = not souci
        corps = ('<div class="encours">' + _e(souci or (f"Lecture en cours : {n} / {total} VA. La page se complète seule."
                                                        if total else "Lecture en attente. La page se complète seule."))
                 + "</div>")
    else:
        toutes = lignes(lot, faits, adresses)
        ici = [x for x in toutes if s == "tous" or x["code"] == s]
        montrees = [x for x in ici if not x["sans_tracking"] and (vue == "tous" or bool(x["paye"]) == (vue == "payes"))]
        onglets = "".join(
            f'<a href="{_lien(du, au, c, vue)}"{" class=on" if c == s else ""}>{_e(nom)} '
            f'<span>{sum(1 for x in toutes if not x["sans_tracking"] and (c == "tous" or x["code"] == c))}</span></a>'
            for c, nom in [("tous", "Tous")] + [(c, nom) for _g, c, nom in st.SERVEURS])
        filtres = "".join(f'<a href="{_lien(du, au, s, v)}"{" class=on" if v == vue else ""}>{_e(lib)}</a>'
                          for v, lib in VUES)
        incomplet = ('<p class="alerte">Lecture incomplète : des VA peuvent manquer.</p>'
                     if lot.get("incomplet") else "")
        # une source illisible rend zéro VA : sans ces lignes, la page disait
        # « 0,00 $ reste à payer » comme si tout le monde était payé
        if not lot.get("gens"):
            incomplet += '<p class="alerte">Aucun VA lu : ne te fie pas à ce total.</p>'
        incomplet += "".join(f'<p class="alerte">{_e(m)}</p>' for m in lot.get("remarques") or [])
        corps = (f'<nav class="onglets" aria-label="Serveurs">{onglets}</nav>{incomplet}'
                 f'<div id="paie" data-url="{_e(CHEMIN)}" data-q="{_e(du)}|{_e(au)}" data-s="{_e(s)}">'
                 f'<div id="haut">{haut_html(ici, partis_depuis(du, lot, s), adresses is not None)}</div>'
                 f'<div id="dit" role="status"></div>'
                 f'<nav class="tris" aria-label="Filtre">{filtres}</nav>'
                 + ('<div class="boite"><table><thead><tr><th>Payé</th><th class="g">VA</th><th>À payer</th>'
                    '<th>Adresse USDC</th></tr></thead><tbody>' + "".join(map(ligne_html, montrees))
                    + "</tbody></table></div>" if montrees else '<p class="sous">Personne ici.</p>')
                 + "</div>" + _SCRIPT + sv.SCRIPT_ADRESSE)
    return st._gabarit("Paie des VA TRUST", _STYLE + tete + corps, recharge=recharge, marque="TRUST · Direction")


def repondre(form: Any, par: str, jour: Optional[dt.date] = None) -> Dict[str, Any]:
    """La réponse JSON à une case : le compte et les lignes touchées, refaits
    par les fonctions mêmes de la page."""
    import podium_discord as pod
    jour = jour or pod._aujourdhui()
    du, _s, au = str(form.get("q") or "").partition("|")
    if form.get("paye") not in ("0", "1"):
        return {"ok": False, "erreur": "Demande illisible."}
    try:
        demandes = _demandes(form.get("va"))
        r = cocher(du, au, demandes, form.get("paye") == "1", par, jour)
    except Refus as e:
        return {"ok": False, "erreur": str(e)}
    lot, _encours = lecture(du, au)
    adresses = sv.paiements()
    s = str(form.get("s") or "tous")
    toutes = lignes(lot or {}, payes(du, au) or {}, adresses)
    ici = [x for x in toutes if s not in st._PAR_CODE or x["code"] == s]
    touches = {k for k, _c, _a in demandes}
    return {"ok": True, "refus": r["refus"],
            "dit": f"{r['faits']} VA " + ("marqués payés ✓" if form.get("paye") == "1" else "remis à payer"),
            "haut": haut_html(ici, partis_depuis(du, lot, s), adresses is not None),
            "lignes": {x["k"]: ligne_html(x) for x in toutes if x["k"] in touches}}


def installer(app: Any, connecte: Callable[[], bool], admin: Callable[[], bool],
              proprietaire: Callable[[], bool]) -> None:
    """La route, posée ici pour que web_upload.py n'ait qu'une ligne. Rien
    dans _RESTRICTED_WRITE_ALLOW : un rôle restreint est refusé par défaut au
    before_request, et revérifié ici, comme /trust/liens/adresse."""
    from flask import Response, jsonify, redirect, request, session

    def _entetes(r):
        r.headers["Cache-Control"] = "no-store"
        r.headers["X-Robots-Tag"] = "noindex, nofollow"
        r.headers["Referrer-Policy"] = "no-referrer"
        return r

    @app.route(CHEMIN, methods=["GET", "POST"])
    def trust_liens_paie():
        poste = request.method == "POST"
        if not connecte() and not poste:
            return redirect("/")
        if not connecte() or not admin() or not visible(proprietaire()):
            if poste:
                return _entetes(jsonify({"ok": False, "erreur": "Réservé à l'administration."})), 403
            return _entetes(Response("Réservé à l'administration.", status=403, mimetype="text/plain"))
        if not poste:
            return _entetes(Response(page(request.args), mimetype="text/html"))
        if (request.headers.get("Sec-Fetch-Site") or "same-origin") not in ("same-origin", "none"):
            return _entetes(jsonify({"ok": False, "erreur": "Envoi refusé : il ne vient pas de la page."})), 403
        r = repondre(request.form, str(session.get("username") or "admin"))
        return _entetes(jsonify(r)), (200 if r["ok"] else 409)
