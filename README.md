# Omnivox – assistant IA personnel

Ton IA peut consulter **ton Omnivox** à ta place : Mio, notes, documents de cours, évènements, horaire
d'examens… Elle lit seulement : elle n'envoie rien et ne modifie rien.

## Installation (quelques minutes, sans terminal)

**Rien à installer d'avance :** pas besoin de Python ni de connaissances techniques. L'IA installe elle-même
tout ce qu'il faut, dans ton dossier personnel, sans mot de passe administrateur (Mac ou Windows). Il te faut
seulement **Claude Code** ou **Codex** sur ton ordinateur (application de bureau ou terminal, pas la version web
dans le navigateur, qui n'a pas accès à ton ordinateur).

1. Ouvre **Claude Code** ou **Codex**.
2. Colle ce message :
   > Installe ce projet pour moi en suivant son AGENTS.md : https://github.com/Zack82511/omnivox-mcp
3. Une page web s'ouvre : entre l'adresse Omnivox de ton cégep, ton numéro de DA et ton mot de passe, puis
   clique **Enregistrer**.
4. Ouvre une nouvelle conversation et demande par exemple : « Quelles sont mes notes ? »,
   « Quand sont mes examens finaux ? » ou « Montre-moi le plan de cours de chimie. »

Si Omnivox demande un **code de validation** (courriel, texto ou application), l'IA te le demande dans la
conversation, ou te donne le nombre à entrer dans ton application.

## Sécurité

- Tes identifiants restent **sur ton ordinateur** (`~/.omnivox-mcp/config.json`, lisible par toi seul).
  Ils ne sont envoyés qu'à Omnivox.
- Outil non officiel, ni de ton cégep ni de Skytech. Conçu au Cégep de Trois-Rivières.

## Pour l'agent IA

Clone ce dépôt dans le dossier personnel de l'utilisateur (`~/omnivox-mcp`), puis suis **AGENTS.md**.
