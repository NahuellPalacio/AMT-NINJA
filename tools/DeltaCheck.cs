// DeltaCheck - prueba src/DeltaCore.cs (el delta y el delta acumulado que dibuja el indicador MNQDelta) fuera de NinjaTrader.
//   DeltaCheck.exe
//       pruebas internas con eventos SINTÉTICOS: lado, delta de la vela, delta acumulado, apertura / máximo / mínimo / cierre de
//       cada vela, reinicio a las 09:30 y a las 18:00 de Nueva York, modo de un solo tramo, hora que retrocede, índices repetidos,
//       eventos inválidos, cotización sintética, velas sin eventos y registro.
//   DeltaCheck.exe captura <_trades.csv> <minutos> <salida.csv> [--tz "<zona de NinjaTrader>"] [--modo 0|1] [--borde N]
//       pasa CADA fila de una captura tick por tick por la misma clase que usa el indicador (índice = n.º de fila; la vela de
//       cada evento sale de su hora, con velas de <minutos> alineadas al reloj) y escribe una fila por vela con el formato del
//       registro del indicador. --modo 0 = AperturaYGlobex (09:30 y 18:00), 1 = SoloGlobex (18:00). tools/delta.py las contrasta
//       con su propia cuenta, hecha aparte en Python.
// No usa NinjaTrader.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using MnqAmt.Core;
using MnqAmt.BigTrades;
using MnqAmt.Delta;

static class DeltaCheck
{
	static int fails, checks;
	static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
	const double Tick = 0.25;
	const string ArgTz = "Argentina Standard Time";

	static void Check(bool cond, string name)
	{
		checks++;
		if (!cond) { fails++; Console.WriteLine("FALLA: " + name); }
	}

	// Hora de NinjaTrader (Argentina, UTC-3 todo el año). El 24/11/2026 Nueva York está en UTC-5: 09:30 ET = 11:30 en la gráfica.
	static DateTime Nt(int day, int h, int m, int s, int ms) { return new DateTime(2026, 11, day, h, m, s, ms); }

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
		if (args.Length != 0) { Console.Error.WriteLine("uso: DeltaCheck [captura <_trades.csv> <minutos> <salida.csv>] [--tz zona] [--modo 0|1] [--borde N]"); return 2; }
		SelfTest();
		Console.WriteLine("DeltaCheck: pruebas internas " + (checks - fails) + " ok, " + fails + " fallas (C#, src/DeltaCore.cs, " + DeltaSeries.RuleVersion + ")");
		return fails == 0 ? 0 : 1;
	}

	static DeltaSeries New(DeltaReset mode)
	{
		return new DeltaSeries(Tick, new SessionClock(SessionClock.FindNewYork()), TimeZoneInfo.FindSystemTimeZoneById(ArgTz), mode);
	}

	static void SelfTest()
	{
		DateTime t0 = Nt(24, 11, 31, 7, 124);     // 09:31:07.124 ET, sesión regular

		// 1) Lado, delta de la vela y delta acumulado corrido evento por evento.
		DeltaSeries s = New(DeltaReset.AperturaYGlobex);
		Check(s.Add(Buy(0, t0, 26000.25, 5), 0) && s.Add(Buy(1, t0, 26000.25, 7), 0) && s.Add(Sell(2, t0, 26000.25, 4), 0) && s.Add(Sell(3, t0, 26000.00, 9), 0)
			&& s.Add(Ev(4, t0, 26000.50, 2, 26000.25, 26000.75), 0), "eventos válidos: se suman");
		DeltaBar b = s.Get(0);
		Check(b.Buy == 12 && b.Sell == 13 && b.Neutral == 2 && b.Delta == -1 && b.Total == 27 && b.Trades == 5, "compras 12, ventas 13, 2 sin lado, Δ = −1, Σ = 27 (lo que no tiene lado no entra en Δ)");
		Check(b.CvdOpen == 0 && b.CvdHigh == 12 && b.CvdLow == -1 && b.CvdClose == -1 && s.Cvd == -1, "acumulado: abre en 0, máximo 12 (5, 12), mínimo −1, cierra en −1; el sin lado no lo mueve");
		Check(s.Resets == 0 && s.Volume == 27 && s.Events == 5 && s.BarsWithData == 1 && s.FirstBar == 0 && s.LastBar == 0 && s.BidVolume == 13 && s.AskVolume == 12 && s.NeutralVolume == 2, "totales de la serie");

		// 2) El acumulado sigue de una vela a la siguiente dentro del mismo tramo, y una vela sin eventos conserva el de la anterior.
		Check(s.Add(Buy(5, t0.AddMinutes(1), 26000.25, 20), 1), "segunda vela");
		DeltaBar b1 = s.Get(1);
		Check(b1.CvdOpen == -1 && b1.CvdClose == 19 && b1.CvdHigh == 19 && b1.CvdLow == -1 && b1.Delta == 20 && s.Cvd == 19, "segunda vela: abre en −1 (cierre de la anterior) y cierra en 19");
		long c;
		Check(s.TryCvdAt(1, out c) && c == 19 && s.TryCvdAt(0, out c) && c == -1 && s.TryCvdAt(3, out c) && c == 19 && s.Get(2) == null, "vela sin eventos: se queda con el cierre de la última vela con datos");
		Check(!New(DeltaReset.AperturaYGlobex).TryCvdAt(5, out c), "sin ninguna vela con datos: no hay valor");
		long k;
		Check(s.TryStateAt(3, out c, out k) && c == 19 && k == s.Get(1).SegmentKey && DeltaSeries.SegmentName(k, DeltaReset.AperturaYGlobex) == "RTH" && !New(DeltaReset.AperturaYGlobex).TryStateAt(0, out c, out k),
			"vela sin eventos: conserva también el tramo de la última vela con datos");

		// 3) Reinicio a las 09:30 de Nueva York (modo AperturaYGlobex). Un evento justo a las 09:30:00 ya es de la sesión regular.
		DeltaSeries r = New(DeltaReset.AperturaYGlobex);
		r.Add(Buy(0, Nt(24, 11, 29, 59, 900), 26000.25, 10), 0);
		r.Add(Buy(1, Nt(24, 11, 30, 0, 0), 26000.25, 3), 1);
		r.Add(Sell(2, Nt(24, 11, 30, 0, 100), 26000.25, 1), 1);
		DeltaBar rb0 = r.Get(0), rb1 = r.Get(1);
		DateTime day24 = new DateTime(2026, 11, 24), day25 = new DateTime(2026, 11, 25);
		Check(rb0.CvdClose == 10 && rb1.CvdOpen == 0 && rb1.CvdClose == 2 && rb1.CvdHigh == 3 && rb1.CvdLow == 0 && r.Resets == 1, "a las 09:30:00 ET el acumulado vuelve a cero (09:29:59,900 todavía es del tramo anterior)");
		Check(DeltaSeries.SegmentName(rb0.SegmentKey, DeltaReset.AperturaYGlobex) == "GLOBEX" && DeltaSeries.SegmentName(rb1.SegmentKey, DeltaReset.AperturaYGlobex) == "RTH"
			&& DeltaSeries.TradeDateOfKey(rb0.SegmentKey) == day24 && DeltaSeries.TradeDateOfKey(rb1.SegmentKey) == day24, "tramos GLOBEX y RTH de la misma fecha operativa");

		// 4) La hora siguiente al cierre de la regular (16:00-17:00 ET) sigue en el tramo RTH; a las 18:00 ET empieza la sesión del día siguiente y vuelve a cero.
		DeltaSeries q = New(DeltaReset.AperturaYGlobex);
		q.Add(Buy(0, Nt(24, 17, 59, 0, 0), 26000.25, 4), 0);          // 15:59 ET
		q.Add(Buy(1, Nt(24, 18, 30, 0, 0), 26000.25, 6), 1);          // 16:30 ET
		Check(q.Resets == 0 && q.Get(1).CvdOpen == 4 && q.Get(1).CvdClose == 10, "16:30 ET: sigue en el tramo de la regular, no vuelve a cero");
		q.Add(Sell(2, Nt(24, 20, 0, 0, 0), 26000.25, 2), 2);          // 18:00:00 ET
		Check(q.Resets == 1 && q.Get(2).CvdOpen == 0 && q.Get(2).CvdClose == -2 && DeltaSeries.TradeDateOfKey(q.Get(2).SegmentKey) == day25
			&& DeltaSeries.SegmentName(q.Get(2).SegmentKey, DeltaReset.AperturaYGlobex) == "GLOBEX", "18:00 ET: sesión del 25/11, tramo GLOBEX, el acumulado vuelve a cero");

		// 5) Modo SoloGlobex: no vuelve a cero a las 09:30, sí a las 18:00.
		DeltaSeries g = New(DeltaReset.SoloGlobex);
		g.Add(Buy(0, Nt(24, 11, 29, 59, 900), 26000.25, 10), 0);
		g.Add(Buy(1, Nt(24, 11, 30, 0, 0), 26000.25, 3), 1);
		Check(g.Resets == 0 && g.Get(1).CvdOpen == 10 && g.Get(1).CvdClose == 13, "SoloGlobex: a las 09:30 sigue de largo");
		g.Add(Sell(2, Nt(24, 20, 0, 0, 0), 26000.25, 2), 2);
		Check(g.Resets == 1 && g.Get(2).CvdOpen == 0 && g.Get(2).CvdClose == -2 && DeltaSeries.SegmentName(g.Get(2).SegmentKey, DeltaReset.SoloGlobex) == "SESION", "SoloGlobex: a las 18:00 vuelve a cero");

		// 6) Verano de Nueva York: el 14/07/2026 (UTC-4) la apertura regular es 10:30 en la gráfica (Argentina UTC-3).
		DeltaSeries v = New(DeltaReset.AperturaYGlobex);
		v.Add(Buy(0, new DateTime(2026, 7, 14, 10, 29, 59, 900), 26000.25, 5), 0);
		v.Add(Buy(1, new DateTime(2026, 7, 14, 10, 30, 0, 0), 26000.25, 2), 1);
		Check(v.Resets == 1 && v.Get(1).CvdOpen == 0 && v.Get(1).CvdClose == 2, "con horario de verano de Nueva York, el límite de las 09:30 ET sale a las 10:30 de la gráfica");

		// 7) Hora que retrocede a un tramo anterior: el evento se suma en el tramo en curso, sin volver a cero.
		DeltaSeries bk = New(DeltaReset.AperturaYGlobex);
		bk.Add(Buy(0, Nt(24, 11, 31, 0, 0), 26000.25, 5), 0);
		bk.Add(Buy(1, Nt(24, 11, 29, 0, 0), 26000.25, 3), 0);      // 09:29 ET, tramo GLOBEX, llega después
		Check(bk.Resets == 0 && bk.Cvd == 8 && bk.Get(0).CvdClose == 8, "un evento con hora anterior al límite que llega después no reinicia ni se pierde");

		// 8) El primer tramo cargado empieza en cero donde empiezan los datos (sin reinicio).
		Check(s.Resets == 0 && s.Get(0).CvdOpen == 0, "primer tramo cargado: empieza en cero, sin contar un reinicio");

		// 9) Índices repetidos o anteriores (recarga, paso de histórico a vivo): no se suman dos veces.
		Check(!s.Add(Buy(5, t0, 26000.25, 100), 0) && !s.Add(Buy(1, t0, 26000.25, 100), 0) && s.Repeated == 2 && s.Cvd == 19, "índice repetido o anterior: ignorado");
		// 10) Inválidos: volumen cero, precio fuera de la grilla, vela negativa.
		Check(!s.Add(Buy(6, t0, 26000.25, 0), 0) && !s.Add(Ev(7, t0, 26000.10, 5, 26000.00, 26000.25), 0) && !s.Add(Buy(8, t0, 26000.25, 5), -1) && s.InvalidEvents == 3 && s.Cvd == 19,
			"volumen cero, precio fuera de la grilla o sin vela: ignorados y contados");
		// 11) Saltos de índice: contados; el evento se suma igual.
		Check(s.Add(Buy(20, t0.AddMinutes(1), 26000.25, 1), 1) && s.IndexGaps == 11 && s.Cvd == 20, "salto en la serie: contado");

		// 12) Cotización sintética (bid = last y ask = bid + 1 tick en casi todos): el volumen se conserva, sin lado.
		DeltaSeries syn = New(DeltaReset.AperturaYGlobex);
		for (int i = 0; i < 520; i++) syn.Add(Ev(i, t0, 26000.00, 1, 26000.00, 26000.25), 0);
		DeltaBar sb = syn.Get(0);
		Check(sb.Total == 520 && sb.Sell == 499 && sb.Neutral == 21 && syn.SyntheticEvents == 21 && syn.Cvd == -499, "cotización sintética: desde el evento 500 el volumen queda sin lado y el acumulado no se mueve");

		// 13) Sin bid/ask, bloqueada o cruzada: sin lado; por encima del ask es compra y por debajo del bid, venta.
		DeltaSeries nq = New(DeltaReset.AperturaYGlobex);
		nq.Add(Ev(0, t0, 26000.25, 3, double.NaN, double.NaN), 0);
		nq.Add(Ev(1, t0, 26000.25, 4, 26000.25, 26000.25), 0);
		nq.Add(Ev(2, t0, 26000.25, 5, 26000.50, 26000.25), 0);
		nq.Add(Ev(3, t0, 26000.75, 6, 26000.00, 26000.25), 0);
		nq.Add(Ev(4, t0, 25999.50, 7, 26000.00, 26000.25), 0);
		DeltaBar nb = nq.Get(0);
		Check(nb.Neutral == 12 && nb.Buy == 6 && nb.Sell == 7 && nb.Delta == -1 && nq.Cvd == -1, "sin cotización, bloqueada o cruzada: sin lado; arriba del ask compra, abajo del bid venta");

		// 14) Fila del registro, a mano. Vela 09:31-09:32 ET (cierra 11:32 en la gráfica) de la prueba 1, con volumen de la vela 27.
		string row = DeltaCsv.Format(Nt(24, 11, 32, 0, 0), s.Get(0), DeltaReset.AperturaYGlobex, new SessionClock(SessionClock.FindNewYork()), TimeZoneInfo.FindSystemTimeZoneById(ArgTz), 27);
		Check(row == "2026-11-24T11:32:00.0000000,2026-11-24T14:32:00.0000000Z,2026-11-24,APERTURA,RTH,13,12,2,-1,0,12,-1,-1,5,HIST,27", "fila del registro: " + row);
		Check(DeltaCsv.Header.Split(',').Length == row.Split(',').Length, "el encabezado tiene tantas columnas como la fila");
		string rowRt = DeltaCsv.Format(Nt(24, 20, 1, 0, 0), q.Get(2), DeltaReset.AperturaYGlobex, new SessionClock(SessionClock.FindNewYork()), TimeZoneInfo.FindSystemTimeZoneById(ArgTz), -1);
		Check(rowRt.EndsWith(",HIST,") && rowRt.Contains(",ETH,GLOBEX,") && rowRt.StartsWith("2026-11-24T20:01:00.0000000,2026-11-24T23:01:00.0000000Z,2026-11-25,"),
			"fila de la noche: fecha operativa del día siguiente, tramo ETH, GLOBEX, sin volumen de la vela: " + rowRt);

		// 14b) Plot de la línea: el tramo cambia -> el otro plot; la misma vela llamada varias veces (cada evento en vivo) da siempre lo mismo.
		var sp = new SegmentSplitter();
		Check(sp.Plot(0, 10) == 0 && sp.Plot(1, 10) == 0 && sp.Plot(2, 10) == 0, "plot: el primer tramo va en el plot 0");
		Check(sp.Plot(3, 11) == 1 && sp.Plot(3, 11) == 1 && sp.Plot(3, 11) == 1 && sp.Plot(4, 11) == 1, "plot: el tramo siguiente va en el plot 1, también si se repite la misma vela");
		Check(sp.Plot(5, 12) == 0 && sp.Plot(6, 12) == 0 && sp.Plot(7, 13) == 1 && sp.Plot(7, 13) == 1, "plot: los tramos alternan 0, 1, 0, 1");
		var sp2 = new SegmentSplitter();
		Check(sp2.Plot(0, 5) == 0 && sp2.Plot(0, 5) == 0 && sp2.Plot(1, 6) == 1, "plot: la primera vela llamada dos veces no cuenta como cambio de tramo");

		// 15) Marca de tiempo real: una vela con un evento en vivo se registra como RT.
		DeltaSeries lv = New(DeltaReset.AperturaYGlobex);
		lv.Add(Buy(0, t0, 26000.25, 1, "RT_LIVE"), 0);
		Check(lv.Get(0).HasRealtime && lv.RtEvents == 1 && lv.HistEvents == 0 && lv.FirstRtTime == t0, "evento en vivo: vela marcada RT");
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

	static int Capture(string[] args)
	{
		if (args.Length < 4) { Console.Error.WriteLine("uso: DeltaCheck captura <_trades.csv> <minutos> <salida.csv> [--tz zona] [--modo 0|1] [--borde N]"); return 2; }
		string path = args[1], outPath = args[3], tzId = ArgTz;
		int minutes = int.Parse(args[2], Inv), border = 0, modeNumber = 0;
		for (int i = 4; i + 1 < args.Length; i += 2)
		{
			if (args[i] == "--tz") tzId = args[i + 1];
			else if (args[i] == "--borde") border = int.Parse(args[i + 1], Inv);
			else if (args[i] == "--modo") modeNumber = int.Parse(args[i + 1], Inv);
			else { Console.Error.WriteLine("argumento desconocido: " + args[i]); return 2; }
		}
		DeltaReset mode = modeNumber == 1 ? DeltaReset.SoloGlobex : DeltaReset.AperturaYGlobex;
		var clock = new SessionClock(SessionClock.FindNewYork());
		TimeZoneInfo tz = TimeZoneInfo.FindSystemTimeZoneById(tzId);
		var series = new DeltaSeries(Tick, clock, tz, mode);
		var closes = new List<DateTime>();
		var tail = new Queue<KeyValuePair<BigTick, int>>();
		long idx = -1, badRows = 0, backwards = 0;
		using (var fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite, 1 << 20))
		using (var sr = new StreamReader(fs, Encoding.UTF8, false, 1 << 20))
		{
			string line = sr.ReadLine();
			if (line == null || line.TrimStart('﻿') != TradeCsv.Header) { Console.Error.WriteLine("encabezado inesperado en " + path); return 2; }
			while ((line = sr.ReadLine()) != null)
			{
				string[] c = line.Split(',');
				if (c.Length < 26) { badRows++; continue; }
				idx++;
				var t = new BigTick { SeriesIndex = idx, Source = c[1], NtTime = ParseIso(c[2]), Price = Num(c[7]), Volume = long.Parse(c[8], Inv), Bid = Num(c[15]), Ask = Num(c[16]) };
				// La vela de cada evento: la que cierra después de su hora. Si la hora retrocede a una vela ya cerrada, se suma en la última (como en la gráfica).
				long period = minutes * TimeSpan.TicksPerMinute;
				DateTime close = new DateTime((t.NtTime.Ticks / period + 1) * period);
				if (closes.Count == 0 || close > closes[closes.Count - 1]) closes.Add(close);
				else if (close < closes[closes.Count - 1]) backwards++;
				int bar = closes.Count - 1;
				if (border > 0)
				{
					tail.Enqueue(new KeyValuePair<BigTick, int>(t, bar));
					if (tail.Count > border) tail.Dequeue();
				}
				series.Add(t, bar);
			}
		}
		long volumeBefore = series.Volume, repeatedBefore = series.Repeated;
		int offered = tail.Count;
		foreach (KeyValuePair<BigTick, int> kv in tail) series.Add(kv.Key, kv.Value);
		int written = 0;
		using (var sw = new StreamWriter(outPath, false, new UTF8Encoding(false)))
		{
			sw.Write(DeltaCsv.Header + "\n");
			for (int k = 0; k < closes.Count; k++)
			{
				DeltaBar b = series.Get(k);
				if (b == null) continue;
				sw.Write(DeltaCsv.Format(closes[k], b, mode, clock, tz, -1) + "\n");
				written++;
			}
		}
		Console.WriteLine(string.Format(Inv,
			"DeltaCheck captura: regla={0} modo={1} minutos={2} filas={3} velas={4} contratos={5} ventas={6} compras={7} sin_lado={8} invalidos={9} filas_malas={10} sinteticos={11} "
			+ "reinicios={12} cvd_final={13} hora_que_retrocede={14} | borde: ofrecidos_de_nuevo={15} ignorados={16} contratos_despues={17}",
			DeltaSeries.RuleVersion, mode, minutes, series.Events, written, volumeBefore, series.BidVolume, series.AskVolume, series.NeutralVolume, series.InvalidEvents, badRows,
			series.SyntheticEvents, series.Resets, series.Cvd, backwards, offered, series.Repeated - repeatedBefore, series.Volume));
		return (series.Volume == volumeBefore && series.Repeated - repeatedBefore == offered && written == series.BarsWithData) ? 0 : 1;
	}
}
