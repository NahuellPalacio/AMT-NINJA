// MNQ AMT / H1 - lógica de la hipótesis H1 (rechazo del área de valor previa), versiones v1 y v2. Núcleo puro (sin NinjaTrader).
// Es la misma regla que tools/fase_b.py (simulate_day + params_for), pero procesada minuto a minuto como en vivo.
// "mnq.ps1 probar" la contrasta contra Python con cientos de días al azar. No contiene lógica de órdenes: solo marca señales.

using System;
using System.Collections.Generic;

namespace MnqAmt.H1
{
	/// <summary>Barra de 1 minuto de la RTH, en ticks. M = minutos desde las 09:30 ET (0 = 09:30-09:31).</summary>
	public struct H1Minute
	{
		public int M;
		public long O, H, L, C, Volume;
		public DateTime NyStart;
	}

	public enum H1SideState { Idle = 0, Probe = 1, Armed = 2, Dead = 3 }

	public sealed class H1SideInfo
	{
		public int Direction;             // -1 VENTA (sonda arriba del VAH), +1 COMPRA (sonda abajo del VAL)
		public H1SideState State;
		public long Extreme, RejExtreme;
		public int Count, WindowEnd, ProbeSlot = -1;
		public DateTime ProbeNy, RejNy;
		public int Probes, Rejections, Acceptances;
		public string Name { get { return Direction < 0 ? "VENTA" : "COMPRA"; } }
	}

	public sealed class H1Signal
	{
		public int Direction;
		public string Side;
		public int ProbeSlot, TriggerMinute;
		public DateTime ProbeNy, RejNy, TriggerNy;
		public long Extreme, Entry, Stop, Target, RiskTicks, RewardTicks;
	}

	public static class H1Rules
	{
		public const int AcceptBars = 6;
		public const int TriggerMinutes = 15;
		public const int SlippageTicks = 1;
		public const int EntryLastEnd = 360;    // minutos desde 09:30 -> 15:30 ET (fin del minuto gatillo)
		public const int ExitEnd = 385;         // 15:55 ET
		public const double MinRr = 1.0;
		public const int V1ProbeTicks = 4, V1StopTicks = 2;
		public const double V2ProbeU = 1.0, V2StopU = 0.25;

		/// <summary>U: rango mediano de 1 minuto en ticks; mediana par = promedio de los dos centrales. NaN si no hay minutos.</summary>
		public static double UnitTicks(IList<long> ranges)
		{
			if (ranges == null || ranges.Count == 0) return double.NaN;
			var r = new List<long>(ranges);
			r.Sort();
			int n = r.Count;
			return n % 2 == 1 ? r[n / 2] : (r[n / 2 - 1] + r[n / 2]) / 2.0;
		}

		/// <summary>Redondeo fijo piso(x + 0,5), mínimo 1 tick (igual que fase_b.scaled).</summary>
		public static int Scaled(double u, double mult)
		{
			return Math.Max(1, (int)Math.Floor(mult * u + 0.5));
		}

		/// <summary>Parámetros de v2 a partir de U del día anterior. false si U no se conoce.</summary>
		public static bool V2Params(double u, out int probeTicks, out int stopBufferTicks)
		{
			probeTicks = stopBufferTicks = 0;
			if (double.IsNaN(u)) return false;
			probeTicks = Scaled(u, V2ProbeU);
			stopBufferTicks = Scaled(u, V2StopU);
			return true;
		}
	}

	/// <summary>
	/// Un día de H1. Se le pasan los minutos RTH en orden (puede faltar alguno). Cierra cada barra de 5 min (alineadas a 09:30)
	/// al recibir su último minuto o el primero de la siguiente, como fase_b.simulate_day. Máximo una señal por día.
	/// </summary>
	public sealed class H1Day
	{
		private readonly long vah, val, poc;
		private readonly int probeTicks, stopBufferTicks;
		private readonly H1SideInfo sell = new H1SideInfo { Direction = -1 };
		private readonly H1SideInfo buy = new H1SideInfo { Direction = +1 };
		private bool bucketHas;
		private int openBucket = -1, lastM = -1;
		private long bh, bl, bc;
		private DateTime bFirstNy, bLastNy;

		public H1Signal Signal;
		public int Cancelled, Expired, RrRejected;

		public H1Day(long vahTicks, long valTicks, long pocTicks, int probeTicks, int stopBufferTicks)
		{
			vah = vahTicks; val = valTicks; poc = pocTicks;
			this.probeTicks = probeTicks;
			this.stopBufferTicks = stopBufferTicks;
		}

		public H1SideInfo Sell { get { return sell; } }
		public H1SideInfo Buy { get { return buy; } }
		public long Vah { get { return vah; } }
		public long Val { get { return val; } }
		public long Poc { get { return poc; } }
		public int ProbeTicks { get { return probeTicks; } }
		public int StopBufferTicks { get { return stopBufferTicks; } }
		public int LastMinute { get { return lastM; } }

		public void Add(H1Minute b)
		{
			if (Signal != null) return;
			if (b.M <= lastM) throw new ArgumentException("minutos fuera de orden: " + b.M + " después de " + lastM);
			lastM = b.M;
			int bi = b.M / 5;
			if (bucketHas && bi != openBucket) CloseBucket();

			int end = b.M + 1;
			foreach (H1SideInfo s in new[] { sell, buy })
			{
				if (s.State != H1SideState.Armed) continue;
				int d = s.Direction;
				if ((d < 0 && b.H > s.Extreme) || (d > 0 && b.L < s.Extreme)) { s.State = H1SideState.Idle; Cancelled++; continue; }
				if (end > s.WindowEnd) { s.State = H1SideState.Idle; Expired++; continue; }
				if ((d < 0 && b.C < s.RejExtreme) || (d > 0 && b.C > s.RejExtreme))
				{
					if (end > H1Rules.EntryLastEnd) { s.State = H1SideState.Idle; continue; }
					long entry = b.C + d * H1Rules.SlippageTicks;
					long stop = s.Extreme - d * stopBufferTicks;
					long risk = (stop - entry) * -d;
					long reward = (poc - entry) * d;
					if (risk <= 0 || reward <= 0 || reward < H1Rules.MinRr * risk) { s.State = H1SideState.Idle; RrRejected++; continue; }
					Signal = new H1Signal
					{
						Direction = d, Side = s.Name, ProbeSlot = s.ProbeSlot, TriggerMinute = b.M,
						ProbeNy = s.ProbeNy, RejNy = s.RejNy, TriggerNy = b.NyStart,
						Extreme = s.Extreme, Entry = entry, Stop = stop, Target = poc, RiskTicks = risk, RewardTicks = reward
					};
					return;
				}
			}

			if (!bucketHas)
			{
				bucketHas = true;
				openBucket = bi;
				bh = b.H; bl = b.L;
				bFirstNy = b.NyStart;
			}
			else
			{
				if (b.H > bh) bh = b.H;
				if (b.L < bl) bl = b.L;
			}
			bc = b.C;
			bLastNy = b.NyStart;
			if (b.M % 5 == 4) CloseBucket();
		}

		/// <summary>Fin de los datos del día: cierra la barra de 5 minutos pendiente.</summary>
		public void Finish()
		{
			if (bucketHas && Signal == null) CloseBucket();
		}

		private void CloseBucket()
		{
			bucketHas = false;
			int end5 = (openBucket + 1) * 5;
			if (end5 > H1Rules.EntryLastEnd) return;
			foreach (H1SideInfo s in new[] { sell, buy })
			{
				if (s.State == H1SideState.Armed || s.State == H1SideState.Dead) continue;
				int d = s.Direction;
				bool outside = (d < 0 && bh >= vah + probeTicks) || (d > 0 && bl <= val - probeTicks);
				if (s.State == H1SideState.Idle)
				{
					if (!outside) continue;
					s.State = H1SideState.Probe;
					s.Extreme = d < 0 ? bh : bl;
					s.Count = 0;
					s.ProbeNy = bFirstNy;
					s.ProbeSlot = openBucket;
					s.Probes++;
				}
				else
					s.Extreme = d < 0 ? Math.Max(s.Extreme, bh) : Math.Min(s.Extreme, bl);
				bool back = (d < 0 && bc < vah) || (d > 0 && bc > val);
				if (back)
				{
					s.State = H1SideState.Armed;
					s.RejExtreme = d < 0 ? bl : bh;
					s.RejNy = bLastNy;
					s.WindowEnd = end5 + H1Rules.TriggerMinutes;
					s.Rejections++;
				}
				else
				{
					s.Count++;
					if (s.Count > H1Rules.AcceptBars) { s.State = H1SideState.Dead; s.Acceptances++; }
				}
			}
		}

		/// <summary>Resultado del día con los mismos nombres que fase_b.py.</summary>
		public string Reason
		{
			get
			{
				if (Signal != null) return "operacion";
				if (sell.Probes + buy.Probes == 0) return "sin_sonda";
				if (RrRejected > 0) return "rr_insuficiente";
				if (sell.Rejections + buy.Rejections > 0) return "sin_gatillo";
				return "aceptacion_o_sin_rechazo";
			}
		}
	}

	/// <summary>Barras de 1 minuto RTH armadas desde operaciones (precio en ticks, volumen), en orden de llegada.</summary>
	public sealed class H1MinuteAggregator
	{
		private bool has;
		private H1Minute cur;

		/// <summary>Agrega una operación del minuto m. Si empieza un minuto nuevo, devuelve true con el minuto anterior cerrado.</summary>
		public bool Add(int m, DateTime nyMinuteStart, long priceTicks, long volume, out H1Minute closed)
		{
			closed = default(H1Minute);
			bool emitted = false;
			if (has && m != cur.M)
			{
				closed = cur;
				emitted = true;
				has = false;
			}
			if (!has)
			{
				cur = new H1Minute { M = m, NyStart = nyMinuteStart, O = priceTicks, H = priceTicks, L = priceTicks, C = priceTicks, Volume = 0 };
				has = true;
			}
			if (priceTicks > cur.H) cur.H = priceTicks;
			if (priceTicks < cur.L) cur.L = priceTicks;
			cur.C = priceTicks;
			cur.Volume += volume;
			return emitted;
		}

		/// <summary>Cierra el minuto abierto (fin de la RTH o de los datos).</summary>
		public bool Flush(out H1Minute closed)
		{
			closed = cur;
			bool r = has;
			has = false;
			return r;
		}

		public bool HasOpen { get { return has; } }
		public H1Minute Open { get { return cur; } }
	}
}
