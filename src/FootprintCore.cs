// MNQ AMT / Footprint - núcleo puro (sin dependencias de NinjaTrader) del indicador MNQFootprint.
// Usa PriceGrid, SessionClock y TimeConv de MnqAmtCore.cs y la regla de lado de BigTradesCore.cs (BigSideRule,
// SyntheticQuoteWindow, BigTick). Se compila dentro de NinjaTrader.Custom.dll y también en tools/FootprintCheck.cs,
// que lo prueba fuera de NinjaTrader y lo cruza con tools/footprint.py.
// No contiene lógica de órdenes.
//
// Regla FP-v0.1 (huella de una vela):
//   Cada evento Last de la serie de 1 tick se suma en la vela que lo contiene y en su precio, en una de tres columnas según la
//   cotización asociada al evento (la misma regla que MNQBigTrades):
//     precio <= bid  -> VENTAS (se negoció contra el bid: el que vendió fue a buscar el precio)
//     precio >= ask  -> COMPRAS (se negoció contra el ask)
//     cualquier otro caso (falta bid/ask, fuera de la grilla, bid >= ask, dentro del spread o cotización sintética) -> SIN LADO
//   Cada índice de la serie se procesa una sola vez. Los eventos inválidos (volumen <= 0, precio fuera de la grilla) se ignoran.
//   Σ = ventas + compras + sin lado · Δ = compras − ventas · POC de la vela = precio con más volumen (si empatan, el más bajo).
//   Las filas se pueden agrupar de a N ticks: fila = parte entera de (precio en ticks / N).
//   Desequilibrio (en diagonal, como en las huellas habituales): hay desequilibrio comprador en una fila si sus compras son al
//   menos 'mínimo' y al menos 'razón' veces las ventas de la fila de abajo; vendedor, si sus ventas son al menos 'mínimo' y al
//   menos 'razón' veces las compras de la fila de arriba. Es una marca visual: no es una señal ni una medida de resultado.
//
// Regla ZV-v0.1 (zonas de volumen grande), con los mismos eventos y el mismo lado que la huella:
//   Ventana = un minuto de reloj (o N minutos; un evento justo en el límite es de la ventana siguiente). No depende de las velas
//   de la gráfica: la misma zona sale en una gráfica de 1 minuto, de 5 o de ticks.
//   Fila = 'ticks por fila' precios seguidos, alineados: fila = parte entera de (precio en ticks / ticks por fila).
//   Al cerrar una ventana, cada fila con total >= mínimo de contratos (y |compras − ventas| >= mínimo de diferencia, si se pide)
//   es una fila grande. Las filas grandes contiguas de la misma ventana forman UNA zona: banda de precios [mínimo, máximo],
//   contratos, ventas, compras y sin lado sumados. Predominio: COMPRAS o VENTAS si la diferencia es al menos el 10 % de lo que
//   tiene lado; si no, PAREJA.
//   Vida de la zona, mirando el rango negociado (mínimo-máximo) de cada ventana posterior, en orden:
//     CERCA    desde que nace. Pasa a ALEJADA con la primera ventana cuyo rango queda ENTERO fuera de la banda (se anota si el precio
//              quedó ARRIBA o ABAJO de la zona).
//     ALEJADA  pasa a PROBADA con la primera ventana posterior cuyo rango toca la banda: el precio volvió.
//     PROBADA  es definitivo.
//   Una ventana se cierra cuando llega el primer evento de una ventana posterior. Si la hora de un evento retrocede a una ventana
//   ya cerrada, se suma en la ventana en curso. La ventana en curso no produce zonas registradas hasta cerrar.
//   Una zona es un hecho (dónde se negoció mucho en poco tiempo), no una señal: no dice hacia dónde va a ir el precio.
//
// Regla ZS-v0.1 (qué zonas quedan a la vista cuando se pide ver solo las más grandes). No cambia las zonas ni su registro:
//   Momento = cierre de la última ventana cerrada.
//   Candidatas: las zonas sin probar (CERCA o ALEJADA) y las PROBADAS hace menos de M minutos (momento − cierre de la ventana en
//   la que el precio volvió < M minutos). Para dibujar se suman las que se están formando en la ventana en curso.
//   Por sesión (fecha operativa de la ventana en la que se formó la zona; la sesión va de 18:00 a 17:00 de Nueva York): se ordenan
//   por contratos, de mayor a menor (si empatan, primero la más antigua; las que se están formando, al final y de abajo hacia
//   arriba) y se recorren en ese orden. Una zona sin probar cuya banda pisa la de otra sin probar ya elegida de la misma sesión se
//   descarta: es el mismo lugar. Se eligen hasta N por sesión. Resultado: de la sesión más nueva a la más vieja.
//   Elegir por tamaño entre TODAS las zonas no sirve: las más grandes son las de los primeros minutos de la sesión regular y el
//   precio vuelve a casi todas enseguida. Por eso las candidatas son las que el precio todavía no volvió a tocar.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using MnqAmt.Core;
using MnqAmt.BigTrades;

namespace MnqAmt.Footprint
{
	/// <summary>Filas de una vela agrupadas de a N ticks, de abajo hacia arriba. No cambia después de creada.</summary>
	public sealed class FootRows
	{
		public int RowTicks;
		public long FirstRow;                     // fila más baja; fila = parte entera de (precio en ticks / RowTicks)
		public long[] Bid, Ask, Neutral;          // ventas, compras y sin lado de cada fila
		public int PocRow;                        // posición de la fila con más volumen (si empatan, la más baja)
		public long MaxTotal, MaxAbsDelta;
		public bool[] AskImbalance, BidImbalance; // desequilibrio comprador / vendedor de cada fila
		public int AskImbalances, BidImbalances;
		public int SourceVersion;                 // versión de la vela con la que se calcularon
		public double Ratio;
		public long MinVolume;
		public string[] Text;                     // lo llena quien dibuja, una sola vez

		public int Count { get { return Bid.Length; } }
		public long Total(int i) { return Bid[i] + Ask[i] + Neutral[i]; }
		public long Delta(int i) { return Ask[i] - Bid[i]; }
		/// <summary>Precio más bajo (en ticks) de la fila i.</summary>
		public long LowTicksOf(int i) { return (FirstRow + i) * RowTicks; }
	}

	/// <summary>La huella de una vela: ventas, compras y sin lado de cada precio entre el mínimo y el máximo negociados.</summary>
	public sealed class FootprintBar
	{
		private long origin;                      // precio en ticks de la posición 0 de los arreglos
		private int lo = -1, hi = -1;             // posiciones del mínimo y del máximo negociados
		private long[] bid, ask, neu;
		private FootRows cache;

		public long Total, BidVolume, AskVolume, NeutralVolume;
		public int Trades;
		public int Version;
		public bool HasRealtime;                  // algún evento de esta vela llegó en vivo
		public bool Logged;                       // ya se escribió en el registro (lo usa el indicador)

		public bool IsEmpty { get { return lo < 0; } }
		public long LowTicks { get { return origin + lo; } }
		public long HighTicks { get { return origin + hi; } }
		/// <summary>Precios entre el mínimo y el máximo, con o sin volumen.</summary>
		public int Levels { get { return lo < 0 ? 0 : hi - lo + 1; } }
		public long Delta { get { return AskVolume - BidVolume; } }

		public void Add(long priceTicks, long volume, BigSide side)
		{
			if (bid == null)
			{
				bid = new long[32];
				ask = new long[32];
				neu = new long[32];
				origin = priceTicks - 16;
			}
			long idx = priceTicks - origin;
			if (idx < 0 || idx >= bid.Length)
			{
				// Lugar para el precio nuevo y los ya cargados, con 16 de margen de cada lado.
				long newLow = Math.Min(priceTicks, lo < 0 ? priceTicks : origin + lo), newHigh = Math.Max(priceTicks, hi < 0 ? priceTicks : origin + hi);
				int size = (int)(newHigh - newLow + 1) + 32;
				long newOrigin = newLow - 16;
				long[] b = new long[size], a = new long[size], n = new long[size];
				if (lo >= 0)
				{
					int shift = (int)(origin - newOrigin), len = hi - lo + 1;
					Array.Copy(bid, lo, b, lo + shift, len);
					Array.Copy(ask, lo, a, lo + shift, len);
					Array.Copy(neu, lo, n, lo + shift, len);
					lo += shift;
					hi += shift;
				}
				bid = b; ask = a; neu = n;
				origin = newOrigin;
				idx = priceTicks - origin;
			}
			int i = (int)idx;
			if (side == BigSide.Ask) { ask[i] += volume; AskVolume += volume; }
			else if (side == BigSide.Bid) { bid[i] += volume; BidVolume += volume; }
			else { neu[i] += volume; NeutralVolume += volume; }
			if (lo < 0 || i < lo) lo = i;
			if (i > hi) hi = i;
			Total += volume;
			Trades++;
			Version++;
		}

		public long BidAt(long priceTicks) { long i = priceTicks - origin; return lo < 0 || i < lo || i > hi ? 0 : bid[i]; }
		public long AskAt(long priceTicks) { long i = priceTicks - origin; return lo < 0 || i < lo || i > hi ? 0 : ask[i]; }
		public long NeutralAt(long priceTicks) { long i = priceTicks - origin; return lo < 0 || i < lo || i > hi ? 0 : neu[i]; }

		/// <summary>Precio (en ticks) con más volumen de la vela; si empatan, el más bajo.</summary>
		public long PocTicks()
		{
			long best = -1, bestTicks = 0;
			for (int i = lo; i <= hi && lo >= 0; i++)
			{
				long v = bid[i] + ask[i] + neu[i];
				if (v > best) { best = v; bestTicks = origin + i; }
			}
			return bestTicks;
		}

		/// <summary>Precios con algún volumen.</summary>
		public int TradedLevels()
		{
			int n = 0;
			for (int i = lo; i <= hi && lo >= 0; i++)
				if (bid[i] + ask[i] + neu[i] > 0) n++;
			return n;
		}

		/// <summary>
		/// Huella digital de todas las celdas (FNV-1a de 64 bits sobre precio, ventas, compras y sin lado de cada precio con volumen,
		/// del más bajo al más alto). Dos velas con la misma huella tienen las mismas celdas: sirve para comparar sin escribirlas todas.
		/// </summary>
		[CLSCompliant(false)]
		public ulong Checksum()
		{
			ulong h = 14695981039346656037UL;
			for (int i = lo; i <= hi && lo >= 0; i++)
			{
				if (bid[i] + ask[i] + neu[i] == 0) continue;
				h = Mix(h, origin + i);
				h = Mix(h, bid[i]);
				h = Mix(h, ask[i]);
				h = Mix(h, neu[i]);
			}
			return h;
		}

		private static ulong Mix(ulong h, long value)
		{
			ulong v = unchecked((ulong)value);
			for (int k = 0; k < 8; k++)
			{
				h ^= (v >> (8 * k)) & 0xFF;
				h = unchecked(h * 1099511628211UL);
			}
			return h;
		}

		/// <summary>Filas agrupadas de a rowTicks, con sus desequilibrios. Se recalculan solo si la vela cambió o cambiaron los parámetros.</summary>
		public FootRows Rows(int rowTicks, double ratio, long minVolume)
		{
			if (rowTicks < 1) rowTicks = 1;
			FootRows c = cache;
			if (c != null && c.SourceVersion == Version && c.RowTicks == rowTicks && c.Ratio == ratio && c.MinVolume == minVolume)
				return c;
			var r = new FootRows { RowTicks = rowTicks, SourceVersion = Version, Ratio = ratio, MinVolume = minVolume };
			if (lo < 0)
			{
				r.Bid = new long[0]; r.Ask = new long[0]; r.Neutral = new long[0];
				r.AskImbalance = new bool[0]; r.BidImbalance = new bool[0];
				cache = r;
				return r;
			}
			long first = LowTicks / rowTicks, last = HighTicks / rowTicks;      // precios positivos: la división entera es la parte entera
			int n = (int)(last - first + 1);
			r.FirstRow = first;
			r.Bid = new long[n]; r.Ask = new long[n]; r.Neutral = new long[n];
			for (int i = lo; i <= hi; i++)
			{
				int k = (int)((origin + i) / rowTicks - first);
				r.Bid[k] += bid[i];
				r.Ask[k] += ask[i];
				r.Neutral[k] += neu[i];
			}
			long best = -1;
			for (int k = 0; k < n; k++)
			{
				long t = r.Bid[k] + r.Ask[k] + r.Neutral[k], d = Math.Abs(r.Ask[k] - r.Bid[k]);
				if (t > best) { best = t; r.PocRow = k; }
				if (d > r.MaxAbsDelta) r.MaxAbsDelta = d;
			}
			r.MaxTotal = best;
			r.AskImbalance = new bool[n];
			r.BidImbalance = new bool[n];
			if (ratio > 0)
				for (int k = 0; k < n; k++)
				{
					// En diagonal: las compras de una fila contra las ventas de la fila de abajo; las ventas contra las compras de la de arriba.
					if (k > 0 && r.Ask[k] >= minVolume && r.Ask[k] > 0 && r.Ask[k] >= ratio * r.Bid[k - 1]) { r.AskImbalance[k] = true; r.AskImbalances++; }
					if (k < n - 1 && r.Bid[k] >= minVolume && r.Bid[k] > 0 && r.Bid[k] >= ratio * r.Ask[k + 1]) { r.BidImbalance[k] = true; r.BidImbalances++; }
				}
			cache = r;
			return r;
		}
	}

	/// <summary>
	/// Recibe TODOS los eventos de la serie de 1 tick en orden de índice, cada uno con la vela a la que pertenece, y arma la huella
	/// de cada vela. Es la misma clase la que usa el indicador en NinjaTrader y la que se prueba con capturas fuera de NinjaTrader.
	/// </summary>
	public sealed class FootprintSeries
	{
		public const string RuleVersion = "FP-v0.1";
		public const double ControlRatio = 3.0;       // parámetros FIJOS de las columnas de control del registro (no los de la pantalla)
		public const long ControlMinVolume = 10;

		private readonly double tickSize;
		private readonly List<FootprintBar> bars = new List<FootprintBar>();
		private long lastIndex = -1;

		/// <summary>Opcional: recibe los mismos eventos válidos, con el mismo lado, y arma las zonas de volumen grande (ZV-v0.1).</summary>
		public ZoneTracker Zones;
		public readonly SyntheticQuoteWindow Synthetic = new SyntheticQuoteWindow();
		public long Events, HistEvents, RtEvents, InvalidEvents, Repeated, IndexGaps, SkippedHistory, SyntheticEvents;
		public long Volume, BidVolume, AskVolume, NeutralVolume;
		public int BarsWithData, FirstBar = -1, LastBar = -1;
		public DateTime FirstTime = DateTime.MinValue, LastTime = DateTime.MinValue, LastHistTime = DateTime.MinValue, FirstRtTime = DateTime.MinValue;

		public FootprintSeries(double tickSize)
		{
			this.tickSize = tickSize;
		}

		public long LastIndex { get { return lastIndex; } }
		public double TickSize { get { return tickSize; } }

		public FootprintBar Get(int barIndex)
		{
			return barIndex >= 0 && barIndex < bars.Count ? bars[barIndex] : null;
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
			while (bars.Count <= barIndex) bars.Add(null);
			FootprintBar b = bars[barIndex];
			if (b == null)
			{
				b = new FootprintBar();
				bars[barIndex] = b;
				BarsWithData++;
				if (FirstBar < 0 || barIndex < FirstBar) FirstBar = barIndex;
			}
			if (barIndex > LastBar) LastBar = barIndex;
			long priceTicks = PriceGrid.ToTicks(t.Price, tickSize);
			b.Add(priceTicks, t.Volume, side);
			if (rt) b.HasRealtime = true;
			if (Zones != null) Zones.Add(t.NtTime, priceTicks, t.Volume, side, rt);
			Volume += t.Volume;
			if (side == BigSide.Ask) AskVolume += t.Volume; else if (side == BigSide.Bid) BidVolume += t.Volume; else NeutralVolume += t.Volume;
			return true;
		}
	}

	public enum ZoneState { Cerca = 0, Alejada = 1, Probada = 2 }
	public enum ZoneSide { Pareja = 0, Compras = 1, Ventas = 2 }

	/// <summary>Una zona de volumen grande (ZV-v0.1): filas grandes contiguas de una misma ventana.</summary>
	public sealed class VolumeZone
	{
		public int Number;                        // orden de nacimiento, desde 1 (0 en las que todavía se están formando)
		public DateTime WindowClose;              // cierre de la ventana en la que se formó (hora de NinjaTrader)
		public long LowTicks, HighTicks;          // banda de precios, extremos incluidos
		public int Rows;                          // filas grandes contiguas que la forman
		public long Total, BidVolume, AskVolume, NeutralVolume;
		public long MaxRow;                       // contratos de su fila más grande
		public bool HasRealtime;                  // algún evento de su ventana llegó en vivo
		public bool Forming;                      // sale de la ventana en curso: todavía puede crecer (solo para dibujar)
		public ZoneState State;
		public DateTime AwayClose = DateTime.MinValue;   // cierre de la primera ventana entera fuera de la banda
		public int AwaySide;                      // +1: el precio quedó arriba de la zona · −1: abajo
		public DateTime TestClose = DateTime.MinValue;   // cierre de la ventana en la que el precio volvió a tocar la banda

		public long Delta { get { return AskVolume - BidVolume; } }

		/// <summary>COMPRAS o VENTAS si |compras − ventas| es al menos el 10 % de lo que tiene lado; si no, PAREJA.</summary>
		public ZoneSide Side
		{
			get
			{
				long sided = AskVolume + BidVolume, d = AskVolume - BidVolume;
				if (sided <= 0 || Math.Abs(d) * 100 < ZoneTracker.DominancePercent * sided) return ZoneSide.Pareja;
				return d > 0 ? ZoneSide.Compras : ZoneSide.Ventas;
			}
		}
	}

	/// <summary>
	/// Arma las zonas de volumen grande y sigue su vida (regla ZV-v0.1, arriba). Recibe cada evento válido una sola vez, en orden,
	/// con su lado ya resuelto: lo alimenta FootprintSeries. No depende de las velas de la gráfica.
	/// </summary>
	public sealed class ZoneTracker
	{
		public const string RuleVersion = "ZV-v0.1";
		public const int DominancePercent = 10;

		private readonly int minutes, rowTicks;
		private readonly long minVolume, minDelta;
		private readonly List<VolumeZone> zones = new List<VolumeZone>();
		private List<VolumeZone> live = new List<VolumeZone>();      // CERCA o ALEJADA: las que todavía pueden cambiar
		private FootprintBar window;
		private DateTime windowClose = DateTime.MinValue;
		private bool windowRt;

		public int Windows;                       // ventanas cerradas
		public int Backwards;                     // eventos cuya hora retrocedió a una ventana ya cerrada
		public int AwayCount, TestedCount;
		public int Version;                       // cambia cada vez que nace una zona o cambia el estado de alguna
		public DateTime LastWindowClose = DateTime.MinValue;   // cierre de la última ventana cerrada

		public ZoneTracker(int minutes, int rowTicks, long minVolume, long minDelta)
		{
			this.minutes = Math.Max(1, minutes);
			this.rowTicks = Math.Max(1, rowTicks);
			this.minVolume = Math.Max(1, minVolume);
			this.minDelta = Math.Max(0, minDelta);
		}

		public int Minutes { get { return minutes; } }
		public int RowTicks { get { return rowTicks; } }
		public long MinVolume { get { return minVolume; } }
		public long MinDelta { get { return minDelta; } }
		/// <summary>Todas las zonas ya cerradas, en orden de nacimiento. Quien lee desde otro hilo tiene que coordinar con quien llama a Add.</summary>
		public List<VolumeZone> Zones { get { return zones; } }
		public int LiveCount { get { return live.Count; } }
		public DateTime CurrentWindowClose { get { return windowClose; } }

		public void Add(DateTime ntTime, long priceTicks, long volume, BigSide side, bool realtime)
		{
			DateTime close = FootClock.CloseOf(ntTime, minutes);
			if (window == null || close > windowClose)
			{
				if (window != null) CloseWindow();
				window = new FootprintBar();
				windowClose = close;
				windowRt = false;
			}
			else if (close < windowClose)
				Backwards++;                      // la hora retrocedió: se suma en la ventana en curso
			window.Add(priceTicks, volume, side);
			if (realtime) windowRt = true;
		}

		/// <summary>
		/// Cierra la ventana en curso: primero avanza la vida de las zonas anteriores con su rango y después registra las zonas que
		/// nacen de ella. La llama Add al llegar un evento de una ventana posterior; las herramientas la llaman al final de un tramo.
		/// </summary>
		public void CloseWindow()
		{
			if (window == null || window.IsEmpty)
				return;
			long lo = window.LowTicks, hi = window.HighTicks;
			if (live.Count > 0)
			{
				var keep = new List<VolumeZone>(live.Count + 4);
				foreach (VolumeZone z in live)
				{
					bool touches = lo <= z.HighTicks && hi >= z.LowTicks;
					if (z.State == ZoneState.Cerca)
					{
						if (!touches)
						{
							z.State = ZoneState.Alejada;
							z.AwayClose = windowClose;
							z.AwaySide = lo > z.HighTicks ? 1 : -1;
							AwayCount++;
							Version++;
						}
						keep.Add(z);
					}
					else if (touches)
					{
						z.State = ZoneState.Probada;
						z.TestClose = windowClose;
						TestedCount++;
						Version++;
					}
					else
						keep.Add(z);
				}
				live = keep;
			}
			foreach (VolumeZone z in Find(window, windowClose, windowRt, false))
			{
				z.Number = zones.Count + 1;
				zones.Add(z);
				live.Add(z);
				Version++;
			}
			Windows++;
			LastWindowClose = windowClose;
			window = null;
		}

		/// <summary>Las zonas que saldrían de la ventana en curso si cerrara ahora. No se registran: sirven para dibujarlas mientras se forman.</summary>
		public List<VolumeZone> FormingZones()
		{
			return window == null || window.IsEmpty ? new List<VolumeZone>() : Find(window, windowClose, windowRt, true);
		}

		private List<VolumeZone> Find(FootprintBar w, DateTime close, bool rt, bool forming)
		{
			var found = new List<VolumeZone>();
			FootRows r = w.Rows(rowTicks, 0, 0);
			VolumeZone z = null;
			for (int k = 0; k < r.Count; k++)
			{
				long total = r.Total(k);
				if (total < minVolume || Math.Abs(r.Delta(k)) < minDelta)
				{
					z = null;
					continue;
				}
				if (z == null)
				{
					z = new VolumeZone { WindowClose = close, LowTicks = r.LowTicksOf(k), HasRealtime = rt, Forming = forming, State = ZoneState.Cerca };
					found.Add(z);
				}
				z.HighTicks = r.LowTicksOf(k) + rowTicks - 1;
				z.Rows++;
				z.Total += total;
				z.BidVolume += r.Bid[k];
				z.AskVolume += r.Ask[k];
				z.NeutralVolume += r.Neutral[k];
				if (total > z.MaxRow) z.MaxRow = total;
			}
			return found;
		}
	}

	/// <summary>Qué zonas quedan a la vista cuando se pide ver solo las más grandes (regla ZS-v0.1, arriba). No cambia ninguna zona.</summary>
	public static class ZoneSelect
	{
		public const string RuleVersion = "ZS-v0.1";

		/// <summary>
		/// Las que pueden quedar a la vista: las que el precio todavía no volvió a tocar y las probadas hace menos de 'keepMinutes'
		/// (contados hasta 'now', el cierre de la última ventana cerrada).
		/// </summary>
		public static List<VolumeZone> Candidates(IList<VolumeZone> zones, DateTime now, int keepMinutes)
		{
			var found = new List<VolumeZone>();
			long keep = Math.Max(0, keepMinutes) * TimeSpan.TicksPerMinute;
			for (int i = 0; i < zones.Count; i++)
			{
				VolumeZone z = zones[i];
				if (z.State != ZoneState.Probada || (now - z.TestClose).Ticks < keep)
					found.Add(z);
			}
			return found;
		}

		/// <summary>
		/// Hasta 'max' por sesión, las de más contratos. 'forming' (puede ser null) son las de la ventana en curso, que compiten igual.
		/// 'sessionOf' da la fecha operativa de una zona. Devuelve de la sesión más nueva a la más vieja y, dentro de cada una, de
		/// la más grande a la más chica.
		/// </summary>
		public static List<VolumeZone> Pick(IList<VolumeZone> candidates, IList<VolumeZone> forming, int max, Func<VolumeZone, DateTime> sessionOf)
		{
			var picked = new List<VolumeZone>();
			if (max <= 0)
				return picked;
			var bySession = new SortedDictionary<DateTime, List<VolumeZone>>();
			for (int pass = 0; pass < 2; pass++)
			{
				IList<VolumeZone> src = pass == 0 ? candidates : forming;
				if (src == null) continue;
				for (int i = 0; i < src.Count; i++)
				{
					DateTime key = sessionOf(src[i]);
					List<VolumeZone> g;
					if (!bySession.TryGetValue(key, out g)) { g = new List<VolumeZone>(); bySession[key] = g; }
					g.Add(src[i]);
				}
			}
			var sessions = new List<List<VolumeZone>>(bySession.Values);
			for (int s = sessions.Count - 1; s >= 0; s--)
			{
				List<VolumeZone> g = sessions[s];
				g.Sort(BiggerFirst);
				int first = picked.Count;
				foreach (VolumeZone z in g)
				{
					bool samePlace = false;
					if (z.State != ZoneState.Probada)
						for (int i = first; i < picked.Count && !samePlace; i++)
							samePlace = picked[i].State != ZoneState.Probada && z.LowTicks <= picked[i].HighTicks && z.HighTicks >= picked[i].LowTicks;
					if (samePlace) continue;
					picked.Add(z);
					if (picked.Count - first >= max) break;
				}
			}
			return picked;
		}

		private static int BiggerFirst(VolumeZone a, VolumeZone b)
		{
			if (a.Total != b.Total) return a.Total > b.Total ? -1 : 1;
			if (a.Forming != b.Forming) return a.Forming ? 1 : -1;
			if (a.Number != b.Number) return a.Number < b.Number ? -1 : 1;
			return a.LowTicks.CompareTo(b.LowTicks);
		}
	}

	public static class ZoneCsv
	{
		public const string Header = "n,cierre_nt,cierre_utc,trade_date,tramo,minimo,maximo,filas,contratos,ventas,compras,sin_lado,delta,predominio,fila_mayor,estado,"
			+ "alejada_nt,precio_quedo,probada_nt,minutos_hasta_probada,fuente";

		public static string StateCode(ZoneState s) { return s == ZoneState.Cerca ? "CERCA" : s == ZoneState.Alejada ? "ALEJADA" : "PROBADA"; }
		public static string SideCode(ZoneSide s) { return s == ZoneSide.Compras ? "COMPRAS" : s == ZoneSide.Ventas ? "VENTAS" : "PAREJA"; }

		/// <summary>Fecha operativa de una zona: la del instante anterior al cierre de su ventana (la misma que sale en trade_date).</summary>
		public static DateTime TradeDateOf(DateTime windowCloseNt, SessionClock clock, TimeZoneInfo ntTz)
		{
			bool amb, inv;
			return clock.Describe(TimeConv.ToUtc(windowCloseNt, ntTz, out amb, out inv).AddMilliseconds(-1)).TradeDate;
		}

		/// <summary>Una zona. Las columnas de la vida (estado, alejada, probada) son las del momento en que se escribe.</summary>
		public static string Format(VolumeZone z, SessionClock clock, TimeZoneInfo ntTz, double tickSize)
		{
			var ci = CultureInfo.InvariantCulture;
			bool amb, inv;
			DateTime utc = TimeConv.ToUtc(z.WindowClose, ntTz, out amb, out inv);
			SessionInfo s = clock.Describe(utc.AddMilliseconds(-1));      // el instante anterior al cierre, como en las velas
			string bucket = s.Segment != SessionSegment.Rth ? BigTradeDetector.BucketEth : (s.InInitialBalance ? BigTradeDetector.BucketOpening : BigTradeDetector.BucketRest);
			Func<long, string> px = t => (t * tickSize).ToString("0.########", ci);
			bool away = z.State != ZoneState.Cerca, tested = z.State == ZoneState.Probada;
			return string.Join(",", new[]
			{
				z.Number.ToString(ci), TimeConv.Iso(z.WindowClose), TimeConv.IsoUtc(utc), s.TradeDate.ToString("yyyy-MM-dd", ci), bucket, px(z.LowTicks), px(z.HighTicks), z.Rows.ToString(ci),
				z.Total.ToString(ci), z.BidVolume.ToString(ci), z.AskVolume.ToString(ci), z.NeutralVolume.ToString(ci), z.Delta.ToString(ci), SideCode(z.Side), z.MaxRow.ToString(ci),
				StateCode(z.State), away ? TimeConv.Iso(z.AwayClose) : string.Empty, away ? (z.AwaySide > 0 ? "ARRIBA" : "ABAJO") : string.Empty,
				tested ? TimeConv.Iso(z.TestClose) : string.Empty, tested ? ((long)Math.Round((z.TestClose - z.WindowClose).TotalMinutes)).ToString(ci) : string.Empty,
				z.HasRealtime ? "RT" : "HIST"
			});
		}
	}

	public static class FootClock
	{
		/// <summary>
		/// Hora de cierre de la vela de 'minutes' minutos que contiene un evento, con la regla de las velas de tiempo de NinjaTrader:
		/// un evento justo en el límite pertenece a la vela SIGUIENTE. Velas alineadas al reloj (vale para períodos que dividen la hora).
		/// Solo para las herramientas fuera de NinjaTrader: el indicador usa las velas reales de la gráfica.
		/// </summary>
		public static DateTime CloseOf(DateTime ntTime, int minutes)
		{
			long period = minutes * TimeSpan.TicksPerMinute;
			return new DateTime((ntTime.Ticks / period + 1) * period);
		}
	}

	public static class FootText
	{
		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");
		private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

		/// <summary>Celda: ventas x compras.</summary>
		public static string Cell(long bid, long ask)
		{
			return bid.ToString(Inv) + "x" + ask.ToString(Inv);
		}

		public static string Sigma(long total)
		{
			return "Σ " + total.ToString("#,##0", Ar);
		}

		public static string Delta(long delta)
		{
			return "Δ " + (delta > 0 ? "+" : delta < 0 ? "−" : "") + Math.Abs(delta).ToString("#,##0", Ar);
		}

		/// <summary>Cuántos ticks agrupar por fila para que entre un renglón de texto: el menor de la lista que alcanza la altura pedida.</summary>
		public static int AutoRowTicks(double pixelsPerTick, double neededPixels)
		{
			int[] steps = { 1, 2, 4, 5, 8, 10, 20, 40, 80, 100, 200, 400, 800 };
			if (!(pixelsPerTick > 0)) return steps[steps.Length - 1];
			foreach (int n in steps)
				if (n * pixelsPerTick >= neededPixels) return n;
			return steps[steps.Length - 1];
		}
	}

	public static class FootprintCsv
	{
		public const string Header = "cierre_nt,cierre_utc,trade_date,tramo,sigma,delta,ventas,compras,sin_lado,operaciones,minimo,maximo,niveles,niveles_con_volumen,poc,poc4,"
			+ "deseq1_compra,deseq1_venta,deseq4_compra,deseq4_venta,huella,fuente,volumen_vela";

		private static string P(long ticks, double tickSize)
		{
			return (ticks * tickSize).ToString("0.########", CultureInfo.InvariantCulture);
		}

		/// <summary>
		/// Una vela. closeNt = hora de cierre de la vela en la zona de NinjaTrader. barVolume = volumen de la vela según la serie de la
		/// gráfica (otro camino de datos), o negativo si no se conoce. Las columnas deseq* y poc4 son de control: filas de 1 y de 4 ticks
		/// con razón 3 y mínimo 10, siempre los mismos, para poder cruzar la agrupación y los desequilibrios con otra implementación.
		/// </summary>
		public static string Format(DateTime closeNt, FootprintBar b, SessionClock clock, TimeZoneInfo ntTz, double tickSize, long barVolume)
		{
			var ci = CultureInfo.InvariantCulture;
			bool amb, inv;
			DateTime utc = TimeConv.ToUtc(closeNt, ntTz, out amb, out inv);
			SessionInfo s = clock.Describe(utc.AddMilliseconds(-1));      // el instante anterior al cierre: la vela 09:30-09:31 es de la apertura
			string bucket = s.Segment != SessionSegment.Rth ? BigTradeDetector.BucketEth : (s.InInitialBalance ? BigTradeDetector.BucketOpening : BigTradeDetector.BucketRest);
			FootRows r1 = b.Rows(1, FootprintSeries.ControlRatio, FootprintSeries.ControlMinVolume), r4 = b.Rows(4, FootprintSeries.ControlRatio, FootprintSeries.ControlMinVolume);
			string poc4 = P(r4.LowTicksOf(r4.PocRow), tickSize);
			int a4 = r4.AskImbalances, b4 = r4.BidImbalances;
			return string.Join(",", new[]
			{
				TimeConv.Iso(closeNt), TimeConv.IsoUtc(utc), s.TradeDate.ToString("yyyy-MM-dd", ci), bucket, b.Total.ToString(ci), b.Delta.ToString(ci), b.BidVolume.ToString(ci),
				b.AskVolume.ToString(ci), b.NeutralVolume.ToString(ci), b.Trades.ToString(ci), P(b.LowTicks, tickSize), P(b.HighTicks, tickSize), b.Levels.ToString(ci),
				b.TradedLevels().ToString(ci), P(b.PocTicks(), tickSize), poc4, r1.AskImbalances.ToString(ci), r1.BidImbalances.ToString(ci), a4.ToString(ci), b4.ToString(ci),
				b.Checksum().ToString("x16", ci), b.HasRealtime ? "RT" : "HIST", barVolume < 0 ? string.Empty : barVolume.ToString(ci)
			});
		}
	}
}
