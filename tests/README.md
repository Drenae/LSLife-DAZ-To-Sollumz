# Tests d'intégration

Exécuter depuis la racine du dépôt, sur Linux, avec Blender 4.3+ et Python 3 muni de Pillow (prise en charge des DDS BC1/BC3). Le simulateur texconv fourni est uniquement un outil de test : il n'est pas destiné à convertir les textures en production.

- `blender -b -t 2 -P tests/bake_probe.py`
- `blender -b -t 2 -P tests/run_v5.py`
- `blender -b -t 2 -P tests/run_v5_geometry.py`
- `blender -b -t 2 -P tests/run_v5_legacy.py`
- `blender -b -t 2 --python-exit-code 1 -P tests/run_v51_statue.py` (rig, pose/morph, pièces séparées, UV, matériaux, rollback)

Test d'installation du ZIP dans un profil de test (n'altère pas les préférences normales) :

```sh
mkdir -p tests/install_user/config tests/install_user/scripts
BLENDER_USER_CONFIG="$PWD/tests/install_user/config" BLENDER_USER_SCRIPTS="$PWD/tests/install_user/scripts" blender -b -t 2 -P tests/install_v5.py
```

Tous les meshes, images et matériaux de test sont générés par Python. Les tests utilisent Blender et Cycles réels, et simulent les API spécifiques Sollumz / Windows texconv. Le test de rollback comporte volontairement une exception de collision ; le résultat attendu est ROLLBACK PASS.

Mise à jour dans la même session Blender (profil de test isolé) :

```sh
mkdir -p tests/upgrade_user/config tests/upgrade_user/scripts
BLENDER_USER_CONFIG="$PWD/tests/upgrade_user/config" BLENDER_USER_SCRIPTS="$PWD/tests/upgrade_user/scripts" blender -b -t 2 --python-exit-code 1 -P tests/run_v511_upgrade.py
```

Le test installe les ZIP historiques V5.0.0 et V5.1.0 puis V5.1.1 dans ce même processus Blender, et lance Analyze Selection et Convert to Sollumz sur une armature de 15 pièces synthétiques. Ne pas exécuter dans le profil Blender de production.

V5.1.2 : `blender -b -t 2 --python-exit-code 1 -P tests/run_v512_materials.py` teste les groupes de surface reconnus, masques alpha, 15 pièces séparées, sources intactes et rapport de plusieurs erreurs sur des graphes de test synthétiques. Les données du personnage utilisé pour la validation privée ne sont pas incluses.

Installation ZIP V5.1.1 → V5.1.2 dans le même processus, avec un profil isolé : `BLENDER_USER_CONFIG="$PWD/tests/upgrade_user/config" BLENDER_USER_SCRIPTS="$PWD/tests/upgrade_user/scripts" blender -b -t 2 --python-exit-code 1 -P tests/run_v512_install.py`.

V5.1.3 : `blender -b -t 2 --python-exit-code 1 -P tests/run_v513_surfaces.py` vérifie les couches Translucent, Flakes, Ray Clip, la base commune des Mix Shader, les alpha BC et le refus des mélanges arbitraires. Mise à jour ZIP V5.1.2 → V5.1.3 : utiliser le profil isolé ci-dessus avec `tests/run_v513_install.py`.
