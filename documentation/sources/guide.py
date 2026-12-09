TITLE = "SmartFarm — Guide d’installation et d’utilisation de votre appareil connecté"
SUBTITLE = "Guide de prise en main"
SECTIONS = [
("Avant de commencer", [
("p","SmartFarm vous aide à suivre l’air dans vos bâtiments. La station envoie ses mesures à votre compte. Vous pouvez voir les valeurs récentes, retrouver les anciennes mesures et utiliser les commandes que votre responsable vous a confiées."),
("img","parcours.png|Illustration du parcours d’installation"),
("h","Préparez le nécessaire"),
("steps",["Gardez à portée de main l’étiquette de la station, son alimentation, un téléphone ou un ordinateur et votre accès SmartFarm.","Demandez le nom du Wi-Fi 2,4 GHz, son mot de passe, l’adresse SmartFarm et le fichier de certificat fourni par votre responsable.","Placez la station à l’abri de l’eau et sans obstruer ses ouvertures. Branchez uniquement l’alimentation fournie. Confiez le câblage et toute intervention électrique à un technicien."]),
("p","L’étiquette contient aussi le mot de passe du Wi-Fi temporaire de la station. Gardez-la à proximité, dans un endroit privé."),
]),
("Ouvrir le portail et obtenir le code", [
("img","assistant-ajout-annote.png|Capture réelle · onglet Ajouter un appareil, données fictives"),
("steps",["Alimentez la station. Si son réseau temporaire n’apparaît pas, maintenez le bouton environ cinq secondes.","Ouvrez les réglages Wi-Fi de votre téléphone et choisissez le réseau SmartFarm-Setup indiqué sur l’étiquette. Saisissez le mot de passe de l’étiquette.","Ouvrez le portail proposé par le téléphone. S’il ne s’ouvre pas, tapez http://192.168.4.1 dans le navigateur. Vous pouvez lire l’identifiant sur le portail ou l’étiquette.","Ouvrez SmartFarm sur un deuxième appareil connecté à votre réseau habituel. Sur un seul téléphone, revenez temporairement au Wi-Fi habituel. Dans Mes appareils IoT, choisissez Ajouter un appareil.","Saisissez l’identifiant de la station et un nom facile à reconnaître, puis sélectionnez son bâtiment et son espace. Générez le code. Revenez sur le Wi-Fi temporaire de la station."]),
("p","Le code est valable dix minutes. Gardez la page ouverte ou copiez le code, puis collez-le dans le portail. Si la page ne propose pas la fonction, demandez les droits à votre responsable."),
]),
("Connecter la station à votre Wi-Fi", [
("img","portail.png|Maquette du portail de la station · exemple sans matériel"),
("steps",["Dans le portail, choisissez Rechercher les réseaux, puis sélectionnez le vôtre. Si le réseau est masqué, tapez son nom.","Saisissez le mot de passe de votre Wi-Fi. Utilisez Afficher le mot de passe pour vérifier ce que vous avez saisi.","Saisissez le code d’association. Dépliez Serveur et certificat si nécessaire. Entrez l’adresse HTTPS officielle et chargez le fichier remis par votre responsable.","Appuyez sur Tester et enregistrer. Attendez le message de confirmation. La station éteint ensuite son réseau temporaire.","Reconnectez votre téléphone au Wi-Fi habituel. Retournez à Mes appareils IoT. La fiche indique En ligne après le premier contact. Actualisez la page si nécessaire."]),
("p","Si votre téléphone vous demande de quitter le réseau temporaire faute d’accès à Internet, choisissez de rester connecté. Si votre navigateur signale un certificat inattendu sur l’application SmartFarm, arrêtez-vous et contactez votre responsable."),
]),
("Lire les mesures et utiliser les commandes", [
("img","appareils-bureau-annote.png|Capture réelle · liste des appareils avec données fictives"),
("steps",["Connectez-vous à SmartFarm et ouvrez Mes appareils IoT.","Ouvrez la fiche de votre station. Vérifiez son état et l’heure du dernier contact.","Dans Dernières valeurs, lisez la température, l’humidité, le CO₂ et les autres mesures. Descendez jusqu’à Historique des mesures pour les relevés précédents.","Si votre fiche propose les commandes et que vous êtes autorisé, choisissez l’action souhaitée. Attendez l’état reçu par SmartFarm avant de recommencer."]),
("p","Les mesures partielles apparaissent avec un tiret pour les valeurs manquantes. Pendant une interruption, l’heure du dernier contact vous indique depuis quand les données n’ont pas été mises à jour."),
]),
("Changer de Wi-Fi ou de serveur", [
("img","connexion.png|Illustration · changer de réseau et retrouver sa fiche"),
("steps",["Maintenez le bouton cinq secondes. Connectez-vous au Wi-Fi temporaire de la station et ouvrez son portail.","Pour changer de Wi-Fi, sélectionnez le nouveau réseau et saisissez son mot de passe. Pour garder le même serveur, conservez son adresse et laissez le code vide.","Pour changer de serveur, procurez-vous l’adresse, le certificat et un nouveau code auprès de votre responsable.","Appuyez sur Tester et enregistrer. Après confirmation, reconnectez votre téléphone au Wi-Fi habituel et ouvrez la fiche de la station."]),
("h","Après une coupure électrique"),
("steps",["Rétablissez l’alimentation de la station et du routeur.","Attendez la reconnexion automatique, puis ouvrez la fiche de la station. Si elle reste hors ligne, vérifiez qu’elle retrouve son Wi-Fi."]),
]),
("Bouton voyants et réinitialisations", [
("img","bouton.png|Illustration de principe · bouton de la station"),
("table",["Signal", "Signification si le voyant est installé"],[
["Clignotement lent","La station démarre ou cherche le Wi-Fi."],["Clignotement rapide","Le réseau temporaire de configuration est ouvert."],["Flash bref répété","Le Wi-Fi est connecté. La station attend SmartFarm."],["Allumé fixe","La station communique avec SmartFarm."]]),
("h","Oublier le Wi-Fi"),
("steps",["Maintenez le bouton cinq secondes et ouvrez le portail.","Dépliez Réinitialisation et choisissez Oublier le Wi-Fi. Confirmez. L’association et les mesures déjà enregistrées sont conservées.","Renseignez le nouveau réseau dans le portail."]),
("h","Remise à zéro de la station"),
("steps",["Éteignez la station. Maintenez le bouton pendant la mise sous tension pendant 15 secondes, puis relâchez-le.","Demandez à votre responsable de révoquer l’ancien accès dans SmartFarm. La station efface son Wi-Fi et son association locale. Les mesures déjà reçues restent dans SmartFarm."]),
]),
("Résoudre un problème courant", [
("table",["Ce que vous voyez", "Quoi faire"],[
["Aucun réseau SmartFarm","Vérifiez l’alimentation. Maintenez le bouton cinq secondes. Rapprochez-vous."],
["Pas d’Internet sur le Wi-Fi temporaire","Restez sur ce réseau pendant la configuration. Ouvrez 192.168.4.1."],
["Le Wi-Fi ne se connecte pas","Vérifiez que le réseau est en 2,4 GHz et que son mot de passe est correct."],
["Serveur ou certificat refusé","Redemandez l’adresse et le fichier officiel. Appelez votre responsable si l’erreur persiste."],
["Code refusé","Comparez l’identifiant et demandez un nouveau code si le délai est passé."],
["Station hors ligne","Vérifiez l’alimentation et le routeur. Regardez l’heure du dernier contact."],
["Aucune commande","Demandez à votre responsable si votre compte possède les droits et si la station est en mode manuel."]]),
("h","Questions fréquentes"),
("p","Puis-je changer de Wi-Fi sans perdre mes relevés ? Oui, suivez Changer de Wi-Fi ou de serveur. Que faire si le code a expiré ? Demandez un nouveau code et recommencez depuis le portail. Où trouver le mot de passe du réseau temporaire ? Sur l’étiquette remise avec la station."),
("h","Entretien"),
("steps",["Éteignez la station avant le nettoyage extérieur.","Essuyez le boîtier avec un chiffon sec. Laissez les ouvertures dégagées. Contactez votre technicien pour le capteur, le relais ou un câble endommagé."]),
("p","Wi-Fi temporaire · réseau de configuration. Code d’association · clé d’installation provisoire. Certificat · fichier qui permet à la station de reconnaître SmartFarm. Hors ligne · SmartFarm ne reçoit plus d’échanges récents."),
("p","Références · docs.espressif.com/projects/arduino-esp32/en/latest/api/wifi.html · sensirion.com/products/catalog/SEN66"),
]),
]
