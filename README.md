# Boréal Software — Clavier Boréal

**Unofficial offline configurator for the Tryhard 65 % magnetic keyboard (SXZ66KEYHEARGB).**
**Configurateur hors ligne non officiel pour le clavier magnétique Tryhard 65 % (SXZ66KEYHEARGB).**

[Français](#français) · [English](#english)

> Boréal Software is an independent project. It is not affiliated with, endorsed by
> or supported by Tryhard. All trademarks belong to their owners.
>
> Boréal Software est un projet indépendant, sans lien avec Tryhard, ni approuvé ni
> soutenu par la marque. Les marques citées appartiennent à leurs propriétaires.

---

## Français

### Présentation

Le clavier Tryhard 65 % se configure normalement depuis le site web du fabricant
(WebHID dans le navigateur). **Clavier Boréal** est une application Windows de bureau
qui fait la même chose **sans Internet** : elle parle directement au clavier en USB HID.

- Aucune requête réseau (un garde bloque les sockets au démarrage), aucun compte,
  aucune télémétrie.
- Les réglages restent enregistrés **dans le clavier** ; l'application garde en plus
  des profils et des sauvegardes dans des fichiers locaux.

### Fonctions

| Fonction | État |
| --- | --- |
| Connexion automatique au lancement et au branchement | ✅ |
| Lecture complète et sauvegarde horodatée à chaque connexion | ✅ |
| Remappage des touches (couche par défaut et couche Fn) | ✅ |
| Combinaisons de touches (jusqu'à 3 touches, ex. `L-Ctrl+L-Shift+Esc`) | ✅ |
| Restauration d'une sauvegarde | ✅ |
| 5 profils locaux, import / export JSON | ✅ |
| Thèmes clair, sombre et Sakura ; français / anglais | ✅ |
| Rétroéclairage, activation (course, Rapid Trigger), SOCD, macros, avancé | 🚧 interface visible, écriture pas encore validée |
| Calibration, mise à jour du firmware, réinitialisation | ⛔ volontairement bloquées |

### Sécurité

Le protocole n'est pas documenté par le fabricant. Il a été reconstitué puis validé pas
à pas sur un vrai clavier (firmware **V3.17.03**), avec sauvegarde et restauration à
chaque étape. Voir [`docs/PROTOCOL.md`](docs/PROTOCOL.md).

- Seule une liste blanche de commandes peut être envoyée ; firmware, bootloader et reset
  sont refusés au niveau du transport.
- « Appliquer » envoie exactement la même séquence que le site officiel (110 rapports),
  attend 110 accusés de réception, puis relit le clavier et compare octet pour octet.
- Une sauvegarde est écrite avant chaque écriture ; en cas d'échec ou de débranchement,
  rien n'est renvoyé automatiquement et la restauration est proposée.
- Firmware inconnu : lecture et sauvegarde seulement, jusqu'à un contrôle de
  compatibilité explicite.

### Utilisation

1. Fermer le site Tryhard s'il est ouvert (il partage l'accès au clavier).
2. Lancer `Clavier-Boreal.exe` (voir les *Releases*), clavier branché : la connexion est
   automatique.
3. Choisir une touche, une affectation, puis **Appliquer** et vérifier le résumé.

### Construire depuis les sources (Windows)

Prérequis : Windows 10/11 x64, Python **3.14** x64.

```powershell
git clone https://github.com/Cykalos/Boreal-Software.git
cd Boreal-Software
py -3.14 -m pip download -r requirements-gui.txt -d wheels   # une seule fois, avec Internet
.\build.ps1                                                    # tests + EXE dans dist\
```

`build.ps1` installe les dépendances depuis `wheels\` sans réseau, lance les tests,
construit `dist\Clavier-Boreal.exe` avec PyInstaller puis vérifie l'EXE.
Pour essayer l'interface sans clavier : `python app.py --demo`.

### Structure

| Dossier | Contenu |
| --- | --- |
| `offline_app/` | Application PySide6 (interface, service, présence USB, thèmes) |
| `protocol/` | Codec du protocole HID (sans accès matériel) |
| `transport.py`, `offline_app/transport.py` | Échanges USB HID, liste blanche |
| `tests/` | Tests unitaires et GUI, journaux matériels de référence anonymisés |
| `tools/` | Build, audit, captures visuelles |
| `analysis/` | Méthode d'analyse, captures WebHID du site (trames uniquement) |
| `observe_webhid.js` | Script d'observation WebHID (DevTools) pour étudier une nouvelle fonction |
| `docs/` | Protocole, interface, analyse (en français) |
| `.github/` | Tests automatiques (CI), releases, Dependabot |

### Versions et releases

Chaque push sur `main` publie automatiquement une release (GitHub Actions) avec
`Clavier-Boreal.exe` construit et vérifié sur Windows, son empreinte SHA-256 et un
changelog bilingue. La version suit les messages de commit
([Conventional Commits](https://www.conventionalcommits.org/fr/)) :

| Message | Version |
| --- | --- |
| `fix: …` | correctif, 0.9.0 → 0.9.1 |
| `feat: …` | nouveauté, 0.9.0 → 0.10.0 |
| `feat!: …` ou `BREAKING CHANGE` | changement majeur, 0.9.0 → 1.0.0 |

Une ligne `FR:` dans le corps du commit donne le texte français ; `[skip release]`
dans le message ne publie rien.

```text
feat(lighting): add brightness control
- Reads and writes the main lighting brightness
FR: réglage de la luminosité
- Lecture et écriture de la luminosité de l'éclairage principal
```

### Crédits

[PySide6 / Qt](https://www.qt.io/) (LGPL), [hidapi](https://github.com/trezor/cython-hidapi),
[PyInstaller](https://pyinstaller.org/), police [Noto Sans](assets/fonts/OFL.txt) (OFL),
icônes [Lucide](assets/icons/lucide/LICENSE) (ISC).

Historique des versions : [`CHANGELOG.md`](CHANGELOG.md).

---

## English

### About

The Tryhard 65 % keyboard is normally configured from the manufacturer's website
(WebHID in the browser). **Clavier Boréal** is a Windows desktop application that does
the same **without Internet**: it talks to the keyboard directly over USB HID.

- No network requests (a guard blocks sockets at startup), no account, no telemetry.
- Settings stay stored **in the keyboard**; the application also keeps profiles and
  backups in local files.

### Features

| Feature | Status |
| --- | --- |
| Automatic connection at startup and when the keyboard is plugged in | ✅ |
| Full read and timestamped backup on every connection | ✅ |
| Key remapping (default layer and Fn layer) | ✅ |
| Key combinations (up to 3 keys, e.g. `L-Ctrl+L-Shift+Esc`) | ✅ |
| Backup restore | ✅ |
| 5 local profiles, JSON import / export | ✅ |
| Light, dark and Sakura themes; French / English | ✅ |
| Lighting, actuation (travel, Rapid Trigger), SOCD, macros, advanced | 🚧 UI visible, writing not validated yet |
| Calibration, firmware update, reset | ⛔ deliberately blocked |

### Safety

The protocol is not documented by the manufacturer. It was reconstructed and then
validated step by step on a real keyboard (firmware **V3.17.03**), with a backup and a
restore at each step. See [`docs/PROTOCOL.md`](docs/PROTOCOL.md) (French).

- Only an allow-list of commands can be sent; firmware, bootloader and reset commands are
  refused by the transport layer.
- “Apply” sends exactly the same sequence as the official site (110 reports), waits for
  110 acknowledgements, then reads the keyboard back and compares it byte for byte.
- A backup is written before every write; on failure or unplugging nothing is resent
  automatically and a restore is offered.
- Unknown firmware: read and backup only, until an explicit compatibility check.

### Usage

1. Close the Tryhard website if it is open (it shares access to the keyboard).
2. Run `Clavier-Boreal.exe` (see *Releases*) with the keyboard plugged in: it connects
   automatically.
3. Pick a key and an assignment, then click **Apply** and review the summary.

### Building from source (Windows)

Requirements: Windows 10/11 x64, Python **3.14** x64.

```powershell
git clone https://github.com/Cykalos/Boreal-Software.git
cd Boreal-Software
py -3.14 -m pip download -r requirements-gui.txt -d wheels   # once, with Internet
.\build.ps1                                                    # tests + EXE in dist\
```

`build.ps1` installs dependencies from `wheels\` without network access, runs the tests,
builds `dist\Clavier-Boreal.exe` with PyInstaller and checks the EXE.
To try the interface without a keyboard: `python app.py --demo`.

### Layout

| Folder | Contents |
| --- | --- |
| `offline_app/` | PySide6 application (UI, service, USB presence, themes) |
| `protocol/` | HID protocol codec (no hardware access) |
| `transport.py`, `offline_app/transport.py` | USB HID exchanges, allow-list |
| `tests/` | Unit and GUI tests, anonymised reference hardware logs |
| `tools/` | Build, audit, visual captures |
| `analysis/` | Analysis method, WebHID captures of the site (frames only) |
| `observe_webhid.js` | WebHID observation script (DevTools) to study a new feature |
| `docs/` | Protocol, interface and analysis notes (in French) |
| `.github/` | Automated tests (CI), releases, Dependabot |

### Versions and releases

Every push to `main` automatically publishes a release (GitHub Actions) with
`Clavier-Boreal.exe` built and checked on Windows, its SHA-256 checksum and a bilingual
changelog. The version follows the commit messages
([Conventional Commits](https://www.conventionalcommits.org/)):

| Message | Version |
| --- | --- |
| `fix: …` | fix, 0.9.0 → 0.9.1 |
| `feat: …` | feature, 0.9.0 → 0.10.0 |
| `feat!: …` or `BREAKING CHANGE` | breaking change, 0.9.0 → 1.0.0 |

An `FR:` line in the commit body provides the French text; `[skip release]` in the
message publishes nothing.

### Credits

[PySide6 / Qt](https://www.qt.io/) (LGPL), [hidapi](https://github.com/trezor/cython-hidapi),
[PyInstaller](https://pyinstaller.org/), [Noto Sans](assets/fonts/OFL.txt) font (OFL),
[Lucide](assets/icons/lucide/LICENSE) icons (ISC).

Version history: [`CHANGELOG.md`](CHANGELOG.md).
