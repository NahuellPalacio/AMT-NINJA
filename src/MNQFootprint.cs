// MNQFootprint - indicador observador de la huella de cada vela (NinjaTrader 8).
// NO envía, cancela ni modifica órdenes y NO lee cuentas. Para operativa manual.
//
// En cada vela y en cada precio muestra "ventas x compras": cuántos contratos se negociaron contra el bid (el que vendió fue a
// buscar el precio) y cuántos contra el ask (el que compró fue a buscarlo). Debajo de la vela, Σ (volumen total) y Δ (compras −
// ventas). El recuadro es el precio con más volumen de la vela (POC). Las marcas cian y rosa de los bordes son desequilibrios en
// diagonal. Regla FP-v0.1, en src/FootprintCore.cs.
//
// Fuente única: una serie secundaria de 1 tick (cada evento Last con su bid/ask asociado), la misma que usa MNQBigTrades; sin
// Tick Replay y sin el paquete Order Flow+ de NinjaTrader. Histórico y vivo salen de la MISMA serie y cada evento se identifica
// por su índice: al recargar o al pasar de histórico a vivo ningún evento se suma dos veces.
//
// Para leer los números hace falta lugar: velas separadas (unos 60 px entre una y otra) y el eje de precios estirado. Las filas
// se agrupan solas (1, 2, 4, 5, 8, 10... ticks) para que siempre entre un renglón de texto; si las velas están muy juntas dibuja
// solo los colores y el panel dice cuánto falta.
// Cada vela cerrada queda en evidencia\footprint_grafica_<instrumento>_<velas>.csv (Σ, Δ, ventas, compras, POC y una huella
// digital de todas sus celdas), para contrastarla con los ticks del disco: mnq.ps1 footprint.
//
// Zonas de volumen grande (regla ZV-v0.1, en src/FootprintCore.cs): al cerrar cada minuto de reloj, las filas de 1 punto con al
// menos N contratos forman una zona, que se dibuja como un rectángulo desde esa vela hacia la derecha. Queda rellena mientras el
// precio no haya vuelto a tocarla después de alejarse; cuando vuelve, el rectángulo termina ahí y queda solo el contorno. No
// dependen de las velas de la gráfica ni del zoom, así que se pueden ver también en la gráfica de operación (con las celdas
// apagadas). Son un hecho (dónde se negoció mucho en poco tiempo), no una señal. Quedan en
// evidencia\footprint_zonas_<instrumento>_m<minutos>_f<ticks>_u<contratos>.csv.
//
// Vista de lectura (optativa, apagada de fábrica; presentación LECT-v0.1, en src/FootprintViewCore.cs). Solo cambia el dibujo:
// Bid a la izquierda y Ask a la derecha de un divisor fijo, con rótulos; la diagonal con uno o dos trazos (punteado desde la
// razón base hasta menos que el segundo umbral, continuo desde el segundo); Σ y Δ en una franja propia al pie del panel, aunque
// los números de las celdas no entren; y, al pasar el cursor por una fila, su base, su rango y la cuenta de cada diagonal.
// Apagada, el indicador dibuja exactamente como la 0.3.1. La regla FP-v0.1, las zonas y los registros no cambian.
// Aviso «Revisar volumen» (optativo, apagado de fábrica): en una vela cerrada, si la suma de la huella y el volumen de la vela
// difieren, muestra los dos valores. No reemplaza ninguno ni recalcula el delta.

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
using MnqAmt.BigTrades;
using MnqAmt.Footprint;
#endregion

// This namespace holds indicators in this folder and is required. Do not change it.
namespace NinjaTrader.NinjaScript.Indicators
{
	public class MNQFootprint : Indicator
	{
		public const string FootVersion = "0.4.0-lectura.1";   // 0.4.0-lectura.1: vista de lectura y aviso «Revisar volumen», los dos optativos y apagados de fábrica (solo dibujo). 0.3.1: Compacto sin texto de apoyo
		private const int ShadeLevels = 6;                 // escalones de intensidad del color de una celda
		private const int MaxCachedBars = 500;             // velas con el texto ya armado; al pasar de ahí se arma de nuevo
		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");
		private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

		public override string DisplayName { get { return "MNQFootprint"; } }

		// Hilo de datos
		private SessionClock clock;
		private TimeZoneInfo ntTz;
		private double tickSize;
		private FootprintSeries series;
		private bool playback, quoteReadFailed, halted;
		private int failures, barPtr, formingBar = -1, statusCountdown;
		private long volumeChecked, volumeEqual;
		private string lastError, logError;
		private DateTime lastStatusUtc = DateTime.MinValue;
		private string evidenceDir, logPath, statusPath, primaryLabel = "?";
		private bool logWritten;
		private readonly object footSync = new object();   // huellas: las escribe el hilo de datos y las lee el de la gráfica
		private readonly object logSync = new object();    // archivos del registro; si hacen falta los dos, primero footSync y después este
		private readonly BigLogLock logLock = new BigLogLock();
		private volatile bool logTakenByOther;
		// Zonas de volumen grande: las arma el hilo de datos (con footSync) y las lee el de la gráfica
		private ZoneTracker zones;
		private string zoneLogPath, zoneStatusPath, zoneLogError;
		private readonly BigLogLock zoneLock = new BigLogLock();
		private volatile bool zoneTakenByOther;
		private bool zoneFileWritten;
		// Zonas a la vista (ZS-v0.1). Todo esto se toca con footSync tomado.
		private List<VolumeZone> zoneCandidates;
		private int zoneCandidatesKey = -1, zonesShown = -1;
		private readonly Dictionary<DateTime, DateTime> zoneSessions = new Dictionary<DateTime, DateTime>();
		private Func<VolumeZone, DateTime> zoneSessionOf;

		// Hilo de la gráfica
		private sealed class DrawItem { public int Index; public FootRows Rows; public long Total, Delta; public bool Forming; public long BarVolume = -1; public bool Closed; public FootVolumeState Check; }
		private sealed class CellText { public SharpDX.DirectWrite.TextLayout Layout; public float W, H; }
		private struct ZoneDraw { public long Low, High, Total, Delta; public ZoneSide Side; public ZoneState State; public DateTime Close, Test; public bool Forming; }
		private readonly List<DrawItem> drawList = new List<DrawItem>();
		private readonly List<ZoneDraw> zoneDraw = new List<ZoneDraw>();
		private readonly List<SharpDX.RectangleF> labelRects = new List<SharpDX.RectangleF>();
		private readonly Dictionary<FootRows, CellText[]> textCache = new Dictionary<FootRows, CellText[]>();
		private SharpDX.DirectWrite.TextFormat cellFormat, smallFormat, panelFormat;
		private SharpDX.Color4 cBuy, cSell, cImbBuy, cImbSell, cZone;
		private string renderError;
		// Vista de lectura y aviso de volumen (solo dibujo; nada de esto toca la huella, las zonas ni los registros)
		private sealed class TotalsText { public long Total, Delta, BarVolume; public string Sigma, DeltaText, BarLine; }
		private SharpDX.DirectWrite.TextFormat bidFormat, askFormat, totalFormat;      // números a la derecha, a la izquierda y Σ / Δ centrados
		private SharpDX.Direct2D1.StrokeStyle dotStyle;                                 // trazo punteado de la diagonal entre los dos umbrales
		private FootTextMetrics viewMetrics;
		private FootViewRule viewRule;
		private FootPlan viewPlan;
		private string viewLegend, volumeNotice;
		private string volumeNoticeText, legendText;
		private FootViewRule legendRule;
		private int scanBidDigits, scanAskDigits, noticeIndex = -1, noticeOthers = -1, legendRowTicks = -1;
		private long scanMaxTotal, scanMaxAbsDelta, scanMaxBarVolume, noticeTotal, noticeBarVolume;
		private float planCellW = -1f, planSlotW, planRowH;
		private int planBidDigits, planAskDigits;
		private long planMaxTotal, planMaxAbsDelta, planMaxBarVolume;
		private bool planTotals, planVolume;
		private readonly Dictionary<int, TotalsText> totalsCache = new Dictionary<int, TotalsText>();
		private FootRows hoverRows;
		private int hoverRow = -1;
		private string hoverText;
		private bool hoverDrawn, mouseFailed;
		private ChartPanel mousePanel;
		private volatile int mouseX = -1, mouseY = -1;
		private volatile bool mouseInside;
		private int lastMouseRefresh;
		private long lastHoverKey = -1;
		// Geometría del último cuadro, para saber desde el ratón si el puntero cambió de celda sin redibujar de más
		private float geoX0, geoStep, geoCellW, geoTop, geoHeight, geoRight;
		private double geoMax, geoRange;
		private int geoRowTicks;
		private bool geoValid;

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
				Description = "Huella de cada vela, sin órdenes: en cada precio, ventas x compras (contratos negociados contra el bid y contra el ask), con Σ y Δ de la vela, el precio con más volumen y los desequilibrios. Sale de los ticks individuales; no usa el paquete Order Flow+.";
				Name = "MNQFootprint";
				Calculate = Calculate.OnEachTick;
				IsOverlay = true;
				IsAutoScale = false;
				DisplayInDataBox = false;
				DrawOnPricePanel = true;
				PaintPriceMarkers = false;
				IsSuspendedWhileInactive = false;

				ShowCells = true;
				RowTicks = 0;
				ShowHistory = true;
				ShowZones = true;
				ZoneMinVolume = 700;
				ZoneMinDelta = 0;
				ZoneRowTicks = 4;
				ZoneMinutes = 1;
				ZoneTopPerSession = 5;
				ZoneKeepMinutes = 15;
				ShowTestedZones = true;
				ShowZoneLabels = true;
				ZoneOpacity = 22;
				ZoneBrush = Frozen(255, 179, 0);          // ámbar: zona pareja (ni compras ni ventas predominan)
				ImbalanceRatio = 3.0;
				ImbalanceMinVolume = 30;
				ShowTotals = true;
				ShowPoc = true;
				FontSize = 9;
				MaxOpacity = 65;
				BuyBrush = Frozen(0, 168, 84);            // verde: más compras que ventas en la fila
				SellBrush = Frozen(226, 54, 54);          // rojo: más ventas que compras
				ImbalanceBuyBrush = Frozen(0, 176, 255);  // cian: desequilibrio comprador (borde derecho)
				ImbalanceSellBrush = Frozen(255, 64, 129);// rosa: desequilibrio vendedor (borde izquierdo)
				WriteLog = true;
				InfoPanel = MnqPanelMode.Compacto;
				PanelPosition = TextPosition.TopLeft;
				PanelFontSize = 11;
				ReadingView = false;                      // de fábrica, el dibujo de siempre
				ImbalanceDual = false;
				ImbalanceHighRatio = 4.0;
				VolumeCheck = false;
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
					cBuy = ToColor4(BuyBrush, new SharpDX.Color4(0f, 0.66f, 0.33f, 1f));
					cSell = ToColor4(SellBrush, new SharpDX.Color4(0.89f, 0.21f, 0.21f, 1f));
					cImbBuy = ToColor4(ImbalanceBuyBrush, new SharpDX.Color4(0f, 0.69f, 1f, 1f));
					cImbSell = ToColor4(ImbalanceSellBrush, new SharpDX.Color4(1f, 0.25f, 0.51f, 1f));
					cZone = ToColor4(ZoneBrush, new SharpDX.Color4(1f, 0.70f, 0f, 1f));
					var newClock = new SessionClock(SessionClock.FindNewYork());
					string defaultDir = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", "captures");
					string configPath = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", CaptureFolder.ConfigFileName);
					string origin;
					evidenceDir = CaptureFolder.Resolve(File.Exists(configPath) ? File.ReadAllText(configPath) : null, defaultDir, Directory.Exists, out origin);
					primaryLabel = BarsArray[0].BarsPeriod.ToString();
					if (WriteLog)
					{
						Directory.CreateDirectory(evidenceDir);
						string baseName = Path.Combine(evidenceDir, "footprint_grafica_" + FileName(Instrument.FullName) + "_" + FileName(primaryLabel));
						logPath = baseName + ".csv";
						statusPath = baseName + "_estado.txt";
					}
					ZoneTracker newZones = ShowZones ? new ZoneTracker(ZoneMinutes, ZoneRowTicks, ZoneMinVolume, ZoneMinDelta) : null;
					if (newZones != null && WriteLog)
					{
						// Las zonas no dependen de las velas: el nombre lleva solo el instrumento y los parámetros de la regla.
						string zoneBase = Path.Combine(evidenceDir, "footprint_zonas_" + FileName(Instrument.FullName) + "_m" + newZones.Minutes.ToString(Inv) + "_f" + newZones.RowTicks.ToString(Inv)
							+ "_u" + newZones.MinVolume.ToString(Inv) + (newZones.MinDelta > 0 ? "_d" + newZones.MinDelta.ToString(Inv) : ""));
						zoneLogPath = zoneBase + ".csv";
						zoneStatusPath = zoneBase + "_estado.txt";
					}
					clock = newClock;
					zoneSessionOf = z =>
					{
						DateTime d;
						if (!zoneSessions.TryGetValue(z.WindowClose, out d))
						{
							if (zoneSessions.Count > 20000) zoneSessions.Clear();
							d = ZoneCsv.TradeDateOf(z.WindowClose, clock, ntTz);
							zoneSessions[z.WindowClose] = d;
						}
						return d;
					};
					zoneCandidates = null;
					zoneCandidatesKey = -1;
					zones = newZones;
					series = new FootprintSeries(tickSize) { Zones = newZones };          // lo último: OnBarUpdate solo actúa con todo listo
				}
				catch (Exception ex)
				{
					lastError = "inicio: " + ex.Message;
				}
			}
			else if (State == State.Transition)
			{
				WriteLogFile();              // terminó el histórico: todas las velas ya cerradas
				WriteZoneFile();
			}
			else if (State == State.Realtime)
			{
				playback = Connection.PlaybackConnection != null;
				if (!logWritten) WriteLogFile();
				if (!zoneFileWritten) WriteZoneFile();
			}
			else if (State == State.Terminated)
			{
				if (series != null && logLock.Held) WriteStatusFile();
				if (series != null && zoneLock.Held) WriteZoneFile();
				lock (logSync)
				{
					logLock.Dispose();
					zoneLock.Dispose();
				}
				ClearTextCache();
				if (cellFormat != null) { cellFormat.Dispose(); cellFormat = null; }
				if (smallFormat != null) { smallFormat.Dispose(); smallFormat = null; }
				if (panelFormat != null) { panelFormat.Dispose(); panelFormat = null; }
				DetachMouse();
				if (bidFormat != null) { bidFormat.Dispose(); bidFormat = null; }
				if (askFormat != null) { askFormat.Dispose(); askFormat = null; }
				if (totalFormat != null) { totalFormat.Dispose(); totalFormat = null; }
				if (dotStyle != null) { dotStyle.Dispose(); dotStyle = null; }
			}
		}

		private static string FileName(string text)
		{
			string s = text.Replace(' ', '_').Replace('#', 'X');
			foreach (char c in Path.GetInvalidFileNameChars())
				s = s.Replace(c, '_');
			return s;
		}

		#region Datos (hilo de datos)
		protected override void OnBarUpdate()
		{
			if (series == null || BarsInProgress != 1 || halted)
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
		/// Procesa los eventos de la serie de 1 tick desde el último índice procesado hasta el actual. La vela de cada evento es la
		/// primera vela de la gráfica que cierra DESPUÉS de su hora (regla de las velas de tiempo: justo en el límite, la siguiente).
		/// </summary>
		private void OnTicks()
		{
			NinjaTrader.Data.Bars tb = BarsArray[1], pb = BarsArray[0];
			int cur = CurrentBars[1];
			if (cur < 0)
				return;
			State st = State;
			bool rt = st == State.Realtime;
			lock (footSync)
			{
				if (!rt && !ShowHistory)
				{
					series.SkipTo(cur);
					return;
				}
				int count = pb.Count;
				if (count == 0)
					return;
				for (long i = series.LastIndex + 1; i <= cur; i++)
				{
					int k = (int)i;
					DateTime t = tb.GetTime(k);
					if (barPtr >= count) barPtr = count - 1;
					while (barPtr < count - 1 && pb.GetTime(barPtr) <= t) barPtr++;
					int bar = pb.GetTime(barPtr) <= t ? barPtr + 1 : barPtr;      // + 1: la vela siguiente todavía no existe en la serie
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
							quoteReadFailed = true;      // sin bid/ask la huella sigue, con todo el volumen sin lado, y el error queda a la vista
							lastError = "bid/ask de la serie de ticks: " + ex.Message;
						}
					}
					var tick = new BigTick
					{
						SeriesIndex = i, NtTime = t, Price = tb.GetClose(k), Volume = tb.GetVolume(k), Bid = bid, Ask = ask,
						Source = !rt ? (st == State.Transition ? "TRANSITION" : "HIST_TICKBAR") : (i < cur ? "TRANSITION" : (playback ? "RT_PLAYBACK" : "RT_LIVE"))
					};
					series.Add(tick, bar);
					if (bar > formingBar)
					{
						// Empezó una vela nueva: las anteriores ya no cambian. Con el registro ya volcado, se agregan de a una.
						if (logWritten) AppendClosed(pb, bar);
						formingBar = bar;
					}
				}
			}
			if (rt && --statusCountdown <= 0)
			{
				statusCountdown = 256;
				if ((DateTime.UtcNow - lastStatusUtc).TotalSeconds >= 60)
				{
					lastStatusUtc = DateTime.UtcNow;
					if (logWritten && logLock.Held) WriteStatusFile();
					else WriteLogFile();
					WriteZoneFile();
				}
			}
		}
		#endregion

		#region Registro
		/// <summary>Una sola instancia escribe cada registro (candado <registro>.lock). Se llama con logSync tomado.</summary>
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
			logWritten = false;
			return true;
		}

		/// <summary>Fila de una vela cerrada, o null si no tiene huella o no está en la serie. Se llama con footSync tomado.</summary>
		private string RowOf(NinjaTrader.Data.Bars pb, int index)
		{
			FootprintBar b = series.Get(index);
			if (b == null || b.IsEmpty || index >= pb.Count)
				return null;
			long barVolume = pb.GetVolume(index);
			if (!b.Logged)
			{
				b.Logged = true;
				volumeChecked++;
				if (barVolume == b.Total) volumeEqual++;
			}
			return FootprintCsv.Format(pb.GetTime(index), b, clock, ntTz, tickSize, barVolume);
		}

		/// <summary>Reescribe el registro con todas las velas cerradas de esta carga.</summary>
		private void WriteLogFile()
		{
			if (logPath == null || series == null)
				return;
			var sb = new StringBuilder();
			sb.Append(FootprintCsv.Header).Append("\r\n");
			bool owner;
			lock (footSync)
			{
				NinjaTrader.Data.Bars pb = BarsArray[0];
				int last = Math.Max(formingBar, series.LastBar);
				for (int i = Math.Max(0, series.FirstBar); i < last; i++)
				{
					string row = RowOf(pb, i);
					if (row != null) sb.Append(row).Append("\r\n");
				}
				lock (logSync)
				{
					owner = OwnsLog();
					if (owner)
					{
						try
						{
							string tmp = logPath + ".tmp";
							File.WriteAllText(tmp, sb.ToString(), new UTF8Encoding(false));
							if (File.Exists(logPath)) File.Replace(tmp, logPath, null);
							else File.Move(tmp, logPath);
							logWritten = true;
							logError = null;
						}
						catch (Exception ex)
						{
							logError = "registro: " + ex.Message;
						}
					}
				}
			}
			if (owner)
				WriteStatusFile();
		}

		/// <summary>Agrega al registro las velas que acaban de cerrarse (todas las anteriores a newBar que falten). Se llama con footSync tomado.</summary>
		private void AppendClosed(NinjaTrader.Data.Bars pb, int newBar)
		{
			if (logPath == null)
				return;
			var sb = new StringBuilder();
			for (int i = Math.Max(0, formingBar); i < newBar; i++)
			{
				FootprintBar b = series.Get(i);
				if (b == null || b.Logged) continue;
				string row = RowOf(pb, i);
				if (row != null) sb.Append(row).Append("\r\n");
			}
			if (sb.Length == 0)
				return;
			lock (logSync)
			{
				if (!OwnsLog() || !logWritten)
					return;                      // sin registro propio todavía: el próximo volcado completo las incluye
				try { File.AppendAllText(logPath, sb.ToString(), new UTF8Encoding(false)); }
				catch (Exception ex) { logError = "registro: " + ex.Message; }
			}
		}

		/// <summary>Cobertura de esta carga: la usa mnq.ps1 footprint para contrastar con los ticks del disco.</summary>
		private void WriteStatusFile()
		{
			if (statusPath == null || series == null)
				return;
			try
			{
				lastStatusUtc = DateTime.UtcNow;
				var sb = new StringBuilder();
				lock (footSync)
				{
					FootprintSeries d = series;
					Func<DateTime, string> utc = t =>
					{
						if (t == DateTime.MinValue) return "";
						bool a, i;
						return TimeConv.IsoUtc(TimeConv.ToUtc(t, ntTz, out a, out i));
					};
					sb.Append("version=" + FootVersion + "\r\nregla=" + FootprintSeries.RuleVersion + "\r\ninstrumento=" + Instrument.FullName + "\r\nserie_principal=" + primaryLabel);
					sb.Append("\r\nhistorico=" + (ShowHistory ? "1" : "0") + "\r\nnt_tz=" + ntTz.Id);
					sb.Append("\r\nprimer_tick_utc=" + utc(d.FirstTime) + "\r\nultimo_tick_utc=" + utc(d.LastTime) + "\r\nultimo_historico_utc=" + utc(d.LastHistTime) + "\r\nprimer_vivo_utc=" + utc(d.FirstRtTime));
					sb.Append("\r\neventos=" + d.Events.ToString(Inv) + "\r\neventos_historicos=" + d.HistEvents.ToString(Inv) + "\r\neventos_vivo=" + d.RtEvents.ToString(Inv)
						+ "\r\neventos_invalidos=" + d.InvalidEvents.ToString(Inv) + "\r\nhistorico_salteado=" + d.SkippedHistory.ToString(Inv)
						+ "\r\nindices_repetidos=" + d.Repeated.ToString(Inv) + "\r\nsaltos_de_indice=" + d.IndexGaps.ToString(Inv));
					sb.Append("\r\nvelas_con_huella=" + d.BarsWithData.ToString(Inv) + "\r\ncontratos=" + d.Volume.ToString(Inv) + "\r\nventas=" + d.BidVolume.ToString(Inv)
						+ "\r\ncompras=" + d.AskVolume.ToString(Inv) + "\r\nsin_lado=" + d.NeutralVolume.ToString(Inv) + "\r\neventos_con_bidask_sintetico=" + d.SyntheticEvents.ToString(Inv));
					sb.Append("\r\nsigma_igual_volumen_de_la_vela=" + volumeEqual.ToString(Inv) + "/" + volumeChecked.ToString(Inv));
					sb.Append("\r\nescrito_utc=" + TimeConv.IsoUtc(lastStatusUtc) + "\r\nerror=" + (lastError ?? "") + "\r\n");
				}
				lock (logSync)
				{
					if (!logLock.Held)
						return;
					File.WriteAllText(statusPath, sb.ToString(), new UTF8Encoding(false));
				}
			}
			catch (Exception ex)
			{
				logError = "estado: " + ex.Message;
			}
		}

		/// <summary>
		/// Reescribe el registro de zonas (todas, con su vida hasta este momento) y su estado, con la cobertura de ticks de ese mismo
		/// instante: mnq.ps1 footprint lo contrasta con los ticks del disco. Una sola instancia escribe cada archivo.
		/// </summary>
		private void WriteZoneFile()
		{
			if (zoneLogPath == null || zones == null || series == null)
				return;
			try
			{
				var sb = new StringBuilder();
				var st = new StringBuilder();
				sb.Append(ZoneCsv.Header).Append("\r\n");
				lock (footSync)
				{
					int cerca = 0, alejadas = 0, probadas = 0;
					foreach (VolumeZone z in zones.Zones)
					{
						sb.Append(ZoneCsv.Format(z, clock, ntTz, tickSize)).Append("\r\n");
						if (z.State == ZoneState.Cerca) cerca++; else if (z.State == ZoneState.Alejada) alejadas++; else probadas++;
					}
					FootprintSeries d = series;
					Func<DateTime, string> utc = t =>
					{
						if (t == DateTime.MinValue) return "";
						bool a, i;
						return TimeConv.IsoUtc(TimeConv.ToUtc(t, ntTz, out a, out i));
					};
					st.Append("version=" + FootVersion + "\r\nregla=" + ZoneTracker.RuleVersion + "\r\ninstrumento=" + Instrument.FullName + "\r\nserie_principal=" + primaryLabel);
					st.Append("\r\nminutos=" + zones.Minutes.ToString(Inv) + "\r\nticks_por_fila=" + zones.RowTicks.ToString(Inv) + "\r\nminimo_contratos=" + zones.MinVolume.ToString(Inv)
						+ "\r\nminimo_diferencia=" + zones.MinDelta.ToString(Inv));
					st.Append("\r\nhistorico=" + (ShowHistory ? "1" : "0") + "\r\nnt_tz=" + ntTz.Id);
					st.Append("\r\nprimer_tick_utc=" + utc(d.FirstTime) + "\r\nultimo_tick_utc=" + utc(d.LastTime) + "\r\nultimo_historico_utc=" + utc(d.LastHistTime) + "\r\nprimer_vivo_utc=" + utc(d.FirstRtTime));
					st.Append("\r\neventos=" + d.Events.ToString(Inv) + "\r\neventos_historicos=" + d.HistEvents.ToString(Inv) + "\r\neventos_vivo=" + d.RtEvents.ToString(Inv)
						+ "\r\neventos_invalidos=" + d.InvalidEvents.ToString(Inv) + "\r\nindices_repetidos=" + d.Repeated.ToString(Inv) + "\r\nsaltos_de_indice=" + d.IndexGaps.ToString(Inv)
						+ "\r\neventos_con_bidask_sintetico=" + d.SyntheticEvents.ToString(Inv));
					st.Append("\r\nventanas_cerradas=" + zones.Windows.ToString(Inv) + "\r\neventos_con_hora_que_retrocede=" + zones.Backwards.ToString(Inv) + "\r\nzonas=" + zones.Zones.Count.ToString(Inv)
						+ "\r\nzonas_cerca=" + cerca.ToString(Inv) + "\r\nzonas_alejadas=" + alejadas.ToString(Inv) + "\r\nzonas_probadas=" + probadas.ToString(Inv));
					// Las zonas que quedan a la vista en este mismo instante (sin las que se están formando): mnq.ps1 footprint las vuelve a calcular con el registro.
					int top = ZoneTopPerSession, keep = ZoneKeepMinutes;
					var shown = new List<string>();
					if (top > 0)
						foreach (VolumeZone z in ZoneSelect.Pick(ZoneSelect.Candidates(zones.Zones, zones.LastWindowClose, keep), null, top, zoneSessionOf))
							shown.Add(z.Number.ToString(Inv));
					st.Append("\r\ndestacadas_regla=" + ZoneSelect.RuleVersion + "\r\ndestacadas_por_sesion=" + top.ToString(Inv) + "\r\ndestacadas_minutos=" + keep.ToString(Inv)
						+ "\r\ndestacadas_al=" + (zones.LastWindowClose == DateTime.MinValue ? "" : TimeConv.Iso(zones.LastWindowClose)) + "\r\ndestacadas=" + string.Join(";", shown));
					st.Append("\r\nescrito_utc=" + TimeConv.IsoUtc(DateTime.UtcNow) + "\r\nerror=" + (lastError ?? "") + "\r\n");
				}
				lock (logSync)
				{
					if (!zoneLock.Held && !zoneLock.TryAcquire(zoneLogPath + ".lock"))
					{
						zoneTakenByOther = true;
						return;
					}
					zoneTakenByOther = false;
					string tmp = zoneLogPath + ".tmp";
					File.WriteAllText(tmp, sb.ToString(), new UTF8Encoding(false));
					if (File.Exists(zoneLogPath)) File.Replace(tmp, zoneLogPath, null);
					else File.Move(tmp, zoneLogPath);
					File.WriteAllText(zoneStatusPath, st.ToString(), new UTF8Encoding(false));
					zoneFileWritten = true;
					zoneLogError = null;
				}
			}
			catch (Exception ex)
			{
				zoneLogError = "zonas: " + ex.Message;
			}
		}
		#endregion

		#region Dibujo (hilo de la gráfica)
		protected override void OnRender(ChartControl chartControl, ChartScale chartScale)
		{
			base.OnRender(chartControl, chartScale);
			if (IsInHitTest || series == null || ChartBars == null || ChartPanel == null || RenderTarget == null)
				return;
			try
			{
				if (ReadingView && ShowCells && mousePanel == null && !mouseFailed)
				{
					try { AttachMouse(ChartPanel); }
					catch (Exception) { mouseFailed = true; }      // sin ratón la vista se dibuja igual, sin el detalle de la fila
				}
				RenderFootprint(chartControl, chartScale);
				renderError = null;
			}
			catch (Exception ex)
			{
				renderError = ex.Message;
			}
		}

		private void ClearTextCache()
		{
			foreach (CellText[] arr in textCache.Values)
				foreach (CellText c in arr)
					if (c != null && c.Layout != null) c.Layout.Dispose();
			textCache.Clear();
		}

		private static int Digits(long v)
		{
			int n = 1;
			while (v >= 10) { v /= 10; n++; }
			return n;
		}

		private void RenderFootprint(ChartControl cc, ChartScale scale)
		{
			NinjaTrader.Data.Bars bars = ChartBars.Bars;
			int from = ChartBars.FromIndex, to = ChartBars.ToIndex;
			if (bars == null || bars.Count == 0 || to < 0 || from > to)
				return;
			float left = ChartPanel.X, top = ChartPanel.Y, width = ChartPanel.W, height = ChartPanel.H;
			float right = left + width, bottom = top + height;
			double range = scale.MaxValue - scale.MinValue;
			if (width < 50 || height < 50 || !(range > 0))
				return;
			if (from < 0) from = 0;

			if (cellFormat == null)
			{
				// SimpleFont mide en puntos; DirectWrite en 1/96 de pulgada.
				cellFormat = new SharpDX.DirectWrite.TextFormat(Core.Globals.DirectWriteFactory, "Consolas", FontSize * 96f / 72f) { WordWrapping = SharpDX.DirectWrite.WordWrapping.NoWrap };
				smallFormat = new SharpDX.DirectWrite.TextFormat(Core.Globals.DirectWriteFactory, "Consolas", FontSize * 96f / 72f * 0.92f) { WordWrapping = SharpDX.DirectWrite.WordWrapping.NoWrap };
				panelFormat = new SharpDX.DirectWrite.TextFormat(Core.Globals.DirectWriteFactory, "Consolas", PanelFontSize * 96f / 72f);
			}
			geoValid = false;
			if (ReadingView && bidFormat == null)
				CreateViewResources();
			float fontPx = cellFormat.FontSize, charW = fontPx * 0.56f;
			double pxPerTick = height / (range / tickSize);
			float barDistance = (float)cc.Properties.BarDistance, paintW = cc.GetBarPaintWidth(ChartBars);
			float cellW = barDistance - paintW - 4f;

			// ¿Entran los números? Depende del ancho de la celda y de la cifra más larga de las velas visibles.
			int rowTicks = RowTicks > 0 ? RowTicks : FootText.AutoRowTicks(pxPerTick, fontPx + 3f);
			double ratio = ImbalanceRatio;
			long minVol = ImbalanceMinVolume;
			int maxChars = 3;
			string panelText;
			drawList.Clear();
			zoneDraw.Clear();
			lock (footSync)
			{
				if (zones != null)
					CollectZones(bars, from, to, scale);
				for (int pass = 0; pass < (ShowCells ? 2 : 0); pass++)
				{
					drawList.Clear();
					maxChars = 3;
					scanBidDigits = scanAskDigits = 1;
					scanMaxTotal = scanMaxAbsDelta = scanMaxBarVolume = 0;
					for (int i = Math.Max(from, series.FirstBar < 0 ? int.MaxValue : series.FirstBar); i <= to + 1 && i <= series.LastBar; i++)
					{
						FootprintBar b = series.Get(i);
						if (b == null || b.IsEmpty) continue;
						FootRows r = b.Rows(rowTicks, ratio, minVol);
						long mb = 0, ma = 0;
						for (int k = 0; k < r.Count; k++) { if (r.Bid[k] > mb) mb = r.Bid[k]; if (r.Ask[k] > ma) ma = r.Ask[k]; }
						int chars = Digits(mb) + 1 + Digits(ma);
						if (chars > maxChars) maxChars = chars;
						drawList.Add(new DrawItem { Index = i, Rows = r, Total = b.Total, Delta = b.Delta, Forming = i >= series.LastBar });
						if (ReadingView || VolumeCheck)
							ScanItem(drawList[drawList.Count - 1], bars, i, mb, ma);
					}
					bool fits = cellW >= maxChars * charW + 6f;
					if (fits || RowTicks > 0 || pass == 1 || ReadingView)      // la vista de lectura no afina las filas por su cuenta: avisa que falta ancho
						break;
					// Sin lugar para los números se dibujan solo los colores: las filas pueden ser más finas (4 px alcanzan).
					int fine = FootText.AutoRowTicks(pxPerTick, 4);
					if (fine == rowTicks)
						break;
					rowTicks = fine;
				}
				if (ReadingView || VolumeCheck)
					PrepareView(bars, to, rowTicks, cellW, barDistance, (float)(rowTicks * pxPerTick), fontPx);
				panelText = InfoPanel == MnqPanelMode.Oculto ? null : PanelText(bars, from, to, rowTicks, cellW, maxChars * charW + 6f, barDistance, paintW);
			}
			bool numbers = cellW >= maxChars * charW + 6f && rowTicks * pxPerTick >= fontPx + 1f;
			bool cells = ShowCells && cellW >= 5f && rowTicks * pxPerTick >= 1.5;
			float rowH = (float)(rowTicks * pxPerTick);
			if (textCache.Count > MaxCachedBars)
				ClearTextCache();

			var brushes = new List<SharpDX.Direct2D1.SolidColorBrush>();
			Func<SharpDX.Color4, float, SharpDX.Direct2D1.SolidColorBrush> mk = (c, a) =>
			{
				var x = new SharpDX.Direct2D1.SolidColorBrush(RenderTarget, new SharpDX.Color4(c.Red, c.Green, c.Blue, c.Alpha * a));
				brushes.Add(x);
				return x;
			};
			SharpDX.Direct2D1.AntialiasMode oldMode = RenderTarget.AntialiasMode;
			try
			{
				RenderTarget.AntialiasMode = SharpDX.Direct2D1.AntialiasMode.Aliased;
				SharpDX.Color4 cText = ToColor4(cc.Properties.ChartText, new SharpDX.Color4(1f, 1f, 1f, 1f));
				var black = new SharpDX.Color4(0f, 0f, 0f, 1f);
				float maxA = Math.Max(0.15f, MaxOpacity / 100f), minA = Math.Min(0.10f, maxA);
				var buy = new SharpDX.Direct2D1.SolidColorBrush[ShadeLevels];
				var sell = new SharpDX.Direct2D1.SolidColorBrush[ShadeLevels];
				for (int s = 0; s < ShadeLevels; s++)
				{
					float a = minA + (maxA - minA) * s / (ShadeLevels - 1);
					buy[s] = mk(cBuy, a);
					sell[s] = mk(cSell, a);
				}
				SharpDX.Direct2D1.SolidColorBrush flat = mk(cText, 0.10f), textFg = mk(cText, 1f), dim = mk(cText, 0.75f), outline = mk(cText, 0.95f);
				SharpDX.Direct2D1.SolidColorBrush imbBuy = mk(cImbBuy, 1f), imbSell = mk(cImbSell, 1f), dark = mk(black, 0.78f), buyText = mk(cBuy, 1f), sellText = mk(cSell, 1f);

				// Las zonas van primero: quedan detrás de las celdas.
				if (zoneDraw.Count > 0)
					RenderZones(cc, scale, bars, mk, textFg, dark, left, top, right, bottom, paintW, barDistance);

				if (cells && ReadingView)
					RenderReading(cc, scale, to, left, top, right, bottom, cellW, barDistance, paintW, rowTicks, rowH, buy, sell, flat, textFg, dim, outline, imbBuy, imbSell, buyText, sellText, mk);
				else if (cells)
					foreach (DrawItem it in drawList)
					{
						if (it.Index > to) continue;                   // vela nueva que la gráfica todavía no muestra
						float xc = cc.GetXByBarIndex(ChartBars, it.Index);
						float x0 = xc + paintW / 2f + 2f;
						if (x0 > right || x0 + cellW < left) continue;
						FootRows r = it.Rows;
						CellText[] cache = null;
						if (numbers && !it.Forming && !textCache.TryGetValue(r, out cache))
						{
							cache = new CellText[r.Count];
							textCache[r] = cache;
						}
						if (numbers && r.Text == null) r.Text = new string[r.Count];
						float lowestY = float.MinValue;
						for (int k = 0; k < r.Count; k++)
						{
							long total = r.Total(k);
							if (total == 0) continue;
							long lowTicks = r.LowTicksOf(k);
							float yBot = scale.GetYByValue((lowTicks - 0.5) * tickSize), yTop = scale.GetYByValue((lowTicks + rowTicks - 0.5) * tickSize);
							if (yBot > lowestY) lowestY = yBot;
							if (yBot < top || yTop > bottom) continue;
							long delta = r.Delta(k);
							SharpDX.Direct2D1.SolidColorBrush fill = flat;
							if (delta != 0 && r.MaxAbsDelta > 0)
							{
								int level = (int)Math.Round((double)Math.Abs(delta) / r.MaxAbsDelta * (ShadeLevels - 1));
								fill = delta > 0 ? buy[level] : sell[level];
							}
							float gap = rowH >= 6f ? 1f : 0f;
							var rect = new SharpDX.RectangleF(x0, yTop + gap / 2f, cellW, Math.Max(1f, yBot - yTop - gap));
							RenderTarget.FillRectangle(rect, fill);
							// Desequilibrios: marca en el borde. Vendedor a la izquierda (del lado de las ventas), comprador a la derecha.
							if (r.BidImbalance[k]) RenderTarget.FillRectangle(new SharpDX.RectangleF(x0, rect.Top, 3f, rect.Height), imbSell);
							if (r.AskImbalance[k]) RenderTarget.FillRectangle(new SharpDX.RectangleF(x0 + cellW - 3f, rect.Top, 3f, rect.Height), imbBuy);
							if (ShowPoc && k == r.PocRow && rowH >= 4f)
								RenderTarget.DrawRectangle(new SharpDX.RectangleF(x0 + 0.5f, rect.Top + 0.5f, cellW - 1f, rect.Height - 1f), outline, 1.5f);
							if (!numbers) continue;
							string text = r.Text[k] ?? (r.Text[k] = FootText.Cell(r.Bid[k], r.Ask[k]));
							if (cache != null)
							{
								CellText ct = cache[k];
								if (ct == null)
								{
									ct = new CellText { Layout = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, text, cellFormat, 400f, 60f) };
									ct.W = ct.Layout.Metrics.Width;
									ct.H = ct.Layout.Metrics.Height;
									cache[k] = ct;
								}
								RenderTarget.DrawTextLayout(new SharpDX.Vector2(x0 + (cellW - ct.W) / 2f, rect.Top + (rect.Height - ct.H) / 2f), ct.Layout, textFg);
							}
							else
								using (var layout = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, text, cellFormat, 400f, 60f))
									RenderTarget.DrawTextLayout(new SharpDX.Vector2(x0 + (cellW - layout.Metrics.Width) / 2f, rect.Top + (rect.Height - layout.Metrics.Height) / 2f), layout, textFg);
						}
						// Σ y Δ debajo de la fila más baja de la vela.
						if (ShowTotals && numbers && lowestY > float.MinValue && lowestY + 2f < bottom)
						{
							DrawCentered(FootText.Sigma(it.Total), smallFormat, x0 + cellW / 2f, lowestY + 3f, dim);
							DrawCentered(FootText.Delta(it.Delta), smallFormat, x0 + cellW / 2f, lowestY + 3f + smallFormat.FontSize * 1.15f, it.Delta > 0 ? buyText : it.Delta < 0 ? sellText : dim);
						}
					}
				if (panelText != null)
					DrawInfoPanel(panelText, textFg, dark, left, top, width, height);
			}
			finally
			{
				RenderTarget.AntialiasMode = oldMode;
				foreach (SharpDX.Direct2D1.SolidColorBrush b in brushes)
					b.Dispose();
			}
		}

		/// <summary>
		/// Copia lo necesario de las zonas que pueden estar en pantalla (por tiempo y por precio). Se llama con footSync tomado: el
		/// hilo de datos cambia el estado de las zonas.
		/// </summary>
		private void CollectZones(NinjaTrader.Data.Bars bars, int from, int to, ChartScale scale)
		{
			int lastBar = Math.Min(to, bars.Count - 1);
			if (lastBar < 0)
				return;
			DateTime tTo = bars.GetTime(lastBar), tFrom = from > 0 && from - 1 < bars.Count ? bars.GetTime(from - 1) : DateTime.MinValue;
			long loTicks = (long)Math.Floor(scale.MinValue / tickSize) - 1, hiTicks = (long)Math.Ceiling(scale.MaxValue / tickSize) + 1;
			List<VolumeZone> all = zones.Zones;
			int top = ZoneTopPerSession;
			if (top > 0)
			{
				// Solo las más grandes de cada sesión entre las que el precio todavía no volvió a tocar (ZS-v0.1). Las candidatas cambian
				// solo al cerrar una ventana; las que se están formando compiten en cada dibujo.
				if (zoneCandidates == null || zoneCandidatesKey != zones.Windows)
				{
					zoneCandidates = ZoneSelect.Candidates(all, zones.LastWindowClose, ZoneKeepMinutes);
					zoneCandidatesKey = zones.Windows;
				}
				List<VolumeZone> picked = ZoneSelect.Pick(zoneCandidates, zones.FormingZones(), top, zoneSessionOf);
				zonesShown = picked.Count;
				foreach (VolumeZone z in picked)
				{
					if (z.WindowClose > tTo && lastBar < bars.Count - 1) continue;              // nació después de lo que se ve
					if (z.State == ZoneState.Probada && z.TestClose <= tFrom) continue;
					if (z.HighTicks < loTicks || z.LowTicks > hiTicks) continue;
					zoneDraw.Add(new ZoneDraw { Low = z.LowTicks, High = z.HighTicks, Total = z.Total, Delta = z.Delta, Side = z.Side, State = z.State, Close = z.WindowClose, Test = z.TestClose,
						Forming = z.Forming });
				}
				return;
			}
			zonesShown = -1;
			bool tested = ShowTestedZones;
			for (int i = all.Count - 1; i >= 0; i--)           // de la más nueva a la más vieja: las etiquetas de las nuevas tienen prioridad
			{
				VolumeZone z = all[i];
				if (z.WindowClose > tTo && lastBar < bars.Count - 1) continue;              // nació después de lo que se ve
				if (z.State == ZoneState.Probada && (!tested || z.TestClose <= tFrom)) continue;
				if (z.HighTicks < loTicks || z.LowTicks > hiTicks) continue;
				zoneDraw.Add(new ZoneDraw { Low = z.LowTicks, High = z.HighTicks, Total = z.Total, Delta = z.Delta, Side = z.Side, State = z.State, Close = z.WindowClose, Test = z.TestClose });
				if (zoneDraw.Count >= 2000) break;
			}
			if (lastBar == bars.Count - 1)
				foreach (VolumeZone z in zones.FormingZones())
				{
					if (z.HighTicks < loTicks || z.LowTicks > hiTicks) continue;
					zoneDraw.Insert(0, new ZoneDraw { Low = z.LowTicks, High = z.HighTicks, Total = z.Total, Delta = z.Delta, Side = z.Side, State = ZoneState.Cerca, Close = z.WindowClose, Forming = true });
				}
		}

		/// <summary>Primera vela que cierra a esa hora o después; bars.Count si todas cierran antes.</summary>
		private static int FirstBarAtOrAfter(NinjaTrader.Data.Bars bars, DateTime t)
		{
			int lo = 0, hi = bars.Count;
			while (lo < hi)
			{
				int mid = (lo + hi) / 2;
				if (bars.GetTime(mid) < t) lo = mid + 1; else hi = mid;
			}
			return lo;
		}

		/// <summary>
		/// Rectángulos de las zonas. Rellena = el precio todavía no volvió a tocarla (llega hasta el borde derecho). Solo contorno =
		/// ya probada (termina en la vela en la que el precio volvió). Color: ámbar si es pareja, el de compras o el de ventas si
		/// predominan.
		/// </summary>
		private void RenderZones(ChartControl cc, ChartScale scale, NinjaTrader.Data.Bars bars, Func<SharpDX.Color4, float, SharpDX.Direct2D1.SolidColorBrush> mk,
			SharpDX.Direct2D1.Brush textFg, SharpDX.Direct2D1.Brush dark, float left, float top, float right, float bottom, float paintW, float barDistance)
		{
			float fillA = Math.Max(0.04f, ZoneOpacity / 100f);
			SharpDX.Color4[] colors = { cZone, cBuy, cSell };
			var fillLive = new SharpDX.Direct2D1.SolidColorBrush[3];
			var fillTested = new SharpDX.Direct2D1.SolidColorBrush[3];
			var edgeLive = new SharpDX.Direct2D1.SolidColorBrush[3];
			var edgeTested = new SharpDX.Direct2D1.SolidColorBrush[3];
			for (int c = 0; c < 3; c++)
			{
				fillLive[c] = mk(colors[c], fillA);
				fillTested[c] = mk(colors[c], fillA * 0.18f);
				edgeLive[c] = mk(colors[c], 0.95f);
				edgeTested[c] = mk(colors[c], 0.40f);
			}
			int count = bars.Count;
			if (count == 0)
				return;
			float lastX = cc.GetXByBarIndex(ChartBars, count - 1);
			Func<int, float> xOf = i => i < count ? cc.GetXByBarIndex(ChartBars, Math.Max(0, i)) : lastX + (i - (count - 1)) * barDistance;
			labelRects.Clear();
			foreach (ZoneDraw z in zoneDraw)
			{
				int i0 = FirstBarAtOrAfter(bars, z.Close);
				bool tested = z.State == ZoneState.Probada;
				float xL = Math.Max(left, xOf(i0) - paintW / 2f);
				float xR = tested ? Math.Min(right, xOf(FirstBarAtOrAfter(bars, z.Test))) : right;
				if (xR < left || xL > right) continue;
				if (xR - xL < 3f) xR = xL + 3f;
				float yTop = scale.GetYByValue((z.High + 0.5) * tickSize), yBot = scale.GetYByValue((z.Low - 0.5) * tickSize);
				if (yBot - yTop < 2f)
				{
					float mid = (yTop + yBot) / 2f;
					yTop = mid - 1f;
					yBot = mid + 1f;
				}
				if (yBot < top || yTop > bottom) continue;
				int c = z.Side == ZoneSide.Compras ? 1 : z.Side == ZoneSide.Ventas ? 2 : 0;
				var rect = new SharpDX.RectangleF(xL, yTop, xR - xL, yBot - yTop);
				RenderTarget.FillRectangle(rect, tested ? fillTested[c] : fillLive[c]);
				if (rect.Height >= 4f)
					RenderTarget.DrawRectangle(new SharpDX.RectangleF(rect.Left + 0.5f, rect.Top + 0.5f, rect.Width - 1f, rect.Height - 1f), tested ? edgeTested[c] : edgeLive[c], z.Forming ? 2f : 1f);
				else if (tested)
					RenderTarget.FillRectangle(rect, edgeTested[c]);
				else
					RenderTarget.FillRectangle(rect, edgeLive[c]);
				if (tested || !ShowZoneLabels) continue;
				// Etiqueta de las zonas sin probar, contra el borde derecho: contratos y, si un lado predomina, la diferencia.
				string text = z.Total.ToString("#,##0", Ar) + (z.Side == ZoneSide.Pareja ? "" : " " + FootText.Delta(z.Delta)) + (z.Forming ? " …" : "");
				using (var layout = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, text, smallFormat, 400f, 60f))
				{
					float w = layout.Metrics.Width, h = layout.Metrics.Height;
					var box = new SharpDX.RectangleF(right - w - 10f, (yTop + yBot) / 2f - h / 2f - 1f, w + 8f, h + 2f);
					if (box.Left < xL + 4f) continue;                 // no entra dentro de la zona
					bool free = box.Top >= top && box.Bottom <= bottom;
					foreach (SharpDX.RectangleF used in labelRects)
						if (free && box.Top < used.Bottom && box.Bottom > used.Top) free = false;
					if (!free) continue;
					labelRects.Add(box);
					RenderTarget.FillRectangle(box, dark);
					RenderTarget.DrawTextLayout(new SharpDX.Vector2(box.Left + 4f, box.Top + 1f), layout, c == 0 ? textFg : edgeLive[c]);
				}
			}
		}

		/// <summary>Texto centrado en x, con el borde superior en y.</summary>
		private void DrawCentered(string text, SharpDX.DirectWrite.TextFormat format, float x, float y, SharpDX.Direct2D1.Brush fg)
		{
			using (var layout = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, text, format, 400f, 60f))
				RenderTarget.DrawTextLayout(new SharpDX.Vector2(x - layout.Metrics.Width / 2f, y), layout, fg);
		}

		private void DrawInfoPanel(string text, SharpDX.Direct2D1.Brush fg, SharpDX.Direct2D1.Brush bg, float left, float top, float width, float height)
		{
			float maxW = InfoPanel == MnqPanelMode.Compacto ? Math.Max(280f, width * 0.5f - 24f) : width - 24f;
			using (var layout = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, text, panelFormat, Math.Max(120f, Math.Min(maxW, width - 24f)), height))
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

		/// <summary>Texto del panel. Se llama con footSync tomado (lee contadores que escribe el hilo de datos).</summary>
		private string PanelText(NinjaTrader.Data.Bars bars, int from, int to, int rowTicks, float cellW, float neededW, float barDistance, float paintW)
		{
			FootprintSeries d = series;
			var lines = new List<string>();
			bool full = InfoPanel == MnqPanelMode.Completo;     // Compacto: solo los avisos; qué es cada cosa, en Completo
			string rowLabel = rowTicks == 1 ? "1 tick" : rowTicks.ToString(Inv) + " ticks (" + (rowTicks * tickSize).ToString("0.##", Ar) + " pts)";
			if (ShowCells && ReadingView && viewLegend != null)
				lines.Add(viewLegend);                          // en la vista de lectura, qué es cada cosa y los umbrales activos van siempre
			else if (ShowCells && full)
				lines.Add("Huella: ventas x compras · filas de " + rowLabel + (RowTicks > 0 ? "" : ", automático") + " · recuadro = más volumen · borde cian/rosa = desequilibrio");
			if (zones != null && full)
			{
				string band = (zones.RowTicks * tickSize).ToString("0.##", Ar) + (zones.RowTicks * tickSize == 1 ? " punto" : " puntos");
				lines.Add("Zonas: " + band + " con " + zones.MinVolume.ToString("#,##0", Ar) + " contratos o más" + (zones.MinDelta > 0 ? " y diferencia de " + zones.MinDelta.ToString("#,##0", Ar) + " o más" : "")
					+ " en " + (zones.Minutes == 1 ? "1 minuto" : zones.Minutes.ToString(Inv) + " minutos") + " · " + zones.Zones.Count.ToString("#,##0", Ar) + " cargadas, " + zones.LiveCount.ToString("#,##0", Ar)
					+ " sin probar"
					+ (zonesShown >= 0
						? " · a la vista " + zonesShown.ToString(Inv) + ": las " + ZoneTopPerSession.ToString(Inv) + " más grandes de cada sesión a las que el precio todavía no volvió"
							+ (ZoneKeepMinutes > 0 ? " (contorno = volvió hace menos de " + ZoneKeepMinutes.ToString(Inv) + " min)" : "")
						: " · rellena = el precio todavía no volvió")
					+ " · ámbar = pareja, verde/rojo = predominan compras/ventas");
			}
			var notes = new List<string>();
			if (ShowCells && ReadingView && viewPlan != null)
				notes.AddRange(viewPlan.Notes);                  // falta ancho o alto: se avisa siempre, no solo en Completo
			if (VolumeCheck && volumeNotice != null)
				notes.Add(volumeNotice);
			if (ShowCells && cellW < neededW && full && !ReadingView)
				notes.Add("sin lugar para los números: hay " + Math.Max(0f, cellW).ToString("0", Inv) + " px por vela y hacen falta " + neededW.ToString("0", Inv)
					+ ". Separá las velas (arrastrá el eje de tiempo) hasta unos " + (neededW + paintW + 4f).ToString("0", Inv) + " px entre una y otra (ahora " + barDistance.ToString("0", Inv) + ")");
			if (!ShowHistory)
				notes.Add("histórico desactivado: solo velas en vivo");
			if (d.Events == 0)
				notes.Add(ShowHistory ? "sin ticks individuales todavía" : "esperando el primer evento en vivo");
			else if (from < bars.Count && bars.GetTime(from) <= d.FirstTime)
				notes.Add("sin ticks antes del " + d.FirstTime.ToString("dd/MM HH:mm", Inv) + " (hora de NinjaTrader): las velas anteriores no tienen huella");
			if (d.Synthetic.IsSynthetic)
				notes.Add("bid/ask sintético: el volumen queda sin lado");
			if (d.IndexGaps > 0)
				notes.Add("saltos en la serie de ticks: " + d.IndexGaps.ToString(Inv));
			string err = lastError ?? renderError ?? logError ?? zoneLogError;
			if (err != null)
				notes.Add("error: " + err);
			if (notes.Count > 0)
				lines.Add("Aviso: " + string.Join(" · ", notes));
			if (logTakenByOther || zoneTakenByOther)
				lines.Add(!full ? "Hay otra MNQFootprint igual (en esta u otra gráfica): esta solo dibuja"
					: (logTakenByOther ? "Registro: lo escribe otra gráfica con este instrumento y estas velas (esta dibuja igual, pero no toca el CSV)" : "")
					+ (logTakenByOther && zoneTakenByOther ? Environment.NewLine : "")
					+ (zoneTakenByOther ? "Registro de zonas: lo escribe otra gráfica con este instrumento y estos parámetros (esta dibuja igual)" : ""));
			if (InfoPanel == MnqPanelMode.Completo)
			{
				lines.Add("Eventos: " + d.HistEvents.ToString("#,##0", Ar) + " históricos + " + d.RtEvents.ToString("#,##0", Ar) + " en vivo · velas con huella " + d.BarsWithData.ToString("#,##0", Ar)
					+ " · índices repetidos ignorados " + d.Repeated.ToString(Inv));
				if (d.Volume > 0)
					lines.Add("Contratos: " + d.Volume.ToString("#,##0", Ar) + " · ventas " + (100.0 * d.BidVolume / d.Volume).ToString("0.0", Ar) + " % · compras " + (100.0 * d.AskVolume / d.Volume).ToString("0.0", Ar)
						+ " % · sin lado " + (100.0 * d.NeutralVolume / d.Volume).ToString("0.00", Ar) + " %");
				lines.Add("Σ de la huella = volumen de la vela: " + (volumeChecked == 0 ? "todavía sin velas cerradas en el registro" : volumeEqual.ToString("#,##0", Ar) + " de " + volumeChecked.ToString("#,##0", Ar)));
				lines.Add("MNQFootprint v" + FootVersion + " (" + FootprintSeries.RuleVersion + (zones != null ? ", " + ZoneTracker.RuleVersion + (ZoneTopPerSession > 0 ? ", " + ZoneSelect.RuleVersion : "") : "")
					+ (ReadingView ? ", vista " + FootViewRule.ViewVersion : "")
					+ ", observador, sin órdenes)"
					+ (logPath != null ? " · " + Path.GetFileName(logPath) : " · sin registro") + (zoneLogPath != null ? " · " + Path.GetFileName(zoneLogPath) : ""));
			}
			return lines.Count == 0 ? null : string.Join(Environment.NewLine, lines);
		}
		#endregion

		#region Vista de lectura y aviso de volumen (hilo de la gráfica; solo dibujo)
		/// <summary>
		/// Formatos de texto, trazo punteado y medidas del texto de la vista de lectura. Salen de las fábricas globales de DirectWrite
		/// y Direct2D, no del destino de render: se crean una vez y se liberan al terminar el indicador. Los pinceles sí dependen del
		/// destino y se crean y liberan en cada cuadro, igual que en el dibujo de siempre: ninguno sobrevive a un cambio de destino.
		/// </summary>
		private void CreateViewResources()
		{
			float size = FontSize * 96f / 72f;        // SimpleFont mide en puntos; DirectWrite en 1/96 de pulgada (las unidades del destino de render)
			bidFormat = new SharpDX.DirectWrite.TextFormat(Core.Globals.DirectWriteFactory, "Consolas", size)
			{
				WordWrapping = SharpDX.DirectWrite.WordWrapping.NoWrap,
				TextAlignment = SharpDX.DirectWrite.TextAlignment.Trailing,
				ParagraphAlignment = SharpDX.DirectWrite.ParagraphAlignment.Center
			};
			askFormat = new SharpDX.DirectWrite.TextFormat(Core.Globals.DirectWriteFactory, "Consolas", size)
			{
				WordWrapping = SharpDX.DirectWrite.WordWrapping.NoWrap,
				TextAlignment = SharpDX.DirectWrite.TextAlignment.Leading,
				ParagraphAlignment = SharpDX.DirectWrite.ParagraphAlignment.Center
			};
			totalFormat = new SharpDX.DirectWrite.TextFormat(Core.Globals.DirectWriteFactory, "Consolas", size * 0.92f)
			{
				WordWrapping = SharpDX.DirectWrite.WordWrapping.NoWrap,
				TextAlignment = SharpDX.DirectWrite.TextAlignment.Center,
				ParagraphAlignment = SharpDX.DirectWrite.ParagraphAlignment.Center
			};
			// Punteado: tramos del ancho del trazo (3 px pintados, 3 px libres).
			dotStyle = new SharpDX.Direct2D1.StrokeStyle(Core.Globals.D2DFactory,
				new SharpDX.Direct2D1.StrokeStyleProperties
				{
					DashStyle = SharpDX.Direct2D1.DashStyle.Custom, DashCap = SharpDX.Direct2D1.CapStyle.Flat,
					StartCap = SharpDX.Direct2D1.CapStyle.Flat, EndCap = SharpDX.Direct2D1.CapStyle.Flat
				},
				new float[] { 1f, 1f });
			// Medidas con el motor real: el dígito más ancho de cada letra y las piezas de «Σ 14.457», «Δ −1.425» y «vela 14.650».
			var m = new FootTextMetrics();
			for (int d = 0; d <= 9; d++)
			{
				m.CellDigit = Math.Max(m.CellDigit, TextWidth(FootView.Num(d), bidFormat));
				m.TotalDigit = Math.Max(m.TotalDigit, TextWidth(FootView.Num(d), totalFormat));
			}
			m.LabelBid = TextWidth(LabelBid, bidFormat);
			m.LabelAsk = TextWidth(LabelAsk, askFormat);
			m.TotalSeparator = TextWidth(".", totalFormat);
			m.SigmaPrefix = TextWidth("Σ ", totalFormat);
			m.DeltaPrefix = TextWidth("Δ ", totalFormat);
			m.DeltaSign = Math.Max(TextWidth("+", totalFormat), TextWidth("−", totalFormat));
			m.VolumePrefix = TextWidth("vela ", totalFormat);
			using (var layout = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, "Σ 0", totalFormat, 2000f, 200f))
				m.LineHeight = (float)Math.Ceiling(layout.Metrics.Height);
			viewMetrics = m;
		}

		private const string LabelBid = "BID", LabelAsk = "ASK";

		private static float TextWidth(string text, SharpDX.DirectWrite.TextFormat format)
		{
			using (var layout = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, text, format, 2000f, 200f))
				return layout.Metrics.WidthIncludingTrailingWhitespace;
		}

		/// <summary>
		/// Datos de una vela a la vista para la vista de lectura y el aviso: las cifras más largas, los mayores totales y, con el
		/// aviso activo, el volumen de la vela de la gráfica. No procesa ticks ni escribe nada. Se llama con footSync tomado.
		/// </summary>
		private void ScanItem(DrawItem it, NinjaTrader.Data.Bars bars, int index, long maxBid, long maxAsk)
		{
			int db = FootView.Digits(maxBid), da = FootView.Digits(maxAsk);
			if (db > scanBidDigits) scanBidDigits = db;
			if (da > scanAskDigits) scanAskDigits = da;
			if (it.Total > scanMaxTotal) scanMaxTotal = it.Total;
			long ad = Math.Abs(it.Delta);
			if (ad > scanMaxAbsDelta) scanMaxAbsDelta = ad;
			if (!VolumeCheck || index >= bars.Count)
				return;                                   // sin vela en la serie de la gráfica: la comparación queda diferida
			// Cerrada: la gráfica ya tiene una vela posterior y la huella ya recibió eventos de una vela posterior. Las dos series son
			// del mismo instrumento y cada evento se asignó a su vela por la hora (OnTicks): huella y vela están sincronizadas.
			it.Closed = index < bars.Count - 1 && index < series.LastBar;
			it.BarVolume = bars.GetVolume(index);
			it.Check = FootVolumeCheck.Evaluate(it.Closed, true, it.Total, it.BarVolume);
			if (it.BarVolume > scanMaxBarVolume) scanMaxBarVolume = it.BarVolume;
		}

		/// <summary>Regla, plan de espacio y avisos de este cuadro. Se llama con footSync tomado, antes de armar el texto del panel.</summary>
		private void PrepareView(NinjaTrader.Data.Bars bars, int to, int rowTicks, float cellW, float barDistance, float rowH, float fontPx)
		{
			viewLegend = null;
			volumeNotice = null;
			if (ReadingView)
			{
				FootViewRule rule = viewRule;
				if (rule == null || rule.BaseRatio != ImbalanceRatio || rule.MinVolume != ImbalanceMinVolume || rule.DualRequested != ImbalanceDual || rule.HighRatio != ImbalanceHighRatio)
					viewRule = rule = FootViewRule.Resolve(ImbalanceRatio, ImbalanceMinVolume, ImbalanceDual, ImbalanceHighRatio);
				// El plan se vuelve a calcular solo si cambió algo de lo que depende.
				if (viewPlan == null || planCellW != cellW || planSlotW != barDistance || planRowH != rowH || planBidDigits != scanBidDigits || planAskDigits != scanAskDigits
					|| planMaxTotal != scanMaxTotal || planMaxAbsDelta != scanMaxAbsDelta || planMaxBarVolume != scanMaxBarVolume || planTotals != ShowTotals || planVolume != VolumeCheck)
				{
					planCellW = cellW; planSlotW = barDistance; planRowH = rowH; planBidDigits = scanBidDigits; planAskDigits = scanAskDigits;
					planMaxTotal = scanMaxTotal; planMaxAbsDelta = scanMaxAbsDelta; planMaxBarVolume = scanMaxBarVolume; planTotals = ShowTotals; planVolume = VolumeCheck;
					viewPlan = FootLayout.Plan(cellW, barDistance, rowH, fontPx, scanBidDigits, scanAskDigits, scanMaxTotal, scanMaxAbsDelta, ShowTotals, VolumeCheck, scanMaxBarVolume, viewMetrics);
				}
				if (legendText == null || !object.ReferenceEquals(legendRule, rule) || legendRowTicks != rowTicks)
				{
					legendRule = rule;
					legendRowTicks = rowTicks;
					legendText = FootView.Legend(rule, rowTicks, RowTicks <= 0, tickSize);
				}
				viewLegend = legendText;
			}
			if (!VolumeCheck)
				return;
			int found = 0;
			DrawItem last = null;
			foreach (DrawItem it in drawList)
			{
				if (it.Index > to || it.Check != FootVolumeState.Revisar) continue;
				found++;
				if (last == null || it.Index > last.Index) last = it;
			}
			if (last == null)
			{
				noticeIndex = -1;
				return;
			}
			if (volumeNoticeText == null || noticeIndex != last.Index || noticeTotal != last.Total || noticeBarVolume != last.BarVolume || noticeOthers != found - 1)
			{
				noticeIndex = last.Index; noticeTotal = last.Total; noticeBarVolume = last.BarVolume; noticeOthers = found - 1;
				volumeNoticeText = FootVolumeCheck.Notice(bars.GetTime(last.Index), last.Total, last.BarVolume, found - 1);
			}
			volumeNotice = volumeNoticeText;
		}

		/// <summary>Textos de Σ, Δ y del aviso de una vela: se arman una vez y se rehacen solo si cambió el número.</summary>
		private TotalsText TotalsOf(DrawItem it)
		{
			TotalsText t;
			if (!totalsCache.TryGetValue(it.Index, out t))
			{
				if (totalsCache.Count > MaxCachedBars) totalsCache.Clear();
				t = new TotalsText { Total = long.MinValue };
				totalsCache[it.Index] = t;
			}
			if (t.Total != it.Total || t.Delta != it.Delta || t.Sigma == null)
			{
				t.Total = it.Total;
				t.Delta = it.Delta;
				t.Sigma = FootText.Sigma(it.Total);
				t.DeltaText = FootText.Delta(it.Delta);
			}
			if (it.Check == FootVolumeState.Revisar && (t.BarLine == null || t.BarVolume != it.BarVolume))
			{
				t.BarVolume = it.BarVolume;
				t.BarLine = FootVolumeCheck.BarLine(it.BarVolume);
			}
			return t;
		}

		/// <summary>
		/// Celdas de la vista de lectura. Usa las mismas filas (FootRows) y los mismos pinceles de fondo que el dibujo de siempre;
		/// lo que cambia es cómo se ponen los números, los bordes de la diagonal y dónde van Σ y Δ. Sin recursos por celda: los
		/// textos de los números salen de una tabla, los formatos son tres y los pinceles son los del cuadro.
		/// </summary>
		private void RenderReading(ChartControl cc, ChartScale scale, int to, float left, float top, float right, float bottom, float cellW, float barDistance, float paintW,
			int rowTicks, float rowH, SharpDX.Direct2D1.SolidColorBrush[] buy, SharpDX.Direct2D1.SolidColorBrush[] sell, SharpDX.Direct2D1.SolidColorBrush flat,
			SharpDX.Direct2D1.SolidColorBrush textFg, SharpDX.Direct2D1.SolidColorBrush dim, SharpDX.Direct2D1.SolidColorBrush outline, SharpDX.Direct2D1.SolidColorBrush imbBuy,
			SharpDX.Direct2D1.SolidColorBrush imbSell, SharpDX.Direct2D1.SolidColorBrush buyText, SharpDX.Direct2D1.SolidColorBrush sellText,
			Func<SharpDX.Color4, float, SharpDX.Direct2D1.SolidColorBrush> mk)
		{
			FootPlan plan = viewPlan;
			FootViewRule rule = viewRule;
			if (plan == null || rule == null || bidFormat == null)
				return;
			SharpDX.Color4 cBack = ToColor4(cc.Properties.ChartBackground, new SharpDX.Color4(0f, 0f, 0f, 1f));
			SharpDX.Color4 cText = ToColor4(cc.Properties.ChartText, new SharpDX.Color4(1f, 1f, 1f, 1f));
			SharpDX.Direct2D1.SolidColorBrush back = mk(cBack, 0.86f), divider = mk(cText, 0.45f), warn = mk(new SharpDX.Color4(1f, 0.76f, 0f, 1f), 1f);
			bool numbers = plan.Numbers, totals = plan.Totals && ShowTotals;
			float half = plan.Half, lineH = viewMetrics.LineHeight;
			float stripTop = bottom - plan.StripHeight;               // franja propia de Σ, Δ y el aviso: siempre dentro del panel
			float bodyBottom = totals ? stripTop : bottom;
			bool mouse = mouseInside;
			int mx = mouseX, my = mouseY;
			FootRows overRows = null;
			int overRow = -1;
			bool first = true;
			foreach (DrawItem it in drawList)
			{
				if (it.Index > to) continue;                           // vela nueva que la gráfica todavía no muestra
				float xc = cc.GetXByBarIndex(ChartBars, it.Index);
				float x0 = xc + paintW / 2f + 2f;
				if (x0 > right || x0 + cellW < left) continue;
				if (first)
				{
					// Geometría para el ratón: con ella sabe si el puntero cambió de celda sin pedir un redibujo de más.
					first = false;
					geoX0 = x0; geoStep = barDistance; geoCellW = cellW; geoTop = top; geoHeight = bottom - top; geoRight = right;
					geoMax = scale.MaxValue; geoRange = scale.MaxValue - scale.MinValue; geoRowTicks = rowTicks;
					geoValid = true;
				}
				FootRows r = it.Rows;
				float mid = x0 + half;                                 // divisor fijo: Bid a la izquierda, Ask a la derecha
				float highY = float.MaxValue, lowY = float.MinValue;
				for (int k = 0; k < r.Count; k++)
				{
					long total = r.Total(k);
					long lowTicks = r.LowTicksOf(k);
					float yBot = scale.GetYByValue((lowTicks - 0.5) * tickSize), yTop = scale.GetYByValue((lowTicks + rowTicks - 0.5) * tickSize);
					if (yTop < highY) highY = yTop;
					if (yBot > lowY) lowY = yBot;
					if (yBot < top || yTop > bodyBottom) continue;
					if (mouse && overRows == null && mx >= x0 && mx < x0 + cellW && my >= yTop && my < yBot)
					{
						overRows = r;
						overRow = k;
					}
					if (total == 0) continue;
					long delta = r.Delta(k);
					int level = FootView.ShadeLevel(delta, r.MaxAbsDelta, ShadeLevels);
					float gap = rowH >= 6f ? 1f : 0f;
					var rect = new SharpDX.RectangleF(x0, yTop + gap / 2f, cellW, Math.Max(1f, yBot - yTop - gap));
					RenderTarget.FillRectangle(rect, level < 0 ? flat : (delta > 0 ? buy[level] : sell[level]));
					// Diagonal: venta en el borde izquierdo (del lado del Bid), compra en el derecho (del lado del Ask). Continuo o punteado según el umbral.
					FootMark sellMark = FootView.SellMark(r, k, rule), buyMark = FootView.BuyMark(r, k, rule);
					if (sellMark == FootMark.Continua)
						RenderTarget.FillRectangle(new SharpDX.RectangleF(x0, rect.Top, FootLayout.Border, rect.Height), imbSell);
					else if (sellMark == FootMark.Punteada)
						RenderTarget.DrawLine(new SharpDX.Vector2(x0 + FootLayout.Border / 2f, rect.Top), new SharpDX.Vector2(x0 + FootLayout.Border / 2f, rect.Bottom), imbSell, FootLayout.Border, dotStyle);
					if (buyMark == FootMark.Continua)
						RenderTarget.FillRectangle(new SharpDX.RectangleF(x0 + cellW - FootLayout.Border, rect.Top, FootLayout.Border, rect.Height), imbBuy);
					else if (buyMark == FootMark.Punteada)
						RenderTarget.DrawLine(new SharpDX.Vector2(x0 + cellW - FootLayout.Border / 2f, rect.Top), new SharpDX.Vector2(x0 + cellW - FootLayout.Border / 2f, rect.Bottom), imbBuy, FootLayout.Border, dotStyle);
					// POC de fila de la vela (no el POC de sesión de MNQMapa): recuadro por dentro de los bordes de la diagonal.
					if (ShowPoc && k == r.PocRow && rowH >= 4f)
					{
						if (cellW >= 2f * FootLayout.Border + 9f)
							RenderTarget.DrawRectangle(new SharpDX.RectangleF(x0 + FootLayout.Border + 1.5f, rect.Top + 0.5f, cellW - 2f * FootLayout.Border - 3f, rect.Height - 1f), outline, 1.5f);
						else
							RenderTarget.DrawRectangle(new SharpDX.RectangleF(x0 + 0.5f, rect.Top + 0.5f, cellW - 1f, rect.Height - 1f), outline, 1.5f);      // celda muy angosta: el recuadro de siempre
					}
					if (!numbers) continue;
					// Los valores van siempre en números, enteros, alineados contra el divisor. El cero se escribe atenuado.
					RenderTarget.DrawText(FootView.Num(r.Bid[k]), bidFormat, new SharpDX.RectangleF(x0 + FootLayout.Border, rect.Top, half - FootLayout.Border - FootLayout.Gap, rect.Height), r.Bid[k] > 0 ? textFg : dim);
					RenderTarget.DrawText(FootView.Num(r.Ask[k]), askFormat, new SharpDX.RectangleF(mid + FootLayout.Divider + FootLayout.Gap, rect.Top, half - FootLayout.Border - FootLayout.Gap, rect.Height), r.Ask[k] > 0 ? textFg : dim);
				}
				if (lowY > float.MinValue && rowH >= 4f)
				{
					float y1 = Math.Max(highY, top), y2 = Math.Min(lowY, bodyBottom);
					if (y2 > y1)
						RenderTarget.DrawLine(new SharpDX.Vector2(mid + 0.5f, y1), new SharpDX.Vector2(mid + 0.5f, y2), divider, FootLayout.Divider);
					if (plan.Labels && highY < bodyBottom)
					{
						// Rótulos sobre la fila más alta de la vela; si no hay lugar arriba, pegados al borde superior del panel.
						float ly = Math.Max(top + 1f, highY - lineH - 1f);
						RenderTarget.DrawText(LabelBid, bidFormat, new SharpDX.RectangleF(x0 + FootLayout.Border, ly, half - FootLayout.Border - FootLayout.Gap, lineH), dim);
						RenderTarget.DrawText(LabelAsk, askFormat, new SharpDX.RectangleF(mid + FootLayout.Divider + FootLayout.Gap, ly, half - FootLayout.Border - FootLayout.Gap, lineH), dim);
					}
				}
				if (totals)
				{
					// Σ (volumen de la huella) y Δ de la vela en su franja, con o sin números en las celdas. Valores enteros, sin recortar.
					float w = barDistance - FootLayout.StripPad, bx = x0 + cellW / 2f - w / 2f;
					TotalsText t = TotalsOf(it);
					RenderTarget.FillRectangle(new SharpDX.RectangleF(bx, stripTop, w, plan.StripHeight), back);
					RenderTarget.DrawText(t.Sigma, totalFormat, new SharpDX.RectangleF(bx, stripTop + 2f, w, lineH), dim);
					RenderTarget.DrawText(t.DeltaText, totalFormat, new SharpDX.RectangleF(bx, stripTop + 2f + lineH, w, lineH), it.Delta > 0 ? buyText : it.Delta < 0 ? sellText : dim);
					if (VolumeCheck && it.Check == FootVolumeState.Revisar && t.BarLine != null)
						RenderTarget.DrawText(t.BarLine, totalFormat, new SharpDX.RectangleF(bx, stripTop + 2f + 2f * lineH, w, lineH), warn);
				}
			}
			hoverDrawn = overRows != null;
			if (overRows == null)
				return;
			if (!object.ReferenceEquals(hoverRows, overRows) || hoverRow != overRow || hoverText == null)
			{
				hoverRows = overRows;
				hoverRow = overRow;
				hoverText = FootView.Describe(overRows, overRow, rule, tickSize, RowTicks <= 0);
			}
			DrawHoverBox(hoverText, mx + 16f, my + 16f, textFg, back, divider, left, top, right, bottom);
		}

		/// <summary>Recuadro con el detalle de la fila bajo el cursor, siempre dentro del panel.</summary>
		private void DrawHoverBox(string text, float x, float y, SharpDX.Direct2D1.Brush fg, SharpDX.Direct2D1.Brush bg, SharpDX.Direct2D1.Brush edge, float left, float top, float right, float bottom)
		{
			using (var layout = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, text, panelFormat, Math.Max(160f, right - left - 24f), Math.Max(40f, bottom - top)))
			{
				float w = layout.Metrics.Width, h = layout.Metrics.Height;
				if (x + w + 12f > right) x = Math.Max(left + 6f, x - w - 32f);          // no entra a la derecha del puntero: a la izquierda
				if (y + h + 8f > bottom) y = Math.Max(top + 4f, bottom - h - 8f);
				var box = new SharpDX.RectangleF(x - 5f, y - 3f, w + 10f, h + 6f);
				RenderTarget.FillRectangle(box, bg);
				RenderTarget.DrawRectangle(box, edge, 1f);
				RenderTarget.DrawTextLayout(new SharpDX.Vector2(x, y), layout, fg);
			}
		}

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

		/// <summary>Celda bajo el puntero según la geometría del último cuadro (−1: ninguna). Solo sirve para decidir si hace falta redibujar.</summary>
		private long HoverKey(int x, int y)
		{
			if (!geoValid || geoStep <= 0f || geoHeight <= 0f || geoRange <= 0 || geoRowTicks < 1 || x < geoX0 || x > geoRight || y < geoTop || y > geoTop + geoHeight)
				return -1;
			float dx = x - geoX0;
			int col = (int)(dx / geoStep);
			if (dx - col * geoStep > geoCellW)
				return -1;                                              // entre una celda y la siguiente (sobre la vela)
			double price = geoMax - (y - geoTop) / geoHeight * geoRange;
			long row = (long)Math.Floor((price / tickSize + 0.5) / geoRowTicks);
			return row * 4096L + (col & 4095);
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
				// De unidades de WPF a píxeles del dibujo (acá entra la escala de pantalla), en coordenadas de la gráfica.
				int x = cp.X + ChartingExtensions.ConvertToHorizontalPixels(p.X, cc.PresentationSource);
				int y = cp.Y + ChartingExtensions.ConvertToVerticalPixels(p.Y, cc.PresentationSource);
				mouseX = x;
				mouseY = y;
				mouseInside = true;
				long key = HoverKey(x, y);
				if (key == lastHoverKey)
					return;                                             // sigue en la misma celda, o fuera de todas: no se redibuja la gráfica
				int now = Environment.TickCount;
				if (unchecked(now - lastMouseRefresh) > 40)
				{
					lastMouseRefresh = now;
					lastHoverKey = key;
					ForceRefresh();
				}
			}
			catch (Exception) { }
		}

		private void OnPanelMouseLeave(object sender, System.Windows.Input.MouseEventArgs e)
		{
			mouseInside = false;
			lastHoverKey = -1;
			try
			{
				if (hoverDrawn)
					ForceRefresh();                                     // solo para borrar el recuadro
			}
			catch (Exception) { }
		}
		#endregion

		#region Properties
		[Display(Name = "Mostrar las celdas (ventas x compras)", Description = "No: no dibuja las celdas ni Σ y Δ; quedan solo las zonas de volumen grande. Sirve para ver las zonas en la gráfica de operación, donde las velas están juntas.", GroupName = "1. Huella", Order = 0)]
		public bool ShowCells { get; set; }

		[Range(0, 1000)]
		[Display(Name = "Ticks por fila (0 = automático)", Description = "0: agrupa los precios de a 1, 2, 4, 5, 8, 10... ticks según el zoom, para que siempre entre un renglón de texto. Un número fijo (por ejemplo 4 = 1 punto de MNQ) deja siempre esas filas.", GroupName = "1. Huella", Order = 1)]
		public int RowTicks { get; set; }

		[Display(Name = "Huella del histórico", Description = "Sí: arma también la huella de los días cargados en la gráfica, con los ticks individuales que tenga NinjaTrader. No: solo lo que ocurra en vivo.", GroupName = "1. Huella", Order = 2)]
		public bool ShowHistory { get; set; }

		[Range(0, 100)]
		[Display(Name = "Desequilibrio: razón (0 = no marcar)", Description = "Marca una fila cuando sus compras son al menos esta cantidad de veces las ventas de la fila de abajo (borde derecho, cian), o sus ventas al menos esta cantidad de veces las compras de la fila de arriba (borde izquierdo, rosa). 3 = 300 %, el valor habitual. Es una marca visual, no una señal.", GroupName = "1. Huella", Order = 3)]
		public double ImbalanceRatio { get; set; }

		[Range(0, 100000)]
		[Display(Name = "Desequilibrio: mínimo de contratos", Description = "El lado que domina tiene que tener al menos estos contratos en la fila. Medido el 24/11/2026 (sesión regular, velas de 1 minuto) con razón 3: con mínimo 30 queda marcado alrededor del 2 % de las celdas con filas de 1 tick y del 5 % con filas de 4; con mínimo 10, alrededor del 10 %.", GroupName = "1. Huella", Order = 4)]
		public int ImbalanceMinVolume { get; set; }

		[Display(Name = "Σ y Δ debajo de cada vela", Description = "Σ = contratos de la vela. Δ = compras − ventas.", GroupName = "1. Huella", Order = 5)]
		public bool ShowTotals { get; set; }

		[Display(Name = "Recuadro en el precio con más volumen", GroupName = "1. Huella", Order = 6)]
		public bool ShowPoc { get; set; }

		[Display(Name = "Marcar las zonas de volumen grande", Description = "Rectángulo desde la vela en la que se formó hacia la derecha. Rellena: el precio todavía no volvió a tocarla después de alejarse. Solo contorno: ya volvió (el rectángulo termina ahí). Es un hecho (dónde se negoció mucho en poco tiempo), no una señal.", GroupName = "2. Zonas de volumen grande", Order = 0)]
		public bool ShowZones { get; set; }

		[Range(1, 1000000)]
		[Display(Name = "Mínimo de contratos por fila", Description = "Una fila (por defecto 1 punto) con al menos estos contratos dentro de un minuto de reloj es una fila grande; las contiguas forman una zona. Medido en 15 sesiones regulares (evidencia\\footprint_zonas.txt): 700 es más o menos la fila más cargada de cada cien. Por sesión regular, mediana de zonas: 500 = unas 230 · 600 = 125 · 700 = 55 · 800 = 24 · 1.000 = 4; cambia mucho de un día a otro (con 700, entre 3 y 141).", GroupName = "2. Zonas de volumen grande", Order = 1)]
		public int ZoneMinVolume { get; set; }

		[Range(0, 1000000)]
		[Display(Name = "Mínimo de diferencia compras − ventas (0 = no pedir)", Description = "Si es mayor que 0, la fila además tiene que tener al menos esta diferencia entre compras y ventas (para cualquiera de los dos lados). Las filas grandes casi siempre son parejas: en la sesión regular hay unas 85 filas por día con diferencia de 150 o más, 21 con 200 y 6 con 250. Para marcar solo por diferencia, bajar el mínimo de contratos.", GroupName = "2. Zonas de volumen grande", Order = 2)]
		public int ZoneMinDelta { get; set; }

		[Range(1, 400)]
		[Display(Name = "Ticks por fila de las zonas", Description = "4 = 1 punto de MNQ. Es fijo: no cambia con el zoom, a diferencia de las filas de las celdas.", GroupName = "2. Zonas de volumen grande", Order = 3)]
		public int ZoneRowTicks { get; set; }

		[Range(1, 60)]
		[Display(Name = "Minutos de la ventana", Description = "Las zonas se arman por minuto de reloj (o por tramos de N minutos), sin importar las velas de la gráfica. Los mínimos están medidos con 1 minuto.", GroupName = "2. Zonas de volumen grande", Order = 4)]
		public int ZoneMinutes { get; set; }

		[Range(0, 200)]
		[Display(Name = "Zonas a la vista por sesión (0 = todas)", Description = "Deja a la vista solo las zonas con más contratos de cada sesión (de 18:00 a 17:00 de Nueva York), entre las que el precio todavía no volvió a tocar. Si dos se pisan, queda la más grande. Cuando el precio vuelve a una, su lugar lo toma la siguiente. Con 0 se ven todas, también las ya probadas. No se elige por tamaño entre todas porque las más grandes son las de los primeros minutos de la sesión regular y el precio vuelve a casi todas enseguida. El registro guarda siempre todas.", GroupName = "2. Zonas de volumen grande", Order = 5)]
		public int ZoneTopPerSession { get; set; }

		[Range(0, 1440)]
		[Display(Name = "Minutos a la vista después de probada", Description = "Cuando el precio vuelve a una zona que estaba a la vista, la zona queda como contorno (termina en la vela en la que volvió) durante estos minutos y después deja su lugar. 0 = desaparece al cerrar ese minuto. No se usa si se muestran todas.", GroupName = "2. Zonas de volumen grande", Order = 6)]
		public int ZoneKeepMinutes { get; set; }

		[Display(Name = "Mostrar las zonas ya probadas (solo con todas a la vista)", Description = "Vale cuando «Zonas a la vista por sesión» es 0. Sí: quedan con el contorno, desde donde nacieron hasta la vela en la que el precio volvió. No: desaparecen cuando el precio vuelve.", GroupName = "2. Zonas de volumen grande", Order = 7)]
		public bool ShowTestedZones { get; set; }

		[Display(Name = "Etiqueta con los contratos", Description = "En las zonas sin probar, contra el borde derecho: contratos de la zona y, si un lado predomina (10 % o más), la diferencia.", GroupName = "2. Zonas de volumen grande", Order = 8)]
		public bool ShowZoneLabels { get; set; }

		[Range(4, 100)]
		[Display(Name = "Opacidad del relleno (%)", GroupName = "2. Zonas de volumen grande", Order = 9)]
		public int ZoneOpacity { get; set; }

		[XmlIgnore]
		[Display(Name = "Color: zona pareja", Description = "Cuando compras o ventas predominan se usan los colores de la huella (verde y rojo).", GroupName = "2. Zonas de volumen grande", Order = 10)]
		public Brush ZoneBrush { get; set; }

		[Browsable(false)]
		public string ZoneBrushSerializable { get { return Serialize.BrushToString(ZoneBrush); } set { ZoneBrush = Serialize.StringToBrush(value); } }

		[Range(6, 20)]
		[Display(Name = "Tamaño de los números", GroupName = "3. Aspecto", Order = 1)]
		public int FontSize { get; set; }

		[Range(15, 100)]
		[Display(Name = "Opacidad máxima de la celda (%)", Description = "La celda con la mayor diferencia entre compras y ventas de su vela usa esta opacidad; las demás, menos.", GroupName = "3. Aspecto", Order = 2)]
		public int MaxOpacity { get; set; }

		[XmlIgnore]
		[Display(Name = "Color: más compras que ventas", GroupName = "3. Aspecto", Order = 3)]
		public Brush BuyBrush { get; set; }

		[Browsable(false)]
		public string BuyBrushSerializable { get { return Serialize.BrushToString(BuyBrush); } set { BuyBrush = Serialize.StringToBrush(value); } }

		[XmlIgnore]
		[Display(Name = "Color: más ventas que compras", GroupName = "3. Aspecto", Order = 4)]
		public Brush SellBrush { get; set; }

		[Browsable(false)]
		public string SellBrushSerializable { get { return Serialize.BrushToString(SellBrush); } set { SellBrush = Serialize.StringToBrush(value); } }

		[XmlIgnore]
		[Display(Name = "Color: desequilibrio comprador", GroupName = "3. Aspecto", Order = 5)]
		public Brush ImbalanceBuyBrush { get; set; }

		[Browsable(false)]
		public string ImbalanceBuyBrushSerializable { get { return Serialize.BrushToString(ImbalanceBuyBrush); } set { ImbalanceBuyBrush = Serialize.StringToBrush(value); } }

		[XmlIgnore]
		[Display(Name = "Color: desequilibrio vendedor", GroupName = "3. Aspecto", Order = 6)]
		public Brush ImbalanceSellBrush { get; set; }

		[Browsable(false)]
		public string ImbalanceSellBrushSerializable { get { return Serialize.BrushToString(ImbalanceSellBrush); } set { ImbalanceSellBrush = Serialize.StringToBrush(value); } }

		[Display(Name = "Registrar las velas en evidencia", Description = "Escribe footprint_grafica_<instrumento>_<velas>.csv y su _estado.txt en la carpeta de capturas, para contrastar con mnq.ps1 footprint. Si el indicador está en dos gráficas con el mismo instrumento y las mismas velas, escribe solo una. Con las zonas activas escribe además footprint_zonas_<instrumento>_m<minutos>_f<ticks>_u<contratos>.csv.", GroupName = "4. Detalle", Order = 1)]
		public bool WriteLog { get; set; }

		[Display(Name = "Panel", Description = "Compacto: sin texto de apoyo; solo aparece un panel si hay un aviso (sin ticks, bid/ask sintético, error). Completo: qué muestra cada celda y cada zona, cuánto hay que separar las velas para que entren los números, eventos mirados, reparto de ventas y compras y control contra el volumen de las velas. Oculto: sin texto.", GroupName = "5. Panel", Order = 0)]
		public MnqPanelMode InfoPanel { get; set; }

		[Display(Name = "Posición del panel", GroupName = "5. Panel", Order = 1)]
		public TextPosition PanelPosition { get; set; }

		[Range(8, 24)]
		[Display(Name = "Tamaño de fuente", GroupName = "5. Panel", Order = 2)]
		public int PanelFontSize { get; set; }

		[Display(Name = "Vista de lectura (Bid | Ask)", Description = "No (de fábrica): el dibujo de siempre, «ventas x compras» centrado. Sí: Bid a la izquierda y Ask a la derecha de un divisor fijo, con rótulos; Σ y Δ en una franja propia al pie del panel aunque los números no entren; y, al pasar el cursor por una fila, su base, su rango y la cuenta de cada diagonal. Solo cambia el dibujo: la huella, las zonas y los registros son los mismos. Usa las propiedades de siempre para filas, razón, mínimo, opacidad y tamaño de los números. No afina las filas por su cuenta: si falta ancho, lo avisa.", GroupName = "6. Vista de lectura (prueba)", Order = 0)]
		public bool ReadingView { get; set; }

		[Display(Name = "Diagonal con dos umbrales", Description = "Solo con la vista de lectura. No: todas las marcas con trazo continuo, desde la razón de «Desequilibrio: razón». Sí: las mismas marcas, con trazo punteado desde esa razón hasta menos que el segundo umbral y continuo desde el segundo umbral. Borde izquierdo rosa = ventas; borde derecho celeste = compras. No se activa si el segundo umbral no es mayor que la razón (lo avisa). Con razón 0 no hay bordes. Es una ayuda visual, no una señal.", GroupName = "6. Vista de lectura (prueba)", Order = 1)]
		public bool ImbalanceDual { get; set; }

		[Range(0, 100)]
		[Display(Name = "Segundo umbral de la diagonal", Description = "Solo cambia el trazo (continuo desde este valor). No agrega ni quita marcas: el conjunto es el de «Desequilibrio: razón» y «Desequilibrio: mínimo de contratos». Tiene que ser mayor que la razón. 4 = 400 %.", GroupName = "6. Vista de lectura (prueba)", Order = 2)]
		public double ImbalanceHighRatio { get; set; }

		[Display(Name = "Aviso «Revisar volumen»", Description = "En una vela cerrada, si la suma de la huella (Bid + Ask + sin lado) y el volumen de la vela de la gráfica están los dos y difieren, muestra «Revisar volumen» con los dos valores en el panel y, con la vista de lectura, el volumen de la vela debajo de Σ y Δ. No reemplaza ninguna cifra, no recalcula el delta y no descarta la primera vela. Con la vela abierta o sin alguno de los dos datos, no compara. Necesita las celdas a la vista.", GroupName = "6. Vista de lectura (prueba)", Order = 3)]
		public bool VolumeCheck { get; set; }
		#endregion
	}
}

#region NinjaScript generated code. Neither change nor remove.

namespace NinjaTrader.NinjaScript.Indicators
{
	public partial class Indicator : NinjaTrader.Gui.NinjaScript.IndicatorRenderBase
	{
		private MNQFootprint[] cacheMNQFootprint;
		public MNQFootprint MNQFootprint()
		{
			return MNQFootprint(Input);
		}

		public MNQFootprint MNQFootprint(ISeries<double> input)
		{
			if (cacheMNQFootprint != null)
				for (int idx = 0; idx < cacheMNQFootprint.Length; idx++)
					if (cacheMNQFootprint[idx] != null &&  cacheMNQFootprint[idx].EqualsInput(input))
						return cacheMNQFootprint[idx];
			return CacheIndicator<MNQFootprint>(new MNQFootprint(), input, ref cacheMNQFootprint);
		}
	}
}

namespace NinjaTrader.NinjaScript.MarketAnalyzerColumns
{
	public partial class MarketAnalyzerColumn : MarketAnalyzerColumnBase
	{
		public Indicators.MNQFootprint MNQFootprint()
		{
			return indicator.MNQFootprint(Input);
		}

		public Indicators.MNQFootprint MNQFootprint(ISeries<double> input )
		{
			return indicator.MNQFootprint(input);
		}
	}
}

namespace NinjaTrader.NinjaScript.Strategies
{
	public partial class Strategy : NinjaTrader.Gui.NinjaScript.StrategyRenderBase
	{
		public Indicators.MNQFootprint MNQFootprint()
		{
			return indicator.MNQFootprint(Input);
		}

		public Indicators.MNQFootprint MNQFootprint(ISeries<double> input )
		{
			return indicator.MNQFootprint(input);
		}
	}
}

#endregion
