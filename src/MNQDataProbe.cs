// MNQDataProbe - indicador observador para MNQ (NinjaTrader 8).
// NO envía, cancela ni modifica órdenes. Solo observa datos, muestra un panel y registra a disco.
// La lógica de clasificación vive en MnqAmtCore.cs (misma carpeta; namespace MnqAmt.Core) y se prueba fuera de NinjaTrader.

#region Using declarations
using System;
using System.Collections.Generic;
using System.ComponentModel.DataAnnotations;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading;
using System.Windows.Media;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.Gui;
using NinjaTrader.Gui.Chart;
using NinjaTrader.Gui.Tools;
using NinjaTrader.NinjaScript.DrawingTools;
using MnqAmt.Core;
#endregion

// This namespace holds indicators in this folder and is required. Do not change it.
namespace NinjaTrader.NinjaScript.Indicators
{
	public class MNQDataProbe : Indicator
	{
		public const string ProbeVersion = "0.5.1";   // 0.5.1: panel Compacto / Completo / Oculto (la captura no cambia)
		private const double ExpectedTickSize = 0.25;
		private const double ExpectedPointValue = 2.0;
		private const long SubstMinSamples = 500;
		private const double SubstThreshold = 0.98;
		private const int SourceCount = 5;
		private const string PanelTag = "MNQDataProbePanel";
		private const string TagPrevPoc = "MNQAMT_prev_POC", TagPrevVah = "MNQAMT_prev_VAH", TagPrevVal = "MNQAMT_prev_VAL";

		private readonly object sync = new object();

		// Contexto
		private TimeZoneInfo ntTz;
		private SessionClock clock;
		private double tickSize;
		private bool instrumentOk;
		private bool isContinuous;
		private string instrumentLabel = "?";
		private string tradingHoursLabel = "?";
		private string providerLabel = "?";
		private string priceStatusLabel = "?";
		private bool isPlayback;
		private bool histTradesAvailable;
		private SessionIterator sessionIterator;
		private readonly Dictionary<DateTime, DayType> dayTypeCache = new Dictionary<DateTime, DayType>();

		// Acumuladores por fuente y de la sesión en tiempo real
		private FlowAccumulator[] totals;
		private CoverageTracker[] coverage;
		private FlowAccumulator sessionAcc;
		private DateTime sessionTradeDate = DateTime.MinValue;
		private readonly SubstitutionDetector substHist = new SubstitutionDetector();
		private readonly SubstitutionDetector substRtAttached = new SubstitutionDetector();
		private readonly SweepTracker sweepTracker = new SweepTracker();

		// Flujo de cotizaciones de nivel 1 observado en tiempo real
		private double sBid = double.NaN, sAsk = double.NaN;
		private long sBidSize = -1, sAskSize = -1;
		private long sBidStamp, sAskStamp;
		private DateTime sBidNt, sAskNt;
		private bool hasBid, hasAsk, quoteStreamSeen;
		private string quoteMissingReason = "NO_RECIBIDA";
		private long bidEvents, askEvents, nonRealtimeQuoteEvents, attachedMismatch;

		// Secuencia, histórico, cobertura y conexión
		private long seq;
		private long histBars;
		private double histBarVolume;
		private long fractionalVolumeEvents;
		private DateTime lastPreRealtimeUtc = DateTime.MinValue;
		private long overlapEvents, boundaryTies;
		private DateTime realtimeSinceUtc = DateTime.MinValue;
		private readonly List<DateTime> interruptionsUtc = new List<DateTime>();
		private DateTime lastTradeUtc = DateTime.MinValue;
		private DateTime lastTradeNy = DateTime.MinValue;
		private DateTime lastTradeLocalUtc = DateTime.MinValue;
		private long depthEvents;
		private long errorCount;
		private string lastError;

		// Fase A en el indicador: niveles por sesión y barras de 1 minuto con perfil (también con historia de Tick Replay)
		private LevelsBuilder levels;
		private MinuteBarBuilder minutes;
		private DateTime contractFrom = DateTime.MinValue;
		private readonly object levelsFileSync = new object();
		private long levelsWrites;
		private bool priorDrawn;
		private double drawnPoc = double.NaN, drawnVah = double.NaN, drawnVal = double.NaN;

		// Disco
		private BoundedWriter<TradeRecord> tradeWriter;
		private BoundedWriter<MinuteBar> minuteWriter;
		private string minutesPath, levelsPath;
		private BoundedWriter<string> eventWriter;
		private string tradesPath, eventsPath;
		private string captureDir = "?", captureDirOrigin = "?";
		private DateTime lastSummaryLocalUtc = DateTime.MinValue;
		private long lastReportedDrops;

		// Panel
		private System.Windows.Threading.DispatcherTimer timer;
		private System.Windows.Threading.Dispatcher timerDispatcher;
		private SimpleFont panelFont;

		protected override void OnStateChange()
		{
			if (State == State.SetDefaults)
			{
				Description = "Observador de datos MNQ sin órdenes: registra operaciones, Bid/Ask, cobertura y estado de datos.";
				Name = "MNQDataProbe";
				Calculate = Calculate.OnEachTick;
				IsOverlay = true;
				IsChartOnly = true;
				DisplayInDataBox = false;
				DrawOnPricePanel = true;
				PaintPriceMarkers = false;
				IsSuspendedWhileInactive = false;
				MaximumBarsLookBack = MaximumBarsLookBack.TwoHundredFiftySix;

				WriteToDisk = true;
				WriteHistoricalTicks = false;
				WriteMinuteBars = true;
				QueueCapacity = 200000;
				MaxQuoteAgeSeconds = 60;
				ClassifyPlayback = true;
				PanelPosition = TextPosition.TopLeft;
				PanelFontSize = 11;
				InfoPanel = MnqPanelMode.Compacto;
				DrawPriorLevels = true;
			}
			else if (State == State.DataLoaded)
			{
				InitializeProbe();
			}
			else if (State == State.Historical)
			{
				StartPanelTimer();
			}
			else if (State == State.Realtime)
			{
				OnEnterRealtime();
			}
			else if (State == State.Terminated)
			{
				Shutdown();
			}
		}

		#region Ciclo de vida
		private void InitializeProbe()
		{
			try
			{
				ntTz = Core.Globals.GeneralOptions.TimeZoneInfo;
				var newClock = new SessionClock(SessionClock.FindNewYork());
				MasterInstrument mi = Instrument.MasterInstrument;
				tickSize = mi.TickSize;
				instrumentLabel = Instrument.FullName;
				isContinuous = Instrument.FullName.Contains("##");
				instrumentOk = mi.Name == "MNQ" && Math.Abs(mi.TickSize - ExpectedTickSize) < 1e-9 && Math.Abs(mi.PointValue - ExpectedPointValue) < 1e-9;
				tradingHoursLabel = Bars.TradingHours != null ? Bars.TradingHours.Name : "?";

				totals = new FlowAccumulator[SourceCount];
				coverage = new CoverageTracker[SourceCount];
				for (int i = 0; i < SourceCount; i++)
				{
					totals[i] = new FlowAccumulator();
					coverage[i] = new CoverageTracker();
				}
				sessionAcc = new FlowAccumulator();
				sessionIterator = new SessionIterator(Bars);
				panelFont = new SimpleFont("Consolas", PanelFontSize);
				string rollovers = DescribeRollovers(mi);
				levels = new LevelsBuilder(newClock, tickSize) { ContractFromTradeDate = contractFrom };
				minutes = new MinuteBarBuilder(newClock, tickSize);
				clock = newClock; // los manejadores de eventos solo actúan cuando todo el estado anterior existe

				if (WriteToDisk)
					OpenWriters();

				LogEvent("START", string.Format(CultureInfo.InvariantCulture,
					"probe={0};nt_core={1};instrument={2};master={3};tick={4};point_value={5};expiry={6:yyyy-MM};continuous={7};instrument_ok={8};" +
					"trading_hours={9};bars={10};tick_replay={11};calculate={12};nt_tz={13};ny_tz={14};max_quote_age_s={15};classify_playback={16};queue={17};write_hist={18};" +
					"capture_dir={19};capture_dir_origin={20};write_minutes={21};merge_policy={22};global_merge_policy={23};contract_from={24}",
					ProbeVersion, typeof(Core.Globals).Assembly.GetName().Version, Instrument.FullName, mi.Name, mi.TickSize, mi.PointValue, Instrument.Expiry,
					isContinuous, instrumentOk, tradingHoursLabel, BarsPeriod, Bars.IsTickReplay, Calculate, ntTz.Id, clock.NewYork.Id,
					MaxQuoteAgeSeconds, ClassifyPlayback, QueueCapacity, WriteHistoricalTicks, captureDir, captureDirOrigin, WriteMinuteBars,
					mi.MergePolicy, SafeGlobalMergePolicy(), contractFrom == DateTime.MinValue ? "?" : contractFrom.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture)));
				LogEvent("ROLLOVERS", rollovers);
				LogConnections("CONNECTIONS_AT_START");

				// Operaciones históricas individuales solo existen con Tick Replay o con barras de 1 tick.
				histTradesAvailable = Bars.IsTickReplay || (BarsPeriod.BarsPeriodType == BarsPeriodType.Tick && BarsPeriod.Value == 1);
				if (WriteHistoricalTicks && !histTradesAvailable)
				{
					LogEvent("HIST_NOT_AVAILABLE", "write_hist=True pero la serie no tiene Tick Replay ni es de 1 tick: solo hay barras agregadas, no operaciones historicas");
					Print("MNQDataProbe AVISO: 'Registrar CADA operación histórica' requiere Tick Replay activado en la serie de datos o barras de 1 tick.");
				}
				Print(string.Format("MNQDataProbe {0}: {1} | tick {2} | USD/pt {3} | Tick Replay {4} | NT tz {5}", ProbeVersion, Instrument.FullName, mi.TickSize, mi.PointValue, Bars.IsTickReplay, ntTz.Id));
				if (tradesPath != null)
					Print("MNQDataProbe archivos: " + tradesPath + " | " + eventsPath + (minutesPath != null ? " | " + minutesPath : "") + " | " + levelsPath);
				if (!instrumentOk)
					Print("MNQDataProbe ERROR: el instrumento no coincide con MNQ (tick 0.25, USD 2/pt).");
			}
			catch (Exception ex)
			{
				RecordError("InitializeProbe", ex);
			}
		}

		private void OpenWriters()
		{
			try
			{
				string defaultDir = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", "captures");
				string configPath = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", CaptureFolder.ConfigFileName);
				string configText = File.Exists(configPath) ? File.ReadAllText(configPath) : null;
				string dir = CaptureFolder.Resolve(configText, defaultDir, Directory.Exists, out captureDirOrigin);
				captureDir = dir;
				Directory.CreateDirectory(dir);
				string stamp = DateTime.UtcNow.ToString("yyyyMMdd'T'HHmmss'Z'", CultureInfo.InvariantCulture);
				string inst = Instrument.FullName.Replace(' ', '_').Replace('#', 'X');
				foreach (char c in Path.GetInvalidFileNameChars())
					inst = inst.Replace(c, '_');
				string id = Guid.NewGuid().ToString("N").Substring(0, 8);
				string baseName = Path.Combine(dir, stamp + "_" + inst + "_" + id);
				tradesPath = baseName + "_trades.csv";
				eventsPath = baseName + "_events.csv";
				levelsPath = baseName + "_niveles_nt.csv";

				var tw = new StreamWriter(new FileStream(tradesPath, FileMode.CreateNew, FileAccess.Write, FileShare.Read), new UTF8Encoding(false), 1 << 16);
				var ew = new StreamWriter(new FileStream(eventsPath, FileMode.CreateNew, FileAccess.Write, FileShare.Read), new UTF8Encoding(false), 1 << 12);
				tradeWriter = new BoundedWriter<TradeRecord>(tw, TradeCsv.Format, QueueCapacity, "MNQDataProbe-trades", TradeCsv.Header);
				eventWriter = new BoundedWriter<string>(ew, s => s, 20000, "MNQDataProbe-events", "utc,kind,detail");
				if (WriteMinuteBars)
				{
					minutesPath = baseName + "_minutos.csv";
					var mw = new StreamWriter(new FileStream(minutesPath, FileMode.CreateNew, FileAccess.Write, FileShare.Read), new UTF8Encoding(false), 1 << 16);
					double ts = tickSize;
					minuteWriter = new BoundedWriter<MinuteBar>(mw, b => MinuteCsv.Format(b, ts), 100000, "MNQDataProbe-minutes", MinuteCsv.Header);
				}
			}
			catch (Exception ex)
			{
				tradesPath = null;
				eventsPath = null;
				minutesPath = null;
				levelsPath = null;
				RecordError("OpenWriters", ex);
			}
		}

		private void OnEnterRealtime()
		{
			try
			{
				bool playback = Connection.PlaybackConnection != null;
				DateTime since = NowUtc(playback);
				lock (sync)
				{
					isPlayback = playback;
					realtimeSinceUtc = since;
				}
				LogEvent("REALTIME_START", string.Format(CultureInfo.InvariantCulture,
					"playback={0};since_utc={1};last_pre_realtime_utc={2};hist_tickreplay={3};hist_tickbar={4};hist_bars={5};non_rt_quote_events={6}",
					playback, TimeConv.IsoUtc(since), lastPreRealtimeUtc == DateTime.MinValue ? string.Empty : TimeConv.IsoUtc(lastPreRealtimeUtc),
					totals[(int)TradeSource.HistoricalTickReplay].Events, totals[(int)TradeSource.HistoricalTickBar].Events, histBars, nonRealtimeQuoteEvents));
				LogConnections("CONNECTIONS_AT_REALTIME");
				int profiles = WriteLevelsFile("REALTIME_START");
				LogEvent("LEVELS", "momento=REALTIME_START;perfiles=" + profiles.ToString(CultureInfo.InvariantCulture) + ";archivo=" + (levelsPath ?? string.Empty));
				StartPanelTimer();
			}
			catch (Exception ex)
			{
				RecordError("OnEnterRealtime", ex);
			}
		}

		private void Shutdown()
		{
			StopPanelTimer();
			if (tradeWriter == null && eventWriter == null && minuteWriter == null)
				return;
			try
			{
				if (tradeWriter != null && !tradeWriter.Complete(5000))
					LogEvent("WRITER_TIMEOUT", "trades: el escritor no terminó en 5 s; lo pendiente puede perderse");
				MinuteBar last = null;
				lock (sync)
					if (minutes != null) last = minutes.Flush();
				if (minuteWriter != null)
				{
					if (last != null) minuteWriter.Enqueue(last, 5000);
					if (!minuteWriter.Complete(5000))
						LogEvent("WRITER_TIMEOUT", "minutos: el escritor no terminó en 5 s; lo pendiente puede perderse");
				}
				int profiles = WriteLevelsFile("STOP");
				LogEvent("LEVELS", "momento=STOP;perfiles=" + profiles.ToString(CultureInfo.InvariantCulture) + ";archivo=" + (levelsPath ?? string.Empty));
				LogEvent("STOP", BuildSummary());
				if (eventWriter != null)
					eventWriter.Complete(3000);
			}
			catch (Exception ex)
			{
				Print("MNQDataProbe error al cerrar: " + ex.Message);
			}
		}
		#endregion

		#region Eventos de datos
		protected override void OnBarUpdate()
		{
			if (clock == null || State != State.Historical || Bars.IsTickReplay)
				return;
			try
			{
				if (BarsPeriod.BarsPeriodType == BarsPeriodType.Tick && BarsPeriod.Value == 1)
					HandleHistoricalTickBar();
				else
					lock (sync)
					{
						histBars++;
						histBarVolume += Volume[0];
					}
			}
			catch (Exception ex)
			{
				RecordError("OnBarUpdate", ex);
			}
		}

		protected override void OnMarketData(MarketDataEventArgs e)
		{
			if (clock == null)
				return;
			try
			{
				if (e.MarketDataType == MarketDataType.Last)
					HandleTrade(e);
				else if (e.MarketDataType == MarketDataType.Bid)
					HandleQuote(true, e);
				else if (e.MarketDataType == MarketDataType.Ask)
					HandleQuote(false, e);
			}
			catch (Exception ex)
			{
				RecordError("OnMarketData", ex);
			}
		}

		// Solo cuenta eventos para acreditar si hay nivel 2; no los registra.
		protected override void OnMarketDepth(MarketDepthEventArgs e)
		{
			if (Interlocked.Increment(ref depthEvents) == 1)
				LogEvent("DEPTH_FIRST", "type=" + e.MarketDataType + ";operation=" + e.Operation + ";position=" + e.Position);
		}

		protected override void OnConnectionStatusUpdate(ConnectionStatusEventArgs e)
		{
			if (clock == null || e == null || e.Connection == null)
				return;
			try
			{
				string provider = ProviderOf(e.Connection);
				bool relevant = ServesInstrument(e.Connection);
				LogEvent("CONNECTION", string.Format(CultureInfo.InvariantCulture, "provider={0};relevant={1};status={2};price={3};prev_status={4};prev_price={5}",
					provider, relevant, e.Status, e.PriceStatus, e.PreviousStatus, e.PreviousPriceStatus));
				if (!relevant)
					return;
				// Interrupción = pérdida de una conexión de precios que estaba conectada. La secuencia inicial
				// Disconnected -> Connecting -> Connected que NT reenvía al cargar el indicador NO cuenta.
				bool lost = e.PreviousPriceStatus == ConnectionStatus.Connected && e.PriceStatus != ConnectionStatus.Connected;
				lock (sync)
				{
					providerLabel = provider;
					priceStatusLabel = e.PriceStatus.ToString();
					if (e.PriceStatus != ConnectionStatus.Connected)
						InvalidateQuotes("INVALIDADA_POR_DESCONEXION");
					if (lost)
						interruptionsUtc.Add(DateTime.UtcNow);
				}
			}
			catch (Exception ex)
			{
				RecordError("OnConnectionStatusUpdate", ex);
			}
		}

		private void HandleQuote(bool isBid, MarketDataEventArgs e)
		{
			if (State != State.Realtime)
			{
				lock (sync) nonRealtimeQuoteEvents++;
				return;
			}
			bool valid = PriceGrid.IsValidPrice(e.Price, tickSize);
			long stamp = Stopwatch.GetTimestamp();
			bool firstPair = false;
			double pairBid = double.NaN, pairAsk = double.NaN;
			lock (sync)
			{
				if (isBid)
				{
					bidEvents++;
					hasBid = valid;
					sBid = valid ? e.Price : double.NaN;
					sBidSize = e.Volume;
					sBidStamp = stamp;
					sBidNt = e.Time;
				}
				else
				{
					askEvents++;
					hasAsk = valid;
					sAsk = valid ? e.Price : double.NaN;
					sAskSize = e.Volume;
					sAskStamp = stamp;
					sAskNt = e.Time;
				}
				if (!valid)
					quoteMissingReason = "COTIZACION_INVALIDA";
				if (hasBid && hasAsk && !quoteStreamSeen)
				{
					quoteStreamSeen = true;
					firstPair = true;
					pairBid = sBid;
					pairAsk = sAsk;
				}
			}
			if (firstPair)
				LogEvent("QUOTE_STREAM", string.Format(CultureInfo.InvariantCulture, "first_valid_pair bid={0} ask={1} nt_time={2}", pairBid, pairAsk, TimeConv.Iso(e.Time)));
		}

		private void HandleTrade(MarketDataEventArgs e)
		{
			TradeSource src;
			if (State == State.Historical) src = TradeSource.HistoricalTickReplay;
			else if (State == State.Transition) src = TradeSource.Transition;
			else src = isPlayback ? TradeSource.RealtimePlayback : TradeSource.RealtimeLive;

			bool attachedBidOk = PriceGrid.IsValidPrice(e.Bid, tickSize);
			bool attachedAskOk = PriceGrid.IsValidPrice(e.Ask, tickSize);
			RecordTrade(src, e.Time, e.Price, e.Volume, attachedBidOk ? e.Bid : double.NaN, attachedAskOk ? e.Ask : double.NaN, e.Bid, e.Ask);
		}

		private void HandleHistoricalTickBar()
		{
			double v = Volume[0];
			long vol = (long)Math.Round(v);
			if (Math.Abs(v - vol) > 1e-9)
				lock (sync) fractionalVolumeEvents++;
			RecordTrade(TradeSource.HistoricalTickBar, Time[0], Close[0], vol, double.NaN, double.NaN, double.NaN, double.NaN);
		}

		private void RecordTrade(TradeSource src, DateTime ntTime, double price, long volume, double attachedBid, double attachedAsk, double rawBid, double rawAsk)
		{
			bool amb, inv;
			DateTime utc = TimeConv.ToUtc(ntTime, ntTz, out amb, out inv);
			bool isRt = src == TradeSource.RealtimeLive || src == TradeSource.RealtimePlayback;
			long stamp = Stopwatch.GetTimestamp();
			DateTime localUtc = DateTime.UtcNow;

			var r = new TradeRecord
			{
				Source = src, NtTime = ntTime, Utc = utc, TzAmbiguous = amb, TzInvalid = inv,
				RecvUtc = src == TradeSource.RealtimeLive ? localUtc : DateTime.MinValue,
				Price = price, Volume = volume, QuoteOrigin = QuoteOrigin.None,
				Bid = double.NaN, Ask = double.NaN, BidSize = -1, AskSize = -1, QuoteAgeMs = double.NaN,
				AttachedBid = attachedBid, AttachedAsk = attachedAsk
			};
			var missing = new StringBuilder();
			if (src != TradeSource.RealtimeLive)
				AppendMissing(missing, "recv_utc", src == TradeSource.RealtimePlayback ? "PLAYBACK" : (src == TradeSource.Transition ? "TRANSICION" : "HISTORICO"));
			if (double.IsNaN(attachedBid) || double.IsNaN(attachedAsk))
				AppendMissing(missing, "attached_bid_ask", src == TradeSource.HistoricalTickBar ? "NO_EXISTE_EN_BARRA_1_TICK" : "NO_ENTREGADO_O_INVALIDO");

			var q = new QuoteInput { Bid = double.NaN, Ask = double.NaN, AgeSeconds = double.NaN };
			bool write;
			bool logOverlap = false;
			string rollSummary = null;
			MinuteBar closedBar = null;

			lock (sync)
			{
				r.Seq = ++seq;
				if (isRt)
				{
					q.HasBid = hasBid;
					q.HasAsk = hasAsk;
					q.Bid = sBid;
					q.Ask = sAsk;
					q.ProvenanceVerified = src == TradeSource.RealtimeLive || ClassifyPlayback;
					if (hasBid && hasAsk)
					{
						if (src == TradeSource.RealtimeLive)
							q.AgeSeconds = (stamp - Math.Min(sBidStamp, sAskStamp)) / (double)Stopwatch.Frequency;
						else
							q.AgeSeconds = (ntTime - (sBidNt < sAskNt ? sBidNt : sAskNt)).TotalSeconds;
						r.QuoteOrigin = QuoteOrigin.Stream;
						r.Bid = sBid;
						r.Ask = sAsk;
						r.BidSize = sBidSize;
						r.AskSize = sAskSize;
						r.QuoteAgeMs = q.AgeSeconds * 1000.0;
						if (!double.IsNaN(attachedBid) && !double.IsNaN(attachedAsk)
							&& (PriceGrid.ToTicks(attachedBid, tickSize) != PriceGrid.ToTicks(sBid, tickSize) || PriceGrid.ToTicks(attachedAsk, tickSize) != PriceGrid.ToTicks(sAsk, tickSize)))
							attachedMismatch++;
					}
					else
						AppendMissing(missing, "bid_ask", quoteMissingReason);
					if (src == TradeSource.RealtimeLive)
						substRtAttached.Observe(price, rawBid, rawAsk, tickSize);
				}
				else
				{
					// Histórico/transición: solo existe el Bid/Ask asociado al evento, sin procedencia acreditada.
					q.HasBid = !double.IsNaN(attachedBid);
					q.HasAsk = !double.IsNaN(attachedAsk);
					q.Bid = attachedBid;
					q.Ask = attachedAsk;
					q.ProvenanceVerified = false;
					r.QuoteOrigin = (q.HasBid || q.HasAsk) ? QuoteOrigin.Attached : QuoteOrigin.None;
					AppendMissing(missing, "bid_ask", "PROCEDENCIA_NO_ACREDITADA");
					if (src == TradeSource.HistoricalTickReplay)
						substHist.Observe(price, rawBid, rawAsk, tickSize);
				}

				r.Class = BidAskClassifier.Classify(price, volume, q, tickSize, MaxQuoteAgeSeconds);
				// Métrica secundaria: solo dentro del flujo en tiempo real; el histórico/transición rompe la cadena.
				if (isRt)
					r.Sweep = sweepTracker.Evaluate(r.Class, ntTime, price, r.Bid, r.Ask, tickSize);
				else
				{
					sweepTracker.Reset();
					r.Sweep = SweepSide.None;
				}
				r.Session = clock.Describe(utc);
				r.DayType = LookupDayType(r.Session.TradeDate);
				string srcCode = TradeCsv.SourceCode(src);
				levels.Add(r.Seq, srcCode, utc, price, volume, r.DayType, r.Session);
				closedBar = minutes.Add(srcCode, utc, price, volume, r.DayType, r.Class.Side, r.Sweep);
				totals[(int)src].Add(r.Class, volume, r.Sweep);
				coverage[(int)src].Observe(utc);

				if (isRt)
				{
					if (lastPreRealtimeUtc != DateTime.MinValue)
					{
						if (utc < lastPreRealtimeUtc) { overlapEvents++; logOverlap = overlapEvents == 1; }
						else if (utc == lastPreRealtimeUtc) boundaryTies++;
					}
					if (r.Session.TradeDate != sessionTradeDate)
					{
						if (sessionTradeDate != DateTime.MinValue)
							rollSummary = "trade_date=" + sessionTradeDate.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture) + ";" + sessionAcc.ToSummary();
						sessionAcc = new FlowAccumulator();
						sessionTradeDate = r.Session.TradeDate;
					}
					sessionAcc.Add(r.Class, volume, r.Sweep);
					lastTradeUtc = utc;
					lastTradeNy = r.Session.NyLocal;
					lastTradeLocalUtc = localUtc;
				}
				else if (utc > lastPreRealtimeUtc)
					lastPreRealtimeUtc = utc;

				write = tradeWriter != null && (src == TradeSource.RealtimeLive || src == TradeSource.RealtimePlayback || src == TradeSource.Transition || WriteHistoricalTicks);
			}

			r.Missing = missing.ToString();
			if (write)
			{
				// En vivo nunca se bloquea el hilo de datos; en histórico/transición/replay se espera (hasta 30 s) para no perder registros.
				if (src == TradeSource.RealtimeLive) tradeWriter.TryEnqueue(r);
				else tradeWriter.Enqueue(r, 30000);
			}
			if (closedBar != null && minuteWriter != null)
			{
				if (src == TradeSource.RealtimeLive) minuteWriter.TryEnqueue(closedBar);
				else minuteWriter.Enqueue(closedBar, 30000);
			}
			if (logOverlap)
				LogEvent("OVERLAP", "evento en tiempo real con timestamp anterior al último histórico/transición; seq=" + r.Seq.ToString(CultureInfo.InvariantCulture));
			if (rollSummary != null)
				LogEvent("SESSION_ROLL", rollSummary);
		}

		private static void AppendMissing(StringBuilder sb, string field, string reason)
		{
			if (sb.Length > 0) sb.Append('|');
			sb.Append(field).Append(':').Append(reason);
		}

		private void InvalidateQuotes(string reason)
		{
			hasBid = false;
			hasAsk = false;
			sBid = double.NaN;
			sAsk = double.NaN;
			sBidSize = -1;
			sAskSize = -1;
			quoteMissingReason = reason;
			sweepTracker.Reset();
		}

		private DayType LookupDayType(DateTime tradeDate)
		{
			DayType dt;
			if (dayTypeCache.TryGetValue(tradeDate, out dt))
				return dt;
			dt = DayType.Regular;
			try
			{
				TradingHours th = Bars.TradingHours;
				if (th == null) dt = DayType.Unknown;
				else if (th.Holidays != null && th.Holidays.ContainsKey(tradeDate)) dt = DayType.Holiday;
				else if (th.PartialHolidays != null && th.PartialHolidays.ContainsKey(tradeDate)) dt = DayType.SpecialClose;
			}
			catch (Exception)
			{
				dt = DayType.Unknown;
			}
			dayTypeCache[tradeDate] = dt;
			return dt;
		}
		#endregion

		#region Registro y utilidades
		// Lista de rollovers de NinjaTrader y primera fecha operativa del contrato del gráfico (para marcar sesiones de otro contrato).
		private string DescribeRollovers(MasterInstrument mi)
		{
			var sb = new StringBuilder();
			try
			{
				if (mi.RolloverCollection == null)
					return "sin_rollovers";
				foreach (Rollover r in mi.RolloverCollection)
				{
					if (sb.Length > 0) sb.Append(' ');
					sb.AppendFormat(CultureInfo.InvariantCulture, "{0:yyyy-MM}@{1:yyyy-MM-dd}({2})", r.ContractMonth, r.Date, r.Offset);
					if (!isContinuous && r.ContractMonth.Year == Instrument.Expiry.Year && r.ContractMonth.Month == Instrument.Expiry.Month)
						contractFrom = r.Date.Date;
				}
			}
			catch (Exception ex)
			{
				RecordError("DescribeRollovers", ex);
			}
			return sb.Length == 0 ? "sin_rollovers" : sb.ToString();
		}

		private static string SafeGlobalMergePolicy()
		{
			try { return Core.Globals.MarketDataOptions.GlobalMergePolicy.ToString(); }
			catch (Exception) { return "?"; }
		}

		/// <summary>Reescribe el archivo de niveles por sesión (pocos KB) de forma atómica. Devuelve la cantidad de perfiles.</summary>
		private int WriteLevelsFile(string why)
		{
			string path = levelsPath;
			if (path == null || levels == null)
				return 0;
			string text;
			int n = 0;
			lock (sync)
			{
				var sb = new StringBuilder();
				sb.AppendLine(LevelsCsv.Header);
				foreach (SessionLevelsEntry e in levels.Entries)
				{
					sb.AppendLine(LevelsCsv.Format(levels, e, tickSize));
					n++;
				}
				text = sb.ToString();
			}
			lock (levelsFileSync)
			{
				try
				{
					string tmp = path + ".tmp";
					File.WriteAllText(tmp, text, new UTF8Encoding(false));
					if (File.Exists(path)) File.Replace(tmp, path, null);
					else File.Move(tmp, path);
					Interlocked.Increment(ref levelsWrites);
				}
				catch (Exception ex)
				{
					RecordError("WriteLevelsFile(" + why + ")", ex);
				}
			}
			return n;
		}

		private DateTime NowUtc(bool playback)
		{
			if (playback && Connection.PlaybackConnection != null && ntTz != null)
			{
				bool a, i;
				return TimeConv.ToUtc(Connection.PlaybackConnection.Now, ntTz, out a, out i);
			}
			return DateTime.UtcNow;
		}

		private bool ServesInstrument(Connection c)
		{
			return c != null && c.InstrumentTypes != null && System.Linq.Enumerable.Contains(c.InstrumentTypes, Instrument.MasterInstrument.InstrumentType);
		}

		// El enum Provider usa nombres genéricos (p.ej. Provider31 = 50); el tipo de las opciones identifica el adaptador.
		// No se usa Options.Name: es el nombre que el usuario le puso a la conexión y puede contener datos de la cuenta.
		private static string ProviderOf(Connection c)
		{
			try
			{
				if (c.Options == null) return "?";
				return c.Options.Provider + "/" + (int)c.Options.Provider + " (" + c.Options.GetType().FullName + ")";
			}
			catch (Exception) { return "?"; }
		}

		private void LogConnections(string kind)
		{
			var sb = new StringBuilder();
			lock (Connection.Connections)
			{
				foreach (Connection c in Connection.Connections)
				{
					bool relevant = ServesInstrument(c);
					if (sb.Length > 0) sb.Append(" | ");
					sb.AppendFormat(CultureInfo.InvariantCulture, "provider={0};relevant={1};status={2};price={3}", ProviderOf(c), relevant, c.Status, c.PriceStatus);
					if (relevant && c.PriceStatus == ConnectionStatus.Connected)
						lock (sync)
						{
							providerLabel = ProviderOf(c);
							priceStatusLabel = c.PriceStatus.ToString();
						}
				}
			}
			LogEvent(kind, sb.Length == 0 ? "sin conexiones" : sb.ToString());
		}

		private void LogEvent(string kind, string detail)
		{
			BoundedWriter<string> w = eventWriter;
			if (w == null)
				return;
			string d = (detail ?? string.Empty).Replace("\"", "\"\"").Replace("\r", " ").Replace("\n", " ");
			w.TryEnqueue(TimeConv.IsoUtc(DateTime.UtcNow) + "," + kind + ",\"" + d + "\"");
		}

		private void RecordError(string where, Exception ex)
		{
			long n;
			string text = where + ": " + ex.GetType().Name + ": " + ex.Message;
			lock (sync)
			{
				n = ++errorCount;
				lastError = text;
			}
			if (n <= 20)
			{
				LogEvent("ERROR", text + " | " + (ex.StackTrace ?? string.Empty));
				Print("MNQDataProbe ERROR " + text);
			}
		}

		private string BuildSummary()
		{
			var sb = new StringBuilder();
			lock (sync)
			{
				for (int i = 0; i < SourceCount; i++)
				{
					if (totals == null || totals[i].Events == 0) continue;
					CoverageTracker c = coverage[i];
					sb.AppendFormat(CultureInfo.InvariantCulture, "[{0}] {1};first={2};last={3};max_gap_s={4:0.###};backward_steps={5} ",
						TradeCsv.SourceCode((TradeSource)i), totals[i].ToSummary(), TimeConv.IsoUtc(c.FirstUtc), TimeConv.IsoUtc(c.LastUtc), c.MaxGap.TotalSeconds, c.BackwardSteps);
				}
				sb.AppendFormat(CultureInfo.InvariantCulture,
					"[QUOTES] bid_events={0};ask_events={1};non_rt_quote_events={2};attached_mismatch={3};stream_seen={4} " +
					"[SUBST] hist={5}({6}/{7});rt_attached_pattern={8}/{9} [HIST_BARS] bars={10};volume={11} " +
					"[BOUNDARY] overlap={12};ties={13};interruptions={14};fractional_volume={15} [DEPTH] events={16} [ERRORS] count={17};last={18}",
					bidEvents, askEvents, nonRealtimeQuoteEvents, attachedMismatch, quoteStreamSeen,
					substHist.Verdict(SubstMinSamples, SubstThreshold), substHist.Pattern, substHist.Observed, substRtAttached.Pattern, substRtAttached.Observed,
					histBars, histBarVolume, overlapEvents, boundaryTies, interruptionsUtc.Count, fractionalVolumeEvents,
					Interlocked.Read(ref depthEvents), errorCount, lastError ?? string.Empty);
			}
			BoundedWriter<TradeRecord> tw = tradeWriter;
			if (tw != null)
				sb.AppendFormat(CultureInfo.InvariantCulture, " [WRITER] offered={0};enqueued={1};written={2};dropped={3};write_errors={4};pending={5};last_error={6}",
					tw.Offered, tw.Enqueued, tw.Written, tw.Dropped, tw.WriteErrors, tw.Pending, tw.LastError ?? string.Empty);
			BoundedWriter<MinuteBar> mw = minuteWriter;
			lock (sync)
				if (minutes != null && levels != null)
					sb.AppendFormat(CultureInfo.InvariantCulture, " [MINUTES] closed={0};invalid={1};offered={2};written={3};dropped={4};write_errors={5};pending={6} [LEVELS] profiles={7};writes={8};contract_from={9}",
						minutes.BarsClosed, minutes.InvalidTrades, mw != null ? mw.Offered : 0, mw != null ? mw.Written : 0, mw != null ? mw.Dropped : 0,
						mw != null ? mw.WriteErrors : 0, mw != null ? mw.Pending : 0, levels.Count, Interlocked.Read(ref levelsWrites),
						contractFrom == DateTime.MinValue ? "?" : contractFrom.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture));
			try
			{
				using (Process p = Process.GetCurrentProcess())
					sb.AppendFormat(CultureInfo.InvariantCulture, " [MEM] private_mb={0};working_set_mb={1};gc_mb={2}",
						p.PrivateMemorySize64 >> 20, p.WorkingSet64 >> 20, GC.GetTotalMemory(false) >> 20);
			}
			catch (Exception) { }
			return sb.ToString();
		}
		#endregion

		#region Panel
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
				if (clock == null || ChartControl == null)
					return;
				DataStatus status;
				string text = BuildPanel(out status);
				Brush brush = status == DataStatus.Valido ? Brushes.LimeGreen
					: status == DataStatus.Incompleto ? Brushes.Orange
					: status == DataStatus.Error ? Brushes.Red : Brushes.LightGray;
				// Oculto: no se dibuja (al cambiar la propiedad NinjaTrader recarga el indicador y borra el panel anterior).
				if (InfoPanel != MnqPanelMode.Oculto)
					Draw.TextFixed(this, PanelTag, text, PanelPosition, brush, panelFont, Brushes.Transparent, Brushes.Black, 75);
				if (DrawPriorLevels)
					DrawPrior();
				ForceRefresh();

				BoundedWriter<TradeRecord> tw = tradeWriter;
				if (tw != null && tw.Dropped > lastReportedDrops)
				{
					LogEvent("QUEUE_DROP", "descartados_acumulados=" + tw.Dropped.ToString(CultureInfo.InvariantCulture));
					lastReportedDrops = tw.Dropped;
				}
				if ((DateTime.UtcNow - lastSummaryLocalUtc).TotalSeconds >= 60)
				{
					lastSummaryLocalUtc = DateTime.UtcNow;
					LogEvent("SUMMARY", BuildSummary());
					WriteLevelsFile("SUMMARY");
				}
			}
			catch (Exception ex)
			{
				RecordError("Panel", ex);
			}
		}

		// Niveles RTH de la sesión previa en el gráfico: solo si su perfil está COMPLETO (regla de la Fase A).
		private void DrawPrior()
		{
			LevelsSnapshot p;
			lock (sync)
			{
				DateTime td = clock.Describe(NowUtc(Connection.PlaybackConnection != null)).TradeDate;
				p = LevelsSnapshot.Of(levels, levels.PreviousBefore(td, ProfileKind.Rth), tickSize);
			}
			if (!(p.Valid && p.Status == "COMPLETO"))
			{
				if (priorDrawn)
				{
					RemoveDrawObject(TagPrevPoc);
					RemoveDrawObject(TagPrevVah);
					RemoveDrawObject(TagPrevVal);
					priorDrawn = false;
				}
				return;
			}
			if (priorDrawn && p.Poc == drawnPoc && p.Vah == drawnVah && p.Val == drawnVal)
				return;
			Draw.HorizontalLine(this, TagPrevVah, p.Vah, Brushes.IndianRed, DashStyleHelper.Dash, 2);
			Draw.HorizontalLine(this, TagPrevVal, p.Val, Brushes.MediumSeaGreen, DashStyleHelper.Dash, 2);
			Draw.HorizontalLine(this, TagPrevPoc, p.Poc, Brushes.Goldenrod, DashStyleHelper.Solid, 2);
			drawnPoc = p.Poc;
			drawnVah = p.Vah;
			drawnVal = p.Val;
			priorDrawn = true;
		}

		private static string FormatLevels(LevelsSnapshot s, bool withIb)
		{
			var ci = CultureInfo.InvariantCulture;
			string t = string.Format(ci, "POC {0} · VAH {1} · VAL {2} · VWAP {3:0.00}", s.Poc, s.Vah, s.Val, s.Vwap);
			if (withIb && !double.IsNaN(s.IbHigh))
				t += string.Format(ci, " · IB {0}–{1}", s.IbLow, s.IbHigh);
			return t;
		}

		private string BuildPanel(out DataStatus status)
		{
			bool playbackNow = Connection.PlaybackConnection != null;
			DateTime nowUtc = NowUtc(playbackNow);
			SessionInfo nowSession = clock.Describe(nowUtc);
			DateTime sessionStartUtc = clock.SessionStartUtc(nowSession.TradeDate);
			bool inSession = false;
			try
			{
				DateTime ntNow = playbackNow ? Connection.PlaybackConnection.Now : Core.Globals.Now;
				inSession = sessionIterator != null && sessionIterator.IsInSession(ntNow, false, true);
			}
			catch (Exception) { inSession = false; }

			BoundedWriter<TradeRecord> tw = tradeWriter;
			var ci = CultureInfo.InvariantCulture;
			var sb = new StringBuilder();
			var reasons = new List<string>();
			string modeLabel = "";

			lock (sync)
			{
				int interruptionsInSession = 0;
				foreach (DateTime t in interruptionsUtc)
					if (t >= sessionStartUtc) interruptionsInSession++;

				bool rtActive = State == State.Realtime;
				FlowAccumulator live = totals[(int)(isPlayback ? TradeSource.RealtimePlayback : TradeSource.RealtimeLive)];
				bool sessionMatches = sessionTradeDate == nowSession.TradeDate;
				FlowAccumulator sess = sessionMatches ? sessionAcc : new FlowAccumulator();

				bool conserved = sessionAcc.IsConserved;
				for (int i = 0; i < SourceCount; i++)
					conserved &= totals[i].IsConserved;

				var h = new ProbeHealth
				{
					HasError = errorCount > 0 || (WriteToDisk && tw == null),
					ErrorText = errorCount > 0 ? lastError : (WriteToDisk && tw == null ? "no se pudo abrir el archivo de captura" : null),
					InstrumentOk = instrumentOk,
					IsRealtime = rtActive,
					IsPlayback = isPlayback,
					MarketInSession = inSession,
					RealtimeTrades = live.Events,
					AccumulatorsConserved = conserved,
					WriteToDisk = WriteToDisk,
					Dropped = tw != null ? tw.Dropped : 0,
					WriteErrors = tw != null ? tw.WriteErrors : 0,
					QuoteStreamSeen = quoteStreamSeen,
					SessionStartCovered = realtimeSinceUtc != DateTime.MinValue && realtimeSinceUtc <= sessionStartUtc && interruptionsInSession == 0,
					InterruptionsInSession = interruptionsInSession,
					OverlapEvents = overlapEvents,
					IsContinuousContract = isContinuous
				};
				status = StatusEvaluator.Evaluate(h, reasons);

				string mode = !rtActive ? (State == State.Transition ? "TRANSICIÓN" : "HISTÓRICO (cargando)") : (isPlayback ? "REPLAY (Playback)" : "TIEMPO REAL EN VIVO");
				modeLabel = mode;
				sb.AppendLine("MNQDataProbe " + ProbeVersion + " — observador, sin órdenes");
				sb.AppendLine(string.Format(ci, "Instrumento: {0} · tick {1} · USD/pt {2} · plantilla: {3}", instrumentLabel, tickSize, Instrument.MasterInstrument.PointValue, tradingHoursLabel));
				sb.AppendLine(string.Format(ci, "Modo: {0} · Tick Replay: {1} · serie: {2}", mode, Bars.IsTickReplay ? "sí" : "no", BarsPeriod));
				sb.AppendLine(string.Format(ci, "Conexión: proveedor {0} · precio {1} · interrupciones {2} (sesión {3})", providerLabel, priceStatusLabel, interruptionsUtc.Count, interruptionsInSession));
				sb.AppendLine(string.Format(ci, "Mercado (plantilla NT): {0} · NY {1:yyyy-MM-dd HH:mm:ss} · fecha operativa {2:yyyy-MM-dd} ({3}) · {4} · IB {5}",
					inSession ? "EN SESIÓN" : "FUERA DE SESIÓN", nowSession.NyLocal, nowSession.TradeDate, TradeCsv.DayTypeCode(LookupDayType(nowSession.TradeDate)),
					nowSession.Segment.ToString().ToUpperInvariant(), nowSession.InInitialBalance ? "sí" : "no"));
				if (lastTradeUtc == DateTime.MinValue)
					sb.AppendLine("Última operación RT: ninguna");
				else
					sb.AppendLine(string.Format(ci, "Última operación RT: {0:HH:mm:ss.fff} ET (hace {1:0.0} s) · operaciones RT: {2:N0}",
						lastTradeNy, (DateTime.UtcNow - lastTradeLocalUtc).TotalSeconds, live.Events));
				sb.AppendLine(string.Format(ci, "Volumen sesión {0:yyyy-MM-dd}: {1:N0} = Ask {2:N0} + Bid {3:N0} + no clasif. {4:N0} · DELTA ESTRICTO {5:+#,0;-#,0;0} · conservación {6}",
					nowSession.TradeDate, sess.ProcessedVolume, sess.BuyVolume, sess.SellVolume, sess.UnclassifiedVolume, sess.Delta, sess.IsConserved ? "OK" : "FALLA"));
				sb.AppendLine(string.Format(ci, "Delta con barridos (secundario): {0:+#,0;-#,0;0} = (Ask {1:N0} + barrido {2:N0}) − (Bid {3:N0} + barrido {4:N0}) · no clasif. {5:N0}",
					sess.ExtendedDelta, sess.BuyVolume, sess.SweepBuyVolume, sess.SellVolume, sess.SweepSellVolume, sess.ExtendedUnclassifiedVolume));
				sb.AppendLine(string.Format(ci, "No clasif.: spread {0:N0} · sin quote {1:N0} · cruzada {2:N0} · antigua {3:N0} · fuera {4:N0} (sobre Ask {5:N0} / bajo Bid {6:N0}) · procedencia {7:N0} · vol. inválido {8:N0} ev",
					sess.ReasonVolume[(int)ClassReason.InsideSpread], sess.ReasonVolume[(int)ClassReason.NoQuote], sess.ReasonVolume[(int)ClassReason.CrossedOrLocked],
					sess.ReasonVolume[(int)ClassReason.StaleQuote] + sess.ReasonVolume[(int)ClassReason.QuoteAgeUnknown], sess.ReasonVolume[(int)ClassReason.OutsideQuote],
					sess.OutsideAboveAskVolume, sess.OutsideBelowBidVolume, sess.ReasonVolume[(int)ClassReason.ProvenanceUnverified], sess.InvalidVolumeEvents));
				sb.AppendLine(string.Format(ci, "Bid/Ask nivel 1: flujo {0} (bid {1:N0} ev / ask {2:N0} ev) · difiere del asociado: {3:N0}",
					quoteStreamSeen ? "observado" : "NO observado", bidEvents, askEvents, attachedMismatch));
				CoverageTracker cov = coverage[(int)(isPlayback ? TradeSource.RealtimePlayback : TradeSource.RealtimeLive)];
				sb.AppendLine(cov.Count == 0 ? "Cobertura RT: sin eventos"
					: string.Format(ci, "Cobertura RT: {0:HH:mm:ss} → {1:HH:mm:ss} ET · desde inicio de sesión: {2}",
						clock.ToNy(cov.FirstUtc), clock.ToNy(cov.LastUtc), h.SessionStartCovered ? "sí" : "no"));
				sb.AppendLine(string.Format(ci, "Histórico: Tick Replay {0:N0} · barras 1 tick {1:N0} · barras agregadas {2:N0} (vol {3:N0}) · delta histórico: NO VALIDADO",
					totals[(int)TradeSource.HistoricalTickReplay].Events, totals[(int)TradeSource.HistoricalTickBar].Events, histBars, histBarVolume));
				if (WriteHistoricalTicks && !histTradesAvailable)
					sb.AppendLine("AVISO: 'Registrar CADA operación histórica' está activado, pero esta serie NO tiene Tick Replay ni es de 1 tick → no hay operaciones históricas para registrar");
				sb.AppendLine(string.Format(ci, "Sustitución Bid/Ask histórico: {0} ({1:N0}/{2:N0}) · nivel 2: {3:N0} eventos",
					substHist.Verdict(SubstMinSamples, SubstThreshold), substHist.Pattern, substHist.Observed, Interlocked.Read(ref depthEvents)));

				LevelsSnapshot prev = LevelsSnapshot.Of(levels, levels.PreviousBefore(nowSession.TradeDate, ProfileKind.Rth), tickSize);
				LevelsSnapshot cur = LevelsSnapshot.Of(levels, levels.Find(nowSession.TradeDate, ProfileKind.Rth), tickSize);
				if (!prev.Valid && !cur.Valid)
					sb.AppendLine("AMT: sin perfiles RTH todavía (la historia requiere Tick Replay o barras de 1 tick)");
				else
				{
					if (prev.Valid)
						sb.AppendLine(string.Format(ci, "AMT RTH previa {0:yyyy-MM-dd} [{1}{2}]: {3}{4}", prev.TradeDate, prev.Status,
							prev.Reasons.Length > 0 ? ": " + prev.Reasons : "", FormatLevels(prev, true),
							prev.Status == "COMPLETO" ? (DrawPriorLevels ? " (líneas en el gráfico)" : "") : " — NO usar como referencia"));
					else
						sb.AppendLine("AMT RTH previa: sin datos");
					sb.AppendLine(cur.Valid
						? string.Format(ci, "AMT RTH {0:yyyy-MM-dd} en desarrollo: {1}", cur.TradeDate, FormatLevels(cur, true))
						: "AMT RTH de hoy: todavía sin operaciones RTH");
				}
			}

			if (tw != null)
			{
				sb.AppendLine(string.Format(ci, "Disco: {0} [{1}] · cola {2:N0} · escritos {3:N0} · descartados {4:N0}", tradesPath, captureDirOrigin, tw.Pending, tw.Written, tw.Dropped));
				BoundedWriter<MinuteBar> mw = minuteWriter;
				sb.AppendLine(string.Format(ci, "Barras 1 min: {0} · niveles por sesión: {1} (cada 60 s)",
					mw != null ? string.Format(ci, "{0:N0} escritas, {1:N0} descartadas", mw.Written, mw.Dropped) : "desactivadas",
					levelsPath != null ? Path.GetFileName(levelsPath) : "-"));
			}
			else
				sb.AppendLine(WriteToDisk ? "Disco: ERROR al abrir archivo" : "Disco: desactivado");
			if (InfoPanel == MnqPanelMode.Compacto)
			{
				// Dos líneas: qué está haciendo y si la captura está bien. El diagnóstico completo sigue en "Completo" y en _events.csv.
				sb.Clear();
				sb.AppendLine(string.Format(ci, "MNQDataProbe {0} (observador, sin órdenes) · {1} · Tick Replay {2} · {3}", ProbeVersion, modeLabel,
					Bars.IsTickReplay ? "sí" : "no",
					tw != null ? string.Format(ci, "captura: {0:N0} escritos, {1:N0} descartados", tw.Written, tw.Dropped)
						: (WriteToDisk ? "captura: ERROR al abrir archivo" : "captura desactivada")));
			}
			sb.Append("ESTADO: " + StatusEvaluator.Label(status));
			if (reasons.Count > 0)
				sb.Append(" — " + string.Join("; ", reasons));
			return sb.ToString();
		}
		#endregion

		#region Properties
		[Display(Name = "Registrar a disco", Description = "Escribe operaciones y eventos en la carpeta indicada en Documents\\NinjaTrader 8\\MNQAMT\\carpeta_capturas.txt (la escribe mnq.ps1 instalar); si no existe, en Documents\\NinjaTrader 8\\MNQAMT\\captures.", GroupName = "1. Captura", Order = 1)]
		public bool WriteToDisk { get; set; }

		[Display(Name = "Registrar CADA operación histórica (GB)", Description = "Incluye en _trades.csv cada trade histórico (Tick Replay o barras de 1 tick): ≈0,9 GB por día. Para niveles y estudios alcanzan las barras de 1 minuto.", GroupName = "1. Captura", Order = 2)]
		public bool WriteHistoricalTicks { get; set; }

		[Display(Name = "Registrar barras de 1 minuto con perfil", Description = "Escribe <captura>_minutos.csv: OHLC, volumen por precio y flujo por minuto, también del histórico de Tick Replay (≈1 MB por día). Los niveles por sesión se escriben siempre en <captura>_niveles_nt.csv.", GroupName = "1. Captura", Order = 3)]
		public bool WriteMinuteBars { get; set; }

		[Range(1000, 5000000)]
		[Display(Name = "Capacidad de cola (registros)", Description = "Registros en memoria antes de descartar. Un descarte deja la captura INCOMPLETA.", GroupName = "1. Captura", Order = 4)]
		public int QueueCapacity { get; set; }

		[Range(0, 3600)]
		[Display(Name = "Antigüedad máx. Bid/Ask (s)", Description = "Cotización más antigua que este valor = no clasificada. 0 desactiva el control.", GroupName = "2. Clasificación", Order = 1)]
		public double MaxQuoteAgeSeconds { get; set; }

		[Display(Name = "Clasificar en Market Replay", Description = "Usa el flujo Bid/Ask reproducido por la conexión Playback (rotulado RT_PLAYBACK).", GroupName = "2. Clasificación", Order = 2)]
		public bool ClassifyPlayback { get; set; }

		[Display(Name = "Panel", Description = "Compacto: 2 líneas (modo y estado de la captura). Completo: todo el diagnóstico. Oculto: sin panel (la captura sigue igual).", GroupName = "3. Panel", Order = 0)]
		public MnqPanelMode InfoPanel { get; set; }

		[Display(Name = "Posición del panel", GroupName = "3. Panel", Order = 1)]
		public TextPosition PanelPosition { get; set; }

		[Range(8, 24)]
		[Display(Name = "Tamaño de fuente", GroupName = "3. Panel", Order = 2)]
		public int PanelFontSize { get; set; }

		[Display(Name = "Dibujar niveles RTH de la sesión previa", Description = "POC/VAH/VAL del perfil RTH de la sesión anterior, solo si su estado es COMPLETO.", GroupName = "3. Panel", Order = 3)]
		public bool DrawPriorLevels { get; set; }
		#endregion
	}
}

#region NinjaScript generated code. Neither change nor remove.

namespace NinjaTrader.NinjaScript.Indicators
{
	public partial class Indicator : NinjaTrader.Gui.NinjaScript.IndicatorRenderBase
	{
		private MNQDataProbe[] cacheMNQDataProbe;
		public MNQDataProbe MNQDataProbe()
		{
			return MNQDataProbe(Input);
		}

		public MNQDataProbe MNQDataProbe(ISeries<double> input)
		{
			if (cacheMNQDataProbe != null)
				for (int idx = 0; idx < cacheMNQDataProbe.Length; idx++)
					if (cacheMNQDataProbe[idx] != null &&  cacheMNQDataProbe[idx].EqualsInput(input))
						return cacheMNQDataProbe[idx];
			return CacheIndicator<MNQDataProbe>(new MNQDataProbe(), input, ref cacheMNQDataProbe);
		}
	}
}

namespace NinjaTrader.NinjaScript.MarketAnalyzerColumns
{
	public partial class MarketAnalyzerColumn : MarketAnalyzerColumnBase
	{
		public Indicators.MNQDataProbe MNQDataProbe()
		{
			return indicator.MNQDataProbe(Input);
		}

		public Indicators.MNQDataProbe MNQDataProbe(ISeries<double> input )
		{
			return indicator.MNQDataProbe(input);
		}
	}
}

namespace NinjaTrader.NinjaScript.Strategies
{
	public partial class Strategy : NinjaTrader.Gui.NinjaScript.StrategyRenderBase
	{
		public Indicators.MNQDataProbe MNQDataProbe()
		{
			return indicator.MNQDataProbe(Input);
		}

		public Indicators.MNQDataProbe MNQDataProbe(ISeries<double> input )
		{
			return indicator.MNQDataProbe(input);
		}
	}
}

#endregion
