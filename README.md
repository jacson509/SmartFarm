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
