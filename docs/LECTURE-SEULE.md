# Phase 2 — lecture du clavier et sauvegarde des couches

**Phase 2 maintenant validée sur le matériel.** Le journal du 13 novembre 2026
à 11:39:49 confirme les capacités et les deux couches lues deux fois. Les résultats
H sont dans `PROTOCOL.md`. Le lecteur décrit ici reste strictement en lecture
seule. L'essai de réécriture identique de phase 3 utilise un outil séparé, décrit
dans [ESSAI-IDENTIQUE.md](ESSAI-IDENTIQUE.md).

La version **0.2.1** a corrigé le premier retour matériel : le clavier envoie un
rapport d'identité et un complément `0D` distinct, que la version 0.2.0 comparait
à tort comme deux réponses contradictoires. Le produit `SXZ66KEYHEARGB` et le
firmware `3.17.03` sont confirmés (H), ainsi que les capacités et couches lors de
la lecture suivante réussie. L'assistant n'a effectué aucun échange HID : ses vérifications rejouent
les réponses enregistrées en mémoire, avec des couches/capacités synthétiques.

Vous pouvez relancer la même commande ci-dessous ; aucune réinstallation n'est
nécessaire. Le précédent diagnostic est conservé intact. La liste blanche des
requêtes de lecture et toutes les interdictions restent identiques.

## Lancer sur ce poste

1. Fermez le site Tryhard et les autres configurateurs de clavier. Branchez le clavier en USB.
2. Ouvrez PowerShell dans `<dossier-du-projet>`.
3. Lancez :

```powershell
.\.venv-read-only\Scripts\python.exe .\read_only.py
```

L'environnement Python et hidapi sont déjà installés localement sur ce poste.
Vous pouvez couper Internet avant de lancer l'outil. Il ne nécessite pas de droits
administrateur par conception. En cas d'erreur d'ouverture, renvoyez le diagnostic
avant de modifier les pilotes ou les autorisations.

Le script transmet exclusivement des **questions de lecture USB OUT**. L'appel
hidapi sous-jacent se nomme `write`, mais les 64 octets sont comparés à une liste
blanche de cinq requêtes de lecture. Aucune écriture de configuration n'est
encodable ni envoyable par ce transport.

La séquence normale est : identification, capacités, couche défaut, couche Fn,
couche défaut une seconde fois, couche Fn une seconde fois, puis contrôle final
de l'identification et des capacités. Aucun profil n'est activé ou changé.

## Résultat à me renvoyer

Renvoyez **le texte complet du terminal et le fichier JSON indiqué par `JSON=`**,
qu'il s'agisse d'un succès ou d'un échec. Il n'est pas nécessaire de rejouer l'outil
pour obtenir une autre réponse après un échec.

Exemple de fin de sortie, valeurs fictives :

```text
STATUT=verified_layers
JSON=<dossier-du-projet>\backups\tryhard-read-only-...json
SHA256_CONTENU=<64 caractères hexadécimaux>
Renvoyez la sortie du terminal et ce fichier JSON, même en cas d'échec.
```

Le statut `verified_layers` signifie que les deux lectures de chaque couche sont
complètes et identiques, avec identité et capacités stables aux contrôles. Il ne
signifie pas que toutes les fonctions du clavier sont sauvegardées ou restaurables.

En cas d'échec :

```text
ARRÊT : <motif précis>
STATUT=failed
JSON=<chemin du diagnostic avec les rapports reçus avant l'échec>
SHA256_CONTENU=<empreinte du diagnostic>
```

Une erreur de fichier renvoie le code 2 ; une erreur de lecture le code 1 ; un
succès le code 0. Une erreur de création du fichier empêche tout accès HID. Le
fichier choisi n'est jamais écrasé. Par défaut, chaque lancement crée un nom unique
sous `backups/`. N'utilisez pas les fichiers de `tests/` ou les vecteurs synthétiques
comme réponses matérielles.

## Options utiles

```powershell
# Énumérer uniquement ; aucun appareil ouvert, aucune requête envoyée.
.\.venv-read-only\Scripts\python.exe .\read_only.py --list

# Si plusieurs claviers compatibles : sélectionner l'indice affiché par --list.
.\.venv-read-only\Scripts\python.exe .\read_only.py --device 0

# Choisir un NOUVEAU nom de fichier. Un nom existant est refusé avant l'accès HID.
.\.venv-read-only\Scripts\python.exe .\read_only.py --output .\backups\ma-lecture.json

# Consulter l'aide sans charger hidapi ni accéder au matériel.
.\.venv-read-only\Scripts\python.exe .\read_only.py --help
```

`--list` produit aussi un JSON d'énumération, avec `status=enumeration_only`. Si
aucune interface ne correspond exactement à `VID=2E3C`, `PID=C365`,
`usage_page=FF1B`, `usage=0091`, l'outil n'essaie aucune autre interface.

Le délai par requête est de trois secondes, avec arrêt sans nouvel essai si une
réponse manque. `--timeout` accepte de 0,2 à 15 secondes. Il ne permet ni de changer
de commande ni d'autoriser un reset ou une écriture.

## Format du JSON

Le document contient deux objets racine : `data` et `integrity`.

| Champ | Contenu |
| --- | --- |
| `data.schema_version` | `1` |
| `data.tool_version` | `0.2.1` |
| `data.artifact_kind` | `tryhard_read_only_backup` ou `tryhard_read_only_diagnostic` |
| `data.status` | `verified_layers`, `failed` ou `enumeration_only` |
| `data.device` | VID/PID, usage, interface, version USB et empreinte du chemin |
| `data.identification`, `final_identification` | Texte, champs, produit, version brute et version d'affichage ; règle de décodage provisoire |
| `data.identification.auxiliary_reports`, `final_identification.auxiliary_reports` | Compléments `0D/01` conservés séparément, payload hex complet et préfixe textuel ; interprétation laissée opaque |
| `data.capabilities`, `final_capabilities` | Indicateurs du firmware et octets sources ; aucune activation de lectures optionnelles |
| `data.reads` | 4 lectures en cas de succès : défaut/Fn aux passages 1 et 2 |
| `data.reads[].decoded` | `table_hex`, `sha256`, taille et 132 enregistrements préservés |
| `data.consistency` | Résultat des comparaisons ; indices différents si incohérence |
| `data.reports` | Rapports IN/OUT en `wire_hex`, taille, SHA-256, transaction et temps écoulé |
| `data.configuration_writes` | Toujours `0` |
| `data.restoration_ready` | Toujours `false` dans cette phase |
| `data.not_backed_up` | Sections non sauvegardées : macros, RGB, activation, SOCD, etc. |
| `data.error` | Motif d'échec, s'il existe |
| `integrity.sha256` | Empreinte du contenu `data`, avec la convention ci-dessous |

Les SHA-256 des rapports portent sur les octets complets, report ID inclus.
Les SHA-256 des couches portent sur les 528 octets réassemblés dans l'ordre des
pages. L'empreinte globale porte sur :

```python
json.dumps(document["data"], ensure_ascii=False, sort_keys=True,
           separators=(",", ":"), allow_nan=False).encode("utf-8")
```

Le lecteur relit le fichier après enregistrement et vérifie cette empreinte.
Elle protège contre une modification accidentelle, sans constituer une signature
d'authenticité du firmware. Les chemins HID complets et numéros de série ne sont
pas exportés. Le texte brut fourni par le firmware est conservé sans modification :
il peut lui-même contenir des informations propres au périphérique.

## Périmètre et exclusions

Cette sauvegarde contient **les deux couches du profil actif seulement**. Les
emplacements invisibles et types inconnus sont conservés. Les légendes AZERTY ne
sont pas utilisées pour deviner les codes HID.

Cette version ne lit ni macros, ni RGB, ni activation, ni SOCD, ni données de
calibration, ni profils inactifs. Même une capacité annoncée ne les active pas.
L'opcode `0E` est autorisé et possède son décodeur, mais n'est pas demandé par le CLI.
Il n'existe aucune fonction Restaurer ou Appliquer dans cette livraison.

Les familles reset/firmware/bootloader sont interdites ; les lectures optionnelles
de la section 3.4 hors `0E` sont toutes bloquées. Une réponse de taille différente,
un mauvais report ID, une page inattendue ou une erreur d'identité produit un
diagnostic, sans essayer d'autres cadrages ou commandes.

## Installation hors ligne et tests

L'installation a déjà été exécutée sur ce poste. Pour la refaire, en restant hors ligne :

```powershell
.\setup_offline.ps1
```

La wheel fournie dans `wheels/` cible **CPython 3.14, Windows x64** et contient
hidapi `0.15.0`. Son SHA-256 est fixé dans `requirements-read-only.txt`. Le script
utilise `--no-index`, `--no-deps` et `--require-hashes`, sans téléchargement.
Si PowerShell refuse l'exécution des scripts, les commandes équivalentes sont :

```powershell
python -m venv .venv-read-only
.\.venv-read-only\Scripts\python.exe -m pip --disable-pip-version-check --no-cache-dir install --no-index --no-deps --require-hashes --find-links .\wheels -r .\requirements-read-only.txt
```

Les tests utilisent seulement la bibliothèque standard et un faux appareil :

```powershell
.\.venv-read-only\Scripts\python.exe -m unittest discover -s tests -v
```

Les 46 tests couvrent les vecteurs M, le rejeu de l'identification H et de son
complément (sans nouvel accès matériel), la liste blanche exacte (mutations des 64 octets),
le décodage, le réassemblage désordonné, les doublons, les trames tronquées, les
pages absentes, les incohérences entre passages, l'identité, les déconnexions,
les délais, l'intégrité JSON et le refus d'écraser un fichier. Aucune énumération
native n'est effectuée par ces tests.
