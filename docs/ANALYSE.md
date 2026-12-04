# Application Tryhard hors ligne — résultat de la phase 1

**Document historique de la phase 1.** La phase 2 est maintenant livrée : codec,
transport restreint, lecteur CLI et tests. Les instructions actuelles figurent
dans [LECTURE-SEULE.md](LECTURE-SEULE.md). Les interdictions de la section
« Interdit » de `PROTOCOL.md` prévalent sur les étapes envisagées ci-dessous.

Le protocole peut être étudié à partir des ressources publiques du site. L'identité du modèle, les échanges d'identification, les lectures des couches et les constructeurs d'écriture sont retrouvés. Le catalogue détaillé figure dans [PROTOCOL.md](PROTOCOL.md).

**Aucun rapport HID n'a été envoyé. Aucune application de configuration n'a encore été implémentée.** Seule la présence du périphérique et de ses interfaces a été consultée dans Windows. Aucune configuration matérielle ni sauvegarde d'origine n'a été lue ou créée.

## Résultats concrets

- Modèle du catalogue : `SXZ66KEYHEARGB`, « Clavier magnétique 65% ».
- VID/PID du site et du périphérique présent : `2E3C:C365`.
- Interface propriétaire candidate : `MI_02`, filtre du site `usage_page=FF1B`, `usage=0091`.
- Rapport usuel : identifiant 1 et charge utile de 63 octets.
- Lecture des couches par `18/80` et `18/82` ; écriture par `18/00` et `18/02`.
- L'éditeur du site écrit une table complète de 528 octets pour chaque couche, pas seulement la touche sélectionnée.
- Les fonctionnalités optionnelles sont guidées en partie par des indicateurs du firmware ; elles ne sont pas confirmées pour votre exemplaire.
- Les cinq profils de l'interface ne prouvent pas l'existence de cinq mémoires embarquées. Le site possède aussi des profils logiciels en stockage local.

## Choix technique retenu pour la suite

Python + PySide6 + hidapi, puis construction Windows avec PyInstaller.

PySide6 permet une interface native française/anglaise et des thèmes clair/sombre, sans moteur de navigateur ni serveur local. hidapi permet de sélectionner l'interface fournisseur par son chemin, plutôt que d'ouvrir arbitrairement la première interface clavier. La distribution embarquera l'interpréteur, Qt, le module HID et toutes les ressources : aucune installation Python ni connexion réseau requise sur le poste d'utilisation.

La préparation des dépendances et du build peut nécessiter Internet sur le poste de développement ; l'application distribuée n'aura aucun besoin réseau. Il faudra vérifier ce point sur le binaire exécuté, connexion coupée et par observation des accès réseau. Ne pas embarquer le site comme application : son HTML contient un chargement d'analyse Baidu et ses scripts vérifient des firmwares en ligne.

Structure envisagée, non encore créée :

```text
src/tryhard_local/
  protocol/       # Trames pures, décodeurs, capacités, contrôle des pages
  transport/      # Énumération et échanges hidapi, commandes autorisées explicitement
  storage/        # config.json unique, import/export, sauvegardes originales
  services/       # Lecture, comparaison, préparation d'un essai, restauration
  ui/             # PySide6, clavier graphique, traductions et thèmes locaux
tests/            # Tests du protocole sans appareil, captures de référence anonymisées
build.ps1         # Build reproductible Windows avec dépendances préparées localement
```

Les préférences, la langue, le thème et les cinq profils logiciels partageront un seul `config.json`. Les exports demandés par l'utilisateur et sauvegardes originales seront des documents distincts. Charger ou éditer un JSON ne déclenchera aucun échange matériel.

Dans la première version, la connexion et le changement d'onglet ne devront jamais appliquer un profil. Le service de lecture n'exposera qu'une liste explicite de requêtes de lecture documentées. L'affichage du protocole inconnu ou d'une capacité absente désactivera les commandes concernées. Les opérations d'application et de restauration seront séparées et demanderont une validation du contenu concret à envoyer.

## Méthode de confirmation du protocole

1. Conserver l'instantané du site téléchargé, les SHA-256 et les captures existantes. Cette étape est réalisée.
2. Énumérer les interfaces et lire le descripteur HID ; vérifier taille, usage, report ID et identité. La liste PnP est vérifiée, le descripteur ne l'est pas encore.
3. Développer le codec hors périphérique, puis un lecteur limité aux requêtes identifiées. L'identification et la lecture nécessitent des rapports OUT de requête ; elles ne doivent inclure aucune commande de modification de configuration.
4. Lire le produit, le firmware et les capacités, puis les deux couches et les sections supportées. Construire une sauvegarde brute vérifiée. Cette étape n'a pas commencé.
5. Utiliser USBPcap/Wireshark pour comparer les requêtes, les réponses et les délais, sans changer de réglage lors de la première capture. Le site peut déclencher des écritures via ses événements : ne pas qualifier aveuglément une session de connexion au site de « lecture seule ».
6. Après sauvegarde et validation explicite de l'utilisateur seulement, capturer un essai isolé de remappage puis le retour à la valeur sauvegardée. Séparer les captures de remappage, profil, RGB, activation et SOCD ; une seule variable à la fois.
7. Documenter les réponses réelles dans `PROTOCOL.md`, ajouter des tests de décodage et de réassemblage des pages, puis seulement activer l'écriture correspondante dans l'application.

## Capture USB à préparer, sans la lancer pour l'instant

Sous Windows, Wireshark s'appuie sur USBPcap pour observer les transferts USB. Repérer le contrôleur portant le clavier et cibler son adresse USB dans la capture. Les adresses peuvent changer après une reconnexion. Conserver les descripteurs et les transferts de contrôle aussi bien que les rapports d'interruption ; ne pas filtrer les seules entrées clavier standard.

Pour chaque essai autorisé, noter : version du firmware, interface, état initial, couche, touche physique, affectation avant/après, moment d'Appliquer, réponse, relecture et résultat de restauration. Enregistrer chaque séquence dans un fichier `.pcapng` séparé. Une capture USB peut contenir les frappes ; éviter les saisies personnelles pendant l'enregistrement.

La capture et le site officiel ne seront nécessaires qu'à l'analyse et aux essais validés. Ils ne feront pas partie des dépendances de l'application finale.

## Résultats vérifiés sans clavier

`node analysis/check_vectors.cjs` vérifie six scénarios extraits du JavaScript avec un transport fictif. Les tailles de rapports, préfixes, pages, remplissage et position d'une affectation synthétique sont contrôlés. Les tables d'écriture produisent chacune 10 trames. Aucun appel système HID n'est possible dans ce transport.

Ces vérifications fournissent des vecteurs de départ pour les futurs tests Python ; elles ne sont pas des tests de compatibilité avec le firmware. Les délais, acquittements, pages manquantes/dupliquées, réponses tronquées, capacités, identité incorrecte et restauration restent à tester dans le futur codec.

La suite immédiate sera le codec et la lecture seule avec sauvegarde de l'état actif. L'écriture restera bloquée jusqu'à validation d'un essai précis. Il n'y a pas encore d'EXE à lancer.
