// MNQH2 - indicador observador del setup H2-v1 "aceptación afuera" (NinjaTrader 8).
// NO envía, cancela ni modifica órdenes y NO lee cuentas: solo dibuja y avisa.
// Con una serie de 1 tick (cada operación, sin Tick Replay) arma el perfil RTH del día anterior (VolumeProfile de MnqAmtCore.cs,
// el mismo cálculo de las capturas) y las barras de 1 minuto RTH; las pasa por H2Core.cs, la misma lógica que tools/setups.py
// usa en el backtest. Avisa cuando la aceptación arma la orden límite y cuando el precio la ejecuta según la regla.
// Registra cada día en evidencia\h2_grafica_<instrumento>.csv para contrastarlo con Python (mnq.ps1 faseb).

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
using MnqAmt.H1;
using MnqAmt.H2;
using MnqAmt.Backtest;
#endregion

// This namespace holds indicators in this folder and is required. Do not change it.
namespace NinjaTrader.NinjaScript.Indicators
{
	public class MNQH2 : Indicator
	{
		public const string H2Version = "H2-v1";
		// 04/12/2026 (solo dibujo; la versión no cambia porque va en la columna 'indicador' del CSV de evidencia): Compacto de un renglón y
		// solo si pasa algo (orden armada, ejecución, episodio en curso o aviso), etiquetas sin precios ("H2 COMPRA", "H2 EJECUTADA") y
		// sin etiquetas en los días anteriores; sin nombre en el renglón de indicadores salvo en Completo; el panel se redibuja solo si cambió.
		public const string IndicatorVersion = "0.1.2";   // 0.1.2: Compacto con menos texto: día terminado en un renglón corto y la aceptación en la gráfica en un renglón (las plantillas, en el panel y en la alerta); 0.1.1: panel Compacto corto (el backtest pasa a Completo) y nombre corto en la gráfica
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
				return onChart && InfoPanel != MnqPanelMode.Completo ? string.Empty : (string.IsNullOrEmpty(Name) ? "MNQH2" : Name);
			}
		}

		private sealed class DayData
		{
			public DateTime TradeDate;
			// Nombre completo: NinjaTrader tiene su propio VolumeProfile en este espacio de nombres.
			public readonly MnqAmt.Core.VolumeProfile Rth = new MnqAmt.Core.VolumeProfile();
			public readonly List<long> Ranges = new List<long>();
			public readonly H1MinuteAggregator Agg = new H1MinuteAggregator();
			public DateTime FirstNy = DateTime.MaxValue, LastNy = DateTime.MinValue;
			public bool Done, StartOk;
			public int LastFedMinute = -1;
			public H2Day H2;
			public bool Tried;
			public double U = double.NaN;
			public string RefDate = "", RefNote = "";
			public bool BuyAcceptReported, SellAcceptReported, SignalReported;
			public string BuyTpl50 = "", BuyTpl25 = "", SellTpl50 = "", SellTpl25 = "";
		}

		private SessionClock clock;
		private TimeZoneInfo ntTz, ny;
		private double tickSize, tickValue;
		private bool instrumentOk;
		private DateTime contractFrom = DateTime.MinValue;
		private readonly SortedDictionary<DateTime, DayData> days = new SortedDictionary<DateTime, DayData>();
		private readonly Dictionary<DateTime, DayType> dayTypes = new Dictionary<DateTime, DayType>();
		private DayData active;
		private SimpleFont panelFont, markFont;
		private string logPath, evidenceDir, lastError;
		private long outOfOrder;
		private string summaryStamp, summaryText;
		private DateTime nextSummaryCheckUtc = DateTime.MinValue;
		private DateTime lastChartTradeDate = DateTime.MinValue;
		private string drawnPanel;           // último texto dibujado en el panel (null = sin panel)

		protected override void OnStateChange()
		{
			if (State == State.SetDefaults)
			{
				Description = "H2-v1 sin órdenes: aceptación afuera del valor de ayer, orden límite en el borde y su ejecución (misma lógica que el backtest).";
				Name = "MNQH2";
				Calculate = Calculate.OnBarClose;
				IsOverlay = true;
				DisplayInDataBox = false;
				DrawOnPricePanel = true;
				PaintPriceMarkers = false;
				IsSuspendedWhileInactive = false;
				MaximumBarsLookBack = MaximumBarsLookBack.TwoHundredFiftySix;

				DrawLevels = true;
				SoundAlert = true;
				WriteLog = true;
				ShowHistory = true;
				Risk50K = 250;
				Quantities50K = "2,5,10";
				Risk25K = 125;
				Quantities25K = "1,2,5";
				PanelPosition = TextPosition.TopRight;
				PanelFontSize = 11;
				InfoPanel = MnqPanelMode.Compacto;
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
					ny = SessionClock.FindNewYork();
					clock = new SessionClock(ny);
					MasterInstrument mi = Instrument.MasterInstrument;
					tickSize = mi.TickSize;
					tickValue = mi.TickSize * mi.PointValue;
					instrumentOk = mi.Name == "MNQ" && Math.Abs(mi.TickSize - 0.25) < 1e-9 && Math.Abs(mi.PointValue - 2.0) < 1e-9;
					contractFrom = FindContractFrom(mi);
					panelFont = new SimpleFont("Consolas", PanelFontSize);
					markFont = new SimpleFont("Consolas", 10);
					evidenceDir = ResolveEvidenceDir();
					if (BarsArray[0].Count > 0)
					{
						bool a0, i0;
						lastChartTradeDate = clock.Describe(TimeConv.ToUtc(BarsArray[0].GetTime(BarsArray[0].Count - 1), ntTz, out a0, out i0)).TradeDate;
					}
					if (WriteLog)
						logPath = Path.Combine(evidenceDir, "h2_grafica_" + InstrumentFileName() + ".csv");
				}
				catch (Exception ex)
				{
					lastError = "inicio: " + ex.Message;
				}
			}
		}

		protected override void OnBarUpdate()
		{
			if (clock == null)
				return;
			try
			{
				if (BarsInProgress == 1)
					OnTick();
				else if (BarsInProgress == 0 && (State == State.Realtime || CurrentBars[0] >= BarsArray[0].Count - 2))
					DrawInfo();
			}
			catch (Exception ex)
			{
				lastError = ex.Message;
			}
		}

		#region Datos
		private void OnTick()
		{
			bool amb, inv;
			DateTime utc = TimeConv.ToUtc(Times[1][0], ntTz, out amb, out inv);
			SessionInfo s = clock.Describe(utc);

			// La RTH del día activo terminó (llegó una operación posterior): se cierra el día.
			if (active != null && !active.Done && (s.TradeDate > active.TradeDate || (s.TradeDate == active.TradeDate && s.NyLocal.TimeOfDay >= SessionClock.RthEnd)))
				FinishDay(active);
			if (s.Segment != SessionSegment.Rth)
				return;

			long px = PriceGrid.ToTicks(Closes[1][0], tickSize);
			long vol = (long)Volumes[1][0];
			if (vol <= 0 || !PriceGrid.IsValidPrice(Closes[1][0], tickSize))
				return;
			DayData d = GetDay(s.TradeDate);
			if (d.Done)
				return;
			active = d;
			d.Rth.Add(px, vol, utc);
			if (s.NyLocal < d.FirstNy) d.FirstNy = s.NyLocal;
			if (s.NyLocal > d.LastNy) d.LastNy = s.NyLocal;

			DateTime rthStart = s.NyLocal.Date.Add(SessionClock.RthStart);
			int m = (int)Math.Floor((s.NyLocal - rthStart).TotalMinutes);
			H1Minute closed;
			if (d.Agg.Add(m, rthStart.AddMinutes(m), px, vol, out closed))
				OnMinute(d, closed);
		}

		private DayData GetDay(DateTime tradeDate)
		{
			DayData d;
			if (!days.TryGetValue(tradeDate, out d))
			{
				d = new DayData { TradeDate = tradeDate };
				days[tradeDate] = d;
			}
			return d;
		}

		private void FinishDay(DayData d)
		{
			H1Minute closed;
			if (d.Agg.Flush(out closed))
				OnMinute(d, closed);
			if (d.H2 != null)
			{
				d.H2.Finish();
				CheckEvents(d);
			}
			d.Done = true;
			WriteLogFile();
		}

		private void OnMinute(DayData d, H1Minute b)
		{
			if (b.M <= d.LastFedMinute) { outOfOrder++; return; }
			d.LastFedMinute = b.M;
			d.Ranges.Add(b.H - b.L);

			if (!d.Tried)
			{
				d.Tried = true;
				d.StartOk = d.FirstNy <= d.TradeDate.Add(SessionClock.RthStart).AddMinutes(5);
				PrepareH2(d);
			}
			if (d.H2 == null)
				return;
			d.H2.Add(b);
			CheckEvents(d);
		}

		/// <summary>Aceptación (orden armada) y ejecución, en ese orden: en un mismo minuto puede armarse y ejecutarse.</summary>
		private void CheckEvents(DayData d)
		{
			H2Day h = d.H2;
			if (h.Sell.AcceptMinute >= 0 && !d.SellAcceptReported) { d.SellAcceptReported = true; OnAccept(d, h.Sell); }
			if (h.Buy.AcceptMinute >= 0 && !d.BuyAcceptReported) { d.BuyAcceptReported = true; OnAccept(d, h.Buy); }
			if (h.Signal != null && !d.SignalReported) { d.SignalReported = true; OnSignal(d); }
		}

		/// <summary>Referencia = RTH del día hábil anterior, completo (como 'COMPLETO' en las capturas). Distancias desde su U.</summary>
		private void PrepareH2(DayData d)
		{
			DateTime p = PreviousWeekday(d.TradeDate);
			d.RefDate = p.ToString("yyyy-MM-dd", Inv);
			DayData pd;
			string why = null;
			if (!d.StartOk) why = "el día empezó a cargarse tarde (falta el inicio de la RTH)";
			else if (!days.TryGetValue(p, out pd) || !pd.Done) why = "el día anterior no está cargado (subí 'Días a cargar')";
			else if (!IsComplete(pd)) why = "el día anterior no está completo (" + CompletenessNote(pd) + ")";
			else if (LookupDayType(d.TradeDate) != DayType.Regular) why = "día especial o feriado";
			if (why != null) { d.RefNote = why; return; }

			pd = days[p];
			long val, vah;
			pd.Rth.ValueArea(LevelsBuilder.ValueAreaPercent, out val, out vah);
			double u = H1Rules.UnitTicks(pd.Ranges);
			int probe, entryOff, stopOff;
			if (!H2Rules.Params(u, out probe, out entryOff, out stopOff)) { d.RefNote = "sin escala del día anterior"; return; }
			d.U = u;
			d.H2 = new H2Day(vah, val, probe, entryOff, stopOff);
			d.RefNote = "U " + Pts(u) + " pts";
			if (DrawLevels && (ShowHistory || IsLastDay(d)))
				DrawDayLevels(d);
		}

		private bool IsComplete(DayData d)
		{
			return CompletenessNote(d) == null;
		}

		private string CompletenessNote(DayData d)
		{
			if (!d.Done) return "en curso";
			if (d.FirstNy > d.TradeDate.Add(SessionClock.RthStart).AddMinutes(5)) return "inicio tardío";
			if (d.LastNy < d.TradeDate.Add(SessionClock.RthEnd).AddMinutes(-5)) return "fin temprano";
			if (LookupDayType(d.TradeDate) != DayType.Regular) return "feriado o cierre especial";
			if (contractFrom != DateTime.MinValue && d.TradeDate < contractFrom) return "antes del rollover";
			return null;
		}

		/// <summary>La aceptación arma la orden límite: dibuja nivel, stop y objetivo hasta las 15:30 y avisa.</summary>
		private void OnAccept(DayData d, H2SideInfo s)
		{
			string t50 = Template("Only50K", Risk50K, Quantities50K, s.RiskTicks);
			string t25 = Template("Only25K", Risk25K, Quantities25K, s.RiskTicks);
			if (s.Direction > 0) { d.BuyTpl50 = t50; d.BuyTpl25 = t25; }
			else { d.SellTpl50 = t50; d.SellTpl25 = t25; }
			if (ShowHistory || IsLastDay(d))
			{
				DateTime a = NyToNt(s.AcceptNy.AddMinutes(1));
				DateTime b = NyToNt(d.TradeDate.Add(SessionClock.RthStart).AddMinutes(H2Rules.EntryLastEnd));
				DrawOrderLines(d, s, a, b, DashStyleHelper.Dash);
				string tag = SideTag(d, s) + "_aceptada";
				// Compacto: solo "H2 COMPRA" junto a las líneas (la hora es la posición en la gráfica; los precios, en el panel mientras la
				// orden vive, y todo en la alerta) y nada en los días anteriores. Completo: hora, precios y plantillas, como antes.
				bool full = InfoPanel == MnqPanelMode.Completo;
				if (full || IsLastDay(d))
				{
					string text = full
						? "H2 " + s.Name + " ACEPTADA " + s.AcceptNy.AddMinutes(1).ToString("HH:mm", Inv) + " ET\nlímite " + Price(s.Level) + " | stop " + Price(s.Stop) + " | objetivo "
							+ Price(s.Target) + "\n50K: " + t50 + "\n25K: " + t25
						: "H2 " + s.Name;
					Draw.Text(this, tag, false, text, a,
						(s.Direction > 0 ? s.Target + 12 : s.Target - 12) * tickSize, 0, Brushes.White, markFont, System.Windows.TextAlignment.Left,
						Brushes.Transparent, Brushes.Black, 60);
				}
			}
			if (SoundAlert && State == State.Realtime)
			{
				string msg = "H2 " + s.Name + " ACEPTADA MNQ: límite " + Price(s.Level) + " hasta 15:30 ET | stop " + Price(s.Stop) + " | objetivo "
					+ Price(s.Target) + " | 50K " + t50 + " | 25K " + t25;
				Alert("MNQH2_" + d.TradeDate.ToString("yyyyMMdd", Inv) + "_" + s.Name, Priority.Medium, msg,
					Path.Combine(Core.Globals.InstallDir, "sounds", "Alert2.wav"), 0, Brushes.DarkSlateBlue, Brushes.White);
			}
			WriteLogFile();
		}

		/// <summary>El precio atravesó la orden por 1 tick: entrada según la regla del backtest.</summary>
		private void OnSignal(DayData d)
		{
			H2Signal s = d.H2.Signal;
			H2SideInfo side = s.Direction > 0 ? d.H2.Buy : d.H2.Sell;
			string t50 = s.Direction > 0 ? d.BuyTpl50 : d.SellTpl50;
			string t25 = s.Direction > 0 ? d.BuyTpl25 : d.SellTpl25;
			if (ShowHistory || IsLastDay(d))
			{
				DateTime a = NyToNt(s.AcceptNy.AddMinutes(1));
				DateTime f = NyToNt(s.FillNy.AddMinutes(1));
				DateTime endNt = NyToNt(d.TradeDate.Add(SessionClock.RthStart).AddMinutes(H2Rules.ExitEnd));
				DrawOrderLines(d, side, a, f, DashStyleHelper.Dash);        // la orden esperó hasta la ejecución
				string tag = SideTag(d, side) + "_ejecutada";
				if (s.Direction < 0)
					Draw.ArrowDown(this, tag + "_flecha", false, f, (s.Entry + 8) * tickSize, Brushes.OrangeRed);
				else
					Draw.ArrowUp(this, tag + "_flecha", false, f, (s.Entry - 8) * tickSize, Brushes.DeepSkyBlue);
				Draw.Line(this, tag + "_entrada", false, f, s.Entry * tickSize, endNt, s.Entry * tickSize, Brushes.White, DashStyleHelper.Solid, 1);
				Draw.Line(this, tag + "_stop", false, f, s.Stop * tickSize, endNt, s.Stop * tickSize, Brushes.Red, DashStyleHelper.Solid, 2);
				Draw.Line(this, tag + "_objetivo", false, f, s.Target * tickSize, endNt, s.Target * tickSize, Brushes.LimeGreen, DashStyleHelper.Solid, 2);
				// Compacto: "H2 EJECUTADA" (la flecha ya dice el lado y la hora) y nada en los días anteriores. Completo: lado y hora.
				bool full = InfoPanel == MnqPanelMode.Completo;
				if (full || IsLastDay(d))
					Draw.Text(this, tag + "_texto", false, full ? "H2 " + s.Side + " EJECUTADA " + s.FillNy.AddMinutes(1).ToString("HH:mm", Inv) + " ET" : "H2 EJECUTADA", f,
						(s.Direction > 0 ? s.Stop - 12 : s.Stop + 12) * tickSize, 0, Brushes.White, markFont, System.Windows.TextAlignment.Left,
						Brushes.Transparent, Brushes.Black, 60);
			}
			if (SoundAlert && State == State.Realtime)
			{
				string msg = "H2 " + s.Side + " EJECUTADA MNQ (regla: el precio atravesó el límite): entrada " + Price(s.Entry) + " | stop " + Price(s.Stop)
					+ " | objetivo " + Price(s.Target) + " | 50K " + t50 + " | 25K " + t25;
				Alert("MNQH2_" + d.TradeDate.ToString("yyyyMMdd", Inv) + "_ejecutada", Priority.High, msg,
					Path.Combine(Core.Globals.InstallDir, "sounds", "Alert4.wav"), 0, Brushes.DarkGreen, Brushes.White);
			}
			WriteLogFile();
		}

		/// <summary>Regla del backtest (BT-v1): la plantilla con más contratos cuyo stop queda igual o más lejos que el stop estructural.</summary>
		private string Template(string prefix, double riskUsd, string quantities, long structuralTicks)
		{
			string best = null;
			int bestQ = 0;
			foreach (string part in (quantities ?? "").Split(new[] { ',', ';', ' ' }, StringSplitOptions.RemoveEmptyEntries))
			{
				int q;
				if (!int.TryParse(part, NumberStyles.Integer, Inv, out q) || q < 1) continue;
				long stopTicks = (long)Math.Floor(riskUsd / (q * tickValue) + 1e-9);   // igual que AtmPlan.Build
				if (stopTicks >= structuralTicks && q > bestQ) { bestQ = q; best = prefix + " x" + q + " (stop " + Pts(stopTicks) + " pts)"; }
			}
			return best ?? "ninguna plantilla cubre la estructura: NO OPERAR";
		}
		#endregion

		#region Dibujo y panel
		private void DrawDayLevels(DayData d)
		{
			H2Day h = d.H2;
			DateTime a = NyToNt(d.TradeDate.Add(SessionClock.RthStart));
			DateTime b = NyToNt(d.TradeDate.Add(SessionClock.RthEnd));
			string tag = "MNQH2_" + d.TradeDate.ToString("yyyyMMdd", Inv);
			Draw.Line(this, tag + "_vah", false, a, h.Vah * tickSize, b, h.Vah * tickSize, Brushes.Goldenrod, DashStyleHelper.Solid, 1);
			Draw.Line(this, tag + "_val", false, a, h.Val * tickSize, b, h.Val * tickSize, Brushes.Goldenrod, DashStyleHelper.Solid, 1);
			Draw.Line(this, tag + "_salida_arriba", false, a, (h.Vah + h.ProbeTicks) * tickSize, b, (h.Vah + h.ProbeTicks) * tickSize, Brushes.SteelBlue, DashStyleHelper.Dot, 1);
			Draw.Line(this, tag + "_salida_abajo", false, a, (h.Val - h.ProbeTicks) * tickSize, b, (h.Val - h.ProbeTicks) * tickSize, Brushes.SteelBlue, DashStyleHelper.Dot, 1);
		}

		private void DrawOrderLines(DayData d, H2SideInfo s, DateTime from, DateTime to, DashStyleHelper style)
		{
			string tag = SideTag(d, s);
			Draw.Line(this, tag + "_limite", false, from, s.Level * tickSize, to, s.Level * tickSize, Brushes.White, style, 2);
			Draw.Line(this, tag + "_stop_orden", false, from, s.Stop * tickSize, to, s.Stop * tickSize, Brushes.Red, style, 1);
			Draw.Line(this, tag + "_objetivo_orden", false, from, s.Target * tickSize, to, s.Target * tickSize, Brushes.LimeGreen, style, 1);
		}

		private static string SideTag(DayData d, H2SideInfo s)
		{
			return "MNQH2_" + d.TradeDate.ToString("yyyyMMdd", Inv) + "_" + (s.Direction > 0 ? "compra" : "venta");
		}

		/// <summary>True para el día de la última vela cargada y los que llegan en tiempo real (con "Mostrar días anteriores" = no).</summary>
		private bool IsLastDay(DayData d)
		{
			return d.TradeDate >= lastChartTradeDate;
		}

		private void DrawInfo()
		{
			if (InfoPanel == MnqPanelMode.Oculto)
				return;   // las líneas, la flecha y la alerta siguen
			if (InfoPanel == MnqPanelMode.Completo)
				ReloadSummaryIfChanged();   // la medición del backtest solo se muestra en Completo: en Compacto no se mira el archivo
			string text = InfoPanel == MnqPanelMode.Compacto ? CompactPanel() : FullPanel();
			if (text == drawnPanel)
				return;   // mismo texto: no se vuelve a dibujar
			if (text == null)
				RemoveDrawObject("MNQH2_panel");
			else
				Draw.TextFixed(this, "MNQH2_panel", text, PanelPosition, Brushes.White, panelFont, Brushes.Transparent, Brushes.Black, 75);
			drawnPanel = text;
		}

		private string Warnings()
		{
			string w = !instrumentOk ? " | AVISO: no es MNQ" : (BarsPeriod.BarsPeriodType != BarsPeriodType.Minute || BarsPeriod.Value != 1 ? " | AVISO: usar 1 minuto" : "");
			if (lastError != null) w += " | error: " + lastError;
			return w;
		}

		/// <summary>
		/// Un renglón, y solo cuando hay algo que mirar hoy (H2 se observa, no se opera, desde el 03/12): la orden armada que todavía
		/// vale (lado y límite), la ejecución (entrada, stop y objetivo) o un episodio en curso (n/7); o un aviso (sin referencia, no es
		/// MNQ, no es 1 minuto, error). Esperando, día terminado sin operación u orden vencida: null = sin panel. Lo que sale de aquí
		/// queda en Completo (umbrales de salida, motivo del día, plantillas 50K/25K, hora de la aceptación, backtest) y las plantillas
		/// también en la alerta. Los niveles los dibuja MNQMapa; la hora de cada hecho es su lugar en la gráfica.
		/// </summary>
		private string CompactPanel()
		{
			DayData d = active;
			H2Day h = d == null ? null : d.H2;
			string line = null;
			if (d != null && !d.Done && h == null && d.RefNote.Length > 0)
				line = "H2: sin referencia — " + d.RefNote;
			else if (d != null && !d.Done && h != null)
			{
				H2Signal s = h.Signal;
				if (s != null)
					line = "H2 " + s.Side + " ejecutada a " + Price(s.Entry) + " · stop " + Price(s.Stop) + " · objetivo " + Price(s.Target);
				else
				{
					var parts = new List<string>();
					foreach (H2SideInfo x in new[] { h.Buy, h.Sell })
					{
						if (x.State == H2SideState.Armed && h.IsLive(x))
							parts.Add(x.Name + " aceptada · límite " + Price(x.Level) + " hasta 15:30");
						else if (x.State == H2SideState.Episode)
							parts.Add(x.Name + " afuera " + x.Count + "/7");
					}
					if (parts.Count > 0)
						line = "H2 " + string.Join(" · ", parts);
				}
			}
			string w = Warnings();
			return w.Length > 0 ? (line ?? "H2") + w : line;
		}

		private string FullPanel()
		{
			var sb = new StringBuilder();
			sb.AppendLine("MNQH2 v" + IndicatorVersion + " | " + H2Version + " aceptación afuera | solo observa: no envía órdenes ni lee cuentas");
			if (!instrumentOk) sb.AppendLine("AVISO: el instrumento no es MNQ (tick 0,25, USD 2/pt): los montos no aplican.");
			if (BarsPeriod.BarsPeriodType != BarsPeriodType.Minute || BarsPeriod.Value != 1) sb.AppendLine("AVISO: usar en un gráfico de 1 minuto.");
			DayData d = active;
			if (d == null)
				sb.AppendLine("Esperando operaciones de la RTH (09:30-16:00 ET).");
			else
			{
				sb.AppendLine("Día " + d.TradeDate.ToString("yyyy-MM-dd", Inv) + (d.Done ? " (terminado)" : "") + " | referencia " + d.RefDate + ": " + d.RefNote);
				H2Day h = d.H2;
				if (h != null)
				{
					sb.AppendLine("Valor de ayer: VAH " + Price(h.Vah) + " | VAL " + Price(h.Val) + " | U " + Pts(d.U) + " pts");
					sb.AppendLine("Regla: 1) una barra de 5 min sale a ≥ " + Price(h.Vah + h.ProbeTicks) + " (o ≤ " + Price(h.Val - h.ProbeTicks) + "); 2) 7 barras seguidas cierran afuera;");
					sb.AppendLine("       3) orden límite COMPRA " + Price(h.BuyLevel) + " / VENTA " + Price(h.SellLevel) + " hasta 15:30, stop 0,5 U adentro del valor, objetivo 2 x riesgo.");
					sb.AppendLine(LongSide(d, h.Buy));
					sb.AppendLine(LongSide(d, h.Sell));
					if (h.Signal != null)
					{
						H2Signal s = h.Signal;
						sb.AppendLine("EJECUTADA " + s.Side + " " + s.FillNy.AddMinutes(1).ToString("HH:mm", Inv) + " ET: entrada " + Price(s.Entry) + " | stop " + Price(s.Stop)
							+ " (" + Pts(s.RiskTicks) + " pts) | objetivo " + Price(s.Target) + " (" + Pts(s.RewardTicks) + " pts)");
					}
					else
						sb.AppendLine("Sin ejecución todavía (" + h.Reason.Replace('_', ' ') + "). Máximo 1 por día.");
				}
			}
			if (summaryText != null) sb.AppendLine(summaryText);
			if (outOfOrder > 0) sb.AppendLine("Minutos fuera de orden ignorados: " + outOfOrder.ToString(Inv));
			if (lastError != null) sb.AppendLine("Error interno: " + lastError);
			sb.Append("Sim101 puede ejecutar un límite con solo tocarlo; la regla cuenta la entrada recién cuando el precio lo atraviesa por 1 tick.");
			return sb.ToString();
		}

		private string LongSide(DayData d, H2SideInfo s)
		{
			string n = s.Name + (s.Direction > 0 ? " (arriba del VAH)" : " (abajo del VAL)");
			switch (s.State)
			{
				case H2SideState.Episode:
					return n + ": afuera " + s.Count + "/7 barras de 5 min (vuelve a esperar si una cierra adentro del valor) | rechazos hoy " + s.Rejections;
				case H2SideState.Armed:
					if (!d.H2.IsLive(s) && d.H2.Signal == null)
						return n + ": aceptada " + s.AcceptNy.AddMinutes(1).ToString("HH:mm", Inv) + ", la orden venció a las 15:30 sin ejecutarse";
					return n + ": ACEPTADA " + s.AcceptNy.AddMinutes(1).ToString("HH:mm", Inv) + " | límite " + Price(s.Level) + " | stop " + Price(s.Stop) + " ("
						+ Pts(s.RiskTicks) + " pts) | objetivo " + Price(s.Target) + " | 50K " + (s.Direction > 0 ? d.BuyTpl50 : d.SellTpl50)
						+ " | 25K " + (s.Direction > 0 ? d.BuyTpl25 : d.SellTpl25);
				default:
					return n + ": esperando una salida del valor | episodios hoy " + s.Episodes + ", rechazos " + s.Rejections;
			}
		}

		/// <summary>Relee evidencia\backtest_resumen.csv si cambió (como mucho cada 10 s): la medición de H2 que escribe el backtest.</summary>
		private void ReloadSummaryIfChanged()
		{
			DateTime now = DateTime.UtcNow;
			if (now < nextSummaryCheckUtc || evidenceDir == null)
				return;
			nextSummaryCheckUtc = now.AddSeconds(10);
			string f = Path.Combine(evidenceDir, "backtest_resumen.csv");
			string st = File.Exists(f) ? File.GetLastWriteTimeUtc(f).Ticks.ToString(Inv) + "/" + new FileInfo(f).Length.ToString(Inv) : "-";
			if (st == summaryStamp)
				return;
			summaryStamp = st;
			try
			{
				if (!File.Exists(f)) { summaryText = null; return; }
				var lines = new List<string>();
				using (var fs = new FileStream(f, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
				using (var sr = new StreamReader(fs, Encoding.UTF8))
				{
					string l;
					while ((l = sr.ReadLine()) != null) lines.Add(l);
				}
				var parts = new List<string>();
				int daysN = 0;
				foreach (BtSummary s in BtCsv.ParseSummary(lines, new List<string>()))
				{
					if (s.Setup != H2Version || s.Trades <= 0) continue;
					daysN = s.Days;
					parts.Add(s.Account + " " + s.Wins + "/" + s.Trades + " ganan, USD " + s.TotalUsd.ToString("+#,##0.00;-#,##0.00;0", Ar));
				}
				// El estado de validación no está en el archivo: H2 sigue sin validar (menos de 30 operaciones por contrato al 29/11/2026).
				summaryText = parts.Count == 0 ? null : "Backtest H2 (" + daysN + " días, plantillas): " + string.Join(" · ", parts) + " · NO VALIDADO";
			}
			catch (Exception) { summaryText = null; summaryStamp = null; }
		}
		#endregion

		#region Registro
		private string ResolveEvidenceDir()
		{
			string defaultDir = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", "captures");
			string configPath = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", CaptureFolder.ConfigFileName);
			string configText = File.Exists(configPath) ? File.ReadAllText(configPath) : null;
			string origin;
			string dir = CaptureFolder.Resolve(configText, defaultDir, Directory.Exists, out origin);
			Directory.CreateDirectory(dir);
			return dir;
		}

		private string InstrumentFileName()
		{
			string inst = Instrument.FullName.Replace(' ', '_').Replace('#', 'X');
			foreach (char c in Path.GetInvalidFileNameChars())
				inst = inst.Replace(c, '_');
			return inst;
		}

		/// <summary>Reescribe el registro con todos los días evaluados en esta carga (pocos KB).</summary>
		private void WriteLogFile()
		{
			if (logPath == null)
				return;
			try
			{
				var sb = new StringBuilder();
				sb.AppendLine("version,indicador,fecha,referencia,nota,vah,val,u_ticks,salida_ticks,entrada_off_ticks,stop_off_ticks,resultado,lado,aceptacion_ny,"
					+ "entrada_ny,entrada,stop,objetivo,riesgo_ticks,recompensa_ticks,plantilla_50k,plantilla_25k,dia_completo");
				foreach (DayData d in days.Values)
				{
					H2Day h = d.H2;
					if (h == null && d.RefNote.Length == 0) continue;
					H2Signal s = h == null ? null : h.Signal;
					sb.AppendLine(string.Join(",", new[]
					{
						H2Version, IndicatorVersion, d.TradeDate.ToString("yyyy-MM-dd", Inv), d.RefDate, Csv(d.RefNote),
						h == null ? "" : P(h.Vah), h == null ? "" : P(h.Val), double.IsNaN(d.U) ? "" : d.U.ToString("0.##", Inv),
						h == null ? "" : h.ProbeTicks.ToString(Inv), h == null ? "" : h.EntryOffsetTicks.ToString(Inv), h == null ? "" : h.StopOffsetTicks.ToString(Inv),
						h == null ? "sin_referencia" : (d.Done || s != null ? h.Reason : "en_curso"),
						s == null ? "" : s.Side, s == null ? "" : s.AcceptNy.ToString("yyyy-MM-dd HH:mm", Inv), s == null ? "" : s.FillNy.ToString("yyyy-MM-dd HH:mm", Inv),
						s == null ? "" : P(s.Entry), s == null ? "" : P(s.Stop), s == null ? "" : P(s.Target),
						s == null ? "" : s.RiskTicks.ToString(Inv), s == null ? "" : s.RewardTicks.ToString(Inv),
						s == null ? "" : Csv(s.Direction > 0 ? d.BuyTpl50 : d.SellTpl50), s == null ? "" : Csv(s.Direction > 0 ? d.BuyTpl25 : d.SellTpl25),
						d.Done ? (IsComplete(d) ? "1" : "0") : ""
					}));
				}
				string tmp = logPath + ".tmp";
				File.WriteAllText(tmp, sb.ToString(), new UTF8Encoding(false));
				if (File.Exists(logPath)) File.Replace(tmp, logPath, null);
				else File.Move(tmp, logPath);
			}
			catch (Exception ex)
			{
				lastError = "registro: " + ex.Message;
			}
		}

		private static string Csv(string s)
		{
			if (string.IsNullOrEmpty(s)) return "";
			return s.IndexOfAny(new[] { ',', '"', '\n' }) < 0 ? s : "\"" + s.Replace("\"", "\"\"") + "\"";
		}
		#endregion

		#region Utilidades
		private DateTime NyToNt(DateTime nyLocal)
		{
			return TimeZoneInfo.ConvertTimeFromUtc(TimeConv.NyToUtc(nyLocal, ny), ntTz);
		}

		private string Price(long ticks) { return (ticks * tickSize).ToString("#,##0.00", Ar); }
		private string P(long ticks) { return (ticks * tickSize).ToString("0.##", Inv); }
		private string Pts(double ticks) { return (ticks * tickSize).ToString("0.##", Ar); }

		private static DateTime PreviousWeekday(DateTime d)
		{
			d = d.AddDays(-1);
			while (d.DayOfWeek == DayOfWeek.Saturday || d.DayOfWeek == DayOfWeek.Sunday) d = d.AddDays(-1);
			return d;
		}

		private DayType LookupDayType(DateTime tradeDate)
		{
			DayType dt;
			if (dayTypes.TryGetValue(tradeDate, out dt))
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
		#endregion

		#region Properties
		[Display(Name = "Panel", Description = "Compacto: un renglón solo cuando hay algo que mirar hoy (orden armada con su límite, ejecución con entrada/stop/objetivo, episodio en curso) o un aviso; si no, sin panel. En la gráfica, «H2 COMPRA» / «H2 VENTA» y «H2 EJECUTADA» sin precios, solo en el último día. Sin nombre en el renglón de indicadores. Completo: todo el detalle, con la regla, las plantillas, la medición del backtest, etiquetas con hora y precios y el nombre en el renglón de indicadores. Oculto: sin panel (líneas, flechas y alertas siguen).", GroupName = "1. Gráfica", Order = 0)]
		public MnqPanelMode InfoPanel { get; set; }

		[Display(Name = "Dibujar valor de ayer y umbral de salida", Description = "VAH y VAL de la RTH anterior (dorado) y el umbral que inicia un episodio (azul punteado).", GroupName = "1. Gráfica", Order = 1)]
		public bool DrawLevels { get; set; }

		[Display(Name = "Mostrar días anteriores", Description = "Sí: dibuja también las aceptaciones y ejecuciones de los días cargados (lo mismo que mide el backtest). No: solo el día actual.", GroupName = "1. Gráfica", Order = 2)]
		public bool ShowHistory { get; set; }

		[Display(Name = "Alertas con sonido", Description = "Alerta de NinjaTrader cuando una aceptación arma la orden límite y cuando el precio la ejecuta, solo en tiempo real.", GroupName = "1. Gráfica", Order = 3)]
		public bool SoundAlert { get; set; }

		[Display(Name = "Posición del panel", GroupName = "1. Gráfica", Order = 4)]
		public TextPosition PanelPosition { get; set; }

		[Range(8, 24)]
		[Display(Name = "Tamaño de fuente", GroupName = "1. Gráfica", Order = 5)]
		public int PanelFontSize { get; set; }

		[Range(1, 100000)]
		[Display(Name = "Riesgo de las plantillas 50K (USD)", Description = "El de las plantillas Only50K (mnq.ps1 atm). Solo sirve para sugerir cuál cubre la estructura.", GroupName = "2. Plantillas", Order = 1)]
		public double Risk50K { get; set; }

		[Display(Name = "Cantidades 50K", Description = "Contratos de las plantillas Only50K, separados por coma.", GroupName = "2. Plantillas", Order = 2)]
		public string Quantities50K { get; set; }

		[Range(1, 100000)]
		[Display(Name = "Riesgo de las plantillas 25K (USD)", Description = "El de las plantillas Only25K (mnq.ps1 atm).", GroupName = "2. Plantillas", Order = 3)]
		public double Risk25K { get; set; }

		[Display(Name = "Cantidades 25K", Description = "Contratos de las plantillas Only25K, separados por coma.", GroupName = "2. Plantillas", Order = 4)]
		public string Quantities25K { get; set; }

		[Display(Name = "Registrar días en evidencia", Description = "Escribe h2_grafica_<instrumento>.csv en la carpeta de capturas para contrastar la gráfica con el backtest.", GroupName = "3. Registro", Order = 1)]
		public bool WriteLog { get; set; }
		#endregion
	}
}

#region NinjaScript generated code. Neither change nor remove.

namespace NinjaTrader.NinjaScript.Indicators
{
	public partial class Indicator : NinjaTrader.Gui.NinjaScript.IndicatorRenderBase
	{
		private MNQH2[] cacheMNQH2;
		public MNQH2 MNQH2()
		{
			return MNQH2(Input);
		}

		public MNQH2 MNQH2(ISeries<double> input)
		{
			if (cacheMNQH2 != null)
				for (int idx = 0; idx < cacheMNQH2.Length; idx++)
					if (cacheMNQH2[idx] != null &&  cacheMNQH2[idx].EqualsInput(input))
						return cacheMNQH2[idx];
			return CacheIndicator<MNQH2>(new MNQH2(), input, ref cacheMNQH2);
		}
	}
}

namespace NinjaTrader.NinjaScript.MarketAnalyzerColumns
{
	public partial class MarketAnalyzerColumn : MarketAnalyzerColumnBase
	{
		public Indicators.MNQH2 MNQH2()
		{
			return indicator.MNQH2(Input);
		}

		public Indicators.MNQH2 MNQH2(ISeries<double> input )
		{
			return indicator.MNQH2(input);
		}
	}
}

namespace NinjaTrader.NinjaScript.Strategies
{
	public partial class Strategy : NinjaTrader.Gui.NinjaScript.StrategyRenderBase
	{
		public Indicators.MNQH2 MNQH2()
		{
			return indicator.MNQH2(Input);
		}

		public Indicators.MNQH2 MNQH2(ISeries<double> input )
		{
			return indicator.MNQH2(input);
		}
	}
}

#endregion
