# Ava — guide de marque (« Ava 03A — Le porche »)

**Votre IA. Votre plateforme. Vos données. Vos règles. Votre maison.**

Le premier A est la maison ; la porte jaune est la présence bienveillante d'Ava.
Présence discrète, respectueuse et polie : minimaliste, inspirée du graphisme japonais, espaces négatifs, formes douces.
Mandats complets : `docs/BRAND_GUIDELINES.md`.

## Fichiers

| Fichier | Usage |
|---|---|
| `ava-logo.svg` | Logo officiel (sauge + porte citron) — fonds sombres. **Tracés à ne jamais modifier.** |
| `ava-logo-mono.svg` | Logo monochrome encre `#202918` — fonds clairs. |
| `ava-icon.svg` | Icône seule (maison + porte), fond transparent. |
| `favicon.svg` / `favicon.ico` | Onglet du navigateur (le SVG passe à l'encre en thème clair ; l'ICO est à l'encre). |
| `ava-logo-112/224/336/1144.webp` | Logo matriciel, sans perte, transparent (112 px = 1×, 224 = 2×, 336 = 3×, 1144 = grand format). |
| `ava-icon-24/48/512.webp` | Icône matricielle, sans perte, transparente. |
| `ava-avatar-256.png` | Avatar des modèles dans Open WebUI (icône sur carré vert forêt arrondi ; le serveur refuse le SVG). |
| `owui/` | Remplaçants des images d'Open WebUI (chargement, menu, onglet, appli installée). |
| `ava-colors.css` | Palette en variables CSS. |
| `apercu.html` | Page d'aperçu fictive (fond, logo, accueil, conversation). |

Régénérer les images : `set NODE_PATH=%LOCALAPPDATA%\Ava\tools\brand\node_modules && node scripts\build_brand_assets.js`
(sharp installé hors dépôt dans `%LOCALAPPDATA%\Ava\tools\brand`), puis le `favicon.ico` avec Pillow.

## Dimensions

| Emplacement | Taille |
|---|---|
| Accueil | 112 px de large (ordinateur), 88 px (cellulaire) — hauteur automatique |
| En-tête de conversation | 64 px |
| Navigation (rail) | 24 px, icône seule |
| Page de connexion | 112 px / 88 px |

## Couleurs

| Variable | Hex | Rôle |
|---|---|---|
| `--ava-sage` | `#DFE9C4` | Logo, éléments de marque |
| `--ava-lemon` | `#FFF238` | Porte du logo, actions principales — avec parcimonie ; presque imperceptible dans le fond |
| `--ava-charcoal` | `#10110F` | Fond principal |
| `--ava-forest` | `#252D18` | Ambiance dominante |
| `--ava-olive` | `#414D20` | Dégradés diffus |
| `--ava-amber` | `#533716` | Nuance discrète (rappel de l'ancienne identité) |
| `--ava-ink` | `#202918` | Logo monochrome sur fond clair |

## Contrastes vérifiés (WCAG 2.1)

- Logo sauge sur charbon : 15:1. Logo encre sur fond clair : 12:1.
- Texte de l'interface sur la zone la plus lumineuse du fond (Clairière, accueil, 100 %) : principal 7,9:1 ; secondaire 5,0:1 ; discret 4,6:1 (AA).
- Bouton citron, texte charbon : 16:1.
- La porte citron sur la sauge (1,1:1) est un élément de logo, exempté ; elle se distingue par la teinte, pas par le contraste.
- Icône sauge sur fond blanc : à éviter ; utiliser la version encre.

## Interdits

- Modifier les tracés, les proportions ou l'espacement du logo ; le recréer avec une police.
- Ajouter étoile, cerveau, robot, circuit, halo, ombre ou animation permanente au logo.
- Vert néon, jaune dominant, dégradés arc-en-ciel, esthétique cyberpunk ou « gaming », particules, flou plein écran coûteux.
- Ressources distantes : tout est local, aucun CDN.

## Fond ambiant

Quatre dégradés radiaux statiques (CSS natif) sur base charbon : olive en haut au centre, forêt en bas à gauche, ambré en bas à droite, citron presque imperceptible.
Variantes : **B — Clairière** (défaut), A — Forêt, C — Crépuscule, Classique (ancien fond animé).
Intensité : accueil 100 %, conversation 70 %, paramètres et administration 48 %.

## Licence d'Open WebUI

Les images de marque d'Open WebUI sont remplacées pour un usage familial (50 utilisateurs ou moins sur 30 jours), ce que la licence d'Open WebUI permet.
Au-delà de ce seuil, ou pour une diffusion publique, relire https://docs.openwebui.com/license avant de garder le remplacement.
Originaux sauvegardés hors dépôt : `%LOCALAPPDATA%\Ava\backups\owui-static-originaux`.
