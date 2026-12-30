# Changelog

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
