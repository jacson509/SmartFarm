# SmartFarm

## Provisionnement Wi-Fi et installation d’un appareil

Le firmware 1.0 se configure depuis son point d’accès SmartFarm-Setup. Après le premier téléversement, ouvrez le portail à http://192.168.4.1, renseignez le Wi-Fi et associez la station depuis **Mes appareils IoT**. Le bouton physique entre GPIO27 et GND ouvre ce portail après un appui de cinq secondes.

1. Préparez un environnement Python 3.12, puis installez requirements.txt. Pour la découverte locale, installez aussi requirements-discovery.txt.
2. Sur une base de démonstration indépendante, exécutez `python manage.py migrate` et `python manage.py createsuperuser`.
3. Lancez `python manage.py run_iot_tls --host <IP-du-PC> --port 8443 --cert serveur.pem --key serveur.key`. Préparez le certificat d’autorité à remettre à l’appareil et un certificat de serveur dont le nom couvre l’adresse utilisée.
4. Ouvrez SmartFarm en HTTPS, ajoutez l’appareil et transmettez le code au portail. L'appareil devient disponible après son premier heartbeat authentifié.

Consultez le [manuel technique](documentation/technicien/SmartFarm_Manuel_Technique.pdf), le [guide utilisateur](documentation/utilisateur/SmartFarm_Guide_Utilisateur.pdf) et la [checklist matérielle](documentation/tests/Validation_materielle.md).

Les instructions de lecture du SEN66, de ventilation et de simulation ci-dessous restent applicables. La configuration au moyen de local_config.h et de provision_esp32 décrit le firmware historique.


**Gestion intelligente des élevages** · TP 2, API, partie 2 · Internet des objets, CCNB

SmartFarm surveille un poulailler et une chèvrerie. Les effectifs sont saisis dans les fiches des bâtiments. Un ESP32 transmet les neuf valeurs du SEN66 à Django REST Framework par Wi-Fi et HTTP/JSON sur le réseau local. Le même ESP32 commande le relais de démonstration. Le projet fonctionne avec SQLite, Django et l’interface Web locale.

## Démarrage sur Windows

Depuis PowerShell, à la racine du projet, avec Python 3.12 installé. Le dossier `venv` peut être réutilisé s’il contient un environnement Windows fonctionnel.

```powershell
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py createsuperuser
ipconfig
```

Conservez `db.sqlite3` en place. Les migrations ajoutent les nouveaux champs et tables. Les relevés antérieurs sont marqués **Origine non vérifiée**, car leur provenance n’était pas enregistrée. Utilisez `createsuperuser` une fois pour créer le compte de démonstration ou connectez-vous avec un compte habilité existant.

Démarrez l’interface SmartFarm sur le PC.

```powershell
.\venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Dans `ipconfig`, relevez l’adresse IPv4 de la carte réseau qui relie le PC et l’ESP32. Dans un second terminal, démarrez l’API de l’ESP32 en remplaçant l’adresse d’exemple par celle du PC.

```powershell
.\venv\Scripts\python.exe manage.py run_esp32_server 192.168.1.10
```

Ouvrez [SmartFarm](http://127.0.0.1:8000/) sur le PC. Sur le réseau Wi-Fi, le serveur dédié expose uniquement les routes de transmission de relevés, de récupération des commandes et d’accusé de réception de l’ESP32. Au besoin, autorisez le port TCP 8000 pour le sous-réseau local dans le pare-feu Windows. Un réseau invité peut isoler les appareils entre eux.

Après un changement de Wi-Fi, vérifiez le nom du réseau, le mot de passe et l’IPv4 du PC. Si ces valeurs ont changé, modifiez `local_config.h` et téléversez de nouveau le sketch sur l’ESP32. Relancez aussi `run_esp32_server` avec la nouvelle adresse.

Ce serveur est prévu pour un LAN de démonstration de confiance. L’HTTP transporte les identifiants en clair sur ce réseau. Le pilotage physique exige une session protégée par CSRF ou un jeton utilisateur et la permission `actuators.add_actuatorcommand`. La modification du mode de ventilation exige la permission `iot.change_device`.

## Enregistrer les élevages et l’ESP32

1. Dans **Paramètres → Bâtiments**, créez un bâtiment de type **Poulailler** et un de type **Chèvrerie**, ou modifiez vos bâtiments existants. Saisissez les effectifs et, si utile, le groupe d’âge.
2. Dans **Paramètres → Espaces**, ajoutez au moins un espace par bâtiment. Dans **Actionneurs**, créez un actionneur de type **Ventilateur** ou **Système de ventilation** dans l’espace où le relais sera installé. Le relais seul suffit à la démonstration.
3. Relevez les identifiants numériques dans les URL de détail de l’espace et de l’actionneur. Dans un second terminal, utilisez les identifiants de votre installation à la place de `1`.

```powershell
.\venv\Scripts\python.exe manage.py provision_esp32 ESP32-SEN66-01 --space 1 --actuator 1
```

La commande affiche une clé aléatoire une seule fois. Copiez-la directement dans la configuration Arduino locale. Utilisez `--rotate` sans `--space` ni `--actuator` pour produire une nouvelle clé si vous perdez l’ancienne. Ajoutez d’autres ESP32 avec des identifiants et des clés distincts. L’option `--actuator` est facultative pour un appareil dédié aux mesures.

## Configurer le sketch

1. Dans Arduino IDE, sélectionnez la carte ESP32 correspondant à votre matériel et installez le cœur **esp32 by Espressif Systems**, puis les bibliothèques **Sensirion I2C SEN66**, **Sensirion Core** et **ArduinoJson 7**. Les versions utilisées pour le prototype sont SEN66 1.3.1 et ArduinoJson 7.4.3.
2. Dans PowerShell, copiez le modèle de configuration locale.

```powershell
Copy-Item firmware/SmartFarmESP32/config.example.h firmware/SmartFarmESP32/local_config.h
```

3. Renseignez le Wi-Fi, `API_BASE_URL` (l’adresse LAN du PC, sans barre oblique finale), `DEVICE_ID`, `DEVICE_KEY` et `SPACE_ID`. Git ignore `local_config.h`. Le sketch compile également avec le modèle seul, en désactivant les échanges Wi-Fi tant que la configuration locale manque.
4. Ouvrez [le sketch SmartFarmESP32](firmware/SmartFarmESP32/SmartFarmESP32.ino), puis choisissez **Vérifier** et **Téléverser**. Ouvrez le Moniteur série à **115 200 bauds**.

| Équipement | Signal | ESP32 |
|---|---|---|
| SEN66 | SDA | GPIO21 |
| SEN66 | SCL | GPIO22 |
| Relais actif à LOW | Signal | GPIO26 |

Alimentez le SEN66 et le module relais selon leurs spécifications. Respectez les niveaux logiques compatibles et la masse commune selon le câblage de vos modules. Le firmware met GPIO26 au niveau haut lors de l’initialisation pour désactiver le relais actif à LOW. Consultez le branchement et le pilote de référence Sensirion pour votre version de module. [Bibliothèque Arduino SEN66](https://github.com/Sensirion/arduino-i2c-sen66) · [Fiche technique SEN6x](https://sensirion.com/media/documents/FAFC548D/693FBB15/PS_DS_SEN6x.pdf)

## Vérifier les mesures SEN66

1. Démarrez Django, allumez l’ESP32 et vérifiez dans le Moniteur série les messages **Wi-Fi connecté** et **SEN66 démarré**.
2. Vérifiez la lecture environ toutes les trois secondes. Les canaux encore indisponibles pendant le démarrage peuvent apparaître comme tels. Attendez leur stabilisation et comparez les valeurs du Moniteur série avec **Tableau de bord → SEN66 · physique**.
3. Cherchez le message **Relevé enregistré par SmartFarm** et une réponse HTTP 201 sur `/api/v1/iot/measurements/` dans le terminal Django. Dans **Historique**, filtrez sur l’ESP32 et le bâtiment pour confirmer l’écriture en base, l’heure de réception et les valeurs.
4. Testez les périodes **24 heures** et **7 jours**. Si vous lancez le simulateur, sélectionnez **Simulation** pour afficher ses courbes. Les nouvelles mesures du simulateur restent dans cet historique.

| Valeurs | Unités |
|---|---|
| Température et humidité | °C et % |
| PM1.0, PM2.5, PM4.0 et PM10 | µg/m³ |
| VOC Index et NOx Index | Indices sans unité |
| CO₂ | ppm |

Le SEN66 ne fournit pas de mesure directe de NH₃. La qualité de l’air affichée correspond au niveau le plus élevé des seuils configurés pour les mesures d’air disponibles. **Sans seuil** indique une mesure disponible qui attend une règle. **Données indisponibles** indique un canal absent ou un relevé périmé. Configurez les seuils par bâtiment selon le groupe d’animaux et les recommandations applicables. Les seuils haut et bas peuvent être configurés pour une même mesure, chaque seuil critique étant au-delà de son seuil d’attention.

## Vérifier le relais

1. Alimentez le module relais avec son signal sur GPIO26. Gardez ses contacts de puissance libres pour cette démonstration et observez son voyant ou son clic. Au démarrage, confirmez l’état OFF dans le Moniteur série.
2. Connectez-vous dans SmartFarm. Vérifiez le mode **Manuel** sur le tableau de bord ou la page **Actionneurs**. Cliquez sur **Activer**. Observez la demande **En attente**, puis le voyant ou le clic, le message série `Commande … GPIO26 ON` et le statut **Exécutée** avec **Relais rapporté ON**.
3. Cliquez sur **Désactiver** et vérifiez le retour physique à OFF et l’accusé de réception dans SmartFarm. L’ESP32 confirme le niveau GPIO. Le voyant ou le clic permet de vérifier le module sur place.
4. Éteignez l’ESP32 après le retour à OFF, puis envoyez une commande. Après environ 15 secondes, l’interface indique **ESP32 hors ligne**. Laissez l’ESP32 éteint jusqu’à ce que la commande passe d’**En attente** à **Expirée**, environ 45 secondes après sa création. Au redémarrage, vérifiez que cette commande ne s’applique plus.
5. Pour essayer le mode automatique, associez un relais et renseignez deux seuils CO₂ et l’intervalle minimal dans **Paramètres → ESP32 et modes de ventilation**. Le backend demande ON au seuil haut, OFF au seuil bas et conserve l’état entre les deux. Il évalue les nouvelles mesures physiques et impose au moins 30 secondes entre les commandes, avec une valeur proposée de 60 secondes. Le mode manuel est celui de la démonstration par défaut.

## Schéma d’architecture

```mermaid
flowchart LR
    sen66["Sensirion SEN66"] -->|"I²C · neuf valeurs"| esp32["ESP32"]
    esp32 -->|"GPIO26 · actif à LOW"| relay["Relais"]
    esp32 <-->|"Wi-Fi · HTTP/JSON · relevés, commandes et accusés"| django["Django · API REST et interface Web"]
    django <-->|"Relevés et file de commandes"| sqlite[("SQLite")]
    browser["Navigateur SmartFarm"] <-->|"Tableau de bord, historique et ON/OFF"| django
    simulator["Simulateur de température et d’humidité"] -->|"Mesures marquées Simulation"| django
```

L’ESP32 lit le SEN66 sur I²C et envoie les valeurs au backend. Django valide la clé, l’appareil et son espace, puis enregistre les valeurs et leur heure de réception. Le tableau de bord actualise les cartes et le statut environ toutes les trois secondes. Le graphique utilise la période, le capteur et la mesure sélectionnés. L’historique conserve les relevés quand l’ESP32 est hors ligne.

Une demande depuis le navigateur crée une commande en attente dans SQLite. L’ESP32 interroge Django environ toutes les 1,5 seconde. Il conserve le dernier identifiant de commande accepté en mémoire persistante pour éviter de l’exécuter à nouveau après une réponse perdue ou un redémarrage. Après la tentative sur le GPIO, il renvoie l’état lu et le résultat. Django affiche l’état du relais et le statut de la commande séparément.

## API du TP2

| Méthode et route | Authentification | Fonction |
|---|---|---|
| `POST /api/v1/iot/measurements/` | Clé ESP32 | Enregistre un relevé, HTTP 201 |
| `POST /api/v1/iot/actuators/{id}/commands/` | Session + CSRF ou jeton avec permission | Accepte `{"command":"ON"}` ou `{"command":"OFF"}` |
| `GET /api/v1/iot/devices/{device_id}/commands/next/?relay=OFF` | Clé ESP32 | Actualise la présence et renvoie la commande en attente ou `{"command":null}` |
| `POST /api/v1/iot/devices/{device_id}/commands/{id}/ack/` | Clé ESP32 | Accepte un objet tel que `{"success":true,"relay":"ON"}` |

L’ESP32 envoie `X-Device-ID` et `X-Device-Key`. Un relevé contient `device_id`, `space_id`, `relay` et les clés `temperature`, `humidity`, `pm1`, `pm25`, `pm4`, `pm10`, `voc`, `nox` et `co2`. Les canaux indisponibles ont la valeur `null`. L’API exige au moins un canal numérique valide. Les jetons utilisateurs peuvent être obtenus via `POST /api/v1/auth/token/` et utilisés dans `Authorization: Token <jeton>`.

Une commande physique porte un UUID et expire après 45 secondes. Une demande identique pendant l’attente récupère le même UUID. Une demande opposée pendant l’attente renvoie HTTP 409. La réception par l’ESP32 laisse le statut à `PENDING`. Un accusé valide le fait passer à `EXECUTED` ou `FAILED`. Une commande expirée reste `EXPIRED`, même si un accusé arrive tard. Les commandes locales historiques restent consultables.

## Tests et repères dans le code

```powershell
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\venv\Scripts\python.exe manage.py test
.\venv\Scripts\python.exe manage.py test apps.iot
```

Les tests utilisent une base temporaire. Le scénario logiciel couvre l’authentification, les mesures des neuf canaux, la séparation des origines, ON/OFF, l’accusé répété, l’expiration et les règles CO₂. Les étapes physiques ci-dessus vérifient le montage.

| Phase | Fichiers | Vérification |
|---|---|---|
| Audit et sauvegarde | Dépôt et base SQLite | Bundle Git vérifié et état local sauvegardé |
| Élevages et migrations | `apps/facilities/`, migrations | Comparaison des lignes avant et après migration, formulaires historiques |
| API IoT | `apps/iot/api.py`, `services.py`, `management/` | Clés, rotation, permissions, association appareil-espace et validation |
| Sketch HTTP | `firmware/SmartFarmESP32/` | Compilation pour ESP32 Dev Module |
| Mesures et origine | `apps/iot/models.py`, `apps/sensors/`, `apps/simulator/` | Neuf valeurs, historique, source et périodes |
| Relais | `apps/actuators/`, `apps/iot/`, sketch | ON/OFF avec ESP32 simulé, accusés, expiration et hystérésis |
| Interface | `apps/dashboard/`, `templates/`, `static/` | Navigation et affichage dans Edge sur ordinateur et à 390 px |
| Documentation | `README.md`, `apps/iot/tests.py` | Procédures pour confirmer le SEN66 et le relais sur le montage |

Le simulateur de température et d’humidité reste disponible sur `/simulator/`. Il demande un bâtiment, un espace, un capteur classique actif et un intervalle de cinq secondes ou plus. À un port différent de 8000, adaptez `SMARTFARM_API_BASE_URL` dans l’environnement du serveur pour ses appels locaux. Les fonctions classiques restent accessibles depuis **Paramètres**, **Capteurs**, **Historique** et **Actionneurs**.
