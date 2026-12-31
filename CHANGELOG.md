# Changelog

## 5.1.3 — 2026-12-31

- Prise en charge des groupes DAZ Translucent, Flakes et Ray Clip reconnus ; conservation du BSDF de base et des masques d’opacité.
- Mix Shader associant un BSDF à sa propre couche translucide, Flakes ou Top Coat : conservation de la base commune sans interrompre la conversion.
- Ray Clip avec transmission totale : alpha zéro pour éviter les pellicules opaques devant les yeux ; géométrie et matériaux d’origine intacts.
- Avertissement si un déplacement shader n’est pas exportable ; diffusion, reflets procéduraux et réfraction restent approximés dans GTA Legacy.
- Correctif de session validé par le propriétaire sur son personnage à quatre meshes / 19 matériaux. Tests locaux sur graphes synthétiques, DDS BC1/BC3, alpha et régressions ; Sollumz et texconv simulés. Export et jeu non confirmés.

## 5.1.2 — 2026-12-31

- Adaptation des surfaces DAZ Toon Diffuse, Toon Glossy, Toon Light, Top Coat et Transparent, sans modifier les groupes et matériaux sources.
- Conservation des textures directes, des constantes, du relief et de l’opacité ; baking ciblé des expressions complexes uniquement. Les effets de lumière Toon et les couches Fresnel DAZ sont approchés par les shaders GTA.
- Transparent intégral et Mix Shader avec branche Transparent : alpha conservé ; surfaces non reconnues signalées sans approximation silencieuse.
- Analyse de tous les slots et rapport complet des erreurs au lieu de s’arrêter à la première.
- Tests de régression et test du correctif de session sur les graphes de 23 matériaux avec des textures synthétiques. Conversion du personnage de 15 meshes confirmée par le propriétaire sous Blender 5.3.1 / Sollumz 2.9.1. Export et jeu non encore validés.

## 5.1.1 — 2026-12-31

- Correction du cache des sous-modules Python lors de l’installation d’une mise à jour sans redémarrage : Blender pouvait afficher la V5.1 tout en exécutant le moteur V5.0.
- Rechargement des dépendances internes avant le moteur et garde de cohérence entre versions du panneau et du moteur.
- Version affichée dans le panneau et dans le rapport de conversion.
- Test de mise à jour dans la même session, V5.0.0 → V5.1.0 → V5.1.1, puis conversion de 15 meshes depuis une armature sélectionnée.

## 5.1.0 — 2026-12-31

- Sélection directe d’une armature ou d’un Empty de groupe ; détection des descendants visibles et des meshes liés par modifier Armature.
- Mode Statue : instantané de la pose actuelle, des morphs et des modifiers sur des meshes indépendants sous un seul Drawable.
- Exclusion des meshes cachés et des custom shapes du rig ; déduplication de la sélection.
- Conservation de l’origine du groupe, des transformations, des UV et des matériaux évalués (dont overrides de slots).
- Panneau et analyse adaptés au nombre de pièces détectées ; noms des modèles lisibles et rollback de la sélection d’origine.
- Tests Blender 4.3.2 sur un personnage synthétique ; Sollumz et texconv simulés. Validation Nami / export en jeu à effectuer.

## 5.0.0 — 2026-12-30

Première release GitHub de l'addon LS Life — DAZ to Sollumz.

- Conversion DAZ vers une hiérarchie Drawable/High, sans modification de l'objet source.
- Panneau Blender et analyse de sélection ; réglages par scène.
- Baking Cycles des graphes Principled complexes, y compris calcul d'émission.
- Choix conditionnel d'un shader émissif ; texture à part si aucun shader compatible.
- DDS 1024 px maximum, BC1/BC3, mipmaps, déduplication et noms pratiques.
- Alpha/cutout automatique, AO et verre approximé en options.
- LOD Medium/Low et collisions englobantes en options expérimentales.
- Rapports, nettoyage après erreur et tests de régression.

Compatibilité : Blender 4.3.2 testé localement ; Sollumz/DirectXTex testés via simulations pendant le développement. Le propriétaire a confirmé le fonctionnement de la V5 sur sa configuration Blender/Sollumz. Les formats d'export et les fonctions expérimentales restent à vérifier en jeu.

## 4.1 (ancien script)

Correction de l'analyse du canal Emission Color complexe. Émission non exportée par les shaders standards de cette version.

## 4.0 et précédentes

Conversion en script standalone, renommage compact, optimisation des DDS et compensation Metallic.
