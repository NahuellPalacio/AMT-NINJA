// MNQHistoria - indicador observador que carga la historia sola (NinjaTrader 8).
// NO envía, cancela ni modifica órdenes y NO lee cuentas. Le pide a NinjaTrader las operaciones históricas (serie de 1 tick)
// de a UN DÍA por vez (BarsRequest), las pasa por el mismo núcleo que MNQDataProbe (MinuteBarBuilder y LevelsBuilder de
// MnqAmtCore.cs) y escribe una captura con barras de 1 minuto, barras de 1 segundo del horario RTH (para resolver el orden
// dentro del minuto en el backtest) y niveles por sesión en la carpeta de evidencia.
// Reemplaza la carga manual por bloques con Tick Replay: en memoria hay un día por vez, no todo el período.
// "mnq.ps1 historia" verifica la captura como cualquier otra (niveles C# contra Python desde los minutos) y la compara con
// las capturas anteriores en las fechas que se repiten (siempre se vuelven a cargar las 3 últimas fechas ya conocidas).

#region Using declarations
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.ComponentModel.DataAnnotations;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Media;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.Gui;
using NinjaTrader.Gui.Chart;
using NinjaTrader.Gui.Tools;
using NinjaTrader.NinjaScript.DrawingTools;
using MnqAmt.Core;
using MnqAmt.Backtest;
#endregion

// This namespace holds indicators in this folder and is required. Do not change it.
namespace NinjaTrader.NinjaScript.Indicators
{
	public class MNQHistoria : Indicator
	{
		public const string LoaderVersion = "0.2.1";
		private const string SourceCode = "HIST_TICKBAR";       // operaciones históricas de barras de 1 tick
		private const string PanelTag = "MNQHistoriaPanel";
		private const int ControlDays = 3;                       // fechas ya cargadas que se repiten para comparar capturas
		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");
		private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

		private SessionClock clock;
		private TimeZoneInfo ntTz;
		private double tickSize, pointValue;
		private DateTime contractFrom = DateTime.MinValue, contractTo = DateTime.MaxValue;
		private Instrument instrument;
		private TradingHours hours;
		private string instrumentLabel = "?", hoursLabel = "?", expiryLabel = "?", masterName = "?";
		private bool playback;
		private readonly Dictionary<DateTime, DayType> dayTypes = new Dictionary<DateTime, DayType>();

		private System.Windows.Threading.DispatcherTimer timer;
		private System.Windows.Threading.Dispatcher timerDispatcher;
		private SimpleFont panelFont;

		// Carga (hilo de fondo). El panel solo lee estos campos.
		private volatile bool cancel, running, finished;
		private volatile string phase = "", fatalError, lastDayError, resultNote;
		private readonly List<DateTime> pending = new List<DateTime>();
		private int index, attempts, daysDone, daysEmpty, daysFailed, daysSkipped, daysControl;
		private bool widen;
		private LevelsBuilder levels;
		private MinuteBarBuilder minutes;
		private SecondBarBuilder seconds;
		private StreamWriter minuteWriter, secondWriter, eventWriter;
		private string baseName, minutesPath, secondsPath, levelsPath;
		private long seq, totalTicks, minuteRows, secondRows;
		private DateTime fromDate, toDate, startedUtc, dayStartedUtc, finishedUtc;

		protected override void OnStateChange()
		{
			if (State == State.SetDefaults)
			{
				Description = "Carga automática de historia, sin órdenes: pide las operaciones día por día y escribe barras de 1 minuto y niveles por sesión para el backtest.";
				Name = "MNQHistoria";
				Calculate = Calculate.OnBarClose;
				IsOverlay = true;
				DisplayInDataBox = false;
				DrawOnPricePanel = true;
				PaintPriceMarkers = false;
				IsSuspendedWhileInactive = false;

				StartLoading = false;
				DaysBack = 0;
				ReloadAll = false;
				PanelPosition = TextPosition.Center;
				PanelFontSize = 12;
			}
			else if (State == State.DataLoaded)
			{
				try
				{
					ntTz = Core.Globals.GeneralOptions.TimeZoneInfo;
					MasterInstrument mi = Instrument.MasterInstrument;
					instrument = Instrument;
					hours = Bars.TradingHours;
					tickSize = mi.TickSize;
					pointValue = mi.PointValue;
					masterName = mi.Name;
					instrumentLabel = Instrument.FullName;
					expiryLabel = Instrument.Expiry.ToString("yyyy-MM", Inv);
					hoursLabel = hours != null ? hours.Name : "?";
					contractFrom = FindContractFrom(mi);
					contractTo = FindContractTo(mi);
					playback = Connection.PlaybackConnection != null;
					panelFont = new SimpleFont("Consolas", PanelFontSize);
					clock = new SessionClock(SessionClock.FindNewYork());
				}
				catch (Exception ex)
				{
					fatalError = "inicio: " + ex.Message;
				}
			}
			else if (State == State.Historical)
			{
				StartPanelTimer();
			}
			else if (State == State.Terminated)
			{
				cancel = true;       // la carga en curso termina el día que está procesando y cierra los archivos
				StopPanelTimer();
			}
		}

		protected override void OnBarUpdate()
		{
		}

		#region Panel (hilo de la gráfica)
		private void StartPanelTimer()
		{
			if (ChartControl == null || timer != null)
				return;
			timerDispatcher = ChartControl.Dispatcher;
			timerDispatcher.InvokeAsync(() =>
			{
				if (timer != null)
					return;
				timer = new System.Windows.Threading.DispatcherTimer { Interval = TimeSpan.FromSeconds(1) };
				timer.Tick += OnTimerTick;
				timer.Start();
			});
		}

		private void StopPanelTimer()
		{
			System.Windows.Threading.Dispatcher d = timerDispatcher;
			if (d == null)
				return;
			d.InvokeAsync(() =>
			{
				if (timer == null)
					return;
				timer.Stop();
				timer.Tick -= OnTimerTick;
				timer = null;
			});
		}

		private void OnTimerTick(object sender, EventArgs e)
		{
			try
			{
				if (ChartControl == null)
					return;
				if (StartLoading && !running && !finished && fatalError == null && clock != null && !playback && !cancel)
				{
					running = true;
					startedUtc = DateTime.UtcNow;
					Task.Run(() => BeginLoad());
				}
				Brush brush = fatalError != null ? Brushes.Red : finished ? Brushes.LimeGreen : running ? Brushes.Orange : Brushes.White;
				Draw.TextFixed(this, PanelTag, BuildPanel(), PanelPosition, brush, panelFont, Brushes.Transparent, Brushes.Black, 85);
				ForceRefresh();
			}
			catch (Exception ex)
			{
				lastDayError = "panel: " + ex.Message;      // un problema al dibujar no detiene la carga
			}
		}

		private string BuildPanel()
		{
			var sb = new StringBuilder();
			sb.AppendLine("MNQHistoria " + LoaderVersion + " — carga automática de historia (observador, sin órdenes)");
			if (fatalError != null)
			{
				sb.AppendLine("ERROR: " + fatalError);
				sb.Append("La carga se detuvo. Lo escrito hasta ahora queda en la carpeta de evidencia.");
				return sb.ToString();
			}
			if (playback)
			{
				sb.Append("Estás conectado a Playback: desconectalo, conectá Tradovate y recargá el indicador (F5 en el gráfico).");
				return sb.ToString();
			}
			if (!StartLoading && !running && !finished)
			{
				sb.AppendLine("Para empezar: propiedades del indicador → «Iniciar la carga» = sí (conectado a Tradovate).");
				sb.Append("Va a pedir " + instrumentLabel + " desde " + (DaysBack > 0 ? "hace " + DaysBack.ToString(Inv) + " días"
					: contractFrom != DateTime.MinValue ? "el " + contractFrom.ToString("dd/MM/yyyy", Inv) + " (inicio del contrato)" : "hace 30 días")
					+ (contractTo < DateTime.Today ? " hasta el " + contractTo.ToString("dd/MM/yyyy", Inv) + " (último día como contrato principal)" : " hasta hoy")
					+ ", de a un día por vez.");
				return sb.ToString();
			}
			int total = pending.Count;
			if (total > 0 || finished)
				sb.AppendLine(instrumentLabel + " · " + fromDate.ToString("dd/MM/yyyy", Inv) + " → " + toDate.ToString("dd/MM/yyyy", Inv) + " · " + total.ToString(Inv)
					+ " días a cargar (" + daysControl.ToString(Inv) + " de control) · " + daysSkipped.ToString(Inv) + " ya estaban en la historia");
			DateTime end = finished ? finishedUtc : DateTime.UtcNow;
			TimeSpan elapsed = startedUtc == DateTime.MinValue ? TimeSpan.Zero : end - startedUtc;
			string counts = "Listos " + daysDone.ToString(Inv) + " · sin datos " + daysEmpty.ToString(Inv) + " · con error " + daysFailed.ToString(Inv) + " · "
				+ totalTicks.ToString("#,##0", Ar) + " operaciones · " + minuteRows.ToString("#,##0", Ar) + " minutos · "
				+ secondRows.ToString("#,##0", Ar) + " segundos · " + Span(elapsed);
			if (!finished)
			{
				int i = Math.Min(index + 1, Math.Max(1, total));
				sb.AppendLine("Día " + i.ToString(Inv) + "/" + total.ToString(Inv) + ": " + phase);
				string eta = index > 0 && total > index ? " · faltan ~" + Span(TimeSpan.FromSeconds(elapsed.TotalSeconds / index * (total - index))) : "";
				sb.AppendLine(counts + eta);
				sb.Append("No cierres NinjaTrader ni quites el indicador hasta que diga LISTO.");
			}
			else
			{
				sb.AppendLine(counts);
				sb.AppendLine((resultNote ?? "LISTO") + (minutesPath != null ? " · " + Path.GetFileName(minutesPath) : ""));
				sb.Append("Siguiente paso: quitar este indicador y ejecutar mnq.ps1 historia, faseb, volumen y backtest.");
			}
			if (lastDayError != null)
				sb.Append("\nÚltimo aviso: " + lastDayError);
			return sb.ToString();
		}

		private static string Span(TimeSpan t)
		{
			return ((int)t.TotalMinutes).ToString(Inv) + " min " + t.Seconds.ToString("00", Inv) + " s";
		}
		#endregion

		#region Carga (hilo de fondo)
		private void BeginLoad()
		{
			try
			{
				phase = "preparando";
				string defaultDir = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", "captures");
				string configPath = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", CaptureFolder.ConfigFileName);
				string configText = File.Exists(configPath) ? File.ReadAllText(configPath) : null;
				string origin;
				string dir = CaptureFolder.Resolve(configText, defaultDir, Directory.Exists, out origin);
				Directory.CreateDirectory(dir);

				// Fechas operativas hábiles del rango. Las que la historia ya tiene (RTH COMPLETO o ESPECIAL) no se repiten,
				// salvo las ControlDays más recientes: sirven para comparar esta captura con las anteriores.
				toDate = clock.Describe(DateTime.UtcNow).TradeDate;
				if (contractTo < toDate) toDate = contractTo;     // contrato anterior: solo mientras fue el principal
				fromDate = DaysBack > 0 ? toDate.AddDays(-DaysBack) : (contractFrom != DateTime.MinValue ? contractFrom : toDate.AddDays(-30));
				var have = new List<DateTime>();
				string histPath = Path.Combine(dir, "historia_niveles.csv");
				if (!ReloadAll && File.Exists(histPath))
				{
					var errors = new List<string>();
					foreach (BtDayLevels d in BtCsv.ParseLevels(File.ReadAllLines(histPath, Encoding.UTF8), errors).Values)
						if ((d.Status == "COMPLETO" || d.Status == "ESPECIAL") && d.TradeDate >= fromDate && d.TradeDate <= toDate)
							have.Add(d.TradeDate);
					have.Sort();
				}
				var control = new HashSet<DateTime>();
				for (int i = Math.Max(0, have.Count - ControlDays); i < have.Count; i++) control.Add(have[i]);
				var skip = new HashSet<DateTime>(have);
				skip.ExceptWith(control);
				for (DateTime d = fromDate; d <= toDate; d = d.AddDays(1))
				{
					if (d.DayOfWeek == DayOfWeek.Saturday || d.DayOfWeek == DayOfWeek.Sunday) continue;
					if (skip.Contains(d)) { daysSkipped++; continue; }
					if (control.Contains(d)) daysControl++;
					pending.Add(d);
				}
				if (pending.Count == daysControl)
				{
					// Solo quedarían las fechas de control: no hay nada nuevo.
					resultNote = "LISTO: la historia ya tiene todas las fechas del rango (nada nuevo que cargar)";
					pending.Clear();
					Done();
					return;
				}

				string stamp = DateTime.UtcNow.ToString("yyyyMMdd'T'HHmmss'Z'", Inv);
				string inst = instrumentLabel.Replace(' ', '_').Replace('#', 'X');
				foreach (char c in Path.GetInvalidFileNameChars())
					inst = inst.Replace(c, '_');
				baseName = Path.Combine(dir, stamp + "_" + inst + "_" + Guid.NewGuid().ToString("N").Substring(0, 8));
				minutesPath = baseName + "_minutos.csv";
				levelsPath = baseName + "_niveles_nt.csv";
				// La captura no tiene operaciones en vivo: el archivo de operaciones lleva solo el encabezado.
				File.WriteAllText(baseName + "_trades.csv", TradeCsv.Header + "\r\n", new UTF8Encoding(false));
				eventWriter = new StreamWriter(new FileStream(baseName + "_events.csv", FileMode.CreateNew, FileAccess.Write, FileShare.Read), new UTF8Encoding(false), 1 << 12);
				eventWriter.WriteLine("utc,kind,detail");
				minuteWriter = new StreamWriter(new FileStream(minutesPath, FileMode.CreateNew, FileAccess.Write, FileShare.Read), new UTF8Encoding(false), 1 << 16);
				minuteWriter.WriteLine(MinuteCsv.Header);
				secondsPath = baseName + "_segundos.csv";
				secondWriter = new StreamWriter(new FileStream(secondsPath, FileMode.CreateNew, FileAccess.Write, FileShare.Read), new UTF8Encoding(false), 1 << 16);
				secondWriter.WriteLine(SecondCsv.Header);
				levels = new LevelsBuilder(clock, tickSize) { ContractFromTradeDate = contractFrom };
				minutes = new MinuteBarBuilder(clock, tickSize);
				seconds = new SecondBarBuilder(clock, tickSize);

				LogEvent("START", string.Format(Inv,
					"probe=historia-{0};nt_core={1};instrument={2};master={3};tick={4};point_value={5};expiry={6};continuous={7};trading_hours={8};" +
					"bars=1 Tick (BarsRequest);tick_replay=False;write_hist=False;capture_dir={9};capture_dir_origin={10};write_minutes=True;write_seconds=RTH;merge_policy=DoNotMerge;" +
					"contract_from={11};from={12:yyyy-MM-dd};to={13:yyyy-MM-dd};days={14};control_days={15};skipped_days={16};nt_tz={17};ny_tz={18};contract_to={19}",
					LoaderVersion, typeof(Core.Globals).Assembly.GetName().Version, instrumentLabel, masterName, tickSize, pointValue, expiryLabel,
					instrumentLabel.Contains("##"), hoursLabel, dir, origin, contractFrom == DateTime.MinValue ? "?" : contractFrom.ToString("yyyy-MM-dd", Inv),
					fromDate, toDate, pending.Count, daysControl, daysSkipped, ntTz.Id, clock.NewYork.Id,
					contractTo == DateTime.MaxValue ? "?" : contractTo.ToString("yyyy-MM-dd", Inv)));
				RequestNext();
			}
			catch (Exception ex)
			{
				Fail("preparación", ex);
			}
		}

		private void RequestNext()
		{
			try
			{
				if (cancel) { Finish("CANCELADA (se quitó el indicador): lo cargado hasta acá quedó guardado"); return; }
				if (index >= pending.Count) { Finish(null); return; }
				DateTime d = pending[index];
				phase = d.ToString("dd/MM/yyyy", Inv) + " — pidiendo las operaciones a NinjaTrader…";
				dayStartedUtc = DateTime.UtcNow;
				// La fecha operativa d empieza a las 18:00 ET del día calendario anterior. Se usan solo las operaciones de esa fecha.
				var br = new BarsRequest(instrument, d.AddDays(-1), widen ? d.AddDays(1) : d);
				br.BarsPeriod = new BarsPeriod { BarsPeriodType = BarsPeriodType.Tick, Value = 1 };
				if (hours != null) br.TradingHours = hours;
				br.MergePolicy = MergePolicy.DoNotMerge;      // siempre los datos de ESTE contrato, sin empalmar el anterior
				br.Request(new Action<BarsRequest, ErrorCode, string>((r, code, msg) => Task.Run(() => OnBars(r, code, msg, d))));
			}
			catch (Exception ex)
			{
				Fail("pedido", ex);
			}
		}

		private void OnBars(BarsRequest r, ErrorCode code, string msg, DateTime d)
		{
			try
			{
				if (cancel) { Release(r); Finish("CANCELADA (se quitó el indicador): lo cargado hasta acá quedó guardado"); return; }
				string day = d.ToString("yyyy-MM-dd", Inv);
				if (code != ErrorCode.NoError)
				{
					Release(r);
					lastDayError = d.ToString("dd/MM", Inv) + ": " + code + " " + msg;
					if (attempts < 1)
					{
						attempts++;
						LogEvent("DAY_RETRY", "date=" + day + ";code=" + code + ";message=" + msg);
						RequestNext();
						return;
					}
					daysFailed++;
					LogEvent("DAY_ERROR", "date=" + day + ";code=" + code + ";message=" + msg);
					attempts = 0;
					index++;
					RequestNext();
					return;
				}
				NinjaTrader.Data.Bars b = r.Bars;
				int n = b == null ? 0 : b.Count;
				bool amb, inv;

				// ¿El pedido llega hasta el final de la fecha? Si termina antes, se repite pidiendo un día más (queda así para el resto).
				if (!widen && n > 0 && d < toDate)
				{
					SessionInfo ls = clock.Describe(TimeConv.ToUtc(b.GetTime(n - 1), ntTz, out amb, out inv));
					bool reachesEnd = ls.TradeDate > d || (ls.TradeDate == d && ls.NyLocal.TimeOfDay >= new TimeSpan(16, 55, 0));
					if (!reachesEnd)
					{
						widen = true;
						LogEvent("WIDEN", "date=" + day + ";last_ny=" + ls.NyLocal.ToString("yyyy-MM-dd HH:mm:ss", Inv) + ";detalle=el pedido terminó antes del cierre: se pide un día más");
						Release(r);
						RequestNext();
						return;
					}
				}

				phase = d.ToString("dd/MM/yyyy", Inv) + " — procesando " + n.ToString("#,##0", Ar) + " operaciones…";
				long used = 0, winFrom = 0, winTo = 0, offset = 0;
				SessionInfo s = new SessionInfo();
				DayType dt = DayType.Unknown;
				bool use = false, interrupted = false;
				for (int i = 0; i < n; i++)
				{
					long tt = b.GetTime(i).Ticks;
					if (tt < winFrom || tt >= winTo)
					{
						// La sesión se calcula una vez por minuto; dentro del minuto la diferencia con UTC no cambia.
						DateTime utc0 = TimeConv.ToUtc(new DateTime(tt), ntTz, out amb, out inv);
						s = clock.Describe(utc0);
						offset = tt - utc0.Ticks;
						winFrom = tt - tt % TimeSpan.TicksPerMinute;
						winTo = winFrom + TimeSpan.TicksPerMinute;
						use = s.TradeDate == d;
						if (use) dt = LookupDayType(d);
						if (cancel) { interrupted = true; break; }
					}
					if (!use)
						continue;
					DateTime utc = new DateTime(tt - offset, DateTimeKind.Utc);
					double price = b.GetClose(i);
					long vol = b.GetVolume(i);
					seq++;
					levels.Add(seq, SourceCode, utc, price, vol, dt, s);
					MinuteBar closed = minutes.Add(SourceCode, utc, price, vol, dt, Side.Unclassified, SweepSide.None);
					if (closed != null)
					{
						minuteWriter.WriteLine(MinuteCsv.Format(closed, tickSize));
						minuteRows++;
					}
					SecondBar sec = seconds.Add(SourceCode, utc, price, vol, s.Segment);   // solo RTH
					if (sec != null)
					{
						secondWriter.WriteLine(SecondCsv.Format(sec, tickSize));
						secondRows++;
					}
					used++;
				}
				totalTicks += used;
				if (used > 0) daysDone++; else daysEmpty++;
				minuteWriter.Flush();
				secondWriter.Flush();
				// interrumpido=1: se quitó el indicador mientras procesaba este día; la fecha queda incompleta (y así la clasifica el núcleo)
				LogEvent("DAY", string.Format(Inv, "date={0};ticks_pedido={1};ticks_usados={2};pedido_hasta={3};segundos={4:0.0};dia={5}{6}",
					day, n, used, widen ? "d+1" : "d", (DateTime.UtcNow - dayStartedUtc).TotalSeconds, TradeCsv.DayTypeCode(dt), interrupted ? ";interrumpido=1" : ""));
				Release(r);
				attempts = 0;
				index++;
				RequestNext();
			}
			catch (Exception ex)
			{
				Release(r);
				Fail("día " + d.ToString("dd/MM/yyyy", Inv), ex);
			}
		}

		private static void Release(BarsRequest r)
		{
			try { if (r != null) r.Dispose(); }
			catch (Exception) { }
		}

		private void Finish(string cancelledNote)
		{
			try
			{
				phase = "cerrando archivos";
				MinuteBar last = minutes != null ? minutes.Flush() : null;
				if (last != null && minuteWriter != null)
				{
					minuteWriter.WriteLine(MinuteCsv.Format(last, tickSize));
					minuteRows++;
				}
				if (minuteWriter != null) { minuteWriter.Dispose(); minuteWriter = null; }
				SecondBar lastSec = seconds != null ? seconds.Flush() : null;
				if (lastSec != null && secondWriter != null)
				{
					secondWriter.WriteLine(SecondCsv.Format(lastSec, tickSize));
					secondRows++;
				}
				if (secondWriter != null) { secondWriter.Dispose(); secondWriter = null; }
				int profiles = 0;
				if (levels != null && levelsPath != null)
				{
					var sb = new StringBuilder();
					sb.AppendLine(LevelsCsv.Header);
					foreach (SessionLevelsEntry e in levels.Entries)
					{
						sb.AppendLine(LevelsCsv.Format(levels, e, tickSize));
						profiles++;
					}
					File.WriteAllText(levelsPath, sb.ToString(), new UTF8Encoding(false));
				}
				LogEvent("LEVELS", "momento=STOP;perfiles=" + profiles.ToString(Inv) + ";archivo=" + (levelsPath ?? string.Empty));
				// Mismo formato que usa "mnq.ps1 estado" para contar operaciones históricas.
				LogEvent("REALTIME_START", "playback=False;hist_tickreplay=0;hist_tickbar=" + totalTicks.ToString(Inv) + ";hist_bars=0");
				LogEvent("STOP", string.Format(Inv, "[{0}] events={1};minute_rows={2};days_ok={3};days_empty={4};days_error={5};cancelled={6};widened={7};invalid_minutes={8};second_rows={9}",
					SourceCode, totalTicks, minuteRows, daysDone, daysEmpty, daysFailed, cancelledNote != null, widen, minutes != null ? minutes.InvalidTrades : 0, secondRows));
				if (eventWriter != null) { eventWriter.Dispose(); eventWriter = null; }
				resultNote = cancelledNote ?? ("LISTO: " + daysDone.ToString(Inv) + " días cargados" + (daysFailed > 0 ? " (" + daysFailed.ToString(Inv) + " con error: revisar la conexión y repetir)" : ""));
			}
			catch (Exception ex)
			{
				fatalError = "cierre: " + ex.Message;
			}
			Done();
		}

		private void Done()
		{
			finishedUtc = DateTime.UtcNow;
			phase = "terminado";
			finished = true;
			running = false;
		}

		private void Fail(string where, Exception ex)
		{
			fatalError = where + ": " + ex.Message;
			try
			{
				LogEvent("ERROR", where + ": " + ex);
				if (minuteWriter != null) { minuteWriter.Dispose(); minuteWriter = null; }
				if (secondWriter != null) { secondWriter.Dispose(); secondWriter = null; }
				if (eventWriter != null) { eventWriter.Dispose(); eventWriter = null; }
			}
			catch (Exception) { }
			running = false;
		}

		private void LogEvent(string kind, string detail)
		{
			StreamWriter w = eventWriter;
			if (w == null)
				return;
			string d = (detail ?? string.Empty).Replace("\"", "\"\"").Replace("\r", " ").Replace("\n", " ");
			w.WriteLine(TimeConv.IsoUtc(DateTime.UtcNow) + "," + kind + ",\"" + d + "\"");
			w.Flush();
		}

		private DayType LookupDayType(DateTime tradeDate)
		{
			DayType dt;
			if (dayTypes.TryGetValue(tradeDate, out dt))
				return dt;
			dt = DayType.Regular;
			try
			{
				if (hours == null) dt = DayType.Unknown;
				else if (hours.Holidays != null && hours.Holidays.ContainsKey(tradeDate)) dt = DayType.Holiday;
				else if (hours.PartialHolidays != null && hours.PartialHolidays.ContainsKey(tradeDate)) dt = DayType.SpecialClose;
			}
			catch (Exception)
			{
				dt = DayType.Unknown;
			}
			dayTypes[tradeDate] = dt;
			return dt;
		}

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

		/// <summary>
		/// Último día calendario en que este contrato fue el principal: el día anterior al rollover del contrato siguiente
		/// (MaxValue si todavía es el principal o no se conoce). Después de esa fecha NinjaTrader tiene datos del contrato, pero
		/// ya no es el que se opera y su volumen no representa al mercado.
		/// </summary>
		private DateTime FindContractTo(MasterInstrument mi)
		{
			try
			{
				if (mi.RolloverCollection == null || Instrument.FullName.Contains("##"))
					return DateTime.MaxValue;
				DateTime best = DateTime.MaxValue, bestMonth = DateTime.MaxValue;
				var exp = new DateTime(Instrument.Expiry.Year, Instrument.Expiry.Month, 1);
				foreach (Rollover r in mi.RolloverCollection)
				{
					var month = new DateTime(r.ContractMonth.Year, r.ContractMonth.Month, 1);
					if (month > exp && month < bestMonth) { bestMonth = month; best = r.Date.Date.AddDays(-1); }
				}
				return best;
			}
			catch (Exception) { }
			return DateTime.MaxValue;
		}
		#endregion

		#region Properties
		[Display(Name = "Iniciar la carga", Description = "Ponelo en sí para empezar. Conectado a Tradovate (no a Playback). Al terminar, quitá el indicador.", GroupName = "1. Carga", Order = 1)]
		public bool StartLoading { get; set; }

		[Range(0, 400)]
		[Display(Name = "Días hacia atrás (0 = desde el inicio del contrato)", Description = "0 carga desde la fecha en que este contrato pasó a ser el principal (rollover) hasta hoy; en un contrato anterior, hasta su último día como principal.", GroupName = "1. Carga", Order = 2)]
		public int DaysBack { get; set; }

		[Display(Name = "Volver a cargar todo", Description = "No: saltea las fechas que la historia ya tiene completas (repite las 3 últimas como control). Sí: carga todo el rango otra vez.", GroupName = "1. Carga", Order = 3)]
		public bool ReloadAll { get; set; }

		[Display(Name = "Posición del panel", GroupName = "2. Panel", Order = 1)]
		public TextPosition PanelPosition { get; set; }

		[Range(8, 24)]
		[Display(Name = "Tamaño de fuente", GroupName = "2. Panel", Order = 2)]
		public int PanelFontSize { get; set; }
		#endregion
	}
}

#region NinjaScript generated code. Neither change nor remove.

namespace NinjaTrader.NinjaScript.Indicators
{
	public partial class Indicator : NinjaTrader.Gui.NinjaScript.IndicatorRenderBase
	{
		private MNQHistoria[] cacheMNQHistoria;
		public MNQHistoria MNQHistoria()
		{
			return MNQHistoria(Input);
		}

		public MNQHistoria MNQHistoria(ISeries<double> input)
		{
			if (cacheMNQHistoria != null)
				for (int idx = 0; idx < cacheMNQHistoria.Length; idx++)
					if (cacheMNQHistoria[idx] != null &&  cacheMNQHistoria[idx].EqualsInput(input))
						return cacheMNQHistoria[idx];
			return CacheIndicator<MNQHistoria>(new MNQHistoria(), input, ref cacheMNQHistoria);
		}
	}
}

namespace NinjaTrader.NinjaScript.MarketAnalyzerColumns
{
	public partial class MarketAnalyzerColumn : MarketAnalyzerColumnBase
	{
		public Indicators.MNQHistoria MNQHistoria()
		{
			return indicator.MNQHistoria(Input);
		}

		public Indicators.MNQHistoria MNQHistoria(ISeries<double> input )
		{
			return indicator.MNQHistoria(input);
		}
	}
}

namespace NinjaTrader.NinjaScript.Strategies
{
	public partial class Strategy : NinjaTrader.Gui.NinjaScript.StrategyRenderBase
	{
		public Indicators.MNQHistoria MNQHistoria()
		{
			return indicator.MNQHistoria(Input);
		}

		public Indicators.MNQHistoria MNQHistoria(ISeries<double> input )
		{
			return indicator.MNQHistoria(input);
		}
	}
}

#endregion
