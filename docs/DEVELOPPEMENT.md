# Architecture et reproduction

## Lancer depuis les sources

Sous Windows, le lanceur crée un environnement isolé. Pour développer sous Linux, exécutez les commandes suivantes depuis le dépôt avec Python 3.12. Le sélecteur de fichiers natif est propre à Windows. Sous Linux, le terminal indique une URL de session et les chemins sont fournis par variables d’environnement.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: -r requirements.txt
python setup_models.py
python -m unittest discover -s tests -v
node --check app/app.js
EPG_IN="$PWD/data/exemple.mp4" EPG_OUT="$PWD/controle.mp4" python app/studio.py
```

Le premier lancement a besoin du réseau pour installer les paquets et les deux fichiers de langue. Un poste hors ligne peut recevoir les dictionnaires vérifiés `eng.traineddata` et `fra.traineddata` dans `data/` à partir de la distribution d’origine. Le script de préparation vérifie les fichiers déjà présents avant tout téléchargement.

## Parcours du fichier

| Module | Responsabilité |
| --- | --- |
| [studio.py](../app/studio.py) | Sélecteur local, session sur la boucle locale, diffusion de la vidéo par plages d’octets, état et travaux en arrière-plan |
| [engine.py](../app/engine.py) | Contrôle H.264, échantillonnage, OCR, détection de visages, masques sur les plans vidéo et audio, vérification de la sortie temporaire |
| [coverage_ranges.py](../app/coverage_ranges.py) | Fusion des plages terminées et calcul des intervalles manquants |
| [app.js](../app/app.js) | Aperçu, filtre temporel, correction, annulation et choix d’export |
| [setup_models.py](../setup_models.py) | Téléchargement initial à une révision fixe et vérification SHA-256 |

Les tests utilisent le film fictif et un répertoire temporaire. Ils vérifient le calcul des intervalles, la lecture des anciennes sauvegardes, les annulations, l’OCR, le refus d’un fichier existant, les pixels opaques et la sortie sans audio. [Le workflow](../.github/workflows/tests.yml) rejoue les tests sous Windows et Linux. Une vérification manuelle des boîtes de dialogue Windows reste utile.

## Composants

- Le code de l’application vient de la distribution Windows 1.0. [launch.c](../app/launch.c) correspond au lanceur de cette distribution qui attend un dossier `runtime/`. Le dépôt utilise le lanceur CMD.
- Le modèle de détection [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) est fourni avec sa [licence MIT](../data/LICENSE-YUNET.txt).
- Les dictionnaires [Tesseract Fast](https://github.com/tesseract-ocr/tessdata_fast) sont couverts par la [licence Apache 2.0](../licences/Apache-2.0.txt).
- [Les mentions historiques](../licences/Components.txt) détaillent le runtime portable et ses bibliothèques. Le code source utilise les versions de [requirements.txt](../requirements.txt).
