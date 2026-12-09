# Rapport SmartFarm 1.1.0 · HTTP, HTTPS, MQTT et OTA

## Modifications et déploiement

Le serveur HTTPS reste en service sur **smartfarm-triplej509.local:8443**. Le lanceur PowerShell propose aussi HTTP sur 8000 avec activation explicite sur un sous-réseau privé autorisé. Les deux modes utilisent la même application et SQLite. Les codes et les identifiants d’appareil sont liés au mode. Le binaire préserve le profil HTTPS existant et demande une configuration explicite pour HTTP local. Le mode sécurisé ne se replie vers aucun transport en clair.

Le portail garde trois champs principaux et masque les réglages Django et MQTT. La configuration locale propose **192.168.20.191:1883** et les trois topics historiques. Les topics propres à la carte utilisent **smartfarm/v1/devices/**. Le firmware émet un identifiant stable par relevé. Django accepte le même identifiant par REST et via son processus MQTT et ne crée qu’un seul relevé. La réception MQTT doit utiliser un compte dédié et des ACL qui isolent les appareils. Le relais donne priorité à OFF pendant la fenêtre de conflit et ignore les messages conservés rejoués à la souscription. Une autorisation ON MQTT est brève et doit être renouvelée par des commandes fraîches. Le flux de banc Node-RED est livré désactivé.

Le catalogue OTA est réservé à l’administrateur. Le firmware vérifie la signature ECDSA de distribution et une autorisation signée liée à la carte, à la demande et à un défi aléatoire. Ces vérifications s’appliquent même en mode HTTP. Le téléchargement écrit le slot inactif et ne sélectionne ce slot qu’après contrôle du SHA-256 et validation de l’image par le SDK. La confirmation applicative attend le stockage, le SEN66 et le contact avec Django en maintenant le relais à l’état sûr. Une version déjà confirmée pour une carte peut être sélectionnée dans son historique. Une notification MQTT pourrait réveiller l’interrogation du serveur, mais cette version interroge Django et réserve l’autorisation au canal OTA signé. [Documentation Espressif sur les états OTA](https://docs.espressif.com/projects/esp-idf/en/release-v5.5/esp32/api-reference/system/ota.html)

## Matériel

| Vérification | Résultat |
| --- | --- |
| Carte de COM16 | ESP32-D0WD-V3, révision 3.1 |
| Flash | 4 194 304 octets |
| Partitions | app0 et app1 de 1 310 720 octets chacune. NVS de 20 480 octets et otadata de 8 192 octets. |
| Binaire 1.1.0, build 10100 | 1 213 152 octets. Marge de 97 568 octets par slot. |
| Première installation OTA | Téléversée par USB sur app0 et vérifiée. app1 et la table de partitions préservées. |
| Réglages et démarrage | NVS comparée à la sauvegarde avant redémarrage. Le journal série indique que le firmware a commandé OFF au démarrage. |

La compilation active le rollback d’application et le firmware diffère la confirmation du nouveau démarrage. Un changement de slot provoqué par une mise à jour reste à vérifier sur la carte. Toute nouvelle image doit tenir dans 1 310 720 octets avec le partitionnement actuel.

## Tests terminés

- 157 tests Django existants ont réussi sur la copie migrée. Trois tests ont couvert le cloisonnement du mode HTTP local, la déduplication entre REST et MQTT et le cycle OTA côté serveur. Le dernier passage ciblé a réussi dix tests avec la suite de provisionnement.
- HTTP sur 8000 et l’annonce locale mDNS ont fonctionné sur le banc isolé. HTTPS sur 8443 a fonctionné avec le certificat approuvé. Le site déployé a accepté son nom et son autorité, et rejeté un mauvais nom ainsi qu’une autorité inconnue.
- Le client Paho a échangé avec un broker de banc au niveau protocole, en MQTT clair puis sous TLS. L’import a enregistré une seule mesure malgré deux livraisons.
- La fonction Node-RED a été exécutée sur des entrées Modbus simulées. Un ancien ON n’est pas rejoué au redémarrage ou à la reprise. Le renouvellement frais et OFF ont été vérifiés.
- Le vrai binaire signé a été importé dans la base de test. Les tests OTA côté serveur ont vérifié le rejet d’une image altérée, la signature liée au défi, l’accès au téléchargement et la reprise de progression.
- Les deux migrations sont en service. La base active contient toujours **12 499 relevés**. Le retour à la migration IoT 0002 a été répété en copie avec intégrité SQLite et contrôle Django.

## Tests matériels en attente

La carte reste à associer au Wi-Fi. Les deux modes sur l’ESP32, l’OTA réussi, l’interruption réseau ou alimentation, le rejet d’une image sur la carte, le changement automatique de slot et la conservation logique des réglages après un véritable OTA restent à valider. Le broker de l’installation, Node-RED, le HMI et Modbus étaient déconnectés. Les essais sur les flux actifs, la mesure SEN66 et les contacts du relais restent à faire sur banc, contacts de puissance libres.

## Sauvegarde

La sauvegarde privée est **%LOCALAPPDATA%\SmartFarm_DualOTA_20261127_024349**. La restauration a vérifié 10 017 entrées, SQLite, Django et la comparaison de la flash de 4 Mio avec la carte. Les points sont **01-confiance-ota**, **02-version-validee** et **03-avant-deploiement**. Les journaux détaillés restent dans ce dossier. La clé privée de distribution reste dans la sauvegarde et le site utilise la clé de contrôle séparée.

- [Guide de démarrage, association, MQTT et OTA](utilisateur/SmartFarm_HTTP_HTTPS_MQTT_OTA.md)
- [Procédure de retour arrière](../ROLLBACK.md)

