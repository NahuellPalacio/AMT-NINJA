// MNQAbsorcion - indicador observador que MARCA la absorción en un nivel (NinjaTrader 8).
// NO envía, cancela ni modifica órdenes y NO lee cuentas. Para operativa manual. Solo visual.
//
// Marca con un triángulo la vela de 1 minuto en la que el otro lado pegó fuerte en un extremo y el precio no siguió, cuando ese
// extremo está en un nivel: triángulo hacia arriba debajo del mínimo (absorción compradora) o hacia abajo encima del máximo
// (vendedora), y una línea horizontal en el precio exacto de la absorción (ese extremo) que sigue unos minutos hacia la derecha.
// Regla ABS-v1, en src/AbsorcionCore.cs: es, sin cambios, la señal «A en un nivel» de la ficha FLUJO-v1.
//
// NO ES UNA VENTAJA. FLUJO-v1 (22/12/2026): en la muestra que eligió la regla dio +0,195 R por operación y en 108 sesiones
// nuevas -0,099 R: NO SE CONFIRMA. La marca sirve para ver la señal y para contarla en sesiones futuras, no para operar.
// Por eso el indicador no tiene parámetros de la regla (no se ajusta) ni alertas.
//
// Fuente única: una serie secundaria de 1 tick (cada evento Last con su bid/ask asociado); sin Tick Replay y sin el paquete
// Order Flow+ de NinjaTrader. El lado de cada tick es INFERIDO por la cotización. Las velas de la regla son de 1 minuto de reloj,
// sin importar las de la gráfica. Hace falta tener cargada la sesión regular del día hábil anterior (de ahí salen los niveles de
// ayer y la tolerancia): con menos de dos días en la gráfica no marca nada y lo avisa.
//
// Cada absorción (en un nivel o no) queda en evidencia\absorcion_grafica_<instrumento>.csv, con su _estado.txt, para contrastarla
// con los ticks del disco: mnq.ps1 absorcion.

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
using MnqAmt.Absorcion;
#endregion

// This namespace holds indicators in this folder and is required. Do not change it.
namespace NinjaTrader.NinjaScript.Indicators
{
	public class MNQAbsorcion : Indicator
	{
		public const string AbsVersion = "0.1.1";   // 0.1.1: marca más grande y una línea en el precio exacto de la absorción (solo dibujo; la regla no cambia)
		private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
		private const string WarnTag = "MNQAbsorcion_aviso";
		private const string MarkTag = "MNQAbs_";

		public override string DisplayName { get { return "Absorción"; } }

		// Hilo de datos
		private SessionClock clock;
		private TimeZoneInfo ntTz;
		private double tickSize;
		private AbsEngine engine;
		private AbsSignal lastAtLevel;
		private bool playback, quoteReadFailed, halted, logWritten;
		private int failures, statusCountdown, marksDrawn;
		private string lastError, logError, shownText;
		private DateTime lastStatusUtc = DateTime.MinValue;
		private string evidenceDir, logPath, statusPath, primaryLabel = "?";
		private SimpleFont warnFont;
		private readonly object sync = new object();       // el motor: lo escribe el hilo de datos y se lee al escribir los archivos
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
				Description = "Marca la vela de 1 minuto con absorción en un nivel (regla ABS-v1, la de la ficha FLUJO-v1). NO es una ventaja confirmada: en 108 sesiones nuevas perdió (-0,099 R). Solo visual: no envía órdenes, no lee cuentas y no tiene alertas. Necesita al menos dos días cargados en la gráfica.";
				Name = "MNQAbsorcion";
				Calculate = Calculate.OnEachTick;
				IsOverlay = true;
				DisplayInDataBox = false;
				DrawOnPricePanel = true;
				PaintPriceMarkers = false;
				IsSuspendedWhileInactive = false;
				BarsRequiredToPlot = 0;

				ShowOffLevel = false;
				MarkBrush = Frozen(255, 204, 0);            // amarillo: absorción en un nivel
				OffLevelBrush = Frozen(120, 120, 120);      // gris: absorción fuera de nivel (solo si se pide verla)
				MarkOffsetTicks = 6;
				MarkSize = ChartMarkerSize.Large;
				LineMinutes = 15;
				InfoPanel = MnqPanelMode.Compacto;
				PanelPosition = TextPosition.BottomLeft;
				WriteLog = true;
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
					var newClock = new SessionClock(SessionClock.FindNewYork());
					string defaultDir = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", "captures");
					string configPath = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", CaptureFolder.ConfigFileName);
					string origin;
					evidenceDir = CaptureFolder.Resolve(File.Exists(configPath) ? File.ReadAllText(configPath) : null, defaultDir, Directory.Exists, out origin);
					primaryLabel = BarsArray[0].BarsPeriod.ToString();
					if (WriteLog)
					{
						Directory.CreateDirectory(evidenceDir);
						string baseName = Path.Combine(evidenceDir, "absorcion_grafica_" + FileName(Instrument.FullName));
						logPath = baseName + ".csv";
						statusPath = baseName + "_estado.txt";
					}
					clock = newClock;
					engine = new AbsEngine(tickSize, newClock, ntTz);        // lo último: OnBarUpdate solo actúa con todo listo
				}
				catch (Exception ex)
				{
					lastError = "inicio: " + ex.Message;
				}
			}
			else if (State == State.Transition)
			{
				WriteFiles();                // terminó el histórico
			}
			else if (State == State.Realtime)
			{
				playback = Connection.PlaybackConnection != null;
				if (!logWritten) WriteFiles();
			}
			else if (State == State.Terminated)
			{
				if (engine != null && logLock.Held) WriteFiles();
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
			if (engine == null)
			{
				if (lastError != null && BarsInProgress == 0) ShowText("MNQAbsorcion: " + lastError);
				return;
			}
			if (halted)
				return;
			try
			{
				if (BarsInProgress == 1)
					OnTicks();
				else if (BarsInProgress == 0 && (State == State.Realtime || CurrentBars[0] >= BarsArray[0].Count - 2))
					UpdateText();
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
				try
				{
					if (BarsInProgress == 0)
						ShowText("MNQAbsorcion: " + lastError);
				}
				catch (Exception)
				{
				}
			}
		}

		/// <summary>
		/// Procesa los eventos de la serie de 1 tick desde el último índice procesado hasta el actual y dibuja las señales nuevas.
		/// Cada evento se identifica por su índice: al recargar o al pasar de histórico a vivo ninguno se cuenta dos veces.
		/// </summary>
		private void OnTicks()
		{
			NinjaTrader.Data.Bars tb = BarsArray[1];
			int cur = CurrentBars[1];
			if (cur < 0)
				return;
			bool rt = State == State.Realtime;
			int before, after;
			lock (sync)
			{
				before = engine.Signals.Count;
				for (long i = engine.LastIndex + 1; i <= cur; i++)
				{
					int k = (int)i;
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
							quoteReadFailed = true;      // sin bid/ask ningún tick tiene lado y no puede haber absorción: el error queda a la vista
							lastError = "bid/ask de la serie de ticks: " + ex.Message;
						}
					}
					engine.Add(i, tb.GetTime(k), tb.GetClose(k), tb.GetVolume(k), bid, ask, rt && i == cur);
				}
				after = engine.Signals.Count;
			}
			if (after > before)
			{
				DrawMarks(before, after);
				if (logWritten) WriteFiles();          // son pocas filas: se reescribe entero
			}
			if (rt && --statusCountdown <= 0)
			{
				statusCountdown = 256;
				if ((DateTime.UtcNow - lastStatusUtc).TotalSeconds >= 60)
					WriteFiles();
			}
		}

		/// <summary>
		/// Por señal: un triángulo (hacia arriba debajo del mínimo en la compradora, hacia abajo encima del máximo en la vendedora) y una
		/// línea horizontal en el precio exacto de la absorción (el extremo de la vela), que sale de esa vela hacia la derecha.
		/// </summary>
		private void DrawMarks(int from, int to)
		{
			for (int n = from; n < to; n++)
			{
				AbsSignal s = engine.Signals[n];
				if (s.AtLevel) lastAtLevel = s;
				if (!s.AtLevel && !ShowOffLevel)
					continue;
				Brush brush = s.AtLevel ? MarkBrush : OffLevelBrush;
				string tag = MarkTag + s.CloseNt.Ticks.ToString(Inv) + (s.Side > 0 ? "_C" : "_V");
				ChartMarker mark;
				if (s.Side > 0)
					mark = Draw.TriangleUp(this, tag, false, s.CloseNt, (s.LowTicks - MarkOffsetTicks) * tickSize, brush);
				else
					mark = Draw.TriangleDown(this, tag, false, s.CloseNt, (s.HighTicks + MarkOffsetTicks) * tickSize, brush);
				if (mark != null) mark.Size = MarkSize;
				if (LineMinutes > 0)
				{
					double price = s.RefTicks * tickSize;
					Draw.Line(this, tag + "_linea", false, s.CloseNt, price, s.CloseNt.AddMinutes(LineMinutes), price, brush, DashStyleHelper.Solid, s.AtLevel ? 2 : 1);
				}
				marksDrawn++;
			}
		}

		/// <summary>Texto fijo: un error siempre; que hoy no se marca nada (faltan los niveles de ayer) salvo con el panel oculto; la línea del día solo en Completo.</summary>
		private void UpdateText()
		{
			string text = null;
			lock (sync)
			{
				if (lastError != null)
					text = "MNQAbsorcion: " + lastError;
				else if (InfoPanel != MnqPanelMode.Oculto)
				{
					AbsDay d = engine.Current;
					text = AbsText.DayWarning(d);
					if (text == null && InfoPanel == MnqPanelMode.Completo)
						text = AbsText.DayLine(d, lastAtLevel) + (logError != null ? "\n" + logError : string.Empty);
				}
			}
			ShowText(text);
		}

		private void ShowText(string text)
		{
			if (text == shownText)
				return;
			shownText = text;
			if (text == null)
				RemoveDrawObject(WarnTag);
			else
				Draw.TextFixed(this, WarnTag, text, PanelPosition, Brushes.White, warnFont ?? new SimpleFont("Consolas", 11), Brushes.Transparent, Brushes.Black, 75);
		}
		#endregion

		#region Registro
		/// <summary>Una sola instancia escribe el registro (candado <registro>.lock). Se llama con logSync tomado.</summary>
		private bool OwnsLog()
		{
			if (logPath == null)
				return false;
			return logLock.Held || logLock.TryAcquire(logPath + ".lock");
		}

		/// <summary>Reescribe el registro (todas las absorciones de esta carga) y su estado.</summary>
		private void WriteFiles()
		{
			if (logPath == null || engine == null)
				return;
			lastStatusUtc = DateTime.UtcNow;
			var rows = new StringBuilder();
			var status = new StringBuilder();
			try
			{
				lock (sync)
				{
					AbsEngine e = engine;
					rows.Append(AbsCsv.Header).Append("\r\n");
					int atLevel = 0;
					foreach (AbsSignal s in e.Signals)
					{
						rows.Append(AbsCsv.Format(s)).Append("\r\n");
						if (s.AtLevel) atLevel++;
					}
					Func<DateTime, string> utc = t =>
					{
						if (t == DateTime.MinValue) return "";
						bool a, i;
						return TimeConv.IsoUtc(TimeConv.ToUtc(t, ntTz, out a, out i));
					};
					status.Append("version=" + AbsVersion + "\r\nregla=" + AbsRule.Version + "\r\ninstrumento=" + Instrument.FullName + "\r\nserie_principal=" + primaryLabel + "\r\nnt_tz=" + ntTz.Id);
					status.Append("\r\nprimer_tick_utc=" + utc(e.FirstTime) + "\r\nultimo_tick_utc=" + utc(e.LastTime) + "\r\nultimo_historico_utc=" + utc(e.LastHistTime) + "\r\nprimer_vivo_utc=" + utc(e.FirstRtTime));
					status.Append("\r\neventos=" + e.Events.ToString(Inv) + "\r\neventos_historicos=" + e.HistEvents.ToString(Inv) + "\r\neventos_vivo=" + e.RtEvents.ToString(Inv)
						+ "\r\neventos_invalidos=" + e.InvalidEvents.ToString(Inv) + "\r\nindices_repetidos=" + e.Repeated.ToString(Inv) + "\r\nsaltos_de_indice=" + e.IndexGaps.ToString(Inv)
						+ "\r\nfuera_de_orden=" + e.OutOfOrder.ToString(Inv) + "\r\nmercado_cerrado=" + e.ClosedEvents.ToString(Inv)
						+ "\r\nsesion_regular=" + e.RthEvents.ToString(Inv) + "\r\nnoche=" + e.NightEvents.ToString(Inv));
					status.Append("\r\nfechas_operativas=" + e.Days.Count.ToString(Inv) + "\r\ndias=");
					for (int n = 0; n < e.Days.Count; n++)
					{
						AbsDay d = e.Days[n];
						status.Append(n > 0 ? "|" : string.Empty).Append(d.TradeDate.ToString("yyyy-MM-dd", Inv)).Append(':')
							.Append(!d.RthStarted ? "sin sesión regular" : d.Prev != null ? "evaluable" : "no evaluable (" + (d.PrevProblem ?? "?") + ")");
					}
					status.Append("\r\nabsorciones=" + e.Signals.Count.ToString(Inv) + "\r\nen_nivel=" + atLevel.ToString(Inv) + "\r\nmarcas_dibujadas=" + marksDrawn.ToString(Inv)
						+ "\r\nmostrar_fuera_de_nivel=" + (ShowOffLevel ? "1" : "0") + "\r\ntamano_del_triangulo=" + MarkSize.ToString() + "\r\nlinea_minutos=" + LineMinutes.ToString(Inv));
					status.Append("\r\nescrito_utc=" + TimeConv.IsoUtc(lastStatusUtc) + "\r\nerror=" + (lastError ?? "") + "\r\n");
				}
				lock (logSync)
				{
					if (!OwnsLog())
						return;                      // lo escribe otra gráfica con el mismo instrumento
					string tmp = logPath + ".tmp";
					File.WriteAllText(tmp, rows.ToString(), new UTF8Encoding(false));
					if (File.Exists(logPath)) File.Replace(tmp, logPath, null);
					else File.Move(tmp, logPath);
					File.WriteAllText(statusPath, status.ToString(), new UTF8Encoding(false));
					logWritten = true;
					logError = null;
				}
			}
			catch (Exception ex)
			{
				logError = "registro: " + ex.Message;
			}
		}
		#endregion

		#region Properties
		[Display(Name = "Mostrar también las que no están en un nivel", Description = "No: solo las absorciones en un nivel (lo que midió la ficha). Sí: además, en gris, las que quedan lejos de los niveles; fuera de un nivel la regla dio cero.", GroupName = "1. Absorción", Order = 0)]
		public bool ShowOffLevel { get; set; }

		[XmlIgnore]
		[Display(Name = "Color: absorción en un nivel", GroupName = "2. Aspecto", Order = 0)]
		public Brush MarkBrush { get; set; }

		[Browsable(false)]
		public string MarkBrushSerializable { get { return Serialize.BrushToString(MarkBrush); } set { MarkBrush = Serialize.StringToBrush(value); } }

		[XmlIgnore]
		[Display(Name = "Color: absorción fuera de nivel", GroupName = "2. Aspecto", Order = 1)]
		public Brush OffLevelBrush { get; set; }

		[Browsable(false)]
		public string OffLevelBrushSerializable { get { return Serialize.BrushToString(OffLevelBrush); } set { OffLevelBrush = Serialize.StringToBrush(value); } }

		[Range(1, 200)]
		[Display(Name = "Separación del triángulo (ticks)", Description = "Distancia entre el extremo de la vela y el triángulo.", GroupName = "2. Aspecto", Order = 2)]
		public int MarkOffsetTicks { get; set; }

		[Display(Name = "Tamaño del triángulo", GroupName = "2. Aspecto", Order = 3)]
		public ChartMarkerSize MarkSize { get; set; }

		[Range(0, 390)]
		[Display(Name = "Línea en el precio de la absorción (minutos)", Description = "Largo de la línea horizontal que sale del extremo de la vela, el precio exacto donde fue la absorción. 0 = sin línea.", GroupName = "2. Aspecto", Order = 4)]
		public int LineMinutes { get; set; }

		[Display(Name = "Texto en la gráfica", Description = "Compacto: sin texto, salvo un aviso (por ejemplo, que faltan los niveles de ayer y hoy no se marca nada). Completo: una línea con las absorciones del día. Oculto: solo errores.", GroupName = "3. Detalle", Order = 0)]
		public MnqPanelMode InfoPanel { get; set; }

		[Display(Name = "Posición del texto", GroupName = "3. Detalle", Order = 1)]
		public TextPosition PanelPosition { get; set; }

		[Display(Name = "Registrar las absorciones en evidencia", Description = "Escribe absorcion_grafica_<instrumento>.csv y su _estado.txt en la carpeta de capturas, para contrastar con mnq.ps1 absorcion. Si el indicador está en dos gráficas del mismo instrumento, escribe solo una.", GroupName = "3. Detalle", Order = 2)]
		public bool WriteLog { get; set; }
		#endregion
	}
}

#region NinjaScript generated code. Neither change nor remove.

namespace NinjaTrader.NinjaScript.Indicators
{
	public partial class Indicator : NinjaTrader.Gui.NinjaScript.IndicatorRenderBase
	{
		private MNQAbsorcion[] cacheMNQAbsorcion;
		public MNQAbsorcion MNQAbsorcion()
		{
			return MNQAbsorcion(Input);
		}

		public MNQAbsorcion MNQAbsorcion(ISeries<double> input)
		{
			if (cacheMNQAbsorcion != null)
				for (int idx = 0; idx < cacheMNQAbsorcion.Length; idx++)
					if (cacheMNQAbsorcion[idx] != null &&  cacheMNQAbsorcion[idx].EqualsInput(input))
						return cacheMNQAbsorcion[idx];
			return CacheIndicator<MNQAbsorcion>(new MNQAbsorcion(), input, ref cacheMNQAbsorcion);
		}
	}
}

namespace NinjaTrader.NinjaScript.MarketAnalyzerColumns
{
	public partial class MarketAnalyzerColumn : MarketAnalyzerColumnBase
	{
		public Indicators.MNQAbsorcion MNQAbsorcion()
		{
			return indicator.MNQAbsorcion(Input);
		}

		public Indicators.MNQAbsorcion MNQAbsorcion(ISeries<double> input )
		{
			return indicator.MNQAbsorcion(input);
		}
	}
}

namespace NinjaTrader.NinjaScript.Strategies
{
	public partial class Strategy : NinjaTrader.Gui.NinjaScript.StrategyRenderBase
	{
		public Indicators.MNQAbsorcion MNQAbsorcion()
		{
			return indicator.MNQAbsorcion(Input);
		}

		public Indicators.MNQAbsorcion MNQAbsorcion(ISeries<double> input )
		{
			return indicator.MNQAbsorcion(input);
		}
	}
}

#endregion
