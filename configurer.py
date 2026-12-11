"""Page web locale pour entrer ses identifiants Omnivox. Ouvre le navigateur, attend l'envoi du formulaire,
enregistre ~/.omnivox-etudiant/config.json (lisible par toi seul), puis s'arrête."""
import html
import json
import re
import os
import secrets
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

DATA = os.environ.get("OMNIVOX_ETUDIANT_DATA", os.path.join(os.path.expanduser("~"), ".omnivox-etudiant"))
CONFIG = os.path.join(DATA, "config.json")
TOKEN = secrets.token_urlsafe(16)  # seule la page ouverte par ce script peut envoyer le formulaire
CHAMPS = ["omnivox_url", "omnivox_user", "omnivox_pass"]


def lire() -> dict:
    try:
        with open(CONFIG) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def ecrire(cfg: dict):
    os.makedirs(DATA, exist_ok=True)
    fd = os.open(CONFIG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(cfg, f)


def valider(form: dict, ancien: dict) -> tuple[dict, list[str]]:
    """Fusionne le formulaire avec l'ancienne config (mot de passe vide = garder l'ancien)."""
    cfg, erreurs = dict(ancien), []
    for c in CHAMPS:
        v = form.get(c, "") if c.endswith("pass") else form.get(c, "").strip()
        if v:
            cfg[c] = v
    for c, nom in [("omnivox_user", "Numéro de DA"), ("omnivox_pass", "Mot de passe Omnivox")]:
        if not cfg.get(c):
            erreurs.append(f"{nom} manquant.")
    if "@" in cfg.get("omnivox_user", ""):
        erreurs.append("Entre ton numéro de DA (ex. 2412345), pas ton adresse courriel.")
    url = cfg.get("omnivox_url", "")
    if url and not url.startswith("http"):
        url = cfg["omnivox_url"] = "https://" + url
    if not re.fullmatch(r"https://[a-z0-9-]+\.omnivox\.ca/?", url):
        erreurs.append("L'adresse Omnivox doit ressembler à https://moncegep.omnivox.ca")
    return cfg, erreurs


assert valider({"omnivox_url": "cegeptr.omnivox.ca", "omnivox_user": "1234567", "omnivox_pass": "x"}, {})[1] == []
assert valider({"omnivox_url": "https://evil.com", "omnivox_user": "1", "omnivox_pass": "x"}, {})[1] != []
assert valider({"omnivox_url": "https://cegeptr.omnivox.ca"}, {"omnivox_user": "1", "omnivox_pass": "x"})[1] == []
assert len(valider({}, {})[1]) == 3
assert valider({"omnivox_url": "https://cegeptr.omnivox.ca", "omnivox_user": "a@b.ca", "omnivox_pass": "x"}, {})[1] == ["Entre ton numéro de DA (ex. 2412345), pas ton adresse courriel."]


def page(cfg: dict, erreurs: list[str] = (), ok: bool = False) -> str:
    e = lambda k: html.escape(cfg.get(k, ""), quote=True)
    deja = lambda k: "(déjà enregistré : laisse vide pour le garder)" if cfg.get(k) else ""
    if ok:
        corps = """<h1>C'est enregistré ✔</h1>
        <p>Tes identifiants sont sur ton ordinateur seulement, dans un fichier lisible par toi seul.</p>
        <p><strong>Tu peux fermer cette page et retourner dans ton IA.</strong></p>"""
    else:
        err = "".join(f"<li>{html.escape(x)}</li>" for x in erreurs)
        corps = f"""<h1>Configuration – Omnivox</h1>
        <p>Ces identifiants restent sur ton ordinateur. L'IA s'en sert pour lire ton Omnivox (Mio, notes,
        documents, évènements). Elle ne peut rien envoyer ni modifier.</p>
        {f'<ul class="err" role="alert">{err}</ul>' if err else ''}
        <form method="post" action="/{TOKEN}">
          <fieldset><legend>Omnivox</legend>
            <label for="ou">Adresse Omnivox de ton cégep</label>
            <input id="ou" name="omnivox_url" type="url" value="{e('omnivox_url') or 'https://cegeptr.omnivox.ca'}" required>
            <p class="aide">Celle que tu vois dans ton navigateur quand tu vas sur Omnivox, ex. https://cegeptr.omnivox.ca</p>
            <label for="od">Numéro de DA (identifiant Omnivox, pas ton courriel)</label>
            <input id="od" name="omnivox_user" type="text" inputmode="numeric" placeholder="ex. 2412345" autocomplete="username" value="{e('omnivox_user')}" required>
            <label for="op">Mot de passe <small>{deja('omnivox_pass')}</small></label>
            <input id="op" name="omnivox_pass" type="password" autocomplete="current-password" {'' if cfg.get('omnivox_pass') else 'required'}>
            <p class="aide">À la première utilisation, Omnivox peut demander un code de validation : l'IA te le demandera dans la conversation.</p>
          </fieldset>
          <button type="submit">Enregistrer</button>
        </form>"""
    return f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Configuration Omnivox</title>
<style>
 body{{font:16px/1.5 system-ui,sans-serif;max-width:34rem;margin:2rem auto;padding:0 1rem;color:#1b1b1b}}
 h1{{font-size:1.4rem}} fieldset{{border:1px solid #ccc;border-radius:8px;margin:0 0 1rem;padding:.5rem 1rem 1rem}}
 legend{{font-weight:600}} label{{display:block;margin-top:.75rem}} small,.aide{{color:#555}}
 input[type=url],input[type=text],input[type=password]{{width:100%;box-sizing:border-box;padding:.5rem;font:inherit;border:1px solid #888;border-radius:6px}}
 .case{{display:flex;gap:.5rem;align-items:flex-start;margin:1rem 0}}
 button{{font:inherit;font-weight:600;padding:.6rem 1.4rem;border:0;border-radius:6px;background:#0b5;color:#fff;cursor:pointer}}
 button:focus,input:focus{{outline:3px solid #06c;outline-offset:2px}} .err{{color:#a00}}
</style></head><body>{corps}</body></html>"""


class Handler(BaseHTTPRequestHandler):
    def envoyer(self, code: int, contenu: str):
        b = contenu.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path != f"/{TOKEN}":
            return self.envoyer(404, "Introuvable")
        self.envoyer(200, page(lire()))

    def do_POST(self):
        if self.path != f"/{TOKEN}":
            return self.envoyer(404, "Introuvable")
        n = min(int(self.headers.get("Content-Length", 0)), 10000)
        form = {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(n).decode()).items()}
        cfg, erreurs = valider(form, lire())
        if erreurs:
            return self.envoyer(400, page(cfg, erreurs))
        ecrire(cfg)
        self.envoyer(200, page(cfg, ok=True))
        print("CONFIGURATION ENREGISTRÉE dans", CONFIG, flush=True)
        threading.Thread(target=self.server.shutdown).start()

    def log_message(self, *args):  # pas de journal : rien de sensible dans le terminal
        pass


if __name__ == "__main__":
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    url = f"http://127.0.0.1:{srv.server_address[1]}/{TOKEN}"
    print("Page de configuration :", url, flush=True)
    webbrowser.open(url)
    srv.serve_forever()
