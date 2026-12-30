// MNQBigTrades - indicador observador de ejecuciones grandes (NinjaTrader 8).
// NO envía, cancela ni modifica órdenes y NO lee cuentas: solo marca en la gráfica dónde ocurrió una ejecución grande,
// a qué precio y de cuántos contratos fue. Para operativa manual.
//
// Qué marca (propiedad "Qué marcar"):
//   · Órdenes agrupadas (regla BIG-v0.2, predeterminado): ejecuciones SEGUIDAS del mismo lado, cada una a no más de una pausa de la
//     anterior, sumadas. En MNQ el 97 % de los eventos Last es de 1 contrato: una orden agresiva de 300 contratos llega partida en
//     cientos de eventos y mirando cada uno por separado no se ve. La burbuja dice cuántos contratos sumó, y además cuántas
//     ejecuciones fueron, cuántos precios barrió y de dónde a dónde (línea vertical; el trazo grueso es donde terminó).
//   · Ejecución individual (regla BIG-v0.1): UN evento Last informado por el proveedor con volumen >= umbral.
// Las dos reglas están en src/BigTradesCore.cs.
// Fuente única: una serie secundaria de 1 tick (cada evento Last es una barra, con su bid/ask asociado; sin Tick Replay ni
// licencias de Order Flow). El histórico y el vivo salen de la MISMA serie, y cada evento se identifica por su índice en ella:
// al recargar o al pasar de histórico a vivo ningún índice se procesa dos veces, y dos ejecuciones legítimas con la misma hora,
// precio y volumen (índices distintos) dan dos burbujas.
// En vivo, además, se observa el flujo de nivel 1 (OnMarketData Bid/Ask) solo como control de la cotización asociada.
// Cada marca queda en evidencia\bigtrades_grafica_<instrumento>_g<umbral>_p<pausa>.csv (agrupadas) o _u<umbral>.csv (individuales)
// con la hora exacta y los índices de su primer y último evento, para ubicarla en una captura.
// Ese registro lo escribe una sola instancia por instrumento y umbral (candado <registro>.lock): con el indicador en dos gráficas
// a la vez, la segunda dibuja igual pero no toca el archivo, y lo avisa en el panel.

#region Using declarations
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.ComponentModel.DataAnnotations;
using System.Diagnostics;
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
using MnqAmt.BigTrades;
#endregion

// This namespace holds indicators in this folder and is required. Do not change it.
namespace NinjaTrader.NinjaScript.Indicators
{
	public class MNQBigTrades : Indicator
	{
		// 04/12/2026 (solo dibujo; la versión no cambia porque va en <registro>_estado.txt de evidencia): en Compacto el número solo en las
		// N burbujas más grandes de la pantalla («Números en Compacto», 5 de fábrica; el de las demás, al pasar el mouse); sin nombre en el
		// renglón de indicadores salvo en Completo; pinceles y números medidos reutilizados; el mouse redibuja solo cerca de una burbuja.
		public const string BigVersion = "0.2.3";   // 0.2.3: Compacto sin texto de apoyo: sin panel salvo avisos, y la forma de la orden (▲12, ×93, ■) al pasar el mouse; todo eso sigue en Completo. 0.2.2: registra el libro de órdenes en vivo (profundidad), todavía sin dibujarlo: para medir cuántos niveles y qué tamaños entrega el proveedor. 0.2.1: las marcas formadas en vivo quedan además en <registro>_vivo.csv, que no se reescribe al recargar (para medir vivo contra histórico). 0.2.0: órdenes agrupadas (BIG-v0.2): la marca suma las ejecuciones seguidas del mismo lado y dice ejecuciones, precios barridos y rango. 0.1.1: un solo escritor del registro
		private const int MaxStoredMarks = 250000;          // tope de memoria: con más marcas hay que subir el umbral
		private const double MaxStreamAgeSeconds = 60;      // flujo de nivel 1 más viejo que esto no se usa como control
		private const double SeamWarnSeconds = 15;          // hueco histórico -> vivo (con mercado abierto) que se avisa en el panel
		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");
		private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

		// Nombre en el renglón de indicadores de la gráfica: vacío mientras corre en la gráfica con el panel en Compacto u Oculto (menos
		// texto); con el panel en Completo, la «Etiqueta» (Name). Fuera de la gráfica (ventana Indicadores, que trabaja con copias que no
		// pasan de SetDefaults/Configure) siempre con nombre, para identificarlo.
		public override string DisplayName
		{
			get
			{
				bool onChart = State == State.DataLoaded || State == State.Historical || State == State.Transition || State == State.Realtime;
				return onChart && InfoPanel != MnqPanelMode.Completo ? string.Empty : (string.IsNullOrEmpty(Name) ? "MNQBigTrades" : Name);
			}
		}

		// Hilo de datos
		private SessionClock clock;
		private TimeZoneInfo ntTz;
		private double tickSize;
		private BigTradeDetector detector;
		private bool playback, quoteReadFailed, halted;
		private int failures;
		private volatile bool mouseFailed;
		private string lastError, logError;

		// Libro de órdenes (profundidad de mercado, SOLO en vivo: NinjaTrader no la guarda como histórico). Por ahora no se dibuja:
		// se registra una foto por segundo en evidencia\bigtrades_libro_<instrumento>_<fecha>.csv para medir qué entrega el proveedor.
		private const int MaxBookLevels = 40;
		private const int BookLevelsWritten = 10;
		private readonly double[] bookBidPx = new double[MaxBookLevels], bookAskPx = new double[MaxBookLevels];
		private readonly long[] bookBidVol = new long[MaxBookLevels], bookAskVol = new long[MaxBookLevels];
		private int bookBidCount, bookAskCount, bookMaxBid, bookMaxAsk, bookRows;
		private long bookEvents, bookOdd, bookPeakVol, secPeakBidVol, secPeakAskVol;
		private double bookPeakPx, secPeakBidPx, secPeakAskPx;
		private bool bookPeakIsBid, bookFailed;
		private DateTime bookFirst = DateTime.MinValue, bookPeakTime = DateTime.MinValue, bookSecond = DateTime.MinValue;
		private readonly object bookSync = new object();
		private StreamWriter bookWriter;
		private string bookPath;
		private double sBid = double.NaN, sAsk = double.NaN;
		private long sBidStamp, sAskStamp;
		private bool hasBid, hasAsk;
		private double seamGapSeconds = double.NaN;
		private DateTime seamFromNy, seamToNy;
		private int statusCountdown;
		private DateTime lastStatusUtc = DateTime.MinValue;
		private string evidenceDir, logPath, statusPath, livePath, primaryLabel = "?";
		private bool logWritten;
		private readonly object logSync = new object();   // archivos del registro; si hacen falta los dos, primero marksSync y después este
		private readonly BigLogLock logLock = new BigLogLock();   // lo tiene la única instancia que escribe el registro
		private volatile bool logTakenByOther;

		// Marcas: las escribe el hilo de datos y las lee el de la gráfica, siempre dentro de marksSync.
		private readonly object marksSync = new object();
		private readonly List<BigTrade> marks = new List<BigTrade>();
		private bool marksCapped;

		// Hilo de la gráfica
		private SharpDX.DirectWrite.TextFormat numberFormat, smallFormat, panelFormat;
		private SharpDX.Color4 cAsk, cBid, cNeutral;
		private readonly List<BigTrade> visible = new List<BigTrade>();
		private readonly Dictionary<long, int> stacks = new Dictionary<long, int>();
		private string renderError;
		private ChartPanel mousePanel;
		private volatile int mouseX = -1, mouseY = -1;
		private volatile bool mouseInside;
		private int lastMouseRefresh, lastGrowRefresh;
		private bool grouped;
		// Reutilizado entre dibujos (antes se creaba todo en cada cuadro): pinceles por color (dependen del RenderTarget) y el número de
		// cada burbuja ya medido (por cantidad de contratos). Burbujas dibujadas en el último cuadro (x, y, radio + 3) y si se dibujó el
		// recuadro del mouse: el movimiento del puntero solo redibuja la gráfica si está sobre una burbuja o si hay que borrar el recuadro.
		private readonly Dictionary<SharpDX.Color4, SharpDX.Direct2D1.SolidColorBrush> dxBrushes = new Dictionary<SharpDX.Color4, SharpDX.Direct2D1.SolidColorBrush>();
		private SharpDX.Direct2D1.RenderTarget dxBrushesTarget;
		private readonly Dictionary<long, SharpDX.DirectWrite.TextLayout> numberLayouts = new Dictionary<long, SharpDX.DirectWrite.TextLayout>();
		private float[] hitX = new float[64], hitY = new float[64], hitR = new float[64];
		private int hitCount;
		private bool hoverDrawn;

		private static SolidColorBrush Frozen(byte r, byte g, byte b)
		{
			var x = new SolidColorBrush(System.Windows.Media.Color.FromRgb(r, g, b));
			x.Freeze();
			return x;
		}

		private static SharpDX.Color4 ToColor4(Brush brush, SharpDX.Color4 fallback)
		{
			try
			{
				var s = brush as SolidColorBrush;
				if (s == null) return fallback;
				if (!s.IsFrozen && s.CanFreeze) s.Freeze();
				System.Windows.Media.Color c = s.Color;
				return new SharpDX.Color4(c.R / 255f, c.G / 255f, c.B / 255f, c.A / 255f * (float)s.Opacity);
			}
			catch (Exception)
			{
				return fallback;
			}
		}

		protected override void OnStateChange()
		{
			if (State == State.SetDefaults)
			{
				Description = "Órdenes grandes, sin enviar órdenes: una burbuja por cada orden agresiva (ejecuciones seguidas del mismo lado, sumadas) que alcanza el umbral, con los contratos, el lado (ask, bid o indeterminado), cuántos precios barrió y de dónde a dónde. También puede marcar cada ejecución individual.";
				Name = "MNQBigTrades";
				Calculate = Calculate.OnEachTick;      // en vivo cada evento Last llega en el momento (la serie de 1 tick no espera al siguiente)
				IsOverlay = true;
				IsAutoScale = false;
				DisplayInDataBox = false;
				DrawOnPricePanel = true;
				PaintPriceMarkers = false;
				IsSuspendedWhileInactive = false;

				Mode = BigMarkMode.OrdenesAgrupadas;
				MinGroupContracts = 200;
				PauseMs = 50;
				MinContracts = 20;
				ShowTag = true;
				ShowRange = true;
				ShowHistory = true;
				RthOnly = false;
				MinRadius = 9;
				MaxRadius = 26;
				FillOpacity = 30;
				ShowContracts = true;
				CompactNumbers = 5;
				NumberFontSize = 9;
				MaxVisible = 600;
				BehindBars = false;
				AskBrush = Frozen(0, 176, 255);        // azul cian: ejecución al ask o por encima
				BidBrush = Frozen(255, 64, 129);       // rosa rojizo: ejecución al bid o por debajo
				NeutralBrush = Frozen(245, 245, 245);  // blanco: lado indeterminado
				HoverDetail = true;
				ShowIds = false;
				WriteLog = true;
				RecordBook = true;
				InfoPanel = MnqPanelMode.Compacto;
				PanelPosition = TextPosition.TopLeft;
				PanelFontSize = 11;
			}
			else if (State == State.Configure)
			{
				AddDataSeries(BarsPeriodType.Tick, 1);
			}
			else if (State == State.DataLoaded)
			{
				try
				{
					ntTz = Core.Globals.GeneralOptions.TimeZoneInfo;
					tickSize = Instrument.MasterInstrument.TickSize;
					playback = Connection.PlaybackConnection != null;
					cAsk = ToColor4(AskBrush, new SharpDX.Color4(0f, 0.69f, 1f, 1f));
					cBid = ToColor4(BidBrush, new SharpDX.Color4(1f, 0.25f, 0.51f, 1f));
					cNeutral = ToColor4(NeutralBrush, new SharpDX.Color4(0.96f, 0.96f, 0.96f, 1f));
					var newClock = new SessionClock(SessionClock.FindNewYork());
					string defaultDir = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", "captures");
					string configPath = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", CaptureFolder.ConfigFileName);
					string origin;
					evidenceDir = CaptureFolder.Resolve(File.Exists(configPath) ? File.ReadAllText(configPath) : null, defaultDir, Directory.Exists, out origin);
					grouped = Mode == BigMarkMode.OrdenesAgrupadas;
					int threshold = grouped ? MinGroupContracts : MinContracts;
					if (WriteLog)
					{
						Directory.CreateDirectory(evidenceDir);
						string baseName = Path.Combine(evidenceDir, "bigtrades_grafica_" + InstrumentFileName()
							+ (grouped ? "_g" + threshold.ToString(Inv) + "_p" + PauseMs.ToString(Inv) : "_u" + threshold.ToString(Inv)));
						logPath = baseName + ".csv";
						statusPath = baseName + "_estado.txt";
						livePath = baseName + "_vivo.csv";
					}
					primaryLabel = BarsArray[0].BarsPeriod.ToString();
					clock = newClock;
					detector = new BigTradeDetector(threshold, tickSize, newClock, ntTz, grouped ? PauseMs : -1);   // lo último: OnBarUpdate solo actúa con todo listo
				}
				catch (Exception ex)
				{
					lastError = "inicio: " + ex.Message;
				}
			}
			else if (State == State.Historical)
			{
				if (BehindBars)
					SetZOrder(-1);
			}
			else if (State == State.Transition)
			{
				// Terminó el histórico: registro completo de las marcas de esta carga.
				WriteLogFile();
			}
			else if (State == State.Realtime)
			{
				playback = Connection.PlaybackConnection != null;
				if (!logWritten) WriteLogFile();
			}
			else if (State == State.Terminated)
			{
				DetachMouse();
				if (detector != null && logLock.Held) WriteStatusFile();
				ReleaseLog();
				CloseBook();
				DisposeDxBrushes();
				DisposeNumberLayouts();
				if (numberFormat != null) { numberFormat.Dispose(); numberFormat = null; }
				if (smallFormat != null) { smallFormat.Dispose(); smallFormat = null; }
				if (panelFormat != null) { panelFormat.Dispose(); panelFormat = null; }
			}
		}

		#region Datos (hilo de datos)
		protected override void OnBarUpdate()
		{
			if (detector == null || BarsInProgress != 1 || halted)
				return;
			try
			{
				OnTicks();
				failures = 0;
			}
			catch (Exception ex)
			{
				// Un error repetido en cada evento frenaría la gráfica: después de 50 seguidos el indicador deja de procesar y lo avisa.
				lastError = ex.Message;
				if (++failures >= 50)
				{
					halted = true;
					lastError = "detenido tras 50 errores seguidos: " + ex.Message;
				}
			}
		}

		/// <summary>
		/// Procesa los eventos de la serie de 1 tick desde el último índice procesado hasta el actual (normalmente uno solo).
		/// Recorrer por índice garantiza que ningún evento de la serie quede sin mirar ni se mire dos veces.
		/// </summary>
		private void OnTicks()
		{
			NinjaTrader.Data.Bars tb = BarsArray[1];
			int cur = CurrentBars[1];
			if (cur < 0)
				return;
			State st = State;
			bool rt = st == State.Realtime;
			BigTrade fresh = null;
			bool growing = false;
			lock (marksSync)
			{
				if (!rt && !ShowHistory)
				{
					detector.SkipTo(cur);
					return;
				}
				for (long i = detector.LastIndex + 1; i <= cur; i++)
				{
					int k = (int)i;
					// Si la serie no entregara bid/ask, las marcas siguen saliendo (neutras) y el error queda a la vista una sola vez.
					double bid = double.NaN, ask = double.NaN;
					if (!quoteReadFailed)
					{
						try
						{
							bid = tb.GetBid(k);
							ask = tb.GetAsk(k);
						}
						catch (Exception ex)
						{
							quoteReadFailed = true;
							lastError = "bid/ask de la serie de ticks: " + ex.Message;
						}
					}
					var t = new BigTick
					{
						SeriesIndex = i, NtTime = tb.GetTime(k), Price = tb.GetClose(k), Volume = tb.GetVolume(k), Bid = bid, Ask = ask,
						Source = !rt ? (st == State.Transition ? "TRANSITION" : "HIST_TICKBAR") : (i < cur ? "TRANSITION" : (playback ? "RT_PLAYBACK" : "RT_LIVE"))
					};
					if (rt && i == cur && hasBid && hasAsk)
					{
						double age = (Stopwatch.GetTimestamp() - Math.Min(sBidStamp, sAskStamp)) / (double)Stopwatch.Frequency;
						if (age >= 0 && age <= MaxStreamAgeSeconds)
						{
							t.HasStream = true;
							t.StreamBid = sBid;
							t.StreamAsk = sAsk;
						}
					}
					bool firstRt = rt && detector.FirstRtTime == DateTime.MinValue;
					BigTrade m = detector.Add(t);
					BigTrade done = detector.TakeClosed();     // la que ya no cambia: una individual, en el acto; una agrupada, cuando llega el evento que la corta
					if (firstRt && detector.FirstRtTime != DateTime.MinValue)
						MeasureSeam();
					if (m != null)
					{
						if (marks.Count < MaxStoredMarks) marks.Add(m);
						else marksCapped = true;
						if (rt) fresh = m;
					}
					// Al registro va cuando se cierra. Durante el histórico no se escribe de a una: al terminar se vuelca todo junto.
					if (done != null && (rt || logWritten))
						AppendLog(done, rt && done.Source == "RT_LIVE");
				}
				growing = rt && detector.OpenMark != null;
			}
			if (fresh != null)
				ForceRefresh();
			else if (growing)
			{
				// Una marca abierta sigue sumando: se redibuja, como mucho 10 veces por segundo.
				int now = Environment.TickCount;
				if (unchecked(now - lastGrowRefresh) > 100)
				{
					lastGrowRefresh = now;
					ForceRefresh();
				}
			}
			if (rt && --statusCountdown <= 0)
			{
				statusCountdown = 256;
				if ((DateTime.UtcNow - lastStatusUtc).TotalSeconds >= 60)
				{
					lastStatusUtc = DateTime.UtcNow;
					if (logWritten && logLock.Held) WriteStatusFile();
					else WriteLogFile();          // todavía sin registro propio: intenta tomarlo (la otra gráfica pudo haberlo soltado)
				}
			}
		}

		/// <summary>Hueco entre el último tick histórico y el primero en vivo, contando solo tiempo de mercado abierto.</summary>
		private void MeasureSeam()
		{
			if (detector.LastHistTime == DateTime.MinValue)
				return;
			bool a, i;
			DateTime fromUtc = TimeConv.ToUtc(detector.LastHistTime, ntTz, out a, out i), toUtc = TimeConv.ToUtc(detector.FirstRtTime, ntTz, out a, out i);
			seamGapSeconds = BigCoverage.OpenSecondsBetween(clock, fromUtc, toUtc);
			seamFromNy = clock.ToNy(fromUtc);
			seamToNy = clock.ToNy(toUtc);
		}

		// Flujo de nivel 1 en vivo: solo se guarda la última cotización, como control de la asociada al evento.
		protected override void OnMarketData(MarketDataEventArgs e)
		{
			if (detector == null || State != State.Realtime)
				return;
			if (e.MarketDataType != MarketDataType.Bid && e.MarketDataType != MarketDataType.Ask)
				return;
			bool valid = PriceGrid.IsValidPrice(e.Price, tickSize);
			long stamp = Stopwatch.GetTimestamp();
			lock (marksSync)
			{
				if (e.MarketDataType == MarketDataType.Bid) { hasBid = valid; sBid = valid ? e.Price : double.NaN; sBidStamp = stamp; }
				else { hasAsk = valid; sAsk = valid ? e.Price : double.NaN; sAskStamp = stamp; }
			}
		}

		// Libro de órdenes en vivo. Solo observa: arma la escalera de cada lado con los eventos y guarda una foto por segundo.
		protected override void OnMarketDepth(MarketDepthEventArgs e)
		{
			if (detector == null || !RecordBook || bookFailed || e == null)
				return;
			try
			{
				OnDepth(e);
			}
			catch (Exception ex)
			{
				bookFailed = true;           // el libro es un agregado: si falla, las burbujas siguen
				lastError = "libro: " + ex.Message;
			}
		}

		private void OnDepth(MarketDepthEventArgs e)
		{
			bool bid = e.MarketDataType == MarketDataType.Bid;
			if (!bid && e.MarketDataType != MarketDataType.Ask)
				return;
			lock (bookSync)
			{
				bookEvents++;
				if (bookFirst == DateTime.MinValue) bookFirst = e.Time;
				// Una foto por segundo: al llegar el primer evento de un segundo nuevo se escribe cómo quedó el anterior.
				DateTime sec = new DateTime(e.Time.Ticks - e.Time.Ticks % TimeSpan.TicksPerSecond);
				if (sec != bookSecond)
				{
					if (bookSecond != DateTime.MinValue) WriteBookRow(bookSecond);
					bookSecond = sec;
					secPeakBidVol = secPeakAskVol = 0;
					secPeakBidPx = secPeakAskPx = 0;
				}
				if (e.IsReset)
				{
					bookBidCount = bookAskCount = 0;
					return;
				}
				double[] px = bid ? bookBidPx : bookAskPx;
				long[] vol = bid ? bookBidVol : bookAskVol;
				int count = bid ? bookBidCount : bookAskCount, pos = e.Position;
				if (pos < 0 || pos >= MaxBookLevels)
				{
					bookOdd++;
					return;
				}
				if (e.Operation == Operation.Remove)
				{
					if (pos >= count) { bookOdd++; return; }
					for (int i = pos; i < count - 1; i++) { px[i] = px[i + 1]; vol[i] = vol[i + 1]; }
					count--;
				}
				else
				{
					if (e.Operation == Operation.Add)
					{
						if (pos > count) { bookOdd++; pos = count; }
						int last = Math.Min(count, MaxBookLevels - 1);
						for (int i = last; i > pos; i--) { px[i] = px[i - 1]; vol[i] = vol[i - 1]; }
						if (count < MaxBookLevels) count++;
					}
					else if (pos >= count)
					{
						bookOdd++;           // actualización de un nivel que no existía: se toma como alta al final
						pos = count;
						if (count < MaxBookLevels) count++;
					}
					px[pos] = e.Price;
					vol[pos] = e.Volume;
					if (bid) { if (e.Volume > secPeakBidVol) { secPeakBidVol = e.Volume; secPeakBidPx = e.Price; } }
					else if (e.Volume > secPeakAskVol) { secPeakAskVol = e.Volume; secPeakAskPx = e.Price; }
					if (e.Volume > bookPeakVol) { bookPeakVol = e.Volume; bookPeakPx = e.Price; bookPeakIsBid = bid; bookPeakTime = e.Time; }
				}
				if (bid) { bookBidCount = count; if (count > bookMaxBid) bookMaxBid = count; }
				else { bookAskCount = count; if (count > bookMaxAsk) bookMaxAsk = count; }
			}
		}

		/// <summary>Foto del libro al terminar un segundo. Se llama con bookSync tomado. Escribe solo la instancia dueña del registro.</summary>
		private void WriteBookRow(DateTime second)
		{
			if (logPath == null || !logLock.Held)
				return;
			if (bookWriter == null)
			{
				bookPath = Path.Combine(evidenceDir, "bigtrades_libro_" + InstrumentFileName() + "_" + second.ToString("yyyyMMdd", Inv) + ".csv");
				bool fresh = !File.Exists(bookPath) || new FileInfo(bookPath).Length == 0;
				bookWriter = new StreamWriter(new FileStream(bookPath, FileMode.Append, FileAccess.Write, FileShare.Read), new UTF8Encoding(false));
				if (fresh)
					bookWriter.Write("nt_time,utc,niveles_bid,niveles_ask,pico_bid_precio,pico_bid_contratos,pico_ask_precio,pico_ask_contratos,bids,asks\r\n");
			}
			bool a, i;
			var sb = new StringBuilder(320);
			sb.Append(TimeConv.Iso(second)).Append(',').Append(TimeConv.IsoUtc(TimeConv.ToUtc(second, ntTz, out a, out i))).Append(',');
			sb.Append(bookBidCount.ToString(Inv)).Append(',').Append(bookAskCount.ToString(Inv)).Append(',');
			sb.Append(secPeakBidVol > 0 ? secPeakBidPx.ToString("0.########", Inv) : "").Append(',').Append(secPeakBidVol.ToString(Inv)).Append(',');
			sb.Append(secPeakAskVol > 0 ? secPeakAskPx.ToString("0.########", Inv) : "").Append(',').Append(secPeakAskVol.ToString(Inv)).Append(',');
			// Los niveles van del mejor precio hacia afuera: precio:contratos|precio:contratos|...
			for (int k = 0; k < bookBidCount && k < BookLevelsWritten; k++)
				sb.Append(k > 0 ? "|" : "").Append(bookBidPx[k].ToString("0.########", Inv)).Append(':').Append(bookBidVol[k].ToString(Inv));
			sb.Append(',');
			for (int k = 0; k < bookAskCount && k < BookLevelsWritten; k++)
				sb.Append(k > 0 ? "|" : "").Append(bookAskPx[k].ToString("0.########", Inv)).Append(':').Append(bookAskVol[k].ToString(Inv));
			bookWriter.Write(sb.Append("\r\n").ToString());
			if (++bookRows % 10 == 0)
				bookWriter.Flush();
		}

		private void CloseBook()
		{
			lock (bookSync)
			{
				StreamWriter w = bookWriter;
				bookWriter = null;
				if (w == null)
					return;
				try { w.Dispose(); }
				catch (Exception) { }
			}
		}

		protected override void OnConnectionStatusUpdate(ConnectionStatusEventArgs e)
		{
			if (detector == null || e == null)
				return;
			if (e.PriceStatus != ConnectionStatus.Connected)
				lock (marksSync)
				{
					hasBid = false;
					hasAsk = false;
					sBid = double.NaN;
					sAsk = double.NaN;
				}
		}
		#endregion

		#region Registro
		private string InstrumentFileName()
		{
			string inst = Instrument.FullName.Replace(' ', '_').Replace('#', 'X');
			foreach (char c in Path.GetInvalidFileNameChars())
				inst = inst.Replace(c, '_');
			return inst;
		}

		/// <summary>
		/// El registro lo escribe UNA sola instancia por instrumento y umbral: la que tiene el candado (<registro>.lock, abierto en
		/// exclusiva mientras el indicador vive; se borra solo al soltarlo). Con el indicador en dos gráficas a la vez, la segunda no
		/// escribe y lo avisa en el panel; cuando la primera se quita, la otra toma el candado en su próximo intento (a lo sumo 60 s
		/// después, o con su próxima marca) y reescribe el registro completo con sus marcas. Se llama con logSync tomado.
		/// </summary>
		private bool OwnsLog()
		{
			if (logPath == null)
				return false;
			if (logLock.Held)
				return true;
			if (!logLock.TryAcquire(logPath + ".lock"))
			{
				logTakenByOther = true;
				return false;
			}
			logTakenByOther = false;
			logWritten = false;              // recién tomado: lo primero es reescribir el registro completo con las marcas de esta instancia
			return true;
		}

		private void ReleaseLog()
		{
			lock (logSync)
				logLock.Dispose();
		}

		private string LogText()
		{
			var sb = new StringBuilder();
			sb.Append(BigTradeCsv.Header).Append("\r\n");
			lock (marksSync)
				foreach (BigTrade m in marks)
					if (!m.Open)                 // una agrupada que sigue sumando se escribe cuando se cierra
						sb.Append(BigTradeCsv.Format(m)).Append("\r\n");
			return sb.ToString();
		}

		/// <summary>Reemplaza el registro completo. Se llama con logSync tomado y siendo el dueño del registro.</summary>
		private void ReplaceLog(string text)
		{
			string tmp = logPath + ".tmp";
			File.WriteAllText(tmp, text, new UTF8Encoding(false));
			if (File.Exists(logPath)) File.Replace(tmp, logPath, null);
			else File.Move(tmp, logPath);
			logWritten = true;
			logError = null;
		}

		/// <summary>Reescribe el registro con todas las marcas de esta carga (al terminar el histórico). Después se agrega una línea por marca en vivo.</summary>
		private void WriteLogFile()
		{
			if (logPath == null || detector == null)
				return;
			string text = LogText();
			bool owner;
			lock (logSync)
			{
				owner = OwnsLog();
				if (owner)
				{
					try { ReplaceLog(text); }
					catch (Exception ex) { logError = "registro: " + ex.Message; }
				}
			}
			if (owner)
				WriteStatusFile();
		}

		/// <summary>
		/// Una marca que acaba de cerrarse. Se llama con marksSync tomado: la marca ya está en la lista.
		/// live: la marca se formó con eventos en vivo. Esas van, además, a un archivo aparte (<registro>_vivo.csv) que NO se reescribe
		/// al recargar: al recargar, el registro principal se arma de nuevo con los sellos de hora del histórico, y el de vivo es lo
		/// único que conserva cómo se vio la marca en el momento. mnq.ps1 bigtrades compara los dos.
		/// </summary>
		private void AppendLog(BigTrade m, bool live)
		{
			if (logPath == null)
				return;
			lock (logSync)
			{
				if (!OwnsLog())
					return;
				try
				{
					if (!logWritten) ReplaceLog(LogText());       // registro recién tomado: completo (ya incluye esta marca)
					else File.AppendAllText(logPath, BigTradeCsv.Format(m) + "\r\n", new UTF8Encoding(false));
				}
				catch (Exception ex)
				{
					logError = "registro: " + ex.Message;
				}
				if (!live || livePath == null)
					return;
				try
				{
					bool fresh = !File.Exists(livePath) || new FileInfo(livePath).Length == 0;
					File.AppendAllText(livePath, (fresh ? BigTradeCsv.Header + "\r\n" : string.Empty) + BigTradeCsv.Format(m) + "\r\n", new UTF8Encoding(false));
				}
				catch (Exception ex)
				{
					logError = "registro en vivo: " + ex.Message;
				}
			}
		}

		/// <summary>Cobertura de esta carga (qué tramo de ticks se miró): la usa mnq.ps1 bigtrades para contrastar con una captura.</summary>
		private void WriteStatusFile()
		{
			if (statusPath == null || detector == null)
				return;
			try
			{
				lastStatusUtc = DateTime.UtcNow;
				var sb = new StringBuilder();
				lock (marksSync)
				{
					BigTradeDetector d = detector;
					Func<DateTime, string> utc = t =>
					{
						if (t == DateTime.MinValue) return "";
						bool a, i;
						return TimeConv.IsoUtc(TimeConv.ToUtc(t, ntTz, out a, out i));
					};
					sb.Append("version=" + BigVersion + "\r\nregla=" + d.Rule + "\r\nmodo=" + (d.Grouped ? "ORDENES_AGRUPADAS" : "EJECUCION_INDIVIDUAL") + "\r\npausa_ms=" + d.PauseMs.ToString(Inv)
						+ "\r\ninstrumento=" + Instrument.FullName + "\r\numbral=" + d.Threshold.ToString(Inv));
					sb.Append("\r\nserie_principal=" + primaryLabel + "\r\nhistorico=" + (ShowHistory ? "1" : "0") + "\r\nnt_tz=" + ntTz.Id);
					sb.Append("\r\nprimer_tick_utc=" + utc(d.FirstTime) + "\r\nultimo_tick_utc=" + utc(d.LastTime) + "\r\nultimo_historico_utc=" + utc(d.LastHistTime) + "\r\nprimer_vivo_utc=" + utc(d.FirstRtTime));
					sb.Append("\r\neventos=" + d.Events.ToString(Inv) + "\r\neventos_historicos=" + d.HistEvents.ToString(Inv) + "\r\neventos_vivo=" + d.RtEvents.ToString(Inv)
						+ "\r\neventos_invalidos=" + d.InvalidEvents.ToString(Inv) + "\r\nhistorico_salteado=" + d.SkippedHistory.ToString(Inv));
					sb.Append("\r\nmarcas=" + d.Marks.ToString(Inv) + "\r\nmarcas_abiertas=" + (d.OpenMark != null ? "1" : "0") + "\r\nmarcas_en_memoria=" + marks.Count.ToString(Inv) + "\r\nindices_repetidos=" + d.Repeated.ToString(Inv) + "\r\nsaltos_de_indice=" + d.IndexGaps.ToString(Inv));
					sb.Append("\r\nvivo_cotejados=" + d.RtChecked.ToString(Inv) + "\r\nvivo_iguales=" + d.RtAgree.ToString(Inv) + "\r\nvivo_lado_por_flujo=" + d.RtFallbackToStream.ToString(Inv)
						+ "\r\nmarcas_bidask_sintetico=" + d.SyntheticMarks.ToString(Inv) + "\r\nmarcas_discrepan_con_flujo=" + d.DiscrepancyMarks.ToString(Inv));
					sb.Append("\r\nfirma_sustitucion=" + d.Synthetic.Pattern.ToString(Inv) + "/" + d.Synthetic.Observed.ToString(Inv));
					sb.Append("\r\nhueco_historico_vivo_s=" + (double.IsNaN(seamGapSeconds) ? "" : seamGapSeconds.ToString("0.###", Inv)));
					lock (bookSync)
					{
						sb.Append("\r\nlibro_eventos=" + bookEvents.ToString(Inv) + "\r\nlibro_primero_utc=" + utc(bookFirst) + "\r\nlibro_niveles_max_bid=" + bookMaxBid.ToString(Inv)
							+ "\r\nlibro_niveles_max_ask=" + bookMaxAsk.ToString(Inv) + "\r\nlibro_fotos=" + bookRows.ToString(Inv) + "\r\nlibro_eventos_raros=" + bookOdd.ToString(Inv)
							+ "\r\nlibro_mayor_orden=" + (bookPeakVol == 0 ? "" : bookPeakVol.ToString(Inv) + " " + (bookPeakIsBid ? "BID" : "ASK") + " " + bookPeakPx.ToString("0.########", Inv) + " " + utc(bookPeakTime))
							+ "\r\nlibro_archivo=" + (bookPath != null ? Path.GetFileName(bookPath) : ""));
					}
					sb.Append("\r\nescrito_utc=" + TimeConv.IsoUtc(lastStatusUtc) + "\r\nerror=" + (lastError ?? "") + "\r\n");
				}
				lock (logSync)
				{
					if (!logLock.Held)
						return;                  // solo escribe el dueño del registro
					File.WriteAllText(statusPath, sb.ToString(), new UTF8Encoding(false));
				}
			}
			catch (Exception ex)
			{
				logError = "estado: " + ex.Message;
			}
		}
		#endregion

		#region Ratón (hilo de la gráfica)
		private void AttachMouse(ChartPanel cp)
		{
			if (mousePanel != null || cp == null)
				return;
			cp.MouseMove += OnPanelMouseMove;
			cp.MouseLeave += OnPanelMouseLeave;
			mousePanel = cp;
		}

		private void DetachMouse()
		{
			ChartPanel cp = mousePanel;
			if (cp == null)
				return;
			mousePanel = null;
			try
			{
				cp.Dispatcher.InvokeAsync(() =>
				{
					cp.MouseMove -= OnPanelMouseMove;
					cp.MouseLeave -= OnPanelMouseLeave;
				});
			}
			catch (Exception) { }
		}

		private void OnPanelMouseMove(object sender, System.Windows.Input.MouseEventArgs e)
		{
			try
			{
				ChartPanel cp = mousePanel;
				ChartControl cc = ChartControl;
				if (cp == null || cc == null)
					return;
				System.Windows.Point p = e.GetPosition(cp);
				// De unidades de WPF a píxeles del dibujo, en coordenadas de la gráfica (el panel empieza en ChartPanel.X, ChartPanel.Y).
				int x = cp.X + ChartingExtensions.ConvertToHorizontalPixels(p.X, cc.PresentationSource);
				int y = cp.Y + ChartingExtensions.ConvertToVerticalPixels(p.Y, cc.PresentationSource);
				mouseX = x;
				mouseY = y;
				mouseInside = true;
				// Antes se redibujaba la gráfica entera (todos los indicadores) hasta 25 veces por segundo con solo mover el puntero por
				// cualquier parte. Ahora solo si está sobre una burbuja del último cuadro o si hay un recuadro que mover o borrar.
				if (!hoverDrawn && !OverBubble(x, y))
					return;
				int now = Environment.TickCount;
				if (unchecked(now - lastMouseRefresh) > 40)
				{
					lastMouseRefresh = now;
					ForceRefresh();
				}
			}
			catch (Exception) { }
		}

		private void OnPanelMouseLeave(object sender, System.Windows.Input.MouseEventArgs e)
		{
			mouseInside = false;
			try
			{
				if (hoverDrawn)
					ForceRefresh();   // solo para borrar el recuadro
			}
			catch (Exception) { }
		}

		/// <summary>¿El puntero está sobre alguna burbuja dibujada en el último cuadro? (misma tolerancia que el recuadro: radio + 3 px)</summary>
		private bool OverBubble(int x, int y)
		{
			float[] xs = hitX, ys = hitY, rs = hitR;
			int n = Math.Min(hitCount, Math.Min(xs.Length, Math.Min(ys.Length, rs.Length)));
			for (int i = 0; i < n; i++)
			{
				float dx = xs[i] - x, dy = ys[i] - y;
				if (dx * dx + dy * dy <= rs[i] * rs[i])
					return true;
			}
			return false;
		}
		#endregion

		#region Dibujo (hilo de la gráfica)
		protected override void OnRender(ChartControl chartControl, ChartScale chartScale)
		{
			base.OnRender(chartControl, chartScale);
			// IsInHitTest: NinjaTrader redibuja para saber si el clic cayó sobre el indicador; las burbujas no se seleccionan con el clic.
			if (IsInHitTest || detector == null || ChartBars == null || ChartPanel == null || RenderTarget == null)
				return;
			try
			{
				if (HoverDetail && mousePanel == null && !mouseFailed)
				{
					// El detalle con el puntero es un agregado: si no se puede enganchar, las burbujas se dibujan igual.
					try { AttachMouse(ChartPanel); }
					catch (Exception ex) { mouseFailed = true; lastError = "puntero: " + ex.Message; }
				}
				RenderBubbles(chartControl, chartScale);
				renderError = null;
			}
			catch (Exception ex)
			{
				renderError = ex.Message;
			}
		}

		/// <summary>Vela que contiene un evento: la primera cuya hora de cierre es posterior a la del evento (regla de las velas de tiempo de NinjaTrader).</summary>
		private static int BarOf(NinjaTrader.Data.Bars bars, DateTime t)
		{
			int lo = 0, hi = bars.Count - 1;
			if (bars.GetTime(hi) <= t)
				return hi;
			while (lo < hi)
			{
				int mid = (lo + hi) / 2;
				if (bars.GetTime(mid) > t) hi = mid;
				else lo = mid + 1;
			}
			return lo;
		}

		private static int ByVolumeDesc(BigTrade a, BigTrade b)
		{
			return a.Volume != b.Volume ? b.Volume.CompareTo(a.Volume) : a.SeriesIndex.CompareTo(b.SeriesIndex);
		}

		private void RenderBubbles(ChartControl cc, ChartScale scale)
		{
			NinjaTrader.Data.Bars bars = ChartBars.Bars;
			int from = ChartBars.FromIndex, to = ChartBars.ToIndex;
			if (bars == null || bars.Count == 0 || to < 0 || from > to || to >= bars.Count)
				return;
			float left = ChartPanel.X, top = ChartPanel.Y, width = ChartPanel.W, height = ChartPanel.H;
			float right = left + width, bottom = top + height;
			if (width < 50 || height < 50)
				return;
			if (from < 0) from = 0;
			DateTime tFrom = from > 0 ? bars.GetTime(from - 1) : DateTime.MinValue;       // los eventos de la vela 'from' son posteriores al cierre de la anterior
			DateTime tTo = to >= bars.Count - 1 ? DateTime.MaxValue : bars.GetTime(to);
			float minR = MinRadius, maxR = Math.Max(MinRadius, MaxRadius);
			double pad = (scale.MaxValue - scale.MinValue) / height * maxR;
			double pLow = scale.MinValue - pad, pHigh = scale.MaxValue + pad;
			long threshold = detector.Threshold;

			// Día mostrado en el panel = fecha operativa de la última vela visible (como MNQMapa).
			bool amb, inv;
			DateTime td = clock.Describe(TimeConv.ToUtc(bars.GetTime(to).AddSeconds(-1), ntTz, out amb, out inv)).TradeDate;
			int inRange = 0;
			string panelText;
			visible.Clear();
			lock (marksSync)
			{
				for (int i = 0; i < marks.Count; i++)
				{
					BigTrade m = marks[i];
					if (m.NtTime < tFrom || m.NtTime >= tTo || m.HighPrice < pLow || m.LowPrice > pHigh)
						continue;
					if (RthOnly && m.Bucket == BigTradeDetector.BucketEth)
						continue;
					visible.Add(m);
				}
				inRange = visible.Count;
				visible.Sort(ByVolumeDesc);
				if (visible.Count > MaxVisible)
					visible.RemoveRange(MaxVisible, visible.Count - MaxVisible);
				panelText = InfoPanel == MnqPanelMode.Oculto ? null : PanelText(td, bars, from, to, inRange);
			}

			if (numberFormat == null)
			{
				// SimpleFont mide en puntos; DirectWrite en 1/96 de pulgada: x 96/72 para que se vea del mismo tamaño que los otros paneles.
				numberFormat = new SharpDX.DirectWrite.TextFormat(Core.Globals.DirectWriteFactory, "Arial", SharpDX.DirectWrite.FontWeight.Bold,
					SharpDX.DirectWrite.FontStyle.Normal, NumberFontSize * 96f / 72f);
				smallFormat = new SharpDX.DirectWrite.TextFormat(Core.Globals.DirectWriteFactory, "Consolas", PanelFontSize * 96f / 72f * 0.85f);
				panelFormat = new SharpDX.DirectWrite.TextFormat(Core.Globals.DirectWriteFactory, "Consolas", PanelFontSize * 96f / 72f);
			}

			// Pinceles reutilizados (los colores de esta instancia son fijos): antes se creaban y se soltaban ~10 en cada cuadro.
			Func<SharpDX.Color4, float, SharpDX.Direct2D1.SolidColorBrush> mk = (c, a) => DxBrush(new SharpDX.Color4(c.Red, c.Green, c.Blue, c.Alpha * a));
			SharpDX.Direct2D1.AntialiasMode oldMode = RenderTarget.AntialiasMode;
			try
			{
				RenderTarget.AntialiasMode = SharpDX.Direct2D1.AntialiasMode.PerPrimitive;
				float fill = FillOpacity / 100f;
				var white = new SharpDX.Color4(1f, 1f, 1f, 1f);
				var black = new SharpDX.Color4(0f, 0f, 0f, 1f);
				SharpDX.Direct2D1.SolidColorBrush fAsk = mk(cAsk, fill), fBid = mk(cBid, fill), fNeutral = mk(cNeutral, fill);
				SharpDX.Direct2D1.SolidColorBrush rAsk = mk(cAsk, 0.95f), rBid = mk(cBid, 0.95f), rNeutral = mk(cNeutral, 0.95f);
				SharpDX.Direct2D1.SolidColorBrush textFg = mk(white, 1f), textShadow = mk(black, 0.85f), dark = mk(black, 0.78f);

				stacks.Clear();
				float step = Math.Max(14f, minR * 1.6f);
				BigTrade hover = null;
				float hoverX = 0, hoverY = 0, hoverR = 0, hoverDist = float.MaxValue;
				bool useMouse = HoverDetail && mouseInside;
				int mx = mouseX, my = mouseY;
				int lastBar = bars.Count - 1;
				// Compacto: el número solo en las N más grandes de la pantalla (la lista va de mayor a menor); el resto, en el recuadro del mouse.
				int numberQuota = InfoPanel == MnqPanelMode.Completo || CompactNumbers <= 0 ? int.MaxValue : CompactNumbers;
				if (hitX.Length < visible.Count) { int cap = visible.Count * 2; hitX = new float[cap]; hitY = new float[cap]; hitR = new float[cap]; }
				int hits = 0;
				// Las más grandes primero: las chicas quedan encima y no se pierden.
				for (int i = 0; i < visible.Count; i++)
				{
					BigTrade m = visible[i];
					int idx = m.BarIndexCache;
					if (idx < 0 || idx > lastBar)
					{
						idx = BarOf(bars, m.NtTime);
						if (idx < lastBar) m.BarIndexCache = idx;      // una vela cerrada ya no cambia de lugar
					}
					if (idx < from || idx > to)
						continue;
					float x = cc.GetXByBarIndex(ChartBars, idx);
					float y = scale.GetYByValue(m.Price);
					// Varias marcas en la misma vela y el mismo precio (p. ej. dos ejecuciones idénticas): una al lado de la otra.
					long key = ((long)idx << 32) ^ (m.PriceTicks & 0xFFFFFFFFL);
					int j;
					stacks.TryGetValue(key, out j);
					stacks[key] = j + 1;
					x += BigBubble.StackOffset(j) * step;
					float r = BigBubble.Radius(m.Volume, threshold, minR, maxR);
					bool ranged = ShowRange && m.HighTicks > m.LowTicks;
					float yHigh = ranged ? scale.GetYByValue(m.HighPrice) : y, yLow = ranged ? scale.GetYByValue(m.LowPrice) : y;
					if (Math.Max(y + r, yLow) < top || Math.Min(y - r, yHigh) > bottom || x + r < left || x - r > right)
						continue;
					SharpDX.Direct2D1.SolidColorBrush ring = m.Side == BigSide.Ask ? rAsk : m.Side == BigSide.Bid ? rBid : rNeutral;
					if (ranged)
					{
						// Rango de precios de la orden: línea del mínimo al máximo; trazo fino donde empezó, grueso donde terminó.
						RenderTarget.DrawLine(new SharpDX.Vector2(x, yHigh), new SharpDX.Vector2(x, yLow), ring, 2f);
						float yFirst = scale.GetYByValue(m.FirstPrice), yLast = scale.GetYByValue(m.LastPrice);
						RenderTarget.DrawLine(new SharpDX.Vector2(x - 3f, yFirst), new SharpDX.Vector2(x + 3f, yFirst), ring, 1f);
						RenderTarget.DrawLine(new SharpDX.Vector2(x - 6f, yLast), new SharpDX.Vector2(x + 6f, yLast), ring, 3f);
					}
					var el = new SharpDX.Direct2D1.Ellipse(new SharpDX.Vector2(x, y), r, r);
					RenderTarget.FillEllipse(el, m.Side == BigSide.Ask ? fAsk : m.Side == BigSide.Bid ? fBid : fNeutral);
					RenderTarget.DrawEllipse(el, ring, m.Open ? 3f : 1.5f);
					if (HoverDetail)
					{
						hitX[hits] = x; hitY[hits] = y; hitR[hits] = r + 3f;
						hits++;
					}
					if (ShowContracts && numberQuota > 0)
					{
						DrawCenteredLayout(NumberLayout(m.Volume), x, y, textFg, textShadow);   // medido una vez por cantidad (antes, en cada cuadro)
						numberQuota--;
					}
					// La forma va a la derecha de la burbuja (abajo pasa la línea del rango).
					if (ShowTag && InfoPanel == MnqPanelMode.Completo && m.Kind != BigKind.Individual)      // Compacto: en el recuadro del mouse
						DrawLeft(BigText.Tag(m), smallFormat, x + r + 4f, y, textFg, textShadow);
					if (ShowIds)
						DrawCentered("#" + m.DayNumber.ToString(Inv) + " " + m.Ny.ToString("HH:mm:ss", Inv), smallFormat, x, y + r + 8f, textFg, textShadow);
					if (useMouse)
					{
						float dx = x - mx, dy = y - my, d2 = dx * dx + dy * dy, lim = r + 3f;
						if (d2 <= lim * lim && d2 < hoverDist)
						{
							hover = m; hoverX = x; hoverY = y; hoverR = r; hoverDist = d2;
						}
					}
				}

				hitCount = hits;
				hoverDrawn = hover != null;
				if (hover != null)
				{
					RenderTarget.DrawEllipse(new SharpDX.Direct2D1.Ellipse(new SharpDX.Vector2(hoverX, hoverY), hoverR + 2f, hoverR + 2f), textFg, 2f);
					DrawBox(BigText.Detail(hover), smallFormat, mx + 16f, my + 16f, textFg, dark, left, top, right, bottom);
				}
				if (panelText != null)
					DrawInfoPanel(panelText, textFg, dark, left, top, width, height, mk);
			}
			finally
			{
				RenderTarget.AntialiasMode = oldMode;
			}
		}

		/// <summary>Número de una burbuja ya medido, por cantidad de contratos (tope de 512 cantidades distintas).</summary>
		private SharpDX.DirectWrite.TextLayout NumberLayout(long volume)
		{
			SharpDX.DirectWrite.TextLayout l;
			if (numberLayouts.TryGetValue(volume, out l))
				return l;
			if (numberLayouts.Count >= 512)
				DisposeNumberLayouts();
			l = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, volume.ToString(Inv), numberFormat, 200f, 40f);
			numberLayouts[volume] = l;
			return l;
		}

		private void DisposeNumberLayouts()
		{
			foreach (SharpDX.DirectWrite.TextLayout l in numberLayouts.Values) l.Dispose();
			numberLayouts.Clear();
		}

		/// <summary>Pincel de un color, creado una vez por RenderTarget (los colores de esta instancia son fijos).</summary>
		private SharpDX.Direct2D1.SolidColorBrush DxBrush(SharpDX.Color4 c)
		{
			if (!ReferenceEquals(dxBrushesTarget, RenderTarget))
			{
				DisposeDxBrushes();
				dxBrushesTarget = RenderTarget;
			}
			SharpDX.Direct2D1.SolidColorBrush b;
			if (!dxBrushes.TryGetValue(c, out b))
			{
				b = new SharpDX.Direct2D1.SolidColorBrush(RenderTarget, c);
				dxBrushes[c] = b;
			}
			return b;
		}

		private void DisposeDxBrushes()
		{
			foreach (SharpDX.Direct2D1.SolidColorBrush b in dxBrushes.Values) b.Dispose();
			dxBrushes.Clear();
			dxBrushesTarget = null;
		}

		public override void OnRenderTargetChanged()
		{
			DisposeDxBrushes();   // los pinceles pertenecen al RenderTarget anterior
		}

		private void DrawCenteredLayout(SharpDX.DirectWrite.TextLayout layout, float x, float y, SharpDX.Direct2D1.Brush fg, SharpDX.Direct2D1.Brush shadow)
		{
			float w = layout.Metrics.Width, h = layout.Metrics.Height;
			var p = new SharpDX.Vector2(x - w / 2f, y - h / 2f);
			RenderTarget.DrawTextLayout(new SharpDX.Vector2(p.X + 1f, p.Y + 1f), layout, shadow);
			RenderTarget.DrawTextLayout(p, layout, fg);
		}

		private void DrawCentered(string text, SharpDX.DirectWrite.TextFormat format, float x, float y, SharpDX.Direct2D1.Brush fg, SharpDX.Direct2D1.Brush shadow)
		{
			using (var layout = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, text, format, 200f, 40f))
			{
				float w = layout.Metrics.Width, h = layout.Metrics.Height;
				var p = new SharpDX.Vector2(x - w / 2f, y - h / 2f);
				RenderTarget.DrawTextLayout(new SharpDX.Vector2(p.X + 1f, p.Y + 1f), layout, shadow);
				RenderTarget.DrawTextLayout(p, layout, fg);
			}
		}

		/// <summary>Texto que empieza en x, centrado verticalmente en y.</summary>
		private void DrawLeft(string text, SharpDX.DirectWrite.TextFormat format, float x, float y, SharpDX.Direct2D1.Brush fg, SharpDX.Direct2D1.Brush shadow)
		{
			using (var layout = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, text, format, 200f, 40f))
			{
				var p = new SharpDX.Vector2(x, y - layout.Metrics.Height / 2f);
				RenderTarget.DrawTextLayout(new SharpDX.Vector2(p.X + 1f, p.Y + 1f), layout, shadow);
				RenderTarget.DrawTextLayout(p, layout, fg);
			}
		}

		/// <summary>Recuadro de texto cerca del punto pedido, sin salirse del panel.</summary>
		private void DrawBox(string text, SharpDX.DirectWrite.TextFormat format, float x, float y, SharpDX.Direct2D1.Brush fg, SharpDX.Direct2D1.Brush bg,
			float left, float top, float right, float bottom)
		{
			using (var layout = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, text, format, Math.Max(160f, right - left - 24f), 400f))
			{
				float w = layout.Metrics.Width, h = layout.Metrics.Height;
				if (x + w + 8f > right) x = right - w - 8f;
				if (y + h + 6f > bottom) y = y - h - 36f;
				if (x < left + 4f) x = left + 4f;
				if (y < top + 4f) y = top + 4f;
				RenderTarget.FillRectangle(new SharpDX.RectangleF(x - 5f, y - 3f, w + 10f, h + 6f), bg);
				RenderTarget.DrawTextLayout(new SharpDX.Vector2(x, y), layout, fg);
			}
		}

		private void DrawInfoPanel(string text, SharpDX.Direct2D1.Brush fg, SharpDX.Direct2D1.Brush bg, float left, float top, float width, float height,
			Func<SharpDX.Color4, float, SharpDX.Direct2D1.SolidColorBrush> mk)
		{
			// Compacto: como mucho la mitad del ancho y sin la referencia de colores. Completo: debajo del texto, la referencia de colores.
			float maxW = InfoPanel == MnqPanelMode.Compacto ? Math.Max(280f, width * 0.5f - 24f) : width - 24f;
			string[] legend = InfoPanel == MnqPanelMode.Completo ? new[] { "ask o arriba", "bid o abajo", "indeterminado" } : new string[0];
			SharpDX.Color4[] colors = { cAsk, cBid, cNeutral };
			using (var layout = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, text, panelFormat, Math.Max(120f, Math.Min(maxW, width - 24f)), height))
			{
				float lineH = legend.Length > 0 ? panelFormat.FontSize * 1.25f : 0f;
				float w = Math.Max(layout.Metrics.Width, legend.Length > 0 ? 330f : 0f), h = layout.Metrics.Height + lineH, x, y;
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
				float lx = x + 6f, ly = y + layout.Metrics.Height + lineH / 2f;
				for (int i = 0; i < legend.Length; i++)
				{
					var el = new SharpDX.Direct2D1.Ellipse(new SharpDX.Vector2(lx, ly), 5f, 5f);
					RenderTarget.FillEllipse(el, mk(colors[i], 0.55f));
					RenderTarget.DrawEllipse(el, mk(colors[i], 1f), 1.5f);
					using (var ll = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, legend[i], smallFormat, 200f, 40f))
					{
						RenderTarget.DrawTextLayout(new SharpDX.Vector2(lx + 9f, ly - ll.Metrics.Height / 2f), ll, fg);
						lx += 9f + ll.Metrics.Width + 16f;
					}
				}
			}
		}

		/// <summary>Texto del panel. Se llama con marksSync tomado (lee contadores que escribe el hilo de datos).</summary>
		private string PanelText(DateTime td, NinjaTrader.Data.Bars bars, int from, int to, int inRange)
		{
			BigTradeDetector d = detector;
			var lines = new List<string>();
			bool full = InfoPanel == MnqPanelMode.Completo;     // Compacto: solo los avisos; el resumen del día y las referencias, en Completo
			if (full && d.Grouped)
			{
				lines.Add(BigText.GroupedDayLines(d.Threshold, td, d.DayOf(td)));
				if (ShowTag || ShowRange)
					lines.Add("▲n ▼n barrió n precios · ×n ejecuciones en un precio · ■ una sola" + (ShowRange ? " · línea = rango, trazo grueso = final" : ""));
			}
			else if (full)
				lines.Add(BigText.DayLine(d.Threshold, td, d.DayOf(td)));

			// Cobertura: qué falta para que las marcas de la pantalla estén completas.
			var notes = new List<string>();
			if (!ShowHistory)
				notes.Add("histórico desactivado: solo marcas en vivo");
			if (d.Events == 0)
				notes.Add(ShowHistory ? "sin ticks individuales todavía" : "esperando el primer evento en vivo");
			else if (bars.GetTime(from) <= d.FirstTime)
			{
				int firstCovered = Math.Min(BarOf(bars, d.FirstTime), to + 1);
				notes.Add("sin ticks antes del " + d.FirstTime.ToString("dd/MM HH:mm", Inv) + " (hora de NinjaTrader): " + Math.Max(1, firstCovered - from).ToString(Inv)
					+ " velas visibles sin cobertura");
			}
			if (!double.IsNaN(seamGapSeconds) && seamGapSeconds >= SeamWarnSeconds)
				notes.Add("hueco de " + seamGapSeconds.ToString("0", Inv) + " s entre el histórico y el vivo (" + seamFromNy.ToString("HH:mm:ss", Inv) + "–" + seamToNy.ToString("HH:mm:ss", Inv)
					+ " ET): pueden faltar marcas; F5 en la gráfica lo completa");
			if (d.Synthetic.IsSynthetic)
				notes.Add("bid/ask sintético: marcas sin lado");
			if (marksCapped)
				notes.Add("demasiadas marcas (" + MaxStoredMarks.ToString("#,##0", Ar) + "): subí el umbral");
			if (inRange > MaxVisible && full)
				notes.Add("en pantalla las " + MaxVisible.ToString(Inv) + " más grandes de " + inRange.ToString("#,##0", Ar));
			if (d.IndexGaps > 0)
				notes.Add("saltos en la serie de ticks: " + d.IndexGaps.ToString(Inv));
			string err = lastError ?? renderError ?? logError;
			if (err != null)
				notes.Add("error: " + err);
			if (notes.Count > 0)
				lines.Add("Cobertura: " + string.Join(" · ", notes));
			if (logTakenByOther)
				lines.Add(full ? "Registro: lo escribe otra gráfica con este instrumento y umbral (esta dibuja igual, pero no toca el CSV)"
					: "Hay otra MNQBigTrades igual (en esta u otra gráfica): esta solo dibuja");

			if (InfoPanel == MnqPanelMode.Completo)
			{
				lines.Add("Eventos mirados: " + d.HistEvents.ToString("#,##0", Ar) + " históricos + " + d.RtEvents.ToString("#,##0", Ar) + " en vivo · marcas "
					+ d.Marks.ToString("#,##0", Ar) + " · índices repetidos ignorados " + d.Repeated.ToString(Inv));
				if (d.FirstTime != DateTime.MinValue)
					lines.Add("Ticks desde " + d.FirstTime.ToString("dd/MM HH:mm:ss", Inv) + " hasta " + d.LastTime.ToString("dd/MM HH:mm:ss", Inv) + " (hora de NinjaTrader)"
						+ (double.IsNaN(seamGapSeconds) ? "" : " · hueco histórico→vivo " + seamGapSeconds.ToString("0.#", Inv) + " s"));
				lock (bookSync)
					lines.Add("Libro de órdenes (solo se registra): " + (!RecordBook ? "desactivado" : bookEvents == 0 ? "sin eventos de profundidad todavía"
						: bookEvents.ToString("#,##0", Ar) + " eventos · hasta " + bookMaxBid.ToString(Inv) + " niveles de compra y " + bookMaxAsk.ToString(Inv) + " de venta · mayor orden en espera "
							+ bookPeakVol.ToString("#,##0", Ar) + " en " + bookPeakPx.ToString("#,##0.00", Ar) + (bookPeakIsBid ? " (compra)" : " (venta)")));
				lines.Add("Bid/ask asociado contra el flujo en vivo: " + (d.RtChecked == 0 ? "sin eventos en vivo todavía"
					: d.RtAgree.ToString("#,##0", Ar) + " iguales de " + d.RtChecked.ToString("#,##0", Ar)
						+ " (" + (100.0 * d.RtAgree / d.RtChecked).ToString("0.000", Inv) + " %)")
					+ " · firma de sustitución " + d.Synthetic.Pattern.ToString("#,##0", Ar) + "/" + d.Synthetic.Observed.ToString("#,##0", Ar));
				lines.Add("MNQBigTrades v" + BigVersion + " (" + d.Rule + (d.Grouped ? ", pausa " + d.PauseMs.ToString(Inv) + " ms" : "") + ", observador, sin órdenes) · tope del tamaño: "
					+ ((long)Math.Ceiling(d.Threshold * Math.Pow(Math.Max(1.0, (double)Math.Max(MinRadius, MaxRadius) / MinRadius), 2))).ToString(Inv) + " contratos"
					+ (logPath != null ? " · " + Path.GetFileName(logPath) : " · sin registro"));
			}
			return lines.Count == 0 ? null : string.Join(Environment.NewLine, lines);
		}
		#endregion

		#region Properties
		[Display(Name = "Qué marcar", Description = "Órdenes agrupadas: suma las ejecuciones SEGUIDAS del mismo lado (cada una a no más de la pausa de la anterior) y marca la orden entera; es lo que muestra el tamaño real, porque en MNQ el 97 % de las ejecuciones es de 1 contrato. Ejecución individual: marca cada evento Last suelto que alcance su umbral, sin sumar nada (la versión 0.1).", GroupName = "1. Big Trades", Order = 0)]
		public BigMarkMode Mode { get; set; }

		[Range(2, 100000)]
		[Display(Name = "Umbral de órdenes agrupadas (contratos)", Description = "Con «Órdenes agrupadas»: se marca la orden cuya suma alcanza este valor. Medido en 10 sesiones regulares (12–25/11/2026) con pausa 50 ms: con 200 hay ≈13 marcas por hora en la apertura (09:30–10:30 ET) y ≈5 en el resto de la sesión regular; con 150, ≈30 y ≈11; con 100, ≈92 y ≈40; con 300, ≈5 y ≈2. La mayor de cada día sumó entre 400 y 1.360 contratos.", GroupName = "1. Big Trades", Order = 1)]
		public int MinGroupContracts { get; set; }

		[Range(0, 5000)]
		[Display(Name = "Pausa máxima entre ejecuciones (ms)", Description = "Con «Órdenes agrupadas»: una ejecución sigue perteneciendo a la orden si llega a no más de esta pausa de la anterior y es del mismo lado. 50 ms: a partir de ~20 ms la cantidad de marcas casi no cambia, y vivo e histórico (que traen sellos de hora de relojes distintos) dan casi las mismas marcas. Con menos de 4 ms el histórico y el vivo agrupan distinto.", GroupName = "1. Big Trades", Order = 2)]
		public int PauseMs { get; set; }

		[Range(2, 100000)]
		[Display(Name = "Umbral de ejecución individual (contratos)", Description = "Con «Ejecución individual»: se marca cada evento Last INDIVIDUAL con este volumen o más. No se suman ejecuciones: veinte de 1 contrato no dan una marca. Medido el 23–25/11/2026: con 20 hay ≈67 marcas por hora en la apertura (09:30–10:30 ET) y ≈30 en el resto de la sesión regular; con 10, ≈450 y ≈225; con 50, ≈9 y ≈2.", GroupName = "1. Big Trades", Order = 3)]
		public int MinContracts { get; set; }

		[Display(Name = "Marcar el histórico", Description = "Sí: marca también los días cargados en la gráfica, con los ticks individuales que tenga NinjaTrader (el panel avisa desde cuándo hay cobertura). No: solo lo que ocurra en vivo.", GroupName = "1. Big Trades", Order = 4)]
		public bool ShowHistory { get; set; }

		[Display(Name = "Solo sesión regular (09:30–16:00 ET)", Description = "Sí: no dibuja las marcas de la sesión nocturna (quedan igual en el registro).", GroupName = "1. Big Trades", Order = 5)]
		public bool RthOnly { get; set; }

		[Range(4, 40)]
		[Display(Name = "Radio mínimo (píxeles)", Description = "Radio de una marca del tamaño del umbral.", GroupName = "2. Burbujas", Order = 1)]
		public int MinRadius { get; set; }

		[Range(6, 120)]
		[Display(Name = "Radio máximo (píxeles)", Description = "Tope del tamaño. El área de la burbuja es proporcional a los contratos hasta este límite.", GroupName = "2. Burbujas", Order = 2)]
		public int MaxRadius { get; set; }

		[Range(0, 100)]
		[Display(Name = "Opacidad del relleno (%)", Description = "Relleno translúcido para que se vean las velas y los niveles de MNQMapa a través de la burbuja.", GroupName = "2. Burbujas", Order = 3)]
		public int FillOpacity { get; set; }

		[Display(Name = "Cantidad de contratos en la burbuja", GroupName = "2. Burbujas", Order = 4)]
		public bool ShowContracts { get; set; }

		[Range(0, 5000)]
		[Display(Name = "Números en Compacto (las N más grandes)", Description = "Con el panel en Compacto, el número de contratos se escribe solo en las N burbujas más grandes de la pantalla (0 = en todas). El de cualquier otra se lee al pasar el mouse por ella. En Completo, en todas.", GroupName = "2. Burbujas", Order = 4)]
		public int CompactNumbers { get; set; }

		[Display(Name = "Forma de la orden junto a la burbuja", Description = "Con «Órdenes agrupadas» y el panel en Completo: ▲12 o ▼12 = barrió 12 precios (hacia arriba si fue al ask, hacia abajo si fue al bid) · ×93 = 93 ejecuciones en un único precio, sin moverlo · ■ = una sola ejecución. Con el panel en Compacto no se escribe: se lee en el recuadro que aparece al pasar el mouse por la burbuja.", GroupName = "2. Burbujas", Order = 4)]
		public bool ShowTag { get; set; }

		[Display(Name = "Línea del rango de precios", Description = "Con «Órdenes agrupadas»: línea vertical del precio mínimo al máximo de la orden; el trazo fino es donde empezó y el grueso donde terminó. La burbuja queda en el precio medio.", GroupName = "2. Burbujas", Order = 4)]
		public bool ShowRange { get; set; }

		[Range(6, 24)]
		[Display(Name = "Tamaño del número", GroupName = "2. Burbujas", Order = 5)]
		public int NumberFontSize { get; set; }

		[Range(50, 5000)]
		[Display(Name = "Máximo de burbujas en pantalla", Description = "Si hay más en el tramo visible, se dibujan las más grandes y el panel lo avisa.", GroupName = "2. Burbujas", Order = 6)]
		public int MaxVisible { get; set; }

		[Display(Name = "Dibujar detrás de las velas", Description = "Sí: las velas quedan por encima de las burbujas (el número puede quedar tapado por la vela).", GroupName = "2. Burbujas", Order = 7)]
		public bool BehindBars { get; set; }

		[XmlIgnore]
		[Display(Name = "Color: al ask o por encima", GroupName = "2. Burbujas", Order = 8)]
		public Brush AskBrush { get; set; }

		[Browsable(false)]
		public string AskBrushSerializable { get { return Serialize.BrushToString(AskBrush); } set { AskBrush = Serialize.StringToBrush(value); } }

		[XmlIgnore]
		[Display(Name = "Color: al bid o por debajo", GroupName = "2. Burbujas", Order = 9)]
		public Brush BidBrush { get; set; }

		[Browsable(false)]
		public string BidBrushSerializable { get { return Serialize.BrushToString(BidBrush); } set { BidBrush = Serialize.StringToBrush(value); } }

		[XmlIgnore]
		[Display(Name = "Color: lado indeterminado", Description = "Sin bid/ask, bid/ask sintético o cruzado, precio dentro del spread, o (en vivo) cotización asociada distinta del flujo.", GroupName = "2. Burbujas", Order = 10)]
		public Brush NeutralBrush { get; set; }

		[Browsable(false)]
		public string NeutralBrushSerializable { get { return Serialize.BrushToString(NeutralBrush); } set { NeutralBrush = Serialize.StringToBrush(value); } }

		[Display(Name = "Detalle al señalar una burbuja", Description = "Al pasar el puntero por una burbuja muestra qué fue: número del día, hora con milisegundos, contratos, ejecuciones, lado, precios barridos (de dónde a dónde, en cuántos ms), precio medio, mayor ejecución, bid/ask al empezar, y la hora UTC y los índices de sus eventos para buscarlos en una captura.", GroupName = "3. Detalle", Order = 1)]
		public bool HoverDetail { get; set; }

		[Display(Name = "Número y hora junto a cada burbuja", Description = "Dibuja debajo de cada burbuja su número del día (#n, la columna n_dia del registro) y la hora ET.", GroupName = "3. Detalle", Order = 2)]
		public bool ShowIds { get; set; }

		[Display(Name = "Registrar marcas en evidencia", Description = "Escribe bigtrades_grafica_<instrumento>_g<umbral>_p<pausa>.csv (órdenes agrupadas) o _u<umbral>.csv (individuales) y su _estado.txt en la carpeta de capturas, para contrastar con mnq.ps1 bigtrades. Si el indicador está en dos gráficas con el mismo instrumento y umbral, escribe solo una (la otra lo avisa en el panel).", GroupName = "3. Detalle", Order = 3)]
		public bool WriteLog { get; set; }

		[Display(Name = "Registrar el libro de órdenes (en vivo)", Description = "Guarda una foto por segundo de la profundidad de mercado (hasta 10 niveles por lado y la mayor orden en espera vista en ese segundo) en bigtrades_libro_<instrumento>_<fecha>.csv. Todavía no se dibuja: sirve para medir qué entrega el proveedor antes de marcar las órdenes grandes que esperan en el libro. Solo existe en vivo: NinjaTrader no guarda la profundidad como histórico. Necesita «Registrar marcas en evidencia».", GroupName = "3. Detalle", Order = 4)]
		public bool RecordBook { get; set; }

		[Display(Name = "Panel", Description = "Compacto: sin texto de apoyo; solo aparece un panel si hay un aviso (cobertura de ticks, bid/ask sintético, error). El número solo en las burbujas más grandes («Números en Compacto»); la forma de cada orden (▲12, ×93, ■) y el número de las demás, al pasar el mouse. Sin nombre en el renglón de indicadores. Completo: el nombre en el renglón de indicadores, el número en todas las burbujas, las marcas del día (cuántas hubo y cuántos contratos al ask y al bid), la forma junto a cada burbuja, la referencia de colores, eventos mirados, tramo de ticks y control del bid/ask en vivo. Oculto: sin texto (las burbujas siguen).", GroupName = "4. Panel", Order = 0)]
		public MnqPanelMode InfoPanel { get; set; }

		[Display(Name = "Posición del panel", GroupName = "4. Panel", Order = 1)]
		public TextPosition PanelPosition { get; set; }

		[Range(8, 24)]
		[Display(Name = "Tamaño de fuente", GroupName = "4. Panel", Order = 2)]
		public int PanelFontSize { get; set; }
		#endregion
	}
}

#region NinjaScript generated code. Neither change nor remove.

namespace NinjaTrader.NinjaScript.Indicators
{
	public partial class Indicator : NinjaTrader.Gui.NinjaScript.IndicatorRenderBase
	{
		private MNQBigTrades[] cacheMNQBigTrades;
		public MNQBigTrades MNQBigTrades()
		{
			return MNQBigTrades(Input);
		}

		public MNQBigTrades MNQBigTrades(ISeries<double> input)
		{
			if (cacheMNQBigTrades != null)
				for (int idx = 0; idx < cacheMNQBigTrades.Length; idx++)
					if (cacheMNQBigTrades[idx] != null &&  cacheMNQBigTrades[idx].EqualsInput(input))
						return cacheMNQBigTrades[idx];
			return CacheIndicator<MNQBigTrades>(new MNQBigTrades(), input, ref cacheMNQBigTrades);
		}
	}
}

namespace NinjaTrader.NinjaScript.MarketAnalyzerColumns
{
	public partial class MarketAnalyzerColumn : MarketAnalyzerColumnBase
	{
		public Indicators.MNQBigTrades MNQBigTrades()
		{
			return indicator.MNQBigTrades(Input);
		}

		public Indicators.MNQBigTrades MNQBigTrades(ISeries<double> input )
		{
			return indicator.MNQBigTrades(input);
		}
	}
}

namespace NinjaTrader.NinjaScript.Strategies
{
	public partial class Strategy : NinjaTrader.Gui.NinjaScript.StrategyRenderBase
	{
		public Indicators.MNQBigTrades MNQBigTrades()
		{
			return indicator.MNQBigTrades(Input);
		}

		public Indicators.MNQBigTrades MNQBigTrades(ISeries<double> input )
		{
			return indicator.MNQBigTrades(input);
		}
	}
}

#endregion
