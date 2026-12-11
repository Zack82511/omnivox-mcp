"""Serveur MCP local Omnivox (individuel) : Mio, notes, documents, évènements, horaires, via un navigateur
automatisé. Configuration : python configurer.py"""
import asyncio
import base64
import io
import json
import os
import re
from urllib.parse import quote, unquote

from mcp.server import MCPServer
from mcp.types import BlobResourceContents, ContentBlock, EmbeddedResource, TextContent
from playwright.async_api import async_playwright
from pypdf import PdfReader

DATA = os.environ.get("OMNIVOX_MCP_DATA", os.path.join(os.path.expanduser("~"), ".omnivox-mcp"))
CONFIG = os.path.join(DATA, "config.json")
PAS_CONFIGURE = ("Pas encore configuré. Lance `python configurer.py` dans le dossier du projet (avec le Python de "
                 "son .venv) : une page web s'ouvre où l'utilisateur entre ses identifiants Omnivox.")
MAX_CHARS = 30000

try:
    with open(CONFIG) as _f:
        _cfg = json.load(_f)
except FileNotFoundError:
    _cfg = {}
BASE = _cfg.get("omnivox_url", "https://cegeptr.omnivox.ca").rstrip("/")
USER = _cfg.get("omnivox_user")
PASSWORD = _cfg.get("omnivox_pass")
MIO = BASE + "/WebApplication/Module.MIOE/Commun/Message/"

mcp = MCPServer(
    "omnivox",
    instructions=(
        "Accès en lecture au compte Omnivox (cégep) de l'utilisateur : Mio, notes, documents, évènements, horaires "
        "et autres pages. Si un outil répond VALIDATION REQUISE : demande à l'utilisateur le code reçu (courriel, "
        "texto ou application) puis appelle omnivox_code_validation ; ou, si la page affiche un nombre à entrer "
        "dans une application, donne-le-lui dans ton message et relance l'outil quand il a approuvé. Ne devine "
        "jamais un code. Pour envoyer, montrer ou télécharger un document de cours : document_lire avec "
        "fichier=True (le fichier est enregistré dans Téléchargements > Omnivox). L'utilisateur n'est pas informaticien : parle en français simple, sans jargon (pas de "
        "noms d'outils, de fichiers, de commandes ni de messages d'erreur bruts)."),
)
_lock = asyncio.Lock()
_page = None
_code_pending = None  # texte de la page de validation : on ne relance pas la connexion (chaque essai renvoie un code)


def clean(text: str) -> str:
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return text[:MAX_CHARS]


async def page():
    global _page
    if not (USER and PASSWORD):
        raise RuntimeError(PAS_CONFIGURE)
    if _page is None:
        os.makedirs(DATA, exist_ok=True)
        pw = await async_playwright().start()
        # Profil persistant : garde les cookies et l'« appareil de confiance » (pas de code à chaque fois).
        # shortcut: un seul serveur à la fois peut ouvrir ce profil ; à revoir si deux sessions IA le lancent ensemble
        ctx = await pw.chromium.launch_persistent_context(os.path.join(DATA, "profile"), headless=True, locale="fr-CA")
        _page = ctx.pages[0] if ctx.pages else await ctx.new_page()
    return _page


class NeedCode(Exception):
    pass


async def portal():
    """Ouvre l'accueil du portail, en se connectant au besoin."""
    global _code_pending
    p = await page()
    if _code_pending:
        await p.reload()
        await p.wait_for_load_state("networkidle")
        if "/Login/" in p.url or "/intr" not in p.url:  # validation toujours en attente
            _code_pending = clean(await p.inner_text("body"))[:1500]
            raise NeedCode(_code_pending)
        _code_pending = None  # approuvé (ex. dans une application) entre-temps
    await p.goto(BASE + "/intr/")
    if "/Login/" in p.url:
        await p.fill("#Identifiant", USER)
        await p.fill("#Password", PASSWORD)
        await p.click("#formLogin button[type=submit]")
        await p.wait_for_load_state("networkidle")
        if "/intr" not in p.url:
            if await p.locator("#Password").count():
                raise RuntimeError("Connexion refusée : identifiant ou mot de passe Omnivox incorrect. Refais la configuration.")
            _code_pending = clean(await p.inner_text("body"))[:1500]
            raise NeedCode(_code_pending)
    return p


async def follow(p, text: str):
    """Suit le premier lien dont le texte correspond (les liens Omnivox portent des jetons de session)."""
    link = p.locator("a").filter(has_text=re.compile(text, re.I)).first
    if not await link.count():
        raise ValueError(f"Lien introuvable : {text}")
    await p.goto(await link.evaluate("a => a.href"))  # Léa interroge le serveur en continu : pas de « networkidle »
    # Les services passent par une ou plusieurs pages relais qui redirigent en JavaScript : on attend l'URL finale
    for _ in range(15):
        url = p.url
        await p.wait_for_timeout(700)
        await p.wait_for_load_state()
        if p.url == url:
            break


async def lea(section: str | None = None):
    p = await portal()
    await follow(p, r"^\s*Léa\s*$")
    if section:
        await follow(p, rf"^\s*{section}\s*$")
    return p


async def body_text(p) -> str:
    txt = await p.inner_text("body")
    # Le menu de Léa répète les mêmes liens en haut de chaque page : on garde ce qui suit « Version imprimable »
    return clean(txt.split("Version imprimable", 1)[-1])


async def run(coro):
    async with _lock:
        try:
            return await coro
        except NeedCode as e:
            return ("VALIDATION REQUISE par Omnivox. Lis la page ci-dessous. Si elle demande un code (reçu par "
                    "courriel, par texto ou affiché dans une application d'authentification), demande ce code à "
                    "l'utilisateur, puis appelle omnivox_code_validation. Si elle affiche un nombre ou un code à "
                    "entrer dans une application, donne-le à l'utilisateur dans ton message ; quand il a approuvé, "
                    f"relance l'outil voulu.\nPage :\n{e}")
        except Exception as e:  # le SDK masque le message des exceptions : on le renvoie en texte pour l'IA
            return f"ERREUR : {e}"[:1500]


# ---------- Connexion ----------

@mcp.tool()
async def omnivox_code_validation(code: str) -> str:
    """Envoie le code de validation (reçu par courriel, texto ou application d'authentification) quand un outil
    a répondu VALIDATION REQUISE. Ne jamais inventer de code : le demander à l'utilisateur."""
    async def go():
        global _code_pending
        p = await page()
        fields = await p.locator("input:visible[type=text], input:visible[type=tel], input:visible[type=number]").all()
        if len(fields) >= len(code) > 1:  # une case par chiffre
            for f, c in zip(fields, code):
                await f.fill(c)
        else:
            await fields[0].fill(code)
        for box in await p.locator("input[type=checkbox]").all():
            await box.check(force=True)  # « faire confiance à cet appareil » (case souvent masquée par le style)
        await p.wait_for_timeout(1000)
        if "/intr" not in p.url:  # certaines pages valident seules au 6e chiffre
            await p.get_by_text(re.compile(r"^\s*Valider\s*$")).last.click()
        await p.wait_for_load_state("networkidle")
        await p.wait_for_timeout(1500)
        if "/intr" in p.url:
            _code_pending = None
            return "Connecté."
        return clean(await p.inner_text("body"))[:1500]
    return await run(go())


# ---------- Mio ----------

@mcp.tool()
async def mio_liste(page_no: int = 1) -> list[dict] | str:
    """Liste les Mio reçus (50 par page) : id, expéditeur, sujet, aperçu, date, lu."""
    async def go():
        p = await portal()
        await p.goto(BASE + "/intr/Module/ServicesExterne/RedirigeMio.ashx")  # ouvre la session Mio
        await p.goto(MIO + "MioListe.aspx")
        if page_no > 1:
            await p.locator("a").filter(has_text=re.compile(rf"^\s*{page_no}\s*$")).first.click()
            await p.wait_for_load_state()
        return await p.evaluate("""() => [...document.querySelectorAll('tr[id^=tr]')].map(r => ({
            id: r.querySelector('input[id^=chk]').id.slice(3),
            de: r.querySelector('.name')?.innerText.trim(),
            sujet: r.querySelector('.lsTdTitle em')?.innerText.trim(),
            apercu: r.querySelector('.lsTdTitle div')?.innerText.trim().slice(0, 160),
            date: r.querySelector('.date span')?.innerText.trim(),
            lu: !(r.querySelector('.stateIcon title')?.id || '').includes('NonLu'),
            piece_jointe: r.textContent.includes('fichier joint'),
        }))""")
    return await run(go())


@mcp.tool()
async def mio_lire(id: str) -> str:
    """Lit un Mio complet (id donné par mio_liste). Le Mio sera marqué comme lu."""
    async def go():
        p = await portal()
        await p.goto(BASE + "/intr/Module/ServicesExterne/RedirigeMio.ashx")
        await p.goto(MIO + "MioDetail.aspx?m=" + id)
        d = await p.evaluate("""() => {
            const t = s => document.querySelector(s)?.innerText.trim() || '';
            const pj = [...document.querySelectorAll('a')].map(a => a.innerText.trim())
                .filter(x => /\\.(pdf|docx?|xlsx?|pptx?|zip|png|jpe?g|txt)/i.test(x));
            return {sujet: t('.cSujet'), de: t('.cDe'), date: t('.cDate'), contenu: t('#contenuWrapper'), pj};
        }""")
        pj = ("\nPièces jointes : " + ", ".join(d["pj"])) if d["pj"] else ""
        return clean(f"Sujet : {d['sujet']}\nDe : {d['de']}\nDate : {d['date']}{pj}\n\n{d['contenu']}")
    return await run(go())


# ---------- Évènements ----------

@mcp.tool()
async def evenements() -> list[dict] | str:
    """Évènements de l'accueil Omnivox (travaux, évaluations, calendrier scolaire, examens) sur quelques semaines.
    Incomplet pour les examens finaux : pour l'horaire complet, utiliser page_omnivox("Horaire d'examens")."""
    async def go():
        p = await portal()
        # La page remplit les évènements en AJAX (parfois pas du tout) : on appelle le même service directement
        return await p.evaluate("""async () => {
            const r = await fetch('/intr/UI/WebParts/Intraflex_CalendrierScolaire/WebService/EvenementsWebService.asmx/GetFirstLoad?isMobile=false',
                                  {headers: {'Content-Type': 'application/json; charset=utf-8'}});
            // la réponse ASMX contient du texte en trop après le JSON : on ne lit que la chaîne "html"
            const html = JSON.parse((await r.text()).match(/^\\{"html":("(?:[^"\\\\]|\\\\.)*")/s)[1]);
            const doc = new DOMParser().parseFromString(html, 'text/html');
            return [...doc.querySelectorAll('.carte-evenement')].map(c => {
            const t = s => { const e = c.querySelector(s); if (!e) return undefined;
                // textContent : les cartes hors écran du carrousel n'ont pas d'innerText
                return [...e.childNodes].map(n => n.textContent.trim().replace(/\\s+/g, ' ')).filter(Boolean).join(' · ') || undefined; };
            return {
                date: [t('.nom-jour-semaine'), t('.no-jour'), t('.nom-mois')].filter(Boolean).join(' '),
                heure: t('.carte-portail-border'), type: t('.carte-portail-type'), titre: t('.carte-portail-titre'),
                local: t('.carte-portail-local'), details: t('.carte-portail-desc'),
                categorie: [...c.classList].find(k => k.startsWith('categorie_'))?.slice(10),
            };
        }).filter(e => e.titre || e.details); }""") or (
            "Aucun évènement trouvé. Page : " + p.url.split("?")[0] + "\n" + clean(await p.inner_text("body"))[:1500])
    return await run(go())


# ---------- Notes ----------

@mcp.tool()
async def notes(cours: str | None = None) -> str:
    """Notes d'évaluation. Sans argument : sommaire de tous les cours (note, moyenne du groupe, absences).
    Avec `cours` (nom ou code, ex. « Chimie » ou « 202-SN1 ») : détail de chaque évaluation du cours."""
    async def go():
        p = await lea("Notes d'évaluation")
        if cours:
            link = p.locator("a").filter(has_text=re.compile(re.escape(cours), re.I)).first
            if not await link.count():
                # Le lien porte le nom du cours ; le code est dans la même ligne
                row = p.locator("tr").filter(has_text=re.compile(re.escape(cours), re.I)).last
                link = row.locator("a").first
            await p.goto(await link.evaluate("a => a.href"))
            return await body_text(p)
        return (await body_text(p)).split("\nMoyenne actuelle")[0]  # le reste est le texte du graphique
    return await run(go())


# ---------- Documents ----------

async def course_docs(p, cours: str):
    # Cherche dans toute la ligne (nom + code) ; le nom exact passe avant (« Calcul différentiel » ≠ « Activité … en calcul différentiel »)
    titre = await p.evaluate("""q => {
        const n = s => s.normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase().replace(/\\s+/g, ' ').trim();
        q = n(q);
        const rows = [...document.querySelectorAll('tr')].filter(r => !r.querySelector('tr') && r.querySelector('a') && n(r.innerText).includes(q));
        const exact = r => n(r.querySelector('a').innerText) === q ? 0 : 1;
        rows.sort((a, b) => exact(a) - exact(b) || a.innerText.length - b.innerText.length);
        return rows.length ? rows[0].querySelector('a').innerText.trim() : null; }""", cours)
    if not titre:
        raise ValueError(f"Cours introuvable : {cours}. Cours disponibles :\n" + await body_text(p))
    await follow(p, r"^\s*" + re.escape(titre) + r"\s*$")
    return p.locator("a.lblTitreDocumentDansListe")


@mcp.tool()
async def documents(cours: str | None = None) -> str | list[dict]:
    """Documents distribués par les enseignants. Sans argument : sommaire par cours.
    Avec `cours` (nom ou code) : liste numérotée des documents du cours, à passer à document_lire."""
    async def go():
        p = await lea("Documents de cours")
        if not cours:
            return await body_text(p)
        await course_docs(p, cours)
        return await p.evaluate("""() => {
            let cat = '';
            return [...document.querySelectorAll('a.boutonEnabled, a.lblTitreDocumentDansListe')].flatMap(a => {
                if (a.classList.contains('boutonEnabled')) { cat = a.innerText.trim(); return []; }
                const row = a.closest('tr');
                return [{titre: a.innerText.trim(), categorie: cat,
                         infos: row ? row.innerText.replace(a.innerText, '').trim().replace(/\\s+/g, ' ').slice(0, 200) : ''}];
            }).map((d, i) => ({no: i + 1, ...d}));
        }""")
    return await run(go())


@mcp.tool()
async def document_lire(cours: str, no: int, fichier: bool = False) -> str | list[ContentBlock]:
    """Récupère le document n° `no` (voir documents(cours)) et renvoie son texte (PDF) ou ses infos.
    Quand l'utilisateur demande de lui ENVOYER, MONTRER, DONNER ou TÉLÉCHARGER un document : `fichier=True`.
    Le fichier est alors enregistré dans son dossier Téléchargements > Omnivox et joint à la réponse
    (PDF, Word…, joint jusqu'à 10 Mo). Aussi utile pour voir des figures, tableaux ou formules."""
    async def go():
        p = await lea("Documents de cours")
        links = await course_docs(p, cours)
        href = await links.nth(no - 1).evaluate("a => a.href")
        r = await p.context.request.get(href)
        ctype = r.headers.get("content-type", "")
        data = await r.body()
        if fichier and "html" not in ctype:
            nom = (re.findall(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', r.headers.get("content-disposition", "")) or [f"document-{no}"])[0]
            nom = re.sub(r'[\\/:*?"<>|]', "_", os.path.basename(unquote(nom))).strip() or f"document-{no}"
            # Copie dans Téléchargements : certains clients (ex. Codex) reçoivent la pièce jointe sans l'afficher
            dossier = os.path.join(os.path.expanduser("~"), "Downloads", "Omnivox")
            os.makedirs(dossier, exist_ok=True)
            chemin = os.path.join(dossier, nom)
            with open(chemin, "wb") as fh:
                fh.write(data)
            info = (f"Fichier enregistré sur l'ordinateur de l'utilisateur : {chemin} (dossier Téléchargements > Omnivox). "
                    "Dis-lui où le trouver ; tu peux aussi l'ouvrir pour lui.")
            if len(data) > 10_000_000:
                return info + f" Trop gros ({len(data) // 1_000_000} Mo) pour être joint à cette réponse."
            mime = ctype.split(";")[0].strip() or "application/octet-stream"
            return [TextContent(type="text", text=f"{info} Fichier aussi joint : {nom} ({mime}, {len(data) // 1024} Ko)."),
                    EmbeddedResource(type="resource", resource=BlobResourceContents(
                        uri=f"omnivox://documents/{quote(nom)}", mimeType=mime, blob=base64.b64encode(data).decode()))]
        if "pdf" in ctype or data[:4] == b"%PDF":
            text = "\n".join(pg.extract_text() or "" for pg in PdfReader(io.BytesIO(data)).pages)
            return clean(text) or "PDF sans texte extractible (probablement scanné)."
        if "html" in ctype:
            # Page de visualisation (lien externe, vidéo, texte) : on renvoie son contenu
            await p.goto(href)
            return await body_text(p) + "\nURL : " + p.url.split("?")[0]
        # shortcut: Word/PowerPoint/zip non convertis en texte, à ajouter si besoin (python-docx, etc.)
        return f"Fichier {ctype}, {len(data)} octets : format non converti en texte."
    return await run(go())


# ---------- Pages génériques ----------

@mcp.tool()
async def page_omnivox(service: str) -> str:
    """Lit n'importe quel service du portail par son nom de lien, ex. « Horaire d'examens » (horaire complet des
    examens finaux, avec local et surveillant), « Horaire de cours »,
    « Résultats - Bulletin », « Fréquentation scolaire », « Grille de cheminement », « Centre de paiement »."""
    async def go():
        p = await portal()
        await follow(p, re.escape(service))
        # Pages « choix de la session » : la session en cours est déjà sélectionnée, on valide le formulaire
        submit = p.locator("input[type=submit]:visible, button[type=submit]:visible")
        if await p.locator("select:visible").count() and await submit.count() == 1:
            async with p.expect_navigation():
                await submit.click()
        return clean(await p.inner_text("body"))
    return await run(go())


@mcp.tool()
async def page_lea(section: str) -> str:
    """Lit une section de Léa par son nom, ex. « Travaux », « Liste de mes absences », « Calendrier »,
    « Infos sur vos enseignants », « Classes à distance », « Forum de classe »."""
    async def go():
        p = await lea(re.escape(section))
        return await body_text(p)
    return await run(go())



if __name__ == "__main__":
    mcp.run()  # stdio : lancé par Claude Code / Codex
