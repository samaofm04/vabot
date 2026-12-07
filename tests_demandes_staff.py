"""Le salon du staff des demandes de lien (07/12/2026) : chaque demande y est
recopiée avec ses ✅ / ❌, tranchée d'un côté l'autre message suit ; Manager,
Helper et BOSS tranchent. Rien ne sort : Discord et le registre sont faux."""
from __future__ import annotations

import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import pages_va as pv          # noqa: E402
import tickets_discord as tk   # noqa: E402

AG, VA, MGR, BOSS = pv.AGENCY_IG_ID, "4100", "900", "901"
OK, KO = [], []


def check(nom, cond, detail=""):
    (OK if cond else KO).append(nom)
    print(("OK   " if cond else "FAIL ") + nom + ("" if cond else f"  [{detail}]"))


TMP = pathlib.Path(tempfile.mkdtemp())
pv.FICHIER = TMP / "pages_va.json"
APPELS = []
SALONS = []
N = [0]


def faux_api(methode, chemin, **kw):
    APPELS.append((methode, chemin, kw.get("json")))
    if methode == "GET" and chemin.endswith("/channels"):
        return 200, list(SALONS)
    if methode == "GET" and chemin.endswith("/roles"):
        return 200, [{"id": "R_BOSS", "name": "👑 BOSS"}, {"id": "R_MANAGER", "name": "🛡️ Manager"},
                     {"id": "R_HELPER", "name": "Helper"}]
    if methode == "POST" and chemin.endswith(f"/guilds/{AG}/channels"):
        SALONS.append({"id": "S_STAFF", "type": 0, "name": kw["json"]["name"]})
        return 201, {"id": "S_STAFF"}
    if methode == "POST" and "/messages" in chemin:
        N[0] += 1
        return 200, {"id": f"M{N[0]}"}
    return 200, {}


tk._api = tk._api_reseau = faux_api
tk.role_manager = lambda g: "R_MANAGER"
tk.role_helper = lambda g: "R_HELPER"
tk._EN_FOND = lambda f: f()
tk._maj_menu_v2 = lambda *a, **k: 1
tk._suite = lambda *a, **k: None
tk.ATTENTE_AVANT_PATCH_S = 0
pv.en_service = lambda *a, **k: (True, "")
pv.creer_page = lambda g, u, par="", n=1: {"ok": True, "url": f"https://getmysocial.com/p{n}"}


def clic(cid, qui, roles, salon, mid):
    return {"type": 3, "guild_id": AG, "channel_id": salon, "token": "j",
            "member": {"user": {"id": qui}, "roles": roles, "permissions": "0"},
            "data": {"custom_id": cid}, "message": {"id": mid}}


def demande():
    r = pv.demander_page(AG, VA, par=VA)
    pv.noter_message_demande(r["id"], "T_TICKET", f"MT_{r['id']}")
    return r["id"]


print("1. Le salon et la copie")
did = demande()
check("posée dans le salon du staff", tk.poster_demande_staff(AG, VA, did, "T_TICKET"))
cree = [a for a in APPELS if a[0] == "POST" and a[1].endswith("/channels")]
droits = {d["id"]: d for d in cree[0][2]["permission_overwrites"]} if cree else {}
check("salon créé une fois, fermé à @everyone, ouvert au Manager, au Helper et aux BOSS",
      len(cree) == 1 and cree[0][2]["name"] == tk.SALON_DEMANDES_NOM
      and int(droits[AG]["deny"]) & tk.VOIR and set(droits) == {AG, "R_MANAGER", "R_HELPER", "R_BOSS"}, cree)
msg = [a for a in APPELS if a[0] == "POST" and a[1] == "/channels/S_STAFF/messages"][-1][2]
check("le message : la demande, le lien du ticket, les mêmes ✅ / ❌, aucun ping",
      msg["content"] == f"🔗 **Demande de lien** — <@{VA}> demande un lien de plus. · <#T_TICKET>"
      and [b["custom_id"] for b in msg["components"][0]["components"]] == [f"pgd:ok:{VA}:{did}", f"pgd:non:{VA}:{did}"]
      and msg["allowed_mentions"] == {"parse": []}, msg)
x = pv.demande(did)
check("noté : staff_salon et staff_message, le salon retenu pour la suite",
      x.get("staff_salon") == "S_STAFF" and x.get("staff_message") and pv.salon_demandes_note(AG) == "S_STAFF", x)
check("plus rien à rattraper", pv.demandes_sans_copie_staff(AG) == [] and tk.rattraper_demandes_staff(AG) == 0)

print("2. Accepter depuis le salon du staff (un BOSS)")
APPELS.clear()
r = tk._demande_page(clic(f"pgd:ok:{VA}:{did}", BOSS, ["R_BOSS"], "S_STAFF", x["staff_message"]))
check("le message cliqué : « ✅ Acceptée par <@BOSS> »", r["type"] == 7 and f"Acceptée par <@{BOSS}>" in r["data"]["content"]
      and r["data"]["components"] == [], r)
patchs = {a[1]: a[2] for a in APPELS if a[0] == "PATCH"}
check("les DEUX messages prennent l'adresse, sans boutons (salon du staff et ticket)",
      set(patchs) == {f"/channels/S_STAFF/messages/{x['staff_message']}", f"/channels/T_TICKET/messages/MT_{did}"}
      and all("https://getmysocial.com/p2" in c["content"] and c["components"] == [] for c in patchs.values()), patchs)
check("… et le message du ticket est noté à jour", bool(pv.demande(did).get("message_maj")))

print("3. Refuser depuis le ticket (un Helper)")
did2 = demande()
tk.poster_demande_staff(AG, VA, did2, "T_TICKET")
x2 = pv.demande(did2)
APPELS.clear()
r = tk._demande_page(clic(f"pgd:non:{VA}:{did2}", MGR, ["R_HELPER"], "T_TICKET", f"MT_{did2}"))
patchs = {a[1]: a[2] for a in APPELS if a[0] == "PATCH"}
check("refusée dans le ticket : la copie du staff suit, sans boutons",
      r["type"] == 7 and "Refusée" in r["data"]["content"]
      and set(patchs) == {f"/channels/S_STAFF/messages/{x2['staff_message']}"}
      and "Refusée" in patchs[f"/channels/S_STAFF/messages/{x2['staff_message']}"]["content"]
      and patchs[f"/channels/S_STAFF/messages/{x2['staff_message']}"]["components"] == [], (r, patchs))

print("4. Les refus et le rattrapage")
did3 = demande()
r = tk._demande_page(clic(f"pgd:ok:{VA}:{did3}", VA, ["R_BOSS"], "T_TICKET", f"MT_{did3}"))
check("le VA lui-même, même BOSS : refusé", r["type"] == 4 and "Seul le staff" in r["data"]["content"], r)
r = tk._demande_page(clic(f"pgd:ok:{VA}:{did3}", "777", ["R_AUTRE"], "T_TICKET", f"MT_{did3}"))
check("un membre sans rôle du staff : refusé", r["type"] == 4 and "Seul le staff" in r["data"]["content"], r)
check("une demande d'avant le salon : rattrapée une fois",
      [d["id"] for d in pv.demandes_sans_copie_staff(AG)] == [did3] and tk.rattraper_demandes_staff(AG) == 1
      and tk.rattraper_demandes_staff(AG) == 0 and pv.demande(did3).get("staff_salon") == "S_STAFF")
did_s = pv.demande(did3)["staff_message"]
pv.noter_salon_demandes(AG, "S_MORT")
_vrai = tk._api_reseau


def salon_mort(methode, chemin, **kw):
    if "/channels/S_MORT/" in chemin:
        return 404, {"message": "Unknown Channel"}
    return _vrai(methode, chemin, **kw)


tk._api_reseau = salon_mort
tk._demande_page(clic(f"pgd:non:{VA}:{did3}", MGR, ["R_MANAGER"], "S_STAFF", did_s))
did4 = demande()
check("salon noté supprimé (404) : oublié, retrouvé par son nom, la copie est posée",
      tk.poster_demande_staff(AG, VA, did4, "T_TICKET") and pv.salon_demandes_note(AG) == "S_STAFF")

print("=" * 70)
print(f"RESULTAT : {len(OK)} OK / {len(KO)} ECHEC(S)")
print("=" * 70)
sys.exit(1 if KO else 0)
