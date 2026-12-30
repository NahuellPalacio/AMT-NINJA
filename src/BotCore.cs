// MNQ AMT / Bot - núcleo puro del bot H2 (sin NinjaTrader): plantilla por estructura, movimiento del stop, salida emulada,
// orden simulada del modo Observar (BotShadow), detector de E2S-v1 (BotE2Day = tools/candidatos.py), cuenta de evaluación día por
// día (BotLucidSim) y el candado de cuentas (BotAccounts: simulación, o una cuenta real autorizada a mano por el usuario, y la
// protección de saldo antes de abrir). Misma regla que tools/backtest_lucid.py (Template, choose_template, simulate_atm,
// usd_result, run_account). Desde la 0.7.0 también decide, sin enviar nada, qué hacer con el stop y el objetivo cuando el usuario
// los toca a mano (BotOrderWatch, BotExits). No contiene lógica de órdenes
// ni lee cuentas: la estrategia bot\MNQBotH2.cs le pasa precios, nombres, estados de órdenes, la posición y el saldo.
// "mnq.ps1 probar" lo contrasta con Python (tools/bot_contraste.py) en caminos de precio SINTÉTICOS.

using System;
using System.Collections.Generic;
using System.Globalization;

namespace MnqAmt.Bot
{
	/// <summary>Montos por operación. P250_350 = las plantillas Only50K de NinjaTrader; P150_250 = la del análisis PASE-v1;
	/// P125_175 = las plantillas Only25K (cuentas de 25K). P125_175_a_250_350 (bot 0.8.0, pedido del usuario del 08/12 para remontar
	/// la 50K-Warning): en cada señal, 125/175 si el margen al límite de pérdida es menor que el umbral (600 de fábrica) y 250/350 si
	/// llega (BotPlans.Effective; lectura REMONTAR-v0). P125_1000 (bot 0.10.0, pedido del usuario del 15/12 para una LucidPro 25K):
	/// pierde 125 / gana 1.000 con las mismas cantidades que 125/175 (x1/x2/x5: mismas entradas, otra salida); cuenta simulada
	/// LucidPro 25K (objetivo 1.250, sin DLL, sin consistencia; lectura PRO25-v0). P200_450 (bot 0.11.0, pedido del usuario del 16/12
	/// para la 50K): pierde 200 / gana 450 con x1/x2/x4/x8 (la regla de PASE-v1: x4 y x8 con el stop de x5 y x10 del 250/350, más
	/// dos; toma todas las señales del 250/350 y además las de 251 a 400 ticks con x1); cuenta simulada 50K (lectura P200-v0).
	/// Los valores se agregan al final: los espacios de trabajo guardan el número.</summary>
	public enum BotPlan { P250_350 = 0, P150_250 = 1, P125_175 = 2, P125_175_a_250_350 = 3, P125_1000 = 4, P200_450 = 5 }

	public sealed class BotTemplate
	{
		public string Name;
		public int Quantity, StopTicks, TargetTicks, TriggerTicks, TrailTicks, FreqTicks;
	}

	public static class BotPlans
	{
		public const double MoveAt = 0.5;    // el stop empieza a moverse al 50 % del objetivo (plantillas actuales)
		public const int Cushion = 1;        // stop a entrada + 1 tick al activarse
		public const int Freq = 4;           // pasos de 4 ticks, como el AutoTrail de NinjaTrader
		public const int MaxMicros = 40;     // tamaño máximo de la 50K de evaluación

		public const int MaxMicros25K = 20;  // tamaño máximo de la 25K de evaluación

		public const double SwitchRoomDefault = 600.0;   // P125_175_a_250_350: margen desde el que se usa 250/350 (REMONTAR-v0)

		/// <summary>True si el plan cambia de montos según el margen de la cuenta (125/175 -> 250/350).</summary>
		public static bool IsMixed(BotPlan p) { return p == BotPlan.P125_175_a_250_350; }

		/// <summary>El plan con el que se opera una señal. Los planes fijos son ellos mismos. El mixto: 250/350 si el margen al límite de
		/// pérdida (saldo - MLL) llega al umbral; si no, o si el margen no se conoce (NaN), 125/175. Se decide en cada señal: si una
		/// pérdida baja el margen del umbral, la siguiente vuelve a 125/175.</summary>
		public static BotPlan Effective(BotPlan p, double room, double switchRoom)
		{
			if (!IsMixed(p)) return p;
			return !double.IsNaN(room) && room >= switchRoom ? BotPlan.P250_350 : BotPlan.P125_175;
		}

		/// <summary>True si el plan es el de la LucidPro 25K (125/1000, bot 0.10.0).</summary>
		public static bool IsPro(BotPlan p) { return p == BotPlan.P125_1000; }

		/// <summary>True si el plan es el de una cuenta de 25K (Only25K: 125/175; LucidPro 25K: 125/1000). El mixto es de una 50K.</summary>
		public static bool Is25K(BotPlan p) { return p == BotPlan.P125_175 || p == BotPlan.P125_1000; }
		// Con el plan mixto sin resolver (no debería pasar: se resuelve con Effective) los montos son los del chico: lo más prudente.
		private static BotPlan Fixed(BotPlan p) { return IsMixed(p) ? BotPlan.P125_175 : p; }
		public static double RiskUsd(BotPlan p)
		{
			p = Fixed(p);
			if (p == BotPlan.P200_450) return 200.0;
			return p == BotPlan.P125_175 || p == BotPlan.P125_1000 ? 125.0 : (p == BotPlan.P150_250 ? 150.0 : 250.0);
		}
		public static double RewardUsd(BotPlan p)
		{
			p = Fixed(p);
			if (p == BotPlan.P125_1000) return 1000.0;
			if (p == BotPlan.P200_450) return 450.0;
			return p == BotPlan.P125_175 ? 175.0 : (p == BotPlan.P150_250 ? 250.0 : 350.0);
		}
		public static int[] Quantities(BotPlan p)
		{
			p = Fixed(p);
			if (p == BotPlan.P200_450) return new[] { 1, 2, 4, 8 };
			return p == BotPlan.P125_175 || p == BotPlan.P125_1000 ? new[] { 1, 2, 5 } : (p == BotPlan.P150_250 ? new[] { 1, 2, 3, 6 } : new[] { 2, 5, 10 });
		}
		public static string Prefix(BotPlan p)
		{
			p = Fixed(p);
			if (p == BotPlan.P125_1000) return "Pro25K";
			if (p == BotPlan.P200_450) return "P200";
			return p == BotPlan.P125_175 ? "Only25K" : (p == BotPlan.P150_250 ? "P150" : "Only50K");
		}
		/// <summary>Nombre de la cuenta en backtest_operaciones.csv con la que se compara el bot (125/1000 y 200/450: las de
		/// tools/pro25k.py y tools/p200.py, que no publican operaciones en el backtest; bot_contraste dice "no se compara").</summary>
		public static string BacktestAccount(BotPlan p)
		{
			if (p == BotPlan.P125_1000) return "PRO-125/1000";
			if (p == BotPlan.P200_450) return "50K-200/450";
			return p == BotPlan.P125_175 ? "25K" : (p == BotPlan.P150_250 ? "50K-150" : "50K");
		}
		public static string Label(BotPlan p)
		{
			if (IsMixed(p)) return "125/175→250/350";
			if (p == BotPlan.P125_1000) return "125/1000";
			if (p == BotPlan.P200_450) return "200/450";
			return p == BotPlan.P125_175 ? "125/175" : (p == BotPlan.P150_250 ? "150/250" : "250/350");
		}
		/// <summary>La cuenta de evaluación a la que corresponde el plan: "25K PRO", "25K" o "50K" (para el panel).</summary>
		public static string AccountSize(BotPlan p) { return IsPro(p) ? "25K PRO" : (Is25K(p) ? "25K" : "50K"); }
		public static int MaxMicrosFor(BotPlan p) { return Is25K(p) ? MaxMicros25K : MaxMicros; }

		/// <summary>Igual que backtest_lucid.Template y AtmPlan.Build: ticks hacia abajo para no superar el monto.</summary>
		public static BotTemplate Build(BotPlan p, int quantity, double tickValue)
		{
			if (quantity < 1 || tickValue <= 0) throw new ArgumentException("cantidad o valor del tick inválidos");
			BotTemplate t = new BotTemplate();
			double per = quantity * tickValue;
			t.Quantity = quantity;
			t.StopTicks = (int)Math.Floor(RiskUsd(p) / per + 1e-9);
			t.TargetTicks = (int)Math.Floor(RewardUsd(p) / per + 1e-9);
			t.TriggerTicks = (int)Math.Floor(t.TargetTicks * MoveAt + 1e-9);
			t.TrailTicks = t.TriggerTicks - Cushion;
			t.FreqTicks = Freq;
			t.Name = Prefix(p) + " x" + quantity.ToString(CultureInfo.InvariantCulture);
			return t;
		}

		public static List<BotTemplate> Templates(BotPlan p, double tickValue)
		{
			List<BotTemplate> list = new List<BotTemplate>();
			foreach (int q in Quantities(p)) list.Add(Build(p, q, tickValue));
			return list;
		}

		/// <summary>La de MÁS contratos cuyo stop queda igual o más lejos que el stop estructural; null si ninguna alcanza.</summary>
		public static BotTemplate Choose(BotPlan p, long structuralTicks, double tickValue)
		{
			BotTemplate best = null;
			foreach (BotTemplate t in Templates(p, tickValue))
				if (t.StopTicks >= structuralTicks && (best == null || t.Quantity > best.Quantity)) best = t;
			return best;
		}

		/// <summary>Resultado en USD: ticks por contrato x contratos x valor del tick, menos la comisión por contrato.</summary>
		public static double NetUsd(long ticksPerContract, int quantity, double tickValue, double commissionPerContract)
		{
			return ticksPerContract * tickValue * quantity - commissionPerContract * quantity;
		}
	}

	/// <summary>
	/// Movimiento del stop de la plantilla, igual que simulate_atm: cuando el precio llega a TriggerTicks a favor, el stop pasa a
	/// entrada + 1 tick y desde ahí sigue al precio a TrailTicks de distancia, de a FreqTicks. Precios en ticks.
	/// </summary>
	public sealed class BotTrail
	{
		private readonly int dir;
		private readonly long entry;
		private readonly BotTemplate tpl;
		private long stop, anchor;
		private bool on;
		private int moves;

		public BotTrail(int direction, long entryTicks, BotTemplate template)
		{
			if (direction != 1 && direction != -1) throw new ArgumentException("dirección");
			dir = direction;
			entry = entryTicks;
			tpl = template;
			stop = entry - dir * tpl.StopTicks;
		}

		public int Direction { get { return dir; } }
		public long Entry { get { return entry; } }
		public long Stop { get { return stop; } }
		public long Target { get { return entry + dir * tpl.TargetTicks; } }
		public bool Active { get { return on; } }
		public int Moves { get { return moves; } }
		public BotTemplate Template { get { return tpl; } }

		/// <summary>Un precio operado. Devuelve true si el stop se movió (hay que llevar la orden de stop a Stop).</summary>
		public bool OnPrice(long px)
		{
			long fav = (px - entry) * dir;
			if (!on && fav >= tpl.TriggerTicks) { on = true; anchor = tpl.TriggerTicks; }
			if (!on) return false;
			while (fav >= anchor + tpl.FreqTicks) anchor += tpl.FreqTicks;
			long ns = entry + dir * (anchor - tpl.TrailTicks);
			if ((ns - stop) * dir > 0) { stop = ns; moves++; return true; }
			return false;
		}
	}

	/// <summary>
	/// Salida emulada precio a precio con las reglas del backtest, solo para el cruce con Python (en NinjaTrader las salidas las
	/// ejecuta el simulador): primero el stop vigente (sale en el stop menos el deslizamiento), después el objetivo (cuenta solo si
	/// el precio lo atraviesa por 1 tick) y después se mueve el stop.
	/// </summary>
	public sealed class BotExitSim
	{
		public readonly BotTrail Trail;
		public readonly int SlipTicks;
		public bool Done;
		public long Exit;
		public string Reason = "";

		public BotExitSim(int direction, long entryTicks, BotTemplate template, int slipTicks)
		{
			Trail = new BotTrail(direction, entryTicks, template);
			SlipTicks = slipTicks;
		}

		public bool OnPrice(long px)
		{
			if (Done) return true;
			int d = Trail.Direction;
			if ((d > 0 && px <= Trail.Stop) || (d < 0 && px >= Trail.Stop))
			{
				Exit = Trail.Stop - d * SlipTicks;
				Reason = Trail.Active ? "STOP_MOVIDO" : "STOP";
				Done = true;
				return true;
			}
			if ((d > 0 && px >= Trail.Target + 1) || (d < 0 && px <= Trail.Target - 1))
			{
				Exit = Trail.Target;
				Reason = "OBJETIVO";
				Done = true;
				return true;
			}
			Trail.OnPrice(px);
			return false;
		}

		/// <summary>Sin más precios: sale en el último con deslizamiento (FIN_DATOS, como simulate_atm).</summary>
		public void End(long lastPx)
		{
			if (Done) return;
			Exit = lastPx - Trail.Direction * SlipTicks;
			Reason = "FIN_DATOS";
			Done = true;
		}

		public long TicksPerContract { get { return (Exit - Trail.Entry) * Trail.Direction; } }
	}

	/// <summary>
	/// Una orden H2 SIMULADA (modo Observar: no se envía nada). Se le pasan los precios operados del día de la orden con su minuto
	/// desde las 09:30 ET. Reglas del backtest: el límite se ejecuta si el precio lo ATRAVIESA por 1 tick (desde FromMinute y antes
	/// de las 15:30); después sale como BotExitSim (stop con 1 tick de deslizamiento, objetivo atravesado, stop que sigue); a las
	/// 15:55 sale en el último precio anterior con deslizamiento (TIEMPO). Lo peor de la operación (Mae) cuenta como en usd_result.
	/// </summary>
	public sealed class BotShadow
	{
		public readonly int Dir;
		public readonly long Level;
		public readonly BotTemplate Tpl;
		public readonly int FromMinute, SlipTicks;
		/// <summary>Horarios de la orden en minutos desde el inicio de SU sesión: los del día (BotSchedule) salvo que se cambien
		/// (0.9.0: la posición de la noche sale en BotNight.ExitEnd).</summary>
		public int EntryLastEnd = BotSchedule.EntryLastEnd, ExitEnd = BotSchedule.ExitEnd;
		public bool Filled, Done;
		public string Reason = "";
		public long Exit, MaeTicks;
		public int FillMinute = -1, ExitMinute = -1;
		public BotExitSim Sim;
		private long lastPx;
		private bool hasLast;

		public BotShadow(int direction, long levelTicks, BotTemplate template, int fromMinute, int slipTicks)
		{
			if (direction != 1 && direction != -1) throw new ArgumentException("dirección");
			Dir = direction;
			Level = levelTicks;
			Tpl = template;
			FromMinute = fromMinute;
			SlipTicks = slipTicks;
		}

		public BotTrail Trail { get { return Sim == null ? null : Sim.Trail; } }

		/// <summary>
		/// Posición simulada que entra A MERCADO (E2S): ya está ejecutada en entryTicks en el minuto dado. adverseTicks = lo peor contra
		/// la entrada dentro del segundo de la entrada hasta ese precio (el backtest mira el segundo entero); lastPx = el precio del evento.
		/// </summary>
		public static BotShadow Market(int direction, long entryTicks, BotTemplate template, int slipTicks, int minute, long adverseTicks, long lastPx)
		{
			BotShadow s = new BotShadow(direction, entryTicks, template, minute, slipTicks);
			s.Filled = true;
			s.FillMinute = minute;
			s.Sim = new BotExitSim(direction, entryTicks, template, slipTicks);
			s.MaeTicks = Math.Max(0, adverseTicks);
			s.lastPx = lastPx;
			s.hasLast = true;
			return s;
		}

		/// <summary>La misma posición a mercado con otra hora de salida por tiempo (minutos desde el inicio de su sesión).</summary>
		public static BotShadow Market(int direction, long entryTicks, BotTemplate template, int slipTicks, int minute, long adverseTicks, long lastPx, int exitEnd)
		{
			BotShadow s = Market(direction, entryTicks, template, slipTicks, minute, adverseTicks, lastPx);
			s.ExitEnd = exitEnd;
			return s;
		}

		/// <summary>Un precio operado (m = minutos desde las 09:30 ET del día de la orden; de noche, desde el inicio de la franja).
		/// true si se ejecutó o terminó.</summary>
		public bool OnPrice(int m, long px)
		{
			if (Done) return false;
			bool filledNow = false;
			if (!Filled)
			{
				if (m >= EntryLastEnd) { Done = true; Reason = "CANCELADA_1530"; ExitMinute = m; return true; }
				if (m < FromMinute) return false;
				if (!(Dir > 0 ? px <= Level - 1 : px >= Level + 1)) return false;
				Filled = filledNow = true;
				FillMinute = m;
				Sim = new BotExitSim(Dir, Level, Tpl, SlipTicks);
			}
			if (m >= ExitEnd)
			{
				Close(hasLast ? lastPx - Dir * SlipTicks : px - Dir * SlipTicks, "TIEMPO", m);
				return true;
			}
			if (Sim.OnPrice(px))
			{
				Close(Sim.Exit, Sim.Reason, m);
				return true;
			}
			Adverse(px);
			lastPx = px;
			hasLast = true;
			return filledNow;
		}

		/// <summary>El día terminó sin un precio después de las 15:55: la orden vence o la posición sale en el último precio (TIEMPO).</summary>
		public bool EndOfDay(int m)
		{
			if (Done) return false;
			if (!Filled) { Done = true; Reason = "CANCELADA_1530"; ExitMinute = m; return true; }
			Close(lastPx - Dir * SlipTicks, "TIEMPO", m);
			return true;
		}

		private void Close(long exit, string reason, int m)
		{
			Exit = exit;
			Reason = reason;
			ExitMinute = m;
			Done = true;
			Adverse(exit);
		}

		private void Adverse(long px)
		{
			long a = (Level - px) * Dir;
			if (a > MaeTicks) MaeTicks = a;
		}

		public long TicksPerContract { get { return (Exit - Level) * Dir; } }

		public double NetUsd(double tickValue, double commissionPerContract)
		{
			return BotPlans.NetUsd(TicksPerContract, Tpl.Quantity, tickValue, commissionPerContract);
		}

		/// <summary>Lo peor de la operación en USD, como usd_result del backtest: min(-Mae x contratos - comisión, neto).</summary>
		public double WorstUsd(double tickValue, double commissionPerContract)
		{
			return Math.Min(-MaeTicks * tickValue * Tpl.Quantity - commissionPerContract * Tpl.Quantity, NetUsd(tickValue, commissionPerContract));
		}
	}

	/// <summary>
	/// La cuenta de evaluación día por día con las reglas de backtest_lucid.run_account: MLL por cierre que sube hasta el bloqueo,
	/// DLL, objetivo y consistencia. Cada día evaluable se agrega con o sin operación (neto y peor en USD). Al pasar o quemarse, queda fija.
	/// </summary>
	public sealed class BotLucidSim
	{
		public readonly double Start, MllUsd, TrailLock, TargetUsd, DllUsd, Consistency;
		public double Balance, MaxClose, BestDay, MaxDrawdown, MinBalance;
		public int Days, Trades, Wins, DllHits, EndDay;
		public string Result = "SIN_TERMINAR";

		public BotLucidSim(double start, double mll, double trailLock, double target, double dll, double consistency)
		{
			Start = start; MllUsd = mll; TrailLock = trailLock; TargetUsd = target; DllUsd = dll; Consistency = consistency;
			Balance = MaxClose = MinBalance = start;
		}

		/// <summary>La 50K de evaluación de Lucid (los mismos números que ACCOUNTS en backtest_lucid.py).</summary>
		public static BotLucidSim Eval50K() { return new BotLucidSim(50000.0, 2000.0, 52100.0, 3000.0, 1200.0, 0.40); }

		/// <summary>La 25K de evaluación de Lucid (los mismos números que ACCOUNTS en backtest_lucid.py).</summary>
		public static BotLucidSim Eval25K() { return new BotLucidSim(25000.0, 1000.0, 26100.0, 1250.0, 600.0, 0.40); }

		/// <summary>La LucidPro 25K de evaluación (centro de ayuda de Lucid, leído el 15/12/2026): objetivo 1.250, MLL 1.000 por cierre
		/// con bloqueo en 25.100 al superar 26.100, SIN DLL (0 = no hay) y SIN consistencia en la evaluación (infinito: nunca frena).
		/// Los mismos números que tools/pro25k.py (PRO25-v0).</summary>
		public static BotLucidSim EvalPro25K() { return new BotLucidSim(25000.0, 1000.0, 26100.0, 1250.0, 0.0, double.PositiveInfinity); }

		/// <summary>La cuenta simulada que corresponde al plan: 125/1000 -> LucidPro 25K; 125/175 -> 25K; los demás (250/350, 150/250,
		/// el mixto y 200/450) -> 50K.</summary>
		public static BotLucidSim ForPlan(BotPlan p) { return BotPlans.IsPro(p) ? EvalPro25K() : (BotPlans.Is25K(p) ? Eval25K() : Eval50K()); }

		public bool Finished { get { return Result != "SIN_TERMINAR"; } }
		public double Profit { get { return Balance - Start; } }
		/// <summary>Nivel del MLL para el día siguiente.</summary>
		public double MllLevel { get { return Math.Min(Math.Max(MaxClose, Start), TrailLock) - MllUsd; } }

		public void AddDay(bool trade, double net, double worst)
		{
			AddDay(trade ? 1 : 0, trade && net > 0 ? 1 : 0, net, worst);
		}

		/// <summary>Un día con varias operaciones (H2 + E2S): net = suma de los netos; worst = suma de lo peor de cada una (conservador,
		/// como tools/candidatos.py). trades y wins solo cuentan para el panel; la regla de la cuenta es la de un día de run_account.</summary>
		public void AddDay(int trades, int wins, double net, double worst)
		{
			if (Finished) return;
			Days++;
			double mll = MllLevel, pnl = 0.0;
			if (trades > 0)
			{
				Trades += trades;
				double dllLevel = DllUsd > 0 ? Balance - DllUsd : double.NegativeInfinity;
				if (Balance + worst <= Math.Max(mll, dllLevel))
				{
					if (mll >= dllLevel)
					{
						Balance += worst;
						Track();
						Result = "QUEMADA";
						EndDay = Days;
						return;
					}
					net = -DllUsd;
					DllHits++;
					wins = 0;
				}
				pnl = net;
				Wins += wins;
				Balance += pnl;
			}
			MaxClose = Math.Max(MaxClose, Balance);
			BestDay = Math.Max(BestDay, pnl);
			Track();
			double profit = Balance - Start;
			if (profit >= TargetUsd && BestDay <= Consistency * profit + 1e-9) { Result = "PASA"; EndDay = Days; }
		}

		private void Track()
		{
			MaxDrawdown = Math.Max(MaxDrawdown, MaxClose - Balance);
			MinBalance = Math.Min(MinBalance, Balance);
		}
	}

	/// <summary>
	/// E2S-v1 (candidato de CAND-v1) en un día, precio a precio: ruptura por 1 tick del máximo o del mínimo RTH de ayer antes de las
	/// 15:30 ET (el evento E2 de EST-v1), A FAVOR. Mismas reglas que tools/candidatos.py (e2s_signal), que usa barras de 1 segundo:
	/// - un lado no cuenta si la RTH abre ya más allá de ese nivel (primer precio de la RTH);
	/// - el evento es el primer precio que supera el nivel por 1 tick; si en ese mismo segundo también rompe el otro lado, el día no cuenta;
	/// - entrada a mercado: nivel +/- 1 tick más el deslizamiento; stop estructural nivel - 2U; objetivo propio nivel + 2U.
	/// Solo detecta: no contiene lógica de órdenes. "mnq.ps1 probar" la contrasta con Python en días SINTÉTICOS.
	/// </summary>
	public sealed class BotE2Day
	{
		public const string Setup = "E2S-v1";
		public const int LastSecond = 6 * 3600;      // 15:30 ET, en segundos desde las 09:30: después ya no hay evento

		private readonly long high, low;
		private readonly int twoU, slip, lastSecond;
		private bool started, upOut, downOut;
		private int curSec = int.MinValue;
		private long secLow, secHigh;

		public bool HasEvent, Cancelled;
		public int Direction, EventSecond = -1;
		public long Level, Entry, Stop, Target, AdverseTicks;

		public BotE2Day(long prevHighTicks, long prevLowTicks, int twoUTicks, int slipTicks)
			: this(prevHighTicks, prevLowTicks, twoUTicks, slipTicks, LastSecond)
		{
		}

		/// <summary>El mismo detector con otro último segundo para el evento (0.9.0, la franja de noche: BotNight.EntryLastSecond,
		/// en segundos desde el inicio de la franja).</summary>
		public BotE2Day(long prevHighTicks, long prevLowTicks, int twoUTicks, int slipTicks, int lastEventSecond)
		{
			if (prevHighTicks < prevLowTicks || twoUTicks < 1 || slipTicks < 0 || lastEventSecond < 1) throw new ArgumentException("niveles de ayer o 2U inválidos");
			high = prevHighTicks;
			low = prevLowTicks;
			twoU = twoUTicks;
			slip = slipTicks;
			lastSecond = lastEventSecond;
		}

		public long PrevHigh { get { return high; } }
		public long PrevLow { get { return low; } }
		public int TwoUTicks { get { return twoU; } }
		/// <summary>Stop estructural medido desde la entrada (2U + 1 tick + deslizamiento): con esto se elige la plantilla.</summary>
		public long RiskTicks { get { return (Entry - Stop) * Direction; } }
		/// <summary>Los mismos nombres que tools/candidatos.py.</summary>
		public string Reason { get { return Cancelled ? "dos_lados_en_el_mismo_segundo" : (HasEvent ? "evento" : "sin_evento"); } }

		/// <summary>Un precio operado de la RTH, en orden (second = segundos desde las 09:30 ET). true si ESTE precio es el evento.</summary>
		public bool OnPrice(int second, long px)
		{
			if (second != curSec) { curSec = second; secLow = secHigh = px; }
			else
			{
				if (px < secLow) secLow = px;
				if (px > secHigh) secHigh = px;
			}
			if (!started)
			{
				started = true;
				upOut = px >= high + 1;
				downOut = px <= low - 1;
			}
			bool up = !upOut && px >= high + 1, down = !downOut && px <= low - 1;
			if (HasEvent)
			{
				if (!Cancelled && second == EventSecond && ((Direction > 0 && down) || (Direction < 0 && up))) Cancelled = true;
				return false;
			}
			if (second >= lastSecond || (!up && !down)) return false;
			Direction = up ? 1 : -1;
			Level = up ? high : low;
			Entry = Level + Direction * (1 + slip);
			Stop = Level - Direction * twoU;
			Target = Level + Direction * twoU;
			EventSecond = second;
			AdverseTicks = Math.Max(0, Direction > 0 ? Entry - secLow : secHigh - Entry);
			HasEvent = true;
			return true;
		}
	}

	/// <summary>Modo del bot. Observar (de fábrica): NO envía ninguna orden; simula las del plan y suma el resultado.
	/// OrdenesSoloSim: órdenes únicamente en Sim101 / Playback101. OrdenesCuentaReal (0.6.0): órdenes en la cuenta de esa instancia,
	/// solo si el usuario la autorizó a mano ahí mismo (BotAccounts.Lock) y con las protecciones de saldo (BotAccounts.EntryLock).
	/// Los valores se agregan al final: los espacios de trabajo guardan el número.</summary>
	public enum BotMode { Observar = 0, OrdenesSoloSim = 1, OrdenesCuentaReal = 2 }

	/// <summary>Lo que NinjaTrader informa de una orden de salida del bot, ya traducido por la estrategia (OrderState).
	/// Pending: Initialized, Submitted, ChangePending, ChangeSubmitted. Live: Accepted, Working, TriggerPending.
	/// Other: CancelPending, CancelSubmitted, Unknown (no dicen nada nuevo).</summary>
	public enum BotOrderState { Pending = 0, Live = 1, PartFilled = 2, Filled = 3, Cancelled = 4, Rejected = 5, Other = 6 }

	/// <summary>Lo que revela una actualización: nada, que el usuario cambió el precio a mano o que alguien que no es el bot la canceló.</summary>
	public enum BotOrderNews { None = 0, ManualChange = 1, ManualCancel = 2 }

	/// <summary>
	/// Una orden de salida del bot (stop u objetivo), para separar lo que pidió el bot de lo que hizo el usuario a mano (bot 0.7.0,
	/// pedido del usuario del 08/12: «que tome la operativa pero que nos deje modificar el stop»). El bot anota cada pedido con
	/// Request ANTES de enviarlo (NinjaTrader llama a OnOrderUpdate dentro del método de la orden); NinjaTrader informa los estados
	/// con Update. Es manual: (1) un cambio que empieza (Pending) sin un pedido del bot en curso, aunque NinjaTrader después informe
	/// el precio viejo (08/12, Tradovate: el bróker aceptó 26679 y NinjaTrader siguió mostrando 26684,75); (2) un precio confirmado
	/// distinto del último confirmado sin pedido del bot; (3) un pedido del bot confirmado con otro precio. Desde ahí el precio es del
	/// usuario: BotExits.NeedsSend lo deja y solo ajusta la cantidad a la posición. La cantidad no cuenta para decidir si es manual
	/// (una ejecución parcial la baja). Una cancelación que el bot no pidió es ManualCancel. Precios en ticks.
	/// </summary>
	public sealed class BotOrderWatch
	{
		private bool sawPending, cancelAsked;

		public long Requested { get; private set; }
		public int RequestedQty { get; private set; }
		public long Live { get; private set; }          // último precio confirmado (Accepted / Working)
		public int LiveQty { get; private set; }        // lo que falta ejecutar de la orden (cantidad - ejecutado)
		public bool HasLive { get; private set; }
		public bool Asked { get; private set; }         // el bot ya la envió al menos una vez (desde la última Restart)
		public bool Busy { get; private set; }          // el bot pidió algo que NinjaTrader todavía no confirmó
		public bool Manual { get; private set; }        // el usuario la tocó: el precio es suyo
		public bool PartFilled { get; private set; }
		public bool Filled { get; private set; }
		public bool Done { get; private set; }          // ejecutada, cancelada o rechazada: no recibe más pedidos
		public bool CancelledByUser { get; private set; }
		public int Changes { get; private set; }        // cambios de precio pedidos por el bot (la colocación no cuenta)

		/// <summary>El bot va a enviar (colocar o cambiar) la orden con este precio y esta cantidad.</summary>
		public void Request(long px, int qty)
		{
			if (HasLive && px != Live) Changes++;
			Requested = px;
			RequestedQty = qty;
			Asked = true;
			Busy = true;
			sawPending = false;
		}

		/// <summary>El bot va a cancelar la orden (la cancelación que sigue no es del usuario).</summary>
		public void RequestCancel() { cancelAsked = true; }

		/// <summary>NinjaTrader puso otra orden del bot con el mismo nombre después de que la anterior figuró cancelada (la reemplazó):
		/// se sigue con la nueva como ya enviada. Conserva Manual: si el usuario la había movido, el precio sigue siendo el suyo.</summary>
		public void Adopt()
		{
			Done = false;
			Filled = false;
			PartFilled = false;
			CancelledByUser = false;
			cancelAsked = false;
			Asked = true;
			Busy = false;
			sawPending = false;
			HasLive = false;
		}

		/// <summary>Precio que pidió el usuario en su cambio (el de la orden en ChangePending, aunque después NinjaTrader informe el
		/// viejo); 0 si no se supo.</summary>
		public long UserAsked { get; private set; }

		public BotOrderNews Update(BotOrderState s, long px, int qtyLeft)
		{
			return Update(s, px, qtyLeft, 0);
		}

		/// <summary>askedPx: el precio pedido en un cambio en curso (StopPriceChanged / LimitPriceChanged de la orden), 0 si no se
		/// sabe. Un cambio sin pedido del bot que pide el mismo precio vivo no es del usuario (un duplicado: el 08/12 hubo «Change
		/// submitted» repetidos al mismo precio); con otro precio, o sin saberlo, es del usuario.</summary>
		public BotOrderNews Update(BotOrderState s, long px, int qtyLeft, long askedPx)
		{
			if (Done) return BotOrderNews.None;    // actualizaciones tardías de una orden terminada
			switch (s)
			{
				case BotOrderState.Pending:
					if (Busy) { sawPending = true; return BotOrderNews.None; }
					if (!HasLive) return BotOrderNews.None;
					if (askedPx > 0 && askedPx == Live) return BotOrderNews.None;
					if (askedPx > 0) UserAsked = askedPx;
					return MarkManual();
				case BotOrderState.Live:
				case BotOrderState.PartFilled:
				{
					bool had = HasLive;
					long prev = Live;
					Live = px;
					LiveQty = qtyLeft;
					HasLive = true;
					if (s == BotOrderState.PartFilled) PartFilled = true;
					if (Busy)
					{
						if (!sawPending) return BotOrderNews.None;   // todavía el estado anterior al pedido
						Busy = false;
						return px == Requested ? BotOrderNews.None : MarkManual();
					}
					return had && px != prev ? MarkManual() : BotOrderNews.None;
				}
				case BotOrderState.Filled:
					Filled = true;
					Done = true;
					Busy = false;
					return BotOrderNews.None;
				case BotOrderState.Cancelled:
					Done = true;
					Busy = false;
					if (cancelAsked) return BotOrderNews.None;
					CancelledByUser = true;
					return BotOrderNews.ManualCancel;
				case BotOrderState.Rejected:
					Done = true;
					Busy = false;
					return BotOrderNews.None;
				default:
					return BotOrderNews.None;
			}
		}

		private BotOrderNews MarkManual()
		{
			if (Manual) return BotOrderNews.None;   // ya era manual: nada nuevo que avisar
			Manual = true;
			return BotOrderNews.ManualChange;
		}
	}

	/// <summary>Las salidas del bot con una posición abierta (0.7.0): qué enviar y cuánto, sin pisar lo que el usuario hizo a mano.</summary>
	public static class BotExits
	{
		/// <summary>Segundos que tiene que durar una situación manual (cuenta sin la posición, stop cancelado) antes de actuar: la
		/// ejecución de una salida del propio bot llega en milisegundos y no debe confundirse con un cierre a mano.</summary>
		public const int ManualGraceSeconds = 2;

		/// <summary>
		/// ¿Hay que enviar la orden? Sin orden todavía (o si el envío anterior no salió): sí, al precio del bot. Con un pedido en
		/// curso, ejecutándose en parte o terminada (también cancelada por el usuario: no se repone, porque el bot no ve un stop que el
		/// usuario haya puesto aparte y dos stops darían vuelta la cuenta): no. Tampoco con un pedido en curso, aunque la regla se
		/// siga moviendo (NinjaTrader los encolaría: el 08/12 hubo miles de pedidos internos con el stop de la plantilla reafirmado en
		/// cada tick). Si el usuario la movió a mano, el precio es el suyo y solo se ajusta la cantidad a la posición.
		/// </summary>
		public static bool NeedsSend(BotOrderWatch w, long botPx, int qty, out long px)
		{
			px = botPx;
			if (qty <= 0) return false;
			if (w == null) return true;
			if (!w.Asked) return !w.Done;
			if (w.Busy || w.Done || w.PartFilled || !w.HasLive) return false;
			px = w.Manual ? w.Live : botPx;
			return px != w.Live || qty != w.LiveQty;
		}

		/// <summary>Cantidad del stop y del objetivo: lo que le queda al bot, salvo que la cuenta tenga menos en su dirección (el usuario
		/// cerró una parte a mano): entonces lo de la cuenta, para que el stop no la dé vuelta. Con la cuenta sin posición (o al revés)
		/// se deja lo del bot: puede ser el instante entre la ejecución y la posición de la cuenta; el cierre a mano lo ve WatchManual.</summary>
		public static int ProtectQty(int dir, int botRemaining, int accountSigned)
		{
			if (botRemaining <= 0) return 0;
			long inDir = (long)accountSigned * dir;
			return inDir > 0 && inDir < botRemaining ? (int)inDir : botRemaining;
		}

		/// <summary>Cuántos contratos puede cerrar el bot sin dar vuelta la cuenta: lo que le queda de su posición, pero nunca más de lo
		/// que la cuenta tiene en esa dirección (si el usuario cerró todo o parte a mano, 0 o lo que quede). accountSigned: + comprado,
		/// - vendido.</summary>
		public static int SafeExitQty(int dir, int botRemaining, int accountSigned)
		{
			if (botRemaining <= 0) return 0;
			long inDir = (long)accountSigned * dir;
			if (inDir <= 0) return 0;
			return (int)Math.Min(botRemaining, inDir);
		}

		/// <summary>
		/// 0.8.1 — ¿La orden de ENTRADA del bot sigue en el mercado cuando la estrategia se apaga (deshabilitarla, quitarla, recargar
		/// NinjaScript, cerrar NinjaTrader)? Entonces el bot la cancela: apagado, nadie pone el stop si se ejecuta. El 09/12, con la
		/// opción de NinjaTrader «cancelar órdenes de entrada al deshabilitar» apagada, la orden límite de H2 de la 50K-Warning quedó
		/// viva después de deshabilitar el bot y se ejecutó 25 minutos más tarde, sin stop. Solo si la estrategia llegó a tiempo
		/// real, la orden es real (no del recorrido histórico), le falta ejecutar algo y está enviada, viva, cambiando de precio o
		/// ejecutándose en parte (Pending / Live / PartFilled). Ejecutada, cancelada, rechazada o ya cancelándose (Other): nada.
		/// Las salidas (stop y objetivo) nunca pasan por acá: con la posición abierta tienen que quedar.
		/// </summary>
		public static bool EntryLeftAtStop(bool wentRealtime, bool backtestOrder, BotOrderState state, int quantity, int filled)
		{
			if (!wentRealtime || backtestOrder) return false;
			if (quantity - filled <= 0) return false;
			return state == BotOrderState.Pending || state == BotOrderState.Live || state == BotOrderState.PartFilled;
		}
	}

	/// <summary>Horarios del bot en minutos desde las 09:30 ET (los mismos de H2Rules y del backtest).</summary>
	public static class BotSchedule
	{
		public const int EntryLastEnd = 360;   // 15:30 ET: la orden límite deja de valer
		public const int ExitEnd = 385;        // 15:55 ET: salida por tiempo
		public const int FlatEnd = 430;        // 16:40 ET: red de seguridad, 5 minutos antes del flat de Lucid (16:45)
	}

	/// <summary>
	/// La sesión de noche (bot 0.9.0; E2S-ASIA-v1, fichas del 11/12/2026): la franja de 21:00 a 03:00 hora argentina (UTC-3 todo el año:
	/// la sesión de Tokio completa), de domingo a jueves. La regla es la de E2S-v1 con los niveles de la RTH que acaba de terminar
	/// (BotE2Day con EntryLastSecond): entradas hasta las 02:30, salida por tiempo 02:55 y red de seguridad 03:05. Solo calcula horas:
	/// no contiene lógica de órdenes. El segundo y el minuto se cuentan desde las 21:00.
	/// </summary>
	public static class BotNight
	{
		public const string Setup = "E2S-ASIA-v1";
		public const int UtcOffsetHours = -3;          // hora argentina = UTC - 3, sin horario de verano
		public const int StartHour = 21;               // 21:00 hora argentina
		public const int WindowMinutes = 360;          // hasta las 02:59 inclusive
		public const int EntryLastSecond = 330 * 60;   // 02:30: después ya no hay evento
		public const int ExitEnd = 355;                // 02:55: salida por tiempo
		public const int FlatEnd = 365;                // 03:05: red de seguridad
		public const int LateStartSeconds = 300;       // la franja tiene que verse desde antes de las 21:05 (si no, la noche no cuenta)

		/// <summary>True si la noche (fecha argentina en que empieza la franja) opera: domingo a jueves.</summary>
		public static bool IsNight(DateTime night)
		{
			return night.DayOfWeek != DayOfWeek.Friday && night.DayOfWeek != DayOfWeek.Saturday;
		}

		/// <summary>La noche y el segundo desde las 21:00 de una hora UTC. true solo dentro de la franja de una noche que opera.</summary>
		public static bool Slot(DateTime utc, out DateTime night, out int second)
		{
			DateTime ar = utc.AddHours(UtcOffsetHours);
			DateTime start = ar.Hour >= StartHour ? ar.Date.AddHours(StartHour) : ar.Date.AddDays(-1).AddHours(StartHour);
			double s = (ar - start).TotalSeconds;
			night = start.Date;
			second = (int)Math.Floor(s);
			return s >= 0 && s < WindowMinutes * 60 && IsNight(night);
		}

		/// <summary>La hora UTC en que empieza la franja de esa noche (las 21:00 hora argentina).</summary>
		public static DateTime StartUtc(DateTime night)
		{
			return night.Date.AddHours(StartHour - UtcOffsetHours);
		}

		/// <summary>Minutos desde las 21:00 de esa noche (puede pasar de 360: lo usan la salida por tiempo y la red de seguridad).</summary>
		public static int Minute(DateTime night, DateTime utc)
		{
			return (int)Math.Floor((utc - StartUtc(night)).TotalMinutes);
		}

		/// <summary>El día cuya RTH da los niveles: el día hábil más reciente igual o anterior a la noche (domingo -> viernes).</summary>
		public static DateTime RefDate(DateTime night)
		{
			DateTime d = night.Date;
			while (d.DayOfWeek == DayOfWeek.Saturday || d.DayOfWeek == DayOfWeek.Sunday) d = d.AddDays(-1);
			return d;
		}

		/// <summary>La fecha operativa a la que pertenece la noche (el día de la cuenta): el día siguiente.</summary>
		public static DateTime TradeDate(DateTime night)
		{
			return night.Date.AddDays(1);
		}
	}

	/// <summary>
	/// Bot 0.9.1 — E2S el primer día de cada contrato (pedido del usuario del 14/12/2026: ese día, el primero del MNQ 03-27, el bot
	/// no operó una ruptura del máximo de ayer). Hasta la 0.9.0 la referencia de E2S tenía que ser un día completo DESDE el rollover,
	/// así que el primer día del contrato nunca era evaluable (igual que en los estudios, que lo salteaban). Desde la 0.9.1 ese día
	/// (y su noche anterior) usa la RTH del día hábil anterior de ESTE mismo contrato, que la gráfica tiene cargada aunque todavía no
	/// fuera el principal. Ficha E2S-ROLL-v1 (evidencia/e2s_rollover_ficha.md): 14 días del rollover con datos, 7 señales, SIN ALARMA.
	/// Los días anteriores al rollover siguen sin ser evaluables y H2 no cambia (el perfil de volumen de ese día no representa al mercado).
	/// </summary>
	public static class BotRollover
	{
		/// <summary>El motivo con el que el bot anota una RTH anterior al rollover (h2_cruce.py reconoce el texto: no cambiarlo).</summary>
		public const string BeforeRollover = "antes del rollover";

		/// <summary>True si E2S (de día o de noche) puede usar esa RTH de referencia. tradeDate = el día de la cuenta que se opera;
		/// contractFrom = el primer día del contrato de la gráfica (MinValue si no se conoce); refNote = por qué la RTH de referencia
		/// no está completa (null si lo está). El día que se opera tiene que ser de este contrato; su referencia puede ser de antes
		/// del rollover, pero no puede faltarle nada más (inicio tardío, fin temprano, feriado, en curso).</summary>
		public static bool E2RefOk(DateTime tradeDate, DateTime contractFrom, string refNote)
		{
			if (contractFrom != DateTime.MinValue && tradeDate.Date < contractFrom.Date) return false;
			return refNote == null || refNote == BeforeRollover;
		}
	}

	/// <summary>
	/// El candado de cuentas. Las de simulación de NinjaTrader (Allowed, comparación exacta) son las únicas del modo OrdenesSoloSim.
	/// Una cuenta real solo opera en modo OrdenesCuentaReal y con TRES datos que el usuario carga a mano en esa instancia del bot:
	/// la autorización (los últimos 4 caracteres del nombre de ESA cuenta: una configuración copiada a otra cuenta no sirve), un alias
	/// (con el que aparece en el panel y en el registro: el identificador nunca se muestra ni se escribe) y el límite de pérdida de la
	/// cuenta (MLL). Nada de esto se decide en el código: sin esos datos, Lock devuelve el motivo y el bot no envía nada.
	/// </summary>
	public static class BotAccounts
	{
		public static readonly string[] Allowed = { "Sim101", "Playback101" };
		public static readonly string[] ReservedAliases = { "OBSERVAR", "BLOQUEADA", "Sim101", "Playback101" };
		public const int KeyLength = 4;              // la autorización: los últimos 4 caracteres del nombre de la cuenta
		public const int MinRealName = 6;            // un nombre más corto no se puede autorizar (la autorización sería casi todo el nombre)
		public const int AliasMin = 2, AliasMax = 16;
		public const double RoomFactor = 1.2;        // para abrir: margen al límite de pérdida >= riesgo del plan + 20 % (deslizamiento y comisión)
		public const double MaxRoomFactor = 3.0;     // un margen mayor que 3 veces el MLL de la cuenta = límite mal cargado
		public const double Min50KBalance = 40000.0; // un plan de 50K no opera con un saldo menor (sería una 25K con el doble de riesgo)
		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");

		/// <summary>Solo letras, números y guiones (sin '_': separa las partes del nombre del archivo del registro).</summary>
		public static string CleanAlias(string alias)
		{
			if (alias == null) return "";
			char[] buf = new char[alias.Length];
			int n = 0;
			foreach (char c in alias)
				if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-') buf[n++] = c;
			return new string(buf, 0, n);
		}

		/// <summary>Alias válido para una cuenta real: 2 a 16 letras, números o guiones; no puede ser un nombre reservado ni un
		/// trozo de más de 4 caracteres del identificador de la cuenta (el alias existe para no mostrarlo).</summary>
		public static bool AliasOk(string alias, string accountName)
		{
			if (alias == null) return false;
			string a = alias.Trim();
			if (a.Length < AliasMin || a.Length > AliasMax || CleanAlias(a) != a) return false;
			foreach (string r in ReservedAliases)
				if (string.Equals(r, a, StringComparison.OrdinalIgnoreCase)) return false;
			if (accountName != null && a.Length > KeyLength && accountName.IndexOf(a, StringComparison.OrdinalIgnoreCase) >= 0) return false;
			return true;
		}

		/// <summary>True si key (sin espacios alrededor) son exactamente los últimos 4 caracteres del nombre de la cuenta.</summary>
		public static bool IsAuthorized(string accountName, string key)
		{
			if (accountName == null || key == null) return false;
			string k = key.Trim();
			if (accountName.Length < MinRealName || k.Length != KeyLength) return false;
			foreach (char c in k)
				if (char.IsWhiteSpace(c)) return false;
			return accountName.EndsWith(k, StringComparison.Ordinal);
		}

		/// <summary>
		/// El candado fijo: null si el bot puede enviar órdenes con ese modo en esa cuenta; si no, el motivo. Observar (o un modo
		/// desconocido) nunca envía. OrdenesSoloSim: solo Sim101 / Playback101. OrdenesCuentaReal: límite de pérdida cargado y, si la
		/// cuenta no es de simulación, alias y autorización de ESA cuenta. En Sim101 / Playback101 el modo OrdenesCuentaReal es un
		/// ensayo: las mismas protecciones de saldo, sin autorización.
		/// </summary>
		public static string Lock(BotMode mode, string accountName, string key, string alias, double floor)
		{
			if (mode == BotMode.OrdenesSoloSim)
				return IsAllowed(accountName) ? null : "cuenta " + Mask(accountName) + " no permitida en OrdenesSoloSim (solo Sim101 / Playback101)";
			if (mode != BotMode.OrdenesCuentaReal)
				return "modo sin órdenes";
			if (string.IsNullOrEmpty(accountName))
				return "sin cuenta";
			if (!(floor > 0))
				return "falta el límite de pérdida de la cuenta (MLL)";
			if (IsAllowed(accountName))
				return null;
			if (!AliasOk(alias, accountName))
				return "falta el alias de la cuenta (2 a 16 letras, números o guiones; no el identificador)";
			if (key == null || key.Trim().Length == 0)
				return "cuenta " + Mask(accountName) + " sin autorizar (escribí sus últimos 4 caracteres en «Autorizo esta cuenta»)";
			if (!IsAuthorized(accountName, key))
				return "la autorización no coincide con la cuenta " + Mask(accountName);
			return null;
		}

		/// <summary>Margen al límite de pérdida que hace falta para abrir una operación del plan: su riesgo + 20 %.</summary>
		public static double RoomNeeded(BotPlan plan) { return BotPlans.RiskUsd(plan) * RoomFactor; }

		/// <summary>
		/// Modo OrdenesCuentaReal, antes de ABRIR una operación (no afecta a las salidas): null si el saldo lo permite; si no, el motivo.
		/// El bot no abre una operación cuyo stop pueda llegar al límite de pérdida de la cuenta: el margen (saldo - límite) tiene que
		/// cubrir el riesgo del plan + 20 %. Además frena dos errores de carga: un plan de 50K en una cuenta más chica y un límite
		/// que no es de esa cuenta (margen mayor que 3 veces su MLL).
		/// </summary>
		public static string EntryLock(BotPlan plan, double balance, double floor, double switchRoom)
		{
			// Plan mixto: las mismas protecciones con los montos que corresponden al margen de hoy (BotPlans.Effective).
			return EntryLock(BotPlans.Effective(plan, balance - floor, switchRoom), balance, floor);
		}

		public static string EntryLock(BotPlan plan, double balance, double floor)
		{
			if (BotPlans.IsMixed(plan))
				return EntryLock(plan, balance, floor, BotPlans.SwitchRoomDefault);
			if (double.IsNaN(balance) || double.IsInfinity(balance) || balance <= 0)
				return "no se pudo leer el saldo de la cuenta";
			if (!(floor > 0))
				return "falta el límite de pérdida de la cuenta (MLL)";
			double room = balance - floor;
			if (room <= 0)
				return "el saldo ya está en el límite de pérdida de la cuenta";
			if (!BotPlans.Is25K(plan) && balance < Min50KBalance)
				return "el plan " + BotPlans.Label(plan) + " es de una 50K y el saldo es de una cuenta más chica (para una 25K: 125/175)";
			if (room > MaxRoomFactor * BotLucidSim.ForPlan(plan).MllUsd)
				return "el límite de pérdida cargado no parece de esta cuenta (margen " + room.ToString("#,##0", Ar) + "): revisalo";
			if (room < RoomNeeded(plan))
				return "margen al límite de pérdida insuficiente: quedan " + room.ToString("#,##0", Ar) + " y hacen falta "
					+ RoomNeeded(plan).ToString("#,##0", Ar);
			return null;
		}

		public static bool IsAllowed(string accountName)
		{
			if (accountName == null) return false;
			foreach (string a in Allowed)
				if (string.Equals(a, accountName, StringComparison.Ordinal)) return true;
			return false;
		}

		/// <summary>Para mostrar o registrar una cuenta no permitida: 3 primeros y 2 últimos caracteres (como el guardián).</summary>
		public static string Mask(string accountName)
		{
			if (string.IsNullOrEmpty(accountName)) return "(sin cuenta)";
			if (IsAllowed(accountName)) return accountName;
			if (accountName.Length <= 5) return new string('*', accountName.Length);
			return accountName.Substring(0, 3) + "***" + accountName.Substring(accountName.Length - 2);
		}
	}

	/// <summary>
	/// Bot 0.12.0 / MNQCopiador 0.1.0 (21/12/2026): la llave de entrada de una cuenta. Dos piezas que abren operaciones en la MISMA cuenta
	/// (el bot y el copiador) miran que la cuenta esté sin posición antes de abrir; si las dos deciden en el mismo instante (por ejemplo una
	/// ruptura E2S a las 09:30:01 y una operación manual copiada en el mismo segundo), las dos la ven sin posición y abren las dos. Antes de
	/// enviar una entrada, cada una pide la llave: si otra pieza la pidió hace menos de HoldSeconds, no abre. Pasado ese tiempo, la
	/// posición de la cuenta ya muestra la operación de la otra y el control de «sin posición» la frena. Vale entre estrategias de la misma
	/// NinjaTrader (las dos se compilan juntas). who: un nombre por instancia (la misma pieza puede volver a pedirla).
	/// </summary>
	public static class BotGate
	{
		public const double HoldSeconds = 10;
		private static readonly Dictionary<string, KeyValuePair<string, DateTime>> claims =
			new Dictionary<string, KeyValuePair<string, DateTime>>(StringComparer.Ordinal);

		/// <summary>True si who puede abrir ahora en la cuenta (y queda anotado); false si otra pieza la pidió hace menos de HoldSeconds
		/// (holder = quién). Sin cuenta: true (no hay a quién frenar).</summary>
		public static bool TryClaim(string account, string who, DateTime utc, out string holder)
		{
			holder = null;
			if (string.IsNullOrEmpty(account)) return true;
			lock (claims)
			{
				KeyValuePair<string, DateTime> c;
				if (claims.TryGetValue(account, out c) && c.Key != who && Math.Abs((utc - c.Value).TotalSeconds) < HoldSeconds)
				{
					holder = c.Key;
					return false;
				}
				claims[account] = new KeyValuePair<string, DateTime>(who, utc);
				return true;
			}
		}

		/// <summary>Solo para las pruebas: olvida todas las llaves.</summary>
		public static void ResetForTests()
		{
			lock (claims) claims.Clear();
		}
	}
}
