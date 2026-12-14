# Déclaration d'accessibilité

Easy Saga MP3 Creator se veut utilisable avec un lecteur d'écran, au clavier seul, en basse vision et avec un
daltonisme.

## Norme et état

- Norme : **EN 301 549 v3.2.1** (2021-03), la norme européenne d'accessibilité des logiciels. Pour une application
  comme celle-ci, elle revient aux niveaux A et AA des WCAG 2.1.
- État : **partiellement conforme**. Les limites sont listées plus bas.
- Vérification : par les développeurs, avec des tests automatiques. Il n'y a pas eu d'audit externe.

## Ce qui fonctionne

**Voir l'application**
- Le thème **Accessible** (Réglages ▸ Général ▸ Thème, ou Affichage ▸ Thème), clair et sombre. Le texte a un
  contraste d'au moins 4,5:1, et les bordures, le focus et les marques d'au moins 3:1. Le texte est 1,25 fois plus
  grand, et le contour du focus fait 3 pixels.
- Quand votre système demande plus de contraste (macOS : Augmenter le contraste ; Windows : un thème de contraste),
  l'application prend d'elle-même le thème Accessible, sauf si vous avez choisi un thème dans les Réglages.
- La couleur n'est jamais le seul signe : les marques de complétude portent aussi ✗ ! ✓, et les types de ligne et
  les sortes de prises montrent aussi leur nom.
- Les tailles de texte suivent le thème et la taille de texte de votre système.

**Lecteurs d'écran** (VoiceOver sur macOS, NVDA ou Narrateur sur Windows)
- Chaque contrôle a un nom : boutons, champs, listes, tableaux, carrés de couleur et boutons à icône.
- Les formes d'onde disent le nom du fichier, la position de la tête de lecture, la sélection, le clip, les passages
  au volume modifié et les passages saturés. Elles annoncent aussi le résultat de chaque touche.
- Les résultats qui apparaissent sans que le focus bouge sont écrits dans un texte visible que le lecteur d'écran
  peut atteindre.

**Clavier**
- Chaque action a une entrée de menu, un bouton atteint par Tab, ou un raccourci. Vous pouvez changer les raccourcis
  dans Réglages ▸ Raccourcis.
- **Maj+F10** (ou la touche Menu sous Windows) ouvre le menu du clic droit du contrôle qui a le focus.
- Tout ce qui se glisse peut aussi se faire au clavier :
  - **Alt+Haut / Alt+Bas** déplacent un plugin dans une chaîne, ou un épisode dans l'arbre du projet ;
  - le menu de la barre de titre d'une zone a Ouvrir dans sa propre fenêtre, Remettre ici et Déplacer vers ▸ ;
  - chaque dépôt de fichiers a une action Ajouter ou Ouvrir correspondante.
- Espace lance ou met en pause la lecture. Gauche et Droite sautent en arrière et en avant ; réglez de combien dans
  Réglages ▸ Général.
- Sur une forme d'onde qui a le focus :

  | Touche | Action |
  |---|---|
  | Maj+Gauche / Maj+Droite | sélectionner un passage |
  | Haut / Bas | volume +1 / −1 dB (du clip, sinon de la sélection, sinon de tout le fichier) |
  | [ / ] | placer le début / la fin du clip à la tête de lecture |
  | Début / Fin | aller au début / à la fin |
  | + / − / 0 | zoomer, dézoomer, tout le fichier |
  | Échap | plus de sélection |

**Voix**
- Livetyping écrit le script sous votre dictée, pour qui tape difficilement au clavier. Dans l'éditeur de l'onglet
  Script, cliquez sur 🎤 Livetyping ou appuyez sur **Ctrl+Maj+D** (Cmd+Maj+D sur macOS). Dites « type » et un type
  de ligne, puis ses mots : « type Personnage Joe. type Dialogue Salut les gars », ou le nom d'un personnage et
  « dit » : « Joe dit salut ». Les mots dits sans signal continuent la ligne en cours. Vos mots s'écrivent pendant que
  vous parlez, puis sont corrigés à chaque pause.
- Pour dicter seulement les mots d'un dialogue ou d'une indication, placez le curseur dans cette ligne et appuyez sur
  **Ctrl+D** (Cmd+D sur macOS), ou choisissez Dicter cette ligne dans son menu contextuel. Appuyez de nouveau pour
  arrêter ; quitter la ligne arrête aussi.
- L'état (Écoute…, Dictée de la ligne…, Écriture…, les mots corrigés) est écrit à côté du bouton 🎤 Livetyping. La
  dictée utilise le modèle de parole d'Outils ▸ Analyse des rushes….
- Réglages ▸ Dictée règle les mots qui commencent chaque type de ligne, en anglais et en français (tapés, ou dits
  avec Enregistrer un signal anglais ou Enregistrer un signal français), la langue parlée et la fréquence d'écriture
  d'une longue phrase.

**Sous-titres**
- Finition ▸ Analyse SRT écrit les sous-titres de l'épisode pour les personnes sourdes et malentendantes, avec le
  nom de chaque personnage et les indications du script.

## Limites connues

- Personne n'a encore parcouru toute l'application avec VoiceOver ou NVDA : certains écrans peuvent se lire dans un
  ordre étrange.
- Les lecteurs d'écran présentent une forme d'onde comme une zone générique, pas comme un curseur ; son état est
  donné dans sa description.
- Seul le thème Accessible est déclaré conforme aux règles de contraste. Les autres thèmes gardent leur propre
  apparence.
- Reaper, vers lequel l'application envoie ses projets, a sa propre accessibilité. Il est hors de cette application.

## Signaler un problème

Si quelque chose dans l'application ne peut pas être utilisé avec votre configuration, ouvrez un ticket sur
<https://github.com/Kradukman/easy_saga_mp3_creator/issues>. Dites ce que vous avez essayé, avec quel lecteur d'écran
ou quel réglage, et ce qui s'est passé.

*Déclaration rédigée le 12 décembre 2026, mise à jour le 13 décembre 2026.*
