# Protocole Tryhard 65 % — analyse préliminaire

Date : 13 novembre 2026. **Aucun reset, bootloader ou firmware exécuté.** Des
lectures seules ont été autorisées puis effectuées pour la nouvelle référence
de 16:12:22 (section 4.10). La relance interactive autorisée a ensuite appliqué
et restauré le seul lot capturé prévu, après confirmation utilisateur `OUI`
et cycle USB physique confirmé `OK` (section 4.11).
La phase 5 ajoute désormais une GUI PySide6 indépendante des anciens outils,
avec un transport de remappage et de restauration dédié (section 4.12).
Ce document distingue le code public du site (S/M) et les lectures matérielles
validées par l'utilisateur (H). La phase 2 est confirmée sur le firmware 3.17.03.
`ReadOnlyTransport` conserve ses cinq requêtes exactes : `0D`, `01`, `18/80`,
`18/82`, `0E`. La phase 3 ajoute une exception isolée : un lot de dix rapports
`18/00` contenant strictement la table défaut de la sauvegarde validée, après
confirmation `OUI` par l'utilisateur. Détails en section 4.1.
La phase 4 ajoute une seconde exception isolée : uniquement PgDn, indice 103,
de `13 E7 2C 00` vers `00 4E 00 00`, puis restauration exacte de l'origine.
Ce parcours a été exécuté et validé par l'utilisateur sur le matériel le
13 novembre 2026 à 13:02 (section 4.4), avec confirmation physique `OK`.
Ses deux lots sont soumis à `OUI`, aux ACK séquentiels et aux doubles relectures.
L'essai de persistance USB du 13 novembre 2026 à 13:51 a ensuite montré que
ce changement seul n'était pas conservé après le cycle observé : la couche
d'origine est revenue, sans réécriture de restauration (section 4.6).
La capture navigateur de 15:03–15:07 révèle ensuite que le site écrit une table
de **surcharges creuse**, tandis que la lecture `18/80` avant ce clic était
dense (section 4.8). La lecture après ce clic est elle-même creuse : `18/80`
ne développe donc pas systématiquement les valeurs natives (section 4.10).
Une nouvelle exception de rejeu exact, isolée des anciens outils,
est autorisée pour l'essai décrit en section 4.9 ; son résultat reste en attente.

## Interdit

Cette section applique les interdictions permanentes explicites de l'utilisateur,
et prévaut sur toute mention historique d'un essai futur dans ce document.

**Interdiction d'implémenter ou d'envoyer une mise à jour/flash de firmware,
une entrée en bootloader, un reset ou une opération équivalente.** Aucune API,
option CLI, commande de récupération ou contournement n'est fournie pour cela.
L'expiration d'un délai entraîne un arrêt et un diagnostic, jamais un reset.

| Fonction repérée dans les sources | Encodage / comportement | Blocage |
| --- | --- | --- |
| `resetKeyboard` | `p[0]=14`, `p[4]=01`, `p[5]=01`, autres octets nuls | Toute la famille `14` est exclue du transport, y compris ses lectures de veille |
| `resetTrigger` | `p[0]=21`, `p[4]=18`, `p[5]=06` | Toute la famille `21` est exclue de cette version |
| `resetDeadBand` | Nom de fonction du site ; trame `26/00` identique à `readDeadBand` dans cet instantané | Toute la famille `26` est exclue, même sous le nom de lecture ; aucun équivalent n'est implémenté |
| `checkFirmwareVersion` | Charge `config/firmware.json` sur le réseau | Aucun code correspondant dans le lecteur local |
| `downloadFirmware` | Télécharge un fichier depuis `config/firmware/` et l'enregistre ; ce n'est pas un opcode de flash identifié | Ni téléchargement, ni exécution, ni mise à jour dans le lecteur |
| Flash, bootloader, redémarrage et commandes inconnues | Aucun opcode de flash/bootloader confirmé dans les modules d'échange analysés | Rejet par défaut ; seules les exceptions exactes des sections 4.1, 4.3 et 4.9 sont autorisées |

Les fonctions de calibration (`reviseKey`, `reviseKeys`), de fréquence USB,
de changement de profil, et toutes les autres écritures de configuration sont
indisponibles. L'exception de la section 4.9 autorise uniquement les Fn/macros/
emplacements avancés **vides de la capture épinglée**, dans ses deux séquences
complètes, après vérification courante. Aucun autre contenu Fn, macro ou avancé,
aucune réduction de séquence ni écriture libre n'est autorisé. Le nom
`resetMacroRead` dans le JavaScript désigne la remise à zéro
des tampons de lecture du navigateur ; cette fonction n'a pas d'envoi HID propre
et n'est pas reprise dans l'outil Python.

La vérification porte sur les **64 octets** hidapi, pas sur le seul opcode.
Un octet réservé non nul suffit à faire rejeter une requête. Il n'existe ni
envoi brut public, ni canal Feature Report, ni chargement de commandes depuis
JSON. Les capacités reçues ne peuvent pas étendre cette liste blanche.

## 1. Sources et niveau de preuve

- L'entrée `https://tryhard-software.com/` sélectionne `v1.html` pour ce domaine.
- La page v1 référence des scripts avec le paramètre de version `1794377186067`.
- Les ressources téléchargées sont conservées dans `analysis/site/` ; leurs URL et SHA-256 figurent dans `analysis/sources.json`.
- `brandConfig.min.js` : filtre de marque Tryhard.
- `config/device.json` : identification du modèle et nom produit interne.
- `wmIndex.min.js` : connexion, identification, gestion de l'interface et des profils.
- `agreement.min.js` : malgré son nom, contient les fonctions d'échange HID et le décodeur des réponses.
- `config/keys/SXZ66KEYHEARGB.json` : disposition physique, indices de matrice et codes HID.
- `config/keysFr.json` : catalogue des assignations affichées en français.

Les fichiers `*.decoded.js` et `*.decoded.pretty.js` sont des copies de travail : chaînes décodées et mise en forme, noms obfusqués partiellement conservés. Ne pas lancer ces fichiers dans un navigateur connecté au clavier. Le site complet peut déclencher des écritures depuis des événements d'interface.

Niveaux utilisés :

| Niveau | Signification |
| --- | --- |
| S | Structure ou comportement présent dans les sources téléchargées |
| M | Génération vérifiée en mémoire avec un transport fictif |
| W | Identifiants constatés dans la liste des périphériques Windows |
| H | Identification, capacités, doubles lectures défaut/Fn et type `13` confirmés ; réécriture identique puis modification réelle de PgDn par `18/00`, test physique confirmé par l'utilisateur et restauration exacte vérifiée |

## 2. Identification et transport

| Champ | Valeur | Preuve |
| --- | --- | --- |
| Marque / société | Tryhard / `tryhard_software` | S |
| Nom affiché | `Clavier magnétique 65%` | S |
| Produit interne | `SXZ66KEYHEARGB` | S + H, réponse `0D` du 13 novembre 2026 |
| VID / PID | `0x2E3C / 0xC365` | S + W |
| Usage page / usage | `0xFF1B / 0x0091` | S + énumération hidapi utilisateur confirmée ; descripteur complet non lu |
| Interface fournisseur | `MI_02` | W + énumération hidapi utilisateur ; réponse `0D` reçue sur cette interface |
| Disposition | 67 éléments : 66 touches et une molette | S |
| Matrice adressée | 6 lignes × 22 colonnes, soit 132 emplacements | S |

Les identifiants VID/PID sont partagés par plusieurs modèles de la base. Ils ne suffisent pas à autoriser une écriture. Il faut aussi vérifier le produit interne, la version du firmware, l'usage HID et les tailles de rapports.

Le code utilise `navigator.hid.requestDevice`, `sendReport(1, payload)` et `oninputreport`. Aucun appel `sendFeatureReport` / `receiveFeatureReport` n'a été trouvé dans les deux modules d'échange étudiés.

- Rapport de sortie usuel : identifiant `0x01`, charge utile de **63 octets**, initialisée à zéro.
- Rapport d'entrée exploité par le site : identifiant `0x01`, fourni séparément de la charge utile par WebHID.
- Avec hidapi, l'identifiant doit préfixer les données de sortie : `01` + 63 octets, soit 64 octets usuels. Confirmer également le cadrage des entrées par le descripteur et une capture.
- Exception dans le logiciel commun : `getSleepTimer()` construit seulement 6 octets de charge utile. Ne pas en déduire une autre taille pour le Tryhard et ne pas reprendre cette exception sans validation.
- Aucun checksum applicatif explicite n'a été trouvé dans les constructeurs étudiés. Cela ne remplace pas la validation par capture.

Convention du reste du document : `p[n]` désigne l'octet de charge utile WebHID, **sans** l'identifiant de rapport. Les nombres dans les trames sont hexadécimaux. Les tailles décrites en prose sont décimales.

Structure fréquente pour les tables :

| Offset | Rôle observé |
| --- | --- |
| `p[0]` | Opcode |
| `p[1]` | Sous-commande, couche ou emplacement |
| `p[2:4]` | Numéro de page en big endian lorsqu'il existe |
| `p[4]` | Nombre d'octets utiles pour les transferts de tables |
| `p[5:5+n]` | Données de la page |
| reste | Zéros dans les requêtes du site |

**Ce format n'est pas universel.** La famille `21` utilise notamment `p[5]` comme sous-commande et certaines longueurs déclarées ne correspondent pas aux octets copiés.

## 3. Premières lectures à implémenter

Ces commandes de lecture nécessitent elles aussi d'envoyer une requête USB OUT.
Elles sont distinctes des modifications de configuration. L'utilisateur a exécuté
avec succès la séquence complète de phase 2 ; aucun échange par l'assistant.

### 3.1 Identification : opcode `0D`

Source : `wmIndex`, fonction `readDeviceInfo`.

- Requête : `p[0]=0D`, `p[1..62]=00`.
- Le site accepte une réponse avec report ID `01`, `p[0]=0D` et `p[3]=00`.
- Il extrait `p[5:p[4]]` puis décode le texte UTF-8 et le sépare par des virgules.
- Champ numéro 4, à partir de zéro : produit interne. Champ numéro 5 : version.
- Pour l'affichage, le site supprime certains caractères de contrôle, les `V` et remplace `_` par `.`.

Attention : `p[4]` est utilisé ici comme **borne de fin exclusive**, et non comme la longueur de données utilisée ailleurs. Conserver la réponse brute et vérifier cette particularité par capture avant de figer le décodeur.

#### Observation H — firmware 3.17.03, 13 novembre 2026

Diagnostic utilisateur : `backups/tryhard-read-only-20261113-113047-e7a6c726.json`,
11:30:47 heure de Paris. Intégrité JSON et empreintes des rapports vérifiées.
SHA-256 du contenu :
`07001a7f9ab5007e6414ed6f13c05b787b335ebc62d7d6cf31037a778fcd8fd0`.

Une seule requête a été envoyée : rapport ID `01`, `p[0]=0D`, reste à zéro.
Deux rapports d'entrée de 64 octets ont été enregistrés, chacun avec ID `01` :

| Rapport | `p[0:5]` (hex) | Contenu observé depuis `p[5]` |
| --- | --- | --- |
| Principal | `0D 00 00 00 32` | `W669,34,KB,TY,SXZ66KEYHEARGB,V3.17.03`, puis zéros |
| Complément | `0D 00 00 01 32` | Préfixe `Oct 27 2025,16:53:31`, puis des zéros et d'autres octets préservés bruts |

Le complément arrive environ 1,24 ms après le rapport principal dans ce journal.
L'indicateur `p[3]=01` distingue donc ici un complément d'identification ; il ne
faut pas le comparer au principal comme un doublon contradictoire. La date/heure
évoque une information de compilation, mais **ce sens reste une hypothèse**.
Le champ `p[4]=32` hex (50 décimal) est identique dans les deux rapports. Le
remplissage nul ne permet pas de trancher sa sémantique longueur/borne sur ce seul essai.

La version 0.2.0 du lecteur s'arrêtait à tort sur le second rapport. La version
**0.2.1** conserve et classe ce complément à part, sans l'utiliser pour identifier
le produit ou terminer la requête. Seul l'en-tête complémentaire effectivement
observé (`0D 00 00 01 32`) est accepté. Une variante inconnue ou deux compléments
différents restent bloquants ; deux rapports principaux différents aussi.
Le complément ne peut pas être accepté comme réponse à une autre commande.

Les deux réponses sont conservées sans modification dans
`tests/fixtures/identification_h_3_17_03.json`, avec leur provenance et empreinte.
Les tests rejouent ces octets sur un transport fictif. Ce rejeu ne constitue pas
une nouvelle lecture matérielle. Aucun opcode ni octet de requête autorisée
n'est ajouté ou modifié par cette correction.

Ce premier diagnostic ne contient aucune réponse `01` ni couche. La lecture
complète a ensuite réussi dans le journal de 11:39:49 décrit ci-dessous.

### 3.2 Capacités / état : opcode `01`

Sources : `agreement`, `initInfo`, `heartbeat`, `readHidData`.

- Requête : `p[0]=01`, reste zéro. Même requête pour le heartbeat. S + M.
- Réponse traitée si report ID `01` et `p[0]=01`.
- Les capacités sont extraites de `p[5:23]` ; les offsets ci-dessous sont absolus dans `p`.

| Offset | Test fait par le site | Fonction concernée |
| --- | --- | --- |
| `p[14]` | égal à `01` | PRCS, présenté comme SOCD |
| `p[17]` | bit `01` | Calibration par touches |
| `p[17]` | bit `02` | Couleurs personnalisées |
| `p[17]` | bit `04` | Choix de switches |
| `p[17]` | bit `08` | Réglage de fréquence USB |
| `p[17]` | bit `10` | Zones mortes |
| `p[17]` | bit `20` | Réaction musicale |
| `p[17]` | bit `80` | Bascule NKRO / 6 touches |
| `p[18]` | bit `01` | Haute précision |
| `p[18]` | bit `04` | Mode manette |
| `p[18]` | bit `08` | RS |
| `p[18]` | bit `10` | RKRT |
| `p[18]` | bit `20` | DKS souris |
| `p[18]` | bit `40` | MDS |
| `p[18]` | bit `80` | Précision de course spécifique |
| `p[21]` | égal à `01` | Mode musical actif |
| `p[22]` | bit `01` | Mode 6 touches actif |

Observation H dans la lecture validée de 11:39:49 : les octets de capacités
`p[14],p[17],p[18]` valent `01 0B 00`, identiques au contrôle final.
Le firmware annonce SOCD/PRCS, calibration par touche, couleurs personnalisées et
réglage de fréquence. Les autres indicateurs répertoriés ci-dessus sont faux.
Cela confirme les indicateurs annoncés, pas l'exécution de ces fonctions.
Aucune lecture ou écriture de ces fonctions n'est activée par cette annonce.

### 3.3 Lecture des couches : opcode `18`

Sources : `agreement`, `initKeyValue`, traitement `18` dans `readHidData`.

| Couche | Requête, puis zéros jusqu'à 63 octets |
| --- | --- |
| Défaut | `18 80 00 00 00` |
| Fn | `18 82 00 00 00` |

Une requête provoque une suite de réponses attendues par le code : même opcode et sélecteur, page big endian `p[2:4]`, longueur `p[4]`, données depuis `p[5]`. Chaque enregistrement occupe 4 octets. Le numéro d'emplacement est `14 × page + position_dans_la_page` en décimal. Le site considère la lecture terminée lorsqu'il reçoit la page 9.

Le découpage des réponses est maintenant confirmé H : 528 octets, soit
132 enregistrements sur 10 pages, 9 de 56 octets et une de 24. Les quatre lectures
complètes ont reçu toutes les pages, sans doublon. Ne pas considérer la seule
arrivée de la page 9 comme une preuve de complétude : conserver les contrôles.

#### Sauvegarde H validée — 13 novembre 2026, 11:39:49 (Paris)

Source : `backups/tryhard-read-only-20261113-113949-b0e946b3.json`.
Le contenu JSON, les SHA-256 des rapports et la reconstruction depuis les pages
IN ont été revérifiés localement sans communiquer avec le clavier.

| Élément | Résultat |
| --- | --- |
| Empreinte du contenu JSON | `24cc9accdbbec61f0a468413eb802e954b2746d99aad55d7c876fe22098ecd54` |
| Statut | `verified_layers` |
| Produit / firmware | `SXZ66KEYHEARGB` / `V3.17.03`, stables avant/après |
| Défaut, passages 1 et 2 | `1aab960aadfaa99ad43799ba2791ce304aa1f82e0a9b0388449c9348d4f88dc7` |
| Fn, passages 1 et 2 | `8889eb3cdd3d0ac94711b47ce78b430d8e23a7b31ecc994c56d0c3310c87674a` |
| Fn | 528 octets nuls ; affectations par défaut du firmware selon la validation utilisateur |
| PgUp, indice 81 | `13 E3 E1 16` : Win + Shift + S, confirmé par l'utilisateur sur le site |
| PgDn, indice 103 | `13 E7 2C 00` : RWin + Espace, confirmé par l'utilisateur sur le site |

Le type `13` et la position de ses usages sont donc confirmés H sur ces deux
entrées. La table défaut est cohérente avec l'AZERTY selon la vérification
utilisateur. La couche Fn nulle ne signifie pas que la touche Fn est désactivée.
Les valeurs et emplacements bruts restent la source pour toute comparaison.
Cette sauvegarde ne couvre toujours pas macros, RGB, activation, SOCD, calibration
ou autres profils. Elle ne prouve aucune capacité de restauration globale.

Préserver les emplacements invisibles, les valeurs inconnues, les touches Fn et la molette. Ne pas reconstruire une sauvegarde à partir des seuls remappages affichés dans l'interface.

### 3.4 Autres lectures nécessaires à une sauvegarde

| Fonction source | Requête : octets non nuls ou sélecteurs | Réponse exploitée par le site |
| --- | --- | --- |
| `initFnKeyState` | `p[0]=0E` | `0E`, `p[4]=n`, bitmap depuis `p[5]` ; chaque colonne encode jusqu'à 6 lignes, indice `22×ligne+colonne` |
| `initMacroValue` | `p[0]=19`, `p[1]=80..89` successivement | `19`, sélecteur ≥ `80`, pages de macro ; 10 emplacements interrogés |
| `readLightList` | `p[0]=0A` | `0A`, longueur `p[4]`, liste depuis `p[5]`, 4 octets finaux dont limites vitesse/luminosité |
| `readSideLightList` | `p[0]=02` | `02`, même organisation ; peut être vide |
| `initLightValue` | `p[0]=07`, `p[1]=01` | `07`, données RGB depuis `p[5]` |
| `initSideLightValue` | `p[0]=08`, `p[1]=01` | `08`, données RGB depuis `p[5]` |
| `initCustomNumber` | `p[0]=09`, `p[1]=20` | Branche `09`, état de sélection ; réponse précise à mesurer |
| `initCustomLightValue` | `p[0]=09`, `p[1]=80` ou `81` | `09`, même sélecteur, pages big endian ; triplets RGB ; page terminale 7 dans le site |
| `readMaxTriggerTravel` | `p[0]=21`, `p[4]=18`, `p[5]=04` | `21`, `p[5]=04` : limites, unité et éventuellement table de courses |
| `readTriggerData` | `p[0]=21`, `p[4]=18`, `p[5]=05`, `p[6]=ligne`, `p[7]=colonne` | `21`, `p[5]=05` : mode `p[6]`, course `p[7] + (p[11]<<8)`, RT descente `p[9] + (p[13]<<8)`, RT montée `p[10] + (p[14]<<8)` |
| `readPollRate` | `p[0]=21`, `p[4]=01`, `p[5]=09` | `21`, `p[5]=09`, fréquence dans `p[6]`, valeurs acceptées `01,02,04,08` |
| `initAdvancedKeys` | `p[0]=22`, `p[1]=80` | `22/80`, indice big endian `p[2:4]`, type `p[5]` ; fin à l'indice 39 dans le code |
| `initPrcsPower` | `p[0]=24`, `p[1]=02` | `24/02`, données depuis `p[5]`, actif dans le premier octet, raccourci dans les octets 4 et 5 de ces données |
| `initPrcsData` | `p[0]=24`, `p[1]=01` | `24/01`, 2 pages de 40 octets, 10 règles de 4 octets par page |
| `initSwitchList` | `p[0]=25`, `p[1]=00` | `25/00`, données : nombre sur 2 octets big endian puis identifiants |
| `initKeySwitch` | `p[0]=25`, `p[1]=02` | `25/02`, pages de 58 identifiants au maximum, fin à la page 2 dans le site |
| `readDeadBand` | `p[0]=26`, `p[1]=00` | `26/00`, pages big endian, couples zone haute / basse ; 29 emplacements par page, fin page 4 |
| `initPresetProfileIndex` | `p[0]=21`, `p[5]=11` | `21`, `p[5]=11`, indice dans `p[6]` |
| `getSleepTimer` | Charge utile de 6 octets, `p[0]=14`, `p[1]=02` | `14/02`, veille éclairage `p[8:10]` big endian, veille clavier `p[10:12]` big endian ; logiciel commun, pas validé Tryhard |

Adresses de matrice pour les lectures par touche : `ligne=floor(index/22)`, `colonne=index%22`. Les réponses d'activation sont actuellement associées par ordre d'arrivée dans le site : ce comportement ne doit pas être copié sans vérifier la corrélation et les délais. Une réponse manquante doit invalider la sauvegarde concernée.

## 4. Remappage : exception autorisée pour une table strictement identique

Sources : `setKeyValue`, `setFnKeyValue`. `18/00` observé H pour un lot identique
(section 4.2), puis pour la modification effective de PgDn et sa restauration
(section 4.4). L'écriture Fn `18/02`, d'autres modifications et la persistance
après débranchement restent non testées.

- Défaut : `p[0]=18`, `p[1]=00`.
- Fn : `p[0]=18`, `p[1]=02`.
- `p[2:4]` : page big endian, 0 à 9.
- `p[4]` : 56, sauf dernière page 24.
- `p[5:]` : tranche de la table de 528 octets.
- Les autres octets sont à zéro.
- **Aucun acquittement d'écriture `18/00` ou `18/02` n'est traité explicitement par le site.** Un `sendReport` réussi ne prouve pas la persistance. Dans l'essai actuel, seule la couche défaut sera relue deux fois ; ni Fn ni la persistance après reconnexion ne sont testées.

Un enregistrement simple est `[type, usage_HID, code3, code4]`. Le catalogue fournit par exemple A=`[00,04,00,00]`, B=`[00,05,00,00]`. Une entrée entièrement à zéro peut signifier l'affectation par défaut : son sens ne doit pas être remplacé par une interprétation arbitraire.

| Type observé | Interprétation dans le site | Encodage particulier |
| --- | --- | --- |
| `00` | Touche simple / défaut selon les autres octets | Usage dans le deuxième octet |
| `01` | Fn dans les constructeurs | Conserver sans normalisation |
| `10` | Macro | Usage d'origine, emplacement de macro dans le troisième octet, dernier à zéro |
| `12` | Combinaison avec modificateur(s) | Ordre sérialisé `[12,code3,usage,code4]` |
| `13` | Combinaison de touches, confirmée H sur PgUp/PgDn | Jusqu'à 3 usages dans les trois octets suivants ; zéro final sur PgDn |
| `17` | Fonction avancée | Référence d'index dans le deuxième octet |
| `18`, `19` | Fonctions manette dans le logiciel commun | Prise en charge Tryhard inconnue |

Légendes françaises et codes HID doivent rester séparés : le modèle nomme par exemple l'emplacement 45 « a », avec `code=KeyQ` et usage `14`. L'emplacement 68 est « q », `code=KeyA`, usage `04`. Ne pas déduire un code HID de la lettre imprimée. La molette occupe l'indice 37 et Fn l'indice 120.

Le bouton Appliquer du site appelle `setMacroValue`, `setKeyValue`, `setFnKeyValue` et `setAdvancedKeys`. Le changement de profil logiciel peut aussi écrire l'éclairage, l'activation, le SOCD et d'autres réglages.

### 4.1 Phase 3 — périmètre de l'essai d'écriture identique

L'utilisateur autorise uniquement une réécriture de la table défaut déjà validée.
`write_identical_test.py` utilise un transport dédié, `IdenticalDefaultTransport`.
Le transport de lecture existant refuse toujours toutes les écritures.

Conditions cumulatives, vérifiées avant chaque envoi :

1. JSON de référence au contenu épinglé `24cc9acc…ecd54`, intègre, statut
   `verified_layers`, produit et firmware attendus. Les pages brutes et les deux
   tables défaut sont revérifiées contre les champs décodés.
2. Table de 528 octets au SHA-256 exact `1aab960a…88dc7` et égale octet par octet
   à la table de référence. Aucune autre table n'est encodable par cette exception.
3. Même chemin HID (empreinte), VID/PID et usage que la référence. Produit
   `SXZ66KEYHEARGB` et firmware brut `V3.17.03` identiques.
4. Lecture courante de la couche défaut identique, affichage des dix rapports de
   64 octets, puis saisie utilisateur exacte `OUI`. Pas de `--yes` ou option force.
5. Nouveau contrôle d'identité et de table après la confirmation, avant l'écriture.

Seul le lot ordonné suivant est accepté : ID `01`, `p[0]=18`, `p[1]=00`,
pages BE 0..9, longueur 56 sauf dernière 24, données identiques à la référence,
remplissage nul. Les dix rapports sont immuables et validés intégralement,
y compris les octets réservés. Aucune commande de commit, reset ou sauvegarde
matérielle supplémentaire n'est envoyée.

Le journal local est réservé sans écrasement, puis persisté avant chaque envoi
et après son résultat. Un seul lot est possible sur une instance, y compris
après un échec partiel. Aucun nouvel essai, reset ou restauration automatique.
Après les dix pages, attente de 500 ms puis deux relectures défaut complètes,
comparées octet par octet et par SHA-256 à la référence.

Le lancement 0.3.0 conservait les réponses `18/00` sans exiger un acquittement.
À partir de la phase 4, l'outil identique 0.3.1 est lui aussi durci : le rapport ACK
probable nul observé est exigé après chaque page, sans plusieurs pages en vol.
Un rapport inattendu, manquant ou dupliqué arrête l'essai. Les relectures restent
nécessaires ; l'ACK probable ne prouve pas la persistance après débranchement.

Le nouvel outil ne lit ni n'écrit Fn et n'interroge pas les autres fonctions.
Ses seules lectures USB sont `0D` et `18/80`. Les interdictions de firmware,
bootloader et reset restent absolues. Cet outil identique n'autorise aucune
table modifiée ; l'essai PgDn/restauration est isolé dans l'outil de phase 4.

**Niveau actuel :** essai identique exécuté avec succès par l'utilisateur,
vérifié en section 4.2. Aucun échange matériel lancé par l'assistant. Les tests
automatiques utilisent un faux appareil. Instructions dans `ESSAI-IDENTIQUE.md`.

### 4.2 Résultat H — essai identique du 13 novembre 2026

Source : `backups/tryhard-identical-test-20261113-120347-0d26302f.json`.
Lancement à 12:03:47, confirmation `OUI` à 12:04:59 et fin à 12:05:02, heure
de Paris. L'intégrité du JSON et les empreintes de tous les rapports ont été
revérifiées localement, ainsi que l'égalité des dix trames avec le plan approuvé.

| Contrôle | Résultat vérifié dans le journal |
| --- | --- |
| SHA-256 du contenu JSON | `c1cf947604964372766ac22739b7de019a325a77dfa391ecec8b0b98acb5488c` |
| Statut | `verified_identical` |
| Confirmation | `OUI`, reçue avant les dix pages |
| Sorties HID | 2 requêtes `0D`, 4 requêtes `18/80`, 10 pages `18/00` ; aucune autre commande |
| Pages d'écriture | 0..9 dans l'ordre, exactement le plan affiché ; 10 appels ayant retourné 64 octets |
| Contrôles avant écriture | Identité/firmware et table inchangés avant aperçu et après confirmation |
| Contrôles après écriture | Deux lectures complètes de 10 pages, reconstruites depuis les rapports bruts |
| Comparaison défaut | Les quatre tables lues (avant/après) sont identiques octet par octet à la référence |
| SHA-256 défaut commun | `1aab960aadfaa99ad43799ba2791ce304aa1f82e0a9b0388449c9348d4f88dc7` |

**Réponse d'écriture observée :** après chaque page, un rapport de 64 octets,
ID `01`, charge utile commençant par `18 00 00 00 00`, puis uniquement des zéros.
Les dix réponses sont exactement identiques. Aucun numéro de page, taille de
page ou statut distinct n'est renvoyé dans ce rapport. Le délai constaté entre
l'envoi et son enregistrement est d'environ 9 à 12 ms dans ce journal, incluant
le logiciel hôte ; ce n'est ni une limite garantie ni un délai firmware mesuré.

Ce rapport est documenté comme **acquittement probable, niveau H**. Son sens
précis reste inconnu. Il ne suffit pas à établir qu'une page
est enregistrée en mémoire persistante. Le résultat confirmé est : le lot
**identique** s'est déroulé sans erreur observée, avec deux relectures identiques.
Une table qui serait ignorée donnerait aussi des relectures identiques dans cet
essai : **cet essai identique seul ne prouve pas l'application d'un changement**.
Cette limite a ensuite été levée pour PgDn par le test distinct de la section 4.4.

Fn n'a pas été interrogée ni écrite pendant cet essai. Cela confirme le périmètre
des commandes envoyées, sans constituer une vérification de l'absence d'effets
indirects sur Fn ou les fonctions non lues. Aucune persistance après débranchement,
modification d'une touche ou restauration d'un changement n'a été testée.

Les dix couples OUT/IN et les deux relectures finales sont conservés dans
`tests/fixtures/identical_write_h_3_17_03.json`, avec provenance et empreinte du
journal d'origine. Leur rejeu est effectué uniquement sur un backend fictif.
L'enregistrement de ce résultat seul n'a pas étendu les autorisations. L'essai
de phase 4 décrit ci-dessous a été demandé séparément par l'utilisateur.

#### Règle d'acquittement imposée en phase 4

Format observé : **64 octets au total**, soit report ID `01`, opcode `18`, puis
**62 octets nuls**. La charge utile hors report ID fait bien 63 octets, opcode
compris. Il n'y a pas 63 zéros supplémentaires après l'opcode.

Un seul rapport de page est envoyé à la fois. Le transport attend cet ACK
probable avant d'autoriser la page suivante, puis exige une période de silence.
Il attribue l'ACK à la page en attente par l'ordre d'envoi et journalise
`ack_for_page` et `batch`. Sans numéro ni nonce matériel, cette corrélation reste
une hypothèse séquentielle : un ACK très tardif ne peut pas être distingué
mathématiquement d'un ACK nouveau. Aucun autre configurateur ne doit communiquer.

Pendant l'attente d'un ACK d'écriture, **toute réponse `18` avec un octet non nul
dans `p[1..4]` est un échec potentiel**, conservé intégralement avec
`disposition=potential_write_failure`, puis l'essai s'arrête. Un octet non nul
ailleurs dans le rapport nul attendu est aussi refusé. Cette règle concerne
l'attente d'ACK, pas les réponses normales de lecture `18/80` contenant des données.

Un ACK dupliqué, résiduel avant un envoi, tronqué, inconnu ou absent ne permet
pas de poursuivre le lot. Les états spontanés `01` sont journalisés sans compter
comme ACK. Les délais ont une borne, sans nouvel essai de la page, sans reset,
sans pipeline et sans commande supplémentaire d'acquittement.

### 4.3 Phase 4 — essai fixe PgDn puis restauration

L'index a été revérifié dans `config/keys/SXZ66KEYHEARGB.json` : `code=PageDown`,
`name=PgDn`, `index=103`, usage standard `4E`. La matrice utilise 22 colonnes :
`103=4×22+15`, ligne 4 / colonne 15 à partir de zéro. L'enregistrement occupe les
octets 412..415 de la table de 528 octets.

| Étape | Entrée 103 | SHA-256 de la table complète |
| --- | --- | --- |
| Origine / restauration | `13 E7 2C 00` | `1aab960aadfaa99ad43799ba2791ce304aa1f82e0a9b0388449c9348d4f88dc7` |
| Temporaire PageDown | `00 4E 00 00` | `a675aff670d9e2f172ba6d21f2c00f08dab08cf6ce8f4608aa88714b1b842f8d` |

Une seule entrée et trois octets changent (412, 413, 414) ; seul le contenu de
la page 7 diffère. Les deux tables et les deux lots de dix rapports sont épinglés
dans `protocol/single_key.py`. Les autres tables, index, usages et écritures Fn
sont refusés. La référence JSON et les conditions d'identité/firmware/chemin HID
restent celles de l'essai identique.

`single_key_test.py` affiche la différence et les dix rapports de modification,
puis exige `OUI`. Ce consentement autorise explicitement la modification **et**
la restauration. Après un nouveau contrôle de la table d'origine, le programme :

1. Envoie le lot temporaire, dix pages et dix ACK probables séquentiels.
2. Attend 500 ms et lit deux fois la couche défaut. Chaque lecture doit être
   identique au temporaire attendu, et la liste des entrées différentes de
   l'origine doit être exactement `[103]`.
3. Se met en pause pour le test utilisateur dans un éditeur de texte.
   `OK` enregistre la confirmation physique ; `ANNULER` restaure sans cette
   confirmation. Une saisie invalide maintient la pause sans nouvel envoi.
4. Recontrôle l'identité et la table temporaire après la pause, puis envoie les
   dix pages d'origine, avec dix ACK probables.
5. Attend 500 ms et lit deux fois la couche défaut. Les deux tables doivent
   égaler octet par octet la sauvegarde, avec son SHA-256 d'origine.

La restauration n'exige pas une seconde autorisation : elle est couverte par le
`OUI` initial. Un Ctrl+C ou une fin d'entrée **à la pause physique**, après
application vérifiée et communication saine, déclenche cette restauration
autorisée sans valider le comportement physique. L'outil ne simule aucune touche
et n'ouvre aucun éditeur lui-même.

En revanche, une erreur d'ACK, déconnexion, écriture partielle, différence
inattendue ou interruption pendant un lot arrête les envois : aucune restauration
aveugle n'est tentée sur un état de communication incertain. Le journal indique
`restoration_required=true` dès la première tentative d'application et tant que
l'origine n'est pas doublement vérifiée. Dans ce cas, renvoyer le journal avant
toute nouvelle action ; aucun outil de reprise ou contournement n'est ajouté.

Le journal est créé sans écrasement et persisté avant chaque envoi. Il inclut les
deux plans, les tables lues, la différence, les confirmations, le test physique
déclaré par l'utilisateur, les ACK et chaque erreur éventuelle. Le succès normal
est `verified_changed_and_restored` avec `restoration_required=false`. La
persistance après débranchement n'est pas vérifiée. Aucun échange Fn, reset ou
firmware n'est disponible. Instructions dans `ESSAI-UNE-TOUCHE.md`.

**Niveau actuel :** phase 4 validée par l'essai utilisateur de la section 4.4.
Aucune modification PgDn ni restauration réelle exécutée par l'assistant.

### 4.4 Résultat H — changement de PgDn et restauration, 13 novembre 2026

Journal : `backups/tryhard-single-key-20261113-130217-ae82cf99.json`.
Lancement à 13:02:17, confirmation `OUI` à 13:02:53, confirmation physique `OK`
à 13:03:41 et fin à 13:03:45, heure de Paris. Le journal original est conservé
intact. L'intégrité JSON, chaque empreinte de rapport, les deux lots exacts et
la reconstruction de toutes les lectures ont été revérifiés localement sans
communiquer avec le clavier.

| Contrôle | Résultat H vérifié |
| --- | --- |
| SHA-256 du contenu JSON | `ce4bf1d5ee3cf1747a994ebfd40ac3b513dac552d0687f0f96f952e7e6b10649` |
| Statut final | `verified_changed_and_restored` |
| État du transport | `restored` |
| Restauration requise | `false` |
| Lot temporaire | 10 pages `18/00` conformes, dans l'ordre 0..9, 10 ACK probables |
| Double lecture temporaire | Deux tables au SHA-256 `a675aff670d9e2f172ba6d21f2c00f08dab08cf6ce8f4608aa88714b1b842f8d` |
| Différence réelle | Uniquement l'entrée 103, `13 E7 2C 00` → `00 4E 00 00` ; trois octets différents |
| Test physique | `confirmed_by_user`, saisie `OK` après la pause dans l'éditeur ; déclaration utilisateur, sans surveillance de frappe |
| Lot restauration | 10 pages d'origine conformes, dans l'ordre 0..9, 10 ACK probables |
| Double lecture restaurée | Deux tables au SHA-256 d'origine `1aab960aadfaa99ad43799ba2791ce304aa1f82e0a9b0388449c9348d4f88dc7`, strictement identiques à la sauvegarde |
| Différence finale | Aucune entrée différente de l'origine ; PgDn revenu à `13 E7 2C 00` |
| Sorties HID totales | 3 lectures `0D`, 7 lectures `18/80`, 20 pages `18/00` ; aucune autre commande |

Les sept tables reconstruites depuis les rapports IN sont, dans l'ordre :
origine, origine, temporaire, temporaire, temporaire (contrôle avant restauration),
origine, origine. Les vingt rapports ACK sont tous identiques au format nul H
décrit précédemment ; chacun est enregistré après sa page et avant la suivante.

Ce résultat confirme **l'application effective de cette modification simple
de la couche défaut, puis le retour exact de cette couche à l'origine**, sur
`SXZ66KEYHEARGB`, firmware `V3.17.03`. Le comportement PageDown temporaire est
confirmé manuellement par l'utilisateur. La confirmation physique est distincte
des contrôles automatiques des octets.

Cela n'établit pas la persistance après coupure USB, la restauration d'autres
fonctions ou profils, les écritures Fn, la généralisation à toutes les touches,
ni l'absence d'effets indirects sur les sections non interrogées. L'ACK reste
qualifié de probable, sans numéro de page ni code de statut documenté.

Les trente échanges complets sont conservés avec provenance dans
`tests/fixtures/single_key_h_3_17_03.json`. Ils sont rejoués dans un backend
strictement fictif pour vérifier le parcours et les relectures, sans nouveau
test matériel. Les autorisations restent limitées aux essais fixes déjà validés :
aucun accès Fn, reset, firmware ou commande arbitraire n'est ajouté.

### 4.5 Essai de persistance USB — méthode autorisée

`persistence_test.py` réutilise uniquement le plan fixe PgDn de la section 4.3 :
index 103, `13 E7 2C 00` → `00 4E 00 00`, tables originales et temporaires
épinglées par leurs SHA-256 déjà validés. Aucun nouvel opcode ni format de
commande n'est introduit. Les seuls échanges possibles sont `0D`, `18/80` et
les deux lots exacts `18/00` de dix pages. Fn, reset et firmware restent bloqués.

Après vérification d'identité et de la table d'origine, affichage de la
différence et des dix rapports, `OUI` autorise application puis restauration.
Le lot temporaire attend un ACK probable par page dans l'ordre, puis deux
relectures strictes. L'ancien handle HID est fermé avant la pause USB.

L'utilisateur débranche le clavier, attend au moins dix secondes, le rebranche
au même port et saisit `OK`. Un moniteur en arrière-plan observe uniquement
l'énumération HID toutes les 250 ms, sans ouvrir le clavier. Il journalise les
transitions de présence. Un unique cycle d'absence observée d'au moins dix
secondes et terminé par une présence est exigé pour conclure à la persistance.
Cette observation logicielle a l'incertitude de l'échantillonnage et ne mesure
pas l'alimentation électrique ; attendre environ onze secondes est conseillé.
Cycle non observé, trop court, multiple, erreur d'énumération ou `ANNULER` :
résultat indéterminé, sans empêcher la restauration d'un état reconnu.

Après arrêt du moniteur, une recherche bornée (quinze secondes par défaut,
maximum trente) doit retrouver le même chemin HID et les mêmes métadonnées
USB. Un nouveau handle vérifie l'identité puis deux lectures de la couche
défaut. Elles doivent être identiques et égales à l'une des deux tables fixes :

- table temporaire : modification conservée si le cycle est confirmé ;
  restauration des dix pages d'origine avec dix ACK, puis double relecture
  d'origine et SHA-256 ;
- table d'origine : modification non conservée si le cycle est confirmé ;
  nouvelle vérification d'identité et double relecture d'origine, sans écriture ;
- toute autre table ou identité : arrêt, aucune restauration aveugle.

En l'absence du clavier après le délai, statut
`device_not_found_restore_required`, journal et commande de reprise affichés.
`--restore-only` ouvre un nouveau parcours : identité et double lecture, état
reconnu strictement original ou temporaire, puis confirmation `OUI`. Ce mode
peut uniquement restaurer les dix pages d'origine depuis la table temporaire,
ou vérifier à nouveau l'origine sans écriture. Il **ne peut jamais appliquer**
le plan temporaire. Un état partiel ou inconnu est refusé, sans option de
forçage. Une erreur d'ACK arrête le lot sans réessai automatique.

Le journal JSON distinct est réservé avant tout accès HID, persisté avant
chaque envoi et scellé par SHA-256 comme les journaux précédents. Il conserve
plans, confirmations, énumérations, présence USB, ouvertures/fermetures,
rapports bruts, acquittements probables, tables et différences. `connection_epoch`
distingue les handles ; les transactions et temps restent continus.
`restoration_required` reste vrai après la modification tant que l'origine
n'est pas confirmée. Une interruption à la pause ferme proprement et indique
la restauration seule, au lieu de tenter un envoi sur un handle débranché.

Instructions et statuts détaillés : `ESSAI-PERSISTANCE.md`. Le résultat matériel
utilisateur est décrit en section 4.6. Le succès H de la section 4.4 reste
limité à l'application et la restauration sans débranchement.

### 4.6 Résultat H — modification perdue après cycle USB, 13 novembre 2026

Journal : `backups/tryhard-persistence-20261113-135130-8b7ddcbb.json`, version
d'outil `0.4.1`. Lancement à 13:51:30, confirmation `OUI` à 13:51:54, fin à
13:54:50, heure de Paris. Le journal original reste intact. Son intégrité, les
empreintes de chaque rapport, les trames envoyées, leurs ACK et les tables
reconstruites ont été vérifiés localement, sans communication avec le clavier.

| Contrôle | Résultat H vérifié |
| --- | --- |
| SHA-256 du contenu JSON | `7c28cc5eb6084db4b0f1b6c1593c7e9abcd50673ea005e05c9f1d4ddec964cb3` |
| Produit et firmware | `SXZ66KEYHEARGB`, `V3.17.03`, identiques avant et après le cycle |
| Application temporaire | 10 pages exactes `18/00`, ordre 0..9, 10 ACK probables nuls ; délai enregistré d'environ 9,25 à 10,81 ms après chaque envoi |
| Double lecture avant débranchement | Table temporaire `a675aff670d9e2f172ba6d21f2c00f08dab08cf6ce8f4608aa88714b1b842f8d`, seule l'entrée 103 différente |
| Canal HID | Premier handle fermé à 13:51:58 ; nouveau handle ouvert à 13:54:48, même empreinte du chemin HID |
| Présence USB | Un cycle présent → absent → présent, absence échantillonnée de **39,6288276 s**, sans erreur du moniteur ; saisie utilisateur `OK` |
| Deux lectures après réouverture | Table d'origine, SHA-256 `1aab960aadfaa99ad43799ba2791ce304aa1f82e0a9b0388449c9348d4f88dc7`, aucune entrée différente |
| Vérification finale | Nouvelle identification et deux lectures supplémentaires, toujours identiques à l'origine |
| Écriture de restauration | **Aucune** : `already_original_no_write`, 0 page, 0 ACK de restauration |
| Statut | `not_persisted_original_verified`, `persistence_survived=false`, `restoration_required=false` |
| Périmètre du journal | 120 rapports : 22 OUT (4 lectures `0D`, 8 lectures `18/80`, 10 pages `18/00`) et 98 IN ; aucune autre commande |

Les huit tables reconstruites depuis les rapports IN sont : origine, origine,
temporaire, temporaire, origine, origine, origine, origine. PgDn était donc
`00 4E 00 00` avant le cycle et est revenu à `13 E7 2C 00` après réouverture.

**Conclusion H limitée à cet essai : les dix pages `18/00` seules, avec leurs
ACK et leurs doubles relectures réussies, n'ont pas conservé cette modification
PgDn après le cycle USB observé sur ce clavier et ce firmware.** Les ACK et la
relecture immédiate confirment l'application courante, pas un enregistrement
durable. L'absence USB est observée par énumération, sans mesure électrique.

Ce résultat ne détermine pas le mécanisme interne : table volatile, besoin
d'une validation supplémentaire ou autre sélection au démarrage ne sont pas
distingués par ces seules lectures. Il ne démontre pas une impossibilité de
persistance du firmware ou du site officiel, ni le comportement des autres
touches, profils ou fonctions. Aucune commande de commit ou de sauvegarde
matérielle n'est identifiée et validée ici. Aucune commande supplémentaire
n'est essayée ; les interdictions et les listes blanches restent inchangées.

Pour la future interface, l'envoi `18/00` doit donc être présenté comme une
application à l'état courant, sans promettre sa conservation après coupure USB.
Une sauvegarde JSON locale ne prouve pas une sauvegarde durable dans le clavier.
L'analyse d'un éventuel mécanisme de persistance doit précéder toute promesse
ou ajout de commande correspondante.

**Complément utilisateur :** ses réglages RGB, macros, sensibilité et raccourcis
PgUp/PgDn sont restés conservés pendant plusieurs mois sans utiliser le site.
Il rapporte également que les remappages réalisés par le site persistent.
C'est un témoignage matériel utilisateur, distinct du journal H de cet essai :
il établit la conservation durable observée de ses réglages, sans identifier
la commande ou le mécanisme interne responsable. La perte du seul changement
`18/00` ne doit donc pas être interprétée comme une absence de mémoire permanente.

Les vingt-deux échanges sont conservés avec provenance dans
`tests/fixtures/persistence_h_3_17_03.json` et rejoués sur deux handles fictifs.
Ce rejeu vérifie notamment le retour spontané de la table d'origine et l'absence
d'écriture de restauration. Il ne provoque aucun nouveau cycle matériel.

### 4.7 Recherche de la séquence persistante — capture d'abord

Vérification statique dans l'instantané local du site, sans exécuter son code :

- `analysis/site/wmIndex.decoded.pretty.js`, gestionnaire `btnApplyKey.onclick`
  vers les lignes 2562–2574 : enregistrement local du profil dans `localStorage`,
  puis appels attendus successivement à `setMacroValue`, `setKeyValue`,
  `setFnKeyValue` et `setAdvancedKeys`. Le timer de `0x12c` (300 ms) réactive le
  bouton et rafraîchit les indicateurs de l'interface ; aucun envoi HID séparé
  n'apparaît dans ce callback.
- `analysis/site/agreement.decoded.pretty.js`, `setKeyValue` vers les lignes
  1461–1575 : dix `sendReport(1, payload)` de pages `18/00` pour les 528 octets,
  sans appel de sauvegarde supplémentaire dans cette fonction.
- `setFnKeyValue` construit les pages `18/02`. `setAdvancedKeys`, vers les lignes
  2601–2722, parcourt `0x28` (40) emplacements et envoie `22` avec leur index.

Niveau **S** : ces appels sont confirmés dans le JS archivé. Leurs octets et
délais effectifs lors d'un clic actuel doivent encore être observés. `await
sendReport` attend la promesse navigateur ; ce n'est pas une preuve d'attente
de notre ACK HID probable ni de stockage durable.

Ordre de travail demandé, une hypothèse à la fois, avec retour à l'origine
vérifié pour tout essai modifiant la table :

1. Capture **navigateur DevTools prioritaire**, installée avant « Autoriser
   l'accès », couvrant connexion, sélection de la touche source puis un clic
   « Appliquer » sans modification. Procédure dans `CAPTURE-NAVIGATEUR.md`,
   script `observe_webhid.js`. USBPcap/Wireshark seulement si ce journal est
   insuffisant ; procédure de secours dans `CAPTURE-APPLIQUER.md`.
   Pour cette dernière, le filtre de travail est `usb.bus_id == B &&
   usb.device_address == A`, sans restriction d'opcode, endpoint ou direction.
   L'adresse dynamique doit être obtenue à partir du clavier `2E3C:C365`, pas
   déduite de MI=2 ou du PID.
2. Si la capture ne révèle pas d'autre élément pertinent : futur essai du
   délai, uniquement PgDn par `18/00`, puis 30 secondes sans **aucun** envoi,
   cycle USB, lectures et restauration contrôlée. Cet essai n'est pas encore
   implémenté ; le test précédent envoyait des relectures avant débranchement
   et n'isole donc pas cette hypothèse.
3. Ensuite, après sauvegarde et validation de la lecture Fn actuelle, futur
   essai identique Fn séparé avant toute séquence défaut + Fn identique suivie
   d'un cycle USB. La lecture Fn à zéro de la phase 2 ne dispense pas d'une
   nouvelle vérification. **Aucune écriture Fn ajoutée dans cette étape.**

`analyze_usb_capture.py` et `capture_analysis/` lisent uniquement des fichiers
PCAPNG/PCAP USBPcap locaux. Ils exportent tous les événements de l'adresse
retenue, les rapports HID candidats, les délais et les paquets bruts. Ils
signalent les opcodes hors `19/18/22`, les données non classées et tous les
événements après les dernières pages et après la dernière écriture de ces
familles. Les soumissions OUT et fins IN porteuses de données sont distinguées
des autres événements URB ; aucun doublon n'est supprimé par comparaison du
contenu. L'IRP corrèle uniquement les événements de transfert USB, pas un ACK
HID à la page applicative. Tous les résultats sont des observations de capture,
sans exécution ni réémission possible.

La forme « 64 octets avec report ID 01 » produit un candidat HID : elle ne
prouve pas seule l'usage fournisseur FF1B, d'où conservation de tous les autres
événements du périphérique. Une capture incomplète ou sans descripteurs impose
une vérification manuelle. Un opcode inattendu reste de l'information à
analyser, jamais une autorisation de l'envoyer. Les macros `19`, l'avancé `22`,
les resets et le firmware restent bloqués dans le transport, comme auparavant.
Les macros et l'avancé ne seront pas reproduits avant validation de leurs
lectures/sauvegardes. Le clic officiel, opéré par l'utilisateur, est distinct
de nos outils et peut écrire ces familles même sans changement visible.

Le déroulé utilisateur est maintenant précisé : « Autoriser l'accès » →
sélection WebHID « Gaming Keyboard » → « Connexion » → étape « Mettre à jour »
cochée automatiquement → configuration, Profil Par défaut. Appliquer est grisé
tant qu'une touche source n'est pas sélectionnée. Il faut sélectionner PgDn
dans le dessin sans affecter de remplacement ; aucun bouton ne sera forcé.

Observation statique complémentaire de la connexion : `readDeviceInfo` envoie
`0D` après ouverture ; les appels `initInfo`, `initFnKeyState`, `initMacroValue`,
`initAdvancedKeys`, `initKeyValue`, éclairage et autres lectures se trouvent
dans l'initialisation principale selon capacités. Ce sont des OUT de questions,
pas nécessairement des écritures de configuration. `initPresetProfileIndex`
interroge `21/11`. La capture devra distinguer connexion et clic Appliquer.

Une connexion strictement sans écriture **n'est pas garantie** par ce code :
`initLightView` déclenche un `change` si `isMusicRhythmOn` est vrai ; le handler
de mode construit par `readHidData` appelle alors `setMusicRhythmState("in")`
(`17`) et `setDeviceLight` (pouvant appeler `setLightValue`, `07/00`). Ce sont
des branches S conditionnelles, sans résultat matériel actuel les confirmant.
Le changement de profil peut aussi réappliquer la configuration, d'où son
exclusion du déroulé. Le chemin principal examiné ne contient pas d'appel
explicite aux quatre fonctions d'écriture de mapping du gestionnaire Appliquer.

`startStep.style.width` progresse avec des temporisations dans
`deviceInitialization` ; `checkFirmwareVersion` consulte le catalogue réseau
`config/firmware.json` et met à jour l'interface. Ni la coche « Mettre à jour »
ni cette fonction examinée ne prouvent un flash USB. Aucune commande firmware
n'est identifiée/ajoutée et aucune de ces fonctions du site n'est appelée par
notre observateur.

`observe_webhid.js` observe `HIDDevice.prototype.sendReport`, `sendFeatureReport`
et `inputreport` via un listener indépendant de `oninputreport`, installé lors
des appels du site à `open` ou au premier envoi. Il observe aussi un éventuel
appel du site à `receiveFeatureReport`, sans le provoquer. Le journal local
exporté par `copy(tryhardHidCapture.export())` contient dates UTC, temps monotones,
IDs, hex complets, issue de chaque appel, usages et marqueurs. Les payloads
WebHID sont distingués du report ID ; le résultat brut GET_FEATURE conserve
sa convention propre. Aucun filtrage, nouvel envoi, réessai, reset, flash ou
rejeu n'est fourni. `stop()` retire les hooks de l'observateur sans fermer le
clavier. Les méthodes déléguées sont appelées une seule fois, avec les arguments
du site ; les promesses originales sont retournées.

Cette observation concerne le contexte JS courant et ses délais, pas les URB,
autres contextes ou appels ayant contourné le prototype. L'instrumentation a
un coût et ne garantit pas un timing physique identique. Une promesse d'envoi
réussie n'est ni un ACK HID ni un commit. USBPcap reste le recours si ces limites
empêchent de conclure. Les listes blanches Python sont inchangées.

**État de préparation historique :** douze tests JavaScript sur faux objets
réussis. Le journal navigateur réel est désormais analysé en section 4.8.
Aucune capture USB/URB ni nouvel échange matériel exécuté par l'assistant.

### 4.8 Résultat H WebHID — surcharges écrites et table effective lue

Source utilisateur `<bureau>\logtryhard.txt`, copiée intacte dans
`analysis/captures/logtryhard.txt`. SHA-256 **du fichier brut** :
`fac807acff599b9c77dac4c2ce67f3bc6615f99cccd321e05b56d98101235a65`.
L'audit local scellé est `analysis/captures/logtryhard.analysis.json`.
Capture du 13 novembre 2026, 15:03:52 à 15:07:07, heure de Paris ; 747 événements,
740 rapports, un objet `2E3C:C365 / FF1B:0091`, zéro erreur du logger, zéro
promesse en attente à l'export et hooks intacts. Les modules chargés portent
la même version `1794377186067` que les sources archivées.

**Niveau H : observation du clavier via WebHID**, pas capture des URB Windows.
Les octets et l'ordre sont vérifiés depuis le fichier ; les délais sont ceux
du JavaScript instrumenté. Aucun rejeu matériel n'a été exécuté par l'assistant.

#### Connexion et absence de réponse de profil

Avant Appliquer (`APPLIQUER_CLIC` à la séquence 376), les OUT observés sont des
lectures : identification `0D`, informations/heartbeat `01`, `0E`, `19/80..89`,
`22/80`, `24/01..02`, `18/80`, `18/82`, listes/états lumineux `0A`, `02`,
`07/01`, `08/01`, `09/20`, `09/80..81`, et lectures de la famille `21`.
Aucune écriture de configuration n'est observée dans cette connexion précise ;
la branche musicale S décrite en section 4.7 n'y est pas observée.

`21/11` est demandé à la séquence 306 et ne reçoit aucune réponse `21/11`
dans le journal, jusqu'à l'arrêt de capture. Ce silence ne suffit pas à
conclure à l'absence de profils embarqués. Le nouveau test n'envoie pas cette
requête, ni aucune autre commande de la famille `21`.

#### Lecture avant le clic et surcharges écrites dans cette capture

| Données | Octets / résultat vérifié |
| --- | --- |
| Lecture `18/80` avant Appliquer | 528 octets, 132 entrées, **66 entrées non nulles**, SHA-256 `1aab960aadfaa99ad43799ba2791ce304aa1f82e0a9b0388449c9348d4f88dc7` ; identique à la sauvegarde antérieure |
| Écriture site `18/00` | 528 octets, **3 entrées non nulles**, SHA-256 `966267c598d0b809a09a31499e1e27800d550a640d92a20642d0f65ca786be30` |
| Surcharge 81 | `13 E3 E1 16` : PgUp, Win+Shift+S |
| Surcharge 103 | `13 E7 2C 00` : PgDn, RWin+Espace |
| Surcharge 120 | `01 00 00 00` : emplacement Fn, déjà décrit dans les tables |
| Autres surcharges | `00 00 00 00` : affectation laissée au défaut firmware, pas nécessaire d'écrire toutes les touches natives |
| Lecture Fn `18/82` et écriture Fn `18/02` | 528 zéros, SHA-256 `8889eb3cdd3d0ac94711b47ce78b430d8e23a7b31ecc994c56d0c3310c87674a` |

Il faut distinguer la **forme dense lue avant Appliquer**, avec des affectations
natives explicites, et la **table de surcharges écrite** par le site. La lecture
après Appliquer (section 4.10) renvoie elle-même cette table creuse : appeler
toute réponse `18/80` « table effective développée » était une interprétation
trop forte. Les anciens essais ont écrit la forme dense ; leurs résultats
restent valides, mais ils ne reproduisaient pas les données du clic officiel.
Les zéros peuvent représenter des défauts implicites ou des emplacements
inutilisés, selon le contexte ; comparer les octets bruts effectivement relus.

La suppression de la surcharge 103 par quatre zéros doit rendre PgDn au
firmware. L'hypothèse initiale de lire ensuite `00 4E 00 00` dans une table
développée (`a675aff6…42f8d`) est abandonnée pour le contrôle brut : la nouvelle
lecture attendue est la table de surcharges modifiée, index 103 nul, SHA-256
`1f48fbc3392472fa1f3013165fbc19f02c3a26684f5d37e2fb8634b6e1e0987d`.
Le comportement physique reste distinct de la représentation brute.

#### Macros et avancé vides — formats H limités à ces données

| Fonction | Requête / écriture, payload hors report ID | Réponse capturée |
| --- | --- | --- |
| Lecture macro i=0..9 | `19`, `p[1]=80+i`, reste nul | 5 pages, `p[1]=80+i`, page BE `p[2:4]`, longueur `p[4]=3A` pour 0..3 puis `18` pour 4, données `p[5:]` |
| Écriture macro i | `19`, `p[1]=i`, page BE, mêmes longueurs 58/24, corps nul | ACK probable `01 19` puis 62 zéros ; aucun numéro de macro/page |
| Lecture avancée | `22 80`, reste nul | 40 rapports : `p[1]=80`, emplacement BE dans `p[2:4]`, **`p[4]=28` (40 octets)** de données nulles |
| Écriture avancée | `22`, `p[1]=emplacement 0..27`, `p[2..3]=0`, **`p[4]=32` (50 octets)**, données nulles | ACK probable `01 22` puis 62 zéros ; aucun numéro d'emplacement |

Les dix blocs de macros lus et écrits comportent chacun **256 octets nuls**,
SHA-256 `5341e6b2646979a70e57653007a1f310169421ec9bdd9f1a5648f75ade005af1`.
Les 40 enregistrements avancés lus font 1600 octets nuls au total, SHA-256
`e61f41d57db208c5f92a35c4ce7198570924a3fc87eeba83441fceee5d6a2865`.
Les longueurs avancées de lecture et d'écriture sont **différentes** : conserver
ces formats observés, sans supposer un encodeur symétrique. Aucune validation
de décodage/encodage d'une macro ou fonction avancée **non vide** n'est acquise.

#### Appliquer : ordre, délais, heartbeat et réponses finales

La plage de séquences **377 à 596** contient 111 OUT de 64 octets (report ID
`01` inclus) : **110 sorties de configuration et un heartbeat**. Ordre de
configuration : 50 pages `19` (10 emplacements × 5 pages), 10 pages `18/00`,
10 pages `18/02`, 40 emplacements `22` (0 à `27` hexadécimal). Le heartbeat `01`
de séquence **390** s'intercale dans les macros et ne doit pas être oublié si
l'on affirme rejouer tous les OUT de cette plage.

Premier OUT à `t_ms=120592`, dernier OUT `22/27` de séquence 596 à
`t_ms=120800.1` : **208,1 ms**. Les deux premiers OUT macros (377 et 378)
précèdent le premier ACK `19` (379) : le site n'attend pas un ACK HID avant
chaque page. Les promesses `sendReport` réussies restent distinctes des ACK.

Les ACK probables nuls totalisent 50 pour `19`, 20 pour `18`, 40 pour `22`.
**Les deux derniers ACK `22` arrivent aux séquences 597 et 598**, après le
dernier OUT : « rien après 22/27 » s'applique aux nouvelles commandes de
configuration, pas aux réponses entrantes. Aucun autre opcode de commande
n'est observé pendant le lot ; le seul OUT hors `19/18/22` est le heartbeat.

Après le dernier OUT, la capture contient ces deux ACK puis **74 heartbeats
OUT `01` et leurs 74 IN `01`**, à environ une seconde d'intervalle, jusqu'à
l'arrêt environ **74,62 s** plus tard. Aucune commande séparée de sauvegarde
n'est observée dans ce contexte navigateur. Cela n'exclut pas un déclenchement
interne lié au contenu, à la fin de séquence ou au temps ; la persistance du
rejeu complet n'est pas encore testée.

### 4.9 Rejeu capturé autorisé — suppression d'une surcharge PgDn puis origine

`site_apply_persistence_test.py`, `site_replay_transport.py` et
`protocol/site_capture.py` ajoutent une exception **séparée**, autorisée
explicitement par l'utilisateur après l'analyse de cette capture. Elle ne
modifie pas `ReadOnlyTransport`, les anciens outils ni leurs listes blanches.

Deux seuls lots sont permis : tous les OUT originaux 377–596, ou le même lot
avec la seule entrée 103 de surcharges remplacée par zéro. **Une seule trame
change**, position zéro-basée 58, séquence source **492**, page défaut 7,
offset wire 26 ; seuls les octets 26..28 diffèrent (le quatrième est déjà nul).
La restauration est toujours le lot d'origine complet, même si la modification
n'a pas persisté après le cycle.

| Empreinte SHA-256 | Valeur |
| --- | --- |
| 111 rapports d'origine concaténés | `8ba5f7dfca849bedc7fe15b27512eabc35e9b205c4f2bac2b790a03298e3d5f2` |
| 111 rapports modifiés concaténés | `aae96899a5cb2ceef0b1947b796fcaa15bb85cae18e14e8bb8ae763bf4948e72` |
| Surcharges défaut modifiées | `1f48fbc3392472fa1f3013165fbc19f02c3a26684f5d37e2fb8634b6e1e0987d` |

L'outil version 0.5.1 exige la capture brute épinglée, la nouvelle sauvegarde
de lecture de 16:12:22 (section 4.10), le même produit/firmware et le même chemin USB. Il affiche les deux
lots complets avec séquences et timings, puis exige **`OUI`** couvrant application
et restauration. `--dry-run` ne charge pas HID, n'énumère et n'ouvre rien.

Avant l'aperçu puis après confirmation, lectures/sauvegardes **courantes** :
identité, capacités identiques à la capture, deux lectures brutes défaut d'origine creuse,
deux Fn nulles, dix macros nulles et quarante enregistrements avancés nuls.
Les requêtes sont les octets exacts des séquences de connexion 5, 8, 118, 129,
72 et 12/18/24/30/36/42/48/54/60/66. Les corps optionnels non nuls ou réponses
différentes des formats vides capturés sont refusés avant tout rejeu. Le fait
que la capture soit vide ne remplace pas ce contrôle courant. Aucune requête
`21`, `24`, `26`, firmware, calibration ou autre famille n'est ajoutée.

Le lot utilise l'ordre et les décalages relatifs capturés, sans attendre un ACK
entre les pages. Lectures IN non bloquantes pendant l'envoi, puis attente bornée
des 110 ACK et du silence de fin. ACK comptés par famille, sans appariement
inventé aux pages ; octet non nul dans un ACK, excédent, réponse inattendue,
envoi incomplet ou délai dépassé : arrêt sans réessai. Les timings Windows
réels et les écarts aux décalages visés sont journalisés ; aucun timing USB
strictement identique à la capture JavaScript n'est promis.

Le binding Python `hidapi 0.15.0` appelle `hid_read` pour `read(..., 0)` : le
transport active donc explicitement `set_nonblocking(1)` avant la rafale.
Ce réglage local du handle n'envoie pas de rapport ; les lectures bornées de
contrôle utilisent le chemin `hid_read_timeout` avec un délai positif.
Référence : [source de la version installée](https://raw.githubusercontent.com/trezor/cython-hidapi/0.15.0/hid.pyx).

Après la fin du lot et ses réponses, le handle est fermé et l'utilisateur
effectue un cycle USB observé d'au moins dix secondes, puis saisit `OK`.
**Aucun OUT supplémentaire après le dernier `22` et avant le débranchement** :
ni relecture ni heartbeat périodique ajouté. L'énumération de présence USB
n'ouvre pas de canal et n'envoie pas de rapport. Nouveau handle au retour,
identité/capacités, doubles lectures et sections vides vérifiées ; la table
brute doit être l'origine creuse ou la même table avec l'entrée 103 nulle. Autre état :
arrêt, pas de restauration aveugle.

Le lot original est ensuite rejoué exactement avec ses 111 OUT et 110 ACK,
puis la table brute d'origine doit être lue deux fois, au SHA-256
`966267c598d0b809a09a31499e1e27800d550a640d92a20642d0f65ca786be30`.
Fn/macros/avancé sont aussi revérifiés vides. Aucun second cycle USB n'est ajouté
pour prétendre prouver la restauration durable. Si l'appareil est absent ou
la communication échoue, `--restore-only` permet un nouveau parcours contrôlé
et confirmé pour le seul lot original, depuis un état connu. Un état partiel
ou inconnu reste refusé. Le mode restauration des anciens outils est inadapté
à ce format et ne doit pas être utilisé pour cet essai.

Journal JSON réservé sans écrasement, sources et empreintes, plans complets,
lectures brutes et décodées, ACK, timings et cycle USB. Pour ne pas ajouter un
`fsync` entre les trames de la rafale, le plan complet et l'intention sont
persistés **avant** son premier envoi ; les événements sont persistés à la fin
ou sur exception. Un arrêt brutal du processus peut laisser des compteurs
indéterminés ; `restoration_required=true` est déjà durable avant ce risque.
Ce drapeau n'est levé qu'après contrôle final complet de l'origine.

Instructions : `ESSAI-SEQUENCE-SITE.md`. **Préparation et tests fictifs seulement
à ce stade ; aucun résultat H de persistance de ce rejeu.** Les essais ultérieurs
de réduction de séquence restent distincts et ne sont pas déclenchés ici.

### 4.10 Arrêt avant écriture, différence expliquée, nouvelle référence H

Le lancement utilisateur `tryhard-site-apply-20261113-160406-60868f9a.json`
est intègre (SHA-256 de contenu
`a5cf17b2a40077ae268e717d488b231e7cf107cc05da45c3b7fa8bafb720d049`).
Il a envoyé uniquement `0D`, `01`, deux `18/80` et deux `18/82` : aucun lot
d'écriture, aucune confirmation OUI. Les deux lectures défaut valent
`966267c598d0b809a09a31499e1e27800d550a640d92a20642d0f65ca786be30` et sont
**identiques octet pour octet au `18/00` du clic officiel capturé**.

Par rapport aux 66 entrées non nulles de l'ancienne référence `1aab960a…`,
**63 entrées natives explicites sont devenues quatre zéros** : index zéro-basés
22–34, 36, 44–56, 58–59, 66, 68–78, 80, 88, 90–100, 102, 110–112, 116, 119,
123–125. Les entrées non nulles 81=`13 E3 E1 16`, 103=`13 E7 2C 00` et
120=`01 00 00 00` sont inchangées ; aucune autre différence.
Le tableau exhaustif avant/après, montré à l'utilisateur avant modification
de l'état requis, est `analysis/captures/difference-apres-appliquer.md`.
La différence concorde entièrement avec l'écriture de surcharges du site.

Cela établit que `18/80` peut renvoyer la table **creuse stockée** après écriture,
sans développer les valeurs du firmware. Les anciennes tables denses ne
doivent donc pas être imposées comme format permanent de réponse. Cette
correction porte sur une représentation précisément observée, pas sur une
acceptation d'état inconnu. L'empreinte `1aab960a…` et sa sauvegarde historique
restent intactes et utiles à la comparaison.

Après demande explicite de sauvegarde en lecture seule et signalement par
l'utilisateur du rebranchement/site fermé, l'assistant a lancé `read_only.py`.
Première tentative isolée sans interface : aucun appareil ouvert. L'énumération
suivante a retrouvé l'interface ; la lecture autorisée a ensuite réussi à
16:12:22, après accès HID hors isolement d'exécution. Aucune écriture de
configuration, reset ou firmware n'a été effectuée.

Nouvelle référence : `backups/tryhard-read-only-20261113-161222-45c9ff33.json`.
Statut **`verified_layers`**, deux lectures défaut creuses identiques et deux
lectures Fn nulles, produit/firmware et capacités contrôlés avant/après.
SHA-256 du contenu JSON :
`14dcf9fc034692cb598dcd97a18a0174a0d7b40be278af4fcfc4162e3a41b69f`.
Chaque rapport et réassemblage sont vérifiés par `site_reference.py` ; seule
cette nouvelle sauvegarde précise est acceptée dans le nouveau parcours.
Sa copie de test est `tests/fixtures/verified_layers_after_site_h_3_17_03.json`.

État requis et restauration brute : `966267c5…86be30` (3 entrées non nulles).
État modifié attendu : `1f48fbc3…987d` (2 entrées non nulles, uniquement 81/120).
Le code n'accepte **que** ces deux tables exactes, selon l'étape ; une table
inconnue reste bloquée. Les 111 OUT d'application/restauration, leur seule
différence source 492 et leurs timings n'ont pas changé. Le contrôle final
ne doit plus exiger `1aab960a…` après un rejeu creux : il doit retrouver les
octets exacts de la nouvelle référence. Le résultat de la relance est consigné
séparément en section 4.11.

### 4.11 Rejeu complet : persistance observée et origine restaurée H

La relance interactive demandée, avec la référence de 16:12:22, s'est terminée
le 13 novembre 2026 à 16:25:42 heure locale. Journal :
`backups/tryhard-site-apply-relaunch-20261113-reference966.json` ; SHA-256 du
contenu JSON canonique :
`4cb50f53372fb2c794064ba4d063ec8f0d6ea4dfe097787d0cba7bce4d9fd395`.
Il enregistre `confirmation_oui=true`, puis un cycle physique confirmé `OK`.
Résultat : **`persisted_and_restored`**, `persistence_survived=true`,
`restoration_required=false`.

Un audit hors matériel vérifie l'intégrité du document et de ses 1 194 rapports,
les 222 OUT de lot contre les deux plans épinglés, tous les autres OUT contre
les seules lectures capturées autorisées, ainsi que les formes et nombres
d'ACK. Il réassemble les 20 lectures de couches depuis leurs rapports bruts
et contrôle les 55 lectures capturées de macros/avancé vides. Résumé scellé :
`analysis/captures/site-relaunch-reference966.audit.json`.

| Étape | Observation H |
| --- | --- |
| Avant application | Table brute creuse d'origine `966267c5…86be30`, deux lectures identiques ; Fn nulle, dix macros et avancé vides |
| Application après OUI | 111 OUT exacts, dont heartbeat capturé ; 50 ACK `19`, 20 ACK `18`, 40 ACK `22`, tous `01 opcode` suivis de 62 zéros |
| Timings application | Dernier OUT à 208,354 ms, retard maximal sur le calendrier capturé 1,215 ms ; aucune relecture ni heartbeat ajouté avant reconnexion |
| Cycle USB | Présence, absence, présence observées par énumération ; absence échantillonnée 15,245976 s ; nouveau canal ouvert |
| Après reconnexion | Deux lectures brutes défaut identiques à `1f48fbc3392472fa1f3013165fbc19f02c3a26684f5d37e2fb8634b6e1e0987d` ; seule l'entrée 103 passe de `13 E7 2C 00` à `00 00 00 00` ; Fn/macros/avancé toujours vides |
| Restauration | 111 OUT exacts du lot original, mêmes 110 ACK ; dernier OUT à 208,427 ms, retard maximal 0,544 ms |
| Contrôle final | Deux lectures défaut égales à la référence `966267c598d0b809a09a31499e1e27800d550a640d92a20642d0f65ca786be30` ; entrée 103 restaurée ; Fn/macros/avancé toujours vides |

La séquence complète capturée permet donc la persistance de cette modification
sur SXZ66KEYHEARGB / V3.17.03. Ce résultat ne désigne pas la commande ou la fin
de séquence qui déclenche l'enregistrement : surcharge seule, ajout de Fn et
autres réductions restent des essais distincts, non exécutés ici. Il ne faut
pas déduire qu'une écriture de table dense ne persiste jamais : le format,
la séquence et la cadence ont changé ensemble par rapport à l'ancien essai.

Limites : l'énumération échantillonnée ne mesure pas électriquement la coupure
d'alimentation ; le comportement physique de PgDn n'est pas confirmé par cet
outil ; la restauration a été relue deux fois mais n'a pas subi un second cycle
USB dans cet essai. Aucun nouveau test matériel n'est lancé automatiquement.

### 4.12 Phase 5 : Clavier Boréal, remappage graphique hors ligne

**Décision utilisateur après validation de persistance :** Appliquer utilisera
toujours la séquence complète de configuration `19 × 50`, `18/00 × 10`,
`18/02 × 10`, `22 × 40`, puis contrôle de 110 ACK. Pas de recherche de séquence
minimale. Le heartbeat `01` intercalé dans la capture n'est pas une écriture de
configuration et n'est pas ajouté à la rafale GUI. La cadence conserve les
horodatages correspondants de la capture (dernier OUT prévu vers 208,1 ms).

La GUI **Clavier Boréal 0.6.0** est un configurateur hors ligne **non officiel**.
Elle est distincte de `site_apply_persistence_test.py`, dont les plans épinglés
et références restent inchangés. Le nouveau transport est
`offline_app/transport.py`, le codec pur `protocol/remap.py`, l'orchestration
`offline_app/service.py`. Le titre et À propos affichent la mention non officielle.

Lectures autorisées : `0D`, `01`, `18/80`, `18/82`, `19/80..89`, `22/80`, avec
report ID 1 et tous les autres octets de requête à zéro. Les lectures
macros/avancé sont bloquées dans le transport avant confirmation du produit
SXZ66KEYHEARGB, du firmware `V3.17.03` et des capacités `01 0B 00`. Chaque
connexion lit **deux fois les quatre sections**, recontrôle identité/capacités
et sauvegarde automatiquement un instantané complet scellé avec rapports bruts.
La page complémentaire 1 de `0D` est conservée pour afficher la date de build.
`21/11` n'est jamais utilisé ; les cinq profils sont exclusivement locaux.

Format de sortie :

| Famille | Encodage (offsets `p` sans report ID) | Données conservées |
| --- | --- | --- |
| `19` | `p[1]=slot 0..9`, page BE `p[2:4]`, longueur `p[4]`, corps `p[5:]` | 256 octets par macro, pages 58/58/58/58/24 ; pas de décodage/reconstruction des actions |
| `18/00`, `18/02` | sélecteur `p[1]=00/02`, page BE `p[2:4]`, longueur `p[4]`, corps `p[5:]` | 528 octets par couche, pages 56 × 9 puis 24 ; `00000000` signifie défaut firmware, sans expansion des défauts |
| `22` | `p[1]=slot 0..39`, `p[2:4]=0000`, `p[4]=32` hex | Les 40 octets lus sont recopiés à `p[5:45]`, puis dix zéros ; remplissage final du rapport nul |

L'emplacement avancé a un corps lu de 40 octets (`p[4]=28` hex) et un corps
écrit déclaré de 50 octets. La reprise des 40 octets suivis de dix zéros conserve
les champs utilisés dans les branches de lecture/écriture du JavaScript
(`agreement.decoded.pretty.js`, vers 1050–1127 et 2697–2720). Ce passage de
format, avec données non nulles, reste de niveau **S/M**, testé par simulation ;
le niveau **H** ne couvre actuellement que les emplacements avancés vides.
Les macros non nulles sont également conservées et testées en simulation,
sans affirmation de nouvelle validation H. Aucun éditeur macro/avancé activé.

Appliquer ne peut modifier que les entrées physiques des couches, connues et
éditables, vers une affectation simple ou quatre zéros. Les types inconnus
restent opaques et verrouillés ; les combinaisons `13` sont affichées lisiblement
et peuvent être remplacées par une affectation simple. Fn structurelle `01`
est verrouillée. Les 132 entrées complètes sont préservées, y compris celles
absentes du dessin du clavier. Les macros et l'avancé du plan Appliquer doivent
être identiques octet pour octet à la lecture courante.

Avant l'envoi, le diff et les 110 rapports sont présentés ; l'utilisateur doit
taper exactement `OUI`. Une nouvelle lecture complète doit correspondre à
l'état du diff. Une sauvegarde immédiate et l'intention de restauration sont
persistées avant toute écriture. Au point d'envoi, chaque trame est comparée
au rapport attendu du plan approuvé, à son index : aucun opcode libre, reset,
bootloader ou firmware n'est accepté. Les ACK sont les rapports `01 opcode`
suivis de 62 zéros, comptés 50/20/40 par famille, sans attribution de page.
Deux lectures complètes après envoi doivent égaler exactement le plan pour les
deux couches, les dix macros et les quarante emplacements avancés.

Une restauration est toujours un nouveau parcours explicite : fichier complet
scellé compatible produit/firmware, lecture courante, diff des couches et des
éventuelles différences macros/avancé, confirmation `OUI`, sauvegarde courante,
110 OUT, 110 ACK, double lecture intégrale. Elle ne repart jamais automatiquement
après une erreur ou une déconnexion. Un ancien JSON CLI limité aux couches est
refusé comme restauration complète GUI, car les autres sections n'y figurent pas.

Validation logicielle : **171 tests Python réussis**, dont 18 nouveaux tests de
codec/service et 6 tests d'interaction Qt. Le codec reproduit exactement les
110 rapports de configuration de la capture d'origine et de la variante PgDn ;
les tests couvrent données opaques non nulles, Fn, état obsolète, erreurs ACK,
relecture incohérente, reprise, intégrité des profils et retour des tâches sur
le thread GUI. **Aucun essai d'écriture de cette nouvelle GUI n'a été exécuté
sur le clavier pendant son développement.** Les observations H antérieures ne
sont pas présentées comme un test matériel de cette interface.

Le build utilise uniquement PySide6 Essentials, hidapi et PyInstaller, sans
moteur Web. QtNetwork et le greffon réseau tactile TUIO sont exclus ; le runtime
interdit les sockets Python et DNS par hook d'audit. Un autotest de l'EXE et un
audit de son archive vérifient le fonctionnement sans backend HID et l'absence
des composants réseau Qt, captures, sauvegardes et logos personnels embarqués.
Les résultats du build et des autotests sont conservés dans `tests/` ; les
instructions utilisateur figurent dans `INTERFACE.md`.

## 5. Autres écritures repérées — catalogue bloqué

Ces familles restent bloquées en général. Les exceptions sont le rejeu épinglé
de la section 4.9 et le plan complet contrôlé de remappage/restauration de la
section 4.12 ; aucune API d'envoi d'opcode libre n'est ajoutée.
Les réponses du tableau décrivent les branches
du JavaScript ; les ACK H du lot capturé sont précisés en section 4.8.

| Fonction / famille | Encodage repéré | Réponse / incertitude |
| --- | --- | --- |
| `setMacroValue` | `19`, emplacement `p[1]=0..9`, page BE `p[2:4]`, longueur `p[4]`, données `p[5:]` ; stockage 256 octets par macro, pages de 58 puis 24 | Le site attend une réponse `19` avec sélecteur < `80` ; validation de page et statut insuffisante |
| `setLightValue` | `07` principal / `08` latéral ; `p[1..3]=0`, `p[4]=0E`, données ci-dessous | Branche `07` / `08` décodée ; ACK/persistance à mesurer |
| `setCustomLight` | `09`, banque `p[1]=0/1`, pages BE, longueur ; table de 396 octets de RGB, découpée en blocs de 54 | Branche `09` ; aucun ACK de page exploité |
| `setMusicRhythmState` | `17`, `p[4]=02`, `p[5]=p[6]=01` pour activer, `00` pour désactiver | Aucun ACK spécifique repéré |
| `setPerformanceValue` | `14`, `p[4]=01`, `p[12..15]` = bits 0 à 3 de la valeur « other », `p[18]` = mode 6 touches | Branche `14` ; sémantique des options à confirmer |
| `setGamePadMode` | `14`, `p[1]=03`, `p[4]=01`, `p[5]=mode` | Aucun ACK spécifique exploité ; hors première implémentation |
| `setSleepTimer` | `14`, `p[1]=01`, délais éclairage et clavier en BE dans `p[8:10]` / `p[10:12]` | Relecture `getSleepTimer` faite après l'écriture dans l'interface |
| `setAnyTriggerValue` | `21`, `p[4]=18`, `p[5]=mode`, bitmap de 22 octets dans `p[6:28]`, paramètres dans `p[28:36]` | Aucun ACK spécifique exploité ; voir particularité ci-dessous |
| `setAllTriggerValue` | Regroupe les touches ayant les mêmes paramètres puis appelle `setAnyTriggerValue` | Pas un nouvel opcode |
| `openTriggerTest` | `21`, `p[4]=18`, `p[5]=02`, bitmap de 22 octets depuis `p[6]` | Flux `21` / sous-commande `01`, mesure dans `p[8:10]` little endian |
| `closeTriggerTest` | `21`, `p[4]=18`, `p[5]=03` | Pas d'ACK dédié ; modifie un état de mesure |
| `reviseKey` | `21`, `p[4]=18`, `p[5]=07`, ligne `p[6]`, colonne `p[7]` | Réponses de calibration `21` / `08` ou `0F` dans le code ; lien exact à capturer |
| `reviseKeys` | `21`, `p[4]=18`, `p[5]=sous_commande`, `p[6]=action` | Sous-commandes de calibration `08` / `0F` employées par l'interface ; effets à mesurer |
| `setPollRate` | `21`, `p[5]=09`, `p[6]=01`, `p[7]=01/02/04/08` | Le site annonce un redémarrage / une déconnexion ; exclu du premier essai |
| `setProfileIndex` | `21`, `p[5]=12`, `p[6]=indice` | Pas d'ACK `12` exploité ; changement d'état du clavier, jamais pour « lire » silencieusement d'autres profils |
| `setAdvancedKeys` | `22`, `p[1]=index`, `p[4]=32`, type `p[5]`, données depuis `p[6]` ; boucle de 40 emplacements | Aucun ACK d'écriture dédié exploité ; formats dépendant du type |
| `setPrcsPower` | `24`, `p[1]=03`, `p[4]=01`, `p[5]=0/1` | Aucun ACK spécifique exploité |
| `setPrcsData` | `24`, `p[1]=00`, page BE 0/1, `p[4]=28`, 10 règles par page | Chaque règle écrite : `[01,mode,usage1,usage2]` ; entrée inutilisée à zéro ; aucun ACK spécifique |
| `setKeySwitch` | `25`, `p[1]=01`, pages BE, longueur, table de 132 identifiants, blocs de 58 | Pas d'ACK dédié exploité |
| `setDeadBand` | `26`, `p[1]=01`, pages BE, longueur, couples `[haut,bas]`, 132 emplacements, blocs de 58 | Pas d'ACK dédié exploité ; relecture nécessaire |

RGB : données écrites depuis `p[5]` dans cet ordre : mode, luminosité, vitesse, RGB premier plan, RGB arrière-plan, direction, multicolore, alimentation. Ces 12 octets sont suivis de deux zéros dans la longueur déclarée 14. Le sens du champ alimentation dans l'interface est `0=allumé`, `1=éteint`.

Activation groupée : pour l'indice `i`, le bitmap utilise l'octet `p[6+i%22]`, bit `floor(i/22)`. Le code copie 31 octets à partir de `p[5]` alors que `p[4]=24`. Il duplique aussi les octets de course dans deux champs. **Ne pas corriger ces particularités en supposant un format standard.** Il faut comparer avec des captures et la réponse de relecture.

Macros : en-tête de 8 octets ; identifiant logique et indicateur de réutilisation dans l'octet 0, mode dans 1, taille des événements dans 3, répétitions BE dans 4/5 ; événements de 4 octets `[usage, (état<<4)|type, délai_hi, délai_lo]`. Le délai écrit est pris sur l'événement suivant, dernier délai nul. Limites, troncature et formats de lecture alternatifs restent à vérifier. Ne pas annoncer une restauration complète des macros avant une validation aller-retour.

Avancé : le logiciel commun encode DKS=`1`, MT=`2`, TGL=`3`, RS=`4`, RKRT=`5`, MDS=`6`. Les constructeurs et décodeurs complets sont conservés dans `agreement.decoded.pretty.js`, fonctions `setAdvancedKeys` et `readHidData`. Le format détaillé de chaque variante reste à documenter avant son activation dans l'application.

SOCD : jusqu'à 20 règles sont prévues par le site. Les 4 modes affichés décrivent priorité à la dernière touche, priorité à la première touche de la paire, priorité à la seconde, et interruption sans activation de la dernière. Leur comportement effectif n'a pas été testé sur ce firmware.

## 6. Profils : distinction indispensable

Le site construit cinq profils logiciels (défaut, 1, 2, 3, 4) et les conserve dans `localStorage`, sous une clé liée au produit. Cliquer un profil peut réappliquer sa configuration au clavier.

Il existe aussi `21/11` pour interroger l'indice embarqué et `21/12` pour le changer. Lorsqu'une réponse `21/11` fournit un indice, le site utilise un autre chemin de gestion et peut masquer le profil par défaut. La quantité réelle de profils embarqués, leur indexation et leur persistance sur le Tryhard ne sont pas encore établies.

L'application peut toujours fournir cinq profils **locaux** dans un JSON. Elle ne doit pas les présenter comme cinq mémoires matérielles confirmées. La lecture de profils inactifs par changement d'indice serait une modification d'état et nécessiterait une validation.

## 7. Sauvegarde et restauration prévues

La sauvegarde validée des deux couches du profil actif est conservée dans le
JSON de 11:39:49 décrit en section 3.3. Les autres sections ne sont pas sauvegardées.

Avant toute écriture future :

1. Identifier l'interface, le produit, le firmware et les capacités ; conserver les rapports bruts.
2. Lire deux fois l'état courant et vérifier la cohérence. Exiger toutes les pages des couches, y compris les emplacements non affichés.
3. Lire les sections optionnelles uniquement si supportées et documentées. Marquer explicitement les sections inconnues, non prises en charge ou incomplètes.
4. Enregistrer une sauvegarde originale distincte des préférences éditables : identité, version du schéma, date, périmètre actif, rapports bruts hexadécimaux, données décodées et empreintes SHA-256. Vérifier la relecture du fichier et ne jamais écraser automatiquement l'original.
5. Préparer une différence limitée à une affectation et montrer le périmètre exact des rapports qui seraient écrits. Exiger la validation de l'utilisateur avant leur envoi.
6. Relire et comparer après l'essai ; ne pas réessayer une écriture automatiquement en cas d'expiration ou de déconnexion.

« Restaurer » signifiera réappliquer une sauvegarde compatible et vérifiée, après validation, puis contrôler la relecture. Ce n'est pas une remise aux paramètres d'usine. Ne pas restaurer aveuglément des rapports d'un autre produit ou firmware. L'application devra annoncer honnêtement le périmètre restaurable ; aucune lecture des données de calibration internes ni garantie de restauration de celles-ci n'a été identifiée.

## 8. Vérifications réalisées et limites

- Ressources téléchargées et chaînes décodées sans exécuter l'application web.
- VID/PID et présence de l'interface fournisseur confirmés par énumération PnP Windows uniquement.
- Six scénarios de génération vérifiés avec `node analysis/check_vectors.cjs` : capacités, lectures défaut/Fn, indice de profil, et écritures synthétiques défaut/Fn. Pour chaque table, 10 trames, tailles et pages contrôlées. Les résultats sont dans `analysis/synthetic_vectors.json`.
- Ces scénarios utilisent exclusivement un transport fictif, une configuration fictive et des fonctions extraites. **Ils ne valident ni le décodage des réponses réelles, ni la compatibilité du firmware, ni une restauration.**
- Phase 2 : produit, firmware, capacités et les deux couches sont confirmés par le journal H de 11:39:49. La sauvegarde originale est conservée intacte.
- Phase 3 : l'essai identique a réussi sur le matériel lors du lancement utilisateur de 12:03:47, sans échange matériel par l'assistant. Le journal et les données brutes sont vérifiés en section 4.2.
- Phase 4 : modification de PgDn, test physique utilisateur et restauration sont confirmés H par le journal de 13:02:17 (section 4.4). Aucun échange matériel n'a été exécuté par l'assistant.
- Persistance USB : l'essai utilisateur de 13:51:30 confirme la perte de la modification après une absence USB observée de 39,63 s ; l'origine est revenue puis a été vérifiée sans écriture de restauration (section 4.6). Le journal et ses 120 rapports sont vérifiés hors matériel.
- Capture navigateur H : `logtryhard.txt` est vérifié et archivé intact ; les surcharges creuses écrites, les données vides macros/avancé, les 111 OUT et leurs réponses sont documentés en section 4.8. Le nouveau rejeu de la section 4.9 est testé sur appareils fictifs et en mode `--dry-run` uniquement ; aucune persistance de ce rejeu n'est encore confirmée sur le matériel.
- 147 tests Python passent, dont 19 consacrés au nouveau plan/rejeu et 4 à la nouvelle référence brute : altération de chaque octet des trames refusée, séquence exacte, ACK retardés jusqu'à la fin, mode non bloquant requis, erreurs de chaque famille, données courantes non vides refusées, cycles persistants ou non, interruption, absence d'appareil, restauration seule, référence altérée et état inconnu refusés. Aucun test ne charge le backend HID natif pour ouvrir le clavier. Les douze tests JavaScript de l'observateur restent distincts.
- Préparation de capture : 124 tests passent, dont 14 nouveaux tests de fichiers PCAPNG/PCAP USBPcap synthétiques (formats, timestamps, phases de contrôle, tous les endpoints, trames finales, erreurs et absence d'accès HID/réseau/processus dans l'analyseur). La capture réelle du clic « Appliquer » reste à fournir ; aucune validation H de cet analyseur n'est encore revendiquée.
- Les tests passent sur transports fictifs, y compris le rejeu complet des trente échanges réels de phase 4, le contrôle des deux seules tables autorisées, l'ordre des ACK, les erreurs d'ACK, les annulations et les interruptions. Le parcours de persistance est simulé avec conservation ou perte de la modification, réouverture d'un nouveau handle, disparition ou changement de chemin USB, restauration seule et refus d'une table inconnue. Le moniteur de présence est aussi testé sans matériel. Ces tests n'élargissent pas les autorisations et ne prouvent pas la persistance matérielle.
- Le lecteur envoie huit requêtes au total lors d'un succès : `0D`, `01`, `18/80`, `18/82`, `18/80`, `18/82`, `0D`, `01`. `0E` possède un codec et une autorisation de transport, mais n'est pas interrogé par le CLI courant.
- Les lectures de la section 3.4 hors `0E` restent désactivées dans `ReadOnlyTransport` et les anciens outils. Seul le nouveau transport de la section 4.9 autorise les questions exactes `19/80..89` et `22/80` de la capture, avec capacités courantes identiques et réponses vides strictement conformes. Les autres lectures optionnelles restent bloquées.
- La sauvegarde `verified_layers` porte uniquement sur les deux couches du profil actif. `restoration_ready=false` est toujours conservé. Un format inattendu, une page manquante, une réponse contradictoire ou une identité incorrecte produit un diagnostic `failed`, avec les rapports déjà reçus.
- Les dix pages sont contrôlées, les doublons identiques acceptés et comptés, les doublons différents refusés. Une période de silence sépare les échanges ; un rapport de couche résiduel provoque un arrêt. Sans nonce firmware, une corrélation absolue avec un logiciel concurrent n'est pas démontrable : fermer le site et les autres configurateurs.
- Les tailles d'entrée restent strictes : 64 octets incluant le report ID `01`. Aucune tentative alternative de cadrage, aucun Feature Report ni reset n'est essayé en cas d'échec.
- Le fichier JSON contient les rapports IN/OUT complets en hexadécimal et leur SHA-256, les tables brutes et décodées, les deux passages, la comparaison, l'identification avant/après et les capacités avant/après. L'empreinte globale couvre `data` sérialisé en JSON UTF-8 canonique. Une réservation exclusive empêche l'écrasement d'un fichier existant avant tout accès HID.
- Le lancement utilisateur et les sorties attendues sont détaillés dans `LECTURE-SEULE.md`. L'interface graphique et l'EXE restent hors de cette phase.

## 8.1. Compatibilité firmware dans Boréal 0.8.0 — logique S, 14 novembre 2026

Cette section remplace le refus systématique d'une version autre que V3.17.03
dans la GUI. Elle **n'autorise aucune commande de mise à jour du firmware**.
Toutes les interdictions de reset, bootloader, flash et calibration restent
inchangées. Aucune nouvelle version n'a été validée sur du matériel pendant
ce développement : les essais de cette section utilisent un appareil simulé.

- La graine embarquée `assets/validated_firmwares.json` contient le produit
  SXZ66KEYHEARGB et la version matériellement validée `V3.17.03`.
- Les validations supplémentaires sont locales, dans `config.json`, champ
  `validated_firmwares`, avec le chemin du rapport justificatif. Aucun serveur,
  téléchargement de liste, téléchargement de firmware ni compte.
- Un produit différent est refusé avant lecture des tables et avant écriture.
  Un firmware inconnu du même produit peut être lu et sauvegardé. Sa vraie
  version est conservée dans l'identité et l'instantané ; aucun remplacement
  par une version connue n'est effectué.
- Les contrôles stricts existants des rapports, pages, tailles et capacités
  restent actifs. Les capacités attendues sont `01 0B 00`. Si elles diffèrent,
  les lectures optionnelles ne sont pas contournées : le journal conserve les
  réponses reçues et aucun essai d'écriture n'est autorisé.
- L'écriture normale et la restauration restent bloquées sur une version
  non vérifiée. La fenêtre Firmware propose un contrôle de compatibilité ;
  une confirmation distincte explique qu'il réécrit **l'état identique lu**.

Le contrôle suit cet ordre :

1. Relire `0E` via le transport de lecture existant ; 64 octets, report ID 01,
   en-tête reconnu, 22 colonnes, aucun bit hors des six lignes. Contrairement
   à la connexion ordinaire, un échec `0E` interdit cet essai de compatibilité.
2. Relire deux fois les quatre sections, contrôler l'identité stable et les
   capacités, puis comparer l'instantané courant à celui présenté à l'utilisateur.
3. Vérifier la forme connue : `0D` principal `0D 00 00 00 32` et complémentaire
   `0D 00 00 01 32`, tous deux présents ; `01 00 00 00 10` ; couches de 528
   octets / 10 pages chacune ; 10 macros de 256 octets / 5 pages chacune ;
   40 emplacements avancés de 40 octets. Les assembleurs existants contrôlent
   les pages et longueurs de `18`, `19`, `22`. Aucune heuristique de cadrage.
4. Sauvegarder l'état avant écriture et sceller l'intention de restauration.
   Le transport n'accepte sur ce firmware inconnu que l'instantané exactement
   égal à sa double lecture vérifiée. Une seule différence est refusée.
5. Envoyer la séquence complète inchangée : `19 ×50`, `18/00 ×10`, `18/02 ×10`,
   `22 ×40`, aux mêmes offsets. Attendre les 110 ACK, puis deux lectures
   complètes identiques au plan et revérifier les structures.
6. Ajouter la version à la liste locale **uniquement après succès intégral**.
   Un échec maintient le blocage, sans réessai automatique, avec un journal
   `boreal-compatibility-….json` lié au journal d'envoi et à la sauvegarde.

La structure `Snapshot` accepte désormais l'identifiant d'un firmware inconnu
pour représenter fidèlement une sauvegarde en lecture seule. Ce changement
ne constitue pas une autorisation d'envoi : le service et le transport disposent
de contrôles distincts. Les encodeurs, listes d'opcodes, formats, remplissages,
ordre et cadence de la séquence ne changent pas. La preuve
`tests/visual-0.8.0/unchanged-core.json` vérifie les empreintes et reconstruit
les deux fichiers de référence après retrait des seuls changements firmware.

La GUI 0.8 remplace la saisie OUI pour **Appliquer** par une case de revue et
un bouton explicite. Le transport conserve son jeton interne `OUI` ; le journal
`confirmation_method=review_checkbox` distingue ce parcours de la saisie
littérale `OUI` toujours requise pour restaurer une sauvegarde.

La surveillance USB énumère toutes les 1,5 s sans ouvrir l'appareil. Une
reconnexion automatique ne fait que relire et sauvegarder, avec délai de
lecture borné à 10 s et contrôle produit/version attendus. Une écriture
interrompue n'est jamais renvoyée ; la sauvegarde précédente est proposée
après reconnexion. La progression observe les appels existants et ne change
pas le plan d'envoi. Aucune validation de persistance n'est déduite d'une
simple double relecture : cette limite reste celle de la GUI précédente.

## 8.2. Combinaisons type 13 — capture H du 14 novembre 2026

Source utilisateur archivée intacte :
`analysis/captures/logtryhard-20261114-combination.txt`, créée le
`2026-11-14T10:44:40.669Z` ; SHA-256 :
`358341165e3e835b3b5cc23066f61e3e64c8f4cdc051b87bc7f55d780769e57a`.
Résumé reproductible : `analysis/captures/combination-20261114-summary.json`.

**Format confirmé H** d'une entrée de couche :

| Octet | Sens |
| --- | --- |
| 0 | `13` : combinaison |
| 1, 2, 3 | Un usage HID clavier par octet ; les emplacements manquants valent `00` |

Ce sont des usages complets, **pas un masque de modificateurs**.
`E0/E1/E2/E3` désignent L-Ctrl/L-Shift/L-Alt/L-Win ;
`E4/E5/E6/E7` désignent R-Ctrl/R-Shift/R-Alt/R-Win.
Boréal compose de 1 à 3 usages distincts, place les modificateurs en premier
dans leur ordre de sélection, puis les usages normaux dans leur ordre relatif.
Le décodage d'une entrée existante conserve son ordre ; la sélection seule
ne reconstruit ni ne modifie les octets. Une forme non reconnue est préservée.

| Séquence OUT de la capture | État de l'index 59 (*µ<) | Autres entrées non nulles |
| --- | --- | --- |
| seq 380–597 | `13 E0 E1 04` | 81 = `13 E3 E1 16`, 103 = `13 E7 2C 00`, 120 = `01 00 00 00` |
| seq 648–833 | `00 00 00 00` | mêmes entrées 81, 103, 120 |
| seq 871–1088 | `00 00 00 00` | mêmes entrées 81, 103, 120 |

Chaque lot contient exactement `19 ×50`, `18/00 ×10`, `18/02 ×10`, `22 ×40`,
sans autre commande de configuration dans ce lot. Le troisième lot réapplique
le même état final. Les couches Fn envoyées sont nulles ; macros et avancé
sont nuls. D'autres lectures sont présentes ailleurs dans la capture ; elles
ne sont pas ajoutées à Boréal. Les 110 OUT de chaque lot sont comparés
octet pour octet à l'encodeur existant dans `tests/test_combinations.py`.

**Disposition AZERTY de Boréal** : un usage n'est pas un caractère.
Le site nomme `04` « A » selon QWERTY ; sur la disposition AZERTY utilisée ici,
ce même usage correspond à **Q**. La grille Boréal « A » utilise `14`, comme
l'onglet Assigner. Ainsi :

- capture `13 E0 E1 04` → affichage Boréal `L-Ctrl+L-Shift+Q` ;
- choix Boréal L-Ctrl, L-Shift, A → `13 E0 E1 14` ;
- PgUp existant `13 E3 E1 16` → `L-Win+L-Shift+S` ;
- PgDn existant `13 E7 2C 00` → `R-Win+Espace` ;
- essai matériel proposé L-Ctrl, L-Shift, Échap à l'index 59 → `13 E0 E1 29`.

La saisie physique de la GUI utilise les événements Qt locaux et les scans
Windows Set 1, avec conservation des côtés gauche/droit. Elle ne lit pas
HID en parallèle et n'installe aucun hook global. Les raccourcis réservés à
Windows peuvent être interceptés avant l'application : utiliser les grilles
pour composer Ctrl+Shift+Échap. Elle reçoit ce que le clavier expose au système,
y compris ses remappages existants, et ne retrouve pas une touche physique
d'origine derrière une combinaison déjà générée par le firmware.

L'éditeur ajoute uniquement une entrée locale type 13. `encode_sequence`,
le service, les transports, les offsets, les contrôles de firmware, les ACK,
les sauvegardes et doubles relectures sont inchangés depuis 0.8.0.
La validation matérielle de Boréal pour Ctrl+Shift+Échap et son retour à
Par défaut reste à effectuer par l'utilisateur. Aucun essai réel n'a été
lancé pendant ce développement.

## 9. Références externes

- [Entrée officielle](https://tryhard-software.com/) et [page v1](https://tryhard-software.com/v1.html).
- [Catalogue officiel des modèles](https://tryhard-software.com/config/device.json).
- [Module officiel d'échange](https://tryhard-software.com/js/agreement.min.js?v=1794377186067).
- [Documentation hidapi](https://libusb.info/hidapi/group__API.html) : cadrage des rapports et sélection par chemin HID.
- [Capture USB sous Wireshark](https://wiki.wireshark.org/CaptureSetup/USB) : USBPcap sous Windows ; capture des URB, pas des transactions électriques du bus.
