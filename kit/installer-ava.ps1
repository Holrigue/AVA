<#
Installateur du kit Ava : une IA privée qui tourne entièrement sur cet ordinateur.
Lancé par « Installer Ava.cmd » (double-clic). Peut être relancé sans risque : il reprend là où il s'était arrêté.
Mettre Ava à jour : relancer l'installateur d'un kit plus récent. Les comptes et les conversations sont gardés.

Ce qu'il fait, dans l'ordre, en te demandant ton accord :
  1. vérifie l'ordinateur (Windows, mémoire, carte graphique, espace disque) et choisit le modèle d'IA adapté ;
  2. installe Ollama (le moteur des modèles) et Docker Desktop (pour l'interface) s'ils manquent ;
  3. copie Ava dans %USERPROFILE%\Ava, télécharge le modèle, démarre l'interface ;
  4. crée l'icône « Ava » sur le Bureau et ouvre Ava dans le navigateur.
Aucune donnée n'est envoyée nulle part ; Internet sert seulement à télécharger les logiciels et le modèle.
#>
$ErrorActionPreference = 'Stop'
$kit = $PSScriptRoot
$dest = Join-Path $env:USERPROFILE 'Ava'
$url = 'http://127.0.0.1:3000'

function Say($t, $c = 'Gray') { Write-Host $t -ForegroundColor $c }
function Step($n, $t) { Write-Host ''; Write-Host "── Étape $n · $t" -ForegroundColor Yellow }
function Ask($q) { $r = Read-Host "$q (O/n)"; return ($r -eq '' -or $r -match '^[oOyY]') }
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
# copie:debut (vérifié par tests/kit/test_installateur.py : chaque fichier que docker-compose.yml monte doit exister)
New-Item -ItemType Directory -Force $dest | Out-Null
Copy-Item (Join-Path $kit 'docker-compose.yml') $dest -Force
Copy-Item (Join-Path $kit 'ui') $dest -Recurse -Force
Copy-Item (Join-Path $kit 'branding') $dest -Recurse -Force
if (Test-Path (Join-Path $kit 'ava.ico')) { Copy-Item (Join-Path $kit 'ava.ico') $dest -Force }
$mf = (Get-Content (Join-Path $kit 'Modelfile.ava.template') -Raw -Encoding UTF8).Replace('{{MODEL}}', $model).Replace('{{CTX}}', "$ctx").Replace('{{PRENOM}}', $prenom.Trim())
[IO.File]::WriteAllText((Join-Path $dest 'Modelfile.ava'), $mf, (New-Object Text.UTF8Encoding $false))
# copie:fin
Say "  Dossier d'Ava : $dest" 'Green'

Step 5 "Téléchargement du modèle $model (quelques Go, c'est l'étape la plus longue)"
& $ollama pull $model; if ($LASTEXITCODE) { Stop-Kit 'Le téléchargement du modèle a échoué (connexion Internet ?).' }
& $ollama pull nomic-embed-text; if ($LASTEXITCODE) { Stop-Kit 'Le téléchargement du modèle de recherche dans les documents a échoué.' }
Push-Location $dest; & $ollama create ava -f Modelfile.ava; $rc = $LASTEXITCODE; Pop-Location
if ($rc) { Stop-Kit 'La création du modèle « ava » a échoué.' }
Say '  Modèle « ava » : prêt' 'Green'

Step 6 'Démarrage de l''interface (premier lancement : téléchargement d''environ 4 Go)'
# --force-recreate : après une mise à jour, l'interface relit les nouveaux fichiers d'Ava (copiés au démarrage).
# Les comptes et les conversations restent dans le volume « ava-data », qui n'est jamais effacé ici.
Push-Location $dest; docker compose -p ava up -d --force-recreate; $rc = $LASTEXITCODE; Pop-Location
if ($rc) { Stop-Kit 'Docker n''a pas pu démarrer l''interface.' }
$t0 = Get-Date; $ok = $false
while (-not $ok -and ((Get-Date) - $t0).TotalMinutes -lt 10) {
    try { $ok = (Invoke-WebRequest "$url/health" -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200 } catch { Start-Sleep 5 }
}
if (-not $ok) { Stop-Kit "L'interface ne répond pas encore. Attends quelques minutes puis ouvre $url" }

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
Say '   • ensuite, discute avec Ava. Tout reste sur ce PC.'
Say ''
Say "  Pour revenir plus tard : l'icône « Ava » sur le Bureau ($url)."
Say "  Ava démarre avec Docker Desktop ; si la page ne répond pas, ouvre d'abord Docker Desktop."
Start-Process "$url/"
Read-Host 'Appuie sur Entrée pour fermer'
