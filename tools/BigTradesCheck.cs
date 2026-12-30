// BigTradesCheck - prueba src/BigTradesCore.cs (el detector que usa el indicador MNQBigTrades) fuera de NinjaTrader.
//   BigTradesCheck.exe
//       pruebas internas con eventos SINTÉTICOS: umbral exacto, uno apenas por debajo, varias ejecuciones chicas en el mismo
//       segundo, bid/ask ausente, dos ejecuciones legítimas idénticas, recarga, borde histórico->vivo, lado, tamaño, etc.
//   BigTradesCheck.exe captura <_trades.csv> <umbral> <salida.csv> [--tz "<zona de NinjaTrader>"] [--borde N] [--pausa MS]
//       pasa CADA fila de una captura tick por tick por el detector (índice = n.º de fila) y escribe las marcas con el mismo
//       formato del registro del indicador. tools/bigtrades.py las contrasta con su propio filtro, hecho aparte en Python.
//       --pausa MS: órdenes agrupadas (BIG-v0.2) con esa pausa máxima entre eventos; sin --pausa, una marca por evento (BIG-v0.1).
//       --borde N: al terminar vuelve a ofrecer los últimos N índices (como si la plataforma repitiera eventos al pasar de
//       histórico a vivo) e informa cuántos se ignoraron y si apareció alguna marca nueva.
// No usa NinjaTrader.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using MnqAmt.Core;
using MnqAmt.BigTrades;

static class BigTradesCheck
{
	static int fails, checks;
	static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
	const double Tick = 0.25;

	static void Check(bool cond, string name)
	{
		checks++;
		if (!cond) { fails++; Console.WriteLine("FALLA: " + name); }
	}

	static BigTradeDetector NewDetector(long threshold, int pauseMs = -1)
	{
		return new BigTradeDetector(threshold, Tick, new SessionClock(SessionClock.FindNewYork()), TimeZoneInfo.FindSystemTimeZoneById("Argentina Standard Time"), pauseMs);
	}

	// Compra agresiva (al ask) y venta agresiva (al bid) de un evento, con un tick de spread.
	static BigTick Buy(long idx, DateTime nt, double price, long vol, string source = "HIST_TICKBAR") { return Ev(idx, nt, price, vol, price - Tick, price, source); }
	static BigTick Sell(long idx, DateTime nt, double price, long vol, string source = "HIST_TICKBAR") { return Ev(idx, nt, price, vol, price, price + Tick, source); }

	// Hora de NinjaTrader (Argentina, UTC-3). En invierno de NY (UTC-5): ET = hora de NT - 2 h.
	static DateTime Nt(int h, int m, int s, int ms)
	{
		return new DateTime(2026, 11, 24, h, m, s, ms);
	}

	static BigTick Ev(long idx, DateTime nt, double price, long vol, double bid, double ask, string source = "HIST_TICKBAR")
	{
		return new BigTick { SeriesIndex = idx, NtTime = nt, Price = price, Volume = vol, Bid = bid, Ask = ask, Source = source };
	}

	static int Main(string[] args)
	{
		if (args.Length >= 1 && args[0] == "captura")
			return Capture(args);
		if (args.Length != 0) { Console.Error.WriteLine("uso: BigTradesCheck [captura <_trades.csv> <umbral> <salida.csv> [--tz zona] [--borde N] [--pausa MS]]"); return 2; }
		SelfTest();
		GroupedTest();
		Console.WriteLine("BigTradesCheck: pruebas internas " + (checks - fails) + " ok, " + fails + " fallas (C#, src/BigTradesCore.cs, " + BigTradeDetector.RuleVersion
			+ " y " + BigTradeDetector.GroupedRuleVersion + ")");
		return fails == 0 ? 0 : 1;
	}

	static void SelfTest()
	{
		DateTime t0 = Nt(11, 31, 7, 123);     // 09:31:07.123 ET
		BigQuoteNote note;

		// 1) Umbral exacto: con umbral 20, una ejecución de 20 produce una marca.
		BigTradeDetector d = NewDetector(20);
		BigTrade m = d.Add(Ev(0, t0, 26000.25, 20, 26000.00, 26000.25));
		Check(m != null && m.Volume == 20 && d.Marks == 1 && m.Side == BigSide.Ask && m.DayNumber == 1 && m.Occurrence == 1, "umbral exacto: 20 con umbral 20 produce una marca");

		// 2) Apenas por debajo: 19 no produce marca.
		d = NewDetector(20);
		Check(d.Add(Ev(0, t0, 26000.25, 19, 26000.00, 26000.25)) == null && d.Marks == 0 && d.Events == 1, "apenas por debajo: 19 con umbral 20 no produce marca");

		// 3) Varias ejecuciones chicas en el mismo segundo (y mismo precio, y hasta misma milésima): ninguna marca, aunque sumen más que el umbral.
		d = NewDetector(20);
		int got = 0;
		for (int i = 0; i < 20; i++)
			if (d.Add(Ev(i, t0, 26000.25, 1, 26000.00, 26000.25)) != null) got++;
		Check(got == 0 && d.Marks == 0 && d.Events == 20, "veinte ejecuciones de 1 en el mismo precio e instante: ninguna marca");
		foreach (long v in new long[] { 10, 10, 19, 5, 15 })
			if (d.Add(Ev(d.LastIndex + 1, t0.AddMilliseconds(400), 26000.25, v, 26000.00, 26000.25)) != null) got++;
		Check(got == 0 && d.Marks == 0, "10 + 10 + 19 + 5 + 15 en el mismo segundo: ninguna marca (no se suma)");

		// 4) Bid/ask ausente: la marca se conserva, con lado indeterminado.
		d = NewDetector(20);
		m = d.Add(Ev(0, t0, 26000.25, 35, double.NaN, double.NaN));
		Check(m != null && m.Volume == 35 && m.Side == BigSide.Indeterminado && m.Note == BigQuoteNote.Ausente && m.QuoteSource == "NINGUNA" && double.IsNaN(m.Bid),
			"bid/ask ausente (NaN): marca conservada, lado indeterminado");
		m = d.Add(Ev(1, t0, 26000.25, 35, 0, 0));
		Check(m != null && m.Side == BigSide.Indeterminado && m.Note == BigQuoteNote.Ausente, "bid/ask ausente (cero): marca conservada, lado indeterminado");
		m = d.Add(Ev(2, t0, 26000.25, 35, 26000.00, double.NaN));
		Check(m != null && m.Side == BigSide.Indeterminado && m.Note == BigQuoteNote.Ausente, "falta solo el ask: lado indeterminado");

		// 5) Dos ejecuciones legítimas idénticas (misma hora, precio y volumen; índices distintos): dos marcas.
		d = NewDetector(20);
		BigTrade a1 = d.Add(Ev(0, t0, 26000.25, 20, 26000.00, 26000.25));
		BigTrade a2 = d.Add(Ev(1, t0, 26000.25, 20, 26000.00, 26000.25));
		Check(a1 != null && a2 != null && d.Marks == 2 && a1.Occurrence == 1 && a2.Occurrence == 2 && a1.NtTime == a2.NtTime && a1.Price == a2.Price && a1.Volume == a2.Volume
			&& a1.SeriesIndex != a2.SeriesIndex && a2.DayNumber == 2, "dos ejecuciones idénticas legítimas: dos marcas (ocurrencia 1 y 2)");

		// 6) Paso de histórico a vivo: si la plataforma vuelve a ofrecer índices ya procesados, no se duplican; el evento nuevo idéntico sí cuenta.
		Check(d.Add(Ev(1, t0, 26000.25, 20, 26000.00, 26000.25, "RT_LIVE")) == null && d.Add(Ev(0, t0, 26000.25, 20, 26000.00, 26000.25, "RT_LIVE")) == null
			&& d.Marks == 2 && d.Repeated == 2, "índices repetidos en el borde histórico->vivo: ignorados, sin marcas nuevas");
		BigTrade a3 = d.Add(Ev(2, t0, 26000.25, 20, 26000.00, 26000.25, "RT_LIVE"));
		Check(a3 != null && a3.Occurrence == 3 && d.Marks == 3 && a3.Source == "RT_LIVE", "evento nuevo idéntico después del borde: marca nueva (ocurrencia 3)");

		// 7) Recarga: un detector nuevo con los mismos eventos da exactamente las mismas marcas.
		var rnd = new Random(7);
		var evs = new List<BigTick>();
		for (int i = 0; i < 4000; i++)
		{
			double px = 26000 + rnd.Next(-40, 41) * Tick;
			long vol = rnd.Next(100) < 4 ? rnd.Next(18, 60) : rnd.Next(1, 4);
			evs.Add(Ev(i, t0.AddMilliseconds(rnd.Next(0, 3) == 0 ? 0 : i), px, vol, px - Tick * rnd.Next(0, 2), px + Tick * rnd.Next(0, 2)));
		}
		Func<List<string>> run = () =>
		{
			var x = NewDetector(20);
			var rows = new List<string>();
			foreach (BigTick e in evs) { BigTrade r = x.Add(e); if (r != null) rows.Add(BigTradeCsv.Format(r)); }
			return rows;
		};
		List<string> r1 = run(), r2 = run();
		Check(r1.Count > 50 && r1.SequenceEqual(r2), "recarga: mismas marcas, en el mismo orden y con los mismos campos (" + r1.Count + ")");
		Check(r1.Count == evs.Count(e => e.Volume >= 20), "recarga: una marca por cada evento con volumen >= umbral, ni una más ni una menos");

		// 8) Lado: en el ask o arriba / en el bid o abajo / indeterminado.
		Check(BigSideRule.Classify(100.25, 100.00, 100.25, Tick, out note) == BigSide.Ask && note == BigQuoteNote.Ok, "lado: precio = ask");
		Check(BigSideRule.Classify(100.75, 100.00, 100.25, Tick, out note) == BigSide.Ask && note == BigQuoteNote.Ok, "lado: precio por encima del ask");
		Check(BigSideRule.Classify(100.00, 100.00, 100.25, Tick, out note) == BigSide.Bid && note == BigQuoteNote.Ok, "lado: precio = bid");
		Check(BigSideRule.Classify(99.50, 100.00, 100.25, Tick, out note) == BigSide.Bid && note == BigQuoteNote.Ok, "lado: precio por debajo del bid");
		Check(BigSideRule.Classify(100.25, 100.00, 100.50, Tick, out note) == BigSide.Indeterminado && note == BigQuoteNote.DentroDelSpread, "lado: dentro del spread");
		Check(BigSideRule.Classify(100.25, 100.25, 100.25, Tick, out note) == BigSide.Indeterminado && note == BigQuoteNote.CruzadaOBloqueada, "lado: bid = ask (bloqueada)");
		Check(BigSideRule.Classify(100.25, 100.50, 100.25, Tick, out note) == BigSide.Indeterminado && note == BigQuoteNote.CruzadaOBloqueada, "lado: bid > ask (cruzada)");
		Check(BigSideRule.Classify(100.25, 100.10, 100.25, Tick, out note) == BigSide.Indeterminado && note == BigQuoteNote.Invalida, "lado: bid fuera de la grilla");
		d = NewDetector(20);
		m = d.Add(Ev(0, t0, 26000.25, 50, 26000.25, 26000.25));
		Check(m != null && m.Side == BigSide.Indeterminado && m.Note == BigQuoteNote.CruzadaOBloqueada && m.Bid == 26000.25, "marca con bid/ask bloqueado: se conserva, color neutro");
		m = d.Add(Ev(1, t0, 26000.25, 50, 26000.00, 26000.50));
		Check(m != null && m.Side == BigSide.Indeterminado && m.Note == BigQuoteNote.DentroDelSpread, "marca dentro del spread: se conserva, color neutro");

		// 9) Bid/ask sintético: 500 eventos seguidos con bid = last y ask = bid + 1 tick -> la marca queda neutra; con datos normales vuelve a clasificar.
		d = NewDetector(20);
		for (int i = 0; i < 500; i++) d.Add(Ev(i, t0, 26000.00, 1, 26000.00, 26000.25));
		m = d.Add(Ev(500, t0, 26000.00, 30, 26000.00, 26000.25));
		Check(m != null && m.Side == BigSide.Indeterminado && m.Note == BigQuoteNote.Sintetica && d.SyntheticMarks == 1, "bid/ask sintético (firma en 500 de 500): marca neutra");
		for (int i = 0; i < 20; i++) d.Add(Ev(501 + i, t0, 26000.25, 1, 26000.00, 26000.25));
		m = d.Add(Ev(521, t0, 26000.00, 30, 26000.00, 26000.25));
		Check(m != null && m.Side == BigSide.Bid && m.Note == BigQuoteNote.Ok, "firma en 96 % de los últimos 500: ya no es sintético, clasifica");
		d = NewDetector(20);
		for (int i = 0; i < 499; i++) d.Add(Ev(i, t0, 26000.00, 1, 26000.00, 26000.25));
		m = d.Add(Ev(499, t0, 26000.25, 30, 26000.00, 26000.25));
		Check(m != null && m.Side == BigSide.Indeterminado && m.Note == BigQuoteNote.Sintetica, "ventana recién llena con 499 firmas de 500 (99,8 % >= 98 %): sintético aunque este evento no tenga la firma");
		d = NewDetector(20);
		for (int i = 0; i < 499; i++) d.Add(Ev(i, t0, 26000.00, 1, 26000.00, 26000.25));
		m = d.Add(Ev(499, t0, 26000.00, 30, double.NaN, double.NaN));
		Check(m != null && m.Note == BigQuoteNote.Ausente && !d.Synthetic.IsSynthetic, "ventana con 499 eventos (falta uno para llenarla): todavía no decide");

		// 10) En vivo: control contra el flujo de nivel 1.
		d = NewDetector(20);
		var live = Ev(0, t0, 26000.25, 25, 26000.00, 26000.25, "RT_LIVE");
		live.HasStream = true; live.StreamBid = 26000.00; live.StreamAsk = 26000.25;
		m = d.Add(live);
		Check(m != null && m.Side == BigSide.Ask && d.RtChecked == 1 && d.RtAgree == 1 && m.StreamAsk == 26000.25, "vivo: asociado y flujo coinciden -> ask");
		live = Ev(1, t0, 26000.25, 25, 26000.00, 26000.25, "RT_LIVE");
		live.HasStream = true; live.StreamBid = 26000.00; live.StreamAsk = 26000.50;
		m = d.Add(live);
		Check(m != null && m.Side == BigSide.Indeterminado && m.Note == BigQuoteNote.DiscrepaConFlujo && d.RtChecked == 2 && d.RtAgree == 1 && d.DiscrepancyMarks == 1,
			"vivo: asociado dice ask y el flujo dice dentro del spread -> neutra");
		live = Ev(2, t0, 26000.25, 25, double.NaN, double.NaN, "RT_LIVE");
		live.HasStream = true; live.StreamBid = 26000.25; live.StreamAsk = 26000.50;
		m = d.Add(live);
		Check(m != null && m.Side == BigSide.Bid && m.QuoteSource == "FLUJO_L1" && d.RtFallbackToStream == 1, "vivo: sin cotización asociada y con flujo -> lado por el flujo");
		m = d.Add(Ev(3, t0, 26000.25, 25, double.NaN, double.NaN, "HIST_TICKBAR"));
		Check(m != null && m.Side == BigSide.Indeterminado && m.QuoteSource == "NINGUNA", "histórico sin cotización asociada: neutra (no hay flujo)");
		live = Ev(4, t0, 26000.25, 3, 26000.00, 26000.25, "RT_LIVE");
		live.HasStream = true; live.StreamBid = 26000.00; live.StreamAsk = 26000.25;
		Check(d.Add(live) == null && d.RtChecked == 3 && d.RtAgree == 2, "vivo: el control con el flujo cuenta todos los eventos, no solo los grandes");

		// 11) Tamaño: área proporcional a los contratos, mínimo en el umbral, con tope.
		Check(BigBubble.Radius(20, 20, 9, 26) == 9f && BigBubble.Radius(5, 20, 9, 26) == 9f, "radio: mínimo en el umbral");
		Check(Math.Abs(BigBubble.Radius(80, 20, 9, 26) - 18f) < 1e-4, "radio: 4 veces el umbral = 2 veces el radio (área proporcional)");
		Check(BigBubble.Radius(1000, 20, 9, 26) == 26f && BigBubble.Radius(167, 20, 9, 26) == 26f && BigBubble.Radius(166, 20, 9, 26) < 26f, "radio: tope en umbral x (máx/mín)²");
		bool mono = true;
		for (long v = 20; v < 400; v++) mono &= BigBubble.Radius(v + 1, 20, 9, 26) >= BigBubble.Radius(v, 20, 9, 26);
		Check(mono, "radio: nunca decrece con el volumen");
		Check(BigBubble.StackOffset(0) == 0 && BigBubble.StackOffset(1) == 1 && BigBubble.StackOffset(2) == -1 && BigBubble.StackOffset(3) == 2 && BigBubble.StackOffset(4) == -2,
			"burbujas en la misma vela y precio: 0, +1, -1, +2, -2");

		// 12) Hora, tramo y numeración por fecha operativa.
		d = NewDetector(20);
		BigTrade o = d.Add(Ev(0, Nt(11, 30, 0, 0), 26000, 20, 25999.75, 26000));          // 09:30:00.000 ET
		BigTrade r = d.Add(Ev(1, Nt(12, 30, 0, 0), 26000, 20, 25999.75, 26000));          // 10:30:00.000 ET
		BigTrade e16 = d.Add(Ev(2, Nt(18, 0, 0, 0), 26000, 20, 25999.75, 26000));         // 16:00:00.000 ET
		BigTrade n18 = d.Add(Ev(3, Nt(20, 0, 0, 92), 26000, 196, 26000, 26000));          // 18:00:00.092 ET -> fecha operativa siguiente
		Check(o.Bucket == "APERTURA" && r.Bucket == "RESTO_RTH" && e16.Bucket == "ETH" && n18.Bucket == "ETH", "tramos: 09:30 apertura, 10:30 resto RTH, 16:00 y 18:00 ETH");
		Check(o.TradeDate == new DateTime(2026, 11, 24) && n18.TradeDate == new DateTime(2026, 11, 25) && e16.DayNumber == 3 && n18.DayNumber == 1 && n18.Number == 4,
			"numeración: #n por fecha operativa (18:00 ET pasa a la fecha siguiente)");
		Check(o.Ny == new DateTime(2026, 11, 24, 9, 30, 0) && o.Utc == new DateTime(2026, 11, 24, 14, 30, 0, DateTimeKind.Utc), "hora: NinjaTrader (Argentina) -> UTC -> Nueva York");
		BigDayStats st = d.DayOf(new DateTime(2026, 11, 24));
		Check(st != null && st.Total == 3 && st.Opening == 1 && st.RestRth == 1 && st.Eth == 1 && st.Ask == 3 && d.DayOf(new DateTime(2026, 11, 25)).Neutral == 1
			&& d.DayOf(new DateTime(2026, 11, 25)).MaxVolume == 196, "resumen por fecha: totales, tramos y lados");
		Check(BigText.DayLine(20, new DateTime(2026, 11, 24), st) == "BigTrades ≥20 · 24/11: 3 (ask 3 · bid 0 · s/lado 0) · apertura 1 · máx 20"
			&& BigText.DayLine(20, new DateTime(2026, 11, 23), null) == "BigTrades ≥20 · 23/11: sin marcas", "renglón del panel");

		// 13) Registro y detalle: el texto de la hora es el mismo de las capturas.
		string[] hdr = BigTradeCsv.Header.Split(','), row = BigTradeCsv.Format(n18).Split(',');
		Check(hdr.Length == row.Length && row[Array.IndexOf(hdr, "utc")] == "2026-11-24T23:00:00.0920000Z" && row[Array.IndexOf(hdr, "nt_time")] == "2026-11-24T20:00:00.0920000"
			&& row[Array.IndexOf(hdr, "ny_time")] == "2026-11-24T18:00:00.0920000" && row[Array.IndexOf(hdr, "precio")] == "26000" && row[Array.IndexOf(hdr, "volumen")] == "196"
			&& row[Array.IndexOf(hdr, "lado")] == "INDETERMINADO" && row[Array.IndexOf(hdr, "nota")] == "BIDASK_CRUZADO" && row[Array.IndexOf(hdr, "trade_date")] == "2026-11-25"
			&& row[Array.IndexOf(hdr, "n_dia")] == "1" && row[Array.IndexOf(hdr, "ocurrencia")] == "1" && row[Array.IndexOf(hdr, "serie_idx")] == "3"
			&& row[Array.IndexOf(hdr, "umbral")] == "20", "registro: columnas y formato de hora iguales a los de la captura");
		string det = BigText.Detail(n18);
		Check(det.Contains("#1 · 24/11 18:00:00.092 ET · 26.000,00 · 196 contratos") && det.Contains("lado indeterminado (bid/ask cruzado o bloqueado)")
			&& det.Contains("utc 2026-11-24T23:00:00.0920000Z · precio 26000 · volumen 196"), "detalle al señalar una burbuja: evento exacto");
		Check(BigText.Detail(a2).Contains("evento idéntico n.º 2"), "detalle: avisa cuando es un evento idéntico a otro");

		// 14) Histórico desactivado, eventos inválidos y saltos de índice.
		d = NewDetector(20);
		d.SkipTo(99);
		Check(d.Add(Ev(50, t0, 26000, 40, 25999.75, 26000)) == null && d.Marks == 0 && d.SkippedHistory == 100 && d.Events == 0, "histórico desactivado: lo salteado no se marca después");
		Check(d.Add(Ev(100, t0, 26000, 40, 25999.75, 26000, "RT_LIVE")) != null && d.IndexGaps == 0, "histórico desactivado: el primer evento en vivo sí se marca");
		Check(d.Add(Ev(101, t0, 26000, 0, 25999.75, 26000)) == null && d.Add(Ev(102, t0, 26000.1, 40, 25999.75, 26000)) == null && d.InvalidEvents == 2 && d.Marks == 1,
			"volumen cero o precio fuera de la grilla: sin marca, contados como inválidos");
		d.Add(Ev(110, t0, 26000, 1, 25999.75, 26000));
		Check(d.IndexGaps == 7, "salto de índices en la serie: contado");

		// 16) Registro: un solo escritor por archivo. La segunda instancia no lo consigue mientras la primera vive; después sí.
		string lockPath = Path.Combine(Path.GetTempPath(), "bigtrades_prueba_" + Guid.NewGuid().ToString("N") + ".lock");
		var first = new BigLogLock();
		var second = new BigLogLock();
		Check(first.TryAcquire(lockPath) && first.Held && first.TryAcquire(lockPath), "candado del registro: la primera instancia lo toma (y volver a pedirlo no cambia nada)");
		Check(!second.TryAcquire(lockPath) && !second.Held, "candado del registro: la segunda instancia no lo consigue mientras la primera vive");
		first.Dispose();
		Check(!first.Held && second.TryAcquire(lockPath) && second.Held, "candado del registro: al quitarse la primera, la segunda lo toma");
		Check(!first.TryAcquire(lockPath), "candado del registro: ahora la primera es la que queda afuera");
		second.Dispose();
		second.Dispose();
		Check(!File.Exists(lockPath), "candado del registro: no queda ningún archivo al soltarlo");

		// 15) Hueco entre el último tick histórico y el primero en vivo: solo tiempo de mercado abierto.
		var clock = new SessionClock(SessionClock.FindNewYork());
		var mon = new DateTime(2026, 11, 23, 15, 0, 0, DateTimeKind.Utc);                  // lunes 10:00 ET
		Check(Math.Abs(BigCoverage.OpenSecondsBetween(clock, mon, mon.AddSeconds(38)) - 38) < 1e-9, "hueco: 38 s dentro de la sesión");
		Check(Math.Abs(BigCoverage.OpenSecondsBetween(clock, mon, mon.AddMinutes(10)) - 600) < 61, "hueco: 10 minutos dentro de la sesión (de a minuto)");
		var fri = new DateTime(2026, 11, 20, 21, 59, 30, DateTimeKind.Utc);                // viernes 16:59:30 ET
		var sun = new DateTime(2026, 11, 22, 23, 0, 5, DateTimeKind.Utc);                  // domingo 18:00:05 ET
		Check(BigCoverage.OpenSecondsBetween(clock, fri, sun) <= 60, "hueco: el fin de semana no cuenta");
		Check(BigCoverage.OpenSecondsBetween(clock, sun, fri) == 0, "hueco: instantes invertidos = 0");
	}

	// ------------------------------------------------------------------------------------------ órdenes agrupadas (BIG-v0.2)
	static void GroupedTest()
	{
		DateTime t0 = Nt(11, 31, 7, 124);     // 09:31:07.124 ET
		BigTradeDetector d;
		BigTrade m, c;
		int got;

		// G1) Veinte ejecuciones de 1 seguidas, mismo lado, misma hora: UNA marca de 20 (la individual no daba ninguna).
		d = NewDetector(20, 50);
		got = 0; m = null;
		for (int i = 0; i < 20; i++) { BigTrade x = d.Add(Buy(i, t0, 26000.25, 1)); if (x != null) { got++; m = x; } }
		Check(got == 1 && m != null && m.Volume == 20 && m.Events == 20 && m.Kind == BigKind.UnPrecio && m.Side == BigSide.Ask && m.Open && d.Marks == 1
			&& m.SeriesIndex == 0 && m.LastSeriesIndex == 19 && m.Levels == 1 && m.MaxEvent == 1 && m.PauseMs == 50 && d.Grouped && d.Rule == "BIG-v0.2",
			"agrupadas: veinte ejecuciones de 1 seguidas al ask = una marca de 20 (20 eventos, un precio)");
		Check(d.TakeClosed() == null && d.OpenMark == m, "agrupadas: mientras no llegue un evento que la corte, la marca sigue abierta");

		// G2) Apenas por debajo: 19 no marcan; el siguiente, después de la pausa, empieza otro grupo.
		d = NewDetector(20, 50);
		got = 0;
		for (int i = 0; i < 19; i++) if (d.Add(Buy(i, t0, 26000.25, 1)) != null) got++;
		if (d.Add(Buy(19, t0.AddMilliseconds(51), 26000.25, 1)) != null) got++;
		Check(got == 0 && d.Marks == 0 && d.Events == 20, "agrupadas: 19 seguidas + 1 después de la pausa (51 ms con pausa 50) = ninguna marca");

		// G3) La pausa: exactamente 50 ms sigue siendo el mismo grupo; 51 ms no. Cada evento se mide contra el ANTERIOR, no contra el primero.
		d = NewDetector(20, 50);
		d.Add(Buy(0, t0, 26000.25, 10));
		m = d.Add(Buy(1, t0.AddMilliseconds(50), 26000.25, 10));
		Check(m != null && m.Volume == 20 && m.Events == 2, "agrupadas: 50 ms exactos con pausa 50 = mismo grupo");
		d = NewDetector(30, 50);
		d.Add(Buy(0, t0, 26000.25, 10));
		d.Add(Buy(1, t0.AddMilliseconds(40), 26000.25, 10));
		m = d.Add(Buy(2, t0.AddMilliseconds(80), 26000.25, 10));
		Check(m != null && m.Volume == 30 && (m.EndNtTime - m.NtTime).TotalMilliseconds == 80, "agrupadas: 0, 40 y 80 ms con pausa 50 = un grupo (la pausa es entre eventos seguidos)");
		d = NewDetector(20, 0);
		d.Add(Buy(0, t0, 26000.25, 10));
		Check(d.Add(Buy(1, t0.AddMilliseconds(1), 26000.25, 10)) == null && d.Add(Buy(2, t0.AddMilliseconds(1), 26000.25, 10)) != null,
			"agrupadas: pausa 0 = solo eventos con la misma hora");

		// G4) El lado corta el grupo: ask 15, bid 1, ask 15 no suman 30. Un evento sin lado también corta.
		d = NewDetector(20, 50);
		got = 0;
		if (d.Add(Buy(0, t0, 26000.25, 15)) != null) got++;
		if (d.Add(Sell(1, t0, 26000.00, 1)) != null) got++;
		if (d.Add(Buy(2, t0, 26000.25, 15)) != null) got++;
		if (d.Add(Ev(3, t0, 26000.25, 1, double.NaN, double.NaN)) != null) got++;
		if (d.Add(Buy(4, t0, 26000.25, 15)) != null) got++;
		Check(got == 0 && d.Marks == 0, "agrupadas: un evento del otro lado (o sin lado) corta el grupo: 15 + 15 + 15 al ask separados no marcan");
		d = NewDetector(20, 50);
		d.Add(Ev(0, t0, 26000.25, 15, double.NaN, double.NaN));
		m = d.Add(Ev(1, t0, 26000.50, 15, 26000.50, 26000.50));
		Check(m != null && m.Side == BigSide.Indeterminado && m.Volume == 30 && m.Note == BigQuoteNote.Ausente && double.IsNaN(m.Bid),
			"agrupadas: eventos seguidos sin lado se suman entre sí (marca neutra, con el motivo del primero)");

		// G5) Barrida: tres precios al ask. Precio medio ponderado redondeado al tick; primero, último, mínimo, máximo y niveles.
		d = NewDetector(40, 50);
		d.Add(Buy(0, t0, 26000.25, 10));
		d.Add(Buy(1, t0, 26000.50, 10));
		m = d.Add(Buy(2, t0.AddMilliseconds(4), 26000.75, 20));
		Check(m != null && m.Kind == BigKind.Barrida && m.Levels == 3 && m.FirstPrice == 26000.25 && m.LastPrice == 26000.75 && m.LowPrice == 26000.25 && m.HighPrice == 26000.75
			&& m.Price == 26000.50 && m.PriceTicks == 104002 && m.MaxEvent == 20 && m.Volume == 40 && m.Bid == 26000.00 && m.Ask == 26000.25,
			"agrupadas: barrida de 3 precios (10 + 10 + 20): medio 26000,50, bid/ask del primer evento");
		d = NewDetector(20, 50);
		d.Add(Sell(0, t0, 26000.50, 10));
		m = d.Add(Sell(1, t0, 26000.25, 10));
		Check(m != null && m.PriceTicks == 104002 && m.Side == BigSide.Bid && m.FirstPrice == 26000.50 && m.LastPrice == 26000.25,
			"agrupadas: precio medio justo entre dos ticks (10 y 10) redondea hacia arriba");
		d.Add(Sell(2, t0, 26000.50, 1));
		d.Add(Sell(3, t0, 26000.00, 1));
		Check(m.Levels == 3 && m.LowPrice == 26000.00 && m.HighPrice == 26000.50 && m.Events == 4 && m.Volume == 22, "agrupadas: un precio repetido no cuenta como nivel nuevo");

		// G6) La marca nace al cruzar el umbral y sigue sumando; se cierra con el primer evento que no le pertenece.
		d = NewDetector(100, 50);
		got = 0;
		for (int i = 0; i < 99; i++) if (d.Add(Sell(i, t0, 26000.00 - (i / 10) * Tick, 1)) != null) got++;
		Check(got == 0 && d.OpenMark == null, "agrupadas: con 99 de 100 todavía no hay marca");
		m = d.Add(Sell(99, t0, 25997.75, 1));
		Check(m != null && m.Volume == 100 && m.Open && m.Number == 1 && m.DayNumber == 1 && m.Levels == 10 && d.TakeClosed() == null, "agrupadas: la marca nace en el evento que cruza el umbral");
		for (int i = 100; i < 150; i++) Check(d.Add(Sell(i, t0.AddMilliseconds(i - 99), 25997.50, 2)) == null, "agrupadas: los eventos siguientes no crean otra marca");
		Check(m.Volume == 200 && m.Events == 150 && m.Open && d.Marks == 1 && m.LastSeriesIndex == 149 && m.Levels == 11, "agrupadas: la misma marca sigue sumando (100 -> 200)");
		BigDayStats st = d.DayOf(new DateTime(2026, 11, 24));
		Check(st != null && st.Total == 1 && st.Bid == 1 && st.BidVolume == 200 && st.MaxVolume == 200 && st.AskVolume == 0, "agrupadas: el resumen del día acompaña a la marca mientras crece");
		Check(d.Add(Buy(150, t0.AddMilliseconds(51), 25997.75, 1)) == null, "agrupadas: el evento del otro lado no marca");
		c = d.TakeClosed();
		Check(c == m && !m.Open && m.Volume == 200 && m.Occurrence == 1 && d.TakeClosed() == null && d.OpenMark == null, "agrupadas: ese evento cierra la marca (se entrega una sola vez)");

		// G7) Bloque: una sola ejecución que alcanza el umbral.
		d = NewDetector(100, 50);
		m = d.Add(Buy(0, t0, 26000.25, 150));
		Check(m != null && m.Kind == BigKind.Bloque && m.Events == 1 && m.Volume == 150 && BigText.Tag(m) == "■", "agrupadas: una sola ejecución de 150 = bloque");
		Check(d.Flush() == m && !m.Open && d.Flush() == null, "agrupadas: al terminar los datos, Flush cierra y entrega la marca abierta");

		// G8) Saltos de índice, índices repetidos, eventos inválidos e histórico salteado.
		d = NewDetector(20, 50);
		d.Add(Buy(0, t0, 26000.25, 15));
		Check(d.Add(Buy(0, t0, 26000.25, 15)) == null && d.Repeated == 1 && d.Marks == 0, "agrupadas: un índice repetido no suma dos veces");
		Check(d.Add(Buy(5, t0, 26000.25, 15)) == null && d.IndexGaps == 4 && d.Marks == 0, "agrupadas: un salto en la serie corta el grupo (no se puede afirmar que sean consecutivos)");
		d = NewDetector(20, 50);
		d.Add(Buy(0, t0, 26000.25, 15));
		d.Add(Ev(1, t0, 26000.25, 0, 26000.00, 26000.25));
		d.Add(Ev(2, t0, 26000.10, 40, 26000.00, 26000.25));
		m = d.Add(Buy(3, t0, 26000.25, 15));
		Check(m != null && m.Volume == 30 && m.Events == 2 && d.InvalidEvents == 2, "agrupadas: los eventos inválidos se ignoran (no cortan ni suman)");
		d = NewDetector(20, 50);
		d.Add(Buy(0, t0, 26000.25, 15));
		d.SkipTo(9);
		Check(d.Add(Buy(10, t0, 26000.25, 15)) == null && d.Marks == 0, "agrupadas: lo salteado del histórico corta el grupo");

		// G9) Sello de hora apenas anterior (dentro de la pausa) no corta; uno muy anterior, sí.
		d = NewDetector(20, 50);
		d.Add(Buy(0, t0, 26000.25, 10));
		Check(d.Add(Buy(1, t0.AddMilliseconds(-3), 26000.25, 10)) != null, "agrupadas: un sello 3 ms anterior al previo sigue en el grupo");
		d = NewDetector(20, 50);
		d.Add(Buy(0, t0, 26000.25, 10));
		Check(d.Add(Buy(1, t0.AddMilliseconds(-51), 26000.25, 10)) == null, "agrupadas: un sello 51 ms anterior al previo corta el grupo");

		// G10) Dos marcas agrupadas idénticas (misma hora, precio medio y suma): dos marcas, ocurrencia 1 y 2.
		d = NewDetector(30, 50);
		BigTrade a1 = d.Add(Buy(0, t0, 26000.25, 30));
		d.Add(Sell(1, t0, 26000.00, 1));
		BigTrade c1 = d.TakeClosed();
		BigTrade a2 = d.Add(Buy(2, t0, 26000.25, 30));
		BigTrade c2 = d.Flush();
		Check(a1 != null && a2 != null && c1 == a1 && c2 == a2 && a1.Occurrence == 1 && a2.Occurrence == 2 && d.Marks == 2 && a2.DayNumber == 2,
			"agrupadas: dos marcas idénticas legítimas siguen siendo dos (ocurrencia 1 y 2)");

		// G11) Paso de histórico a vivo: el grupo sigue aunque cambie la fuente; índices ya procesados no se suman de nuevo.
		d = NewDetector(20, 50);
		d.Add(Buy(0, t0, 26000.25, 10));
		Check(d.Add(Buy(0, t0, 26000.25, 10, "RT_LIVE")) == null && d.Repeated == 1, "agrupadas: índice ya visto en el borde histórico->vivo, ignorado");
		m = d.Add(Buy(1, t0.AddMilliseconds(2), 26000.25, 10, "RT_LIVE"));
		Check(m != null && m.Volume == 20 && m.Source == "HIST_TICKBAR" && d.HistEvents == 1 && d.RtEvents == 1, "agrupadas: un grupo puede empezar en el histórico y terminar en vivo");

		// G12) Hora, tramo y numeración: los del PRIMER evento del grupo.
		d = NewDetector(20, 50);
		d.Add(Buy(0, Nt(12, 29, 59, 990), 26000.25, 10));                          // 10:29:59.990 ET
		m = d.Add(Buy(1, Nt(12, 30, 0, 10), 26000.50, 10));                        // 10:30:00.010 ET
		Check(m != null && m.Bucket == "APERTURA" && m.Ny == new DateTime(2026, 11, 24, 10, 29, 59, 990) && m.TradeDate == new DateTime(2026, 11, 24),
			"agrupadas: hora y tramo del primer evento (un grupo que cruza las 10:30 queda en la apertura)");

		// G13) Textos: etiqueta, detalle, renglones del panel y registro.
		d = NewDetector(40, 50);
		d.Add(Sell(0, t0, 26000.50, 10));
		d.Add(Sell(1, t0, 26000.25, 10));
		m = d.Add(Sell(2, t0.AddMilliseconds(4), 26000.00, 20));
		d.Flush();
		string det = BigText.Detail(m);
		Check(BigText.Tag(m) == "▼3" && det.Contains("#1 · 24/11 09:31:07.124 ET · 40 contratos en 3 ejecuciones · al bid o abajo")
			&& det.Contains("barrió 3 precios: 26.000,50 → 26.000,00 (−0,50) en 4 ms · precio medio 26.000,25 · mayor ejecución 20")
			&& det.Contains("al empezar: bid 26.000,50 / ask 26.000,75 · histórico") && det.Contains("utc 2026-11-24T14:31:07.1240000Z · eventos 0–2 de la serie · volumen 40"),
			"agrupadas: detalle al señalar la burbuja (qué fue, por dónde pasó y sus eventos)");
		BigDayStats ds = d.DayOf(new DateTime(2026, 11, 24));
		Check(BigText.GroupedDayLines(40, new DateTime(2026, 11, 24), ds) == "Órdenes ≥40 · 24/11: 1 · apertura 1 · máx 40\nal ask 0 (0 contratos) · al bid 1 (40) · neto −40"
			&& BigText.GroupedDayLines(40, new DateTime(2026, 11, 23), null) == "Órdenes ≥40 · 23/11: sin marcas", "agrupadas: renglones del panel");
		string[] hdr = BigTradeCsv.Header.Split(','), row = BigTradeCsv.Format(m).Split(',');
		Func<string, string> col = n => row[Array.IndexOf(hdr, n)];
		Check(hdr.Length == row.Length && col("precio") == "26000.25" && col("volumen") == "40" && col("eventos") == "3" && col("serie_idx") == "0" && col("serie_idx_fin") == "2"
			&& col("nt_time") == "2026-11-24T11:31:07.1240000" && col("nt_time_fin") == "2026-11-24T11:31:07.1280000" && col("precio_primero") == "26000.5"
			&& col("precio_ultimo") == "26000" && col("precio_min") == "26000" && col("precio_max") == "26000.5" && col("niveles") == "3" && col("mayor_evento") == "20"
			&& col("tipo") == "BARRIDA" && col("pausa_ms") == "50" && col("lado") == "BID" && col("umbral") == "40", "agrupadas: columnas del registro");
		d = NewDetector(20, 50);
		for (int i = 0; i < 25; i++) d.Add(Buy(i, t0, 26000.25, 1));
		m = d.Flush();
		Check(BigText.Tag(m) == "×25" && BigText.Detail(m).Contains("todo en 26.000,25, sin mover el precio, en 0 ms · mayor ejecución 1"), "agrupadas: etiqueta y detalle de varias ejecuciones en un precio");

		// G14) Marca individual: sin cambios, y también se entrega como cerrada (para el registro) en la misma llamada.
		d = NewDetector(20);
		m = d.Add(Buy(0, t0, 26000.25, 20));
		row = BigTradeCsv.Format(m).Split(',');
		Check(m != null && !d.Grouped && d.Rule == "BIG-v0.1" && d.TakeClosed() == m && d.TakeClosed() == null && !m.Open && m.Kind == BigKind.Individual && BigText.Tag(m) == ""
			&& col("eventos") == "1" && col("tipo") == "INDIVIDUAL" && col("pausa_ms") == "-1" && col("serie_idx_fin") == "0" && col("precio_min") == "26000.25" && col("mayor_evento") == "20",
			"individual: misma marca que en la 0.1, cerrada en el acto, con las columnas nuevas en su valor trivial");

		// G15) Contra una agrupación hecha aparte, de la forma más simple, sobre 6.000 eventos al azar: mismas marcas y mismas sumas.
		var rnd = new Random(11);
		var evs = new List<BigTick>();
		DateTime tt = t0;
		for (int i = 0; i < 6000; i++)
		{
			int r = rnd.Next(100);
			if (r < 55) tt = tt.AddMilliseconds(0); else if (r < 85) tt = tt.AddMilliseconds(4 * rnd.Next(1, 8)); else tt = tt.AddMilliseconds(rnd.Next(40, 400));
			double px = 26000 + rnd.Next(-8, 9) * Tick;
			long vol = rnd.Next(100) < 3 ? rnd.Next(10, 80) : rnd.Next(1, 4);
			int sd = rnd.Next(100);
			evs.Add(sd < 47 ? Buy(i, tt, px, vol) : sd < 94 ? Sell(i, tt, px, vol) : Ev(i, tt, px, vol, px - Tick, px + Tick));
		}
		foreach (int pause in new[] { 0, 12, 50 })
		{
			var naive = new List<long[]>();   // primer índice, último índice, suma
			long[] cur = null;
			BigSide curSide = BigSide.Indeterminado;
			DateTime last = DateTime.MinValue;
			foreach (BigTick e in evs)
			{
				BigQuoteNote nn;
				BigSide sd = BigSideRule.Classify(e.Price, e.Bid, e.Ask, Tick, out nn);
				if (cur != null && sd == curSide && Math.Abs((e.NtTime - last).TotalMilliseconds) <= pause) { cur[1] = e.SeriesIndex; cur[2] += e.Volume; }
				else { cur = new long[] { e.SeriesIndex, e.SeriesIndex, e.Volume }; naive.Add(cur); curSide = sd; }
				last = e.NtTime;
			}
			List<long[]> expected = naive.Where(x => x[2] >= 25).ToList();
			var x1 = NewDetector(25, pause);
			var rows = new List<string>();
			var marksSeen = new List<BigTrade>();
			foreach (BigTick e in evs)
			{
				BigTrade nm = x1.Add(e);
				if (nm != null) marksSeen.Add(nm);
				BigTrade cl = x1.TakeClosed();
				if (cl != null) rows.Add(BigTradeCsv.Format(cl));
			}
			BigTrade fl = x1.Flush();
			if (fl != null) rows.Add(BigTradeCsv.Format(fl));
			bool same = expected.Count == marksSeen.Count && expected.Count > 20;
			for (int i = 0; same && i < expected.Count; i++)
				same = expected[i][0] == marksSeen[i].SeriesIndex && expected[i][1] == marksSeen[i].LastSeriesIndex && expected[i][2] == marksSeen[i].Volume
					&& marksSeen[i].Events == expected[i][1] - expected[i][0] + 1 && !marksSeen[i].Open && marksSeen[i].Number == i + 1;
			Check(same && rows.Count == expected.Count, "agrupadas: 6.000 eventos al azar, pausa " + pause + " ms: mismas marcas que una agrupación hecha aparte (" + expected.Count + ")");
			var x2 = NewDetector(25, pause);
			var rows2 = new List<string>();
			foreach (BigTick e in evs) { x2.Add(e); BigTrade cl = x2.TakeClosed(); if (cl != null) rows2.Add(BigTradeCsv.Format(cl)); }
			BigTrade fl2 = x2.Flush();
			if (fl2 != null) rows2.Add(BigTradeCsv.Format(fl2));
			Check(rows.SequenceEqual(rows2), "agrupadas: recarga con pausa " + pause + " ms: mismas marcas, en el mismo orden y con los mismos campos");
		}
	}

	// ---------------------------------------------------------------------------------------------------------------
	static DateTime ParseIso(string s)
	{
		// yyyy-MM-ddTHH:mm:ss.fffffff
		int y = (s[0] - '0') * 1000 + (s[1] - '0') * 100 + (s[2] - '0') * 10 + (s[3] - '0');
		int mo = (s[5] - '0') * 10 + (s[6] - '0'), d = (s[8] - '0') * 10 + (s[9] - '0');
		int h = (s[11] - '0') * 10 + (s[12] - '0'), mi = (s[14] - '0') * 10 + (s[15] - '0'), se = (s[17] - '0') * 10 + (s[18] - '0');
		long frac = 0;
		int digits = 0;
		for (int i = 20; i < s.Length && digits < 7 && s[i] >= '0' && s[i] <= '9'; i++, digits++) frac = frac * 10 + (s[i] - '0');
		for (; digits < 7; digits++) frac *= 10;
		return new DateTime(y, mo, d, h, mi, se).AddTicks(frac);
	}

	static double Num(string s)
	{
		return s.Length == 0 ? double.NaN : double.Parse(s, NumberStyles.Float, Inv);
	}

	static int Capture(string[] args)
	{
		if (args.Length < 4) { Console.Error.WriteLine("uso: BigTradesCheck captura <_trades.csv> <umbral> <salida.csv> [--tz zona] [--borde N] [--pausa MS]"); return 2; }
		string path = args[1], outPath = args[3], tzId = "Argentina Standard Time";
		long threshold = long.Parse(args[2], Inv);
		int border = 0, pause = -1;
		for (int i = 4; i + 1 < args.Length; i += 2)
		{
			if (args[i] == "--tz") tzId = args[i + 1];
			else if (args[i] == "--borde") border = int.Parse(args[i + 1], Inv);
			else if (args[i] == "--pausa") pause = int.Parse(args[i + 1], Inv);
			else { Console.Error.WriteLine("argumento desconocido: " + args[i]); return 2; }
		}
		var det = new BigTradeDetector(threshold, Tick, new SessionClock(SessionClock.FindNewYork()), TimeZoneInfo.FindSystemTimeZoneById(tzId), pause);
		var tail = new Queue<BigTick>();
		long idx = -1, utcDiff = 0, badRows = 0, written = 0;
		const int Ring = 1 << 16;
		var utcRing = new string[Ring];          // hora UTC (texto de la captura) de las últimas filas: la marca agrupada lleva la de su PRIMER evento
		using (var fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite, 1 << 20))
		using (var sr = new StreamReader(fs, Encoding.UTF8, false, 1 << 20))
		using (var sw = new StreamWriter(outPath, false, new UTF8Encoding(false)))
		{
			sw.Write(BigTradeCsv.Header + "\n");
			string line = sr.ReadLine();
			if (line == null || line.TrimStart('﻿') != TradeCsv.Header) { Console.Error.WriteLine("encabezado inesperado en " + path); return 2; }
			while ((line = sr.ReadLine()) != null)
			{
				string[] c = line.Split(',');
				if (c.Length < 26) { badRows++; continue; }
				idx++;
				var t = new BigTick
				{
					SeriesIndex = idx, Source = c[1], NtTime = ParseIso(c[2]), Price = Num(c[7]), Volume = long.Parse(c[8], Inv), Bid = Num(c[15]), Ask = Num(c[16])
				};
				// En vivo, la captura trae la cotización del flujo de nivel 1 y su antigüedad (el indicador usa el mismo máximo de 60 s).
				if (BigTradeDetector.IsRealtime(c[1]) && c[9] == "STREAM" && c[10].Length > 0 && c[11].Length > 0 && c[14].Length > 0)
				{
					double age = Num(c[14]);
					if (age >= 0 && age <= 60000) { t.HasStream = true; t.StreamBid = Num(c[10]); t.StreamAsk = Num(c[11]); }
				}
				if (border > 0)
				{
					tail.Enqueue(t);
					if (tail.Count > border) tail.Dequeue();
				}
				utcRing[idx & (Ring - 1)] = c[3];
				BigTrade m = det.Add(t);
				if (m != null && idx - m.SeriesIndex < Ring && TimeConv.IsoUtc(m.Utc) != utcRing[m.SeriesIndex & (Ring - 1)]) utcDiff++;
				BigTrade done = det.TakeClosed();
				if (done != null) { sw.Write(BigTradeCsv.Format(done) + "\n"); written++; }
			}
			BigTrade last = det.Flush();
			if (last != null) { sw.Write(BigTradeCsv.Format(last) + "\n"); written++; }
		}
		int marksBefore = det.Marks, offered = tail.Count, newMarks = 0;
		long repeatedBefore = det.Repeated;
		foreach (BigTick t in tail)
			if (det.Add(t) != null) newMarks++;
		Console.WriteLine(string.Format(Inv,
			"BigTradesCheck captura: regla={16} pausa_ms={17} filas={0} umbral={1} marcas={2} invalidos={3} filas_malas={4} utc_distintos={5} sinteticas={6} discrepan_con_flujo={7} vivo_cotejados={8} "
			+ "vivo_iguales={9} vivo_lado_por_flujo={10} firma_sustitucion={11}/{12} | borde: ofrecidos_de_nuevo={13} ignorados={14} marcas_nuevas={15}",
			det.Events, threshold, marksBefore, det.InvalidEvents, badRows, utcDiff, det.SyntheticMarks, det.DiscrepancyMarks, det.RtChecked, det.RtAgree, det.RtFallbackToStream,
			det.Synthetic.Pattern, det.Synthetic.Observed, offered, det.Repeated - repeatedBefore, newMarks, det.Rule, det.PauseMs));
		foreach (KeyValuePair<DateTime, BigDayStats> kv in det.Days)
			Console.WriteLine(string.Format(Inv, "   {0:yyyy-MM-dd}: {1} marcas (ask {2}, bid {3}, s/lado {4}) | apertura {5}, resto RTH {6}, ETH {7} | máx {8} | contratos ask {9}, bid {10}, s/lado {11}",
				kv.Key, kv.Value.Total, kv.Value.Ask, kv.Value.Bid, kv.Value.Neutral, kv.Value.Opening, kv.Value.RestRth, kv.Value.Eth, kv.Value.MaxVolume,
				kv.Value.AskVolume, kv.Value.BidVolume, kv.Value.NeutralVolume));
		return (utcDiff == 0 && newMarks == 0 && det.Repeated - repeatedBefore == offered && written == marksBefore) ? 0 : 1;
	}
}
