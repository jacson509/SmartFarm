# SmartFarm — Suivi d’avancement

## 26 novembre 2026 — Protection et référence

- Branche de travail au démarrage : tp2-integration-iot, commit 9c82866. État sauvegardé : 38 fichiers suivis modifiés, trois suppressions de PDF déjà indexées et 36 fichiers non suivis.
- Sauvegarde privée : %LOCALAPPDATA%\SmartFarm_Backup_2026-11-26_03-53-42. Restauration de validation : %LOCALAPPDATA%\SmartFarm_Validation_2026-11-26_03-53-42\projet. Les droits de chaque dossier de premier niveau ont été limités au compte Windows qui a effectué l’opération.
- SHA-256 identique pour les 7 513 fichiers sur le projet, la sauvegarde et la restauration. 3 260 dossiers vérifiés. Git fsck réussi. SQLite : contrôle d’intégrité réussi et aucune erreur de clé étrangère. La copie contient 12 499 relevés SEN66, 33 mesures historiques ordinaires et 59 commandes.
- Outils disponibles : Python 3.12.7, Django 5.2.19, DRF 3.16.1, Git 2.53.0, Arduino CLI 1.5.1.
- ESP32 Espressif 3.3.12, ArduinoJson 7.4.3, Sensirion I2C SEN66 1.3.1, Sensirion Core 0.7.3, WiFiManager 2.0.17. Le log historique esp32da signale 74 % de flash et 15 % de RAM statique. Nouvelle compilation et validation matérielle prévues aux phases suivantes.
- Vérifications Django réussies : check, makemigrations --check --dry-run, migrate --check et 150 tests en 193,261 s sur une base de test indépendante. L’empreinte de db.sqlite3 dans la restauration est inchangée après les tests.
- L’audit de nomenclature a repéré deux règles d’exclusion dans .gitignore et trois références internes sous .git/refs. Préserver ces éléments tant que leur rôle et les conséquences de leur retrait ne sont pas validés. Aucun renommage ni suppression externe.
- La branche feature/iot-smart-provisioning est le point de reprise prévu. Les résultats de test et le paquet Git vérifiable sont conservés dans le dossier de validation.
- Validation du plan attendue avant la première modification fonctionnelle. La carte et l’usage effectif du relais restent à confirmer.

## 26 novembre 2026 — Phase 1

- Plan et politique OFF du relais de démonstration approuvés.
- Développement dans le worktree isolé sur feature/iot-smart-provisioning.
- Snapshot SQLite privé par API de sauvegarde en ligne, vérifié avec integrity_check et foreign_key_check. Fichier %LOCALAPPDATA%\SmartFarm_Donnees_2026-11-26_04-07-15\db.sqlite3.
- Trois PDF historiques rétablis dans la branche dédiée, en attente de décision de conservation. Sources issues de 9c82866.

## Phases 2 à 5

- Firmware avec portail SoftAP, validation de la CA et du nom du serveur en TLS, paramètres persistants, bouton GPIO27 et retour OFF selon la politique du prototype.
- Migration iot.0002 validée sur la copie SQLite récente. Les 12 499 relevés SEN66, 33 mesures et 59 commandes sont présents. La base active de TP2 reste distincte.
- Le module Mes appareils IoT couvre le code à usage unique, l’association, le premier contact, les permissions par bâtiment, les mesures, l’historique, les commandes et la gestion des accès.
- Simulation de l’association et de la reprise via le serveur HTTPS de démonstration. Test de l’assistant sur navigateur de bureau et vue mobile. Les captures utilisent uniquement des données fictives.
- Les points Git de phase sont placés dans le dossier privé de restauration décrit dans documentation/restauration/PHASES.md.

## Livraison 1.0

- Espressif Arduino 3.3.12 et Arduino CLI 1.5.1. ESP32-WROOM-DA Module : 1 163 416 octets de flash. ESP32 Dev Module : 1 162 396 octets. Les deux builds utilisent 53 328 octets de RAM statique et la partition par défaut.
- Suite finale : 157 tests Django et 20 tests IoT ciblés réussis. Simulation avec certificat inconnu rejeté, commande ON accusée, six relevés reçus et OFF après reconnexion. Publication mDNS vérifiée sur la boucle locale.
- Manuel technique de 14 pages et guide utilisateur de 9 pages, Word et PDF. Les guides comportent les procédures, les schémas et les captures annotées vérifiées.
- Checklist physique disponible. Le câblage, le comportement du niveau GPIO au reset, le portail captif sur appareil et la découverte sur le réseau cible seront vérifiés lors de la réception de l’ESP32.
