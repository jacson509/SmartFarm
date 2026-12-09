# Démarrer, connecter et mettre à jour SmartFarm

## Démarrage

Depuis le dossier du projet, exécute **.\Demarrer-SmartFarm.ps1** et choisis le mode correspondant à l’ESP32.

- **HTTPS sécurisé** écoute sur 8443. Le navigateur et la carte doivent approuver l’autorité du site. MQTT utilise TLS et propose le port 8883. Si la connexion TLS échoue, REST continue.
- **HTTP local** écoute sur 8000. Saisis explicitement le sous-réseau privé autorisé. Les identifiants HTTP et les messages MQTT sur 1883 transitent en clair.
- Pour importer MQTT dans Django, fournis un fichier privé au lanceur avec son compte MQTT. Vérifie que les ACL du broker réservent à chaque carte ses propres topics d’écriture. Ce compte ne doit lire que les topics de télémétrie et d’état.

~~~powershell
.\Demarrer-SmartFarm.ps1 -Mode HTTPS
.\Demarrer-SmartFarm.ps1 -Mode HTTP -TrustedNetwork 192.168.56.0/24 -InterfaceAlias 'Ethernet 4'
.\Demarrer-SmartFarm.ps1 -Mode HTTPS -MqttConfig 'C:\DossierPrive\mqtt-secure.json'
~~~

L’exemple HTTP vise uniquement l’interface VirtualBox isolée du banc. Dans les deux modes, Django utilise le même fichier **db.sqlite3**. Voici la forme du fichier privé MQTT. Remplace le nom du broker, son certificat et le compte par ceux de l’installation. N’active la confirmation des ACL qu’après leur vérification.

~~~json
{
  "mode": "secure",
  "host": "broker.smartfarm.local",
  "port": 8883,
  "ca": "C:/DossierPrive/broker-ca.pem",
  "username": "smartfarm-ingest",
  "password": "à renseigner",
  "publisher_acl_verified": true
}
~~~

## Association et configuration

1. Génère un code de dix minutes dans **Mes appareils IoT** en utilisant le mode du serveur que tu veux associer. Si la carte existe et que tu changes de mode, utilise le renouvellement d’accès depuis sa fiche.
2. Rejoins **SmartFarm-Setup** grâce à l’étiquette ou au QR, puis ouvre **http://192.168.4.1**. Reste sur ce Wi-Fi même si ton téléphone indique qu’Internet est indisponible.
3. Choisis ton Wi-Fi, saisis son mot de passe et colle le code. Pour passer en HTTP, sélectionne **HTTP local** dans **Configuration avancée** puis confirme le choix du réseau privé. Laisse l’adresse Django vide pour la découverte. Pour changer uniquement de Wi-Fi tout en gardant le même serveur et le même mode, laisse le code vide.
4. Dans **Configuration avancée**, tu peux aussi régler l’adresse Django, HTTPS et son certificat, ainsi que l’activation de MQTT, le broker, ses identifiants et ses topics. En HTTPS, configure le nom et le certificat d’autorité du broker pour MQTT TLS.
5. Appuie sur **Connecter mon appareil**, attends la confirmation, puis reviens à ton Wi-Fi habituel.

La configuration locale propose **192.168.20.191:1883**, **air/qualite/mesures**, **air/qualite/relais/etat** et **air/qualite/relais/commande**. Active les topics historiques pour une seule station. Chaque appareil possède aussi **smartfarm/v1/devices/<identifiant>/...**. Les métadonnées de ce nouveau flux permettent d’identifier les mesures, tandis que le payload historique reste au format des mesures de la station.

## Node-RED, HMI et Modbus

Importe **node-red/smartfarm-banc-mqtt-hmi.json** pour les essais. Le flux est livré désactivé. Vérifie l’adresse du serveur Modbus et le registre **4x-21** à l’offset **20**. Le banc journalise l’état publié par la carte. Vérifie le registre de retour d’état propre à ton HMI avant de l’y relier.

Teste avec les contacts de puissance du relais libres. Une commande MQTT ON donne une autorisation brève. Le banc la renouvelle quand une transition fraîche a armé la commande et que les lectures Modbus continuent. Une reprise de liaison ne réarme pas un ancien ON. OFF est prioritaire pendant la fenêtre de conflit.

## Mise à jour OTA

1. Le firmware initial doit inclure le client OTA et les deux clés publiques. Une carte qui utilise encore l’ancien firmware demande une première installation USB. Associe-la au serveur, puis vérifie sa version et sa capacité dans **Mes appareils IoT → Mises à jour ESP32**.
2. Prépare **FirmwareBuild.h** dans le sketch avec **SMARTFARM_FIRMWARE_VERSION** et **SMARTFARM_FIRMWARE_BUILD**. Incrémente le numéro de compilation. Compile pour la même carte et utilise le binaire d’application **SmartFarmESP32.ino.bin**.
3. Signe la version avec **release.key**, séparée du serveur. La clé de contrôle de Django, **control.key**, autorise la demande d’une carte précise. Le firmware contient uniquement les clés publiques.

~~~powershell
& .\.venv\bin\python.exe -B .\installation\signer_ota.py C:\DossierPrive\SmartFarmESP32.ino.bin 1.1.1 10101 C:\DossierPrive\release.key --openssl C:\msys64\ucrt64\bin\openssl.exe
~~~

4. Importe le **.bin** et son **.sig**, renseigne la version et le numéro exacts, puis planifie la mise à jour pour un appareil. Actualise l’historique pour voir le téléchargement, le redémarrage et la confirmation.
5. Le firmware écrit dans le slot inactif, vérifie l’intégralité du binaire et confirme le nouveau démarrage après contrôle du stockage, du SEN66 et du contact avec Django. Une version précédemment confirmée pour la même carte peut être sélectionnée dans l’historique pour un retour ciblé.

La carte interroge Django périodiquement. MQTT pourrait à l’avenir accélérer cette interrogation par une notification. L’autorisation reste une demande signée, liée à la carte et validée à chaque interrogation.

