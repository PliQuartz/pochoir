# Pochoir

[**Comparer les tracés**](https://pliquartz.github.io/pochoir/) · [**English demo**](https://pliquartz.github.io/pochoir/#en) · [**ZIP 1.0.1**](https://github.com/PliQuartz/pochoir/releases/download/v1.0.1/pochoir-1.0.1.zip) · [English guide](#clip-a-line-before-plotting) · [MIT](LICENSE)

**Coupez les hachures d’un SVG avant de l’envoyer à un traceur à plume.** Pochoir utilise la bibliothèque standard de Python. Il fonctionne hors ligne.

*Trim hatch lines to SVG clipping paths before importing into vpype. Try the same lighthouse with and without trimming, then reproduce a 32 mm gap with a single line.*

Un `clipPath` cache des portions de traits à l’écran. Lors du passage dans vpype 1.15.0, ces portions peuvent réapparaître. Pochoir les retire des tracés d’un **nouveau SVG** avant l’import. Le fichier d’origine reste disponible pour modifier les découpes.

![Deux exports réels de la même carte. À gauche, les hachures débordent du soleil et des rochers. À droite, les trois encres dessinent le phare et le voilier.](comparaison.svg)

[Voir la carte originale](exemples/le-feu-du-large.svg) · [Ouvrir la version au trait](exemples/le-feu-du-large-traits.svg) · [Agrandir la comparaison](comparaison.svg)

**Retour au phare · 1.0.1.** Le curseur, la séparation et la description reprennent la même position. Le pourcentage et la règle de découpe peuvent rester dans cette entrée de l’historique du navigateur. Aucun réglage ajouté au lien partagé.

**Back to the lighthouse · 1.0.1.** The slider, divider and description agree after Back. The percentage and clipping rule can stay in this browser history entry. Shared links contain neither setting.

## Essayer sans traceur

Avec Python 3.12 ou 3.13, depuis le dossier qui contient `pochoir.py`, choisissez un nom de sortie libre.

```sh
python -B pochoir.py exemples/le-feu-du-large.svg ma-carte.svg
```

Vérifiez d’abord le code de sortie **0**. Dans PowerShell, lisez immédiatement `$LASTEXITCODE`. En cas de `Refus` ou d’erreur, arrêtez-vous. Si le nom était pris, le fichier présent contient toujours l’ancien dessin.

Le résultat contient 844 traits, formés de 2 128 segments sur trois calques. Ouvrez `ma-carte.svg` sur fond blanc. Le faisceau doit rester vide, les vagues s’arrêter aux rochers et le voilier garder ses deux voiles. Le [fichier au trait fourni](exemples/le-feu-du-large-traits.svg) permet de faire cet essai sans Python.

Si vous utilisez déjà vpype, comparez les sorties suivantes avec **deux noms de sortie libres**.

```sh
vpype read exemples/le-feu-du-large.svg write --dont-set-date direct.svg
vpype read ma-carte.svg write --dont-set-date decoupe.svg
```

Les titres et libellés du dessin original peuvent rester dans la copie. La commande `write` peut remplacer un fichier et consigner la commande dans les métadonnées. Vérifiez celles-ci avant de partager l’export.

## Vérifier le trou avec une seule ligne

Choisissez un nom libre pour chaque fichier et vérifiez le code de sortie après chaque conversion.

```sh
python -B pochoir.py exemples/reserve.svg deux-traits.svg
python -B pochoir.py exemples/plein.svg un-trait.svg
python -B tests.py
```

Les deux fichiers ne diffèrent que par `clip-rule` sur le chemin de découpe. Chaque dessin est large de 120 mm. Les deux contours du cadre tournent dans le même sens.

| Cas | Après transfert direct | Après Pochoir puis vpype |
|---|---|---|
| [`evenodd`](exemples/reserve.svg) | 4 à 116 mm | 12 à 44 mm, puis 76 à 108 mm |
| [`nonzero`](exemples/plein.svg) | 4 à 116 mm | 12 à 108 mm |

Les positions sont arrondies à 0,001 mm. Sur le premier cas, un `crop 12mm 8mm 96mm 64mm` conserve le trait au milieu. `write --restore-attribs` laisse la ligne entière. Le [ticket de vpype](https://github.com/abey79/vpype/issues/122) décrit cette difficulté. Les témoins ci-dessus sont indépendants de ses fichiers.

## Dessins acceptés

- SVG UTF-8 de 4 Mio au plus. `width` et `height` explicites en mm, cm, in, pt ou px. Un `viewBox` de même proportion. Les coordonnées et épaisseurs internes sont des nombres sans unité.
- Traits en `line`, `polyline`, `polygon`, `rect` sans arrondi ou `path` rectiligne. Les [commandes SVG](https://www.w3.org/TR/SVG2/paths.html) `M L H V Z` et leurs minuscules sont acceptées. Utilisez `fill="none"`, une couleur `stroke` hexadécimale sur trois ou six chiffres ou `black`, et une épaisseur positive.
- Découpes définies dans `defs` à la racine, en `userSpaceOnUse`. Référence locale `clip-path="url(#cadre)"` sur un groupe ou un trait. Les silhouettes peuvent être des contours polygonaux, des rectangles, des cercles ou des ellipses. Placez `clip-rule` **sur le contour de la découpe**. Plusieurs formes dans une découpe se réunissent. Plusieurs groupes découpés imbriqués limitent le trait à leur intersection. [Règles du W3C](https://www.w3.org/TR/css-masking-1/#clipping-paths)
- Une plume par groupe principal. Gardez la même couleur et la même épaisseur dans tous ses sous-groupes.

Les transformations, styles CSS, courbes dessinées, pointillés, textes graphiques, images, `use`, `mask` et `objectBoundingBox` sont refusés. Un axe superposé à une arête sur une longueur positive, une sortie vide ou un trait visible hors page entraînent également un refus. Les fichiers comportant beaucoup de découpes peuvent dépasser le budget de calcul. Le message de refus est accompagné du code de sortie 2.

## Garder les plumes dans l’ordre

Commencez les libellés Inkscape des groupes principaux par des numéros positifs distincts et croissants, par exemple `1 Bleu 0.3` et `2 Ocre 0.6`. Sans libellé, `id="bleu1"` et `id="ocre2"` conviennent.

La commande [`read` de vpype 1.15.0](https://vpype.readthedocs.io/en/1.15.0/reference.html#read) prend la première suite de chiffres du libellé `inkscape:label`, à défaut celle de `id`, puis le rang du groupe. Zéro donne 1. Ainsi `Bleu 0.3` et `Ocre 0.6` envoient les deux encres sur la plume 1, même avec des identifiants différents. Les traits hors groupe passent en tête sur la plume 1. Les groupes vides après découpe gardent leur rang sans occuper de plume.

Pochoir refuse les fusions et les inversions d’ordre que provoquerait cet export. En cas de refus, corrigez les numéros dans une copie du dessin. Contrôlez ensuite les calques de l’export vpype, leur couleur et leur largeur avant de tracer.

## Clones et transformations

Un clone `use` ou un `transform` reste hors du profil. Pour une simple translation de 5 unités vers la droite, le [test des deux triangles](tests.py) remplace la copie de `1,1 5,1 3,5` par un second polygone aux coordonnées `6,1 10,1 8,5`, sans transformation. Supprimer le déplacement seul superposerait les triangles. Conservez l’original et vérifiez la position des deux formes sur la copie.

## Précision du fichier

Pochoir écrit les coordonnées à neuf décimales au plus. Il refuse un arrondi qui déplace un sommet de plus de 0,0005 mm sur la page. Deux extrémités peuvent se déplacer en sens opposés. Le compteur additionne les segments écrits, avant le passage dans vpype.

Si le `viewBox` est trop petit, multipliez ses quatre valeurs, les coordonnées, les dimensions internes et les épaisseurs par le même facteur, en gardant `width` et `height` de la page. Si l’origine est trop éloignée pour le calcul en virgule flottante, ramenez-la près de zéro et déplacez d’autant les positions absolues du dessin et des découpes. Travaillez sur une copie. Le transfert dans vpype ajoute ses propres arrondis.

## Ce que mesure la comparaison

La carte *Le feu du large* mesure 180 × 120 mm. Les longueurs indiquées sont les sommes des segments dans les SVG réécrits par vpype, hors déplacements plume levée. Sur cet exemple, le dessin corrigé demande davantage de traits séparés. La durée effective dépend du traceur.

Les intersections sont calculées sur **l’axe de la plume**. L’encre peut dépasser d’une fraction de la largeur du trait aux extrémités. Les bords et les jonctions ne sont donc pas identiques pixel par pixel. Contrôlez d’abord un aperçu adapté à votre matériel. Aucun essai physique effectué.

Convertisseur testé sous Windows avec Python 3.12.14 et 3.13.2. Transfert testé avec [vpype 1.15.0](https://github.com/abey79/vpype/releases/tag/1.15.0) sous Python 3.13.2. Pochoir utilise uniquement la bibliothèque standard de Python. Aucune installation de module, extension de profil ni connexion requise. Pour revenir en arrière, conservez le SVG d’origine et supprimez les fichiers de sortie. Les portions retirées ne sont plus dans la copie.

## Clip a line before plotting

The [interactive demo](https://pliquartz.github.io/pochoir/#en) compares the same artwork after two real exports from vpype 1.15.0. On the left the hatching crosses the light beam. On the right Pochoir cut away the hidden parts before import. The demo uses saved drawings. You can open [index.html](index.html) offline.

From the extracted folder, pick an unused filename. This check needs only Python 3.12 or 3.13.

```sh
python -B pochoir.py exemples/reserve.svg gap.svg
```

**Check for exit code 0** and `en sortie 2 · traits 2`. In PowerShell, check `$LASTEXITCODE` immediately. Open `gap.svg` to see two 32 mm strokes separated by 32 mm. On `Refus` (code 2), stop. Any existing file is still the old drawing. Use a fresh name for `vpype write` too. It can overwrite files.

Use artwork you may edit. Pochoir needs permission to read the source and create the output. Start layer names with 1, 2, … and preview each pen. Ink may extend beyond the clipped centerlines. No hardware tests yet.

Switch from [reserve.svg](exemples/reserve.svg) to [plein.svg](exemples/plein.svg) and give the output a new name. The two outlines point the same way in both files. With `nonzero` the centre is inside, so one stroke runs from 12 mm to 108 mm. To try the lighthouse, run the following commands from the same folder.

```sh
python -B pochoir.py exemples/le-feu-du-large.svg my-card.svg
python -B tests.py
```

Look for 844 strokes on three layers. Compare with [the trimmed card](exemples/le-feu-du-large-traits.svg). If you use vpype, check every pen after import. The first digits in the layer label can change its pen number. For instance, labels `Blue 0.3` and `Red 0.6` both map to pen 1. Give them distinct leading numbers such as `1 Blue 0.3` and `2 Red 0.6`.

Use UTF-8 SVG files up to 4 MiB with explicit page dimensions, a matching viewBox, straight strokes, no fill and local `userSpaceOnUse` clipping paths. Draw the outlines with polygons, rectangles, circles or ellipses. Set `clip-rule` on the outline. The converter rejects transforms, CSS, drawn curves, clones, text, images, edge overlaps, empty results and pen conflicts. The command-line messages are in French. No vpype installation is required to run Pochoir.

Keep the source. The output has lost the trimmed segments and may retain labels or descriptions. The vpype export can include your command line. Inspect the metadata before sharing anything.

## Contribuer · Contribute

[Signaler un écart · Report a mismatch](https://github.com/PliQuartz/pochoir/issues)

Repartez de `reserve.svg`. Indiquez les versions de Pochoir et de Python, le code de sortie, le blanc attendu et le blanc observé. Si l’écart apparaît après transfert, ajoutez la version de vpype. Gardez vos dessins, chemins, journaux et exports privés. Pour proposer une correction, joignez un test minimal original et rejouez `python -B tests.py`.

Use the supplied `reserve.svg` example. Give the Pochoir and Python versions, whether the output name was free, the exit code, and the expected and observed gap. Include the vpype version if relevant. Omit artwork, paths, logs and exports. For a patch, include a minimal original test and run `python -B tests.py`.

Dessin, code et témoins originaux · PliQuartz · [Licence MIT](LICENSE)
