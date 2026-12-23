<#
Installateur du kit Ava : une IA privée qui tourne entièrement sur cet ordinateur.
Lancé par « Installer Ava.cmd » (double-clic). Peut être relancé sans risque : il reprend là où il s'était arrêté.
Mettre Ava à jour : relancer l'installateur d'un kit plus récent. Les comptes et les conversations sont gardés.

Ce qu'il fait, dans l'ordre, en te demandant ton accord :
  1. vérifie l'ordinateur (Windows, mémoire, carte graphique, espace disque) et choisit le modèle d'IA adapté ;
  2. installe Ollama (le moteur des modèles) et Docker Desktop (pour l'interface) s'ils manquent ;
  3. te demande si Ava peut chercher sur le Web (relais privé SearXNG) et décrire les images jointes (vision locale) ;
  4. copie Ava dans %USERPROFILE%\Ava, télécharge les modèles, démarre l'interface ;
  5. si Steam est installé, te propose la pause pendant les jeux (facultative, désactivée par défaut) ;
  6. crée l'icône « Ava » sur le Bureau et ouvre Ava dans le navigateur.
À la première visite de l'administrateur, l'interface installe d'elle-même le reste d'Ava (modes Ava, Web, Code et
Autodéfense, encadrement selon l'âge, vérification des faits, vision, réglages) : les mêmes fonctions que l'Ava d'origine.
Aucune conversation n'est envoyée nulle part. Internet sert à télécharger les logiciels et les modèles et, si tu l'acceptes,
aux recherches web (mots-clés seulement, par le relais privé) et aux avis de mise à jour.
#>
$ErrorActionPreference = 'Stop'
$kit = $PSScriptRoot
$dest = Join-Path $env:USERPROFILE 'Ava'
$url = 'http://127.0.0.1:3000'

function Say($t, $c = 'Gray') { Write-Host $t -ForegroundColor $c }
function Step($n, $t) { Write-Host ''; Write-Host "── Étape $n · $t" -ForegroundColor Yellow }
function Ask($q) { $r = Read-Host "$q (O/n)"; return ($r -eq '' -or $r -match '^[oOyY]') }
function AskNon($q) { return ((Read-Host "$q (o/N)") -match '^[oOyY]') }   # Entrée = non
function Stop-Kit($t) { Say $t 'Red'; Say 'Rien n''est perdu : corrige ce point, puis relance « Installer Ava ».' 'Red'; Read-Host 'Appuie sur Entrée pour fermer'; exit 1 }
function Find-Ollama {
    $c = Get-Command ollama -ErrorAction SilentlyContinue; if ($c) { return $c.Source }
    $p = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'; if (Test-Path $p) { return $p }
    return $null
}
function Docker-Ready { try { docker info *> $null; return ($LASTEXITCODE -eq 0) } catch { return $false } }

Clear-Host
Say '  ╭───────────────────────────────────────────────╮' 'Yellow'
Say '  │   Ava · ton IA privée, sur ton ordinateur      │' 'Yellow'
Say '  ╰───────────────────────────────────────────────╯' 'Yellow'
Say ''
Say 'Cet installateur prépare ta propre Ava. Tout reste sur ce PC : tes conversations ne partent nulle part.'
Say 'Durée : 20 à 60 minutes, surtout des téléchargements (10 à 15 Go). Tu peux faire autre chose pendant ce temps.'
if (-not (Ask 'On commence ?')) { exit 0 }

# ---------- 1. Vérification de l'ordinateur ----------
Step 1 'Vérification de ton ordinateur'
$os = Get-CimInstance Win32_OperatingSystem
if (-not [Environment]::Is64BitOperatingSystem -or [int]$os.BuildNumber -lt 19041) { Stop-Kit 'Ava demande Windows 10 (version 2004 ou plus récente) ou Windows 11, en 64 bits.' }
$ramGb = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
$freeGb = [math]::Round((Get-PSDrive ($env:SystemDrive.TrimEnd(':'))).Free / 1GB)
$gpuName = ''; $vramGb = 0
$smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if ($smi) {
    $line = $null; try { $line = (& nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits 2>$null | Select-Object -First 1) } catch {}
    if ($line) { $parts = $line -split ','; $gpuName = $parts[0].Trim(); $vramGb = [math]::Round([double]$parts[1] / 1024) }
}
if (-not $gpuName) { $gpuName = ((Get-CimInstance Win32_VideoController | Select-Object -First 1).Name) }
Say ("  Windows      : {0}" -f $os.Caption)
Say ("  Mémoire      : {0} Go" -f $ramGb)
Say ("  Carte graph. : {0}{1}" -f $gpuName, $(if ($vramGb) { " ($vramGb Go)" } else { '' }))
Say ("  Espace libre : {0} Go sur {1}" -f $freeGb, $env:SystemDrive)
if ($freeGb -lt 30) { Stop-Kit "Il faut au moins 30 Go libres sur $env:SystemDrive (idéalement 50)." }
if ($ramGb -lt 8) { Stop-Kit 'Il faut au moins 8 Go de mémoire vive (16 Go recommandés).' }

# Choix du modèle selon la carte graphique (NVIDIA) ou, à défaut, la mémoire
if ($vramGb -ge 12) { $model = 'qwen3:14b'; $ctx = 32768; $why = 'ta carte graphique est puissante : modèle 14B, le même que l''Ava d''origine' }
elseif ($vramGb -ge 8) { $model = 'qwen3:8b'; $ctx = 16384; $why = 'modèle 8B, bien adapté à ta carte graphique' }
elseif ($ramGb -ge 16) { $model = 'qwen3:4b'; $ctx = 8192; $why = 'pas de carte NVIDIA puissante : modèle 4B, plus léger (réponses plus lentes)' }
else { $model = 'qwen3:1.7b'; $ctx = 8192; $why = 'ordinateur modeste : petit modèle 1.7B (simple, mais il fonctionne)' }
Say ''
Say "  Modèle choisi : $model — $why." 'Green'
$modelNom = 'Qwen3 ' + $model.Split(':')[1].ToUpper()
$taches = 'qwen3:1.7b'   # petit modèle des tâches d'arrière-plan (titres, suggestions, requêtes) : l'interface reste rapide
# Mode Web : le modèle de l'Ava d'origine (gpt-oss 20B) si la carte graphique le permet ; sinon le modèle choisi, sans réflexion
$webModel = $model; $webCtx = $ctx; $webThink = $false; $webTemp = $null
$webGros = ($vramGb -ge 16)
# Les yeux d'Ava (décrire une photo jointe) : modèle de vision local, si l'ordinateur peut le faire tourner
$vision = if ($vramGb -ge 8 -or $ramGb -ge 16) { 'qwen3-vl:8b-instruct' } else { '' }
# Dictée vocale : le modèle Whisper de l'Ava d'origine (large-v3-turbo, 1,6 Go, bien meilleur en français québécois)
# si la mémoire le permet ; sinon le petit modèle de base, déjà inclus dans l'interface
$dictee = if ($ramGb -ge 16) { 'large-v3-turbo' } else { '' }

# ---------- 2. Ollama ----------
Step 2 'Ollama (le moteur qui fait tourner l''IA)'
$ollama = Find-Ollama
if (-not $ollama) {
    Say '  Ollama n''est pas installé. C''est un logiciel libre et gratuit ; il s''installe dans ton profil (sans droits d''administrateur).'
    if (-not (Ask '  L''installer maintenant ?')) { Stop-Kit 'Ollama est nécessaire. Tu peux aussi l''installer toi-même depuis https://ollama.com/download' }
    if (Get-Command winget -ErrorAction SilentlyContinue) { winget install --id Ollama.Ollama -e }
    else { Start-Process 'https://ollama.com/download/windows'; Read-Host '  Installe Ollama depuis la page ouverte, puis appuie sur Entrée' }
    $ollama = Find-Ollama
    if (-not $ollama) { Stop-Kit 'Ollama ne semble pas installé.' }
}
Say "  Ollama : OK" 'Green'
# Ollama doit écouter pour Docker (127.0.0.1 seulement) ; on le démarre s'il dort
try { Invoke-RestMethod http://127.0.0.1:11434/api/version -TimeoutSec 3 | Out-Null } catch {
    Start-Process $ollama -ArgumentList 'serve' -WindowStyle Hidden; Start-Sleep 5 }

# ---------- 3. Docker Desktop ----------
Step 3 'Docker Desktop (pour l''interface d''Ava)'
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Say '  Docker Desktop n''est pas installé. Il est gratuit pour un usage personnel.'
    Say '  Son installation demande les droits d''administrateur et souvent un redémarrage.' 'DarkYellow'
    if (-not (Ask '  L''installer maintenant ?')) { Stop-Kit 'Docker Desktop est nécessaire : https://www.docker.com/products/docker-desktop/' }
    if (Get-Command winget -ErrorAction SilentlyContinue) { winget install --id Docker.DockerDesktop -e }
    else { Start-Process 'https://www.docker.com/products/docker-desktop/'; Read-Host '  Installe Docker Desktop, puis appuie sur Entrée' }
    Say ''
    Say '  Prochaines étapes, de ton côté :' 'Yellow'
    Say '   1. redémarre l''ordinateur si Docker le demande ;'
    Say '   2. ouvre Docker Desktop une première fois et accepte ses conditions ;'
    Say '   3. relance « Installer Ava » : l''installation reprendra ici.'
    Read-Host 'Appuie sur Entrée pour fermer'; exit 0
}
if (-not (Docker-Ready)) {
    $dd = Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'
    if (Test-Path $dd) { Say '  Démarrage de Docker Desktop…'; Start-Process $dd }
    $t0 = Get-Date
    while (-not (Docker-Ready)) {
        if (((Get-Date) - $t0).TotalMinutes -gt 4) { Stop-Kit 'Docker Desktop ne répond pas. Ouvre-le, accepte ses conditions s''il en affiche, attends qu''il indique « Engine running ».' }
        Start-Sleep 5
    }
}
Say '  Docker : OK' 'Green'

# ---------- 4. Ava ----------
Step 4 'Préparation d''Ava'
$prenom = Read-Host '  Quel est ton prénom ? (Ava l''utilisera pour te parler)'
if (-not $prenom) { $prenom = 'son utilisateur' }
Say ''
Say '  Recherche sur le Web (recommandée)' 'Yellow'
Say '   Ava peut chercher sur le Web : vérifier ses réponses, donner les nouvelles, les prix et les horaires à jour,'
Say '   et la page « Recherche » (un moteur de recherche privé, avec un filtre selon l''âge).'
Say '   Les recherches passent par un relais privé installé sur ce PC (SearXNG) : aucun compte, aucun témoin, rien de gardé.'
Say '   Par contre, les mots cherchés et l''adresse Internet de ta maison iront aux moteurs de recherche (Google, Yahoo, Bing…).'
Say '   Pour un prix ou un horaire, Ava lit aussi la page officielle (gouvernement, service public), qui voit cette adresse comme lors d''une visite.'
Say '   Pour couper ce lien, tu pourras faire passer la recherche par un RPV (VPN) ou par Tor : Boîte à outils, fiches 33, 17 et 15.'
Say '   Sans recherche web, Ava répond avec son savoir et son savoir local, sans jamais rien envoyer sur Internet.'
$web = Ask '  Activer la recherche sur le Web ?'
if ($web -and $webGros) {
    Say ''
    Say '  Ta carte graphique peut faire tourner le modèle Web de l''Ava d''origine (gpt-oss 20B) : réponses Web mieux sourcées.'
    if ($freeGb -ge 45 -and (Ask '  Le télécharger aussi ? (environ 13 Go de plus)')) { $webModel = 'gpt-oss:20b'; $webCtx = 32768; $webThink = $null; $webTemp = 1 }
}
if ($vision) {
    Say ''
    Say '  Les yeux d''Ava : Ava peut regarder une photo ou une capture d''écran que tu joins (tout reste sur ce PC).'
    if (-not ($freeGb -ge 38 -and (Ask '  Ajouter le modèle de vision ? (environ 6 Go)'))) { $vision = '' }
}
# question-pause:debut (vérifié par tests/kit/test_installateur.py)
# Pause pendant les jeux : proposée seulement si Steam est là ; « non » par défaut, sauf si elle est déjà activée (mise à jour)
$pauseDeja = [bool](Get-ScheduledTask -TaskName 'Ava - pause pendant les jeux' -ErrorAction SilentlyContinue)
$pauseJeux = $false
if ($pauseDeja -or (Test-Path 'HKCU:\Software\Valve\Steam')) {
    Say ''
    Say '  Pause pendant les jeux (facultative)' 'Yellow'
    Say '   Quand un jeu Steam est ouvert, Ava peut éteindre son moteur d''IA (Ollama) et laisser toute la carte graphique au jeu.'
    Say '   Pendant la partie, elle ne répond à personne : un message dit qu''elle fait une petite pause. Elle revient seule à la fermeture.'
    Say '   Un petit script invisible, lancé à l''ouverture de ta session, regarde si un jeu Steam est ouvert. Rien n''est envoyé ni gardé.'
    if ($pauseDeja) { $pauseJeux = Ask '  La pause est activée. La garder ?' } else { $pauseJeux = AskNon '  Activer la pause pendant les jeux ?' }
}
# question-pause:fin
# copie:debut (vérifié par tests/kit/test_installateur.py : chaque fichier que docker-compose.yml monte doit exister)
New-Item -ItemType Directory -Force $dest | Out-Null
Copy-Item (Join-Path $kit 'docker-compose.yml') $dest -Force
Copy-Item (Join-Path $kit 'ui') $dest -Recurse -Force
Copy-Item (Join-Path $kit 'branding') $dest -Recurse -Force
if (Test-Path (Join-Path $kit 'ava.ico')) { Copy-Item (Join-Path $kit 'ava.ico') $dest -Force }
Copy-Item (Join-Path $kit 'ava-pause-jeux.ps1') $dest -Force
$mf = (Get-Content (Join-Path $kit 'Modelfile.ava.template') -Raw -Encoding UTF8).Replace('{{MODEL}}', $model).Replace('{{CTX}}', "$ctx").Replace('{{PRENOM}}', $prenom.Trim())
[IO.File]::WriteAllText((Join-Path $dest 'Modelfile.ava'), $mf, (New-Object Text.UTF8Encoding $false))
# copie:fin
# config:debut (vérifié par tests/kit/test_installateur.py) — choix de cet ordinateur, lus par l'interface et par Docker
$utf8 = New-Object Text.UTF8Encoding $false
$machine = [ordered]@{
    MODELE = $model; MODELE_NOM = $modelNom; TACHES = $taches
    MODELE_WEB = $webModel; CTX_WEB = $webCtx; THINK_WEB = $webThink; TEMPERATURE_WEB = $webTemp
    VISION = $vision; VISION_ACTIVE = [bool]$vision; DICTEE = $dictee
    WEB_ACTIF = [bool]$web; SEARXNG = $(if ($web) { 'http://searxng:8080/search' } else { '' }); WIKIPEDIA = $(if ($web) { 'fr' } else { '' })
    PAUSE_JEUX = [bool]$pauseJeux
}
New-Item -ItemType Directory -Force (Join-Path $dest 'ui\kit') | Out-Null
[IO.File]::WriteAllText((Join-Path $dest 'ui\kit\machine.json'), ($machine | ConvertTo-Json), $utf8)
[IO.File]::WriteAllText((Join-Path $dest '.env'), "COMPOSE_PROFILES=$(if ($web) { 'web' } else { '' })`nAVA_WEB=$(if ($web) { 'True' } else { 'False' })`n", $utf8)
# SearXNG : la clé secrète est générée ici, une fois, et gardée lors des mises à jour (jamais écrite ailleurs)
$sx = Join-Path $dest 'searxng'; New-Item -ItemType Directory -Force $sx | Out-Null
$sxf = Join-Path $sx 'settings.yml'; $secret = $null
if (Test-Path $sxf) { $m = Select-String -Path $sxf -Pattern '^\s*secret_key:\s*"([0-9a-f]{64})"' | Select-Object -First 1; if ($m) { $secret = $m.Matches[0].Groups[1].Value } }
if (-not $secret) { $b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); $secret = -join ($b | ForEach-Object { $_.ToString('x2') }) }
$tpl = [IO.File]::ReadAllText((Join-Path $kit 'searxng\settings.yml.template'), [Text.Encoding]::UTF8)
[IO.File]::WriteAllText($sxf, $tpl.Replace('{{SECRET}}', $secret), $utf8)
# config:fin
Say "  Dossier d'Ava : $dest" 'Green'

Step 5 "Téléchargement du modèle $model (quelques Go, c'est l'étape la plus longue)"
& $ollama pull $model; if ($LASTEXITCODE) { Stop-Kit 'Le téléchargement du modèle a échoué (connexion Internet ?).' }
& $ollama pull nomic-embed-text; if ($LASTEXITCODE) { Stop-Kit 'Le téléchargement du modèle de recherche dans les documents a échoué.' }
& $ollama pull $taches; if ($LASTEXITCODE) { Stop-Kit 'Le téléchargement du petit modèle des tâches a échoué.' }
if ($vision) { & $ollama pull $vision; if ($LASTEXITCODE) { Stop-Kit 'Le téléchargement du modèle de vision a échoué (relance l''installateur ; tu pourras alors le refuser).' } }
if ($webModel -ne $model) { & $ollama pull $webModel; if ($LASTEXITCODE) { Stop-Kit 'Le téléchargement du modèle Web a échoué (relance l''installateur ; tu pourras alors le refuser).' } }
Push-Location $dest; & $ollama create ava -f Modelfile.ava; $rc = $LASTEXITCODE; Pop-Location
if ($rc) { Stop-Kit 'La création du modèle « ava » a échoué.' }
Say '  Modèle « ava » : prêt' 'Green'

Step 6 'Démarrage de l''interface (premier lancement : téléchargement d''environ 4 Go)'
# --force-recreate : après une mise à jour, l'interface relit les nouveaux fichiers d'Ava (copiés au démarrage).
# Les comptes et les conversations restent dans le volume « ava-data », qui n'est jamais effacé ici.
# Sans recherche web : le relais SearXNG d'une installation précédente est arrêté (le fichier .env ne l'active plus)
if (-not $web) { docker rm -f ava-searxng *> $null }
Push-Location $dest; docker compose -p ava up -d --force-recreate; $rc = $LASTEXITCODE; Pop-Location
if ($rc) { Stop-Kit 'Docker n''a pas pu démarrer l''interface.' }
$t0 = Get-Date; $ok = $false
while (-not $ok -and ((Get-Date) - $t0).TotalMinutes -lt 10) {
    try { $ok = (Invoke-WebRequest "$url/health" -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200 } catch { Start-Sleep 5 }
}
if (-not $ok) { Stop-Kit "L'interface ne répond pas encore. Attends quelques minutes puis ouvre $url" }
# Dictée vocale : l'interface est hors ligne (OFFLINE_MODE) ; le modèle Whisper est téléchargé ici, une fois, dans ses données
if ($dictee) {
    Say "  Téléchargement du modèle de dictée vocale ($dictee, 1,6 Go)…"
    Push-Location $dest
    docker compose -p ava exec -T -e HF_HUB_OFFLINE=0 open-webui python -c "from faster_whisper.utils import download_model; download_model('$dictee', cache_dir='/app/backend/data/cache/whisper/models')" *> $null
    $rc = $LASTEXITCODE; Pop-Location
    if ($rc) {
        Say '  Le modèle de dictée n''a pas pu être téléchargé : Ava gardera le petit modèle de base (relance l''installateur pour réessayer).' 'DarkYellow'
        $machine.DICTEE = ''; [IO.File]::WriteAllText((Join-Path $dest 'ui\kit\machine.json'), ($machine | ConvertTo-Json), $utf8)
    } else { Say '  Dictée vocale : prête' 'Green' }
}

# tache-pause:debut (vérifié par tests/kit/test_installateur.py)
# Pause pendant les jeux : tâche planifiée dans ton profil (sans droits d'administrateur), retirée si tu réponds non
if ($pauseJeux -or $pauseDeja) {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $dest 'ava-pause-jeux.ps1') $(if ($pauseJeux) { '-Install' } else { '-Retirer' }) | Out-Null
    if ($LASTEXITCODE) { Say '  La pause pendant les jeux n''a pas pu être réglée. Ava fonctionne quand même ; relance l''installateur pour réessayer.' 'DarkYellow' }
    else { Say $(if ($pauseJeux) { '  Pause pendant les jeux : activée' } else { '  Pause pendant les jeux : retirée' }) 'Green' }
}
# tache-pause:fin

# Icône sur le Bureau
$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Ava.url'
$ico = Join-Path $dest 'ava.ico'
$icoLines = if (Test-Path $ico) { "IconFile=$ico`r`nIconIndex=0`r`n" } else { '' }
Set-Content $lnk -Value "[InternetShortcut]`r`nURL=$url/`r`n$icoLines" -Encoding Default

Say ''
Say '  ✔ Ava est installée !' 'Green'
Say ''
Say '  Dernière étape, dans le navigateur qui s''ouvre :' 'Yellow'
Say '   • crée ton compte : le premier compte devient l''administrateur (garde ton mot de passe en lieu sûr) ;'
Say '   • Ava termine alors son installation toute seule (une ou deux minutes) : modes Ava, Web, Code et Autodéfense,'
Say '     encadrement selon l''âge, vérification des faits. Garde la page ouverte pendant ce temps ;'
Say '   • ensuite, discute avec Ava, et ajoute ta famille dans « Ma famille ». Tes conversations restent sur ce PC.'
Say ''
Say "  Pour revenir plus tard : l'icône « Ava » sur le Bureau ($url)."
Say "  Ava démarre avec Docker Desktop ; si la page ne répond pas, ouvre d'abord Docker Desktop."
Start-Process "$url/"
Read-Host 'Appuie sur Entrée pour fermer'
