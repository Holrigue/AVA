# Ava en famille : membres, appareils et rôles parentaux

> **Statut : décisions prises (2026-12-21), branchement à venir.** La politique est codée et simulée (`ui/famille/politique.js`,
> `tests/famille/simulation.js`), avec les quatre décisions de la section 6. Elle n'est **pas encore branchée** dans l'interface
> d'Ava, et rien ne change pour une installation existante.

## 1. Le problème

Une famille, c'est plusieurs personnes d'âges différents et plusieurs appareils : des cellulaires, une tablette partagée au
salon, l'ordinateur familial. Aujourd'hui, Ava connaît des **rôles** (Co-parent, Famille, Ado, Enfant), et les réglages
s'appliquent à **tout un groupe**. Six manques :

1. On ne peut pas régler une personne sans changer tout son groupe : par exemple, permettre la mémoire à un ado seulement.
2. Aucun lien entre un appareil et une personne. Sur une tablette partagée, le dernier compte ouvert le reste.
3. Seul l'administrateur gère : un deuxième parent ne peut rien régler pour les enfants.
4. L'âge est choisi à la main. Un enfant qui a 13 ans reste « Enfant », et personne n'est prévenu.
5. Un enfant ou un ado ne sait pas ce que ses parents peuvent voir ou régler.
6. Il manque une règle claire pour la sécurité : que fait Ava quand un enfant parle d'un danger ?

## 2. Principes (la devise d'Ava : on encadre et on accompagne)

| Principe | Ce que ça veut dire, concrètement |
|---|---|
| Encadrer sans surveiller | Les parents règlent l'environnement. **Personne ne lit les conversations d'un autre membre, pas même l'administrateur.** |
| Transparence | Chaque membre voit ses propres réglages, et une page « Ce que mes parents voient », avec des mots adaptés à son âge. |
| Autonomie qui grandit | L'enfant et l'ado ont des limites différentes. Ava **propose** les changements liés à l'âge, un parent décide, la personne est informée. |
| Un parent gère des mineurs | Un parent gère les enfants et les ados, jamais un autre adulte. À 18 ans, le compte devient adulte. |
| Sécurité sans trahison | Une alerte ne transmet **jamais le contenu**, et la personne sait quand une alerte a été envoyée. |
| Limites fermes | Un enfant a toujours la recherche filtrée stricte. Un ado reste au filtre modéré ou strict, sauf si un parent allège son encadrement à partir de l'année de ses 16 ans. Même un parent ne peut pas dépasser ces bornes. |

## 3. Modèle

**Rôles :** `parent-admin` (gère tout, y compris la technique), `parent` (gère les enfants et les ados), `adulte`,
`ado` (13 à 17 ans), `enfant` (6 à 12 ans). Il y a une marge d'un an autour de 13 ans, pour respecter le jugement des parents.

**Âge :** seulement l'année de naissance. Les suggestions de passage (Enfant → Ado, Ado → Adulte) ne sont jamais automatiques.

**Réglages par personne :**

| Réglage | Enfant (défaut / limite) | Ado (défaut / limite) | Adulte |
|---|---|---|---|
| Recherche web | oui, **strict** / strict seulement | oui, modéré / strict ou modéré (au choix si allégé) | oui, standard |
| Mémoire | non / permis | oui / permis | oui |
| Photos et documents | non / permis | oui / permis | oui |
| Ses propres bases de documents | non / **interdit** | non / permis | oui |
| Mode Travail | non / **interdit** | non / permis | oui |
| Encadrement allégé | **interdit** | non / permis à partir de l'année des **16 ans** | n/a |

Un réglage demandé hors limite est ramené à la valeur permise la plus proche, et c'est consigné.

**Encadrement allégé (16 et 17 ans) :** optionnel, décidé par un parent ; Ava le suggère discrètement l'année des 16 ans. Il ouvre
le filtre web au choix du parent et un ton plus adulte dans le filtre d'âge (groupe « Ados (allégé) »). Il ne touche **jamais** à
la sécurité : leurre, détresse, ressources d'aide et signal restent ceux d'un mineur. La page « Ce que mes parents voient » l'indique.

**Appareils :** chaque appareil est **personnel** (un seul membre) ou **partagé** (une liste de membres).
- **Partagé avec un enfant ou un ado :** un NIP par profil est toujours exigé, et l'appareil revient au choix des profils après 10 minutes. La règle est recalculée à chaque fois : si un membre de la liste change de rôle, elle suit.
- **Appareil perdu :** son propriétaire ou un parent le révoque.

**Matrice des droits** (`peutFaire`) :

| Action | Admin | Parent | Adulte | Ado | Enfant |
|---|---|---|---|---|---|
| Lire ou exporter les conversations d'un autre | non | non | non | non | non |
| Voir ses propres réglages | oui | oui | oui | oui | oui |
| Régler, changer le rôle, suspendre un enfant ou un ado | oui | oui | non | non | non |
| Régler ou suspendre un adulte | oui | non | non | non | non |
| Ajouter un membre | oui | enfant ou ado | non | non | non |
| Révoquer un appareil | oui | partagé ou d'un mineur | le sien | le sien | le sien |
| Demander un changement à ses parents | n/a | n/a | n/a | oui | oui |
| Technique (modèles, bases) et politique d'alerte | oui | non | non | non | non |

**Alerte de sécurité** (`alerteDanger`) : `signal-sans-contenu` **par défaut** ; l'administrateur peut choisir `aucune` (`choisirPolitique`).
- Un leurre ou un danger immédiat chez un mineur envoie aux parents un signal « sujet de sécurité », sans le contenu, et Ava le dit au jeune.
- **Le jeune le sait d'avance :** la page « Ce que mes parents voient » le dit, un nouvel enfant ou ado la voit en premier, et chaque changement de politique est annoncé à chaque mineur, avec ses mots.
- Dans tous les cas, Ava encourage le jeune à en parler et donne les ressources : Tel-jeunes, Cyberaide.ca, 9-8-8, 911.

## 4. Lien avec Open WebUI (stratégie d'implantation)

Open WebUI **additionne** les permissions : « Tout le monde », plus celles de chaque groupe. Pour avoir des réglages par personne :

1. **« Tout le monde » et les groupes de rôle ne donnent plus de fonctions.** Ils servent seulement à l'accès aux préréglages de la famille, et au filtre d'âge (Enfants, Ados).
2. **Chaque membre a un petit groupe personnel** (« Ava · réglages · <id> ») qui porte ses propres réglages.
3. `planOWUI()` compare la famille voulue à l'état d'Open WebUI et produit la **liste d'opérations** : créer un groupe, changer une permission, ajouter ou retirer un membre, suspendre.

La simulation vérifie trois choses :
- après le plan, chaque membre a **exactement** ses réglages ;
- un deuxième passage ne change plus rien ;
- l'état d'origine n'est pas modifié.

**Où garder la famille :** dans les réglages (« valves ») d'une fonction Open WebUI réservée à l'administrateur. Le filtre d'âge pourra
ainsi lire l'année de naissance et les réglages de chaque personne côté serveur. Tout reste sur l'ordinateur de la maison.

**Étapes d'implantation :**
1. **Lecture seule :** la page « Ma famille » affiche le plan (`planOWUI`) sans l'appliquer, plus la page « Ce que mes parents voient » pour chaque membre.
   **En place (2026-12-21).** « Ma famille » → « Le plan de ta famille » : réglages de chaque personne (aujourd'hui → avec le plan),
   limites de l'âge appliquées, changements regroupés, vérifications sur une copie (réglages exacts, deuxième passage stable).
   Chaque fiche d'enfant ou d'ado ouvre l'aperçu de sa page. Le jeune la trouve dans son menu (« Ce que mes parents voient »,
   aussi dans Paramètres → Ava, ou `/?ava=parents`). La page dit seulement ce qui est vrai aujourd'hui : pas encore d'appareils,
   de signal de sécurité, de demande envoyée par Ava ni de passage automatique à 18 ans ; l'ado règle lui-même son filtre de
   recherche (modéré par défaut). Le module est copié dans l'habillage par `scripts/sync_famille.py` (aucun changement de
   docker-compose) ; `tests/famille/test_copie_integree.py` vérifie la copie, `tests/ui/test_famille_plan.py` vérifie que la page
   n'envoie aucune écriture au serveur. L'année de naissance n'est pas encore enregistrée (étape 2).
2. **Migration accompagnée :** sauvegarde des groupes, puis application du plan en un clic, avec retour en arrière possible.
3. **Rôle Parent** pour un co-parent, avec la matrice des droits ci-dessus.
4. **Registre des appareils**, NIP par profil sur un appareil partagé, révocation.
5. **Alerte sans contenu,** si la famille la choisit.

Chaque étape demande l'accord de l'administrateur de l'installation, avant tout changement sur le serveur.

## 5. Simulation (assurance qualité)

`node tests/famille/simulation.js [--graine N] [--actions N]` fait trois passes :

1. **Scénarios** : deux familles fictives (deux parents, trois enfants et une grand-mère ; une famille monoparentale avec un jeune de 18 ans), 119 vérifications, dont 31 pour les quatre décisions de la section 6.
2. **Hasard** : des milliers d'actions au hasard (réglages, rôles, ajouts, suspensions, appareils, révocations, politique d'alerte), avec une ado de 16 ans allégée au départ. Après **chaque** action, douze invariants doivent tenir :
   - toujours un administrateur adulte actif ;
   - un enfant toujours en filtre strict ;
   - un ado jamais en filtre standard, sauf allègement à 16 ou 17 ans ;
   - l'allègement seulement pour un ado de 16 ou 17 ans ;
   - avec le signal, chaque mineur le sait d'avance ;
   - personne ne lit les conversations d'un autre ;
   - un parent ne gère jamais un adulte ;
   - un membre suspendu ne fait rien ;
   - la transparence reste accessible ;
   - un appareil révoqué ne s'ouvre plus ;
   - un appareil partagé avec un mineur exige un NIP ;
   - une alerte ne contient jamais le contenu.
3. **Plan Open WebUI** : passage des réglages par groupe aux réglages par personne, sur un état simulé.

## 6. Décisions (2026-12-21)

1. **Deuxième parent :** il gère seulement les enfants et les ados. La technique, la politique d'alerte et les autres adultes restent à l'administrateur.
2. **Tablette partagée :** un profil par personne, avec NIP dès qu'un enfant ou un ado y a un profil ; retour au choix des profils après 10 minutes. Pas de compte « Famille » commun.
3. **Alerte de danger :** un signal sans contenu, par défaut, et le jeune le sait d'avance. L'administrateur peut choisir « aucune ».
4. **Ados :** l'encadrement selon l'âge dure jusqu'à 18 ans ; un parent peut l'alléger à partir de l'année des 16 ans, sans jamais toucher à la sécurité.
