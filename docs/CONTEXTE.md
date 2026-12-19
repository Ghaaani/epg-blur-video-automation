# Pourquoi EPG Masque existe

En enregistrant un cours de bureautique, on peut montrer une base de données réelle pendant quelques secondes. Le professeur souhaite conserver les menus, les gestes et les explications tout en retirant les fiches, numéros, identifiants et autres données privées. Pour les longues séances, le principal risque est de confondre un essai de quelques secondes avec une analyse complète.

## Décisions de conception

| Option étudiée | Décision pour les cours |
| --- | --- |
| Envoyer la capture à un service distant | Le fichier reste sur le poste. Seuls les composants d’installation nécessitent une connexion. |
| Compter les détections pour juger la couverture | Le bandeau mesure les intervalles parcourus. Il fusionne les chevauchements et propose le prochain passage à examiner. |
| Flouter tous les champs | L’opacité est le réglage initial. Le flou reste disponible pour un contenu moins sensible. |
| Réutiliser les coordonnées d’un tableau | Les préréglages accélèrent la première sélection. L’opérateur ajuste le cadrage à chaque changement d’écran. |
| Appliquer indistinctement un nouveau scan | Une nouvelle analyse remplace les détections de la plage concernée. Les zones corrigées manuellement restent en place. |

Les références retenues sont [OpenScrub](https://github.com/austinmabry/OpenScrub) pour la révision humaine d’une analyse locale et [Protect](https://github.com/andrasfe/protect) pour les caches opaques et le contrôle de sortie. Ce studio ne suit pas en continu les mouvements d’un document. Préférez une zone large pendant un défilement et inspectez les transitions.

## Exemple de reprise

Sur une capture de 55 minutes, un essai de 60 secondes laisse 54 minutes sans analyse si l’essai commence au début. Le bouton du bandeau rejoint la première plage restante. Deux essais qui se recouvrent ne comptent leur intersection qu’une fois. Un traitement annulé ne crédite aucune nouvelle plage. Pour changer de cadence, de mots ciblés ou de réglage de détection, relancez une analyse complète. Les intervalles mémorisent le temps parcouru avec les réglages successifs.

L’édition 1.0 enregistrait seulement le dernier intervalle. À la première ouverture, la 1.1 reprend uniquement cet intervalle connu. Les corrections sont stockées séparément de la source. La publication et la décision de partage restent à la charge de la personne qui vérifie la copie.
