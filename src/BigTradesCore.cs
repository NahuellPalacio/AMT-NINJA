// MNQ AMT / BigTrades - núcleo puro (sin dependencias de NinjaTrader) del indicador MNQBigTrades.
// Usa PriceGrid, SessionClock y TimeConv de MnqAmtCore.cs (namespace MnqAmt.Core). Se compila dentro de NinjaTrader.Custom.dll
// y también en tools/BigTradesCheck.cs, que lo prueba fuera de NinjaTrader y lo cruza con tools/bigtrades.py.
// No contiene lógica de órdenes.
//
// Regla BIG-v0.1:
//   Big Trade = UN evento Last informado por el proveedor (un tick de la serie de 1 tick) con volumen >= umbral. No se suma
//   nada: veinte eventos de 1 contrato en el mismo precio y segundo no producen ninguna marca.
//   Identidad = posición del evento en la serie (índice). Cada índice se procesa una sola vez (recarga o paso de histórico a
//   vivo no duplican); dos eventos distintos con la misma hora, precio y volumen tienen índices distintos y dan dos marcas
//   (ocurrencia 1 y 2).
//   Lado = precio contra la cotización asociada al evento: >= ask -> ASK ; <= bid -> BID. En cualquier otro caso (falta, fuera
//   de la grilla, bid >= ask, dentro del spread, cotización sintética o, en vivo, distinta del flujo de nivel 1 observado) la
//   marca se conserva con lado INDETERMINADO: el tamaño sigue siendo información válida.
//
// Regla BIG-v0.2 (órdenes agrupadas; la v0.1 sigue disponible como "ejecución individual"):
//   En MNQ el 97 % de los eventos Last es de 1 contrato: una orden agresiva grande llega partida en decenas o cientos de eventos
//   seguidos. Una marca agrupada = eventos CONSECUTIVOS de la serie con el mismo lado (el que tendría cada uno como marca
//   individual) y cada uno a no más de 'pausa' ms del anterior. Se marca cuando la suma alcanza el umbral, y sigue sumando hasta
//   que llega un evento del otro lado, uno después de la pausa o un salto en la serie. De cada marca quedan: contratos, cantidad
//   de ejecuciones, primer y último evento (índices y horas), precio inicial, final, mínimo, máximo y medio (ponderado por
//   contratos, redondeado al tick), cantidad de precios distintos, mayor ejecución y forma:
//     BLOQUE = una sola ejecución · UN_PRECIO = varias ejecuciones en un único precio · BARRIDA = dos precios o más.
//   La pausa no se eligió por resultado: en el histórico los sellos de hora vienen redondeados a 4 ms y en vivo al milisegundo,
//   así que con pausas menores a 4 ms el vivo y el histórico agrupan distinto; a partir de ~20 ms la cantidad de marcas casi no
//   cambia (ver README, sección Big Trades, y evidencia\bigtrades_rafagas.txt).

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using MnqAmt.Core;

namespace MnqAmt.BigTrades
{
	public enum BigSide { Indeterminado = 0, Ask = 1, Bid = 2 }

	/// <summary>Por qué una marca quedó con el lado que tiene.</summary>
	public enum BigQuoteNote
	{
		Ok = 0,                 // cotización utilizable y el precio quedó en el ask o arriba / en el bid o abajo
		Ausente = 1,            // falta bid o ask (NaN, cero o negativo)
		Invalida = 2,           // bid, ask o precio fuera de la grilla de ticks
		CruzadaOBloqueada = 3,  // bid >= ask
		DentroDelSpread = 4,    // bid < precio < ask
		Sintetica = 5,          // casi todos los eventos recientes traen bid = last y ask = bid + 1 tick (sustitución de NinjaTrader)
		DiscrepaConFlujo = 6    // en vivo: el lado según la cotización asociada no coincide con el del flujo de nivel 1
	}

	/// <summary>Qué marca el indicador.</summary>
	public enum BigMarkMode
	{
		OrdenesAgrupadas = 0,       // BIG-v0.2: ejecuciones seguidas del mismo lado, sumadas
		EjecucionIndividual = 1     // BIG-v0.1: un evento Last por marca
	}

	/// <summary>Forma de una marca. Es descriptiva: no usa ningún parámetro.</summary>
	public enum BigKind
	{
		Individual = 0,             // marca de un evento (BIG-v0.1)
		Bloque = 1,                 // agrupada, una sola ejecución
		UnPrecio = 2,               // agrupada, varias ejecuciones en un único precio
		Barrida = 3                 // agrupada, dos precios o más
	}

	public static class BigSideRule
	{
		/// <summary>Lado de un precio contra una cotización: en el ask o arriba, en el bid o abajo, o indeterminado con su motivo.</summary>
		public static BigSide Classify(double price, double bid, double ask, double tickSize, out BigQuoteNote note)
		{
			if (double.IsNaN(bid) || double.IsNaN(ask) || double.IsInfinity(bid) || double.IsInfinity(ask) || bid <= 0 || ask <= 0)
			{
				note = BigQuoteNote.Ausente;
				return BigSide.Indeterminado;
			}
			if (!PriceGrid.IsValidPrice(bid, tickSize) || !PriceGrid.IsValidPrice(ask, tickSize) || !PriceGrid.IsValidPrice(price, tickSize))
			{
				note = BigQuoteNote.Invalida;
				return BigSide.Indeterminado;
			}
			long b = PriceGrid.ToTicks(bid, tickSize), a = PriceGrid.ToTicks(ask, tickSize), p = PriceGrid.ToTicks(price, tickSize);
			if (b >= a)
			{
				note = BigQuoteNote.CruzadaOBloqueada;
				return BigSide.Indeterminado;
			}
			if (p >= a) { note = BigQuoteNote.Ok; return BigSide.Ask; }
			if (p <= b) { note = BigQuoteNote.Ok; return BigSide.Bid; }
			note = BigQuoteNote.DentroDelSpread;
			return BigSide.Indeterminado;
		}

		/// <summary>La cotización existe, está en la grilla y no está cruzada: sirve para ubicar el precio (aunque quede adentro del spread).</summary>
		public static bool Usable(BigQuoteNote note)
		{
			return note == BigQuoteNote.Ok || note == BigQuoteNote.DentroDelSpread;
		}
	}

	/// <summary>
	/// Detecta la firma documentada por NinjaTrader cuando el proveedor no trae bid/ask con el Last: bid = last y ask = bid + 1 tick
	/// en TODOS los eventos. En datos reales de MNQ esa firma aparece en menos del 5 % de los eventos (ventas reales al bid con un
	/// tick de spread); acá se considera sintética la cotización si la tienen 98 % o más de los últimos 500 eventos con cotización.
	/// </summary>
	public sealed class SyntheticQuoteWindow
	{
		public const int Size = 500;
		public const int ThresholdPercent = 98;
		private readonly bool[] ring = new bool[Size];
		private int filled, pos, hits;
		public long Observed, Pattern;

		public void Observe(double price, double bid, double ask, double tickSize)
		{
			if (!PriceGrid.IsValidPrice(price, tickSize) || !PriceGrid.IsValidPrice(bid, tickSize) || !PriceGrid.IsValidPrice(ask, tickSize))
				return;
			long p = PriceGrid.ToTicks(price, tickSize), b = PriceGrid.ToTicks(bid, tickSize), a = PriceGrid.ToTicks(ask, tickSize);
			bool hit = b == p && a == b + 1;
			Observed++;
			if (hit) Pattern++;
			if (filled == Size)
			{
				if (ring[pos]) hits--;
			}
			else
				filled++;
			ring[pos] = hit;
			if (hit) hits++;
			pos = (pos + 1) % Size;
		}

		public bool IsSynthetic { get { return filled == Size && hits * 100 >= ThresholdPercent * Size; } }
	}

	/// <summary>Un evento Last tal como llega de la serie de 1 tick (o de una captura, en las pruebas).</summary>
	public struct BigTick
	{
		public long SeriesIndex;
		public DateTime NtTime;          // hora del evento en la zona horaria configurada en NinjaTrader
		public double Price;
		public long Volume;
		public double Bid, Ask;          // cotización asociada al evento (NaN o 0 si no hay)
		public string Source;            // HIST_TICKBAR, HIST_TICKREPLAY, TRANSITION, RT_LIVE, RT_PLAYBACK
		public bool HasStream;           // en vivo: hay una cotización vigente del flujo de nivel 1
		public double StreamBid, StreamAsk;
	}

	/// <summary>Una marca (burbuja): el evento exacto que la originó.</summary>
	public sealed class BigTrade
	{
		public int Number;               // n.º de marca en esta carga
		public int DayNumber;            // n.º dentro de su fecha operativa (el "#n" de la gráfica)
		public long SeriesIndex;
		public DateTime NtTime, Utc, Ny, TradeDate;
		public string Bucket;            // APERTURA (09:30–10:30 ET), RESTO_RTH (10:30–16:00 ET), ETH
		public double Price;
		public long PriceTicks;
		public long Volume;
		public double Bid, Ask;          // cotización asociada (NaN si falta)
		public double StreamBid, StreamAsk;   // flujo de nivel 1 en vivo (NaN si no hay)
		public BigSide Side;
		public BigQuoteNote Note;
		public string QuoteSource;       // ASOCIADA, FLUJO_L1 o NINGUNA
		public string Source;
		public int Occurrence;           // 1 = primer evento con esta hora, precio y volumen; 2 = otro evento idéntico; ...
		public long Threshold;
		public int BarIndexCache = -1;   // solo para el dibujo

		// Marca agrupada (BIG-v0.2). En una individual: Events = 1, LastSeriesIndex = SeriesIndex y todos los precios = Price.
		// En una agrupada, Price/PriceTicks son el precio medio ponderado por contratos, redondeado al tick; NtTime, Utc, Ny,
		// TradeDate, Bucket, Bid/Ask y Source son los del PRIMER evento.
		public long LastSeriesIndex;
		public int Events = 1;
		public DateTime EndNtTime;
		public double FirstPrice, LastPrice, LowPrice, HighPrice;
		public long LowTicks, HighTicks;
		public int Levels = 1;           // precios distintos negociados
		public long MaxEvent;            // mayor ejecución individual
		public BigKind Kind;
		public bool Open;                // sigue sumando (el próximo evento todavía puede pertenecerle)
		public int PauseMs = -1;         // -1 = marca individual
	}

	public sealed class BigDayStats
	{
		public int Total, Ask, Bid, Neutral, Opening, RestRth, Eth;
		public long MaxVolume;
		public long AskVolume, BidVolume, NeutralVolume;   // contratos en las marcas, por lado
	}

	/// <summary>
	/// Recibe TODOS los eventos de la serie en orden de índice y devuelve una marca cuando el volumen del evento alcanza el umbral.
	/// Es la misma clase la que usa el indicador en NinjaTrader y la que se prueba con capturas fuera de NinjaTrader.
	/// </summary>
	public sealed class BigTradeDetector
	{
		public const string RuleVersion = "BIG-v0.1";
		public const string GroupedRuleVersion = "BIG-v0.2";
		public const string BucketOpening = "APERTURA", BucketRest = "RESTO_RTH", BucketEth = "ETH";

		private readonly long threshold;
		private readonly double tickSize;
		private readonly SessionClock clock;
		private readonly TimeZoneInfo ntTz;
		private readonly int pauseMs;                  // < 0: marcas individuales (BIG-v0.1)
		private readonly long pauseTicks;

		// Grupo en curso (solo con pausa >= 0). La marca (gMark) se crea recién cuando la suma alcanza el umbral.
		private bool gActive;
		private BigSide gSide;
		private BigQuoteNote gNote;
		private string gQuoteSource, gSource;
		private long gFirstIndex, gLastIndex, gVolume, gSumPv, gFirstTicks, gLastTicks, gLowTicks, gHighTicks, gMaxEvent;
		private int gEvents, gLevelCount;
		private DateTime gFirstTime, gLastTime;
		private double gBid, gAsk, gStreamBid, gStreamAsk;
		private readonly HashSet<long> gLevels = new HashSet<long>();
		private BigTrade gMark, closed;
		private readonly Dictionary<Tuple<long, long, long>, int> occurrences = new Dictionary<Tuple<long, long, long>, int>();
		private readonly SortedDictionary<DateTime, BigDayStats> days = new SortedDictionary<DateTime, BigDayStats>();
		private long lastIndex = -1;

		public readonly SyntheticQuoteWindow Synthetic = new SyntheticQuoteWindow();
		public long Events, HistEvents, RtEvents, InvalidEvents, Repeated, IndexGaps, SkippedHistory;
		public long RtChecked, RtAgree, RtFallbackToStream;
		public int Marks, SyntheticMarks, DiscrepancyMarks;
		public DateTime FirstTime = DateTime.MinValue, LastTime = DateTime.MinValue, LastHistTime = DateTime.MinValue, FirstRtTime = DateTime.MinValue;

		/// <param name="pauseMs">Negativo: una marca por evento Last (BIG-v0.1). Cero o más: órdenes agrupadas (BIG-v0.2) con esa pausa máxima entre eventos.</param>
		public BigTradeDetector(long threshold, double tickSize, SessionClock clock, TimeZoneInfo ntTz, int pauseMs = -1)
		{
			if (clock == null) throw new ArgumentNullException("clock");
			if (ntTz == null) throw new ArgumentNullException("ntTz");
			this.threshold = threshold < 1 ? 1 : threshold;
			this.tickSize = tickSize;
			this.clock = clock;
			this.ntTz = ntTz;
			this.pauseMs = pauseMs < 0 ? -1 : pauseMs;
			pauseTicks = pauseMs < 0 ? -1 : pauseMs * TimeSpan.TicksPerMillisecond;
		}

		public long Threshold { get { return threshold; } }
		public long LastIndex { get { return lastIndex; } }
		public bool Grouped { get { return pauseMs >= 0; } }
		public int PauseMs { get { return pauseMs; } }
		public string Rule { get { return Grouped ? GroupedRuleVersion : RuleVersion; } }
		/// <summary>Marca agrupada que todavía puede seguir sumando (null si no hay ninguna abierta que haya alcanzado el umbral).</summary>
		public BigTrade OpenMark { get { return gMark; } }
		public IEnumerable<KeyValuePair<DateTime, BigDayStats>> Days { get { return days; } }

		public BigDayStats DayOf(DateTime tradeDate)
		{
			BigDayStats s;
			return days.TryGetValue(tradeDate.Date, out s) ? s : null;
		}

		public static bool IsRealtime(string source)
		{
			return source != null && source.StartsWith("RT_", StringComparison.Ordinal);
		}

		/// <summary>Histórico desactivado: los eventos hasta ese índice no se miran, pero tampoco podrán procesarse después.</summary>
		public void SkipTo(long seriesIndex)
		{
			if (seriesIndex > lastIndex)
			{
				SkippedHistory += seriesIndex - lastIndex;
				lastIndex = seriesIndex;
				CloseGroup();                // lo que venga después no es consecutivo con lo anterior
			}
		}

		/// <summary>
		/// Marca que quedó CERRADA en la última llamada a Add (ya no cambia): es el momento de escribirla en un registro. Una marca
		/// individual se cierra en la misma llamada que la crea; una agrupada, cuando llega el primer evento que ya no le pertenece.
		/// Devuelve null si no se cerró ninguna; hay que pedirla después de cada Add (cada llamada cierra a lo sumo una).
		/// </summary>
		public BigTrade TakeClosed()
		{
			BigTrade c = closed;
			closed = null;
			return c;
		}

		/// <summary>Fin de los datos (herramientas fuera de NinjaTrader): cierra el grupo en curso y devuelve su marca, si la tenía.</summary>
		public BigTrade Flush()
		{
			CloseGroup();
			return TakeClosed();
		}

		/// <summary>Procesa un evento. Devuelve la marca si es un Big Trade; null si no lo es, si es inválido o si ese índice ya se procesó.</summary>
		public BigTrade Add(BigTick t)
		{
			// Identidad: el índice de la serie. Nunca se procesa dos veces el mismo (ni uno anterior).
			if (t.SeriesIndex <= lastIndex)
			{
				Repeated++;
				return null;
			}
			bool gap = lastIndex >= 0 && t.SeriesIndex != lastIndex + 1;
			if (gap)
				IndexGaps += t.SeriesIndex - lastIndex - 1;
			lastIndex = t.SeriesIndex;

			bool rt = IsRealtime(t.Source);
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
			if (t.Volume <= 0 || !PriceGrid.IsValidPrice(t.Price, tickSize))
			{
				InvalidEvents++;
				return null;
			}

			BigQuoteNote noteA, noteS = BigQuoteNote.Ausente;
			BigSide sideA = BigSideRule.Classify(t.Price, t.Bid, t.Ask, tickSize, out noteA);
			Synthetic.Observe(t.Price, t.Bid, t.Ask, tickSize);
			BigSide sideS = BigSide.Indeterminado;
			bool stream = rt && t.HasStream;
			if (stream)
			{
				sideS = BigSideRule.Classify(t.Price, t.StreamBid, t.StreamAsk, tickSize, out noteS);
				// Control continuo de la cotización asociada contra el flujo observado, con todos los eventos (no solo los grandes).
				if (BigSideRule.Usable(noteA) && BigSideRule.Usable(noteS))
				{
					RtChecked++;
					if (sideA == sideS) RtAgree++;
				}
			}
			BigQuoteNote note;
			string quoteSource;
			if (pauseMs >= 0)
			{
				BigSide gs = Resolve(sideA, noteA, stream, sideS, noteS, out note, out quoteSource);
				return AddToGroup(ref t, gap, gs, note, quoteSource, noteA != BigQuoteNote.Ausente, stream && noteS != BigQuoteNote.Ausente);
			}
			if (t.Volume < threshold)
				return null;

			var m = new BigTrade
			{
				SeriesIndex = t.SeriesIndex, NtTime = t.NtTime, Price = t.Price, PriceTicks = PriceGrid.ToTicks(t.Price, tickSize), Volume = t.Volume,
				Bid = double.NaN, Ask = double.NaN, StreamBid = double.NaN, StreamAsk = double.NaN, Source = t.Source ?? string.Empty, Threshold = threshold
			};
			if (noteA != BigQuoteNote.Ausente) { m.Bid = t.Bid; m.Ask = t.Ask; }
			if (stream && noteS != BigQuoteNote.Ausente) { m.StreamBid = t.StreamBid; m.StreamAsk = t.StreamAsk; }
			m.Side = Resolve(sideA, noteA, stream, sideS, noteS, out note, out quoteSource);
			m.Note = note;
			m.QuoteSource = quoteSource;
			m.LastSeriesIndex = m.SeriesIndex;
			m.EndNtTime = m.NtTime;
			m.FirstPrice = m.LastPrice = m.LowPrice = m.HighPrice = m.Price;
			m.LowTicks = m.HighTicks = m.PriceTicks;
			m.MaxEvent = m.Volume;
			m.Kind = BigKind.Individual;
			m.Occurrence = NextOccurrence(m);
			Register(m);
			closed = m;
			return m;
		}

		/// <summary>
		/// Lado de un evento, con su motivo y de qué cotización salió. Es el mismo para una marca individual y para decidir si un
		/// evento sigue perteneciendo a un grupo.
		/// </summary>
		private BigSide Resolve(BigSide sideA, BigQuoteNote noteA, bool stream, BigSide sideS, BigQuoteNote noteS, out BigQuoteNote note, out string quoteSource)
		{
			if (BigSideRule.Usable(noteA))
			{
				quoteSource = "ASOCIADA";
				if (Synthetic.IsSynthetic) { note = BigQuoteNote.Sintetica; return BigSide.Indeterminado; }
				if (stream && BigSideRule.Usable(noteS) && sideS != sideA) { note = BigQuoteNote.DiscrepaConFlujo; return BigSide.Indeterminado; }
				note = noteA;
				return sideA;
			}
			if ((noteA == BigQuoteNote.Ausente || noteA == BigQuoteNote.Invalida) && stream && noteS == BigQuoteNote.Ok)
			{
				// Solo en vivo: el evento llegó sin cotización asociada utilizable y el flujo de nivel 1 sí permite ubicarlo.
				quoteSource = "FLUJO_L1";
				note = BigQuoteNote.Ok;
				return sideS;
			}
			quoteSource = noteA == BigQuoteNote.Ausente ? "NINGUNA" : "ASOCIADA";
			note = noteA;
			return BigSide.Indeterminado;
		}

		private int NextOccurrence(BigTrade m)
		{
			var key = Tuple.Create(m.NtTime.Ticks, m.PriceTicks, m.Volume);
			int occ;
			occurrences.TryGetValue(key, out occ);
			occurrences[key] = ++occ;
			return occ;
		}

		/// <summary>Hora, tramo, numeración y resumen del día de una marca nueva (con su hora, lado y volumen ya puestos).</summary>
		private void Register(BigTrade m)
		{
			if (m.Note == BigQuoteNote.Sintetica) SyntheticMarks++;
			else if (m.Note == BigQuoteNote.DiscrepaConFlujo) DiscrepancyMarks++;
			if (m.QuoteSource == "FLUJO_L1") RtFallbackToStream++;

			bool amb, inv;
			m.Utc = TimeConv.ToUtc(m.NtTime, ntTz, out amb, out inv);
			SessionInfo s = clock.Describe(m.Utc);
			m.Ny = s.NyLocal;
			m.TradeDate = s.TradeDate;
			m.Bucket = s.Segment != SessionSegment.Rth ? BucketEth : (s.InInitialBalance ? BucketOpening : BucketRest);

			BigDayStats d;
			if (!days.TryGetValue(m.TradeDate, out d))
			{
				d = new BigDayStats();
				days[m.TradeDate] = d;
			}
			d.Total++;
			if (m.Side == BigSide.Ask) { d.Ask++; d.AskVolume += m.Volume; }
			else if (m.Side == BigSide.Bid) { d.Bid++; d.BidVolume += m.Volume; }
			else { d.Neutral++; d.NeutralVolume += m.Volume; }
			if (m.Bucket == BucketOpening) d.Opening++; else if (m.Bucket == BucketRest) d.RestRth++; else d.Eth++;
			if (m.Volume > d.MaxVolume) d.MaxVolume = m.Volume;
			m.DayNumber = d.Total;
			m.Number = ++Marks;
		}

		// ------------------------------------------------------------------------------------------ órdenes agrupadas (BIG-v0.2)
		private BigTrade AddToGroup(ref BigTick t, bool gap, BigSide side, BigQuoteNote note, string quoteSource, bool hasQuote, bool hasStream)
		{
			long pt = PriceGrid.ToTicks(t.Price, tickSize);
			bool cont = false;
			if (gActive && !gap && side == gSide)
			{
				// Mismo grupo si no pasó más que la pausa desde el evento anterior (un sello apenas anterior también vale).
				long dt = (t.NtTime - gLastTime).Ticks;
				cont = dt <= pauseTicks && dt >= -pauseTicks;
			}
			if (!cont)
			{
				CloseGroup();
				gActive = true;
				gSide = side;
				gNote = note;
				gQuoteSource = quoteSource;
				gSource = t.Source ?? string.Empty;
				gFirstIndex = t.SeriesIndex;
				gFirstTime = t.NtTime;
				gVolume = gSumPv = gMaxEvent = 0;
				gEvents = 0;
				gLevelCount = 1;
				gFirstTicks = gLowTicks = gHighTicks = pt;
				gBid = hasQuote ? t.Bid : double.NaN;
				gAsk = hasQuote ? t.Ask : double.NaN;
				gStreamBid = hasStream ? t.StreamBid : double.NaN;
				gStreamAsk = hasStream ? t.StreamAsk : double.NaN;
			}
			gLastIndex = t.SeriesIndex;
			gLastTime = t.NtTime;
			gLastTicks = pt;
			gVolume += t.Volume;
			gSumPv += pt * t.Volume;
			gEvents++;
			if (t.Volume > gMaxEvent) gMaxEvent = t.Volume;
			if (pt < gLowTicks) gLowTicks = pt;
			if (pt > gHighTicks) gHighTicks = pt;
			if (gLevelCount == 1)
			{
				if (pt != gFirstTicks)
				{
					gLevels.Clear();
					gLevels.Add(gFirstTicks);
					gLevels.Add(pt);
					gLevelCount = 2;
				}
			}
			else if (gLevels.Add(pt))
				gLevelCount++;

			if (gMark == null)
			{
				if (gVolume < threshold)
					return null;
				var m = new BigTrade
				{
					SeriesIndex = gFirstIndex, NtTime = gFirstTime, Bid = gBid, Ask = gAsk, StreamBid = gStreamBid, StreamAsk = gStreamAsk, Source = gSource,
					Threshold = threshold, Side = gSide, Note = gNote, QuoteSource = gQuoteSource, PauseMs = pauseMs, Open = true, Occurrence = 1
				};
				FillGroup(m);
				Register(m);
				gMark = m;
				return m;
			}
			// Ya estaba marcada: sigue sumando.
			FillGroup(gMark);
			BigDayStats d;
			if (days.TryGetValue(gMark.TradeDate, out d))
			{
				if (gSide == BigSide.Ask) d.AskVolume += t.Volume; else if (gSide == BigSide.Bid) d.BidVolume += t.Volume; else d.NeutralVolume += t.Volume;
				if (gVolume > d.MaxVolume) d.MaxVolume = gVolume;
			}
			return null;
		}

		private void FillGroup(BigTrade m)
		{
			m.LastSeriesIndex = gLastIndex;
			m.EndNtTime = gLastTime;
			m.Events = gEvents;
			m.Volume = gVolume;
			m.PriceTicks = (2 * gSumPv + gVolume) / (2 * gVolume);          // precio medio ponderado, redondeado al tick (la mitad, hacia arriba)
			m.Price = m.PriceTicks * tickSize;
			m.FirstPrice = gFirstTicks * tickSize;
			m.LastPrice = gLastTicks * tickSize;
			m.LowTicks = gLowTicks;
			m.HighTicks = gHighTicks;
			m.LowPrice = gLowTicks * tickSize;
			m.HighPrice = gHighTicks * tickSize;
			m.Levels = gLevelCount;
			m.MaxEvent = gMaxEvent;
			m.Kind = gEvents == 1 ? BigKind.Bloque : (gLevelCount == 1 ? BigKind.UnPrecio : BigKind.Barrida);
		}

		private void CloseGroup()
		{
			if (gActive && gMark != null)
			{
				gMark.Open = false;
				gMark.Occurrence = NextOccurrence(gMark);
				closed = gMark;
			}
			gActive = false;
			gMark = null;
		}
	}

	public static class BigBubble
	{
		/// <summary>
		/// Radio en píxeles: el ÁREA es proporcional a los contratos (radio = mínimo × √(volumen / umbral)), con el mínimo en el
		/// umbral y un tope. El tope se alcanza en umbral × (máximo / mínimo)².
		/// </summary>
		public static float Radius(long volume, long threshold, float minPx, float maxPx)
		{
			if (minPx < 1f) minPx = 1f;
			if (maxPx < minPx) maxPx = minPx;
			if (threshold < 1) threshold = 1;
			if (volume <= threshold) return minPx;
			double r = minPx * Math.Sqrt((double)volume / threshold);
			return r >= maxPx ? maxPx : (float)r;
		}

		/// <summary>Desplazamiento horizontal (en pasos) de la j-ésima burbuja que cae en la misma vela y el mismo precio: 0, +1, -1, +2, -2…</summary>
		public static int StackOffset(int j)
		{
			if (j <= 0) return 0;
			return (j % 2 == 1) ? (j + 1) / 2 : -(j / 2);
		}
	}

	public static class BigCoverage
	{
		/// <summary>
		/// Segundos de mercado abierto (horario nominal) entre dos instantes UTC. Sirve para medir el hueco entre el último tick
		/// histórico y el primero en vivo sin contar la pausa diaria ni el fin de semana. Tramos de más de 2 minutos se miden de a minuto.
		/// </summary>
		public static double OpenSecondsBetween(SessionClock clock, DateTime fromUtc, DateTime toUtc)
		{
			if (toUtc <= fromUtc) return 0;
			if ((toUtc - fromUtc).TotalMinutes <= 2)
				return clock.Describe(fromUtc).NominalClosed || clock.Describe(toUtc).NominalClosed ? 0 : (toUtc - fromUtc).TotalSeconds;
			double open = 0;
			DateTime m = new DateTime(fromUtc.Ticks - fromUtc.Ticks % TimeSpan.TicksPerMinute, DateTimeKind.Utc).AddMinutes(1);
			int guard = 0;
			for (; m < toUtc && guard < 20000; m = m.AddMinutes(1), guard++)
				if (!clock.Describe(m).NominalClosed) open += 60;
			return open;
		}
	}

	public static class BigText
	{
		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");
		private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

		public static string SideName(BigSide s)
		{
			return s == BigSide.Ask ? "al ask o arriba" : s == BigSide.Bid ? "al bid o abajo" : "lado indeterminado";
		}

		public static string SideCode(BigSide s)
		{
			return s == BigSide.Ask ? "ASK" : s == BigSide.Bid ? "BID" : "INDETERMINADO";
		}

		public static string NoteCode(BigQuoteNote n)
		{
			switch (n)
			{
				case BigQuoteNote.Ok: return "OK";
				case BigQuoteNote.Ausente: return "SIN_BIDASK";
				case BigQuoteNote.Invalida: return "BIDASK_INVALIDO";
				case BigQuoteNote.CruzadaOBloqueada: return "BIDASK_CRUZADO";
				case BigQuoteNote.DentroDelSpread: return "DENTRO_DEL_SPREAD";
				case BigQuoteNote.Sintetica: return "BIDASK_SINTETICO";
				default: return "DISCREPA_CON_FLUJO";
			}
		}

		public static string NoteName(BigQuoteNote n)
		{
			switch (n)
			{
				case BigQuoteNote.Ok: return "";
				case BigQuoteNote.Ausente: return "sin bid/ask";
				case BigQuoteNote.Invalida: return "bid/ask inválido";
				case BigQuoteNote.CruzadaOBloqueada: return "bid/ask cruzado o bloqueado";
				case BigQuoteNote.DentroDelSpread: return "dentro del spread";
				case BigQuoteNote.Sintetica: return "bid/ask sintético";
				default: return "el bid/ask asociado no coincide con el flujo";
			}
		}

		public static string SourceName(string source)
		{
			switch (source)
			{
				case "RT_LIVE": return "en vivo";
				case "RT_PLAYBACK": return "Market Replay";
				case "TRANSITION": return "transición";
				default: return "histórico";
			}
		}

		private static string Px(double v) { return double.IsNaN(v) ? "—" : v.ToString("#,##0.00", Ar); }

		public static string KindCode(BigKind k)
		{
			return k == BigKind.Bloque ? "BLOQUE" : k == BigKind.UnPrecio ? "UN_PRECIO" : k == BigKind.Barrida ? "BARRIDA" : "INDIVIDUAL";
		}

		/// <summary>
		/// Etiqueta corta de una marca agrupada, para dibujar junto al número: ▲12 / ▼12 = barrió 12 precios (hacia arriba si fue
		/// al ask, hacia abajo si fue al bid) · ×93 = 93 ejecuciones en un único precio · ■ = una sola ejecución. Vacía en una individual.
		/// </summary>
		public static string Tag(BigTrade m)
		{
			switch (m.Kind)
			{
				case BigKind.Barrida: return (m.Side == BigSide.Ask ? "▲" : m.Side == BigSide.Bid ? "▼" : "↕") + m.Levels.ToString(Inv);
				case BigKind.UnPrecio: return "×" + m.Events.ToString(Inv);
				case BigKind.Bloque: return "■";
				default: return string.Empty;
			}
		}

		private static string Ms(BigTrade m)
		{
			double ms = (m.EndNtTime - m.NtTime).TotalMilliseconds;
			return ms.ToString("0", Inv) + " ms";
		}

		/// <summary>Detalle de una marca agrupada: qué fue, por dónde pasó y cómo encontrar sus eventos en una captura.</summary>
		private static string GroupDetail(BigTrade m)
		{
			var sb = new StringBuilder();
			sb.Append("#" + m.DayNumber.ToString(Inv) + " · " + m.Ny.ToString("dd/MM HH:mm:ss.fff", Inv) + " ET · " + m.Volume.ToString(Inv) + " contratos en "
				+ m.Events.ToString(Inv) + (m.Events == 1 ? " ejecución" : " ejecuciones") + " · " + SideName(m.Side));
			string note = NoteName(m.Note);
			if (note.Length > 0) sb.Append(" (" + note + ")");
			if (m.Open) sb.Append(" · sigue sumando");
			if (m.Occurrence > 1) sb.Append(" · marca idéntica n.º " + m.Occurrence.ToString(Inv));
			if (m.Kind == BigKind.Barrida)
			{
				double move = m.LastPrice - m.FirstPrice;
				sb.Append("\nbarrió " + m.Levels.ToString(Inv) + " precios: " + Px(m.FirstPrice) + " → " + Px(m.LastPrice) + " (" + (move > 0 ? "+" : move < 0 ? "−" : "")
					+ Math.Abs(move).ToString("#,##0.00", Ar) + ") en " + Ms(m));
				if (m.LowPrice < Math.Min(m.FirstPrice, m.LastPrice) || m.HighPrice > Math.Max(m.FirstPrice, m.LastPrice))
					sb.Append(" · rango " + Px(m.LowPrice) + "–" + Px(m.HighPrice));
				sb.Append(" · precio medio " + Px(m.Price) + " · mayor ejecución " + m.MaxEvent.ToString(Inv));
			}
			else if (m.Kind == BigKind.UnPrecio)
				sb.Append("\ntodo en " + Px(m.Price) + ", sin mover el precio, en " + Ms(m) + " · mayor ejecución " + m.MaxEvent.ToString(Inv));
			else
				sb.Append("\nuna sola ejecución en " + Px(m.Price));
			sb.Append("\nal empezar: bid " + Px(m.Bid) + " / ask " + Px(m.Ask));
			if (!double.IsNaN(m.StreamBid) || !double.IsNaN(m.StreamAsk)) sb.Append(" · flujo " + Px(m.StreamBid) + " / " + Px(m.StreamAsk));
			sb.Append(" · " + SourceName(m.Source));
			sb.Append("\nutc " + TimeConv.IsoUtc(m.Utc) + " · eventos " + m.SeriesIndex.ToString(Inv) + "–" + m.LastSeriesIndex.ToString(Inv) + " de la serie · volumen "
				+ m.Volume.ToString(Inv));
			return sb.ToString();
		}

		/// <summary>Detalle del evento que originó una burbuja (al señalarla): dos renglones para leer y uno para buscarlo en una captura.</summary>
		public static string Detail(BigTrade m)
		{
			if (m.Kind != BigKind.Individual)
				return GroupDetail(m);
			var sb = new StringBuilder();
			sb.Append("#" + m.DayNumber.ToString(Inv) + " · " + m.Ny.ToString("dd/MM HH:mm:ss.fff", Inv) + " ET · " + Px(m.Price) + " · "
				+ m.Volume.ToString(Inv) + (m.Volume == 1 ? " contrato" : " contratos"));
			if (m.Occurrence > 1) sb.Append(" · evento idéntico n.º " + m.Occurrence.ToString(Inv));
			sb.Append("\n" + SideName(m.Side));
			string note = NoteName(m.Note);
			if (note.Length > 0) sb.Append(" (" + note + ")");
			sb.Append(" · bid " + Px(m.Bid) + " / ask " + Px(m.Ask));
			if (!double.IsNaN(m.StreamBid) || !double.IsNaN(m.StreamAsk)) sb.Append(" · flujo " + Px(m.StreamBid) + " / " + Px(m.StreamAsk));
			sb.Append(" · " + SourceName(m.Source));
			sb.Append("\nutc " + TimeConv.IsoUtc(m.Utc) + " · precio " + m.Price.ToString("0.########", Inv) + " · volumen " + m.Volume.ToString(Inv));
			return sb.ToString();
		}

		/// <summary>Renglón del panel: marcas del día mostrado.</summary>
		public static string DayLine(long threshold, DateTime tradeDate, BigDayStats d)
		{
			string head = "BigTrades ≥" + threshold.ToString(Inv) + " · " + tradeDate.ToString("dd/MM", Inv) + ": ";
			if (d == null || d.Total == 0)
				return head + "sin marcas";
			return head + d.Total.ToString(Inv) + " (ask " + d.Ask.ToString(Inv) + " · bid " + d.Bid.ToString(Inv) + " · s/lado " + d.Neutral.ToString(Inv)
				+ ") · apertura " + d.Opening.ToString(Inv) + " · máx " + d.MaxVolume.ToString(Inv);
		}

		/// <summary>Renglones del panel con órdenes agrupadas: cuántas hubo y cuántos contratos sumaron de cada lado.</summary>
		public static string GroupedDayLines(long threshold, DateTime tradeDate, BigDayStats d)
		{
			string head = "Órdenes ≥" + threshold.ToString(Inv) + " · " + tradeDate.ToString("dd/MM", Inv) + ": ";
			if (d == null || d.Total == 0)
				return head + "sin marcas";
			long net = d.AskVolume - d.BidVolume;
			return head + d.Total.ToString(Inv) + " · apertura " + d.Opening.ToString(Inv) + " · máx " + d.MaxVolume.ToString("#,##0", Ar)
				+ "\nal ask " + d.Ask.ToString(Inv) + " (" + d.AskVolume.ToString("#,##0", Ar) + " contratos) · al bid " + d.Bid.ToString(Inv) + " (" + d.BidVolume.ToString("#,##0", Ar)
				+ ")" + (d.Neutral > 0 ? " · s/lado " + d.Neutral.ToString(Inv) + " (" + d.NeutralVolume.ToString("#,##0", Ar) + ")" : "")
				+ " · neto " + (net > 0 ? "+" : net < 0 ? "−" : "") + Math.Abs(net).ToString("#,##0", Ar);
		}
	}

	/// <summary>
	/// Candado del registro de marcas: un archivo abierto en exclusiva mientras la instancia vive (se borra solo al soltarlo).
	/// Lo consigue una sola instancia por instrumento y umbral; las demás no escriben el registro. Si quien lo tiene se quita
	/// (o NinjaTrader se cierra), el sistema lo libera y otra instancia puede tomarlo.
	/// </summary>
	public sealed class BigLogLock : IDisposable
	{
		private FileStream stream;

		public bool Held { get { return stream != null; } }

		/// <summary>true si ya lo tenía o lo consiguió ahora; false si lo tiene otro.</summary>
		public bool TryAcquire(string path)
		{
			if (stream != null)
				return true;
			try
			{
				stream = new FileStream(path, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None, 1, FileOptions.DeleteOnClose);
				return true;
			}
			catch (IOException) { }
			catch (UnauthorizedAccessException) { }
			return false;
		}

		public void Dispose()
		{
			FileStream s = stream;
			stream = null;
			if (s == null)
				return;
			try { s.Dispose(); }
			catch (Exception) { }
		}
	}

	public static class BigTradeCsv
	{
		// Las 20 primeras columnas son las de la 0.1; las demás describen la marca agrupada (en una individual: eventos = 1, pausa_ms = -1).
		public const string Header = "n,trade_date,n_dia,ny_time,utc,nt_time,precio,volumen,lado,nota,bid,ask,cotizacion,fuente,ocurrencia,serie_idx,tramo,umbral,flujo_bid,flujo_ask"
			+ ",eventos,serie_idx_fin,nt_time_fin,precio_primero,precio_ultimo,precio_min,precio_max,niveles,mayor_evento,tipo,pausa_ms";

		private static string D(double v)
		{
			return double.IsNaN(v) ? string.Empty : v.ToString("0.########", CultureInfo.InvariantCulture);
		}

		/// <summary>Las horas van con el mismo formato que las capturas (_trades.csv): se puede buscar el texto de 'utc' tal cual.</summary>
		public static string Format(BigTrade m)
		{
			var ci = CultureInfo.InvariantCulture;
			return string.Join(",", new[]
			{
				m.Number.ToString(ci), m.TradeDate.ToString("yyyy-MM-dd", ci), m.DayNumber.ToString(ci), TimeConv.Iso(m.Ny), TimeConv.IsoUtc(m.Utc), TimeConv.Iso(m.NtTime),
				D(m.Price), m.Volume.ToString(ci), BigText.SideCode(m.Side), BigText.NoteCode(m.Note), D(m.Bid), D(m.Ask), m.QuoteSource, m.Source,
				m.Occurrence.ToString(ci), m.SeriesIndex.ToString(ci), m.Bucket, m.Threshold.ToString(ci), D(m.StreamBid), D(m.StreamAsk),
				m.Events.ToString(ci), m.LastSeriesIndex.ToString(ci), TimeConv.Iso(m.EndNtTime), D(m.FirstPrice), D(m.LastPrice), D(m.LowPrice), D(m.HighPrice),
				m.Levels.ToString(ci), m.MaxEvent.ToString(ci), BigText.KindCode(m.Kind), m.PauseMs.ToString(ci)
			});
		}
	}
}
