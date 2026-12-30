// MNQ AMT / Absorcion - núcleo puro (sin dependencias de NinjaTrader) del indicador MNQAbsorcion.
// Usa PriceGrid, SessionClock, TimeConv y VolumeProfile de MnqAmtCore.cs. Se compila dentro de NinjaTrader.Custom.dll y también en
// tools/AbsorcionCheck.cs, que lo prueba fuera de NinjaTrader y lo cruza con tools/absorcion.py. No contiene lógica de órdenes.
//
// Regla ABS-v1 = la señal «A en un nivel» de la ficha FLUJO-v1 (investigacion\flujo-manual\01-ficha-FLUJO-v1.md, congelada el
// 22/12/2026), sin cambiarle nada. NO ES UNA VENTAJA: en la muestra que la eligió dio +0,195 R y en 108 sesiones nuevas -0,099 R
// (NO SE CONFIRMA). El indicador solo MARCA la señal para verla; no dice hacia dónde va a ir el precio.
//
//   Velas: de 1 minuto de reloj desde las 09:30 de Nueva York, armadas con los ticks de la sesión regular (09:30 a 16:00), sin
//   importar las velas de la gráfica. Un tick justo en el límite es de la vela siguiente. Si la hora de un tick retrocede, se suma
//   en la vela en curso.
//   Lado de cada tick, por la cotización que trae: bid >= ask -> sin lado; precio >= ask -> COMPRA agresiva; precio <= bid ->
//   VENTA agresiva; adentro del spread -> sin lado. Es un lado INFERIDO.
//   Absorción COMPRADORA en una vela (la vendedora es el espejo):
//     - la vela cierra entre las 09:51 y las 15:30 y hay al menos 20 velas con datos antes en la sesión;
//     - su mínimo está por debajo del mínimo de las 10 velas anteriores;
//     - su rango es de 12 ticks o más;
//     - cierra en la mitad de arriba: 2 x (cierre - mínimo) >= rango;
//     - la venta neta (ventas - compras agresivas) en el tercio de abajo (precios <= mínimo + rango / 3, división entera) es
//       >= max(2 x mediana de |delta| de las 20 velas anteriores, 30 contratos).
//   Referencia: el mínimo de la vela (el máximo en la vendedora).
//   «En un nivel»: la referencia está a 0,5 U o menos de alguno de: máximo, mínimo, VAH, VAL o POC de la sesión regular del día
//   hábil anterior; máximo o mínimo de la noche (18:00 a 09:30); máximo o mínimo del día ANTES de la vela; VWAP de la sesión
//   regular ANTES de la vela. U = mediana del rango de las velas de 1 minuto de la sesión regular anterior.
//   Día evaluable: la sesión regular del día hábil anterior está cargada y completa (empieza antes de las 09:35 y sigue hasta las
//   15:55 o más). Si no, la absorción se registra pero no se marca como «en un nivel».

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using MnqAmt.Core;

namespace MnqAmt.Absorcion
{
	public static class AbsRule
	{
		public const string Version = "ABS-v1";
		public const int NewBars = 10;                 // extremo nuevo respecto de las 10 velas anteriores
		public const int DeltaBars = 20;               // mediana de |delta| de las 20 velas anteriores
		public const int MinRangeTicks = 12;
		public const int FloorContracts = 30;
		public const int FirstMinute = 20;             // la primera vela que puede dar señal es la 09:50-09:51
		public const int LastCloseMinute = 360;        // la última cierra a las 15:30
		public const int OpenMinuteOfDay = 570;        // 09:30
		public const int EndMinuteOfDay = 960;         // 16:00
		public const int HaltMinuteOfDay = 1020;       // 17:00
		public const int NightMinuteOfDay = 1080;      // 18:00
		public const int CompleteFirstMinute = 4;      // sesión completa: primer tick antes de las 09:35
		public const int CompleteLastMinute = 385;     // y último tick a las 15:55 o después
		public const int ValueAreaPercent = 70;

		public static readonly string[] LevelNames = { "MAX_AYER", "MIN_AYER", "VAH", "VAL", "POC", "MAX_NOCHE", "MIN_NOCHE", "MAX_DIA", "MIN_DIA", "VWAP" };

		/// <summary>+1 compra agresiva, -1 venta agresiva, 0 sin lado. Precios en ticks.</summary>
		public static int Side(long price, long bid, long ask)
		{
			if (bid >= ask) return 0;
			if (price >= ask) return 1;
			if (price <= bid) return -1;
			return 0;
		}

		/// <summary>Día hábil anterior (de lunes, el viernes). No conoce feriados: si ese día no tiene sesión regular, el día no es evaluable.</summary>
		public static DateTime PrevWeekday(DateTime tradeDate)
		{
			DateTime d = tradeDate.Date.AddDays(-1);
			while (d.DayOfWeek == DayOfWeek.Saturday || d.DayOfWeek == DayOfWeek.Sunday)
				d = d.AddDays(-1);
			return d;
		}

		/// <summary>Dos veces la mediana de una lista (entero exacto): con cantidad par, la suma de los dos del medio.</summary>
		public static long TwiceMedian(List<long> values)
		{
			if (values.Count == 0) return 0;
			var a = new List<long>(values);
			a.Sort();
			int n = a.Count;
			return n % 2 == 1 ? 2 * a[n / 2] : a[n / 2 - 1] + a[n / 2];
		}
	}

	/// <summary>Una vela de 1 minuto de la sesión regular con su huella y con lo que se sabía del día antes de que empezara.</summary>
	public sealed class AbsBar
	{
		public int Minute;                             // minutos desde las 09:30: 0 = la vela 09:30-09:31
		public DateTime StartNt;                       // inicio del minuto en la hora de NinjaTrader
		public long HighTicks, LowTicks, LastTicks, Delta, Volume;
		public bool HasBefore;                         // hubo ticks de la sesión regular antes de esta vela
		public long DayHighBefore, DayLowBefore, PvBefore, VolBefore;
		public bool Realtime;
		internal Dictionary<long, long[]> Cells = new Dictionary<long, long[]>();   // precio -> { ventas, compras }; se suelta al cerrar la vela
	}

	/// <summary>Lo que queda de una sesión regular terminada: sirve de «ayer» para el día hábil siguiente.</summary>
	public sealed class AbsSummary
	{
		public DateTime TradeDate;
		public int Bars, FirstMinute, LastMinute;
		public long HighTicks, LowTicks, VahTicks, ValTicks, PocTicks;
		public long UTimes2;                           // 2 x U (U = mediana del rango de 1 minuto; puede terminar en ,5)
		public bool Complete;
		public double U { get { return UTimes2 / 2.0; } }
	}

	public sealed class AbsDay
	{
		public DateTime TradeDate;
		public bool NightAny;
		public long NightHighTicks, NightLowTicks;
		public readonly VolumeProfile Rth = new VolumeProfile();
		public readonly List<AbsBar> Bars = new List<AbsBar>();
		public int FirstMinute = -1, LastMinute = -1;
		public bool RthStarted, RthFinished;
		public long RunHigh, RunLow, RunPv, RunVol;
		public AbsSummary Prev;                        // sesión regular del día hábil anterior, si está cargada y completa
		public string PrevProblem;                     // por qué no hay niveles de ayer (null si los hay o si la sesión todavía no abrió)
		public AbsSummary Summary;                     // al terminar la sesión regular
		public int Absorptions, AtLevel;
		public bool Evaluable { get { return Prev != null; } }
	}

	public sealed class AbsSignal
	{
		public DateTime TradeDate;
		public int Side;                               // +1 compradora (absorbieron ventas en el mínimo), -1 vendedora
		public int Minute;                             // minuto de cierre desde las 09:30: 21 = cierra 09:51
		public DateTime CloseNt;                       // cierre de la vela en la hora de NinjaTrader
		public long RefTicks, Net, Threshold, HighTicks, LowTicks, LastTicks;
		public bool Evaluable, AtLevel;
		public string Level = string.Empty;            // nivel más cercano dentro de la tolerancia (vacío si ninguno)
		public long UTimes2;
		public bool Realtime;
	}

	/// <summary>
	/// Recibe TODOS los eventos de la serie de 1 tick en orden de índice y va armando las velas de 1 minuto de la sesión regular, los
	/// niveles y las señales. Es la misma clase la que usa el indicador en NinjaTrader y la que se prueba con archivos de ticks.
	/// </summary>
	public sealed class AbsEngine
	{
		private readonly double tickSize;
		private readonly SessionClock clock;
		private readonly TimeZoneInfo ntTz;
		private readonly Dictionary<DateTime, AbsSummary> done = new Dictionary<DateTime, AbsSummary>();
		private long lastIndex = -1;
		private long cachedMinute = long.MinValue;
		private DateTime cDate;
		private int cMinuteOfDay;
		private bool cClosed;
		private AbsDay day;

		public readonly List<AbsSignal> Signals = new List<AbsSignal>();
		public readonly List<AbsDay> Days = new List<AbsDay>();
		public long Events, HistEvents, RtEvents, InvalidEvents, Repeated, IndexGaps, OutOfOrder, ClosedEvents, RthEvents, NightEvents;
		public DateTime FirstTime = DateTime.MinValue, LastTime = DateTime.MinValue, LastHistTime = DateTime.MinValue, FirstRtTime = DateTime.MinValue;

		public AbsEngine(double tickSize, SessionClock clock, TimeZoneInfo ntTz)
		{
			if (clock == null) throw new ArgumentNullException("clock");
			if (ntTz == null) throw new ArgumentNullException("ntTz");
			this.tickSize = tickSize;
			this.clock = clock;
			this.ntTz = ntTz;
		}

		public long LastIndex { get { return lastIndex; } }
		public AbsDay Current { get { return day; } }

		/// <summary>Sesión regular terminada de una fecha operativa (null si no se cargó o no terminó).</summary>
		public AbsSummary SummaryOf(DateTime tradeDate)
		{
			AbsSummary s;
			return done.TryGetValue(tradeDate.Date, out s) ? s : null;
		}

		/// <summary>Fecha operativa y minuto del día de Nueva York de un instante de NinjaTrader. Se calcula una vez por minuto de reloj.</summary>
		private void Locate(DateTime ntTime)
		{
			long minute = ntTime.Ticks / TimeSpan.TicksPerMinute;
			if (minute == cachedMinute)
				return;
			bool amb, inv;
			DateTime utc = TimeConv.ToUtc(new DateTime(minute * TimeSpan.TicksPerMinute), ntTz, out amb, out inv);
			SessionInfo s = clock.Describe(utc);
			cDate = s.TradeDate.Date;
			cMinuteOfDay = s.NyLocal.Hour * 60 + s.NyLocal.Minute;
			cClosed = s.NominalClosed;
			cachedMinute = minute;
		}

		/// <summary>Suma un evento. Devuelve false si el índice ya se había procesado o el evento no entra (inválido, fuera de horario, fuera de orden).</summary>
		public bool Add(long seriesIndex, DateTime ntTime, double price, long volume, double bid, double ask, bool realtime)
		{
			if (seriesIndex <= lastIndex)
			{
				Repeated++;
				return false;
			}
			if (lastIndex >= 0 && seriesIndex != lastIndex + 1)
				IndexGaps += seriesIndex - lastIndex - 1;
			lastIndex = seriesIndex;

			Events++;
			if (FirstTime == DateTime.MinValue) FirstTime = ntTime;
			if (ntTime > LastTime) LastTime = ntTime;
			if (realtime)
			{
				RtEvents++;
				if (FirstRtTime == DateTime.MinValue) FirstRtTime = ntTime;
			}
			else
			{
				HistEvents++;
				if (ntTime > LastHistTime) LastHistTime = ntTime;
			}
			if (volume <= 0 || !PriceGrid.IsValidPrice(price, tickSize))
			{
				InvalidEvents++;
				return false;
			}
			Locate(ntTime);
			if (cClosed)
			{
				ClosedEvents++;                    // pausa diaria (17:00 a 18:00) o fin de semana
				return false;
			}
			if (day == null || cDate > day.TradeDate)
				StartDay(cDate);
			else if (cDate < day.TradeDate)
			{
				OutOfOrder++;                      // la hora retrocedió a una fecha operativa anterior
				return false;
			}
			long p = PriceGrid.ToTicks(price, tickSize);
			if (cMinuteOfDay >= AbsRule.OpenMinuteOfDay && cMinuteOfDay < AbsRule.EndMinuteOfDay)
			{
				if (day.RthFinished)
				{
					OutOfOrder++;                  // tick de la sesión regular que llega después de cerrada
					return false;
				}
				long b = 0, a = 0;
				if (!(double.IsNaN(bid) || double.IsNaN(ask) || double.IsInfinity(bid) || double.IsInfinity(ask) || bid <= 0 || ask <= 0))
				{
					b = PriceGrid.ToTicks(bid, tickSize);
					a = PriceGrid.ToTicks(ask, tickSize);
				}
				RthTick(day, cMinuteOfDay - AbsRule.OpenMinuteOfDay, ntTime, p, volume, AbsRule.Side(p, b, a), realtime);
			}
			else if (cMinuteOfDay < AbsRule.OpenMinuteOfDay || cMinuteOfDay >= AbsRule.NightMinuteOfDay)
			{
				NightEvents++;
				if (!day.NightAny)
				{
					day.NightAny = true;
					day.NightHighTicks = day.NightLowTicks = p;
				}
				else
				{
					if (p > day.NightHighTicks) day.NightHighTicks = p;
					if (p < day.NightLowTicks) day.NightLowTicks = p;
				}
			}
			else
				FinishRth(day);                    // 16:00 a 17:00: la sesión regular terminó
			return true;
		}

		private void StartDay(DateTime tradeDate)
		{
			if (day != null)
				FinishRth(day);
			day = new AbsDay { TradeDate = tradeDate };
			Days.Add(day);
		}

		private void RthTick(AbsDay d, int minute, DateTime ntTime, long p, long volume, int side, bool realtime)
		{
			RthEvents++;
			if (!d.RthStarted)
			{
				d.RthStarted = true;
				d.FirstMinute = minute;
				FixPrev(d);
			}
			if (minute > d.LastMinute) d.LastMinute = minute;
			AbsBar b = d.Bars.Count > 0 ? d.Bars[d.Bars.Count - 1] : null;
			int i = b == null ? minute : Math.Max(b.Minute, minute);
			if (b == null || i != b.Minute)
			{
				if (b != null) FinishBar(d, d.Bars.Count - 1);
				b = new AbsBar
				{
					Minute = i, StartNt = new DateTime(ntTime.Ticks / TimeSpan.TicksPerMinute * TimeSpan.TicksPerMinute), HighTicks = p, LowTicks = p,
					HasBefore = d.RunVol > 0, DayHighBefore = d.RunHigh, DayLowBefore = d.RunLow, PvBefore = d.RunPv, VolBefore = d.RunVol
				};
				d.Bars.Add(b);
			}
			if (p > b.HighTicks) b.HighTicks = p;
			if (p < b.LowTicks) b.LowTicks = p;
			b.LastTicks = p;
			b.Delta += volume * side;
			b.Volume += volume;
			if (realtime) b.Realtime = true;
			if (side != 0)
			{
				long[] c;
				if (!b.Cells.TryGetValue(p, out c))
				{
					c = new long[2];
					b.Cells[p] = c;
				}
				c[side < 0 ? 0 : 1] += volume;
			}
			if (d.RunVol == 0)
			{
				d.RunHigh = d.RunLow = p;
			}
			else
			{
				if (p > d.RunHigh) d.RunHigh = p;
				if (p < d.RunLow) d.RunLow = p;
			}
			d.RunPv += p * volume;
			d.RunVol += volume;
			d.Rth.Add(p, volume, ntTime);
		}

		/// <summary>Niveles de ayer para el día que abre: la sesión regular del día hábil anterior, si está cargada y completa.</summary>
		private void FixPrev(AbsDay d)
		{
			DateTime pd = AbsRule.PrevWeekday(d.TradeDate);
			AbsSummary s;
			if (!done.TryGetValue(pd, out s))
				d.PrevProblem = "falta la sesión regular del " + pd.ToString("dd/MM", CultureInfo.InvariantCulture);
			else if (!s.Complete)
				d.PrevProblem = "la sesión regular del " + pd.ToString("dd/MM", CultureInfo.InvariantCulture) + " está incompleta";
			else if (s.UTimes2 <= 0)
				d.PrevProblem = "la sesión regular del " + pd.ToString("dd/MM", CultureInfo.InvariantCulture) + " no tiene rango";
			else
				d.Prev = s;
		}

		/// <summary>La vela terminó: se evalúa la señal y se suelta la huella.</summary>
		private void FinishBar(AbsDay d, int j)
		{
			AbsBar b = d.Bars[j];
			if (b.Cells == null)
				return;
			Evaluate(d, j);
			b.Cells = null;
		}

		private void FinishRth(AbsDay d)
		{
			if (!d.RthStarted || d.RthFinished)
				return;
			if (d.Bars.Count > 0) FinishBar(d, d.Bars.Count - 1);
			d.RthFinished = true;
			var s = new AbsSummary { TradeDate = d.TradeDate, Bars = d.Bars.Count, FirstMinute = d.FirstMinute, LastMinute = d.LastMinute };
			if (!d.Rth.IsEmpty)
			{
				s.HighTicks = d.Rth.HighTicks;
				s.LowTicks = d.Rth.LowTicks;
				s.PocTicks = d.Rth.PocTicks;
				long val, vah;
				d.Rth.ValueArea(AbsRule.ValueAreaPercent, out val, out vah);
				s.ValTicks = val;
				s.VahTicks = vah;
				var ranges = new List<long>(d.Bars.Count);
				foreach (AbsBar b in d.Bars) ranges.Add(b.HighTicks - b.LowTicks);
				s.UTimes2 = AbsRule.TwiceMedian(ranges);
			}
			s.Complete = d.Bars.Count > 0 && d.FirstMinute <= AbsRule.CompleteFirstMinute && d.LastMinute >= AbsRule.CompleteLastMinute;
			d.Summary = s;
			done[d.TradeDate] = s;
		}

		private void Evaluate(AbsDay d, int j)
		{
			AbsBar b = d.Bars[j];
			if (j < AbsRule.DeltaBars || b.Minute < AbsRule.FirstMinute || b.Minute + 1 > AbsRule.LastCloseMinute)
				return;
			long range = b.HighTicks - b.LowTicks;
			if (range < AbsRule.MinRangeTicks)
				return;
			long minLow = long.MaxValue, maxHigh = long.MinValue;
			for (int k = j - AbsRule.NewBars; k < j; k++)
			{
				if (d.Bars[k].LowTicks < minLow) minLow = d.Bars[k].LowTicks;
				if (d.Bars[k].HighTicks > maxHigh) maxHigh = d.Bars[k].HighTicks;
			}
			var deltas = new List<long>(AbsRule.DeltaBars);
			for (int k = j - AbsRule.DeltaBars; k < j; k++)
				deltas.Add(Math.Abs(d.Bars[k].Delta));
			long threshold = Math.Max(AbsRule.TwiceMedian(deltas), AbsRule.FloorContracts);     // k = 2: 2 x mediana
			long third = range / 3;
			if (b.LowTicks < minLow && 2 * (b.LastTicks - b.LowTicks) >= range)
			{
				long net = 0;
				foreach (KeyValuePair<long, long[]> kv in b.Cells)
					if (kv.Key <= b.LowTicks + third) net += kv.Value[0] - kv.Value[1];
				if (net >= threshold) Emit(d, b, 1, b.LowTicks, net, threshold);
			}
			if (b.HighTicks > maxHigh && 2 * (b.HighTicks - b.LastTicks) >= range)
			{
				long net = 0;
				foreach (KeyValuePair<long, long[]> kv in b.Cells)
					if (kv.Key >= b.HighTicks - third) net += kv.Value[1] - kv.Value[0];
				if (net >= threshold) Emit(d, b, -1, b.HighTicks, net, threshold);
			}
		}

		private void Emit(AbsDay d, AbsBar b, int side, long refTicks, long net, long threshold)
		{
			var s = new AbsSignal
			{
				TradeDate = d.TradeDate, Side = side, Minute = b.Minute + 1, CloseNt = b.StartNt.AddMinutes(1), RefTicks = refTicks, Net = net, Threshold = threshold,
				HighTicks = b.HighTicks, LowTicks = b.LowTicks, LastTicks = b.LastTicks, Evaluable = d.Prev != null, Realtime = b.Realtime
			};
			if (d.Prev != null)
			{
				s.UTimes2 = d.Prev.UTimes2;
				double tol = 0.5 * d.Prev.U;
				double best = double.MaxValue;
				double[] levels = new double[AbsRule.LevelNames.Length];
				bool[] has = new bool[AbsRule.LevelNames.Length];
				levels[0] = d.Prev.HighTicks; levels[1] = d.Prev.LowTicks; levels[2] = d.Prev.VahTicks; levels[3] = d.Prev.ValTicks; levels[4] = d.Prev.PocTicks;
				has[0] = has[1] = has[2] = has[3] = has[4] = true;
				if (d.NightAny)
				{
					levels[5] = d.NightHighTicks; levels[6] = d.NightLowTicks;
					has[5] = has[6] = true;
				}
				if (b.HasBefore)
				{
					levels[7] = b.DayHighBefore; levels[8] = b.DayLowBefore; levels[9] = (double)b.PvBefore / (double)b.VolBefore;
					has[7] = has[8] = has[9] = true;
				}
				for (int k = 0; k < levels.Length; k++)
				{
					if (!has[k]) continue;
					double dist = Math.Abs((double)refTicks - levels[k]);
					if (dist <= tol && dist < best)
					{
						best = dist;
						s.AtLevel = true;
						s.Level = AbsRule.LevelNames[k];
					}
				}
			}
			d.Absorptions++;
			if (s.AtLevel) d.AtLevel++;
			Signals.Add(s);
		}
	}

	public static class AbsCsv
	{
		public const string Header = "fecha,lado,minuto,cierre_nt,ref_ticks,neto,umbral,maximo_ticks,minimo_ticks,ultimo_ticks,evaluable,en_nivel,nivel,u_x2,fuente";
		public const string DayHeader = "fecha,noche,noche_max,noche_min,rth,velas,primer_minuto,ultimo_minuto,terminada,completa,maximo,minimo,vah,val,poc,u_x2,ayer,absorciones,en_nivel";

		public static string Format(AbsSignal s)
		{
			var ci = CultureInfo.InvariantCulture;
			return string.Join(",", new[]
			{
				s.TradeDate.ToString("yyyy-MM-dd", ci), s.Side.ToString(ci), s.Minute.ToString(ci), TimeConv.Iso(s.CloseNt), s.RefTicks.ToString(ci), s.Net.ToString(ci),
				s.Threshold.ToString(ci), s.HighTicks.ToString(ci), s.LowTicks.ToString(ci), s.LastTicks.ToString(ci), s.Evaluable ? "1" : "0", s.AtLevel ? "1" : "0", s.Level,
				s.Evaluable ? s.UTimes2.ToString(ci) : string.Empty, s.Realtime ? "RT" : "HIST"
			});
		}

		/// <summary>Una fila por fecha operativa con lo que el indicador usó de ese día: sirve para cruzar los niveles con otra cuenta.</summary>
		public static string FormatDay(AbsDay d)
		{
			var ci = CultureInfo.InvariantCulture;
			AbsSummary s = d.Summary;
			return string.Join(",", new[]
			{
				d.TradeDate.ToString("yyyy-MM-dd", ci), d.NightAny ? "1" : "0", d.NightAny ? d.NightHighTicks.ToString(ci) : string.Empty, d.NightAny ? d.NightLowTicks.ToString(ci) : string.Empty,
				d.RthStarted ? "1" : "0", d.Bars.Count.ToString(ci), d.FirstMinute.ToString(ci), d.LastMinute.ToString(ci), d.RthFinished ? "1" : "0",
				s != null && s.Complete ? "1" : "0", s != null && s.Bars > 0 ? s.HighTicks.ToString(ci) : string.Empty, s != null && s.Bars > 0 ? s.LowTicks.ToString(ci) : string.Empty,
				s != null && s.Bars > 0 ? s.VahTicks.ToString(ci) : string.Empty, s != null && s.Bars > 0 ? s.ValTicks.ToString(ci) : string.Empty,
				s != null && s.Bars > 0 ? s.PocTicks.ToString(ci) : string.Empty, s != null && s.Bars > 0 ? s.UTimes2.ToString(ci) : string.Empty,
				d.Prev != null ? d.Prev.TradeDate.ToString("yyyy-MM-dd", ci) : string.Empty, d.Absorptions.ToString(ci), d.AtLevel.ToString(ci)
			});
		}
	}

	/// <summary>Textos cortos para la gráfica (solo se usan en el panel Completo y en los avisos).</summary>
	public static class AbsText
	{
		public static string LevelLabel(string code)
		{
			switch (code)
			{
				case "MAX_AYER": return "máx. de ayer";
				case "MIN_AYER": return "mín. de ayer";
				case "VAH": return "VAH de ayer";
				case "VAL": return "VAL de ayer";
				case "POC": return "POC de ayer";
				case "MAX_NOCHE": return "máx. de la noche";
				case "MIN_NOCHE": return "mín. de la noche";
				case "MAX_DIA": return "máx. del día";
				case "MIN_DIA": return "mín. del día";
				case "VWAP": return "VWAP";
				default: return code;
			}
		}

		/// <summary>Aviso de un día sin niveles de ayer, o null si el día es evaluable o la sesión regular todavía no abrió.</summary>
		public static string DayWarning(AbsDay d)
		{
			if (d == null || !d.RthStarted || d.Prev != null)
				return null;
			return "Absorción: hoy no se marca, " + (d.PrevProblem ?? "faltan los niveles de ayer") + " (cargar más días en la gráfica)";
		}

		/// <summary>Línea del panel Completo: cuántas absorciones lleva el día y la última en un nivel.</summary>
		public static string DayLine(AbsDay d, AbsSignal lastAtLevel)
		{
			if (d == null)
				return "Absorción: sin datos";
			var sb = new StringBuilder();
			sb.Append("Absorción en un nivel: ").Append(d.AtLevel.ToString(CultureInfo.InvariantCulture)).Append(" de ").Append(d.Absorptions.ToString(CultureInfo.InvariantCulture)).Append(" hoy");
			if (lastAtLevel != null && lastAtLevel.TradeDate == d.TradeDate)
				sb.Append(" · última ").Append(lastAtLevel.Side > 0 ? "compradora" : "vendedora").Append(" en ").Append(LevelLabel(lastAtLevel.Level));
			sb.Append(" · sin ventaja confirmada");
			return sb.ToString();
		}
	}
}
