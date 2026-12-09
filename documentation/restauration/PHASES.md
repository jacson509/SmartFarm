# SmartFarm — Points de restauration de la branche IoT

La sauvegarde initiale SmartFarm_Backup_2026-11-26_03-53-42 et sa restauration sont conservées dans AppData Local. Le répertoire privé SmartFarm_Donnees_2026-11-26_04-07-15 contient le snapshot SQLite pris après validation, la copie vérifiée après migration et les paquets Git de phase.

Pour inspecter les références d’un paquet Git sans modifier le dépôt :

~~~powershell
git bundle verify "$env:LOCALAPPDATA\SmartFarm_Donnees_2026-11-26_04-07-15\SmartFarm_Phase7.bundle"
git bundle list-heads "$env:LOCALAPPDATA\SmartFarm_Donnees_2026-11-26_04-07-15\SmartFarm_Phase7.bundle"
~~~

Pour examiner un état indépendant :

~~~powershell
$bundle = "$env:LOCALAPPDATA\SmartFarm_Donnees_2026-11-26_04-07-15\SmartFarm_Phase7.bundle"
$restore = Join-Path $env:LOCALAPPDATA ('SmartFarm_Recuperation_' + [guid]::NewGuid().ToString('N'))
git clone --branch feature/iot-smart-provisioning $bundle $restore
git -C $restore fsck --full --no-dangling
~~~

Voir ROLLBACK.md pour restaurer et vérifier le snapshot complet. Les paquets de phase suivent le code. La protection des données courantes exige une sauvegarde indépendante avant toute restauration ou migration en service.

Le paquet de phase 1 est incrémental et s’applique après la référence phase 0. Les paquets numérotés de phase 2 à 7 disposent d’un historique complet. Les validations du firmware et du serveur se sont chevauchées. L’ordre des commits reflète la disponibilité des résultats de compilation et de tests.
