"""Montants en dollars affichés comme du texte, pas comme une formule.

Open WebUI lit « $ … $ » comme une formule mathématique quand le premier « $ » suit une espace. En français, un prix
s'écrit « 160 $ » : deux montants dans une même ligne (« 160 $ mais … 3,50 $ ») devenaient une formule illisible.
L'interface d'Ava reconnaît les prix (bloc « montants » de l'interface) ; les vraies formules restent des formules.
  1. sans navigateur, avec Node : la règle seule, sur des prix et des formules ;
  2. dans le vrai navigateur : une conversation fabriquée (aucun appel au modèle) est créée pour test-adulte, ouverte,
     vérifiée (réponses et message de la personne ; formules, sources, gras et code intacts), puis supprimée.
Usage : %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_montants.py [--sans-navigateur]
"""
import json
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ok_n = ko_n = 0


def ok(nom, cond, detail=""):
    global ok_n, ko_n
    ok_n += bool(cond)
    ko_n += not cond
    print(("  OK   " if cond else "  ÉCHEC ") + nom + (f" ({str(detail)[:260]})" if detail and not cond else ""), flush=True)


# Lignes complètes : ce que la règle d'Open WebUI prendrait pour une formule est un prix
PRIX = [
    "160 $ mais ont été augmentés de 3,50 $ le 31 mars.", "Entre 5 $ et 10 $ par mois.", "De 5 $ à 10 $.", "5 $, 10 $ ou 15 $.",
    "5 $/mois et 10 $/mois.", "(5 $) et (10 $).", "5 $ + 10 $ = 15 $.", "5 $ - 10 $.", "3 $ × 4 = 12 $.", "Majoration de 3,50 $ → 163,50 $.", "5 $ / 20 $.", "Entre 160 $ (+ 3,50 $) et 170 $.", "10 $ => 12 $.", "Payé 5 $ US et 10 $ US.",
    "Il reste 20 $ (sur 1 200 $).", "Un prix de 160 $, puis le signe $ tout seul.", "160 $ [1] et 163,50 $ [2].",
    "Rabais de 20 $ (10 %) sur 200 $ avant taxes.", "It costs $5 and $10 or $20.", "160\u00a0$ puis 3,50\u00a0$.",
]
# Lignes complètes et formules qui doivent rester des formules
FORMULES = [
    ("La formule est $x^2 + 3x = 10$ ici.", ["x^2 + 3x = 10"]), ("L'aire vaut $\\frac{1}{2} b h$.", ["\\frac{1}{2} b h"]),
    ("Les gaz : $PV = nRT$.", ["PV = nRT"]), ("Avec des espaces : $ x^2 + 1 $.", [" x^2 + 1 "]), ("Avec des espaces : $ x = 12 $.", [" x = 12 "]), ("Avec des espaces : $ 5 + 3 = 8 $.", [" 5 + 3 = 8 "]), ("Avec des espaces : $ α = 12 $.", [" α = 12 "]),
    ("Texte dans la formule : $ v = 12 \\text{ mètres par seconde} $.", [" v = 12 \\text{ mètres par seconde} "]),
    ("Le tout : $\\text{prix total} = 3 \\times 4$.", ["\\text{prix total} = 3 \\times 4"]), ("Négatif : $-5$.", ["-5"]), ("Intervalles : $]0, 1[$ et $[0 ; 5]$.", ["]0, 1[", "[0 ; 5]"]),
    ("Ça coûte 5 $ si $x = 2$ et 10 $ sinon.", ["x = 2"]), ("Ça coûte 5 $ et la formule est $x^2$.", ["x^2"]), ("Chimie : \\ce{H2O} et $n = 2$.", ["n = 2"]),
]
# Copie de la règle « en ligne » d'Open WebUI 0.14 (src/lib/utils/marked/katex-extension.ts) et de sa recherche du premier « $ »
REGLE = r"""
const C = '\\s。，、､;；„“‘’“”（）「」『』［］《》【】‹›«»…⋯‐‑–—:：？！～⇒?!-\\/:-@\\[-`{-~\\p{Script=Han}\\p{Script=Hiragana}\\p{Script=Katakana}\\p{Script=Hangul}';
const esc = (s) => s.replace(/[-\/\\^$*+?.()|[\]{}]/g, '\\$&'), P = [];
for (const [l, r, d] of [['$$', '$$', 1], ['$', '$', 0], ['\\pu{', '}', 0], ['\\ce{', '}', 0], ['\\(', '\\)', 0], ['\\[', '\\]', 1], ['\\begin{equation}', '\\end{equation}', 1]])
  P.push(d ? `${esc(l)}(?!\\n)((?:\\\\[^]|[^\\\\])+?)(?!\\n)${esc(r)}` : `${esc(l)}((?:\\\\[^]|[^\\\\])+?)${esc(r)}`);
const regle = new RegExp(`^(${P.join('|')})(?=[${C}]|$)`, 'u'), avant = new RegExp(`[${C}]`, 'u');
function formules(ligne, match) { const out = [];
  for (let i = 0; i < ligne.length; i++) {
    if (ligne[i] !== '$' || (i && !avant.test(ligne[i - 1]))) continue;
    const m = match.call(ligne.slice(i), regle); if (m) { out.push(m[0].slice(1, -1)); i += m[0].length - 1; } }
  return out; }
"""


def regle_seule():
    ui = next(f for f in (ROOT / "ui" / "ava-ui.js", ROOT / "ui" / "ava-ui.js") if f.exists())
    bloc = re.search(r"// montants:debut[^\n]*\n(.*?)\n\s*// montants:fin", ui.read_text(encoding="utf-8"), re.S)
    ok("interface : bloc montants:debut … montants:fin", bloc)
    node = shutil.which("node")
    if not node or not bloc:
        print("  (Node absent : règle seule non essayée)")
        return
    code = bloc.group(1) + REGLE + "const L = %s, A = sansMontants(String.prototype.match);\n" % json.dumps([*PRIX, *[f for f, _ in FORMULES]]) + \
        "console.log(JSON.stringify({ avec: L.map((x) => formules(x, A)), sans: L.map((x) => formules(x, String.prototype.match)), autre: [A.call('$ab 5 $', /a/), A.call('x', 'y'), A.call('$a$', /\\$a\\$/)[0]] }));"
    r = subprocess.run([node, "-e", code], capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        ok("la règle s'exécute", False, r.stderr[-260:])
        return
    d = json.loads(r.stdout)
    for i, ligne in enumerate(PRIX):
        ok(f"prix : {ligne}", d["avec"][i] == [], d["avec"][i])
    ok(f"témoin : sans Ava, la règle d'Open WebUI se trompe sur ces prix ({sum(bool(x) for x in d['sans'][:len(PRIX)])} sur {len(PRIX)})", sum(bool(x) for x in d["sans"][:len(PRIX)]) >= 10)
    for i, (ligne, voulu) in enumerate(FORMULES, len(PRIX)):
        ok(f"formule : {ligne}", d["avec"][i] == voulu, d["avec"][i])
    ok("les autres recherches de texte ne changent pas", d["autre"] == [["a"], None, "$a$"], d["autre"])


TEXTE = [  # (contenu, ce qui doit s'afficher tel quel)
    ("Les frais standards étaient 160 $ mais ont été augmentés de 3,50 $ le 31 mars 2026.", "160 $ mais ont été augmentés de 3,50 $ le 31 mars"),
    ("Compte entre 5 $ et 10 $ par mois.", "entre 5 $ et 10 $ par mois"),
    ("Le passeport coûte **163,50 $** et la photo 25 $ de plus, soit **188,50 $** en tout, ou 200 $ avec l'envoi.", "la photo 25 $ de plus, soit 188,50 $ en tout, ou 200 $ avec"),
    ("- Bus : 3,75 $ par jour, ou 100 $ par mois\n- Vélo : 0 $ (gratuit), puis 20 $ d'entretien", "3,75 $ par jour, ou 100 $ par mois"),
    ("| Forfait | Prix |\n|---|---|\n| Base | 5 $ par mois ou 50 $ par an |", "5 $ par mois ou 50 $ par an"),
    ("Les frais officiels sont de 160 $ (avec une majoration de 3,50 $ → 163,50 $) cette année.", "une majoration de 3,50 $ → 163,50 $) cette"),
    ("It costs $5 and $10 or $20 in total.", "It costs $5 and $10 or $20 in total."),
]
MATH = ["La formule est $x^2 + 3x = 10$ ici.", "L'aire vaut $\\frac{1}{2} b h$ ici.", "Les gaz : $PV = nRT$ ici.", "Ça coûte 5 $ si $x = 2$ et 10 $ sinon.", "$$E = mc^2$$"]
CODE = "Dans le code :\n\n```bash\necho 5 $ et 10 $ $HOME\n```"
PERSONNE = "J'ai 20 $ et un livre coûte 12 $ avec taxes."


def conversation(h, requests, jeton):
    msgs, parent, hist = [], None, {}
    for i, contenu in enumerate([t for t, _ in TEXTE] + MATH + [CODE]):
        for role, c in (("user", PERSONNE if i == 0 else f"Question {i + 1}"), ("assistant", contenu)):
            m = {"id": str(uuid.uuid4()), "parentId": parent, "childrenIds": [], "role": role, "content": c, "timestamp": int(time.time())}
            m.update({"model": "ava-famille", "done": True} if role == "assistant" else {"models": ["ava-famille"]})
            if parent:
                hist[parent]["childrenIds"].append(m["id"])
            hist[m["id"]] = m
            msgs.append(m)
            parent = m["id"]
    chat = {"title": "Essai des montants", "models": ["ava-famille"], "messages": msgs, "history": {"messages": hist, "currentId": parent}}
    r = requests.post(h.BASE + "/api/v1/chats/new", headers={"Authorization": "Bearer " + jeton}, json={"chat": chat}, timeout=30)
    r.raise_for_status()
    return r.json()["id"], [m["id"] for m in msgs]


def navigateur():
    sys.path.insert(0, str(Path(__file__).parent))
    import harness as h
    import requests
    from playwright.sync_api import sync_playwright
    jeton = h.token("test-adulte")
    cid, ids = conversation(h, requests, jeton)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="msedge", headless=True)
            ctx = b.new_context(**h.DESKTOP, locale="fr-CA")
            ctx.add_init_script("(() => { localStorage.setItem('token', %s); localStorage.setItem('ava-visite-off', '1'); })()" % json.dumps(jeton))
            pg = ctx.new_page()
            erreurs = []
            pg.on("pageerror", lambda e: erreurs.append(str(e)))
            pg.goto(h.BASE + f"/c/{cid}", wait_until="domcontentloaded")
            pg.wait_for_selector(f"#message-{ids[-1]}", timeout=60000)
            vus = {}
            for mid in ids:  # Open WebUI n'affiche que les messages proches de l'écran : on les fait défiler un à un
                for _ in range(20):
                    if pg.locator(f"#message-{mid}").count():
                        break
                    pg.evaluate("() => { const c = document.querySelector('#messages-container'); c && c.scrollTo(0, 0); }")
                    pg.wait_for_timeout(500)
                pg.locator(f"#message-{mid}").scroll_into_view_if_needed(timeout=20000)
                pg.wait_for_timeout(350)
                vus[mid] = pg.evaluate("(id) => { const e = document.getElementById('message-' + id); return { t: e.innerText.replace(/[\\u00a0\\u202f]/g, ' '), f: e.querySelectorAll('.katex, .katex-error').length, gras: [...e.querySelectorAll('strong')].map((x) => x.innerText) }; }", mid)
            rep = [vus[m] for m in ids[1::2]]
            for (_, attendu), v in zip(TEXTE, rep):
                ok(f"affiché en texte : « {attendu[:46]} »", attendu in v["t"] and v["f"] == 0, v)
            ok("le gras entre deux montants reste en gras", rep[2]["gras"] == ["163,50 $", "188,50 $"], rep[2]["gras"])
            ok("le message de la personne aussi est en texte", PERSONNE in vus[ids[0]]["t"] and vus[ids[0]]["f"] == 0, vus[ids[0]])
            for contenu, v in zip(MATH, rep[len(TEXTE):]):
                ok(f"vraie formule gardée : {contenu[:34]}", v["f"] == 1, v)
            ok("prix et formule dans la même phrase", "5 $ si" in rep[len(TEXTE) + 3]["t"] and "10 $ sinon" in rep[len(TEXTE) + 3]["t"], rep[len(TEXTE) + 3])
            ok("code intact", "echo 5 $ et 10 $ $HOME" in rep[-1]["t"], rep[-1])
            ok("aucune erreur dans la page", not erreurs, erreurs[:2])
            b.close()
    finally:
        r = requests.delete(h.BASE + f"/api/v1/chats/{cid}", headers={"Authorization": "Bearer " + jeton}, timeout=30)
        ok("conversation d'essai supprimée", r.ok, r.status_code)


if __name__ == "__main__":
    regle_seule()
    if "--sans-navigateur" not in sys.argv:
        navigateur()
    print(f"\n{ok_n} vérifications réussies, {ko_n} échec(s)")
    sys.exit(1 if ko_n else 0)
