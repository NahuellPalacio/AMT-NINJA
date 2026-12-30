// MNQDelta - indicador observador del delta y del delta acumulado (NinjaTrader 8).
// NO envía, cancela ni modifica órdenes y NO lee cuentas. Para operativa manual.
//
// Delta = contratos comprados al ask menos contratos vendidos al bid (compras y ventas AGRESIVAS). Delta acumulado = esa diferencia
// sumada evento por evento desde el inicio del tramo: sube cuando los compradores agreden más que los vendedores y baja al revés.
// Se dibuja en su propio panel, debajo del precio, con una línea (acumulado) o con barras (delta de cada vela). Regla DELTA-v0.1,
// en src/DeltaCore.cs: cuándo vuelve a cero, cómo se decide el lado de cada evento y cómo se calcula cada valor.
//
// Fuente única: una serie secundaria de 1 tick (cada evento Last con su bid/ask asociado), la misma regla de lado que usan
// MNQFootprint y MNQBigTrades; sin Tick Replay y sin el paquete Order Flow+ de NinjaTrader. Histórico y vivo salen de la MISMA serie
// y cada evento se identifica por su índice: al recargar o al pasar de histórico a vivo ningún evento se suma dos veces.
//
// Es un dato, no una señal. Que el delta acumulado no acompañe a un máximo o un mínimo del precio (divergencia) NO está
// validado como aviso: se mide aparte (README, «Divergencia — DIV-v1»).
//
// Cada vela cerrada queda en evidencia\delta_grafica_<instrumento>_<velas>.csv (compras, ventas, delta y delta acumulado de
// apertura, máximo, mínimo y cierre), para contrastarla con los ticks del disco: mnq.ps1 delta.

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
using MnqAmt.Delta;
#endregion

// This namespace holds indicators in this folder and is required. Do not change it.
namespace NinjaTrader.NinjaScript.Indicators
{
	/// <summary>Qué dibuja MNQDelta en su panel.</summary>
	public enum MnqDeltaView { Acumulado = 0, PorVela = 1 }

	public class MNQDelta : Indicator
	{
		public const string DeltaVersion = "0.1.2";   // 0.1.1: la línea se corta al empezar un tramo nuevo (dos plots que se alternan); 0.1.2: sin IsValidDataPoint (NinjaTrader no lo permite con el límite de historial predeterminado: el panel quedaba vacío) y un error sale siempre en pantalla
		private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
		private const string WarnTag = "MNQDelta_aviso";

		public override string DisplayName { get { return ViewMode == MnqDeltaView.PorVela ? "Δ por vela" : "Δ acumulado"; } }

		// Hilo de datos
		private SessionClock clock;
		private TimeZoneInfo ntTz;
		private double tickSize;
		private DeltaSeries series;
		private bool playback, quoteReadFailed, halted;
		private int failures, barPtr, formingBar = -1, statusCountdown;
		private long volumeChecked, volumeEqual;
		private string lastError, logError, shownWarning;
		private DateTime lastStatusUtc = DateTime.MinValue;
		private string evidenceDir, logPath, statusPath, primaryLabel = "?";
		private bool logWritten;
		private SimpleFont warnFont;
		private readonly SegmentSplitter splitter = new SegmentSplitter();    // en qué plot va cada vela: los tramos pares en uno y los impares en otro
		private readonly object sync = new object();       // la serie: la escribe el hilo de datos y se lee al fijar los valores
		private readonly object logSync = new object();    // archivos del registro; si hacen falta los dos, primero sync y después este
		private readonly BigLogLock logLock = new BigLogLock();

		private static SolidColorBrush Frozen(byte r, byte g, byte b)
		{
			var x = new SolidColorBrush(System.Windows.Media.Color.FromRgb(r, g, b));
			x.Freeze();
			return x;
		}

		protected override void OnStateChange()
		{
			if (State == State.SetDefaults)
			{
				Description = "Delta y delta acumulado: contratos comprados al ask menos vendidos al bid, sumados evento por evento desde el inicio de cada tramo. Sale de los ticks individuales; no usa el paquete Order Flow+. Es un dato, no una señal.";
				Name = "MNQDelta";
				Calculate = Calculate.OnEachTick;
				IsOverlay = false;
				DisplayInDataBox = true;
				DrawOnPricePanel = false;
				PaintPriceMarkers = true;
				IsSuspendedWhileInactive = false;
				BarsRequiredToPlot = 0;

				ViewMode = MnqDeltaView.Acumulado;
				ResetMode = DeltaReset.AperturaYGlobex;
				BuyBrush = Frozen(0, 168, 84);            // verde: más compras que ventas en la vela
				SellBrush = Frozen(226, 54, 54);          // rojo: más ventas que compras
				WriteLog = true;

				AddPlot(new Stroke(Brushes.DodgerBlue, 2), PlotStyle.Line, "Delta acumulado");
				AddPlot(new Stroke(Brushes.Gray, 3), PlotStyle.Bar, "Delta de la vela");
				AddPlot(new Stroke(Brushes.DodgerBlue, 2), PlotStyle.Line, "Delta acumulado (tramo siguiente)");   // mismo aspecto que el primero: se copia al cargar
				AddLine(new Stroke(Brushes.DimGray, 1), 0, "Cero");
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
					warnFont = new SimpleFont("Consolas", 11);
					try
					{
						Plots[2].Brush = Plots[0].Brush;       // los dos plots de la línea se ven igual: el color se cambia solo en el primero
						Plots[2].Width = Plots[0].Width;
					}
					catch (Exception)
					{
						// Si no se puede copiar, el segundo plot queda con su aspecto predeterminado (mismo azul y ancho): no frena al indicador.
					}
					var newClock = new SessionClock(SessionClock.FindNewYork());
					string defaultDir = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", "captures");
					string configPath = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", CaptureFolder.ConfigFileName);
					string origin;
					evidenceDir = CaptureFolder.Resolve(File.Exists(configPath) ? File.ReadAllText(configPath) : null, defaultDir, Directory.Exists, out origin);
					primaryLabel = BarsArray[0].BarsPeriod.ToString();
					if (WriteLog)
					{
						Directory.CreateDirectory(evidenceDir);
						string baseName = Path.Combine(evidenceDir, "delta_grafica_" + FileName(Instrument.FullName) + "_" + FileName(primaryLabel) + (ResetMode == DeltaReset.SoloGlobex ? "_sesion" : ""));
						logPath = baseName + ".csv";
						statusPath = baseName + "_estado.txt";
					}
					clock = newClock;
					series = new DeltaSeries(tickSize, newClock, ntTz, ResetMode);        // lo último: OnBarUpdate solo actúa con todo listo
				}
				catch (Exception ex)
				{
					lastError = "inicio: " + ex.Message;
				}
			}
			else if (State == State.Transition)
			{
				WriteLogFile();              // terminó el histórico: todas las velas ya cerradas
			}
			else if (State == State.Realtime)
			{
				playback = Connection.PlaybackConnection != null;
				if (!logWritten) WriteLogFile();
			}
			else if (State == State.Terminated)
			{
				if (series != null && logLock.Held) WriteStatusFile();
				lock (logSync)
				{
					logLock.Dispose();
				}
			}
		}

		private static string FileName(string text)
		{
			string s = text.Replace(' ', '_').Replace('#', 'X');
			foreach (char c in Path.GetInvalidFileNameChars())
				s = s.Replace(c, '_');
			return s;
		}

		#region Datos
		protected override void OnBarUpdate()
		{
			if (series == null || halted)
				return;
			try
			{
				if (BarsInProgress == 1)
					OnTicks();
				else if (BarsInProgress == 0)
					SetValues();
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
				// Un error nunca puede dejar el panel vacío sin decir nada: el aviso sale acá, no al final de SetValues (que no se alcanza si falla).
				try
				{
					if (BarsInProgress == 0)
						ShowWarning("MNQDelta: " + lastError);
				}
				catch (Exception)
				{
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
			lock (sync)
			{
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
							quoteReadFailed = true;      // sin bid/ask todo el volumen queda sin lado y el delta sale en cero: el error queda a la vista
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
				}
			}
		}

		/// <summary>Fija el valor de la vela actual de la gráfica con lo que ya procesó la serie de ticks.</summary>
		private void SetValues()
		{
			int idx = CurrentBars[0];
			if (idx < 0)
				return;
			DeltaBar b;
			long close, key;
			bool has;
			string warn;
			lock (sync)
			{
				b = series.Get(idx);
				has = series.TryStateAt(idx, out close, out key);
				warn = WarningText();
			}
			if (ViewMode == MnqDeltaView.Acumulado)
			{
				if (has)
				{
					// Cada tramo va en un plot y el siguiente en el otro: NinjaTrader no dibuja entre un punto con valor y otro sin valor,
					// así que la línea no une el cierre de un tramo con la apertura del siguiente (que sería un salto vertical hasta cero).
					Values[splitter.Plot(idx, key) == 0 ? 0 : 2][0] = close;
				}
			}
			else
			{
				long d = b == null ? 0 : b.Delta;
				Values[1][0] = d;
				PlotBrushes[1][0] = d >= 0 ? BuyBrush : SellBrush;
			}
			ShowWarning(warn);
		}

		/// <summary>Solo avisos: sin ticks, sin bid/ask o con bid/ask sintético. Se llama con sync tomado.</summary>
		private string WarningText()
		{
			if (lastError != null) return "MNQDelta: " + lastError;
			if (series.SyntheticEvents > 0)
				return "MNQDelta: bid/ask sintético en " + series.SyntheticEvents.ToString("#,##0", Inv) + " eventos; esos contratos van sin lado";
			return null;
		}

		private void ShowWarning(string text)
		{
			if (text == shownWarning)
				return;
			shownWarning = text;
			if (text == null)
				RemoveDrawObject(WarnTag);
			else
				Draw.TextFixed(this, WarnTag, text, TextPosition.TopLeft, Brushes.White, warnFont, Brushes.Transparent, Brushes.Black, 75);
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
				return false;
			logWritten = false;
			return true;
		}

		/// <summary>Fila de una vela cerrada, o null si no tiene datos o no está en la serie. Se llama con sync tomado.</summary>
		private string RowOf(NinjaTrader.Data.Bars pb, int index)
		{
			DeltaBar b = series.Get(index);
			if (b == null || b.Trades == 0 || index >= pb.Count)
				return null;
			long barVolume = pb.GetVolume(index);
			if (!b.Logged)
			{
				b.Logged = true;
				volumeChecked++;
				if (barVolume == b.Total) volumeEqual++;
			}
			return DeltaCsv.Format(pb.GetTime(index), b, ResetMode, clock, ntTz, barVolume);
		}

		/// <summary>Reescribe el registro con todas las velas cerradas de esta carga.</summary>
		private void WriteLogFile()
		{
			if (logPath == null || series == null)
				return;
			var sb = new StringBuilder();
			bool owner;
			lock (sync)
			{
				sb.Append(DeltaCsv.Header).Append("\r\n");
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

		/// <summary>Agrega al registro las velas que acaban de cerrarse (todas las anteriores a newBar que falten). Se llama con sync tomado.</summary>
		private void AppendClosed(NinjaTrader.Data.Bars pb, int newBar)
		{
			if (logPath == null)
				return;
			var sb = new StringBuilder();
			for (int i = Math.Max(0, formingBar); i < newBar; i++)
			{
				DeltaBar b = series.Get(i);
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

		/// <summary>Cobertura de esta carga: la usa mnq.ps1 delta para contrastar con los ticks del disco.</summary>
		private void WriteStatusFile()
		{
			if (statusPath == null || series == null)
				return;
			try
			{
				lastStatusUtc = DateTime.UtcNow;
				var sb = new StringBuilder();
				lock (sync)
				{
					DeltaSeries d = series;
					Func<DateTime, string> utc = t =>
					{
						if (t == DateTime.MinValue) return "";
						bool a, i;
						return TimeConv.IsoUtc(TimeConv.ToUtc(t, ntTz, out a, out i));
					};
					sb.Append("version=" + DeltaVersion + "\r\nregla=" + DeltaSeries.RuleVersion + "\r\ninstrumento=" + Instrument.FullName + "\r\nserie_principal=" + primaryLabel);
					sb.Append("\r\nreinicio=" + d.Mode.ToString() + "\r\nnt_tz=" + ntTz.Id);
					sb.Append("\r\nprimer_tick_utc=" + utc(d.FirstTime) + "\r\nultimo_tick_utc=" + utc(d.LastTime) + "\r\nultimo_historico_utc=" + utc(d.LastHistTime) + "\r\nprimer_vivo_utc=" + utc(d.FirstRtTime));
					sb.Append("\r\neventos=" + d.Events.ToString(Inv) + "\r\neventos_historicos=" + d.HistEvents.ToString(Inv) + "\r\neventos_vivo=" + d.RtEvents.ToString(Inv)
						+ "\r\neventos_invalidos=" + d.InvalidEvents.ToString(Inv) + "\r\nhistorico_salteado=" + d.SkippedHistory.ToString(Inv)
						+ "\r\nindices_repetidos=" + d.Repeated.ToString(Inv) + "\r\nsaltos_de_indice=" + d.IndexGaps.ToString(Inv));
					sb.Append("\r\nvelas_con_datos=" + d.BarsWithData.ToString(Inv) + "\r\ncontratos=" + d.Volume.ToString(Inv) + "\r\nventas=" + d.BidVolume.ToString(Inv)
						+ "\r\ncompras=" + d.AskVolume.ToString(Inv) + "\r\nsin_lado=" + d.NeutralVolume.ToString(Inv) + "\r\neventos_con_bidask_sintetico=" + d.SyntheticEvents.ToString(Inv));
					sb.Append("\r\nreinicios=" + d.Resets.ToString(Inv) + "\r\ncvd_actual=" + d.Cvd.ToString(Inv)
						+ "\r\ntramo_actual=" + (d.CurrentKey == long.MinValue ? "" : DeltaSeries.TradeDateOfKey(d.CurrentKey).ToString("yyyy-MM-dd", Inv) + " " + DeltaSeries.SegmentName(d.CurrentKey, d.Mode)));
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
		#endregion

		#region Properties
		[Display(Name = "Qué mostrar", Description = "Acumulado: una línea con el delta acumulado, que vuelve a cero al empezar cada tramo. Por vela: barras con el delta de cada vela (verde si compraron más, rojo si vendieron más). Para ver las dos, agregar el indicador dos veces.", GroupName = "1. Delta", Order = 0)]
		public MnqDeltaView ViewMode { get; set; }

		[Display(Name = "El acumulado vuelve a cero", Description = "AperturaYGlobex: a las 18:00 (empieza la sesión de la noche) y a las 09:30 de Nueva York (abre la sesión regular). SoloGlobex: solo a las 18:00. Horas de Nueva York, con la fecha operativa de la sesión CME. Cambiarlo recalcula todo al recargar.", GroupName = "1. Delta", Order = 1)]
		public DeltaReset ResetMode { get; set; }

		[XmlIgnore]
		[Display(Name = "Color: más compras que ventas", GroupName = "2. Aspecto", Order = 0)]
		public Brush BuyBrush { get; set; }

		[Browsable(false)]
		public string BuyBrushSerializable { get { return Serialize.BrushToString(BuyBrush); } set { BuyBrush = Serialize.StringToBrush(value); } }

		[XmlIgnore]
		[Display(Name = "Color: más ventas que compras", GroupName = "2. Aspecto", Order = 1)]
		public Brush SellBrush { get; set; }

		[Browsable(false)]
		public string SellBrushSerializable { get { return Serialize.BrushToString(SellBrush); } set { SellBrush = Serialize.StringToBrush(value); } }

		[Display(Name = "Registrar las velas en evidencia", Description = "Escribe delta_grafica_<instrumento>_<velas>.csv y su _estado.txt en la carpeta de capturas, para contrastar con mnq.ps1 delta. Si el indicador está en dos gráficas con el mismo instrumento y las mismas velas, escribe solo una.", GroupName = "3. Detalle", Order = 0)]
		public bool WriteLog { get; set; }
		#endregion
	}
}

#region NinjaScript generated code. Neither change nor remove.

namespace NinjaTrader.NinjaScript.Indicators
{
	public partial class Indicator : NinjaTrader.Gui.NinjaScript.IndicatorRenderBase
	{
		private MNQDelta[] cacheMNQDelta;
		public MNQDelta MNQDelta()
		{
			return MNQDelta(Input);
		}

		public MNQDelta MNQDelta(ISeries<double> input)
		{
			if (cacheMNQDelta != null)
				for (int idx = 0; idx < cacheMNQDelta.Length; idx++)
					if (cacheMNQDelta[idx] != null &&  cacheMNQDelta[idx].EqualsInput(input))
						return cacheMNQDelta[idx];
			return CacheIndicator<MNQDelta>(new MNQDelta(), input, ref cacheMNQDelta);
		}
	}
}

namespace NinjaTrader.NinjaScript.MarketAnalyzerColumns
{
	public partial class MarketAnalyzerColumn : MarketAnalyzerColumnBase
	{
		public Indicators.MNQDelta MNQDelta()
		{
			return indicator.MNQDelta(Input);
		}

		public Indicators.MNQDelta MNQDelta(ISeries<double> input )
		{
			return indicator.MNQDelta(input);
		}
	}
}

namespace NinjaTrader.NinjaScript.Strategies
{
	public partial class Strategy : NinjaTrader.Gui.NinjaScript.StrategyRenderBase
	{
		public Indicators.MNQDelta MNQDelta()
		{
			return indicator.MNQDelta(Input);
		}

		public Indicators.MNQDelta MNQDelta(ISeries<double> input )
		{
			return indicator.MNQDelta(input);
		}
	}
}

#endregion
