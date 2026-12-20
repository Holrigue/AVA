<p align="center">
  <img src="branding/ava-logo-336.webp" alt="Ava" width="168">
</p>

<p align="center"><b>Plateforme d'accompagnement numérique pour toute la famille, propulsée par votre propre IA : confidentielle, privée et locale.</b><br>
<i>Votre IA. Vos règles. Votre maison.</i></p>

<p align="center">
  <a href="https://github.com/Holrigue/AVA/releases/latest/download/ava-kit.zip"><img src="docs/demo/bouton-telecharger.svg" alt="Télécharger Ava pour Windows" width="340"></a><br>
  <sub>Gratuit, pour Windows 10 et 11. Ensuite, suivez l'<a href="#installation-rapide">installation rapide</a> : 6 étapes simples.</sub>
</p>

<p align="center">
  <img src="docs/demo/conversation.gif" alt="Une conversation avec Ava" width="860">
</p>

## En bref

**Ava** est une plateforme d'accompagnement numérique privée, open source et citoyenne, conçue pour la famille. Elle s'installe sur l'ordinateur ou le serveur de la maison : conversations, documents et comptes restent chez vous, sans abonnement ni service infonuagique. Aucune donnée ne quitte le foyer.

Chaque membre de la famille a son propre compte, et l'adulte responsable décide de ce à quoi chacun a accès, selon son âge. La personnalité d'Ava repose sur un principe : **accompagner plutôt que bloquer**. Elle répond franchement, ne juge jamais, signale les risques et les malentendus, et oriente vers les bonnes informations et les ressources officielles quand c'est nécessaire.

Ava est bâtie sur [Ollama](https://ollama.com) et [Open WebUI](https://openwebui.com).

> Toutes les captures ci-dessous viennent de l'application réelle, avec des comptes de test. Elles sont produites par `tests/ui/demo_captures.py`.

> [!IMPORTANT]
> **Projet en développement.** Ava évolue chaque semaine, en particulier **le développement du modèle d'IA d'Ava** (sa consigne, le choix et l'ajustement des modèles, l'encadrement selon l'âge). Jusqu'à la **version 1.0 officielle**, il est recommandé de nous partager vos commentaires, suggestions, signalements de bogues et correctifs directement sur ce dépôt GitHub (onglets *Issues* et *Pull requests*).

## Installation rapide

<p align="center">
  <a href="https://github.com/Holrigue/AVA/releases/latest/download/ava-kit.zip"><img src="docs/demo/bouton-telecharger.svg" alt="Télécharger Ava pour Windows" width="420"></a><br>
  <sub>Fichier <code>ava-kit.zip</code> (0,3 Mo). Le téléchargement commence tout de suite, sans compte GitHub.</sub>
</p>

### Avant de commencer

- Un ordinateur Windows 10 ou 11, avec 16 Go de mémoire (8 Go au minimum) et 30 Go d'espace libre.
- Une carte graphique NVIDIA rend Ava plus rapide, mais n'est pas obligatoire.
- Prévoyez de 20 à 60 minutes, surtout pour les téléchargements. Vous pouvez faire autre chose pendant ce temps.

### 1. Télécharger

Cliquez sur le bouton jaune **Télécharger Ava pour Windows**, ci-dessus. Le fichier `ava-kit.zip` arrive dans votre dossier **Téléchargements**.

### 2. Débloquer le fichier

Ouvrez le dossier **Téléchargements**. Faites un clic droit sur `ava-kit.zip`, puis choisissez **Propriétés**. Tout en bas de la fenêtre, cochez la case **Débloquer**, puis cliquez sur **OK**. Si la case n'apparaît pas, passez simplement à l'étape suivante.

### 3. Extraire

Faites un clic droit sur `ava-kit.zip`, choisissez **Extraire tout…**, puis cliquez sur **Extraire**. Un dossier `ava-kit` s'ouvre.

### 4. Lancer l'installation

Dans ce dossier, double-cliquez sur **Installer Ava**. Une fenêtre noire s'ouvre et vous guide, étape par étape.
- Quand elle pose une question, appuyez sur **Entrée** pour répondre oui.
- Si Windows affiche « Windows a protégé votre ordinateur », cliquez sur **Informations complémentaires**, puis sur **Exécuter quand même**.
- Si Windows demande « Voulez-vous autoriser cette application à apporter des modifications ? », cliquez sur **Oui**.

### 5. Seulement si Docker Desktop vient d'être installé

L'installateur s'arrête et vous le dit. Redémarrez l'ordinateur si Docker le demande, ouvrez **Docker Desktop** une première fois et acceptez ses conditions. Retournez ensuite dans le dossier `ava-kit` et double-cliquez de nouveau sur **Installer Ava** : l'installation reprend où elle s'était arrêtée.

### 6. Créer votre compte

À la fin, votre navigateur s'ouvre sur Ava. Entrez votre nom, un courriel et un mot de passe. Ce premier compte devient l'**administrateur** de votre Ava : gardez son mot de passe en lieu sûr. Le courriel sert seulement à vous connecter ; rien n'est envoyé.

### C'est prêt !

Pour revenir plus tard, double-cliquez sur l'icône **Ava** de votre Bureau.

<details>
<summary>Bon à savoir</summary>

- Internet ne sert que pendant l'installation. Ensuite, Ava fonctionne seulement sur votre ordinateur.
- Si Ava ne s'ouvre pas, ouvrez d'abord **Docker Desktop**, attendez qu'il soit prêt, puis double-cliquez sur l'icône **Ava**.
- Le kit installe le cœur d'Ava. La recherche web, l'encadrement selon l'âge et les comptes de la famille demandent encore une configuration manuelle ; leur installation automatique est prévue.
- Pour désinstaller, suivez le fichier `LISEZMOI.txt` du dossier `ava-kit`.

</details>

## Les fonctions

### Discuter avec Ava

Un accueil simple, quatre façons de discuter : **Ava** (conversation), **Web** (recherche), **Code** (programmation) et **Travail** (un espace à part, avec sa propre mémoire). Le modèle tourne sur le PC de la maison, sans Internet.

<p align="center"><img src="docs/demo/accueil-ordinateur.png" alt="Accueil d'Ava sur ordinateur" width="860"></p>

### Recherche web, façon moteur de recherche

Une vraie page de recherche, anonyme, qui passe par le relais [SearXNG](https://github.com/searxng/searxng) de la maison : sans compte ni pistage. **Ava résume** les résultats en direct avec des renvois numérotés vers les sources. Le **guide du numérique** en profite pour glisser une petite leçon (évaluer une source, repérer une arnaque). Onglets Tout, Nouvelles, Images et Vidéos ; filtre adulte réglable, toujours strict pour les enfants.

<p align="center"><img src="docs/demo/recherche.gif" alt="Recherche web avec Ava résume" width="860"></p>

<table><tr>
<td><img src="docs/demo/recherche.png" alt="Résultats et guide du numérique"></td>
<td><img src="docs/demo/recherche-images.png" alt="Recherche d'images"></td>
</tr></table>

### Ava t'explique

Quand Ava écrit du code ou fait une action technique, un panneau explique ce qu'elle vient de faire, en mots simples et selon l'âge : une image pour comprendre, les mots de la conversation, et un petit défi pour apprendre. Trois niveaux : plus simple, juste bien, plus précis.

<p align="center"><img src="docs/demo/ava-explique.png" alt="Ava t'explique, à côté d'une réponse de code" width="860"></p>

### Notes d'Ava

Un carnet de notes entre Keep et Docs : listes à cocher, épingles, couleurs, mise en page (encadrés, colonnes, tableaux). Ava peut organiser, titrer, trier et retrouver, sans changer un mot de ce que vous avez écrit. Pour les jeunes, un devoir est détecté : Ava aide à comprendre, elle ne fait pas l'exercice à leur place.

<p align="center"><img src="docs/demo/notes.gif" alt="Écrire une note dans Notes d'Ava" width="860"></p>

### Sur le cellulaire

Toute l'application s'utilise au doigt : un seul bouton Menu, les façons de discuter, les conversations, les projets et les outils.

<table><tr>
<td align="center"><img src="docs/demo/cellulaire.gif" alt="Ava sur cellulaire" width="280"></td>
<td align="center"><img src="docs/demo/menu-cellulaire.png" alt="Menu sur cellulaire" width="280"></td>
<td align="center"><img src="docs/demo/accueil-cellulaire.png" alt="Accueil sur cellulaire" width="280"></td>
</tr></table>

### Et aussi

Chaque membre a son compte, avec un encadrement adapté à son âge (voir [Selon l'âge](#selon-lâge--ce-qui-change-laccompagnement-et-les-limites)).

<table><tr>
<td align="center"><img src="docs/demo/enfant-cellulaire.png" alt="Accueil d'un compte enfant" width="280"></td>
<td>

- **Encadrement selon l'âge** : un filtre commun à tous les modes.
- **Autodéfense numérique** : 33 fiches claires (arnaques, mots de passe, vie privée, premier téléphone, cyberintimidation, ressources du Québec).
- **Travail** : un espace séparé dont la mémoire ne se mélange pas à la vie de famille.
- **Les yeux d'Ava** : elle décrit les images, avec un modèle de vision local.
- **Dictée et mode vocal** en français québécois.
- **Cloner Ava** : un kit pour installer sa propre Ava sur un autre PC.

</td>
</tr></table>

<p align="center"><img src="docs/demo/travail.png" alt="Mode Travail" width="860"></p>

## Selon l'âge : ce qui change, l'accompagnement et les limites

Devise d'Ava : **on ne limite pas, on encadre et on accompagne.** Ava répond à la vraie question, avec respect, sans faire la morale et sans refuser par réflexe. Quand un sujet ne convient pas à l'âge, elle explique pourquoi et propose une meilleure piste. L'encadrement s'applique à tous les modes (Ava, Web, Code) ; les adultes ne voient aucune différence.

| | Enfant (6 à 12 ans) | Ado (13 à 17 ans) | Adulte (Famille, Co-parent) |
|---|---|---|---|
| **Ton** | Phrases courtes et simples, chaleureux et encourageant, mots difficiles expliqués | Franc, direct et respectueux, comme un grand frère ou une grande sœur bien informé | Franc, sans jugement |
| **Sujets sensibles** | Pas de contenu sexuel, de violence détaillée, d'horreur, de drogues, d'armes ni de défis dangereux : Ava propose une version adaptée et invite à en parler avec un parent | Information juste et réduction des méfaits (alcool, drogues, sexualité, santé mentale, défis en ligne), sans encourager ni banaliser ; ressources comme Tel-jeunes | Réponses complètes, ressources officielles au besoin |
| **Sécurité en ligne** | Rappels de vie privée (nom, adresse, école, photos, mots de passe) ; un inconnu qui demande un secret, des photos ou une rencontre = signal d'alarme, dit clairement | Même vigilance, plus aide à juger les sources, les arnaques et la désinformation | Fiches Autodéfense numérique |
| **Détresse** | Ava prend la personne au sérieux, l'encourage à parler tout de suite à un adulte de confiance et donne les ressources d'aide | Pareil | Repères d'aide vérifiés (Québec et Canada) |
| **Recherche web** | Filtre strict, toujours | Filtre strict, toujours | Filtre modéré par défaut, réglable (strict ou désactivé) |
| **Code** | Créativité encouragée (jeux, dessins, histoires) ; jamais de clé, de compte, d'achat ni de téléchargement sans un parent | Projets encouragés, avec les bons réflexes (secrets, lire avant d'installer, demander avant de payer ou de publier) | Complet |
| **Notes et devoirs** | Un devoir est détecté : Ava aide à comprendre, elle ne fait pas l'exercice | Pareil | Ava organise les notes |
| **Ava t'explique** | Explications très simples | Adaptées à l'ado | Trois niveaux, au choix |
| **Mode Travail** | Non | Si le parent l'active | Oui |

### Gérer les membres de la famille

- **Le premier compte** créé devient l'**administrateur** (le parent responsable). Lui seul voit **Ma famille** (barre de gauche ; sur cellulaire : Menu → Gestion).
- **Ajouter un membre** : prénom et nom, courriel (pour se connecter), mot de passe temporaire et rôle : **Co-parent**, **Famille**, **Ado** ou **Enfant**. Ava prépare un message à copier que vous envoyez vous-même ; elle n'envoie rien, et le mot de passe se donne de vive voix.
- **Régler un membre** : sa fiche permet de changer son rôle, d'activer ou non la recherche web, la mémoire, l'envoi de fichiers et ses propres documents (les réglages s'appliquent à tout le groupe du rôle), et de **suspendre** ou réactiver son accès, sans rien effacer.
- **Co-parents** : un profil familial avec leurs propres bases de documents, privées.
- **Confidentialité entre membres** : chaque compte est séparé. Personne, pas même l'administrateur, ne lit les conversations des autres : l'accès de l'administrateur aux conversations est désactivé.
- **Signaler** : le drapeau, en bas à droite, envoie un problème ou une suggestion au parent administrateur ; seul le texte écrit est envoyé, jamais la conversation. Un adulte peut aussi le publier sur GitHub (formulaire « Signalement depuis Ava », rempli d'avance), pour aider l'équipe d'Ava ; ce n'est jamais proposé aux enfants ni aux ados.

## À venir

L'ordre peut changer d'ici la version 1.0.

- **Aide aux devoirs** : un accompagnement pas à pas, selon le niveau scolaire (comprendre la consigne, indices, vérifier sa réponse), sans jamais donner les réponses.
- **Le modèle d'IA d'Ava** : sa personnalité et son encadrement intégrés au modèle lui-même, validés par une batterie de tests.
- **Un mentor et une mascotte** pour les enfants et les ados.
- **Notes, prochaine version** : documents et carnets, images et vidéos.
- **Installation complète en un clic** : recherche web, encadrement selon l'âge et comptes de la famille inclus dans le kit.
- **Application Android** et accès depuis les appareils de la maison.
- **Espace de fichiers familial**, gardé à la maison.
- **Version Linux.**
- **Version 1.0 officielle.**

## Vie privée

- Ava fonctionne **sans Internet** : modèles, bases de connaissances et polices sont locaux ; télémétrie désactivée.
- Ce qui utilise Internet, par choix seulement : la recherche web (anonyme, par le relais de la maison), l'accès à distance et les mises à jour.
- Les conversations ne servent jamais à entraîner une IA.

## Sous le capot

| Élément | Rôle |
|---|---|
| [Ollama](https://ollama.com) | modèles d'IA locaux (famille Qwen3, vision qwen3-vl) |
| [Open WebUI](https://openwebui.com) v0.14 | comptes, conversations, bases de connaissances |
| `ui/ava-ui.js`, `ui/ava-ui.css` | l'interface d'Ava par-dessus Open WebUI (accueil, Recherche, Notes, Ava t'explique, Ma famille) |
| `scripts/fonctions/` | relais et filtres d'Open WebUI (recherche, encadrement selon l'âge, vision) |
| [SearXNG](https://github.com/searxng/searxng) | recherche web anonyme |
| `kit/` | le kit « Cloner Ava » |
| `tests/ui/` | tests d'interface Playwright (ordinateur et cellulaire, trois profils d'âge) |

Identité visuelle : [`branding/BRAND_GUIDELINES.md`](branding/BRAND_GUIDELINES.md).

