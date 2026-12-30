// MNQ AMT / Order Flow - núcleo puro (sin dependencias de NinjaTrader).
// Se compila dentro de NinjaTrader.Custom.dll y también en las pruebas independientes (tests/CoreTests.cs).
// No contiene lógica de órdenes.

using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading;

namespace MnqAmt.Core
{
	/// <summary>Procedencia del evento de operación (trade).</summary>
	public enum TradeSource
	{
		RealtimeLive = 0,          // conexión en vivo, State.Realtime
		RealtimePlayback = 1,      // Market Replay (conexión Playback)
		Transition = 2,            // State.Transition: eventos en búfer al pasar de histórico a tiempo real
		HistoricalTickReplay = 3,  // histórico vía Tick Replay (Bid/Ask asociado de procedencia no acreditada)
		HistoricalTickBar = 4      // histórico de barras de 1 tick sin Tick Replay (sin Bid/Ask)
	}

	public enum Side { Unclassified = 0, Buy = 1, Sell = 2 }

	/// <summary>Motivo de la decisión. Classified solo para Buy/Sell.</summary>
	public enum ClassReason
	{
		Classified = 0,
		InvalidVolume = 1,         // volumen faltante, cero o negativo: el evento no suma volumen procesado
		InvalidPrice = 2,          // precio NaN, <= 0 o fuera de la grilla de ticks
		ProvenanceUnverified = 3,  // Bid/Ask sin procedencia acreditada (histórico, transición, replay no habilitado)
		NoQuote = 4,               // falta Bid o Ask
		InvalidQuote = 5,          // Bid/Ask NaN, <= 0 o fuera de grilla
		CrossedOrLocked = 6,       // Bid >= Ask
		QuoteAgeUnknown = 7,       // no se puede medir la antigüedad de la cotización
		StaleQuote = 8,            // cotización más antigua que el máximo configurado
		InsideSpread = 9,          // Bid < precio < Ask
		OutsideQuote = 10          // precio < Bid o > Ask: cotización no contemporánea con la operación
	}

	public enum QuotePosition { NotAvailable = 0, InvalidQuote = 1, AtBid = 2, AtAsk = 3, InsideSpread = 4, BelowBid = 5, AboveAsk = 6 }

	public enum QuoteOrigin { None = 0, Stream = 1, Attached = 2 }

	/// <summary>Clasificación SECUNDARIA por barrido; nunca modifica la clasificación estricta.</summary>
	public enum SweepSide { None = 0, Buy = 1, Sell = 2 }

	/// <summary>
	/// Regla de barrido (métrica secundaria "delta con barridos"). Una operación X es BUY_SWEEP si:
	///  1. su clasificación estricta es no clasificada por OUTSIDE_QUOTE con posición ABOVE_ASK;
	///  2. la operación inmediatamente anterior P del mismo flujo en tiempo real tiene el MISMO timestamp del proveedor
	///     y la MISMA cotización Bid/Ask usada (la cotización no se actualizó entre ambas);
	///  3. P fue BUY_AT_ASK (estricta) o BUY_SWEEP, es decir, la cadena arranca en una compra exactamente en el Ask;
	///  4. precio(X) >= precio(P) (un barrido comprador no retrocede).
	/// Simétrico para SELL_SWEEP (BELOW_BID, anclado en SELL_AT_BID, precio no creciente).
	/// Cualquier otra cosa (sin ancla, otro instante, cotización cambiada, desconexión) rompe la cadena.
	/// </summary>
	public sealed class SweepTracker
	{
		private bool hasPrev;
		private DateTime prevTime;
		private long prevPriceTicks, prevBidTicks, prevAskTicks;
		private SweepSide prevChain;

		public void Reset()
		{
			hasPrev = false;
			prevChain = SweepSide.None;
		}

		public SweepSide Evaluate(Classification strict, DateTime providerTime, double price, double bid, double ask, double tickSize)
		{
			bool quoteOk = PriceGrid.IsValidPrice(bid, tickSize) && PriceGrid.IsValidPrice(ask, tickSize) && PriceGrid.IsValidPrice(price, tickSize);
			long p = quoteOk ? PriceGrid.ToTicks(price, tickSize) : 0, b = quoteOk ? PriceGrid.ToTicks(bid, tickSize) : 0, a = quoteOk ? PriceGrid.ToTicks(ask, tickSize) : 0;

			SweepSide sweep = SweepSide.None;
			if (quoteOk && hasPrev && strict.Reason == ClassReason.OutsideQuote
				&& providerTime == prevTime && b == prevBidTicks && a == prevAskTicks)
			{
				if (strict.Position == QuotePosition.AboveAsk && prevChain == SweepSide.Buy && p >= prevPriceTicks)
					sweep = SweepSide.Buy;
				else if (strict.Position == QuotePosition.BelowBid && prevChain == SweepSide.Sell && p <= prevPriceTicks)
					sweep = SweepSide.Sell;
			}

			if (!quoteOk)
			{
				Reset();
				return SweepSide.None;
			}
			hasPrev = true;
			prevTime = providerTime;
			prevPriceTicks = p;
			prevBidTicks = b;
			prevAskTicks = a;
			prevChain = strict.Side == Side.Buy ? SweepSide.Buy
				: strict.Side == Side.Sell ? SweepSide.Sell
				: sweep;
			return sweep;
		}
	}

	public struct QuoteInput
	{
		public double Bid;
		public double Ask;
		public bool HasBid;
		public bool HasAsk;
		public bool ProvenanceVerified;
		/// <summary>Antigüedad en segundos del lado más viejo (NaN si se desconoce).</summary>
		public double AgeSeconds;
	}

	public struct Classification
	{
		public Side Side;
		public ClassReason Reason;
		public QuotePosition Position;
	}

	public static class PriceGrid
	{
		private const double GridTolerance = 1e-6;

		public static bool IsValidPrice(double price, double tickSize)
		{
			if (double.IsNaN(price) || double.IsInfinity(price) || price <= 0 || !(tickSize > 0))
				return false;
			double q = price / tickSize;
			return Math.Abs(q - Math.Round(q)) < GridTolerance;
		}

		public static long ToTicks(double price, double tickSize)
		{
			return (long)Math.Round(price / tickSize);
		}
	}

	/// <summary>
	/// Clasificación por Bid/Ask del volumen negociado. No identifica de forma infalible al agresor:
	/// solo ubica el precio de la operación respecto de la cotización disponible.
	/// </summary>
	public static class BidAskClassifier
	{
		public static QuotePosition Locate(double price, double bid, double ask, bool hasBid, bool hasAsk, double tickSize)
		{
			if (!hasBid || !hasAsk)
				return QuotePosition.NotAvailable;
			if (!PriceGrid.IsValidPrice(price, tickSize) || !PriceGrid.IsValidPrice(bid, tickSize) || !PriceGrid.IsValidPrice(ask, tickSize))
				return QuotePosition.InvalidQuote;
			long b = PriceGrid.ToTicks(bid, tickSize), a = PriceGrid.ToTicks(ask, tickSize), p = PriceGrid.ToTicks(price, tickSize);
			if (b >= a)
				return QuotePosition.InvalidQuote;
			if (p == a) return QuotePosition.AtAsk;
			if (p == b) return QuotePosition.AtBid;
			if (p > b && p < a) return QuotePosition.InsideSpread;
			return p < b ? QuotePosition.BelowBid : QuotePosition.AboveAsk;
		}

		/// <param name="maxQuoteAgeSeconds">0 desactiva el control de antigüedad.</param>
		public static Classification Classify(double price, long volume, QuoteInput q, double tickSize, double maxQuoteAgeSeconds)
		{
			var c = new Classification { Side = Side.Unclassified, Position = Locate(price, q.Bid, q.Ask, q.HasBid, q.HasAsk, tickSize) };

			if (volume <= 0) { c.Reason = ClassReason.InvalidVolume; return c; }
			if (!PriceGrid.IsValidPrice(price, tickSize)) { c.Reason = ClassReason.InvalidPrice; return c; }
			if (!q.HasBid || !q.HasAsk) { c.Reason = ClassReason.NoQuote; return c; }
			if (!q.ProvenanceVerified) { c.Reason = ClassReason.ProvenanceUnverified; return c; }
			if (!PriceGrid.IsValidPrice(q.Bid, tickSize) || !PriceGrid.IsValidPrice(q.Ask, tickSize)) { c.Reason = ClassReason.InvalidQuote; return c; }

			long b = PriceGrid.ToTicks(q.Bid, tickSize), a = PriceGrid.ToTicks(q.Ask, tickSize), p = PriceGrid.ToTicks(price, tickSize);
			if (b >= a) { c.Reason = ClassReason.CrossedOrLocked; return c; }

			if (maxQuoteAgeSeconds > 0)
			{
				if (double.IsNaN(q.AgeSeconds) || q.AgeSeconds < 0) { c.Reason = ClassReason.QuoteAgeUnknown; return c; }
				if (q.AgeSeconds > maxQuoteAgeSeconds) { c.Reason = ClassReason.StaleQuote; return c; }
			}

			if (p == a) { c.Side = Side.Buy; c.Reason = ClassReason.Classified; return c; }
			if (p == b) { c.Side = Side.Sell; c.Reason = ClassReason.Classified; return c; }
			c.Reason = (p > b && p < a) ? ClassReason.InsideSpread : ClassReason.OutsideQuote;
			return c;
		}
	}

	/// <summary>Acumula volumen por lado y por motivo. Volumen procesado se suma de forma independiente para verificar conservación.</summary>
	public sealed class FlowAccumulator
	{
		public static readonly int ReasonCount = Enum.GetValues(typeof(ClassReason)).Length;

		public long Events;
		public long InvalidVolumeEvents;
		public long ProcessedVolume;
		public long BuyVolume;
		public long SellVolume;
		public long UnclassifiedVolume;
		public long BuyEvents;
		public long SellEvents;
		public long UnclassifiedEvents;
		public long[] ReasonVolume = new long[ReasonCount];
		public long[] ReasonEvents = new long[ReasonCount];
		// Descriptivo (no clasifica): volumen no clasificado por estar fuera de la cotización, según el lado.
		public long OutsideAboveAskVolume;
		public long OutsideBelowBidVolume;
		// Métrica SECUNDARIA (delta con barridos). Subconjunto del volumen fuera de cotización.
		public long SweepBuyVolume;
		public long SweepSellVolume;
		public long SweepRejected; // barridos informados para operaciones que no son OUTSIDE_QUOTE del lado correcto (no deberían existir)

		public long Delta { get { return BuyVolume - SellVolume; } }
		public long ExtendedBuyVolume { get { return BuyVolume + SweepBuyVolume; } }
		public long ExtendedSellVolume { get { return SellVolume + SweepSellVolume; } }
		public long ExtendedUnclassifiedVolume { get { return UnclassifiedVolume - SweepBuyVolume - SweepSellVolume; } }
		public long ExtendedDelta { get { return ExtendedBuyVolume - ExtendedSellVolume; } }

		public void Add(Classification c, long volume)
		{
			Add(c, volume, SweepSide.None);
		}

		public void Add(Classification c, long volume, SweepSide sweep)
		{
			if (sweep != SweepSide.None && volume > 0)
			{
				bool consistent = c.Reason == ClassReason.OutsideQuote
					&& ((sweep == SweepSide.Buy && c.Position == QuotePosition.AboveAsk) || (sweep == SweepSide.Sell && c.Position == QuotePosition.BelowBid));
				if (!consistent) { SweepRejected++; sweep = SweepSide.None; }
				else if (sweep == SweepSide.Buy) SweepBuyVolume += volume;
				else SweepSellVolume += volume;
			}
			AddStrict(c, volume);
		}

		private void AddStrict(Classification c, long volume)
		{
			Events++;
			ReasonEvents[(int)c.Reason]++;
			if (volume <= 0)
			{
				InvalidVolumeEvents++;
				return;
			}
			ProcessedVolume += volume;
			ReasonVolume[(int)c.Reason] += volume;
			switch (c.Side)
			{
				case Side.Buy: BuyVolume += volume; BuyEvents++; break;
				case Side.Sell: SellVolume += volume; SellEvents++; break;
				default: UnclassifiedVolume += volume; UnclassifiedEvents++; break;
			}
			if (c.Reason == ClassReason.OutsideQuote)
			{
				if (c.Position == QuotePosition.AboveAsk) OutsideAboveAskVolume += volume;
				else if (c.Position == QuotePosition.BelowBid) OutsideBelowBidVolume += volume;
			}
		}

		/// <summary>compra + venta + no clasificado == procesado, y el desglose por motivo cuadra.</summary>
		public bool IsConserved
		{
			get
			{
				if (BuyVolume + SellVolume + UnclassifiedVolume != ProcessedVolume)
					return false;
				long unclassByReason = 0;
				for (int i = 0; i < ReasonCount; i++)
					if (i != (int)ClassReason.Classified)
						unclassByReason += ReasonVolume[i];
				if (unclassByReason != UnclassifiedVolume || ReasonVolume[(int)ClassReason.Classified] != BuyVolume + SellVolume)
					return false;
				// Métrica secundaria: el barrido sale solo del volumen fuera de cotización del lado correspondiente.
				return SweepBuyVolume >= 0 && SweepSellVolume >= 0 && SweepRejected == 0
					&& SweepBuyVolume <= OutsideAboveAskVolume && SweepSellVolume <= OutsideBelowBidVolume
					&& ExtendedBuyVolume + ExtendedSellVolume + ExtendedUnclassifiedVolume == ProcessedVolume;
			}
		}

		/// <summary>Copia profunda (los arrays por motivo no se comparten).</summary>
		public FlowAccumulator Clone()
		{
			var f = (FlowAccumulator)MemberwiseClone();
			f.ReasonVolume = (long[])ReasonVolume.Clone();
			f.ReasonEvents = (long[])ReasonEvents.Clone();
			return f;
		}

		public string ToSummary()
		{
			var sb = new StringBuilder();
			sb.AppendFormat(CultureInfo.InvariantCulture, "events={0};invalid_volume_events={1};processed={2};buy={3};sell={4};unclassified={5};delta={6};conserved={7}",
				Events, InvalidVolumeEvents, ProcessedVolume, BuyVolume, SellVolume, UnclassifiedVolume, Delta, IsConserved ? "true" : "false");
			for (int i = 1; i < ReasonCount; i++)
				if (ReasonVolume[i] != 0 || ReasonEvents[i] != 0)
					sb.AppendFormat(CultureInfo.InvariantCulture, ";{0}={1}/{2}ev", ((ClassReason)i).ToString(), ReasonVolume[i], ReasonEvents[i]);
			if (OutsideAboveAskVolume != 0 || OutsideBelowBidVolume != 0)
				sb.AppendFormat(CultureInfo.InvariantCulture, ";outside_above_ask={0};outside_below_bid={1}", OutsideAboveAskVolume, OutsideBelowBidVolume);
			sb.AppendFormat(CultureInfo.InvariantCulture, ";sweep_buy={0};sweep_sell={1};delta_ext={2};sweep_rejected={3}",
				SweepBuyVolume, SweepSellVolume, ExtendedDelta, SweepRejected);
			return sb.ToString();
		}
	}

	/// <summary>
	/// Detecta la firma documentada por NinjaTrader cuando el proveedor no trae Bid/Ask asociado al Last:
	/// Bid = Last y Ask = Bid + 1 tick. Una proporción alta no prueba sustitución, pero la hace probable.
	/// </summary>
	public sealed class SubstitutionDetector
	{
		public long Observed;
		public long Pattern;
		public long NoQuote;

		public void Observe(double price, double bid, double ask, double tickSize)
		{
			if (!PriceGrid.IsValidPrice(price, tickSize) || !PriceGrid.IsValidPrice(bid, tickSize) || !PriceGrid.IsValidPrice(ask, tickSize))
			{
				NoQuote++;
				return;
			}
			Observed++;
			long p = PriceGrid.ToTicks(price, tickSize), b = PriceGrid.ToTicks(bid, tickSize), a = PriceGrid.ToTicks(ask, tickSize);
			if (b == p && a == b + 1)
				Pattern++;
		}

		public double Ratio { get { return Observed == 0 ? double.NaN : (double)Pattern / Observed; } }

		public string Verdict(long minSamples, double threshold)
		{
			if (Observed == 0) return NoQuote > 0 ? "SIN_BIDASK_ASOCIADO" : "SIN_DATOS";
			if (Observed < minSamples) return "MUESTRA_INSUFICIENTE";
			return Ratio >= threshold ? "SUSTITUCION_PROBABLE" : "NO_CONCLUYENTE";
		}
	}

	/// <summary>Panel de texto de los indicadores: Compacto (2-3 líneas), Completo (todo el diagnóstico) u Oculto (sin panel; las alertas siguen).</summary>
	public enum MnqPanelMode { Compacto = 0, Completo = 1, Oculto = 2 }

	public enum SessionSegment { Closed = 0, Eth = 1, Rth = 2 }

	public enum DayType { Unknown = 0, Regular = 1, Holiday = 2, SpecialClose = 3 }

	public struct SessionInfo
	{
		public DateTime NyLocal;
		/// <summary>Fecha operativa CME: desde las 18:00 ET pertenece al día siguiente.</summary>
		public DateTime TradeDate;
		public SessionSegment Segment;
		public bool InInitialBalance;
		/// <summary>Pausa diaria nominal 17:00-18:00 ET o cierre de fin de semana.</summary>
		public bool NominalClosed;
	}

	/// <summary>
	/// Reloj de sesión en hora de Nueva York (con horario de verano vía TimeZoneInfo).
	/// Horarios nominales: RTH 09:30-16:00, IB 09:30-10:30, ETH resto de 18:00 a 17:00.
	/// Feriados y cierres especiales NO se deducen acá: los aporta quien llama (plantilla de NinjaTrader).
	/// </summary>
	public sealed class SessionClock
	{
		public static readonly TimeSpan RthStart = new TimeSpan(9, 30, 0);
		public static readonly TimeSpan RthEnd = new TimeSpan(16, 0, 0);
		public static readonly TimeSpan IbEnd = new TimeSpan(10, 30, 0);
		public static readonly TimeSpan HaltStart = new TimeSpan(17, 0, 0);
		public static readonly TimeSpan EthStart = new TimeSpan(18, 0, 0);

		private readonly TimeZoneInfo ny;

		public SessionClock(TimeZoneInfo newYork)
		{
			if (newYork == null) throw new ArgumentNullException("newYork");
			ny = newYork;
		}

		public TimeZoneInfo NewYork { get { return ny; } }

		public static TimeZoneInfo FindNewYork()
		{
			foreach (string id in new[] { "Eastern Standard Time", "America/New_York" })
			{
				try { return TimeZoneInfo.FindSystemTimeZoneById(id); }
				catch (TimeZoneNotFoundException) { }
				catch (InvalidTimeZoneException) { }
			}
			throw new TimeZoneNotFoundException("No se encontró la zona horaria de Nueva York");
		}

		public DateTime ToNy(DateTime utc)
		{
			return TimeZoneInfo.ConvertTimeFromUtc(DateTime.SpecifyKind(utc, DateTimeKind.Utc), ny);
		}

		public SessionInfo Describe(DateTime utc)
		{
			var s = new SessionInfo();
			s.NyLocal = ToNy(utc);
			TimeSpan t = s.NyLocal.TimeOfDay;
			s.TradeDate = t >= EthStart ? s.NyLocal.Date.AddDays(1) : s.NyLocal.Date;

			DayOfWeek d = s.NyLocal.DayOfWeek;
			bool weekendClosed = d == DayOfWeek.Saturday || (d == DayOfWeek.Sunday && t < EthStart) || (d == DayOfWeek.Friday && t >= HaltStart);
			bool dailyHalt = t >= HaltStart && t < EthStart;
			s.NominalClosed = weekendClosed || dailyHalt;

			if (s.NominalClosed)
				s.Segment = SessionSegment.Closed;
			else if (t >= RthStart && t < RthEnd)
				s.Segment = SessionSegment.Rth;
			else
				s.Segment = SessionSegment.Eth;

			s.InInitialBalance = s.Segment == SessionSegment.Rth && t < IbEnd;
			return s;
		}

		/// <summary>Inicio nominal (UTC) de la sesión ETH de una fecha operativa: 18:00 ET del día calendario anterior.</summary>
		public DateTime SessionStartUtc(DateTime tradeDate)
		{
			DateTime nyStart = tradeDate.Date.AddDays(-1).Add(EthStart);
			return TimeConv.NyToUtc(nyStart, ny);
		}
	}

	public static class TimeConv
	{
		/// <summary>Convierte un DateTime expresado en la zona configurada en NinjaTrader a UTC, marcando horas ambiguas/inválidas por cambio de horario.</summary>
		public static DateTime ToUtc(DateTime local, TimeZoneInfo tz, out bool ambiguous, out bool invalid)
		{
			DateTime u = DateTime.SpecifyKind(local, DateTimeKind.Unspecified);
			ambiguous = tz.IsAmbiguousTime(u);
			invalid = tz.IsInvalidTime(u);
			if (invalid)
				return DateTime.SpecifyKind(u - tz.BaseUtcOffset, DateTimeKind.Utc);
			return TimeZoneInfo.ConvertTimeToUtc(u, tz);
		}

		public static DateTime NyToUtc(DateTime nyLocal, TimeZoneInfo ny)
		{
			bool amb, inv;
			return ToUtc(nyLocal, ny, out amb, out inv);
		}

		public static string Iso(DateTime t)
		{
			return t.ToString("yyyy-MM-dd'T'HH:mm:ss.fffffff", CultureInfo.InvariantCulture);
		}

		public static string IsoUtc(DateTime t)
		{
			return t.ToString("yyyy-MM-dd'T'HH:mm:ss.fffffff'Z'", CultureInfo.InvariantCulture);
		}
	}

	/// <summary>Registro de una operación tal como se escribe a disco. Los campos no disponibles quedan vacíos y su motivo va en Missing.</summary>
	public struct TradeRecord
	{
		public long Seq;
		public TradeSource Source;
		public DateTime NtTime;
		public DateTime Utc;
		public bool TzAmbiguous;
		public bool TzInvalid;
		public DateTime RecvUtc;            // MinValue si no aplica
		public double Price;
		public long Volume;
		public QuoteOrigin QuoteOrigin;
		public double Bid;                  // NaN si no hay
		public double Ask;
		public long BidSize;                // -1 si no hay
		public long AskSize;
		public double QuoteAgeMs;           // NaN si no se conoce
		public double AttachedBid;          // NaN si el evento no lo trae
		public double AttachedAsk;
		public Classification Class;
		public SweepSide Sweep;             // clasificación secundaria (NONE si no aplica)
		public SessionInfo Session;
		public DayType DayType;
		public string Missing;              // "campo:MOTIVO|campo:MOTIVO"
	}

	public static class TradeCsv
	{
		public const string Header =
			"seq,source,nt_time,utc,ny_time,tz_flags,recv_utc,price,volume,quote_origin,bid,ask,bid_size,ask_size,quote_age_ms," +
			"attached_bid,attached_ask,quote_position,side,reason,sweep,trade_date,segment,ib,day_type,missing";

		private static string D(double v, string fmt)
		{
			return double.IsNaN(v) ? string.Empty : v.ToString(fmt, CultureInfo.InvariantCulture);
		}

		public static string Format(TradeRecord r)
		{
			var sb = new StringBuilder(256);
			sb.Append(r.Seq.ToString(CultureInfo.InvariantCulture)).Append(',');
			sb.Append(SourceCode(r.Source)).Append(',');
			sb.Append(TimeConv.Iso(r.NtTime)).Append(',');
			sb.Append(TimeConv.IsoUtc(r.Utc)).Append(',');
			sb.Append(TimeConv.Iso(r.Session.NyLocal)).Append(',');
			sb.Append(r.TzAmbiguous ? "AMBIGUA" : (r.TzInvalid ? "INVALIDA" : string.Empty)).Append(',');
			sb.Append(r.RecvUtc == DateTime.MinValue ? string.Empty : TimeConv.IsoUtc(r.RecvUtc)).Append(',');
			sb.Append(D(r.Price, "0.########")).Append(',');
			sb.Append(r.Volume.ToString(CultureInfo.InvariantCulture)).Append(',');
			sb.Append(r.QuoteOrigin.ToString().ToUpperInvariant()).Append(',');
			sb.Append(D(r.Bid, "0.########")).Append(',');
			sb.Append(D(r.Ask, "0.########")).Append(',');
			sb.Append(r.BidSize < 0 ? string.Empty : r.BidSize.ToString(CultureInfo.InvariantCulture)).Append(',');
			sb.Append(r.AskSize < 0 ? string.Empty : r.AskSize.ToString(CultureInfo.InvariantCulture)).Append(',');
			sb.Append(D(r.QuoteAgeMs, "0.###")).Append(',');
			sb.Append(D(r.AttachedBid, "0.########")).Append(',');
			sb.Append(D(r.AttachedAsk, "0.########")).Append(',');
			sb.Append(PositionCode(r.Class.Position)).Append(',');
			sb.Append(SideCode(r.Class.Side)).Append(',');
			sb.Append(ReasonCode(r.Class.Reason)).Append(',');
			sb.Append(r.Sweep == SweepSide.Buy ? "BUY_SWEEP" : (r.Sweep == SweepSide.Sell ? "SELL_SWEEP" : "NONE")).Append(',');
			sb.Append(r.Session.TradeDate.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture)).Append(',');
			sb.Append(r.Session.Segment.ToString().ToUpperInvariant()).Append(',');
			sb.Append(r.Session.InInitialBalance ? "1" : "0").Append(',');
			sb.Append(DayTypeCode(r.DayType)).Append(',');
			sb.Append(r.Missing ?? string.Empty);
			return sb.ToString();
		}

		public static string SourceCode(TradeSource s)
		{
			switch (s)
			{
				case TradeSource.RealtimeLive: return "RT_LIVE";
				case TradeSource.RealtimePlayback: return "RT_PLAYBACK";
				case TradeSource.Transition: return "TRANSITION";
				case TradeSource.HistoricalTickReplay: return "HIST_TICKREPLAY";
				default: return "HIST_TICKBAR";
			}
		}

		public static string SideCode(Side s)
		{
			return s == Side.Buy ? "BUY_AT_ASK" : (s == Side.Sell ? "SELL_AT_BID" : "UNCLASSIFIED");
		}

		public static string PositionCode(QuotePosition p)
		{
			switch (p)
			{
				case QuotePosition.AtBid: return "AT_BID";
				case QuotePosition.AtAsk: return "AT_ASK";
				case QuotePosition.InsideSpread: return "INSIDE";
				case QuotePosition.BelowBid: return "BELOW_BID";
				case QuotePosition.AboveAsk: return "ABOVE_ASK";
				case QuotePosition.InvalidQuote: return "INVALID_QUOTE";
				default: return "NA";
			}
		}

		public static string ReasonCode(ClassReason r)
		{
			switch (r)
			{
				case ClassReason.Classified: return "OK";
				case ClassReason.InvalidVolume: return "INVALID_VOLUME";
				case ClassReason.InvalidPrice: return "INVALID_PRICE";
				case ClassReason.ProvenanceUnverified: return "PROVENANCE_UNVERIFIED";
				case ClassReason.NoQuote: return "NO_QUOTE";
				case ClassReason.InvalidQuote: return "INVALID_QUOTE";
				case ClassReason.CrossedOrLocked: return "CROSSED_OR_LOCKED";
				case ClassReason.QuoteAgeUnknown: return "QUOTE_AGE_UNKNOWN";
				case ClassReason.StaleQuote: return "STALE_QUOTE";
				case ClassReason.InsideSpread: return "INSIDE_SPREAD";
				default: return "OUTSIDE_QUOTE";
			}
		}

		public static string DayTypeCode(DayType d)
		{
			switch (d)
			{
				case DayType.Regular: return "REGULAR";
				case DayType.Holiday: return "FERIADO";
				case DayType.SpecialClose: return "CIERRE_ESPECIAL";
				default: return "DESCONOCIDO";
			}
		}
	}

	/// <summary>
	/// Cola acotada con un hilo escritor propio: el hilo de datos nunca bloquea ni hace E/S.
	/// Si la cola está llena el registro se descarta y se cuenta (la captura queda INCOMPLETA).
	/// </summary>
	public sealed class BoundedWriter<T> : IDisposable
	{
		private readonly BlockingCollection<T> queue;
		private readonly TextWriter sink;
		private readonly Func<T, string> format;
		private readonly Thread thread;
		private long offered, enqueued, dropped, written, writeErrors;
		private volatile string lastError;
		private int completed;

		public BoundedWriter(TextWriter sink, Func<T, string> format, int capacity, string threadName, string header)
		{
			if (sink == null) throw new ArgumentNullException("sink");
			if (format == null) throw new ArgumentNullException("format");
			if (capacity < 1) throw new ArgumentOutOfRangeException("capacity");
			this.sink = sink;
			this.format = format;
			queue = new BlockingCollection<T>(new ConcurrentQueue<T>(), capacity);
			if (!string.IsNullOrEmpty(header))
			{
				try { sink.WriteLine(header); sink.Flush(); }
				catch (Exception ex) { Interlocked.Increment(ref writeErrors); lastError = ex.GetType().Name + ": " + ex.Message; }
			}
			thread = new Thread(Run) { IsBackground = true, Name = threadName ?? "BoundedWriter" };
			thread.Start();
		}

		public long Offered { get { return Interlocked.Read(ref offered); } }
		public long Enqueued { get { return Interlocked.Read(ref enqueued); } }
		public long Dropped { get { return Interlocked.Read(ref dropped); } }
		public long Written { get { return Interlocked.Read(ref written); } }
		public long WriteErrors { get { return Interlocked.Read(ref writeErrors); } }
		public int Pending { get { return queue.Count; } }
		public string LastError { get { return lastError; } }

		/// <summary>Sin espera: para tiempo real en vivo (el hilo de datos nunca se bloquea; si la cola está llena, se descarta y se cuenta).</summary>
		public bool TryEnqueue(T item)
		{
			return Enqueue(item, 0);
		}

		/// <summary>
		/// Con espera de hasta timeoutMs (-1 = sin límite): para histórico y Market Replay, donde frenar la carga
		/// es preferible a perder registros. Si vence el plazo, se descarta y se cuenta.
		/// </summary>
		public bool Enqueue(T item, int timeoutMs)
		{
			Interlocked.Increment(ref offered);
			bool ok;
			try { ok = queue.TryAdd(item, timeoutMs); }
			catch (InvalidOperationException) { ok = false; } // CompleteAdding ya llamado
			if (ok) Interlocked.Increment(ref enqueued);
			else Interlocked.Increment(ref dropped);
			return ok;
		}

		private void Run()
		{
			var sinceFlush = System.Diagnostics.Stopwatch.StartNew();
			try
			{
				foreach (T item in queue.GetConsumingEnumerable())
				{
					try
					{
						sink.WriteLine(format(item));
						Interlocked.Increment(ref written);
					}
					catch (Exception ex)
					{
						Interlocked.Increment(ref writeErrors);
						lastError = ex.GetType().Name + ": " + ex.Message;
					}
					if (queue.Count == 0 || sinceFlush.ElapsedMilliseconds > 500)
					{
						TryFlush();
						sinceFlush.Restart();
					}
				}
			}
			finally
			{
				TryFlush();
			}
		}

		private void TryFlush()
		{
			try { sink.Flush(); }
			catch (Exception ex) { Interlocked.Increment(ref writeErrors); lastError = ex.GetType().Name + ": " + ex.Message; }
		}

		/// <summary>Cierra la cola, espera al escritor y cierra el destino. Devuelve false si venció el tiempo (lo pendiente se pierde).</summary>
		public bool Complete(int timeoutMs)
		{
			if (Interlocked.Exchange(ref completed, 1) == 1)
				return true;
			queue.CompleteAdding();
			bool finished = thread.Join(timeoutMs);
			if (finished)
			{
				try { sink.Dispose(); } catch (Exception) { }
			}
			return finished;
		}

		public void Dispose()
		{
			Complete(5000);
		}
	}

	/// <summary>Cobertura temporal de una fuente: primer/último evento y mayor hueco entre eventos (los huecos no prueban pérdida).</summary>
	public sealed class CoverageTracker
	{
		public long Count;
		public DateTime FirstUtc = DateTime.MinValue;
		public DateTime LastUtc = DateTime.MinValue;
		public TimeSpan MaxGap = TimeSpan.Zero;
		public long BackwardSteps; // eventos con timestamp anterior al previo

		public void Observe(DateTime utc)
		{
			if (Count == 0)
				FirstUtc = utc;
			else
			{
				TimeSpan gap = utc - LastUtc;
				if (gap < TimeSpan.Zero) BackwardSteps++;
				else if (gap > MaxGap) MaxGap = gap;
			}
			if (Count == 0 || utc > LastUtc)
				LastUtc = utc;
			Count++;
		}
	}

	// ===================================================================================================
	// FASE A — Núcleo AMT: VWAP de operaciones y perfil de VOLUMEN por precio (no es TPO), POC, área de valor.
	// Solo usa precio y volumen negociados (válidos también en histórico; no requiere Bid/Ask).
	// ===================================================================================================

	/// <summary>Perfil de volumen NEGOCIADO por nivel de tick de una sesión. No es un perfil TPO (tiempo).</summary>
	public sealed class VolumeProfile
	{
		private readonly Dictionary<long, long> volumeAt = new Dictionary<long, long>();
		public long Trades;
		public long TotalVolume;
		public long SumPriceTicksVolume;
		public long HighTicks = long.MinValue;
		public long LowTicks = long.MaxValue;
		public DateTime FirstUtc = DateTime.MaxValue;
		public DateTime LastUtc = DateTime.MinValue;

		public bool IsEmpty { get { return TotalVolume == 0; } }

		public void Add(long priceTicks, long volume, DateTime utc)
		{
			if (volume <= 0) return;
			Trades++;
			TotalVolume += volume;
			SumPriceTicksVolume += priceTicks * volume;
			long v;
			volumeAt.TryGetValue(priceTicks, out v);
			volumeAt[priceTicks] = v + volume;
			if (priceTicks > HighTicks) HighTicks = priceTicks;
			if (priceTicks < LowTicks) LowTicks = priceTicks;
			if (utc < FirstUtc) FirstUtc = utc;
			if (utc > LastUtc) LastUtc = utc;
		}

		public long VolumeAt(long priceTicks)
		{
			long v;
			return volumeAt.TryGetValue(priceTicks, out v) ? v : 0;
		}

		/// <summary>VWAP de operaciones en ticks: Σ(precio·volumen)/Σvolumen.</summary>
		public double VwapTicks { get { return TotalVolume == 0 ? double.NaN : (double)SumPriceTicksVolume / TotalVolume; } }

		/// <summary>POC: nivel con mayor volumen. Empate: el más cercano al centro del rango (máx+mín)/2; si persiste, el precio más bajo.</summary>
		public long PocTicks
		{
			get
			{
				long best = long.MaxValue, bestVol = -1, bestDist = long.MaxValue;
				long center2 = HighTicks + LowTicks; // 2 × centro, en enteros
				foreach (KeyValuePair<long, long> kv in volumeAt)
				{
					long dist = Math.Abs(2 * kv.Key - center2);
					if (kv.Value > bestVol || (kv.Value == bestVol && (dist < bestDist || (dist == bestDist && kv.Key < best))))
					{
						best = kv.Key;
						bestVol = kv.Value;
						bestDist = dist;
					}
				}
				return best;
			}
		}

		/// <summary>
		/// Área de valor: partiendo del POC, en cada paso se agrega UN tick del lado (arriba/abajo) cuyo tick siguiente
		/// tiene más volumen; empate = se agregan ambos; un tick sin operaciones cuenta con volumen 0; termina cuando el
		/// volumen acumulado ≥ percent% del total (comparación entera). Devuelve el volumen del área.
		/// </summary>
		public long ValueArea(int percent, out long valTicks, out long vahTicks)
		{
			if (IsEmpty) { valTicks = 0; vahTicks = 0; return 0; }
			long poc = PocTicks, lo = poc, hi = poc, va = VolumeAt(poc);
			while (va * 100 < (long)percent * TotalVolume)
			{
				bool canUp = hi < HighTicks, canDn = lo > LowTicks;
				if (!canUp && !canDn) break;
				long up = canUp ? VolumeAt(hi + 1) : -1;
				long dn = canDn ? VolumeAt(lo - 1) : -1;
				if (up > dn) { hi++; va += up; }
				else if (dn > up) { lo--; va += dn; }
				else { hi++; lo--; va += up + dn; }
			}
			valTicks = lo;
			vahTicks = hi;
			return va;
		}
	}

	public enum ProfileKind { Session = 0, Rth = 1 }

	/// <summary>Niveles de una fecha operativa: perfil de la sesión completa (18:00–17:00 ET) o solo RTH (09:30–16:00 ET, con IB 09:30–10:30).</summary>
	public sealed class SessionLevelsEntry
	{
		public DateTime TradeDate;
		public ProfileKind Kind;
		public readonly VolumeProfile Profile = new VolumeProfile();
		public readonly VolumeProfile InitialBalance = new VolumeProfile();
		public readonly SortedSet<string> Sources = new SortedSet<string>(StringComparer.Ordinal);
		public DayType DayType = DayType.Unknown;
		public long SeqGaps;
		public long OverlapEvents;
	}

	/// <summary>
	/// Construye niveles por sesión a partir de UNA captura (en orden de archivo). Las fronteras de sesión se recalculan
	/// desde UTC con SessionClock. No mezcla capturas: combinar archivos podría duplicar operaciones.
	/// </summary>
	public sealed class LevelsBuilder
	{
		public const int ValueAreaPercent = 70;
		public static readonly TimeSpan CoverageTolerance = TimeSpan.FromMinutes(5);
		/// <summary>
		/// Cierre anticipado más temprano posible en los índices de CME (hora NY): 13:00 (Acción de Gracias 13:00, día siguiente 13:15).
		/// La hora real de un cierre especial no se conoce acá; un día especial que termina antes de esta hora está cortado.
		/// </summary>
		public static readonly TimeSpan EarliestSpecialCloseNy = new TimeSpan(13, 0, 0);

		private readonly SessionClock clock;
		private readonly double tickSize;
		private readonly SortedDictionary<string, SessionLevelsEntry> entries = new SortedDictionary<string, SessionLevelsEntry>(StringComparer.Ordinal);
		private long prevRtSeq = -1;
		private DateTime maxHistUtc = DateTime.MinValue;
		private bool pendingGap, pendingOverlap;
		public DateTime InputLastUtc = DateTime.MinValue;
		public long InvalidRows;
		/// <summary>
		/// Primera fecha operativa del contrato según el rollover de NinjaTrader (MinValue = desconocida, no se marca).
		/// Antes de esa fecha NinjaTrader entrega otro contrato (o precios ajustados por el merge): la sesión queda INCOMPLETO.
		/// </summary>
		public DateTime ContractFromTradeDate = DateTime.MinValue;

		public LevelsBuilder(SessionClock clock, double tickSize)
		{
			this.clock = clock;
			this.tickSize = tickSize;
		}

		public IEnumerable<SessionLevelsEntry> Entries { get { return entries.Values; } }

		private SessionLevelsEntry Get(DateTime tradeDate, ProfileKind kind)
		{
			string key = tradeDate.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture) + "|" + (int)kind;
			SessionLevelsEntry e;
			if (!entries.TryGetValue(key, out e))
			{
				e = new SessionLevelsEntry { TradeDate = tradeDate.Date, Kind = kind };
				entries[key] = e;
			}
			return e;
		}

		public static bool IsRealtimeSource(string source)
		{
			return source == "RT_LIVE" || source == "RT_PLAYBACK" || source == "TRANSITION";
		}

		/// <summary>Última entrada del tipo pedido con fecha operativa anterior a tradeDate (null si no hay).</summary>
		public SessionLevelsEntry PreviousBefore(DateTime tradeDate, ProfileKind kind)
		{
			SessionLevelsEntry best = null;
			foreach (SessionLevelsEntry e in entries.Values)
				if (e.Kind == kind && e.TradeDate < tradeDate.Date) best = e; // orden ascendente por fecha
			return best;
		}

		public SessionLevelsEntry Find(DateTime tradeDate, ProfileKind kind)
		{
			SessionLevelsEntry e;
			return entries.TryGetValue(tradeDate.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture) + "|" + (int)kind, out e) ? e : null;
		}

		public int Count { get { return entries.Count; } }

		public void Add(long seq, string source, DateTime utc, double price, long volume, DayType dayType)
		{
			Add(seq, source, utc, price, volume, dayType, clock.Describe(utc));
		}

		/// <summary>Igual que Add, con la sesión ya calculada por quien llama (evita convertir la hora dos veces por operación).</summary>
		public void Add(long seq, string source, DateTime utc, double price, long volume, DayType dayType, SessionInfo s)
		{
			if (utc > InputLastUtc) InputLastUtc = utc;
			bool rt = IsRealtimeSource(source);
			bool gap = false, overlap = false;
			if (rt)
			{
				if (prevRtSeq >= 0 && seq != prevRtSeq + 1) gap = true;
				prevRtSeq = seq;
				if (source != "TRANSITION" && maxHistUtc != DateTime.MinValue && utc < maxHistUtc) overlap = true;
			}
			else if (utc > maxHistUtc)
				maxHistUtc = utc;

			// Un hueco/solapamiento detectado en una fila que no entra al perfil se aplica a la siguiente fila válida.
			pendingGap |= gap;
			pendingOverlap |= overlap;
			if (volume <= 0 || !PriceGrid.IsValidPrice(price, tickSize)) { InvalidRows++; return; }
			long t = PriceGrid.ToTicks(price, tickSize);
			if (s.NominalClosed) { InvalidRows++; return; } // operación fuera del horario nominal: se cuenta y no entra al perfil
			gap = pendingGap;
			overlap = pendingOverlap;
			pendingGap = false;
			pendingOverlap = false;

			SessionLevelsEntry full = Get(s.TradeDate, ProfileKind.Session);
			Touch(full, t, volume, utc, source, dayType, gap, overlap);
			if (s.Segment == SessionSegment.Rth)
			{
				SessionLevelsEntry rth = Get(s.TradeDate, ProfileKind.Rth);
				Touch(rth, t, volume, utc, source, dayType, gap, overlap);
				if (s.InInitialBalance)
					rth.InitialBalance.Add(t, volume, utc);
			}
		}

		private static void Touch(SessionLevelsEntry e, long t, long volume, DateTime utc, string source, DayType dayType, bool gap, bool overlap)
		{
			e.Profile.Add(t, volume, utc);
			e.Sources.Add(source);
			if (dayType != DayType.Unknown) e.DayType = dayType;
			if (gap) e.SeqGaps++;
			if (overlap) e.OverlapEvents++;
		}

		public void Bounds(SessionLevelsEntry e, out DateTime startUtc, out DateTime endUtc)
		{
			if (e.Kind == ProfileKind.Session)
			{
				startUtc = clock.SessionStartUtc(e.TradeDate);
				endUtc = TimeConv.NyToUtc(e.TradeDate.Date.Add(SessionClock.HaltStart), clock.NewYork);
			}
			else
			{
				startUtc = TimeConv.NyToUtc(e.TradeDate.Date.Add(SessionClock.RthStart), clock.NewYork);
				endUtc = TimeConv.NyToUtc(e.TradeDate.Date.Add(SessionClock.RthEnd), clock.NewYork);
			}
		}

		/// <summary>
		/// COMPLETO: día regular, primera operación ≤ inicio+5 min, la captura sigue después del cierre, última operación ≥ cierre−5 min,
		/// sin registros perdidos ni solapamiento. ESPECIAL: feriado/cierre especial sin otros problemas; la hora real del cierre no se
		/// conoce, así que solo se exige llegar al cierre anticipado más temprano posible (EarliestSpecialCloseNy).
		/// INCOMPLETO: cualquier otro caso. Los niveles de una sesión no COMPLETA deben tratarse como incompletos.
		/// </summary>
		public string Status(SessionLevelsEntry e, List<string> reasons)
		{
			DateTime start, end;
			Bounds(e, out start, out end);
			bool special = e.DayType == DayType.Holiday || e.DayType == DayType.SpecialClose;
			if (special) end = TimeConv.NyToUtc(e.TradeDate.Date.Add(EarliestSpecialCloseNy), clock.NewYork);
			if (e.DayType == DayType.Unknown) reasons.Add("tipo_de_dia_desconocido");
			if (e.Profile.FirstUtc > start + CoverageTolerance) reasons.Add("inicio_tardio");
			if (InputLastUtc < end) reasons.Add("captura_termina_antes_del_cierre");
			else if (e.Profile.LastUtc < end - CoverageTolerance) reasons.Add("fin_temprano");
			if (e.SeqGaps > 0) reasons.Add("registros_perdidos");
			if (e.OverlapEvents > 0) reasons.Add("solapamiento_hist_vivo");
			if (ContractFromTradeDate != DateTime.MinValue && e.TradeDate < ContractFromTradeDate) reasons.Add("antes_del_rollover");
			if (reasons.Count > 0) return "INCOMPLETO";
			if (special) { reasons.Add("cierre_especial_o_feriado"); return "ESPECIAL"; }
			return "COMPLETO";
		}
	}

	public static class LevelsCsv
	{
		public const string Header = "trade_date,perfil,estado,motivos,fuentes,dia,operaciones,volumen,primera_utc,ultima_utc,maximo,minimo,vwap,poc,vah,val,va_volumen,va_pct,ibh,ibl";

		public static string Format(LevelsBuilder b, SessionLevelsEntry e, double tickSize)
		{
			var ci = CultureInfo.InvariantCulture;
			var reasons = new List<string>();
			string status = b.Status(e, reasons);
			VolumeProfile p = e.Profile;
			long val, vah;
			long va = p.ValueArea(LevelsBuilder.ValueAreaPercent, out val, out vah);
			Func<long, string> px = t => (t * tickSize).ToString("0.##", ci);
			bool ib = e.Kind == ProfileKind.Rth && !e.InitialBalance.IsEmpty;
			return string.Join(",", new[]
			{
				e.TradeDate.ToString("yyyy-MM-dd", ci),
				e.Kind == ProfileKind.Session ? "SESION" : "RTH",
				status,
				string.Join("|", reasons),
				string.Join("+", e.Sources),
				TradeCsv.DayTypeCode(e.DayType),
				p.Trades.ToString(ci),
				p.TotalVolume.ToString(ci),
				TimeConv.IsoUtc(p.FirstUtc),
				TimeConv.IsoUtc(p.LastUtc),
				px(p.HighTicks),
				px(p.LowTicks),
				(p.VwapTicks * tickSize).ToString("0.000000", ci),
				px(p.PocTicks),
				px(vah),
				px(val),
				va.ToString(ci),
				(va * 100.0 / p.TotalVolume).ToString("0.00", ci),
				ib ? px(e.InitialBalance.HighTicks) : string.Empty,
				ib ? px(e.InitialBalance.LowTicks) : string.Empty
			});
		}
	}

	/// <summary>Lectura compacta de los niveles de una entrada (para el panel y el dibujo).</summary>
	public struct LevelsSnapshot
	{
		public bool Valid;
		public DateTime TradeDate;
		public string Status;
		public string Reasons;
		public double Poc, Vah, Val, Vwap, High, Low, IbHigh, IbLow;
		public long Volume;

		public static LevelsSnapshot Of(LevelsBuilder b, SessionLevelsEntry e, double tickSize)
		{
			var s = new LevelsSnapshot();
			if (e == null || e.Profile.IsEmpty) return s;
			var reasons = new List<string>();
			s.Valid = true;
			s.TradeDate = e.TradeDate;
			s.Status = b.Status(e, reasons);
			s.Reasons = string.Join("|", reasons);
			long val, vah;
			e.Profile.ValueArea(LevelsBuilder.ValueAreaPercent, out val, out vah);
			s.Poc = e.Profile.PocTicks * tickSize;
			s.Vah = vah * tickSize;
			s.Val = val * tickSize;
			s.Vwap = e.Profile.VwapTicks * tickSize;
			s.High = e.Profile.HighTicks * tickSize;
			s.Low = e.Profile.LowTicks * tickSize;
			s.IbHigh = e.InitialBalance.IsEmpty ? double.NaN : e.InitialBalance.HighTicks * tickSize;
			s.IbLow = e.InitialBalance.IsEmpty ? double.NaN : e.InitialBalance.LowTicks * tickSize;
			s.Volume = e.Profile.TotalVolume;
			return s;
		}
	}

	// ===================================================================================================
	// Barras de 1 minuto con perfil de volumen por precio: permiten estudiar muchos días sin guardar cada tick
	// (≈1 MB por día en vez de ≈0,9 GB). Con ellas se recalculan exactamente perfil, POC, VA, VWAP e IB, porque
	// todas las fronteras de sesión caen en minutos exactos.
	// ===================================================================================================

	/// <summary>
	/// Barra de 1 minuto de UNA fuente (HIST_TICKREPLAY, RT_LIVE, …). Apertura/cierre = primera/última operación en orden
	/// de llegada. El flujo (compra/venta estricta y barridos) solo tiene valor en tiempo real; en histórico queda en 0
	/// porque el clasificador no acredita la procedencia del Bid/Ask.
	/// </summary>
	public sealed class MinuteBar
	{
		public DateTime MinuteUtc;
		public string Source;
		public SessionInfo Session;      // del inicio del minuto (las fronteras de sesión son minutos exactos)
		public DayType DayType = DayType.Unknown;
		public long OpenTicks, HighTicks, LowTicks, CloseTicks;
		public long Volume, Trades;
		public DateTime FirstUtc, LastUtc;
		public long BuyVolume, SellVolume, SweepBuyVolume, SweepSellVolume;
		public readonly SortedDictionary<long, long> VolumeAt = new SortedDictionary<long, long>();
	}

	/// <summary>
	/// Agrega operaciones en barras de 1 minuto. Una barra nueva empieza cuando cambia el minuto o la fuente; si el flujo
	/// vuelve a un minuto anterior, ese minuto aparece en más de una fila (quien lee debe sumarlas). Operaciones con
	/// volumen ≤ 0 o precio fuera de la grilla no entran y se cuentan.
	/// </summary>
	public sealed class MinuteBarBuilder
	{
		private readonly SessionClock clock;
		private readonly double tickSize;
		private MinuteBar current;
		public long InvalidTrades;
		public long BarsClosed;

		public MinuteBarBuilder(SessionClock clock, double tickSize)
		{
			this.clock = clock;
			this.tickSize = tickSize;
		}

		public static DateTime MinuteOf(DateTime utc)
		{
			return new DateTime(utc.Ticks - utc.Ticks % TimeSpan.TicksPerMinute, DateTimeKind.Utc);
		}

		/// <summary>Agrega una operación. Devuelve la barra que quedó cerrada por esta operación, o null.</summary>
		public MinuteBar Add(string source, DateTime utc, double price, long volume, DayType dayType, Side strictSide, SweepSide sweep)
		{
			if (volume <= 0 || !PriceGrid.IsValidPrice(price, tickSize)) { InvalidTrades++; return null; }
			long t = PriceGrid.ToTicks(price, tickSize);
			DateTime m = MinuteOf(utc);
			MinuteBar done = null;
			if (current != null && (current.MinuteUtc != m || current.Source != source))
			{
				done = current;
				current = null;
				BarsClosed++;
			}
			if (current == null)
				current = new MinuteBar { MinuteUtc = m, Source = source, Session = clock.Describe(m), OpenTicks = t, HighTicks = t, LowTicks = t, FirstUtc = utc, LastUtc = utc };
			MinuteBar b = current;
			if (t > b.HighTicks) b.HighTicks = t;
			if (t < b.LowTicks) b.LowTicks = t;
			b.CloseTicks = t;
			b.Volume += volume;
			b.Trades++;
			if (utc < b.FirstUtc) b.FirstUtc = utc;
			if (utc > b.LastUtc) b.LastUtc = utc;
			long v;
			b.VolumeAt.TryGetValue(t, out v);
			b.VolumeAt[t] = v + volume;
			if (strictSide == Side.Buy) b.BuyVolume += volume;
			else if (strictSide == Side.Sell) b.SellVolume += volume;
			else if (sweep == SweepSide.Buy) b.SweepBuyVolume += volume;
			else if (sweep == SweepSide.Sell) b.SweepSellVolume += volume;
			if (dayType != DayType.Unknown) b.DayType = dayType;
			return done;
		}

		/// <summary>Cierra y devuelve la barra en curso (al terminar), o null.</summary>
		public MinuteBar Flush()
		{
			MinuteBar d = current;
			current = null;
			if (d != null) BarsClosed++;
			return d;
		}
	}

	public static class MinuteCsv
	{
		public const string Header =
			"minuto_utc,fuente,trade_date,ny,segmento,ib,dia,apertura,maximo,minimo,cierre,volumen,operaciones,primera_utc,ultima_utc," +
			"compra_estricta,venta_estricta,barrido_compra,barrido_venta,perfil";

		public static string Format(MinuteBar b, double tickSize)
		{
			var ci = CultureInfo.InvariantCulture;
			Func<long, string> px = t => (t * tickSize).ToString("0.##", ci);
			var prof = new StringBuilder(b.VolumeAt.Count * 12);
			foreach (KeyValuePair<long, long> kv in b.VolumeAt)
			{
				if (prof.Length > 0) prof.Append(' ');
				prof.Append(px(kv.Key)).Append(':').Append(kv.Value.ToString(ci));
			}
			var sb = new StringBuilder(160 + prof.Length);
			sb.Append(b.MinuteUtc.ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", ci)).Append(',');
			sb.Append(b.Source).Append(',');
			sb.Append(b.Session.TradeDate.ToString("yyyy-MM-dd", ci)).Append(',');
			sb.Append(b.Session.NyLocal.ToString("yyyy-MM-dd HH:mm", ci)).Append(',');
			sb.Append(b.Session.Segment.ToString().ToUpperInvariant()).Append(',');
			sb.Append(b.Session.InInitialBalance ? "1" : "0").Append(',');
			sb.Append(TradeCsv.DayTypeCode(b.DayType)).Append(',');
			sb.Append(px(b.OpenTicks)).Append(',').Append(px(b.HighTicks)).Append(',').Append(px(b.LowTicks)).Append(',').Append(px(b.CloseTicks)).Append(',');
			sb.Append(b.Volume.ToString(ci)).Append(',').Append(b.Trades.ToString(ci)).Append(',');
			sb.Append(TimeConv.IsoUtc(b.FirstUtc)).Append(',').Append(TimeConv.IsoUtc(b.LastUtc)).Append(',');
			sb.Append(b.BuyVolume.ToString(ci)).Append(',').Append(b.SellVolume.ToString(ci)).Append(',');
			sb.Append(b.SweepBuyVolume.ToString(ci)).Append(',').Append(b.SweepSellVolume.ToString(ci)).Append(',');
			sb.Append(prof.ToString());
			return sb.ToString();
		}
	}

	/// <summary>
	/// Barra de 1 segundo de UNA fuente, solo del horario RTH. Sirve para resolver el orden dentro del minuto en el backtest
	/// (qué tocó primero: el stop o el objetivo). Apertura/cierre = primera/última operación en orden de llegada.
	/// </summary>
	public sealed class SecondBar
	{
		public DateTime SecondUtc;
		public string Source;
		public SessionInfo Session;      // del inicio del segundo
		public long OpenTicks, HighTicks, LowTicks, CloseTicks;
		public long Volume, Trades;
	}

	/// <summary>
	/// Agrega operaciones RTH en barras de 1 segundo, con la misma regla que MinuteBarBuilder: barra nueva cuando cambia el
	/// segundo UTC o la fuente; volumen ≤ 0 o precio fuera de la grilla no entran (se cuentan). Las operaciones fuera de RTH
	/// se ignoran sin contarlas como inválidas. Quien llama pasa el segmento (constante dentro de cada minuto).
	/// </summary>
	public sealed class SecondBarBuilder
	{
		private readonly SessionClock clock;
		private readonly double tickSize;
		private SecondBar current;
		public long InvalidTrades;
		public long BarsClosed;

		public SecondBarBuilder(SessionClock clock, double tickSize)
		{
			this.clock = clock;
			this.tickSize = tickSize;
		}

		public static DateTime SecondOf(DateTime utc)
		{
			return new DateTime(utc.Ticks - utc.Ticks % TimeSpan.TicksPerSecond, DateTimeKind.Utc);
		}

		/// <summary>Agrega una operación. Devuelve la barra que quedó cerrada por esta operación, o null.</summary>
		public SecondBar Add(string source, DateTime utc, double price, long volume, SessionSegment segment)
		{
			if (segment != SessionSegment.Rth) return null;
			if (volume <= 0 || !PriceGrid.IsValidPrice(price, tickSize)) { InvalidTrades++; return null; }
			long t = PriceGrid.ToTicks(price, tickSize);
			DateTime sec = SecondOf(utc);
			SecondBar done = null;
			if (current != null && (current.SecondUtc != sec || current.Source != source))
			{
				done = current;
				current = null;
				BarsClosed++;
			}
			if (current == null)
				current = new SecondBar { SecondUtc = sec, Source = source, Session = clock.Describe(sec), OpenTicks = t, HighTicks = t, LowTicks = t };
			SecondBar b = current;
			if (t > b.HighTicks) b.HighTicks = t;
			if (t < b.LowTicks) b.LowTicks = t;
			b.CloseTicks = t;
			b.Volume += volume;
			b.Trades++;
			return done;
		}

		/// <summary>Cierra y devuelve la barra en curso (al terminar), o null.</summary>
		public SecondBar Flush()
		{
			SecondBar d = current;
			current = null;
			if (d != null) BarsClosed++;
			return d;
		}
	}

	public static class SecondCsv
	{
		public const string Header = "segundo_utc,fuente,trade_date,ny,apertura,maximo,minimo,cierre,volumen,operaciones";

		public static string Format(SecondBar b, double tickSize)
		{
			var ci = CultureInfo.InvariantCulture;
			Func<long, string> px = t => (t * tickSize).ToString("0.##", ci);
			var sb = new StringBuilder(96);
			sb.Append(b.SecondUtc.ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", ci)).Append(',');
			sb.Append(b.Source).Append(',');
			sb.Append(b.Session.TradeDate.ToString("yyyy-MM-dd", ci)).Append(',');
			sb.Append(b.Session.NyLocal.ToString("yyyy-MM-dd HH:mm:ss", ci)).Append(',');
			sb.Append(px(b.OpenTicks)).Append(',').Append(px(b.HighTicks)).Append(',').Append(px(b.LowTicks)).Append(',').Append(px(b.CloseTicks)).Append(',');
			sb.Append(b.Volume.ToString(ci)).Append(',').Append(b.Trades.ToString(ci));
			return sb.ToString();
		}
	}

	/// <summary>
	/// Carpeta de captura: el instalador escribe la ruta absoluta (p.ej. &lt;proyecto&gt;\evidencia) en
	/// Documents\NinjaTrader 8\MNQAMT\carpeta_capturas.txt. Si falta, es inválida o no existe, se usa la predeterminada.
	/// </summary>
	public static class CaptureFolder
	{
		public const string ConfigFileName = "carpeta_capturas.txt";

		public static string Resolve(string configText, string defaultDir, Func<string, bool> directoryExists, out string origin)
		{
			if (string.IsNullOrEmpty(configText)) { origin = "PREDETERMINADA"; return defaultDir; }
			string line = null;
			foreach (string raw in configText.Replace("\r", "").Split('\n'))
			{
				string t = raw.Trim().TrimStart('﻿').Trim();
				if (t.Length > 0) { line = t; break; }
			}
			if (line == null) { origin = "PREDETERMINADA"; return defaultDir; }
			try
			{
				if (line.IndexOfAny(Path.GetInvalidPathChars()) >= 0 || !Path.IsPathRooted(line))
				{
					origin = "CONFIG_INVALIDA";
					return defaultDir;
				}
				string full = Path.GetFullPath(line);
				if (!directoryExists(full))
				{
					origin = "CONFIG_NO_EXISTE";
					return defaultDir;
				}
				origin = "CONFIG";
				return full;
			}
			catch (Exception)
			{
				origin = "CONFIG_INVALIDA";
				return defaultDir;
			}
		}
	}

	public enum DataStatus { EnEspera = 0, Valido = 1, Incompleto = 2, Error = 3 }

	public struct ProbeHealth
	{
		public bool HasError;
		public string ErrorText;
		public bool InstrumentOk;
		public bool IsRealtime;
		public bool IsPlayback;
		public bool MarketInSession;       // según plantilla de NinjaTrader; false si se desconoce
		public long RealtimeTrades;
		public bool AccumulatorsConserved;
		public bool WriteToDisk;
		public long Dropped;
		public long WriteErrors;
		public bool QuoteStreamSeen;
		public bool SessionStartCovered;
		public long InterruptionsInSession;
		public long OverlapEvents;
		public bool IsContinuousContract;
	}

	public static class StatusEvaluator
	{
		public static DataStatus Evaluate(ProbeHealth h, List<string> reasons)
		{
			if (reasons == null) reasons = new List<string>();
			if (h.HasError) { reasons.Add("error interno: " + (h.ErrorText ?? "?")); return DataStatus.Error; }
			if (!h.InstrumentOk) { reasons.Add("instrumento o especificación distinta de MNQ (tick 0.25, USD 2/pt)"); return DataStatus.Error; }
			if (!h.AccumulatorsConserved) { reasons.Add("conservación de volumen violada"); return DataStatus.Error; }
			if (!h.IsRealtime) { reasons.Add("procesando histórico; sin datos en tiempo real todavía"); return DataStatus.EnEspera; }
			if (h.RealtimeTrades == 0)
			{
				reasons.Add(h.MarketInSession
					? "en sesión según plantilla, sin operaciones recibidas aún (no implica falla de conexión)"
					: "fuera de sesión según plantilla: sin operaciones esperadas");
				return DataStatus.EnEspera;
			}
			if (!h.WriteToDisk) reasons.Add("registro a disco desactivado");
			if (h.Dropped > 0) reasons.Add("registros descartados por cola llena: " + h.Dropped.ToString(CultureInfo.InvariantCulture));
			if (h.WriteErrors > 0) reasons.Add("errores de escritura: " + h.WriteErrors.ToString(CultureInfo.InvariantCulture));
			if (!h.QuoteStreamSeen) reasons.Add("sin flujo Bid/Ask observado: no se puede clasificar");
			if (!h.SessionStartCovered) reasons.Add("captura iniciada después del inicio de la sesión (parcial)");
			if (h.InterruptionsInSession > 0) reasons.Add("interrupciones de conexión en la sesión: " + h.InterruptionsInSession.ToString(CultureInfo.InvariantCulture));
			if (h.OverlapEvents > 0) reasons.Add("solapamiento histórico/tiempo real: " + h.OverlapEvents.ToString(CultureInfo.InvariantCulture) + " eventos");
			if (h.IsContinuousContract) reasons.Add("contrato continuo (fusión de vencimientos)");
			return reasons.Count > 0 ? DataStatus.Incompleto : DataStatus.Valido;
		}

		public static string Label(DataStatus s)
		{
			switch (s)
			{
				case DataStatus.Valido: return "VÁLIDO";
				case DataStatus.Incompleto: return "INCOMPLETO";
				case DataStatus.Error: return "ERROR";
				default: return "EN ESPERA";
			}
		}
	}
}
