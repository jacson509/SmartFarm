# SmartFarm — Validation à la réception de l’ESP32

Version 1.0 · 26 novembre 2026 · Liste à compléter sur le matériel

## Préparation hors tension

1. [ ] Identifier la carte et vérifier que la broche GPIO27 est disponible.
2. [ ] Vérifier l’alimentation et les niveaux logiques du module SEN66 et du relais. Conserver SDA sur GPIO21 et SCL sur GPIO22.
3. [ ] Vérifier GPIO26 sur l’entrée du relais, logique supposée active à LOW. Laisser les contacts de puissance libres.
4. [ ] Brancher un bouton momentané entre GPIO27 et GND. Le voyant externe sur GPIO33 reste optionnel.
5. [ ] Brancher l’ESP32 par câble USB de données. Ouvrir le sketch livré et sélectionner le profil correspondant à la carte.
6. [ ] Sélectionner le port COM. Compiler si nécessaire avec le même profil et les versions indiquées dans le manuel. Téléverser.
7. [ ] Ouvrir le moniteur série à 115200 bauds. Relever l’identifiant. Vérifier le niveau OFF sur le relais pendant la remise sous tension. Préparer l’étiquette comme indiqué au manuel.

## Installation et communication

8. [ ] Tester le premier démarrage. Vérifier le nom et la protection du point d’accès. Tester un mot de passe d’installation erroné.
9. [ ] Tester le bouton, un appui court et un maintien de cinq secondes. Vérifier l’ouverture du réseau.
10. [ ] Vérifier le portail captif depuis un téléphone et l’accès direct par http://192.168.4.1.
11. [ ] Rechercher et choisir un Wi-Fi 2,4 GHz. Tester un mauvais mot de passe et vérifier le message.
12. [ ] Tester la découverte lorsque mDNS est disponible, puis l’adresse manuelle. Essayer un certificat inattendu et vérifier le refus avant association.
13. [ ] Générer un code pour l’identifiant affiché. Associer l’appareil et vérifier que sa fiche signale le premier contact, puis En ligne.
14. [ ] Vérifier la fermeture du point d’accès en fin de parcours et en cas d’inactivité.
15. [ ] Vérifier température, humidité, PM1, PM2,5, PM4, PM10, VOC, NOx et CO₂ sur une série de relevés.

## Relais et récupération

16. [ ] Sans charge de puissance, envoyer ON puis OFF en mode manuel. Observer le GPIO, le voyant ou le clic du relais et l’accusé de réception.
17. [ ] Tester le mode CO₂ avec des seuils de démonstration et contrôler l’hystérésis et l’intervalle minimal.
18. [ ] Couper l’alimentation et la rétablir. Vérifier OFF au démarrage, la persistance du Wi-Fi et l’absence de réactivation sur une ancienne commande.
19. [ ] Couper le Wi-Fi pendant que le relais est ON, puis simuler une panne Django et un défaut de lecture SEN66. Mesurer le délai d’arrêt dans chaque cas.
20. [ ] Vérifier la reconnexion et envoyer une nouvelle commande valide après confirmation du heartbeat.
21. [ ] Changer de Wi-Fi sans téléverser de nouveau firmware. Vérifier que le même appareil et son historique apparaissent.
22. [ ] Changer de serveur. Confirmer le rejet d’une adresse ou d’une autorité non approuvée, puis refaire l’association sur le serveur autorisé.
23. [ ] Utiliser Oublier le Wi-Fi. Vérifier que l’association est conservée et que l’appareil se reconnecte avec les nouveaux paramètres.
24. [ ] Tester la réinitialisation d’usine. Vérifier OFF, la conservation de l’étiquette, l’effacement de l’association locale et la révocation de l’ancien accès côté Django.
25. [ ] Configurer un deuxième appareil. Vérifier l’unicité du point d’accès, l’isolement des accès et l’historique de chaque station.

Le comportement OFF est celui du prototype dont les contacts restent libres. Avant toute utilisation réelle sur un ventilateur, définir la réponse à une panne avec la personne responsable des équipements et de la sécurité du bâtiment.
