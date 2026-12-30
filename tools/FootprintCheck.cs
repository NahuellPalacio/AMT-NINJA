// FootprintCheck - prueba src/FootprintCore.cs (la huella que dibuja el indicador MNQFootprint) fuera de NinjaTrader.
//   FootprintCheck.exe
//       pruebas internas con eventos SINTÉTICOS: lado, suma por precio, Σ y Δ, POC, filas agrupadas, desequilibrios, límite
//       entre velas, índices repetidos, eventos inválidos, cotización sintética, huella digital, textos y registro.
//   FootprintCheck.exe captura <_trades.csv> <minutos> <salida.csv> [--tz "<zona de NinjaTrader>"] [--borde N]
//       pasa CADA fila de una captura tick por tick por la misma clase que usa el indicador (índice = n.º de fila; la vela de
//       cada evento sale de su hora, con velas de <minutos> alineadas al reloj) y escribe una fila por vela con el formato del
//       registro del indicador. tools/footprint.py las contrasta con su propia cuenta, hecha aparte en Python.
//   FootprintCheck.exe zonas <_trades.csv> <minutos> <ticks por fila> <mínimo de contratos> <mínimo de diferencia> <salida.csv> [--tz ...] [--borde N]
//                          [--destacadas N --minutos-probada M]
//       lo mismo, con el armador de zonas de volumen grande (ZV-v0.1) conectado: escribe una fila por zona, con su vida.
//       Con --destacadas escribe además <salida>_destacadas.txt: las zonas que quedan a la vista (ZS-v0.1) al cerrar cada ventana.
// No usa NinjaTrader.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using MnqAmt.Core;
using MnqAmt.BigTrades;
using MnqAmt.Footprint;

static class FootprintCheck
{
	static int fails, checks;
	static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
	const double Tick = 0.25;

	static void Check(bool cond, string name)
	{
		checks++;
		if (!cond) { fails++; Console.WriteLine("FALLA: " + name); }
	}

	static DateTime Nt(int h, int m, int s, int ms) { return new DateTime(2026, 11, 24, h, m, s, ms); }

	static BigTick Ev(long idx, DateTime nt, double price, long vol, double bid, double ask, string source = "HIST_TICKBAR")
	{
		return new BigTick { SeriesIndex = idx, NtTime = nt, Price = price, Volume = vol, Bid = bid, Ask = ask, Source = source };
	}
	static BigTick Buy(long idx, DateTime nt, double price, long vol, string source = "HIST_TICKBAR") { return Ev(idx, nt, price, vol, price - Tick, price, source); }
	static BigTick Sell(long idx, DateTime nt, double price, long vol, string source = "HIST_TICKBAR") { return Ev(idx, nt, price, vol, price, price + Tick, source); }

	static int Main(string[] args)
	{
		if (args.Length >= 1 && args[0] == "captura")
			return Capture(args);
		if (args.Length >= 1 && args[0] == "zonas")
			return ZoneCapture(args);
		if (args.Length != 0) { Console.Error.WriteLine("uso: FootprintCheck [captura <_trades.csv> <minutos> <salida.csv> | zonas <_trades.csv> <minutos> <fila> <mínimo> <diferencia> <salida.csv>] [--tz zona] [--borde N]"); return 2; }
		SelfTest();
		ZoneTest();
		SelectTest();
		Console.WriteLine("FootprintCheck: pruebas internas " + (checks - fails) + " ok, " + fails + " fallas (C#, src/FootprintCore.cs, " + FootprintSeries.RuleVersion + ", " + ZoneTracker.RuleVersion
			+ " y " + ZoneSelect.RuleVersion + ")");
		return fails == 0 ? 0 : 1;
	}

	static void SelfTest()
	{
		DateTime t0 = Nt(11, 31, 7, 124);     // 09:31:07.124 ET
		var s = new FootprintSeries(Tick);

		// 1) Lado y suma por precio: compras al ask, ventas al bid, sin lado adentro del spread.
		Check(s.Add(Buy(0, t0, 26000.25, 5), 0) && s.Add(Buy(1, t0, 26000.25, 7), 0) && s.Add(Sell(2, t0, 26000.25, 4), 0) && s.Add(Sell(3, t0, 26000.00, 9), 0)
			&& s.Add(Ev(4, t0, 26000.50, 2, 26000.25, 26000.75), 0), "eventos válidos: se suman");
		FootprintBar b = s.Get(0);
		long p = 104001;                      // 26000.25 en ticks
		Check(b.AskAt(p) == 12 && b.BidAt(p) == 4 && b.BidAt(p - 1) == 9 && b.AskAt(p - 1) == 0 && b.NeutralAt(p + 1) == 2 && b.AskAt(p + 1) == 0,
			"celdas: compras 12 y ventas 4 en 26000,25 · ventas 9 en 26000,00 · 2 sin lado en 26000,50");
		Check(b.Total == 27 && b.AskVolume == 12 && b.BidVolume == 13 && b.NeutralVolume == 2 && b.Delta == -1 && b.Trades == 5, "Σ = 27, Δ = compras − ventas = −1 (lo que no tiene lado no entra en Δ)");
		Check(b.LowTicks == p - 1 && b.HighTicks == p + 1 && b.Levels == 3 && b.TradedLevels() == 3 && b.PocTicks() == p, "mínimo, máximo, niveles y POC (16 en 26000,25)");
		Check(s.Volume == 27 && s.Events == 5 && s.BarsWithData == 1 && s.FirstBar == 0 && s.LastBar == 0, "totales de la serie");

		// 2) Índices repetidos o anteriores (recarga, paso de histórico a vivo): no se suman dos veces.
		Check(!s.Add(Buy(4, t0, 26000.25, 100), 0) && !s.Add(Buy(1, t0, 26000.25, 100), 0) && s.Repeated == 2 && b.Total == 27, "índice repetido o anterior: ignorado");
		// 3) Inválidos: volumen cero, precio fuera de la grilla, vela negativa.
		Check(!s.Add(Buy(5, t0, 26000.25, 0), 0) && !s.Add(Ev(6, t0, 26000.10, 5, 26000.00, 26000.25), 0) && !s.Add(Buy(7, t0, 26000.25, 5), -1) && s.InvalidEvents == 3 && b.Total == 27,
			"volumen cero, precio fuera de la grilla o sin vela: ignorados y contados");
		// 4) Saltos de índice: contados; el evento se suma igual.
		Check(s.Add(Buy(20, t0, 26000.25, 1), 0) && s.IndexGaps == 12 && b.Total == 28, "salto en la serie: contado");

		// 5) Otra vela, y precios muy lejos (el arreglo crece hacia los dos lados sin perder nada).
		s.Add(Sell(21, t0.AddMinutes(1), 25990.00, 3), 1);
		s.Add(Buy(22, t0.AddMinutes(1), 26010.00, 4), 1);
		s.Add(Buy(23, t0.AddMinutes(1), 25980.00, 6), 1);
		FootprintBar b1 = s.Get(1);
		Check(b1.Total == 13 && b1.LowTicks == 103920 && b1.HighTicks == 104040 && b1.Levels == 121 && b1.TradedLevels() == 3 && b1.BidAt(103960) == 3 && b1.AskAt(104040) == 4
			&& b1.AskAt(103920) == 6 && b1.PocTicks() == 103920 && s.Get(0).Total == 28 && s.Get(2) == null && s.BarsWithData == 2, "segunda vela con precios a 30 puntos: cada vela guarda lo suyo");

		// 6) POC con empate: el precio más bajo.
		var e = new FootprintBar();
		e.Add(100, 5, BigSide.Ask); e.Add(102, 5, BigSide.Bid); e.Add(101, 4, BigSide.Ask);
		Check(e.PocTicks() == 100, "POC con empate: el precio más bajo");

		// 7) Filas agrupadas de a 4 ticks: fila = parte entera de (precio en ticks / 4).
		var g = new FootprintBar();
		g.Add(103, 1, BigSide.Bid);           // fila 25
		g.Add(104, 10, BigSide.Ask);          // fila 26
		g.Add(105, 20, BigSide.Bid);          // fila 26
		g.Add(107, 3, BigSide.Indeterminado); // fila 26
		g.Add(108, 7, BigSide.Ask);           // fila 27
		FootRows r4 = g.Rows(4, 0, 0), r1 = g.Rows(1, 0, 0);
		Check(r4.Count == 3 && r4.FirstRow == 25 && r4.Bid[0] == 1 && r4.Ask[1] == 10 && r4.Bid[1] == 20 && r4.Neutral[1] == 3 && r4.Ask[2] == 7 && r4.PocRow == 1 && r4.MaxTotal == 33
			&& r4.MaxAbsDelta == 10 && r4.LowTicksOf(1) == 104 && r4.Total(1) == 33 && r4.Delta(1) == -10, "filas de 4 ticks: sumas, POC de la fila y Δ máximo");
		Check(r1.Count == 6 && r1.FirstRow == 103 && r1.Bid[2] == 20 && r1.Total(3) == 0 && r1.PocRow == 2 && r1.Bid.Sum() + r1.Ask.Sum() + r1.Neutral.Sum() == g.Total
			&& r4.Bid.Sum() + r4.Ask.Sum() + r4.Neutral.Sum() == g.Total, "filas de 1 tick: una por precio entre el mínimo y el máximo; agrupar no pierde volumen");
		Check(object.ReferenceEquals(g.Rows(1, 0, 0), g.Rows(1, 0, 0)) && !object.ReferenceEquals(r4, g.Rows(4, 3, 10)), "las filas se recalculan solo si cambia la vela o los parámetros");
		FootRows before = g.Rows(1, 0, 0);
		g.Add(108, 1, BigSide.Ask);
		Check(!object.ReferenceEquals(before, g.Rows(1, 0, 0)) && g.Rows(1, 0, 0).Ask[5] == 8 && before.Ask[5] == 7, "al sumar un evento, las filas nuevas lo incluyen y las viejas no cambian");

		// 8) Desequilibrios en diagonal, razón 3 y mínimo 10.
		var d = new FootprintBar();
		d.Add(100, 10, BigSide.Bid); d.Add(100, 2, BigSide.Ask);
		d.Add(101, 5, BigSide.Bid); d.Add(101, 30, BigSide.Ask);     // compras 30 contra ventas 10 de abajo: 3 veces justo -> comprador
		d.Add(102, 40, BigSide.Bid); d.Add(102, 29, BigSide.Ask);    // compras 29 contra ventas 5 de abajo -> comprador ; ventas 40 contra compras 13 de arriba -> vendedor
		d.Add(103, 9, BigSide.Bid); d.Add(103, 13, BigSide.Ask);     // ventas 9: menos que el mínimo
		FootRows q = d.Rows(1, 3.0, 10);
		Check(q.AskImbalance.SequenceEqual(new[] { false, true, true, false }) && q.BidImbalance.SequenceEqual(new[] { false, false, true, false }) && q.AskImbalances == 2 && q.BidImbalances == 1,
			"desequilibrios: compras de una fila contra ventas de la de abajo y ventas contra compras de la de arriba (razón justa incluida)");
		Check(d.Rows(1, 3.01, 10).AskImbalances == 1 && d.Rows(1, 3.0, 31).AskImbalances == 0 && d.Rows(1, 0, 10).AskImbalances == 0 && d.Rows(1, 0, 10).BidImbalances == 0,
			"desequilibrios: razón apenas mayor, mínimo mayor y razón 0 (apagados)");
		var z = new FootprintBar();
		z.Add(200, 12, BigSide.Ask); z.Add(201, 12, BigSide.Ask); z.Add(202, 15, BigSide.Bid);
		FootRows qz = z.Rows(1, 3.0, 10);
		Check(qz.AskImbalance.SequenceEqual(new[] { false, true, false }) && qz.BidImbalance.SequenceEqual(new[] { false, false, false }),
			"desequilibrios: contra cero cuenta si alcanza el mínimo; la fila más baja no tiene con qué comparar las compras ni la más alta las ventas");

		// 9) Huella digital: iguales celdas, igual huella; cualquier diferencia la cambia; el orden de llegada no importa.
		var h1 = new FootprintBar(); var h2 = new FootprintBar(); var h3 = new FootprintBar(); var h4 = new FootprintBar();
		h1.Add(100, 5, BigSide.Ask); h1.Add(101, 3, BigSide.Bid); h1.Add(100, 2, BigSide.Ask);
		h2.Add(101, 3, BigSide.Bid); h2.Add(100, 7, BigSide.Ask);
		h3.Add(101, 3, BigSide.Bid); h3.Add(100, 7, BigSide.Bid);
		h4.Add(101, 3, BigSide.Bid); h4.Add(100, 7, BigSide.Ask); h4.Add(99, 1, BigSide.Indeterminado);
		Check(h1.Checksum() == h2.Checksum() && h1.Checksum() != h3.Checksum() && h1.Checksum() != h4.Checksum() && new FootprintBar().Checksum() == 14695981039346656037UL,
			"huella digital: depende solo de las celdas");
		Check(h2.Checksum().ToString("x16", Inv) == "3ce157053bdf2fc0", "huella digital: el valor que da la cuenta hecha aparte en Python para las mismas celdas");

		// 10) Límite entre velas (regla de NinjaTrader para velas de tiempo): un evento justo en el límite es de la vela siguiente.
		Check(FootClock.CloseOf(Nt(11, 31, 0, 0), 1) == Nt(11, 32, 0, 0) && FootClock.CloseOf(Nt(11, 31, 59, 999), 1) == Nt(11, 32, 0, 0) && FootClock.CloseOf(Nt(11, 30, 59, 999), 1) == Nt(11, 31, 0, 0),
			"vela de 1 minuto: 11:31:00.000 ya es de la vela que cierra 11:32");
		Check(FootClock.CloseOf(Nt(11, 34, 59, 999), 5) == Nt(11, 35, 0, 0) && FootClock.CloseOf(Nt(11, 35, 0, 0), 5) == Nt(11, 40, 0, 0), "vela de 5 minutos");

		// 11) Cotización sintética (bid = last y ask = bid + 1 tick en casi todos): el volumen se conserva, sin lado.
		var syn = new FootprintSeries(Tick);
		for (int i = 0; i < 520; i++) syn.Add(Ev(i, t0, 26000.00, 1, 26000.00, 26000.25), 0);
		FootprintBar sb = syn.Get(0);
		Check(sb.Total == 520 && sb.BidVolume == 499 && sb.NeutralVolume == 21 && syn.SyntheticEvents == 21, "cotización sintética: desde el evento 500 el volumen queda sin lado");

		// 12) Sin bid/ask, bloqueada o cruzada: sin lado.
		var nq = new FootprintSeries(Tick);
		nq.Add(Ev(0, t0, 26000.25, 3, double.NaN, double.NaN), 0);
		nq.Add(Ev(1, t0, 26000.25, 4, 26000.25, 26000.25), 0);
		nq.Add(Ev(2, t0, 26000.25, 5, 26000.50, 26000.25), 0);
		nq.Add(Ev(3, t0, 26000.75, 6, 26000.00, 26000.25), 0);      // por encima del ask: compra
		nq.Add(Ev(4, t0, 25999.50, 7, 26000.00, 26000.25), 0);      // por debajo del bid: venta
		Check(nq.Get(0).NeutralVolume == 12 && nq.Get(0).AskVolume == 6 && nq.Get(0).BidVolume == 7 && nq.NeutralVolume == 12, "sin bid/ask, bloqueada o cruzada: sin lado; fuera de la cotización: del lado que corresponde");

		// 13) Vivo: la vela queda marcada, y los contadores separan histórico y vivo.
		var lv = new FootprintSeries(Tick);
		lv.Add(Buy(0, t0, 26000.25, 1), 0);
		lv.Add(Buy(1, t0.AddSeconds(1), 26000.25, 1, "RT_LIVE"), 0);
		lv.Add(Buy(2, t0.AddMinutes(1), 26000.25, 1, "RT_LIVE"), 1);
		Check(lv.Get(0).HasRealtime && lv.Get(1).HasRealtime && lv.HistEvents == 1 && lv.RtEvents == 2 && lv.FirstRtTime == t0.AddSeconds(1) && lv.LastHistTime == t0, "vivo: vela marcada y contadores separados");
		lv.SkipTo(50);
		Check(!lv.Add(Buy(40, t0, 26000.25, 1), 1) && lv.SkippedHistory == 48 && lv.Add(Buy(51, t0, 26000.25, 1, "RT_LIVE"), 1), "histórico desactivado: lo salteado no se suma después");

		// 14) Textos y fila automática.
		Check(FootText.Cell(140, 125) == "140x125" && FootText.Sigma(1375) == "Σ 1.375" && FootText.Delta(53) == "Δ +53" && FootText.Delta(-251) == "Δ −251" && FootText.Delta(0) == "Δ 0",
			"textos de la celda, Σ y Δ");
		Check(FootText.AutoRowTicks(14, 14) == 1 && FootText.AutoRowTicks(13.9, 14) == 2 && FootText.AutoRowTicks(3.5, 14) == 4 && FootText.AutoRowTicks(3.4, 14) == 5
			&& FootText.AutoRowTicks(0.1, 14) == 200 && FootText.AutoRowTicks(0, 14) == 800, "fila automática: la menor agrupación en la que entra un renglón de texto");

		// 15) Registro: una fila por vela.
		var clock = new SessionClock(SessionClock.FindNewYork());
		TimeZoneInfo tz = TimeZoneInfo.FindSystemTimeZoneById("Argentina Standard Time");
		string[] hdr = FootprintCsv.Header.Split(','), row = FootprintCsv.Format(Nt(11, 31, 0, 0), d, clock, tz, Tick, 138).Split(',');
		Func<string, string> col = n => row[Array.IndexOf(hdr, n)];
		Check(hdr.Length == row.Length && col("cierre_nt") == "2026-11-24T11:31:00.0000000" && col("cierre_utc") == "2026-11-24T14:31:00.0000000Z" && col("trade_date") == "2026-11-24"
			&& col("tramo") == "APERTURA" && col("sigma") == "138" && col("delta") == "10" && col("ventas") == "64" && col("compras") == "74" && col("sin_lado") == "0" && col("operaciones") == "8"
			&& col("minimo") == "25" && col("maximo") == "25.75" && col("niveles") == "4" && col("niveles_con_volumen") == "4" && col("poc") == "25.5" && col("poc4") == "25"
			&& col("deseq1_compra") == "2" && col("deseq1_venta") == "1" && col("deseq4_compra") == "0" && col("deseq4_venta") == "0" && col("huella").Length == 16 && col("fuente") == "HIST"
			&& col("volumen_vela") == "138", "registro: columnas de una vela");
		row = FootprintCsv.Format(Nt(11, 30, 0, 0), d, clock, tz, Tick, -1).Split(',');
		Check(col("tramo") == "ETH" && col("volumen_vela") == "", "registro: la vela que cierra 09:30:00 ET todavía no es de la sesión regular; sin volumen de vela, vacío");

		// 16) Contra una cuenta hecha aparte, de la forma más simple, sobre 20.000 eventos al azar repartidos en velas de 1 minuto.
		var rnd = new Random(23);
		var series = new FootprintSeries(Tick);
		var naive = new Dictionary<DateTime, Dictionary<long, long[]>>();
		var closes = new List<DateTime>();
		DateTime tt = Nt(11, 29, 58, 0);
		for (int i = 0; i < 20000; i++)
		{
			tt = tt.AddMilliseconds(rnd.Next(100) < 60 ? 0 : rnd.Next(1, 400));
			if (rnd.Next(500) == 0) tt = new DateTime(tt.Ticks - tt.Ticks % TimeSpan.TicksPerMinute).AddMinutes(1);     // justo en el límite
			long pt = 104000 + rnd.Next(-30, 31);
			long vol = rnd.Next(100) < 5 ? rnd.Next(5, 60) : rnd.Next(1, 4);
			int sd = rnd.Next(100);
			double px = pt * Tick;
			BigTick ev = sd < 47 ? Buy(i, tt, px, vol) : sd < 94 ? Sell(i, tt, px, vol) : Ev(i, tt, px, vol, px - Tick, px + Tick);
			if (rnd.Next(300) == 0) ev.Volume = 0;
			DateTime close = FootClock.CloseOf(tt, 1);
			if (closes.Count == 0 || closes[closes.Count - 1] != close) closes.Add(close);
			series.Add(ev, closes.Count - 1);
			if (ev.Volume <= 0) continue;
			Dictionary<long, long[]> cells;
			if (!naive.TryGetValue(close, out cells)) { cells = new Dictionary<long, long[]>(); naive[close] = cells; }
			long[] c;
			if (!cells.TryGetValue(pt, out c)) { c = new long[3]; cells[pt] = c; }
			c[sd < 47 ? 1 : sd < 94 ? 0 : 2] += vol;
		}
		bool same = closes.Count > 20;
		long totalNaive = 0;
		for (int k = 0; same && k < closes.Count; k++)
		{
			FootprintBar fb = series.Get(k);
			Dictionary<long, long[]> cells;
			if (!naive.TryGetValue(closes[k], out cells)) { same = fb == null; continue; }
			same = fb != null && fb.TradedLevels() == cells.Count && fb.LowTicks == cells.Keys.Min() && fb.HighTicks == cells.Keys.Max();
			foreach (KeyValuePair<long, long[]> kv in cells)
			{
				same = same && fb.BidAt(kv.Key) == kv.Value[0] && fb.AskAt(kv.Key) == kv.Value[1] && fb.NeutralAt(kv.Key) == kv.Value[2];
				totalNaive += kv.Value[0] + kv.Value[1] + kv.Value[2];
			}
		}
		Check(same && totalNaive == series.Volume && series.InvalidEvents > 20, "20.000 eventos al azar en " + closes.Count + " velas: cada celda igual a una cuenta hecha aparte");
	}

	// Zonas de volumen grande (ZV-v0.1). Los mismos casos, con los mismos números, están en la autoprueba de tools/footprint.py.
	static void ZoneTest()
	{
		DateTime t = Nt(11, 31, 0, 0);        // la primera ventana cierra 11:32
		var clock = new SessionClock(SessionClock.FindNewYork());
		TimeZoneInfo tz = TimeZoneInfo.FindSystemTimeZoneById("Argentina Standard Time");
		string[] hdr = ZoneCsv.Header.Split(',');

		// Z1) Filas grandes contiguas forman una zona; una fila chica en el medio las separa. Nada se registra hasta cerrar la ventana.
		var z = new ZoneTracker(1, 4, 20, 0);
		z.Add(t.AddSeconds(1), 400, 30, BigSide.Ask, false);
		z.Add(t.AddSeconds(2), 401, 5, BigSide.Bid, false);
		z.Add(t.AddSeconds(3), 404, 25, BigSide.Bid, false);
		z.Add(t.AddSeconds(4), 408, 3, BigSide.Ask, false);
		z.Add(t.AddSeconds(5), 416, 22, BigSide.Ask, false);
		List<VolumeZone> forming = z.FormingZones();
		Check(z.Zones.Count == 0 && z.Windows == 0 && forming.Count == 2 && forming[0].Forming && forming[0].Number == 0 && forming[0].Total == 60 && forming[1].LowTicks == 416,
			"zonas: la ventana en curso no produce zonas registradas hasta cerrar (pero se pueden ver formándose)");
		z.Add(t.AddMinutes(1), 430, 1, BigSide.Bid, false);          // justo en el límite: ya es de la ventana siguiente, y cierra la primera
		VolumeZone a1 = z.Zones[0], a2 = z.Zones[1];
		Check(z.Zones.Count == 2 && a1.Number == 1 && a1.LowTicks == 400 && a1.HighTicks == 407 && a1.Rows == 2 && a1.Total == 60 && a1.BidVolume == 30 && a1.AskVolume == 30 && a1.MaxRow == 35
			&& a1.State == ZoneState.Cerca && a1.Side == ZoneSide.Pareja && !a1.Forming && a1.WindowClose == t.AddMinutes(1)
			&& a2.Number == 2 && a2.LowTicks == 416 && a2.HighTicks == 419 && a2.Rows == 1 && a2.Total == 22 && a2.AskVolume == 22 && a2.Side == ZoneSide.Compras && z.Windows == 1 && z.LiveCount == 2,
			"zonas: filas grandes contiguas forman una zona; una fila chica en el medio las separa");
		// Z2) Vida: un minuto entero fuera -> ALEJADA; el primero que vuelve a tocar -> PROBADA.
		z.Add(t.AddMinutes(2).AddSeconds(1), 419, 1, BigSide.Ask, false);      // cierra la ventana 2 (rango 430-430)
		Check(a1.State == ZoneState.Alejada && a1.AwaySide == 1 && a1.AwayClose == t.AddMinutes(2) && a2.State == ZoneState.Alejada && z.AwayCount == 2, "zonas: un minuto entero fuera de la banda -> ALEJADA");
		z.Add(t.AddMinutes(2).AddSeconds(2), 412, 1, BigSide.Bid, false);
		z.Add(t.AddMinutes(3).AddSeconds(1), 407, 1, BigSide.Bid, false);      // cierra la ventana 3 (rango 412-419): toca la segunda, no la primera
		Check(a2.State == ZoneState.Probada && a2.TestClose == t.AddMinutes(3) && a1.State == ZoneState.Alejada && z.LiveCount == 1 && z.TestedCount == 1, "zonas: el primer minuto que vuelve a tocar la banda -> PROBADA");
		z.Add(t.AddMinutes(4).AddSeconds(1), 500, 1, BigSide.Ask, false);      // cierra la ventana 4 (rango 407-407): toca el borde de la primera
		int versionBefore = z.Version;
		z.Add(t.AddSeconds(1), 500, 1, BigSide.Ask, false);                    // hora que retrocede: se suma en la ventana en curso
		Check(a1.State == ZoneState.Probada && a1.TestClose == t.AddMinutes(4) && z.LiveCount == 0 && z.Windows == 4 && z.Backwards == 1 && z.Zones.Count == 2 && z.Version == versionBefore,
			"zonas: tocar el borde de la banda cuenta; la hora que retrocede no abre una ventana vieja");
		string[] row = ZoneCsv.Format(a1, clock, tz, Tick).Split(',');
		Check(hdr.Length == row.Length && string.Join("|", row) == "1|2026-11-24T11:32:00.0000000|2026-11-24T14:32:00.0000000Z|2026-11-24|APERTURA|100|101.75|2|60|30|30|0|0|PAREJA|35|PROBADA|"
			+ "2026-11-24T11:33:00.0000000|ARRIBA|2026-11-24T11:35:00.0000000|3|HIST", "zonas: fila del registro");
		row = ZoneCsv.Format(a2, clock, tz, Tick).Split(',');
		Func<string, string> col = n => row[Array.IndexOf(hdr, n)];
		Check(col("predominio") == "COMPRAS" && col("estado") == "PROBADA" && col("probada_nt") == "2026-11-24T11:34:00.0000000" && col("minutos_hasta_probada") == "2" && col("minimo") == "104"
			&& col("maximo") == "104.75", "zonas: segunda zona, probada a los 2 minutos");

		// Z3) Mientras los minutos siguientes tocan la banda sigue CERCA; alejada por debajo; un rango que cruza la banda la da por probada.
		z = new ZoneTracker(1, 4, 20, 0);
		z.Add(t.AddSeconds(1), 400, 20, BigSide.Bid, true);
		z.Add(t.AddMinutes(1).AddSeconds(1), 403, 1, BigSide.Ask, false);
		z.Add(t.AddMinutes(2).AddSeconds(1), 399, 1, BigSide.Ask, false);
		VolumeZone b1 = z.Zones[0];
		row = ZoneCsv.Format(b1, clock, tz, Tick).Split(',');
		Check(b1.State == ZoneState.Cerca && b1.HasRealtime && col("fuente") == "RT" && col("predominio") == "VENTAS" && col("estado") == "CERCA" && col("alejada_nt") == "" && col("precio_quedo") == ""
			&& col("probada_nt") == "" && col("minutos_hasta_probada") == "", "zonas: mientras los minutos siguientes tocan la banda sigue CERCA");
		z.Add(t.AddMinutes(3).AddSeconds(1), 410, 1, BigSide.Ask, false);      // cierra la ventana 3 (399): fuera, por debajo
		Check(b1.State == ZoneState.Alejada && b1.AwaySide == -1 && b1.AwayClose == t.AddMinutes(3) && ZoneCsv.Format(b1, clock, tz, Tick).Split(',')[Array.IndexOf(hdr, "precio_quedo")] == "ABAJO",
			"zonas: alejada con el precio por debajo");
		z.Add(t.AddMinutes(4).AddSeconds(1), 390, 1, BigSide.Ask, false);      // cierra la ventana 4 (410): fuera por arriba; no cambia nada
		z.Add(t.AddMinutes(5).AddSeconds(1), 395, 1, BigSide.Ask, false);      // cierra la ventana 5 (390)
		z.Add(t.AddMinutes(5).AddSeconds(2), 404, 1, BigSide.Ask, false);      // ventana 6: rango 395-404, cruza la banda sin negociar adentro
		z.CloseWindow();
		Check(b1.AwaySide == -1 && b1.State == ZoneState.Probada && b1.TestClose == t.AddMinutes(6) && z.Windows == 6, "zonas: un minuto cuyo rango cruza la banda la da por probada");
		z.CloseWindow();
		Check(z.Windows == 6, "zonas: cerrar dos veces no cuenta dos ventanas");

		// Z4) Mínimo de diferencia: la fila grande pero pareja no cuenta.
		z = new ZoneTracker(1, 4, 20, 10);
		z.Add(t.AddSeconds(1), 400, 15, BigSide.Bid, false); z.Add(t.AddSeconds(1), 400, 20, BigSide.Ask, false);
		z.Add(t.AddSeconds(1), 404, 5, BigSide.Bid, false); z.Add(t.AddSeconds(1), 404, 30, BigSide.Ask, false);
		z.Add(t.AddSeconds(1), 408, 40, BigSide.Bid, false); z.Add(t.AddSeconds(1), 409, 29, BigSide.Ask, false);
		z.Add(t.AddSeconds(1), 416, 30, BigSide.Bid, false); z.Add(t.AddSeconds(1), 417, 20, BigSide.Ask, false); z.Add(t.AddSeconds(1), 418, 9, BigSide.Indeterminado, false);
		z.CloseWindow();
		Check(z.Zones.Count == 2 && z.Zones[0].LowTicks == 404 && z.Zones[0].HighTicks == 411 && z.Zones[0].Total == 104 && z.Zones[0].BidVolume == 45 && z.Zones[0].AskVolume == 59
			&& z.Zones[1].LowTicks == 416 && z.Zones[1].HighTicks == 419 && z.Zones[1].Total == 59 && z.Zones[1].NeutralVolume == 9 && z.Zones[1].Delta == -10,
			"zonas: con mínimo de diferencia, la fila grande pero pareja no cuenta");

		// Z5) Predominio desde el 10 % justo.
		Func<long, long, ZoneSide> side = (bid, ask) => new VolumeZone { BidVolume = bid, AskVolume = ask }.Side;
		Check(side(45, 55) == ZoneSide.Compras && side(46, 55) == ZoneSide.Pareja && side(55, 45) == ZoneSide.Ventas && side(0, 0) == ZoneSide.Pareja && side(0, 7) == ZoneSide.Compras,
			"zonas: predominio desde el 10 % justo");

		// Z6) Ventanas de 5 minutos y filas de 1 tick.
		z = new ZoneTracker(5, 1, 10, 0);
		DateTime t35 = Nt(11, 35, 0, 0);
		z.Add(t35.AddTicks(-1), 400, 10, BigSide.Ask, false);
		z.Add(t35, 401, 10, BigSide.Bid, false);
		z.Add(t35.AddMinutes(5), 500, 1, BigSide.Bid, false);
		Check(z.Zones.Count == 2 && z.Zones[0].WindowClose == t35 && z.Zones[0].LowTicks == 400 && z.Zones[0].HighTicks == 400 && z.Zones[1].WindowClose == t35.AddMinutes(5) && z.Zones[1].LowTicks == 401
			&& z.Zones[0].State == ZoneState.Alejada && z.Zones[0].AwaySide == 1, "zonas: ventanas de 5 minutos y filas de 1 tick");

		// Z7) Conectado a la serie de la huella: mismos eventos, mismo lado; índices repetidos e inválidos no llegan a las zonas.
		var fs = new FootprintSeries(Tick) { Zones = new ZoneTracker(1, 4, 20, 0) };
		fs.Add(Buy(0, t.AddSeconds(1), 100.00, 12), 0);
		fs.Add(Sell(1, t.AddSeconds(1), 100.25, 9), 0);
		fs.Add(Buy(1, t.AddSeconds(1), 100.25, 500), 0);                // índice repetido
		fs.Add(Buy(2, t.AddSeconds(1), 100.25, 0), 0);                  // volumen cero
		fs.Add(Ev(3, t.AddSeconds(2), 100.50, 4, 100.25, 100.75), 0);   // dentro del spread: sin lado
		fs.Add(Buy(4, t.AddMinutes(1), 120.00, 1), 1);
		VolumeZone c1 = fs.Zones.Zones.Count == 1 ? fs.Zones.Zones[0] : new VolumeZone();
		Check(c1.LowTicks == 400 && c1.HighTicks == 403 && c1.Total == 25 && c1.AskVolume == 12 && c1.BidVolume == 9 && c1.NeutralVolume == 4, "zonas conectadas a la huella: mismo volumen y mismo lado que las celdas");

		// Z8) Contra una cuenta hecha aparte, de la forma más simple, sobre 30.000 eventos al azar: se guardan todos los eventos y,
		// para cada ventana, se suman las filas y se buscan las grandes contiguas; la vida se sigue hacia adelante, zona por zona.
		var rnd = new Random(31);
		var zr = new ZoneTracker(1, 4, 25, 0);
		var wins = new SortedDictionary<DateTime, Dictionary<long, long>>();      // cierre -> fila -> total
		var ranges = new SortedDictionary<DateTime, long[]>();                    // cierre -> {mínimo, máximo}
		DateTime tt = t;
		long px = 400;
		for (int i = 0; i < 30000; i++)
		{
			tt = tt.AddMilliseconds(new[] { 0, 0, 3, 40, 900, 4000 }[rnd.Next(6)]);
			px += new[] { -2, -1, 0, 0, 1, 2 }[rnd.Next(6)];
			if (rnd.Next(100) == 0) px += rnd.Next(2) == 0 ? -40 : 35;
			long v = new[] { 1, 1, 2, 5, 14 }[rnd.Next(5)];
			int sd = rnd.Next(5);
			zr.Add(tt, px, v, sd < 2 ? BigSide.Bid : sd < 4 ? BigSide.Ask : BigSide.Indeterminado, false);
			DateTime close = FootClock.CloseOf(tt, 1);
			Dictionary<long, long> rows;
			if (!wins.TryGetValue(close, out rows)) { rows = new Dictionary<long, long>(); wins[close] = rows; }
			long cur;
			rows.TryGetValue(px / 4, out cur);
			rows[px / 4] = cur + v;
			long[] r;
			if (!ranges.TryGetValue(close, out r)) ranges[close] = new[] { px, px };
			else { if (px < r[0]) r[0] = px; if (px > r[1]) r[1] = px; }
		}
		zr.CloseWindow();
		var naive = new List<long[]>();           // {cierre, mínimo, máximo, total, filas}
		foreach (KeyValuePair<DateTime, Dictionary<long, long>> kv in wins)
		{
			List<long> keys = kv.Value.Keys.OrderBy(k => k).ToList();
			int i = 0;
			while (i < keys.Count)
			{
				if (kv.Value[keys[i]] < 25) { i++; continue; }
				int j = i;
				long total = kv.Value[keys[i]];
				while (j + 1 < keys.Count && keys[j + 1] == keys[j] + 1 && kv.Value[keys[j + 1]] >= 25) { j++; total += kv.Value[keys[j]]; }
				naive.Add(new[] { kv.Key.Ticks, keys[i] * 4, keys[j] * 4 + 3, total, j - i + 1 });
				i = j + 1;
			}
		}
		bool same = naive.Count == zr.Zones.Count && naive.Count > 50;
		int tested = 0, away = 0, multi = 0;
		for (int k = 0; same && k < naive.Count; k++)
		{
			VolumeZone q = zr.Zones[k];
			same = q.WindowClose.Ticks == naive[k][0] && q.LowTicks == naive[k][1] && q.HighTicks == naive[k][2] && q.Total == naive[k][3] && q.Rows == naive[k][4] && q.Number == k + 1;
			ZoneState st = ZoneState.Cerca;
			DateTime awayAt = DateTime.MinValue, testAt = DateTime.MinValue;
			foreach (KeyValuePair<DateTime, long[]> r in ranges)
			{
				if (r.Key <= q.WindowClose) continue;
				bool touches = r.Value[0] <= q.HighTicks && r.Value[1] >= q.LowTicks;
				if (st == ZoneState.Cerca && !touches) { st = ZoneState.Alejada; awayAt = r.Key; }
				else if (st == ZoneState.Alejada && touches) { st = ZoneState.Probada; testAt = r.Key; break; }
			}
			same = same && q.State == st && q.AwayClose == awayAt && q.TestClose == testAt;
			if (st == ZoneState.Probada) tested++;
			if (st == ZoneState.Alejada) away++;
			if (q.Rows > 1) multi++;
		}
		Check(same && tested > 10 && away > 0 && multi > 0 && zr.LiveCount == zr.Zones.Count - tested,
			"30.000 eventos al azar: " + zr.Zones.Count + " zonas (" + tested + " probadas, " + away + " alejadas sin volver) iguales, con su vida, a una cuenta hecha aparte");
	}

	// Zonas a la vista (ZS-v0.1). Los mismos casos, con los mismos números, están en la autoprueba de tools/footprint.py.
	static void SelectTest()
	{
		var clock = new SessionClock(SessionClock.FindNewYork());
		TimeZoneInfo tz = TimeZoneInfo.FindSystemTimeZoneById("Argentina Standard Time");
		Func<VolumeZone, DateTime> ses = q => ZoneCsv.TradeDateOf(q.WindowClose, clock, tz);
		DateTime now = Nt(12, 0, 0, 0), d23 = new DateTime(2026, 11, 23);
		Func<int, DateTime, long, long, long, DateTime?, VolumeZone> mk = (num, close, lo, hi, total, test) => new VolumeZone
		{
			Number = num, WindowClose = close, LowTicks = lo, HighTicks = hi, Total = total, State = test.HasValue ? ZoneState.Probada : ZoneState.Alejada, TestClose = test ?? DateTime.MinValue
		};
		var all = new List<VolumeZone>
		{
			mk(1, Nt(11, 32, 0, 0), 400, 403, 900, null), mk(2, Nt(11, 33, 0, 0), 402, 407, 1500, null), mk(3, Nt(11, 34, 0, 0), 500, 503, 900, null),
			mk(4, Nt(11, 35, 0, 0), 600, 603, 2000, Nt(11, 46, 0, 0)), mk(5, Nt(11, 36, 0, 0), 700, 703, 800, Nt(11, 45, 0, 0)), mk(6, Nt(11, 37, 0, 0), 601, 602, 700, null),
			mk(7, Nt(11, 38, 0, 0), 800, 803, 900, null), mk(8, d23.AddHours(15), 900, 903, 650, null), mk(9, d23.AddHours(15).AddMinutes(1), 902, 905, 3000, null),
			mk(10, d23.AddHours(20).AddMinutes(1), 1000, 1003, 1200, null)
		};
		Func<int, int, List<VolumeZone>, string> pick = (top, keep, forming) =>
			string.Join(" ", ZoneSelect.Pick(ZoneSelect.Candidates(all, now, keep), forming, top, ses).Select(q => q.Forming ? "F" + q.LowTicks.ToString(Inv) : q.Number.ToString(Inv)));

		// S1) Las más grandes de cada sesión; la sin probar que pisa a otra sin probar más grande no cuenta; empate: la más antigua.
		Check(pick(5, 15, null) == "4 2 10 3 7 9", "a la vista: las más grandes de cada sesión; la que pisa a otra sin probar más grande no cuenta; empate, la más antigua");
		Check(pick(2, 15, null) == "4 2 9" && pick(0, 15, null) == "" && ZoneSelect.Pick(new List<VolumeZone>(), null, 5, ses).Count == 0, "a la vista: el máximo es por sesión; con 0 no hay selección");
		Check(pick(6, 15, null) == "4 2 10 3 7 6 9", "a la vista: una probada reciente no tapa a una sin probar que la pisa");
		// S2) La probada queda mientras pasaron menos de M minutos desde que el precio volvió.
		Check(pick(5, 14, null) == "2 10 3 7 6 9" && pick(7, 16, null) == "4 2 10 3 7 5 6 9" && pick(3, 0, null) == "2 10 3 9", "a la vista: la probada queda mientras pasaron menos de M minutos (14 < 15, 15 no)");
		// S3) Las que se están formando compiten igual: entran si son más grandes, pisan a las cerradas más chicas y, si empatan, van después.
		var f1 = new VolumeZone { WindowClose = Nt(12, 1, 0, 0), LowTicks = 498, HighTicks = 501, Total = 950, Forming = true, State = ZoneState.Cerca };
		var f2 = new VolumeZone { WindowClose = Nt(12, 1, 0, 0), LowTicks = 1100, HighTicks = 1103, Total = 900, Forming = true, State = ZoneState.Cerca };
		Check(pick(5, 15, new List<VolumeZone> { f1 }) == "4 2 10 F498 7 9" && pick(5, 15, new List<VolumeZone> { f2 }) == "4 2 10 3 7 9" && pick(6, 15, new List<VolumeZone> { f2 }) == "4 2 10 3 7 F1100 9",
			"a la vista: las zonas que se están formando compiten con las cerradas");
		// S4) La sesión cambia a las 18:00 de Nueva York (20:00 de Buenos Aires en noviembre); es la misma fecha que sale en el registro.
		Check(ZoneCsv.TradeDateOf(d23.AddHours(20).AddMinutes(1), clock, tz) == new DateTime(2026, 11, 24) && ZoneCsv.TradeDateOf(d23.AddHours(19), clock, tz) == d23
			&& ZoneCsv.TradeDateOf(d23.AddHours(20), clock, tz) == d23
			&& ZoneCsv.TradeDateOf(all[0].WindowClose, clock, tz).ToString("yyyy-MM-dd", Inv) == ZoneCsv.Format(all[0], clock, tz, Tick).Split(',')[Array.IndexOf(ZoneCsv.Header.Split(','), "trade_date")],
			"a la vista: la sesión cambia a las 18:00 de Nueva York (la ventana que cierra 18:01 ya es del día siguiente)");
		// S5) Ventana por ventana, con el armador de zonas: la probada deja su lugar cuando pasan los minutos.
		DateTime t = Nt(11, 31, 0, 0);
		var zs = new ZoneTracker(1, 4, 20, 0);
		var log = new List<string>();
		int seen = 0;
		Action<DateTime, long, long, BigSide> add = (when, px, v, sd) =>
		{
			zs.Add(when, px, v, sd, false);
			if (zs.Windows == seen) return;
			seen = zs.Windows;
			log.Add(TimeConv.Iso(zs.LastWindowClose) + "," + string.Join(" ", ZoneSelect.Pick(ZoneSelect.Candidates(zs.Zones, zs.LastWindowClose, 5), null, 1, ses).Select(q => q.Number.ToString(Inv))));
		};
		add(t.AddSeconds(1), 400, 30, BigSide.Ask);
		add(t.AddSeconds(1), 416, 22, BigSide.Ask);
		add(t.AddMinutes(1).AddSeconds(1), 440, 25, BigSide.Bid);       // cierra 11:32: nacen 1 (30) y 2 (22)
		add(t.AddMinutes(2).AddSeconds(1), 400, 1, BigSide.Bid);        // cierra 11:33 (rango 440): las dos alejadas; nace 3 (25)
		add(t.AddMinutes(3).AddSeconds(1), 470, 1, BigSide.Bid);        // cierra 11:34 (rango 400): la 1 probada, la 3 alejada
		add(t.AddMinutes(9).AddSeconds(1), 470, 1, BigSide.Bid);        // cierra 11:35 (470)
		add(t.AddMinutes(10).AddSeconds(1), 470, 1, BigSide.Bid);       // cierra 11:41 (470): la 1 lleva 7 minutos probada
		Check(string.Join("|", log) == "2026-11-24T11:32:00.0000000,1|2026-11-24T11:33:00.0000000,1|2026-11-24T11:34:00.0000000,1|2026-11-24T11:35:00.0000000,1|2026-11-24T11:41:00.0000000,3"
			&& zs.LastWindowClose == t.AddMinutes(10), "a la vista: registro ventana por ventana; la probada deja su lugar cuando pasan los minutos");
	}

	// ---------------------------------------------------------------------------------------------------------------
	static DateTime ParseIso(string s)
	{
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

	sealed class Fed
	{
		public FootprintSeries Series;
		public List<DateTime> Closes = new List<DateTime>();
		public long BadRows, Backwards, VolumeBefore, RepeatedBefore;
		public int Offered;
	}

	/// <summary>Pasa cada fila de la captura por FootprintSeries (y por las zonas, si se piden) y vuelve a ofrecer las últimas 'border'.</summary>
	static Fed Feed(string path, int minutes, int border, ZoneTracker zones, Action afterEvent = null)
	{
		var fed = new Fed { Series = new FootprintSeries(Tick) { Zones = zones } };
		FootprintSeries series = fed.Series;
		List<DateTime> closes = fed.Closes;
		var tail = new Queue<KeyValuePair<BigTick, int>>();
		long idx = -1, badRows = 0, backwards = 0;
		using (var fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite, 1 << 20))
		using (var sr = new StreamReader(fs, Encoding.UTF8, false, 1 << 20))
		{
			string line = sr.ReadLine();
			if (line == null || line.TrimStart('﻿') != TradeCsv.Header) { Console.Error.WriteLine("encabezado inesperado en " + path); return null; }
			while ((line = sr.ReadLine()) != null)
			{
				string[] c = line.Split(',');
				if (c.Length < 26) { badRows++; continue; }
				idx++;
				var t = new BigTick { SeriesIndex = idx, Source = c[1], NtTime = ParseIso(c[2]), Price = Num(c[7]), Volume = long.Parse(c[8], Inv), Bid = Num(c[15]), Ask = Num(c[16]) };
				// La vela de cada evento: la que cierra después de su hora. Si la hora retrocede a una vela ya cerrada, se suma en la última (como en la gráfica).
				DateTime close = FootClock.CloseOf(t.NtTime, minutes);
				if (closes.Count == 0 || close > closes[closes.Count - 1]) closes.Add(close);
				else if (close < closes[closes.Count - 1]) backwards++;
				int bar = closes.Count - 1;
				if (border > 0)
				{
					tail.Enqueue(new KeyValuePair<BigTick, int>(t, bar));
					if (tail.Count > border) tail.Dequeue();
				}
				series.Add(t, bar);
				if (afterEvent != null) afterEvent();
			}
		}
		fed.BadRows = badRows;
		fed.Backwards = backwards;
		fed.VolumeBefore = series.Volume;
		fed.RepeatedBefore = series.Repeated;
		fed.Offered = tail.Count;
		foreach (KeyValuePair<BigTick, int> kv in tail) series.Add(kv.Key, kv.Value);
		return fed;
	}

	static bool Options(string[] args, int from, ref string tzId, ref int border)
	{
		int top = 0, keep = 0;
		return Options(args, from, ref tzId, ref border, ref top, ref keep, false);
	}

	static bool Options(string[] args, int from, ref string tzId, ref int border, ref int top, ref int keep, bool selection)
	{
		for (int i = from; i + 1 < args.Length; i += 2)
		{
			if (args[i] == "--tz") tzId = args[i + 1];
			else if (args[i] == "--borde") border = int.Parse(args[i + 1], Inv);
			else if (selection && args[i] == "--destacadas") top = int.Parse(args[i + 1], Inv);
			else if (selection && args[i] == "--minutos-probada") keep = int.Parse(args[i + 1], Inv);
			else { Console.Error.WriteLine("argumento desconocido: " + args[i]); return false; }
		}
		return true;
	}

	static int Capture(string[] args)
	{
		if (args.Length < 4) { Console.Error.WriteLine("uso: FootprintCheck captura <_trades.csv> <minutos> <salida.csv> [--tz zona] [--borde N]"); return 2; }
		string path = args[1], outPath = args[3], tzId = "Argentina Standard Time";
		int minutes = int.Parse(args[2], Inv), border = 0;
		if (!Options(args, 4, ref tzId, ref border)) return 2;
		var clock = new SessionClock(SessionClock.FindNewYork());
		TimeZoneInfo tz = TimeZoneInfo.FindSystemTimeZoneById(tzId);
		Fed fed = Feed(path, minutes, border, null);
		if (fed == null) return 2;
		FootprintSeries series = fed.Series;
		List<DateTime> closes = fed.Closes;
		long badRows = fed.BadRows, backwards = fed.Backwards, volumeBefore = fed.VolumeBefore, repeatedBefore = fed.RepeatedBefore;
		int offered = fed.Offered;
		int written = 0;
		using (var sw = new StreamWriter(outPath, false, new UTF8Encoding(false)))
		{
			sw.Write(FootprintCsv.Header + "\n");
			for (int k = 0; k < closes.Count; k++)
			{
				FootprintBar b = series.Get(k);
				if (b == null) continue;
				sw.Write(FootprintCsv.Format(closes[k], b, clock, tz, Tick, -1) + "\n");
				written++;
			}
		}
		Console.WriteLine(string.Format(Inv,
			"FootprintCheck captura: regla={0} minutos={1} filas={2} velas={3} contratos={4} ventas={5} compras={6} sin_lado={7} invalidos={8} filas_malas={9} sinteticos={10} "
			+ "hora_que_retrocede={11} | borde: ofrecidos_de_nuevo={12} ignorados={13} contratos_despues={14}",
			FootprintSeries.RuleVersion, minutes, series.Events, written, volumeBefore, series.BidVolume, series.AskVolume, series.NeutralVolume, series.InvalidEvents, badRows,
			series.SyntheticEvents, backwards, offered, series.Repeated - repeatedBefore, series.Volume));
		return (series.Volume == volumeBefore && series.Repeated - repeatedBefore == offered && written == series.BarsWithData) ? 0 : 1;
	}

	static int ZoneCapture(string[] args)
	{
		if (args.Length < 7)
		{
			Console.Error.WriteLine("uso: FootprintCheck zonas <_trades.csv> <minutos> <ticks por fila> <mínimo de contratos> <mínimo de diferencia> <salida.csv> [--tz zona] [--borde N] [--destacadas N --minutos-probada M]");
			return 2;
		}
		string path = args[1], outPath = args[6], tzId = "Argentina Standard Time";
		int minutes = int.Parse(args[2], Inv), rowTicks = int.Parse(args[3], Inv), border = 0, top = 0, keep = 15;
		long minVolume = long.Parse(args[4], Inv), minDelta = long.Parse(args[5], Inv);
		if (!Options(args, 7, ref tzId, ref border, ref top, ref keep, true)) return 2;
		var clock = new SessionClock(SessionClock.FindNewYork());
		TimeZoneInfo tz = TimeZoneInfo.FindSystemTimeZoneById(tzId);
		var zones = new ZoneTracker(minutes, rowTicks, minVolume, minDelta);
		// Zonas a la vista (ZS-v0.1): una línea por ventana cerrada, con la selección de ese momento.
		var selection = new List<string>();
		var sessions = new Dictionary<DateTime, DateTime>();
		Func<VolumeZone, DateTime> sessionOf = q =>
		{
			DateTime d;
			if (!sessions.TryGetValue(q.WindowClose, out d)) { d = ZoneCsv.TradeDateOf(q.WindowClose, clock, tz); sessions[q.WindowClose] = d; }
			return d;
		};
		int seenWindows = 0;
		Action afterEvent = () =>
		{
			if (zones.Windows == seenWindows) return;
			seenWindows = zones.Windows;
			selection.Add(TimeConv.Iso(zones.LastWindowClose) + ","
				+ string.Join(" ", ZoneSelect.Pick(ZoneSelect.Candidates(zones.Zones, zones.LastWindowClose, keep), null, top, sessionOf).Select(q => q.Number.ToString(Inv))));
		};
		Fed fed = Feed(path, minutes, border, zones, top > 0 ? afterEvent : null);
		if (fed == null) return 2;
		if (top > 0)
		{
			string selPath = (outPath.EndsWith(".csv", StringComparison.OrdinalIgnoreCase) ? outPath.Substring(0, outPath.Length - 4) : outPath) + "_destacadas.txt";
			using (var sw = new StreamWriter(selPath, false, new UTF8Encoding(false)))
			{
				sw.Write(ZoneSelect.RuleVersion + "," + top.ToString(Inv) + "," + keep.ToString(Inv) + "\n");
				foreach (string line in selection) sw.Write(line + "\n");
			}
		}
		int cerca = 0, alejadas = 0, probadas = 0;
		// La última ventana queda sin cerrar, como en el indicador: sus zonas todavía no existen.
		using (var sw = new StreamWriter(outPath, false, new UTF8Encoding(false)))
		{
			sw.Write(ZoneCsv.Header + "\n");
			foreach (VolumeZone z in zones.Zones)
			{
				sw.Write(ZoneCsv.Format(z, clock, tz, Tick) + "\n");
				if (z.State == ZoneState.Cerca) cerca++; else if (z.State == ZoneState.Alejada) alejadas++; else probadas++;
			}
		}
		Console.WriteLine(string.Format(Inv,
			"FootprintCheck zonas: regla={0} minutos={1} ticks_por_fila={2} minimo={3} diferencia={4} filas={5} zonas={6} cerca={7} alejadas={8} probadas={9} ventanas={10} "
			+ "hora_que_retrocede={11} | borde: ofrecidos_de_nuevo={12} ignorados={13}{14}",
			ZoneTracker.RuleVersion, minutes, rowTicks, minVolume, minDelta, fed.Series.Events, zones.Zones.Count, cerca, alejadas, probadas, zones.Windows, zones.Backwards, fed.Offered,
			fed.Series.Repeated - fed.RepeatedBefore,
			top > 0 ? string.Format(Inv, " | a la vista: regla={0} por_sesion={1} minutos_probada={2} ventanas_registradas={3}", ZoneSelect.RuleVersion, top, keep, selection.Count) : ""));
		return (fed.Series.Volume == fed.VolumeBefore && fed.Series.Repeated - fed.RepeatedBefore == fed.Offered && zones.LiveCount == cerca + alejadas) ? 0 : 1;
	}
}
