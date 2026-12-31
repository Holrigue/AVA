<p align="center">
  <img src="branding/ava-logo-336.webp" alt="Ava" width="168">
</p>

<p align="center"><b>Plateforme d'accompagnement numérique pour toute la famille, propulsée par votre propre IA.</b><br>
<i>Aucune télémétrie : confidentielle, privée et locale.</i></p>

<p align="center">
  <a href="https://github.com/Holrigue/AVA/releases/latest/download/ava-kit.zip"><img src="docs/demo/bouton-telecharger.svg" alt="Télécharger Ava pour Windows" width="340"></a><br>
  <sub>Gratuit, pour Windows 10 et 11. Ensuite, suivez l'<a href="#installation-rapide">installation rapide</a> : 6 étapes simples.</sub>
</p>

<p align="center">
  <a href="https://holrigue.github.io/AVA/essai/"><img src="docs/demo/bouton-essayer.svg" alt="Essayer la démo en ligne" width="340"></a><br>
  <sub>Pas encore prêt à installer ? <a href="#testez-ava-avant-de-la-télécharger">Essayez Ava dans votre navigateur</a> : rien à télécharger, aucun compte.</sub>
</p>

<p align="center">
  <img src="docs/demo/conversation.gif" alt="Une conversation avec Ava" width="860">
</p>

## En bref

**Ava** est une plateforme d'accompagnement numérique privée, gratuite et citoyenne, au code source public, conçue pour la famille. Elle s'installe sur l'ordinateur ou le serveur de la maison : conversations, documents et comptes restent chez vous, sans abonnement ni service infonuagique. Aucune donnée ne quitte le foyer.

Chaque membre de la famille a son propre compte, et l'adulte responsable décide de ce à quoi chacun a accès, selon son âge. La personnalité d'Ava repose sur un principe : **accompagner plutôt que bloquer**. Elle répond franchement, ne juge jamais, signale les risques et les malentendus, et oriente vers les bonnes informations et les ressources officielles quand c'est nécessaire.

Ava est bâtie sur [Ollama](https://ollama.com) et [Open WebUI](https://openwebui.com).

> Toutes les captures ci-dessous, sauf celle de la démo en ligne, viennent de l'application réelle, avec des comptes de test. Elles sont produites par `tests/ui/demo_captures.py`.

> [!IMPORTANT]
> **Projet en développement.** Ava évolue chaque semaine, en particulier **le développement du modèle d'IA d'Ava** (sa consigne, le choix et l'ajustement des modèles, l'encadrement selon l'âge). Jusqu'à la **version 1.0 officielle**, il est recommandé de nous partager vos commentaires, suggestions, signalements de bogues et correctifs directement sur ce dépôt GitHub (onglets *Issues* et *Pull requests*).

## Testez AVA avant de la télécharger

<p align="center">
  <a href="https://holrigue.github.io/AVA/essai/"><img src="docs/demo/essai.png" alt="La démo en ligne d'Ava : une question sur un texto d'arnaque, avec une réponse adaptée à un ado" width="860"></a>
</p>

Envie de voir Ava avant de l'installer ? **[Ouvrez la démo en ligne](https://holrigue.github.io/AVA/essai/)**, sur ordinateur ou sur cellulaire. Elle reprend l'interface d'Ava et se parcourt comme la vraie :

- **Changez de profil** (Enfant, Ado ou Adulte) et posez la même question : Ava change de ton, de niveau de détail et d'accompagnement.
- **Essayez les modes** Ava, Web, Code (avec « Ava t'explique ») et Travail, ainsi que les Notes, le drapeau de signalement et, pour l'adulte, Ma famille.
- **Parcourez la vraie Boîte à outils** d'autodéfense numérique : les 34 fiches complètes y sont.
- **Suivez la visite guidée**, comme celle qui accueille chaque membre de la famille dans Ava.

Bon à savoir : la démo est **simulée**. Ava y répond à une série de questions préparées, et la recherche web y montre des résultats d'exemple. Rien de ce que vous tapez n'est envoyé : la page n'a ni compte, ni témoin, ni mesure d'audience, et vos notes de démo restent dans votre navigateur. Pour une Ava qui répond vraiment à tout, chez vous, passez à l'[installation rapide](#installation-rapide).

<sub>La démo tient dans un seul fichier : [`docs/essai/index.html`](docs/essai/index.html). Elle s'ouvre aussi hors ligne : téléchargez le dépôt, puis double-cliquez sur ce fichier.</sub>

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

### Mettre Ava à jour

Si vous l'acceptez, Ava avertit l'administrateur dans l'appli quand une nouvelle version est publiée. Une fois par jour, elle regarde la page publique du projet sur GitHub, sans rien envoyer sur vous ni sur votre famille. Vous pouvez changer d'avis dans **Réglages**, section **Ava**, **Mises à jour**.

Pour mettre à jour, téléchargez le nouveau `ava-kit.zip` et refaites les étapes 2 à 4. Vos comptes et vos conversations sont gardés.

<details>
<summary>Bon à savoir</summary>

- Internet sert pendant l'installation (logiciels et modèles d'IA). Ensuite, seulement si vous l'acceptez : pour la recherche web (les mots-clés passent par un relais privé installé sur votre ordinateur, sans compte ni témoin) et pour vérifier une fois par jour s'il existe une nouvelle version. Vos conversations restent sur votre ordinateur.
- Si Ava ne s'ouvre pas, ouvrez d'abord **Docker Desktop**, attendez qu'il soit prêt, puis double-cliquez sur l'icône **Ava**.
- Le kit installe Ava au complet, avec les mêmes fonctions que l'Ava d'origine. À votre première visite comme administrateur, Ava termine son installation d'elle-même (une ou deux minutes) : modes Ava, Web, Code, Autodéfense numérique et Mes sources, encadrement selon l'âge, vérification des faits, vision et « Ma famille ». Gardez la page ouverte pendant ce temps.
- Pour désinstaller, suivez le fichier `LISEZMOI.txt` du dossier `ava-kit`.

</details>

## Les fonctions

### Discuter avec Ava

Un accueil simple, quatre façons de discuter : **Ava** (conversation), **Web** (recherche), **Code** (programmation) et **Travail** (un espace à part, avec sa propre mémoire). Le modèle tourne sur le PC de la maison, sans Internet.

<p align="center"><img src="docs/demo/accueil-ordinateur.png" alt="Accueil d'Ava sur ordinateur" width="860"></p>

### Montrer une image à Ava

Joignez une photo ou une capture d'écran : Ava la regarde avec un modèle de vision local, et l'image ne quitte pas l'ordinateur.

<table><tr>
<td align="center"><img src="docs/demo/yeux-question.jpg" alt="Une capture d'écran d'un texto louche, avec la question : est-ce que c'est une arnaque ?" width="420"></td>
<td align="center"><img src="docs/demo/yeux-ava.jpg" alt="Ava répond que c'est très probablement une arnaque et explique quoi faire" width="420"></td>
</tr></table>
<sub>Texto fictif, créé pour la démonstration.</sub>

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

### Mes sources : Ava répond seulement à partir de vos documents

Donnez à Ava un corpus (notes de cours, articles, plan de cours, papiers de la maison) : en mode **« Ava – Mes sources »**, elle répond **seulement** à partir de ces documents, avec une source pour chaque affirmation, et dit clairement « je ne trouve pas ça dans tes sources » quand l'information n'y est pas, même si elle la connaît. Pratique pour l'enseignement et la recherche, pour l'élève qui révise, comme pour retrouver une clause dans un contrat ou une garantie.

- **Utilisation** : choisissez le modèle « Ava – Mes sources », tapez `#` dans la boîte de message et choisissez une base de documents (ou joignez un fichier). Les sources citées s'affichent sous la réponse.
- **Rien ne sort de la maison** : aucune recherche web, aucune vérification en ligne. Avant de répondre, Ava vérifie que la lecture des documents et le modèle tournent sur l'ordinateur ou le réseau de la maison ; sinon, elle refuse et n'envoie rien. Le code est public, et l'essai le plus simple reste de couper Internet : ce mode continue de répondre.
- **Fidèle** : si les passages trouvés ne permettent pas de répondre, le refus vient d'une règle, pas de la bonne volonté du modèle ; quand deux sources se contredisent, Ava le dit ; une réponse sans citation est signalée.
- **Gros corpus** : `python scripts/ava_sources_import.py <dossier> --base "Nom du cours"` importe tout un dossier (reprend là où il s'était arrêté). Installation du mode : avec le kit, rien à faire, il s'installe tout seul à la première visite de l'administrateur ; sur une installation faite à la main, `python scripts/owui_sources.py`.
- **Limites honnêtes** : excellent pour les questions précises (« que dit l'auteur sur… », « trouve les passages qui parlent de… ») ; pour une synthèse de tout un corpus d'un coup, un modèle local lit moins de texte à la fois que les grands services infonuagiques. Les PDF numérisés (images) demandent une reconnaissance de texte, pas encore incluse. Les types de fichiers permis (PDF, Word…) se règlent dans Administration > Réglages > Documents.

### Autodéfense numérique : la boîte à outils de la famille

Une bibliothèque de **34 fiches originales**, en français québécois, pour se protéger en ligne **sans tout bloquer** : on accompagne plutôt que d'interdire. Chaque fiche va droit au but (l'essentiel, les signaux d'alerte, les bons gestes, quoi faire si c'est arrivé) et renvoie vers des ressources officielles du Québec et du Canada.

<table><tr>
<td align="center"><img src="docs/demo/autodefense.png" alt="Boîte à outils : autodéfense numérique" width="420"></td>
<td align="center"><img src="docs/demo/autodefense-fiche.png" alt="Une fiche : hameçonnage, arnaques et fraudes" width="420"></td>
</tr></table>

- **Où la trouver** : l'icône du bouclier dans le rail de gauche ; sur cellulaire, **Menu**, section **Outils**.
- **Pour qui** : un filtre en haut trie les fiches par public (Tout le monde, Parents, Ados et adultes).
- **Demander à Ava** : une question libre (« ce courriel est-il une arnaque ? ») ou une des questions toutes prêtes de chaque fiche ouvre une conversation avec Ava sur le sujet.
- **Gardez l'esprit critique** : les lois et procédures évoluent ; vérifiez sur le site officiel avant une démarche importante. Ava peut se tromper et ne remplace pas un professionnel.

<details>
<summary><b>Les 34 fiches</b> (cliquez pour les lire directement ici)</summary>

| # | Fiche | Pour |
|---|---|---|
| 01 | [Faire une bonne recherche en ligne](autodefense/01-recherche-en-ligne.md) | Tout le monde |
| 02 | [Évaluer une information : opinion, argument ou preuve scientifique](autodefense/02-evaluer-information.md) | Ados et adultes |
| 03 | [Désinformation, hypertrucages et contenus générés par l'IA](autodefense/03-desinformation-ia.md) | Ados et adultes |
| 04 | [Hameçonnage, arnaques et fraudes](autodefense/04-hameconnage-arnaques.md) | Tout le monde |
| 05 | [Mots de passe, gestionnaire et double authentification](autodefense/05-mots-de-passe-2fa.md) | Tout le monde |
| 06 | [Protéger le réseau de la maison](autodefense/06-reseau-maison.md) | Parents |
| 07 | [Télés, assistants vocaux et objets connectés](autodefense/07-objets-connectes.md) | Parents |
| 08 | [Fournisseur Internet, DNS et RPV : qui voit quoi](autodefense/08-fournisseur-dns-rpv.md) | Ados et adultes |
| 09 | [Fuites de données : prévenir et réagir](autodefense/09-fuites-de-donnees.md) | Parents |
| 10 | [Réseaux sociaux, photos et localisation](autodefense/10-reseaux-sociaux.md) | Ados et adultes |
| 11 | [Les recoins du web à éviter, et pourquoi](autodefense/11-recoins-du-web.md) | Ados et adultes |
| 12 | [Enfants et ados : accompagner selon l'âge](autodefense/12-enfants-ados.md) | Parents |
| 13 | [Tes droits au Québec et au Canada](autodefense/13-droits-quebec-canada.md) | Parents |
| 14 | [Bien utiliser l'intelligence artificielle](autodefense/14-bien-utiliser-ia.md) | Tout le monde |
| 15 | [Qu'est-ce que Tor ? Pourquoi et comment l'utiliser de manière éthique](autodefense/15-tor.md) | Ados et adultes |
| 16 | [Les ondes et les hertz : éléments importants et faillibles dans votre foyer](autodefense/16-ondes-et-frequences.md) | Parents |
| 17 | [RPV (VPN) : usages, limites, mensonges et vérités](autodefense/17-vpn-mythes-verites.md) | Ados et adultes |
| 18 | [Vos données personnelles : pourquoi en garder le contrôle](autodefense/18-donnees-personnelles.md) | Tout le monde |
| 19 | [Montres de sport, barres de son, aspirateurs robots : ton téléphone n'a pas besoin de t'écouter](autodefense/19-objets-qui-ecoutent.md) | Ados et adultes |
| 20 | [Jouets technos : pourquoi s'en méfier](autodefense/20-jouets-technos.md) | Parents |
| 21 | [Les enfants et YouTube : pourquoi un contenu jeunesse choisi vaut mieux que l'algorithme](autodefense/21-contenu-jeunesse.md) | Parents |
| 22 | [Pourquoi ne pas totalement limiter votre enfant sur le web, et comment faire](autodefense/22-ne-pas-tout-bloquer.md) | Parents |
| 23 | [Avez-vous peur des bonnes choses ? Fortnite, Roblox et le vrai risque des jeux](autodefense/23-peur-des-bonnes-choses.md) | Parents |
| 24 | [Témoins (cookies) : réduire le pistage publicitaire de toute la famille](autodefense/24-temoins-cookies-pistage.md) | Ados et adultes |
| 25 | [Applications de rencontre : se protéger sans se fermer](autodefense/25-applications-rencontre.md) | Ados et adultes |
| 26 | [Jeux vidéo, coffres à butin et jeu d'argent](autodefense/26-jeux-coffres-butin.md) | Parents |
| 27 | [La cyberintimidation : quoi faire (pour les jeunes)](autodefense/27-cyberintimidation.md) | Tout le monde |
| 28 | [Le premier téléphone de mon enfant](autodefense/28-premier-telephone.md) | Parents |
| 29 | [Applications de santé menstruelle : protéger des données très intimes](autodefense/29-applications-sante-menstruelle.md) | Ados et adultes |
| 30 | [L'héritage numérique : que deviennent mes comptes à mon décès ?](autodefense/30-heritage-numerique.md) | Ados et adultes |
| 31 | [Caméras de surveillance et voisinage : ce que dit la loi au Québec](autodefense/31-cameras-voisinage.md) | Ados et adultes |
| 32 | [Bottin des ressources du Québec : apprendre, obtenir de l'aide, en parler](autodefense/32-ressources-quebec.md) | Tout le monde |
| 33 | [La recherche web d'Ava : ce qui sort de la maison, et comment aller plus loin](autodefense/33-recherche-web-ava.md) | Parents |
| 34 | [Une IA à la maison : à quoi s'attendre, et pourquoi c'est parfois plus long](autodefense/34-ia-maison-attentes.md) | Tout le monde |

</details>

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

- **Visite guidée** : à la première utilisation, Ava montre ses fonctions une à une, avec des mots adaptés à l'âge. On peut la revoir en tout temps.
- **Encadrement selon l'âge** : un filtre commun à tous les modes.
- **Autodéfense numérique** : 34 fiches claires pour toute la famille (voir [la boîte à outils](#autodéfense-numérique--la-boîte-à-outils-de-la-famille)).
- **Travail** : un espace séparé dont la mémoire ne se mélange pas à la vie de famille.
- **Les yeux d'Ava** : joignez une photo ou une capture d'écran, Ava la décrit ou vous aide à repérer une arnaque. Le modèle de vision est local : l'image ne quitte pas l'ordinateur.
- **Dictée et mode vocal** en français québécois.
- **Pause pendant les jeux** (facultative, proposée à l'installation) : quand un jeu Steam est ouvert, Ava laisse toute la carte graphique au jeu, l'indique à la famille, puis revient seule à la fermeture.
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
| **Recherche web** | Filtre strict, toujours | Filtre modéré par défaut, réglable (strict ou désactivé) | Filtre modéré par défaut, réglable (strict ou désactivé) |
| **Code** | Créativité encouragée (jeux, dessins, histoires) ; jamais de clé, de compte, d'achat ni de téléchargement sans un parent | Projets encouragés, avec les bons réflexes (secrets, lire avant d'installer, demander avant de payer ou de publier) | Complet |
| **Notes et devoirs** | Un devoir est détecté : Ava aide à comprendre, elle ne fait pas l'exercice | Pareil | Ava organise les notes |
| **Ava t'explique** | Explications très simples | Adaptées à l'ado | Trois niveaux, au choix |
| **Mode Travail** | Non | Si le parent l'active | Oui |

### Gérer les membres de la famille

<table><tr>
<td align="center"><img src="docs/demo/ma-famille.jpg" alt="Ma famille : un profil par personne, avec son rôle et ses permissions" width="420"><br><sub>Ma famille, vue par le parent administrateur</sub></td>
<td align="center"><img src="docs/demo/ce-que-mes-parents-voient.jpg" alt="Ce que tes parents voient et règlent, vu par une ado" width="420"><br><sub>Ce que mes parents voient, vu par une ado</sub></td>
</tr></table>

- **Le premier compte** créé devient l'**administrateur** (le parent responsable). Lui seul voit **Ma famille** (barre de gauche ; sur cellulaire : Menu → Gestion).
- **Ajouter un membre** : prénom et nom, courriel (pour se connecter), mot de passe temporaire et rôle : **Co-parent**, **Famille**, **Ado** ou **Enfant**. Ava prépare un message à copier que vous envoyez vous-même ; elle n'envoie rien, et le mot de passe se donne de vive voix.
- **Régler un membre** : sa fiche permet de changer son rôle, d'activer ou non la recherche web, la mémoire, l'envoi de fichiers et ses propres documents (les réglages s'appliquent à tout le groupe du rôle), et de **suspendre** ou réactiver son accès, sans rien effacer.
- **Co-parents** : un profil familial avec leurs propres bases de documents, privées.
- **Confidentialité entre membres** : chaque compte est séparé. Personne, pas même l'administrateur, ne lit les conversations des autres : l'accès de l'administrateur aux conversations est désactivé.
- **Signaler** : le drapeau, en bas à droite (ou dans la barre de gauche quand la place manque, sur une tablette), envoie un problème ou une suggestion au parent administrateur ; seul le texte écrit est envoyé, jamais la conversation. Un adulte peut aussi le publier sur GitHub (formulaire « Signalement depuis Ava », rempli d'avance), pour aider l'équipe d'Ava ; ce n'est jamais proposé aux enfants ni aux ados.

## À venir

L'ordre peut changer d'ici la version 1.0.

- **Aide aux devoirs** : un accompagnement pas à pas, selon le niveau scolaire (comprendre la consigne, indices, vérifier sa réponse), sans jamais donner les réponses.
- **Le modèle d'IA d'Ava** : sa personnalité et son encadrement intégrés au modèle lui-même, validés par une batterie de tests.
- **Un mentor et une mascotte** pour les enfants et les ados.
- **Fonctions vocales, voix et transcriptions vocales.**
- **Notes, prochaine version** : documents et carnets, images et vidéos.
- **Application Android** et accès depuis les appareils de la maison.
- **Espace de fichiers familial**, gardé à la maison.
- **Version Linux.**
- **Version 1.0 officielle.**

## Vie privée

- Ava fonctionne **sans Internet** : modèles, bases de connaissances et polices sont locaux ; télémétrie désactivée.
- Ce qui utilise Internet, par choix seulement : la recherche web (anonyme, par le relais de la maison, qui interroge plusieurs moteurs ; pour un prix, un taux ou un horaire, Ava lit aussi la page officielle), l'accès à distance et les mises à jour.
- Les conversations ne servent jamais à entraîner une IA.

## Sous le capot

| Élément | Rôle |
|---|---|
| [Ollama](https://ollama.com) | modèles d'IA locaux (famille Qwen3, vision qwen3-vl) |
| [Open WebUI](https://openwebui.com) v0.14 | comptes, conversations, bases de connaissances |
| `ui/ava-ui.js`, `ui/ava-ui.css` | l'interface d'Ava par-dessus Open WebUI (accueil, Recherche, Notes, Ava t'explique, Ma famille) |
| `scripts/fonctions/` | relais et filtres d'Open WebUI (recherche, Mes sources, encadrement selon l'âge, vision) |
| [SearXNG](https://github.com/searxng/searxng) | recherche web anonyme |
| `kit/` | le kit « Cloner Ava » |
| `tests/ui/` | tests d'interface Playwright (ordinateur et cellulaire, trois profils d'âge) |

Identité visuelle : [`branding/BRAND_GUIDELINES.md`](branding/BRAND_GUIDELINES.md).


## Licence

**L'installation d'Ava est gratuite, et la vente comme la revente sont interdites, y compris pour les clones d'Ava et les forks du projet : aucune monétisation n'est permise.** Note complète : [`NOTE-LICENCE.md`](NOTE-LICENCE.md).

Ava est offerte avec son code source, sous la licence **Apache 2.0 assortie de la « Commons Clause » et de la condition « aucune monétisation »**. Le texte complet est dans le fichier [`LICENSE`](LICENSE), en anglais et en français pour la condition d'Ava. Voici un résumé, sans valeur juridique (seul le texte de la licence fait foi) :

| Permis | Interdit |
|---|---|
| Installer et utiliser Ava gratuitement, à la maison comme au travail | **Vendre ou revendre Ava**, une copie d'Ava, un clone fait avec « Cloner Ava » ou un fork d'Ava |
| Copier, modifier et partager Ava gratuitement | Faire payer l'installation, le clonage, l'accès, l'hébergement, les mises à jour, des fonctions ou du soutien |
| Créer un fork gratuit et le publier | Toute autre monétisation : abonnement, publicité, contenu commandité, liens d'affiliation, vente de données, inclusion dans un produit ou un service vendu |
| | Retirer la licence ou les mentions de droits d'auteur |

- Toute copie, tout clone et tout fork doivent garder le fichier `LICENSE` au complet, Commons Clause et condition « aucune monétisation » comprises, et indiquer les fichiers modifiés. Le kit d'installation et les clones contiennent ce fichier et la note.
- Ava est fournie « telle quelle », sans garantie.
- Comme la vente et la monétisation sont interdites, Ava n'est pas « open source » au sens strict de l'Open Source Initiative : son code est public et libre d'usage, mais pas de commerce.
- Les logiciels et modèles sur lesquels Ava s'appuie (Ollama, Open WebUI, SearXNG, les modèles d'IA) gardent leur propre licence. Par exemple, la licence d'Open WebUI permet de changer son apparence pour une installation d'au plus 50 utilisateurs par période de 30 jours, ce qui couvre une famille.
