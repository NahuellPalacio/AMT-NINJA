// MNQImbalance - indicador observador EXPERIMENTAL (regla IMB-v0.2.1, investigacion/orderflow/fase2/36 y 36b; integración 39 y 42).
// Dibuja zonas de desequilibrio de operaciones con LADO AGRESOR INFERIDO (no lo informa el mercado). No envía órdenes, no lee
// cuentas, no es una señal: su capacidad predictiva no está evaluada. Todo el cálculo está en ImbalanceCore.cs (contrastado
// con el prototipo Python); acá solo se leen los ticks, se dibuja y se registra.
// Guarda de contrato (ImbContract): por vencimiento, no por nombre. Solo calcula en los contratos de "Contratos permitidos"
// (de fábrica MNQ MAR27). En los vencimientos 2026-09 y 2026-12 (reservados para la investigación) y en el continuo nunca calcula
// ni registra nada. Con la fusión de contratos, los ticks de fechas anteriores al rollover del contrato (que son de OTRO contrato)
// no se procesan (ImbCalendar.ContractFrom).
// 0.2.1-exp.2 (revisión del código, 43 §1): guarda por vencimiento, filtro por rollover, registro en vivo sin huecos (cursor),
// un solo escritor con candado de archivo, reintento de escritura, captura de los ticks en vivo, marcas S, panel con fondo.
// 0.2.1-exp.3 (segunda vuelta, 43 §3): histórico de la recarga con el candado tomado sin espera, nada escribe después de
// Terminated, la fecha se mira antes de leer nada del tick, captura sin registros a medias, marcas S con valores limpios,
// marca de detención y de conexión con el adaptador, avisos que se borran, una sola excepción si la serie no da bid/ask.
// 0.2.2-exp.4 (23/12/2026, pedido del usuario: «el imbalance lo tenemos en 30seg y nosotros operamos en 1min siempre»): se admiten
// velas de 60 s y pasan a ser las de fábrica, con razón 3 en vez de 5. El motor (ImbalanceCore.cs) ya era general en el tamaño de
// vela y en la razón y no se toca; con 60 s (razón 5 y razón 3) se contrastó contra el prototipo Python en
// investigacion/imbalance-1min: 115 sesiones, iguales. La razón de fábrica se eligió SOLO por cantidad de zonas (sin mirar qué
// pasa después): en 115 sesiones, 30 s y razón 5 dan 812 zonas (mediana 6 por sesión); 60 s y razón 5, 127 (mediana 1, 41 sesiones
// sin ninguna); 60 s y razón 3, 904 (mediana 8). Las zonas de 60 s NO están medidas como señal (FLUJO-v1 midió las de 30 s y
// razón 5: sin ventaja). Cada configuración tiene su propia huella y sus propios archivos de registro.
// 0.2.3-exp.5 (23/12/2026, «las franjas de imbalance casi no se ven, hacelas más visibles»): solo dibujo. Una zona de 3 precios mide
// medio punto y en la gráfica de 1 minuto quedaba en 2 píxeles: ahora se dibuja con un alto mínimo (propiedad nueva, 10 px de
// fábrica), centrada en su franja real, con el verde más claro y el contorno más grueso. El alto dibujado NO es la franja de
// precios: la franja real es la de la etiqueta del registro (3 precios seguidos, medio punto).

#region Using declarations
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.ComponentModel.DataAnnotations;
using System.Globalization;
using System.IO;
using System.Text;
using System.Windows.Media;
using System.Xml.Serialization;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.Gui;
using NinjaTrader.Gui.Chart;
using NinjaTrader.Gui.Tools;
using NinjaTrader.NinjaScript.DrawingTools;
using MnqAmt.Core;
using MnqAmt.Imbalance;
#endregion

// This namespace holds indicators in this folder and is required. Do not change it.
namespace NinjaTrader.NinjaScript.Indicators
{
	public class MNQImbalance : Indicator
	{
		public const string ImbVersion = "0.2.3-exp.5";   // 0.2.2-exp.4 (23/12/2026): velas de 60 s habilitadas y de fábrica, con razón 3; 0.2.3-exp.5: franjas más visibles (alto mínimo en pantalla, verde más claro); el motor no cambia
		private const string LogHeaderVivo = "# MNQImbalance · columnas: recepcion_utc,tipo,... · Z: id,lado,lo,hi,niveles,razon,vol_apilado,vol_negociado,den_cero,saltados,t_f,vmin,solapa · E: id,estado,hora · S: evento,detalle · horas t_f y E en unidades de 100 ns de la hora de NinjaTrader; lo y hi en ticks; lado agresor INFERIDO";
		private const string LogHeaderHist = "# MNQImbalance · columnas: carga,tipo,... · Z: id,lado,lo,hi,niveles,razon,vol_apilado,vol_negociado,den_cero,saltados,t_f,vmin,solapa · E: id,estado,hora · carga = hora UTC de la carga + instancia; lado agresor INFERIDO";
		private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");
		private static readonly TimeSpan LockRetry = TimeSpan.FromSeconds(10);
		private static readonly TimeSpan CaptureFlush = TimeSpan.FromSeconds(5);

		// Todo lo que sigue se toca con "sync" tomado (hilo de datos y OnStateChange); OnRender lo lee con el mismo candado.
		private readonly object sync = new object();
		private ImbConfig cfg;
		private ImbSessionDriver driver;
		private ImbCalendar calendar;
		private readonly ImbLogCursor cursor = new ImbLogCursor();
		private readonly ImbFileLock fileLock = new ImbFileLock();
		private readonly ImbTickCapture capture = new ImbTickCapture();
		private string captureDate;
		private TimeZoneInfo ntTz;
		private double tickSize;
		private long lastIndex = -1;
		private bool blocked;
		private string blockReason;
		private bool halted;
		private int failures;
		private string lastError;
		private string vivoPath, histPath, statePath, lockPath, capturePrefix;
		private bool logTakenByOther;
		private DateTime lastLockTry = DateTime.MinValue;
		private string writeError;
		private readonly List<string> pendingS = new List<string>();
		private string instanceId = "";
		private bool playback;
		private bool live;                         // ya pasó la transición: base del registro en vivo fijada
		private bool terminated;                   // Terminated empezó: nada más toma el candado ni escribe (43, N2)
		private bool quoteReadFailed;              // la serie no da bid/ask: todo sin lado, sin una excepción por tick (43, N9)
		private string histMark = "no";            // marca de la carga cuyo histórico se escribió (43, N1)
		private string renderError;
		private string hoursName = "?";
		private string expiryLabel = "?";
		private DateTime contractFrom = DateTime.MinValue;
		private DateTime lastStatus = DateTime.MinValue, lastFlush = DateTime.MinValue;
		private long lastTickTime;                 // hora (NT) del último tick procesado: hasta ahí se extienden las zonas vivas
		private long prevT = long.MinValue, backwards, noQuote, quoteErrors, processed;
		private readonly System.Diagnostics.Stopwatch procWatch = new System.Diagnostics.Stopwatch();
		private readonly Dictionary<string, long> srcCount = new Dictionary<string, long>();

		// El renglón de nombres de NinjaTrader se dibuja por encima de todo: así el rótulo del lado inferido queda siempre visible.
		public override string DisplayName { get { return "MNQImbalance (experimental · lado agresor INFERIDO)"; } }

		protected override void OnStateChange()
		{
			if (State == State.SetDefaults)
			{
				Description = "Zonas de desequilibrio de operaciones (IMB-v0.2.1, experimental). Lado agresor INFERIDO de la cotización. Solo observa: sin órdenes.";
				Name = "MNQImbalance";
				Calculate = Calculate.OnEachTick;
				IsOverlay = true;
				DisplayInDataBox = false;
				DrawOnPricePanel = true;
				PaintPriceMarkers = false;
				IsSuspendedWhileInactive = false;
				BarSeconds = 60;
				Ratio = 3;                  // con velas de 60 s la razón 5 deja 1 zona por sesión (mediana); la 3, unas 8, y es la de la huella
				VminK = 2;
				Stack = 3;
				FilterF1 = true;
				FilterF2 = false;
				ExpiryMinutes = 30;
				SessionsToDraw = 2;
				FontSize = 10;
				PanelPosition = TextPosition.TopLeft;
				BehindBars = true;
				MinZonePixels = 10;
				AllowedContracts = "MNQ MAR27";
				WriteLog = true;
			}
			else if (State == State.Configure)
			{
				AddDataSeries(BarsPeriodType.Tick, 1);
			}
			else if (State == State.DataLoaded)
			{
				lock (sync)
				{
					try { Setup(); }
					catch (Exception ex)
					{
						lastError = "inicio: " + ex.Message;
						halted = true;
					}
				}
			}
			else if (State == State.Historical)
			{
				if (BehindBars)
					SetZOrder(-1);                         // detrás de las velas, como MNQBigTrades
			}
			else if (State == State.Transition)
			{
				lock (sync)
				{
					if (driver != null && !halted && !blocked && !terminated)
					{
						// El candado se intenta directo, sin la espera de 10 s: en una recarga la instancia vieja puede haberlo
						// soltado recién (43, N1). Si igual lo tiene otra, queda la marca S "sin_historico" y el aviso.
						bool own = lockPath != null && fileLock.TryAcquire(lockPath);
						if (own) { logTakenByOther = false; WriteHistorical(); }
						else if (lockPath != null) { logTakenByOther = true; lastLockTry = DateTime.UtcNow; }
						cursor.Baseline(driver);               // histórico (hasta acá) ∪ vivo (desde acá) = todo, sin repetidos
						live = true;
						AddS("inicio", "version=" + ImbVersion + ";huella=" + cfg.Hash() + ";instancia=" + instanceId + ";playback=" + (playback ? "1" : "0")
							+ ";plantilla=" + V(hoursName) + ";contrato_desde=" + (contractFrom == DateTime.MinValue ? "?" : contractFrom.ToString("yyyy-MM-dd", Inv))
							+ ";historico=" + V(histMark));
						if (!own && lockPath != null) AddS("sin_historico", "motivo=registro_de_otra_instancia");
						FlushLive();
					}
				}
				WriteStatus();
			}
			else if (State == State.Realtime)
			{
				lock (sync)
				{
					if (live && !terminated)
					{
						AddS("tiempo_real", "fuente=" + (playback ? "RT_PLAYBACK" : "RT_LIVE"));
						FlushLive();
					}
				}
			}
			else if (State == State.Terminated)
			{
				// Todo dentro del candado y en este orden: "fin", estado final y recién después nada más puede escribir (43, N2).
				lock (sync)
				{
					if (live)
					{
						AddS("fin", "instancia=" + instanceId + ";ticks_capturados=" + capture.Written.ToString(Inv));
						FlushLive();
					}
					live = false;
					capture.Dispose();
					WriteStatus();
					terminated = true;
					fileLock.Dispose();
				}
			}
		}

		private void Setup()
		{
			ntTz = Core.Globals.GeneralOptions.TimeZoneInfo;
			MasterInstrument mi = Instrument.MasterInstrument;
			tickSize = mi.TickSize;
			playback = Connection.PlaybackConnection != null;
			hoursName = Bars.TradingHours != null ? Bars.TradingHours.Name : "?";
			expiryLabel = Instrument.Expiry.ToString("yyyy-MM", Inv);
			instanceId = Guid.NewGuid().ToString("N").Substring(0, 8);
			cfg = new ImbConfig();
			cfg.BarSeconds = BarSeconds;
			cfg.Ratio = Ratio;
			cfg.Vmin = "K" + VminK.ToString(Inv);
			cfg.Stack = Stack;
			cfg.F1 = FilterF1;
			cfg.F2 = FilterF2;
			cfg.ExpirySeconds = ExpiryMinutes * 60;
			blocked = false;
			if (BarSeconds != 15 && BarSeconds != 30 && BarSeconds != 60)
				Block("velas de " + BarSeconds.ToString(Inv) + " s: solo 15, 30 o 60");
			string why = ImbContract.Check(mi.Name, Instrument.FullName, Instrument.Expiry.Year, Instrument.Expiry.Month, AllowedContracts);
			if (why != null)
				Block(why);
			if (!blocked)
			{
				contractFrom = FindContractFrom(mi);
				if (contractFrom == DateTime.MinValue)
					Block("sin fecha de rollover del contrato: no se puede separar del contrato anterior");
			}
			calendar = new ImbCalendar(SessionClock.FindNewYork(), ntTz);
			calendar.ContractFrom = contractFrom;
			driver = new ImbSessionDriver(cfg, new List<ImbSessionDriver.Window>());
			if (WriteLog && !blocked)
			{
				string defaultDir = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", "captures");
				string configPath = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", CaptureFolder.ConfigFileName);
				string origin;
				string dir = CaptureFolder.Resolve(File.Exists(configPath) ? File.ReadAllText(configPath) : null, defaultDir, Directory.Exists, out origin);
				Directory.CreateDirectory(dir);
				string baseName = Path.Combine(dir, "imbalance_" + FileName(Instrument.FullName) + "_" + cfg.Hash() + (playback ? "_playback" : ""));
				vivoPath = baseName + "_vivo.csv";
				histPath = baseName + "_historico.csv";
				statePath = baseName + "_estado.txt";
				lockPath = baseName + ".lock";
				capturePrefix = baseName + "_ticks_";
				OwnsLog();
			}
		}

		private void Block(string why)
		{
			if (!blocked) blockReason = why;
			blocked = true;
		}

		/// <summary>Primera fecha operativa en que este contrato es el principal (rollover de NinjaTrader); MinValue si no se sabe o es el continuo.</summary>
		private DateTime FindContractFrom(MasterInstrument mi)
		{
			try
			{
				if (mi.RolloverCollection == null || Instrument.FullName.Contains("##"))
					return DateTime.MinValue;
				foreach (Rollover r in mi.RolloverCollection)
					if (r.ContractMonth.Year == Instrument.Expiry.Year && r.ContractMonth.Month == Instrument.Expiry.Month)
						return r.Date.Date;
			}
			catch (Exception) { }
			return DateTime.MinValue;
		}

		private static string FileName(string text)
		{
			string s = text.Replace(' ', '_').Replace('#', 'X');
			foreach (char c in Path.GetInvalidFileNameChars()) s = s.Replace(c, '_');
			return s;
		}

		/// <summary>Un valor dentro del detalle de una marca S ("clave=valor;clave=valor"): sin separadores ni saltos.</summary>
		private static string V(string s)
		{
			return (s ?? "").Replace(',', ' ').Replace(';', ' ').Replace('=', ' ').Replace('\r', ' ').Replace('\n', ' ');
		}

		#region Datos (hilo de datos)
		protected override void OnBarUpdate()
		{
			if (driver == null || BarsInProgress != 1 || halted || blocked || terminated)
				return;
			try
			{
				OnTicks();
				if (failures > 0) { failures = 0; lastError = null; }
			}
			catch (Exception ex)
			{
				lock (sync)
				{
					lastError = ex.Message;
					if (++failures >= 50 && !halted)
					{
						halted = true;
						lastError = "detenido tras 50 errores seguidos: " + ex.Message;
						AddS("detenido", "error=" + V(ex.Message));           // la sesión queda incompleta (43, N6)
						FlushLive();
					}
				}
				if (halted) WriteStatus();
			}
		}

		private void OnTicks()
		{
			NinjaTrader.Data.Bars tb = BarsArray[1];
			int cur = CurrentBars[1];
			if (cur < 0) return;
			bool rt = State == State.Realtime;
			bool tr = State == State.Transition;
			string src = rt ? (playback ? "RT_PLAYBACK" : "RT_LIVE") : (tr ? "TRANSITION" : "HIST_TICKBAR");
			lock (sync)
			{
				if (terminated) return;
				procWatch.Start();
				try
				{
					for (long i = lastIndex + 1; i <= cur; i++)
					{
						int k = (int)i;
						long t = tb.GetTime(k).Ticks;
						long v = tb.GetVolume(k);
						if (v <= 0) continue;
						// Primero la fecha: un tick de una fecha anterior al rollover es de OTRO contrato (fusión de NinjaTrader) y no
						// se lee más, ni para los contadores (43, B2 y N3).
						if (!calendar.Admit(driver.Windows, t)) continue;
						long p = (long)Math.Round(tb.GetClose(k) / tickSize);
						double bid = double.NaN, ask = double.NaN;
						if (!quoteReadFailed)
						{
							try { bid = tb.GetBid(k); ask = tb.GetAsk(k); }
							catch (Exception) { quoteReadFailed = true; bid = double.NaN; ask = double.NaN; }   // como MNQFootprint: sigue sin lado
						}
						if (quoteReadFailed) quoteErrors++;
						long b = double.IsNaN(bid) ? long.MaxValue : (long)Math.Round(bid / tickSize);
						long a = double.IsNaN(ask) ? long.MinValue : (long)Math.Round(ask / tickSize);   // bid >= ask -> sin lado (FP-v0.1)
						if (t < prevT) backwards++;                                                    // se informa; el núcleo sigue la regla del prototipo
						prevT = t;
						if (b >= a) noQuote++;
						if (live) Capture(t, p, v, b, a, rt ? (byte)1 : (byte)2);
						driver.OnTick(t, p, v, b, a);
						System.Threading.Interlocked.Exchange(ref lastTickTime, t);
						processed++;
						long n;
						srcCount.TryGetValue(src, out n);
						srcCount[src] = n + 1;
					}
					lastIndex = cur;
					if (live) FlushLive();
				}
				finally { procWatch.Stop(); }
			}
			if ((rt || tr) && (DateTime.UtcNow - lastStatus).TotalSeconds >= 60) WriteStatus();
		}

		/// <summary>Marca S de conexión: una pérdida de datos en vivo hace incompleta la sesión (39 §11).</summary>
		/// Como MNQDataProbe: tipo de adaptador y si sirve a este instrumento; nunca Options.Name, que es el nombre que el usuario le
		/// puso a la conexión y puede contener datos de la cuenta (43, N7).
		protected override void OnConnectionStatusUpdate(ConnectionStatusEventArgs e)
		{
			if (e == null || e.Connection == null) return;
			string provider = "?", relevant = "?";
			try
			{
				Connection c = e.Connection;
				if (c.Options != null) provider = c.Options.Provider.ToString() + "/" + c.Options.GetType().Name;
				relevant = c.InstrumentTypes != null && System.Linq.Enumerable.Contains(c.InstrumentTypes, Instrument.MasterInstrument.InstrumentType) ? "1" : "0";
			}
			catch (Exception) { }
			lock (sync)
			{
				if (!live || terminated) return;
				AddS("conexion", "proveedor=" + V(provider) + ";sirve_al_instrumento=" + relevant + ";estado=" + e.Status.ToString() + ";precios=" + e.PriceStatus.ToString()
					+ ";estado_antes=" + e.PreviousStatus.ToString() + ";precios_antes=" + e.PreviousPriceStatus.ToString());
				FlushLive();
			}
		}
		#endregion

		#region Registro (con "sync" tomado)
		/// <summary>
		/// Un solo escritor por instrumento, configuración y modo (vivo o reproducción), con el candado de archivo del proyecto
		/// (como MNQBigTrades). Cubre los cuatro archivos. Sin candado se reintenta cada 10 s; si se toma tarde, lo anterior de esta
		/// instancia no se escribe y queda la marca S "toma_registro" (la sesión cuenta como incompleta).
		/// </summary>
		private bool OwnsLog()
		{
			if (terminated || lockPath == null) return false;
			if (fileLock.Held) return true;
			if (logTakenByOther && DateTime.UtcNow - lastLockTry < LockRetry) return false;
			lastLockTry = DateTime.UtcNow;
			if (!fileLock.TryAcquire(lockPath)) { logTakenByOther = true; return false; }
			bool late = logTakenByOther;
			logTakenByOther = false;
			if (late && live)
			{
				cursor.Baseline(driver);
				captureDate = null;
				AddS("toma_registro", "otra instancia soltó el registro; lo anterior de esta instancia no se escribió");
			}
			return true;
		}

		/// <summary>Marca S: el detalle es "clave=valor;clave=valor" con los valores ya pasados por V (43, N5).</summary>
		private void AddS(string evento, string detalle)
		{
			string d = (detalle ?? "").Replace(',', ' ').Replace('\r', ' ').Replace('\n', ' ');
			pendingS.Add(DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ss.fffffffZ", Inv) + ",S," + evento + "," + d);
		}

		/// <summary>Captura del tick en el archivo binario de su fecha (solo dentro de la ventana noche + RTH, y solo el dueño del registro).</summary>
		private void Capture(long t, long p, long v, long b, long a, byte src)
		{
			List<ImbSessionDriver.Window> ws = driver.Windows;
			if (ws.Count == 0 || capturePrefix == null) return;
			ImbSessionDriver.Window w = ws[ws.Count - 1];
			if (t < w.NightStart || t >= w.End) return;
			if (captureDate != w.Date)
			{
				capture.Dispose();
				captureDate = w.Date;
				if (!OwnsLog()) return;
				if (!capture.Open(capturePrefix + w.Date + ".bin"))
					AddS("captura_error", "fecha=" + w.Date + ";error=" + V(capture.Error));
				else if (capture.Truncated > 0)
					AddS("captura_recortada", "fecha=" + w.Date + ";bytes=" + capture.Truncated.ToString(Inv));   // registro a medias de una caída (43, N4)
			}
			if (!capture.IsOpen) return;
			try { capture.Add(t, p, v, b, a, src); }
			catch (Exception ex)
			{
				capture.Error = ex.Message;
				capture.Dispose();
				AddS("captura_error", "fecha=" + w.Date + ";error=" + V(ex.Message));
			}
		}

		/// <summary>Escribe lo nuevo del cursor y las marcas S; el cursor avanza solo si la escritura salió bien (si no, reintenta).</summary>
		private void FlushLive()
		{
			if (terminated || !live || driver == null || !OwnsLog() || vivoPath == null) return;
			if (capture.IsOpen && DateTime.UtcNow - lastFlush >= CaptureFlush)
			{
				lastFlush = DateTime.UtcNow;
				try { capture.Flush(); }
				catch (Exception ex) { capture.Error = ex.Message; capture.Dispose(); AddS("captura_error", "fecha=" + (captureDate ?? "?") + ";error=" + V(ex.Message)); }
			}
			List<ImbZone> zs = new List<ImbZone>();
			List<ImbEvent> es = new List<ImbEvent>();
			ImbLogCursor.Mark m = cursor.Pending(driver, zs, es);
			if (zs.Count == 0 && es.Count == 0 && pendingS.Count == 0) { cursor.Commit(m); return; }
			StringBuilder sb = new StringBuilder();
			string recv = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ss.fffffffZ", Inv);
			foreach (string s in pendingS) sb.Append(s).Append("\r\n");
			foreach (ImbZone z in zs) sb.Append(recv).Append(',').Append(ZoneLine(z)).Append("\r\n");
			foreach (ImbEvent e in es) sb.Append(recv).Append(',').Append(EventLine(e)).Append("\r\n");
			try
			{
				bool fresh = !File.Exists(vivoPath) || new FileInfo(vivoPath).Length == 0;
				File.AppendAllText(vivoPath, (fresh ? LogHeaderVivo + "\r\n" : string.Empty) + sb.ToString(), new UTF8Encoding(false));
				cursor.Commit(m);
				pendingS.Clear();
				writeError = null;
			}
			catch (Exception ex)
			{
				writeError = "registro en vivo: " + ex.Message + " (se reintenta)";
			}
		}

		private static string ZoneLine(ImbZone z)
		{
			return string.Join(",", new string[] { "Z", z.Id, z.Side.ToString(Inv), z.Lo.ToString(Inv), z.Hi.ToString(Inv), z.Levels.ToString(Inv),
				z.RatioDen == 0 ? "inf" : z.RatioNum.ToString(Inv) + "/" + z.RatioDen.ToString(Inv), z.StackVolume.ToString(Inv), z.TradedVolume.ToString(Inv),
				z.ZeroDen.ToString(Inv), z.Skipped.ToString(Inv), z.Tf.ToString(Inv), z.Vmin.ToString(Inv), z.Overlap.ToString(Inv) });
		}

		private static string EventLine(ImbEvent e)
		{
			return "E," + e.ZoneId + "," + e.State + "," + e.Time.ToString(Inv);
		}

		private void WriteHistorical()
		{
			if (histPath == null || driver == null) return;
			try
			{
				StringBuilder sb = new StringBuilder();
				string load = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ss.fffZ", Inv) + "/" + instanceId;
				List<ImbEngine> all = new List<ImbEngine>(driver.Finished);
				if (driver.Current != null) all.Add(driver.Current);
				foreach (ImbEngine e in all)
				{
					foreach (ImbZone z in e.Zones) sb.Append(load).Append(',').Append(ZoneLine(z)).Append("\r\n");
					foreach (ImbEvent ev in e.Events) sb.Append(load).Append(',').Append(EventLine(ev)).Append("\r\n");
				}
				bool fresh = !File.Exists(histPath) || new FileInfo(histPath).Length == 0;
				File.AppendAllText(histPath, (fresh ? LogHeaderHist + "\r\n" : string.Empty) + sb.ToString(), new UTF8Encoding(false));
				histMark = load;
			}
			catch (Exception ex)
			{
				writeError = "registro histórico: " + ex.Message;
				AddS("sin_historico", "motivo=error_de_escritura;error=" + V(ex.Message));
			}
		}

		private void WriteStatus()
		{
			lastStatus = DateTime.UtcNow;
			string text, path;
			lock (sync)
			{
				path = statePath;
				if (terminated || path == null || cfg == null || !OwnsLog()) return;
				StringBuilder sb = new StringBuilder();
				sb.Append("version=").Append(ImbVersion).Append("\r\nescrito_utc=").Append(DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ", Inv));
				sb.Append("\r\nconfiguracion=").Append(cfg.Canonical()).Append("\r\nhuella=").Append(cfg.Hash());
				sb.Append("\r\ninstrumento=").Append(Instrument != null ? Instrument.FullName : "").Append("\r\nvencimiento=").Append(expiryLabel);
				sb.Append("\r\ncontrato_desde=").Append(contractFrom == DateTime.MinValue ? "?" : contractFrom.ToString("yyyy-MM-dd", Inv));
				sb.Append("\r\nplantilla=").Append(hoursName).Append("\r\nplayback=").Append(playback ? "1" : "0").Append("\r\ninstancia=").Append(instanceId);
				sb.Append("\r\nbloqueado=").Append(blocked ? blockReason : "no");
				foreach (KeyValuePair<string, long> kv in srcCount) sb.Append("\r\nticks_").Append(kv.Key).Append('=').Append(kv.Value.ToString(Inv));
				sb.Append("\r\nticks_antes_del_contrato=").Append(calendar != null ? calendar.BeforeContract.ToString(Inv) : "0");
				sb.Append("\r\nticks_hora_atras=").Append(backwards.ToString(Inv)).Append("\r\nticks_sin_cotizacion=").Append(noQuote.ToString(Inv));
				sb.Append("\r\ncotizacion=").Append(quoteReadFailed ? "la serie no da bid/ask: todo sin lado" : "ok").Append("\r\nticks_sin_lectura_de_cotizacion=").Append(quoteErrors.ToString(Inv));
				sb.Append("\r\nhistorico_escrito=").Append(histMark);
				sb.Append("\r\ncaptura=").Append(capture.FilePath ?? "").Append("\r\ncaptura_registros=").Append(capture.Written.ToString(Inv))
					.Append("\r\ncaptura_recortada_bytes=").Append(capture.Truncated.ToString(Inv)).Append("\r\ncaptura_error=").Append(capture.Error ?? "");
				ImbEngine e = driver != null ? driver.Current : null;
				if (e != null)
					sb.Append("\r\nfecha=").Append(driver.CurrentDate).Append("\r\ninicio=").Append(e.IsOpen ? e.InitState : "noche_en_curso")
						.Append("\r\nvelas_nocturnas=").Append((e.IsOpen ? e.NightBars : e.NightBarsSoFar).ToString(Inv))
						.Append("\r\nvmin_inicial=").Append(e.VminInitial.ToString(Inv)).Append("\r\nvmin_vigente=").Append(e.VminNow.ToString(Inv))
						.Append("\r\nvelas_suprimidas=").Append(e.Suppressed.ToString(Inv)).Append("\r\nzonas=").Append(e.Zones.Count.ToString(Inv));
				if (driver != null && driver.MaxNightGap.Count > 0)
					sb.Append("\r\nhueco_noche_max_s=").Append(driver.MaxNightGap[driver.MaxNightGap.Count - 1].ToString("0.000", Inv));
				sb.Append("\r\nsesiones_cerradas=").Append(driver != null ? driver.Finished.Count.ToString(Inv) : "0");
				sb.Append("\r\nticks_procesados=").Append(processed.ToString(Inv)).Append("\r\nproceso_ms=").Append(procWatch.ElapsedMilliseconds.ToString(Inv));
				sb.Append("\r\nescritura=").Append(writeError ?? "ok").Append("\r\nerror=").Append(lastError ?? "").Append("\r\n");
				text = sb.ToString();
			}
			try { File.WriteAllText(path, text, new UTF8Encoding(false)); }
			catch (Exception ex) { lock (sync) { writeError = "estado: " + ex.Message; } }
		}
		#endregion

		#region Dibujo (hilo de la gráfica)
		private sealed class Shape { public ImbZone Z; public long Touch = -1; public long EndTime = -1; public string EndState; }

		protected override void OnRender(ChartControl chartControl, ChartScale chartScale)
		{
			base.OnRender(chartControl, chartScale);
			if (IsInHitTest || ChartBars == null || ChartPanel == null || RenderTarget == null) return;
			try
			{
				Render(chartControl, chartScale);
				if (renderError != null) lock (sync) { renderError = null; }
			}
			catch (Exception ex) { lock (sync) { renderError = ex.Message; } }
		}

		private string StatusText()
		{
			if (halted) return "DETENIDO: " + (lastError ?? "");
			if (blocked) return blockReason;
			if (driver == null) return "iniciando";
			string s;
			ImbEngine c = driver.Current;
			if (c == null)
				s = driver.Windows.Count == 0 && calendar != null && calendar.BeforeContract > 0
					? "sin cálculo antes del " + contractFrom.ToString("dd/MM/yyyy", Inv) + " (fechas de otro contrato)"
					: "fuera de la sesión";
			else if (!c.IsOpen)
				s = "noche en curso: " + c.NightBarsSoFar.ToString(Inv) + " velas (el Vmin se fija a las 09:30 ET)";
			else
			{
				long vm = c.VminNow;
				string vmin = vm > 0 ? "Vmin " + vm.ToString(Inv) : "Vmin en espera de 20 velas de la RTH";
				if (c.InitState == "INICIADO") s = vmin + " · iniciado con la noche (" + c.NightBars.ToString(Inv) + " velas)";
				else if (c.InitState == "PARCIAL") s = vmin + " · inicio parcial (" + c.NightBars.ToString(Inv) + " velas nocturnas)";
				else if (c.InitState == "SIN_INICIAR")
					s = vmin + (c.NightBars == 0 ? " · sin velas nocturnas (¿plantilla de horario sin la noche?)" : " · sin inicio nocturno (faltan datos)");
				else s = vmin;
			}
			if (writeError != null) s += " · " + writeError;
			else if (logTakenByOther) s += " · registro: lo escribe otra instancia";
			if (live && lockPath != null && histMark == "no") s += " · sin registro del histórico de esta carga";
			if (quoteReadFailed) s += " · la serie no da bid/ask: todo sin lado";
			if (capture.Error != null) s += " · captura: " + capture.Error;
			if (lastError != null) s += " · error: " + lastError;
			if (renderError != null) s += " · dibujo: " + renderError;
			return s;
		}

		private List<Shape> Snapshot(out string header)
		{
			List<Shape> outp = new List<Shape>();
			lock (sync)
			{
				header = "Imbalance " + (BarSeconds == 60 ? "1 min" : BarSeconds.ToString(Inv) + " s") + " (experimental) · lado agresor INFERIDO (no lo informa el mercado) · " + StatusText();
				if (driver == null || halted || blocked) return outp;
				List<ImbEngine> engs = new List<ImbEngine>();
				foreach (ImbEngine e in driver.Finished) if (e.TicksSeen > 0) engs.Add(e);
				if (driver.Current != null && driver.Current.TicksSeen > 0) engs.Add(driver.Current);
				if (engs.Count > SessionsToDraw) engs.RemoveRange(0, engs.Count - SessionsToDraw);
				foreach (ImbEngine e in engs)
				{
					Dictionary<string, Shape> byId = new Dictionary<string, Shape>();
					foreach (ImbZone z in e.Zones) { Shape s = new Shape(); s.Z = z; byId[z.Id] = s; outp.Add(s); }
					foreach (ImbEvent ev in e.Events)
					{
						Shape s;
						if (!byId.TryGetValue(ev.ZoneId, out s)) continue;
						if (ev.State == "TOCADA") s.Touch = ev.Time;
						else if (ev.State != "ACTIVA") { s.EndTime = ev.Time; s.EndState = ev.State; }
					}
				}
			}
			return outp;
		}

		private static SharpDX.Color4 ToColor4(Brush brush, SharpDX.Color4 fallback, float alpha)
		{
			try
			{
				SolidColorBrush s = brush as SolidColorBrush;
				if (s == null) return fallback;
				Color c = s.Color;
				return new SharpDX.Color4(c.R / 255f, c.G / 255f, c.B / 255f, alpha);
			}
			catch (Exception) { return fallback; }
		}

		private void Render(ChartControl cc, ChartScale scale)
		{
			string header;
			List<Shape> shapes = Snapshot(out header);
			float left = ChartPanel.X, top = ChartPanel.Y, right = ChartPanel.X + ChartPanel.W, bottom = ChartPanel.Y + ChartPanel.H;
			SharpDX.Color4 green = new SharpDX.Color4(0f, 0xc8 / 255f, 0x53 / 255f, 1f), red = new SharpDX.Color4(0xec / 255f, 0x46 / 255f, 0x47 / 255f, 1f);
			SharpDX.Color4 ink = ToColor4(cc.Properties.ChartText, new SharpDX.Color4(0.10f, 0.10f, 0.10f, 1f), 1f);
			SharpDX.Color4 paper = ToColor4(cc.Properties.ChartBackground, new SharpDX.Color4(1f, 1f, 1f, 1f), 0.92f);
			SharpDX.Color4 grey = new SharpDX.Color4(0.61f, 0.61f, 0.61f, 1f);
			var panelRect = new SharpDX.RectangleF(left, top, right - left, bottom - top);
			using (var bGreen = new SharpDX.Direct2D1.SolidColorBrush(RenderTarget, green))
			using (var bRed = new SharpDX.Direct2D1.SolidColorBrush(RenderTarget, red))
			using (var bInk = new SharpDX.Direct2D1.SolidColorBrush(RenderTarget, ink))
			using (var bPaper = new SharpDX.Direct2D1.SolidColorBrush(RenderTarget, paper))
			using (var bGrey = new SharpDX.Direct2D1.SolidColorBrush(RenderTarget, grey))
			using (var bWhite = new SharpDX.Direct2D1.SolidColorBrush(RenderTarget, new SharpDX.Color4(1f, 1f, 1f, 1f)))
			using (var fmt = new SharpDX.DirectWrite.TextFormat(Core.Globals.DirectWriteFactory, "Segoe UI", (float)FontSize * 96f / 72f))
			{
				RenderTarget.PushAxisAlignedClip(panelRect, SharpDX.Direct2D1.AntialiasMode.Aliased);
				try
				{
					long nowTicks = System.Threading.Interlocked.Read(ref lastTickTime);
					float fh = (float)FontSize * 96f / 72f;
					List<SharpDX.RectangleF> labels = new List<SharpDX.RectangleF>();
					foreach (Shape s in shapes)
					{
						ImbZone z = s.Z;
						float x0 = cc.GetXByTime(new DateTime(z.Tf));
						long endT = s.EndTime >= 0 ? s.EndTime : nowTicks;
						float x1 = cc.GetXByTime(new DateTime(Math.Max(z.Tf, endT)));
						if (x1 < left || x0 > right) continue;
						float yTop = scale.GetYByValue((z.Hi + 0.5) * tickSize), yBot = scale.GetYByValue((z.Lo - 0.5) * tickSize);
						if (yBot < top || yTop > bottom) continue;                                   // fuera del panel: no se dibuja sobre otro
						float minH = Math.Max(2f, (float)MinZonePixels);                              // alto mínimo en pantalla: una franja de medio punto no se vería
						if (yBot - yTop < minH) { float mid = (yTop + yBot) / 2f; yTop = mid - minH / 2f; yBot = mid + minH / 2f; }
						var col = z.Side == 1 ? bGreen : bRed;
						float xt = s.Touch >= 0 ? cc.GetXByTime(new DateTime(s.Touch)) : x1;
						float v0 = Math.Max(x0, left - 2f), vt = Math.Min(xt, right + 2f), v1 = Math.Min(x1, right + 2f);   // solo la parte visible
						if (vt > v0)
						{
							var r = new SharpDX.RectangleF(v0, yTop, vt - v0, yBot - yTop);
							RenderTarget.FillRectangle(r, col);
							Hatch(r, z.Side, bWhite);
						}
						if (s.Touch >= 0 && v1 > Math.Max(xt, v0))
						{
							float a0 = Math.Max(xt, v0);
							var r2 = new SharpDX.RectangleF(a0, yTop, v1 - a0, yBot - yTop);
							RenderTarget.DrawRectangle(r2, col, 1.5f);
							Hatch(r2, z.Side, col);
						}
						if (x0 >= left) RenderTarget.DrawLine(new SharpDX.Vector2(x0, yTop), new SharpDX.Vector2(x0, yBot), bInk, 1.5f);   // formación
						float xg = Math.Max(x0, left + 14f);                                         // ▲/▼ en el borde visible si la zona viene de antes
						RenderTarget.DrawText(z.Side == 1 ? "▲" : "▼", fmt, new SharpDX.RectangleF(xg - 13f, (yTop + yBot) / 2f - fh / 2f - 2f, 13f, fh + 4f), bInk);
						if (s.EndState == "MITIGADA" && x1 <= right)
							RenderTarget.DrawText("✕", fmt, new SharpDX.RectangleF(x1 - 5f, (yTop + yBot) / 2f - fh / 2f - 2f, 13f, fh + 4f), bInk);
						else if (s.EndState == "VENCIDA" && x1 <= right)
							RenderTarget.DrawLine(new SharpDX.Vector2(x1, yTop - 3f), new SharpDX.Vector2(x1, yBot + 3f), bGrey, 2f);
						string ratio = z.RatioDen == 0 ? "∞" : ((double)z.RatioNum / z.RatioDen).ToString("0.0", Ar) + "x";
						string text = (z.Side == 1 ? "▲ " : "▼ ") + ratio + " · " + z.StackVolume.ToString(Inv);
						var lr = new SharpDX.RectangleF(xg + 3f, yTop - fh - 6f, 120f, fh + 4f);
						int tries = 0;
						while (tries++ < 6 && labels.Exists(o => o.Intersects(lr))) lr.Y -= fh + 2f;
						labels.Add(lr);
						RenderTarget.DrawText(text, fmt, lr, bInk);
					}
					DrawHeader(header, fmt, bInk, bPaper, left, top, right - left, bottom - top);
				}
				finally { RenderTarget.PopAxisAlignedClip(); }
			}
		}

		private void DrawHeader(string text, SharpDX.DirectWrite.TextFormat fmt, SharpDX.Direct2D1.Brush fg, SharpDX.Direct2D1.Brush bg, float left, float top, float width, float height)
		{
			using (var layout = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, text, fmt, Math.Max(160f, width - 24f), Math.Max(40f, height)))
			{
				float w = layout.Metrics.Width, h = layout.Metrics.Height, x, y;
				switch (PanelPosition)
				{
					case TextPosition.TopLeft: x = left + 8; y = top + 26; break;       // debajo del renglón de nombres de los indicadores
					case TextPosition.TopRight: x = left + width - w - 12; y = top + 8; break;
					case TextPosition.BottomLeft: x = left + 8; y = top + height - h - 10; break;
					case TextPosition.Center: x = left + (width - w) / 2; y = top + (height - h) / 2; break;
					default: x = left + width - w - 12; y = top + height - h - 10; break;
				}
				RenderTarget.FillRectangle(new SharpDX.RectangleF(x - 5, y - 3, w + 10, h + 6), bg);
				RenderTarget.DrawTextLayout(new SharpDX.Vector2(x, y), layout, fg);
			}
		}

		private void Hatch(SharpDX.RectangleF r, int side, SharpDX.Direct2D1.Brush brush)
		{
			RenderTarget.PushAxisAlignedClip(r, SharpDX.Direct2D1.AntialiasMode.Aliased);
			try
			{
				float step = 6f, h = r.Height;
				for (float x = r.Left - h; x < r.Right + h; x += step)
				{
					if (side == 1) RenderTarget.DrawLine(new SharpDX.Vector2(x, r.Bottom), new SharpDX.Vector2(x + h, r.Top), brush, 1f);          // "////"
					else RenderTarget.DrawLine(new SharpDX.Vector2(x, r.Top), new SharpDX.Vector2(x + h, r.Bottom), brush, 1f);                  // "\\\\"
				}
			}
			finally { RenderTarget.PopAxisAlignedClip(); }
		}
		#endregion

		#region Properties
		[Range(15, 60)]
		[Display(Name = "Velas (segundos)", Description = "60 = velas de 1 minuto, las mismas que la gráfica de 1 minuto (de fábrica). 30 = las de la investigación. 15 también vale. Son velas propias de reloj, no las de la gráfica. Otro valor: no calcula y lo avisa. Ningún tamaño está validado como señal.", GroupName = "1. Regla", Order = 0)]
		public int BarSeconds { get; set; }

		[Range(2, 20)]
		[Display(Name = "Razón", Description = "Desequilibrio diagonal: compras en p contra ventas en p − 1 tick (y al revés). De fábrica 3 con velas de 60 s (la misma razón que marca la huella; unas 8 zonas por sesión). La investigación usó 5 con velas de 30 s (unas 6 por sesión); con 60 s y razón 5 queda 1 por sesión.", GroupName = "1. Regla", Order = 1)]
		public int Ratio { get; set; }

		[Range(2, 3)]
		[Display(Name = "Vmin: k", Description = "Volumen mínimo = máx(5, k × mediana del volumen por nivel de las 20 velas anteriores), iniciado con la noche (08:30–09:30 ET).", GroupName = "1. Regla", Order = 2)]
		public int VminK { get; set; }

		[Range(2, 6)]
		[Display(Name = "Apilado (niveles)", GroupName = "1. Regla", Order = 3)]
		public int Stack { get; set; }

		[Display(Name = "F1: solo del lado correcto", GroupName = "1. Regla", Order = 4)]
		public bool FilterF1 { get; set; }

		[Display(Name = "F2: descartar si la vela siguiente la toca", GroupName = "1. Regla", Order = 5)]
		public bool FilterF2 { get; set; }

		[Range(1, 240)]
		[Display(Name = "Vencimiento (minutos)", GroupName = "1. Regla", Order = 6)]
		public int ExpiryMinutes { get; set; }

		[Range(1, 2)]
		[Display(Name = "Sesiones a dibujar", Description = "Las más recientes con datos.", GroupName = "2. Dibujo", Order = 0)]
		public int SessionsToDraw { get; set; }

		[Range(7, 16)]
		[Display(Name = "Tamaño de letra", GroupName = "2. Dibujo", Order = 1)]
		public int FontSize { get; set; }

		[Display(Name = "Posición del panel", GroupName = "2. Dibujo", Order = 2)]
		public TextPosition PanelPosition { get; set; }

		[Display(Name = "Detrás de las velas", GroupName = "2. Dibujo", Order = 3)]
		public bool BehindBars { get; set; }

		[Range(2, 60)]
		[Display(Name = "Alto mínimo de la franja (píxeles)", Description = "Una zona de 3 precios mide medio punto y casi no se ve: se dibuja al menos con este alto, centrada en su franja real. Es solo para verla; la franja de precios no cambia.", GroupName = "2. Dibujo", Order = 4)]
		public int MinZonePixels { get; set; }

		[Display(Name = "Contratos permitidos", Description = "Solo calcula en estos vencimientos, separados por coma (\"MNQ MAR27\" o \"MNQ 03-27\"). Los vencimientos 2026-09 y 2026-12 y el continuo, nunca.", GroupName = "3. Observación", Order = 0)]
		public string AllowedContracts { get; set; }

		[Display(Name = "Registrar en evidencia", Description = "imbalance_<instrumento>_<huella>_vivo.csv (solo agregado), _historico.csv, _estado.txt y _ticks_<fecha>.bin (ticks en vivo). Un solo escritor.", GroupName = "3. Observación", Order = 1)]
		public bool WriteLog { get; set; }
		#endregion
	}
}

#region NinjaScript generated code. Neither change nor remove.

namespace NinjaTrader.NinjaScript.Indicators
{
	public partial class Indicator : NinjaTrader.Gui.NinjaScript.IndicatorRenderBase
	{
		private MNQImbalance[] cacheMNQImbalance;
		public MNQImbalance MNQImbalance()
		{
			return MNQImbalance(Input);
		}

		public MNQImbalance MNQImbalance(ISeries<double> input)
		{
			if (cacheMNQImbalance != null)
				for (int idx = 0; idx < cacheMNQImbalance.Length; idx++)
					if (cacheMNQImbalance[idx] != null &&  cacheMNQImbalance[idx].EqualsInput(input))
						return cacheMNQImbalance[idx];
			return CacheIndicator<MNQImbalance>(new MNQImbalance(), input, ref cacheMNQImbalance);
		}
	}
}

namespace NinjaTrader.NinjaScript.MarketAnalyzerColumns
{
	public partial class MarketAnalyzerColumn : MarketAnalyzerColumnBase
	{
		public Indicators.MNQImbalance MNQImbalance()
		{
			return indicator.MNQImbalance(Input);
		}

		public Indicators.MNQImbalance MNQImbalance(ISeries<double> input )
		{
			return indicator.MNQImbalance(input);
		}
	}
}

namespace NinjaTrader.NinjaScript.Strategies
{
	public partial class Strategy : NinjaTrader.Gui.NinjaScript.StrategyRenderBase
	{
		public Indicators.MNQImbalance MNQImbalance()
		{
			return indicator.MNQImbalance(Input);
		}

		public Indicators.MNQImbalance MNQImbalance(ISeries<double> input )
		{
			return indicator.MNQImbalance(input);
		}
	}
}

#endregion
