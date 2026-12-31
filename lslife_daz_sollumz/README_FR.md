# LS Life — DAZ to Sollumz V5.1.3

Addon Blender pour transformer des meshes DAZ en props statiques GTA V Legacy / FiveM.
Le moteur V4.1 est conservé comme base. Ce premier build doit être validé
avec la version réelle de Sollumz de l'utilisateur.

## Installation

1. Installer et activer Sollumz comme d'habitude.
2. **Edit > Preferences > Add-ons**, menu en haut à droite **Install from Disk…**.
3. Choisir l'archive ZIP de l'addon, sans la décompresser.
4. Activer **LS Life - DAZ to Sollumz**.
5. Dans la vue 3D, appuyer sur **N**, puis ouvrir l'onglet **LS Life**.
6. Dans **Paths**, vérifier texconv.exe, la bibliothèque DAZ et le dossier de sortie.

Après mise à jour depuis une ancienne version, vérifier la version affichée dans le panneau. En cas de moteur ancien encore chargé, sauvegarder le .blend et fermer complètement Blender avant de le relancer. La V5.1.3 recharge les sous-modules internes lors du chargement du package.

Addon Python classique (bl_info) pour Blender 4.3+. Il ne télécharge ni
n'installe automatiquement Sollumz ou DirectXTex.
Les réglages sont enregistrés avec la scène Blender.

## Réglages par défaut

| Réglage | Valeur |
| --- | --- |
| Output | E:\Blender\DAZ_Sollumz |
| texconv | C:\Tools\DirectXTex\texconv.exe |
| DAZ textures | E:\Daz3D\Applications\Data\DAZ 3D\My DAZ 3D Library\Runtime\Textures |
| Maximum Resolution | 1024 px (peut être réduit, jamais augmenté au-delà dans le panneau) |
| DDS | BC1 (couleur opaque), BC3 (alpha, normal, specular), mipmaps |
| Automatic Baking | Activé, Cycles CPU, 8 samples, jusqu'à la limite de résolution |
| Convert Emission | Activé |
| Reuse Identical DDS | Activé, octets + espace couleur, uniquement au sein du run |
| Embedded Textures | Activé |
| Hide Original Objects | Activé |
| AO, glass approximation, Height + Normal, fusion matériaux distincts | Désactivés |
| Freeze Evaluated Mesh, LODs, collisions | Désactivés |

La compression DDS et la réduction de résolution sont avec pertes.
Le profil RGBA 32-bit évite la compression BC, mais reste quantifié en 8 bits.

## Conversion

Sauvegarder le .blend. Sélectionner un ou plusieurs meshes DAZ, une armature ou un Empty de groupe (Object Mode).
Renseigner éventuellement Drawable Name et Material Prefix. Laisser vide pour
le nom automatique. Cliquer **Analyze Selection** pour un diagnostic rapide en
lecture seule, puis **Convert to Sollumz**.

Une nouvelle collection contient le Drawable et ses copies High. La géométrie
et les UV originales sont vérifiées; fichiers et matériaux DAZ ne sont pas
modifiés. Les originaux sont seulement masqués si l'option est activée.
Les nouvelles UV/attributs exigés par Sollumz sont ajoutés sur les copies.
Les DDS et fichiers temporaires texconv sont stockés sur E: par défaut dans
un dossier horodaté. Le rapport est accessible avec **Report** et les fichiers
avec **DDS Folder**.

Les fichiers DDS de diagnostic sont conservés si un run échoue; les nouvelles
données Blender sont supprimées. Les anciennes conversions demeurent intactes.
Ctrl+Z ne supprime pas les fichiers écrits sur disque. Ne pas supprimer les DDS
externes tant que le .blend ou un export les utilise.

## Mode Statue / Groupe (V5.1)

Pour un personnage DAZ complet destiné à servir de statue, figurine ou mannequin :

1. Placer et poser le personnage dans Blender, puis revenir en **Object Mode**.
2. Sélectionner son armature (ou l'Empty qui contient tout le personnage).
   Inutile de sélectionner tous les enfants ou de faire Ctrl+J.
3. Le panneau LS Life indique **Statue / Group • current pose** et le nombre de meshes détectés.
4. Saisir éventuellement **Drawable Name** (ex. `lslife_prop_nami_statue`) et **Material Prefix** (ex. `nami`).
5. Cliquer **Analyze Selection**, puis **Convert to Sollumz**.
6. Comparer le résultat à la pose source, et exporter le Drawable avec Sollumz.

Le mode récupère les descendants visibles et les pièces associées aux armatures
par un modifier Armature, même si elles ne sont pas parentées. Les objets de
contrôle (custom shapes) et les meshes masqués sont ignorés automatiquement ;
ils peuvent être sélectionnés explicitement au besoin.
Chaque partie devient un Drawable Model High indépendant, avec sa propre
géométrie évaluée, ses UV et ses slots de matériaux. La pose, les shape keys
et les modifiers actifs dans la vue sont figés **sur les copies**. Une subdivision
active peut donc augmenter le nombre de vertices ; aucune décimation ou fusion
n'est appliquée au High. L'échelle et les positions relatives sont conservées.
L'origine du Drawable est celle de l'armature ou du groupe actif.

L'original conserve son armature, sa pose, ses modifiers, ses morphs et ses
matériaux. Avec **Hide Original Objects**, seuls les objets sources convertis
et leurs groupes/armatures sont masqués dans la vue ; ils ne sont pas supprimés.
Les meshes sélectionnés seuls gardent la protection V5.0 **Freeze Evaluated Mesh**.
Le mode Statue ne produit pas un ped animé : le Drawable ne contient ni rig ni animation.

## Matériaux

- V5.1.3 : DAZ Translucent, Flakes et Ray Clip reconnus ; Mix Shader avec couche et base communes. Les textures et masques du BSDF de base sont conservés. Une couche Ray Clip à transmission totale devient transparente (alpha 0) afin de ne pas masquer les yeux. Les lobes de diffusion, micro-reflets, réfraction et déplacement shader non exportables sont signalés ; ils ne sont pas reproduits à l’identique.

- V5.1.2 : les groupes DAZ Toon Diffuse/Glossy/Light, Top Coat et Transparent
  reconnus sont traduits sur des matériaux temporaires. Les textures directes
  et les valeurs constantes sont conservées ; les expressions requises seules
  sont bakées. Les effets d’éclairage Toon, Shader to RGB et la couche Fresnel
  ne peuvent pas être reproduits à l’identique dans GTA V Legacy.
- Transparent intégral et Mix Shader transparent : alpha conservé. Les shaders
  arbitraires non reconnus restent signalés par le rapport. Tous les slots sont
  analysés avant de créer le Drawable ; plusieurs erreurs sont listées ensemble.

- Diffuse, normal, specular, alpha/opacity : voies V4.1 avec noms courts.
- Metallic/roughness : estimation de specular et correction optionnelle de
  la diffuse, pas de reproduction PBR physique exacte. La formule V4 reste
  la base pour les matériaux directs.
- Graphe complexe Principled : baking des entrées liées par Cycles sur une
  scène et des copies temporaires, dans une UV existante. Les autres faces
  utilisent une image temporaire distincte, sans supprimer la géométrie.
- Émission : couleur/strength, directe ou évaluée par baking. Un DDS couleur
  normalisé est généré (suffixe _e.dds, ou référence réutilisée si identique),
  avec multiplicateur HDR indiqué au rapport. L'addon ne sélectionne que les
  shaders génériques annoncés par l'API Sollumz et compatibles avec les
  samplers nécessaires. Si le shader est incompatible ou qu'aucun sampler
  dédié n'existe pour une émission indépendante de la diffuse, le DDS est
  fourni séparément et la diffuse originale est préservée. L'effet lumineux
  doit alors être finalisé dans Sollumz; il ne sera pas automatiquement
  visible en jeu. Les shaders GTA qui utilisent la diffuse comme émission
  sont employés uniquement si la source est proportionnelle à cette diffuse.
- Opacité : détection de masque quasi-binaire; alpha blend en secours si
  le cutout automatique est indisponible. Modes manuels également proposés.
- AO : multiplication en espace linéaire de la diffuse lorsque la seule
  carte AO nommée utilise la même UV (option désactivée par défaut).
- Verre : option de transparence alpha approximative pour transmission
  uniforme, sans réfraction ni réflexion physique. Transmission texturée
  et BSDF complexes non universellement pris en charge.
- Height + Normal : approximation optionnelle; priorité à la normale DAZ
  par défaut. Inversion Green optionnelle.
- Les DDS entièrement identiques peuvent être partagés; les matériaux
  équivalents selon les références et paramètres sont fusionnables sur
  demande, sans réordonner les slots.

## Limites / options expérimentales

- Props statiques uniquement, pas de péd riggé, de morph animé ni de fragment
  physique/arme fonctionnelle.
- Baking Principled direct ou après adaptation des groupes reconnus ; pas de conversion universelle
  d'un mélange de BSDF, de volumes, de l'UDIM ou d'une surface sans UV.
  Les UV superposées, les coordonnées dépendantes de la scène et certains
  groupes/procédures peuvent créer des artefacts; contrôler visuellement.
  Une image manquante doit être reliée dans Blender avant baking.
- LOD Medium/Low décimés sur des copies (High intact). Réglage ratio à contrôler.
- Collision expérimentale : boîtes englobantes converties à l'aide de l'API
  Sollumz présente; vérifier flags, material et forme dans CodeWalker/FiveM.
- Pas d'export automatique YDR, YTD, YTYP ou YBN. Utiliser les outils Sollumz.
  Avec textures externes, créer les YTD correspondants et assigner le YTYP.
- Le comportement visuel de GTA et les formats/shaders compatibles dépendent
  de la version effective de Sollumz et du moteur de jeu; réexaminer les
  avertissements du rapport.
- Le baking CPU peut prendre du temps sur de gros props. Le panneau peut
  être bloqué pendant l'opération; il ne prétend pas afficher un progrès
  exact.

## Vérification de cette version

Tests locaux exécutés dans Blender 4.3.2 : mode Statue (armature, pose, morphs, subdivisions, meshes distincts, matériaux, UV, transformations, sélection et rollback), installation/activation de l'addon,
scènes et matériaux de test, baking réel Cycles (couleur, HDR émission,
normale et plusieurs slots), géométrie/UV, répétition des conversions,
lecture de DDS via Blender, déduplication, transparence, rapports et rollback.
Sollumz et texconv Windows ont été simulés pour les tests d'intégration;
l'export YDR/YTD et la collision réelle dans GTA/FiveM n'ont pas été testés.
Le propriétaire a validé le correctif de session V5.1.2 sur un personnage de
15 meshes dans Blender 5.3.1 / Sollumz 2.9.1. L’export et le rendu en jeu
restent à contrôler. Le correctif V5.1.3 a également été validé par le propriétaire sur quatre meshes et 19 matériaux, avec tests synthétiques BC1/BC3 et alpha. Les données privées du personnage ne sont pas distribuées.
