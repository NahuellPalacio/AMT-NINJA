// MNQ AMT / Copia — núcleo del copiador de operaciones (estrategia MNQCopiador, carpeta bot\). Sin NinjaTrader: lo que se ve de la
// cuenta principal y de la cuenta copia entra como números (la estrategia lo lee de NinjaTrader) y el núcleo dice qué hacer. Precios en
// ticks; posiciones firmadas (+ comprado, - vendido, 0 sin posición).
//
// Pedido del usuario del 21/12/2026: «tomar un trade y que este se replique en otra cuenta, respetando el riesgo-beneficio de esa
// cuenta», solo entre las cuentas de EVALUACIÓN (la fondeada queda afuera y se opera a mano). Decisiones del usuario del mismo día:
//   - una cuenta principal fija (la que se opera a mano); cada cuenta copia tiene su propia instancia del copiador;
//   - las copias siguen el cierre a mano de la principal y los movimientos de su stop y de su objetivo;
//   - tamaño: los MISMOS PRECIOS de stop y objetivo que la principal, con los contratos que entran en el riesgo de la cuenta copia,
//     redondeando hacia abajo (50K x2 -> 25K x1 y 50K x10 -> 25K x5 dan exacto 125/175; 50K x5 -> 25K x2, 100/140).
// Reglas propias del copiador (no las pidió el usuario; son protecciones, a revisar con el uso):
//   - solo se copia una operación que la principal ABRE desde cero mientras el copiador está encendido, y recién cuando tiene stop
//     (toda copia lleva stop) y su posición quedó quieta 0,3 s (una entrada de varios contratos puede ejecutarse en partes); si a los
//     3 s no tiene stop, no se copia. Varios stops (u objetivos) en el MISMO precio cuentan como uno (la ATM pone uno por ejecución);
//   - no se copian las operaciones del bot (MNQBotH2) ni las de otro copiador, ni una que ya estaba abierta al encenderlo;
//   - la cuenta copia tiene que estar sin posición; nunca más contratos que la proporción con la principal ni que el riesgo de la cuenta;
//   - si la principal queda sin stop, la copia conserva el suyo; si la principal saca el objetivo, la copia conserva el suyo (el stop
//     y el objetivo de la copia van juntos: cancelar uno solo podría cancelar también el stop);
//   - un cierre PARCIAL de la principal no se copia (solo el cierre total), ni un agregado de contratos;
//   - el cierre espejo espera 2 s (el stop o el objetivo de la copia, en el mismo precio, suelen ejecutarse solos en ese lapso).
using System;
using System.Collections.Generic;
using System.Globalization;

namespace MnqAmt.Copy
{
	/// <summary>Idle: esperando que la principal abra. WaitingStop: la principal abrió y todavía no tiene stop. Entering: se envió la
	/// entrada de la copia. Open: copia abierta, sigue a la principal. Closing: la principal cerró y se está cerrando la copia.
	/// Skipped: la operación actual de la principal no se copia (o la copia ya terminó); espera a que la principal quede sin posición.</summary>
	public enum CopyState { Idle = 0, WaitingStop = 1, Entering = 2, Open = 3, Closing = 4, Skipped = 5 }

	/// <summary>Tamaño de la cuenta copia (evaluación Lucid): máximo de micros y MLL para frenar errores de carga. Los valores se agregan al
	/// final: los espacios de trabajo guardan el número.</summary>
	public enum CopyAccountSize { Cuenta25K = 0, Cuenta50K = 1 }

	/// <summary>Lo que se ve de la cuenta principal en el instrumento de la gráfica, en un mismo momento.</summary>
	public sealed class CopyLeaderView
	{
		public bool Known;            // se pudo leer (encontrada y conectada)
		public string Problem = "";   // si no se pudo, por qué
		public int Qty;               // + comprado, - vendido, 0 sin posición
		public long AvgTicks;         // precio promedio de la posición
		// Stops y objetivos se cuentan por PRECIO distinto: una ATM con «por ejecución» pone un stop y un objetivo por cada ejecución de
		// la entrada (una orden de 5 puede llenarse en 2 partes), todos en el mismo precio: eso es UN stop para el copiador.
		public int Stops;             // precios distintos de las órdenes stop vivas del lado de la salida
		public long StopTicks;        // ese precio (si hay uno solo)
		public int Targets;           // precios distintos de las órdenes límite vivas del lado de la salida
		public long TargetTicks;      // ese precio (si hay uno solo)
		public bool Foreign;          // hay órdenes vivas del bot o de otro copiador: no es una operación manual
	}

	public sealed class CopyConfig
	{
		public double RiskUsd = 125;          // riesgo por operación de la cuenta copia
		public double LeaderRiskUsd = 250;    // riesgo por operación de la principal (para la proporción)
		public int MaxQty = 20;               // máximo de contratos de la cuenta copia
		public double TickSize = 0.25, TickValue = 0.5;   // MNQ
		public double RoomFactor = 1.2;       // margen al límite de pérdida >= riesgo de la copia + 20 % (como el bot)
		public double WaitStopSeconds = 3;    // espera del stop de la principal
		public double SettleSeconds = 0.3;    // la posición de la principal tiene que quedar quieta este tiempo antes de copiar (ejecuciones en partes)
		public double GraceSeconds = 2;       // antes de cerrar en espejo / de dar por cerrada la copia
		public double CloseAlertSeconds = 10; // la copia sigue abierta después de pedir el cierre: aviso
	}

	/// <summary>Cuántos contratos lleva la copia y por qué ese número.</summary>
	public sealed class CopySizing
	{
		public int Qty;
		public double RiskUsd, RewardUsd;
		public string Limit = "";   // qué puso el tope
		public string Why = "";     // con 0 contratos: por qué no se copia
	}

	/// <summary>Un aviso del núcleo para el panel, el registro y (Warn) la alerta de NinjaTrader.</summary>
	public sealed class CopyNote
	{
		public bool Warn;
		public string Text;
	}

	public static class CopyRules
	{
		public const double Min50KBalance = 40000.0;   // como el bot: una «50K» con menos saldo es un error de carga
		public const double MaxRoomFactor = 3.0;       // margen mayor que 3 veces el MLL = límite mal cargado
		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");

		public static int MaxMicros(CopyAccountSize s) { return s == CopyAccountSize.Cuenta50K ? 40 : 20; }
		public static double MllUsd(CopyAccountSize s) { return s == CopyAccountSize.Cuenta50K ? 2000 : 1000; }
		public static string Label(CopyAccountSize s) { return s == CopyAccountSize.Cuenta50K ? "50K" : "25K"; }

		/// <summary>
		/// Contratos de la copia con el stop de la principal a distTicks de su entrada: los que entran en el riesgo de la cuenta copia
		/// (hacia abajo), nunca más que la proporción con la principal (contratos de la principal x riesgo de la copia / riesgo de la
		/// principal, hacia abajo), ni que el máximo de la cuenta, ni que lo que permite el margen al límite de pérdida (roomUsd; NaN =
		/// no se controla) con su 20 %. rewardTicks: distancia al objetivo (0 = sin objetivo), solo para informar.
		/// </summary>
		public static CopySizing Size(int leaderQty, long distTicks, long rewardTicks, CopyConfig c, double roomUsd)
		{
			CopySizing s = new CopySizing();
			if (distTicks < 1 || leaderQty < 1)
			{
				s.Why = distTicks < 1 ? "el stop de la principal está pegado a su entrada" : "la principal no tiene contratos";
				return s;
			}
			double per = distTicks * c.TickValue;    // USD que arriesga 1 contrato hasta el stop
			int byRisk = c.RiskUsd > 0 ? (int)Math.Floor(c.RiskUsd / per + 1e-9) : 0;
			int byRatio = c.LeaderRiskUsd > 0 ? (int)Math.Floor(leaderQty * c.RiskUsd / c.LeaderRiskUsd + 1e-9) : byRisk;
			int q = Math.Min(byRisk, byRatio);
			s.Limit = byRisk <= byRatio ? "tope: riesgo de la cuenta" : "tope: proporción con la principal";
			if (c.MaxQty > 0 && q > c.MaxQty) { q = c.MaxQty; s.Limit = "tope: máximo de contratos de la cuenta"; }
			int byRoom = int.MaxValue;
			if (!double.IsNaN(roomUsd))
			{
				byRoom = roomUsd <= 0 ? 0 : (int)Math.Floor(roomUsd / c.RoomFactor / per + 1e-9);
				if (byRoom < q) { q = byRoom; s.Limit = "tope: margen al límite de pérdida"; }
			}
			if (q < 0) q = 0;
			s.Qty = q;
			s.RiskUsd = q * per;
			s.RewardUsd = q * rewardTicks * c.TickValue;
			if (q == 0)
			{
				if (byRisk == 0)
					s.Why = "con el stop de la principal a " + Pts(distTicks, c) + " pts, 1 contrato arriesga " + Usd(per) + " y el riesgo de esta cuenta es " + Usd(c.RiskUsd);
				else if (byRatio == 0)
					s.Why = "la principal opera x" + leaderQty + ": en proporción " + Usd(c.RiskUsd) + " / " + Usd(c.LeaderRiskUsd) + " no llega a 1 contrato";
				else if (byRoom == 0)
					s.Why = "margen al límite de pérdida insuficiente: quedan " + Usd(roomUsd) + " y 1 contrato necesita " + Usd(per * c.RoomFactor);
				else
					s.Why = "el máximo de contratos de la cuenta es 0";
			}
			return s;
		}

		/// <summary>Modo de cuenta real, antes de ABRIR una copia: null si el saldo y el límite cargado tienen sentido; si no, el motivo.
		/// El tamaño por margen lo pone Size; acá se frenan los errores de carga (como BotAccounts.EntryLock del bot).</summary>
		public static string AccountCheck(CopyAccountSize size, double balance, double floor)
		{
			if (double.IsNaN(balance) || double.IsInfinity(balance) || balance <= 0)
				return "no se pudo leer el saldo de la cuenta";
			if (!(floor > 0))
				return "falta el límite de pérdida de la cuenta (MLL)";
			double room = balance - floor;
			if (room <= 0)
				return "el saldo ya está en el límite de pérdida de la cuenta";
			if (size == CopyAccountSize.Cuenta50K && balance < Min50KBalance)
				return "la cuenta copia está marcada como 50K y el saldo es de una cuenta más chica";
			if (room > MaxRoomFactor * MllUsd(size))
				return "el límite de pérdida cargado no parece de esta cuenta (margen " + room.ToString("#,##0", Ar) + "): revisalo";
			return null;
		}

		/// <summary>True si la orden de la principal es del bot (MNQBotH2: «Stop bot», «Objetivo bot», entradas H2_/E2_/E2N_ + C|V +
		/// fecha) o de otro copiador («Copia ...»): esa operación no es manual y no se copia.</summary>
		public static bool IsForeignName(string name)
		{
			if (string.IsNullOrEmpty(name)) return false;
			if (name == "Stop bot" || name == "Objetivo bot") return true;
			if (name.StartsWith("Copia ", StringComparison.Ordinal)) return true;
			string rest = null;
			if (name.StartsWith("E2N_", StringComparison.Ordinal)) rest = name.Substring(4);
			else if (name.StartsWith("E2_", StringComparison.Ordinal) || name.StartsWith("H2_", StringComparison.Ordinal)) rest = name.Substring(3);
			if (rest == null || rest.Length != 10 || (rest[0] != 'C' && rest[0] != 'V') || rest[1] != '_') return false;
			for (int i = 2; i < 10; i++)
				if (rest[i] < '0' || rest[i] > '9') return false;
			return true;
		}

		/// <summary>El precio ya llegó al stop (compra: precio <= stop; venta: precio >= stop). px = 0: no se sabe (false).</summary>
		public static bool PastStop(int dir, long px, long stop)
		{
			return px > 0 && stop > 0 && (dir > 0 ? px <= stop : px >= stop);
		}

		/// <summary>El precio ya llegó al objetivo (compra: precio >= objetivo; venta: precio <= objetivo). px = 0: no se sabe.</summary>
		public static bool PastTarget(int dir, long px, long target)
		{
			return px > 0 && target > 0 && (dir > 0 ? px >= target : px <= target);
		}

		public static string Side(int dir) { return dir > 0 ? "COMPRA" : "VENTA"; }
		public static string Price(long ticks, CopyConfig c) { return (ticks * c.TickSize).ToString("#,##0.00", Ar); }
		public static string Pts(long ticks, CopyConfig c) { return (ticks * c.TickSize).ToString("0.##", Ar); }
		public static string Usd(double v) { return "USD " + v.ToString("#,##0", Ar); }
	}

	/// <summary>
	/// El copiador de UNA cuenta copia: con lo que se ve de la principal y de la copia en cada tick o evento (Step) decide si hay que abrir
	/// la copia (y con cuántos contratos), qué stop y qué objetivo tiene que tener (Stop / Target, que la estrategia mantiene con sus
	/// órdenes) y cuándo hay que cerrarla (WantFlat). La estrategia avisa cómo terminó la entrada (EntryResult). Los avisos salen por
	/// TakeNotes. Ver las reglas al principio del archivo.
	/// </summary>
	public sealed class CopyEngine
	{
		private readonly List<CopyNote> notes = new List<CopyNote>();
		private bool seen, unknownWarned, noStopWarned, multiStopWarned, noTargetWarned, closeWarned, addWarned, partWarned;
		private int lastLq;
		private DateTime since, lqChanged, leaderGone = DateTime.MinValue, copyGone = DateTime.MinValue;
		// 0.1.1: desde cuándo dura cada situación de aviso (MinValue = no está pasando). Se avisa recién a los GraceSeconds: cuando salta el
		// stop de la principal, sus órdenes desaparecen un instante antes que su posición (21/12, ensayo: dos avisos falsos con sonido).
		private DateTime noStopSince = DateTime.MinValue, noTargetSince = DateTime.MinValue, multiSince = DateTime.MinValue,
			partSince = DateTime.MinValue, addSince = DateTime.MinValue;

		public CopyState State { get; private set; }
		public int Dir { get; private set; }         // lado de la operación copiada
		public int LeaderQty { get; private set; }   // contratos de la principal al copiar
		public long LeaderAvg { get; private set; }  // precio promedio de la principal al copiar
		public int Qty { get; private set; }         // contratos de la copia (pedidos; con la entrada terminada, los ejecutados)
		public long Stop { get; private set; }       // stop que tiene que tener la copia (0 = ninguno)
		public long Target { get; private set; }     // objetivo que tiene que tener la copia (0 = ninguno)
		public bool WantFlat { get; private set; }   // hay que cerrar la copia (la principal cerró)
		public int Copies { get; private set; }      // copias enviadas desde que se encendió
		public string LastText { get; private set; } // el último aviso, para el panel

		public CopyEngine() { State = CopyState.Idle; LastText = ""; }

		public List<CopyNote> TakeNotes()
		{
			List<CopyNote> r = new List<CopyNote>(notes);
			notes.Clear();
			return r;
		}

		private void Info(string t) { notes.Add(new CopyNote { Warn = false, Text = t }); LastText = t; }
		private void Warn(string t) { notes.Add(new CopyNote { Warn = true, Text = t }); LastText = t; }

		private void Skip(string why)
		{
			State = CopyState.Skipped;
			WantFlat = false;
			Info(why);
		}

		/// <summary>Termina la copia actual: con la principal sin posición vuelve a esperar; si no, espera a que la principal cierre.</summary>
		private void EndCopy(bool leaderFlat, string text)
		{
			State = leaderFlat ? CopyState.Idle : CopyState.Skipped;
			WantFlat = false;
			Stop = 0;
			Target = 0;
			Info(text);
		}

		/// <summary>
		/// Un paso. utc: hora del paso. l: la principal. copyQty: posición de la cuenta copia en el instrumento. lastPx: último precio
		/// (ticks; 0 = no se sabe). roomUsd: margen de la cuenta copia al límite de pérdida (NaN = no se controla). Devuelve true si hay
		/// que ENVIAR la entrada de la copia ahora (enter: lado en Dir, contratos en enter.Qty, stop y objetivo en Stop / Target).
		/// </summary>
		public bool Step(DateTime utc, CopyLeaderView l, int copyQty, long lastPx, double roomUsd, CopyConfig c, out CopySizing enter)
		{
			enter = null;
			if (l == null || !l.Known)
			{
				string p = l == null || l.Problem.Length == 0 ? "sin datos" : l.Problem;
				if (State == CopyState.WaitingStop)
					Skip("no se puede leer la cuenta principal (" + p + "): no se copia");
				else if (!unknownWarned && (State == CopyState.Open || State == CopyState.Entering || State == CopyState.Closing))
				{
					unknownWarned = true;
					Warn("no se puede leer la cuenta principal (" + p + "): la copia sigue con su stop y su objetivo");
				}
				return false;
			}
			unknownWarned = false;
			int lq = l.Qty, ld = Math.Sign(lq);
			if (!seen)
			{
				seen = true;
				lastLq = lq;
				lqChanged = utc;
				if (lq != 0)
					Skip("la principal ya estaba en posición al encender el copiador: esa operación no se copia");
				return false;
			}
			bool opened = lastLq == 0 && lq != 0;
			if (lq != lastLq) lqChanged = utc;
			lastLq = lq;
			switch (State)
			{
				case CopyState.Idle:
					if (!opened)
						break;
					if (l.Foreign) { Skip("operación del bot o de otro copiador en la principal: no se copia"); break; }
					if (copyQty != 0) { Skip("la cuenta copia ya tiene una posición en el instrumento: no se copia"); break; }
					State = CopyState.WaitingStop;
					Dir = ld;
					LeaderQty = Math.Abs(lq);
					LeaderAvg = l.AvgTicks;
					since = utc;
					noStopWarned = multiStopWarned = noTargetWarned = closeWarned = addWarned = partWarned = false;
					leaderGone = copyGone = DateTime.MinValue;
					noStopSince = noTargetSince = multiSince = partSince = addSince = DateTime.MinValue;
					Info("la principal abrió " + CopyRules.Side(Dir) + " x" + LeaderQty + "; esperando su stop");
					goto case CopyState.WaitingStop;
				case CopyState.WaitingStop:
					WaitStop(utc, l, lq, ld, copyQty, lastPx, roomUsd, c, out enter);
					break;
				case CopyState.Entering:
					if (lq != 0 && ld == Dir)
						Mirror(utc, l, lq, c);
					break;
				case CopyState.Open:
					if (copyQty * Dir <= 0)
					{
						// La copia ya no tiene la posición: salió por su stop u objetivo, o se cerró a mano. No se vuelve a abrir.
						if (copyGone == DateTime.MinValue) copyGone = utc;
						else if ((utc - copyGone).TotalSeconds >= c.GraceSeconds)
							EndCopy(lq == 0, "la copia quedó sin posición (salió por su stop u objetivo, o la cerraste a mano)" + (lq != 0 ? "; no se vuelve a abrir" : ""));
						break;
					}
					copyGone = DateTime.MinValue;
					if (lq == 0 || ld != Dir)
					{
						if (leaderGone == DateTime.MinValue) leaderGone = utc;
						else if ((utc - leaderGone).TotalSeconds >= c.GraceSeconds)
						{
							State = CopyState.Closing;
							WantFlat = true;
							since = utc;
							closeWarned = false;
							Info(lq == 0 ? "la principal cerró: se cierra la copia" : "la principal dio vuelta la posición: se cierra la copia (lo nuevo no se copia)");
						}
						break;
					}
					leaderGone = DateTime.MinValue;
					Mirror(utc, l, lq, c);
					break;
				case CopyState.Closing:
					if (copyQty * Dir <= 0) { EndCopy(lq == 0, "copia cerrada"); break; }
					if (!closeWarned && (utc - since).TotalSeconds >= c.CloseAlertSeconds)
					{
						closeWarned = true;
						Warn("la copia sigue abierta " + c.CloseAlertSeconds.ToString("0", CultureInfo.InvariantCulture) + " s después de pedir el cierre: revisala y cerrala a mano si hace falta");
					}
					break;
				case CopyState.Skipped:
					if (lq == 0) State = CopyState.Idle;
					break;
			}
			return enter != null;
		}

		private void WaitStop(DateTime utc, CopyLeaderView l, int lq, int ld, int copyQty, long lastPx, double roomUsd, CopyConfig c, out CopySizing enter)
		{
			enter = null;
			if (lq == 0) { State = CopyState.Idle; Info("la principal cerró antes de tener stop: no se copió"); return; }
			if (ld != Dir) { Skip("la principal dio vuelta la posición: no se copia"); return; }
			if (l.Foreign) { Skip("operación del bot o de otro copiador en la principal: no se copia"); return; }
			if (copyQty != 0) { Skip("la cuenta copia ya tiene una posición en el instrumento: no se copia"); return; }
			LeaderQty = Math.Abs(lq);   // con ejecuciones parciales de la principal, lo que tiene ahora
			LeaderAvg = l.AvgTicks;
			bool settled = (utc - lqChanged).TotalSeconds >= c.SettleSeconds;
			if (l.Stops > 1 && settled) { Skip("la principal tiene stops en precios distintos: no se copia (solo plantillas de un tramo)"); return; }
			if (l.Stops == 1 && settled)
			{
				long dist = Dir > 0 ? l.AvgTicks - l.StopTicks : l.StopTicks - l.AvgTicks;
				if (dist < 1) { Skip("el stop de la principal no está del lado de la pérdida: no se copia"); return; }
				if (CopyRules.PastStop(Dir, lastPx, l.StopTicks)) { Skip("el precio ya llegó al stop de la principal: no se copia"); return; }
				long tgt = l.Targets == 1 && (Dir > 0 ? l.TargetTicks > l.AvgTicks : l.TargetTicks < l.AvgTicks) ? l.TargetTicks : 0;
				if (CopyRules.PastTarget(Dir, lastPx, tgt)) { Skip("el precio ya llegó al objetivo de la principal: no se copia"); return; }
				CopySizing s = CopyRules.Size(LeaderQty, dist, tgt == 0 ? 0 : Math.Abs(tgt - l.AvgTicks), c, roomUsd);
				if (s.Qty <= 0) { Skip("no se copia: " + s.Why); return; }
				Qty = s.Qty;
				Stop = l.StopTicks;
				Target = tgt;
				WantFlat = false;
				State = CopyState.Entering;
				since = utc;
				Copies++;
				enter = s;
				Info("copia " + CopyRules.Side(Dir) + " x" + Qty + " (principal x" + LeaderQty + "), stop " + CopyRules.Price(Stop, c)
					+ (Target != 0 ? ", objetivo " + CopyRules.Price(Target, c) : ", sin objetivo") + ": arriesga " + CopyRules.Usd(s.RiskUsd)
					+ (Target != 0 ? " / gana " + CopyRules.Usd(s.RewardUsd) : "") + " (" + s.Limit + ")");
				return;
			}
			if ((utc - since).TotalSeconds >= c.WaitStopSeconds)
				Skip("la principal no tiene stop a los " + c.WaitStopSeconds.ToString("0", CultureInfo.InvariantCulture) + " s: no se copia (toda copia lleva stop)");
		}

		/// <summary>Sigue el stop y el objetivo de la principal (los mismos precios). Sin stop en la principal: la copia conserva el suyo.
		/// Sin objetivo: la copia conserva el suyo. Más de uno: no los sigue. Cierres parciales y agregados: no se copian. Cada una de esas
		/// situaciones se avisa una vez y recién si dura GraceSeconds (0.1.1): en el instante en que salta el stop de la principal sus órdenes
		/// ya no están y su posición todavía sí, y eso no es «la principal quedó sin stop».</summary>
		private void Mirror(DateTime utc, CopyLeaderView l, int lq, CopyConfig c)
		{
			if (l.Stops == 1)
			{
				if (l.StopTicks != Stop)
				{
					long old = Stop;
					Stop = l.StopTicks;
					Info("stop de la principal " + (old > 0 ? CopyRules.Price(old, c) + " -> " : "") + CopyRules.Price(Stop, c) + ": la copia también");
				}
				noStopWarned = false;
			}
			if (Lasts(l.Stops == 0, utc, ref noStopSince, c) && !noStopWarned)
			{
				noStopWarned = true;
				Warn("la principal quedó sin stop: la copia conserva el suyo (" + CopyRules.Price(Stop, c) + ")");
			}
			if (Lasts(l.Stops > 1, utc, ref multiSince, c) && !multiStopWarned)
			{
				multiStopWarned = true;
				Warn("la principal tiene stops en precios distintos: la copia no los sigue");
			}

			if (l.Targets == 1)
			{
				if (l.TargetTicks != Target)
				{
					long old = Target;
					Target = l.TargetTicks;
					Info("objetivo de la principal " + (old > 0 ? CopyRules.Price(old, c) + " -> " : "") + CopyRules.Price(Target, c) + ": la copia también");
				}
				noTargetWarned = false;
			}
			if (Lasts(l.Targets == 0 && Target != 0, utc, ref noTargetSince, c) && !noTargetWarned)
			{
				noTargetWarned = true;
				Warn("la principal sacó el objetivo: la copia conserva el suyo (" + CopyRules.Price(Target, c) + ")");
			}

			int abs = Math.Abs(lq);
			if (Lasts(abs < LeaderQty, utc, ref partSince, c) && !partWarned)
			{
				partWarned = true;
				Warn("la principal cerró una parte (x" + abs + " de x" + LeaderQty + "): la copia no cierra parciales, solo el cierre total");
			}
			if (Lasts(abs > LeaderQty, utc, ref addSince, c) && !addWarned)
			{
				addWarned = true;
				Warn("la principal agregó contratos (x" + abs + "): los agregados no se copian");
			}
		}

		/// <summary>True si la situación viene pasando desde hace GraceSeconds o más. since guarda desde cuándo (MinValue = no pasa).</summary>
		private static bool Lasts(bool now, DateTime utc, ref DateTime since, CopyConfig c)
		{
			if (!now) { since = DateTime.MinValue; return false; }
			if (since == DateTime.MinValue) since = utc;
			return (utc - since).TotalSeconds >= c.GraceSeconds;
		}

		/// <summary>La estrategia tiene que cerrar la copia ya (por ejemplo, su stop fue rechazado): pasa a Closing con el motivo.</summary>
		public void ForceFlat(DateTime utc, string why)
		{
			if (State != CopyState.Open && State != CopyState.Entering)
				return;
			State = CopyState.Closing;
			WantFlat = true;
			since = utc;
			closeWarned = false;
			Warn(why);
		}

		/// <summary>La entrada de la copia terminó (ejecutada, cancelada o rechazada): filled = contratos ejecutados (0 = ninguno). Sin
		/// ejecución es un aviso fuerte, salvo warn = false (modo Observar: no se envió nada a propósito).</summary>
		public void EntryResult(int filled, string why)
		{
			EntryResult(filled, why, true);
		}

		public void EntryResult(int filled, string why, bool warn)
		{
			if (State != CopyState.Entering)
				return;
			if (filled > 0)
			{
				Qty = filled;
				State = CopyState.Open;
				leaderGone = copyGone = DateTime.MinValue;
				Info("copia abierta: " + CopyRules.Side(Dir) + " x" + filled);
			}
			else
			{
				State = lastLq == 0 ? CopyState.Idle : CopyState.Skipped;
				Stop = 0;
				Target = 0;
				string t = "la entrada de la copia no se ejecutó" + (string.IsNullOrEmpty(why) ? "" : ": " + why);
				if (warn) Warn(t); else Info(t);
			}
		}
	}
}
