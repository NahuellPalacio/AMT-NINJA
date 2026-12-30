// MNQ AMT / H2 - lógica del setup H2-v1 (aceptación afuera del área de valor previa). Núcleo puro (sin NinjaTrader).
// Es la misma regla que tools/setups.py (h2_day), pero procesada minuto a minuto como en vivo. "mnq.ps1 probar" la contrasta
// contra Python con cientos de días al azar. No contiene lógica de órdenes: solo marca la orden límite y su ejecución.
// Usa las barras de 1 minuto y la escala U de H1Core.cs (H1Minute, H1Rules.UnitTicks, H1Rules.Scaled).

using System;
using MnqAmt.H1;

namespace MnqAmt.H2
{
	public enum H2SideState { Idle = 0, Episode = 1, Armed = 2 }

	public sealed class H2SideInfo
	{
		public int Direction;             // +1 COMPRA (aceptación arriba del VAH), -1 VENTA (aceptación abajo del VAL)
		public H2SideState State;
		public int Count;                 // barras de 5 min seguidas cerrando afuera en el episodio actual
		public long Level, Stop, Target, RiskTicks, RewardTicks;   // orden límite armada (desde la aceptación)
		public int FromMinute;            // la orden vale desde este minuto (fin de la barra de la aceptación)
		public int AcceptMinute = -1;     // último minuto de la barra de 5 min que completó la aceptación
		public DateTime AcceptNy;         // inicio de ese minuto (hora de Nueva York)
		public int Episodes, Rejections;
		public string Name { get { return Direction > 0 ? "COMPRA" : "VENTA"; } }
	}

	public sealed class H2Signal
	{
		public int Direction;
		public string Side;
		public int FillMinute, AcceptMinute;
		public DateTime FillNy, AcceptNy;
		public long Entry, Stop, Target, RiskTicks, RewardTicks;
	}

	public static class H2Rules
	{
		public const double ProbeU = 1.0, EntryU = 0.25, StopU = 0.5, TargetR = 2.0;
		public const int AcceptBars = 6;          // aceptación con más de 6 barras de 5 min afuera (7 seguidas)
		public const int EntryLastEnd = 360;      // minutos desde 09:30 -> la orden vale hasta las 15:30 ET
		public const int ExitEnd = 385;           // 15:55 ET

		/// <summary>Distancias en ticks desde U del día anterior (piso(x + 0,5), mínimo 1). false si U no se conoce.</summary>
		public static bool Params(double u, out int probeTicks, out int entryOffsetTicks, out int stopOffsetTicks)
		{
			probeTicks = entryOffsetTicks = stopOffsetTicks = 0;
			if (double.IsNaN(u)) return false;
			probeTicks = H1Rules.Scaled(u, ProbeU);
			entryOffsetTicks = H1Rules.Scaled(u, EntryU);
			stopOffsetTicks = H1Rules.Scaled(u, StopU);
			return true;
		}
	}

	/// <summary>
	/// Un día de H2. Se le pasan los minutos RTH en orden (puede faltar alguno). Cierra cada barra de 5 min (alineadas a 09:30)
	/// al recibir su último minuto o el primero de la siguiente, como setups.five_minute. Máximo una señal por día.
	/// En cada minuto primero se mira si una orden armada se ejecuta (VENTA antes que COMPRA, como Python) y después se cierra la barra.
	/// </summary>
	public sealed class H2Day
	{
		private readonly long vah, val;
		private readonly int probeTicks, entryOffsetTicks, stopOffsetTicks;
		private readonly H2SideInfo sell = new H2SideInfo { Direction = -1 };
		private readonly H2SideInfo buy = new H2SideInfo { Direction = +1 };
		private bool bucketHas;
		private int openBucket = -1, lastM = -1, bLastM = -1;
		private long bh, bl, bc;
		private DateTime bLastNy;
		private bool episodeAny, acceptedAny;

		public H2Signal Signal;

		public H2Day(long vahTicks, long valTicks, int probeTicks, int entryOffsetTicks, int stopOffsetTicks)
		{
			vah = vahTicks; val = valTicks;
			this.probeTicks = probeTicks;
			this.entryOffsetTicks = entryOffsetTicks;
			this.stopOffsetTicks = stopOffsetTicks;
		}

		public H2SideInfo Sell { get { return sell; } }
		public H2SideInfo Buy { get { return buy; } }
		public long Vah { get { return vah; } }
		public long Val { get { return val; } }
		public int ProbeTicks { get { return probeTicks; } }
		public int EntryOffsetTicks { get { return entryOffsetTicks; } }
		public int StopOffsetTicks { get { return stopOffsetTicks; } }
		public int LastMinute { get { return lastM; } }
		/// <summary>Precios de la orden de cada lado (se conocen desde el inicio del día).</summary>
		public long BuyLevel { get { return vah + entryOffsetTicks; } }
		public long SellLevel { get { return val - entryOffsetTicks; } }

		public void Add(H1Minute b)
		{
			if (Signal != null) return;
			if (b.M <= lastM) throw new ArgumentException("minutos fuera de orden: " + b.M + " después de " + lastM);
			lastM = b.M;
			int bi = b.M / 5;
			if (bucketHas && bi != openBucket) CloseBucket();

			if (b.M + 1 <= H2Rules.EntryLastEnd)
			{
				foreach (H2SideInfo s in new[] { sell, buy })
				{
					if (s.State != H2SideState.Armed || b.M < s.FromMinute) continue;
					int d = s.Direction;
					if ((d > 0 && b.L <= s.Level - 1) || (d < 0 && b.H >= s.Level + 1))
					{
						Signal = new H2Signal
						{
							Direction = d, Side = s.Name, FillMinute = b.M, FillNy = b.NyStart, AcceptMinute = s.AcceptMinute, AcceptNy = s.AcceptNy,
							Entry = s.Level, Stop = s.Stop, Target = s.Target, RiskTicks = s.RiskTicks, RewardTicks = s.RewardTicks
						};
						return;
					}
				}
			}

			if (!bucketHas)
			{
				bucketHas = true;
				openBucket = bi;
				bh = b.H; bl = b.L;
			}
			else
			{
				if (b.H > bh) bh = b.H;
				if (b.L < bl) bl = b.L;
			}
			bc = b.C;
			bLastNy = b.NyStart;
			bLastM = b.M;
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
			if (end5 > H2Rules.EntryLastEnd) return;
			foreach (H2SideInfo s in new[] { sell, buy })
			{
				if (s.State == H2SideState.Armed) continue;
				int d = s.Direction;
				bool outside = (d > 0 && bh >= vah + probeTicks) || (d < 0 && bl <= val - probeTicks);
				if (s.State == H2SideState.Idle)
				{
					if (!outside) continue;
					s.State = H2SideState.Episode;
					s.Count = 0;
					s.Episodes++;
					episodeAny = true;
				}
				bool back = (d > 0 && bc < vah) || (d < 0 && bc > val);
				if (back)
				{
					s.State = H2SideState.Idle;
					s.Count = 0;
					s.Rejections++;
					continue;
				}
				s.Count++;
				if (s.Count > H2Rules.AcceptBars)
				{
					s.State = H2SideState.Armed;
					s.Level = d > 0 ? vah + entryOffsetTicks : val - entryOffsetTicks;
					s.Stop = d > 0 ? vah - stopOffsetTicks : val + stopOffsetTicks;
					s.RiskTicks = (s.Level - s.Stop) * d;
					s.Target = s.Level + d * (long)(H2Rules.TargetR * s.RiskTicks);
					s.RewardTicks = (s.Target - s.Level) * d;
					s.FromMinute = end5;
					s.AcceptMinute = bLastM;
					s.AcceptNy = bLastNy;
					acceptedAny = true;
				}
			}
		}

		/// <summary>True si la orden de ese lado está armada y todavía vale (hasta las 15:30 ET).</summary>
		public bool IsLive(H2SideInfo s)
		{
			return Signal == null && s.State == H2SideState.Armed && lastM + 1 < H2Rules.EntryLastEnd;
		}

		/// <summary>Resultado del día con los mismos nombres que setups.py.</summary>
		public string Reason
		{
			get
			{
				if (Signal != null) return "operacion";
				if (!episodeAny) return "sin_episodio";
				return acceptedAny ? "sin_retroceso_al_borde" : "sin_aceptacion";
			}
		}
	}
}
