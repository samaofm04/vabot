"""Fenêtres AdsPower sur youl4b.com/adspower et youl4b.com/gologin (admins seulement).

/gologin montre le groupe AdsPower « GoLogin » (copies des profils GoLogin, 24/12) et
/adspower les profils ChatNow : même page, même relais, seuls la liste et le bouton Proxy changent
(plusieurs proxys répartis côté ChatNow, un proxy par model côté GoLogin).

/adspower/<application> montre une autre application (Tchatche, 25/12) : son groupe AdsPower à elle,
sa page d'accueil à elle. La liste est dans data/adspower_apps.json, le bouton ＋ en ajoute.

AdsPower et ses navigateurs tournent sur le Mac du propriétaire. Le site ne les
voit qu'à travers un relais (~/Documents/ADSPOWER-chatnow/relais.mjs, Mac
127.0.0.1:3611) joint par un tunnel SSH inverse (VPS 127.0.0.1:43011). Le relais
garde la clé AdsPower : elle ne passe jamais par ce serveur.

Ce module ne fait que relayer, après contrôle admin, en ajoutant le secret
partagé `X-Ads-Gate` (data/adspower_relais.secret) — sans lui, n'importe quel
processus du VPS aurait pu piloter les navigateurs par le tunnel.

L'image arrive par « attente longue » (/image?apres=<n> rend la prochaine image
ou 204 au bout de 2 s) plutôt que par un flux MJPEG : Cloudflare et nginx
gardent parfois un flux en mémoire tampon, une suite de petites réponses jamais.
"""
import hashlib
import hmac
import html
import json
import os
import re
import time
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

import safe_json

RELAIS = os.environ.get("ADSPOWER_RELAIS", "http://127.0.0.1:43011")
SECRET = Path("data") / "adspower_relais.secret"
# Le CRM des convs ChatNow lit avec les MEMES proxys, mais garde sa propre copie : sans
# cet envoi, changer les proxys des profils laissait la lecture des convs sur les anciens.
CRM = os.environ.get("CONVS_CHATNOW", "http://127.0.0.1:8795")

# Ce que la page a le droit de demander au relais, et le délai de chacun.
# /lancer attend qu'AdsPower ait ouvert le navigateur (jusqu'à ~1 min au premier lancement).
_OPS_GET = {"proxys": 45, "profils": 30, "onglets": 10, "image": 6, "miniature": 12}
# /creer crée le profil puis le lance : deux attentes AdsPower à la suite.
# /rotation demande une nouvelle IP à HexaProxy pour le proxy du profil choisi.
# /proxys teste la liste (20 s au plus) puis répartit les profils ChatNow dessus.
# /reconnecter rend tout de suite : la reconnexion continue sur le Mac et se lit dans /profils.
_OPS_POST = {"reconnecter": 30, "proxys": 95, "proxy-profil": 75, "supprimer": 60, "rotation": 70, "creer": 150, "lancer": 90, "fermer": 30, "entree": 10, "aller": 15, "retour": 10,
             "avant": 10, "recharger": 10, "nouvel-onglet": 15, "fermer-onglet": 10}


APPS = Path("data") / "adspower_apps.json"
APPS_DEPART = [{"cle": "tchatche", "nom": "Tchatche", "url": "https://www.tchatche.com/account/register"}]


def lire_apps():
    """Les applications en plus de ChatNow. Fichier absent : la liste de depart."""
    try:
        l = json.loads(APPS.read_text(encoding="utf-8"))
        return [a for a in l if a.get("cle") and a.get("nom") and a.get("url")]
    except FileNotFoundError:
        return [dict(a) for a in APPS_DEPART]


def ajouter_app(nom, url):
    """Rend l'application ajoutee, ou leve ValueError avec le message a afficher."""
    nom, url = " ".join(str(nom or "").split()), str(url or "").strip()
    if not re.fullmatch(r"[^\W_][\w .-]{0,29}", nom):
        raise ValueError("nom invalide : 30 lettres ou chiffres au plus")
    if not re.match(r"https?://", url):
        url = "https://" + url
    u = urlsplit(url)
    if u.scheme != "https" or not re.fullmatch(r"([a-z0-9-]+\.)+[a-z]{2,}", u.netloc.lower()):
        raise ValueError("adresse invalide : il faut l'adresse du site, par exemple https://www.tchatche.com")
    cle = re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFD", nom).encode("ascii", "ignore").decode().lower()).strip("-")
    l = lire_apps()
    if not cle or cle in ("api", "chatnow", "gologin") or any(a["cle"] == cle for a in l):
        raise ValueError("cette application existe déjà")
    if len(l) >= 12:
        raise ValueError("12 applications au plus")
    a = {"cle": cle, "nom": nom, "url": url}
    safe_json.write(APPS, l + [a])
    return a


def page(cle=""):
    """La meme page pour chaque application ; cle vide = ChatNow, « gologin » = GoLogin, None si inconnue."""
    apps = lire_apps()
    ici = next((a for a in apps if a["cle"] == cle), None)
    if cle not in ("", "gologin") and not ici:
        return None
    nom = ici["nom"] if ici else "GoLogin" if cle else "ChatNow"
    onglets = [("", "/adspower", "ChatNow")] + [(a["cle"], "/adspower/" + a["cle"], a["nom"]) for a in apps] + [("gologin", "/gologin", "GoLogin")]
    nav = "".join(f'<a href="{u}"{" class=" + chr(34) + "ici" + chr(34) if c == cle else ""}>{html.escape(n)}</a>' for c, u, n in onglets)
    info = json.dumps({"cle": ici["cle"] if ici else "", "nom": nom, "autres": [a["nom"] for a in apps]}, ensure_ascii=False).replace("<", "\\u003c")
    return (PAGE.replace("@@CLASSE@@", "gl" if cle == "gologin" else "ap" if ici else "").replace("@@NAV@@", nav)
            .replace("@@APP@@", info).replace("@@NOM@@", html.escape(nom)))


def register(app, h):
    from flask import Response, jsonify, redirect, request
    import requests
    from requests.adapters import HTTPAdapter

    # Connexions gardees ouvertes vers le Mac : une neuve par image ou par clic coutait
    # un aller-retour de tunnel en plus.
    relais = requests.Session()
    relais.mount("http://", HTTPAdapter(pool_connections=1, pool_maxsize=16))

    def _ok():
        return h["is_auth"]() and h["is_admin"]()

    @app.route("/adspower")
    def adspower_page():
        if not _ok():
            return redirect("/")
        return Response(page(), mimetype="text/html")

    @app.route("/adspower/<cle>")
    def adspower_app_page(cle):
        if not _ok():
            return redirect("/")
        p = page(cle) if cle != "gologin" else None
        return Response(p, mimetype="text/html") if p else redirect("/adspower")

    @app.route("/gologin")
    def gologin_page():
        if not _ok():
            return redirect("/")
        return Response(page("gologin"), mimetype="text/html")

    def _comptes_crm():
        """Comptes ChatNow vus par le serveur des convs, {uid: (nom, tombe)} ; None s'il ne repond pas."""
        try:
            l = requests.get(f"{CRM}/comptes", timeout=8).json()["comptes"]
        except (requests.RequestException, ValueError, KeyError):
            return None
        return {c["uid"]: (c.get("nom") or "", "refus" in ((c.get("lecteur") or {}).get("statut") or "")) for c in l}

    @app.route("/adspower/api/<op>", methods=["GET", "POST"])
    def adspower_api(op):
        if not _ok():
            return jsonify({"ok": False, "erreur": "réservé aux admins"}), 403
        if op == "jeton" and request.method == "GET":
            # Laisse la page ouverte sur le Mac d'AdsPower parler au relais sans passer par ici.
            try:
                gate = SECRET.read_text().strip()
            except OSError:
                return jsonify({"ok": False, "erreur": "secret du relais absent"}), 503
            fin = str(int(time.time()) + 3600)
            sig = hmac.new(gate.encode(), f"direct:{fin}".encode(), hashlib.sha256).hexdigest()
            rep = jsonify({"ok": True, "jeton": f"{fin}.{sig}"})
            rep.headers["Cache-Control"] = "no-store"
            return rep
        if op == "apps" and request.method == "POST":
            d = request.get_json(silent=True) or {}
            if d.get("retirer"):
                # L'onglet seulement : les profils restent dans AdsPower et reviennent si on le remet.
                safe_json.write(APPS, [a for a in lire_apps() if a["cle"] != d["retirer"]])
                return jsonify({"ok": True})
            try:
                return jsonify({"ok": True, "cle": ajouter_app(d.get("nom"), d.get("url"))["cle"]})
            except ValueError as e:
                return jsonify({"ok": False, "erreur": str(e)}), 400
        delais = _OPS_POST if request.method == "POST" else _OPS_GET
        if op not in delais:
            return jsonify({"ok": False, "erreur": "opération inconnue"}), 404
        try:
            gate = SECRET.read_text().strip()
        except OSError:
            # Sans secret, le relais refuserait tout : autant le dire tout de suite.
            return jsonify({"ok": False, "erreur": "secret du relais absent sur le serveur (data/adspower_relais.secret)"}), 503
        corps = (request.get_json(silent=True) or {}) if request.method == "POST" else None
        if op in ("lancer", "creer"):
            # Groupe et adresse viennent de notre liste, jamais de la page.
            cle = corps.pop("app", "")
            corps.pop("groupe", None), corps.pop("accueil", None)
            if cle:
                a = next((a for a in lire_apps() if a["cle"] == cle), None)
                if not a:
                    return jsonify({"ok": False, "erreur": "application inconnue : rechargez la page"}), 404
                corps.update(groupe=a["nom"], accueil=a["url"])
        if op == "reconnecter":
            # Seul le serveur des convs sait quels comptes ChatNow a refuses : la page ne choisit pas la liste.
            crm = _comptes_crm()
            if crm is None:
                return jsonify({"ok": False, "erreur": "le serveur des convs ChatNow ne répond pas"}), 502
            corps = {"noms": {u: n for u, (n, _) in crm.items()},
                     **({"id": corps["id"]} if corps.get("id") else {"uids": [u for u, (_, t) in crm.items() if t]})}
        try:
            r = relais.request(
                request.method, f"{RELAIS}/{op}",
                params=request.args if request.method == "GET" else None,
                json=corps,
                headers={"X-Ads-Gate": gate}, timeout=delais[op],
            )
        except requests.RequestException:
            return jsonify({"ok": False, "erreur": "Le Mac ne répond pas : tunnel coupé, relais arrêté ou Mac en veille"}), 502
        if op == "profils" and r.ok:
            rep, crm = r.json(), _comptes_crm()
            for p in rep.get("profils", []):
                c = p.get("compte")
                if c and crm and c["uid"] in crm:
                    c["nom"], c["tombe"] = c["nom"] or crm[c["uid"]][0], crm[c["uid"]][1]
            return jsonify(rep)
        if op == "proxys" and request.method == "POST" and r.ok:
            # Pose chez AdsPower : on le donne aussi au CRM, et on dit si ca rate.
            rep = r.json()
            try:
                c = requests.post(f"{CRM}/admin/proxys", timeout=10, headers={"X-CRM": "1"},
                                  json={"proxys": (request.get_json(silent=True) or {}).get("proxys", ""),
                                        "vivants": [f"{p['hote']}:{p['port']}" for p in rep.get("proxys", []) if p.get("ip")]})
                rep["crm"] = bool(c.ok)
            except requests.RequestException:
                rep["crm"] = False
            return jsonify(rep)
        out = Response(r.content, status=r.status_code,
                       mimetype=r.headers.get("Content-Type", "application/json"))
        for k in ("X-Seq", "X-Taille"):
            if k in r.headers:
                out.headers[k] = r.headers[k]
        out.headers["Cache-Control"] = "no-store"
        out.headers["X-Accel-Buffering"] = "no"
        return out


PAGE = r"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AdsPower @@NOM@@ · YouLab</title>
<style>
/* La DA YouLab : memes valeurs que watchdog_da.py (fonds presque noirs, un seul accent, le bleu ;
   vert et rouge disent un etat, jamais un decor). */
:root{color-scheme:dark;--bg:#0f0f0f;--rail:#0a0a0a;--pan:#1a1a1a;--pan2:#1f1f1f;--creux:#0f0f0f;--bd:#2a2a2a;--bd2:#3a3a3a;--tx:#eee;--tx2:#aaa;--mut:#888;--ok:#4ade80;--off:#555;--acc:#3b82f6;--acc2:#2563eb;--clair:#60a5fa;--err:#f87171;--sel:linear-gradient(135deg,rgba(59,130,246,.15),rgba(168,85,247,.10))}
*{box-sizing:border-box}[hidden]{display:none!important}html,body{height:100%}
body{margin:0;background:var(--bg);color:var(--tx);letter-spacing:-.01em;font:14px/1.45 Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}
:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
.top{display:flex;align-items:center;gap:12px;padding:0 16px;border-bottom:1px solid var(--bd);background:var(--rail);height:56px}
.logo{width:32px;height:32px;border-radius:8px;display:grid;place-items:center;flex:none;background:var(--sel);box-shadow:0 0 0 1px rgba(59,130,246,.2) inset}
.logo i{width:10px;height:10px;border-radius:50%;background:var(--acc)}
.top b{font-size:16px;font-weight:700;letter-spacing:-.3px;white-space:nowrap}.top a{color:var(--tx2);text-decoration:none;font-size:13px;font-weight:600}.top a:hover{color:var(--tx)}
.pill{font-size:12px;font-weight:650;padding:3px 10px;border-radius:99px;background:rgba(136,136,136,.14);color:var(--tx2);white-space:nowrap}
.pill.ok{background:rgba(74,222,128,.12);color:var(--ok)}.pill.ko{background:rgba(248,113,113,.14);color:var(--err)}
.wrap{display:grid;grid-template-columns:280px minmax(0,1fr);height:calc(100% - 56px)}
.side{border-right:1px solid var(--pan);background:var(--rail);padding:14px 12px;overflow:auto;scrollbar-width:thin;scrollbar-color:#333 transparent}
.pages{display:flex;gap:4px;background:var(--creux);border-radius:8px;padding:3px}.top .pages a{display:block;padding:5px 12px;border-radius:6px;color:var(--tx2);text-decoration:none;font-weight:700}.top .pages a.ici{background:#2f6fed;color:#fff}
@media(min-width:761px){.wrap{grid-template-columns:330px minmax(0,1fr)}}
.gl #b-ip,.gl #b-creer,.gl #b-reco,.gl .rot,.gl #px-l{display:none}body:not(.gl) #px-t,body:not(.gl) label[for=px-t]{display:none}
.px-r{display:flex;gap:10px;padding:8px 0;border-top:1px solid var(--bd);font-size:13px}.px-r b{width:16px}.px-r span:nth-child(2){flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis}.px-r .ko{color:var(--err)}#px-l{margin-top:10px}#px-m6{height:96px}.s .al{color:var(--err)}
.side h4{margin:16px 8px 6px;color:var(--mut);font-size:12px;font-weight:700}
.p{display:flex;gap:10px;align-items:center;padding:8px;border-radius:8px;cursor:pointer;margin-bottom:2px}
.p:hover{background:#141414}.p.on{background:var(--sel);box-shadow:0 0 0 1px rgba(59,130,246,.2) inset}.p.on .n{color:var(--clair)}
.th{width:64px;height:40px;border-radius:6px;background:var(--pan);flex:none;border:1px solid var(--bd);object-fit:cover}
.p .n{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.p .s{font-size:12px;color:var(--mut);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.p .info{min-width:0;flex:1}
.dot{display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:5px;vertical-align:middle;background:var(--off)}
.dot.ok{background:var(--ok)}
.btn{border:1px solid var(--bd2);background:var(--pan2);color:var(--tx);border-radius:8px;min-height:34px;padding:0 12px;font:inherit;font-size:13px;font-weight:600;cursor:pointer;white-space:nowrap;transition:background .15s,border-color .15s}
.btn:hover{border-color:#555}.btn:disabled{opacity:.5;cursor:wait}.btn.rd{color:var(--err)}.btn.rd:hover{border-color:var(--err)}
.btn.fort{background:var(--acc);border-color:var(--acc);color:#fff}.btn.fort:hover{background:var(--acc2);border-color:var(--acc2)}
.p .btn{padding:0 9px}
.main{display:flex;flex-direction:column;min-width:0;min-height:0}
.tabs{display:flex;gap:4px;padding:8px 12px 0;background:var(--rail);overflow-x:auto;scrollbar-width:none}
.tab{display:flex;gap:6px;align-items:center;padding:7px 12px;border-radius:8px 8px 0 0;color:var(--tx2);font-size:12.5px;font-weight:600;max-width:220px;cursor:pointer;flex:none}
.tab:hover{background:#141414}.tab span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tab.on{background:var(--pan);color:var(--tx);box-shadow:0 2px 0 var(--acc) inset}.tab i{font-style:normal;opacity:.6}.tab i:hover{opacity:1}
.bar{display:flex;gap:8px;align-items:center;padding:9px 12px;border-bottom:1px solid var(--bd);background:var(--pan)}
.url{flex:1;min-width:0;min-height:34px;background:var(--creux);border:1px solid #333;border-radius:6px;padding:0 12px;color:var(--tx);font:inherit}
.url:focus,dialog textarea:focus{outline:none;border-color:var(--acc);box-shadow:0 0 0 3px rgba(59,130,246,.15)}
.screen{flex:1;display:flex;align-items:center;justify-content:center;padding:14px;min-height:0;position:relative;outline:none}
.screen img{max-width:100%;max-height:100%;border-radius:8px;box-shadow:0 0 0 1px var(--bd);cursor:default;user-select:none;-webkit-user-drag:none}
.screen:focus img{box-shadow:0 0 0 2px var(--acc)}
.vide{color:var(--mut);text-align:center;max-width:420px}
.live{position:absolute;top:22px;right:26px;background:#000b;color:var(--ok);font-weight:650;padding:3px 10px;border-radius:99px;font-size:12px}
.foot{display:flex;gap:16px;padding:8px 14px;color:var(--mut);font-size:12.5px;border-top:1px solid var(--bd);background:var(--rail);flex-wrap:wrap}
.err{color:var(--err)}
dialog{background:var(--pan);color:var(--tx);border:1px solid var(--bd);border-radius:12px;padding:20px;width:min(520px,92vw)}dialog::backdrop{background:#000a}
dialog h3{margin:0 0 6px;font-size:18px;letter-spacing:-.3px}dialog label{display:block;margin:14px 0 6px;font-weight:600;font-size:13px}dialog label span{color:var(--mut);font-weight:400}dialog input.url{width:100%;min-height:40px}
.px-e{margin:0;color:var(--tx2)}#px-m{margin-top:12px;min-height:20px}.px-e.err{color:var(--err)}.px-e.bon{color:var(--ok)}.px-b{margin:14px 0 0;text-align:right}
.cap{border:0;font-family:inherit;cursor:pointer;min-height:28px}
#dnt{width:min(580px,94vw)}.nt-r{width:100%;accent-color:var(--err);height:28px;cursor:pointer}
.nt-l{max-height:44vh;overflow:auto;border:1px solid var(--bd);border-radius:8px;margin-top:6px}
dialog label.nt-p{display:flex;gap:10px;align-items:center;margin:0;padding:8px 10px;border-bottom:1px solid var(--bd);font-weight:400;font-size:13px;cursor:pointer}
dialog label.nt-p:last-child{border-bottom:0}dialog label.nt-p.on{background:rgba(248,113,113,.14)}
.nt-p input{accent-color:var(--err);width:16px;height:16px;flex:none}.nt-p i{font-style:normal;color:var(--mut);width:30px;text-align:right;flex:none;font-variant-numeric:tabular-nums}
.nt-p strong{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:600}dialog label.nt-p span{font-size:12px;white-space:nowrap}
.nt-p em{font-style:normal;font-size:11px;font-weight:700;color:var(--ok);flex:none}
.gl #b-net,.ap #b-px{display:none}.pages{overflow-x:auto;scrollbar-width:none}#b-app{border:0;background:none;color:var(--tx2);font:inherit;font-weight:700;padding:5px 10px;border-radius:6px;cursor:pointer}#b-app:hover{color:var(--tx)}.top .pages a{white-space:nowrap}
dialog textarea{width:100%;height:140px;background:var(--creux);color:var(--tx);border:1px solid #333;border-radius:6px;padding:10px 12px;font:inherit}
@media(max-width:760px){.wrap{grid-template-columns:minmax(0,1fr);grid-template-rows:auto minmax(0,1fr)}.side{max-height:190px;border-right:0;border-bottom:1px solid var(--bd)}.top{gap:8px;padding:0 10px}.top a,.top .logo{display:none}.top b{font-size:14px;overflow:hidden;text-overflow:ellipsis}.top .btn{padding:0 8px;font-size:12px}#etat{display:none}body{display:flex;flex-direction:column}.top{height:auto;flex-wrap:wrap;padding-top:8px;padding-bottom:8px}.top>span[style]{display:none}.wrap{flex:1;min-height:0;height:auto}dialog label.nt-p{flex-wrap:wrap}dialog label.nt-p span{order:9;flex-basis:100%;padding-left:66px;font-size:11px}.bar{flex-wrap:wrap}.url{order:9;flex-basis:100%}}
</style></head><body class="@@CLASSE@@">
<div class="top"><span class="logo"><i></i></span><b>AdsPower @@NOM@@</b><nav class="pages">@@NAV@@<button id="b-app" title="Ajouter une application" aria-label="Ajouter une application">＋</button></nav><span id="etat" class="pill">…</span><span style="flex:1"></span>
<a href="/">← Dashboard</a><button class="btn" id="b-px" title="Voir ou remplacer les proxys des profils">🌐 Proxy</button> <button class="btn" id="b-ip" title="Nouvelle IP pour le proxy du profil choisi">🔄 Changer d'IP</button> <button class="btn" id="b-net" title="Supprimer plusieurs profils d’un coup">🧹<span class="mot"> Nettoyer</span></button> <button class="btn" id="maj" title="Recharger la liste">⟳</button> <button class="pill cap" id="b-cap" title="Profils AdsPower et profils ouverts. Cliquez pour indiquer la limite de votre forfait.">…</button></div>
<div class="wrap">
 <aside class="side"><button class="btn fort" id="b-creer" style="width:100%">➕ Nouveau compte @@NOM@@</button><button class="btn" id="b-reco" style="width:100%;margin-top:8px" hidden></button><div id="liste"></div></aside>
 <section class="main">
  <div class="tabs" id="tabs"></div>
  <div class="bar">
   <button class="btn" id="b-ret" title="Précédent">←</button><button class="btn" id="b-av" title="Suivant">→</button><button class="btn" id="b-rec" title="Recharger">⟳</button>
   <input class="url" id="url" placeholder="Adresse" autocomplete="off">
   <button class="btn" id="b-col" title="Coller un texte dans le champ sélectionné">⌨️ Coller</button>
   <button class="btn rd" id="b-fer">■ Fermer le profil</button>
  </div>
  <div class="screen" id="screen" tabindex="0"><div class="vide" id="vide">Choisissez un profil à gauche.</div><img id="img" alt="" hidden><span class="live" id="live" hidden></span></div>
  <div class="foot"><span>Cliquez sur l'image puis tapez : clavier, clic et molette vont au profil.</span><span id="msg"></span></div>
 </section>
</div>
<dialog id="dlg"><form method="dialog"><p style="margin-top:0">Texte à coller dans le champ sélectionné du profil :</p>
<textarea id="dlg-t"></textarea><p style="text-align:right;margin-bottom:0"><button class="btn" value="">Annuler</button> <button class="btn fort" value="ok">Coller</button></p></form></dialog>
<dialog id="dnt"><h3>Supprimer des profils</h3><p class="px-e">Du plus ancien au plus récent. Montez le curseur, puis cochez ou décochez. Le curseur ne prend pas les profils ouverts.</p>
<label for="nt-r" id="nt-t"></label><input type="range" class="nt-r" id="nt-r" min="0" value="0"><div class="nt-l" id="nt-l"></div>
<p id="nt-m" class="px-e" role="status" style="margin-top:10px"></p>
<p class="px-b"><button class="btn" type="button" id="nt-x">Fermer</button> <button class="btn rd" type="button" id="nt-ok">Supprimer</button></p></dialog>
<dialog id="dpx"><h3>Proxys HexaProxy</h3><p id="px-etat" class="px-e">…</p><div id="px-l"></div>
<form id="px-f"><label for="px-t">Nouveau proxy</label><input class="url" id="px-t" placeholder="hôte:port:utilisateur:mot de passe" autocomplete="off" spellcheck="false">
<div class="rot"><label for="px-m6">Remplacer la liste <span>(facultatif : un proxy par ligne, vide = on garde les actuels)</span></label><textarea id="px-m6" placeholder="hôte:port:utilisateur:mot de passe" autocomplete="off" spellcheck="false"></textarea>
</div><p id="px-m" class="px-e" role="status"></p>
<p class="px-b"><button class="btn" type="button" id="px-x">Fermer</button> <button class="btn fort" id="px-ok">Tester et appliquer</button></p></form></dialog>
<script>
(function(){
var $=function(i){return document.getElementById(i)};
var GL=document.body.className==='gl',APP=@@APP@@;
var S={profils:[],id:null,tid:null,onglets:[],seq:0,gen:0,url:null};
function msg(t,err){var m=$('msg');m.textContent=t||'';m.className=err?'err':'';}
function etat(t,c){var e=$('etat');e.textContent=t;e.className='pill '+(c||'');}
function api(op,body,q){
  var u='/adspower/api/'+op+(q?'?'+new URLSearchParams(q):'');
  var o=body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{};
  o.credentials='same-origin';
  return fetch(u,o).then(function(r){return r.json().catch(function(){return {ok:false,erreur:'réponse illisible ('+r.status+')'}})})
   .then(function(j){if(!j.ok)throw new Error(j.erreur||'erreur');return j;});
}
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}

/* ---- liste des profils ---- */
function charger(){
  return api('profils').then(function(j){S.tous=j.profils;compteur();S.profils=j.profils.filter(function(p){return GL?p.groupe==='GoLogin':APP.cle?p.groupe===APP.nom:p.groupe!=='GoLogin'&&APP.autres.indexOf(p.groupe)<0});etat('● Mac relié','ok');rendreListe();})
   .catch(function(e){etat('Mac injoignable','ko');$('b-cap').textContent='—';$('liste').innerHTML='<p class="err" style="padding:8px">'+esc(e.message)+'</p>';});
}
function rendreListe(){
  var g={};S.profils.forEach(function(p){(g[p.groupe||'Sans groupe']=g[p.groupe||'Sans groupe']||[]).push(p)});
  var h='',ts=Date.now();
  Object.keys(g).sort(function(a,b){return a==='Sans groupe'?1:b==='Sans groupe'?-1:a.localeCompare(b)}).forEach(function(k){
    h+='<h4>'+esc(k)+'</h4>';
    g[k].forEach(function(p){
      var th=p.ouvert?'<img class="th" src="/adspower/api/miniature?id='+p.id+'&t='+Math.floor(ts/15000)+'" onerror="this.style.visibility=\'hidden\'">':'<div class="th"></div>';
      h+='<div class="p'+(p.id===S.id?' on':'')+'" data-id="'+p.id+'">'+th+'<div class="info"><div class="n">'+esc(p.nom||p.id)+'</div><div class="s">'+recoTexte(p)+'</div><div class="s"><span class="dot'+(p.ouvert?' ok':'')+'"></span>'+(GL&&p.proxy&&p.proxy.etat!=='ok'?(p.ouvert?'Ouvert · ':'')+'<span class="al">'+(p.proxy.etat==='mdp'?'mot de passe manquant':'sans proxy')+'</span>':(p.ouvert?'Ouvert':'Fermé')+(GL||!p.proxy?' · '+esc(p.id):p.proxy.n?' · proxy '+p.proxy.n:' · <span class="al">hors liste de proxys</span>'))+'</div></div>'
        +(p.ouvert?'':'<button class="btn" data-lancer="'+p.id+'" title="Lancer">▶</button>')
        +'<button class="btn rd" data-suppr="'+p.id+'" title="Supprimer ce profil">🗑</button></div>';
    });
  });
  h=h||'<p class="vide" style="padding:8px">Aucun profil.</p>'+(APP.cle?'<p style="text-align:center;margin:0"><button class="btn" data-retirer="1">Retirer cet onglet</button></p>':'');
  if(h!==S.listeH){S.listeH=h;$('liste').innerHTML=h;}
  var tb=S.profils.filter(function(p){return p.compte&&p.compte.tombe&&p.compte.mail&&!recoOccupe(p)}).length,oc=S.profils.filter(recoOccupe).length,b=$('b-reco');
  b.hidden=!tb&&!oc;b.disabled=!tb;b.textContent=oc?'🔑 Reconnexion en cours : '+oc:'🔑 Reconnecter les comptes tombés ('+tb+')';
}
// Reconnexion ChatNow : le Mac suit le lien reçu par mail en arrière-plan, rien ne s'ouvre à l'écran.
function recoOccupe(p){var r=p.compte&&p.compte.reco;return !!r&&(r.etat==='attente'||r.etat==='cours');}
function recoTexte(p){
  var c=p.compte;if(!c||!c.nom)return '';var r=c.reco||{};
  if(recoOccupe(p))return esc(c.nom)+(r.etat==='cours'?' · reconnexion… ':' · en file ');
  if(!c.tombe)return esc(c.nom)+' ';
  return '<span class="al" title="'+esc(r.etat==='rate'?r.msg:c.mail?'ChatNow a déconnecté ce compte':'Pas de mail enregistré : à reconnecter à la main')+'">'+esc(c.nom)+(r.etat==='rate'?' · essai raté':c.mail?' · déconnecté':' · sans mail')+'</span> ';
}
function reconnecter(){
  msg('Reconnexion demandée…');
  api('reconnecter',{}).then(function(j){msg(j.n?j.n+' compte'+(j.n>1?'s':'')+' en reconnexion, environ 40 secondes chacun.':'Aucun compte à reconnecter.');return charger();})
   .catch(function(e){msg(e.message,true);});
}
$('b-reco').onclick=function(){reconnecter();};
$('b-app').onclick=function(){
  var n=prompt('Nom de l’application :','');if(!n||!n.trim())return;
  var u=prompt('Adresse de sa page d’inscription :','https://');if(!u||u.trim()==='https://')return;
  api('apps',{nom:n,url:u}).then(function(j){location.href='/adspower/'+j.cle;}).catch(function(e){msg(e.message,true);});
};
$('liste').addEventListener('click',function(e){
  if(e.target.closest('[data-retirer]')){if(confirm('Retirer l’onglet '+APP.nom+' ?'))api('apps',{retirer:APP.cle}).then(function(){location.href='/adspower';}).catch(function(x){msg(x.message,true);});return;}
  var l=e.target.closest('[data-lancer]');
  if(l){e.stopPropagation();lancer(l.getAttribute('data-lancer'),l);return;}
  var d=e.target.closest('[data-suppr]');
  if(d){e.stopPropagation();supprimer(d.getAttribute('data-suppr'),d);return;}
  var p=e.target.closest('.p');if(p)choisir(p.getAttribute('data-id'));
});
function lancer(id,b){
  var q=S.profils.filter(function(x){return x.id===id})[0];
  // Sans proxy, le site visité verrait l'adresse du Mac : on prévient avant, pas après.
  if(GL&&q&&q.proxy&&q.proxy.etat==='aucun'&&!confirm('« '+q.nom+' » n’a pas de proxy : il sortira avec l’adresse du Mac. Ouvrir quand même ?'))return;
  b.disabled=true;b.textContent='…';msg('Lancement du profil… (jusqu’à une minute)');
  api('lancer',{id:id,app:APP.cle}).then(function(j){msg(j.proxy?'Son proxy ne répondait plus : le profil est passé sur le proxy '+j.proxy+'.':'Profil lancé.');return charger();}).then(function(){choisir(id);})
   .catch(function(e){msg(e.message,true);b.disabled=false;b.textContent='▶';});
}
// Supprime le profil AdsPower (fermé d'abord) : ses cookies partent avec, le compte ChatNow reste dans le CRM.
function supprimer(id,b){
  var p=S.profils.filter(function(x){return x.id===id})[0];
  if(!confirm('Supprimer le profil « '+((p&&p.nom)||id)+' » d’AdsPower ? La fenêtre est fermée et le profil retiré.'))return;
  b.disabled=true;b.textContent='…';
  api('supprimer',{id:id}).then(function(){msg('Profil supprimé.');if(S.id===id){S.id=null;S.gen++;montrer(null,'Choisissez un profil à gauche.');$('tabs').innerHTML='';S.tabsH='';}return charger();})
   .catch(function(e){msg(e.message,true);b.disabled=false;b.textContent='🗑';});
}
function profil(){return S.profils.filter(function(p){return p.id===S.id})[0];}

/* ---- compteur : tous les profils du compte (la limite du forfait porte sur ChatNow et GoLogin ensemble) ---- */
// AdsPower ne donne pas la limite par son API : on la saisit une fois, elle reste dans ce navigateur.
function limite(){try{return +localStorage.getItem('ads-limite')||0}catch(e){return 0}}
function compteur(){
  var t=S.tous||[],n=t.length,o=t.filter(function(p){return p.ouvert}).length,max=limite(),e=$('b-cap');
  e.innerHTML=n+' / '+(max||'?')+'<span class="mot"> profils</span> · '+o+' <span class="mot">ouvert'+(o>1?'s':'')+'</span>';
  e.className='pill cap'+(max&&n>=max?' ko':'');
}
$('b-cap').onclick=function(){
  var v=prompt('Combien de profils permet votre forfait AdsPower ?',limite()||'');if(v===null)return;
  v=parseInt(v,10);try{if(v>0)localStorage.setItem('ads-limite',v);else localStorage.removeItem('ads-limite');}catch(e){}
  compteur();
};

/* ---- nettoyer : plusieurs profils d'un coup, du plus ancien au plus récent ---- */
var NT={liste:[],coche:{},encours:false,stop:false};
function jour(t){return t?new Date(t*1000).toLocaleDateString('fr-FR',{day:'2-digit',month:'2-digit'}):'';}
function ntChoisis(){return NT.liste.filter(function(p){return NT.coche[p.id]});}
function ntRendre(){
  $('nt-l').innerHTML=NT.liste.map(function(p){
    var on=!!NT.coche[p.id],d=p.cree?'créé le '+jour(p.cree)+' · '+(p.vu?'ouvert le '+jour(p.vu):'jamais ouvert'):'';
    return '<label class="nt-p'+(on?' on':'')+'"><input type="checkbox" data-nt="'+p.id+'"'+(on?' checked':'')+(NT.encours?' disabled':'')+'><i>'+esc(p.numero)+'</i><strong>'+esc(p.nom||p.id)+'</strong><span>'+d+'</span>'+(p.ouvert?'<em>ouvert</em>':'')+'</label>';
  }).join('')||'<p class="px-e" style="padding:10px">Aucun profil.</p>';
  ntBouton();
}
function ntBouton(){
  var n=ntChoisis().length,b=$('nt-ok'),k=+$('nt-r').value;
  b.textContent=n?'Supprimer '+n+' profil'+(n>1?'s':''):'Supprimer';b.disabled=!n||NT.encours;$('nt-r').disabled=NT.encours;
  $('nt-t').textContent='Curseur : '+(k?(k>1?'les '+k+' plus anciens':'le plus ancien'):'aucun');
  if(!NT.encours){var o=ntChoisis().filter(function(p){return p.ouvert}).length;
    $('nt-m').className='px-e'+(o?' err':'');$('nt-m').textContent=o?o+' profil'+(o>1?'s ouverts sont cochés : leur fenêtre sera fermée.':' ouvert est coché : sa fenêtre sera fermée.'):'';}
}
$('b-net').onclick=function(){
  if(!NT.encours){
    NT.coche={};
    NT.liste=S.profils.slice().sort(function(a,b){return (a.cree||0)-(b.cree||0)||(+a.numero||0)-(+b.numero||0);});
    $('nt-r').max=NT.liste.filter(function(p){return !p.ouvert}).length;$('nt-r').value=0;ntRendre();
  }
  $('dnt').showModal();
};
$('nt-r').addEventListener('input',function(){
  var l=NT.liste.filter(function(p){return !p.ouvert}).slice(0,+this.value);
  NT.coche={};l.forEach(function(p){NT.coche[p.id]=1;});ntRendre();
  var dernier=l.length&&$('nt-l').querySelector('[data-nt="'+l[l.length-1].id+'"]');
  if(dernier)dernier.parentNode.scrollIntoView({block:'nearest'});
});
$('nt-l').addEventListener('change',function(e){
  var c=e.target.closest('[data-nt]');if(!c)return;
  if(c.checked)NT.coche[c.getAttribute('data-nt')]=1;else delete NT.coche[c.getAttribute('data-nt')];
  c.parentNode.classList.toggle('on',c.checked);ntBouton();
});
$('nt-x').onclick=function(){
  if(!NT.encours){$('dnt').close();return;}
  NT.stop=true;$('nt-m').textContent='Arrêt après le profil en cours…';
};
// Fenêtre fermée (Échap compris) pendant la suppression : on s'arrête, on ne continue pas dans son dos.
$('dnt').addEventListener('close',function(){if(NT.encours)NT.stop=true;});
$('nt-ok').onclick=function(){
  var l=ntChoisis();if(!l.length||NT.encours)return;
  var noms=l.map(function(p){return p.nom||p.id}).join(', ');
  if(!confirm('Supprimer '+l.length+' profil'+(l.length>1?'s':'')+' d’AdsPower ?\n\n'+noms+'\n\nC’est définitif : leurs cookies partent avec.'))return;
  NT.encours=true;NT.stop=false;ntRendre();$('nt-x').textContent='Arrêter';
  var faits=0,rates=[],tentes=0,suite=Promise.resolve();
  l.forEach(function(p,i){suite=suite.then(function(){
    if(NT.stop)return;
    tentes++;$('nt-m').className='px-e';$('nt-m').textContent='Suppression '+(i+1)+' sur '+l.length+' : '+(p.nom||p.id)+'…';
    return api('supprimer',{id:p.id}).then(function(){
      faits++;delete NT.coche[p.id];NT.liste=NT.liste.filter(function(x){return x.id!==p.id});ntRendre();
      if(S.id===p.id){S.id=null;S.gen++;montrer(null,'Choisissez un profil à gauche.');$('tabs').innerHTML='';S.tabsH='';}
    },function(e){rates.push((p.nom||p.id)+' ('+e.message+')');});
  });});
  suite.then(function(){
    NT.encours=false;NT.coche={};$('nt-x').textContent='Fermer';$('nt-r').value=0;
    $('nt-r').max=NT.liste.filter(function(p){return !p.ouvert}).length;ntRendre();
    var m=faits+' profil'+(faits>1?'s supprimés.':' supprimé.');
    if(rates.length)m+=' Pas confirmé : '+rates.join(', ')+'.';
    if(tentes<l.length)m+=' Arrêté : '+(l.length-tentes)+' pas touché'+(l.length-tentes>1?'s.':'.');
    $('nt-m').className='px-e '+(rates.length?'err':'bon');$('nt-m').textContent=m;msg(m,rates.length);
    charger();
  });
};

/* ---- profil choisi, onglets ---- */
function choisir(id){
  S.id=id;S.tid=null;S.gen++;rendreListe();S.tabsH='';$('tabs').innerHTML='';$('url').value='';
  var p=profil();
  if(!p||!p.ouvert){montrer(null,'Profil fermé. Appuyez sur ▶ pour le lancer.');return;}
  montrer(null,'Connexion…');
  onglets().then(function(){
    var t=S.onglets.filter(function(o){return o.url.indexOf('start.adspower')<0})[0]||S.onglets[0];
    if(t)ouvrirOnglet(t.tid);else montrer(null,'Aucun onglet ouvert.');
  }).catch(function(e){montrer(null,e.message);});
}
function onglets(){
  var id=S.id;
  return api('onglets',null,{id:id}).then(function(j){if(id!==S.id)return;S.onglets=j.onglets;rendreOnglets();});
}
function rendreOnglets(){
  var h='';S.onglets.forEach(function(o){
    h+='<div class="tab'+(o.tid===S.tid?' on':'')+'" data-tid="'+o.tid+'" title="'+esc(o.url)+'"><span>'+esc(o.titre||o.url)+'</span><i data-x="'+o.tid+'" title="Fermer l’onglet">×</i></div>';
  });
  h+='<div class="tab" data-nouv="1" title="Nouvel onglet">＋</div>';
  // Redessiner à chaque relevé (5 s) faisait perdre le clic tombé pendant le remplacement.
  if(h!==S.tabsH){S.tabsH=h;$('tabs').innerHTML=h;}
  var o=S.onglets.filter(function(x){return x.tid===S.tid})[0];
  if(o&&document.activeElement!==$('url'))$('url').value=o.url;
}
$('tabs').addEventListener('click',function(e){
  if(!S.id)return;
  var x=e.target.closest('[data-x]');
  if(x){api('fermer-onglet',{id:S.id,tid:x.getAttribute('data-x')}).then(function(){
      if(x.getAttribute('data-x')===S.tid)choisir(S.id);else onglets();}).catch(function(er){msg(er.message,true)});return;}
  if(e.target.closest('[data-nouv]')){api('nouvel-onglet',{id:S.id,url:'about:blank'}).then(function(j){return onglets().then(function(){ouvrirOnglet(j.tid);$('url').value='';$('url').focus();});}).catch(function(er){msg(er.message,true)});return;}
  var t=e.target.closest('[data-tid]');if(t)ouvrirOnglet(t.getAttribute('data-tid'));
});
function ouvrirOnglet(tid){S.tid=tid;S.seq=0;S.gen++;rendreOnglets();boucle(S.gen);}

/* ---- image en direct : attente longue, trois demandes en route ----
   Une seule à la fois plafonnait à une image par aller-retour (4 par seconde, 25/12). */
function montrer(src,texte){
  var img=$('img');
  if(src){img.hidden=false;$('vide').hidden=true;var old=S.url;img.src=src;S.url=src;if(old)setTimeout(function(){URL.revokeObjectURL(old)},500);}
  else{img.hidden=true;$('live').hidden=true;$('vide').hidden=false;$('vide').textContent=texte||'';}
}
var FLUX=Math.random().toString(36).slice(2,12),VOIES=4;
/* Chemin direct : sur le Mac ou tourne AdsPower, l'image et les clics vont droit au relais.
   Chrome demande une fois l'autorisation ; refusee ou absente, tout passe par le serveur comme avant. */
var DIR={base:'http://127.0.0.1:3611',jeton:null,ok:false};
function chercherDirect(){
  if(!/Macintosh/.test(navigator.userAgent)||navigator.maxTouchPoints>1)return;
  api('jeton').then(function(j){
    DIR.jeton=j.jeton;
    return fetch(DIR.base+'/direct',{headers:{'X-Ads-Jeton':j.jeton}}).then(function(r){DIR.ok=r.ok;});
  }).catch(function(){DIR.ok=false;});
}
// Le jeton dure une heure.
setInterval(chercherDirect,40*60000);
function parler(op,o,q){
  o=o||{};
  var suite=op+(q?'?'+new URLSearchParams(q):'');
  function serveur(){o.credentials='same-origin';if(o.headers)delete o.headers['X-Ads-Jeton'];return fetch('/adspower/api/'+suite,o);}
  if(!DIR.ok)return serveur();
  o.headers=o.headers||{};o.headers['X-Ads-Jeton']=DIR.jeton;
  return fetch(DIR.base+'/'+suite,o).then(function(r){
    if(r.status===403){DIR.ok=false;setTimeout(chercherDirect,1000);return serveur();}
    return r;
  },function(){DIR.ok=false;setTimeout(chercherDirect,15000);return serveur();});
}
chercherDirect();
function boucle(gen){
  // La premiere image branche l'onglet ; les autres voies partent ensuite.
  voie(gen,true);
}
function voie(gen,premiere){
  if(gen!==S.gen)return;
  var t0=Date.now();
  parler('image',null,{id:S.id,tid:S.tid,apres:S.seq,flux:FLUX}).then(function(r){
    if(gen!==S.gen)return;
    if(r.status===204)return;
    if(!r.ok)return r.json().then(function(j){throw new Error(j.erreur||('image '+r.status))});
    var n=+r.headers.get('X-Seq')||S.seq+1;
    return r.blob().then(function(b){
      // Une image arrivee apres une plus recente ne s'affiche pas : l'ecran reculerait.
      if(gen!==S.gen||n<=S.seq)return;
      S.seq=n;montrer(URL.createObjectURL(b));
      var l=$('live');l.hidden=false;l.textContent='● direct';l.title=DIR.ok?'Image prise directement sur ce Mac':'Image passée par le serveur';});
  }).then(function(){
    if(gen!==S.gen)return;
    if(premiere)for(var i=1;i<VOIES;i++)setTimeout(function(){voie(gen)},i*60);
    setTimeout(function(){voie(gen)},Math.max(0,(DIR.ok?100:60)-(Date.now()-t0)));
  }).catch(function(e){
    if(gen!==S.gen)return;
    // Une seule voie repart : sinon elles se multiplieraient a chaque coupure.
    S.gen++;montrer(null,e.message);
    if(/fermé/.test(e.message)){charger();return;}
    var g=S.gen;setTimeout(function(){boucle(g)},2500);
  });
}

/* ---- entrées ----
   Avant, chaque mouvement de souris attendait le retour du precedent : le clic passait apres des
   dizaines de mouvements (25/12, « j'arrive même pas à cliquer sur les boutons »). Maintenant :
   clics, touches et molette partent dans l'ordre, groupes ; un mouvement ne part que si rien
   d'autre n'attend, et seul le dernier compte. */
var EN={id:null,tid:null,l:[],envoi:false,move:null,moveEnvoi:false};
function envoyer(o){
  if(!S.id||!S.tid)return;
  if(EN.id!==S.id||EN.tid!==S.tid)EN={id:S.id,tid:S.tid,l:[],envoi:false,move:null,moveEnvoi:false};
  if(o.type==='move'&&!o.appuye){EN.move=o;bouger(EN);return;}
  var d=EN.l[EN.l.length-1];
  // Glisser : seule la derniere position compte tant que rien n'est parti.
  if(o.type==='move'&&d&&d.type==='move')EN.l[EN.l.length-1]=o;
  else if(o.type==='molette'&&d&&d.type==='molette'){d.dy+=o.dy;d.x=o.x;d.y=o.y;}
  else EN.l.push(o);
  EN.move=null;vider(EN);
}
function entrer(b){
  return parler('entree',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)})
   .then(function(r){return r.json()}).then(function(j){if(!j.ok)throw new Error(j.erreur||'erreur');});
}
function vider(f){
  if(f.envoi||!f.l.length)return;
  f.envoi=true;var l=f.l.splice(0,200);
  entrer({id:f.id,tid:f.tid,l:l}).catch(function(e){msg(e.message,true)}).then(function(){f.envoi=false;vider(f);bouger(f);});
}
function bouger(f){
  if(f.moveEnvoi||f.envoi||!f.move)return;
  f.moveEnvoi=true;var o=f.move;f.move=null;
  entrer({id:f.id,tid:f.tid,l:[o]}).catch(function(){}).then(function(){f.moveEnvoi=false;bouger(f);});
}
function pos(e){var r=$('img').getBoundingClientRect();
  return {x:Math.min(1,Math.max(0,(e.clientX-r.left)/r.width)),y:Math.min(1,Math.max(0,(e.clientY-r.top)/r.height))};}
function mods(e){return (e.altKey?1:0)|(e.ctrlKey?2:0)|(e.metaKey?4:0)|(e.shiftKey?8:0);}
var img=$('img'),appuye=false,dernierMove=0,clics=0,dernierClic=0;
img.addEventListener('mousedown',function(e){e.preventDefault();$('screen').focus();appuye=true;
  var n=Date.now();clics=(n-dernierClic<400)?clics+1:1;dernierClic=n;
  var p=pos(e);envoyer({type:'down',x:p.x,y:p.y,bouton:e.button,clics:clics,mods:mods(e)});});
window.addEventListener('mouseup',function(e){if(!appuye)return;appuye=false;var p=pos(e);envoyer({type:'up',x:p.x,y:p.y,bouton:e.button,clics:clics,mods:mods(e)});});
img.addEventListener('mousemove',function(e){var n=Date.now();if(n-dernierMove<(appuye?50:150))return;dernierMove=n;
  var p=pos(e);envoyer({type:'move',x:p.x,y:p.y,appuye:appuye?1:0});});
img.addEventListener('contextmenu',function(e){e.preventDefault();});
var molette=0,mt=null;
img.addEventListener('wheel',function(e){e.preventDefault();molette+=e.deltaY;var p=pos(e);
  if(!mt)mt=setTimeout(function(){envoyer({type:'molette',x:p.x,y:p.y,dy:molette});molette=0;mt=null;},80);},{passive:false});
$('screen').addEventListener('keydown',function(e){
  if(!S.tid)return;
  // Cmd/Ctrl+V : on laisse passer, l'événement « paste » envoie le texte.
  if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='v')return;
  e.preventDefault();
  if(['Shift','Control','Alt','Meta','CapsLock'].indexOf(e.key)>=0)return;
  envoyer({type:'touche',key:e.key,code:e.code,mods:mods(e)});
});
$('screen').addEventListener('paste',function(e){var t=(e.clipboardData||window.clipboardData).getData('text');
  if(t){e.preventDefault();envoyer({type:'texte',texte:t});}});

/* ---- barre ---- */
function act(op,extra){if(!S.tid)return;var o={id:S.id,tid:S.tid};for(var k in extra)o[k]=extra[k];
  api(op,o).then(function(){setTimeout(onglets,1200)}).catch(function(e){msg(e.message,true)});}
$('b-ret').onclick=function(){act('retour')};$('b-av').onclick=function(){act('avant')};$('b-rec').onclick=function(){act('recharger')};
$('url').addEventListener('keydown',function(e){if(e.key==='Enter'&&$('url').value.trim()){act('aller',{url:$('url').value.trim()});$('screen').focus();}});
$('b-col').onclick=function(){if(!S.tid)return;$('dlg-t').value='';$('dlg').showModal();};
$('dlg').addEventListener('close',function(){if($('dlg').returnValue==='ok'&&$('dlg-t').value)envoyer({type:'texte',texte:$('dlg-t').value});$('screen').focus();});
$('b-fer').onclick=function(){var p=profil();if(!p||!p.ouvert)return;
  if(!confirm('Fermer le navigateur du profil « '+(p.nom||p.id)+' » ?'))return;
  S.gen++;api('fermer',{id:S.id}).then(function(){msg('Profil fermé.');return charger();}).then(function(){choisir(S.id);}).catch(function(e){msg(e.message,true)});};
$('maj').onclick=charger;
// Chaque profil garde le même proxy : on ne change que l'IP du sien. Les téléphones des VA passent par ces mêmes proxys.
$('b-ip').onclick=function(){
  var p=profil();if(!p){msg('Choisissez d’abord un profil à gauche.',true);return;}
  if(!confirm('Changer l’IP du proxy de « '+p.nom+' » ? Les autres profils et les téléphones de VA qui passent par ce proxy changent aussi.'))return;
  var b=$('b-ip');b.disabled=true;b.textContent='🔄 …';
  api('rotation',{id:p.id}).then(function(j){msg('Nouvelle IP demandée pour le proxy '+j.n+'.');},function(e){msg(e.message,true);})
   .then(function(){b.disabled=false;b.textContent='🔄 Changer d’IP';});
};
// Proxy : ce que les profils utilisent, et son remplacement (profils + lecteur des convs, d'un coup).
function pxDire(i,t,c){var e=$(i);e.textContent=t;e.className='px-e '+(c||'');}
function pxListe(l){
  var ok=l.filter(function(p){return p.ip;}).length;
  pxDire('px-etat',l.length?ok+' sur '+l.length+' répondent.':'Aucun proxy enregistré.',l.length&&ok===l.length?'bon':ok?'':'err');
  $('px-l').innerHTML=l.map(function(p){return '<div class="px-r"><b>'+p.n+'</b><span>'+esc(p.hote+':'+p.port)+'</span><span class="'+(p.ip?'':'ko')+'">'+(p.ip?esc(p.ip):'ne répond pas, mis de côté')+'</span><span>'+p.profils+' profil'+(p.profils>1?'s':'')+'</span></div>';}).join('');
}
function pxEtat(){
  pxDire('px-etat','Test des proxys… (jusqu’à 20 secondes)');$('px-l').innerHTML='';
  api('proxys').then(function(j){pxListe(j.proxys);}).catch(function(e){pxDire('px-etat',e.message,'err');});
}
function pxProfil(){
  var p=profil();if(!p)return;var x=p.proxy||{};
  $('dpx').querySelector('h3').textContent='Proxy de '+p.nom;
  pxDire('px-etat',x.etat==='ok'?'Actuel : '+x.hote+':'+x.port:x.etat==='mdp'?'Actuel : '+x.hote+':'+x.port+' · mot de passe manquant':'Aucun proxy.',x.etat==='ok'?'':'err');
}
$('b-px').onclick=function(){
  if(GL){if(!profil()){msg('Choisissez d’abord un profil à gauche.',true);return;}pxDire('px-m','');$('dpx').showModal();$('px-t').focus();pxProfil();return;}
  pxDire('px-m','');$('dpx').showModal();$('px-ok').textContent='Tester et répartir';pxEtat();};
$('px-x').onclick=function(){$('dpx').close();};
$('px-f').addEventListener('submit',function(e){
  e.preventDefault();var t=$('px-t').value.trim(),b=$('px-ok');
  if(GL&&!t){pxDire('px-m','Collez le proxy d’abord.','err');return;}
  b.disabled=true;b.textContent='Test puis pose… (jusqu’à une minute)';pxDire('px-m','');
  if(GL){
    api('proxy-profil',{id:S.id,proxy:t}).then(function(j){
      $('px-t').value='';
      pxDire('px-m','Proxy testé (IP '+j.ip+') et posé sur : '+j.poses.join(', ')+'.'+(j.rates.length?' Raté : '+j.rates.join(', ')+'.':'')+(j.ouverts?' Fermez puis relancez ceux qui sont ouverts.':''),j.rates.length?'err':'bon');
      return charger().then(pxProfil);
    }).catch(function(e){pxDire('px-m','Rien n’est confirmé : '+e.message,'err');})
     .then(function(){b.disabled=false;b.textContent='Tester et appliquer';});
    return;
  }
  api('proxys',{proxys:$('px-m6').value}).then(function(j){
    $('px-m6').value='';pxListe(j.proxys);
    var m=j.changes?j.changes+' profil'+(j.changes>1?'s ont':' a')+' changé de proxy.':'Rien à changer, c’est déjà réparti.';
    if(j.rouvrir.length)m+=' Fermez puis relancez : '+j.rouvrir.join(', ')+'.';
    if(j.rates.length)m+=' Pas posé sur : '+j.rates.join(', ')+'.';
    if(!j.crm)m+=' Le lecteur des convs ChatNow garde les anciens proxys : recommencez.';
    pxDire('px-m',m,j.rates.length||!j.crm?'err':'bon');
  }).catch(function(e){pxDire('px-m','Rien n’est confirmé : '+e.message,'err');})
   .then(function(){b.disabled=false;b.textContent='Tester et répartir';});
});
// Même profil que `ads.py "<nom>"` (groupe ChatNow, le proxy le moins chargé, Chrome Windows) : il s'ouvre sur chatnow.fr,
// prêt pour « 📧 Mail auto ». Le nom proposé suit le plus grand « ChatNow N » existant.
$('b-creer').onclick=function(){
  var n=1,d=APP.nom+' ';S.profils.forEach(function(p){var x=p.nom||'',m=x.indexOf(d)===0&&/^\d+$/.test(x.slice(d.length))?+x.slice(d.length):0;if(m>=n)n=m+1;});
  var nom=prompt('Nom du nouveau profil :',d+n);if(!nom||!nom.trim())return;
  var b=$('b-creer');b.disabled=true;b.textContent='Création… (jusqu’à une minute)';msg('');
  api('creer',{nom:nom.trim(),app:APP.cle}).then(function(j){msg('Profil « '+nom.trim()+' » créé'+(APP.cle?'.':' : cliquez sur 📧 Mail auto.')+(j.rotation?' Rotation d’IP auto ('+j.crees+' comptes) : '+j.rotation+'.':''),/ratée/.test(j.rotation||''));return charger().then(function(){choisir(j.id);});})
   .catch(function(e){msg(e.message,true);})
   .then(function(){b.disabled=false;b.textContent='➕ Nouveau compte '+APP.nom;});
};
// Onglets ouverts depuis la page (liens target=_blank) et titres : rafraîchis toutes les 5 s.
setInterval(function(){if(S.id&&S.tid&&!document.hidden)onglets().catch(function(){});},5000);
setInterval(function(){if(!document.hidden)charger();},20000);
charger();
})();
</script>
</body></html>
"""
