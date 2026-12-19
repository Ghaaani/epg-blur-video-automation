# Contrôle d’une capture de cours

![Accueil du studio](studio.jpg)

## Préparer un essai

Travaillez avec un enregistrement à la fois. Choisissez un disque local avec suffisamment de place pour l’original, la copie et l’encodage temporaire. Gardez l’ordinateur branché. Testez d’abord la démonstration fournie.

1. Ouvrez la capture et placez le curseur près d’un tableau ou d’une fiche.
2. Activez **Protection renforcée des tableaux** et la recherche des visages selon vos besoins. Ajoutez les noms connus à raison d’un par ligne. Ces termes sont à ressaisir après un redémarrage.
3. Choisissez un pas de 0,5 seconde, ou de 0,25 seconde pour les changements rapides. Un pas court augmente le travail d’analyse.
4. Cliquez sur **Analyser 60 s à partir du curseur**. Examinez le début, le milieu et la fin des zones. Si la présentation convient, lancez **Analyser toute la vidéo**.

## Vérifier chaque canal

- **Image** — Inspectez le titre de la fenêtre, les onglets, les colonnes, les notifications et les miniatures des participants. Dessinez un rectangle avec la souris. Par défaut, un ajout visuel manuel couvre toute la durée. Ajustez **Début** et **Fin**, puis cliquez sur **Appliquer**. Contrôlez aussi les images juste avant et après chaque changement.
- **Son** — Écoutez les noms, numéros et données dictées. Le bouton de volume règle uniquement l’aperçu. Pour modifier la copie, utilisez **Audio**, ajoutez un silence ou retirez toute la piste.
- **Durée** — Le bandeau distingue les intervalles parcourus des zones trouvées. Un écran peut avoir été analysé sans qu’aucun masque soit proposé. Vérifiez-le manuellement.

## Relire la copie

Gardez le réglage **Opaque** pour les données privées. Exportez sous un nom inédit. Ouvrez le fichier produit, contrôlez sa durée, l’image et le son du début à la fin. Si une information apparaît, rouvrez l’original, corrigez sa zone et créez une autre copie. Ne partagez que la version vérifiée.

## Dépannage

| Symptôme | Action |
| --- | --- |
| Le démarrage s’arrête | Ouvrez un terminal dans le dossier extrait et lancez `START_MASQUE.cmd`. Vérifiez `py -3.12 --version` et la connexion du premier démarrage. |
| Vidéo refusée ou aperçu vide | Vérifiez le codec H.264, l’orientation et la présence d’une durée valide. Exportez une nouvelle source compatible depuis votre éditeur. |
| Le navigateur perd la connexion | Rouvrez le lanceur et sélectionnez la même vidéo. Un studio inactif sans navigateur s’arrête après plusieurs minutes. |
| Le journal ne revient pas | Vérifiez le compte Windows et la source. Une modification de taille, de date ou de contenu peut modifier son empreinte. |
| Une zone reste visible | Vérifiez les horaires, le déplacement du texte et les changements de fenêtre. Ajoutez une zone opaque plus large. |
