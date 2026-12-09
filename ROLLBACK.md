# SmartFarm — Restauration et retour arrière

## Restauration indépendante sous Windows

La sauvegarde contient le répertoire projet complet, y compris l’index et les objets Git, SQLite, la configuration locale ignorée et les fichiers non suivis. Elle contient donc des données privées. Les commandes ci-dessous créent une copie dans un nouveau dossier et lui appliquent les droits du dossier de sauvegarde avant d’y copier des données. Exécuter les commandes sous le compte ayant créé la sauvegarde.

~~~powershell
$backup = Join-Path $env:LOCALAPPDATA 'SmartFarm_Backup_2026-11-26_03-53-42'
$restore = Join-Path $env:LOCALAPPDATA ('SmartFarm_Restauration_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $restore -ErrorAction Stop | Out-Null
Set-Acl -LiteralPath $restore -AclObject (Get-Acl -LiteralPath $backup) -ErrorAction Stop
$copy = Join-Path $restore 'projet'
robocopy (Join-Path $backup 'projet') $copy /E /COPY:DAT /DCOPY:DAT /XJ /R:1 /W:1 /NFL /NDL /NP
if ($LASTEXITCODE -ge 8) { throw 'La copie de restauration a échoué.' }

$expected = Get-Content -Raw -LiteralPath (Join-Path $backup 'SHA256.json') | ConvertFrom-Json -AsHashtable
$actual = Get-ChildItem -LiteralPath $copy -Force -Recurse -ErrorAction Stop
if ($actual.Count -ne $expected.Count) { throw 'Le nombre de fichiers ou dossiers diffère.' }
foreach ($entry in $actual) {
    $relative = [IO.Path]::GetRelativePath($copy, $entry.FullName).Replace('\', '/')
    if ($entry.PSIsContainer) {
        if (!$expected.Contains("$relative/")) { throw "Dossier inattendu : $relative" }
    } else {
        $hash = (Get-FileHash -LiteralPath $entry.FullName -Algorithm SHA256).Hash
        if ($hash -ine $expected[$relative]) { throw "Empreinte différente : $relative" }
    }
}
sqlite3 -readonly (Join-Path $copy 'db.sqlite3') 'PRAGMA integrity_check;'
git -C $copy fsck --full --no-dangling
~~~

Le contrôle SQLite doit renvoyer « ok ». Git doit terminer avec le code 0. Vérifier ensuite l’état restauré avec l’option de lecture seule de l’index Git.

~~~powershell
$env:GIT_OPTIONAL_LOCKS = '0'
git -C $copy status --short
Push-Location -LiteralPath $copy
try {
    .\.venv\bin\python.exe -B manage.py check
    .\.venv\bin\python.exe -B manage.py test --noinput
} finally {
    Pop-Location
}
~~~

Si le Python d’origine n’est plus disponible, recréer un environnement Python 3.12 et installer les dépendances depuis requirements.txt. La copie de l’environnement inclut le fichier pyvenv.cfg, qui identifie l’installation hôte utilisée.

## Retour arrière après une évolution

1. Créer d’abord une sauvegarde indépendante de l’état courant et vérifier sa base.
2. Tester le commit de référence et les migrations sur une copie de la base courante. Vérifier la lecture des données ajoutées depuis le point de restauration.
3. Choisir la version du code à remettre en service. Toute substitution ou migration inverse de la base en service exige une validation explicite après l’analyse de l’impact. Une ancienne base restaurée sert à l’inspection tant que cette décision est en attente.
4. Conserver la sauvegarde initiale et la sauvegarde de l’état courant intactes.

## Migration IoT sur une copie récente

1. Arrêter les écritures ou utiliser l’API de sauvegarde SQLite pour capturer l’état courant. Conserver le snapshot sous contrôle d’accès, hors du checkout.
2. Copier le snapshot dans un autre fichier, puis définir SMARTFARM_DB_PATH vers ce deuxième fichier. Exécuter migrate. Vérifier le chemin utilisé avant toute écriture avec python manage.py shell -c "from django.conf import settings; print(settings.DATABASES['default']['NAME'])".
3. Contrôler les volumes table par table, integrity_check et foreign_key_check. Si le résultat diverge, conserver les copies et arrêter la migration de la base active.
4. Une base utilisée par la branche TP2 doit rester indépendante tant que cette branche est en service. Le passage à la branche IoT avec la base active se planifie au moment de la mise en service, après sauvegarde des dernières données.


## Retour arrière du portail Wi-Fi simplifié

Le dossier privé de sauvegarde de cette évolution contient le projet, les données locales, le cache de compilation Arduino, la configuration CLI et une image de la flash de la carte. Le manifeste du projet et l’empreinte de la flash sont distincts. Les dossiers **01-interface**, **02-provisionnement** et **03-avant-deploiement** contiennent les fichiers des étapes et leurs empreintes. Pour reproduire un état intermédiaire, applique le point choisi au-dessus d’une nouvelle copie du dossier **projet**.

1. Avant tout retour arrière en service, conserve une copie séparée de l’état courant. Prends une sauvegarde SQLite cohérente via son API de sauvegarde et conserve les données récentes, le profil HTTPS du site et le firmware en service.
2. Restaure le dossier **projet** dans un dossier isolé. Recalcule les empreintes SHA-256 et compare-les à **SHA256.json**, puis exécute **PRAGMA integrity_check**, **PRAGMA foreign_key_check** et **manage.py check** sur la copie. Les clés du manifeste indiquent les chemins relatifs sous la racine de la sauvegarde, y compris les entrées **projet/**, **donnees-locales/** et **arduino-build/**.
3. Pour revenir au portail précédent sur le serveur, restaure les fichiers modifiés du point initial. Utilise une copie de la base courante pour les essais, puis conserve la base en service. Cette évolution ne contient aucune migration Django.
4. Pour revenir au firmware précédent sur la carte, téléverse **SmartFarmESP32.ino.bin** du dossier **arduino-build** à l’adresse de l’application **0x10000**, avec la même carte et la même table de partitions. Vérifie le binaire lu après écriture. Cette opération n’écrit que l’application et conserve les réglages NVS présents au moment du retour arrière.
5. Réserve la restauration de l’image flash complète à une récupération de la même carte après incident. Elle écrase aussi la NVS avec l’état du jour de la sauvegarde et peut rétablir d’anciens identifiants. Vérifie le MAC, la taille de la flash et l’empreinte, conserve une copie de la flash courante et valide séparément l’impact sur les associations avant toute écriture. Vérifie ensuite l’image avec **esptool verify-flash**.
6. Vérifie l’association, les relevés, la reconnexion et le relais sur un banc sans charge de puissance. Le firmware d’origine de cette carte ouvrait son point d’accès sans mot de passe. Limite ce retour temporaire à un environnement de maintenance contrôlé.

La vérification de référence porte sur la restauration du projet dans une copie isolée et la comparaison de la copie flash avec la carte. Elle ne nécessite pas d’écraser les données de la carte pour essayer la procédure.



## Retour arrière SmartFarm 1.1.0

La sauvegarde **%LOCALAPPDATA%\SmartFarm_DualOTA_20261127_024349** contient le projet et le site avant modification, la flash et la restauration vérifiée. Les points **01-confiance-ota**, **02-version-validee** et **03-avant-deploiement** contiennent les clés de référence, les sources et le binaire validés et la dernière copie cohérente de SQLite avant migration.

Pour le firmware, confirme la carte par son MAC et inspecte la sélection OTA. Si app0 démarre encore, écris **esp32-application-avant.bin** à **0x10000** et vérifie la lecture. Cette opération conserve la table, app1 et la NVS. Après un véritable changement de slot, identifie le slot actif et le dernier slot sain avant de restaurer. La restauration de la flash complète sur cette même carte inclut l’ancienne NVS et exige une décision distincte après une nouvelle sauvegarde.

Pour Django, sauvegarde la base courante et vérifie-la. Conserve séparément l’historique OTA, les nouveaux identifiants de relevé et les métadonnées d’association. Sur une copie, reviens à la migration IoT **0002_smart_provisioning** avec SmartFarm 1.1.0, puis exécute **manage.py check** avec le code précédent. Compare les relevés et vérifie les clés étrangères. Cette répétition a préservé **12 499 relevés**. La migration inverse retire les tables et colonnes ajoutées et doit être évaluée avec les données présentes au moment du retour.

