# Ressources de recherche du protocole

Ces fichiers servent uniquement à l'analyse. Aucun n'est une application permettant de configurer le clavier.

- `site/` : ressources publiques téléchargées le 13 novembre 2026 ; copies décodées et mises en forme pour les modules étudiés.
- `sources.json` : URL et SHA-256 des ressources originales.
- `windows-enumeration.json` : résumé des identifiants PnP observés, sans numéro d'instance personnel.
- `decode_static.cjs` : extrait les décodeurs et tables de chaînes ; seule cette mécanique de chaînes est évaluée dans une VM. Ni DOM, ni navigateur, ni transport HID.
- `check_vectors.cjs` : exécute six scénarios avec un transport exclusivement fictif et des données synthétiques.
- `synthetic_vectors.json` : résultat des scénarios ; **ce n'est ni une capture ni une sauvegarde du clavier**.
- `command-index.json` : index des fonctions contenant un envoi, avec emplacement dans les copies mises en forme.
- `vendor/` : outil de mise en forme `jsbeautifier` et sa dépendance ; réservé à l'analyse.

Les scripts officiels contiennent des fonctions d'écriture. Ne pas les charger dans un environnement disposant d'un appareil HID. Leur conservation locale ne garantit pas leur fonctionnement hors ligne.

Rejouer les vérifications, sans connexion Internet :

```powershell
node analysis/decode_static.cjs
node analysis/check_vectors.cjs
```

Les fichiers `.pretty.js` ne sont pas nécessaires à ces vérifications. Ils ont été générés avec Python et `jsbeautifier==2.0.3`, `editorconfig==0.17.1`, installés sous `analysis/vendor/`. Les scripts n'ont aucune fonction d'accès réseau et ne chargent aucune bibliothèque HID.

Les originaux restent des ressources du fabricant : ils ne sont pas destinés à être embarqués tels quels dans la future distribution. Les documents principaux sont `../ANALYSE.md` et `../PROTOCOL.md`.
