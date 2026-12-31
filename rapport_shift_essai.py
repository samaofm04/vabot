# -*- coding: utf-8 -*-
"""rapport_shift_essai.py — Essayer le rapport du shift sans Discord.

    python3 rapport_shift_essai.py        puis http://127.0.0.1:8733

Une page qui imite Discord, sur ce poste seulement : les messages et les clics
passent par le VRAI module (rapport_shift_discord), avec quatre chatteurs
inventes et un dossier temporaire. Rien ne part, rien n'est lu ni ecrit dans data/.
Montrer avant de brancher : il juge a l'ecran, pas sur une description.
"""
from __future__ import annotations

import base64
import json
import tempfile
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import fiches_chatteurs as fc
import pointage_discord as pt
import pointage_managers as pm
import rapport_managers as rp
import rapport_shift_discord as rs
import suivi_shifts as sv
import verif_discord as vd

PORT = 8733
JOUR = "2026-12-30"
CLE = f"{JOUR}|MYM|14-20"
ROLES = {"1": "BOSS", "5": "MANAGER MYM", "14": "14h-20h", "12": "CHETTER MYM"}
_SUITE = {}


def preparer(dossier: Path) -> datetime:
    """Tout ce que le module lit, en faux. Rend l'heure de fin du shift."""
    import safe_json
    rs.DATA, rp.RACINE = dossier, dossier / "rapports_managers"
    sv.ETAT, pm.ETAT, pt.FICHIER_ETAT = dossier / "suivi.json", dossier / "ptm.json", dossier / "ptg.json"
    pt.roles, pt.guilde = (lambda force=False: ROLES), (lambda: "42")
    pt._api = lambda m, c, **k: (200, [{"user": {"id": "900", "username": "manager"}, "roles": ["5", "14"]}]) if m == "GET" and "/members" in c else (0, None)
    vd._EN_FOND = lambda f: f()
    fc._telecharger = lambda p: base64.b64decode(p["octets"])
    fc._apres = lambda charge, faire, rate: _SUITE.update(corps=faire())
    noms = ("Exemple Un", "Exemple Deux", "Exemple Trois", "Exemple Quatre")
    safe_json.write(str(sv.ETAT), {"shifts": {CLE: {"attendus": [{"nom": n, "did": str(i + 1)} for i, n in enumerate(noms)]}}})
    rp.poser_auto(JOUR, "MYM", "14-20", {n: {"etat": e, "final": True} for n, e in zip(noms, ("present", "retard", "absent", "present"))})
    rp.poser_derniers(JOUR, "MYM", "14-20", {noms[0]: {"heure": "19h52", "total": 40}, noms[1]: {"heure": "18h10", "total": 12}})
    return pt.bornes(JOUR, "14-20")[1]


def cliquer(cid: str, prive: bool, champs=None, capture=None):
    """Le clic tel que Discord l'envoie."""
    _SUITE.clear()
    data = {"custom_id": cid}
    if champs is not None:
        data["components"] = [{"component": {"custom_id": k, "value": v}} for k, v in champs.items()]
        if capture:
            data["components"].append({"component": {"custom_id": "capture", "values": ["1"]}})
            data["resolved"] = {"attachments": {"1": {"size": len(capture) * 3 // 4, "octets": capture}}}
    r = rs.traiter({"type": 3 if champs is None else 5, "data": data, "message": {"flags": 64 if prive else 0},
                    "member": {"roles": ["5"], "permissions": "0", "user": {"id": "900", "username": "manager"}}})
    return {"type": 7, "data": _SUITE["corps"]} if r and r["type"] == 6 else r


PAGE = """<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Rapport du shift · essai</title><style>
*{box-sizing:border-box}body{margin:0;background:#313338;color:#dbdee1;font:15px/1.45 system-ui,sans-serif}
main{max-width:1080px;margin:0 auto;padding:18px;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:22px}
@media(max-width:800px){main{grid-template-columns:minmax(0,1fr)}}
h2{font-size:13px;color:#949ba4;margin:0 0 10px;font-weight:600}.m{margin:0 0 16px;white-space:pre-wrap;overflow-wrap:anywhere}
.c{background:#2b2d31;border-left:4px solid #7c5cff;border-radius:6px;padding:12px 14px}.r{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}
button{border:0;border-radius:6px;padding:8px 14px;color:#fff;font:600 14px system-ui;cursor:pointer;background:#4e5058;min-width:44px}
button:hover{filter:brightness(1.15)}button.s1{background:#5865f2}button.s3{background:#248046}button.s4{background:#da373c}
dialog{background:#313338;color:#dbdee1;border:0;border-radius:10px;width:min(460px,94vw);padding:18px}dialog::backdrop{background:#000a}
label{display:block;font-weight:600;font-size:13px;margin:0 0 12px}textarea{display:block;width:100%;margin-top:5px;background:#1e1f22;color:#dbdee1;border:0;border-radius:5px;padding:9px;font:inherit;min-height:58px}
.p{color:#949ba4;font-size:13px}</style>
<main><section><h2>Salon 📋・rapport-du-shift</h2><div id="salon"></div><button id="plus">30 minutes plus tard</button></section>
<section><h2>Ce que le manager voit</h2><div id="grille" class="m p">Clique sur un chatteur.</div><h2>Ce que le chatteur recevrait</h2><div id="mp"></div></section></main>
<dialog id="d"></dialog><script>
const $=i=>document.getElementById(i),esc=t=>{const s=document.createElement('span');s.textContent=t;return s.innerHTML};
const md=t=>esc(t).replace(/^### (.+)$/gm,'<b style="font-size:18px">$1</b>').replace(/\\*\\*(.+?)\\*\\*/g,'<b>$1</b>').replace(/&lt;@\\d+&gt;/g,'<b style="color:#c9cdfb">@manager</b>');
const bt=(b,p)=>`<button class="s${b.style}" data-c="${esc(b.custom_id)}" data-p="${p?1:0}">${b.emoji?b.emoji.name+' ':''}${esc(b.label)}</button>`;
function comp(l,p){return (l||[]).map(c=>c.type==17?`<div class="c">${comp(c.components,p)}</div>`:c.type==10?`<div style="white-space:pre-wrap">${md(c.content)}</div>`:c.type==1?`<div class="r">${c.components.map(b=>bt(b,p)).join('')}</div>`:'').join('')}
function msg(m,p){const e=(m.embeds||[])[0];return `<div class="m">${m.content?md(m.content):''}${e?`<div class="c"><b>${esc(e.title)}</b><br>${md(e.description)}${e.footer?`<br><span class="p">${esc(e.footer.text)}</span>`:''}</div>`:''}${comp(m.components,p)}</div>`}
async function api(u,b){const r=await fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b||{})});if(!r.ok)throw Error(r.status);return r.json()}
async function voir(){const e=await api('/etat');$('salon').innerHTML=e.salon.map(m=>msg(m,0)).join('');$('mp').innerHTML=e.mp.map(x=>`<div class="m"><span class="p">à ${esc(x.a)}</span>\\n${md(x.corps.content)}</div>`).join('')||'<p class="p">Rien encore.</p>';$('plus').hidden=e.rappele}
function rendre(r){if(r.type==9)return fenetre(r.data);$('d').close();$('grille').className='';$('grille').innerHTML=msg(r.data,1)}
function fenetre(d){$('d').innerHTML=`<form><h3 style="margin:0 0 14px">${esc(d.title)}</h3>${d.components.map(c=>{const x=c.component;return `<label>${esc(c.label)}${x.type==19?`<br><input type="file" accept="image/*" name="capture" ${x.required?'required':''}>`:`<textarea name="${x.custom_id}" required maxlength="${x.max_length}" placeholder="${esc(x.placeholder)}">${esc(x.value||'')}</textarea>`}</label>`}).join('')}<button class="s1">Envoyer</button></form>`;
$('d').showModal();$('d').querySelector('form').onsubmit=async ev=>{ev.preventDefault();const ch={};let cap=null;for(const [k,v] of new FormData(ev.target)){if(k!='capture')ch[k]=v;else if(v.size)cap=await new Promise(o=>{const f=new FileReader();f.onload=()=>o(f.result.split(',')[1]);f.readAsDataURL(v)})}
rendre(await api('/clic',{cid:d.custom_id,prive:true,champs:ch,capture:cap}));voir()}}
document.addEventListener('click',async e=>{const b=e.target.closest('button[data-c]');if(b){rendre(await api('/clic',{cid:b.dataset.c,prive:b.dataset.p=='1'}));voir()}});
$('plus').onclick=async()=>{await api('/plus');voir()};voir();
</script></html>"""


def serveur(port: int = PORT) -> ThreadingHTTPServer:
    fin = preparer(Path(tempfile.mkdtemp(prefix="rapport-shift-")))
    rs.un_tour(fin)

    def etat_page():
        x = rs.etat()["shifts"][CLE]
        # les deux messages du salon, tels que Discord les montrerait a jour
        return {"salon": [rs.message(CLE)] + ([rs.message_rappel(CLE, x.get("uids") or [])] if x.get("rappel") not in (None, "inutile") else []),
                "mp": [j for j in rs.journal() if j["quoi"] == "au chatteur"], "rappele": bool(x.get("rappel"))}

    class Page(BaseHTTPRequestHandler):
        def _rendre(self, corps: bytes, genre: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", genre)
            self.send_header("Content-Length", str(len(corps)))
            self.end_headers()
            self.wfile.write(corps)

        def do_GET(self):                               # noqa: N802
            self._rendre(PAGE.encode(), "text/html; charset=utf-8")

        def do_POST(self):                              # noqa: N802
            b = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            if self.path == "/plus":
                rs.un_tour(fin + timedelta(minutes=rs.RAPPEL_MIN))
            r = cliquer(b["cid"], b.get("prive"), b.get("champs"), b.get("capture")) if self.path == "/clic" else etat_page()
            self._rendre(json.dumps(r).encode(), "application/json")

        def log_message(self, *a):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Page)


if __name__ == "__main__":
    s = serveur()
    print(f"http://127.0.0.1:{PORT}   (Ctrl+C pour arrêter)", flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
