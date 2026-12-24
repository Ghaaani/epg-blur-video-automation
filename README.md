# EPG Masque · Blur Video Automation

Protégez les données visibles dans une capture de cours avant de la partager. L’application détecte des zones sensibles, permet de les corriger et crée une **nouvelle copie MP4**. L’analyse, la prévisualisation et l’encodage se font sur le poste de travail.

**Version 1.1** · Windows x64 · Python 3.12 · Interface française

[Guide de contrôle](docs/GUIDE.md) · [Contexte et choix](docs/CONTEXTE.md) · [Architecture et tests](docs/DEVELOPPEMENT.md) · [Confidentialité](SECURITY.md) · [Historique](CHANGELOG.md)

![Contrôle de la durée analysée et des masques sur un fichier fictif](docs/review.jpg)

## In English

EPG Masque is a local video redaction studio for recorded course videos. It scans a recording for text with OCR (Tesseract, French and English) and for faces with the YuNet model in OpenCV. You review and correct each mask and the time range where it applies, then export a new MP4. It can also silence parts of the audio or drop the audio track. Analysis, preview and encoding all run on your own computer.

**Built with** Python 3.12, OpenCV, Tesseract (tesserocr), PyAV and a browser interface in plain JavaScript, with tests on Windows and Ubuntu. The interface and the guides below are in French.

## Premier démarrage sous Windows

1. Installez Python 3.12 x64 avec le lanceur `py`. Téléchargez le dépôt avec **Code → Download ZIP** et extrayez tout le dossier sur un disque local.
2. Ouvrez [START_MASQUE.cmd](START_MASQUE.cmd) par double-clic. La première installation télécharge les bibliothèques Python et les dictionnaires OCR français et anglais. Le programme vérifie les empreintes des deux dictionnaires. Aucune vidéo ne participe à cette installation.
3. Gardez le terminal ouvert et utilisez Chrome ou Edge. Le studio se lance à une adresse temporaire sur `127.0.0.1`. Fermez-le avec le bouton de sortie lorsque vous avez terminé.
4. Cliquez sur **Essayer la démo** puis **Analyser toute la vidéo**. Contrôlez le tableau à 5 secondes, le formulaire à 10 secondes et le retour au cours à 14 secondes. La démo contient des données fictives.
5. Choisissez **Exporter en MP4**, indiquez un nouveau nom et regardez la copie avec le son.

Le dépôt fournit le code source et le lanceur Windows. Les bibliothèques binaires de l’ancienne édition portable restent en dehors du dépôt. Pour démarrer depuis un terminal ou reproduire les tests, consultez [Développement](docs/DEVELOPPEMENT.md).

## Ce que le studio peut faire

| Besoin | Outil à utiliser |
| --- | --- |
| Masquer des lignes dans une base de données | Protection renforcée des tableaux et rectangle manuel sur les colonnes sensibles |
| Repérer un nom, un identifiant ou une adresse | Détection OCR et liste locale de mots complémentaires |
| Garder un bandeau ou une vignette cachés | Préréglage puis contrôle du rectangle et de ses horaires |
| Retrouver un passage oublié | Bandeau de durée et raccourci vers la première plage non analysée |
| Retirer une information prononcée | Silence sur une plage ou suppression de la piste audio |

**100 % indique que les plages de la vidéo ont été échantillonnées.** Un nom peut apparaître entre deux images analysées. Le programme ne transcrit pas les paroles. Utilisez les masques opaques pour les identifiants. Contrôlez la copie intégralement avant diffusion.

## Formats et limites

Les fichiers MP4, MOV et M4V doivent contenir une vidéo H.264 sans rotation, avec des dimensions paires, une résolution constante et une durée lisible. Préférez une piste AAC. Le studio travaille sur la première vidéo et, si on la conserve, la première piste audio. L’OCR fourni cible le français et l’anglais. Couvrez manuellement tout texte en arabe et les petits éléments incertains.

Le code de l’application est distribué sous [GPL-3.0 ou ultérieure](LICENSE), conformément aux [mentions de l’édition d’origine](licences/Components.txt). YuNet et les données OCR conservent leurs [licences respectives](docs/DEVELOPPEMENT.md#composants).
