// Pruebas del núcleo MnqAmt.Core con FIXTURES SINTÉTICOS.
// Validan cálculos y contabilidad; NO miden rentabilidad ni representan datos reales de mercado.
// Uso: CoreTests.exe [directorio_salida_para_captura_sintetica]

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;
using MnqAmt.Core;

static class CoreTests
{
	const double Tick = 0.25;
	static int pass, fail;

	static void Check(bool cond, string name)
	{
		if (cond) pass++;
		else { fail++; Console.WriteLine("FALLA: " + name); }
	}

	static QuoteInput Q(double bid, double ask, double ageSeconds = 0.1, bool verified = true)
	{
		return new QuoteInput { Bid = bid, Ask = ask, HasBid = !double.IsNaN(bid), HasAsk = !double.IsNaN(ask), ProvenanceVerified = verified, AgeSeconds = ageSeconds };
	}

	static int Main(string[] args)
	{
		Classifier();
		Accumulator();
		Substitution();
		Sessions();
		TimeConversion();
		Csv();
		Writer();
		Status();
		Folder();
		Sweeps();
		Profiles();
		Levels();
		BlockingWriter();
		MinuteBars();
		SecondBars();
		Rollover();
		if (args.Length > 0)
		{
			SyntheticCapture(args[0]);
			SyntheticSessions(args[0]);
		}
		Console.WriteLine(string.Format(CultureInfo.InvariantCulture, "PRUEBAS (sintéticas): {0} ok, {1} fallas", pass, fail));
		return fail == 0 ? 0 : 1;
	}

	static void Classifier()
	{
		var c = BidAskClassifier.Classify(100.50, 3, Q(100.25, 100.50), Tick, 60);
		Check(c.Side == Side.Buy && c.Reason == ClassReason.Classified && c.Position == QuotePosition.AtAsk, "operación en Ask => compra");

		c = BidAskClassifier.Classify(100.25, 2, Q(100.25, 100.50), Tick, 60);
		Check(c.Side == Side.Sell && c.Reason == ClassReason.Classified && c.Position == QuotePosition.AtBid, "operación en Bid => venta");

		c = BidAskClassifier.Classify(100.25, 1, Q(100.00, 100.50), Tick, 60);
		Check(c.Side == Side.Unclassified && c.Reason == ClassReason.InsideSpread && c.Position == QuotePosition.InsideSpread, "dentro del spread => no clasificado");

		c = BidAskClassifier.Classify(100.25, 1, Q(100.50, 100.25), Tick, 60);
		Check(c.Side == Side.Unclassified && c.Reason == ClassReason.CrossedOrLocked && c.Position == QuotePosition.InvalidQuote, "cotización cruzada => no clasificado");

		c = BidAskClassifier.Classify(100.25, 1, Q(100.25, 100.25), Tick, 60);
		Check(c.Reason == ClassReason.CrossedOrLocked, "cotización bloqueada (Bid == Ask) => no clasificado");

		var q = Q(100.25, 100.50); q.Bid = double.NaN; // dice tener Bid pero el valor es inválido
		c = BidAskClassifier.Classify(100.50, 1, q, Tick, 60);
		Check(c.Reason == ClassReason.InvalidQuote, "Bid NaN declarado presente => cotización inválida");

		c = BidAskClassifier.Classify(100.50, 1, Q(100.10, 100.50), Tick, 60);
		Check(c.Reason == ClassReason.InvalidQuote, "Bid fuera de la grilla de 0.25 => cotización inválida");

		c = BidAskClassifier.Classify(100.50, 1, Q(0, 100.50), Tick, 60);
		Check(c.Reason == ClassReason.InvalidQuote, "Bid = 0 => cotización inválida");

		c = BidAskClassifier.Classify(100.50, 1, Q(100.25, double.NaN), Tick, 60);
		Check(c.Side == Side.Unclassified && c.Reason == ClassReason.NoQuote && c.Position == QuotePosition.NotAvailable, "sin Ask => sin cotización");

		c = BidAskClassifier.Classify(100.50, 0, Q(100.25, 100.50), Tick, 60);
		Check(c.Side == Side.Unclassified && c.Reason == ClassReason.InvalidVolume, "volumen 0 (faltante) => volumen inválido");

		c = BidAskClassifier.Classify(100.50, -5, Q(100.25, 100.50), Tick, 60);
		Check(c.Reason == ClassReason.InvalidVolume, "volumen negativo => volumen inválido");

		c = BidAskClassifier.Classify(100.10, 1, Q(100.00, 100.25), Tick, 60);
		Check(c.Reason == ClassReason.InvalidPrice, "precio fuera de grilla => precio inválido");

		c = BidAskClassifier.Classify(double.NaN, 1, Q(100.00, 100.25), Tick, 60);
		Check(c.Reason == ClassReason.InvalidPrice, "precio NaN => precio inválido");

		c = BidAskClassifier.Classify(100.50, 1, Q(100.25, 100.50, 0.1, false), Tick, 60);
		Check(c.Side == Side.Unclassified && c.Reason == ClassReason.ProvenanceUnverified && c.Position == QuotePosition.AtAsk,
			"Bid/Ask sin procedencia acreditada (p.ej. Tick Replay) => no clasificado aunque el precio esté en el Ask");

		c = BidAskClassifier.Classify(100.50, 1, Q(100.25, 100.50, 61), Tick, 60);
		Check(c.Reason == ClassReason.StaleQuote, "cotización de 61 s con máximo 60 s => antigua");

		c = BidAskClassifier.Classify(100.50, 1, Q(100.25, 100.50, double.NaN), Tick, 60);
		Check(c.Reason == ClassReason.QuoteAgeUnknown, "antigüedad desconocida con control activo => no clasificado");

		c = BidAskClassifier.Classify(100.50, 1, Q(100.25, 100.50, double.NaN), Tick, 0);
		Check(c.Side == Side.Buy, "control de antigüedad desactivado (0) => clasifica");

		c = BidAskClassifier.Classify(100.75, 1, Q(100.25, 100.50), Tick, 60);
		Check(c.Reason == ClassReason.OutsideQuote && c.Position == QuotePosition.AboveAsk, "precio sobre el Ask => fuera de cotización, no clasificado");

		c = BidAskClassifier.Classify(100.00, 1, Q(100.25, 100.50), Tick, 60);
		Check(c.Reason == ClassReason.OutsideQuote && c.Position == QuotePosition.BelowBid, "precio bajo el Bid => fuera de cotización, no clasificado");

		// Precisión de punto flotante: 21000.25 representado con ruido
		c = BidAskClassifier.Classify(21000.25 + 1e-10, 1, Q(21000.00, 21000.25), Tick, 60);
		Check(c.Side == Side.Buy, "ruido de punto flotante no altera la clasificación");
	}

	static void Accumulator()
	{
		var acc = new FlowAccumulator();
		var cases = new[]
		{
			new { P = 100.50, V = 3L, Q = Q(100.25, 100.50) },   // compra 3
			new { P = 100.25, V = 2L, Q = Q(100.25, 100.50) },   // venta 2
			new { P = 100.25, V = 4L, Q = Q(100.00, 100.50) },   // dentro del spread 4
			new { P = 100.25, V = 1L, Q = Q(100.50, 100.25) },   // cruzada 1
			new { P = 100.50, V = 0L, Q = Q(100.25, 100.50) },   // volumen faltante
			new { P = 100.50, V = 5L, Q = Q(100.25, 100.50, 0.1, false) }, // procedencia dudosa 5
		};
		foreach (var x in cases)
			acc.Add(BidAskClassifier.Classify(x.P, x.V, x.Q, Tick, 60), x.V);

		Check(acc.Events == 6, "eventos procesados = 6");
		Check(acc.InvalidVolumeEvents == 1, "un evento con volumen faltante");
		Check(acc.ProcessedVolume == 15, "volumen procesado = 15 (excluye el faltante)");
		Check(acc.BuyVolume == 3 && acc.SellVolume == 2 && acc.UnclassifiedVolume == 10, "compra 3, venta 2, no clasificado 10");
		Check(acc.BuyVolume + acc.SellVolume + acc.UnclassifiedVolume == acc.ProcessedVolume, "conservación: compra + venta + no clasificado = procesado");
		Check(acc.Delta == 1, "delta = compra - venta = 1");
		Check(acc.IsConserved, "IsConserved incluye desglose por motivo");
		Check(acc.ReasonVolume[(int)ClassReason.InsideSpread] == 4 && acc.ReasonVolume[(int)ClassReason.CrossedOrLocked] == 1
			&& acc.ReasonVolume[(int)ClassReason.ProvenanceUnverified] == 5, "desglose por motivo");

		var copy = acc.Clone();
		acc.Add(BidAskClassifier.Classify(100.50, 7, Q(100.25, 100.50), Tick, 60), 7);
		Check(copy.BuyVolume == 3 && copy.ReasonVolume[(int)ClassReason.Classified] == 5 && acc.ReasonVolume[(int)ClassReason.Classified] == 12,
			"Clone no comparte arrays con el original");

		// Duplicados aparentes: dos operaciones idénticas (mismo instante, precio y volumen) se cuentan ambas.
		var dup = new FlowAccumulator();
		var cl = BidAskClassifier.Classify(100.50, 1, Q(100.25, 100.50), Tick, 60);
		dup.Add(cl, 1);
		dup.Add(cl, 1);
		Check(dup.Events == 2 && dup.BuyVolume == 2, "operaciones idénticas NO se eliminan automáticamente");

		// Desglose descriptivo de "fuera de cotización" por lado (no cambia la clasificación)
		var o = new FlowAccumulator();
		o.Add(BidAskClassifier.Classify(100.75, 2, Q(100.25, 100.50), Tick, 60), 2); // sobre el Ask
		o.Add(BidAskClassifier.Classify(100.00, 3, Q(100.25, 100.50), Tick, 60), 3); // bajo el Bid
		Check(o.OutsideAboveAskVolume == 2 && o.OutsideBelowBidVolume == 3 && o.UnclassifiedVolume == 5 && o.BuyVolume == 0 && o.SellVolume == 0 && o.IsConserved,
			"fuera de cotización: desglose sobre Ask / bajo Bid, sigue no clasificado");

		// Corrupción deliberada: debe detectarse
		var bad = new FlowAccumulator();
		bad.Add(cl, 1);
		bad.BuyVolume += 1;
		Check(!bad.IsConserved, "una alteración de volumen rompe la conservación");
	}

	static void Substitution()
	{
		var s = new SubstitutionDetector();
		for (int i = 0; i < 600; i++)
		{
			double p = 20000 + (i % 7) * Tick;
			s.Observe(p, p, p + Tick, Tick); // firma documentada: Bid = Last, Ask = Bid + 1 tick
		}
		Check(s.Verdict(500, 0.98) == "SUSTITUCION_PROBABLE", "600 eventos con Bid = Last y Ask = Bid + 1 tick => sustitución probable");

		var m = new SubstitutionDetector();
		for (int i = 0; i < 600; i++)
		{
			double p = 20000;
			if (i % 2 == 0) m.Observe(p, p, p + Tick, Tick); // en el Bid
			else m.Observe(p, p - Tick, p, Tick);            // en el Ask
		}
		Check(m.Verdict(500, 0.98) == "NO_CONCLUYENTE", "mezcla Bid/Ask => no concluyente");

		var few = new SubstitutionDetector();
		few.Observe(20000, 20000, 20000.25, Tick);
		Check(few.Verdict(500, 0.98) == "MUESTRA_INSUFICIENTE", "pocos eventos => muestra insuficiente");

		var none = new SubstitutionDetector();
		none.Observe(20000, double.NaN, double.NaN, Tick);
		Check(none.Verdict(500, 0.98) == "SIN_BIDASK_ASOCIADO", "sin Bid/Ask asociado");
	}

	static void Sessions()
	{
		var ny = SessionClock.FindNewYork();
		var clock = new SessionClock(ny);
		Func<int, int, int, int, int, int, DateTime> U = (y, mo, d, h, mi, s) => new DateTime(y, mo, d, h, mi, s, DateTimeKind.Utc);

		// Verano (EDT, UTC-4)
		var s = clock.Describe(U(2026, 7, 15, 13, 30, 0));
		Check(s.NyLocal.Hour == 9 && s.NyLocal.Minute == 30 && s.Segment == SessionSegment.Rth && s.InInitialBalance && s.TradeDate == new DateTime(2026, 7, 15), "EDT 13:30Z = 09:30 NY => RTH e IB");
		s = clock.Describe(U(2026, 7, 15, 14, 30, 0));
		Check(s.Segment == SessionSegment.Rth && !s.InInitialBalance, "10:30 NY => RTH, fuera de IB (fin exclusivo)");
		s = clock.Describe(U(2026, 7, 15, 13, 29, 59));
		Check(s.Segment == SessionSegment.Eth, "09:29:59 NY => ETH");

		// Invierno (EST, UTC-5)
		s = clock.Describe(U(2026, 1, 15, 14, 30, 0));
		Check(s.NyLocal.Hour == 9 && s.Segment == SessionSegment.Rth && s.InInitialBalance, "EST 14:30Z = 09:30 NY => RTH e IB");
		s = clock.Describe(U(2026, 1, 15, 21, 0, 0));
		Check(s.Segment == SessionSegment.Eth, "16:00 NY => ETH (fin RTH exclusivo)");
		s = clock.Describe(U(2026, 1, 15, 22, 30, 0));
		Check(s.Segment == SessionSegment.Closed && s.NominalClosed, "17:30 NY => pausa diaria");
		s = clock.Describe(U(2026, 1, 15, 23, 0, 0));
		Check(s.Segment == SessionSegment.Eth && s.TradeDate == new DateTime(2026, 1, 16), "18:00 NY => ETH de la fecha operativa siguiente");

		// Fin de semana
		s = clock.Describe(U(2026, 1, 17, 15, 0, 0));
		Check(s.Segment == SessionSegment.Closed, "sábado => cerrado");
		s = clock.Describe(U(2026, 1, 18, 23, 0, 0));
		Check(s.Segment == SessionSegment.Eth && s.TradeDate == new DateTime(2026, 1, 19), "domingo 18:00 NY => fecha operativa lunes");
		s = clock.Describe(U(2026, 1, 16, 22, 0, 0));
		Check(s.Segment == SessionSegment.Closed, "viernes 17:00 NY => cierre semanal");

		// Cambio de horario 2026: 8 de marzo (inicio EDT) y 1 de noviembre (fin EDT)
		s = clock.Describe(U(2026, 3, 6, 14, 30, 0));
		Check(s.NyLocal.Hour == 9 && s.Segment == SessionSegment.Rth, "viernes 6/3 (EST) 14:30Z => 09:30 NY");
		s = clock.Describe(U(2026, 3, 9, 13, 30, 0));
		Check(s.NyLocal.Hour == 9 && s.Segment == SessionSegment.Rth, "lunes 9/3 (EDT) 13:30Z => 09:30 NY");
		s = clock.Describe(U(2026, 11, 26, 14, 30, 0));
		Check(s.NyLocal.Hour == 9 && s.NyLocal.Minute == 30, "26/11/2026 (EST) 14:30Z => 09:30 NY");

		Check(clock.SessionStartUtc(new DateTime(2026, 11, 27)) == U(2026, 11, 26, 23, 0, 0), "inicio sesión 27/11/2026 = 26/11 18:00 EST = 23:00Z");
		Check(clock.SessionStartUtc(new DateTime(2026, 7, 15)) == U(2026, 7, 14, 22, 0, 0), "inicio sesión 15/7/2026 = 14/7 18:00 EDT = 22:00Z");
	}

	static void TimeConversion()
	{
		var ny = SessionClock.FindNewYork();
		bool amb, inv;
		DateTime u = TimeConv.ToUtc(new DateTime(2026, 11, 1, 1, 30, 0), ny, out amb, out inv);
		Check(amb && !inv, "01:30 NY del 1/11/2026 es ambigua");
		u = TimeConv.ToUtc(new DateTime(2026, 3, 8, 2, 30, 0), ny, out amb, out inv);
		Check(inv && !amb, "02:30 NY del 8/3/2026 es inválida");
		u = TimeConv.ToUtc(new DateTime(2026, 7, 15, 9, 30, 0), ny, out amb, out inv);
		Check(u == new DateTime(2026, 7, 15, 13, 30, 0) && u.Kind == DateTimeKind.Utc, "09:30 EDT => 13:30Z");

		TimeZoneInfo ar = null;
		try { ar = TimeZoneInfo.FindSystemTimeZoneById("Argentina Standard Time"); } catch (Exception) { }
		if (ar != null)
		{
			u = TimeConv.ToUtc(new DateTime(2026, 11, 26, 19, 0, 0), ar, out amb, out inv);
			Check(u == new DateTime(2026, 11, 26, 22, 0, 0), "19:00 Buenos Aires => 22:00Z");
		}
	}

	static TradeRecord SampleRecord(long seq, TradeSource src, double price, long vol, QuoteInput q, DateTime utc, SessionClock clock)
	{
		var r = new TradeRecord
		{
			Seq = seq, Source = src, NtTime = utc, Utc = utc, RecvUtc = src == TradeSource.RealtimeLive ? utc.AddMilliseconds(15) : DateTime.MinValue,
			Price = price, Volume = vol, QuoteOrigin = QuoteOrigin.Stream, Bid = q.Bid, Ask = q.Ask, BidSize = 10, AskSize = 12,
			QuoteAgeMs = q.AgeSeconds * 1000, AttachedBid = double.NaN, AttachedAsk = double.NaN,
			Class = BidAskClassifier.Classify(price, vol, q, Tick, 60), Session = clock.Describe(utc), DayType = DayType.Regular, Missing = ""
		};
		if (src != TradeSource.RealtimeLive) r.Missing = "recv_utc:HISTORICO";
		return r;
	}

	static void Csv()
	{
		var clock = new SessionClock(SessionClock.FindNewYork());
		int headerCols = TradeCsv.Header.Split(',').Length;
		var r = SampleRecord(1, TradeSource.RealtimeLive, 100.50, 3, Q(100.25, 100.50), new DateTime(2026, 7, 15, 13, 30, 0, DateTimeKind.Utc), clock);
		string line = TradeCsv.Format(r);
		Check(line.Split(',').Length == headerCols, "cantidad de columnas = encabezado");
		Check(line.Contains(",BUY_AT_ASK,OK,") && line.Contains(",RTH,1,REGULAR,"), "campos de clasificación y sesión");

		r.Bid = double.NaN; r.Ask = double.NaN; r.BidSize = -1; r.AskSize = -1; r.QuoteAgeMs = double.NaN; r.RecvUtc = DateTime.MinValue;
		r.Missing = "bid_ask:NO_RECIBIDA|recv_utc:HISTORICO";
		string[] f = TradeCsv.Format(r).Split(',');
		Check(f[6] == "" && f[10] == "" && f[11] == "" && f[12] == "" && f[13] == "" && f[14] == "", "datos no disponibles quedan vacíos (no se rellenan)");
		Check(f[20] == "NONE" && f[25] == "bid_ask:NO_RECIBIDA|recv_utc:HISTORICO", "columna sweep y motivo de faltantes registrados");
		r.Sweep = SweepSide.Buy;
		Check(TradeCsv.Format(r).Split(',')[20] == "BUY_SWEEP", "columna sweep = BUY_SWEEP");
	}

	sealed class GateWriter : TextWriter
	{
		public readonly ManualResetEventSlim Gate = new ManualResetEventSlim(false);
		public readonly List<string> Lines = new List<string>();
		public string FailOn;
		public override Encoding Encoding { get { return Encoding.UTF8; } }
		public override void WriteLine(string value)
		{
			Gate.Wait();
			if (FailOn != null && value == FailOn) throw new IOException("falla simulada");
			lock (Lines) Lines.Add(value);
		}
	}

	static void Writer()
	{
		// Caso normal
		var g = new GateWriter();
		g.Gate.Set();
		var w = new BoundedWriter<int>(g, i => i.ToString(CultureInfo.InvariantCulture), 1000, "t1", "h");
		for (int i = 0; i < 500; i++) w.TryEnqueue(i);
		Check(w.Complete(5000), "escritor termina");
		Check(w.Written == 500 && w.Dropped == 0 && g.Lines.Count == 501 && g.Lines[0] == "h" && g.Lines[500] == "499", "500 registros escritos en orden con encabezado");

		// Cola llena: el productor no se bloquea, descarta y cuenta
		var g2 = new GateWriter();
		var w2 = new BoundedWriter<int>(g2, i => i.ToString(CultureInfo.InvariantCulture), 10, "t2", null);
		var sw = System.Diagnostics.Stopwatch.StartNew();
		for (int i = 0; i < 100; i++) w2.TryEnqueue(i);
		long producerMs = sw.ElapsedMilliseconds;
		Check(producerMs < 1000, "el productor no se bloquea con la cola llena");
		Check(w2.Dropped > 0 && w2.Offered == w2.Enqueued + w2.Dropped, "descartes contados: ofrecidos = encolados + descartados");
		g2.Gate.Set();
		Check(w2.Complete(5000), "escritor termina tras liberar");
		Check(w2.Written == w2.Enqueued && g2.Lines.Count == w2.Written, "todo lo encolado se escribe");

		// Error de escritura: se cuenta y no detiene el resto
		var g3 = new GateWriter { FailOn = "5" };
		g3.Gate.Set();
		var w3 = new BoundedWriter<int>(g3, i => i.ToString(CultureInfo.InvariantCulture), 100, "t3", null);
		for (int i = 0; i < 10; i++) w3.TryEnqueue(i);
		w3.Complete(5000);
		Check(w3.WriteErrors == 1 && w3.Written == 9 && w3.LastError != null, "error de escritura contado; continúa con el resto");

		// Encolar después de cerrar = descarte contado, sin excepción
		Check(!w3.TryEnqueue(99) && w3.Dropped == 1, "encolar tras cerrar se cuenta como descarte");
	}

	static void Status()
	{
		var ok = new ProbeHealth
		{
			InstrumentOk = true, IsRealtime = true, MarketInSession = true, RealtimeTrades = 10, AccumulatorsConserved = true,
			WriteToDisk = true, QuoteStreamSeen = true, SessionStartCovered = true
		};
		var reasons = new List<string>();
		Check(StatusEvaluator.Evaluate(ok, reasons) == DataStatus.Valido && reasons.Count == 0, "todo correcto => VÁLIDO");

		var h = ok; h.HasError = true; h.ErrorText = "x";
		Check(StatusEvaluator.Evaluate(h, new List<string>()) == DataStatus.Error, "error interno => ERROR");
		h = ok; h.InstrumentOk = false;
		Check(StatusEvaluator.Evaluate(h, new List<string>()) == DataStatus.Error, "instrumento distinto de MNQ => ERROR");
		h = ok; h.AccumulatorsConserved = false;
		Check(StatusEvaluator.Evaluate(h, new List<string>()) == DataStatus.Error, "conservación violada => ERROR");
		h = ok; h.IsRealtime = false;
		Check(StatusEvaluator.Evaluate(h, new List<string>()) == DataStatus.EnEspera, "histórico => EN ESPERA");
		h = ok; h.RealtimeTrades = 0; h.MarketInSession = false; reasons.Clear();
		Check(StatusEvaluator.Evaluate(h, reasons) == DataStatus.EnEspera && reasons[0].Contains("fuera de sesión"), "mercado cerrado sin operaciones => EN ESPERA, no falla de conexión");
		h = ok; h.Dropped = 3;
		Check(StatusEvaluator.Evaluate(h, new List<string>()) == DataStatus.Incompleto, "descartes => INCOMPLETO");
		h = ok; h.SessionStartCovered = false;
		Check(StatusEvaluator.Evaluate(h, new List<string>()) == DataStatus.Incompleto, "captura parcial => INCOMPLETO");
		h = ok; h.QuoteStreamSeen = false;
		Check(StatusEvaluator.Evaluate(h, new List<string>()) == DataStatus.Incompleto, "sin Bid/Ask => INCOMPLETO");
		h = ok; h.OverlapEvents = 1;
		Check(StatusEvaluator.Evaluate(h, new List<string>()) == DataStatus.Incompleto, "solapamiento histórico/RT => INCOMPLETO");
	}

	// Aplica clasificación estricta + barrido a una operación (bid/ask del flujo, mismo formato que el indicador).
	static SweepSide Step(SweepTracker t, DateTime ts, double px, double bid, double ask, out Classification c)
	{
		c = BidAskClassifier.Classify(px, 1, Q(bid, ask), Tick, 60);
		return t.Evaluate(c, ts, px, bid, ask, Tick);
	}

	static void Sweeps()
	{
		Classification c;
		var t0 = new DateTime(2026, 11, 26, 20, 35, 52, 913);
		var t1 = t0.AddMilliseconds(1);

		// Barrido comprador: anclado en compra en el Ask, mismo ms, cotización sin cambios, precio no decreciente.
		var t = new SweepTracker();
		Check(Step(t, t0, 26254.50, 26253.75, 26254.50, out c) == SweepSide.None && c.Side == Side.Buy, "ancla: compra exactamente en el Ask");
		Check(Step(t, t0, 26254.75, 26253.75, 26254.50, out c) == SweepSide.Buy && c.Reason == ClassReason.OutsideQuote, "1 tick sobre el Ask, mismo ms => BUY_SWEEP");
		Check(Step(t, t0, 26254.75, 26253.75, 26254.50, out c) == SweepSide.Buy, "mismo precio dentro del barrido => BUY_SWEEP");
		Check(Step(t, t0, 26255.25, 26253.75, 26254.50, out c) == SweepSide.Buy, "precio mayor dentro del barrido => BUY_SWEEP");
		Check(Step(t, t0, 26255.00, 26253.75, 26254.50, out c) == SweepSide.None && c.Side == Side.Unclassified, "retroceso de precio rompe la cadena (sigue no clasificado)");
		Check(Step(t, t0, 26255.25, 26253.75, 26254.50, out c) == SweepSide.None, "tras romperse, la cadena no se reanuda sin nueva ancla");

		// Otro milisegundo => no es barrido
		t = new SweepTracker();
		Step(t, t0, 26254.50, 26253.75, 26254.50, out c);
		Check(Step(t, t1, 26254.75, 26253.75, 26254.50, out c) == SweepSide.None, "distinto timestamp => no barrido");

		// Cotización cambió entre ambas => no barrido
		t = new SweepTracker();
		Step(t, t0, 26254.50, 26253.75, 26254.50, out c);
		Check(Step(t, t0, 26255.00, 26254.00, 26254.75, out c) == SweepSide.None, "cotización actualizada en el medio => no barrido");

		// Sin ancla: la primera operación ya está fuera de la cotización
		t = new SweepTracker();
		Check(Step(t, t0, 26254.75, 26253.75, 26254.50, out c) == SweepSide.None, "primera del instante fuera de cotización (sin ancla) => no barrido");
		Check(Step(t, t0, 26255.00, 26253.75, 26254.50, out c) == SweepSide.None, "cadena sin ancla sigue sin barrido");

		// Lado contrario: ancla vendedora y luego sobre el Ask
		t = new SweepTracker();
		Step(t, t0, 26253.75, 26253.75, 26254.50, out c);
		Check(c.Side == Side.Sell && Step(t, t0, 26254.75, 26253.75, 26254.50, out c) == SweepSide.None, "ancla en el Bid no habilita barrido comprador");

		// Barrido vendedor simétrico
		t = new SweepTracker();
		Step(t, t0, 26252.25, 26252.25, 26253.25, out c);
		Check(Step(t, t0, 26252.00, 26252.25, 26253.25, out c) == SweepSide.Sell, "1 tick bajo el Bid tras venta en el Bid => SELL_SWEEP");
		Check(Step(t, t0, 26251.75, 26252.25, 26253.25, out c) == SweepSide.Sell, "precio menor dentro del barrido vendedor => SELL_SWEEP");
		Check(Step(t, t0, 26252.00, 26252.25, 26253.25, out c) == SweepSide.None, "rebote dentro del barrido vendedor rompe la cadena");

		// Reset (desconexión) rompe la cadena; cotización ausente también
		t = new SweepTracker();
		Step(t, t0, 26254.50, 26253.75, 26254.50, out c);
		t.Reset();
		Check(Step(t, t0, 26254.75, 26253.75, 26254.50, out c) == SweepSide.None, "Reset (desconexión) rompe la cadena");
		t = new SweepTracker();
		Step(t, t0, 26254.50, 26253.75, 26254.50, out c);
		c = BidAskClassifier.Classify(26254.75, 1, Q(double.NaN, double.NaN), Tick, 60);
		Check(t.Evaluate(c, t0, 26254.75, double.NaN, double.NaN, Tick) == SweepSide.None, "sin cotización => no barrido");
		Check(Step(t, t0, 26254.75, 26253.75, 26254.50, out c) == SweepSide.None, "tras operación sin cotización la cadena queda rota");

		// Acumulador: el barrido es un subconjunto del volumen fuera de cotización; el delta estricto no cambia.
		var acc = new FlowAccumulator();
		var anchor = BidAskClassifier.Classify(100.50, 2, Q(100.25, 100.50), Tick, 60);
		var above = BidAskClassifier.Classify(100.75, 3, Q(100.25, 100.50), Tick, 60);
		var below = BidAskClassifier.Classify(100.00, 4, Q(100.25, 100.50), Tick, 60);
		acc.Add(anchor, 2, SweepSide.None);
		acc.Add(above, 3, SweepSide.Buy);
		acc.Add(below, 4, SweepSide.None); // fuera de cotización sin barrido
		Check(acc.Delta == 2 && acc.ExtendedDelta == 5 && acc.SweepBuyVolume == 3 && acc.ExtendedUnclassifiedVolume == 4, "delta estricto 2, delta con barridos 5, no clasif. extendido 4");
		Check(acc.ExtendedBuyVolume + acc.ExtendedSellVolume + acc.ExtendedUnclassifiedVolume == acc.ProcessedVolume && acc.IsConserved, "conservación de la métrica secundaria");
		acc.Add(anchor, 1, SweepSide.Sell); // barrido inconsistente: operación clasificada
		Check(acc.SweepRejected == 1 && acc.SweepSellVolume == 0 && !acc.IsConserved, "barrido inconsistente se rechaza y se marca (no conservado)");
		var copy = new FlowAccumulator();
		copy.Add(above, 3, SweepSide.Buy);
		var cl = copy.Clone();
		copy.Add(above, 3, SweepSide.Buy);
		Check(cl.SweepBuyVolume == 3 && copy.SweepBuyVolume == 6, "Clone copia la métrica secundaria");
	}

	static VolumeProfile MakeProfile(long firstTick, params long[] vols)
	{
		var p = new VolumeProfile();
		var t0 = new DateTime(2026, 11, 24, 15, 0, 0, DateTimeKind.Utc);
		for (int i = 0; i < vols.Length; i++)
			if (vols[i] > 0) p.Add(firstTick + i, vols[i], t0.AddSeconds(i));
		return p;
	}

	static void Profiles()
	{
		long val, vah, va;
		var p = MakeProfile(100, 10, 20, 50, 15, 5);
		va = p.ValueArea(70, out val, out vah);
		Check(p.PocTicks == 102 && val == 101 && vah == 102 && va == 70, "VA 70%: desde POC 102 se agrega el lado con más volumen (abajo 20 > arriba 15)");
		Check(Math.Abs(p.VwapTicks - (100 * 10 + 101 * 20 + 102 * 50 + 103 * 15 + 104 * 5) / 100.0) < 1e-12, "VWAP = Σ(precio·volumen)/Σvolumen");
		Check(p.HighTicks == 104 && p.LowTicks == 100 && p.TotalVolume == 100 && p.Trades == 5, "máximo, mínimo, volumen y operaciones");

		p = MakeProfile(100, 10, 30, 40, 30, 10);
		va = p.ValueArea(70, out val, out vah);
		Check(p.PocTicks == 102 && val == 101 && vah == 103 && va == 100, "empate arriba/abajo => se agregan ambos lados");

		p = MakeProfile(100, 30, 10, 30);
		Check(p.PocTicks == 100, "POC empatado y equidistante del centro => el precio más bajo");
		p = MakeProfile(100, 5, 30, 10, 30, 5, 5);
		Check(p.PocTicks == 103, "POC empatado => el más cercano al centro del rango");

		p = MakeProfile(100, 50, 0, 0, 0, 50);
		va = p.ValueArea(70, out val, out vah);
		Check(p.PocTicks == 100 && val == 100 && vah == 104 && va == 100, "ticks sin operaciones cuentan como volumen 0 al expandir");

		p = MakeProfile(100, 7, 3);
		va = p.ValueArea(70, out val, out vah);
		Check(val == 100 && vah == 100 && va == 7, "umbral exacto: 7 de 10 = 70% => no expande");

		var empty = new VolumeProfile();
		empty.Add(100, 0, DateTime.UtcNow);
		Check(empty.IsEmpty && empty.Trades == 0 && double.IsNaN(empty.VwapTicks), "volumen 0 no entra al perfil");
	}

	static void Levels()
	{
		var clock = new SessionClock(SessionClock.FindNewYork());
		Func<int, int, int, int, DateTime> U = (d, h, m, s) => new DateTime(2026, 11, d, h, m, s, DateTimeKind.Utc);
		var reasons = new List<string>();

		// Fecha operativa martes 24/11/2026 (EST): sesión 23/11 23:00Z → 24/11 22:00Z; RTH 14:30Z–21:00Z; IB hasta 15:30Z
		var b = new LevelsBuilder(clock, Tick);
		long seq = 0;
		b.Add(++seq, "HIST_TICKREPLAY", U(23, 23, 0, 30), 21000.00, 2, DayType.Regular);  // apertura ETH
		b.Add(++seq, "HIST_TICKREPLAY", U(24, 14, 30, 0), 21010.00, 5, DayType.Regular);  // RTH + IB
		b.Add(++seq, "HIST_TICKREPLAY", U(24, 15, 29, 59), 21012.00, 1, DayType.Regular); // último segundo del IB
		b.Add(++seq, "HIST_TICKREPLAY", U(24, 15, 30, 0), 21020.00, 3, DayType.Regular);  // RTH fuera del IB
		b.Add(++seq, "HIST_TICKREPLAY", U(24, 20, 59, 0), 20990.00, 4, DayType.Regular);  // final de RTH
		b.Add(++seq, "HIST_TICKREPLAY", U(24, 21, 58, 0), 20995.00, 1, DayType.Regular);  // ETH antes de las 17:00 ET
		b.Add(++seq, "HIST_TICKREPLAY", U(24, 22, 30, 0), 20995.00, 1, DayType.Regular);  // pausa diaria => inválida
		b.Add(++seq, "RT_LIVE", U(25, 1, 0, 0), 21000.00, 1, DayType.Regular);            // sesión siguiente, en curso
		var list = new List<SessionLevelsEntry>(b.Entries);
		Check(list.Count == 3 && b.InvalidRows == 1, "3 perfiles (sesión 24, RTH 24, sesión 25) y 1 operación fuera de horario");
		SessionLevelsEntry s24 = list[0], r24 = list[1], s25 = list[2];
		Check(s24.Kind == ProfileKind.Session && s24.Profile.Trades == 6 && s24.Profile.TotalVolume == 16, "sesión completa 24: 6 operaciones, 16 contratos");
		Check(r24.Kind == ProfileKind.Rth && r24.Profile.Trades == 4 && r24.Profile.TotalVolume == 13, "RTH 24: 4 operaciones, 13 contratos");
		Check(r24.InitialBalance.HighTicks == PriceGrid.ToTicks(21012.00, Tick) && r24.InitialBalance.LowTicks == PriceGrid.ToTicks(21010.00, Tick),
			"IB 09:30–10:30 ET: máximo 21012, mínimo 21010 (10:30 queda afuera)");
		reasons.Clear();
		Check(b.Status(s24, reasons) == "COMPLETO" && reasons.Count == 0, "sesión 24 cubierta de punta a punta => COMPLETO");
		reasons.Clear();
		Check(b.Status(r24, reasons) == "COMPLETO", "RTH 24 => COMPLETO");
		reasons.Clear();
		Check(b.Status(s25, reasons) == "INCOMPLETO" && reasons.Contains("inicio_tardio") && reasons.Contains("captura_termina_antes_del_cierre"),
			"sesión en curso que empezó tarde => INCOMPLETO (inicio_tardio, captura_termina_antes_del_cierre)");

		string line = LevelsCsv.Format(b, s24, Tick);
		Check(line.Split(',').Length == LevelsCsv.Header.Split(',').Length && line.StartsWith("2026-11-24,SESION,COMPLETO,,HIST_TICKREPLAY,REGULAR,6,16,"),
			"formato de niveles: columnas y encabezado");

		// Cierre especial (27/11/2026, EST): la hora real del cierre no se conoce; se exige llegar a las 13:00 ET (18:00Z) con 5 min de tolerancia
		b = new LevelsBuilder(clock, Tick);
		b.Add(1, "RT_LIVE", U(26, 23, 0, 10), 21000.00, 1, DayType.SpecialClose);
		b.Add(2, "RT_LIVE", U(27, 18, 14, 59), 21001.00, 1, DayType.SpecialClose); // cierre real 13:15 ET
		reasons.Clear();
		Check(b.Status(new List<SessionLevelsEntry>(b.Entries)[0], reasons) == "ESPECIAL" && reasons[0] == "cierre_especial_o_feriado", "cierre especial hasta 13:15 ET => ESPECIAL");

		// Captura que se corta la noche anterior (caso real: Tick Replay del 26/11 que terminó 20:59 ET) => INCOMPLETO, no ESPECIAL
		b = new LevelsBuilder(clock, Tick);
		b.Add(1, "HIST_TICKREPLAY", U(26, 23, 0, 0), 21000.00, 1, DayType.SpecialClose);
		b.Add(2, "RT_LIVE", U(27, 1, 59, 45), 21001.00, 1, DayType.SpecialClose);
		reasons.Clear();
		Check(b.Status(new List<SessionLevelsEntry>(b.Entries)[0], reasons) == "INCOMPLETO" && reasons.Contains("captura_termina_antes_del_cierre"),
			"día especial con la captura cortada antes de las 13:00 ET => INCOMPLETO (captura_termina_antes_del_cierre)");

		// Datos del día especial cortados aunque la captura siga (carga histórica de varios días) => INCOMPLETO (fin_temprano); borde 12:55 ET
		foreach (var c in new[] { new { Last = U(27, 17, 54, 59), Want = "INCOMPLETO" }, new { Last = U(27, 17, 55, 0), Want = "ESPECIAL" } })
		{
			b = new LevelsBuilder(clock, Tick);
			b.Add(1, "HIST_TICKBAR", U(26, 23, 0, 0), 21000.00, 1, DayType.SpecialClose);
			b.Add(2, "HIST_TICKBAR", c.Last, 21001.00, 1, DayType.SpecialClose);
			b.Add(3, "HIST_TICKBAR", U(29, 23, 0, 0), 21002.00, 1, DayType.Regular); // sesión siguiente: la captura siguió
			reasons.Clear();
			string st = b.Status(new List<SessionLevelsEntry>(b.Entries)[0], reasons);
			Check(st == c.Want && (st == "ESPECIAL" || reasons.Contains("fin_temprano")),
				"día especial con último dato " + c.Last.ToString("HH:mm:ss") + "Z => " + c.Want);
		}

		// Registros perdidos (hueco de secuencia en tiempo real), incluso si el hueco cae justo antes de una fila inválida
		b = new LevelsBuilder(clock, Tick);
		b.Add(1, "RT_LIVE", U(24, 15, 0, 0), 21000.00, 1, DayType.Regular);
		b.Add(3, "RT_LIVE", U(24, 15, 0, 1), 21000.00, 0, DayType.Regular); // hueco + volumen 0
		b.Add(4, "RT_LIVE", U(24, 15, 0, 2), 21000.25, 1, DayType.Regular);
		reasons.Clear();
		b.Status(new List<SessionLevelsEntry>(b.Entries)[0], reasons);
		Check(reasons.Contains("registros_perdidos"), "hueco de secuencia antes de una fila inválida se registra igual");

		// Solapamiento: operación en vivo anterior al último histórico
		b = new LevelsBuilder(clock, Tick);
		b.Add(1, "HIST_TICKREPLAY", U(24, 15, 0, 0), 21000.00, 1, DayType.Regular);
		b.Add(2, "RT_LIVE", U(24, 14, 59, 59), 21000.00, 1, DayType.Regular);
		reasons.Clear();
		b.Status(new List<SessionLevelsEntry>(b.Entries)[0], reasons);
		Check(reasons.Contains("solapamiento_hist_vivo"), "solapamiento histórico/vivo => marcado");
	}

	static void BlockingWriter()
	{
		var g = new GateWriter();
		var w = new BoundedWriter<int>(g, i => i.ToString(CultureInfo.InvariantCulture), 5, "tb", null);
		new Thread(() => { Thread.Sleep(200); g.Gate.Set(); }) { IsBackground = true }.Start();
		for (int i = 0; i < 50; i++) w.Enqueue(i, 5000);
		w.Complete(5000);
		bool ordered = true;
		for (int i = 0; i < g.Lines.Count; i++) ordered &= g.Lines[i] == i.ToString(CultureInfo.InvariantCulture);
		Check(w.Dropped == 0 && w.Written == 50 && ordered, "escritura con espera (histórico/replay): 50 de 50, en orden, sin descartes con cola de 5");
	}

	// Captura SINTÉTICA de varias sesiones (histórico + vivo, feriado, hueco, fila inválida) para contrastar
	// los niveles de MnqOffline.exe (C#) con tools/amt_levels.py (Python).
	static void SyntheticSessions(string dir)
	{
		var clock = new SessionClock(SessionClock.FindNewYork());
		string path = Path.Combine(dir, "SYNTHETIC_sessions_trades.csv");
		var sw = new StreamWriter(path, false, new UTF8Encoding(false));
		var w = new BoundedWriter<TradeRecord>(sw, TradeCsv.Format, 100000, "sessions", TradeCsv.Header);
		var rnd = new Random(777);
		// Igual que el indicador: barras de 1 minuto y niveles en proceso (secuencia propia, sin huecos; rollover 24/11 de prueba)
		var mb = new MinuteBarBuilder(clock, Tick);
		var mwr = new BoundedWriter<MinuteBar>(new StreamWriter(Path.Combine(dir, "SYNTHETIC_sessions_minutos.csv"), false, new UTF8Encoding(false)),
			x => MinuteCsv.Format(x, Tick), 100000, "sessions-min", MinuteCsv.Header);
		var inproc = new LevelsBuilder(clock, Tick) { ContractFromTradeDate = new DateTime(2026, 11, 24) };
		long inSeq = 0;
		DateTime t = new DateTime(2026, 11, 22, 23, 0, 20, DateTimeKind.Utc);   // domingo 18:00:20 ET
		DateTime end = new DateTime(2026, 11, 27, 3, 0, 0, DateTimeKind.Utc);
		DateTime liveFrom = new DateTime(2026, 11, 26, 23, 35, 0, DateTimeKind.Utc);
		double px = 21000.00;
		long seq = 0;
		bool gapDone = false, haltDone = false;
		int n = 0;
		while (t < end)
		{
			SessionInfo s = clock.Describe(t);
			// Thanksgiving: el jueves 26/11 (día calendario NY) se pausa a las 13:00 ET y reabre a las 18:00 ET
			bool thanksgivingHalt = s.NyLocal.Date == new DateTime(2026, 11, 26) && s.NyLocal.TimeOfDay >= new TimeSpan(13, 0, 0) && s.NyLocal.TimeOfDay < new TimeSpan(18, 0, 0);
			bool closed = s.NominalClosed || thanksgivingHalt;
			if (closed && !(haltDone == false && s.NyLocal.TimeOfDay > new TimeSpan(17, 30, 0) && s.NyLocal.DayOfWeek == DayOfWeek.Tuesday))
			{
				t = t.AddSeconds(rnd.Next(60, 240));
				continue;
			}
			if (closed) haltDone = true; // una sola operación en la pausa diaria del martes (debe quedar inválida)
			px += Tick * (rnd.Next(5) - 2);
			long vol = rnd.Next(40) == 0 ? 0 : rnd.Next(1, 6);
			bool live = t >= liveFrom;
			seq++;
			if (live && !gapDone && rnd.Next(10) == 0) { seq++; gapDone = true; } // un hueco de secuencia en el vivo
			DayType dt = s.TradeDate >= new DateTime(2026, 11, 26) ? DayType.SpecialClose : DayType.Regular;
			var q = Q(px - Tick, px, 0.1, live);
			var r = new TradeRecord
			{
				Seq = seq, Source = live ? TradeSource.RealtimeLive : TradeSource.HistoricalTickReplay, NtTime = t, Utc = t,
				RecvUtc = live ? t.AddMilliseconds(170) : DateTime.MinValue, Price = px, Volume = vol,
				QuoteOrigin = live ? QuoteOrigin.Stream : QuoteOrigin.Attached,
				Bid = live ? q.Bid : double.NaN, Ask = live ? q.Ask : double.NaN, BidSize = -1, AskSize = -1, QuoteAgeMs = double.NaN,
				AttachedBid = q.Bid, AttachedAsk = q.Ask, Class = BidAskClassifier.Classify(px, vol, q, Tick, 0),
				Session = s, DayType = dt, Missing = live ? "" : "recv_utc:HISTORICO|bid_ask:PROCEDENCIA_NO_ACREDITADA"
			};
			w.Enqueue(r, -1);
			string srcCode = TradeCsv.SourceCode(r.Source);
			inproc.Add(++inSeq, srcCode, t, px, vol, dt, s);
			MinuteBar closedBar = mb.Add(srcCode, t, px, vol, dt, r.Class.Side, SweepSide.None);
			if (closedBar != null) mwr.Enqueue(closedBar, -1);
			n++;
			t = t.AddSeconds(rnd.Next(60, 240));
		}
		w.Complete(10000);
		MinuteBar lastBar = mb.Flush();
		if (lastBar != null) mwr.Enqueue(lastBar, -1);
		mwr.Complete(10000);
		var lv = new StringBuilder();
		lv.AppendLine(LevelsCsv.Header);
		foreach (SessionLevelsEntry e in inproc.Entries) lv.AppendLine(LevelsCsv.Format(inproc, e, Tick));
		File.WriteAllText(Path.Combine(dir, "SYNTHETIC_sessions_niveles_nt.csv"), lv.ToString(), new UTF8Encoding(false));
		Check(mwr.Written == mb.BarsClosed && mb.BarsClosed > 1000, "barras de 1 minuto sintéticas escritas (" + mb.BarsClosed + ")");
		Check(w.Written == n && gapDone && haltDone, "captura sintética de sesiones generada (" + n + " operaciones, con hueco y operación en pausa)");
		Console.WriteLine("Captura SINTÉTICA de sesiones: " + path);
	}

	static void MinuteBars()
	{
		var clock = new SessionClock(SessionClock.FindNewYork());
		var b = new MinuteBarBuilder(clock, Tick);
		DateTime m0 = new DateTime(2026, 11, 24, 14, 31, 0, DateTimeKind.Utc); // 09:31 ET
		Func<double, long> T = p => PriceGrid.ToTicks(p, Tick);
		const string H = "HIST_TICKREPLAY";
		Check(b.Add(H, m0.AddSeconds(1), 21000.25, 2, DayType.Regular, Side.Unclassified, SweepSide.None) == null, "minuto: la primera operación abre la barra");
		b.Add(H, m0.AddSeconds(10), 21001.00, 3, DayType.Regular, Side.Unclassified, SweepSide.None);
		b.Add(H, m0.AddSeconds(20), 20999.75, 1, DayType.Regular, Side.Unclassified, SweepSide.None);
		b.Add(H, m0.AddSeconds(30), 21000.25, 4, DayType.Regular, Side.Unclassified, SweepSide.None);
		Check(b.Add(H, m0.AddSeconds(40), 21000.00, 0, DayType.Regular, Side.Unclassified, SweepSide.None) == null && b.InvalidTrades == 1, "minuto: volumen 0 no entra y se cuenta");
		Check(b.Add(H, m0.AddSeconds(41), 21000.10, 1, DayType.Regular, Side.Unclassified, SweepSide.None) == null && b.InvalidTrades == 2, "minuto: precio fuera de grilla no entra");
		MinuteBar d = b.Add(H, m0.AddSeconds(61), 21002.00, 1, DayType.Regular, Side.Unclassified, SweepSide.None);
		Check(d != null && d.MinuteUtc == m0 && d.OpenTicks == T(21000.25) && d.HighTicks == T(21001) && d.LowTicks == T(20999.75) && d.CloseTicks == T(21000.25),
			"minuto: OHLC en orden de llegada");
		Check(d.Volume == 10 && d.Trades == 4 && d.VolumeAt[T(21000.25)] == 6 && d.VolumeAt.Count == 3, "minuto: volumen, operaciones y perfil");
		Check(d.FirstUtc == m0.AddSeconds(1) && d.LastUtc == m0.AddSeconds(30), "minuto: primera y última operación válidas");
		Check(d.Session.Segment == SessionSegment.Rth && d.Session.InInitialBalance && d.Session.TradeDate == new DateTime(2026, 11, 24), "minuto: sesión del inicio del minuto");
		string line = MinuteCsv.Format(d, Tick);
		Check(line.Split(',').Length == MinuteCsv.Header.Split(',').Length, "minuto CSV: columnas = encabezado");
		Check(line.StartsWith("2026-11-24T14:31:00Z,HIST_TICKREPLAY,2026-11-24,2026-11-24 09:31,RTH,1,REGULAR,21000.25,21001,20999.75,21000.25,10,4,2026-11-24T14:31:01.0000000Z,")
			&& line.EndsWith(",0,0,0,0,20999.75:1 21000.25:6 21001:3"), "minuto CSV: formato de la fila");
		MinuteBar d2 = b.Add("RT_LIVE", m0.AddSeconds(62), 21002.00, 2, DayType.Regular, Side.Buy, SweepSide.None);
		Check(d2 != null && d2.Source == H && d2.Volume == 1 && d2.MinuteUtc == m0.AddMinutes(1), "minuto: cambio de fuente dentro del minuto => barra nueva");
		b.Add("RT_LIVE", m0.AddSeconds(63), 21002.50, 3, DayType.Regular, Side.Unclassified, SweepSide.Buy);
		b.Add("RT_LIVE", m0.AddSeconds(64), 21001.75, 4, DayType.Regular, Side.Sell, SweepSide.None);
		b.Add("RT_LIVE", m0.AddSeconds(65), 21001.50, 5, DayType.Regular, Side.Unclassified, SweepSide.Sell);
		b.Add("RT_LIVE", m0.AddSeconds(66), 21001.50, 6, DayType.Regular, Side.Unclassified, SweepSide.None);
		MinuteBar d3 = b.Add("RT_LIVE", m0.AddSeconds(125), 21001.00, 1, DayType.Regular, Side.Unclassified, SweepSide.None);
		Check(d3.BuyVolume == 2 && d3.SweepBuyVolume == 3 && d3.SellVolume == 4 && d3.SweepSellVolume == 5 && d3.Volume == 20,
			"minuto: flujo estricto y barridos por separado; el resto queda sin clasificar");
		MinuteBar back = b.Add("RT_LIVE", m0.AddSeconds(70), 21001.25, 1, DayType.Regular, Side.Unclassified, SweepSide.None);
		Check(back != null && back.MinuteUtc == m0.AddMinutes(2), "minuto: un retroceso de tiempo cierra la barra en curso");
		MinuteBar again = b.Flush();
		Check(again != null && again.MinuteUtc == m0.AddMinutes(1) && b.Flush() == null && b.BarsClosed == 5, "minuto: el minuto anterior aparece en otra fila (hay que sumarlas)");
	}

	static void SecondBars()
	{
		var clock = new SessionClock(SessionClock.FindNewYork());
		var b = new SecondBarBuilder(clock, Tick);
		Func<double, long> T = p => PriceGrid.ToTicks(p, Tick);
		const string H = "HIST_TICKBAR";
		DateTime s0 = new DateTime(2026, 11, 24, 14, 31, 5, DateTimeKind.Utc);   // 09:31:05 ET (EST)
		Check(b.Add(H, s0.AddMilliseconds(100), 21000.25, 2, SessionSegment.Eth) == null && b.InvalidTrades == 0, "segundo: fuera de RTH se ignora sin contarse como inválida");
		Check(b.Add(H, s0.AddMilliseconds(120), 21000.25, 2, SessionSegment.Rth) == null, "segundo: la primera operación RTH abre la barra");
		b.Add(H, s0.AddMilliseconds(300), 21001.00, 3, SessionSegment.Rth);
		b.Add(H, s0.AddMilliseconds(500), 20999.50, 1, SessionSegment.Rth);
		Check(b.Add(H, s0.AddMilliseconds(600), 21000.00, 0, SessionSegment.Rth) == null && b.InvalidTrades == 1, "segundo: volumen 0 no entra y se cuenta");
		b.Add(H, s0.AddMilliseconds(999), 21000.75, 4, SessionSegment.Rth);
		SecondBar d = b.Add(H, s0.AddSeconds(1), 21002.00, 1, SessionSegment.Rth);
		Check(d != null && d.SecondUtc == s0 && d.OpenTicks == T(21000.25) && d.HighTicks == T(21001) && d.LowTicks == T(20999.50) && d.CloseTicks == T(21000.75)
			&& d.Volume == 10 && d.Trades == 4, "segundo: OHLC en orden de llegada, volumen y operaciones (999 ms queda en el mismo segundo)");
		Check(d.Session.TradeDate == new DateTime(2026, 11, 24) && d.Session.NyLocal == new DateTime(2026, 11, 24, 9, 31, 5), "segundo: fecha operativa y hora NY del inicio");
		string line = SecondCsv.Format(d, Tick);
		Check(line == "2026-11-24T14:31:05Z,HIST_TICKBAR,2026-11-24,2026-11-24 09:31:05,21000.25,21001,20999.5,21000.75,10,4"
			&& line.Split(',').Length == SecondCsv.Header.Split(',').Length, "segundo CSV: formato de la fila y columnas = encabezado");
		SecondBar d2 = b.Add("RT_LIVE", s0.AddSeconds(1).AddMilliseconds(5), 21002.25, 1, SessionSegment.Rth);
		Check(d2 != null && d2.Source == H && d2.SecondUtc == s0.AddSeconds(1) && d2.Volume == 1, "segundo: cambio de fuente => barra nueva");
		SecondBar d3 = b.Flush();
		Check(d3 != null && d3.Source == "RT_LIVE" && b.Flush() == null && b.BarsClosed == 3, "segundo: Flush cierra la barra en curso una sola vez");
	}

	static void Rollover()
	{
		var clock = new SessionClock(SessionClock.FindNewYork());
		var lb = new LevelsBuilder(clock, Tick) { ContractFromTradeDate = new DateTime(2026, 11, 24) };
		lb.Add(1, "HIST_TICKREPLAY", new DateTime(2026, 11, 23, 14, 31, 0, DateTimeKind.Utc), 21000.00, 1, DayType.Regular);
		lb.Add(2, "HIST_TICKREPLAY", new DateTime(2026, 11, 24, 14, 31, 0, DateTimeKind.Utc), 21010.00, 2, DayType.Regular);
		lb.Add(3, "HIST_TICKREPLAY", new DateTime(2026, 11, 24, 14, 32, 0, DateTimeKind.Utc), 21011.00, 1, DayType.Regular);
		var r23 = new List<string>();
		var r24 = new List<string>();
		Check(lb.Status(lb.Find(new DateTime(2026, 11, 23), ProfileKind.Rth), r23) == "INCOMPLETO" && r23.Contains("antes_del_rollover"),
			"sesión anterior al rollover del contrato => INCOMPLETO (antes_del_rollover)");
		lb.Status(lb.Find(new DateTime(2026, 11, 24), ProfileKind.Rth), r24);
		Check(!r24.Contains("antes_del_rollover"), "sesión desde el rollover => sin esa marca");
		Check(lb.PreviousBefore(new DateTime(2026, 11, 25), ProfileKind.Rth).TradeDate == new DateTime(2026, 11, 24)
			&& lb.PreviousBefore(new DateTime(2026, 11, 23), ProfileKind.Rth) == null, "sesión previa: la última fecha anterior; ninguna antes de la primera");
		LevelsSnapshot snap = LevelsSnapshot.Of(lb, lb.Find(new DateTime(2026, 11, 24), ProfileKind.Rth), Tick);
		Check(snap.Valid && snap.Poc == 21010.00 && snap.Volume == 3 && snap.IbHigh == 21011.00 && snap.IbLow == 21010.00, "lectura compacta de niveles (POC, volumen, IB)");
		Check(!LevelsSnapshot.Of(lb, null, Tick).Valid, "lectura compacta de una entrada inexistente => no válida");
	}

	static void Folder()
	{
		string origin;
		Func<string, bool> yes = d => true, no = d => false;
		const string def = @"C:\def";
		Check(CaptureFolder.Resolve(null, def, yes, out origin) == def && origin == "PREDETERMINADA", "sin archivo de configuración => predeterminada");
		Check(CaptureFolder.Resolve("\uFEFF\r\n  C:\\proyecto\\evidencia  \r\n", def, yes, out origin) == @"C:\proyecto\evidencia" && origin == "CONFIG",
			"ruta configurada (con BOM, espacios y líneas vacías)");
		Check(CaptureFolder.Resolve("evidencia", def, yes, out origin) == def && origin == "CONFIG_INVALIDA", "ruta relativa => predeterminada");
		Check(CaptureFolder.Resolve(@"C:\movido\evidencia", def, no, out origin) == def && origin == "CONFIG_NO_EXISTE", "carpeta inexistente => predeterminada (no se crea)");
		Check(CaptureFolder.Resolve("C:\\a|b", def, yes, out origin) == def && origin == "CONFIG_INVALIDA", "caracteres inválidos => predeterminada");
	}

	// Genera una captura SINTÉTICA con el mismo formato que el indicador, para probar tools/verify_capture.py.
	static void SyntheticCapture(string dir)
	{
		Directory.CreateDirectory(dir);
		var clock = new SessionClock(SessionClock.FindNewYork());
		var acc = new FlowAccumulator();
		string path = Path.Combine(dir, "SYNTHETIC_trades.csv");
		var sw = new StreamWriter(path, false, new UTF8Encoding(false));
		var w = new BoundedWriter<TradeRecord>(sw, TradeCsv.Format, 10000, "synthetic", TradeCsv.Header);
		var rnd = new Random(12345);
		var sweeps = new SweepTracker();
		var mb = new MinuteBarBuilder(clock, Tick);
		var mwr = new BoundedWriter<MinuteBar>(new StreamWriter(Path.Combine(dir, "SYNTHETIC_minutos.csv"), false, new UTF8Encoding(false)),
			x => MinuteCsv.Format(x, Tick), 100000, "synthetic-min", MinuteCsv.Header);
		DateTime t = new DateTime(2026, 7, 15, 13, 29, 0, DateTimeKind.Utc);
		double mid = 21000.00;
		int seq = 0;
		Action<double, long, QuoteInput> emit = (price, vol, q) =>
		{
			var r = SampleRecord(++seq, TradeSource.RealtimeLive, price, vol, q, t, clock);
			r.Sweep = sweeps.Evaluate(r.Class, r.NtTime, price, r.Bid, r.Ask, Tick);
			acc.Add(r.Class, vol, r.Sweep);
			w.TryEnqueue(r);
			MinuteBar closedBar = mb.Add("RT_LIVE", r.Utc, price, vol, r.DayType, r.Class.Side, r.Sweep);
			if (closedBar != null) mwr.Enqueue(closedBar, -1);
		};
		while (seq < 2000)
		{
			t = t.AddMilliseconds(rnd.Next(1, 400));
			double bid = mid, ask = mid + Tick * (rnd.Next(10) == 0 ? 2 : 1);
			var q = Q(bid, ask, rnd.NextDouble() * 2);
			int k = rnd.Next(12);
			if (k >= 10)
			{
				// Ráfaga en el mismo instante y con la misma cotización: ancla (o no) + continuación fuera de cotización
				bool up = rnd.Next(2) == 0;
				bool anchored = rnd.Next(4) != 0;
				double px = up ? ask : bid;
				if (anchored) emit(px, rnd.Next(1, 4), q);
				int n = rnd.Next(1, 5);
				for (int j = 0; j < n && seq < 2000; j++)
				{
					int stepTicks = rnd.Next(5) == 0 ? -1 : rnd.Next(0, 2); // a veces retrocede (rompe la cadena)
					px = up ? Math.Max(ask + Tick, px + stepTicks * Tick) : Math.Min(bid - Tick, px - stepTicks * Tick);
					emit(px, rnd.Next(1, 4), q);
				}
			}
			else
			{
				double price = k < 4 ? ask : (k < 8 ? bid : (ask - bid > Tick ? bid + Tick : ask + Tick));
				long vol = rnd.Next(20) == 0 ? 0 : rnd.Next(1, 6);
				if (rnd.Next(50) == 0) q = Q(ask, bid); // cruzada
				emit(price, vol, q);
			}
			if (rnd.Next(5) == 0) mid += Tick * (rnd.Next(3) - 1);
		}
		w.Complete(5000);
		MinuteBar lastBar = mb.Flush();
		if (lastBar != null) mwr.Enqueue(lastBar, -1);
		mwr.Complete(5000);
		File.WriteAllText(Path.Combine(dir, "SYNTHETIC_expected.txt"),
			string.Format(CultureInfo.InvariantCulture,
				"processed={0}\nbuy={1}\nsell={2}\nunclassified={3}\ndelta={4}\ninvalid_volume_events={5}\nevents={6}\nsweep_buy={7}\nsweep_sell={8}\ndelta_ext={9}\n",
				acc.ProcessedVolume, acc.BuyVolume, acc.SellVolume, acc.UnclassifiedVolume, acc.Delta, acc.InvalidVolumeEvents, acc.Events,
				acc.SweepBuyVolume, acc.SweepSellVolume, acc.ExtendedDelta));
		Check(acc.IsConserved && w.Written == 2000, "captura sintética generada y conservada");
		Check(acc.SweepBuyVolume > 0 && acc.SweepSellVolume > 0 && acc.SweepBuyVolume < acc.OutsideAboveAskVolume,
			"la captura sintética contiene barridos y también fuera de cotización sin ancla");
		Console.WriteLine("Captura SINTÉTICA: " + path);
	}
}
