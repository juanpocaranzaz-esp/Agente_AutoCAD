# installer_gui.ps1
# Asistente Visual de Instalacion y Configuracion del Agente AutoCAD 2021 MCP (v2.0.0)
# Compatible con Windows 10 y Windows 11 (PowerShell 5.1+)

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

[System.Windows.Forms.Application]::EnableVisualStyles()

$form = New-Object System.Windows.Forms.Form
$form.Text = "Instalador del Agente de AutoCAD 2021 MCP (v2.0.0)"
$form.Size = New-Object System.Drawing.Size(680, 800)
$form.StartPosition = "CenterScreen"
$form.FormBorderStyle = "FixedDialog"
$form.MaximizeBox = $false
$form.BackColor = [System.Drawing.Color]::FromArgb(248, 250, 252)

# --- Encabezado ---
$headerPanel = New-Object System.Windows.Forms.Panel
$headerPanel.Size = New-Object System.Drawing.Size(680, 80)
$headerPanel.Location = New-Object System.Drawing.Point(0, 0)
$headerPanel.BackColor = [System.Drawing.Color]::FromArgb(30, 58, 95)
$form.Controls.Add($headerPanel)

$titleLabel = New-Object System.Windows.Forms.Label
$titleLabel.Text = "Agente Autónomo AutoCAD 2021 MCP"
$titleLabel.Font = New-Object System.Drawing.Font("Segoe UI", 14, [System.Drawing.FontStyle]::Bold)
$titleLabel.ForeColor = [System.Drawing.Color]::White
$titleLabel.Location = New-Object System.Drawing.Point(24, 14)
$titleLabel.Size = New-Object System.Drawing.Size(630, 30)
$headerPanel.Controls.Add($titleLabel)

$subTitleLabel = New-Object System.Windows.Forms.Label
$subTitleLabel.Text = "Asistente de configuración de estaciones de trabajo"
$subTitleLabel.Font = New-Object System.Drawing.Font("Segoe UI", 9.5)
$subTitleLabel.ForeColor = [System.Drawing.Color]::FromArgb(226, 232, 240)
$subTitleLabel.Location = New-Object System.Drawing.Point(26, 44)
$subTitleLabel.Size = New-Object System.Drawing.Size(630, 24)
$headerPanel.Controls.Add($subTitleLabel)

# --- Helpers de UX: deteccion de Python y espera sin congelar la ventana ---
$script:WaitProcessKeepUI = {
    param([System.Diagnostics.Process]$Process)
    while ($Process -and -not $Process.HasExited) {
        [System.Windows.Forms.Application]::DoEvents()
        Start-Sleep -Milliseconds 150
    }
}

$script:TestPythonCandidate = {
    param([string]$ExePath, [string]$ExtraArg = "")
    if ([string]::IsNullOrWhiteSpace($ExePath)) { return $null }
    if ($ExePath -match "WindowsApps\\python") { return $null }
    try {
        $argStr = if ($ExtraArg) { "$ExtraArg -c `"import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}|{sys.executable}'); raise SystemExit(0 if sys.version_info >= (3, 10) else 2)`"" } else { "-c `"import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}|{sys.executable}'); raise SystemExit(0 if sys.version_info >= (3, 10) else 2)`"" }
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = $ExePath
        $psi.Arguments = $argStr
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $psi.UseShellExecute = $false
        $psi.CreateNoWindow = $true
        $p = [System.Diagnostics.Process]::Start($psi)
        if (-not $p.WaitForExit(5000)) {
            try { $p.Kill() } catch {}
            return $null
        }
        $out = ($p.StandardOutput.ReadToEnd()).Trim()
        if ($p.ExitCode -eq 0 -and $out -match "^(\d+\.\d+\.\d+)\|(.+)$") {
            $resolvedExe = $Matches[2].Trim()
            if ($resolvedExe -notmatch "WindowsApps\\python" -and (Test-Path $resolvedExe)) {
                return [PSCustomObject]@{ Version = $Matches[1]; Path = $resolvedExe }
            }
        }
    } catch {}
    return $null
}

$script:DetectPython = {
    $candidates = @()
    foreach ($cmdName in @("python", "py")) {
        $cmdObj = Get-Command $cmdName -ErrorAction SilentlyContinue
        if ($cmdObj -and $cmdObj.Source -and ($cmdObj.Source -notmatch "WindowsApps\\python")) {
            if ($cmdName -eq "py") {
                $candidates += @{ Exe = $cmdObj.Source; Arg = "-3" }
            } else {
                $candidates += @{ Exe = $cmdObj.Source; Arg = "" }
            }
        }
    }
    $localPyDir = Join-Path $env:LOCALAPPDATA "Programs\Python"
    if (Test-Path $localPyDir) {
        Get-ChildItem -Path $localPyDir -Directory -Filter "Python3*" -ErrorAction SilentlyContinue | Sort-Object Name -Descending | ForEach-Object {
            $exe = Join-Path $_.FullName "python.exe"
            if (Test-Path $exe) { $candidates += @{ Exe = $exe; Arg = "" } }
        }
    }
    foreach ($pfRoot in @("C:\Program Files", "C:\")) {
        Get-ChildItem -Path $pfRoot -Directory -Filter "Python3*" -ErrorAction SilentlyContinue | Sort-Object Name -Descending | ForEach-Object {
            $exe = Join-Path $_.FullName "python.exe"
            if (Test-Path $exe) { $candidates += @{ Exe = $exe; Arg = "" } }
        }
    }
    foreach ($cand in $candidates) {
        $info = & $script:TestPythonCandidate -ExePath $cand.Exe -ExtraArg $cand.Arg
        if ($info) { return $info }
    }
    return $null
}

# --- Grupo 1: Ubicación del Agente ---
$grpInstall = New-Object System.Windows.Forms.GroupBox
$grpInstall.Text = "1. ¿Dónde guardar el Agente?"
$grpInstall.Font = New-Object System.Drawing.Font("Segoe UI", 9.5, [System.Drawing.FontStyle]::Bold)
$grpInstall.Location = New-Object System.Drawing.Point(24, 96)
$grpInstall.Size = New-Object System.Drawing.Size(616, 150)
$form.Controls.Add($grpInstall)

$rbOpt1 = New-Object System.Windows.Forms.RadioButton
$rbOpt1.Text = "C:\AgenteCAD  (Recomendada - Sin espacios y ruta corta)"
$rbOpt1.Font = New-Object System.Drawing.Font("Segoe UI", 9.0)
$rbOpt1.Location = New-Object System.Drawing.Point(20, 26)
$rbOpt1.Size = New-Object System.Drawing.Size(560, 24)
$rbOpt1.Checked = $true
$grpInstall.Controls.Add($rbOpt1)

$userProfilePath = [System.IO.Path]::Combine($env:USERPROFILE, "AgenteCAD")
$rbOpt2 = New-Object System.Windows.Forms.RadioButton
$rbOpt2.Text = "$userProfilePath  (Carpeta del usuario actual)"
$rbOpt2.Font = New-Object System.Drawing.Font("Segoe UI", 9.0)
$rbOpt2.Location = New-Object System.Drawing.Point(20, 54)
$rbOpt2.Size = New-Object System.Drawing.Size(560, 24)
$grpInstall.Controls.Add($rbOpt2)

$rbOpt3 = New-Object System.Windows.Forms.RadioButton
$rbOpt3.Text = "Ruta personalizada:"
$rbOpt3.Font = New-Object System.Drawing.Font("Segoe UI", 9.0)
$rbOpt3.Location = New-Object System.Drawing.Point(20, 82)
$rbOpt3.Size = New-Object System.Drawing.Size(150, 24)
$grpInstall.Controls.Add($rbOpt3)

$txtCustomPath = New-Object System.Windows.Forms.TextBox
$txtCustomPath.Location = New-Object System.Drawing.Point(170, 82)
$txtCustomPath.Size = New-Object System.Drawing.Size(320, 24)
$txtCustomPath.Font = New-Object System.Drawing.Font("Segoe UI", 9.0)
$txtCustomPath.Enabled = $false
$grpInstall.Controls.Add($txtCustomPath)

$btnBrowseInstall = New-Object System.Windows.Forms.Button
$btnBrowseInstall.Text = "Examinar..."
$btnBrowseInstall.Location = New-Object System.Drawing.Point(500, 80)
$btnBrowseInstall.Size = New-Object System.Drawing.Size(95, 27)
$btnBrowseInstall.Font = New-Object System.Drawing.Font("Segoe UI", 9.0)
$btnBrowseInstall.Enabled = $false
$grpInstall.Controls.Add($btnBrowseInstall)

$lblPathWarning = New-Object System.Windows.Forms.Label
$lblPathWarning.Text = ""
$lblPathWarning.ForeColor = [System.Drawing.Color]::Firebrick
$lblPathWarning.Font = New-Object System.Drawing.Font("Segoe UI", 8.5)
$lblPathWarning.Location = New-Object System.Drawing.Point(20, 114)
$lblPathWarning.Size = New-Object System.Drawing.Size(575, 24)
$grpInstall.Controls.Add($lblPathWarning)

# Logica de seleccion de ruta
$script:GetSelectedInstallPath = {
    if ($rbOpt1.Checked) { return "C:\AgenteCAD" }
    elseif ($rbOpt2.Checked) { return $userProfilePath }
    else { return $txtCustomPath.Text.Trim() }
}

$script:CheckPathSafety = {
    $p = & $script:GetSelectedInstallPath
    if ([string]::IsNullOrWhiteSpace($p)) {
        $lblPathWarning.Text = "Aviso: Debes especificar una ruta válida."
        $lblPathWarning.ForeColor = [System.Drawing.Color]::Firebrick
        return $false
    }
    if ($p.ToLower().Contains("cad proyect")) {
        $lblPathWarning.Text = "Aviso: La ruta contiene 'cad proyect' (se activará modo staging de desarrollo)."
        $lblPathWarning.ForeColor = [System.Drawing.Color]::DarkOrange
        return $true
    }
    if ($p.Contains(" ")) {
        $lblPathWarning.Text = "Aviso: La ruta contiene espacios. Se recomienda 'C:\AgenteCAD' para AutoCAD."
        $lblPathWarning.ForeColor = [System.Drawing.Color]::DarkOrange
        return $true
    }
    $lblPathWarning.Text = "Ruta limpia y válida."
    $lblPathWarning.ForeColor = [System.Drawing.Color]::DarkGreen
    return $true
}

$rbOpt1.Add_CheckedChanged({
    $txtCustomPath.Enabled = $false
    $btnBrowseInstall.Enabled = $false
    & $script:CheckPathSafety
})

$rbOpt2.Add_CheckedChanged({
    $txtCustomPath.Enabled = $false
    $btnBrowseInstall.Enabled = $false
    & $script:CheckPathSafety
})

$rbOpt3.Add_CheckedChanged({
    $txtCustomPath.Enabled = $rbOpt3.Checked
    $btnBrowseInstall.Enabled = $rbOpt3.Checked
    & $script:CheckPathSafety
})

$txtCustomPath.Add_TextChanged({ & $script:CheckPathSafety })

$btnBrowseInstall.Add_Click({
    $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
    $dlg.Description = "Selecciona la carpeta donde deseas instalar el Agente de AutoCAD"
    if ($dlg.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
        $txtCustomPath.Text = $dlg.SelectedPath
    }
})

# --- Grupo 2: Biblioteca Externa de AutoLISP ---
$grpLisp = New-Object System.Windows.Forms.GroupBox
$grpLisp.Text = "2. Carpeta extra de rutinas AutoCAD (Opcional — podés dejarlo desmarcado)"
$grpLisp.Font = New-Object System.Drawing.Font("Segoe UI", 9.5, [System.Drawing.FontStyle]::Bold)
$grpLisp.Location = New-Object System.Drawing.Point(24, 256)
$grpLisp.Size = New-Object System.Drawing.Size(616, 100)
$form.Controls.Add($grpLisp)

$chkEnableExternalLisp = New-Object System.Windows.Forms.CheckBox
$chkEnableExternalLisp.Text = "Vincular una carpeta compartida con rutinas AutoLISP"
$chkEnableExternalLisp.Font = New-Object System.Drawing.Font("Segoe UI", 9.0)
$chkEnableExternalLisp.Location = New-Object System.Drawing.Point(20, 26)
$chkEnableExternalLisp.Size = New-Object System.Drawing.Size(560, 24)
$chkEnableExternalLisp.Checked = $false
$grpLisp.Controls.Add($chkEnableExternalLisp)

$txtLispNetworkPath = New-Object System.Windows.Forms.TextBox
$txtLispNetworkPath.Text = ""
$txtLispNetworkPath.Location = New-Object System.Drawing.Point(20, 58)
$txtLispNetworkPath.Size = New-Object System.Drawing.Size(470, 24)
$txtLispNetworkPath.Font = New-Object System.Drawing.Font("Segoe UI", 9.0)
$txtLispNetworkPath.Enabled = $false
$grpLisp.Controls.Add($txtLispNetworkPath)

$btnBrowseLisp = New-Object System.Windows.Forms.Button
$btnBrowseLisp.Text = "Examinar..."
$btnBrowseLisp.Location = New-Object System.Drawing.Point(500, 56)
$btnBrowseLisp.Size = New-Object System.Drawing.Size(95, 27)
$btnBrowseLisp.Font = New-Object System.Drawing.Font("Segoe UI", 9.0)
$btnBrowseLisp.Enabled = $false
$grpLisp.Controls.Add($btnBrowseLisp)

$chkEnableExternalLisp.Add_CheckedChanged({
    $txtLispNetworkPath.Enabled = $chkEnableExternalLisp.Checked
    $btnBrowseLisp.Enabled = $chkEnableExternalLisp.Checked
})

$btnBrowseLisp.Add_Click({
    $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
    $dlg.Description = "Selecciona la carpeta de rutinas AutoLISP externas"
    if ($dlg.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
        $txtLispNetworkPath.Text = $dlg.SelectedPath
    }
})

# --- Grupo 3: Consola de AutoCAD (accoreconsole.exe) ---
$grpAcad = New-Object System.Windows.Forms.GroupBox
$grpAcad.Text = "3. Tu AutoCAD instalado (detección automática)"
$grpAcad.Font = New-Object System.Drawing.Font("Segoe UI", 9.5, [System.Drawing.FontStyle]::Bold)
$grpAcad.Location = New-Object System.Drawing.Point(24, 366)
$grpAcad.Size = New-Object System.Drawing.Size(616, 90)
$form.Controls.Add($grpAcad)

$txtAcadPath = New-Object System.Windows.Forms.TextBox
$txtAcadPath.Location = New-Object System.Drawing.Point(20, 32)
$txtAcadPath.Size = New-Object System.Drawing.Size(470, 24)
$txtAcadPath.Font = New-Object System.Drawing.Font("Segoe UI", 9.0)
$grpAcad.Controls.Add($txtAcadPath)

$btnBrowseAcad = New-Object System.Windows.Forms.Button
$btnBrowseAcad.Text = "Examinar..."
$btnBrowseAcad.Location = New-Object System.Drawing.Point(500, 30)
$btnBrowseAcad.Size = New-Object System.Drawing.Size(95, 27)
$btnBrowseAcad.Font = New-Object System.Drawing.Font("Segoe UI", 9.0)
$grpAcad.Controls.Add($btnBrowseAcad)

$lblAcadStatus = New-Object System.Windows.Forms.Label
$lblAcadStatus.Text = ""
$lblAcadStatus.Font = New-Object System.Drawing.Font("Segoe UI", 8.5)
$lblAcadStatus.Location = New-Object System.Drawing.Point(20, 60)
$lblAcadStatus.Size = New-Object System.Drawing.Size(575, 22)
$grpAcad.Controls.Add($lblAcadStatus)

# Autodeteccion de accoreconsole
$candidateAcadPaths = @(
    "C:\Program Files\Autodesk\AutoCAD 2021\accoreconsole.exe",
    "C:\Program Files\Autodesk\AutoCAD 2022\accoreconsole.exe",
    "C:\Program Files\Autodesk\AutoCAD 2023\accoreconsole.exe",
    "C:\Program Files\Autodesk\AutoCAD 2024\accoreconsole.exe",
    "C:\Program Files\Autodesk\AutoCAD 2025\accoreconsole.exe",
    "C:\Program Files\Autodesk\AutoCAD 2026\accoreconsole.exe",
    "D:\Program Files\Autodesk\AutoCAD 2021\accoreconsole.exe",
    "D:\Program Files\Autodesk\AutoCAD 2022\accoreconsole.exe",
    "D:\Program Files\Autodesk\AutoCAD 2023\accoreconsole.exe",
    "D:\Program Files\Autodesk\AutoCAD 2024\accoreconsole.exe",
    "D:\Program Files\Autodesk\AutoCAD 2025\accoreconsole.exe",
    "D:\Program Files\Autodesk\AutoCAD 2026\accoreconsole.exe"
)
$foundAcad = $null
foreach ($c in $candidateAcadPaths) {
    if (Test-Path $c) {
        $foundAcad = $c
        break
    }
}
if ($foundAcad) {
    $txtAcadPath.Text = $foundAcad
    $lblAcadStatus.Text = "Detectado automáticamente en disco."
    $lblAcadStatus.ForeColor = [System.Drawing.Color]::DarkGreen
} else {
    $txtAcadPath.Text = "C:\Program Files\Autodesk\AutoCAD 2021\accoreconsole.exe"
    $lblAcadStatus.Text = "Ruta predeterminada (verifica si tu instalación es personalizada)."
    $lblAcadStatus.ForeColor = [System.Drawing.Color]::DarkOrange
}

$btnBrowseAcad.Add_Click({
    $dlg = New-Object System.Windows.Forms.OpenFileDialog
    $dlg.Filter = "AutoCAD Core Console (accoreconsole.exe)|accoreconsole.exe|Todos los archivos (*.*)|*.*"
    $dlg.Title = "Selecciona accoreconsole.exe de tu versión de AutoCAD"
    if ($dlg.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
        $txtAcadPath.Text = $dlg.FileName
        $lblAcadStatus.Text = "Ruta seleccionada manualmente."
        $lblAcadStatus.ForeColor = [System.Drawing.Color]::DarkGreen
    }
})

# --- Grupo 4: Requisitos del Sistema (Python 3.10+) ---
$grpPython = New-Object System.Windows.Forms.GroupBox
$grpPython.Text = "4. Requisito del sistema (Python 3.10+)"
$grpPython.Font = New-Object System.Drawing.Font("Segoe UI", 9.5, [System.Drawing.FontStyle]::Bold)
$grpPython.Location = New-Object System.Drawing.Point(24, 466)
$grpPython.Size = New-Object System.Drawing.Size(616, 68)
$form.Controls.Add($grpPython)

$lblPythonStatus = New-Object System.Windows.Forms.Label
$lblPythonStatus.Text = "Comprobando Python..."
$lblPythonStatus.Font = New-Object System.Drawing.Font("Segoe UI", 9.0)
$lblPythonStatus.Location = New-Object System.Drawing.Point(20, 28)
$lblPythonStatus.Size = New-Object System.Drawing.Size(420, 24)
$grpPython.Controls.Add($lblPythonStatus)

$btnInstallPython = New-Object System.Windows.Forms.Button
$btnInstallPython.Text = "Instalar Python..."
$btnInstallPython.Location = New-Object System.Drawing.Point(450, 24)
$btnInstallPython.Size = New-Object System.Drawing.Size(145, 28)
$btnInstallPython.Font = New-Object System.Drawing.Font("Segoe UI", 9.0)
$btnInstallPython.Visible = $false
$grpPython.Controls.Add($btnInstallPython)

$script:DetectedPython = $null
$script:RefreshPythonStatus = {
    $script:DetectedPython = & $script:DetectPython
    if ($script:DetectedPython) {
        $lblPythonStatus.Text = "Python $($script:DetectedPython.Version) detectado correctamente."
        $lblPythonStatus.ForeColor = [System.Drawing.Color]::DarkGreen
        $btnInstallPython.Visible = $false
    } else {
        $lblPythonStatus.Text = "No se encontró Python 3.10+. Hacé clic en 'Instalar Python...'."
        $lblPythonStatus.ForeColor = [System.Drawing.Color]::Firebrick
        $btnInstallPython.Visible = $true
    }
}
& $script:RefreshPythonStatus

$btnInstallPython.Add_Click({
    $wingetCmd = Get-Command winget -ErrorAction SilentlyContinue
    if ($wingetCmd) {
        $resp = [System.Windows.Forms.MessageBox]::Show(
            "¿Querés instalar Python 3.12 automáticamente con Windows (winget)?`n`nElegí 'No' si preferís abrir la página oficial de descarga.",
            "Instalar Python",
            [System.Windows.Forms.MessageBoxButtons]::YesNoCancel,
            [System.Windows.Forms.MessageBoxIcon]::Question
        )
        if ($resp -eq [System.Windows.Forms.DialogResult]::Yes) {
            $btnInstallPython.Enabled = $false
            $lblPythonStatus.Text = "Instalando Python 3.12 (esperá un momento)..."
            $lblPythonStatus.ForeColor = [System.Drawing.Color]::DarkOrange
            $form.Refresh()
            try {
                $wp = Start-Process -FilePath $wingetCmd.Source -ArgumentList "install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements" -NoNewWindow -PassThru
                & $script:WaitProcessKeepUI $wp
            } catch {}
            $btnInstallPython.Enabled = $true
            & $script:RefreshPythonStatus
            if (-not $script:DetectedPython) {
                [System.Windows.Forms.MessageBox]::Show(
                    "La instalación finalizó, pero Windows todavía no actualizó la ruta.`nCerrá y volvé a abrir 'instalar.bat'. Si sigue faltando, descargalo desde python.org marcando 'Add python.exe to PATH'.",
                    "Reabrir instalador",
                    [System.Windows.Forms.MessageBoxButtons]::OK,
                    [System.Windows.Forms.MessageBoxIcon]::Information
                )
            }
            return
        } elseif ($resp -ne [System.Windows.Forms.DialogResult]::No) {
            return
        }
    }
    Start-Process "https://www.python.org/downloads/"
    [System.Windows.Forms.MessageBox]::Show(
        "Se abrió la página oficial de Python.`n`nAl instalarlo, recordá marcar la casilla 'Add python.exe to PATH'.`nCuando termines, cerrá y volvé a abrir 'instalar.bat'.",
        "Descarga manual de Python",
        [System.Windows.Forms.MessageBoxButtons]::OK,
        [System.Windows.Forms.MessageBoxIcon]::Information
    )
})

# --- Grupo 5: Configuracion de IDEs de IA ---
$grpIdes = New-Object System.Windows.Forms.GroupBox
$grpIdes.Text = "5. ¿Qué programa de IA usás?"
$grpIdes.Font = New-Object System.Drawing.Font("Segoe UI", 9.5, [System.Drawing.FontStyle]::Bold)
$grpIdes.Location = New-Object System.Drawing.Point(24, 544)
$grpIdes.Size = New-Object System.Drawing.Size(616, 110)
$form.Controls.Add($grpIdes)

$hasAntigravity = (Test-Path (Join-Path $env:USERPROFILE ".gemini"))
$hasCodex = (Test-Path (Join-Path $env:USERPROFILE ".codex"))
$hasClaude = (Test-Path ([System.IO.Path]::Combine($env:APPDATA, "Claude")))
if (-not ($hasAntigravity -or $hasCodex -or $hasClaude)) {
    $hasAntigravity = $true
}

$chkAntigravity = New-Object System.Windows.Forms.CheckBox
$chkAntigravity.Text = "Google Antigravity (recomendado)"
$chkAntigravity.Font = New-Object System.Drawing.Font("Segoe UI", 9.0)
$chkAntigravity.Location = New-Object System.Drawing.Point(20, 24)
$chkAntigravity.Size = New-Object System.Drawing.Size(560, 24)
$chkAntigravity.Checked = $hasAntigravity
$grpIdes.Controls.Add($chkAntigravity)

$chkCodex = New-Object System.Windows.Forms.CheckBox
$chkCodex.Text = "OpenAI Codex"
$chkCodex.Font = New-Object System.Drawing.Font("Segoe UI", 9.0)
$chkCodex.Location = New-Object System.Drawing.Point(20, 50)
$chkCodex.Size = New-Object System.Drawing.Size(560, 24)
$chkCodex.Checked = $hasCodex
$grpIdes.Controls.Add($chkCodex)

$chkClaude = New-Object System.Windows.Forms.CheckBox
$chkClaude.Text = "Claude Desktop"
$chkClaude.Font = New-Object System.Drawing.Font("Segoe UI", 9.0)
$chkClaude.Location = New-Object System.Drawing.Point(20, 76)
$chkClaude.Size = New-Object System.Drawing.Size(560, 24)
$chkClaude.Checked = $hasClaude
$grpIdes.Controls.Add($chkClaude)

# --- Barra Inferior: Estado y Botones ---
$lblStatusBottom = New-Object System.Windows.Forms.Label
$lblStatusBottom.Text = "Listo para iniciar la instalación."
$lblStatusBottom.Font = New-Object System.Drawing.Font("Segoe UI", 9.0, [System.Drawing.FontStyle]::Italic)
$lblStatusBottom.Location = New-Object System.Drawing.Point(24, 666)
$lblStatusBottom.Size = New-Object System.Drawing.Size(616, 24)
$form.Controls.Add($lblStatusBottom)

$progressBar = New-Object System.Windows.Forms.ProgressBar
$progressBar.Location = New-Object System.Drawing.Point(24, 692)
$progressBar.Size = New-Object System.Drawing.Size(616, 18)
$progressBar.Visible = $false
$form.Controls.Add($progressBar)

$btnCancel = New-Object System.Windows.Forms.Button
$btnCancel.Text = "Cancelar"
$btnCancel.Location = New-Object System.Drawing.Point(400, 720)
$btnCancel.Size = New-Object System.Drawing.Size(110, 32)
$btnCancel.Font = New-Object System.Drawing.Font("Segoe UI", 9.5)
$form.Controls.Add($btnCancel)
$btnCancel.Add_Click({ $form.Close() })

$btnInstall = New-Object System.Windows.Forms.Button
$btnInstall.Text = "Instalar y Configurar"
$btnInstall.Location = New-Object System.Drawing.Point(490, 720)
$btnInstall.Size = New-Object System.Drawing.Size(150, 32)
$btnInstall.Font = New-Object System.Drawing.Font("Segoe UI", 9.5, [System.Drawing.FontStyle]::Bold)
$btnInstall.BackColor = [System.Drawing.Color]::FromArgb(30, 58, 95)
$btnInstall.ForeColor = [System.Drawing.Color]::White
$form.Controls.Add($btnInstall)

# --- Proceso de Instalacion ---
$btnInstall.Add_Click({
    $targetDir = & $script:GetSelectedInstallPath
    if ([string]::IsNullOrWhiteSpace($targetDir)) {
        [System.Windows.Forms.MessageBox]::Show("Por favor especifica una ruta de instalación válida.", "Error de Ruta", [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Warning)
        return
    }

    $acadExe = $txtAcadPath.Text.Trim()
    $lispNetwork = if ($chkEnableExternalLisp.Checked) { $txtLispNetworkPath.Text.Trim() } else { "" }

    # Desactivar controles durante la instalacion
    $btnInstall.Enabled = $false
    $btnCancel.Enabled = $false
    $progressBar.Visible = $true
    $progressBar.Value = 10

    $lblStatusBottom.Text = "[1/5] Extrayendo archivos del paquete de especificación..."
    $form.Refresh()

    try {
        # 1. Localizar archivo JSON maestro de especificacion o directorio fuente
        $scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Definition }
        if (-not $scriptDir) { $scriptDir = (Get-Location).Path }

        $sourceJson = $null
        $candJsons = Get-ChildItem -Path $scriptDir -Filter "especificacion_del_agente_y_mcp_autocad_2021-V*.json" | Sort-Object Name -Descending
        if ($candJsons.Count -gt 0) {
            $sourceJson = $candJsons[0].FullName
        }

        # 2. Desempaquetar o copiar archivos a la carpeta destino
        New-Item -ItemType Directory -Path $targetDir -Force | Out-Null

        if ($sourceJson) {
            $rawJson = Get-Content -Path $sourceJson -Raw -Encoding UTF8 | ConvertFrom-Json
            foreach ($d in $rawJson.directory_tree) {
                $dPath = Join-Path $targetDir $d
                New-Item -ItemType Directory -Path $dPath -Force | Out-Null
            }
            foreach ($f in $rawJson.files) {
                $rel = $f.path
                $cnt = $f.content
                $outPath = Join-Path $targetDir $rel
                $outDir = Split-Path $outPath -Parent
                if (-not (Test-Path $outDir)) { New-Item -ItemType Directory -Path $outDir -Force | Out-Null }
                [System.IO.File]::WriteAllText($outPath, $cnt, [System.Text.UTF8Encoding]::new($false))
            }
        } elseif (Test-Path (Join-Path $scriptDir "mcp-autocad\server.py")) {
            # Modo repositorio crudo / directorio fuente
            $resolvedSrc = (Resolve-Path $scriptDir).Path
            $resolvedDst = (Resolve-Path $targetDir -ErrorAction SilentlyContinue)
            $dstPath = if ($resolvedDst) { $resolvedDst.Path } else { $targetDir }
            if ($resolvedSrc -ne $dstPath) {
                foreach ($item in @(".agents", "docs", "lisp-library", "mcp-autocad", "scripts", "requirements.txt", "setup_local.bat", "AGENTS.md", "MEMORY.md", ".gitignore", "README.md", "LICENSE", "run_tests_v2.0.0.py")) {
                    $itemSrc = Join-Path $scriptDir $item
                    if (Test-Path $itemSrc) {
                        $itemDst = Join-Path $targetDir $item
                        if (Test-Path -Path $itemSrc -PathType Container) {
                            New-Item -ItemType Directory -Path $itemDst -Force | Out-Null
                            Copy-Item -Path (Join-Path $itemSrc "*") -Destination $itemDst -Recurse -Force
                        } else {
                            Copy-Item -Path $itemSrc -Destination $itemDst -Force
                        }
                    }
                }
            }
        } else {
            throw "No se encontró el archivo de especificación JSON ni los archivos del servidor en $scriptDir."
        }

        # Asegurar copia de instaladores auxiliares, documentación, scripts y pruebas en destino
        foreach ($aux in @("installer_gui.ps1", "instalar.bat", "unpack_spec.py", "pack_spec.py", "README.md", "LICENSE", "run_tests_v2.0.0.py", "docs", "scripts")) {
            $auxSrc = Join-Path $scriptDir $aux
            if (Test-Path $auxSrc) {
                $auxDst = Join-Path $targetDir $aux
                $srcFull = [System.IO.Path]::GetFullPath($auxSrc)
                $dstFull = [System.IO.Path]::GetFullPath($auxDst)
                if ($srcFull -ne $dstFull) {
                    if (Test-Path -Path $auxSrc -PathType Container) {
                        New-Item -ItemType Directory -Path $auxDst -Force | Out-Null
                        Copy-Item -Path (Join-Path $auxSrc "*") -Destination $auxDst -Recurse -Force
                    } else {
                        Copy-Item -Path $auxSrc -Destination $auxDst -Force
                    }
                }
            }
        }
        if ($sourceJson) {
            $specDst = Join-Path $targetDir (Split-Path $sourceJson -Leaf)
            $srcFull = [System.IO.Path]::GetFullPath($sourceJson)
            $dstFull = [System.IO.Path]::GetFullPath($specDst)
            if ($srcFull -ne $dstFull) {
                Copy-Item -Path $sourceJson -Destination $specDst -Force
            }
        }

        # Asegurar existencia de carpetas operativas esenciales
        New-Item -ItemType Directory -Path (Join-Path $targetDir "mcp-autocad\temp") -Force | Out-Null
        New-Item -ItemType Directory -Path (Join-Path $targetDir "mcp-autocad\logs") -Force | Out-Null
        New-Item -ItemType Directory -Path (Join-Path $targetDir "lisp-library") -Force | Out-Null
        New-Item -ItemType Directory -Path (Join-Path $targetDir "docs") -Force | Out-Null
        New-Item -ItemType Directory -Path (Join-Path $targetDir "scripts") -Force | Out-Null
        New-Item -ItemType Directory -Path (Join-Path $targetDir ".agents\audits") -Force | Out-Null

        $progressBar.Style = [System.Windows.Forms.ProgressBarStyle]::Marquee
        $lblStatusBottom.Text = "[2/5] Creando entorno de Python (.venv)..."
        $form.Refresh()

        & $script:RefreshPythonStatus
        $venvPy = Join-Path $targetDir ".venv\Scripts\python.exe"
        if (-not (Test-Path $venvPy)) {
            $created = $false
            if ($script:DetectedPython -and (Test-Path $script:DetectedPython.Path)) {
                try {
                    $pDet = Start-Process -FilePath $script:DetectedPython.Path -ArgumentList "-m venv `"$targetDir\.venv`"" -NoNewWindow -PassThru -ErrorAction Stop
                    & $script:WaitProcessKeepUI $pDet
                    if ($pDet.ExitCode -eq 0 -and (Test-Path $venvPy)) { $created = $true }
                } catch {}
            }
            if (-not $created) {
                try {
                    $p0 = Start-Process -FilePath "python" -ArgumentList "-m venv `"$targetDir\.venv`"" -NoNewWindow -PassThru -ErrorAction Stop
                    & $script:WaitProcessKeepUI $p0
                    if ($p0.ExitCode -eq 0 -and (Test-Path $venvPy)) { $created = $true }
                } catch {}
            }
            if (-not $created) {
                try {
                    $p1 = Start-Process -FilePath "py" -ArgumentList "-3 -m venv `"$targetDir\.venv`"" -NoNewWindow -PassThru -ErrorAction Stop
                    & $script:WaitProcessKeepUI $p1
                    if ($p1.ExitCode -eq 0 -and (Test-Path $venvPy)) { $created = $true }
                } catch {}
            }
        }
        if (-not (Test-Path $venvPy)) {
            throw "No se pudo crear el entorno virtual. Hacé clic en 'Instalar Python...' (o instalalo desde python.org marcando 'Add python.exe to PATH') y volvé a intentarlo."
        }

        $lblStatusBottom.Text = "[3/5] Descargando componentes (1 a 2 minutos, no cierres esta ventana)..."
        $form.Refresh()

        $pipExe = Join-Path $targetDir ".venv\Scripts\pip.exe"
        $reqFile = Join-Path $targetDir "requirements.txt"
        $pUp = Start-Process -FilePath $pipExe -ArgumentList "install --upgrade pip" -NoNewWindow -PassThru
        & $script:WaitProcessKeepUI $pUp
        $p2 = Start-Process -FilePath $pipExe -ArgumentList "install -r `"$reqFile`"" -NoNewWindow -PassThru
        & $script:WaitProcessKeepUI $p2
        if ($p2.ExitCode -ne 0) { throw "Error al instalar las librerías de requirements.txt. Verificá tu conexión a internet e intentá nuevamente." }
        $progressBar.Style = [System.Windows.Forms.ProgressBarStyle]::Blocks

        $progressBar.Value = 75
        $lblStatusBottom.Text = "[4/5] Creando enlaces globales de Skills para Antigravity y Codex..."
        $form.Refresh()

        $skillsSrc = Join-Path $targetDir ".agents\skills"
        $geminiSkills = Join-Path $env:USERPROFILE ".gemini\config\skills"
        $codexSkills = Join-Path $env:USERPROFILE ".codex\skills"

        if ($chkAntigravity.Checked) { New-Item -ItemType Directory -Path $geminiSkills -Force | Out-Null }
        if ($chkCodex.Checked) { New-Item -ItemType Directory -Path $codexSkills -Force | Out-Null }

        if (Test-Path $skillsSrc) {
            Get-ChildItem -Path $skillsSrc -Directory | ForEach-Object {
                $skName = $_.Name
                $skTarget = $_.FullName
                if ($chkAntigravity.Checked) {
                    $gLink = Join-Path $geminiSkills $skName
                    $gItem = Get-Item -LiteralPath $gLink -ErrorAction SilentlyContinue
                    if ($gItem) {
                        if ($gItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
                            cmd /c "rmdir `"$gLink`"" 2>$null
                        } else {
                            Remove-Item -LiteralPath $gLink -Recurse -Force -ErrorAction SilentlyContinue
                        }
                    }
                    cmd /c "mklink /J `"$gLink`" `"$skTarget`"" 2>$null
                    if (-not (Test-Path $gLink)) {
                        Copy-Item -Path $skTarget -Destination $gLink -Recurse -Force
                    }
                }
                if ($chkCodex.Checked) {
                    $cLink = Join-Path $codexSkills $skName
                    $cItem = Get-Item -LiteralPath $cLink -ErrorAction SilentlyContinue
                    if ($cItem) {
                        if ($cItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
                            cmd /c "rmdir `"$cLink`"" 2>$null
                        } else {
                            Remove-Item -LiteralPath $cLink -Recurse -Force -ErrorAction SilentlyContinue
                        }
                    }
                    cmd /c "mklink /J `"$cLink`" `"$skTarget`"" 2>$null
                    if (-not (Test-Path $cLink)) {
                        Copy-Item -Path $skTarget -Destination $cLink -Recurse -Force
                    }
                }
            }
        }

        $progressBar.Value = 90
        $lblStatusBottom.Text = "[5/5] Registrando servidor MCP en los entornos seleccionados..."
        $form.Refresh()

        # Construir entrada MCP
        $serverPy = Join-Path $targetDir "mcp-autocad\server.py"
        $srvEntry = @{
            "command" = $venvPy
            "args" = @($serverPy)
            "env" = @{
                "ACAD_CONSOLE_PATH" = $acadExe
                "AGENTE_ROOT" = $targetDir
            }
        }
        if (-not [string]::IsNullOrWhiteSpace($lispNetwork)) {
            $srvEntry.env["ACAD_EXTRA_LISP_DIRS"] = $lispNetwork
        }

        # 1. Antigravity (Sincronizacion multiruta para Antigravity)
        if ($chkAntigravity.Checked) {
            $mcpTargetPaths = @(
                (Join-Path $env:USERPROFILE ".gemini\config\mcp_config.json"),
                (Join-Path $env:USERPROFILE ".gemini\antigravity\mcp_config.json"),
                (Join-Path $env:USERPROFILE ".gemini\antigravity-ide\mcp_config.json")
            )
            foreach ($mcpJsonPath in $mcpTargetPaths) {
                $mcpDir = Split-Path $mcpJsonPath -Parent
                if (-not (Test-Path $mcpDir)) { New-Item -ItemType Directory -Path $mcpDir -Force | Out-Null }
                $cfg = $null
                if (Test-Path $mcpJsonPath) {
                    try {
                        $rawContent = Get-Content $mcpJsonPath -Raw
                        if (-not [string]::IsNullOrWhiteSpace($rawContent)) {
                            $cfg = $rawContent | ConvertFrom-Json
                        }
                    } catch {}
                }
                if (-not $cfg) {
                    $cfg = [PSCustomObject]@{ "mcpServers" = [PSCustomObject]@{} }
                }
                if (-not $cfg.psobject.properties['mcpServers'] -or $null -eq $cfg.mcpServers) {
                    if ($cfg.psobject.properties['mcpServers']) {
                        $cfg.mcpServers = [PSCustomObject]@{}
                    } else {
                        $cfg | Add-Member -MemberType NoteProperty -Name "mcpServers" -Value ([PSCustomObject]@{}) -Force
                    }
                }
                if ($cfg.mcpServers.psobject.properties['autocad-2021']) {
                    $cfg.mcpServers.'autocad-2021' = $srvEntry
                } else {
                    $cfg.mcpServers | Add-Member -MemberType NoteProperty -Name 'autocad-2021' -Value $srvEntry -Force
                }
                $cfgJson = $cfg | ConvertTo-Json -Depth 10
                [System.IO.File]::WriteAllText($mcpJsonPath, $cfgJson, [System.Text.UTF8Encoding]::new($false))
            }
        }

        # 2. Codex
        if ($chkCodex.Checked) {
            $codexTomlPath = Join-Path $env:USERPROFILE ".codex\config.toml"
            $codexDir = Split-Path $codexTomlPath -Parent
            if (-not (Test-Path $codexDir)) { New-Item -ItemType Directory -Path $codexDir -Force | Out-Null }

            $escapedVenvPy = $venvPy.Replace('\', '\\')
            $escapedServerPy = $serverPy.Replace('\', '\\')
            $escapedAcadExe = $acadExe.Replace('\', '\\')
            $escapedTargetDir = $targetDir.Replace('\', '\\')

            $tomlSnippet = "`n[mcp_servers.autocad_2021]`ncommand = `"$escapedVenvPy`"`nargs = [`"$escapedServerPy`"]`n"
            $tomlEnv = "env = { ACAD_CONSOLE_PATH = `"$escapedAcadExe`", AGENTE_ROOT = `"$escapedTargetDir`""
            if (-not [string]::IsNullOrWhiteSpace($lispNetwork)) {
                $escapedLisp = $lispNetwork.Replace('\', '\\')
                $tomlEnv += ", ACAD_EXTRA_LISP_DIRS = `"$escapedLisp`""
            }
            $tomlEnv += " }`n"
            $tomlSnippet += $tomlEnv

            $existingToml = if (Test-Path $codexTomlPath) { [System.IO.File]::ReadAllText($codexTomlPath) } else { "" }
            if ($existingToml -match '(?s)\[mcp_servers\.autocad_2021\].*?(?=(\r?\n\[|\z))') {
                $updatedToml = [regex]::Replace($existingToml, '(?s)\[mcp_servers\.autocad_2021\].*?(?=(\r?\n\[|\z))', [System.Text.RegularExpressions.MatchEvaluator]{ param($m) $tomlSnippet.Trim() })
            } else {
                $updatedToml = $existingToml + $tomlSnippet
            }
            [System.IO.File]::WriteAllText($codexTomlPath, $updatedToml, [System.Text.UTF8Encoding]::new($false))
        }

        # 3. Claude Desktop
        if ($chkClaude.Checked) {
            $claudeJsonPath = [System.IO.Path]::Combine($env:APPDATA, "Claude\claude_desktop_config.json")
            $claudeDir = Split-Path $claudeJsonPath -Parent
            if (Test-Path (Split-Path $claudeDir -Parent)) {
                New-Item -ItemType Directory -Path $claudeDir -Force | Out-Null
                $cCfg = $null
                if (Test-Path $claudeJsonPath) {
                    try {
                        $rawClaude = Get-Content $claudeJsonPath -Raw
                        if (-not [string]::IsNullOrWhiteSpace($rawClaude)) {
                            $cCfg = $rawClaude | ConvertFrom-Json
                        }
                    } catch {}
                }
                if (-not $cCfg) {
                    $cCfg = [PSCustomObject]@{ "mcpServers" = [PSCustomObject]@{} }
                }
                if (-not $cCfg.psobject.properties['mcpServers'] -or $null -eq $cCfg.mcpServers) {
                    if ($cCfg.psobject.properties['mcpServers']) {
                        $cCfg.mcpServers = [PSCustomObject]@{}
                    } else {
                        $cCfg | Add-Member -MemberType NoteProperty -Name "mcpServers" -Value ([PSCustomObject]@{}) -Force
                    }
                }
                if ($cCfg.mcpServers.psobject.properties['autocad-2021']) {
                    $cCfg.mcpServers.'autocad-2021' = $srvEntry
                } else {
                    $cCfg.mcpServers | Add-Member -MemberType NoteProperty -Name 'autocad-2021' -Value $srvEntry -Force
                }
                $cCfgJson = $cCfg | ConvertTo-Json -Depth 10
                [System.IO.File]::WriteAllText($claudeJsonPath, $cCfgJson, [System.Text.UTF8Encoding]::new($false))
            }
        }

        $progressBar.Value = 100
        $lblStatusBottom.Text = "¡Instalación y configuración completadas con éxito!"
        $lblStatusBottom.ForeColor = [System.Drawing.Color]::DarkGreen

        $nextPrompt = "Quiero configurar mi agente de AutoCAD con el instalador"
        try {
            [System.Windows.Forms.Clipboard]::SetText($nextPrompt)
        } catch {}

        [System.Windows.Forms.MessageBox]::Show(
            "El Agente de AutoCAD 2021 MCP v2.0.0 se instaló correctamente en:`n$targetDir`n`nPRÓXIMOS PASOS:`n1. Reiniciá Antigravity (o el programa de IA que seleccionaste).`n2. Decile o pegá (ya quedó copiado al portapapeles):`n   `"$nextPrompt`"`n`nTip: si no sabés programación, podés activar el modo llamada (voz) y hacer la configuración conversando.",
            "Instalación Exitosa",
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Information
        )
        $form.Close()

    } catch {
        $progressBar.Style = [System.Windows.Forms.ProgressBarStyle]::Blocks
        $progressBar.Visible = $false
        $lblStatusBottom.Text = "Ocurrió un error durante la instalación."
        $lblStatusBottom.ForeColor = [System.Drawing.Color]::Firebrick
        $btnInstall.Enabled = $true
        $btnCancel.Enabled = $true
        [System.Windows.Forms.MessageBox]::Show("Error durante la instalación:`n`n$_", "Fallo de Instalación", [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Error)
    }
})

$form.ShowDialog() | Out-Null
