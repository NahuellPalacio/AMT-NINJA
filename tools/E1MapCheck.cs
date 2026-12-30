// E1MapCheck - contrasta lo que dibuja MNQMapa para E1-v2 (src/MapaCore.cs: E1v2 y E1Tracker) con el laboratorio (tools/e1.py).
// No usa NinjaTrader.
//   E1MapCheck.exe                                          pruebas internas (precios y seguimiento con casos calculados a mano)
//   E1MapCheck.exe niveles <eventos.csv> [<eventos.csv>...]  objetivo y stop A de C# = los del CSV en cada ruptura (stop A)
//   E1MapCheck.exe ticks <trades.csv> <eventos.csv> <fecha,fecha,...>
//        sigue las operaciones reales de una captura (Tick Replay o vivo) como lo hace la gráfica y compara lado, hora de ruptura,
//        resultado y hora de resolución con el laboratorio (barras de 1 segundo).

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using MnqAmt.Mapa;

static class E1MapCheck
{
	static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
	static int fails, checks;

	static void Check(bool c, string name) { checks++; if (!c) { fails++; Console.WriteLine("FALLA: " + name); } }
	static long Tk(string s) { return (long)Math.Round(double.Parse(s, Inv) / 0.25); }
	static string Px(long t) { return (t * 0.25).ToString("0.##", Inv); }

	static Dictionary<string, int> Header(string line)
	{
		var h = new Dictionary<string, int>();
		string[] f = line.TrimStart('﻿').Split(',');
		for (int i = 0; i < f.Length; i++) h[f[i]] = i;
		return h;
	}

	static void Internal()
	{
		// IB 1000-1100 (R = 100 ticks): objetivo arriba 1150, abajo 950; stop A 1040 / 1060. R impar (101): techo(50,5) = 51, techo(60,6) = 61.
		Check(E1v2.Target(1100, 1000, 1) == 1150 && E1v2.Target(1100, 1000, -1) == 950 && E1v2.StopA(1100, 1000, 1) == 1040 && E1v2.StopA(1100, 1000, -1) == 1060, "precios con R par");
		Check(E1v2.Target(1101, 1000, 1) == 1152 && E1v2.StopA(1101, 1000, 1) == 1040 && E1v2.Target(1101, 1000, -1) == 949 && E1v2.StopA(1101, 1000, -1) == 1061, "precios con R impar");
		DateTime d = new DateTime(2026, 11, 24);
		var e = new E1Tracker(1100, 1000);
		e.Add(d.AddHours(10).AddMinutes(29).AddSeconds(59), 1105);              // antes de las 10:30: no cuenta
		Check(e.Side == 0, "una operación fuera del IB a las 10:29:59 no es ruptura");
		e.Add(d.AddHours(10).AddMinutes(31).AddSeconds(7), 1101);
		Check(e.Side == 1 && e.BreakNy == d.AddHours(10).AddMinutes(31).AddSeconds(7) && e.Target == 1150 && e.Stop == 1040 && e.Result == "EN_CURSO", "ruptura arriba 10:31:07");
		e.Add(d.AddHours(11), 999);                                               // el otro lado: no es una ruptura nueva
		Check(e.Result == "STOP_PRIMERO" && e.EndNy == d.AddHours(11), "vuelve hasta 999: toca el stop A (1040) primero");
		var t = new E1Tracker(1100, 1000);
		t.Add(d.AddHours(12), 1101); t.Add(d.AddHours(12).AddSeconds(1), 1149); t.Add(d.AddHours(12).AddSeconds(2), 1041); t.Add(d.AddHours(13), 1150);
		Check(t.Result == "OBJETIVO_PRIMERO" && t.BestFavor == 50 && t.WorstAgainst == 59, "1149 y 1041 no tocan; 1150 objetivo; excursiones 50 y 59 ticks");
		var n = new E1Tracker(1100, 1000);
		n.Add(d.AddHours(14), 999); n.Add(d.AddHours(15).AddMinutes(55), 940);
		Check(n.Side == -1 && n.Result == "NINGUNO" && n.Closed && n.Target == 950 && n.Stop == 1060, "ruptura abajo; una operación a las 15:55 ya no cuenta: NINGUNO");
		var z = new E1Tracker(1100, 1000);
		z.Add(d.AddHours(11), 1050); z.Finish();
		Check(z.Side == 0 && z.Result == "SIN_RUPTURA" && z.Closed, "sin ruptura en el día");
		Check(new E1Tracker(1100, 1000).Triggers(1101) && !new E1Tracker(1100, 1000).Triggers(1100), "solo una operación 1 tick afuera dispara la ruptura");
		var c = e.Copy();
		Check(c.Result == e.Result && c.BreakNy == e.BreakNy && c.Stop == e.Stop && !ReferenceEquals(c, e), "copia para la foto de la gráfica");
		string s = MapText.E1Status(true, 1100, 1000, new E1Tracker(1100, 1000), Px);
		Check(s == "E1-v2: sin ruptura todavía | si rompe arriba: objetivo 287.5, stop A teórico 260 | si rompe abajo: objetivo 237.5, stop A teórico 265", "texto antes de la ruptura: " + s);
		Check(MapText.E1Status(true, 1100, 1000, t, Px) == "E1-v2: rompió ARRIBA 12:00:00 → objetivo 287.5 · stop A teórico 260 | OBJETIVO primero 13:00:00", "texto con el objetivo primero");
		Check(MapText.E1Status(true, 1100, 1000, e, Px).EndsWith("| STOP A teórico primero 11:00:00"), "texto con el stop A teórico primero");
		// Lectura principal del renglón Estudios (filas "conteo" de e1v2_resumen.csv), sin porcentaje ni referencia de 55 %.
		var rates = StudyCsv.Parse(new[] { "version,estudio,division,valor,sigue,resueltos,ic_bajo,ic_alto", "E1-v2,E1-v2,TODOS,TODOS,44,66,0.547,0.768",
			"E1-v2,E1-v2,estado,NO_VALIDADO,44,66,0.547,0.768", "E1-v2,E1-v2,referencia_sin_ventaja,0.545,0,0,,", "E1-v2,E1-v2,conteo,RUPTURAS,100,100,,",
			"E1-v2,E1-v2,conteo,OBJETIVO_PRIMERO,44,100,,", "E1-v2,E1-v2,conteo,STOP_PRIMERO,22,100,,", "E1-v2,E1-v2,conteo,NINGUNO,34,100,,", "E1-v2,E1-v2,conteo,AMBIGUO,0,100,," });
		string counts = MapText.E1Counts(rates);
		Check(counts == "E1-v2 · Corte 15:55 ET · 100 rupturas · Objetivo primero 44 · Stop A primero 22 · Sin resolver 34 · NO VALIDADO", "renglón Estudios: " + counts);
		Check(MapText.E1Counts(null) == "E1-v2 sin conteos (correr mnq.ps1 e1)", "sin resumen: lo dice");
		// Renglones cortos del panel Compacto (los precios están en las etiquetas de las líneas).
		Check(MapText.E1Brief(false, 1100, 1000, null) == "E1: IB en curso (hasta 10:30)" && MapText.E1Brief(true, 1100, 1000, new E1Tracker(1100, 1000)) == "E1: sin ruptura todavía"
			&& MapText.E1Brief(true, 1100, 1000, z) == "E1: sin ruptura", "E1 corto antes de la ruptura");
		Check(MapText.E1Brief(true, 1100, 1000, t) == "E1 ARRIBA 12:00:00 → OBJETIVO 13:00:00" && MapText.E1Brief(true, 1100, 1000, e) == "E1 ARRIBA 10:31:07 → stop A teórico 11:00:00",
			"E1 corto con el objetivo o el stop primero: " + MapText.E1Brief(true, 1100, 1000, e));
		var o = new E1Tracker(1100, 1000);
		o.Add(d.AddHours(12), 1101); o.Add(d.AddHours(12).AddSeconds(1), 1130); o.Add(d.AddHours(12).AddSeconds(2), 1080);
		Check(MapText.E1Brief(true, 1100, 1000, o) == "E1 ARRIBA 12:00:00 → en curso (a favor 0,30 · en contra 0,20 IB)" && MapText.E1Brief(true, 1100, 1000, n) == "E1 ABAJO 14:00:00 → ninguno (a favor 0,01 · en contra 0,00 IB)",
			"E1 corto en curso y sin resolver: " + MapText.E1Brief(true, 1100, 1000, o) + " / " + MapText.E1Brief(true, 1100, 1000, n));
		Check(MapText.E2Brief(1100, 1000, 1101, 1150, 1050) == "E2 máx abrió arriba · mín intacto" && MapText.E2Brief(1100, 1000, 1050, 1101, 999) == "E2 máx ROTO · mín ROTO"
			&& MapText.E2Brief(1100, 1000, 999, 1100, 990) == "E2 máx intacto · mín abrió abajo", "E2 corto");
	}

	static int Levels(string[] paths)
	{
		int rows = 0, bad = 0;
		string up = null, dn = null;
		foreach (string p in paths)
		{
			string[] lines = File.ReadAllLines(p);
			Dictionary<string, int> h = Header(lines[0]);
			for (int i = 1; i < lines.Length; i++)
			{
				string[] f = lines[i].Split(',');
				if (f[h["stop"]] != "A") continue;
				rows++;
				long ibh = Tk(f[h["ibh"]]), ibl = Tk(f[h["ibl"]]);
				int d = f[h["lado"]] == "ARRIBA" ? 1 : -1;
				long tg = E1v2.Target(ibh, ibl, d), st = E1v2.StopA(ibh, ibl, d);
				bool ok = tg == Tk(f[h["objetivo"]]) && st == Tk(f[h["stop_precio"]]);
				if (!ok) { bad++; Console.WriteLine("  DIFERENCIA " + f[h["fecha"]] + ": C# " + Px(tg) + "/" + Px(st) + " CSV " + f[h["objetivo"]] + "/" + f[h["stop_precio"]]); }
				string line = f[h["contrato"]] + " " + f[h["fecha"]] + " " + f[h["lado"]] + " ruptura " + f[h["ruptura_ny"]].Substring(11) + " | IB " + f[h["ibl"]] + "-" + f[h["ibh"]]
					+ " (R " + (ibh - ibl) + " ticks) | objetivo C# " + Px(tg) + " = CSV " + f[h["objetivo"]] + " | stop A C# " + Px(st) + " = CSV " + f[h["stop_precio"]];
				if (d > 0 && up == null) up = line;
				if (d < 0 && dn == null) dn = line;
			}
		}
		Console.WriteLine("Ejemplo alcista: " + up);
		Console.WriteLine("Ejemplo bajista: " + dn);
		Console.WriteLine("Precios E1-v2 de la gráfica (C#) vs CSV del laboratorio: " + rows + " rupturas con stop A | " + (bad == 0 ? "COINCIDEN todas" : bad + " DIFERENCIAS"));
		return bad == 0 && rows > 0 ? 0 : 1;
	}

	static int Ticks(string trades, string events, string datesArg)
	{
		var dates = new HashSet<string>(datesArg.Split(','));
		var ibh = new Dictionary<string, long>();
		var ibl = new Dictionary<string, long>();
		var trk = new Dictionary<string, E1Tracker>();
		long n = 0;
		using (var sr = new StreamReader(trades))
		{
			Dictionary<string, int> h = Header(sr.ReadLine());
			int iD = h["trade_date"], iS = h["segment"], iNy = h["ny_time"], iP = h["price"], iV = h["volume"], count = h.Count;
			string line;
			while ((line = sr.ReadLine()) != null)
			{
				string[] f = line.Split(',');
				if (f.Length != count || !dates.Contains(f[iD]) || f[iS] != "RTH") continue;
				long vol;
				if (!long.TryParse(f[iV], NumberStyles.Integer, Inv, out vol) || vol <= 0) continue;
				long px = Tk(f[iP]);
				if (px <= 0) continue;
				DateTime ny = DateTime.ParseExact(f[iNy].Substring(0, 19), "yyyy-MM-ddTHH:mm:ss", Inv);
				string d = f[iD];
				n++;
				if (ny.TimeOfDay < E1v2.BreakFrom)
				{
					long hi, lo;
					if (!ibh.TryGetValue(d, out hi) || px > hi) ibh[d] = px;
					if (!ibl.TryGetValue(d, out lo) || px < lo) ibl[d] = px;
					continue;
				}
				E1Tracker e;
				if (!trk.TryGetValue(d, out e)) trk[d] = e = new E1Tracker(ibh[d], ibl[d]);
				e.Add(ny, px);
			}
		}
		var lab = new Dictionary<string, string[]>();
		string[] ev = File.ReadAllLines(events);
		Dictionary<string, int> eh = Header(ev[0]);
		for (int i = 1; i < ev.Length; i++) { string[] f = ev[i].Split(','); if (f[eh["stop"]] == "A") lab[f[eh["fecha"]]] = f; }
		int bad = 0;
		foreach (string d in new SortedSet<string>(dates))
		{
			E1Tracker e;
			if (!trk.TryGetValue(d, out e)) { Console.WriteLine("  " + d + ": sin operaciones en la captura"); bad++; continue; }
			e.Finish();
			string[] f;
			string got = (e.Side > 0 ? "ARRIBA" : e.Side < 0 ? "ABAJO" : "-") + " " + (e.Side != 0 ? e.BreakNy.ToString("HH:mm:ss", Inv) : "") + " " + e.Result + " "
				+ (e.EndNy != DateTime.MinValue ? e.EndNy.ToString("HH:mm:ss", Inv) : "") + " | IB " + Px(e.Ibl) + "-" + Px(e.Ibh);
			string want = lab.TryGetValue(d, out f) ? f[eh["lado"]] + " " + f[eh["ruptura_ny"]].Substring(11) + " " + f[eh["resultado"]] + " "
				+ (f[eh["fin_ny"]].Length > 0 ? f[eh["fin_ny"]].Substring(11) : "") + " | IB " + f[eh["ibl"]] + "-" + f[eh["ibh"]] : "(sin ruptura en el laboratorio)";
			bool same = lab.ContainsKey(d) ? got.Replace(" | IB ", "|").Trim() == want.Replace(" | IB ", "|").Trim() : e.Side == 0;
			if (!same) bad++;
			Console.WriteLine("  " + d + ": gráfica (operaciones) " + got + "  |  laboratorio (segundos) " + want + (same ? "  -> igual" : "  -> DIFERENTE"));
		}
		Console.WriteLine("Seguimiento E1-v2 de la gráfica con operaciones reales (" + n.ToString("#,##0", Inv) + " operaciones RTH) vs laboratorio: " + (bad == 0 ? "COINCIDE" : bad + " fechas DIFERENTES"));
		return bad == 0 ? 0 : 1;
	}

	/// <summary>El renglón Estudios que arma MNQMapa con el e1v2_resumen.csv real (mismo lector StudyCsv que la gráfica).</summary>
	static int Summary(string path)
	{
		string line = MapText.E1Counts(StudyCsv.Parse(File.ReadAllLines(path)));
		Console.WriteLine("Renglón Estudios de MNQMapa con " + Path.GetFileName(path) + ": " + line);
		return line.StartsWith("E1-v2 · Corte 15:55 ET · ", StringComparison.Ordinal) ? 0 : 1;
	}

	static int Main(string[] args)
	{
		Internal();
		Console.WriteLine("E1MapCheck: pruebas internas " + (checks - fails) + " ok, " + fails + " fallas (C#, src/MapaCore.cs E1v2 / E1Tracker)");
		if (fails > 0) return 1;
		if (args.Length == 2 && args[0] == "resumen") return Summary(args[1]);
		if (args.Length >= 2 && args[0] == "niveles") { var p = new string[args.Length - 1]; Array.Copy(args, 1, p, 0, p.Length); return Levels(p); }
		if (args.Length == 4 && args[0] == "ticks") return Ticks(args[1], args[2], args[3]);
		return 0;
	}
}
