# Configurer un ESP32 SmartFarm

## Ajouter un nouvel appareil

Avant de commencer, prends le téléphone, l’étiquette de l’ESP32 et le mot de passe du Wi-Fi que l’appareil utilisera. Demande à ton administrateur de préparer le serveur SmartFarm pour le site.

1. Branche l’ESP32. Si son réseau de configuration n’apparaît pas, attends le démarrage puis maintiens **le bouton de configuration SmartFarm** cinq secondes. Le bouton **BOOT** de la carte Arduino ne remplace pas ce bouton.
2. Ouvre SmartFarm depuis ton réseau habituel. Dans **Mes appareils IoT**, choisis **Ajouter un appareil**, indique l’identifiant imprimé sur l’étiquette et copie le code d’association. Tu as dix minutes pour l’utiliser.
3. Scanne le QR Wi-Fi de l’étiquette avec l’appareil photo du téléphone et accepte de rejoindre le réseau SmartFarm. Tu peux aussi choisir le réseau indiqué sur l’étiquette dans les réglages Wi-Fi et saisir la clé de l’étiquette. Si le portail ne s’ouvre pas, ouvre [192.168.4.1](http://192.168.4.1/) pendant que tu es connecté à ce réseau.
4. Choisis ton Wi-Fi **2,4 GHz**, saisis son mot de passe et colle le code d’association. Appuie sur **Connecter mon appareil**.
5. Attends le message **Appareil connecté à SmartFarm**. Reviens à ton Wi-Fi habituel et vérifie que l’appareil apparaît en ligne dans SmartFarm.

## Changer de Wi-Fi

1. Attends que l’ESP32 soit démarré, puis maintiens le bouton de configuration cinq secondes.
2. Rejoins le réseau de configuration avec le QR de la même étiquette.
3. Choisis le nouveau Wi-Fi, saisis son mot de passe et **laisse le code d’association vide**. Appuie sur **Connecter mon appareil**.
4. Après la confirmation, reviens à ton Wi-Fi habituel. Le même appareil et ses relevés restent visibles dans SmartFarm. En cas d’échec, l’ESP32 réessaie l’ancien réseau enregistré.

Pour un réseau Wi-Fi masqué, indique son nom dans **Configuration avancée**. Si tu veux passer à un réseau ouvert qui utilise exactement le même nom qu’un réseau enregistré, utilise d’abord **Oublier le Wi-Fi** dans cette section. Cette action conserve l’association.

## En cas de difficulté

| Message ou situation | Que faire |
| --- | --- |
| Le portail ne s’ouvre pas | Vérifie que tu as rejoint le réseau indiqué sur l’étiquette, puis ouvre [192.168.4.1](http://192.168.4.1/). |
| Le Wi-Fi est introuvable | Rapproche l’appareil du routeur. Dans **Configuration avancée**, actualise la liste ou saisis le nom du réseau masqué. Vérifie que le réseau 2,4 GHz est activé. |
| L’appareil ne rejoint pas le Wi-Fi | Vérifie le mot de passe du réseau que tu as choisi. |
| SmartFarm est impossible à vérifier | Demande à ton administrateur de vérifier que le serveur est en ligne et que son adresse HTTPS et son certificat correspondent au site. |
| Le code est refusé | Vérifie l’identifiant de l’appareil sur l’étiquette, puis génère un nouveau code sur SmartFarm. |
| L’heure ne peut pas être vérifiée | Vérifie l’accès au réseau et demande à ton administrateur de vérifier le serveur horaire du site. |

## Préparer un appareil pour le site

1. Configure le serveur SmartFarm avec un nom stable et un certificat HTTPS dont ce nom figure dans le SAN. En local, annonce ce même nom et le port réel via le service mDNS **_smartfarm._tcp**. Le port HTTPS standard est 443. Le serveur de démonstration SmartFarm utilise 8443 par défaut.
2. Pour préparer plusieurs appareils, copie [le profil d’exemple](../../installation/ProvisioningSite.example.h) dans le dossier du sketch sous le nom **ProvisioningSite.h**. Renseigne l’adresse HTTPS et le certificat **public** de l’autorité approuvée. Si le site est isolé, renseigne aussi son serveur horaire. Compile et installe le firmware sur les cartes. Pour une carte déjà installée sans profil, transmets l’adresse et le PEM public par un canal approuvé. Dans **Configuration avancée**, saisis cette adresse et importe ce PEM pendant l’association initiale. Les paramètres validés sont mémorisés.
3. Prépare l’étiquette de chaque carte. Ouvre son moniteur série à **115200 bauds**, sélectionne une fin de ligne et envoie **setup-label** pendant un appui bref sur le bouton relié à **GPIO 27**, carte déjà démarrée. Note l’identifiant, le nom Wi-Fi et la clé dans un emplacement privé.
4. Depuis le projet, lance la commande ci-dessous avec l’identifiant relevé et une destination privée. Saisis la clé à l’invite. Le script utilise la bibliothèque Segno fournie avec SmartFarm et vérifie son empreinte. Le QR encode la clé du point d’accès de cette carte. Imprime-le sur son étiquette avec son identifiant et son nom Wi-Fi.

~~~powershell
& .\.venv\bin\python.exe -B .\installation\etiquette_wifi.py sf-001122334455 "C:\DossierPrive\etiquette-smartfarm.svg"
~~~

Garde l’étiquette avec l’appareil. Elle donne accès au portail lorsque son réseau de configuration est actif. [Format du QR Wi-Fi](https://segno.readthedocs.io/en/stable/api.html#segno.helpers.make_wifi)

