# SmartFarm — Rapport de livraison IoT

Version 1.0 · 26 novembre 2026 · Branche feature/iot-smart-provisioning

## État de livraison

L’ESP32 peut configurer son Wi-Fi et son serveur par un portail local, sans recompilation des paramètres. Le provisionnement inclut le bouton GPIO27, l’AP protégé, la NVS, les réinitialisations distinctes et la reconnexion progressive. Django fournit Mes appareils IoT, les accès individuels, les codes temporaires, l’état par heartbeat, les permissions par bâtiment et l’historique. La ventilation manuelle et automatique reste disponible avec le relais et l’hystérésis existants.

Le firmware de démonstration met la sortie relais au niveau haut (OFF) au démarrage et pendant la configuration. Le superviseur coupe l’activation en cas de perte Wi-Fi, de perte de dialogue ou de faute détectée. Le profil de démonstration suppose des contacts de puissance libres. La politique de sûreté d’une ventilation agricole réelle reste à définir selon la charge.

## Protection du projet

- Sauvegarde initiale : %LOCALAPPDATA%/SmartFarm_Backup_2026-11-26_03-53-42.
- Restauration indépendante : %LOCALAPPDATA%/SmartFarm_Validation_2026-11-26_03-53-42/projet. SHA-256 vérifié pour 7 513 fichiers, contrôle SQLite et git fsck réussis.
- Copie SQLite récente et sauvegardes Git : %LOCALAPPDATA%/SmartFarm_Donnees_2026-11-26_04-07-15. La migration iot.0002 a été vérifiée sur une copie distincte (12 499 relevés SEN66, 33 mesures historiques et 59 commandes conservés). La base active de TP2 reste séparée afin de servir le code TP2.
- Aucun push, téléversement ou achat. Le dossier TP2 reste distinct du worktree IoT. Les paquets Git sont décrits dans restauration/PHASES.md et les procédures bases dans le fichier ROLLBACK.md à la racine.

## Vérifications

- Django : 157 tests réussis sur une base de test indépendante. 20 tests IoT ciblés réussis, contrôle Django sans erreur et aucun changement de migration en attente.
- Simulation HTTPS avec données fictives : certificat inconnu rejeté, appareil associé, six mesures reçues, ordre ON exécuté et accusé, reprise OFF après une coupure simulée de 16 secondes.
- Interface Chromium locale : navigation, formulaire d’ajout, code masqué, fiche, demande de confirmation et contrôle à 390 px.
- Compilation : ESP32-WROOM-DA Module et ESP32 Dev Module, cœur Espressif 3.3.12 et partition Default 4MB with spiffs. La taille et la RAM mesurées sont dans les journaux de compilation.
- Découverte : zeroconf 0.154.0 installé dans un environnement temporaire. L’annonce a été créée, enregistrée et arrêtée sur la boucle locale. La découverte entre appareils reste à vérifier sur le réseau réel.
- Word/PDF : export depuis les fichiers Word, validation des 14 pages du manuel et 9 pages du guide. Les captures Django sont réelles avec données fictives. Les schémas de câblage et le portail illustré sont des maquettes.
- L’erreur de signature du middleware de portail lors du premier build et la vérification de redirection du test Django ont été corrigées.

## Dépendances et reprise

Python 3.12, Django 5.2.19 et DRF 3.16.1. Option mDNS : zeroconf 0.154.0 et sa dépendance ifaddr. Arduino CLI 1.5.1, ArduinoJson 7.4.3, Sensirion I2C SEN66 1.3.1 et Sensirion Core 0.7.3. Le portail s’appuie sur les bibliothèques du cœur ESP32.

Sur un environnement Python du worktree, installez requirements.txt, migrez une copie ou une base neuve, puis démarrez Django par `python manage.py run_iot_tls --host <IP-du-PC> --port 8443 --cert serveur.pem --key serveur.key`. Le manuel couvre la création du certificat et de l’autorité de confiance. Installez requirements-discovery.txt et ajoutez `--advertise smartfarm.local` pour le service de découverte sur un réseau compatible.

Le code final est dans firmware/SmartFarmESP32/SmartFarmESP32.ino. Après réception de la carte, décompressez SmartFarm_Firmware_1.0.0.zip. Choisissez le dossier correspondant à la référence physique, puis consultez les commandes de téléversement et les sommes SHA-256 dans l’archive. Le guide technique documente aussi Arduino IDE.

## Documents historiques

| Fichier | Rôle |
| --- | --- |
| DOCUMENTATION_TECHNIQUE.pdf | Architecture Django, modèles, routes et interactions du projet scolaire initial. |
| GUIDE_UTILISATEUR.pdf | Démarrage et opérations usuelles, dont le dashboard, les équipements et le simulateur. |
| RAPPORT_FINAL.pdf | Synthèse du développement, des tests initiaux et des limites du projet scolaire. |

Les trois PDF sont rétablis dans Documentation_PDF sur la branche dédiée avec leurs octets d’origine. Leur état indexé dans TP2 a été conservé. Les deux nouveaux guides sont dans technicien et utilisateur.

## Suite matérielle et traçabilité

Vérifier avec la checklist tests/Validation_materielle.md le modèle réel de carte, les niveaux GPIO, l’état du relais pendant le reset, le capteur et la connexion sur le réseau cible. Le serveur HTTPS en mode local est un serveur de démonstration. Le profil protégé et le déploiement commercial exigent une configuration du proxy, des certificats et des droits adaptée au site.

Consultez Inventaire.txt pour les fichiers et le journal Git de la branche pour les points de phase. Les exclusions et références internes préexistantes sont conservées. Les fichiers de reprise publiables excluent la base, l’en-tête local privé et les clés.

## Vérification de la copie permanente

- Dossier permanent : C:\Users\Pro\SmartFarm_1.0. Consultation et test de la sonde HTTPS réussis depuis ce dossier, avec validation du certificat TLS de test.
- Code, configurations de référence et firmware identiques au commit e82ac55. L’environnement Python dédié a été installé à partir des roues locales. Python MSYS2 UCRT64 3.12 est le prérequis système sur ce PC.
- Reconstruction des migrations sur une base vierge testée. La copie de la base existante contient 12 499 relevés SEN66, 33 mesures historiques et 59 commandes. SQLite a confirmé son intégrité. La suite de 157 tests a réussi en 214,761 s dans une base de test distincte, avec empreinte inchangée pour la base de travail de la copie.
- Manuel technique complété, 18 pages. Guide utilisateur précisé, 9 pages. Les captures annotées et les exports Word et PDF ont été vérifiés. Les guides mis à jour et les commandes de DEMARRAGE.md sont propres à cette copie permanente.
- Les binaires, les roues et les guides sont vérifiables avec installation/SHA256.txt. Les essais avec l’ESP32 et le réseau cible suivent la checklist physique.
