# Rapport de livraison du portail Wi-Fi SmartFarm 1.0

## Modifications

Le portail ESP32 lance le scan automatiquement et regroupe la sélection du Wi-Fi, son mot de passe et le code d’association autour de **Connecter mon appareil**. Les options de réseau masqué, d’adresse HTTPS, de certificat, de recherche et d’oubli du Wi-Fi sont réunies dans **Configuration avancée**, repliée à l’ouverture. La page d’association SmartFarm permet de copier le code.

L’ESP32 réutilise le nom du serveur et l’autorité mémorisés ou fournis par le profil du site. Il essaie l’adresse connue, puis peut découvrir un autre port via mDNS pour le même nom. Avant l’envoi du code ou de la clé, il vérifie la chaîne TLS et le nom attendu. Il confirme ensuite l’accès par un contact authentifié et enregistre les nouveaux réglages. Pour une carte déjà associée, le changement de Wi-Fi au même serveur utilise la clé existante. En cas d’échec, la configuration précédente est reprise. Les fichiers Django livrés ne demandent aucune migration.

Le point d’accès de configuration utilise la clé aléatoire conservée dans la NVS de chaque carte. L’outil d’étiquette produit hors ligne un QR Wi-Fi WPA, sans envoyer la clé à un service externe. Pour un site neuf, la première confiance repose sur un profil préparé par l’administrateur ou sur le nom HTTPS et le PEM public communiqués par un canal approuvé.

## Sauvegarde et répétition du retour arrière

La sauvegarde privée se trouve sous **%LOCALAPPDATA%\SmartFarm_Portail_20261126_100640_1aa212**. Elle comprend le projet, les trois bases SQLite cohérentes, les fichiers Arduino nécessaires au retour arrière et les 4 Mo de flash lus sur la carte. La restauration dans un dossier isolé a reproduit les **10 189 entrées** du manifeste. Les contrôles d’intégrité SQLite et de clés étrangères ainsi que **manage.py check** ont réussi. L’image flash restaurée a été vérifiée contre la carte.

Les points **01-interface**, **02-provisionnement** et **03-avant-deploiement** contiennent leurs manifestes SHA-256. Le retour arrière a été répété avec le code restauré et une copie récente de la base contenant **1 appareil et 12 499 relevés** au moment de la capture. Django a validé la copie et **migrate --check** a réussi. L’ancien binaire d’application correspond à l’image flash de référence.

## Résultats des tests

| Vérification | Résultat |
| --- | --- |
| Suite complète Django sur base de test isolée | **157 tests réussis**. |
| Portail embarqué dans Edge au format mobile | **Réussi en simulation**. Scan automatique, réseaux dédoublonnés, écran à trois champs, section avancée repliée, réseau masqué, changement sans code, message d’erreur et effacement des saisies sensibles après confirmation. |
| Découverte du serveur dans un test C++ avec transport simulé | **Réussi**. Adresse connue, port découvert pour le nom autorisé, maintien de la CA, refus d’un autre nom et respect de l’adresse manuelle. |
| Certificats sur Django HTTPS isolé | **Réussi**. L’autorité et le nom attendus sont acceptés. Une autorité inconnue et un nom différent sont rejetés. |
| Compilation Arduino ESP32 Dev Module | **Réussie**. 1 166 996 octets sur 1 310 720, soit 89 % de la mémoire programme. |
| Compilation Arduino ESP32-WROOM-DA | **Réussie**. 1 167 696 octets sur 1 310 720, soit 89 % de la mémoire programme. |
| QR de la carte sur COM16 | **Lisibilité vérifiée par un décodeur indépendant**. Nom du Wi-Fi et format WPA conformes. L’outil rejette une clé ou un identifiant mal formé et protège les étiquettes existantes. |
| Téléversement sur COM16 | **Réussi**. Seule l’application a été écrite. Le binaire et les 20 480 octets de NVS ont été comparés après écriture. La NVS est identique à la sauvegarde. La carte a redémarré. |

## Validation sur le réseau du site

Le poste local exposait Django sur HTTP à l’adresse de bouclage. L’instance HTTPS temporaire utilisée pour les tests logiciels était également limitée à ce poste. Il reste à valider sur un réseau de site une première association et un changement entre deux Wi-Fi accessibles à l’ESP32 avec un serveur HTTPS approuvé. Le contrôle des relevés et du relais avec ce serveur reste à exécuter sur le banc matériel. Les essais du relais sont à effectuer avec ses contacts de puissance libres.

## Documents et preuves

- [Guide utilisateur de configuration et de changement de Wi-Fi](utilisateur/Configurer_un_ESP32.md)
- [Procédure vérifiée de restauration et de retour arrière](../ROLLBACK.md)
- [Profil de confiance d’exemple](../installation/ProvisioningSite.example.h)

Les journaux bruts et les images de compilation sont dans **validation** au sein de la sauvegarde privée. L’étiquette QR de la carte est dans **esp32** au sein de cette même sauvegarde.

