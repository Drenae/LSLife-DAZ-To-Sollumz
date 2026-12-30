# LS Life — DAZ to Sollumz

Addon Blender pour transformer des meshes importés de DAZ Studio en props statiques destinés à GTA V Legacy / FiveM avec Sollumz. Conçu pour LS Life.

## Version 5.0.0

- Panneau **LS Life** dans la vue 3D, analyse en lecture seule et conversion sur des copies.
- DDS BC1/BC3 avec mipmaps, 1024 px par défaut, noms courts, réutilisation des DDS identiques.
- Shaders Sollumz selon les canaux disponibles, diffusion, normale, specular, alpha/cutout.
- Baking Cycles des entrées Principled complexes et génération d'une carte emissive.
- Options AO, combinaison Height/Normal, verre approximé, LOD Medium/Low et collisions simples.
- Rapport de conversion et contrôle de géométrie/UV, rollback en cas d'erreur.

Les modèles DAZ, textures et fichiers GTA ne sont pas distribués avec le projet. L'addon ne nécessite aucun accès réseau à l'exécution.

## Télécharger et installer

- [Versions publiées](https://github.com/Drenae/LSLife-DAZ-To-Sollumz/releases)
- [ZIP installable V5.0.0](release/LSLife_DAZ_to_Sollumz_V5_0.zip)

1. Installer/activer Sollumz et disposer de DirectXTex (texconv.exe).
2. Blender : **Edit > Preferences > Add-ons > Install from Disk…**
3. Choisir le ZIP installable sans le décompresser, puis activer **LS Life - DAZ to Sollumz**.
4. Dans la vue 3D, touche **N**, onglet **LS Life**. Vérifier **Paths**.
5. Sélectionner un prop DAZ, **Analyze Selection**, puis **Convert to Sollumz**.

Le dossier de sortie et les chemins des outils sont configurables (valeurs initiales adaptées au projet LS Life). Le dossier de sortie initial est E:/Blender/DAZ_Sollumz.

## Documentation & développement

- [Guide d'utilisation et limites](lslife_daz_sollumz/README_FR.md)
- [Historique des versions](CHANGELOG.md)
- [Tests et exécution](tests/README.md)
- [Construction de l'archive](tools/build_release.py)
- [Anciens scripts de secours](legacy/)

Le ZIP de la V5.0.0 est exactement celui validé par le propriétaire du projet. Les tests locaux ont été réalisés avec Blender 4.3.2, Cycles réel et des simulations de Sollumz/texconv. La V5.0 fonctionne dans la configuration du propriétaire ; les LOD, collisions et l'export en jeu restent à valider séparément. La reproduction universelle des matériaux complexes ou l'émission indépendante n'est pas garantie par les shaders de GTA.

## Licence

Le code est distribué sous GPL-3.0-or-later, conformément à l'en-tête de l'addon. Les dépendances externes ne sont pas incluses.
