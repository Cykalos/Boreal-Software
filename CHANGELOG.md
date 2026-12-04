# Changelog — Clavier Boréal

From 0.10.0 on, each version is generated automatically from the commits and described
in English first, then in French (🇫🇷 En français). Versions up to 0.9.0 were written by hand.

À partir de la 0.10.0, chaque version est générée automatiquement depuis les commits et
décrite en anglais, puis en français (🇫🇷 En français). Les versions jusqu'à la 0.9.0 ont
été rédigées à la main.

## 0.9.0 — 2026-12-04

### Français

- Appliquer environ 4 fois plus rapide (≈ 15 s mesurées avant, ≈ 3–4 s attendues) :
  - fenêtre de silence de fin de réponse ramenée de 100 à 50 ms et vidage avant
    requête de 100 à 5 ms. Valeurs choisies d'après les journaux réels V3.17.03 :
    écart maximal entre deux pages 33,5 ms, complément d'identification à 2 ms.
    Un rapport tardif reste détecté et arrête l'échange suivant ;
  - avant et après l'écriture, une seule lecture complète au lieu de deux :
    chacune est comparée octet pour octet à un état déjà connu (état vérifié à
    la connexion, puis plan approuvé). La connexion et l'essai de compatibilité
    d'un firmware inconnu gardent la double lecture.
- Séquence d'écriture, trames, 110 ACK, garde-fous firmware et sauvegardes inchangés.
- Connexion automatique au lancement et au branchement du clavier, en lecture
  seule (identité, couches, sauvegarde). Un seul essai par branchement : en cas
  d'échec (site Tryhard ouvert par exemple), message sur l'écran d'accueil et
  bouton « Connecter le clavier » ; nouvel essai automatique après débranchement.
- 9 nouveaux tests (`tests/test_release09.py`).

### English

- Apply is about 4× faster (≈ 15 s measured before, ≈ 3–4 s expected):
  - end-of-response quiet window reduced from 100 to 50 ms and pre-request drain
    from 100 to 5 ms, based on real V3.17.03 logs (largest gap between pages
    33.5 ms, identification complement at 2 ms). A late report is still detected
    and stops the next exchange;
  - one full read instead of two before and after writing, each compared byte
    for byte with a known state (the state verified at connection, then the
    approved plan). Connection and the unknown-firmware compatibility test keep
    the double read.
- Unchanged write sequence, frames, 110 ACKs, firmware gates and backups.
- Automatic read-only connection at startup and when the keyboard is plugged in.
  One attempt per plug-in: on failure (for example, the Tryhard site is open), a
  message is shown on the welcome screen with the “Connect keyboard” button;
  a new automatic attempt happens after unplugging.
- 9 new tests (`tests/test_release09.py`).

## 0.8.1 — 2026-11-14

### Français

- Onglet Combinaison de touches actif : composition de 1 à 3 usages distincts
  dans les mêmes grilles AZERTY qu'Assigner, ou saisie physique Qt locale.
- Type 13 confirmé H par la capture du 14/11 : `[13, usage1, usage2, usage3]`,
  remplissage nul. Modificateurs d'abord, dans l'ordre choisi ; refus des
  doublons et d'un quatrième élément. Aucun masque de modificateurs.
- Préchargement et modification des combinaisons existantes ; retrait d'un
  élément par sa pastille. Par défaut conserve le format creux `00000000`.
- Notation commune aux pastilles, bulles et confirmations :
  `L-Ctrl+L-Shift+A`. La grille A envoie `14` ; l'usage `04` de la capture
  QWERTY du site est affiché Q en AZERTY.
- Saisie Windows par scans physiques, distinction gauche/droite, Échap et
  Tab capturés dans le champ ; répétitions ignorées. Aucun hook global :
  employer les grilles pour les raccourcis réservés au système.
- Pipeline Appliquer, firmware, sauvegardes, 110 trames/ACK et doubles
  relectures inchangés. Les trois séquences de la nouvelle capture sont
  reproduites octet pour octet dans les tests, sans accès matériel.
- 227 tests, dont 14 tests de combinaisons ; EXE et captures des trois thèmes.
  L'essai physique Ctrl+Shift+Échap puis Par défaut reste à effectuer par l'utilisateur.

### English

- Enabled Combination tab: compose 1–3 distinct usages with the same AZERTY
  grids as Assign, or capture keys locally through Qt native Windows scans.
- Hardware-capture-confirmed type 13 stores three individual usages with zero
  padding. Modifiers are written first in their chosen order; duplicates and
  a fourth element are rejected. No modifier bitmask.
- Existing combinations are preloaded and editable. Remove individual chips
  or choose Default for the sparse `00000000` firmware assignment.
- Consistent labels in chips, tooltips and confirmation summaries. AZERTY A
  emits usage `14`; QWERTY usage `04` in the site capture is shown as Q.
- Left/right modifier distinction and local Escape/Tab capture; repeats ignored.
  No global keyboard hook. Use the grids for OS-reserved shortcuts.
- Unchanged Apply pipeline, firmware gates, backups, 110 frames/ACKs and double
  readback. All three new captured sequences match the existing encoder exactly.
- 227 tests, three-theme screenshots and standalone EXE. Physical Ctrl+Shift+Esc
  and Default restoration remain for the user's hardware test.

## 0.8.0 — 2026-11-14

### Français

- Curseur de redimensionnement limité à 6 px sur les bords ; remise en flèche
  en entrant dans les enfants ou en quittant la fenêtre, diagonales corrigées.
- Synchronisation des onglets et du contenu, y compris les allers-retours
  Course / Fréquence / Calibration ; tests de clics sur tous les groupes.
- Désélection par second clic, Échap, zone vide, changement de page ou de couche.
- Surveillance USB toutes les 1,5 s ; bandeau de déconnexion et blocage des
  écritures. Reconnexion automatique en lecture seule, nouvelle sauvegarde,
  contrôle de l'identité attendue et délai des lectures borné à 10 s.
  Aucun renvoi automatique d'une écriture interrompue ; restauration proposée.
- Survol et curseur main sur les commandes actives. Remplacement des icônes
  par Lucide 0.468.0 embarqué, licence ISC / attribution Feather MIT incluse.
- Confirmation Appliquer par résumé lisible, case de revue et bouton explicite ;
  110 trames dans « Détails techniques ». La restauration conserve OUI.
- Progression Envoi 0/110 → ACK → Relecture 1/2 → 2/2, interface bloquée,
  message « Appliqué et vérifié » et durée totale.
- Logo vectoriel Boréal redessiné et ICO 16/24/32/48/64/128/256 px.
  Logo Tryhard exclusivement facultatif depuis `assets-local/`.
- Firmware inconnu du même produit : lectures et sauvegarde, écriture bloquée.
  Contrôle structurel strict puis essai IDENTIQUE confirmé ; ajout local de
  la version uniquement après 110 ACK et double relecture identique.
  Produit différent toujours refusé, aucun flash, reset ou bootloader.
- Thème Sakura, palettes d'interface et de clavier par thème, couleurs
  échantillonnées dans les images fournies et motif floral SVG original.
  Contraste de texte Sakura AA minimum vérifié, thème enregistré localement.
- 213 tests complets ; tests GUI des points 1–7 ; galeries des trois thèmes,
  confirmations et progression simulée. Preuve des fichiers protégés inchangés
  et des seules exceptions de compatibilité dans `unchanged-core.json`.

### English

- Resize cursor restricted to a 6 px edge band, cleared over children and on
  leave, with correct corner diagonals.
- Reliable tab/content synchronization, including repeated Travel / Polling /
  Calibration round trips; click tests cover every tab group.
- Deselect with a second click, Escape, empty areas, page or layer changes.
- USB presence checked every 1.5 s. Disconnect banner and writes blocked;
  automatic read-only reconnection, identity check, fresh backup and a 10 s
  read deadline. Interrupted writes are never replayed; restoration is offered.
- Hover feedback and pointing cursors; bundled Lucide 0.468.0 icons with the
  ISC license and Feather MIT attribution. New original vector logo and
  multi-size ICO; optional Tryhard logo remains outside the build.
- Human-readable Apply summary and review checkbox; 110 frames available in
  expandable technical details. Restore still requires literal OUI.
- Send/ACK/double-read progress, disabled interface, verified success and duration.
- Unknown firmware on the same product can be read/backed up. Writes remain
  blocked until a confirmed structural check and IDENTICAL full-sequence test
  succeeds with 110 ACKs and matching double readback. Local approvals only.
- Sakura theme uses sampled image colors, original SVG cherry blossoms and
  tested AA text contrast. All three themes define interface and keyboard colors.
- 213 full-suite tests, GUI regressions, three-theme galleries and reproducible
  core integrity proof. No firmware flashing, reset or bootloader operation.

## 0.7.0 — 2026-11-13

### Français

- Refonte à partir des 14 captures du site : fenêtre sans bordure native,
  barre de titre et boutons dessinés, déplacement, redimensionnement,
  ombres, barre latérale de 176 px et commandes Qt personnalisées.
- Police Noto Sans embarquée sous licence OFL, palettes adaptées aux valeurs
  du CSS archivé, thème clair et sombre sans ressource distante.
- Profils locaux : actions dans le menu « ⋯ » et le menu contextuel ; import
  et export appliqués au profil choisi, y compris lorsqu'il n'est pas actif.
- Accueil Connecter → Lire la configuration → Prêt ; affichage du clavier après
  la lecture. Engrenage ouvrant Firmware, puis À propos et le choix du thème.
- Couches accolées au clavier, actualisation en lecture seule, bulles en trois
  lignes et combinaisons sous la forme `L-Win+L-Shift+S`.
- Lecture facultative `0E` via le transport existant, explicitement autorisée :
  bitmap brut et décodé ajoutés à la sauvegarde de connexion. Échec ou format
  inattendu : avertissement discret, connexion conservée et aucune touche Fn
  grisée. Le bitmap complet capturé sert uniquement en démonstration.
- Correction du masque Fn de démonstration : 32 index contrôlés, dont k (75),
  o (53) et 9ç^ (31) pour la colonne 9. Aucun changement du codec existant.
- Pages Combinaison, Macro, Avancé, Rétroéclairage, Activation, SOCD et Autre
  consultables en aperçu ; leurs réglages restent désactivés. Switch SVG original.
- Chaque page possède sa propre barre d'onglets : aucun ancien contrôle
  d'alimentation ne reste visible dans Activation.
- RGB : pastilles premier plan/arrière-plan, six icônes de direction et champs
  R/G/B entièrement visibles à 1440×940 sans défilement. Espacement dossier/Profil.
- Tests de chevauchement des contrôles visibles, test exhaustif du bitmap,
  tests d'échec `0E`, galeries source/EXE clair/sombre et matrice DPI reproductibles.
- Protocole, transports, service et séquence d'écriture inchangés : preuve
  SHA-256 dans `tests/visual-0.7.0/unchanged-core.json`. Aucun accès matériel
  pendant cette validation ; aucun reset, bootloader ou firmware ajouté.

### English

- Site-inspired redesign using the 14 reference screenshots: frameless window,
  custom title bar, moving/resizing, shadows, 176 px sidebar and styled Qt controls.
- Bundled OFL-licensed Noto Sans and locally defined light/dark theme tokens.
  No remote fonts or runtime assets.
- Local profile actions moved into the overflow/context menus. Import/export
  target the chosen profile, including inactive profiles.
- Connection welcome screen, attached layer buttons, read-only refresh,
  three-line tooltips and `L-Win+L-Shift+S` combination notation.
- Gear opens Firmware, About and theme selection; no update action.
- Explicitly authorized optional `0E` read through the unchanged transport.
  Raw/decoded bitmap saved with the connection backup. Errors or unexpected
  formats show a discreet warning, keep the connection and lock no Fn keys.
- Demo uses the complete captured Fn bitmap: all 32 indices are tested,
  including k (75). The existing protocol decoder remains unchanged.
- Navigable, disabled previews for Combination, Macro, Advanced, Lighting,
  Activation, SOCD and Other, including an original SVG switch illustration.
- Independent tab headers prevent Lighting controls from overlapping Activation.
- Foreground/background swatches, six direction icons and RGB fields fit
  at 1440×940 without scrolling; corrected folder/Profile spacing.
- Visible-control overlap checks, full bitmap/error tests, complete light/dark
  source/EXE galleries and reproducible DPI checks.
- Protocol, transports, service and write sequence remain byte-identical,
  recorded in `unchanged-core.json`. Validation used no hardware access;
  no reset, bootloader or firmware operation was introduced.

## 0.6.1 — 2026-11-13

### Français

- Rendu des légendes du clavier sur une ligne, sans transformation du texte ni
  justification ; police ajustée par touche si nécessaire. `BACKSPACE`, `Down`
  et `Alt gr` restent des blocs lisibles aux échelles 100 %, 125 % et 150 %.
- Légendes gris clair en haut à gauche ; points rouges conservés en haut à
  droite. Sélection noir/blanc en clair, blanc/noir en sombre, contraste vérifié.
- Affichage littéral de `1&` dans la grille AZERTY, sans interprétation du `&`
  comme raccourci Qt.
- Engrenage accessible en bas à gauche pour ouvrir À propos.
- État de connexion distinct de l'activité : Non connecté (gris),
  Connecté · version du firmware (vert), Erreur (rouge). La démonstration
  ne prétend pas qu'un clavier est connecté.
- Compteur des modifications des deux couches dans `Appliquer (n)` ; bouton
  grisé à zéro. Les garde-fous du mode démonstration sont conservés.
- Fenêtre 1280×720 prise en charge : espacements et instructions compacts,
  commandes accessibles, grille étendue défilante.
- Captures de démonstration et diagnostics reproductibles à trois facteurs DPI
  via `tools/verify_visual.ps1`, sans modifier les réglages Windows.
- L'autotest force le dessin d'une fenêtre masquée avant de mesurer les légendes
  et retourne un échec si une vérification ou une capture échoue.
- Aucun changement de protocole, transport, service USB ou séquence d'écriture.
  Aucune écriture matérielle réalisée pour ces corrections visuelles.

### English

- Keyboard legends use a single text run without painter scaling or
  justification; each key reduces its font size when needed. `BACKSPACE`,
  `Down` and `Alt gr` stay intact at 100%, 125% and 150% scale factors.
- Light gray legends remain top-left; remapping dots remain top-right.
  Selected keys use black/white in light mode and white/black in dark mode,
  with their contrast ratio checked.
- The AZERTY assignment grid displays the literal `1&` instead of treating
  the ampersand as a Qt keyboard mnemonic.
- An accessible bottom-left gear opens About.
- Connection state is separate from activity messages: Not connected (gray),
  Connected · firmware version (green), Error (red). Demo mode does not claim
  a real device connection.
- `Apply (n)` counts pending changes across both layers and stays disabled at
  zero. Demo mode safety restrictions remain in place.
- The 1280×720 layout uses compact spacing/instructions and keeps fixed
  controls accessible; extended keys remain scrollable.
- Reproducible demo screenshots and geometry checks at three DPI factors are
  available through `tools/verify_visual.ps1`, without changing Windows settings.
- The self-test forces hidden windows to render before measuring legends and
  reports a failure when a check or screenshot fails.
- No protocol, transport, USB service or write-sequence changes. No hardware
  configuration was written during this visual revision.

## 0.6.0 — 2026-11-13

### Français

Première interface PySide6 de remappage défaut/Fn : profils locaux, sauvegardes
complètes, import/export, restauration confirmée et séquence complète du site.
Application Windows autonome hors ligne, identité non officielle et logo original.

### English

First PySide6 default/Fn remapping interface: local profiles, full backups,
import/export, confirmed restoration and the complete site configuration sequence.
Standalone offline Windows application with unofficial branding and original logo.
