// MNQ AMT / Lucid - reglas de las cuentas LucidFlex 25K y 50K y cálculo de plantillas ATM. Núcleo puro (sin dependencias de NinjaTrader).
// Lo usan MNQLucidGuard (dentro de NinjaTrader), tools/AtmLucid.cs (genera las plantillas) y tests/LucidTests.cs.
// No contiene lógica de órdenes: solo calcula a partir de valores leídos.
//
// Reglas tomadas de la ayuda oficial de Lucid (support.lucidtrading.com, artículos de agosto-octubre de 2026, releídos el 27/11/2026):
//   MLL por cierre diario (EOD): sigue el mayor saldo de cierre hasta superar el saldo de bloqueo y queda fijo.
//     25K: MLL 1.000, se fija al superar 26.100 en 25.100.   50K: MLL 2.000, se fija al superar 52.100 en 50.100.
//   Evaluación: objetivo 1.250 (25K) / 3.000 (50K); máximo 20 micros (25K) / 40 micros (50K); consistencia 40 % (50 % con el agregado pago).
//   Fondeada: escalado según la ganancia al último cierre. 25K: 10 micros (< 1.000), 20 (desde 1.000).
//     50K: 20 micros (< 1.000), 30 (< 2.000), 40 (desde 2.000).
//   DLL opcional (se elige al comprar), corte blando: bloquea hasta la sesión siguiente. Lucid NO publica el monto.
//   Estar flat a las 16:45 ET; se reabre a las 18:00 ET. En feriados, antes del cierre del mercado.

using System;
using System.Collections.Generic;
using System.Globalization;

namespace MnqAmt.Lucid
{
	// Valores numéricos fijos: NinjaTrader guarda el nombre en el espacio de trabajo; agregar valores no rompe lo guardado.
	public enum LucidPlan { FlexEvaluacion50K = 0, FlexFondeada50K = 1, FlexEvaluacion25K = 2, FlexFondeada25K = 3 }

	public sealed class LucidRules
	{
		public LucidPlan Plan;
		public string Name;
		public double StartBalance;
		public double MaxLossLimit;
		public double InitialTrailBalance;   // al superarlo en un cierre, el MLL queda fijo
		public double LockedMllBalance;
		public bool MllLockedByPayout;       // fondeada: pedir un retiro fija el MLL
		public double DailyLossLimit;        // 0 = cuenta sin DLL
		public int MaxMicros;                // evaluación: fijo; fondeada: tope del escalado
		public bool Scaling;
		public double[] ScalingFrom;         // fondeada: ganancia al cierre desde la que rige cada escalón
		public int[] ScalingMicros;
		public double ProfitTarget;          // 0 = sin objetivo
		public double ConsistencyMax;        // fracción (0,40); 0 = no aplica
		public int FlatMinuteEt = 16 * 60 + 45;
		public int ReopenMinuteEt = 18 * 60;

		/// <summary>Riesgo previsto por operación: 12,5 % del MLL (lo que usan las plantillas Only50K = 250 y Only25K = 125).</summary>
		public double PlannedRiskUsd { get { return MaxLossLimit * 0.125; } }
		public string AccountSize { get { return StartBalance >= 50000 ? "50K" : "25K"; } }

		public static bool Is25K(LucidPlan plan) { return plan == LucidPlan.FlexEvaluacion25K || plan == LucidPlan.FlexFondeada25K; }
		public static bool IsEvaluation(LucidPlan plan) { return plan == LucidPlan.FlexEvaluacion50K || plan == LucidPlan.FlexEvaluacion25K; }

		public static LucidRules Flex(LucidPlan plan, double dailyLossLimit, double consistencyPercent)
		{
			if (!Enum.IsDefined(typeof(LucidPlan), plan)) throw new ArgumentException("plan desconocido: " + plan);
			LucidRules r = new LucidRules();
			r.Plan = plan;
			r.DailyLossLimit = Math.Max(0, dailyLossLimit);
			bool k25 = Is25K(plan);
			r.StartBalance = k25 ? 25000 : 50000;
			r.MaxLossLimit = k25 ? 1000 : 2000;
			r.InitialTrailBalance = k25 ? 26100 : 52100;
			r.LockedMllBalance = k25 ? 25100 : 50100;
			r.MaxMicros = k25 ? 20 : 40;
			string size = k25 ? "25K" : "50K";
			if (IsEvaluation(plan))
			{
				r.Name = "LucidFlex " + size + " evaluación";
				r.ProfitTarget = k25 ? 1250 : 3000;
				r.ConsistencyMax = Math.Max(0, consistencyPercent) / 100.0;
			}
			else
			{
				r.Name = "LucidFlex " + size + " fondeada";
				r.Scaling = true;
				r.ScalingFrom = k25 ? new double[] { 0, 1000 } : new double[] { 0, 1000, 2000 };
				r.ScalingMicros = k25 ? new[] { 10, 20 } : new[] { 20, 30, 40 };
			}
			return r;
		}

		/// <summary>Nivel del MLL según el mayor saldo de cierre conocido.</summary>
		public double MllFor(double maxClosingBalance)
		{
			if (MllLockedByPayout) return LockedMllBalance;
			double hi = Math.Min(Math.Max(maxClosingBalance, StartBalance), InitialTrailBalance);
			return hi - MaxLossLimit;
		}

		public bool IsMllLocked(double maxClosingBalance)
		{
			return MllLockedByPayout || maxClosingBalance >= InitialTrailBalance;
		}

		/// <summary>Máximo en micros (1 mini = 10 micros). Fondeada: según la ganancia al último cierre (el escalado cambia al cierre).</summary>
		public int MaxMicrosFor(double lastClosingBalance)
		{
			if (!Scaling || ScalingMicros == null || ScalingMicros.Length == 0) return MaxMicros;
			double p = double.IsNaN(lastClosingBalance) ? 0 : lastClosingBalance - StartBalance;
			int m = ScalingMicros[0];
			for (int k = 1; k < ScalingMicros.Length; k++)
				if (p >= ScalingFrom[k]) m = ScalingMicros[k];
			return Math.Min(m, MaxMicros);
		}
	}

	/// <summary>Horario de Lucid en hora de Nueva York: día operativo 18:00 ET → 16:45 ET (lunes a viernes).</summary>
	public static class LucidClock
	{
		public static TimeZoneInfo FindNewYork()
		{
			foreach (string id in new[] { "Eastern Standard Time", "America/New_York" })
			{
				try { return TimeZoneInfo.FindSystemTimeZoneById(id); }
				catch (TimeZoneNotFoundException) { }
				catch (InvalidTimeZoneException) { }
			}
			throw new InvalidOperationException("No se encontró la zona horaria de Nueva York");
		}

		public static DateTime ToNy(DateTime utc, TimeZoneInfo ny)
		{
			return TimeZoneInfo.ConvertTimeFromUtc(DateTime.SpecifyKind(utc, DateTimeKind.Utc), ny);
		}

		public static DateTime NyToUtc(DateTime nyLocal, TimeZoneInfo ny)
		{
			DateTime u = DateTime.SpecifyKind(nyLocal, DateTimeKind.Unspecified);
			if (ny.IsInvalidTime(u)) u = u.AddHours(1);
			return TimeZoneInfo.ConvertTimeToUtc(u, ny);
		}

		/// <summary>Fecha del día operativo de Lucid (empieza a las 18:00 ET del día anterior).</summary>
		public static DateTime TradingDay(DateTime nyLocal) { return nyLocal.AddHours(6).Date; }

		/// <summary>true si se puede tener posición: domingo desde 18:00, lunes a jueves salvo 16:45-18:00, viernes hasta 16:45.</summary>
		public static bool InTradingWindow(DateTime nyLocal, LucidRules r)
		{
			double m = nyLocal.TimeOfDay.TotalMinutes;
			switch (nyLocal.DayOfWeek)
			{
				case DayOfWeek.Saturday: return false;
				case DayOfWeek.Sunday: return m >= r.ReopenMinuteEt;
				case DayOfWeek.Friday: return m < r.FlatMinuteEt;
				default: return m < r.FlatMinuteEt || m >= r.ReopenMinuteEt;
			}
		}

		/// <summary>Hora límite para estar flat (hora de NY) del día operativo que contiene a nyLocal.</summary>
		public static DateTime FlatDeadlineNy(DateTime nyLocal, LucidRules r)
		{
			return TradingDay(nyLocal).AddMinutes(r.FlatMinuteEt);
		}
	}

	public struct PositionInfo
	{
		public string Key;          // instrumento completo (p.ej. "MNQ 12-26")
		public string Master;       // "MNQ"
		public int Quantity;        // con signo: + largo, - corto
		public double AveragePrice;
		public double PointValue;
	}

	public struct StopInfo
	{
		public string Key;
		public bool Sells;          // true: orden de venta (protege un largo); false: compra (protege un corto)
		public double StopPrice;
		public int Quantity;        // cantidad pendiente
	}

	public sealed class PositionExposure
	{
		public string Key;
		public string Master;
		public int Quantity;
		public double AveragePrice;
		public int Protected;
		public double PnlAtStops;   // resultado (USD) si se ejecutan los stops que la cubren, sin comisiones ni deslizamiento
		public double WorstStop = double.NaN;
	}

	public sealed class Exposure
	{
		public int MicrosOpen;
		public int UnprotectedMicros;
		public double PnlAtStops;
		public bool UnknownInstrument;
		public readonly List<PositionExposure> Positions = new List<PositionExposure>();
	}

	public static class ExposureCalc
	{
		private static readonly HashSet<string> MicroSet = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
			{ "MNQ", "MES", "MYM", "M2K", "MGC", "MCL", "MBT", "MET", "SIL", "MHG", "M6E", "M6A", "M6B", "MJY", "MSF", "MCD" };
		private static readonly HashSet<string> MiniSet = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
			{ "NQ", "ES", "YM", "RTY", "EMD", "NKD", "GC", "SI", "HG", "CL", "NG", "QM", "QG", "6E", "6A", "6B", "6C", "6J", "6S", "6N", "6M", "ZB", "ZN", "ZF", "ZT", "UB", "ZC", "ZS", "ZW", "ZM", "ZL", "HE", "LE", "GF", "BTC", "ETH" };

		/// <summary>Equivalencia en micros por contrato (1 mini = 10 micros). Instrumento desconocido: se cuenta como mini.</summary>
		public static int MicrosPerContract(string master, out bool known)
		{
			if (master != null && MicroSet.Contains(master)) { known = true; return 1; }
			known = master != null && MiniSet.Contains(master);
			return 10;
		}

		public static Exposure Compute(IList<PositionInfo> positions, IList<StopInfo> stops)
		{
			Exposure e = new Exposure();
			if (positions == null) return e;
			foreach (PositionInfo p in positions)
			{
				if (p.Quantity == 0) continue;
				bool known;
				int mpc = MicrosPerContract(p.Master, out known);
				if (!known) e.UnknownInstrument = true;
				bool isLong = p.Quantity > 0;
				int abs = Math.Abs(p.Quantity);
				List<StopInfo> cover = new List<StopInfo>();
				if (stops != null)
					foreach (StopInfo s in stops)
						if (s.Key == p.Key && s.Sells == isLong && s.Quantity > 0 && !double.IsNaN(s.StopPrice))
							cover.Add(s);
				// el peor stop primero (largo: el más bajo; corto: el más alto): estimación conservadora
				cover.Sort((a, b) => isLong ? a.StopPrice.CompareTo(b.StopPrice) : b.StopPrice.CompareTo(a.StopPrice));
				PositionExposure pe = new PositionExposure { Key = p.Key, Master = p.Master, Quantity = p.Quantity, AveragePrice = p.AveragePrice };
				int remaining = abs;
				foreach (StopInfo s in cover)
				{
					if (remaining == 0) break;
					int take = Math.Min(remaining, s.Quantity);
					double perContract = isLong ? s.StopPrice - p.AveragePrice : p.AveragePrice - s.StopPrice;
					pe.PnlAtStops += perContract * take * p.PointValue;
					if (double.IsNaN(pe.WorstStop)) pe.WorstStop = s.StopPrice;
					remaining -= take;
				}
				pe.Protected = abs - remaining;
				e.Positions.Add(pe);
				e.PnlAtStops += pe.PnlAtStops;
				e.MicrosOpen += abs * mpc;
				e.UnprotectedMicros += remaining * mpc;
			}
			return e;
		}
	}

	// ---------------------------------------------------------------- cobertura: ¿qué protección tiene realmente cada posición?
	// Solo cuentan las órdenes OBSERVABLES de la cuenta y del contrato de la posición. Elegir una plantilla ATM no acredita nada.

	/// <summary>Estado de una orden reducido a lo que importa para verificar la cobertura (el indicador traduce el OrderState de NT).</summary>
	public enum CoverOrderStatus
	{
		Active = 0,       // Accepted, Working, TriggerPending, PartFilled: está y protege
		Changing = 1,     // ChangePending, ChangeSubmitted: sigue protegiendo; el precio puede cambiar
		Pending = 2,      // Initialized, Submitted, AcceptedByRisk: alta todavía sin confirmar
		Cancelling = 3,   // CancelPending, CancelSubmitted: puede desaparecer
		Cancelled = 4,
		Rejected = 5,
		Filled = 6,
		Unknown = 7
	}

	public struct OrderView
	{
		public string Account;      // cuenta dueña de la orden
		public string Key;          // instrumento completo (p. ej. "MNQ 12-26")
		public string Master;
		public bool Sells;          // venta (Sell / SellShort) o compra (Buy / BuyToCover)
		public bool IsStop;         // StopMarket o StopLimit
		public bool IsStopLimit;
		public bool IsLimit;        // límite (posible objetivo de un bracket)
		public CoverOrderStatus Status;
		public string StateName;    // nombre del estado en NinjaTrader, para mostrarlo
		public int Quantity, Filled;
		public double StopPrice;
		public string Oco;          // grupo OCO ("" si no tiene)
		public string Name;         // nombre de la orden (p. ej. "Stop1" de una ATM)
		public DateTime Time;       // hora de la orden (la que informa NinjaTrader)
		public int Remaining { get { return Quantity - Filled; } }
	}

	public enum CoverageStatus { Completa = 0, Parcial = 1, Ausente = 2, NoVerificable = 3 }

	public sealed class PositionCoverage
	{
		public string Key, Master;
		public int Quantity;                        // con signo: + largo, - corto
		public double AveragePrice, PointValue;
		public CoverageStatus Status;
		public int Covered;                         // cantidad con stop ACTIVO verificado (lado, contrato y cuenta correctos)
		public int InTransition;                    // cantidad de stops cuyo estado no permite verificar (alta o cancelación en curso)
		public int ExcessStop;                      // stop activo por encima de la posición
		public double RiskAtStopUsd = double.NaN;   // ESTIMACIÓN: pérdida si se ejecutan los stops activos (positivo = pérdida)
		public double WorstStop = double.NaN;
		public string Link = "";                    // vínculo observable del stop con la posición (OCO con un objetivo)
		public string States = "";                  // estados de NinjaTrader de los stops que cubren
		public readonly List<string> Notes = new List<string>();
		public int Abs { get { return Math.Abs(Quantity); } }
		public int Uncovered { get { return Math.Abs(Quantity) - Covered; } }
	}

	public sealed class CoverageReport
	{
		public readonly List<PositionCoverage> Positions = new List<PositionCoverage>();
		public bool Verifiable = true;
		public string WhyNotVerifiable = "";
		public int OtherAccountOrders;              // órdenes de otra cuenta recibidas: no cuentan
		public CoverageStatus Overall
		{
			get
			{
				CoverageStatus w = CoverageStatus.Completa;
				foreach (PositionCoverage p in Positions)
					if (Rank(p.Status) > Rank(w)) w = p.Status;
				return w;
			}
		}
		private static int Rank(CoverageStatus s) { return s == CoverageStatus.NoVerificable ? 3 : s == CoverageStatus.Ausente ? 2 : s == CoverageStatus.Parcial ? 1 : 0; }
	}

	public static class CoverageCalc
	{
		/// <summary>
		/// Cobertura de cada posición con las órdenes observadas. Un stop cubre si es de la MISMA cuenta y el MISMO contrato, del lado
		/// de salida (venta para un largo, compra para un corto), con cantidad pendiente y en estado activo (o en modificación).
		/// Alta o cancelación en curso: no verificable si sin ese stop la cobertura no es completa.
		/// </summary>
		public static CoverageReport Evaluate(string account, bool connected, IList<PositionInfo> positions, IList<OrderView> orders)
		{
			var rep = new CoverageReport();
			var mine = new List<OrderView>();
			if (orders != null)
				foreach (OrderView o in orders)
				{
					if (!string.Equals(o.Account, account, StringComparison.Ordinal)) { rep.OtherAccountOrders++; continue; }
					mine.Add(o);
				}
			if (!connected) { rep.Verifiable = false; rep.WhyNotVerifiable = "cuenta desconectada: las órdenes pueden no estar al día"; }
			if (positions == null) return rep;
			foreach (PositionInfo p in positions)
			{
				if (p.Quantity == 0) continue;
				bool isLong = p.Quantity > 0;
				var pc = new PositionCoverage { Key = p.Key, Master = p.Master, Quantity = p.Quantity, AveragePrice = p.AveragePrice, PointValue = p.PointValue };
				var active = new List<OrderView>();
				var states = new List<string>();
				int activeQty = 0, transition = 0, otherContract = 0, wrongSide = 0;
				bool changing = false, stopLimit = false;
				OrderView? lastDead = null;
				foreach (OrderView o in mine)
				{
					if (!o.IsStop || o.Remaining <= 0) continue;
					bool exitSide = o.Sells == isLong;
					if (o.Key != p.Key)
					{
						if (exitSide && o.Master == p.Master && (o.Status == CoverOrderStatus.Active || o.Status == CoverOrderStatus.Changing)) otherContract++;
						continue;
					}
					if (!exitSide)
					{
						if (o.Status == CoverOrderStatus.Active || o.Status == CoverOrderStatus.Changing) wrongSide++;
						continue;
					}
					switch (o.Status)
					{
						case CoverOrderStatus.Active:
						case CoverOrderStatus.Changing:
							active.Add(o);
							activeQty += o.Remaining;
							if (o.Status == CoverOrderStatus.Changing) changing = true;
							if (o.IsStopLimit) stopLimit = true;
							if (!states.Contains(o.StateName)) states.Add(o.StateName);
							break;
						case CoverOrderStatus.Pending:
						case CoverOrderStatus.Cancelling:
						case CoverOrderStatus.Unknown:
							transition += o.Remaining;
							pc.Notes.Add("stop en transición (" + o.StateName + "): todavía no se puede verificar");
							break;
						case CoverOrderStatus.Cancelled:
						case CoverOrderStatus.Rejected:
							if (lastDead == null || o.Time >= lastDead.Value.Time) lastDead = o;
							break;
					}
				}
				// el peor stop primero (largo: el más bajo; corto: el más alto): estimación conservadora del riesgo
				active.Sort((a, b) => isLong ? a.StopPrice.CompareTo(b.StopPrice) : b.StopPrice.CompareTo(a.StopPrice));
				int remaining = pc.Abs;
				double pnl = 0;
				foreach (OrderView s in active)
				{
					if (remaining == 0) break;
					int take = Math.Min(remaining, s.Remaining);
					pnl += (isLong ? s.StopPrice - p.AveragePrice : p.AveragePrice - s.StopPrice) * take * p.PointValue;
					if (double.IsNaN(pc.WorstStop)) pc.WorstStop = s.StopPrice;
					remaining -= take;
				}
				pc.Covered = pc.Abs - remaining;
				pc.InTransition = transition;
				pc.ExcessStop = Math.Max(0, activeQty - pc.Abs);
				if (pc.Covered > 0) pc.RiskAtStopUsd = -pnl;
				pc.States = string.Join("/", states.ToArray());
				// vínculo observable: el stop comparte OCO con una orden límite activa del lado de salida (bracket de una ATM)
				bool oco = false, ocoAlone = false;
				foreach (OrderView s in active)
				{
					if (string.IsNullOrEmpty(s.Oco)) continue;
					bool target = false;
					foreach (OrderView o in mine)
						if (o.IsLimit && o.Key == p.Key && o.Sells == isLong && o.Oco == s.Oco && (o.Status == CoverOrderStatus.Active || o.Status == CoverOrderStatus.Changing))
							target = true;
					if (target) oco = true; else ocoAlone = true;
				}
				pc.Link = active.Count == 0 ? "" : oco ? "OCO con un objetivo (bracket)" : ocoAlone ? "OCO sin objetivo activo" : "stop suelto (sin OCO)";

				if (!rep.Verifiable) pc.Status = CoverageStatus.NoVerificable;
				else if (pc.Covered >= pc.Abs) pc.Status = CoverageStatus.Completa;
				else if (transition > 0) pc.Status = CoverageStatus.NoVerificable;
				else pc.Status = pc.Covered > 0 ? CoverageStatus.Parcial : CoverageStatus.Ausente;

				if (changing) pc.Notes.Add("stop en modificación: protege, pero el precio puede cambiar");
				if (stopLimit) pc.Notes.Add("stop límite: en un salto puede no ejecutarse");
				if (pc.ExcessStop > 0) pc.Notes.Add("stop activo por " + pc.ExcessStop.ToString(CultureInfo.InvariantCulture) + " más que la posición: si se ejecuta abre posición contraria");
				if (otherContract > 0) pc.Notes.Add(otherContract.ToString(CultureInfo.InvariantCulture) + " stop(s) de " + p.Master + " en OTRO contrato: no cubren " + p.Key);
				if (wrongSide > 0) pc.Notes.Add(wrongSide.ToString(CultureInfo.InvariantCulture) + " stop(s) del mismo lado que la posición: no la protegen (la agrandan)");
				if (lastDead != null && pc.Status != CoverageStatus.Completa)
					pc.Notes.Add("último stop " + (lastDead.Value.Status == CoverOrderStatus.Rejected ? "RECHAZADO" : "CANCELADO") + " ("
						+ lastDead.Value.Time.ToString("HH:mm:ss", CultureInfo.InvariantCulture) + "): no cubre");
				rep.Positions.Add(pc);
			}
			if (rep.OtherAccountOrders > 0)
				foreach (PositionCoverage pc in rep.Positions)
					pc.Notes.Add(rep.OtherAccountOrders.ToString(CultureInfo.InvariantCulture) + " orden(es) de otra cuenta ignorada(s)");
			return rep;
		}

		/// <summary>Stops activos que cubren (para el cálculo de "si saltan los stops" contra MLL y DLL).</summary>
		public static List<StopInfo> CoveringStops(string account, IList<OrderView> orders)
		{
			var r = new List<StopInfo>();
			if (orders == null) return r;
			foreach (OrderView o in orders)
				if (string.Equals(o.Account, account, StringComparison.Ordinal) && o.IsStop && o.Remaining > 0
					&& (o.Status == CoverOrderStatus.Active || o.Status == CoverOrderStatus.Changing))
					r.Add(new StopInfo { Key = o.Key, Sells = o.Sells, StopPrice = o.StopPrice, Quantity = o.Remaining });
			return r;
		}

		public static string StatusText(CoverageStatus s)
		{
			return s == CoverageStatus.Completa ? "COMPLETA" : s == CoverageStatus.Parcial ? "PARCIAL" : s == CoverageStatus.Ausente ? "AUSENTE" : "NO VERIFICABLE";
		}
	}

	/// <summary>
	/// Texto del panel del guardián (lo usa MNQLucidGuard; las pruebas lo imprimen para cada ensayo de Sim101, así lo esperado es
	/// exactamente lo que se ve). Solo arma texto: no lee ni toca órdenes.
	/// </summary>
	public static class GuardPanel
	{
		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");

		/// <summary>USD sin centavos, redondeado hacia abajo (nunca muestra más margen ni más ganancia de la que hay).</summary>
		public static string K(double v) { return double.IsNaN(v) ? "?" : Math.Floor(v + 1e-9).ToString("#,##0", Ar); }

		/// <summary>Pregunta 2: ¿qué cantidad de la posición tiene un stop activo verificable? (solo órdenes observables)</summary>
		public static string CoverageLine(CoverageReport c)
		{
			if (c.Positions.Count == 0)
				return "2) Cobertura: sin posición abierta" + (c.Verifiable ? "" : " (" + c.WhyNotVerifiable + ")");
			var parts = new List<string>();
			foreach (PositionCoverage pc in c.Positions)
			{
				string s = CoverageCalc.StatusText(pc.Status) + ": " + pc.Covered.ToString(CultureInfo.InvariantCulture) + " de " + pc.Abs.ToString(CultureInfo.InvariantCulture)
					+ " " + pc.Master + (pc.Quantity > 0 ? " largo" : " corto") + " con stop activo" + (pc.States.Length > 0 ? " (" + pc.States + ")" : "")
					+ (pc.Link.Length > 0 ? " · " + pc.Link : "");
				if (pc.InTransition > 0) s += " · " + pc.InTransition.ToString(CultureInfo.InvariantCulture) + " en transición";
				if (pc.Notes.Count > 0) s += " · " + string.Join("; ", pc.Notes.ToArray());
				parts.Add(s);
			}
			return "2) Cobertura: " + string.Join(" | ", parts.ToArray());
		}

		public static string Status(GuardReport g, string lastError)
		{
			string err = lastError != null ? " | error interno: " + lastError : "";
			if (g.Level == GuardLevel.Ok)
				return "ESTADO: OK" + err;
			var all = new List<string>(g.Alerts);
			all.AddRange(g.Warnings);
			return "ESTADO: " + (g.Level == GuardLevel.Alto ? "ALTO" : "ATENCIÓN") + " — " + string.Join("; ", all.ToArray()) + err;
		}

		/// <summary>
		/// Cuenta desconectada y sin nada más que avisar: sin posición conocida, sin alertas ALTO, sin error, y los únicos avisos son
		/// las consecuencias de la desconexión ("cuenta desconectada" y "no se conoce el saldo de inicio del día"). Es lo que pasa con
		/// Sim101 mientras la conexión Playback está activa: un estado permanente, no un evento de riesgo.
		/// </summary>
		public static bool QuietDisconnected(bool connected, GuardReport g, CoverageReport c, string lastError)
		{
			if (connected || g == null || c == null || lastError != null || g.HasPosition || c.Positions.Count > 0 || g.Alerts.Count > 0)
				return false;
			foreach (string w in g.Warnings)
				if (w != LucidGuard.WarnDisconnected && w != LucidGuard.WarnNoDayStart)
					return false;
			return true;
		}

		/// <summary>
		/// Panel Compacto del indicador: UN renglón mientras todo está en orden (conectada, estado OK, sin posición, cobertura
		/// verificable, sin error y, dentro del horario, con otra operación admitida) o mientras la cuenta está desconectada sin
		/// nada más que avisar (QuietDisconnected; playback = la conexión Playback está activa). En cualquier otro caso devuelve
		/// Compact: los cinco renglones, para que lo que importa no quede escondido.
		/// </summary>
		public static string Brief(LucidRules rules, string shownAccount, bool connected, GuardReport g, CoverageReport c, double riskPerTrade, string lastError)
		{
			return Brief(rules, shownAccount, connected, g, c, riskPerTrade, lastError, false);
		}

		public static string Brief(LucidRules rules, string shownAccount, bool connected, GuardReport g, CoverageReport c, double riskPerTrade, string lastError, bool playback)
		{
			if (QuietDisconnected(connected, g, c, lastError))
				return rules.Name + " · " + shownAccount + (playback ? " · desconectada (Playback activo) · sin posición" : " · DESCONECTADA · sin posición · valores congelados");
			bool calm = connected && g.Level == GuardLevel.Ok && lastError == null && c != null && c.Positions.Count == 0 && c.Verifiable && (g.NewTradeOk || !g.InWindow);
			if (!calm)
				return Compact(rules, shownAccount, connected, g, c, riskPerTrade, lastError);
			var inv = CultureInfo.InvariantCulture;
			return rules.Name + " · " + shownAccount + " · OK · otra operación " + (g.NewTradeOk ? "SÍ (stop " + K(riskPerTrade) + ")" : "NO — " + g.NewTradeReason)
				+ (rules.DailyLossLimit > 0 ? " · DLL resta " + K(g.DllRemaining) : "")
				+ (g.InWindow ? " · flat " + g.DeadlineNy.ToString("HH:mm", inv) + " ET (" + LucidGuard.Minutes(g.MinutesToDeadline) + ")" : "");
		}

		/// <summary>
		/// Panel de cinco renglones: cuenta y estado; márgenes (USD sin centavos) y horario; las tres preguntas; los avisos solo si los hay.
		/// shownAccount = nombre ya enmascarado por el indicador (nunca el identificador completo de una cuenta real).
		/// </summary>
		public static string Compact(LucidRules rules, string shownAccount, bool connected, GuardReport g, CoverageReport c, double riskPerTrade, string lastError)
		{
			var inv = CultureInfo.InvariantCulture;
			var sb = new System.Text.StringBuilder();
			string level = g.Level == GuardLevel.Alto ? "ALTO" : g.Level == GuardLevel.Atencion ? "ATENCIÓN" : "OK";
			sb.AppendLine(rules.Name + " · " + shownAccount + (connected ? "" : " (DESCONECTADA)") + " · " + level);
			sb.AppendLine("USD día " + K(g.DayPnl) + " · al MLL " + K(g.DistanceToMll) + (rules.DailyLossLimit > 0 ? " · DLL resta " + K(g.DllRemaining) : "")
				+ (g.InWindow ? " · flat " + g.DeadlineNy.ToString("HH:mm", inv) + " ET (" + LucidGuard.Minutes(g.MinutesToDeadline) + ")" : " · fuera de horario"));
			sb.AppendLine("1) Otra operación: " + (g.NewTradeOk ? "SÍ · stop " + K(riskPerTrade) + " · margen " + K(g.Room) : "NO — " + g.NewTradeReason));
			sb.AppendLine(CoverageLine(c));
			sb.Append(c.Positions.Count == 0 ? "3) Riesgo al stop: sin posición (previsto " + K(riskPerTrade) + ")"
				: "3) Riesgo al stop: " + (g.RiskVerdict.Length > 0 ? g.RiskVerdict : "sin dato") + " (sin deslizamiento ni comisión)");
			if (g.Level != GuardLevel.Ok || lastError != null)
			{
				sb.AppendLine();
				sb.Append(Status(g, lastError));
			}
			return sb.ToString();
		}
	}

	public sealed class GuardInput
	{
		public DateTime Utc;
		public bool Connected = true;
		public double Balance;                    // saldo realizado (CashValue)
		public double Unrealized;
		public double DayStart = double.NaN;      // saldo al inicio del día operativo de Lucid
		public double MaxClosingBalance;          // mayor saldo de cierre conocido (incluye el inicial)
		public double LastClosingBalance = double.NaN;
		public double BestDayProfit = double.NaN; // mayor ganancia de un día cerrado (consistencia)
		public Exposure Exposure = new Exposure();
		public double RiskPerTrade;               // USD que se pierde si salta el stop de una operación nueva
		public double SafetyMargin;               // USD para deslizamiento y comisiones
		public DateTime SessionEndUtc = DateTime.MinValue;  // cierre según la plantilla de horario (feriados), si se conoce
		public CoverageReport Coverage;           // cobertura verificada con las órdenes (null = cálculo anterior, solo con stops)
	}

	public enum GuardLevel { Ok = 0, Atencion = 1, Alto = 2 }

	public sealed class GuardReport
	{
		public GuardLevel Level;
		public readonly List<string> Alerts = new List<string>();       // ALTO
		public readonly List<string> Warnings = new List<string>();     // ATENCIÓN
		public readonly List<string> Notes = new List<string>();        // informativo
		public double Equity, Mll, DistanceToMll, EquityAtStops = double.NaN, DistanceToMllAtStops = double.NaN;
		public bool MllLocked;
		public double DayPnl = double.NaN, DllRemaining = double.NaN, DllRemainingAtStops = double.NaN;
		public double Room = double.NaN;          // pérdida adicional posible antes de MLL/DLL, menos el margen
		public bool NewTradeOk;
		public int MaxMicros;
		public bool InWindow;
		public DateTime DeadlineNy = DateTime.MinValue;
		public double MinutesToDeadline = double.NaN;
		public double Profit, Consistency = double.NaN;
		public bool HasPosition;
		public string NewTradeReason = "";        // por qué no se admite otra operación (vacío si se admite)
		public string RiskVerdict = "";           // riesgo al stop contra el previsto para la cuenta (con cobertura)

		public void Alert(string s) { Alerts.Add(s); Level = GuardLevel.Alto; }
		public void Warn(string s) { Warnings.Add(s); if (Level < GuardLevel.Atencion) Level = GuardLevel.Atencion; }
	}

	public static class LucidGuard
	{
		// Avisos que son solo consecuencia de la desconexión (GuardPanel.QuietDisconnected los reconoce por este texto).
		public const string WarnDisconnected = "cuenta desconectada: los valores pueden estar congelados";
		public const string WarnNoDayStart = "no se conoce el saldo de inicio del día: el DLL no se puede controlar";

		public static GuardReport Evaluate(LucidRules r, GuardInput i, TimeZoneInfo ny)
		{
			GuardReport g = new GuardReport();
			Exposure x = i.Exposure ?? new Exposure();
			g.HasPosition = x.MicrosOpen > 0;
			g.Equity = i.Balance + i.Unrealized;
			double maxClose = Math.Max(i.MaxClosingBalance, r.StartBalance);
			g.Mll = r.MllFor(maxClose);
			g.MllLocked = r.IsMllLocked(maxClose);
			g.DistanceToMll = g.Equity - g.Mll;
			g.MaxMicros = r.MaxMicrosFor(i.LastClosingBalance);
			// Con la cobertura verificada, "protegida" = cobertura COMPLETA en todas las posiciones (parcial, ausente o no verificable no).
			bool unprotected = i.Coverage != null ? g.HasPosition && i.Coverage.Overall != CoverageStatus.Completa : x.UnprotectedMicros > 0;
			if (g.HasPosition && !unprotected)
			{
				g.EquityAtStops = i.Balance + x.PnlAtStops;
				g.DistanceToMllAtStops = g.EquityAtStops - g.Mll;
			}
			else if (!g.HasPosition)
			{
				g.EquityAtStops = g.Equity;
				g.DistanceToMllAtStops = g.DistanceToMll;
			}
			bool dll = r.DailyLossLimit > 0;
			if (!double.IsNaN(i.DayStart))
			{
				g.DayPnl = g.Equity - i.DayStart;
				if (dll)
				{
					g.DllRemaining = r.DailyLossLimit + g.DayPnl;
					if (!double.IsNaN(g.EquityAtStops))
						g.DllRemainingAtStops = r.DailyLossLimit + (g.EquityAtStops - i.DayStart);
				}
			}

			// Margen para una operación nueva: lo que falta para MLL/DLL después de los stops abiertos, menos el colchón.
			if (!double.IsNaN(g.DistanceToMllAtStops))
			{
				double room = g.DistanceToMllAtStops;
				if (dll)
					room = double.IsNaN(g.DllRemainingAtStops) ? double.NaN : Math.Min(room, g.DllRemainingAtStops);
				g.Room = double.IsNaN(room) ? double.NaN : room - i.SafetyMargin;
			}

			// Horario
			DateTime nowNy = LucidClock.ToNy(i.Utc, ny);
			g.InWindow = LucidClock.InTradingWindow(nowNy, r);
			if (g.InWindow)
			{
				DateTime deadline = LucidClock.FlatDeadlineNy(nowNy, r);
				if (i.SessionEndUtc != DateTime.MinValue)
				{
					DateTime endNy = LucidClock.ToNy(i.SessionEndUtc, ny);
					if (endNy > nowNy && endNy < deadline) deadline = endNy;   // feriado o cierre anticipado
				}
				g.DeadlineNy = deadline;
				g.MinutesToDeadline = (deadline - nowNy).TotalMinutes;
			}

			g.NewTradeOk = g.InWindow && !unprotected && !double.IsNaN(g.Room) && g.Room >= i.RiskPerTrade
				&& x.MicrosOpen < g.MaxMicros;
			if (!g.NewTradeOk)
				g.NewTradeReason = !g.InWindow ? "fuera del horario de Lucid"
					: unprotected ? "la posición abierta no tiene cobertura completa verificada"
					: double.IsNaN(g.Room) ? "no se puede calcular el margen (falta el saldo de inicio del día o hay un stop sin verificar)"
					: g.Room < i.RiskPerTrade ? "un stop completo de " + Usd(i.RiskPerTrade) + " no entra en el margen (" + Usd(g.Room) + ")"
					: "tamaño: " + x.MicrosOpen.ToString(CultureInfo.InvariantCulture) + " de " + g.MaxMicros.ToString(CultureInfo.InvariantCulture) + " micros";

			// Mensajes (ALTO primero)
			if (!i.Connected) g.Warn(WarnDisconnected);
			if (g.DistanceToMll <= 0)
				g.Alert("MLL alcanzado (" + Usd(g.Mll) + "): la cuenta queda en infracción");
			else if (g.HasPosition && !double.IsNaN(g.DistanceToMllAtStops) && g.DistanceToMllAtStops <= 0)
				g.Alert("si saltan los stops se toca el MLL (" + Usd(g.Mll) + ")");
			if (dll)
			{
				if (double.IsNaN(i.DayStart))
					g.Warn(WarnNoDayStart);
				else if (g.DllRemaining <= 0)
					g.Alert("DLL alcanzado: Lucid bloquea hasta la próxima sesión (18:00 ET)");
				else if (g.HasPosition && !double.IsNaN(g.DllRemainingAtStops) && g.DllRemainingAtStops <= 0)
					g.Alert("si saltan los stops se supera el DLL (" + Usd(r.DailyLossLimit) + ")");
			}
			if (i.Coverage != null)
			{
				CultureInfo inv = CultureInfo.InvariantCulture;
				// Las tres preguntas por separado: cobertura (¿hay stop activo verificable?) y riesgo (¿coincide con la cuenta?).
				var verdicts = new List<string>();
				foreach (PositionCoverage pc in i.Coverage.Positions)
				{
					string who = pc.Master + (pc.Quantity > 0 ? " largo" : " corto");
					if (pc.Status == CoverageStatus.Ausente)
						g.Alert(who + " SIN stop activo: " + pc.Abs.ToString(inv) + " sin cubrir");
					else if (pc.Status == CoverageStatus.Parcial)
						g.Alert(who + ": stop activo solo para " + pc.Covered.ToString(inv) + " de " + pc.Abs.ToString(inv) + " (" + pc.Uncovered.ToString(inv) + " sin cubrir)");
					else if (pc.Status == CoverageStatus.NoVerificable)
						g.Warn(who + ": cobertura NO VERIFICABLE" + (i.Coverage.Verifiable ? " (stop en transición; mirar en Chart Trader)" : " (" + i.Coverage.WhyNotVerifiable + ")"));
					// Lo previsto es el del PLAN elegido (12,5 % del MLL: 250 en la 50K, 125 en la 25K), no el valor configurado: si se cambia
					// el plan sin cambiar 'Riesgo por operación', el renglón no puede decir "previsto 25K USD 250" (lo avisa la configuración aparte).
					double planned = r.PlannedRiskUsd > 0 ? r.PlannedRiskUsd : i.RiskPerTrade;
					if (pc.Covered > 0 && !double.IsNaN(pc.RiskAtStopUsd) && planned > 0)
					{
						bool exceeds = pc.RiskAtStopUsd > planned * 1.1;
						verdicts.Add((pc.RiskAtStopUsd >= 0 ? "≈ " + Usd(pc.RiskAtStopUsd) + " (estimado)" : "stop en ganancia, asegura ≈ " + Usd(-pc.RiskAtStopUsd))
							+ (pc.Covered < pc.Abs ? " para " + pc.Covered.ToString(inv) + " de " + pc.Abs.ToString(inv) : "")
							+ " vs previsto " + r.AccountSize + " " + Usd(planned) + ": " + (exceeds ? "EXCEDE" : "dentro de lo previsto"));
						if (exceeds)
							g.Alert("riesgo al stop ≈ " + Usd(pc.RiskAtStopUsd) + " (estimado) excede lo previsto para la " + r.AccountSize + " (" + Usd(planned) + "): ¿plantilla de otra cuenta?");
					}
					else if (pc.Covered == 0)
						verdicts.Add("sin stop activo: riesgo NO acotado");
				}
				g.RiskVerdict = string.Join(" · ", verdicts.ToArray());
				// Transición que el guardián no puede resolver solo: el riesgo configurado no corresponde a la cuenta elegida.
				if (i.RiskPerTrade > 0 && Math.Abs(i.RiskPerTrade - r.PlannedRiskUsd) > 1)
					g.Warn("configuración: 'Riesgo por operación' " + Usd(i.RiskPerTrade) + " no coincide con lo previsto para la " + r.AccountSize + " ("
						+ Usd(r.PlannedRiskUsd) + ", 12,5 % del MLL): ¿se cambió el plan sin cambiar el riesgo? Revisar las propiedades");
			}
			else if (unprotected)
				g.Alert("posición SIN stop: " + x.UnprotectedMicros.ToString(CultureInfo.InvariantCulture) + " micros sin cubrir");
			// Plantilla de otra cuenta (por ejemplo, la de 50K en la 25K): el stop arriesga más que lo configurado (10 % de tolerancia).
			else if (g.HasPosition && i.RiskPerTrade > 0 && x.PnlAtStops < 0 && -x.PnlAtStops > i.RiskPerTrade * 1.1)
				g.Alert("el stop arriesga " + Usd(-x.PnlAtStops) + ", más que " + Usd(i.RiskPerTrade) + " por operación: ¿plantilla de otra cuenta?");
			if (x.MicrosOpen > g.MaxMicros)
				g.Alert("tamaño " + x.MicrosOpen.ToString(CultureInfo.InvariantCulture) + " micros supera el máximo de " + g.MaxMicros.ToString(CultureInfo.InvariantCulture));
			if (x.UnknownInstrument)
				g.Warn("posición en un instrumento no reconocido: se cuenta como mini (10 micros)");
			if (!g.InWindow && g.HasPosition)
				g.Alert("fuera del horario de Lucid (16:45-18:00 ET o fin de semana): hay que estar flat");
			else if (g.InWindow && g.HasPosition && g.MinutesToDeadline <= 15)
				g.Alert("cerrar antes de las " + g.DeadlineNy.ToString("HH:mm", CultureInfo.InvariantCulture) + " ET (faltan " + Minutes(g.MinutesToDeadline) + ")");
			else if (g.InWindow && g.MinutesToDeadline <= 30)
				g.Warn("cierre obligatorio a las " + g.DeadlineNy.ToString("HH:mm", CultureInfo.InvariantCulture) + " ET (faltan " + Minutes(g.MinutesToDeadline) + ")");
			if (g.InWindow && !g.HasPosition && !g.NewTradeOk && !double.IsNaN(g.Room))
			{
				bool dllBinds = dll && !double.IsNaN(g.DllRemainingAtStops) && g.DllRemainingAtStops < g.DistanceToMllAtStops;
				g.Alert("NO ENTRAR: un stop completo de " + Usd(i.RiskPerTrade) + " dejaría menos de " + Usd(i.SafetyMargin) + " antes del " + (dllBinds ? "DLL" : "MLL"));
			}

			// Objetivo y consistencia (evaluación)
			g.Profit = i.Balance - r.StartBalance;
			if (r.ProfitTarget > 0)
			{
				double best = i.BestDayProfit;
				if (!double.IsNaN(g.DayPnl) && g.DayPnl > 0 && (double.IsNaN(best) || g.DayPnl > best)) best = g.DayPnl;
				if (r.ConsistencyMax > 0 && g.Profit > 0 && !double.IsNaN(best) && best > 0)
					g.Consistency = best / g.Profit;
				if (g.Profit >= r.ProfitTarget)
				{
					if (!double.IsNaN(g.Consistency) && g.Consistency > r.ConsistencyMax)
						g.Warn("objetivo alcanzado, pero la consistencia " + Pct(g.Consistency) + " supera " + Pct(r.ConsistencyMax) + ": el pase se demora");
					else
						g.Notes.Add("objetivo alcanzado: Lucid lo confirma en 5-30 min");
				}
			}
			return g;
		}

		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");

		public static string Usd(double v)
		{
			if (double.IsNaN(v)) return "?";
			return (v < 0 ? "-" : "") + "USD " + Math.Abs(v).ToString("#,##0.00", Ar);
		}

		public static string Pct(double f) { return double.IsNaN(f) ? "?" : (f * 100).ToString("0", Ar) + " %"; }

		public static string Minutes(double m)
		{
			if (double.IsNaN(m)) return "?";
			int t = (int)Math.Floor(m);
			return t >= 60 ? (t / 60).ToString(CultureInfo.InvariantCulture) + " h " + (t % 60).ToString("00", CultureInfo.InvariantCulture) + " min"
				: t.ToString(CultureInfo.InvariantCulture) + " min";
		}
	}

	/// <summary>Seguimiento de saldos de cierre por día operativo (lo registra el indicador; también se puede cargar a mano).</summary>
	public sealed class ClosingBook
	{
		private readonly SortedDictionary<DateTime, double> closes = new SortedDictionary<DateTime, double>();

		public int Count { get { return closes.Count; } }
		public IEnumerable<KeyValuePair<DateTime, double>> Items { get { return closes; } }

		public void Set(DateTime tradingDay, double balance) { closes[tradingDay.Date] = balance; }

		public bool TryGet(DateTime tradingDay, out double balance) { return closes.TryGetValue(tradingDay.Date, out balance); }

		public double MaxClose(double startBalance)
		{
			double m = startBalance;
			foreach (double v in closes.Values) if (v > m) m = v;
			return m;
		}

		/// <summary>Último cierre anterior al día operativo dado (NaN si no hay).</summary>
		public double LastCloseBefore(DateTime tradingDay)
		{
			double r = double.NaN;
			foreach (KeyValuePair<DateTime, double> kv in closes)
			{
				if (kv.Key >= tradingDay.Date) break;
				r = kv.Value;
			}
			return r;
		}

		/// <summary>Mayor ganancia diaria entre días hábiles consecutivos registrados (el primero contra el saldo inicial solo si se indica).</summary>
		public double BestDayProfit(double startBalance, bool firstDayFromStart, out int daysUsed)
		{
			double best = double.NaN;
			daysUsed = 0;
			DateTime prevDay = DateTime.MinValue;
			double prev = double.NaN;
			bool first = true;
			foreach (KeyValuePair<DateTime, double> kv in closes)
			{
				double basis = double.NaN;
				if (first && firstDayFromStart) basis = startBalance;
				else if (!first && PreviousWeekday(kv.Key) == prevDay) basis = prev;
				if (!double.IsNaN(basis))
				{
					double p = kv.Value - basis;
					daysUsed++;
					if (double.IsNaN(best) || p > best) best = p;
				}
				first = false;
				prevDay = kv.Key;
				prev = kv.Value;
			}
			return best;
		}

		public static DateTime PreviousWeekday(DateTime d)
		{
			DateTime p = d.Date.AddDays(-1);
			while (p.DayOfWeek == DayOfWeek.Saturday || p.DayOfWeek == DayOfWeek.Sunday) p = p.AddDays(-1);
			return p;
		}

		public string ToCsv()
		{
			System.Text.StringBuilder sb = new System.Text.StringBuilder("dia_operativo,saldo_cierre\n");
			foreach (KeyValuePair<DateTime, double> kv in closes)
				sb.Append(kv.Key.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture)).Append(',').Append(kv.Value.ToString("0.00", CultureInfo.InvariantCulture)).Append('\n');
			return sb.ToString();
		}

		public static ClosingBook FromCsv(string text)
		{
			ClosingBook b = new ClosingBook();
			if (string.IsNullOrEmpty(text)) return b;
			foreach (string raw in text.Replace("\r", "").Split('\n'))
			{
				string[] f = raw.Split(',');
				if (f.Length < 2) continue;
				DateTime d; double v;
				if (DateTime.TryParseExact(f[0].Trim(), "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.None, out d)
					&& double.TryParse(f[1].Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out v))
					b.Set(d, v);
			}
			return b;
		}
	}

	/// <summary>Plantilla ATM con riesgo y objetivo fijos en USD: los ticks salen de la cantidad. Montos brutos (sin comisiones).</summary>
	public sealed class AtmPlan
	{
		public string Name;
		public int Quantity;
		public double TickValue;
		public double TickSize;
		public int StopTicks, TargetTicks;
		public int TriggerTicks;     // ganancia (ticks) a partir de la cual el stop empieza a moverse a favor
		public int TrailTicks;       // distancia del stop al precio una vez activado
		public int FrequencyTicks;   // el stop se mueve de a este paso
		public double MoveAtFraction;

		public double RiskUsd { get { return Quantity * StopTicks * TickValue; } }
		public double TargetUsd { get { return Quantity * TargetTicks * TickValue; } }
		public double TriggerUsd { get { return Quantity * TriggerTicks * TickValue; } }
		/// <summary>Ganancia asegurada en el momento en que se activa el movimiento (stop a entrada + colchón).</summary>
		public double LockedAtTriggerUsd { get { return Quantity * (TriggerTicks - TrailTicks) * TickValue; } }

		public static AtmPlan Build(string prefix, double riskUsd, double targetUsd, int quantity, double tickSize, double tickValue,
			double moveAtFraction, int cushionTicks, int frequencyTicks)
		{
			if (quantity < 1) throw new ArgumentException("cantidad < 1");
			if (tickValue <= 0 || tickSize <= 0) throw new ArgumentException("tick inválido");
			if (moveAtFraction <= 0 || moveAtFraction >= 1) throw new ArgumentException("la fracción para mover el stop debe estar entre 0 y 1");
			AtmPlan p = new AtmPlan();
			p.Quantity = quantity;
			p.TickValue = tickValue;
			p.TickSize = tickSize;
			p.MoveAtFraction = moveAtFraction;
			// hacia abajo: el riesgo nunca supera el monto pedido
			p.StopTicks = (int)Math.Floor(riskUsd / (quantity * tickValue) + 1e-9);
			p.TargetTicks = (int)Math.Floor(targetUsd / (quantity * tickValue) + 1e-9);
			p.TriggerTicks = (int)Math.Floor(p.TargetTicks * moveAtFraction + 1e-9);
			p.TrailTicks = p.TriggerTicks - Math.Max(0, cushionTicks);
			p.FrequencyTicks = Math.Max(1, frequencyTicks);
			if (p.StopTicks < 1) throw new ArgumentException("el riesgo no alcanza para 1 tick con " + quantity + " contratos");
			if (p.TargetTicks < 2 || p.TriggerTicks < 1 || p.TriggerTicks >= p.TargetTicks) throw new ArgumentException("objetivo demasiado chico para " + quantity + " contratos");
			if (p.TrailTicks < 1) throw new ArgumentException("el colchón es mayor o igual que el disparador");
			p.Name = prefix + " x" + quantity.ToString(CultureInfo.InvariantCulture);
			return p;
		}

		/// <summary>Problemas frente a las reglas (vacío = cumple).</summary>
		public List<string> Check(LucidRules r, double safetyMargin, int microsPerContract)
		{
			List<string> e = new List<string>();
			int micros = Quantity * microsPerContract;
			if (micros > r.MaxMicros) e.Add("cantidad " + micros + " micros supera el máximo de " + r.MaxMicros);
			if (r.Scaling && micros > r.MaxMicrosFor(r.StartBalance)) e.Add("supera el escalado inicial de la fondeada (" + r.MaxMicrosFor(r.StartBalance) + " micros)");
			double risk = RiskUsd * microsPerContract;
			if (r.DailyLossLimit > 0 && risk + safetyMargin > r.DailyLossLimit) e.Add("el stop (" + LucidGuard.Usd(risk) + ") más el margen supera el DLL");
			if (risk + safetyMargin >= r.MaxLossLimit) e.Add("el stop (" + LucidGuard.Usd(risk) + ") más el margen alcanza el MLL");
			return e;
		}
	}
}
