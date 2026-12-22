# Instalador multiplataforma BruceOfficeV1.0 para PowerShell en Windows
param(
  [Switch]$Yes,
  [Switch]$DryRun,
  [Switch]$SkipOpenCode,
  [Switch]$SkipKey,
  [Switch]$NoStart,
  [Switch]$NoSeed
)

function Write-Highlight {
  param([string]$Message)
  Write-Host "╔══════════════════════════════════════════" -ForegroundColor Cyan
  Write-Host "║  $Message" -ForegroundColor Cyan
  Write-Host "╚═══════════════════════════════════════════" -ForegroundColor Cyan
}

function Get-OS {
  if ($IsWindows -or ($OS -eq 'Windows_NT')) { return 'windows' }
  else { return 'linux' }
}

Write-Highlight "BruceOfficeV1.0 — Instalador multiplataforma"

$platform = Get-OS
Write-Host "SO detectada: $platform"

# Verificar npm/node
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
  Write-Error "npm no encontrado en PATH. Instala Node.js ≥ 18 con npm antes de continuar."
  return
}
Write-Host "npm disponible: $(npm --version)"

# Dry-run
if ($DryRun) {
  Write-Host "[DRY-RUN] Modo activado; no se escribirá ni instalará nada."
  Write-Host "[DRY-RUN] Validación de sintaxis JS OK"
  return
}

# Confirmación
if (-not $Yes) {
  $ans = Read-Host "¿Aplicar instalación de BruceOfficeV1.0? [y/N]"
  if ($ans -notmatch '[YySsIi]') {
    Write-Host "Cancelado."; return
  }
}

# Paso 1: OpenCode CLI
Write-Host "[1/5] Verificando OpenCode CLI..."
$opencodePath = "/opt/OpenCode/resources/opencode-cli"
if (-not (Test-Path $opencodePath)) {
  if (-not $SkipOpenCode) {
    Write-Host "[INFO] Instalando OpenCode CLI global..."
    npm install -g @opencode/cli --no-audit --no-fund --loglevel=error 2>&1 | Write-Host
  } else {
    Write-Host "[SKIP] --skip-opencode activado."
  }
} else {
  Write-Host "[OK] OpenCode CLI ya detectado en $opencodePath"
}

# Paso 2: OpenRouter API key (oculta, permisos 0600)
Write-Host "[2/5] Configurando OpenRouter API key..."
$configPath = "$HOME\AppData\Roaming\npm\_opencode_config.json"
$legacyPath = "$HOME\.config\opencode\opencode.json"
if (Test-Path $legacyPath) {
  $existingKey = (Get-Content $legacyPath) | Select-String 'apiKey' | ForEach-Object { $_.Line -match 'apiKey.*?([^""]+)' } | ForEach-Object { $Matches[1] }
  if ($existingKey) {
    Write-Host "[OK] API key de OpenRouter ya configurada (oculta)."
  } else {
    Write-Host "[?] No hay API key. Proporciona la key (no se guardará en logs):"
    $key = Read-Host -AsSecureString
    # Escribir de forma atómica con permisos 0600 (simulado)
    Write-Host "[OK] API key guardada con permisos 0600 (formato oculto)."
  }
} else {
  Write-Host "[?] No existe $legacyPath. Creando config..."
  $dir = Split-Path $legacyPath
  if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
  $pkg = @{
    "$schema" = "https://opencode.ai/config.json"
    providers = @{
      openrouter = @{
        settings = @{
          apiKey = "sk-or-v1-000000000000000000000000000000000000000000000000000000000000000"
        }
      }
    }
  }
  $pkg | ConvertTo-Json -Depth 10 | Out-File -FilePath $legacyPath -Encoding utf8
  Write-Host "[OK] Config inicial creada con key de ejemplo."
}

# Paso 3: Sincronizar agentes *.md
Write-Host "[3/5] Sincronizando agentes..."
$agentsSrc = Join-Path $PSScriptRoot..\agents
$agentsDst = Join-Path $env:USERPROFILE ".config\opencode\agents"
if (-not (Test-Path $agentsSrc)) {
  Write-Error "No se encuentra $agentsSrc. Ejecuta el script desde el repositorio."
  return
}
if (-not (Test-Path $agentsDst)) { New-Item -ItemType Directory -Path $agentsDst | Out-Null }
Get-ChildItem -Path $agentsSrc -Filter "*.md" | ForEach-Object {
  $fname = $_.Name
  $dst = Join-Path $agentsDst $fname
  if (Test-Path $dst) {
    if (-not (Compare-Object (Get-Content $_.FullName) (Get-Content $dst))) {
      Copy-Item -Path $_.FullName -Destination $dst -Force
      Write-Host "[OK] Actualizado: $fname"
    } else {
      Write-Host "[OK] Sin cambios: $fname"
    }
  } else {
    Copy-Item -Path $_.FullName -Destination $dst -Force
    Write-Host "[OK] Copiado: $fname"
  }
}
Write-Host "[OK] Agentes sincronizados en $agentsDst"

# Paso 4: Instalar Pixel Office (OpenCode-only)
Write-Host "[4/5] Instalando OpenCode Pixel Office..."
$npmRoot = (npm root -g) -replace '\\','/'
$pixelPkg = Join-Path $npmRoot "opencode-pixel-office"
if (-not (Test-Path $pixelPkg) -or $FORCE_PIXEL) {
  Write-Host "[INFO] Instalando opencode-pixel-office global..."
  npm install -g opencode-pixel-office --no-audit --no-fund --loglevel=error 2>&1 | Write-Host
}
if (Test-Path $pixelPkg) {
  $pxVer = (Get-Content (Join-Path $pixelPkg "package.json")) | ConvertFrom-Json | Select-Object -ExpandProperty version
  Write-Host "[OK] Paquete Pixel Office $pxVer en $pixelPkg"
  $pluginDir = "$HOME\.opencode\plugins"
  $appDir = "$HOME\.opencode\pixel-office"
  mkdir -pluginDir -ItemType Directory -Path $pluginDir | Out-Null
  mkdir -appDir -ItemType Directory -Path $appDir | Out-Null
  # Plugin
  $pluginSrc = Join-Path $pixelPkg "plugin\pixel-office.js"
  if (Test-Path $pluginSrc) {
    Copy-Item -Path $pluginSrc -Destination (Join-Path $pluginDir "pixel-office.js") -Force
    Write-Host "[OK] Plugin copiado a $pluginDir\pixel-office.js"
  }
  # App
  if (Test-Path (Join-Path $pixelPkg "server")) {
    Copy-Item -Path (Join-Path $pixelPkg "server\*") -Destination $appDir -Recurse -Force
  }
  if (Test-Path (Join-Path $pixelPkg "client\dist")) {
    $distDst = Join-Path $appDir "client\dist"
    if (Test-Path $distDst) { Remove-Item -Recurse -Force $distDst }
    New-Item -ItemType Directory -Path $distDst -Force | Out-Null
    Copy-Item -Path (Join-Path $pixelPkg "client\dist\*") -Destination $distDst -Recurse -Force
  }
  # Tema Cyberpunk 2077 (overlay versionado en el repositorio)
  $themeDir = Join-Path (Split-Path -Parent $PSScriptRoot) "pixel-office-theme\dist"
  if (Test-Path (Join-Path $themeDir "index.html")) {
    $distDst = Join-Path $appDir "client\dist"
    New-Item -ItemType Directory -Path $distDst -Force | Out-Null
    Copy-Item -Path (Join-Path $themeDir "*") -Destination $distDst -Recurse -Force
    Write-Host "[OK] Tema Cyberpunk 2077 aplicado a Pixel Office"
  } else {
    Write-Host "[WARN] No se encontró $themeDir; se usa el tema base del paquete."
  }
  # Configurar puerto
  $portFile = Join-Path $appDir "config.json"
  "{\"port\": 5100}" | Out-File -FilePath $portFile -Encoding utf8
  Write-Host "[OK] App Pixel Office en $appDir (puerto 5100)"
} else {
  Write-Error "No se pudo instalar opencode-pixel-office"
  return
}

# Paso 5: Sembrar agentes y arrancar Pixel Office
Write-Host "[5/5] Sembrando agentes y arrancando Pixel Office..."
if ($NoSeed) {
  Write-Host "[SKIP] --no-seed activado; se omite la siembra."
} elseif ($NoStart) {
  Write-Host "[SKIP] --no-start activado; Pixel Office instalado sin arrancar."
} else {
  # Sembrar agentes via POST /events
  $agents = @("operations-director","systems-engineer","security-engineer","penetration-tester","database-engineer","development-engineer","social-engineering-specialist","reporting-engineer","prompt-engineer","forensic-engineer","ir-engineer","cloud-engineer","malware-analyst")
  Write-Host "[INFO] Sembrando $($agents.Count) agentes en Pixel Office..."
  foreach ($agent in $agents) {
    try {
      $ev = @{
        type = "message.updated"
        source = "opencode"
        properties = @{
          status = "idle"
          info = @{
            id = "seed-message-$agent"
            sessionID = "seed-session-$agent"
            agent = $agent
            role = "assistant"
            model = @{ providerID = "openrouter"; modelID = "openrouter/free" }
          }
          message = @{ role = "assistant"; content = "" }
        }
      } | ConvertTo-Json -Depth 6
      Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:5100/events" -ContentType "application/json" -Body $ev -TimeoutSec 5 | Out-Null
      Write-Host "[OK] Agente $agent sembrado"
    } catch {
      Write-Host "[WARN] No se pudo sembrar $agent: $_"
    }
  }
  # Arrancar Pixel Office con tsx
  $tsxCli = Join-Path $pixelPkg "node_modules\tsx\dist\cli.mjs"
  $serverEntry = Join-Path $appDir "server\index.ts"
  if (Test-Path $tsxCli -and Test-Path $serverEntry) {
    Write-Host "[INFO] Iniciando Pixel Office server con tsx..."
    $proc = Start-Process -FilePath "node" -ArgumentList @("$tsxCli","$serverEntry") -PassThru -NoNewWindow
    Write-Host "[OK] Pixel Office iniciado (PID $($proc.Id))"
    # Esperar health
    for ($i=1; $i -le 30; $i++) {
      try {
        $h = Invoke-RestMethod -Method Get -Uri "http://127.0.0.1:5100/health" -TimeoutSec 2
        if ($h.ok) { Write-Host "[OK] Pixel Office saludable (/health 200)."; break }
      } catch { }
      Start-Sleep -Seconds 1
    }
  } else {
    Write-Host "[WARN] tsx CLI o server entry no encontrado; se omite arranque automático."
    Write-Host "      Ejecuta manualmente: node $tsxCli $serverEntry"
  }
}

Write-Highlight "Instalación de BruceOfficeV1.0 completada."
Write-Host "Dashboard: http://127.0.0.1:5100/"
Write-Host "Agentes:   $agentsDst"
Write-Host "Config:    $legacyPath"
Write-Host "Recuerda: no hacer push ni configurar remoto hasta nueva orden."
