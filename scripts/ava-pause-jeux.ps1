#Requires -Version 5.1
<#
.SYNOPSIS
    Met Ava en pause pendant un jeu Steam, puis la réveille à la fermeture du jeu.
.DESCRIPTION
    Guetteur invisible, sans IA et sans connexion à Internet. Il lit dans Windows le numéro du jeu que Steam dit ouvert.

    Pendant un jeu : Ollama (le moteur d'IA) est éteint, une réponse déjà commencée a 30 secondes pour finir, et une petite
    doublure prend sa place sur ce PC (127.0.0.1:11434). La doublure donne la liste des modèles et refuse tout calcul :
      - le site d'Ava reste ouvert ; le filtre « Ava – Pause » voit la doublure et affiche un message clair ;
      - rien ne peut recharger un modèle (la page d'accueil en précharge un et les titres en appellent un autre) ;
      - la liste des modèles ne se vide pas (sinon : « Model not found », même après le jeu).
    À la fermeture du jeu : la doublure s'efface et Ollama est rallumé.

    Un jeu planté dont il ne reste que la fenêtre de rapport ne compte pas comme un jeu ouvert. Si ce script s'arrête en
    plein jeu, la tâche planifiée le relance en 10 minutes au plus et il termine la pause.
    Journal : %LOCALAPPDATA%\Ava\pause-jeux.log (début et fin des pauses ; le nom du jeu n'y est pas).
.PARAMETER Install
    Installe la tâche planifiée « Ava - pause pendant les jeux » (ouverture de session, sans droits d'administrateur).
.PARAMETER Retirer
    Retire la tâche planifiée et réveille Ava au besoin.
.PARAMETER Etat
    Dit si un jeu est détecté et si Ava est en pause, sans rien changer.
#>
param([switch]$Install, [switch]$Retirer, [switch]$Etat,
      [string]$CleSteam = 'HKCU:\Software\Valve\Steam',   # les tests utilisent une fausse clé
      [string]$Nom = '')                                   # et un autre nom (tâche, journal, état)

$suffixe = if ($Nom) { "-$Nom" } else { '' }
$TACHE = 'Ava - pause pendant les jeux' + $(if ($Nom) { " ($Nom)" })
$PORT = 11434
$OLLAMA = "http://127.0.0.1:$PORT"
$PAS_DES_JEUX = @('0', '431960', '228980', '250820')   # rien, Wallpaper Engine, composants Steam, SteamVR (accueil)
$RAPPORTS = 'crash|bugsplat|BsSndRpt|ErrorReport'      # fenêtres qui restent après un plantage

$dossierEtat = Join-Path $env:LOCALAPPDATA 'Ava'
New-Item -ItemType Directory -Force $dossierEtat | Out-Null
$journal = Join-Path $dossierEtat "pause-jeux$suffixe.log"
$fichierEtat = Join-Path $dossierEtat "pause-jeux$suffixe.json"
$utf8 = New-Object Text.UTF8Encoding $false
function Log($m) {
    if ((Test-Path $journal) -and (Get-Item $journal).Length -gt 1MB) { Move-Item $journal "$journal.old" -Force }
    [IO.File]::AppendAllText($journal, "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $m`r`n", $utf8)
}

Add-Type -TypeDefinition @'
using System; using System.Net; using System.Net.Sockets; using System.Runtime.InteropServices; using System.Text; using System.Text.RegularExpressions; using System.Threading;
namespace Ava {
  // Chemin d'un programme, même protégé par un anti-triche (droit de lecture minimal, sans ouvrir sa mémoire).
  public static class Prog {
    [DllImport("kernel32.dll")] static extern IntPtr OpenProcess(uint a, bool b, int pid);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern bool QueryFullProcessImageName(IntPtr h, int f, StringBuilder s, ref int n);
    public static string Chemin(int pid) {
      IntPtr h = OpenProcess(0x1000, false, pid); if (h == IntPtr.Zero) return "";
      try { var s = new StringBuilder(1024); int n = 1024; return QueryFullProcessImageName(h, 0, s, ref n) ? s.ToString() : ""; }
      finally { CloseHandle(h); }
    }
  }
  // Doublure d'Ollama : liste des modèles, aucun calcul. N'écoute que sur ce PC (127.0.0.1), comme Ollama.
  public class Doublure {
    readonly string version, modeles; TcpListener porte; volatile bool ouverte;
    public Doublure(string version, string modeles) { this.version = version; this.modeles = modeles; }
    public bool Ouvrir(int port) {
      try { porte = new TcpListener(IPAddress.Loopback, port); porte.ExclusiveAddressUse = true; porte.Start(); }
      catch (SocketException) { return false; }
      ouverte = true;
      var t = new Thread(Accueillir); t.IsBackground = true; t.Start();
      return true;
    }
    public void Fermer() { ouverte = false; if (porte != null) porte.Stop(); }
    void Accueillir() {
      while (ouverte) {
        TcpClient c;
        try { c = porte.AcceptTcpClient(); } catch (Exception) { if (!ouverte) return; Thread.Sleep(200); continue; }
        ThreadPool.QueueUserWorkItem(Repondre, c);
      }
    }
    void Repondre(object o) {
      try { using (var c = (TcpClient)o) {
        c.ReceiveTimeout = 5000; c.SendTimeout = 5000;
        var s = c.GetStream(); var tete = new StringBuilder(); int b;
        while (tete.Length < 65536 && (b = s.ReadByte()) >= 0) {
          tete.Append((char)b);
          if (b == 10 && tete.Length > 3 && tete[tete.Length - 2] == 13 && tete[tete.Length - 3] == 10) break;
        }
        string e = tete.ToString(); string[] mots = e.Split(' '); if (mots.Length < 2) return;
        if (Regex.IsMatch(e, @"\nexpect:\s*100-continue", RegexOptions.IgnoreCase)) Ecrire(s, "HTTP/1.1 100 Continue\r\n\r\n");
        // Le corps est lu jusqu'au bout et jeté : couper la connexion avant donnerait une erreur réseau au lieu d'un refus.
        var m = Regex.Match(e, @"\ncontent-length:\s*(\d+)", RegexOptions.IgnoreCase);
        long reste = m.Success ? long.Parse(m.Groups[1].Value) : 0; var tampon = new byte[65536];
        while (reste > 0) { int n = s.Read(tampon, 0, (int)Math.Min(reste, tampon.Length)); if (n <= 0) break; reste -= n; }
        string chemin = mots[1].Split('?')[0], etat = "200 OK", corps;
        if (chemin == "/") corps = "Ollama is running";
        else if (chemin == "/api/version") corps = "{\"version\":\"" + version + "\",\"ava_pause\":true}";
        else if (chemin == "/api/tags") corps = modeles;
        else if (chemin == "/api/ps") corps = "{\"models\":[]}";
        else { etat = "503 Service Unavailable"; corps = "{\"error\":\"Ava fait une petite pause, elle revient bient\\u00f4t.\"}"; }
        byte[] r = Encoding.UTF8.GetBytes(corps);
        Ecrire(s, "HTTP/1.1 " + etat + "\r\nContent-Type: " + (chemin == "/" ? "text/plain" : "application/json; charset=utf-8") + "\r\nContent-Length: " + r.Length + "\r\nConnection: close\r\n\r\n");
        if (mots[0] != "HEAD") s.Write(r, 0, r.Length);
        s.Flush(); c.Client.Shutdown(SocketShutdown.Send);
      } } catch (Exception) { }
    }
    static void Ecrire(NetworkStream s, string t) { byte[] x = Encoding.ASCII.GetBytes(t); s.Write(x, 0, x.Length); }
  }
}
'@

# ---------- Le jeu ----------
function Get-JeuAnnonce {
    # Numéro du jeu que Steam dit ouvert ('' si aucun). Un « non-jeu » comme Wallpaper Engine peut cacher un vrai jeu.
    $id = [string](Get-ItemProperty $CleSteam -ErrorAction SilentlyContinue).RunningAppID
    if (-not $id -or $id -eq '0') { return '' }
    if ($id -notin $PAS_DES_JEUX) { return $id }
    foreach ($a in Get-ChildItem "$CleSteam\Apps" -ErrorAction SilentlyContinue) {
        if ($a.PSChildName -notin $PAS_DES_JEUX -and $a.GetValue('Running') -eq 1) { return $a.PSChildName }
    }
    return ''
}

$dossiers = @{}
function Get-DossierJeu($id) {
    if ($dossiers.ContainsKey($id)) { return $dossiers[$id] }
    $trouve = ''
    $steam = (Get-ItemProperty $CleSteam -ErrorAction SilentlyContinue).SteamPath
    $vdf = if ($steam) { Join-Path $steam 'steamapps\libraryfolders.vdf' }
    if ($vdf -and (Test-Path $vdf)) {
        foreach ($m in [regex]::Matches([IO.File]::ReadAllText($vdf), '"path"\s+"([^"]+)"')) {
            $apps = [IO.Path]::Combine($m.Groups[1].Value.Replace('\\', '\'), 'steamapps')
            $acf = [IO.Path]::Combine($apps, "appmanifest_$id.acf")
            if ([IO.File]::Exists($acf)) {
                $d = [regex]::Match([IO.File]::ReadAllText($acf), '"installdir"\s+"([^"]+)"').Groups[1].Value
                if ($d) { $trouve = [IO.Path]::Combine($apps, 'common', $d) + '\' }
                break
            }
        }
    }
    $dossiers[$id] = $trouve
    return $trouve
}

function Test-Jeu {
    $id = Get-JeuAnnonce
    if (-not $id) { return $false }
    # Steam fermé de force : le numéro peut rester inscrit.
    $steamPid = [int](Get-ItemProperty "$CleSteam\ActiveProcess" -ErrorAction SilentlyContinue).pid
    if (-not $steamPid -or -not (Get-Process -Id $steamPid -ErrorAction SilentlyContinue)) { return $false }
    # Seulement des fenêtres de rapport dans le dossier du jeu : il a planté. Aucun programme : le jeu démarre, ou il
    # passe par un autre lanceur ; on croit Steam.
    $dossier = Get-DossierJeu $id
    if (-not $dossier) { return $true }
    $noms = @(foreach ($p in Get-Process) {
        $c = [Ava.Prog]::Chemin($p.Id)
        if ($c -and $c.StartsWith($dossier, [StringComparison]::OrdinalIgnoreCase)) { [IO.Path]::GetFileName($c) }
    })
    if (-not $noms.Count) { return $true }
    return [bool]@($noms | Where-Object { $_ -notmatch $RAPPORTS }).Count
}

# ---------- Le moteur d'IA et sa doublure ----------
function Get-Moteur { try { $v = Invoke-RestMethod "$OLLAMA/api/version" -TimeoutSec 3; if (-not $v.ava_pause) { $v } } catch { } }   # rien si éteint ou en pause
function Get-Modeles { try { @((Invoke-RestMethod "$OLLAMA/api/ps" -TimeoutSec 5).models | Where-Object { $_ }) } catch { @() } }
function Read-Etat { try { [IO.File]::ReadAllText($fichierEtat) | ConvertFrom-Json } catch { $null } }
function Write-Etat($e) { [IO.File]::WriteAllText($fichierEtat, ($e | ConvertTo-Json), $utf8) }
function Find-Ollama {
    foreach ($p in Get-Process -Name 'ollama' -ErrorAction SilentlyContinue) { $c = [Ava.Prog]::Chemin($p.Id); if ($c) { return $c } }
    $c = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'; if (Test-Path $c) { return $c }
    $c = Get-Command ollama -ErrorAction SilentlyContinue; if ($c) { return $c.Source }
}

function Update-Etat([bool]$enPause) {
    # Note ce qu'il faut pour remplacer Ollama, puis le rallumer comme il était. S'il ne répond pas (démarrage, mise à jour),
    # les renseignements de la fois précédente sont gardés : la doublure a toujours une liste de modèles à donner.
    $avant = Read-Etat
    $etat = [ordered]@{ en_pause = $enPause; appli = [bool]$avant.appli; ollama = $avant.ollama
                        version = $(if ($avant.version) { $avant.version } else { '0.0.0' }); modeles = $(if ($avant.modeles) { $avant.modeles } else { '{"models":[]}' }) }
    $v = Get-Moteur
    if ($v) {
        $etat.version = [string]$v.version
        $etat.appli = [bool](Get-Process -Name 'ollama app' -ErrorAction SilentlyContinue)
        $etat.ollama = Find-Ollama
        # Texte exact de la liste (octets UTF-8) : la doublure la redonne telle quelle.
        try { $w = New-Object Net.WebClient; $etat.modeles = [Text.Encoding]::UTF8.GetString($w.DownloadData("$OLLAMA/api/tags")) } catch { }
    }
    Write-Etat $etat
    return $etat
}

$script:doublure = $null
function Enter-Pause {
    # Renvoie $true quand Ollama est éteint et que la doublure a pris sa place.
    $etat = Update-Etat $true
    # Un modèle inactif part tout de suite ; une réponse en cours a 30 secondes pour finir.
    $fin = (Get-Date).AddSeconds(30)
    foreach ($m in @(Get-Modeles)) {
        $corps = @{ model = $m.name; keep_alive = 0 } | ConvertTo-Json
        try { Invoke-RestMethod "$OLLAMA/api/generate" -Method Post -Body $corps -ContentType 'application/json' -TimeoutSec 5 | Out-Null } catch { }
    }
    while ((Get-Date) -lt $fin -and @(Get-Modeles | Where-Object { $_.name -notlike '*embed*' }).Count) { Start-Sleep -Milliseconds 500 }
    # L'icône d'Ollama d'abord, sinon elle rallume le moteur. « llama-server » : seulement celui d'Ollama.
    $chez = if ($etat.ollama) { (Split-Path -Parent $etat.ollama) + '\' } else { '' }
    foreach ($n in 'ollama app', 'ollama', 'llama-server') {
        Get-Process -Name $n -ErrorAction SilentlyContinue |
            Where-Object { $n -ne 'llama-server' -or ($chez -and [Ava.Prog]::Chemin($_.Id).StartsWith($chez, [StringComparison]::OrdinalIgnoreCase)) } |
            Stop-Process -Force -ErrorAction SilentlyContinue
    }
    $d = New-Object Ava.Doublure($etat.version, $etat.modeles)
    for ($i = 0; $i -lt 20; $i++) { if ($d.Ouvrir($PORT)) { $script:doublure = $d; return $true }; Start-Sleep -Milliseconds 100 }
    return $false
}

function Exit-Pause {
    # Rallume Ollama comme il était : script de l'installation s'il existe, sinon son icône, sinon le moteur seul.
    if ($script:doublure) { $script:doublure.Fermer(); $script:doublure = $null }
    $etat = Read-Etat
    $exe = if ($etat.ollama -and (Test-Path $etat.ollama)) { $etat.ollama } else { Find-Ollama }
    if (-not (Get-Moteur)) {
        $serve = Join-Path (Split-Path -Parent $PSScriptRoot) 'ollama-serve.ps1'
        $icone = if ($exe) { Join-Path (Split-Path -Parent $exe) 'ollama app.exe' }
        # Programmes séparés, sans tuyau : Ollama ne dépend pas de ce script.
        if (Test-Path $serve) { Start-Process powershell.exe -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$serve`"") }
        elseif ($etat.appli -and $icone -and (Test-Path $icone)) { Start-Process $icone -ArgumentList 'hidden' -WindowStyle Hidden }
        elseif ($exe) { Start-Process $exe -ArgumentList 'serve' -WindowStyle Hidden }
        for ($i = 0; $i -lt 80 -and -not (Get-Moteur); $i++) {
            if ($i -eq 40 -and $exe) { Start-Process $exe -ArgumentList 'serve' -WindowStyle Hidden }   # l'icône n'a rien rallumé
            Start-Sleep -Milliseconds 500
        }
    }
    if (-not (Get-Moteur)) { return $false }
    if ($etat) { $etat.en_pause = $false; Write-Etat $etat }
    return $true
}

# ---------- Commandes ----------
function Stop-Guetteur {
    # Arrêter la tâche n'arrête pas le script lui-même (lancé sans fenêtre par conhost) : on l'arrête par sa ligne de commande.
    if (Get-ScheduledTask -TaskName $TACHE -ErrorAction SilentlyContinue) { Stop-ScheduledTask -TaskName $TACHE -ErrorAction SilentlyContinue }
    Get-CimInstance Win32_Process -Filter "Name='powershell.exe' OR Name='conhost.exe'" | Where-Object {
        $_.ProcessId -ne $PID -and $_.CommandLine -like '*ava-pause-jeux.ps1*' -and $_.CommandLine -notmatch '\s-(Install|Retirer|Etat)\b' -and
        $(if ($Nom) { $_.CommandLine -match ('\s-Nom\s+"?' + [regex]::Escape($Nom) + '"?(\s|$)') } else { $_.CommandLine -notmatch '\s-Nom\s' })
    } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Milliseconds 500
}
if ($Install) {
    $arg = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$($MyInvocation.MyCommand.Path)`""
    if ($Nom) { $arg += " -Nom `"$Nom`" -CleSteam `"$CleSteam`"" }
    $set = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero)
    $quand = @((New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME),
               (New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes 10)))
    # Mise à jour : l'ancien guetteur s'arrête avant que le nouveau prenne sa place.
    Stop-Guetteur
    Register-ScheduledTask -TaskName $TACHE -Force -Settings $set -Trigger $quand `
        -Description 'Met Ava en pause pendant un jeu Steam et la réveille à la fermeture. Sans IA, sans connexion à Internet.' `
        -Action (New-ScheduledTaskAction -Execute 'conhost.exe' -Argument $arg) -ErrorAction Stop | Out-Null
    Start-ScheduledTask -TaskName $TACHE
    Write-Output "Tâche « $TACHE » installée et démarrée."
    return
}
if ($Retirer) {
    Stop-Guetteur
    Unregister-ScheduledTask -TaskName $TACHE -Confirm:$false -ErrorAction SilentlyContinue
    if ((Read-Etat).en_pause) { Exit-Pause | Out-Null }
    Write-Output "Tâche « $TACHE » retirée."
    return
}
if ($Etat) {
    Write-Output ("Steam annonce un jeu : {0} ; jeu vraiment ouvert : {1} ; Ava en pause : {2}" -f $(if (Get-JeuAnnonce) { 'oui' } else { 'non' }),
        $(if (Test-Jeu) { 'oui' } else { 'non' }), $(if ((Read-Etat).en_pause) { 'oui' } else { 'non' }))
    return
}

# ---------- Le guetteur (un seul à la fois) ----------
$mutex = New-Object System.Threading.Mutex($false, "Local\AvaPauseJeux$suffixe")
try { $libre = $mutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $libre = $true }
if (-not $libre) { return }
$pause = [bool](Read-Etat).en_pause   # reste d'un guetteur arrêté en plein jeu : pause à poursuivre ou à terminer
try {
    Log 'Guetteur démarré'
    if (-not $pause) { Update-Etat $false | Out-Null }
    $absences = 0; $avertie = $false
    while ($true) {
        try {
            if (Test-Jeu) {
                $absences = 0
                if (-not $pause) { $pause = $true; $avertie = $false; Log 'Jeu ouvert → Ava en pause' }
                if (-not $script:doublure) {
                    if (Enter-Pause) { $avertie = $false; Log "Moteur d'IA éteint" }
                    elseif (-not $avertie) { $avertie = $true; Log "Moteur d'IA pas encore éteint → nouvel essai" }
                }
            } elseif ($pause -and ++$absences -ge 2) {
                # Deux absences de suite : un jeu qui se relance lui-même ne réveille pas Ava pour rien.
                if (Exit-Pause) { $pause = $false; $avertie = $false; Log 'Jeu fermé → Ava de retour' }
                elseif (-not $avertie) { $avertie = $true; Log "Moteur d'IA pas encore rallumé → nouvel essai" }
            }
        } catch { Log "ERREUR : $($_.Exception.Message)" }
        # Au repos : une seule valeur à lire. Jeu annoncé : les programmes sont parcourus, donc moins souvent.
        Start-Sleep -Seconds $(if ($pause -or (Get-JeuAnnonce)) { 8 } else { 3 })
    }
} finally {
    if ($pause) { Exit-Pause | Out-Null }
    $mutex.ReleaseMutex()
}
