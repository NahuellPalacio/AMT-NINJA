// MNQBacktest - indicador observador que dibuja en la gráfica las operaciones del backtest (NinjaTrader 8).
// NO envía, cancela ni modifica órdenes y NO lee cuentas. No calcula señales: lee los archivos que escribe "mnq.ps1 backtest"
// en la carpeta de evidencia (backtest_grafica.csv, backtest_resumen.csv, historia_niveles.csv) y los muestra sobre las velas:
// entrada, stop y objetivo de la plantilla, salida y resultado de cada operación, y el área de valor del día anterior.
// No necesita operaciones (ticks): sirve en un gráfico de 1 minuto con muchos días cargados, para repasar la historia.
// Vuelve a leer los archivos solo cuando cambian (después de correr el backtest otra vez).

#region Using declarations
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.ComponentModel.DataAnnotations;
using System.Globalization;
using System.IO;
using System.Text;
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
	public class MNQBacktest : Indicator
	{
		public const string ViewVersion = "0.1.0";
		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");
		private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

		private sealed class Shown
		{
			public BtTrade T;
			public DateTime EntryNt, ExitNt;      // hora de NinjaTrader del cierre de la vela de entrada y de salida
		}

		private TimeZoneInfo ntTz, nyTz;
		private SessionClock clock;
		private string evidenceDir;

		// Datos leídos (solo los toca el hilo de la gráfica)
		private List<Shown> trades = new List<Shown>();
		private List<BtSummary> summary = new List<BtSummary>();
		private Dictionary<DateTime, BtDayLevels> levels = new Dictionary<DateTime, BtDayLevels>();
		private string loadNote = "todavía no se leyeron los archivos";
		private string stamp = "";
		private DateTime nextCheckUtc = DateTime.MinValue;
		private DateTime firstDay = DateTime.MinValue, lastDay = DateTime.MinValue;

		private SharpDX.DirectWrite.TextFormat labelFormat, panelFormat;
		private SharpDX.Direct2D1.StrokeStyle dashStyle;
		private string renderError, initError;

		protected override void OnStateChange()
		{
			if (State == State.SetDefaults)
			{
				Description = "Backtest en la gráfica, sin órdenes: dibuja cada operación simulada (entrada, stop, objetivo, salida y resultado) y el resumen por setup.";
				Name = "MNQBacktest";
				Calculate = Calculate.OnBarClose;
				IsOverlay = true;
				IsAutoScale = false;
				DisplayInDataBox = false;
				DrawOnPricePanel = true;
				PaintPriceMarkers = false;
				IsSuspendedWhileInactive = false;

				SimAccount = BtAccount.Cuenta50K;
				ShowH1 = true;
				ShowH2 = true;
				ShowH3 = true;
				ShowDayLevels = true;
				ShowSetupLevels = false;
				InfoPanel = MnqPanelMode.Compacto;
				PanelPosition = TextPosition.TopLeft;
				PanelFontSize = 11;
			}
			else if (State == State.DataLoaded)
			{
				try
				{
					ntTz = Core.Globals.GeneralOptions.TimeZoneInfo;
					nyTz = SessionClock.FindNewYork();
					clock = new SessionClock(nyTz);
					string defaultDir = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", "captures");
					string configPath = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", CaptureFolder.ConfigFileName);
					string configText = File.Exists(configPath) ? File.ReadAllText(configPath) : null;
					string origin;
					evidenceDir = CaptureFolder.Resolve(configText, defaultDir, Directory.Exists, out origin);
				}
				catch (Exception ex)
				{
					initError = "inicio: " + ex.Message;
				}
			}
			else if (State == State.Terminated)
			{
				if (labelFormat != null) { labelFormat.Dispose(); labelFormat = null; }
				if (panelFormat != null) { panelFormat.Dispose(); panelFormat = null; }
				if (dashStyle != null) { dashStyle.Dispose(); dashStyle = null; }
			}
		}

		protected override void OnBarUpdate()
		{
		}

		#region Lectura (hilo de la gráfica, como mucho cada 5 segundos y solo si los archivos cambiaron)
		private void ReloadIfChanged()
		{
			DateTime now = DateTime.UtcNow;
			if (now < nextCheckUtc || evidenceDir == null)
				return;
			nextCheckUtc = now.AddSeconds(5);
			string fTrades = Path.Combine(evidenceDir, "backtest_grafica.csv");
			string fSummary = Path.Combine(evidenceDir, "backtest_resumen.csv");
			string fLevels = Path.Combine(evidenceDir, "historia_niveles.csv");
			var sb = new StringBuilder();
			foreach (string f in new[] { fTrades, fSummary, fLevels })
				sb.Append(File.Exists(f) ? File.GetLastWriteTimeUtc(f).Ticks.ToString(Inv) + "/" + new FileInfo(f).Length.ToString(Inv) : "-").Append('|');
			string s = sb.ToString();
			if (s == stamp)
				return;
			try
			{
				if (!File.Exists(fTrades) || !File.Exists(fSummary))
				{
					trades = new List<Shown>();
					summary = new List<BtSummary>();
					loadNote = "falta el resultado del backtest: ejecutar mnq.ps1 backtest";
				}
				else
				{
					var errors = new List<string>();
					var list = new List<Shown>();
					foreach (BtTrade t in BtCsv.ParseTrades(ReadShared(fTrades), errors))
						list.Add(new Shown { T = t, EntryNt = NyToNt(t.EntryNy.AddMinutes(1)), ExitNt = t.HasExit ? NyToNt(t.ExitNy.AddMinutes(1)) : DateTime.MinValue });
					List<BtSummary> sm = BtCsv.ParseSummary(ReadShared(fSummary), errors);
					trades = list;
					summary = sm;
					loadNote = errors.Count > 0 ? string.Join("; ", errors) : null;
				}
				var le = new List<string>();
				levels = File.Exists(fLevels) ? BtCsv.ParseLevels(ReadShared(fLevels), le) : new Dictionary<DateTime, BtDayLevels>();
				firstDay = DateTime.MaxValue;
				lastDay = DateTime.MinValue;
				foreach (BtDayLevels d in levels.Values)
				{
					if (d.TradeDate < firstDay) firstDay = d.TradeDate;
					if (d.TradeDate > lastDay) lastDay = d.TradeDate;
				}
				stamp = s;
			}
			catch (IOException)
			{
				// el backtest está escribiendo: se reintenta en la próxima revisión
			}
		}

		private static string[] ReadShared(string path)
		{
			using (var fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
			using (var sr = new StreamReader(fs, Encoding.UTF8))
			{
				var lines = new List<string>();
				string l;
				while ((l = sr.ReadLine()) != null) lines.Add(l);
				return lines.ToArray();
			}
		}

		private DateTime NyToNt(DateTime nyLocal)
		{
			return TimeZoneInfo.ConvertTimeFromUtc(TimeConv.NyToUtc(nyLocal, nyTz), ntTz);
		}

		private bool SetupShown(string setup)
		{
			if (setup.StartsWith("H1", StringComparison.Ordinal)) return ShowH1;
			if (setup.StartsWith("H2", StringComparison.Ordinal)) return ShowH2;
			if (setup.StartsWith("H3", StringComparison.Ordinal)) return ShowH3;
			return true;
		}
		#endregion

		#region Dibujo
		protected override void OnRender(ChartControl chartControl, ChartScale chartScale)
		{
			base.OnRender(chartControl, chartScale);
			if (clock == null || ChartBars == null || ChartPanel == null || RenderTarget == null)
				return;
			try
			{
				ReloadIfChanged();
				RenderAll(chartControl, chartScale);
				renderError = null;
			}
			catch (Exception ex)
			{
				renderError = ex.Message;
			}
		}

		private void RenderAll(ChartControl chartControl, ChartScale scale)
		{
			NinjaTrader.Data.Bars bars = ChartBars.Bars;
			int from = ChartBars.FromIndex, to = ChartBars.ToIndex;
			if (bars == null || from < 0 || to < from || to >= bars.Count)
				return;
			DateTime tFirst = bars.GetTime(from).AddMinutes(-1), tLast = bars.GetTime(to);
			bool amb, inv;
			DateTime dayLast = clock.Describe(TimeConv.ToUtc(tLast.AddSeconds(-1), ntTz, out amb, out inv)).TradeDate;
			DateTime dayFirst = clock.Describe(TimeConv.ToUtc(tFirst, ntTz, out amb, out inv)).TradeDate;

			if (labelFormat == null)
			{
				labelFormat = new SharpDX.DirectWrite.TextFormat(Core.Globals.DirectWriteFactory, "Consolas", PanelFontSize * 96f / 72f * 0.9f);
				panelFormat = new SharpDX.DirectWrite.TextFormat(Core.Globals.DirectWriteFactory, "Consolas", PanelFontSize * 96f / 72f);
				dashStyle = new SharpDX.Direct2D1.StrokeStyle(Core.Globals.D2DFactory,
					new SharpDX.Direct2D1.StrokeStyleProperties { DashStyle = SharpDX.Direct2D1.DashStyle.Dash });
			}
			float left = ChartPanel.X, top = ChartPanel.Y, width = ChartPanel.W, height = ChartPanel.H;
			float right = left + width, bottom = top + height;
			if (width < 50 || height < 50)
				return;
			string acct = BtCsv.AccountCode(SimAccount);

			var brushes = new List<SharpDX.Direct2D1.SolidColorBrush>();
			Func<float, float, float, float, SharpDX.Direct2D1.SolidColorBrush> mk = (r, g, b, a) =>
			{
				var x = new SharpDX.Direct2D1.SolidColorBrush(RenderTarget, new SharpDX.Color4(r, g, b, a));
				brushes.Add(x);
				return x;
			};
			try
			{
				SharpDX.Direct2D1.Brush white = mk(1f, 1f, 1f, 1f), dark = mk(0f, 0f, 0f, 0.72f);
				SharpDX.Direct2D1.Brush green = mk(0.05f, 0.65f, 0.15f, 1f), red = mk(0.90f, 0.10f, 0.10f, 1f);
				SharpDX.Direct2D1.Brush buy = mk(0.10f, 0.45f, 1.00f, 1f), sell = mk(1.00f, 0.40f, 0.00f, 1f);
				SharpDX.Direct2D1.Brush blue = mk(0.25f, 0.45f, 1.00f, 0.90f), magenta = mk(0.85f, 0.00f, 0.85f, 0.90f), gray = mk(0.20f, 0.20f, 0.20f, 0.90f);

				// Área de valor del día hábil anterior (solo si ese perfil está COMPLETO, como exigen los setups)
				if (ShowDayLevels)
				{
					for (DateTime d = dayFirst; d <= dayLast; d = d.AddDays(1))
					{
						BtDayLevels p;
						if (d.DayOfWeek == DayOfWeek.Saturday || d.DayOfWeek == DayOfWeek.Sunday || !levels.TryGetValue(BtCsv.PreviousWeekday(d), out p) || p.Status != "COMPLETO")
							continue;
						float x1 = Math.Max(left, chartControl.GetXByTime(NyToNt(d.Add(SessionClock.RthStart))));
						float x2 = Math.Min(right, chartControl.GetXByTime(NyToNt(d.Add(SessionClock.RthEnd))));
						if (x2 - x1 < 4)
							continue;
						DrawLevel(scale, p.Vah, x1, x2, blue, 1f, true, top, bottom);
						DrawLevel(scale, p.Val, x1, x2, blue, 1f, true, top, bottom);
						DrawLevel(scale, p.Poc, x1, x2, magenta, 1f, false, top, bottom);
						DrawTag("VAH ayer " + P(p.Vah), x1 + 4, scale.GetYByValue(p.Vah), true, white, dark, left, right, top, bottom);
						DrawTag("VAL ayer " + P(p.Val), x1 + 4, scale.GetYByValue(p.Val), false, white, dark, left, right, top, bottom);
						DrawTag("POC ayer " + P(p.Poc), x1 + 4, scale.GetYByValue(p.Poc), true, white, dark, left, right, top, bottom);
					}
				}

				// Operaciones de la cuenta elegida que caen en la parte visible
				var dayNotes = new List<string>();
				foreach (Shown s in trades)
				{
					BtTrade t = s.T;
					if (t.Account != acct || !SetupShown(t.Setup))
						continue;
					if (t.TradeDate == dayLast)
						dayNotes.Add(BtCsv.SetupName(t.Setup) + " " + t.Side + (t.HasTemplate ? " " + Usd(t.Usd) + " (" + BtCsv.ReasonText(t.Reason) + ")" : " sin plantilla"));
					DateTime end = t.HasExit ? s.ExitNt : s.EntryNt;
					if (s.EntryNt > tLast || end < tFirst)
						continue;
					float x1 = chartControl.GetXByTime(s.EntryNt);
					float x2 = t.HasExit ? Math.Max(x1 + 6, chartControl.GetXByTime(s.ExitNt)) : x1 + 60;
					float yEntry = scale.GetYByValue(t.Entry);
					SharpDX.Direct2D1.Brush side = t.Direction > 0 ? buy : sell;

					if (ShowSetupLevels || !t.HasTemplate)
					{
						DrawLevel(scale, t.StructuralStop, x1, x2, gray, 1f, true, top, bottom);
						DrawLevel(scale, t.SetupTarget, x1, x2, gray, 1f, true, top, bottom);
					}
					if (t.HasTemplate)
					{
						DrawLevel(scale, t.TemplateStop, x1, x2, red, 2f, true, top, bottom);
						DrawLevel(scale, t.TemplateTarget, x1, x2, green, 2f, true, top, bottom);
					}
					DrawLevel(scale, t.Entry, x1, x2, side, 1f, false, top, bottom);
					if (t.HasExit)
					{
						float yExit = scale.GetYByValue(t.Exit);
						SharpDX.Direct2D1.Brush res = t.Usd > 0 ? green : red;
						RenderTarget.DrawLine(new SharpDX.Vector2(x1, yEntry), new SharpDX.Vector2(x2, yExit), res, 2f);
						RenderTarget.FillRectangle(new SharpDX.RectangleF(x2 - 4, yExit - 4, 8, 8), res);      // salida
					}
					// Flecha de entrada: hacia arriba (compra, debajo del precio) o hacia abajo (venta, encima)
					float tip = yEntry + (t.Direction > 0 ? 3 : -3), tail = tip + (t.Direction > 0 ? 22 : -22), head = tip + (t.Direction > 0 ? 8 : -8);
					RenderTarget.DrawLine(new SharpDX.Vector2(x1, tail), new SharpDX.Vector2(x1, tip), side, 3f);
					RenderTarget.DrawLine(new SharpDX.Vector2(x1 - 6, head), new SharpDX.Vector2(x1, tip), side, 3f);
					RenderTarget.DrawLine(new SharpDX.Vector2(x1 + 6, head), new SharpDX.Vector2(x1, tip), side, 3f);

					string label = BtCsv.SetupName(t.Setup) + " · " + t.Side + " " + P(t.Entry) + "\n";
					if (t.HasTemplate)
						label += t.Template + " · " + Usd(t.Usd) + " · " + BtCsv.ReasonText(t.Reason) + (t.Ambiguous ? " (minuto ambiguo)" : "");
					else
						label += "sin plantilla: el stop de la estructura (" + Pts(Math.Abs(t.Entry - t.StructuralStop)) + " pts) no entra en ninguna";
					if (ShowSetupLevels && !double.IsNaN(t.OwnR))
						label += "\ncon su propio objetivo: " + t.OwnR.ToString("+0.00;-0.00", Ar) + " R (" + BtCsv.ReasonText(t.OwnReason) + ")";
					// La etiqueta va del lado del stop (fuera del recorrido de la operación)
					float yRef = scale.GetYByValue(t.HasTemplate ? t.TemplateStop : t.StructuralStop);
					DrawTag(label, x1 + 8, yRef, t.Direction < 0, white, dark, left, right, top, bottom);
				}

				if (InfoPanel != MnqPanelMode.Oculto)
					DrawInfo(PanelText(acct, dayLast, dayNotes), white, dark, left, top, width, height);
			}
			finally
			{
				foreach (SharpDX.Direct2D1.SolidColorBrush b in brushes)
					b.Dispose();
			}
		}

		private void DrawLevel(ChartScale scale, double price, float x1, float x2, SharpDX.Direct2D1.Brush brush, float strokeWidth, bool dashed, float top, float bottom)
		{
			float y = scale.GetYByValue(price);
			if (y < top || y > bottom)
				return;
			if (dashed)
				RenderTarget.DrawLine(new SharpDX.Vector2(x1, y), new SharpDX.Vector2(x2, y), brush, strokeWidth, dashStyle);
			else
				RenderTarget.DrawLine(new SharpDX.Vector2(x1, y), new SharpDX.Vector2(x2, y), brush, strokeWidth);
		}

		/// <summary>Texto con fondo; above = encima de y, si no debajo. Se acomoda para no salir del panel.</summary>
		private void DrawTag(string text, float x, float y, bool above, SharpDX.Direct2D1.Brush fg, SharpDX.Direct2D1.Brush bg, float left, float right, float top, float bottom)
		{
			using (var layout = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, text, labelFormat, 640f, 80f))
			{
				float w = layout.Metrics.Width, h = layout.Metrics.Height;
				float yy = above ? y - h - 3 : y + 3;
				if (yy < top) yy = top + 1;
				if (yy + h > bottom) yy = bottom - h - 1;
				if (x + w > right) x = right - w - 3;
				if (x < left) x = left + 1;
				RenderTarget.FillRectangle(new SharpDX.RectangleF(x - 2, yy, w + 4, h), bg);
				RenderTarget.DrawTextLayout(new SharpDX.Vector2(x, yy), layout, fg);
			}
		}

		private void DrawInfo(string text, SharpDX.Direct2D1.Brush fg, SharpDX.Direct2D1.Brush bg, float left, float top, float width, float height)
		{
			using (var layout = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, text, panelFormat, Math.Max(120f, width - 24f), height))
			{
				float w = layout.Metrics.Width, h = layout.Metrics.Height, x, y;
				switch (PanelPosition)
				{
					case TextPosition.TopRight: x = left + width - w - 12; y = top + 8; break;
					case TextPosition.BottomLeft: x = left + 8; y = top + height - h - 10; break;
					case TextPosition.BottomRight: x = left + width - w - 12; y = top + height - h - 10; break;
					case TextPosition.Center: x = left + (width - w) / 2; y = top + (height - h) / 2; break;
					default: x = left + 8; y = top + 8; break;
				}
				RenderTarget.FillRectangle(new SharpDX.RectangleF(x - 5, y - 3, w + 10, h + 6), bg);
				RenderTarget.DrawTextLayout(new SharpDX.Vector2(x, y), layout, fg);
			}
		}

		private string PanelText(string acct, DateTime dayLast, List<string> dayNotes)
		{
			var sb = new StringBuilder();
			string err = (initError != null ? " | error: " + initError : "") + (renderError != null ? " | error de dibujo: " + renderError : "");
			sb.Append("Backtest en la gráfica · cuenta " + acct + " (simulación sobre datos pasados, sin órdenes)");
			if (lastDay != DateTime.MinValue && firstDay != DateTime.MaxValue)
				sb.Append(" · historia " + firstDay.ToString("dd/MM", Inv) + " → " + lastDay.ToString("dd/MM", Inv));
			sb.Append(err);
			if (loadNote != null)
				sb.Append("\nAVISO: " + loadNote);
			foreach (BtSummary s in summary)
			{
				if (s.Account != acct || !SetupShown(s.Setup))
					continue;
				sb.Append("\n" + BtCsv.SetupName(s.Setup).PadRight(14) + ": " + s.Signals.ToString(Inv) + " señales · " + s.Trades.ToString(Inv) + " operadas · "
					+ s.Wins.ToString(Inv) + " ganadoras · " + Usd(s.TotalUsd) + " · evaluación: " + EvalText(s));
				if (InfoPanel == MnqPanelMode.Completo)
					sb.Append("\n" + "".PadRight(16) + "sin plantilla " + s.NoTemplate.ToString(Inv) + " · empezando en cada día: pasa " + s.WindowsPass.ToString(Inv) + " / quema "
						+ s.WindowsBurn.ToString(Inv) + " / sin terminar " + s.WindowsOpen.ToString(Inv)
						+ (double.IsNaN(s.ControlGe) ? "" : " · azar ≥ real: " + s.ControlGe.ToString("0.00", Ar)) + (s.Trades < 30 ? " · MUESTRA INSUFICIENTE" : ""));
			}
			sb.Append("\nDía " + dayLast.ToString("dd/MM", Inv) + ": " + (dayNotes.Count > 0 ? string.Join(" | ", dayNotes) : "sin operaciones"));
			if (InfoPanel == MnqPanelMode.Completo)
				sb.Append("\nFlecha = entrada · rojo punteado = stop de la plantilla · verde punteado = objetivo · cuadrado = salida · MNQBacktest v" + ViewVersion);
			return sb.ToString();
		}

		private static string EvalText(BtSummary s)
		{
			switch (s.Evaluation)
			{
				case "PASA": return "PASA el día " + s.EvaluationDay.ToString(Inv);
				case "QUEMADA": return "SE QUEMA el día " + s.EvaluationDay.ToString(Inv);
				default: return "sin terminar";
			}
		}

		private static string P(double price) { return price.ToString("#,##0.00", Ar); }
		private static string Pts(double points) { return points.ToString("0.##", Ar); }
		private static string Usd(double v) { return double.IsNaN(v) ? "USD ?" : (v < 0 ? "−USD " : "+USD ") + Math.Abs(v).ToString("#,##0.00", Ar); }
		#endregion

		#region Properties
		[Display(Name = "Cuenta", Description = "Qué simulación mostrar: 50K (plantillas Only50K, USD 250 / 350) o 25K (plantillas Only25K, USD 125 / 175).", GroupName = "1. Backtest", Order = 1)]
		public BtAccount SimAccount { get; set; }

		[Display(Name = "H1 · rechazo del valor de ayer", GroupName = "1. Backtest", Order = 2)]
		public bool ShowH1 { get; set; }

		[Display(Name = "H2 · aceptación afuera", GroupName = "1. Backtest", Order = 3)]
		public bool ShowH2 { get; set; }

		[Display(Name = "H3 · rotación en el valor de hoy", GroupName = "1. Backtest", Order = 4)]
		public bool ShowH3 { get; set; }

		[Display(Name = "Área de valor del día anterior", Description = "VAH, VAL y POC del día hábil anterior sobre cada sesión (leídos de historia_niveles.csv).", GroupName = "2. Gráfica", Order = 1)]
		public bool ShowDayLevels { get; set; }

		[Display(Name = "Stop y objetivo propios del setup", Description = "Además de los de la plantilla: el stop de la estructura y el objetivo de la regla, en gris, y el resultado en R.", GroupName = "2. Gráfica", Order = 2)]
		public bool ShowSetupLevels { get; set; }

		[Display(Name = "Panel", Description = "Compacto: una línea por setup y las operaciones del día mostrado. Completo: suma las ventanas, el control al azar y la leyenda. Oculto: sin texto.", GroupName = "3. Panel", Order = 0)]
		public MnqPanelMode InfoPanel { get; set; }

		[Display(Name = "Posición del panel", GroupName = "3. Panel", Order = 1)]
		public TextPosition PanelPosition { get; set; }

		[Range(8, 24)]
		[Display(Name = "Tamaño de fuente", GroupName = "3. Panel", Order = 2)]
		public int PanelFontSize { get; set; }
		#endregion
	}
}

#region NinjaScript generated code. Neither change nor remove.

namespace NinjaTrader.NinjaScript.Indicators
{
	public partial class Indicator : NinjaTrader.Gui.NinjaScript.IndicatorRenderBase
	{
		private MNQBacktest[] cacheMNQBacktest;
		public MNQBacktest MNQBacktest()
		{
			return MNQBacktest(Input);
		}

		public MNQBacktest MNQBacktest(ISeries<double> input)
		{
			if (cacheMNQBacktest != null)
				for (int idx = 0; idx < cacheMNQBacktest.Length; idx++)
					if (cacheMNQBacktest[idx] != null &&  cacheMNQBacktest[idx].EqualsInput(input))
						return cacheMNQBacktest[idx];
			return CacheIndicator<MNQBacktest>(new MNQBacktest(), input, ref cacheMNQBacktest);
		}
	}
}

namespace NinjaTrader.NinjaScript.MarketAnalyzerColumns
{
	public partial class MarketAnalyzerColumn : MarketAnalyzerColumnBase
	{
		public Indicators.MNQBacktest MNQBacktest()
		{
			return indicator.MNQBacktest(Input);
		}

		public Indicators.MNQBacktest MNQBacktest(ISeries<double> input )
		{
			return indicator.MNQBacktest(input);
		}
	}
}

namespace NinjaTrader.NinjaScript.Strategies
{
	public partial class Strategy : NinjaTrader.Gui.NinjaScript.StrategyRenderBase
	{
		public Indicators.MNQBacktest MNQBacktest()
		{
			return indicator.MNQBacktest(Input);
		}

		public Indicators.MNQBacktest MNQBacktest(ISeries<double> input )
		{
			return indicator.MNQBacktest(input);
		}
	}
}

#endregion
