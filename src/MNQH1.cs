// MNQH1 - indicador observador de la hipótesis H1-v2 (NinjaTrader 8).
// NO envía, cancela ni modifica órdenes y NO lee cuentas: solo dibuja y avisa.
// Con una serie de 1 tick (cada operación, sin Tick Replay) arma el perfil RTH del día anterior (VolumeProfile de MnqAmtCore.cs,
// el mismo cálculo de las capturas) y las barras de 1 minuto RTH; las pasa por H1Core.cs, la misma lógica que tools/fase_b.py
// usa en el backtest. Registra cada día en evidencia\h1_grafica_<instrumento>.csv para contrastarlo con Python (mnq.ps1 faseb).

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
#endregion

// This namespace holds indicators in this folder and is required. Do not change it.
namespace NinjaTrader.NinjaScript.Indicators
{
	public class MNQH1 : Indicator
	{
		public const string H1Version = "H1-v2";
		public const string IndicatorVersion = "0.1.1";   // 0.1.1: panel Compacto / Completo / Oculto
		private const int RthMinutes = 390;
		private const int BaseDays = 10, BaseMin = 5;
		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");
		private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

		private sealed class DayData
		{
			public DateTime TradeDate;
			// Nombre completo: NinjaTrader tiene su propio VolumeProfile en este espacio de nombres.
			public readonly MnqAmt.Core.VolumeProfile Rth = new MnqAmt.Core.VolumeProfile();
			public readonly List<long> Ranges = new List<long>();
			public readonly Dictionary<int, long> SlotVol = new Dictionary<int, long>();
			public readonly H1MinuteAggregator Agg = new H1MinuteAggregator();
			public DateTime FirstNy = DateTime.MaxValue, LastNy = DateTime.MinValue;
			public bool Done, StartOk;
			public int LastFedMinute = -1;
			public H1Day H1;
			public bool H1Tried;
			public string RefDate = "", RefNote = "";
			public bool SignalReported;
			public double Rvol = double.NaN;
			public string VolClass = "NO_EVALUABLE";
			public string Tpl50 = "", Tpl25 = "";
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
		private string logPath, lastError;
		private long outOfOrder;

		protected override void OnStateChange()
		{
			if (State == State.SetDefaults)
			{
				Description = "H1-v2 sin órdenes: área de valor RTH del día anterior, umbrales de sonda y señales de rechazo (misma lógica que el backtest).";
				Name = "MNQH1";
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
					if (WriteLog)
						logPath = ResolveLogPath();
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
					DrawPanel();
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
			if (d.H1 != null)
				d.H1.Finish();
			d.Done = true;
			WriteLogFile();
		}

		private void OnMinute(DayData d, H1Minute b)
		{
			if (b.M <= d.LastFedMinute) { outOfOrder++; return; }
			d.LastFedMinute = b.M;
			d.Ranges.Add(b.H - b.L);
			long sv;
			d.SlotVol.TryGetValue(b.M / 5, out sv);
			d.SlotVol[b.M / 5] = sv + b.Volume;

			if (!d.H1Tried)
			{
				d.H1Tried = true;
				d.StartOk = d.FirstNy <= d.TradeDate.Add(SessionClock.RthStart).AddMinutes(5);
				PrepareH1(d);
			}
			if (d.H1 == null)
				return;
			d.H1.Add(b);
			if (d.H1.Signal != null && !d.SignalReported)
			{
				d.SignalReported = true;
				OnSignal(d);
			}
		}

		/// <summary>Referencia = RTH del día hábil anterior, completo (como 'COMPLETO' en las capturas). Parámetros v2 desde su U.</summary>
		private void PrepareH1(DayData d)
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
			long poc = pd.Rth.PocTicks;
			double u = H1Rules.UnitTicks(pd.Ranges);
			int probe, stop;
			if (!H1Rules.V2Params(u, out probe, out stop)) { d.RefNote = "sin escala del día anterior"; return; }
			d.H1 = new H1Day(vah, val, poc, probe, stop);
			d.RefNote = "U " + Pts(u) + " pts";
			if (DrawLevels)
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

		private void OnSignal(DayData d)
		{
			H1Signal s = d.H1.Signal;
			// Volumen de la sonda (VOL-v1): tramo de 5 min de la sonda contra la mediana de las 10 sesiones completas anteriores.
			long vol;
			if (d.SlotVol.TryGetValue(s.ProbeSlot, out vol))
			{
				var vals = new List<long>();
				var prev = new List<DayData>();
				foreach (DayData x in days.Values)
					if (x.TradeDate < d.TradeDate && IsComplete(x)) prev.Add(x);
				for (int i = Math.Max(0, prev.Count - BaseDays); i < prev.Count; i++)
				{
					long v;
					if (prev[i].SlotVol.TryGetValue(s.ProbeSlot, out v)) vals.Add(v);
				}
				if (vals.Count >= BaseMin)
				{
					double med = H1Rules.UnitTicks(vals);
					if (med > 0) { d.Rvol = vol / med; d.VolClass = d.Rvol < 1.0 ? "POCO" : "MUCHO"; }
				}
			}
			d.Tpl50 = Template("Only50K", Risk50K, Quantities50K, s.RiskTicks);
			d.Tpl25 = Template("Only25K", Risk25K, Quantities25K, s.RiskTicks);

			string side = s.Direction < 0 ? "VENTA" : "COMPRA";
			DateTime tNt = NyToNt(s.TriggerNy.AddMinutes(1));
			DateTime endNt = NyToNt(d.TradeDate.Add(SessionClock.RthStart).AddMinutes(H1Rules.ExitEnd));
			string tag = "MNQH1_" + d.TradeDate.ToString("yyyyMMdd", Inv);
			if (s.Direction < 0)
				Draw.ArrowDown(this, tag + "_flecha", false, tNt, (s.Entry + 8) * tickSize, Brushes.OrangeRed);
			else
				Draw.ArrowUp(this, tag + "_flecha", false, tNt, (s.Entry - 8) * tickSize, Brushes.DeepSkyBlue);
			Draw.Line(this, tag + "_entrada", false, tNt, s.Entry * tickSize, endNt, s.Entry * tickSize, Brushes.White, DashStyleHelper.Solid, 1);
			Draw.Line(this, tag + "_stop", false, tNt, s.Stop * tickSize, endNt, s.Stop * tickSize, Brushes.Red, DashStyleHelper.Solid, 2);
			Draw.Line(this, tag + "_objetivo", false, tNt, s.Target * tickSize, endNt, s.Target * tickSize, Brushes.LimeGreen, DashStyleHelper.Solid, 2);
			Draw.Text(this, tag + "_texto", false, "H1 " + side + " " + s.TriggerNy.AddMinutes(1).ToString("HH:mm", Inv) + " ET\nstop " + Pts(s.RiskTicks)
				+ " pts | objetivo " + Pts(s.RewardTicks) + " pts\n50K: " + d.Tpl50 + "\n25K: " + d.Tpl25, tNt, (s.Direction < 0 ? s.Stop + 20 : s.Stop - 20) * tickSize,
				0, Brushes.White, markFont, System.Windows.TextAlignment.Left, Brushes.Transparent, Brushes.Black, 60);

			if (SoundAlert && State == State.Realtime)
			{
				string msg = "H1 " + side + " MNQ: entrada " + Price(s.Entry) + " | stop " + Price(s.Stop) + " | objetivo " + Price(s.Target)
					+ " | 50K " + d.Tpl50 + " | 25K " + d.Tpl25 + " | volumen de la sonda " + d.VolClass;
				Alert("MNQH1_" + d.TradeDate.ToString("yyyyMMdd", Inv), Priority.High, msg,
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
			H1Day h = d.H1;
			DateTime a = NyToNt(d.TradeDate.Add(SessionClock.RthStart));
			DateTime b = NyToNt(d.TradeDate.Add(SessionClock.RthEnd));
			string tag = "MNQH1_" + d.TradeDate.ToString("yyyyMMdd", Inv);
			Draw.Line(this, tag + "_vah", false, a, h.Vah * tickSize, b, h.Vah * tickSize, Brushes.Goldenrod, DashStyleHelper.Solid, 1);
			Draw.Line(this, tag + "_val", false, a, h.Val * tickSize, b, h.Val * tickSize, Brushes.Goldenrod, DashStyleHelper.Solid, 1);
			Draw.Line(this, tag + "_poc", false, a, h.Poc * tickSize, b, h.Poc * tickSize, Brushes.Magenta, DashStyleHelper.Solid, 1);
			Draw.Line(this, tag + "_sonda_arriba", false, a, (h.Vah + h.ProbeTicks) * tickSize, b, (h.Vah + h.ProbeTicks) * tickSize, Brushes.Goldenrod, DashStyleHelper.Dash, 1);
			Draw.Line(this, tag + "_sonda_abajo", false, a, (h.Val - h.ProbeTicks) * tickSize, b, (h.Val - h.ProbeTicks) * tickSize, Brushes.Goldenrod, DashStyleHelper.Dash, 1);
		}

		private void DrawPanel()
		{
			if (InfoPanel == MnqPanelMode.Oculto)
				return;   // las líneas, la flecha y la alerta siguen
			if (InfoPanel == MnqPanelMode.Compacto)
			{
				Draw.TextFixed(this, "MNQH1_panel", CompactPanel(), PanelPosition, Brushes.White, panelFont, Brushes.Transparent, Brushes.Black, 75);
				return;
			}
			var sb = new StringBuilder();
			sb.AppendLine("MNQH1 v" + IndicatorVersion + " | " + H1Version + " | solo observa: no envía órdenes ni lee cuentas");
			if (!instrumentOk) sb.AppendLine("AVISO: el instrumento no es MNQ (tick 0,25, USD 2/pt): los montos no aplican.");
			if (BarsPeriod.BarsPeriodType != BarsPeriodType.Minute || BarsPeriod.Value != 1) sb.AppendLine("AVISO: usar en un gráfico de 1 minuto.");
			DayData d = active;
			if (d == null)
				sb.AppendLine("Esperando operaciones de la RTH (09:30-16:00 ET).");
			else
			{
				sb.AppendLine("Día " + d.TradeDate.ToString("yyyy-MM-dd", Inv) + (d.Done ? " (terminado)" : "") + " | referencia " + d.RefDate + ": " + d.RefNote);
				H1Day h = d.H1;
				if (h != null)
				{
					sb.AppendLine("VA previa: VAH " + Price(h.Vah) + " | VAL " + Price(h.Val) + " | POC " + Price(h.Poc));
					sb.AppendLine("Sonda: VENTA si una barra de 5 min llega a " + Price(h.Vah + h.ProbeTicks) + " | COMPRA si llega a " + Price(h.Val - h.ProbeTicks));
					sb.AppendLine(SideLine(h.Sell, h) + " | " + SideLine(h.Buy, h));
					if (h.Signal != null)
					{
						H1Signal s = h.Signal;
						sb.AppendLine("SEÑAL " + s.Side + " " + s.TriggerNy.AddMinutes(1).ToString("HH:mm", Inv) + " ET: entrada " + Price(s.Entry) + " | stop " + Price(s.Stop)
							+ " (" + Pts(s.RiskTicks) + " pts) | objetivo POC " + Price(s.Target) + " (" + Pts(s.RewardTicks) + " pts)");
						sb.AppendLine("Volumen de la sonda: " + (double.IsNaN(d.Rvol) ? "sin base (faltan sesiones previas completas)" : "RVOL " + d.Rvol.ToString("0.00", Ar) + " (" + d.VolClass + ")"));
						sb.AppendLine("50K: " + d.Tpl50 + " | 25K: " + d.Tpl25);
					}
					else
						sb.AppendLine("Sin señal todavía (" + h.Reason.Replace('_', ' ') + "). Entradas hasta 15:30 ET, máximo 1 por día.");
				}
			}
			if (outOfOrder > 0) sb.AppendLine("Minutos fuera de orden ignorados: " + outOfOrder.ToString(Inv));
			if (lastError != null) sb.AppendLine("Error interno: " + lastError);
			sb.Append("Medición descriptiva: no demuestra una ventaja. Ver backtest (mnq.ps1 backtest).");
			Draw.TextFixed(this, "MNQH1_panel", sb.ToString(), PanelPosition, Brushes.White, panelFont, Brushes.Transparent, Brushes.Black, 75);
		}

		/// <summary>2 líneas: niveles y umbrales de hoy; después la señal (con plantilla) o el estado corto de cada lado.</summary>
		private string CompactPanel()
		{
			DayData d = active;
			string warn = !instrumentOk ? " | AVISO: no es MNQ" : (BarsPeriod.BarsPeriodType != BarsPeriodType.Minute || BarsPeriod.Value != 1 ? " | AVISO: usar 1 minuto" : "");
			if (lastError != null) warn += " | error: " + lastError;
			if (d == null)
				return "H1-v2 (sin órdenes): esperando la RTH (09:30-16:00 ET)" + warn;
			H1Day h = d.H1;
			if (h == null)
				return "H1-v2 (sin órdenes) " + d.TradeDate.ToString("dd/MM", Inv) + ": sin referencia — " + d.RefNote + warn;
			string l1 = "H1-v2 (sin órdenes) " + d.TradeDate.ToString("dd/MM", Inv) + " | VAH " + Price(h.Vah) + " VAL " + Price(h.Val) + " POC " + Price(h.Poc)
				+ " | sonda ≥ " + Price(h.Vah + h.ProbeTicks) + " / ≤ " + Price(h.Val - h.ProbeTicks) + warn;
			H1Signal s = h.Signal;
			if (s != null)
				return l1 + "\nSEÑAL " + s.Side + " " + s.TriggerNy.AddMinutes(1).ToString("HH:mm", Inv) + " ET: entrada " + Price(s.Entry) + " | stop " + Price(s.Stop)
					+ " | objetivo " + Price(s.Target) + " | vol. sonda " + d.VolClass + "\n50K: " + d.Tpl50 + " | 25K: " + d.Tpl25;
			return l1 + "\n" + ShortSide(h.Sell) + " | " + ShortSide(h.Buy) + (d.Done ? " | día terminado: " + h.Reason.Replace('_', ' ') : "");
		}

		private string ShortSide(H1SideInfo s)
		{
			switch (s.State)
			{
				case H1SideState.Probe: return s.Name + ": sonda (" + s.Count + "/7 afuera)";
				case H1SideState.Armed: return s.Name + ": rechazo, gatillo " + (s.Direction < 0 ? "< " : "> ") + Price(s.RejExtreme) + " hasta " + MinuteToNy(s.WindowEnd);
				case H1SideState.Dead: return s.Name + ": aceptación (descartado)";
				default: return s.Name + ": esperando sonda";
			}
		}

		private string SideLine(H1SideInfo s, H1Day h)
		{
			string n = s.Name;
			switch (s.State)
			{
				case H1SideState.Probe: return n + ": sonda " + s.ProbeNy.ToString("HH:mm", Inv) + ", extremo " + Price(s.Extreme) + ", esperando rechazo (" + s.Count + "/7 barras afuera)";
				case H1SideState.Armed: return n + ": RECHAZO " + s.RejNy.AddMinutes(1).ToString("HH:mm", Inv) + ", gatillo si un minuto cierra " + (s.Direction < 0 ? "< " : "> ") + Price(s.RejExtreme)
					+ " hasta las " + MinuteToNy(s.WindowEnd) + " (se cancela si supera " + Price(s.Extreme) + ")";
				case H1SideState.Dead: return n + ": aceptación fuera del valor (descartado hoy)";
				default: return n + ": esperando sonda";
			}
		}
		#endregion

		#region Registro
		private string ResolveLogPath()
		{
			string defaultDir = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", "captures");
			string configPath = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", CaptureFolder.ConfigFileName);
			string configText = File.Exists(configPath) ? File.ReadAllText(configPath) : null;
			string origin;
			string dir = CaptureFolder.Resolve(configText, defaultDir, Directory.Exists, out origin);
			Directory.CreateDirectory(dir);
			string inst = Instrument.FullName.Replace(' ', '_').Replace('#', 'X');
			foreach (char c in Path.GetInvalidFileNameChars())
				inst = inst.Replace(c, '_');
			return Path.Combine(dir, "h1_grafica_" + inst + ".csv");
		}

		/// <summary>Reescribe el registro con todos los días evaluados en esta carga (pocos KB).</summary>
		private void WriteLogFile()
		{
			if (logPath == null)
				return;
			try
			{
				var sb = new StringBuilder();
				sb.AppendLine("version,indicador,fecha,referencia,nota,vah,val,poc,sonda_ticks,colchon_ticks,resultado,lado,sonda_ny,rechazo_ny,gatillo_ny,"
					+ "entrada,stop,objetivo,riesgo_ticks,recompensa_ticks,rvol,clase_volumen,plantilla_50k,plantilla_25k,dia_completo");
				foreach (DayData d in days.Values)
				{
					H1Day h = d.H1;
					if (h == null && d.RefNote.Length == 0) continue;
					H1Signal s = h == null ? null : h.Signal;
					sb.AppendLine(string.Join(",", new[]
					{
						H1Version, IndicatorVersion, d.TradeDate.ToString("yyyy-MM-dd", Inv), d.RefDate, Csv(d.RefNote),
						h == null ? "" : P(h.Vah), h == null ? "" : P(h.Val), h == null ? "" : P(h.Poc),
						h == null ? "" : h.ProbeTicks.ToString(Inv), h == null ? "" : h.StopBufferTicks.ToString(Inv),
						h == null ? "sin_referencia" : (d.Done || s != null ? h.Reason : "en_curso"),
						s == null ? "" : s.Side, s == null ? "" : s.ProbeNy.ToString("yyyy-MM-dd HH:mm", Inv),
						s == null ? "" : s.RejNy.ToString("yyyy-MM-dd HH:mm", Inv), s == null ? "" : s.TriggerNy.ToString("yyyy-MM-dd HH:mm", Inv),
						s == null ? "" : P(s.Entry), s == null ? "" : P(s.Stop), s == null ? "" : P(s.Target),
						s == null ? "" : s.RiskTicks.ToString(Inv), s == null ? "" : s.RewardTicks.ToString(Inv),
						double.IsNaN(d.Rvol) ? "" : d.Rvol.ToString("0.000", Inv), s == null ? "" : d.VolClass, Csv(d.Tpl50), Csv(d.Tpl25),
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

		private static string MinuteToNy(int minutesFrom0930)
		{
			return new DateTime(2000, 1, 1, 9, 30, 0).AddMinutes(minutesFrom0930).ToString("HH:mm", Inv) + " ET";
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
		[Display(Name = "Dibujar área de valor previa", Description = "VAH, VAL y POC de la RTH del día anterior, y los umbrales de sonda (línea punteada).", GroupName = "1. Gráfica", Order = 1)]
		public bool DrawLevels { get; set; }

		[Display(Name = "Alerta sonora en la señal", Description = "Alerta de NinjaTrader (ventana Alertas + sonido) cuando aparece una señal H1 en tiempo real.", GroupName = "1. Gráfica", Order = 2)]
		public bool SoundAlert { get; set; }

		[Display(Name = "Panel", Description = "Compacto: 2-3 líneas (niveles, umbrales y señal o estado). Completo: todo el detalle. Oculto: sin panel (líneas, flecha y alerta siguen).", GroupName = "1. Gráfica", Order = 0)]
		public MnqPanelMode InfoPanel { get; set; }

		[Display(Name = "Posición del panel", GroupName = "1. Gráfica", Order = 3)]
		public TextPosition PanelPosition { get; set; }

		[Range(8, 24)]
		[Display(Name = "Tamaño de fuente", GroupName = "1. Gráfica", Order = 4)]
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

		[Display(Name = "Registrar días en evidencia", Description = "Escribe h1_grafica_<instrumento>.csv en la carpeta de capturas para contrastar la gráfica con el backtest.", GroupName = "3. Registro", Order = 1)]
		public bool WriteLog { get; set; }
		#endregion
	}
}

#region NinjaScript generated code. Neither change nor remove.

namespace NinjaTrader.NinjaScript.Indicators
{
	public partial class Indicator : NinjaTrader.Gui.NinjaScript.IndicatorRenderBase
	{
		private MNQH1[] cacheMNQH1;
		public MNQH1 MNQH1()
		{
			return MNQH1(Input);
		}

		public MNQH1 MNQH1(ISeries<double> input)
		{
			if (cacheMNQH1 != null)
				for (int idx = 0; idx < cacheMNQH1.Length; idx++)
					if (cacheMNQH1[idx] != null &&  cacheMNQH1[idx].EqualsInput(input))
						return cacheMNQH1[idx];
			return CacheIndicator<MNQH1>(new MNQH1(), input, ref cacheMNQH1);
		}
	}
}

namespace NinjaTrader.NinjaScript.MarketAnalyzerColumns
{
	public partial class MarketAnalyzerColumn : MarketAnalyzerColumnBase
	{
		public Indicators.MNQH1 MNQH1()
		{
			return indicator.MNQH1(Input);
		}

		public Indicators.MNQH1 MNQH1(ISeries<double> input )
		{
			return indicator.MNQH1(input);
		}
	}
}

namespace NinjaTrader.NinjaScript.Strategies
{
	public partial class Strategy : NinjaTrader.Gui.NinjaScript.StrategyRenderBase
	{
		public Indicators.MNQH1 MNQH1()
		{
			return indicator.MNQH1(Input);
		}

		public Indicators.MNQH1 MNQH1(ISeries<double> input )
		{
			return indicator.MNQH1(input);
		}
	}
}

#endregion
