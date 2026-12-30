# MNQ AMT / Order Flow — único punto de entrada (Windows PowerShell 5.1).
#
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 estado       qué está instalado, si falta F5, últimas capturas
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 probar       control de órdenes + pruebas + precompilación  -> evidencia\check-output.txt
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 instalar     copia el indicador a NinjaTrader y dirige las capturas a evidencia\
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 verificar    trae capturas viejas a evidencia\ y verifica cada una -> *_verificacion.txt
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 niveles      niveles AMT por sesión (C#) + contraste Python -> *_niveles.csv / *_niveles_verificacion.txt
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 historia     verifica minutos y niveles de cada captura y consolida -> historia_niveles.csv / historia.txt
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 faseb        mide H1-v1, H1-v2, H2-v1 y H3-v1 sobre la historia y contrasta la gráfica (MNQH1, MNQH2) -> fase_b_* / setups_*
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 volumen      volumen AMT: volumen en la sonda y nodos HVN/LVN del perfil previo -> volumen_*.txt/csv
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 backtest     señales H1 + plantillas Only50K/Only25K + reglas Lucid (-ComisionMnq 1.0) -> backtest_*.txt/csv
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 pase         PASE-v1: backtest + probabilidad y días para llevar la 50K de 50.000 a 53.000 con H2
#        (plantillas 250/350 y 150/250; Monte Carlo) -> pase_50k.txt / pase_50k.csv / pase_50k_ventaja.csv
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 noche        ON-v1: ¿el precio rechaza el máximo y el mínimo de la noche? (% de rechazo, por contrato)
#        -> noche_resultados.txt / noche_eventos.csv / noche_resumen.csv
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 candidatos   CAND-v1: E2, E1-v2 y la noche como operaciones (en R, con plantillas y sumados a H2 en la 50K,
#        con el Monte Carlo de PASE-v1) -> candidatos_resultados.txt / candidatos_operaciones.csv / candidatos_dias.csv / candidatos_resumen.csv
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 aceptacion   ACE-v1: ¿y si H2 entra en la aceptación, sin esperar la vuelta al borde? (H2M-v1: estudio del
#        recorrido, en R, con plantillas y sumado a E2S en la 50K) -> aceptacion_resultados.txt / aceptacion_estudio.csv / aceptacion_operaciones.csv /
#        aceptacion_dias.csv / aceptacion_resumen.csv (necesita candidatos_dias.csv: correr antes mnq.ps1 candidatos)
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 confirmacion CONF-v1: ¿el flujo del primer minuto en el VAH, VAL o POC de ayer dice si el precio va a rechazar?
#        (órdenes agrupadas, delta y absorción, con los ticks del disco de NinjaTrader; solo lectura) -> confirmacion_resultados.txt /
#        confirmacion_eventos.csv / confirmacion_resumen.csv / confirmacion_verificacion.txt / confirmacion_recalculo_todos.txt
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 barrido      BARR-v1: cuando el precio perfora el máximo o mínimo de ayer o de la noche y vuelve, ¿sigue volviendo?
#        ¿Y la orden grande lo confirma? (medición de tasas, ticks del disco de NinjaTrader; solo lectura) -> barrido_resultados.txt /
#        barrido_eventos.csv / barrido_resumen.csv / barrido_verificacion.txt / barrido_recalculo.txt
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 mecha        MECHA-v1: seguimiento con días NUEVOS de la pista de BARR-v1 (mecha larga -> en contra de la
#        perforación; mecha corta -> a favor), con una prueba secuencial que se puede mirar siempre -> mecha_seguimiento.txt / mecha_eventos.csv
#        (correr antes mnq.ps1 historia, con los días nuevos cargados por MNQHistoria; no toca el bot)
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 minutos      minutos de NinjaTrader (db\minute, db\day): lector contra las capturas, inventario por contrato y
#        MECHA-M-v1 (la mecha con barras de 1 minuto en los años que ningún estudio vio) -> minutos_validacion.txt / mecha_minutos_concordancia.txt /
#        mecha_minutos_resultados.txt / mecha_minutos_eventos.csv (solo lectura; no toca el bot)
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 bot          contraste del bot MNQBotH2 (de fábrica OBSERVA sin órdenes; con órdenes, en
#        Sim101 / Playback101 o en una cuenta que el usuario autoriza a mano en esa instancia, 0.6.0) con el backtest: su señal contra Python
#        (h2_cruce --grafica), sus operaciones (simuladas u operadas) contra backtest_operaciones.csv y cuánto ganó en cuántos días
#        -> bot_contraste_<OBSERVAR|cuenta o alias>_<instrumento>.txt (E2S de una 25K no tiene backtest publicado: ver CUENTAS-v1 en el README)
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 estudios     estudios EST-v1 (rupturas del IB y del máximo/mínimo de ayer) -> estudios_*.txt/csv
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 e1 [-Periodo DEC|SEP]  E1-v2: qué nivel se toca primero tras romper el IB -> e1v2_<periodo>_*
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 contexto     contexto AMT a las 09:30 (CTX-v1) + contraste C# vs Python con fechas reales -> contexto_*
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 comparar     histórico / Market Replay / vivo en la misma ventana -> comparacion_*.txt
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 bigtrades    Big Trades (BIG-v0.1): marcas por umbral, bid/ask asociado, detector del indicador contra las
#        capturas tick por tick, registro de MNQBigTrades (bigtrades_grafica_*.csv) contra las capturas y estudio del primer toque del VAL -> bigtrades_*
#        -Umbral 20 (umbral del contraste y del estudio) · -Buscar "2026-11-24T14:31:07.123" (filas de las capturas con esa hora UTC: el evento de una burbuja;
#        con la hora UTC completa de una orden agrupada, además sus eventos desde los ticks del disco)
#        -Sesion 2026-11-24 (fecha operativa que se contrasta aparte: desde los ticks del disco de NinjaTrader y, si está cargada, desde la gráfica)
#        -UmbralOrden 200 -Pausa 50 (órdenes agrupadas, BIG-v0.2: umbral de la suma y pausa máxima en ms entre ejecuciones seguidas del mismo lado)
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 footprint    Huella de las velas (FP-v0.1, indicador MNQFootprint): el núcleo del indicador contra Python
#        con cada tick de una sesión, y el registro de la gráfica (footprint_grafica_*.csv) contra los ticks del disco -> footprint_*
#        -Sesion 2026-11-24 -Minutos 1 · -Buscar "2026-11-24T11:31:00" muestra la huella de la vela que cierra a esa hora (de NinjaTrader), precio por precio
#        Zonas de volumen grande (ZV-v0.1): tabla de frecuencias, núcleo contra Python y registro de la gráfica (footprint_zonas_*.csv) contra el disco.
#        Zonas a la vista (ZS-v0.1): qué zonas deja el indicador en la gráfica, minuto a minuto (núcleo contra Python) y en la gráfica contra su propio registro.
#        -UmbralZona 700 (mínimo de contratos por fila de 1 punto en un minuto, para el cruce del núcleo)
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 delta        Delta y delta acumulado (DELTA-v0.1, indicador MNQDelta): el núcleo del indicador contra Python con cada tick
#        de una sesión, en los dos modos de reinicio, y el registro de la gráfica (delta_grafica_*.csv) contra los ticks del disco -> delta_*
#        -Sesion 2026-11-24 -Minutos 1
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 absorcion    Absorción en un nivel (ABS-v1, indicador MNQAbsorcion; NO es una ventaja: FLUJO-v1 no se confirmó): lo que marcó la
#        gráfica (absorcion_grafica_*.csv) contra los ticks del disco de NinjaTrader (solo lectura) -> absorcion_contraste_grafica_*.txt
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 divergencia  DIV-v1: ¿el precio revierte más cuando el delta acumulado no acompaña un máximo o mínimo nuevo? (ticks del disco, solo lectura;
#        la primera vez tarda unos 12 minutos con 2 procesos, con la caché alrededor de 1) -> divergencia_resultados.txt / divergencia_eventos.csv / divergencia_resumen.csv / divergencia_recalculo.txt
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 panel        panel de seguimiento (backend FastAPI + web, solo local y de solo lectura): cuentas, bot, operaciones -> http://127.0.0.1:8765  (-Puerto N)
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 atm          plantillas ATM Lucid para MNQ -> atm_lucid.txt
#        50K "Only50K xN":      -Riesgo 250 -Objetivo 350 -Contratos 2,5,10 -DllUsd 1200
#        25K "Only25K xN":      -Riesgo25 125 -Objetivo25 175 -Contratos25 1,2,5 -DllUsd25 600      ambas: -Plan eval|fondeada
#   powershell -ExecutionPolicy Bypass -File mnq.ps1 desinstalar  retira solo los archivos de este proyecto (respaldo en backups\)
#
# Todo lo que hay que revisar o enviar queda en evidencia\.
param(
	[Parameter(Position = 0)][ValidateSet('estado', 'probar', 'instalar', 'verificar', 'niveles', 'historia', 'faseb', 'volumen', 'backtest', 'pase', 'noche', 'candidatos', 'aceptacion', 'confirmacion', 'barrido', 'mecha', 'minutos', 'bot', 'estudios', 'e1', 'contexto', 'comparar', 'bigtrades', 'footprint', 'delta', 'absorcion', 'divergencia', 'panel', 'atm', 'desinstalar')][string]$Comando = 'estado',
	# E1-v2 (mnq.ps1 e1): DEC corre las opciones de stop; SEP solo corre con la decisión registrada en tools\e1.py
	[ValidateSet('DEC', 'SEP')][string]$Periodo = 'DEC',
	[string]$NtBin = (Join-Path $env:ProgramFiles 'NinjaTrader 8\bin'),
	# Plantillas ATM (mnq.ps1 atm): montos por operación en USD, cantidades de MNQ y DLL de cada tamaño de cuenta.
	# DLL: montos de sitios de terceros (Lucid no los publica en su ayuda); confirmarlos en el panel de Lucid.
	[double]$Riesgo = 250,
	[double]$Objetivo = 350,
	[int[]]$Contratos = @(2, 5, 10),
	[double]$DllUsd = 1200,
	[double]$Riesgo25 = 125,
	[double]$Objetivo25 = 175,
	[int[]]$Contratos25 = @(1, 2, 5),
	[double]$DllUsd25 = 600,
	[ValidateSet('eval', 'fondeada')][string]$Plan = 'eval',
	# Backtest (mnq.ps1 backtest): comisión supuesta por MNQ ida y vuelta, a confirmar con las ejecuciones de Lucid
	[double]$ComisionMnq = 1.0,
	# Big Trades (mnq.ps1 bigtrades): umbral del contraste y del estudio; -Buscar muestra las filas de las capturas con esa hora UTC
	[ValidateSet(5, 10, 20, 50)][int]$Umbral = 20,
	[string]$Buscar = '',
	[ValidatePattern('^\d{4}-\d\d-\d\d$')][string]$Sesion = '2026-11-24',
	[ValidateRange(2, 100000)][int]$UmbralOrden = 200,
	[ValidateRange(0, 5000)][int]$Pausa = 50,
	[ValidateSet(1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30, 60)][int]$Minutos = 1,
	# Zonas de volumen grande (mnq.ps1 footprint): mínimo de contratos por fila de 1 punto en un minuto de reloj
	[ValidateRange(1, 1000000)][int]$UmbralZona = 700,
	# Panel de seguimiento (mnq.ps1 panel): puerto local (127.0.0.1)
	[ValidateRange(1024, 65535)][int]$Puerto = 8765
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$root     = $PSScriptRoot
$evid     = Join-Path $root 'evidencia'
$build    = Join-Path $root 'build'
$docsNt   = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'NinjaTrader 8'
$custom   = Join-Path $docsNt 'bin\Custom'
$ntDir    = Join-Path $custom 'Indicators\MNQAMT'                       # carpeta de los indicadores y núcleos del proyecto en NinjaTrader
                                                                        # (la estrategia MNQBotH2 va a Strategies\MNQAMT: ver Dir en $files)
$cfgFile  = Join-Path $docsNt 'MNQAMT\carpeta_capturas.txt'             # la lee el indicador para saber dónde escribir
$oldCaps  = Join-Path $docsNt 'MNQAMT\captures'                         # carpeta predeterminada (v0.1 o sin configuración)
$dll      = Join-Path $custom 'NinjaTrader.Custom.dll'
$fw       = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
$files = @(
	@{ Src = 'src\MnqAmtCore.cs';    Name = 'MnqAmtCore.cs';    Marker = 'MNQ AMT / Order Flow' },
	@{ Src = 'src\MNQDataProbe.cs';  Name = 'MNQDataProbe.cs';  Marker = 'MNQDataProbe - indicador observador' },
	@{ Src = 'src\LucidCore.cs';     Name = 'LucidCore.cs';     Marker = 'MNQ AMT / Lucid' },
	@{ Src = 'src\MNQLucidGuard.cs'; Name = 'MNQLucidGuard.cs'; Marker = 'MNQLucidGuard - indicador observador' },
	@{ Src = 'src\H1Core.cs';        Name = 'H1Core.cs';        Marker = 'MNQ AMT / H1' },
	@{ Src = 'src\MNQH1.cs';         Name = 'MNQH1.cs';         Marker = 'MNQH1 - indicador observador' },
	@{ Src = 'src\H2Core.cs';        Name = 'H2Core.cs';        Marker = 'MNQ AMT / H2' },
	@{ Src = 'src\MNQH2.cs';         Name = 'MNQH2.cs';         Marker = 'MNQH2 - indicador observador' },
	@{ Src = 'src\MapaCore.cs';      Name = 'MapaCore.cs';      Marker = 'MNQ AMT / Mapa' },
	@{ Src = 'src\MNQMapa.cs';       Name = 'MNQMapa.cs';       Marker = 'MNQMapa - indicador observador' },
	@{ Src = 'src\BacktestCore.cs';  Name = 'BacktestCore.cs';  Marker = 'MNQ AMT / Backtest' },
	@{ Src = 'src\MNQBacktest.cs';   Name = 'MNQBacktest.cs';   Marker = 'MNQBacktest - indicador observador' },
	@{ Src = 'src\MNQHistoria.cs';   Name = 'MNQHistoria.cs';   Marker = 'MNQHistoria - indicador observador' },
	@{ Src = 'src\BigTradesCore.cs'; Name = 'BigTradesCore.cs'; Marker = 'MNQ AMT / BigTrades' },
	@{ Src = 'src\MNQBigTrades.cs';  Name = 'MNQBigTrades.cs';  Marker = 'MNQBigTrades - indicador observador' },
	@{ Src = 'src\FootprintCore.cs'; Name = 'FootprintCore.cs'; Marker = 'MNQ AMT / Footprint' },
	@{ Src = 'src\FootprintViewCore.cs'; Name = 'FootprintViewCore.cs'; Marker = 'MNQ AMT / FootprintView' },
	@{ Src = 'src\MNQFootprint.cs';  Name = 'MNQFootprint.cs';  Marker = 'MNQFootprint - indicador observador' },
	@{ Src = 'src\DeltaCore.cs';     Name = 'DeltaCore.cs';     Marker = 'MNQ AMT / Delta' },
	@{ Src = 'src\MNQDelta.cs';      Name = 'MNQDelta.cs';      Marker = 'MNQDelta - indicador observador' },
	@{ Src = 'src\ImbalanceCore.cs'; Name = 'ImbalanceCore.cs'; Marker = 'MNQ AMT / Imbalance' },
	@{ Src = 'src\MNQImbalance.cs';  Name = 'MNQImbalance.cs';  Marker = 'MNQImbalance - indicador observador' },
	@{ Src = 'src\AbsorcionCore.cs'; Name = 'AbsorcionCore.cs'; Marker = 'MNQ AMT / Absorcion' },
	@{ Src = 'src\MNQAbsorcion.cs';  Name = 'MNQAbsorcion.cs';  Marker = 'MNQAbsorcion - indicador observador' },
	@{ Src = 'src\BotCore.cs';       Name = 'BotCore.cs';       Marker = 'MNQ AMT / Bot' },
	@{ Src = 'src\CopyCore.cs';      Name = 'CopyCore.cs';      Marker = 'MNQ AMT / Copia' },
	# Piezas con órdenes: de fábrica Observar (no envían nada); con órdenes, SOLO Sim101 / Playback101 o una cuenta autorizada a mano
	# (controles [1b] y [1d] de probar). Carpeta de estrategias.
	@{ Src = 'bot\MNQBotH2.cs';      Name = 'MNQBotH2.cs';      Marker = 'MNQBotH2 - estrategia'; Dir = 'Strategies\MNQAMT' },
	@{ Src = 'bot\MNQCopiador.cs';   Name = 'MNQCopiador.cs';   Marker = 'MNQCopiador - estrategia'; Dir = 'Strategies\MNQAMT' }
)
# Destino de cada archivo en NinjaTrader (Indicators\MNQAMT salvo que diga otra carpeta) y su ruta relativa para los respaldos.
function Get-Dst($f) { if ($f.Dir) { Join-Path (Join-Path $custom $f.Dir) $f.Name } else { Join-Path $ntDir $f.Name } }
function Get-DstRel($f) { if ($f.Dir) { $f.Dir + '\' + $f.Name } else { 'Indicators\MNQAMT\' + $f.Name } }
# Control estático del bot: órdenes solo en la región ÓRDENES, cada método de esa región empieza con if (!CanTrade(...)),
# la cuenta solo se lee como Account.Name y CanTrade consulta BotAccounts.IsAllowed. Devuelve los problemas (vacío = cumple).
function Test-BotStatic([string]$path, [string]$orderPattern) {
	$p = @()
	$lines = [IO.File]::ReadAllLines($path, [Text.Encoding]::UTF8)
	$start = -1; $end = -1
	for ($i = 0; $i -lt $lines.Count; $i++) {
		if ($start -lt 0 -and $lines[$i] -match '^\s*#region ÓRDENES') { $start = $i }
		elseif ($start -ge 0 -and $end -lt 0 -and $lines[$i] -match '^\s*#endregion') { $end = $i }
	}
	if ($start -lt 0 -or $end -lt 0) { return 'falta la región ÓRDENES' }
	$cancelAtStop = 0
	for ($i = 0; $i -lt $lines.Count; $i++) {
		if (($i -lt $start -or $i -gt $end) -and $lines[$i] -match $orderPattern) { $p += "orden fuera de la región ÓRDENES (línea $($i + 1)): $($lines[$i].Trim())" }
		# De la cuenta solo se LEE: el nombre (candado) y, desde el bot 0.6.0, el saldo con Account.Get (protección antes de abrir).
		# Única excepción (0.8.1): al apagarse, cancelar SU orden de entrada pendiente, con esa línea exacta y dentro de la región ÓRDENES.
		$inRegion = $i -gt $start -and $i -lt $end
		if ($inRegion -and $lines[$i].Trim() -eq 'Account.Cancel(new[] { order });') { $cancelAtStop++; continue }
		if ($lines[$i] -match '\bAccount\b\s*\.(?!Name\b|Get\()') { $p += "acceso a la cuenta distinto de Account.Name, Account.Get o la cancelación de su entrada al apagarse (línea $($i + 1)): $($lines[$i].Trim())" }
	}
	if ($cancelAtStop -gt 1) { $p += "la cancelación por la cuenta aparece $cancelAtStop veces (solo vale una, en CancelEntryAtStop)" }
	# 0.8.1: al apagarse (Terminated), primero se cancela la entrada que siga en el mercado y recién después se escriben los registros.
	$textT = [IO.File]::ReadAllText($path, [Text.Encoding]::UTF8)
	if ($textT -notmatch 'else if \(State == State\.Terminated\)\s*\{\s*if \(clock != null\) \{ CancelLeftEntries\(\);') { $p += 'al apagarse (State.Terminated) el bot no cancela su orden de entrada pendiente (falta CancelLeftEntries)' }
	if ($textT -notmatch 'private bool CancelEntryAtStop\(Order order\)\s*\{\s*if \(!CanTrade\("[^"]*"\)\) return false;\s*if \(order == null \|\| Account == null\) return false;\s*Account\.Cancel\(new\[\] \{ order \}\);\s*return true;\s*\}') { $p += 'CancelEntryAtStop no es exactamente: CanTrade, orden y cuenta presentes, Account.Cancel de ESA orden' }
	if ($textT -notmatch 'BotExits\.EntryLeftAtStop\(wentRealtime, o\.IsBacktestOrder, MapState\(o\.OrderState\), o\.Quantity, o\.Filled\)\)\s*continue;\s*if \(!CancelEntryAtStop\(o\)\)') { $p += 'CancelLeftEntries no decide con BotExits.EntryLeftAtStop antes de cancelar' }
	$methods = 0
	for ($i = $start; $i -le $end; $i++) {
		if ($lines[$i] -notmatch '^\s*(private|public|protected|internal)\b[^=;]*\(.*\)\s*$') { continue }
		$methods++
		$j = $i + 1
		while ($j -le $end -and $lines[$j].Trim() -eq '') { $j++ }
		if ($j -gt $end -or $lines[$j].Trim() -ne '{') { $p += "método sin llave en la línea siguiente (línea $($i + 1))"; continue }
		$j++
		while ($j -le $end -and $lines[$j].Trim() -eq '') { $j++ }
		if ($j -gt $end -or $lines[$j] -notmatch '^\s*if \(!CanTrade\(') { $p += "el método de la línea $($i + 1) no empieza con if (!CanTrade(...)) return;" }
	}
	if ($methods -eq 0) { $p += 'la región ÓRDENES no tiene métodos' }
	$text = [IO.File]::ReadAllText($path, [Text.Encoding]::UTF8)
	if ($text -notmatch 'BotAccounts\.IsAllowed\(') { $p += 'CanTrade no consulta BotAccounts.IsAllowed' }
	# Modo de fábrica Observar (03/12, pedido del usuario: que no abra posiciones): sin órdenes salvo que el usuario elija OrdenesSoloSim.
	if (-not $text.Contains('RunMode = BotMode.Observar;')) { $p += 'el modo de fábrica no es Observar (falta RunMode = BotMode.Observar;)' }
	if ($text -match 'RunMode\s*=\s*BotMode\.Ordenes\w*') { $p += 'el código asigna un modo con órdenes (solo lo puede elegir el usuario)' }
	# Bot 0.6.0 (un bot por cuenta): BlockReason bloquea primero el modo Observar y enseguida consulta el candado de la cuenta, que
	# es BotAccounts.Lock con lo que el usuario cargó a mano en esa instancia (BotCheck prueba la regla: OrdenesSoloSim solo
	# Sim101 / Playback101; OrdenesCuentaReal solo con autorización, alias y límite de pérdida de ESA cuenta).
	if ($text -notmatch 'private string BlockReason\(\)\s*\{\s*if \(RunMode == BotMode\.Observar\)\s*return "[^"]*";\s*string why = AccountLock\(\);\s*if \(why != null\)\s*return ') { $p += 'BlockReason no empieza bloqueando el modo Observar y después el candado de la cuenta (AccountLock)' }
	if ($text -notmatch 'private string AccountLock\(\)\s*\{\s*return BotAccounts\.Lock\(RunMode, AccountName\(\), AccountKey, AccountAlias, AccountFloor\);\s*\}') { $p += 'AccountLock no es exactamente BotAccounts.Lock(RunMode, AccountName(), AccountKey, AccountAlias, AccountFloor)' }
	# La autorización, el alias y el límite de pérdida de una cuenta real los carga solo el usuario: de fábrica vacíos y el código no los asigna en ningún otro lugar.
	foreach ($def in 'AccountAlias = string.Empty;', 'AccountKey = string.Empty;', 'AccountFloor = 0;') {
		if (-not $text.Contains($def)) { $p += "de fábrica la cuenta real no está vacía (falta $def)" }
	}
	$assigned = [regex]::Matches($text, '\bAccount(Key|Alias|Floor)\s*=(?!=)').Count
	if ($assigned -ne 3) { $p += "el código asigna la autorización, el alias o el límite de pérdida de la cuenta ($assigned asignaciones; solo valen las 3 de fábrica, vacías)" }
	if ($text -notmatch 'else if \(\(entryWhy = EntryBlock\(\)\) != null\)[^\r\n]*\r?\n\s*else\s*\r?\n\s*\{[^}]*?SendMarketEntry\(t\);') { $p += 'la entrada a mercado (E2S) no pasa por EntryBlock justo antes de enviarse' }
	# Bot 0.7.0 (pedido del usuario del 08/12: poder mover el stop a mano): los métodos Set de NinjaTrader vuelven a poner su precio
	# en cada barra (con la serie de 1 tick, cada tick) y pisan el stop movido a mano; y una salida por hora nunca cierra más de lo
	# que la cuenta tiene (ExitQty -> BotExits.SafeExitQty), para no dar vuelta la cuenta si el usuario cerró a mano.
	if ($text -match '\b(SetStopLoss|SetProfitTarget|SetTrailStop)\b') { $p += 'el bot usa SetStopLoss / SetProfitTarget / SetTrailStop: pisan el stop movido a mano (desde la 0.7.0 el stop y el objetivo son órdenes propias)' }
	if ($text -notmatch 'private void ExitNow\(BotTrade t, string name\)\s*\{\s*if \(!CanTrade\("salida"\)\) return;\s*int q = ExitQty\(t\);') { $p += 'la salida por hora (ExitNow) no usa ExitQty (podría cerrar más de lo que la cuenta tiene)' }
	# Bot 0.9.0 (la sesión de noche): de fábrica apagada y el código no la enciende; cada entrada a mercado (E2S de día y de noche)
	# pasa por EntryBlock justo antes de enviarse.
	if (-not $text.Contains('TradeNight = false;')) { $p += 'de fábrica la sesión de noche no está apagada (falta TradeNight = false;)' }
	if ($text -match 'TradeNight\s*=\s*true') { $p += 'el código enciende la sesión de noche (solo la puede activar el usuario)' }
	$marketCalls = [regex]::Matches($text, 'SendMarketEntry\(t\);').Count
	$guarded = [regex]::Matches($text, 'else if \(\(entryWhy = EntryBlock\(\)\) != null\)[^\r\n]*\r?\n\s*else\s*\r?\n\s*\{[^}]*?SendMarketEntry\(t\);').Count
	if ($marketCalls -ne $guarded -or $marketCalls -lt 2) { $p += "hay $marketCalls entradas a mercado y $guarded pasan por EntryBlock justo antes de enviarse (tienen que ser todas: E2S de día y de noche)" }
	# Bot 0.12.0: la protección de entrada termina pidiendo la llave de la cuenta (BotGate), compartida con el copiador.
	if ($text -notmatch 'if \(!BotGate\.TryClaim\(AccountName\(\), "MNQBotH2 " \+ tmpTag, DateTime\.UtcNow, out holder\)\)') { $p += 'EntryBlock no pide la llave de la cuenta (BotGate.TryClaim): el bot y el copiador podrían abrir a la vez en la misma cuenta' }
	return $p   # sin problemas no devuelve nada: quien llama usa @(...) y cuenta 0
}
# Control estático del copiador (bot\MNQCopiador.cs, 21/12): las mismas reglas del bot adaptadas. Órdenes solo en la región ÓRDENES y cada
# método empieza con CanTrade; de SU cuenta solo lee Account.Name y Account.Get, y para encontrar la principal Account.All; de la
# principal (variable principal) solo lee la posición, las órdenes, la conexión y el nombre, y escucha sus eventos; ninguna llamada de
# órdenes calificada con un objeto (cuenta.Cancel(...), .Submit, .Change, Flatten...): las órdenes son solo las de la estrategia, en SU
# cuenta. De fábrica Observar; cuenta real vacía; el candado de cuenta es BotAccounts.Lock; la entrada pasa por EntryBlock (con la llave
# BotGate) justo antes de enviarse; cierre de sesión automático apagado; órdenes no administradas.
function Test-CopyStatic([string]$path, [string]$orderPattern) {
	$p = @()
	$lines = [IO.File]::ReadAllLines($path, [Text.Encoding]::UTF8)
	$start = -1; $end = -1
	for ($i = 0; $i -lt $lines.Count; $i++) {
		if ($start -lt 0 -and $lines[$i] -match '^\s*#region ÓRDENES') { $start = $i }
		elseif ($start -ge 0 -and $end -lt 0 -and $lines[$i] -match '^\s*#endregion') { $end = $i }
	}
	if ($start -lt 0 -or $end -lt 0) { return 'falta la región ÓRDENES' }
	for ($i = 0; $i -lt $lines.Count; $i++) {
		$inRegion = $i -gt $start -and $i -lt $end
		if (-not $inRegion -and $lines[$i] -match $orderPattern) { $p += "orden fuera de la región ÓRDENES (línea $($i + 1)): $($lines[$i].Trim())" }
		if ($lines[$i] -match '\bAccount\b\s*\.(?!Name\b|Get\(|All\b)') { $p += "acceso a la cuenta distinto de Account.Name, Account.Get o Account.All (línea $($i + 1)): $($lines[$i].Trim())" }
		# Las líneas de solo comentario no cuentan («... que la principal.» no es código); una línea de código con la variable sí.
		$isComment = $lines[$i].TrimStart().StartsWith('//')
		if (-not $isComment -and $lines[$i] -match '\bprincipal\b\s*\.(?!Name\b|Positions\b|Orders\b|ConnectionStatus\b|OrderUpdate\b|PositionUpdate\b|ExecutionUpdate\b)') { $p += "uso de la cuenta principal que no es lectura (línea $($i + 1)): $($lines[$i].Trim())" }
		if ($inRegion -and $lines[$i] -match '\bprincipal\b') { $p += "la cuenta principal aparece en la región ÓRDENES (línea $($i + 1))" }
		if ($inRegion -and $lines[$i] -match '\.\s*(Submit|Cancel|Change|Flatten\w*|CancelAllOrders|CreateOrder)\s*\(') { $p += "orden calificada con un objeto en la región ÓRDENES (línea $($i + 1)): $($lines[$i].Trim())" }
	}
	$methods = 0
	for ($i = $start; $i -le $end; $i++) {
		if ($lines[$i] -notmatch '^\s*(private|public|protected|internal)\b[^=;]*\(.*\)\s*$') { continue }
		$methods++
		$j = $i + 1
		while ($j -le $end -and $lines[$j].Trim() -eq '') { $j++ }
		if ($j -gt $end -or $lines[$j].Trim() -ne '{') { $p += "método sin llave en la línea siguiente (línea $($i + 1))"; continue }
		$j++
		while ($j -le $end -and $lines[$j].Trim() -eq '') { $j++ }
		if ($j -gt $end -or $lines[$j] -notmatch '^\s*if \(!CanTrade\(') { $p += "el método de la línea $($i + 1) no empieza con if (!CanTrade(...)) return;" }
	}
	if ($methods -eq 0) { $p += 'la región ÓRDENES no tiene métodos' }
	$text = [IO.File]::ReadAllText($path, [Text.Encoding]::UTF8)
	if (-not $text.Contains('RunMode = BotMode.Observar;')) { $p += 'el modo de fábrica no es Observar (falta RunMode = BotMode.Observar;)' }
	if ($text -match 'RunMode\s*=\s*BotMode\.Ordenes\w*') { $p += 'el código asigna un modo con órdenes (solo lo puede elegir el usuario)' }
	if ($text -notmatch 'private string BlockReason\(\)\s*\{\s*if \(RunMode == BotMode\.Observar\)\s*return "[^"]*";\s*string why = AccountLock\(\);\s*if \(why != null\)\s*return ') { $p += 'BlockReason no empieza bloqueando el modo Observar y después el candado de la cuenta (AccountLock)' }
	if ($text -notmatch 'private string AccountLock\(\)\s*\{\s*return BotAccounts\.Lock\(RunMode, AccountName\(\), AccountKey, AccountAlias, AccountFloor\);\s*\}') { $p += 'AccountLock no es exactamente BotAccounts.Lock(RunMode, AccountName(), AccountKey, AccountAlias, AccountFloor)' }
	foreach ($def in 'AccountAlias = string.Empty;', 'AccountKey = string.Empty;', 'AccountFloor = 0;') {
		if (-not $text.Contains($def)) { $p += "de fábrica la cuenta real no está vacía (falta $def)" }
	}
	$assigned = [regex]::Matches($text, '\bAccount(Key|Alias|Floor)\s*=(?!=)').Count
	if ($assigned -ne 3) { $p += "el código asigna la autorización, el alias o el límite de pérdida de la cuenta ($assigned asignaciones; solo valen las 3 de fábrica, vacías)" }
	$sendCalls = [regex]::Matches($text, '(?<!void )SendEntry\(').Count
	$guarded = [regex]::Matches($text, 'else if \(\(entryWhy = EntryBlock\(\)\) != null\)[^\r\n]*\r?\n\s*else\s*\r?\n\s*\{[^}]*?SendEntry\(').Count
	if ($sendCalls -ne 1 -or $guarded -ne 1) { $p += "hay $sendCalls llamadas a SendEntry y $guarded pasan por EntryBlock justo antes de enviarse (tiene que ser una sola, protegida)" }
	if ($text -notmatch 'if \(!BotGate\.TryClaim\(AccountName\(\), "MNQCopiador " \+ tag, DateTime\.UtcNow, out holder\)\)') { $p += 'EntryBlock no pide la llave de la cuenta (BotGate.TryClaim)' }
	if (-not $text.Contains('IsExitOnSessionCloseStrategy = false;')) { $p += 'el cierre automático de la sesión no está apagado (el cierre lo decide la principal)' }
	if (-not $text.Contains('IsUnmanaged = true;')) { $p += 'el copiador no usa órdenes no administradas (IsUnmanaged = true)' }
	if ($text -match '\b(SetStopLoss|SetProfitTarget|SetTrailStop|Enter(Long|Short)\w*|Exit(Long|Short)\w*)\b') { $p += 'el copiador usa métodos administrados (Set*/Enter*/Exit*): sus órdenes son no administradas' }
	# La salida espejo nunca va con el stop vivo: DriveExits cancela primero y sale a mercado solo cuando ya no hay salidas vivas.
	if ($text -notmatch 'if \(ExitsLive\(\)\)\s*\{\s*if \(!cancelSent\) \{ cancelSent = true; CancelExits\(\); \}\s*return;\s*\}\s*if \(!exitSent\)\s*\{\s*int q = BotExits\.SafeExitQty\(engine\.Dir, left, fq\);') { $p += 'el cierre espejo no cancela primero el stop y el objetivo, o no usa BotExits.SafeExitQty' }
	return $p
}
$atmDir    = Join-Path $docsNt 'templates\AtmStrategy'                  # plantillas ATM (las nuestras: "Only50K xN" y "Only25K xN")
$atmPrefixes = @('Only50K', 'Only25K')                                  # los mismos que OwnedPrefixes en tools\AtmLucid.cs
$atmLegacy   = @('MNQAMT Lucid')                                        # nombre anterior de las de 50K (27/11): atm las pasa a backups\
function Get-OwnAtm([switch]$LegacyOnly) {
	$list = if ($LegacyOnly) { $atmLegacy } else { $atmPrefixes + $atmLegacy }
	foreach ($p in $list) { Get-ChildItem $atmDir -Filter "$p x*.xml" -ErrorAction SilentlyContinue }
}
$legacy = @( @{ Path = (Join-Path $custom 'AddOns\MNQAMT\MnqAmtCore.cs'); Marker = 'MNQ AMT / Order Flow' } )   # ubicación usada por v0.1

function Test-Ours([string]$path, [string]$marker) { (Get-Content $path -Raw -Encoding UTF8) -like ('*' + $marker + '*') }
function Test-Newer([string]$out, [string[]]$inputs) {
	if (-not (Test-Path $out)) { return $false }
	$t = (Get-Item $out).LastWriteTime
	foreach ($i in $inputs) { if ((Get-Item $i).LastWriteTime -gt $t) { return $false } }
	return $true
}
# Herramientas de compilación: RoslynCheck (C# 5 + Roslyn de NT) y MnqOffline (núcleo + tools\Offline.cs).
function Initialize-Tools {
	New-Item -ItemType Directory -Force $build | Out-Null
	$script:rc = Join-Path $build 'RoslynCheck.exe'
	$rcSrc = Join-Path $root 'tools\RoslynCheck.cs'
	if (-not (Test-Newer $rc @($rcSrc))) {
		& (Join-Path $fw 'csc.exe') /nologo /target:exe /platform:x64 /out:$rc `
			/r:"$NtBin\Microsoft.CodeAnalysis.dll" /r:"$NtBin\Microsoft.CodeAnalysis.CSharp.dll" /r:"$NtBin\System.Collections.Immutable.dll" `
			/r:"$fw\netstandard.dll" /r:"$fw\System.Runtime.dll" $rcSrc 2>&1 | Where-Object { $_ -notmatch 'CS1702|Ubicación del símbolo|Location of symbol' } | ForEach-Object { Write-Output "$_" }
		if ($LASTEXITCODE -ne 0) { throw 'No se pudo compilar RoslynCheck' }
	}
	$script:offline = Join-Path $build 'MnqOffline.exe'
	$offSrc = @((Join-Path $root 'src\MnqAmtCore.cs'), (Join-Path $root 'tools\Offline.cs'))
	if (-not (Test-Newer $offline $offSrc)) {
		$o = & $rc --ntbin $NtBin --out $offline --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
			--src $offSrc[0] --src $offSrc[1] --focus $root 2>&1
		if ($LASTEXITCODE -ne 0) { $o | ForEach-Object { Write-Output "$_" }; throw 'No se pudo compilar MnqOffline' }
	}
	# AtmLucid: reglas Lucid + clases de NinjaTrader.Core para escribir y releer plantillas ATM con el formato de NinjaTrader
	$script:atmTool = Join-Path $build 'AtmLucid.exe'
	$atmSrc = @((Join-Path $root 'src\LucidCore.cs'), (Join-Path $root 'tools\AtmLucid.cs'))
	if (-not (Test-Newer $atmTool $atmSrc)) {
		$o = & $rc --ntbin $NtBin --out $atmTool --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
			--ref "$fw\System.Xml.dll" --ref "$fw\System.Xml.Linq.dll" --ref (Join-Path $NtBin 'NinjaTrader.Core.dll') `
			--src $atmSrc[0] --src $atmSrc[1] --focus $root 2>&1
		if ($LASTEXITCODE -ne 0) { $o | ForEach-Object { Write-Output "$_" }; throw 'No se pudo compilar AtmLucid' }
	}
}
# Argumentos comunes de AtmLucid (montos y reglas de mnq.ps1). Desde el 21/12 las plantillas Only son SIN trailing (pedido del usuario:
# «el trailing tiene que estar cuando el bot está activo»; son las de la operación manual, el bot no las usa). --mover/--colchon/--frecuencia
# quedan para el modo con trailing (Get-AtmArgs -ConTrailing, que probar usa como control).
function Get-AtmArgs([switch]$ConTrailing) {
	$inv = [Globalization.CultureInfo]::InvariantCulture
	$p25 = if ($Plan -eq 'eval') { 'eval25' } else { 'fondeada25' }
	$j50 = '{0};{1};{2};{3};{4};{5}' -f 'Only50K', $Plan, $Riesgo.ToString($inv), $Objetivo.ToString($inv), ($Contratos -join ','), $DllUsd.ToString($inv)
	$j25 = '{0};{1};{2};{3};{4};{5}' -f 'Only25K', $p25, $Riesgo25.ToString($inv), $Objetivo25.ToString($inv), ($Contratos25 -join ','), $DllUsd25.ToString($inv)
	$a = @('--ntbin', $NtBin, '--base', (Join-Path $root 'tools\atm_base.xml'), '--juego', $j50, '--juego', $j25,
		'--mover', '0.5', '--colchon', '1', '--frecuencia', '4', '--consistencia', '40', '--margen', '20')
	if (-not $ConTrailing) { $a += '--sin-trailing' }
	$a
}
function Get-Captures { Get-ChildItem $evid -File -Filter '*_trades.csv' -ErrorAction SilentlyContinue | Where-Object { $_.Name -notlike 'SYNTHETIC*' } | Sort-Object Name }
function Get-EventLine([IO.FileInfo]$trades, [string]$kind) {
	$ev = Join-Path $trades.DirectoryName ($trades.Name -replace '_trades\.csv$', '_events.csv')
	if (-not (Test-Path $ev)) { return '' }
	$fs = New-Object IO.FileStream($ev, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite)
	try {
		$sr = New-Object IO.StreamReader($fs)
		while (($l = $sr.ReadLine()) -ne $null) { if ($l -match ",$kind,") { return $l } }
		return ''
	} finally { $fs.Dispose() }
}
# Cantidad de operaciones históricas individuales (Tick Replay + barras de 1 tick) que procesó una captura.
function Get-HistTrades([IO.FileInfo]$trades) {
	$l = Get-EventLine $trades 'REALTIME_START'
	if ($l -match 'hist_tickreplay=(\d+);hist_tickbar=(\d+)') { return [long]$Matches[1] + [long]$Matches[2] }
	return 0
}
function Get-Hash([string]$path) { (Get-FileHash $path -Algorithm SHA256).Hash }
# Contenido con saltos de línea normalizados (para comparar src LF con lo instalado en CRLF).
function Get-NormText([string]$path) { [IO.File]::ReadAllText($path, [Text.Encoding]::UTF8).Replace("`r`n", "`n") }
# NinjaTrader usa CRLF sin BOM. Con LF, el NinjaScript Editor abierto agregó un 2.º bloque generado (26/11/2026).
function Write-Crlf([string]$src, [string]$dst) {
	[IO.File]::WriteAllText($dst, (Get-NormText $src).Replace("`n", "`r`n"), (New-Object Text.UTF8Encoding($false)))
}
function Get-GeneratedBlocks([string]$path) { ([regex]::Matches([IO.File]::ReadAllText($path), '#region NinjaScript generated code')).Count }
function Test-EditorOpen {
	$nt = Get-Process NinjaTrader -ErrorAction SilentlyContinue
	if (-not $nt) { return $false }
	if (-not ('MnqWinList' -as [type])) {
		Add-Type -TypeDefinition @'
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices;
public static class MnqWinList {
  delegate bool EnumProc(IntPtr h, IntPtr p);
  [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb, IntPtr p);
  [DllImport("user32.dll")] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  public static List<string> Titles(uint pid) {
    var r = new List<string>();
    EnumWindows((h, p) => { uint w; GetWindowThreadProcessId(h, out w); if (w == pid && IsWindowVisible(h)) { var sb = new StringBuilder(256); GetWindowText(h, sb, 256); if (sb.Length > 0) r.Add(sb.ToString()); } return true; }, IntPtr.Zero);
    return r;
  }
}
'@
	}
	return [bool]([MnqWinList]::Titles([uint32]$nt[0].Id) | Where-Object { $_ -match 'NinjaScript' })
}
function New-BackupDir([string]$tag) { Join-Path $root ('backups\' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '-' + $tag) }
function Move-ToBackup([string]$path, [string]$backupDir) {
	$rel = $path.Substring($custom.Length).TrimStart('\')
	$dest = Join-Path $backupDir $rel
	New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
	Move-Item $path $dest
	Write-Output "  respaldo: $dest"
	$dir = Split-Path $path
	if ((Test-Path $dir) -and (Get-ChildItem $dir -Force | Measure-Object).Count -eq 0) { Remove-Item $dir }
}
# Copia aunque NinjaTrader tenga el archivo abierto para escritura.
function Copy-Shared([string]$from, [string]$to) {
	$in = New-Object IO.FileStream($from, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite)
	try { $out = [IO.File]::Create($to); try { $in.CopyTo($out) } finally { $out.Dispose() } } finally { $in.Dispose() }
}
function Test-ReportOk([string]$rep, [string]$okText) { (Test-Path $rep) -and ([IO.File]::ReadAllText($rep, [Text.Encoding]::UTF8).Contains($okText)) }
function Test-Playback([IO.FileInfo]$trades) { (Get-EventLine $trades 'REALTIME_START') -match 'playback=True' }
function Test-Closed([IO.FileInfo]$trades) { [bool](Get-EventLine $trades 'STOP') }
# Niveles por sesión desde una captura de operaciones (MnqOffline, C#) + contraste Python. Devuelve $true si coinciden.
function Update-TradeLevels([IO.FileInfo]$t) {
	$base = $t.FullName -replace '_trades\.csv$', ''
	$out = $base + '_niveles.csv'
	$rep = $base + '_niveles_verificacion.txt'
	$deps = @($t.FullName, $offline, (Join-Path $root 'tools\amt_levels.py'))
	if ((Test-Newer $out $deps) -and (Test-Newer $rep $deps)) {
		$ok = Test-ReportOk $rep 'COINCIDE en todos los campos'
		Write-Host ("{0}  ->  niveles sin cambios ({1})" -f $t.Name, $(if ($ok) { 'COINCIDEN' } else { 'DIFERENCIAS' }))
		return $ok
	}
	$offOut = & $offline niveles $t.FullName $out
	if ($LASTEXITCODE -ne 0) { Write-Host "$($t.Name)  ->  ERROR en MnqOffline"; return $false }
	# Si NinjaTrader sigue escribiendo la captura, Python debe leer exactamente las mismas filas que leyó C#.
	$rowsRead = if ("$offOut" -match 'filas=(\d+)') { $Matches[1] } else { $null }
	$pyArgs = @($t.FullName, '--compare', $out, '--report', $rep)
	if ($rowsRead) { $pyArgs += @('--max-rows', $rowsRead) }
	$lines = & python -I -X utf8 (Join-Path $root 'tools\amt_levels.py') @pyArgs 2>&1
	$code = $LASTEXITCODE
	Write-Host ("{0}  ->  C# vs Python: {1}" -f $t.Name, $(if ($code -eq 0) { 'COINCIDEN' } else { 'DIFERENCIAS (ver informe)' }))
	$lines | Where-Object { $_ -match '^\d{4}-\d\d-\d\d (SESION|RTH)' } | ForEach-Object { Write-Host "   $_" }
	return ($code -eq 0)
}

switch ($Comando) {

'estado' {
	Write-Output "Proyecto:   $root"
	Write-Output "NinjaTrader: $ntDir"
	$dllTime = if (Test-Path $dll) { (Get-Item $dll).LastWriteTime } else { $null }
	foreach ($f in $files) {
		$dst = Get-Dst $f
		if (-not (Test-Path $dst)) { Write-Output "  $($f.Name): NO instalado"; continue }
		$same = (Get-NormText (Join-Path $root $f.Src)) -eq (Get-NormText $dst)
		$f5 = if ($dllTime -and (Get-Item $dst).LastWriteTime -gt $dllTime) { ' | FALTA compilar (F5)' } else { '' }
		$dup = if ((Get-GeneratedBlocks $dst) -gt 1) { ' | BLOQUE GENERADO DUPLICADO: no compilar; cerrar NinjaScript Editor y ejecutar instalar' } else { '' }
		Write-Output ("  {0}: instalado, {1}{2}{3}" -f $f.Name, $(if ($same) { 'igual a src' } else { 'DISTINTO de src (ejecutar instalar)' }), $f5, $dup)
	}
	foreach ($l in $legacy) { if (Test-Path $l.Path) { Write-Output "  AVISO: queda copia de v0.1 en $($l.Path) (ejecutar instalar la retira)" } }
	if ($dllTime) { Write-Output ("  NinjaTrader.Custom.dll compilada: {0:yyyy-MM-dd HH:mm:ss}" -f $dllTime) }
	Write-Output ("Capturas -> " + $(if (Test-Path $cfgFile) { (Get-Content $cfgFile -Raw).Trim() } else { "$oldCaps (predeterminada; ejecutar instalar)" }))
	Write-Output ("NinjaTrader en ejecución: " + [bool](Get-Process NinjaTrader -ErrorAction SilentlyContinue))
	$atms = @(Get-OwnAtm | ForEach-Object { $_.BaseName })
	Write-Output ("Plantillas ATM del proyecto: " + $(if ($atms.Count -gt 0) { $atms -join ', ' } else { 'ninguna (mnq.ps1 atm)' }))
	if (Test-Path $evid) {
		Write-Output "Capturas (versión | serie | Tick Replay | registra histórico | operaciones históricas):"
		Get-Captures | Select-Object -Last 6 | ForEach-Object {
			$s = Get-EventLine $_ 'START'
			$v = if ($s -match 'probe=([^;]+)') { $Matches[1] } else { '?' }
			$b = if ($s -match 'bars=([^;]+)') { $Matches[1] } else { '?' }
			$tr = if ($s -match 'tick_replay=([^;]+)') { $Matches[1] } else { '?' }
			$wh = if ($s -match 'write_hist=([^;"]+)') { $Matches[1] } else { '?' }
			$mn = if (Test-Path ($_.FullName -replace '_trades\.csv$', '_minutos.csv')) { ' | minutos' } else { '' }
			$pb = if (Test-Playback $_) { ' | REPLAY' } else { '' }
			$op = if (Test-Closed $_) { '' } else { ' | ABIERTA' }
			Write-Output ("  {0}  v{1} | {2} | TickReplay={3} | hist={4} | {5:N0}{6}{7}{8}" -f ($_.Name -replace '_trades\.csv$', ''), $v, $b, $tr, $wh, (Get-HistTrades $_), $mn, $pb, $op)
		}
		Write-Output "Últimos archivos en evidencia\:"
		Get-ChildItem $evid -File | Sort-Object LastWriteTime -Descending | Select-Object -First 8 |
			ForEach-Object { Write-Output ("  {0:yyyy-MM-dd HH:mm}  {1,10:N0}  {2}" -f $_.LastWriteTime, $_.Length, $_.Name) }
	}
}

'instalar' {
	if (-not (Test-Path (Join-Path $custom 'NinjaTrader.Custom.csproj'))) { throw "No se encontró la carpeta NinjaScript en $custom" }
	$editorOpen = Test-EditorOpen
	if ($editorOpen) { Write-Output 'AVISO: el NinjaScript Editor está abierto; se vigilará si NinjaTrader modifica los archivos instalados.' }
	$backup = New-BackupDir 'instalar'
	$written = @{}
	foreach ($f in $files) {
		$src = Join-Path $root $f.Src
		$dst = Get-Dst $f
		if (Test-Path $dst) {
			if (-not (Test-Ours $dst $f.Marker)) { throw "$dst existe y no pertenece a este proyecto: no se reemplaza." }
			if ((Get-NormText $src) -eq (Get-NormText $dst) -and [IO.File]::ReadAllText($dst).Contains("`r`n")) { Write-Output "Sin cambios: $dst"; continue }
			$b = Join-Path $backup (Get-DstRel $f)
			New-Item -ItemType Directory -Force (Split-Path $b) | Out-Null
			Copy-Item $dst $b
			Write-Output "  respaldo: $b"
		}
		New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
		Write-Crlf $src $dst
		$written[$dst] = Get-Hash $dst
		Write-Output "Instalado (CRLF): $dst"
	}
	# Retirar la copia de v0.1 (otra carpeta): dos copias del núcleo romperían la compilación.
	foreach ($l in $legacy) {
		if ((Test-Path $l.Path) -and (Test-Ours $l.Path $l.Marker)) { Write-Output "Retirando ubicación anterior: $($l.Path)"; Move-ToBackup $l.Path $backup }
	}
	New-Item -ItemType Directory -Force $evid, (Split-Path $cfgFile) | Out-Null
	[IO.File]::WriteAllText($cfgFile, $evid + "`r`n", (New-Object Text.UTF8Encoding($false)))
	Write-Output "Capturas dirigidas a: $evid  (configurado en $cfgFile)"
	# Vigilancia: ¿NinjaTrader reescribe lo instalado? (observado con el editor abierto y archivos LF)
	if ($written.Count -gt 0 -and (Get-Process NinjaTrader -ErrorAction SilentlyContinue)) {
		Write-Output 'Vigilando 10 s si NinjaTrader modifica los archivos instalados...'
		Start-Sleep -Seconds 10
		$bad = $false
		foreach ($dst in $written.Keys) {
			$blocks = Get-GeneratedBlocks $dst
			if ((Get-Hash $dst) -eq $written[$dst]) { Write-Output "  sin modificaciones: $(Split-Path $dst -Leaf)" }
			elseif ($blocks -gt 1) { Write-Output "  ERROR: NinjaTrader agregó un bloque generado DUPLICADO en $(Split-Path $dst -Leaf)"; $bad = $true }
			else { Write-Output "  NinjaTrader reescribió $(Split-Path $dst -Leaf) (bloques generados: $blocks)" }
		}
		if ($bad) { Write-Output 'NO presiones F5: cerrá el NinjaScript Editor y ejecutá instalar de nuevo.'; exit 1 }
	}
	Write-Output ''
	Write-Output 'Siguiente paso: NinjaTrader > NinjaScript Editor > F5. Al recompilar, el indicador del gráfico se reinicia y'
	Write-Output 'empieza una captura nueva directamente en evidencia\. Verificá con: mnq.ps1 estado'
}

'desinstalar' {
	$backup = New-BackupDir 'desinstalar'
	foreach ($f in $files) {
		$dst = Get-Dst $f
		if (-not (Test-Path $dst)) { Write-Output "No instalado: $dst"; continue }
		if (-not (Test-Ours $dst $f.Marker)) { Write-Output "Se omite (no pertenece a este proyecto): $dst"; continue }
		Move-ToBackup $dst $backup
	}
	foreach ($l in $legacy) { if ((Test-Path $l.Path) -and (Test-Ours $l.Path $l.Marker)) { Move-ToBackup $l.Path $backup } }
	foreach ($t in @(Get-OwnAtm)) {
		$d = Join-Path $backup 'templates\AtmStrategy'
		New-Item -ItemType Directory -Force $d | Out-Null
		Move-Item $t.FullName (Join-Path $d $t.Name)
		Write-Output "  plantilla ATM retirada: $($t.BaseName) (respaldo en $d)"
	}
	if (Test-Path $cfgFile) {
		New-Item -ItemType Directory -Force $backup | Out-Null
		Move-Item $cfgFile (Join-Path $backup 'carpeta_capturas.txt')
		Write-Output "  configuración de capturas retirada (respaldo en $backup)"
	}
	Write-Output 'Antes de esto debiste quitar MNQDataProbe de los gráficos. Ahora: NinjaScript Editor > F5. Las capturas no se borran.'
}

'verificar' {
	New-Item -ItemType Directory -Force $evid | Out-Null
	# 1) Traer capturas que quedaron en la carpeta predeterminada (v0.1 o sin configuración).
	if (Test-Path $oldCaps) {
		Get-ChildItem $oldCaps -File -Filter '*.csv' | ForEach-Object {
			$dest = Join-Path $evid $_.Name
			if (-not (Test-Path $dest) -or (Get-Item $dest).Length -lt $_.Length) {
				Copy-Shared $_.FullName $dest
				Write-Output "Traída a evidencia\: $($_.Name)"
			}
		}
	}
	# 2) Verificar cada captura de operaciones; el informe queda al lado.
	$py = Get-Command python -ErrorAction SilentlyContinue
	if (-not $py) { throw 'No se encontró python en el PATH.' }
	$trades = Get-Captures
	if (-not $trades) { Write-Output 'No hay capturas *_trades.csv en evidencia\.'; break }
	foreach ($t in $trades) {
		$rep = Join-Path $evid (($t.BaseName -replace '_trades$', '_verificacion') + '.txt')
		if (Test-Newer $rep @($t.FullName, (Join-Path $root 'tools\verify_capture.py'))) { Write-Output "$($t.Name)  ->  sin cambios desde la última verificación"; continue }
		$lines = & python -I -X utf8 (Join-Path $root 'tools\verify_capture.py') $t.FullName --report $rep 2>&1
		$code = $LASTEXITCODE
		$main = $lines | Where-Object { $_ -match '^\[RT_|delta con barridos|SIN INCONSISTENCIAS|^INCONSISTENCIAS|Fuera de cotización' }
		Write-Output ("{0}  ->  {1}" -f $t.Name, $(if ($code -eq 0) { 'OK' } else { 'CON INCONSISTENCIAS' }))
		$main | ForEach-Object { Write-Output "   $_" }
	}
	Write-Output "Informes: evidencia\*_verificacion.txt"
}

'niveles' {
	Initialize-Tools
	$trades = Get-Captures
	if (-not $trades) { Write-Output 'No hay capturas en evidencia\.'; break }
	foreach ($t in $trades) { $null = Update-TradeLevels $t }
	Write-Output 'Archivos: evidencia\*_niveles.csv (C#) y *_niveles_verificacion.txt (contraste Python)'
}

'historia' {
	# Por captura: barras de 1 minuto + niveles por sesión, ambos verificados de forma independiente; después se consolida.
	#   v0.5+:  NinjaTrader escribe <captura>_minutos.csv y <captura>_niveles_nt.csv (incluye la historia de Tick Replay).
	#   antes:  se generan desde _trades.csv con el mismo núcleo C# (MnqOffline) -> _minutos_offline.csv y _niveles.csv.
	Initialize-Tools
	$entries = @()
	$secs = @()
	foreach ($t in Get-Captures) {
		$base = $t.FullName -replace '_trades\.csv$', ''
		$closed = Test-Closed $t
		# @( if ... ) y no "if ... { @('x') }": con un solo elemento PowerShell lo deja como texto y @cerrada lo parte en letras.
		$cerrada = @(if ($closed) { '--cerrada' })
		$ntMin = $base + '_minutos.csv'
		$ntLev = $base + '_niveles_nt.csv'
		if ((Test-Path $ntMin) -and (Test-Path $ntLev)) {
			$repM = $base + '_minutos_verificacion.txt'
			$repL = $base + '_niveles_nt_verificacion.txt'
			$depsM = @($t.FullName, $ntMin, (Join-Path $root 'tools\minutes_check.py'))
			$depsL = @($ntMin, $ntLev, (Join-Path $root 'tools\amt_levels.py'))
			if (-not (Test-Newer $repM $depsM)) {
				& python -I -X utf8 (Join-Path $root 'tools\minutes_check.py') $t.FullName $ntMin @cerrada --report $repM | Out-Null
			}
			if (-not (Test-Newer $repL $depsL)) {
				$start = Get-EventLine $t 'START'
				$cf = @(if ($start -match 'contract_from=(\d{4}-\d\d-\d\d)') { '--contrato-desde'; $Matches[1] })
				& python -I -X utf8 (Join-Path $root 'tools\amt_levels.py') --minutos $ntMin --compare $ntLev @cf @cerrada --report $repL | Out-Null
			}
			$okM = Test-ReportOk $repM 'Resultado: COINCIDEN'
			$okL = Test-ReportOk $repL 'COINCIDE en todos los campos'
			# Barras de 1 segundo (MNQHistoria 0.2+): cada fila controlada y su suma por minuto igual a las barras de minuto.
			$ntSec = $base + '_segundos.csv'
			$secNote = ''
			if ((Test-Path $ntSec) -and $closed) {
				$repS = $base + '_segundos_verificacion.txt'
				$depsS = @($ntSec, $ntMin, (Join-Path $root 'tools\segundos.py'), (Join-Path $root 'tools\amt_levels.py'))
				if (-not (Test-Newer $repS $depsS)) {
					& python -I -X utf8 (Join-Path $root 'tools\segundos.py') --verificar $ntSec $ntMin --report $repS | Out-Null
				}
				$okS = Test-ReportOk $repS 'Resultado: COINCIDEN'
				$secNote = ' | segundos vs minutos: ' + $(if ($okS) { 'COINCIDEN' } else { 'DIFERENCIAS (no se usan)' })
				if ($okS -and $okM -and $okL) { $secs += @('--segundos', $ntLev, $ntSec) }
			}
			Write-Output ("{0}  ->  minutos (NT) vs operaciones: {1} | niveles (NT) vs Python desde minutos: {2}{3}{4}" -f ($t.Name -replace '_trades\.csv$', ''),
				$(if ($okM) { 'COINCIDEN' } else { 'DIFERENCIAS' }), $(if ($okL) { 'COINCIDEN' } else { 'DIFERENCIAS' }), $secNote, $(if ($closed) { '' } else { ' (captura abierta)' }))
			$entries += @('--entrada', $ntLev, $ntMin, $(if ($okM -and $okL) { '1' } else { '0' }))
		} else {
			$okL = Update-TradeLevels $t
			$offMin = $base + '_minutos_offline.csv'
			$repM = $base + '_minutos_offline_verificacion.txt'
			if (-not (Test-Newer $offMin @($t.FullName, $offline))) {
				$o = & $offline minutos $t.FullName $offMin
				if ($LASTEXITCODE -ne 0) { Write-Output "$($t.Name)  ->  ERROR en MnqOffline minutos"; continue }
			}
			if (-not (Test-Newer $repM @($offMin, (Join-Path $root 'tools\minutes_check.py')))) {
				& python -I -X utf8 (Join-Path $root 'tools\minutes_check.py') $t.FullName $offMin @cerrada --report $repM | Out-Null
			}
			$okM = Test-ReportOk $repM 'Resultado: COINCIDEN'
			Write-Output ("   minutos (desde operaciones) vs Python: {0}" -f $(if ($okM) { 'COINCIDEN' } else { 'DIFERENCIAS' }))
			$entries += @('--entrada', ($base + '_niveles.csv'), $offMin, $(if ($okM -and $okL) { '1' } else { '0' }))
		}
	}
	if ($entries.Count -eq 0) { Write-Output 'No hay capturas.'; break }
	Write-Output ''
	& python -I -X utf8 (Join-Path $root 'tools\historia.py') @entries @secs --salida (Join-Path $evid 'historia_niveles.csv') --report (Join-Path $evid 'historia.txt')
}

'faseb' {
	$h = Join-Path $evid 'historia_niveles.csv'
	if (-not (Test-Path $h)) { Write-Output 'Falta evidencia\historia_niveles.csv: ejecutar primero mnq.ps1 historia'; break }
	# Flujo de Market Replay: solo si alguna comparación Replay vs vivo cumple el criterio fijado de antemano
	# (cobertura, acuerdo estricto y con barridos >= 99,5 % con >= 10.000 operaciones alineadas).
	$valid = 'RT_LIVE'
	foreach ($r in Get-ChildItem $evid -Filter 'comparacion_replay_vivo_*.txt' -ErrorAction SilentlyContinue) {
		$txt = [IO.File]::ReadAllText($r.FullName, [Text.Encoding]::UTF8)
		$cov = if ($txt -match 'Alineadas: (\d+) .*cobertura de la referencia: ([\d.]+)%') { @([long]$Matches[1], [double]$Matches[2]) } else { @(0, 0) }
		$st = if ($txt -match 'Prueba ESTRICTA .*\(([\d.]+)%\)') { [double]$Matches[1] } else { 0 }
		$ex = if ($txt -match 'Prueba CON BARRIDOS .*\(([\d.]+)%\)') { [double]$Matches[1] } else { 0 }
		$ok = $cov[0] -ge 10000 -and $cov[1] -ge 99.5 -and $st -ge 99.5 -and $ex -ge 99.5
		Write-Output ("{0}: alineadas {1}, cobertura {2}%, estricto {3}%, barridos {4}% -> Replay {5}" -f $r.Name, $cov[0], $cov[1], $st, $ex, $(if ($ok) { 'VALIDADO' } else { 'no validado' }))
		if ($ok) { $valid = 'RT_LIVE,RT_PLAYBACK' }
	}
	& python -I -X utf8 (Join-Path $root 'tools\fase_b.py') --historia $h --dir $evid --flujo-validado $valid
	Write-Output 'Archivos: evidencia\fase_b_resultados.txt, fase_b_operaciones.csv, fase_b_dias.csv'
	Write-Output ''
	& python -I -X utf8 (Join-Path $root 'tools\setups.py') --historia $h --dir $evid
	Write-Output 'Archivos: evidencia\setups_resultados.txt, setups_operaciones.csv'
	# Lo que dibujó el indicador MNQH1 en la gráfica contra el backtest (mismos días completos)
	foreach ($g in @(Get-ChildItem $evid -Filter 'h1_grafica_*.csv' -ErrorAction SilentlyContinue)) {
		Write-Output ''
		Write-Output "Contraste $($g.Name):"
		& python -I -X utf8 (Join-Path $root 'tools\h1_cruce.py') --grafica $g.FullName --historia $h --dir $evid
	}
	# Lo mismo para MNQH2 (setup H2-v1)
	foreach ($g in @(Get-ChildItem $evid -Filter 'h2_grafica_*.csv' -ErrorAction SilentlyContinue)) {
		Write-Output ''
		Write-Output "Contraste $($g.Name):"
		& python -I -X utf8 (Join-Path $root 'tools\h2_cruce.py') --grafica $g.FullName --historia $h --dir $evid
	}
}

'volumen' {
	# Reglas VOL-v1 fijadas de antemano (ver README y tools\volumen_amt.py). Usa la historia consolidada por 'historia'.
	$h = Join-Path $evid 'historia_niveles.csv'
	if (-not (Test-Path $h)) { Write-Output 'Falta evidencia\historia_niveles.csv: ejecutar primero mnq.ps1 historia'; break }
	& python -I -X utf8 (Join-Path $root 'tools\volumen_amt.py') --historia $h --dir $evid
	Write-Output 'Archivos: evidencia\volumen_resultados.txt, volumen_sondas.csv, volumen_nodos.csv'
}

'backtest' {
	# Reglas BT-v1 fijadas de antemano (ver README y tools\backtest_lucid.py). Usa la historia consolidada por 'historia'.
	$h = Join-Path $evid 'historia_niveles.csv'
	if (-not (Test-Path $h)) { Write-Output 'Falta evidencia\historia_niveles.csv: ejecutar primero mnq.ps1 historia'; break }
	& python -I -X utf8 (Join-Path $root 'tools\backtest_lucid.py') --historia $h --dir $evid --comision-mnq $ComisionMnq.ToString([Globalization.CultureInfo]::InvariantCulture)
	Write-Output 'Archivos: evidencia\backtest_resultados.txt, backtest_operaciones.csv'
}

'pase' {
	# Ficha PASE-v1 fijada de antemano (README y tools\pase_50k.py). Primero rehace el backtest (escribe backtest_dias.csv).
	$h = Join-Path $evid 'historia_niveles.csv'
	if (-not (Test-Path $h)) { Write-Output 'Falta evidencia\historia_niveles.csv: ejecutar primero mnq.ps1 historia'; break }
	& python -I -X utf8 (Join-Path $root 'tools\backtest_lucid.py') --historia $h --dir $evid --comision-mnq $ComisionMnq.ToString([Globalization.CultureInfo]::InvariantCulture) | Out-Null
	if ($LASTEXITCODE -ne 0) { Write-Output 'El backtest falló: ver evidencia\backtest_resultados.txt'; exit 1 }
	& python -I -X utf8 (Join-Path $root 'tools\pase_50k.py') --dias (Join-Path $evid 'backtest_dias.csv') --salida $evid
	$rcPase = $LASTEXITCODE
	Write-Output 'Archivos: evidencia\pase_50k.txt, pase_50k.csv, pase_50k_ventaja.csv (y el backtest rehecho: backtest_*.txt/csv)'
	if ($rcPase -ne 0) { exit 1 }
}

'noche' {
	# Ficha ON-v1 fijada de antemano (README y tools\noche.py): ¿el precio rechaza el máximo y el mínimo de la noche? Con segundos.
	$h = Join-Path $evid 'historia_niveles.csv'
	if (-not (Test-Path $h)) { Write-Output 'Falta evidencia\historia_niveles.csv: ejecutar primero mnq.ps1 historia'; break }
	& python -I -X utf8 (Join-Path $root 'tools\noche.py') --historia $h --dir $evid
}

'candidatos' {
	# Ficha CAND-v1 fijada de antemano (README y tools\candidatos.py): E2, E1-v2 y la noche como operaciones, solos y sumados a H2.
	# Usa los días evaluables y las operaciones de H2 de backtest_dias.csv (lo escribe mnq.ps1 pase o backtest).
	$h = Join-Path $evid 'historia_niveles.csv'
	$dias = Join-Path $evid 'backtest_dias.csv'
	if (-not (Test-Path $h)) { Write-Output 'Falta evidencia\historia_niveles.csv: ejecutar primero mnq.ps1 historia'; break }
	if (-not (Test-Path $dias)) { Write-Output 'Falta evidencia\backtest_dias.csv: ejecutar primero mnq.ps1 pase'; break }
	& python -I -X utf8 (Join-Path $root 'tools\candidatos.py') --historia $h --dir $evid --dias $dias --comision-mnq $ComisionMnq.ToString([Globalization.CultureInfo]::InvariantCulture)
	if ($LASTEXITCODE -ne 0) { exit 1 }
}

'aceptacion' {
	# Ficha ACE-v1 fijada de antemano (README y tools\aceptacion.py): H2M-v1, entrar en la aceptación de H2 sin esperar la vuelta al borde.
	# Usa backtest_dias.csv (mnq.ps1 pase) y candidatos_dias.csv / candidatos_operaciones.csv (mnq.ps1 candidatos) para sumar E2S.
	$h = Join-Path $evid 'historia_niveles.csv'
	$dias = Join-Path $evid 'backtest_dias.csv'
	if (-not (Test-Path $h)) { Write-Output 'Falta evidencia\historia_niveles.csv: ejecutar primero mnq.ps1 historia'; break }
	if (-not (Test-Path $dias)) { Write-Output 'Falta evidencia\backtest_dias.csv: ejecutar primero mnq.ps1 pase'; break }
	if (-not (Test-Path (Join-Path $evid 'candidatos_dias.csv'))) { Write-Output 'Falta evidencia\candidatos_dias.csv: ejecutar primero mnq.ps1 candidatos'; break }
	& python -I -X utf8 (Join-Path $root 'tools\aceptacion.py') --historia $h --dir $evid --dias $dias --comision-mnq $ComisionMnq.ToString([Globalization.CultureInfo]::InvariantCulture)
	if ($LASTEXITCODE -ne 0) { exit 1 }
}

'confirmacion' {
	# Ficha CONF-v1 fijada de antemano (README y tools\confirmacion.py): flujo del primer minuto en el VAH, VAL o POC de ayer.
	# Lee los ticks del disco de NinjaTrader (solo lectura) y los segundos de las capturas. Tarda unos minutos.
	$h = Join-Path $evid 'historia_niveles.csv'
	$db = Join-Path $docsNt 'db\tick'
	if (-not (Test-Path $h)) { Write-Output 'Falta evidencia\historia_niveles.csv: ejecutar primero mnq.ps1 historia'; break }
	if (-not (Test-Path $db)) { Write-Output "No está la carpeta de ticks de NinjaTrader: $db"; break }
	& python -I -X utf8 (Join-Path $root 'tools\confirmacion.py') --historia $h --dir $evid --salida $evid --db $db
	if ($LASTEXITCODE -ne 0) { exit 1 }
	# Recálculo aparte (no importa confirmacion.py) de todos los eventos principales contra confirmacion_eventos.csv.
	& python -I -X utf8 (Join-Path $root 'tools\confirmacion_recalculo.py') --todos --historia $h --eventos (Join-Path $evid 'confirmacion_eventos.csv') --dir $evid --db $db --salida (Join-Path $evid 'confirmacion_recalculo_todos.txt')
	if ($LASTEXITCODE -ne 0) { exit 1 }
}

'barrido' {
	# Ficha BARR-v1 fijada de antemano (README y tools\barrido.py): barrido del máximo / mínimo de ayer y de la noche, y la orden grande.
	# Lee los ticks del disco de NinjaTrader (solo lectura) y los segundos de las capturas. Tarda unos minutos. No toca el bot.
	$h = Join-Path $evid 'historia_niveles.csv'
	$db = Join-Path $docsNt 'db\tick'
	if (-not (Test-Path $h)) { Write-Output 'Falta evidencia\historia_niveles.csv: ejecutar primero mnq.ps1 historia'; break }
	if (-not (Test-Path $db)) { Write-Output "No está la carpeta de ticks de NinjaTrader: $db"; break }
	& python -I -X utf8 (Join-Path $root 'tools\barrido.py') --historia $h --dir $evid --salida $evid --db $db
	if ($LASTEXITCODE -ne 0) { exit 1 }
	# Recálculo aparte (no importa barrido.py ni confirmacion.py) de todas las perforaciones contra barrido_eventos.csv y barrido_resumen.csv.
	& python -I -X utf8 (Join-Path $root 'tools\barrido_recalculo.py') --historia $h --eventos (Join-Path $evid 'barrido_eventos.csv') --resumen (Join-Path $evid 'barrido_resumen.csv') --dir $evid --db $db --salida (Join-Path $evid 'barrido_recalculo.txt')
	if ($LASTEXITCODE -ne 0) { exit 1 }
}

'minutos' {
	# Lector de minutos de NinjaTrader validado contra las capturas, y la ficha MECHA-M-v1 (README y tools\mecha_minutos.py). Solo lectura.
	$h = Join-Path $evid 'historia_niveles.csv'
	$db = Join-Path $docsNt 'db'
	if (-not (Test-Path $h)) { Write-Output 'Falta evidencia\historia_niveles.csv: ejecutar primero mnq.ps1 historia'; break }
	& python -I -X utf8 (Join-Path $root 'tools\ncd_minutos.py') --validar --historia $h --dir $evid --db $db --salida (Join-Path $evid 'minutos_validacion.txt')
	if ($LASTEXITCODE -ne 0) { exit 1 }
	& python -I -X utf8 (Join-Path $root 'tools\ncd_minutos.py') --inventario --db $db
	& python -I -X utf8 (Join-Path $root 'tools\mecha_minutos.py') --concordancia --historia $h --muestra (Join-Path $evid 'barrido_eventos.csv') --db $db --salida $evid
	if ($LASTEXITCODE -ne 0) { exit 1 }
	& python -I -X utf8 (Join-Path $root 'tools\mecha_minutos.py') --historia $h --db $db --salida $evid
	if ($LASTEXITCODE -ne 0) { exit 1 }
	# E2S-M-v1: calibración en los días conocidos (necesita candidatos_operaciones.csv) y la prueba ciega en los años de minutos.
	& python -I -X utf8 (Join-Path $root 'tools\e2s_minutos.py') --calibracion --historia $h --operaciones (Join-Path $evid 'candidatos_operaciones.csv') --db $db --salida $evid
	if ($LASTEXITCODE -ne 0) { exit 1 }
	& python -I -X utf8 (Join-Path $root 'tools\e2s_minutos.py') --historia $h --db $db --salida $evid
	if ($LASTEXITCODE -ne 0) { exit 1 }
	# E2S-R-v1: Monte Carlo, estrés de costos y estabilidad de las mismas operaciones (descriptivo; unos minutos).
	& python -I -X utf8 (Join-Path $root 'tools\e2s_riesgo.py') --db $db --salida $evid
	if ($LASTEXITCODE -ne 0) { exit 1 }
	# NOT-v1: E2S sin días de CPI y Fed (elegir hasta 2024, confirmar 2025 con minutos y 2026 con segundos).
	& python -I -X utf8 (Join-Path $root 'tools\e2s_noticias.py') --dir $evid --db $db --salida $evid
	if ($LASTEXITCODE -ne 0) { exit 1 }
}

'mecha' {
	# Ficha MECHA-v1 fijada de antemano (README y tools\mecha.py): la pista de BARR-v1 medida solo con días nuevos, con una prueba secuencial.
	# Usa historia_niveles.csv y los segundos de las capturas (no lee ticks). No simula entradas ni toca el bot.
	$h = Join-Path $evid 'historia_niveles.csv'
	if (-not (Test-Path $h)) { Write-Output 'Falta evidencia\historia_niveles.csv: ejecutar primero mnq.ps1 historia'; break }
	& python -I -X utf8 (Join-Path $root 'tools\mecha.py') --historia $h --dir $evid --salida $evid --muestra (Join-Path $evid 'barrido_eventos.csv')
	if ($LASTEXITCODE -ne 0) { exit 1 }
}

'bot' {
	# Registros que escribe la estrategia MNQBotH2 en evidencia\ (señales y operaciones), contra Python y el backtest BT-v1.
	$h = Join-Path $evid 'historia_niveles.csv'
	$ops = Join-Path $evid 'backtest_operaciones.csv'
	$sigFiles = @(Get-ChildItem $evid -File -Filter 'bot_h2_senales_*.csv' -ErrorAction SilentlyContinue)
	$opFiles = @(Get-ChildItem $evid -File -Filter 'bot_h2_operaciones_*.csv' -ErrorAction SilentlyContinue)
	if ($sigFiles.Count -eq 0 -and $opFiles.Count -eq 0) { Write-Output 'Todavía no hay registros del bot (bot_h2_*.csv): cargar MNQBotH2 (modo Observar, cuenta Sim101) en un gráfico de 1 minuto de MNQ.'; break }
	foreach ($s in $sigFiles) {
		Write-Output "=== Señal del bot ($($s.Name)) contra Python (setups H2-v1)"
		# --contrato: solo los días que la historia tiene de ese mismo contrato (una gráfica de MNQ 06-26 no se compara con MNQ 09-26).
		$sInst = $s.BaseName.Substring('bot_h2_senales_'.Length)
		if (Test-Path $h) { & python -I -X utf8 (Join-Path $root 'tools\h2_cruce.py') --grafica $s.FullName --historia $h --dir $evid --contrato $sInst }
		else { Write-Output 'Falta evidencia\historia_niveles.csv: ejecutar primero mnq.ps1 historia' }
	}
	if (-not (Test-Path $ops) -or -not (Select-String -Path $ops -Pattern ',50K-150,' -Quiet)) {
		Write-Output 'backtest_operaciones.csv no tiene la cuenta 150/250: ejecutar primero mnq.ps1 pase (o backtest)'
	}
	foreach ($o in $opFiles) {
		$rest = $o.BaseName.Substring('bot_h2_operaciones_'.Length)
		$cut = $rest.IndexOf('_')
		$inst = if ($cut -ge 0) { $rest.Substring($cut + 1) } else { $rest }
		$sig = Join-Path $evid ('bot_h2_senales_' + $inst + '.csv')
		$out = Join-Path $evid ('bot_contraste_' + $rest + '.txt')
		Write-Output "=== Operaciones del bot ($($o.Name)) contra backtest_operaciones.csv"
		$a = @('--bot', $o.FullName, '--operaciones', $ops, '--candidatos', (Join-Path $evid 'candidatos_operaciones.csv'), '--salida', $out)
		if (Test-Path $sig) { $a += @('--senales', $sig) }
		& python -I -X utf8 (Join-Path $root 'tools\bot_contraste.py') @a
		# E2S del bot contra candidatos.py con los ticks del disco de NinjaTrader: sirve aunque el contrato no esté en la historia del
		# backtest (por ejemplo, el bot en una gráfica de MNQ 06-26). Solo lectura de db\tick\<instrumento>.
		if ($o.Name -like '*_OBSERVAR_*' -and $inst -match '^([A-Z0-9]+)_([A-Z]{3})(\d\d)$') {
			$mm = @{ JAN = '01'; FEB = '02'; MAR = '03'; APR = '04'; MAY = '05'; JUN = '06'; JUL = '07'; AUG = '08'; SEP = '09'; OCT = '10'; NOV = '11'; DEC = '12' }[$Matches[2]]
			$dbInst = Join-Path $docsNt ("db\tick\{0} {1}-{2}" -f $Matches[1], $mm, $Matches[3])
			if ($mm -and (Test-Path $dbInst) -and (Test-Path $sig) -and (Select-String -Path $o.FullName -Pattern ',E2S-v1\s*$' -Quiet)) {
				Write-Output "=== E2S del bot ($($o.Name)) contra candidatos.py con los ticks del disco de NinjaTrader ($(Split-Path $dbInst -Leaf))"
				& python -I -X utf8 (Join-Path $root 'tools\bot_disco.py') $root $dbInst $o.FullName $sig
			}
		}
	}
}

'estudios' {
	# Reglas EST-v1 fijadas de antemano (ver README y tools\estudios.py): rupturas del IB y del máximo/mínimo de ayer, con segundos.
	$h = Join-Path $evid 'historia_niveles.csv'
	if (-not (Test-Path $h)) { Write-Output 'Falta evidencia\historia_niveles.csv: ejecutar primero mnq.ps1 historia'; break }
	& python -I -X utf8 (Join-Path $root 'tools\estudios.py') --historia $h --dir $evid
}

'e1' {
	# E1-v2, ficha congelada el 29/11/2026 (README y tools\e1.py). Septiembre queda bloqueado hasta registrar la decisión del stop.
	$h = Join-Path $evid 'historia_niveles.csv'
	if (-not (Test-Path $h)) { Write-Output 'Falta evidencia\historia_niveles.csv: ejecutar primero mnq.ps1 historia'; break }
	& python -I -X utf8 (Join-Path $root 'tools\e1.py') --historia $h --dir $evid --periodo $Periodo
	if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
	# Los precios que dibuja MNQMapa (C#, src\MapaCore.cs) para cada ruptura, contra el CSV del laboratorio
	Initialize-Tools
	$e1Exe = Join-Path $build 'E1MapCheck.exe'
	& $rc --ntbin $NtBin --out $e1Exe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
		--src (Join-Path $root 'src\MapaCore.cs') --src (Join-Path $root 'tools\E1MapCheck.cs') --focus $root | Out-Null
	$csvs = @(Get-ChildItem $evid -Filter 'e1v2_*_eventos.csv' | ForEach-Object { $_.FullName })
	& $e1Exe niveles @csvs
	# El renglón Estudios que arma la gráfica con el resumen real (conteos de todas las rupturas, corte 15:55)
	& $e1Exe resumen (Join-Path $evid 'e1v2_resumen.csv')
}

'contexto' {
	# CTX-v1 (README y tools\contexto.py): lectura de las 09:30 y reingreso al valor desde abajo. Después, el mismo texto armado en C#
	# (src\MapaCore.cs, lo que muestra MNQMapa) para todas las fechas reales, comparado palabra por palabra.
	$h = Join-Path $evid 'historia_niveles.csv'
	if (-not (Test-Path $h)) { Write-Output 'Falta evidencia\historia_niveles.csv: ejecutar primero mnq.ps1 historia'; break }
	& python -I -X utf8 (Join-Path $root 'tools\contexto.py') --historia $h --dir $evid
	Initialize-Tools
	$ctxExe = Join-Path $build 'ContextCheck.exe'
	& $rc --ntbin $NtBin --out $ctxExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
		--src (Join-Path $root 'src\MapaCore.cs') --src (Join-Path $root 'tools\ContextCheck.cs') --focus $root | Out-Null
	$dir = Join-Path $build 'ctx_real'
	if (Test-Path $dir) { Remove-Item $dir -Recurse -Force }
	& python -I -X utf8 (Join-Path $root 'tools\contexto.py') --exportar-cruce $dir --historia $h --dir $evid
	& $ctxExe $dir
	& python -I -X utf8 (Join-Path $root 'tools\contexto.py') --comparar-cruce $dir
	# Reingreso de la RTH (renglón 'RTH:' del panel): las fechas reales que abrieron debajo del VAL de ayer, C# con segundos vs Python;
	# la línea de tiempo del panel del 22/07 (primer instante de cada hecho y el instante anterior) y las fechas con operaciones en orden.
	$reExe = Join-Path $build 'ReentryCheck.exe'
	& $rc --ntbin $NtBin --out $reExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
		--src (Join-Path $root 'src\MapaCore.cs') --src (Join-Path $root 'tools\ReentryCheck.cs') --focus $root | Out-Null
	$rdir = Join-Path $build 'reing_real'
	if (Test-Path $rdir) { Remove-Item $rdir -Recurse -Force }
	& python -I -X utf8 (Join-Path $root 'tools\contexto.py') --exportar-reingreso $rdir --historia $h --dir $evid
	& $reExe cruce $rdir
	& python -I -X utf8 (Join-Path $root 'tools\contexto.py') --comparar-reingreso $rdir
	$facts = '01:30=VAL visitado 01:30 desde arriba;09:30:00=abrió debajo del VAL, en el rango;09:37:41=RTH: VAL tocado 09:37:41;09:45:00=reingreso confirmado 09:45;09:48:40=debajo del VAL 09:48:40 antes del POC'
	& $reExe linea $rdir '2026-07-22' $facts
	if (Test-Path (Join-Path $rdir 'linea_2026-07-22.txt')) { Copy-Item (Join-Path $rdir 'linea_2026-07-22.txt') (Join-Path $evid 'contexto_linea_2026-07-22.txt') -Force }
	$big = Get-ChildItem $evid -Filter '*_trades.csv' | Sort-Object Length -Descending | Select-Object -First 1
	if ($big -and $big.Length -gt 100MB) { & $reExe ticks $big.FullName $rdir }
}

'comparar' {
	# Referencias en tiempo real: VIVO (RT_LIVE) y MARKET REPLAY (RT_PLAYBACK). Histórico = última captura con operaciones históricas.
	$caps = Get-Captures
	$hist = @($caps | Where-Object { (Get-EventLine $_ 'START') -match 'write_hist=True' -and (Get-HistTrades $_) -gt 0 } | Sort-Object Name)
	$replay = @($caps | Where-Object { Test-Playback $_ })
	$live = @($caps | Where-Object { -not (Test-Playback $_) })   # cada minuto se toma de una sola captura (sin duplicar)
	$tool = Join-Path $root 'tools\compare_hist_live.py'
	$liveArgs = @(); foreach ($l in $live) { $liveArgs += @('--ref', $l.FullName) }
	if ($hist.Count -gt 0 -and $live.Count -gt 0) {
		$h = $hist[-1]
		$refs = @(); foreach ($l in $live) { if ($l.FullName -ne $h.FullName) { $refs += @('--ref', $l.FullName) } }
		$rep = Join-Path $evid 'comparacion_hist_vivo.txt'
		Write-Output '=== Histórico (Tick Replay) vs VIVO'
		& python -I -X utf8 $tool --test $h.FullName @refs --report $rep
		Write-Output "Informe: $rep"
	} elseif ($hist.Count -eq 0) {
		Write-Output 'No hay captura con operaciones históricas registradas (Tick Replay + "Registrar operaciones históricas" = sí). Ver README.'
	}
	foreach ($r in $replay) {
		$stamp = ($r.Name -split '_')[0]
		if ($live.Count -gt 0) {
			$rep = Join-Path $evid "comparacion_replay_vivo_$stamp.txt"
			Write-Output ''; Write-Output "=== Market Replay $stamp vs VIVO (¿el Replay reproduce el vivo?)"
			& python -I -X utf8 $tool --test $r.FullName @liveArgs --report $rep
		}
		if ($hist.Count -gt 0) {
			$rep = Join-Path $evid "comparacion_hist_replay_$stamp.txt"
			Write-Output ''; Write-Output "=== Histórico (Tick Replay) vs Market Replay $stamp (vale solo si el Replay quedó validado contra el vivo)"
			& python -I -X utf8 $tool --test $hist[-1].FullName --ref $r.FullName --report $rep
		}
	}
	if ($replay.Count -eq 0) { Write-Output ''; Write-Output 'Sin capturas de Market Replay todavía (ver README: Market Replay).' }
}

'bigtrades' {
	# BIG-v0.1 (README y src\BigTradesCore.cs): Big Trade = UN evento Last con volumen >= umbral.
	# BIG-v0.2: órdenes agrupadas = eventos seguidos del mismo lado, cada uno a no más de la pausa del anterior, sumados (tools\rafagas.py).
	Initialize-Tools
	$tool = Join-Path $root 'tools\bigtrades.py'
	$work = Join-Path $build 'bigtrades'
	New-Item -ItemType Directory -Force $work, $evid | Out-Null
	$h = Join-Path $evid 'historia_niveles.csv'
	$caps = @(Get-Captures | Where-Object { $_.Length -gt 2000 })      # con filas (las capturas de MNQHistoria solo traen el encabezado)
	if ($Buscar) {
		& python -I -X utf8 $tool --buscar $Buscar --capturas @($caps | ForEach-Object { $_.FullName })
		# La orden agrupada que empieza en esa hora, con sus eventos, desde los ticks del disco (hace falta la hora UTC completa, como la da la burbuja)
		$tdb = Join-Path $docsNt 'db' | Join-Path -ChildPath 'tick'
		if ((Test-Path $tdb) -and $Buscar -match '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}[.][0-9]+Z?$') {
			Write-Output ''
			& python -I -X utf8 (Join-Path $root 'tools' | Join-Path -ChildPath 'rafagas.py') --eventos $Buscar --db $tdb --pausa $Pausa
		}
		break
	}
	# 1) Una pasada por cada captura tick por tick (se repite solo si la captura o la herramienta cambiaron)
	foreach ($c in $caps) {
		$sum = Join-Path $work (($c.Name -replace '_trades\.csv$', '') + '_resumen.json')
		if (Test-Newer $sum @($c.FullName, $tool, (Join-Path $root 'tools\amt_levels.py'))) { continue }
		& python -I -X utf8 $tool --analizar $c.FullName --trabajo $work
	}
	# 2) Marcas por hora con cada umbral y confiabilidad del bid/ask asociado
	Write-Output ''
	& python -I -X utf8 $tool --informe --trabajo $work --dir $evid --historia $h
	# 3) El detector del indicador (C#, src\BigTradesCore.cs) con CADA fila de la captura tick por tick más grande, contra el filtro de Python
	$bigExe = Join-Path $build 'BigTradesCheck.exe'
	$bigSrc = @((Join-Path $root 'src\MnqAmtCore.cs'), (Join-Path $root 'src\BigTradesCore.cs'), (Join-Path $root 'tools\BigTradesCheck.cs'))
	if (-not (Test-Newer $bigExe $bigSrc)) {
		& $rc --ntbin $NtBin --out $bigExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
			--src $bigSrc[0] --src $bigSrc[1] --src $bigSrc[2] --focus $root | Out-Null
	}
	$big = $caps | Sort-Object Length -Descending | Select-Object -First 1
	$refCap = $null
	# Ticks individuales en el disco de NinjaTrader (db\tick\<contrato>\AAAAMMDDHH00.Last.ncd): solo lectura, sin pedirle nada a la plataforma
	$tickDb = Join-Path $docsNt 'db\tick'
	$ncd = Join-Path $root 'tools\ncd_ticks.py'
	$meses = @{ MAR = '03'; JUN = '06'; SEP = '09'; DEC = '12' }
	$instDb = $null
	$diskTrades = $null
	$raf = Join-Path $root 'tools\rafagas.py'
	if ($big -and $big.Length -gt 100MB) {
		$name = $big.Name -replace '_trades\.csv$', ''
		$refCap = $name
		$cs = Join-Path $work "${name}_marcas_cs_u$Umbral.csv"
		$py = Join-Path $work "${name}_marcas_py_u$Umbral.csv"
		Write-Output ''
		Write-Output "=== Detector del indicador (C#) contra Python, captura $name, umbral $Umbral"
		if (-not (Test-Newer $cs @($big.FullName, $bigExe))) { & $bigExe captura $big.FullName $Umbral $cs --borde 20000 }
		& python -I -X utf8 $tool --contrastar --marcas $cs --referencia $py --estricto --nombre-marcas 'C#' --nombre-referencia 'Python' `
			--report (Join-Path $evid "bigtrades_contraste_nucleo_u$Umbral.txt") --detalle (Join-Path $evid "bigtrades_contraste_nucleo_u$Umbral.csv")
		if (Test-Path $h) {
			Write-Output ''
			& python -I -X utf8 $tool --segundos --marcas $cs --historia $h --dir $evid --report (Join-Path $evid "bigtrades_segundos_u$Umbral.txt")
		}
		# 3b) El lector de los ticks del disco, contra CADA tick histórico de esa captura (se repite solo si algo cambió)
		if ($name -match '_([A-Z0-9]+)_([A-Z]{3})(\d\d)_' -and $meses.ContainsKey($Matches[2])) { $instDb = Join-Path $tickDb ("{0} {1}-{2}" -f $Matches[1], $meses[$Matches[2]], $Matches[3]) }
		if ($instDb -and (Test-Path $instDb)) {
			$repDisk = Join-Path $evid 'bigtrades_disco_validacion.txt'
			Write-Output ''
			if (Test-Newer $repDisk @($big.FullName, $ncd)) { Write-Output "=== Lector de ticks del disco contra la captura: sin cambios ($((Select-String -Path $repDisk -Pattern '^Resultado:' | Select-Object -Last 1).Line))" }
			else { Write-Output '=== Lector de ticks del disco de NinjaTrader contra la captura (unos minutos)'; & python -I -X utf8 $ncd --validar $big.FullName --db $instDb --report $repDisk }
			# 3c) La sesión pedida, desde el disco: los mismos archivos de los que NinjaTrader arma la serie de 1 tick de la gráfica
			$diskTrades = Join-Path $work ("DISCO_{0}_trades.csv" -f $Sesion)
			$diskMarks = Join-Path $work ("DISCO_{0}_marcas_cs_u{1}.csv" -f $Sesion, $Umbral)
			Write-Output ''
			Write-Output "=== Sesión $Sesion desde los ticks del disco: detector del indicador contra la captura, umbral $Umbral"
			if (-not (Test-Newer $diskTrades @($ncd))) { & python -I -X utf8 $ncd --exportar --db $instDb --fecha $Sesion --salida $diskTrades }
			if (-not (Test-Newer $diskMarks @($diskTrades, $bigExe))) { & $bigExe captura $diskTrades $Umbral $diskMarks | Select-Object -First 1 }
			& python -I -X utf8 $tool --contrastar --marcas $diskMarks --referencia $py --fecha $Sesion --nombre-marcas 'disco' --nombre-referencia 'captura' `
				--report (Join-Path $evid "bigtrades_contraste_disco_${Sesion}_u$Umbral.txt") --detalle (Join-Path $evid "bigtrades_contraste_disco_${Sesion}_u$Umbral.csv")
		}
	} else { Write-Output 'No hay una captura tick por tick grande (Tick Replay con "Registrar CADA operación histórica") para contrastar el detector.' }
	# 4) Lo que marcó MNQBigTrades dentro de NinjaTrader (bigtrades_grafica_<instrumento>_u<umbral>.csv) contra la captura
	$logs = @(Get-ChildItem $evid -Filter 'bigtrades_grafica_*.csv' -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '_u(\d+)\.csv$' })
	Write-Output ''
	if ($logs.Count -eq 0) {
		Write-Output 'Registro de la gráfica: todavía no hay ningún bigtrades_grafica_*.csv en evidencia\ (falta cargar MNQBigTrades en una gráfica de NinjaTrader; si mnq.ps1 estado dice "FALTA compilar", antes F5 en el NinjaScript Editor).'
	}
	foreach ($g in $logs) {
		$null = $g.Name -match '_u(\d+)\.csv$'
		$u = $Matches[1]
		$estado = $g.FullName -replace '\.csv$', '_estado.txt'
		Write-Output "=== Registro de la gráfica $($g.Name) contra la captura tick por tick"
		if (-not $refCap) { Write-Output '   sin captura tick por tick de referencia'; continue }
		$py = Join-Path $work "${refCap}_marcas_py_u$u.csv"
		if (-not (Test-Path $py)) { Write-Output "   la referencia solo está calculada para los umbrales 5, 10, 20 y 50 (el registro usa $u)"; continue }
		$st = @(if (Test-Path $estado) { '--estado'; $estado })
		$outBase = Join-Path $evid ($g.BaseName -replace '^bigtrades_grafica_', 'bigtrades_contraste_grafica_')
		& python -I -X utf8 $tool --contrastar --marcas $g.FullName --referencia $py @st --resumen (Join-Path $work "${refCap}_resumen.json") --tolerancia-ms 50 `
			--nombre-marcas 'gráfica' --nombre-referencia 'captura' --report ($outBase + '.txt') --detalle ($outBase + '.csv')
		Write-Output ''
		Write-Output "=== La misma gráfica, solo la RTH de la sesión $Sesion"
		& python -I -X utf8 $tool --contrastar --marcas $g.FullName --referencia $py @st --resumen (Join-Path $work "${refCap}_resumen.json") --tolerancia-ms 50 `
			--fecha $Sesion --solo-rth --nombre-marcas 'gráfica' --nombre-referencia 'captura' --report ($outBase + "_$Sesion.txt") --detalle ($outBase + "_$Sesion.csv")
		Write-Output ''
	}
	# 5) Primer estudio AMT: el evento del primer toque del VAL de ayer, ¿fue un Big Trade? (umbral fijo, el mismo en los dos grupos)
	if (Test-Path $h) {
		Write-Output ''
		$dbArg = @(if (Test-Path $tickDb) { '--db'; $tickDb })
		& python -I -X utf8 $tool --estudio --historia $h --dir $evid --trabajo $work --umbral $Umbral @dbArg
	}
	# 6) Órdenes agrupadas (BIG-v0.2): frecuencias, detector del indicador contra Python, vivo contra histórico y registro de la gráfica
	Write-Output ''
	Write-Output "=== ÓRDENES AGRUPADAS (BIG-v0.2): umbral $UmbralOrden, pausa $Pausa ms"
	if ((Test-Path $h) -and (Test-Path $tickDb)) {
		# 6a) Marcas por hora con cada umbral y sensibilidad a la pausa, desde los ticks del disco (se repite solo si algo cambió)
		$repTab = Join-Path $evid 'bigtrades_rafagas.txt'
		if (Test-Newer $repTab @($raf, $ncd, $h, $tool)) { Get-Content $repTab -Encoding UTF8 }
		else { & python -I -X utf8 $raf --tabla --db $tickDb --historia $h --dir $evid --fechas 10 }
	} else { Write-Output 'Sin historia_niveles.csv o sin ticks en el disco de NinjaTrader: no se arma la tabla de frecuencias.' }
	if ($diskTrades -and (Test-Path $diskTrades)) {
		# 6b) El detector del indicador (C#) contra Python con CADA tick de la sesión pedida
		$gcs = Join-Path $work ("DISCO_{0}_grupos_cs_u{1}_p{2}.csv" -f $Sesion, $UmbralOrden, $Pausa)
		$gpy = Join-Path $work ("DISCO_{0}_grupos_py_u{1}_p{2}.csv" -f $Sesion, $UmbralOrden, $Pausa)
		Write-Output ''
		Write-Output "=== Sesión $Sesion desde los ticks del disco: detector del indicador (C#) contra Python, órdenes agrupadas"
		if (-not (Test-Newer $gcs @($diskTrades, $bigExe))) { & $bigExe captura $diskTrades $UmbralOrden $gcs --pausa $Pausa --borde 20000 | Select-Object -First 1 }
		if (-not (Test-Newer $gpy @($diskTrades, $raf, $tool))) { & python -I -X utf8 $raf --captura $diskTrades --umbral $UmbralOrden --pausa $Pausa --salida $gpy }
		& python -I -X utf8 $raf --cruzar $gcs $gpy --report (Join-Path $evid "bigtrades_rafagas_nucleo_${Sesion}_u${UmbralOrden}_p$Pausa.txt")
	}
	if ($big -and $instDb -and (Test-Path $instDb)) {
		# 6c) Los mismos eventos con sello de hora en vivo (captura) y con sello histórico (disco): ¿dan las mismas marcas?
		$repLive = Join-Path $evid 'bigtrades_rafagas_vivo_historico.txt'
		Write-Output ''
		if (Test-Newer $repLive @($big.FullName, $raf, $ncd)) { Get-Content $repLive -Encoding UTF8 }
		else { & python -I -X utf8 $raf --vivo-historico $big.FullName --db $instDb --report $repLive }
	}
	# 6d) Lo que marcó MNQBigTrades con órdenes agrupadas (bigtrades_grafica_<instrumento>_g<umbral>_p<pausa>.csv) contra los ticks del disco
	$glogs = @(Get-ChildItem $evid -Filter 'bigtrades_grafica_*.csv' -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '_g(\d+)_p(\d+)\.csv$' })
	Write-Output ''
	if ($glogs.Count -eq 0) {
		Write-Output 'Registro de órdenes agrupadas de la gráfica: todavía no hay ningún bigtrades_grafica_*_g<umbral>_p<pausa>.csv en evidencia\ (falta instalar la 0.2.0 y cargar MNQBigTrades en una gráfica).'
	}
	foreach ($g in $glogs) {
		$estado = $g.FullName -replace '\.csv$', '_estado.txt'
		Write-Output "=== Registro de la gráfica $($g.Name) contra los ticks del disco"
		if (-not (Test-Path $estado)) { Write-Output '   falta su _estado.txt'; continue }
		$outBase = Join-Path $evid ($g.BaseName -replace '^bigtrades_grafica_', 'bigtrades_contraste_grafica_')
		& python -I -X utf8 $raf --grafica $g.FullName --estado $estado --db $tickDb --report ($outBase + '.txt') --detalle ($outBase + '.csv')
		Write-Output ''
	}
	# 6e) Libro de órdenes que la gráfica registró en vivo (bigtrades_libro_<instrumento>_<fecha>.csv): niveles, tamaños y órdenes grandes en espera
	$books = @(Get-ChildItem $evid -Filter 'bigtrades_libro_*.csv' -ErrorAction SilentlyContinue | Sort-Object Name)
	if ($books.Count -gt 0) {
		Write-Output ''
		& python -I -X utf8 (Join-Path $root 'tools\libro.py') --informe @($books | ForEach-Object { $_.FullName }) --report (Join-Path $evid 'bigtrades_libro.txt')
	}
	Write-Output ''
	Write-Output 'Archivos: evidencia\bigtrades_umbrales.txt/.csv, bigtrades_bidask.txt, bigtrades_contraste_nucleo_u*.txt/.csv, bigtrades_segundos_u*.txt,'
	Write-Output '          bigtrades_disco_validacion.txt, bigtrades_contraste_disco_<sesión>_u*.txt/.csv, bigtrades_contraste_grafica_*.txt/.csv, bigtrades_estudio_val.txt/.csv,'
	Write-Output '          bigtrades_rafagas.txt/.csv, bigtrades_rafagas_nucleo_<sesión>_u*_p*.txt, bigtrades_rafagas_vivo_historico.txt, bigtrades_libro.txt'
}

'footprint' {
	# FP-v0.1 (README y src\FootprintCore.cs): ventas x compras por precio en cada vela, desde los ticks individuales.
	Initialize-Tools
	$tool = Join-Path $root 'tools\footprint.py'
	$work = Join-Path $build 'footprint'
	New-Item -ItemType Directory -Force $work, $evid | Out-Null
	$tickDb = Join-Path $docsNt 'db\tick'
	if ($Buscar) {
		& python -I -X utf8 $tool --vela $Buscar --minutos $Minutos --db $tickDb
		break
	}
	$fpExe = Join-Path $build 'FootprintCheck.exe'
	$fpSrc = @((Join-Path $root 'src\MnqAmtCore.cs'), (Join-Path $root 'src\BigTradesCore.cs'), (Join-Path $root 'src\FootprintCore.cs'), (Join-Path $root 'tools\FootprintCheck.cs'))
	if (-not (Test-Newer $fpExe $fpSrc)) {
		& $rc --ntbin $NtBin --out $fpExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
			--src $fpSrc[0] --src $fpSrc[1] --src $fpSrc[2] --src $fpSrc[3] --focus $root | Out-Null
	}
	# 1) El núcleo del indicador (C#) contra Python con CADA tick de la sesión pedida (los ticks del disco que exporta mnq.ps1 bigtrades)
	$diskTrades = Join-Path $build ("bigtrades\DISCO_{0}_trades.csv" -f $Sesion)
	if (Test-Path $diskTrades) {
		$cs = Join-Path $work ("DISCO_{0}_huellas_cs_m{1}.csv" -f $Sesion, $Minutos)
		$py = Join-Path $work ("DISCO_{0}_huellas_py_m{1}.csv" -f $Sesion, $Minutos)
		Write-Output "=== Sesión $Sesion desde los ticks del disco, velas de $Minutos min: núcleo del indicador (C#) contra Python"
		if (-not (Test-Newer $cs @($diskTrades, $fpExe))) { & $fpExe captura $diskTrades $Minutos $cs --borde 20000 }
		if (-not (Test-Newer $py @($diskTrades, $tool, (Join-Path $root 'tools\bigtrades.py'), (Join-Path $root 'tools\rafagas.py')))) { & python -I -X utf8 $tool --captura $diskTrades --minutos $Minutos --salida $py }
		& python -I -X utf8 $tool --cruzar $cs $py --report (Join-Path $evid "footprint_nucleo_${Sesion}_m$Minutos.txt")
		# 1b) Zonas de volumen grande (ZV-v0.1) con los mismos ticks: el armador del indicador (C#) contra Python
		$zcs = Join-Path $work ("DISCO_{0}_zonas_cs_m1_f4_u{1}_d0.csv" -f $Sesion, $UmbralZona)
		$zpy = Join-Path $work ("DISCO_{0}_zonas_py_m1_f4_u{1}_d0.csv" -f $Sesion, $UmbralZona)
		Write-Output ''
		Write-Output "=== Sesión $Sesion desde los ticks del disco: zonas de volumen grande (filas de 1 punto con $UmbralZona contratos o más en un minuto), C# contra Python"
		# Con --destacadas cada uno escribe además qué zonas quedan a la vista (ZS-v0.1, los valores del indicador: 5 por sesión, 15 min) al cerrar cada minuto.
		if (-not (Test-Newer $zcs @($diskTrades, $fpExe))) { & $fpExe zonas $diskTrades 1 4 $UmbralZona 0 $zcs --borde 20000 --destacadas 5 --minutos-probada 15 }
		if (-not (Test-Newer $zpy @($diskTrades, $tool, (Join-Path $root 'tools\bigtrades.py'), (Join-Path $root 'tools\rafagas.py')))) { & python -I -X utf8 $tool --zonas-captura $diskTrades --minutos 1 --fila 4 --umbral-zona $UmbralZona --delta 0 --salida $zpy --destacadas 5 --minutos-probada 15 }
		& python -I -X utf8 $tool --cruzar-zonas $zcs $zpy --report (Join-Path $evid "footprint_nucleo_zonas_${Sesion}_u$UmbralZona.txt")
	} else { Write-Output "Falta $diskTrades (lo exporta 'mnq.ps1 bigtrades -Sesion $Sesion' desde los ticks del disco): se omite el cruce del núcleo." }
	# 2) Lo que escribió MNQFootprint dentro de NinjaTrader (footprint_grafica_<instrumento>_<velas>.csv) contra los ticks del disco
	$logs = @(Get-ChildItem $evid -Filter 'footprint_grafica_*.csv' -ErrorAction SilentlyContinue)
	Write-Output ''
	if ($logs.Count -eq 0) {
		Write-Output 'Registro de la gráfica: todavía no hay ningún footprint_grafica_*.csv en evidencia\ (falta agregar MNQFootprint a una gráfica de NinjaTrader).'
	}
	foreach ($g in $logs) {
		$estado = $g.FullName -replace '\.csv$', '_estado.txt'
		Write-Output "=== Registro de la gráfica $($g.Name) contra los ticks del disco"
		if (-not (Test-Path $estado)) { Write-Output '   falta su _estado.txt'; continue }
		$outBase = Join-Path $evid ($g.BaseName -replace '^footprint_grafica_', 'footprint_contraste_grafica_')
		& python -I -X utf8 $tool --grafica $g.FullName --estado $estado --db $tickDb --report ($outBase + '.txt') --detalle ($outBase + '.csv')
		Write-Output ''
	}
	# 3) Zonas que escribió MNQFootprint (footprint_zonas_<instrumento>_m<minutos>_f<ticks>_u<contratos>.csv) contra los ticks del disco
	$zlogs = @(Get-ChildItem $evid -Filter 'footprint_zonas_*.csv' -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '_m\d+_f\d+_u\d+(_d\d+)?\.csv$' })
	if ($zlogs.Count -eq 0) {
		Write-Output 'Registro de zonas de la gráfica: todavía no hay ningún footprint_zonas_<instrumento>_m*_f*_u*.csv en evidencia\ (falta recargar la gráfica con MNQFootprint 0.2.0 o posterior).'
		Write-Output ''
	}
	foreach ($g in $zlogs) {
		$estado = $g.FullName -replace '\.csv$', '_estado.txt'
		Write-Output "=== Zonas de la gráfica $($g.Name) contra los ticks del disco"
		if (-not (Test-Path $estado)) { Write-Output '   falta su _estado.txt'; continue }
		$outBase = Join-Path $evid ($g.BaseName -replace '^footprint_zonas_', 'footprint_contraste_zonas_')
		& python -I -X utf8 $tool --zonas-grafica $g.FullName --estado $estado --db $tickDb --report ($outBase + '.txt') --detalle ($outBase + '.csv')
		Write-Output ''
	}
	# 4) Cuántas zonas hay con cada umbral y cuánto viven, desde los ticks del disco (se repite solo si algo cambió; tarda unos minutos)
	$h = Join-Path $evid 'historia_niveles.csv'
	if ((Test-Path $h) -and (Test-Path $tickDb)) {
		$repZ = Join-Path $evid 'footprint_zonas.txt'
		if (Test-Newer $repZ @($tool, (Join-Path $root 'tools\ncd_ticks.py'), (Join-Path $root 'tools\rafagas.py'), $h)) { Get-Content $repZ -Encoding UTF8 }
		else { & python -I -X utf8 $tool --zonas-tabla --db $tickDb --historia $h --dir $evid --fechas 15 }
	} else { Write-Output 'Sin historia_niveles.csv o sin ticks en el disco de NinjaTrader: no se arma la tabla de zonas.' }
	Write-Output ''
	Write-Output 'Archivos: evidencia\footprint_nucleo_<sesión>_m<N>.txt, footprint_contraste_grafica_*.txt/.csv, footprint_nucleo_zonas_<sesión>_u<N>.txt,'
	Write-Output '          footprint_contraste_zonas_*.txt/.csv, footprint_zonas.txt/.csv'
}

'delta' {
	# DELTA-v0.1 (README y src\DeltaCore.cs): delta y delta acumulado desde los ticks individuales (indicador MNQDelta).
	Initialize-Tools
	$tool = Join-Path $root 'tools\delta.py'
	$work = Join-Path $build 'delta'
	New-Item -ItemType Directory -Force $work, $evid | Out-Null
	$tickDb = Join-Path $docsNt 'db\tick'
	$dtExe = Join-Path $build 'DeltaCheck.exe'
	$dtSrc = @((Join-Path $root 'src\MnqAmtCore.cs'), (Join-Path $root 'src\BigTradesCore.cs'), (Join-Path $root 'src\DeltaCore.cs'), (Join-Path $root 'tools\DeltaCheck.cs'))
	if (-not (Test-Newer $dtExe $dtSrc)) {
		& $rc --ntbin $NtBin --out $dtExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
			--src $dtSrc[0] --src $dtSrc[1] --src $dtSrc[2] --src $dtSrc[3] --focus $root | Out-Null
	}
	# 1) El núcleo del indicador (C#) contra Python con CADA tick de la sesión pedida (los ticks del disco que exporta mnq.ps1 bigtrades), en los dos modos de reinicio
	$diskTrades = Join-Path $build ("bigtrades\DISCO_{0}_trades.csv" -f $Sesion)
	if (Test-Path $diskTrades) {
		foreach ($mode in 0, 1) {
			$cs = Join-Path $work ("DISCO_{0}_delta_cs_m{1}_modo{2}.csv" -f $Sesion, $Minutos, $mode)
			$py = Join-Path $work ("DISCO_{0}_delta_py_m{1}_modo{2}.csv" -f $Sesion, $Minutos, $mode)
			Write-Output "=== Sesión $Sesion desde los ticks del disco, velas de $Minutos min, modo de reinicio $mode ($(@('AperturaYGlobex', 'SoloGlobex')[$mode])): núcleo del indicador (C#) contra Python"
			if (-not (Test-Newer $cs @($diskTrades, $dtExe))) { & $dtExe captura $diskTrades $Minutos $cs --modo $mode --borde 20000 }
			if (-not (Test-Newer $py @($diskTrades, $tool, (Join-Path $root 'tools\bigtrades.py'), (Join-Path $root 'tools\rafagas.py')))) { & python -I -X utf8 $tool --captura $diskTrades --minutos $Minutos --modo $mode --salida $py }
			& python -I -X utf8 $tool --cruzar $cs $py --report (Join-Path $evid "delta_nucleo_${Sesion}_m${Minutos}_modo$mode.txt")
		}
	} else { Write-Output "Falta $diskTrades (lo exporta 'mnq.ps1 bigtrades -Sesion $Sesion' desde los ticks del disco): se omite el cruce del núcleo." }
	# 2) Lo que escribió MNQDelta dentro de NinjaTrader (delta_grafica_<instrumento>_<velas>.csv) contra los ticks del disco
	$logs = @(Get-ChildItem $evid -Filter 'delta_grafica_*.csv' -ErrorAction SilentlyContinue)
	if ($logs.Count -eq 0) {
		Write-Output 'Registro de la gráfica: todavía no hay ningún delta_grafica_*.csv en evidencia\ (falta agregar MNQDelta a una gráfica de NinjaTrader).'
	}
	foreach ($g in $logs) {
		$estado = $g.FullName -replace '\.csv$', '_estado.txt'
		Write-Output "=== Registro de la gráfica $($g.Name) contra los ticks del disco"
		if (-not (Test-Path $estado)) { Write-Output '   falta su _estado.txt'; continue }
		$outBase = Join-Path $evid ($g.BaseName -replace '^delta_grafica_', 'delta_contraste_grafica_')
		& python -I -X utf8 $tool --grafica $g.FullName --estado $estado --db $tickDb --report ($outBase + '.txt') --detalle ($outBase + '.csv')
		Write-Output ''
	}
	Write-Output ''
	Write-Output 'Archivos: evidencia\delta_nucleo_<sesión>_m<N>_modo<0|1>.txt, delta_contraste_grafica_*.txt/.csv'
}

'absorcion' {
	# ABS-v1 (README y src\AbsorcionCore.cs): la absorción en un nivel que marca el indicador MNQAbsorcion. Es la señal «A en un nivel» de la
	# ficha FLUJO-v1, que NO SE CONFIRMÓ en datos nuevos: el indicador solo la muestra. Acá se contrasta lo que marcó la gráfica con los ticks del disco.
	$tool = Join-Path $root 'tools\absorcion.py'
	New-Item -ItemType Directory -Force $evid | Out-Null
	$tickDb = Join-Path $docsNt 'db\tick'
	$logs = @(Get-ChildItem $evid -Filter 'absorcion_grafica_*.csv' -ErrorAction SilentlyContinue)
	if ($logs.Count -eq 0) {
		Write-Output 'Registro de la gráfica: todavía no hay ningún absorcion_grafica_*.csv en evidencia\ (falta agregar MNQAbsorcion a una gráfica de NinjaTrader).'
	}
	foreach ($g in $logs) {
		$estado = $g.FullName -replace '\.csv$', '_estado.txt'
		Write-Output "=== Registro de la gráfica $($g.Name) contra los ticks del disco"
		if (-not (Test-Path $estado)) { Write-Output '   falta su _estado.txt'; continue }
		$outBase = Join-Path $evid ($g.BaseName -replace '^absorcion_grafica_', 'absorcion_contraste_grafica_')
		& python -I -X utf8 $tool --grafica $g.FullName --estado $estado --db $tickDb --report ($outBase + '.txt')
		Write-Output ''
	}
	Write-Output 'Archivos: evidencia\absorcion_contraste_grafica_*.txt'
}

'divergencia' {
	# Ficha DIV-v1 fijada de antemano (README y tools\divergencia.py): divergencia entre el precio y el delta acumulado. Lee los ticks del disco
	# de NinjaTrader (solo lectura) y los segundos de las capturas; reanudable (caché por día en evidencia\divergencia_cache).
	$h = Join-Path $evid 'historia_niveles.csv'
	$db = Join-Path $docsNt 'db\tick'
	if (-not (Test-Path $h)) { Write-Output 'Falta evidencia\historia_niveles.csv: ejecutar primero mnq.ps1 historia'; break }
	if (-not (Test-Path $db)) { Write-Output "No está la carpeta de ticks de NinjaTrader: $db"; break }
	& python -I -X utf8 (Join-Path $root 'tools\divergencia.py') --historia $h --dir $evid --salida $evid --db $db --procesos 2
	if ($LASTEXITCODE -ne 0) { exit 1 }
	# Recálculo aparte (no importa divergencia.py) de una muestra con semilla fija contra divergencia_eventos.csv; con --todos recorre los 221 días (unos 20 minutos).
	& python -I -X utf8 (Join-Path $root 'tools\divergencia_recalculo.py') --historia $h --eventos (Join-Path $evid 'divergencia_eventos.csv') --dir $evid --db $db --salida (Join-Path $evid 'divergencia_recalculo.txt')
	if ($LASTEXITCODE -ne 0) { exit 1 }
}

'panel' {
	# Panel de seguimiento (panel\): backend FastAPI + frontend web. Solo escucha en 127.0.0.1, solo lee evidencia\ y los cierres de la guardia,
	# y solo escribe panel\datos\cuentas.json (las cuentas y cierres que cargue el usuario). No envía ni cambia órdenes ni habla con NinjaTrader.
	$srv = Join-Path $root 'panel\servidor.py'
	if (-not (Test-Path $srv)) { throw "Falta $srv" }
	Write-Output "Panel de seguimiento: http://127.0.0.1:$Puerto/   (Ctrl+C para cerrar)"
	& python -X utf8 $srv --puerto $Puerto --abrir
	if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

'atm' {
	# Escribe (o actualiza) solo plantillas "Only50K x<N>" (50K) y "Only25K x<N>" (25K) y revisa TODAS las de la carpeta; las ajenas no se tocan.
	# Si quedaron las de 50K con el nombre anterior ("MNQAMT Lucid x<N>"), las pasa a backups\ (no las borra).
	Initialize-Tools
	New-Item -ItemType Directory -Force $evid | Out-Null
	$rep = Join-Path $evid 'atm_lucid.txt'
	$bk = New-BackupDir 'atm'
	& $atmTool @(Get-AtmArgs) --dir $atmDir --escribir --respaldo $bk --report $rep
	$ok = $LASTEXITCODE -eq 0
	if ($ok) {
		$old = @(Get-OwnAtm -LegacyOnly)
		if ($old.Count -gt 0) {
			$d = Join-Path $bk 'templates\AtmStrategy'
			New-Item -ItemType Directory -Force $d | Out-Null
			$moved = @()
			foreach ($t in $old) { Move-Item $t.FullName (Join-Path $d $t.Name); $moved += $t.BaseName }
			$msg = "Nombre anterior retirado de NinjaTrader (respaldo en $d): " + ($moved -join ', ')
			Write-Output $msg
			Add-Content -Path $rep -Value $msg -Encoding UTF8
		}
	}
	Write-Output ''
	Write-Output "Informe: $rep"
	if ($ok) {
		Write-Output 'En NinjaTrader: Chart Trader > ATM Strategy > "Only50K xN" (cuentas 50K) u "Only25K xN" (cuenta 25K) > Custom/Edit para ver'
		Write-Output 'stop y objetivo (desde el 21/12 sin Auto trail: stop fijo). Si no aparecen en la lista o siguen con trailing, reiniciar NinjaTrader.'
		Write-Output 'Usarlas SOLO en MNQ. Una operación que ya estaba abierta sigue con lo que tenía.'
	}
	if (-not $ok) { exit 1 }
}

'probar' {
	$log = Join-Path $evid 'check-output.txt'
	New-Item -ItemType Directory -Force $build, $evid | Out-Null
	$env:PYTHONIOENCODING = 'utf-8'
	$failed = $false
	function Write-Log([string]$text) { Write-Output $text; Add-Content -Path $log -Value $text -Encoding utf8 }
	Set-Content -Path $log -Encoding utf8 -Value ("mnq.ps1 probar " + (Get-Date).ToString('yyyy-MM-dd HH:mm:ss zzz'))
	Write-Log ("NinjaTrader bin: $NtBin (NinjaTrader.exe " + (Get-Item (Join-Path $NtBin 'NinjaTrader.exe')).VersionInfo.FileVersion + ")")

	# Herramientas: RoslynCheck (C# 5 con csc de .NET Framework + Roslyn de NinjaTrader) y MnqOffline (núcleo + Offline.cs)
	Initialize-Tools | ForEach-Object { Write-Log "$_" }

	Write-Log '--- [1] Control estático: APIs de órdenes en src\ (el guardián Lucid solo puede LEER la cuenta)'
	# Órdenes y acciones sobre cuentas/posiciones de NinjaTrader 8.1.9.1 (métodos públicos de Account, Position y Order que modifican algo).
	# Enter/Exit con sufijo (EnterLongLimit, ExitShortStopMarket...) incluidos: con \b solo, "EnterLong" no detectaba "EnterLongLimit" (03/12).
	$pattern = '\b(Enter(Long|Short)\w*|Exit(Long|Short)\w*|SubmitOrder\w*|CreateOrder|CancelOrder|ChangeOrder|CancelAllOrders|CancelOrdersByOcoID|Flatten\w*|CloseStrategy|' +
		'SetStopLoss|SetProfitTarget|SetTrailStop|AtmStrategy\w+|ResetSimulationAccount|QueueChange|ChangeQuantity)\b|' +
		'\.(Submit|Cancel|Change|Close|Reverse|BreakEven|Restore|Roll|Rewind|Init|DbAdd|DbUpdate|DbRemove\w*)\s*\('
	$hits = @(Get-ChildItem (Join-Path $root 'src') -Filter *.cs | Select-String -Pattern $pattern)
	# Acceso a cuentas: prohibido salvo en MNQLucidGuard.cs, y ahí solo la colección Account.All (el resto se lee del objeto encontrado).
	$hits += @(Get-ChildItem (Join-Path $root 'src') -Filter *.cs | Where-Object { $_.Name -ne 'MNQLucidGuard.cs' } | Select-String -Pattern '\bAccount\b\s*\.')
	$hits += @(Select-String -Path (Join-Path $root 'src\MNQLucidGuard.cs') -Pattern '\bAccount\b\s*\.(?!All\b)')
	if ($hits.Count -gt 0) { $hits | ForEach-Object { Write-Log ("  " + $_.ToString()) }; Write-Log 'RESULTADO: FALLA (hay referencias a órdenes o cuentas)'; $failed = $true }
	else { Write-Log 'RESULTADO: OK (sin llamadas de órdenes en src\; cuentas solo en lectura desde MNQLucidGuard)' }

	Write-Log '--- [1b] Control estático del bot (bot\): modo de fábrica Observar (sin órdenes), órdenes solo en la región ÓRDENES de MNQBotH2.cs, cada método empieza con CanTrade, de la cuenta solo se lee (Account.Name y Account.Get) salvo cancelar su propia entrada pendiente al apagarse (0.8.1), candado por cuenta (AccountLock = BotAccounts.Lock) y cuenta real vacía de fábrica'
	$botSrc = Join-Path $root 'bot\MNQBotH2.cs'
	$botProblems = @(Test-BotStatic $botSrc $pattern)
	foreach ($other in @(Get-ChildItem (Join-Path $root 'bot') -Filter *.cs | Where-Object { $_.Name -ne 'MNQBotH2.cs' -and $_.Name -ne 'MNQCopiador.cs' })) {
		$botProblems += @(Select-String -Path $other.FullName -Pattern $pattern | ForEach-Object { "órdenes en otro archivo de bot\: $_" })
	}
	if (-not ([IO.File]::ReadAllText((Join-Path $root 'src\BotCore.cs'), [Text.Encoding]::UTF8)).Contains('Allowed = { "Sim101", "Playback101" };')) {
		$botProblems += 'src\BotCore.cs: la lista de cuentas permitidas no es exactamente { "Sim101", "Playback101" }'
	}
	if ($botProblems.Count -gt 0) { $botProblems | ForEach-Object { Write-Log "  $_" }; Write-Log 'RESULTADO: FALLA'; $failed = $true }
	else { Write-Log 'RESULTADO: OK (de fábrica Observar sin órdenes; órdenes solo en la región ÓRDENES, todas detrás de CanTrade; OrdenesSoloSim solo Sim101 y Playback101; una cuenta real solo con la autorización, el alias y el límite que carga el usuario)' }
	# Controles negativos: una orden fuera de la región y un método sin CanTrade tienen que aparecer como problemas.
	$negBot = Join-Path $build 'bot_estatico_neg'
	New-Item -ItemType Directory -Force $negBot | Out-Null
	$botText = [IO.File]::ReadAllText($botSrc, [Text.Encoding]::UTF8)
	$negA = Join-Path $negBot 'fuera_de_region.cs'
	[IO.File]::WriteAllText($negA, $botText.Replace('private void DrawInfo()', "private void Nada() { ExitLong(); }`r`n`t`tprivate void DrawInfo()"), (New-Object Text.UTF8Encoding($false)))
	$negB = Join-Path $negBot 'sin_cantrade.cs'
	[IO.File]::WriteAllText($negB, ($botText -replace '\s*if \(!CanTrade\("salida"\)\) return;', ''), (New-Object Text.UTF8Encoding($false)))
	$negC = Join-Path $negBot 'modo_ordenes.cs'
	[IO.File]::WriteAllText($negC, $botText.Replace('RunMode = BotMode.Observar;', 'RunMode = BotMode.OrdenesSoloSim;'), (New-Object Text.UTF8Encoding($false)))
	# Bot 0.6.0: una cuenta autorizada desde el código, el candado de la cuenta salteado, una entrada sin la protección de saldo
	# y una orden enviada a través de la cuenta tienen que aparecer como problemas.
	$negD = Join-Path $negBot 'cuenta_autorizada_en_codigo.cs'
	[IO.File]::WriteAllText($negD, $botText.Replace('AccountKey = string.Empty;', 'AccountKey = "0042";'), (New-Object Text.UTF8Encoding($false)))
	$negE = Join-Path $negBot 'sin_candado_de_cuenta.cs'
	[IO.File]::WriteAllText($negE, $botText.Replace('string why = AccountLock();', 'string why = null;'), (New-Object Text.UTF8Encoding($false)))
	$negF = Join-Path $negBot 'entrada_sin_proteccion.cs'
	[IO.File]::WriteAllText($negF, ($botText -replace '(?m)^\s*else if \(\(entryWhy = EntryBlock\(\)\) != null\)[^\r\n]*\r?\n', ''), (New-Object Text.UTF8Encoding($false)))
	$negG = Join-Path $negBot 'orden_por_la_cuenta.cs'
	[IO.File]::WriteAllText($negG, $botText.Replace('private void DrawInfo()', "private void Nada() { Account.Flatten(null); }`r`n`t`tprivate void DrawInfo()"), (New-Object Text.UTF8Encoding($false)))
	# Bot 0.7.0: un stop de los métodos Set (dentro de la región, para que solo lo vea la regla nueva) y una salida por hora sin
	# ExitQty tienen que aparecer como problemas.
	$negH = Join-Path $negBot 'stop_set_pisa_el_manual.cs'
	[IO.File]::WriteAllText($negH, $botText.Replace('t.StopW.Request(px, qty);', 't.StopW.Request(px, qty); SetStopLoss(t.Signal, CalculationMode.Price, px * tickSize, false);'), (New-Object Text.UTF8Encoding($false)))
	$negI = Join-Path $negBot 'salida_sin_cantidad_segura.cs'
	[IO.File]::WriteAllText($negI, $botText.Replace('int q = ExitQty(t);', 'int q = t.FilledQty - t.ExitedQty;'), (New-Object Text.UTF8Encoding($false)))
	# Bot 0.8.1: cancelar TODAS las órdenes de la cuenta (aunque sea dentro de la región), la cancelación por la cuenta fuera de la
	# región, apagarse sin cancelar la entrada pendiente y cancelar sin la regla EntryLeftAtStop tienen que aparecer como problemas.
	$negJ = Join-Path $negBot 'cancelar_todo_en_la_cuenta.cs'
	[IO.File]::WriteAllText($negJ, $botText.Replace('Account.Cancel(new[] { order });', "Account.Cancel(new[] { order });`r`n`t`t`tAccount.CancelAllOrders(Instrument);"), (New-Object Text.UTF8Encoding($false)))
	$negK = Join-Path $negBot 'cancelar_por_la_cuenta_fuera.cs'
	[IO.File]::WriteAllText($negK, $botText.Replace('private void DrawInfo()', "private void Nada(Order order) { Account.Cancel(new[] { order }); }`r`n`t`tprivate void DrawInfo()"), (New-Object Text.UTF8Encoding($false)))
	$negL = Join-Path $negBot 'apagar_sin_cancelar_entrada.cs'
	[IO.File]::WriteAllText($negL, $botText.Replace('if (clock != null) { CancelLeftEntries(); WriteSignalsFile();', 'if (clock != null) { WriteSignalsFile();'), (New-Object Text.UTF8Encoding($false)))
	$negM = Join-Path $negBot 'cancelar_sin_regla.cs'
	[IO.File]::WriteAllText($negM, $botText.Replace('BotExits.EntryLeftAtStop(wentRealtime, o.IsBacktestOrder, MapState(o.OrderState), o.Quantity, o.Filled)', 'true'), (New-Object Text.UTF8Encoding($false)))
	$nA = @(Test-BotStatic $negA $pattern).Count; $nB = @(Test-BotStatic $negB $pattern).Count; $nC = @(Test-BotStatic $negC $pattern).Count
	$nD = @(Test-BotStatic $negD $pattern).Count; $nE = @(Test-BotStatic $negE $pattern).Count; $nF = @(Test-BotStatic $negF $pattern).Count
	$nG = @(Test-BotStatic $negG $pattern).Count; $nH = @(Test-BotStatic $negH $pattern).Count; $nI = @(Test-BotStatic $negI $pattern).Count
	$nJ = @(Test-BotStatic $negJ $pattern).Count; $nK = @(Test-BotStatic $negK $pattern).Count; $nL = @(Test-BotStatic $negL $pattern).Count
	$nM = @(Test-BotStatic $negM $pattern).Count
	# Bot 0.9.0: la sesión de noche encendida de fábrica y la entrada de noche sin la protección de saldo tienen que aparecer como problemas.
	$negN = Join-Path $negBot 'noche_encendida_de_fabrica.cs'
	[IO.File]::WriteAllText($negN, $botText.Replace('TradeNight = false;', 'TradeNight = true;'), (New-Object Text.UTF8Encoding($false)))
	$negO = Join-Path $negBot 'noche_sin_proteccion.cs'
	[IO.File]::WriteAllText($negO, ($botText -replace '(else if \(!CanTrade\("orden E2S de noche"\)\)[^\r\n]*\r?\n)\s*else if \(\(entryWhy = EntryBlock\(\)\) != null\)[^\r\n]*\r?\n', '$1'), (New-Object Text.UTF8Encoding($false)))
	$nN = @(Test-BotStatic $negN $pattern).Count; $nO = @(Test-BotStatic $negO $pattern).Count
	if ($nA -ge 1 -and $nB -ge 1 -and $nC -ge 1 -and $nD -ge 1 -and $nE -ge 1 -and $nF -ge 1 -and $nG -ge 1 -and $nH -ge 1 -and $nI -ge 1 -and $nJ -ge 1 -and $nK -ge 1 -and $nL -ge 1 -and $nM -ge 1 -and $nN -ge 1 -and $nO -ge 1) { Write-Log "Controles negativos del bot: orden fuera de la región ($nA), método sin CanTrade ($nB), modo de fábrica con órdenes ($nC), cuenta autorizada en el código ($nD), candado de cuenta salteado ($nE), entrada sin protección de saldo ($nF), orden por la cuenta ($nG), stop de los métodos Set ($nH), salida por hora sin cantidad segura ($nI), cancelar todo en la cuenta ($nJ), cancelación por la cuenta fuera de la región ($nK), apagarse sin cancelar la entrada ($nL) cancelar sin la regla ($nM), noche encendida de fábrica ($nN) y entrada de noche sin protección ($nO) detectados" }
	else { Write-Log "Controles negativos del bot: NO detectados (fuera de región $nA, sin CanTrade $nB, modo con órdenes $nC, cuenta autorizada en el código $nD, sin candado $nE, entrada sin protección $nF, orden por la cuenta $nG, stop Set $nH, salida sin cantidad segura $nI, cancelar todo $nJ, cancelación fuera $nK, apagarse sin cancelar $nL, sin regla $nM, noche encendida $nN, noche sin protección $nO)"; $failed = $true }
	# Bot 0.12.0: sin la llave de la cuenta (BotGate) tiene que aparecer como problema.
	$negP = Join-Path $negBot 'sin_llave_de_cuenta.cs'
	[IO.File]::WriteAllText($negP, $botText.Replace('if (!BotGate.TryClaim(AccountName(), "MNQBotH2 " + tmpTag, DateTime.UtcNow, out holder))', 'if (false)'), (New-Object Text.UTF8Encoding($false)))
	$nP = @(Test-BotStatic $negP $pattern).Count
	if ($nP -ge 1) { Write-Log "Control negativo del bot 0.12.0: entrada sin la llave de la cuenta ($nP) detectado" } else { Write-Log 'Control negativo del bot 0.12.0: entrada sin la llave de la cuenta NO detectado'; $failed = $true }

	Write-Log '--- [1d] Control estático del copiador (bot\MNQCopiador.cs, 21/12): de fábrica Observar; órdenes solo en la región ÓRDENES y cada método con CanTrade; de su cuenta solo Account.Name / Account.Get (y Account.All para encontrar la principal); de la principal solo lectura (posición, órdenes, conexión, eventos); candado BotAccounts.Lock; cuenta real vacía de fábrica; entrada protegida por EntryBlock con la llave BotGate; cierre espejo que cancela primero; sin cierre automático de sesión; órdenes no administradas'
	$cpSrc = Join-Path $root 'bot\MNQCopiador.cs'
	$cpProblems = @(Test-CopyStatic $cpSrc $pattern)
	if ($cpProblems.Count -gt 0) { $cpProblems | ForEach-Object { Write-Log "  $_" }; Write-Log 'RESULTADO: FALLA'; $failed = $true }
	else { Write-Log 'RESULTADO: OK (copiador: de fábrica Observar; órdenes solo en ÓRDENES detrás de CanTrade; la principal solo se lee; cuenta real solo con autorización, alias y límite del usuario)' }
	# Los nombres que el copiador reconoce como del bot tienen que seguir siendo los del bot.
	if (-not ($botText.Contains('private const string StopName = "Stop bot";') -and $botText.Contains('private const string TargetName = "Objetivo bot";'))) {
		Write-Log '  FALLA: el bot cambió los nombres de su stop / objetivo y CopyRules.IsForeignName ya no reconocería sus operaciones'; $failed = $true
	}
	$cpText = [IO.File]::ReadAllText($cpSrc, [Text.Encoding]::UTF8)
	$negCp = @{
		'fuera_de_region'          = $cpText.Replace('private void DrawPanel()', "private void Nada() { CancelOrder(null); }`r`n`t`tprivate void DrawPanel()")
		'sin_cantrade'             = ($cpText -replace '\s*if \(!CanTrade\("cierre"\)\) return;', '')
		'modo_ordenes'             = $cpText.Replace('RunMode = BotMode.Observar;', 'RunMode = BotMode.OrdenesSoloSim;')
		'principal_no_lectura'     = $cpText.Replace('private void DrawPanel()', "private void Nada() { var x = principal.Strategies; }`r`n`t`tprivate void DrawPanel()")
		'principal_en_region'      = $cpText.Replace('if (!CanTrade("cierre")) return;', 'if (!CanTrade("cierre")) return; if (principal == null) return;')
		'entrada_sin_proteccion'   = ($cpText -replace '(?m)^\s*else if \(\(entryWhy = EntryBlock\(\)\) != null\)[^\r\n]*\r?\n', '')
		'cierre_con_stop_vivo'     = $cpText.Replace('if (ExitsLive())', 'if (false)')
		'sin_llave'                = $cpText.Replace('if (!BotGate.TryClaim(AccountName(), "MNQCopiador " + tag, DateTime.UtcNow, out holder))', 'if (false)')
		'cuenta_autorizada_codigo' = $cpText.Replace('AccountKey = string.Empty;', 'AccountKey = "0042";')
		'cierre_de_sesion'         = $cpText.Replace('IsExitOnSessionCloseStrategy = false;', 'IsExitOnSessionCloseStrategy = true;')
		'orden_por_la_cuenta'      = $cpText.Replace('if (!CanTrade("cierre")) return;', 'if (!CanTrade("cierre")) return; Account.Flatten(null);')
	}
	$negCpDir = Join-Path $build 'copiador_estatico_neg'
	New-Item -ItemType Directory -Force $negCpDir | Out-Null
	$cpMissed = @()
	foreach ($k in $negCp.Keys) {
		$f = Join-Path $negCpDir ($k + '.cs')
		[IO.File]::WriteAllText($f, $negCp[$k], (New-Object Text.UTF8Encoding($false)))
		if ($negCp[$k] -eq $cpText -or @(Test-CopyStatic $f $pattern).Count -lt 1) { $cpMissed += $k }
	}
	if ($cpMissed.Count -eq 0) { Write-Log ("Controles negativos del copiador: " + $negCp.Count + " de " + $negCp.Count + " detectados (" + (($negCp.Keys | Sort-Object) -join ', ') + ')') }
	else { Write-Log ("Controles negativos del copiador NO detectados: " + ($cpMissed -join ', ')); $failed = $true }

	Write-Log '--- [1c] Control estático: llamadas de NinjaTrader que compilan pero fallan al correr con el límite de historial predeterminado (IsValidDataPoint: "no puede ser usado con MaximumBarsLookBack.TwoHundredFiftySix"; MNQDelta 0.1.1 dejó el panel vacío por esto, 06/12)'
	$lookPattern = '\.IsValidDataPoint\s*\('
	$lookHits = @(Get-ChildItem (Join-Path $root 'src') -Filter *.cs | Select-String -Pattern $lookPattern)
	$lookNeg = ('var x = new Series<double>(this);' + [Environment]::NewLine + 'if (x.IsValidDataPoint(1)) { }') -match $lookPattern
	if ($lookHits.Count -gt 0) { $lookHits | ForEach-Object { Write-Log ("  " + $_.ToString()) }; Write-Log 'RESULTADO: FALLA'; $failed = $true }
	elseif (-not $lookNeg) { Write-Log 'RESULTADO: FALLA (el control negativo no detecta IsValidDataPoint)'; $failed = $true }
	else { Write-Log 'RESULTADO: OK (sin IsValidDataPoint en src\; control negativo detectado)' }

	Write-Log '--- [2] Pruebas del núcleo (fixtures SINTÉTICOS)'
	$testsExe = Join-Path $build 'CoreTests.exe'
	& $rc --ntbin $NtBin --out $testsExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
		--src (Join-Path $root 'src\MnqAmtCore.cs') --src (Join-Path $root 'tests\CoreTests.cs') --focus $root 2>&1 | ForEach-Object { Write-Log "$_" }
	if ($LASTEXITCODE -ne 0) { $failed = $true }
	else {
		$syn = Join-Path $build 'synthetic'
		& $testsExe $syn 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3] Verificador Python independiente sobre captura SINTÉTICA'
		& python -I -X utf8 (Join-Path $root 'tools\verify_capture.py') (Join-Path $syn 'SYNTHETIC_trades.csv') --expected (Join-Path $syn 'SYNTHETIC_expected.txt') 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3b] Niveles AMT: MnqOffline (C#) vs amt_levels.py (Python) sobre sesiones SINTÉTICAS'
		$synSes = Join-Path $syn 'SYNTHETIC_sessions_trades.csv'
		$synLev = Join-Path $syn 'SYNTHETIC_sessions_niveles.csv'
		& $offline niveles $synSes $synLev 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		& python -I -X utf8 (Join-Path $root 'tools\amt_levels.py') $synSes --compare $synLev 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3c] Barras de 1 minuto (C#) vs reconstrucción Python desde operaciones, y niveles desde minutos vs niveles en proceso'
		foreach ($pair in @(@('SYNTHETIC_trades.csv', 'SYNTHETIC_minutos.csv'), @('SYNTHETIC_sessions_trades.csv', 'SYNTHETIC_sessions_minutos.csv'))) {
			& python -I -X utf8 (Join-Path $root 'tools\minutes_check.py') (Join-Path $syn $pair[0]) (Join-Path $syn $pair[1]) --cerrada 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
		}
		& python -I -X utf8 (Join-Path $root 'tools\amt_levels.py') --minutos (Join-Path $syn 'SYNTHETIC_sessions_minutos.csv') --contrato-desde 2026-11-24 --cerrada `
			--compare (Join-Path $syn 'SYNTHETIC_sessions_niveles_nt.csv') 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3m] Barras de 1 segundo: MnqOffline (C#) vs reconstrucción Python desde operaciones, suma por minuto vs barras de minuto, simulación'
		foreach ($n in @('SYNTHETIC', 'SYNTHETIC_sessions')) {
			$tr = Join-Path $syn ($n + '_trades.csv'); $sc = Join-Path $syn ($n + '_segundos.csv'); $mn = Join-Path $syn ($n + '_minutos.csv')
			& $offline segundos $tr $sc 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true; continue }
			& python -I -X utf8 (Join-Path $root 'tools\segundos.py') --desde-operaciones $tr $sc 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			& python -I -X utf8 (Join-Path $root 'tools\segundos.py') --verificar $sc $mn 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
		}
		# Control negativo: un máximo alterado en una fila de segundos (sigue siendo una fila coherente) tiene que aparecer en las dos
		# verificaciones: fila por fila contra las operaciones, y en la suma del minuto contra la barra de minuto.
		$negS = Join-Path $syn 'NEG_segundos.csv'
		$negLines = [IO.File]::ReadAllLines((Join-Path $syn 'SYNTHETIC_segundos.csv'))
		$fld = $negLines[5].Split(','); $fld[5] = ([double]::Parse($fld[5], [Globalization.CultureInfo]::InvariantCulture) + 25).ToString('0.##', [Globalization.CultureInfo]::InvariantCulture)
		$negLines[5] = $fld -join ','
		[IO.File]::WriteAllLines($negS, $negLines, (New-Object Text.UTF8Encoding($false)))
		$negOut1 = & python -I -X utf8 (Join-Path $root 'tools\segundos.py') --verificar $negS (Join-Path $syn 'SYNTHETIC_minutos.csv') 2>&1 | Out-String
		$negOut2 = & python -I -X utf8 (Join-Path $root 'tools\segundos.py') --desde-operaciones (Join-Path $syn 'SYNTHETIC_trades.csv') $negS 2>&1 | Out-String
		if (($negOut1 -match 'Resultado: DIFERENCIAS') -and ($negOut2 -match 'Resultado: DIFERENCIAS')) { Write-Log 'Control negativo (máximo alterado en una fila de segundos): detectado por las dos verificaciones' }
		else { Write-Log 'Control negativo de segundos: NO detectado'; $failed = $true }
		& python -I -X utf8 (Join-Path $root 'tools\segundos.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3d] Fase B: escenarios SINTÉTICOS etiquetados de la regla H1'
		& python -I -X utf8 (Join-Path $root 'tools\fase_b.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3g] Backtest Lucid: plantillas, trailing, cuentas y punta a punta con escenarios SINTÉTICOS'
		& python -I -X utf8 (Join-Path $root 'tools\backtest_lucid.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3u] Pase 50K (PASE-v1): Monte Carlo, ruina del jugador, ventaja necesaria y control de la repetición con escenarios SINTÉTICOS'
		& python -I -X utf8 (Join-Path $root 'tools\pase_50k.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3v] Bot H2 + E2S (C#, src\BotCore.cs): plantillas, stop que sigue, orden simulada, detector de E2S, 50K simulada y cuentas permitidas + seguimiento del stop contra simulate_atm, 50K contra run_account y E2S contra candidatos.py (Python) con datos SINTÉTICOS + controles negativos'
		$botExe = Join-Path $build 'BotCheck.exe'
		& $rc --ntbin $NtBin --out $botExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
			--src (Join-Path $root 'src\BotCore.cs') --src (Join-Path $root 'tools\BotCheck.cs') --focus $root 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		else {
			& $botExe 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			$btTrail = Join-Path $build 'bot_trail'
			if (Test-Path $btTrail) { Remove-Item $btTrail -Recurse -Force }
			& python -I -X utf8 (Join-Path $root 'tools\bot_contraste.py') --generar-trail $btTrail 2>&1 | ForEach-Object { Write-Log "$_" }
			& $botExe trail $btTrail 2>&1 | ForEach-Object { Write-Log "$_" }
			& python -I -X utf8 (Join-Path $root 'tools\bot_contraste.py') --comparar-trail $btTrail 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			# Control negativo: la entrada de un camino, 1 tick más alta solo para C#, tiene que aparecer como diferencia.
			$btNeg = Join-Path $build 'bot_trail_neg'
			if (Test-Path $btNeg) { Remove-Item $btNeg -Recurse -Force }
			Copy-Item $btTrail $btNeg -Recurse
			$cLines = [IO.File]::ReadAllLines((Join-Path $btNeg 'caminos.csv'))
			$f = $cLines[1].Split(','); $f[4] = ([long]$f[4] + 1).ToString(); $cLines[1] = $f -join ','
			[IO.File]::WriteAllLines((Join-Path $btNeg 'caminos.csv'), $cLines, (New-Object Text.UTF8Encoding($false)))
			& $botExe trail $btNeg | Out-Null
			$negOut = & python -I -X utf8 (Join-Path $root 'tools\bot_contraste.py') --comparar-trail $btNeg 2>&1 | Out-String
			if ($negOut -match '1 caminos con DIFERENCIAS') { Write-Log 'Control negativo del seguimiento (entrada + 1 tick solo en C#): detectado' }
			else { Write-Log 'Control negativo del seguimiento: NO detectado'; $failed = $true }
			# 50K simulada del modo Observar (BotLucidSim) contra run_account, con secuencias de días SINTÉTICAS + control negativo.
			$btAcct = Join-Path $build 'bot_cuenta'
			if (Test-Path $btAcct) { Remove-Item $btAcct -Recurse -Force }
			& python -I -X utf8 (Join-Path $root 'tools\bot_contraste.py') --generar-cuenta $btAcct 2>&1 | ForEach-Object { Write-Log "$_" }
			& $botExe cuenta $btAcct 2>&1 | ForEach-Object { Write-Log "$_" }
			& python -I -X utf8 (Join-Path $root 'tools\bot_contraste.py') --comparar-cuenta $btAcct 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			$acNeg = Join-Path $build 'bot_cuenta_neg'
			if (Test-Path $acNeg) { Remove-Item $acNeg -Recurse -Force }
			Copy-Item $btAcct $acNeg -Recurse
			$aLines = [IO.File]::ReadAllLines((Join-Path $acNeg 'cuenta.csv'))
			$aLines[1] = '0,100.0:100.0'     # la cuenta 0 (al menos 5 días) pasa a ser un único día de +100 solo para C#
			[IO.File]::WriteAllLines((Join-Path $acNeg 'cuenta.csv'), $aLines, (New-Object Text.UTF8Encoding($false)))
			& $botExe cuenta $acNeg | Out-Null
			$negOut = & python -I -X utf8 (Join-Path $root 'tools\bot_contraste.py') --comparar-cuenta $acNeg 2>&1 | Out-String
			if ($negOut -match '1 cuentas con DIFERENCIAS') { Write-Log 'Control negativo de la 50K simulada (una cuenta cambiada solo en C#): detectado' }
			else { Write-Log 'Control negativo de la 50K simulada: NO detectado'; $failed = $true }
			# E2S en el bot (BotE2Day + posición a mercado) contra tools\candidatos.py, con días SINTÉTICOS precio a precio + control negativo.
			$btE2 = Join-Path $build 'bot_e2'
			if (Test-Path $btE2) { Remove-Item $btE2 -Recurse -Force }
			& python -I -X utf8 (Join-Path $root 'tools\bot_contraste.py') --generar-e2 $btE2 2>&1 | ForEach-Object { Write-Log "$_" }
			& $botExe e2 $btE2 2>&1 | ForEach-Object { Write-Log "$_" }
			& python -I -X utf8 (Join-Path $root 'tools\bot_contraste.py') --comparar-e2 $btE2 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			# Control negativo: el máximo de ayer 1 tick más alto, solo para C#, en un día con ruptura hacia arriba, tiene que aparecer.
			$e2Neg = Join-Path $build 'bot_e2_neg'
			if (Test-Path $e2Neg) { Remove-Item $e2Neg -Recurse -Force }
			Copy-Item $btE2 $e2Neg -Recurse
			$upId = (Import-Csv (Join-Path $e2Neg 'e2_esperado.csv') | Where-Object { $_.motivo -eq 'evento' -and $_.direccion -eq '1' } | Select-Object -First 1).id
			$eLines = [IO.File]::ReadAllLines((Join-Path $e2Neg 'e2_casos.csv'))
			for ($k = 1; $k -lt $eLines.Count; $k++) {
				$f = $eLines[$k].Split(',')
				if ($f[0] -eq $upId) { $f[2] = ([long]$f[2] + 1).ToString(); $eLines[$k] = $f -join ','; break }
			}
			[IO.File]::WriteAllLines((Join-Path $e2Neg 'e2_casos.csv'), $eLines, (New-Object Text.UTF8Encoding($false)))
			& $botExe e2 $e2Neg | Out-Null
			$negOut = & python -I -X utf8 (Join-Path $root 'tools\bot_contraste.py') --comparar-e2 $e2Neg 2>&1 | Out-String
			if ($upId -ne $null -and $negOut -match '1 días con DIFERENCIAS') { Write-Log "Control negativo de E2S (máximo de ayer + 1 tick solo en C#, día $upId): detectado" }
			else { Write-Log 'Control negativo de E2S: NO detectado'; $failed = $true }
			# Bot 0.9.0 — E2S de noche (BotNight: entradas hasta las 02:30, salida 02:55) contra el mismo código de E2S con los horarios de
			# E2S-ASIA-v1 (tools\e2s_asia.py), con noches SINTÉTICAS precio a precio + control negativo.
			$btN = Join-Path $build 'bot_e2_noche'
			if (Test-Path $btN) { Remove-Item $btN -Recurse -Force }
			& python -I -X utf8 (Join-Path $root 'tools\bot_contraste.py') --generar-e2 $btN --semilla 2027 --noche 2>&1 | ForEach-Object { Write-Log "$_" }
			& $botExe e2noche $btN 2>&1 | ForEach-Object { Write-Log "$_" }
			& python -I -X utf8 (Join-Path $root 'tools\bot_contraste.py') --comparar-e2 $btN 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			# Control negativo: las mismas noches con los horarios del DÍA en C# (BotCheck e2) tienen que dar diferencias.
			$btNneg = Join-Path $build 'bot_e2_noche_neg'
			if (Test-Path $btNneg) { Remove-Item $btNneg -Recurse -Force }
			Copy-Item $btN $btNneg -Recurse
			& $botExe e2 $btNneg | Out-Null
			$negOut = & python -I -X utf8 (Join-Path $root 'tools\bot_contraste.py') --comparar-e2 $btNneg 2>&1 | Out-String
			if ($negOut -match 'días con DIFERENCIAS') { Write-Log 'Control negativo de E2S de noche (las mismas noches con los horarios del día en C#): detectado' }
			else { Write-Log 'Control negativo de E2S de noche: NO detectado'; $failed = $true }
		}
		& python -I -X utf8 (Join-Path $root 'tools\bot_contraste.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3w] Noche (ON-v1) y candidatos (CAND-v1): toque y carrera del máximo / mínimo de la noche; señales E2S, E1S y ONR, resultado propio, plantillas y suma del día, con escenarios SINTÉTICOS'
		& python -I -X utf8 (Join-Path $root 'tools\noche.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		& python -I -X utf8 (Join-Path $root 'tools\candidatos.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3x] Confirmación (CONF-v1): toque, lado de llegada, ventana, carrera desde p1, órdenes agrupadas, delta, absorción, Wilson y Fisher con escenarios SINTÉTICOS + controles negativos'
		& python -I -X utf8 (Join-Path $root 'tools\confirmacion.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3y] Aceptación a mercado (ACE-v1): la aceptación de H2 informada aunque la límite no se ejecute, señal H2M, recorrido, cuantiles y plantillas con escenarios SINTÉTICOS'
		& python -I -X utf8 (Join-Path $root 'tools\aceptacion.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3z] Barrido (BARR-v1): perforación, vuelta de 0,25 U y de 1 U, tope, plazos, t1 y p1, carrera, flujo en el sentido de la vuelta, binomial, veredictos y lectura ciega con escenarios SINTÉTICOS + controles negativos'
		& python -I -X utf8 (Join-Path $root 'tools\barrido.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3aa] Mecha (MECHA-v1): días que cuentan, apuesta por largo de mecha, un evento por día y lado, prueba secuencial (límites, tope de 300, fin en el primer cruce) con escenarios SINTÉTICOS + controles negativos'
		& python -I -X utf8 (Join-Path $root 'tools\mecha.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3ab] Minutos de NinjaTrader (lector de db\minute y db\day) y mecha en minutos (MECHA-M-v1) con bytes y escenarios SINTÉTICOS + controles negativos'
		& python -I -X utf8 (Join-Path $root 'tools\ncd_minutos.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		& python -I -X utf8 (Join-Path $root 'tools\mecha_minutos.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		& python -I -X utf8 (Join-Path $root 'tools\e2s_minutos.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		& python -I -X utf8 (Join-Path $root 'tools\e2s_riesgo.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		& python -I -X utf8 (Join-Path $root 'tools\e2s_noticias.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3h] Volumen AMT: sondas, RVOL, nodos HVN/LVN y carreras con escenarios SINTÉTICOS'
		& python -I -X utf8 (Join-Path $root 'tools\volumen_amt.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3n] Estudios AMT EST-v1 (rupturas del IB y del máximo/mínimo de ayer) con escenarios SINTÉTICOS'
		& python -I -X utf8 (Join-Path $root 'tools\estudios.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3j] Setups H2 (aceptación afuera) y H3 (rotación en el valor de hoy) con escenarios SINTÉTICOS'
		& python -I -X utf8 (Join-Path $root 'tools\setups.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		Write-Log '--- [3i] H1 de la gráfica (C#, src\H1Core.cs) vs H1 del backtest (Python, fase_b.py): 1000 días SINTÉTICOS al azar'
		$h1Exe = Join-Path $build 'H1Check.exe'
		$h1Dir = Join-Path $build 'h1_cruce'
		& $rc --ntbin $NtBin --out $h1Exe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
			--src (Join-Path $root 'src\H1Core.cs') --src (Join-Path $root 'tools\H1Check.cs') --focus $root 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		else {
			if (Test-Path $h1Dir) { Remove-Item $h1Dir -Recurse -Force }
			& python -I -X utf8 (Join-Path $root 'tools\h1_cruce.py') --generar $h1Dir 2>&1 | ForEach-Object { Write-Log "$_" }
			& $h1Exe $h1Dir 2>&1 | ForEach-Object { Write-Log "$_" }
			& python -I -X utf8 (Join-Path $root 'tools\h1_cruce.py') --comparar $h1Dir 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
		}
		Write-Log '--- [3o] H2 de la gráfica (C#, src\H2Core.cs) vs H2 del backtest (Python, setups.py): 1000 días SINTÉTICOS al azar + control negativo'
		$h2Exe = Join-Path $build 'H2Check.exe'
		$h2Dir = Join-Path $build 'h2_cruce'
		& $rc --ntbin $NtBin --out $h2Exe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
			--src (Join-Path $root 'src\H1Core.cs') --src (Join-Path $root 'src\H2Core.cs') --src (Join-Path $root 'tools\H2Check.cs') --focus $root 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		else {
			if (Test-Path $h2Dir) { Remove-Item $h2Dir -Recurse -Force }
			& python -I -X utf8 (Join-Path $root 'tools\h2_cruce.py') --generar $h2Dir 2>&1 | ForEach-Object { Write-Log "$_" }
			& $h2Exe $h2Dir 2>&1 | ForEach-Object { Write-Log "$_" }
			& python -I -X utf8 (Join-Path $root 'tools\h2_cruce.py') --comparar $h2Dir 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			# Control negativo: el VAH de un día con señal, 1 tick más alto solo para C#, tiene que aparecer como diferencia.
			$negDir = Join-Path $build 'h2_cruce_neg'
			if (Test-Path $negDir) { Remove-Item $negDir -Recurse -Force }
			Copy-Item $h2Dir $negDir -Recurse
			$expRows = Import-Csv (Join-Path $h2Dir 'esperado.csv')
			$sigId = ($expRows | Where-Object { $_.lado -eq 'COMPRA' } | Select-Object -First 1).id
			$dLines = [IO.File]::ReadAllLines((Join-Path $negDir 'dias.csv'))
			for ($i = 1; $i -lt $dLines.Count; $i++) { $f = $dLines[$i].Split(','); if ($f[0] -eq $sigId) { $f[1] = ([long]$f[1] + 1).ToString(); $dLines[$i] = $f -join ',' } }
			[IO.File]::WriteAllLines((Join-Path $negDir 'dias.csv'), $dLines, (New-Object Text.UTF8Encoding($false)))
			& $h2Exe $negDir | Out-Null
			$negOut = & python -I -X utf8 (Join-Path $root 'tools\h2_cruce.py') --comparar $negDir 2>&1 | Out-String
			if ($negOut -match 'DIFERENCIAS' -and $negOut -match "día $sigId\b") { Write-Log "Control negativo (VAH + 1 tick en el día $sigId, solo C#): detectado" }
			else { Write-Log 'Control negativo de H2: NO detectado'; $failed = $true }
		}
		Write-Log '--- [3p] E1-v2 (niveles tocados tras romper el IB): escenarios SINTÉTICOS etiquetados, ticks ordenados y bloqueo de septiembre'
		& python -I -X utf8 (Join-Path $root 'tools\e1.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		$e1Exe = Join-Path $build 'E1MapCheck.exe'
		& $rc --ntbin $NtBin --out $e1Exe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
			--src (Join-Path $root 'src\MapaCore.cs') --src (Join-Path $root 'tools\E1MapCheck.cs') --focus $root 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		else { & $e1Exe 2>&1 | ForEach-Object { Write-Log "$_" }; if ($LASTEXITCODE -ne 0) { $failed = $true } }
		Write-Log '--- [3q] Contexto CTX-v1: escenarios SINTÉTICOS + lectura de MNQMapa (C#, src\MapaCore.cs) vs contexto.py: 400 casos SINTÉTICOS al azar'
		& python -I -X utf8 (Join-Path $root 'tools\contexto.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		$ctxExe = Join-Path $build 'ContextCheck.exe'
		$ctxDir = Join-Path $build 'ctx_sint'
		& $rc --ntbin $NtBin --out $ctxExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
			--src (Join-Path $root 'src\MapaCore.cs') --src (Join-Path $root 'tools\ContextCheck.cs') --focus $root 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		else {
			if (Test-Path $ctxDir) { Remove-Item $ctxDir -Recurse -Force }
			& python -I -X utf8 (Join-Path $root 'tools\contexto.py') --generar-cruce $ctxDir 2>&1 | ForEach-Object { Write-Log "$_" }
			& $ctxExe $ctxDir 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			& python -I -X utf8 (Join-Path $root 'tools\contexto.py') --comparar-cruce $ctxDir 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			# Control negativo: una palabra cambiada en la lectura completa y otra en la breve (mismo caso, de C#) tienen que aparecer
			# como diferencias. El renglón físico elegido tiene ' ticks' a los dos lados del separador '","' (lectura y primer renglón de la breve).
			$ob = Join-Path $ctxDir 'obtenido.csv'
			$ol = [IO.File]::ReadAllLines($ob)
			$ix = 1
			while ($ix -lt $ol.Count) {
				$k = $ol[$ix].IndexOf('","')
				if ($k -gt 0 -and $ol[$ix].Substring(0, $k).Contains(' ticks') -and $ol[$ix].Substring($k).Contains(' ticks')) { break }
				$ix++
			}
			if ($ix -lt $ol.Count) { $ol[$ix] = $ol[$ix].Replace(' ticks', ' tick') }
			# Con '\n' como el original: la lectura breve tiene saltos de renglón adentro de las comillas y '\r\n' la cambiaría en todos los casos.
			[IO.File]::WriteAllText($ob, ($ol -join "`n") + "`n", (New-Object Text.UTF8Encoding($false)))
			$negOut = & python -I -X utf8 (Join-Path $root 'tools\contexto.py') --comparar-cruce $ctxDir 2>&1 | Out-String
			if ($negOut -match 'Resultado: 1 DIFERENCIAS en la lectura completa, 1 en la breve') { Write-Log 'Control negativo (una palabra cambiada en la lectura completa y en la breve de C#): detectado en las dos' }
			else { Write-Log 'Control negativo del contexto: NO detectado'; $failed = $true }
		}
		Write-Log '--- [3r] Reingreso de la RTH en el renglón Contexto (C#, src\MapaCore.cs ReentryTracker) vs contexto.py: pruebas internas + 400 casos SINTÉTICOS'
		$reExe = Join-Path $build 'ReentryCheck.exe'
		$reDir = Join-Path $build 'reing_sint'
		& $rc --ntbin $NtBin --out $reExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
			--src (Join-Path $root 'src\MapaCore.cs') --src (Join-Path $root 'tools\ReentryCheck.cs') --focus $root 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		else {
			if (Test-Path $reDir) { Remove-Item $reDir -Recurse -Force }
			& python -I -X utf8 (Join-Path $root 'tools\contexto.py') --generar-reingreso $reDir 2>&1 | ForEach-Object { Write-Log "$_" }
			& $reExe cruce $reDir 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			& python -I -X utf8 (Join-Path $root 'tools\contexto.py') --comparar-reingreso $reDir 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			# Control negativo: la hora de fin de un caso resuelto, corrida 1 segundo en lo que escribió C#, tiene que aparecer como diferencia.
			$ro = Join-Path $reDir 'reing_obtenido.csv'
			$rl = [IO.File]::ReadAllLines($ro)
			$ix = 1; while ($ix -lt $rl.Count -and -not ($rl[$ix] -match ',VAL_PRIMERO,')) { $ix++ }
			if ($ix -lt $rl.Count) {
				$f = $rl[$ix].Split(',')
				$f[7] = ([datetime]::ParseExact($f[7], 'yyyy-MM-dd HH:mm:ss', [Globalization.CultureInfo]::InvariantCulture)).AddSeconds(1).ToString('yyyy-MM-dd HH:mm:ss', [Globalization.CultureInfo]::InvariantCulture)
				$rl[$ix] = $f -join ','
			}
			[IO.File]::WriteAllText($ro, ($rl -join "`n") + "`n", (New-Object Text.UTF8Encoding($false)))
			$negOut = & python -I -X utf8 (Join-Path $root 'tools\contexto.py') --comparar-reingreso $reDir 2>&1 | Out-String
			if ($negOut -match 'Resultado: 1 DIFERENCIAS') { Write-Log 'Control negativo (hora de fin corrida 1 segundo en C#): detectado' }
			else { Write-Log 'Control negativo del reingreso: NO detectado'; $failed = $true }
		}
		Write-Log '--- [3k] Mapa AMT: nodos HVN/LVN y filas del perfil que se dibuja (POC por fila, área de valor por filas, agrupado; C#, src\MapaCore.cs) vs Python (volumen_amt.py y mapa_cruce.py): 300 perfiles SINTÉTICOS al azar'
		$mapExe = Join-Path $build 'MapaCheck.exe'
		$mapDir = Join-Path $build 'mapa_cruce'
		& $rc --ntbin $NtBin --out $mapExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
			--src (Join-Path $root 'src\MapaCore.cs') --src (Join-Path $root 'tools\MapaCheck.cs') --focus $root 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		else {
			if (Test-Path $mapDir) { Remove-Item $mapDir -Recurse -Force }
			& python -I -X utf8 (Join-Path $root 'tools\mapa_cruce.py') --generar $mapDir 2>&1 | ForEach-Object { Write-Log "$_" }
			& $mapExe $mapDir 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			& python -I -X utf8 (Join-Path $root 'tools\mapa_cruce.py') --comparar $mapDir 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			$negOut = & python -I -X utf8 (Join-Path $root 'tools\mapa_cruce.py') --comparar $mapDir --negativo-filas 2>&1 | Out-String
			if ($negOut -match 'Resultado: 1 DIFERENCIAS') { Write-Log 'Control negativo (POC por fila esperado corrido una fila): detectado' }
			else { Write-Log 'Control negativo de las filas del perfil: NO detectado'; $failed = $true }
		}
		Write-Log '--- [3l] Backtest en la gráfica: el lector de MNQBacktest (C#, src\BacktestCore.cs) sobre la muestra SINTÉTICA que escribe backtest_lucid.py'
		$btExe = Join-Path $build 'BacktestCheck.exe'
		$btDir = Join-Path $build 'bt_muestra'
		& $rc --ntbin $NtBin --out $btExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
			--src (Join-Path $root 'src\BacktestCore.cs') --src (Join-Path $root 'tools\BacktestCheck.cs') --focus $root 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		else {
			if (Test-Path $btDir) { Remove-Item $btDir -Recurse -Force }
			& python -I -X utf8 (Join-Path $root 'tools\backtest_lucid.py') --muestra $btDir 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			& $btExe $btDir 2>&1 | ForEach-Object { Write-Log "$_" }
			if ($LASTEXITCODE -ne 0) { $failed = $true }
		}
	}

	Write-Log '--- [3s] Big Trades BIG-v0.1 y BIG-v0.2: detector del indicador (C#, src\BigTradesCore.cs) con eventos SINTÉTICOS + cruce con bigtrades.py y rafagas.py + controles negativos + lector de ticks del disco'
	$bigExe = Join-Path $build 'BigTradesCheck.exe'
	$bigDir = Join-Path $build 'big_sint'
	& $rc --ntbin $NtBin --out $bigExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
		--src (Join-Path $root 'src\MnqAmtCore.cs') --src (Join-Path $root 'src\BigTradesCore.cs') --src (Join-Path $root 'tools\BigTradesCheck.cs') --focus $root 2>&1 | ForEach-Object { Write-Log "$_" }
	if ($LASTEXITCODE -ne 0) { $failed = $true }
	else {
		& $bigExe 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		& python -I -X utf8 (Join-Path $root 'tools\bigtrades.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		& python -I -X utf8 (Join-Path $root 'tools\ncd_ticks.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		if (Test-Path $bigDir) { Remove-Item $bigDir -Recurse -Force }
		& python -I -X utf8 (Join-Path $root 'tools\bigtrades.py') --generar $bigDir 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		foreach ($u in 5, 10, 20, 50) {
			$bigOut = @(& $bigExe captura (Join-Path $bigDir 'SYNTHETIC_big_trades.csv') $u (Join-Path $bigDir "obtenido_u$u.csv") --borde 3000 2>&1)
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			Write-Log "$($bigOut[0])"
		}
		& python -I -X utf8 (Join-Path $root 'tools\bigtrades.py') --comparar $bigDir 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		# Control negativo: el detector de C# con umbral 21 contra las marcas esperadas de umbral 20 tiene que dar diferencias
		# (faltan justo las ejecuciones de 20 contratos: el caso "umbral exacto").
		$negDir = Join-Path $build 'big_sint_neg'
		if (Test-Path $negDir) { Remove-Item $negDir -Recurse -Force }
		Copy-Item $bigDir $negDir -Recurse
		& $bigExe captura (Join-Path $negDir 'SYNTHETIC_big_trades.csv') 21 (Join-Path $negDir 'obtenido_u20.csv') | Out-Null
		$negOut = & python -I -X utf8 (Join-Path $root 'tools\bigtrades.py') --comparar $negDir 2>&1 | Out-String
		if ($negOut -match 'Resultado: DIFERENCIAS' -and $negOut -match 'umbral 20: .*solo Python [1-9]') { Write-Log 'Control negativo (C# con umbral 21 contra lo esperado con 20): detectado' }
		else { Write-Log 'Control negativo de Big Trades: NO detectado'; $failed = $true }
		# Órdenes agrupadas (BIG-v0.2): autoprueba de rafagas.py, captura sintética propia y el detector de C# (--pausa) contra Python en 4 casos
		$raf = Join-Path $root 'tools\rafagas.py'
		$rafDir = Join-Path $build 'big_sint_grupos'
		& python -I -X utf8 $raf --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		& python -I -X utf8 (Join-Path $root 'tools\libro.py') --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		if (Test-Path $rafDir) { Remove-Item $rafDir -Recurse -Force }
		& python -I -X utf8 $raf --generar $rafDir 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		foreach ($case in @(@(20, 0), @(20, 12), @(20, 50), @(100, 50))) {
			$bigOut = @(& $bigExe captura (Join-Path $rafDir 'SYNTHETIC_rafagas_trades.csv') $case[0] (Join-Path $rafDir "obtenido_u$($case[0])_p$($case[1]).csv") --pausa $case[1] --borde 3000 2>&1)
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			Write-Log "$($bigOut[0])"
		}
		& python -I -X utf8 $raf --comparar $rafDir 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		# Control negativo: C# con pausa 51 ms contra lo esperado con 50 tiene que dar diferencias (la captura tiene pausas de 51 ms, justo pasando el borde).
		& $bigExe captura (Join-Path $rafDir 'SYNTHETIC_rafagas_trades.csv') 20 (Join-Path $rafDir 'obtenido_u20_p50.csv') --pausa 51 | Out-Null
		$negOut = & python -I -X utf8 $raf --comparar $rafDir 2>&1 | Out-String
		if ($negOut -match 'Resultado: DIFERENCIAS' -and $negOut -match 'umbral 20, pausa 50 ms: .*DIFERENCIAS') { Write-Log 'Control negativo (C# con pausa 51 ms contra lo esperado con 50): detectado' }
		else { Write-Log 'Control negativo de órdenes agrupadas: NO detectado'; $failed = $true }
	}

	Write-Log '--- [3t] Huella FP-v0.1, zonas de volumen ZV-v0.1 y zonas a la vista ZS-v0.1: núcleo del indicador MNQFootprint (C#, src\FootprintCore.cs) con eventos SINTÉTICOS + cruce con footprint.py + controles negativos'
	$fpExe = Join-Path $build 'FootprintCheck.exe'
	$fpDir = Join-Path $build 'fp_sint'
	& $rc --ntbin $NtBin --out $fpExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
		--src (Join-Path $root 'src\MnqAmtCore.cs') --src (Join-Path $root 'src\BigTradesCore.cs') --src (Join-Path $root 'src\FootprintCore.cs') --src (Join-Path $root 'tools\FootprintCheck.cs') --focus $root 2>&1 | ForEach-Object { Write-Log "$_" }
	if ($LASTEXITCODE -ne 0) { $failed = $true }
	else {
		& $fpExe 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		$fpTool = Join-Path $root 'tools\footprint.py'
		& python -I -X utf8 $fpTool --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		if (Test-Path $fpDir) { Remove-Item $fpDir -Recurse -Force }
		& python -I -X utf8 $fpTool --generar $fpDir 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		$fpCap = Join-Path $fpDir 'SYNTHETIC_footprint_trades.csv'
		foreach ($m in 1, 5) {
			$fpOut = @(& $fpExe captura $fpCap $m (Join-Path $fpDir "obtenido_m$m.csv") --borde 3000 2>&1)
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			Write-Log "$($fpOut[0])"
		}
		# Zonas: los mismos casos que ZSYNTH y SSYNTH en tools\footprint.py (minutos, ticks por fila, mínimo de contratos, mínimo de diferencia,
		# zonas a la vista por sesión, minutos a la vista después de probada)
		$zCases = @(@(1, 4, 20, 0, 3, 4), @(1, 4, 30, 10, 5, 15), @(1, 1, 15, 0, 2, 0), @(5, 4, 60, 0, 4, 10))
		foreach ($z in $zCases) {
			$zOut = @(& $fpExe zonas $fpCap $z[0] $z[1] $z[2] $z[3] (Join-Path $fpDir ("obtenido_zonas_m{0}_f{1}_u{2}_d{3}.csv" -f $z[0], $z[1], $z[2], $z[3])) --borde 3000 --destacadas $z[4] --minutos-probada $z[5] 2>&1)
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			Write-Log "$($zOut[0])"
		}
		& python -I -X utf8 $fpTool --comparar $fpDir 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		# Control negativo: un contrato de más en UNA fila de la captura (solo para C#) tiene que cambiar la huella de esa vela.
		$fpNeg = Join-Path $fpDir 'negativo_trades.csv'
		$fpLines = [System.IO.File]::ReadAllLines($fpCap)
		$fpCols = $fpLines[2000].Split(',')
		$fpCols[8] = ([long]$fpCols[8] + 1).ToString()
		$fpLines[2000] = $fpCols -join ','
		[System.IO.File]::WriteAllLines($fpNeg, $fpLines, (New-Object System.Text.UTF8Encoding($false)))
		& $fpExe captura $fpNeg 1 (Join-Path $fpDir 'obtenido_m1.csv') | Out-Null
		$negOut = & python -I -X utf8 $fpTool --comparar $fpDir 2>&1 | Out-String
		if ($negOut -match 'Resultado: DIFERENCIAS' -and $negOut -match 'velas de 1 min: .*DIFERENCIAS') { Write-Log 'Control negativo (un contrato de más en una fila, solo para C#): detectado' }
		else { Write-Log 'Control negativo de la huella: NO detectado'; $failed = $true }
		# Control negativo de las zonas: C# con mínimo 21 contra lo esperado con 20 tiene que dar zonas distintas.
		& $fpExe zonas $fpCap 1 4 21 0 (Join-Path $fpDir 'obtenido_zonas_m1_f4_u20_d0.csv') --destacadas 3 --minutos-probada 4 | Out-Null
		$negOut = & python -I -X utf8 $fpTool --comparar $fpDir 2>&1 | Out-String
		if ($negOut -match 'Resultado: DIFERENCIAS' -and $negOut -match 'zonas m1_f4_u20_d0: .*DIFERENCIAS' -and $negOut -notmatch 'zonas m1_f4_u30_d10: .*DIFERENCIAS') { Write-Log 'Control negativo de las zonas (C# con mínimo 21 contra lo esperado con 20): detectado' }
		else { Write-Log 'Control negativo de las zonas: NO detectado'; $failed = $true }
		# Control negativo de las zonas a la vista: C# dejando 6 por sesión contra lo esperado con 5 (mismas zonas) tiene que dar selecciones distintas.
		& $fpExe zonas $fpCap 1 4 30 10 (Join-Path $fpDir 'obtenido_zonas_m1_f4_u30_d10.csv') --destacadas 6 --minutos-probada 15 | Out-Null
		$negOut = & python -I -X utf8 $fpTool --comparar $fpDir 2>&1 | Out-String
		if ($negOut -match 'a la vista m1_f4_u30_d10 .*DIFERENCIAS' -and $negOut -notmatch 'zonas m1_f4_u30_d10: .*DIFERENCIAS' -and $negOut -notmatch 'a la vista m5_f4_u60_d0 .*DIFERENCIAS') { Write-Log 'Control negativo de las zonas a la vista (C# con 6 por sesión contra lo esperado con 5): detectado' }
		else { Write-Log 'Control negativo de las zonas a la vista: NO detectado'; $failed = $true }
	}

	Write-Log '--- [3ac] Delta DELTA-v0.1: núcleo del indicador MNQDelta (C#, src\DeltaCore.cs) con eventos SINTÉTICOS + cruce con delta.py (reinicio a las 09:30 y a las 18:00 ET, en invierno y en verano, hora que retrocede, cotización sintética) + control negativo'
	$dtExe = Join-Path $build 'DeltaCheck.exe'
	$dtDir = Join-Path $build 'delta_sint'
	& $rc --ntbin $NtBin --out $dtExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
		--src (Join-Path $root 'src\MnqAmtCore.cs') --src (Join-Path $root 'src\BigTradesCore.cs') --src (Join-Path $root 'src\DeltaCore.cs') --src (Join-Path $root 'tools\DeltaCheck.cs') --focus $root 2>&1 | ForEach-Object { Write-Log "$_" }
	if ($LASTEXITCODE -ne 0) { $failed = $true }
	else {
		& $dtExe 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		$dtTool = Join-Path $root 'tools\delta.py'
		& python -I -X utf8 $dtTool --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		if (Test-Path $dtDir) { Remove-Item $dtDir -Recurse -Force }
		& python -I -X utf8 $dtTool --generar $dtDir 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		$dtCap = Join-Path $dtDir 'SYNTHETIC_delta_trades.csv'
		foreach ($m in 1, 5) {
			foreach ($mode in 0, 1) {
				$dtCs = Join-Path $dtDir "cs_m${m}_modo$mode.csv"
				$dtPy = Join-Path $dtDir "py_m${m}_modo$mode.csv"
				$dtOut = @(& $dtExe captura $dtCap $m $dtCs --modo $mode --borde 3000 2>&1)
				if ($LASTEXITCODE -ne 0) { $failed = $true }
				Write-Log "$($dtOut[0])"
				$dtOut = @(& python -I -X utf8 $dtTool --captura $dtCap --minutos $m --modo $mode --salida $dtPy 2>&1)
				if ($LASTEXITCODE -ne 0) { $failed = $true }
				$dtCross = @(& python -I -X utf8 $dtTool --cruzar $dtCs $dtPy 2>&1)
				if ($LASTEXITCODE -ne 0) { $failed = $true }
				Write-Log "    velas de $m min, modo $mode (C# contra Python): $($dtCross[-1])"
			}
		}
		# Control negativo: el C# con un modo de reinicio contra Python con el otro tiene que dar diferencias.
		$negOut = & python -I -X utf8 $dtTool --cruzar (Join-Path $dtDir 'cs_m1_modo0.csv') (Join-Path $dtDir 'py_m1_modo1.csv') 2>&1 | Out-String
		if ($negOut -match 'Resultado: DIFERENCIAS' -and $negOut -match 'cvd_') { Write-Log 'Control negativo de delta (C# con reinicio a las 09:30 y 18:00 contra Python con solo 18:00): detectado' }
		else { Write-Log 'Control negativo de delta: NO detectado'; $failed = $true }
	}

	Write-Log '--- [3ad] Divergencia (DIV-v1): CVD, pivotes, H1 y H2, divergencia y confirmación en los dos lados, carrera desde p0, AMBIGUO, SIN_RESOLVER, Wilson y Fisher con escenarios SINTÉTICOS + controles negativos'
	& python -I -X utf8 (Join-Path $root 'tools\divergencia.py') --self-test 2>&1 | ForEach-Object { Write-Log "$_" }
	if ($LASTEXITCODE -ne 0) { $failed = $true }

	Write-Log '--- [3ae] Panel de seguimiento (panel\): lectura de los CSV del bot, reglas del límite (MLL) y consistencia, saldo estimado, validación y seguridad de la API local con datos SINTÉTICOS'
	& python -X utf8 (Join-Path $root 'panel\autoprueba.py') 2>&1 | ForEach-Object { Write-Log "$_" }
	if ($LASTEXITCODE -ne 0) { $failed = $true }

	Write-Log '--- [3af] Copiador (C#, src\CopyCore.cs, 21/12): tamaño por riesgo / proporción / máximo / margen, órdenes ajenas, controles de la cuenta, espera del stop y de la posición quieta, espejo del stop y del objetivo, cierre espejo con espera, operaciones que no se copian, con escenarios SINTÉTICOS + controles negativos (núcleo alterado)'
	$cpExe = Join-Path $build 'CopyCheck.exe'
	& $rc --ntbin $NtBin --out $cpExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
		--src (Join-Path $root 'src\CopyCore.cs') --src (Join-Path $root 'tools\CopyCheck.cs') --focus $root 2>&1 | ForEach-Object { Write-Log "$_" }
	if ($LASTEXITCODE -ne 0) { $failed = $true }
	else {
		& $cpExe 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		# Controles negativos: el mismo CopyCheck contra un núcleo alterado tiene que fallar.
		$cpCore = [IO.File]::ReadAllText((Join-Path $root 'src\CopyCore.cs'), [Text.Encoding]::UTF8)
		$cpMut = @{
			'tamano_mayor'      = $cpCore.Replace('int q = Math.Min(byRisk, byRatio);', 'int q = Math.Max(byRisk, byRatio);')
			'sin_espera_cierre' = $cpCore.Replace('else if ((utc - leaderGone).TotalSeconds >= c.GraceSeconds)', 'else if (true)')
			'copia_ajenas'      = $cpCore.Replace('if (l.Foreign) {', 'if (false) {')
			'sin_posicion_quieta' = $cpCore.Replace('bool settled = (utc - lqChanged).TotalSeconds >= c.SettleSeconds;', 'bool settled = true;')
			'sigue_sin_stop'    = $cpCore.Replace('if ((utc - since).TotalSeconds >= c.WaitStopSeconds)', 'if (false)')
			'aviso_inmediato'   = $cpCore.Replace('return (utc - since).TotalSeconds >= c.GraceSeconds;', 'return true;')
		}
		$cpMutDir = Join-Path $build 'copiador_mutaciones'
		New-Item -ItemType Directory -Force $cpMutDir | Out-Null
		$cpCaught = @(); $cpEscaped = @()
		foreach ($k in ($cpMut.Keys | Sort-Object)) {
			if ($cpMut[$k] -eq $cpCore) { $cpEscaped += "$k (no se pudo aplicar)"; continue }
			$mSrc = Join-Path $cpMutDir ($k + '_CopyCore.cs'); $mExe = Join-Path $cpMutDir ($k + '.exe')
			[IO.File]::WriteAllText($mSrc, $cpMut[$k], (New-Object Text.UTF8Encoding($false)))
			& $rc --ntbin $NtBin --out $mExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
				--src $mSrc --src (Join-Path $root 'tools\CopyCheck.cs') --focus $root 2>&1 | Out-Null
			if ($LASTEXITCODE -ne 0) { $cpEscaped += "$k (no compiló)"; continue }
			& $mExe 2>&1 | Out-Null
			if ($LASTEXITCODE -eq 1) { $cpCaught += $k } else { $cpEscaped += $k }
		}
		if ($cpEscaped.Count -eq 0) { Write-Log ("Controles negativos del núcleo del copiador: " + $cpCaught.Count + " alteraciones detectadas (" + ($cpCaught -join ', ') + ')') }
		else { Write-Log ("Controles negativos del núcleo del copiador NO detectados: " + ($cpEscaped -join ', ')); $failed = $true }
	}

	Write-Log '--- [3ag] Absorción ABS-v1 (22/12): núcleo del indicador MNQAbsorcion (C#, src\AbsorcionCore.cs) con ticks SINTÉTICOS (cada condición en su borde, horario, niveles, día evaluable) + cruce con absorcion.py (señales y niveles por día; archivo entero y cortado en plena sesión) + control negativo'
	$abExe = Join-Path $build 'AbsorcionCheck.exe'
	$abDir = Join-Path $build 'absorcion_sint'
	& $rc --ntbin $NtBin --out $abExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
		--src (Join-Path $root 'src\MnqAmtCore.cs') --src (Join-Path $root 'src\AbsorcionCore.cs') --src (Join-Path $root 'tools\AbsorcionCheck.cs') --focus $root 2>&1 | ForEach-Object { Write-Log "$_" }
	if ($LASTEXITCODE -ne 0) { $failed = $true }
	else {
		& $abExe 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		$abTool = Join-Path $root 'tools\absorcion.py'
		& python -I -X utf8 $abTool --autoprueba 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		if (Test-Path $abDir) { Remove-Item $abDir -Recurse -Force }
		& python -I -X utf8 $abTool --generar $abDir 2>&1 | ForEach-Object { Write-Log "$_" }
		if ($LASTEXITCODE -ne 0) { $failed = $true }
		foreach ($case in 'SYNTHETIC_absorcion_ticks', 'SYNTHETIC_absorcion_ticks_cortado') {
			$abCap = Join-Path $abDir "$case.csv"
			$abOut = @(& $abExe ticks $abCap (Join-Path $abDir "cs_${case}_senales.csv") (Join-Path $abDir "cs_${case}_dias.csv") --borde 3000 2>&1)
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			Write-Log "$($abOut[0])"
			$abPy = @(& python -I -X utf8 $abTool --ticks $abCap --salida (Join-Path $abDir "py_${case}_senales.csv") --dias (Join-Path $abDir "py_${case}_dias.csv") 2>&1)
			if ($LASTEXITCODE -ne 0) { $failed = $true }
			foreach ($what in 'senales', 'dias') {
				$abCross = @(& python -I -X utf8 $abTool --cruzar (Join-Path $abDir "cs_${case}_$what.csv") (Join-Path $abDir "py_${case}_$what.csv") 2>&1)
				if ($LASTEXITCODE -ne 0) { $failed = $true }
				Write-Log "    $case, $what (C# contra Python): $($abCross[-1])"
			}
		}
		# Control negativo: el C# contra Python con una tolerancia de 1 U tiene que dar diferencias en la marca de nivel.
		& python -I -X utf8 $abTool --ticks (Join-Path $abDir 'SYNTHETIC_absorcion_ticks.csv') --salida (Join-Path $abDir 'py_negativo_senales.csv') --negativo 2>&1 | Out-Null
		$negOut = & python -I -X utf8 $abTool --cruzar (Join-Path $abDir 'cs_SYNTHETIC_absorcion_ticks_senales.csv') (Join-Path $abDir 'py_negativo_senales.csv') 2>&1 | Out-String
		if ($negOut -match 'Resultado: DIFERENCIAS' -and $negOut -match 'en_nivel') { Write-Log 'Control negativo de absorción (C# con tolerancia de 0,5 U contra Python con 1 U): detectado' }
		else { Write-Log 'Control negativo de absorción: NO detectado'; $failed = $true }
	}

	Write-Log '--- [3e] Reglas Lucid: pruebas SINTÉTICAS (MLL, DLL, horario ET, stops, consistencia, plantillas)'
	$lucidExe = Join-Path $build 'LucidTests.exe'
	& $rc --ntbin $NtBin --out $lucidExe --kind exe --ref "$fw\mscorlib.dll" --ref "$fw\System.dll" --ref "$fw\System.Core.dll" `
		--src (Join-Path $root 'src\LucidCore.cs') --src (Join-Path $root 'tests\LucidTests.cs') --focus $root 2>&1 | ForEach-Object { Write-Log "$_" }
	if ($LASTEXITCODE -ne 0) { $failed = $true }
	else { & $lucidExe 2>&1 | ForEach-Object { Write-Log "$_" }; if ($LASTEXITCODE -ne 0) { $failed = $true } }
	Write-Log '--- [3f] Plantillas ATM: generar en una carpeta de PRUEBA y releerlas con las clases de NinjaTrader'
	$atmTest = Join-Path $build 'atm_prueba'
	if (Test-Path $atmTest) { Remove-Item $atmTest -Recurse -Force }
	& $atmTool @(Get-AtmArgs) --dir $atmTest --escribir 2>&1 | ForEach-Object { Write-Log "$_" }
	if ($LASTEXITCODE -ne 0) { $failed = $true }
	# 21/12: las plantillas que se escriben son SIN trailing; ninguna generada puede tener Auto trail ni breakeven.
	$trailLeft = @(Get-ChildItem $atmTest -Filter 'Only*.xml' | Select-String -Pattern '<(AutoTrailStep|StopStrategy)>')
	$atmCount = @(Get-ChildItem $atmTest -Filter 'Only*.xml').Count
	if ($atmCount -ne 6 -or $trailLeft.Count -gt 0) { Write-Log "    FALLA: $atmCount plantillas Only generadas (se esperan 6) y $($trailLeft.Count) con trailing"; $failed = $true }
	else { Write-Log '    OK: 6 plantillas Only generadas, ninguna con Auto trail ni breakeven (stop fijo)' }
	Write-Log '    control: el modo con trailing (el de antes del 21/12) sigue generándose y releyéndose igual'
	$atmTestT = Join-Path $build 'atm_prueba_trailing'
	if (Test-Path $atmTestT) { Remove-Item $atmTestT -Recurse -Force }
	$tOut = @(& $atmTool @(Get-AtmArgs -ConTrailing) --dir $atmTestT --escribir 2>&1 | ForEach-Object { "$_" })
	$tCode = $LASTEXITCODE
	$tSteps = @(Get-ChildItem $atmTestT -Filter 'Only*.xml' | Select-String -Pattern '<AutoTrailStep>').Count
	if ($tCode -ne 0 -or $tSteps -ne 6) { $tOut | ForEach-Object { Write-Log "    $_" }; Write-Log "    FALLA: modo con trailing (código $tCode, $tSteps plantillas con Auto trail)"; $failed = $true }
	else { Write-Log '    OK: con trailing, 6 plantillas con Auto trail que COINCIDEN al releerlas' }
	Write-Log '    control negativo: un prefijo ajeno tiene que ser rechazado'
	$eap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'   # el error esperado sale por stderr
	$neg = @(& $atmTool --ntbin $NtBin --dir $atmTest --juego 'LucidATM;eval;250;350;5;1200' 2>&1 | ForEach-Object { "$_" })
	$negCode = $LASTEXITCODE
	$ErrorActionPreference = $eap
	$neg | ForEach-Object { Write-Log "    $_" }
	if ($negCode -ne 2) { Write-Log '    FALLA: aceptó un prefijo ajeno'; $failed = $true } else { Write-Log '    OK: prefijo ajeno rechazado' }

	Write-Log '--- [4] Precompilación externa (Roslyn de NinjaTrader; NO equivale a compilar en NinjaScript Editor)'
	# Referencias = las que figuran en el NinjaTrader.Custom.dll compilado por NinjaTrader + dependencias de System.Text.Json.
	$ntRefs = @('NinjaTrader.Core','NinjaTrader.Gui','Infralution.Localization.Wpf','SharpDX','SharpDX.Direct2D1','System.Text.Json','System.Memory',
		'System.Buffers','System.Runtime.CompilerServices.Unsafe','System.Threading.Tasks.Extensions','Microsoft.Bcl.AsyncInterfaces',
		'System.Text.Encodings.Web','System.Numerics.Vectors','System.IO.Pipelines')
	$refArgs = @()
	foreach ($n in $ntRefs) { $p = Join-Path $NtBin "$n.dll"; if (Test-Path $p) { $refArgs += @('--ref', $p) } else { Write-Log "  (referencia ausente: $n)" } }
	$excl = @('--exclude', 'NinjaTrader.Vendor.cs')   # NinjaTrader lo compila aparte (NinjaTrader.Vendor.dll)
	foreach ($f in $files) { $excl += @('--exclude', (Get-Dst $f)) }   # copias instaladas: se compilan src\ y bot\
	foreach ($l in $legacy) { $excl += @('--exclude', $l.Path) }
	& $rc --ntbin $NtBin --out (Join-Path $build 'NinjaTrader.Custom.precheck.dll') --kind dll --lang 13.0 `
		@refArgs --ref (Join-Path $custom 'NinjaTrader.Vendor.dll') --refdir $fw --refdir (Join-Path $fw 'WPF') `
		--src $custom @excl --src (Join-Path $root 'src') --src (Join-Path $root 'bot') --focus (Join-Path $root 'src') --focus (Join-Path $root 'bot') 2>&1 | ForEach-Object { Write-Log "$_" }
	if ($LASTEXITCODE -ne 0) { $failed = $true }

	Write-Log ('=== ' + $(if ($failed) { 'HAY FALLAS' } else { 'TODO OK' }) + " (registro: $log)")
	if ($failed) { exit 1 }
}
}
