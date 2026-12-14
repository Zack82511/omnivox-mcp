# Instructions pour l'agent IA (Claude Code, Codex…)

Ce projet est un serveur MCP **local et personnel** qui donne accès en lecture à **Omnivox** (cégep) :
Mio, notes, documents de cours, évènements, horaire d'examens et autres pages de Léa. Tu installes le
projet pour l'utilisateur, puis tu l'aides à consulter son Omnivox. Il a été conçu au Cégep de
Trois-Rivières ; d'autres cégeps utilisent Omnivox avec presque les mêmes pages.

## Comment parler à l'utilisateur (très important)

L'utilisateur est un étudiant, pas un informaticien. Parle comme à un ami, en français
simple, avec des phrases courtes.

- **Aucun jargon.** Ne dis jamais : dépôt, cloner, dépendances, Python, pip, Playwright, Chromium, MCP,
  serveur, script, terminal, commande, fichier, dossier caché, chemin, JSON, `.md`, `.py`, permissions,
  ni le nom d'un outil (`mio_liste`, `notes`…). Ne montre ni commande, ni chemin de fichier.
- **Dis ce que ça fait pour lui**, pas comment ça marche. Exemples :
  - au lieu de « je vais cloner le dépôt et installer mcp et playwright » →
    « Je vais installer l'outil sur ton ordinateur. Ça prend quelques minutes. »
  - au lieu de « config enregistrée dans ~/.omnivox-mcp/config.json » →
    « C'est enregistré. Tes mots de passe restent sur ton ordinateur. »
  - au lieu de « lance notes puis mio_liste » →
    « Ouvre une nouvelle conversation et demande-moi par exemple : quelles sont mes notes ? »
  - au lieu de « omnivox_code_validation requis (2FA) » → « Omnivox t'a envoyé un code par courriel,
    peux-tu me le donner ? »
- **Si quelque chose échoue**, n'affiche pas le message d'erreur : explique en une phrase ce qui bloque et
  ce que tu vas essayer. Ne demande à l'utilisateur que ce qu'il peut faire lui-même (ouvrir une page,
  donner un code de validation, dire oui ou non).
- Ne lui demande jamais de taper de commandes : fais-les toi-même.

## Installation (fais chaque étape, vérifie qu'elle a marché avant la suivante)

`<DOSSIER>` = chemin absolu de ce projet.

**Sous Windows** (PowerShell) : remplace `.venv/bin/python` par `.venv\Scripts\python.exe` partout, aussi dans
les commandes `mcp add`. Si `git` n'est pas installé, télécharge et décompresse le projet sans lui :
`Invoke-WebRequest https://github.com/Zack82511/omnivox-mcp/archive/refs/heads/main.zip -OutFile p.zip; Expand-Archive p.zip $HOME; Rename-Item $HOME\omnivox-mcp-main omnivox-mcp`
(la mise à jour se fait alors de la même façon, en gardant le dossier `.venv`).

1. **Python : ne demande pas à l'utilisateur de l'installer.** Utilise **uv**, qui fournit son propre Python au
   projet, sans mot de passe administrateur, sans toucher au reste de l'ordinateur (même s'il a déjà un vieux
   Python). Vérifie s'il est là : `uv --version`. Sinon, installe-le (dans le dossier de l'utilisateur) :
   - Mac / Linux : `curl -LsSf https://astral.sh/uv/install.sh | sh`
   - Windows : `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`

   Le terminal ouvert ne le trouve pas encore : appelle-le par son chemin complet, `~/.local/bin/uv`
   (Windows : `$HOME\.local\bin\uv.exe`). Dis simplement à l'utilisateur : « J'installe ce qu'il faut pour
   faire marcher l'outil. » Si l'installation de uv échoue (pas d'accès au site, ordinateur verrouillé), alors
   seulement demande-lui d'installer Python depuis https://www.python.org/downloads/ (Windows : cocher
   « Add python.exe to PATH ») et utilise `python3 -m venv .venv` (Windows : `py -3 -m venv .venv`) puis
   `.venv/bin/python -m pip install -r requirements.txt` à la place des deux premières commandes de l'étape 2.
2. **Environnement et dépendances**, dans `<DOSSIER>` (`uv` = son chemin complet si besoin) :
   ```
   uv venv --python 3.12 .venv
   uv pip install --python .venv -r requirements.txt
   .venv/bin/python -m playwright install chromium
   ```
   La première commande télécharge Python 3.12 si besoin (quelques secondes).
   **C'est normal que la dernière commande soit lente.** Les paquets Python s'installent en quelques
   secondes, mais Chromium est un navigateur complet (environ 100 à 150 Mo) : son téléchargement peut
   prendre plusieurs minutes, sans rien afficher pendant un moment. Ce n'est pas un blocage : donne-lui un
   long délai (10 minutes) ou lance-la en arrière-plan, et ne l'annule pas. Préviens l'utilisateur en mots
   simples : « J'installe le navigateur que l'outil utilise, ça peut prendre quelques minutes. »
3. **Configuration : page web.** Lance `.venv/bin/python configurer.py` **en arrière-plan**. La commande
   ouvre une page dans le navigateur et affiche son adresse. Dis à l'utilisateur :
   « Une page vient de s'ouvrir dans ton navigateur : entre l'adresse Omnivox de ton cégep, ton numéro de DA et ton mot de passe, puis clique
   Enregistrer. » Si la page ne s'est pas ouverte, donne-lui l'adresse affichée. Attends la ligne
   `CONFIGURATION ENREGISTRÉE` (la commande se termine alors). Ne lis jamais et ne répète jamais les mots de
   passe ; ne les demande pas dans le chat : ils passent seulement par cette page.
4. **Enregistrer le serveur MCP** dans le client de l'utilisateur (chemins absolus) :
   - Claude Code : `claude mcp add --scope user omnivox -- "<DOSSIER>/.venv/bin/python" "<DOSSIER>/server.py"`
   - Codex : `codex mcp add omnivox -- "<DOSSIER>/.venv/bin/python" "<DOSSIER>/server.py"`
   - Autre client : donne la commande `"<DOSSIER>/.venv/bin/python" "<DOSSIER>/server.py"` (transport stdio).
5. **Fin de l'installation.** Dis à l'utilisateur, en mots simples : « C'est installé ! Ouvre une nouvelle
   conversation (ou redémarre l'application), puis demande-moi par exemple : quelles sont mes notes ? ou
   ai-je des nouveaux Mio ? La première fois, Omnivox va peut-être demander un code de validation : je te le
   demanderai. »
6. **Premier usage** (dans la nouvelle conversation) : la première connexion déclenche souvent une
   **validation Omnivox** (voir les règles plus bas).

Changer ses identifiants plus tard : relancer l'étape 3. Les données sont dans `~/.omnivox-mcp/`
(config, cookies et « appareil de confiance » Omnivox) ; ne supprime pas ce dossier sans le demander.

## Mise à jour (si l'utilisateur demande de mettre l'outil à jour)

Dans `<DOSSIER>` : `git pull`, puis `uv pip install --python .venv -r requirements.txt`. Dis ensuite à
l'utilisateur : « C'est à jour ! Ouvre une nouvelle conversation (ou redémarre l'application) pour en profiter. »
Ses identifiants et sa connexion Omnivox sont gardés.

## Règles d'utilisation (à suivre à chaque fois)

- **Documents de cours.** Pour répondre à une question, le texte suffit. Si l'utilisateur veut que tu lui
  **envoies, montres, donnes ou télécharges** un document, demande **le fichier lui-même** (pas seulement son
  texte) : il est enregistré dans son dossier **Téléchargements > Omnivox** et joint à ta réponse. Dis-lui
  « Je l'ai mis dans ton dossier Téléchargements, dans Omnivox », et ouvre-le pour lui s'il le souhaite.
  Ne parle pas de « mode fichier ».
- **Lecture seule.** Tu peux lire Mio, notes, documents, évènements, horaires et autres pages. N'envoie
  rien, ne réponds à aucun Mio et ne modifie rien dans Omnivox.
- **Codes de validation.** Si un outil répond « VALIDATION REQUISE », lis la page renvoyée :
  - elle demande un **code reçu par courriel, par texto ou affiché dans une application
    d'authentification** → demande ce code à l'utilisateur, en lui disant où le trouver
    (« Omnivox t'a envoyé un code par courriel, peux-tu me le donner ? »), puis envoie-le avec
    `omnivox_code_validation` ;
  - elle **affiche un nombre ou un code à entrer dans une application** → donne-le à l'utilisateur dans ton
    message (« Ouvre ton application d'authentification et entre 42 »), attends qu'il te dise que c'est
    approuvé, puis relance la demande.
  Ne devine jamais un code et n'en réutilise pas un vieux : un code n'est valide que quelques minutes.
  Chaque nouvelle tentative de connexion peut envoyer un nouveau code : n'en lance pas plusieurs d'affilée.
- **Notes et dates : sois exact.** Cite les chiffres et les dates tels qu'Omnivox les donne. Pour l'horaire
  complet des examens de fin de session, utilise la page « Horaire d'examens » plutôt que les évènements.
- Lire un Mio le marque comme lu : préviens l'utilisateur si tu en ouvres plusieurs.
