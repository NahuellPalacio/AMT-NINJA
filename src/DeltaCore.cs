// MNQ AMT / Delta - núcleo puro (sin dependencias de NinjaTrader) del indicador MNQDelta.
// Usa PriceGrid, SessionClock y TimeConv de MnqAmtCore.cs y la regla de lado de BigTradesCore.cs (BigSideRule,
// SyntheticQuoteWindow, BigTick). Se compila dentro de NinjaTrader.Custom.dll y también en tools/DeltaCheck.cs, que lo prueba
// fuera de NinjaTrader y lo cruza con tools/delta.py. No contiene lógica de órdenes.
//
// Regla DELTA-v0.1 (delta y delta acumulado):
//   Lado de cada evento Last: el de la huella (FP-v0.1) y MNQBigTrades: precio <= bid -> VENTA agresiva, precio >= ask -> COMPRA
//   agresiva, cualquier otro caso (falta bid/ask, fuera de la grilla, bid >= ask, adentro del spread o cotización sintética) -> sin
//   lado. Los eventos inválidos (volumen <= 0, precio fuera de la grilla) se ignoran. Cada índice de la serie se procesa una sola vez.
//   Δ de una vela = compras - ventas (lo que no tiene lado no entra).
//   Delta acumulado (CVD) = suma corrida de las compras - ventas de cada evento, en el orden de la serie, desde el inicio de su tramo.
//   Tramo (cuándo vuelve a cero), en hora de Nueva York, con la fecha operativa de la sesión CME (desde las 18:00 ET es del día siguiente):
//     AperturaYGlobex (predeterminado): dos tramos por sesión. GLOBEX de 18:00 a 09:30 y RTH de 09:30 a 17:00 (la hora siguiente al
//                       cierre de la sesión regular, 16:00-17:00, sigue en el tramo RTH). El delta vuelve a cero a las 18:00 y a las 09:30.
//     SoloGlobex:       un solo tramo por sesión, de 18:00 a 17:00. Vuelve a cero solo a las 18:00.
//   Un tramo nuevo se detecta por el evento, no por la vela: la vela que cruza el límite (solo pasa con velas que no dividen 09:30,
//   como las de 60 minutos) mezcla los dos tramos. Si la hora de un evento retrocede a un tramo anterior, el evento se suma en el tramo
//   en curso (no vuelve a cero). El primer tramo cargado empieza en cero donde empiezan los datos.
//   Por vela se guarda el delta acumulado de apertura, máximo, mínimo y cierre (corrido evento por evento dentro de la vela).
//   Una vela sin eventos no tiene valor propio: la gráfica sigue con el cierre de la última vela con datos (TryCvdAt).
//   Es un dato, no una señal: no dice hacia dónde va a ir el precio.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using MnqAmt.Core;
using MnqAmt.BigTrades;

namespace MnqAmt.Delta
{
	/// <summary>Cuándo vuelve a cero el delta acumulado.</summary>
	public enum DeltaReset { AperturaYGlobex = 0, SoloGlobex = 1 }

	/// <summary>Una vela: compras, ventas y sin lado, y el delta acumulado (apertura, máximo, mínimo y cierre) corrido evento por evento.</summary>
	public sealed class DeltaBar
	{
		public long Buy, Sell, Neutral, Trades;
		public long CvdOpen, CvdHigh, CvdLow, CvdClose;
		public long SegmentKey;                   // tramo del último evento de la vela (ver DeltaSeries.KeyOf)
		public bool HasRealtime;                  // algún evento de esta vela llegó en vivo
		public bool Logged;                       // ya se escribió en el registro (lo usa el indicador)

		public long Delta { get { return Buy - Sell; } }
		public long Total { get { return Buy + Sell + Neutral; } }
	}

	/// <summary>
	/// Recibe TODOS los eventos de la serie de 1 tick en orden de índice, cada uno con la vela a la que pertenece, y arma el delta de
	/// cada vela y el delta acumulado. Es la misma clase la que usa el indicador en NinjaTrader y la que se prueba con capturas.
	/// </summary>
	public sealed class DeltaSeries
	{
		public const string RuleVersion = "DELTA-v0.1";

		private readonly double tickSize;
		private readonly SessionClock clock;
		private readonly TimeZoneInfo ntTz;
		private readonly DeltaReset mode;
		private readonly List<DeltaBar> bars = new List<DeltaBar>();
		private long lastIndex = -1;
		private long cvd;
		private long curKey = long.MinValue;
		private long cachedMinute = long.MinValue, cachedKey;

		public readonly SyntheticQuoteWindow Synthetic = new SyntheticQuoteWindow();
		public long Events, HistEvents, RtEvents, InvalidEvents, Repeated, IndexGaps, SkippedHistory, SyntheticEvents, Resets;
		public long Volume, BidVolume, AskVolume, NeutralVolume;
		public int BarsWithData, FirstBar = -1, LastBar = -1;
		public DateTime FirstTime = DateTime.MinValue, LastTime = DateTime.MinValue, LastHistTime = DateTime.MinValue, FirstRtTime = DateTime.MinValue;

		public DeltaSeries(double tickSize, SessionClock clock, TimeZoneInfo ntTz, DeltaReset mode)
		{
			if (clock == null) throw new ArgumentNullException("clock");
			if (ntTz == null) throw new ArgumentNullException("ntTz");
			this.tickSize = tickSize;
			this.clock = clock;
			this.ntTz = ntTz;
			this.mode = mode;
		}

		public long LastIndex { get { return lastIndex; } }
		public double TickSize { get { return tickSize; } }
		public DeltaReset Mode { get { return mode; } }
		/// <summary>Delta acumulado corrido hasta el último evento procesado.</summary>
		public long Cvd { get { return cvd; } }
		/// <summary>Tramo del último evento procesado (long.MinValue si todavía no hubo ninguno).</summary>
		public long CurrentKey { get { return curKey; } }

		public DeltaBar Get(int barIndex)
		{
			return barIndex >= 0 && barIndex < bars.Count ? bars[barIndex] : null;
		}

		/// <summary>
		/// Delta acumulado al cierre de la vela barIndex, o el de la última vela anterior con datos si esa no tiene eventos.
		/// Devuelve false si no hay ninguna vela con datos hasta ahí.
		/// </summary>
		public bool TryCvdAt(int barIndex, out long close)
		{
			long key;
			return TryStateAt(barIndex, out close, out key);
		}

		/// <summary>
		/// Como TryCvdAt, y además el tramo (clave) de esa vela, que el indicador usa para cortar la línea cuando empieza un tramo nuevo.
		/// Una vela sin eventos conserva el tramo de la última vela con datos.
		/// </summary>
		public bool TryStateAt(int barIndex, out long close, out long key)
		{
			close = 0;
			key = 0;
			for (int i = Math.Min(barIndex, bars.Count - 1); i >= 0 && i >= FirstBar; i--)
			{
				DeltaBar b = bars[i];
				if (b != null)
				{
					close = b.CvdClose;
					key = b.SegmentKey;
					return true;
				}
			}
			return false;
		}

		/// <summary>Histórico desactivado: los eventos hasta ese índice no se miran, pero tampoco podrán procesarse después.</summary>
		public void SkipTo(long seriesIndex)
		{
			if (seriesIndex > lastIndex)
			{
				SkippedHistory += seriesIndex - lastIndex;
				lastIndex = seriesIndex;
			}
		}

		/// <summary>
		/// Tramo de un instante de NinjaTrader: fecha operativa * 2 + fase (0 = GLOBEX o sesión completa, 1 = RTH). Se calcula una vez por
		/// minuto de reloj: los límites (09:30 y 18:00 de Nueva York) caen siempre en un minuto exacto.
		/// </summary>
		public long KeyOf(DateTime ntTime)
		{
			long minute = ntTime.Ticks / TimeSpan.TicksPerMinute;
			if (minute == cachedMinute)
				return cachedKey;
			bool amb, inv;
			DateTime utc = TimeConv.ToUtc(ntTime, ntTz, out amb, out inv);
			SessionInfo s = clock.Describe(utc);
			long day = s.TradeDate.Ticks / TimeSpan.TicksPerDay;
			long phase = 0;
			if (mode == DeltaReset.AperturaYGlobex)
			{
				TimeSpan t = s.NyLocal.TimeOfDay;
				if (t >= SessionClock.RthStart && t < SessionClock.HaltStart)
					phase = 1;
			}
			cachedMinute = minute;
			cachedKey = day * 2 + phase;
			return cachedKey;
		}

		public static DateTime TradeDateOfKey(long key)
		{
			return new DateTime((key >> 1) * TimeSpan.TicksPerDay);
		}

		public static string SegmentName(long key, DeltaReset mode)
		{
			if (mode == DeltaReset.SoloGlobex) return "SESION";
			return (key & 1) == 1 ? "RTH" : "GLOBEX";
		}

		/// <summary>Suma un evento en la vela barIndex. Devuelve false si el índice ya se había procesado o el evento es inválido.</summary>
		public bool Add(BigTick t, int barIndex)
		{
			if (t.SeriesIndex <= lastIndex)
			{
				Repeated++;
				return false;
			}
			if (lastIndex >= 0 && t.SeriesIndex != lastIndex + 1)
				IndexGaps += t.SeriesIndex - lastIndex - 1;
			lastIndex = t.SeriesIndex;

			bool rt = BigTradeDetector.IsRealtime(t.Source);
			Events++;
			if (FirstTime == DateTime.MinValue) FirstTime = t.NtTime;
			if (t.NtTime > LastTime) LastTime = t.NtTime;
			if (rt)
			{
				RtEvents++;
				if (FirstRtTime == DateTime.MinValue) FirstRtTime = t.NtTime;
			}
			else
			{
				HistEvents++;
				if (t.NtTime > LastHistTime) LastHistTime = t.NtTime;
			}
			if (t.Volume <= 0 || !PriceGrid.IsValidPrice(t.Price, tickSize) || barIndex < 0)
			{
				InvalidEvents++;
				return false;
			}
			BigQuoteNote note;
			BigSide side = BigSideRule.Classify(t.Price, t.Bid, t.Ask, tickSize, out note);
			Synthetic.Observe(t.Price, t.Bid, t.Ask, tickSize);
			if (BigSideRule.Usable(note) && Synthetic.IsSynthetic)
			{
				side = BigSide.Indeterminado;       // la cotización no es real: el volumen se conserva, sin lado
				SyntheticEvents++;
			}

			// Tramo: uno nuevo (más tarde que el actual) pone el delta acumulado en cero. Uno anterior se suma en el actual.
			long key = KeyOf(t.NtTime);
			if (curKey == long.MinValue)
				curKey = key;
			else if (key > curKey)
			{
				curKey = key;
				cvd = 0;
				Resets++;
			}

			while (bars.Count <= barIndex) bars.Add(null);
			DeltaBar b = bars[barIndex];
			if (b == null)
			{
				b = new DeltaBar();
				b.CvdOpen = b.CvdHigh = b.CvdLow = cvd;
				bars[barIndex] = b;
				BarsWithData++;
				if (FirstBar < 0 || barIndex < FirstBar) FirstBar = barIndex;
			}
			if (barIndex > LastBar) LastBar = barIndex;

			if (side == BigSide.Ask)
			{
				b.Buy += t.Volume;
				cvd += t.Volume;
				AskVolume += t.Volume;
			}
			else if (side == BigSide.Bid)
			{
				b.Sell += t.Volume;
				cvd -= t.Volume;
				BidVolume += t.Volume;
			}
			else
			{
				b.Neutral += t.Volume;
				NeutralVolume += t.Volume;
			}
			b.Trades++;
			b.SegmentKey = curKey;
			b.CvdClose = cvd;
			if (cvd > b.CvdHigh) b.CvdHigh = cvd;
			if (cvd < b.CvdLow) b.CvdLow = cvd;
			if (rt) b.HasRealtime = true;
			Volume += t.Volume;
			return true;
		}
	}

	/// <summary>
	/// Decide en cuál de los dos plots de la línea va cada vela: los tramos pares en uno y los impares en el otro. NinjaTrader no dibuja
	/// entre un punto con valor y otro sin valor, así que la línea queda cortada donde empieza un tramo nuevo, en vez de unir el cierre
	/// del anterior con la apertura del siguiente. Guarda su propio estado (sin series de NinjaTrader): se puede llamar varias veces para
	/// la misma vela (cada evento en vivo) y da siempre lo mismo.
	/// </summary>
	public sealed class SegmentSplitter
	{
		private int lastIndex = -1;
		private long curKey, prevKey;
		private int curParity, prevParity;
		private bool hasPrevious;

		/// <summary>Plot (0 o 1) de la vela barIndex, cuyo tramo (clave) es key. Las velas llegan en orden.</summary>
		public int Plot(int barIndex, long key)
		{
			if (barIndex != lastIndex)
			{
				// Empezó otra vela: lo último calculado pasa a ser el de la vela anterior.
				hasPrevious = lastIndex >= 0;
				if (hasPrevious)
				{
					prevKey = curKey;
					prevParity = curParity;
				}
				lastIndex = barIndex;
			}
			int parity = !hasPrevious || prevKey == key ? prevParity : 1 - prevParity;
			curKey = key;
			curParity = parity;
			return parity;
		}
	}

	public static class DeltaCsv
	{
		public const string Header = "cierre_nt,cierre_utc,trade_date,tramo,segmento,ventas,compras,sin_lado,delta,cvd_apertura,cvd_maximo,cvd_minimo,cvd_cierre,operaciones,fuente,volumen_vela";

		/// <summary>
		/// Una vela. closeNt = hora de cierre de la vela en la zona de NinjaTrader. barVolume = volumen de la vela según la serie de la
		/// gráfica (otro camino de datos), o negativo si no se conoce. 'tramo' es ETH / apertura / resto de la RTH, como en la huella;
		/// 'segmento' es el tramo del delta acumulado y trade_date su fecha operativa.
		/// </summary>
		public static string Format(DateTime closeNt, DeltaBar b, DeltaReset mode, SessionClock clock, TimeZoneInfo ntTz, long barVolume)
		{
			var ci = CultureInfo.InvariantCulture;
			bool amb, inv;
			DateTime utc = TimeConv.ToUtc(closeNt, ntTz, out amb, out inv);
			SessionInfo s = clock.Describe(utc.AddMilliseconds(-1));      // el instante anterior al cierre: la vela 09:30-09:31 es de la apertura
			string bucket = s.Segment != SessionSegment.Rth ? BigTradeDetector.BucketEth : (s.InInitialBalance ? BigTradeDetector.BucketOpening : BigTradeDetector.BucketRest);
			return string.Join(",", new[]
			{
				TimeConv.Iso(closeNt), TimeConv.IsoUtc(utc), DeltaSeries.TradeDateOfKey(b.SegmentKey).ToString("yyyy-MM-dd", ci), bucket, DeltaSeries.SegmentName(b.SegmentKey, mode),
				b.Sell.ToString(ci), b.Buy.ToString(ci), b.Neutral.ToString(ci), b.Delta.ToString(ci), b.CvdOpen.ToString(ci), b.CvdHigh.ToString(ci), b.CvdLow.ToString(ci),
				b.CvdClose.ToString(ci), b.Trades.ToString(ci), b.HasRealtime ? "RT" : "HIST", barVolume < 0 ? string.Empty : barVolume.ToString(ci)
			});
		}
	}
}
