# Clavier Boréal — version 0.8.1

Configurateur hors ligne non officiel, compatible Tryhard 65 % (SXZ66KEYHEARGB).
Python 3.14, PySide6 Essentials 6.12.0, hidapi 0.15.0 ; interface Qt native,
sans navigateur, serveur, compte, télémétrie ou mise à jour automatique.

Les trois noms proposés étaient Clavier Boréal, Touche Libre et Atelier
Magnétique. **Clavier Boréal** a été retenu par l'utilisateur. Le logo SVG et
l'icône ICO sont originaux ; aucun logo Tryhard n'est embarqué.

## Lancer

Ouvrir `dist/Clavier-Boreal.exe`. Cet EXE contient Python, Qt, HID et les ressources.
Le placer dans un dossier où vous pouvez écrire, par exemple sur le Bureau.
Il crée à côté de lui un seul `config.json` pour la langue, le thème et les
cinq profils locaux. Les sauvegardes et journaux sont dans `backups/` à côté.
`BOREAL_DATA_DIR` permet de choisir un autre dossier de données avant lancement.

En développement, depuis le dossier du projet :

```powershell
.\.venv-read-only\Scripts\python.exe .\app.py
```

Démonstration sans charger HID, énumérer ou ouvrir un appareil :

```powershell
.\dist\Clavier-Boreal.exe --demo
```

Fermer le site officiel et les anciens outils avant une connexion. La GUI
refuse plusieurs interfaces compatibles, un autre produit ou des capacités
incompatibles avec les lectures validées. Une version inconnue du même produit
reste en lecture seule jusqu'au contrôle décrit plus bas. Aucun choix
arbitraire de périphérique ni repli vers l'interface clavier standard.

## Première connexion et édition

1. Sur l'accueil, cliquer **Connecter le clavier**. Les trois étapes sont
   Connecter → Lire la configuration → Prêt. La connexion envoie seulement les lectures autorisées.
   Produit, firmware et capacités sont contrôlés ; défaut, Fn, les dix macros
   et les quarante emplacements avancés sont lus **deux fois**.
2. Une sauvegarde complète `boreal-connect-….json` est créée automatiquement.
   Elle contient les rapports bruts, le décodage, les empreintes des sections et
   le SHA-256 global du JSON canonique. Un journal de diagnostic est également
   conservé si la connexion échoue. Après ces contrôles, une lecture facultative
   `0E` fournit les touches réservées Fn. Le champ `fn_bitmap` de cette même
   sauvegarde conserve rapports bruts, bitmap décodé, index et éventuel avertissement.
   Un journal `boreal-fn-bitmap-….json` est également créé.
   Si cette lecture échoue ou présente un format inattendu, la connexion continue :
   aucune touche Fn n'est grisée, et un avertissement discret apparaît sous le titre.
3. Choisir **Couche par défaut** ou **Couche Fn**, puis une touche sur le clavier
   AZERTY. La molette est représentée et n'est pas éditable.
   Cliquer une seconde fois sur la touche, appuyer sur Échap ou cliquer dans
   une zone vide la désélectionne. Changer de page ou de couche efface la sélection.
4. Choisir une affectation dans les touches de base/étendues. Les lettres
   suivent les usages physiques AZERTY : « A » utilise `0x14`, « M » utilise
   `0x33`. **Par défaut** inscrit `00 00 00 00` ; cette action seule ne transmet
   rien. Les deux couches peuvent contenir plusieurs modifications en attente.
5. Les points rouges indiquent les remappages ; un soulignement ocre indique
   une différence locale en attente. Le détail affiche notamment les
   combinaisons `13`, par exemple `L-Win+L-Shift+S`, et leurs octets.
   Les types inconnus et Fn structurelle `01` sont conservés et verrouillés.
6. Cliquer **Appliquer**. La fenêtre résume les changements avec les noms des
   touches et affectations ; les sections conservées sont indiquées.
   **Détails techniques** déplie les empreintes et les 110 trames complètes.
   Cocher **J'ai vérifié les changements**, puis **Appliquer au clavier**.
   Annuler ne transmet aucune configuration. La saisie OUI est réservée à la restauration.

Les onglets Macro, Avancé et les menus Rétroéclairage, Activation,
SOCD, Autre ouvrent des aperçus (« Bientôt disponible »). Leurs réglages sont
désactivés et ne déclenchent aucune lecture ni écriture. La calibration est
définitivement désactivée. L'onglet Combinaison est actif, comme décrit ci-dessous.
La touche Fn structurelle ne peut pas être
supprimée par l'éditeur de remappage.

## Combinaison de touches

Sélectionner l'onglet **Combinaison de touches**, puis la touche source du
clavier graphique. Une combinaison existante, par exemple PgUp, est préchargée
sans modifier ses octets. Cliquer les éléments dans les grilles AZERTY pour
composer de 1 à 3 usages distincts ; les modificateurs sont rangés en premier,
en conservant leur ordre de sélection. Un doublon ou quatrième élément est
refusé sans changer l'état en attente.

La pastille affiche par exemple `L-Ctrl+L-Shift+A`. Les petites pastilles
`×` retirent un élément ; retirer le dernier revient à **Par défaut**.
Le bouton Par défaut inscrit toujours `00000000`. Les modifications restent
locales jusqu'à Appliquer, sa revue et sa confirmation habituelles.
Les types inconnus, la touche Fn structurelle et les touches Fn réservées
restent verrouillés.

Pour saisir physiquement : cliquer dans le champ **Cliquer ici pour saisir
au clavier**, puis presser les touches. La première touche reçue remplace
la composition précédente ; les répétitions automatiques sont ignorées.
Échap et Tab sont des éléments de combinaison tant que ce champ a le focus.
En dehors de ce champ, Échap conserve son rôle de désélection.
La capture utilise les scans Windows locaux, distingue les modificateurs
gauche/droit et garde la logique AZERTY des grilles. Aucun hook global.
Les raccourcis réservés à Windows, dont Ctrl+Shift+Échap, peuvent être interceptés
avant Qt : **utiliser les grilles pour les composer**.

Attention au site : son choix QWERTY « A » utilise `04`, affiché **Q** dans
Boréal. Le choix AZERTY « A » dans les deux onglets Boréal utilise **14**.
Les combinaisons stockées ne sont pas converties à l'ouverture : seul leur
affichage suit la disposition AZERTY.

Essai physique proposé, à réaliser manuellement après connexion :

1. Choisir la couche par défaut, Combinaison de touches et **\*µ< (index 59)**.
2. Cliquer **L-Ctrl**, **L-Shift**, **Esc** dans les grilles : la pastille doit
   afficher `L-Ctrl+L-Shift+Échap`, et les détails `13 E0 E1 29`.
3. Cliquer Appliquer. Vérifier qu'une seule entrée change, index 59, que Fn
   ne change pas et que macros/avancé sont conservés. Cocher la revue et confirmer.
4. Attendre **Appliqué et vérifié**. Passer dans une autre fenêtre ou sur le
   Bureau, puis appuyer sur la touche physique \*µ< : le Gestionnaire des
   tâches doit s'ouvrir. Ce résultat physique n'est pas présumé par les tests.
5. Revenir dans Boréal, sélectionner la même touche, cliquer **Par défaut**
   puis Appliquer et confirmer le seul retour à `00000000`.
6. Conserver les deux journaux `boreal-apply-….json`, la sauvegarde automatique
   et le résultat observé. En cas d'échec, ne pas relancer automatiquement :
   suivre la proposition de restauration explicite de l'application.

La capture du 14/11 se termine sur la table creuse de SHA-256
`966267c598d0b809a09a31499e1e27800d550a640d92a20642d0f65ca786be30` :
index 59 nul, 81 `13E3E116`, 103 `13E72C00`, 120 `01000000`.
Ce contrôle ne remplace pas la nouvelle sauvegarde du clavier effectivement lu.

## Ce qu'Appliquer vérifie

Après confirmation, une nouvelle lecture complète doit être identique à
l'état qui a servi à afficher le diff. Si un autre outil a changé le clavier,
l'opération s'arrête avant toute écriture et demande de relire.

Une nouvelle sauvegarde `boreal-before-write-….json` est persistée. Le journal
contient le plan exact et `restoration_required=true` **avant le premier OUT**.
La GUI envoie ensuite, sans attendre les ACK entre les pages :

| Section | OUT | Données |
| --- | ---: | --- |
| `19` | 50 | Dix macros lues, cinq pages chacune, octets repris tels quels |
| `18/00` | 10 | Surcharges de la couche défaut éditée |
| `18/02` | 10 | Surcharges de la couche Fn éditée |
| `22` | 40 | Avancé lu, conservé sans édition |

La cadence reprend les horodatages de la capture validée, en retirant son
unique heartbeat intercalé. Aucun heartbeat supplémentaire, sauvegarde
inventée, reset, changement de profil embarqué, bootloader ou firmware.
Les ACK probables sont corrélés **par famille**, sans inventer de numéro de
page : 50 × `19`, 20 × `18`, 40 × `22`, tous à zéro après l'opcode.
Réponse inconnue, ACK non nul/en trop/manquant, envoi incomplet ou déconnexion
arrêtent l'opération sans réessai automatique.

Deux lectures complètes vérifient ensuite les **quatre sections exactes** du
plan : aucune autre entrée de couche ni octet de macro/avancé ne doit changer.
Le succès donne `applied_verified`, restauration non requise. La GUI confirme
une relecture, pas un nouveau test physique de persistance à chaque clic.
La progression affiche Envoi 0/110 → Accusés de réception → Relecture 1/2 →
Relecture 2/2, puis « Appliqué et vérifié » et la durée totale, contrôles préalables
compris. L'interface est bloquée pendant l'opération. Le journal distingue
`confirmation_method=review_checkbox` du jeton OUI interne historique.

## Débranchement et reconnexion

Après une première connexion, une énumération USB toutes les 1,5 s surveille
la présence. Au retrait, le bandeau **Clavier déconnecté** apparaît et les
écritures sont bloquées. Au retour d'une interface unique compatible,
l'application rouvre un canal, contrôle le même produit et la même version,
relit deux fois et crée une nouvelle sauvegarde, sans réappliquer de profil.
L'état relu remplace l'éditeur ; les modifications locales en attente ne sont
jamais renvoyées automatiquement.

Les échanges de reconnexion ont une échéance de 10 s. En cas de délai dépassé
ou d'identité différente, l'accueil affiche la cause et permet une reconnexion
manuelle. Une écriture interrompue n'est jamais recommencée : après reconnexion,
l'application propose la sauvegarde précédant cette écriture. La restauration
requiert toujours son propre diff et OUI. Le mode `--demo` ne surveille aucun HID.

`18/80` et `18/82` sont traités comme des tables brutes stockées, sans expansion
des valeurs firmware. Les octets opaques déjà lus sont préservés ; les profils
ne sont pas reconstruits à partir des seules touches graphiques. Les défauts
choisis dans l'éditeur sont toujours les quatre zéros du format du site.

## Profils locaux et import/export

Les cinq profils vivent uniquement dans `config.json` : le clavier ne répond
pas à `21/11`, qui n'est jamais envoyé. Les crayons renomment ces profils.
Le menu **⋯** à côté de Profil, ou un clic droit sur un profil, propose
enregistrer, importer, exporter et restaurer ; le clic droit cible ce profil.
**Enregistrer le profil**, **Importer** et **Exporter** ne transmettent rien.
Le changement de profil charge ses couches dans l'éditeur ; il faut ensuite
cliquer Appliquer et confirmer le diff. Les macros/avancé courants sont conservés
lorsqu'un profil est chargé avec un clavier connecté : les profils n'ont pas
d'éditeur de ces fonctions. Un import altéré ou un schéma inconnu est refusé.

Les exports incluent toutes les sections lues pour permettre une restauration
complète explicite. Leurs SHA-256 détectent une altération accidentelle ; ils
ne constituent pas une signature d'authenticité d'un tiers.

## Restaurer et reprendre après erreur

**Restaurer une sauvegarde** accepte un instantané complet de cette GUI ou un
export de profil complet. Il relit d'abord le clavier, affiche les différences
(y compris les macros/avancé éventuellement différents), puis demande `OUI`.
Après confirmation, il recontrôle l'état courant, sauvegarde cet état, rejoue
les 110 rapports d'origine et vérifie deux lectures complètes.

Après un échec survenu une fois l'écriture commencée, la GUI propose ce parcours
avec la sauvegarde immédiatement antérieure. La restauration ne part jamais
automatiquement. En cas d'arrêt brutal du processus, rouvrir l'application,
rebrancher le clavier au même port et sélectionner la sauvegarde mentionnée
dans le dernier journal. Une rafale interrompue peut avoir un compteur incomplet ;
`restoration_required=true` demeure enregistré avant son premier envoi.

Les anciennes sauvegardes CLI `tryhard-read-only-….json` ne sauvegardent pas
les macros et l'avancé : elles sont refusées comme restauration complète GUI.
Elles restent intactes et utilisables avec leurs outils historiques respectifs.
Ne pas utiliser un ancien `--restore-only` pour restaurer un état de cette GUI.

## À propos, langues et thèmes

Le bouton engrenage ⚙ ouvre une fenêtre **Firmware** sur fond assombri :
`V3.17.03`, date de compilation de la page complémentaire `0D`
(par exemple `Oct 27 2025,16:53:31`) et VID/PID `2E3C:C365`.
Son bouton **À propos** présente le produit, la version de Boréal, la mention
non officielle et les licences. Aucun bouton de mise à jour n'existe.
Sans connexion réelle, les valeurs non lues restent « — » ; en démonstration,
elles sont simulées pour illustrer cette fenêtre.
La langue se choisit en bas de la barre latérale, le thème dans Firmware.
Français/anglais et Clair/Sombre/Sakura sont enregistrés localement.

La version apparaît avec son statut **validée / non vérifiée**. La liste initiale
`assets/validated_firmwares.json` contient V3.17.03. Sur un firmware inconnu du
même produit, choisir **Contrôle de compatibilité** : un bitmap 0E valide et des
réponses 0D/01/18/19/22 conformes sont requis. Le dialogue explique l'essai
IDENTIQUE et demande une confirmation. Après nouvelle sauvegarde, le même état
est réécrit par la séquence complète, suivi des 110 ACK et de deux relectures.
Seul le succès ajoute la version à `config.json`, `validated_firmwares`.
En cas d'échec, l'écriture reste bloquée ; partager le journal
`boreal-compatibility-….json` et le journal d'opération qu'il référence.
Cette procédure ne met jamais à jour le firmware. Elle n'atteste pas à elle
seule de la persistance après débranchement sur une nouvelle version.

L'état sous le titre indique **Non connecté** en gris, **Connecté · V3.17.03**
en vert après une lecture réelle, ou **Erreur** en rouge. Les messages d'activité
restent distincts. Le mode démonstration affiche Non connecté et garde les
commandes USB désactivées. Le bouton **Appliquer (n)** compte les changements
des deux couches et reste grisé lorsqu'il n'y en a aucun.

La fenêtre peut être réduite à 1280×720 pixels logiques ; les instructions et
les espacements s'adaptent à la hauteur. Les légendes du clavier restent sur
une ligne, avec réduction de police par touche si nécessaire.

La disposition vient de `SXZ66KEYHEARGB.json` : positions, dimensions, matrice,
légendes et molette. Les valeurs visuelles du CSS/thème du site sont extraites
dans `assets/theme_tokens.json` avec URL et empreintes de provenance. Elles
sont adaptées à Qt par `offline_app/theme.py`. Aucun CSS/JavaScript du site
n'est exécuté ou embarqué, aucune police distante n'est chargée.
Le CSS déclare Microsoft YaHei, PingFang, miui, Hiragino et Arial : ces polices
ne sont pas fournies sous une licence libre autorisant leur redistribution ici.
Noto Sans est donc embarquée dans `assets/fonts/NotoSans.ttf`, avec sa licence
SIL OFL 1.1 dans `assets/fonts/OFL.txt`. Son dessin sans empattements et ses
accents français conviennent au rendu ; les tailles et graisses sont adaptées
dans le thème Qt. Source : [Google Fonts / Noto Sans](https://github.com/google/fonts/tree/main/ofl/notosans).
La licence du code propre au projet n'a pas encore été choisie.

Les icônes proviennent de [Lucide 0.468.0](https://github.com/lucide-icons/lucide/tree/0.468.0/icons),
avec leur [licence ISC et attribution Feather MIT](https://github.com/lucide-icons/lucide/blob/0.468.0/LICENSE)
dans `assets/icons/lucide/LICENSE`. Elles sont embarquées localement.
Le logo Boréal est un dessin original, décliné en SVG et ICO multi-tailles.

## Thème Sakura

Le sélecteur Firmware propose **Clair, Sombre, Sakura** et mémorise le choix
dans `config.json`. `assets/themes.json` définit les palettes d'interface et
de clavier : touches ordinaires, modificateurs, Entrée, molette et boîtier.
La table `product_defaults` prépare les associations produit/coloris ; le
coloris Hayami n'étant pas annoncé par le protocole connu, le choix reste manuel.

Les couleurs Sakura sont échantillonnées dans les fichiers de
`<dossier-images-de-référence>` ; coordonnées et zones de prélèvement
figurent dans `assets/sakura_samples.json`. Les images et la vidéo ne sont
pas embarquées. Le motif `assets/sakura-pattern.svg` est original, sans
illustration ni signature Hayami. Des légendes foncées et des valeurs de course
foncées sur les touches roses assurent le contraste AA ; Entrée conserve un texte clair.

## Logo personnel facultatif

L'application utilise toujours son icône originale. Pour afficher votre logo
Tryhard personnel dans la barre latérale uniquement :

1. Dans le navigateur, ouvrir vous-même le site officiel. Sur le logo, utiliser
   « Enregistrer l'image sous… ». Au besoin, l'URL repérée dans les ressources
   publiques est `https://tryhard-software.com/image/logo_tryhard_icon.png`.
2. Créer `assets-local/` à côté de `Clavier-Boreal.exe` (ou dans le dossier du
   projet pour le lancement Python).
3. Y placer le fichier sous le nom `logo.png` ; `logo.svg` et `logo.webp` sont
   également reconnus. Redémarrer l'application.

Ce dossier est ignoré par Git et exclu explicitement du build. Aucun logo de
marque n'est téléchargé par l'application ni inclus dans le dépôt ou l'EXE.
S'il est absent, le logo Boréal s'affiche. Les captures historiques fournies
par l'utilisateur sont également ignorées par Git.

## Construire hors ligne

Les roues nécessaires sont préparées dans `wheels/`. Seuls PySide6 Essentials
et ses dépendances natives utiles sont installés ; aucun moteur WebEngine.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

Le script installe avec `--no-index --find-links wheels`, génère l'ICO, exécute
les tests puis PyInstaller. Le build n'inclut qu'une liste explicite de
ressources. Il produit `dist/Clavier-Boreal.exe`, audite son archive et lance
les autotests GUI clair/français et sombre/anglais sans HID. Aucun téléchargement
pendant ce build. Le PATH d'analyse est limité aux outils Python/Windows ; les
DLL ICU homonymes d'outils tiers sont exclues. Qt utilise l'ICU système de Windows.
Le binaire de cette livraison est testé sous Windows 11 x64.

Sur un autre poste de développement, pour préparer les roues avant de couper
le réseau :

```powershell
py -3.14 -m pip download --only-binary=:all: --dest wheels -r requirements-gui.txt
```

Le runtime bloque les sockets Python et la résolution DNS par un hook d'audit.
`QtNetwork`, WebEngine, WebSockets et le greffon réseau tactile TUIO sont exclus
du binaire ; `tools/audit_build.py` vérifie leur absence ainsi que l'absence de
logos personnels et de captures/sauvegardes. L'autotest tente volontairement
de créer un socket et de résoudre un nom : les deux doivent être refusés avant
accès réseau. Il contrôle aussi profils, grilles AZERTY, thèmes et confirmation.
Ce contrôle n'est pas une mesure externe USBPcap/Wireshark ou une coupure des
adaptateurs réseau Windows.

```powershell
.\dist\Clavier-Boreal.exe --self-test --output-json .\tests\gui-exe-smoke.json --screenshot .\tests\gui-exe-light.png
.\dist\Clavier-Boreal.exe --self-test --language en --theme dark --output-json .\tests\gui-exe-dark-smoke.json --screenshot .\tests\gui-exe-dark.png
```

Pour reproduire les neuf captures des trois thèmes à 100 %, 125 % et 150 %, en mode
`--demo --self-test`, sans HID :

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\verify_visual.ps1 -Executable
```

Résultats : `tests/visual-0.8.1/dpi/exe/`, fenêtre 1280×720 logiques. Les captures
font respectivement 1280×720, 1600×900 et 1920×1080 pixels physiques. Les
facteurs DPI sont simulés par `QT_SCALE_FACTOR` ; les réglages d'affichage
Windows ne sont pas modifiés. Sans `-Executable`, le script teste la source.
Le changelog français/anglais est `CHANGELOG.md`.

Pour capturer toutes les pages, les deux bulles, l'accueil, Firmware et À propos
dans les trois thèmes à 1440×940, sans appareil :

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\capture_gallery.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\capture_gallery.ps1 -Executable
```

Résultats : `tests/visual-0.8.1/{source,exe}/{light,dark,sakura}/`.
Le catalogue est `tests/visual-0.8.1/CAPTURES.md`, le bilan `VALIDATION-0.8.1.md`.
La fenêtre et ses commandes sont dessinées localement ; les doubles clics
sur la barre de titre agrandissent/restaurent, ses bords permettent le
redimensionnement. La touche Fn structurelle est grisée dans la couche défaut.
Les touches réservées Fn suivent exclusivement le bitmap `0E` réellement lu ;
le bitmap archivé n'est utilisé qu'en démonstration.

## Périmètre de validation

La persistance de la séquence complète sur ce clavier a été validée en phase 4.
Le nouveau codec reproduit exactement ses 110 trames de configuration pour
l'état d'origine et pour la variante PgDn, sans son heartbeat.
Les tests sur appareil simulé couvrent aussi Fn, macros non nulles et avancé
non nul, l'état obsolète, les erreurs ACK, les différences inattendues et la
restauration. **L'écriture par cette GUI n'a pas encore été testée sur votre
clavier pendant le développement.** Elle ne partira qu'après votre validation.

Point encore de niveau S/M : 40 octets lus par emplacement avancé sont repris
tels quels, puis dix zéros sont ajoutés dans le format d'écriture à 50 octets du
site. Les données non nulles ont été testées en simulation ; seules les données
avancées vides ont une validation matérielle H. Il n'y a aucun éditeur avancé.
La séquence minimale n'est pas recherchée, conformément à la décision validée.
