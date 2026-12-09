# Démarrer SmartFarm 1.0 sous Windows

## Consultation sur ce PC

Ouvrez PowerShell, puis exécutez les commandes suivantes. La copie utilise son propre environnement et son propre instantané de la base. Utilisez les identifiants SmartFarm existants. Le serveur HTTP de consultation écoute uniquement sur la boucle locale.

~~~powershell
Set-Location 'C:\Users\Pro\SmartFarm_1.0'
Remove-Item Env:SMARTFARM_DB_PATH,Env:DJANGO_SETTINGS_MODULE -ErrorAction SilentlyContinue
$env:DJANGO_DEBUG = '1'
$env:SMARTFARM_PROTECTED = '0'
.\.venv\bin\python.exe -B manage.py check
.\.venv\bin\python.exe -B manage.py migrate --check
.\.venv\bin\python.exe -B manage.py runserver 127.0.0.1:8000 --noreload
~~~

Ouvrez http://127.0.0.1:8000/. Arrêtez le serveur avec Ctrl+C. Le portail d’association, lui, requiert HTTPS.

## HTTPS local pour vérifier le serveur

Sur ce PC, exécutez ces commandes depuis la racine de la copie. Elles créent un certificat de test dans un nouveau sous-dossier privé de l’installation. Ce certificat est destiné à localhost. Pour un ESP32 sur le réseau, appliquez la procédure Certificat local et pare-feu du manuel et choisissez l’adresse réelle du PC. Gardez les clés privées hors des sauvegardes partageables.

~~~powershell
$demoTls = Join-Path $PWD.Path ('installation\tls-local-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $demoTls | Out-Null
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj '/CN=localhost' -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1' -addext 'basicConstraints=critical,CA:TRUE' -keyout (Join-Path $demoTls 'localhost.key') -out (Join-Path $demoTls 'localhost.pem')
.\.venv\bin\python.exe -B manage.py run_iot_tls --host 127.0.0.1 --port 8443 --cert (Join-Path $demoTls 'localhost.pem') --key (Join-Path $demoTls 'localhost.key')
~~~

Relevez le chemin du certificat puis, dans un second terminal, contrôlez le serveur avec `curl.exe --cacert '<chemin complet de localhost.pem>' https://127.0.0.1:8443/api/v1/iot/health/`. La sonde renvoie le service SmartFarm et le protocole de provisionnement 1. Pour associer un appareil réel, utilisez une identité TLS approuvée par votre navigateur et l’ESP32. Le manuel détaille les règles de pare-feu et l’option mDNS.

## Reconstitution hors ligne sur ce PC

Le Python de base est MSYS2 UCRT64 3.12. Le dossier de roues correspond à cette famille d’interpréteurs. Pour reconstruire l’environnement sans effacer celui livré, créez un dossier différent.

~~~powershell
Set-Location 'C:\Users\Pro\SmartFarm_1.0'
& 'C:\msys64\ucrt64\bin\python.exe' -m venv .venv-reconstruit
.\.venv-reconstruit\bin\python.exe -m pip install --no-index --find-links installation/wheels -r installation/dependances-verrouillees.txt
.\.venv-reconstruit\bin\python.exe -m pip check
.\.venv-reconstruit\bin\python.exe -B manage.py test --noinput
~~~

Sur une autre machine, recréez l’environnement virtuel avec Python 3.12 et des roues compatibles. L’environnement virtuel Windows standard utilise `.venv\Scripts\python.exe`. Installez Arduino IDE ou Arduino CLI et les versions du manuel seulement si vous souhaitez recompiler le firmware.

