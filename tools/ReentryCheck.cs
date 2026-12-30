// ReentryCheck - el reingreso desde abajo que muestra MNQMapa (src/MapaCore.cs: ReentryTracker y AmtContext) contra tools/contexto.py.
// No usa NinjaTrader. Es una simulación de laboratorio con el mismo núcleo C# de la gráfica: NO es una observación en NinjaTrader.
//   ReentryCheck.exe                                  pruebas internas (operación por operación, casos calculados a mano)
//   ReentryCheck.exe cruce <carpeta>                  reing_casos.csv + reing_segundos.csv -> reing_obtenido.csv (barras de 1 segundo)
//   ReentryCheck.exe linea <carpeta> <fecha> <hechos> el renglón Contexto del panel minuto a minuto de noche y segundo a segundo desde
//        las 09:30: primer instante de cada hecho y el texto del instante anterior. hechos = "HH:mm:ss=texto;..." (hora esperada).
//   ReentryCheck.exe ticks <trades.csv> <carpeta>     las fechas de reing_casos.csv que estén en la captura, operación por operación

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using MnqAmt.Mapa;

static class ReentryCheck
{
	static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
	static int fails, checks;

	static void Check(bool c, string name) { checks++; if (!c) { fails++; Console.WriteLine("FALLA: " + name); } }
	static long L(string s) { return long.Parse(s, Inv); }
	static DateTime D(string s) { return DateTime.ParseExact(s, "yyyy-MM-dd", Inv); }
	static DateTime Ny(string s) { return DateTime.ParseExact(s.Substring(0, 19), "yyyy-MM-dd HH:mm:ss", Inv); }
	static string F(DateTime t, string fmt) { return t == DateTime.MinValue ? "" : t.ToString(fmt, Inv); }

	static Dictionary<string, int> Header(string line)
	{
		var h = new Dictionary<string, int>();
		string[] f = line.TrimStart('﻿').Split(',');
		for (int i = 0; i < f.Length; i++) h[f[i]] = i;
		return h;
	}

	static CtxLevels Lv(string[] f, int i)
	{
		return new CtxLevels { Ok = f[i] == "1", Date = D(f[i + 1]), Poc = L(f[i + 2]), Vah = L(f[i + 3]), Val = L(f[i + 4]), High = L(f[i + 5]), Low = L(f[i + 6]) };
	}

	// ---------------------------------------------------------------- pruebas internas
	static void Internal()
	{
		DateTime d = new DateTime(2026, 7, 22);
		Func<int, int, int, DateTime> T = (h, m, s) => d.AddHours(h).AddMinutes(m).AddSeconds(s);
		// POC 1000, VAH 1040, VAL 960; abrió en 950 (debajo del VAL)
		var r = new ReentryTracker(d, 1000, 1040, 960);
		Check(r.Add(T(9, 30, 0), 950, 950, 950) == false && r.Text() == "RTH: VAL sin tocar", "09:30 apertura debajo del VAL: VAL sin tocar");
		Check(!r.Triggers(959) && r.Triggers(960), "solo una operación en el VAL o arriba marca el toque");
		Check(r.Add(T(9, 37, 41), 960, 960, 960) && r.ValTouchNy == T(9, 37, 41) && r.Text() == "RTH: VAL tocado 09:37:41 · reingreso sin confirmar", "09:37:41 toca el VAL");
		r.Add(T(9, 39, 0), 955, 955, 955);                                       // la barra 09:35-09:40 cierra debajo del VAL
		r.Add(T(9, 44, 59), 970, 970, 970);
		Check(r.Result == "ESPERANDO", "09:44:59 adentro del valor: la barra 09:40-09:45 todavía no cerró, no confirma");
		Check(r.Add(T(9, 45, 0), 965, 965, 965) && r.Result == "EN_CARRERA" && r.ConfirmNy == T(9, 45, 0) && r.ConfirmClose == 970
			&& r.Text() == "RTH: VAL tocado 09:37:41 · reingreso confirmado 09:45 · POC o debajo del VAL: en curso hasta 10:30", "09:45:00 primera operación de la barra siguiente: confirma con el cierre 970");
		Check(r.Triggers(959) && r.Triggers(1000) && !r.Triggers(980), "en la carrera: POC o VAL - 1 fijan hora");
		Check(!r.Add(T(9, 48, 39), 960, 960, 960) && r.Result == "EN_CARRERA", "09:48:39 en el VAL (no debajo): sigue");
		Check(r.Add(T(9, 48, 40), 959, 959, 959) && r.Result == "VAL_PRIMERO" && r.EndNy == T(9, 48, 40)
			&& r.Text() == "RTH: VAL tocado 09:37:41 · reingreso confirmado 09:45 · debajo del VAL 09:48:40 antes del POC", "09:48:40 debajo del VAL antes del POC");
		r.Add(T(10, 0, 0), 1000, 1000, 1000);
		Check(r.Result == "VAL_PRIMERO" && r.PocTouchNy == T(10, 0, 0), "el POC después no cambia el resultado (queda anotado)");
		r.Add(T(10, 30, 0), 990, 990, 990);
		Check(r.Finished && !r.Triggers(2000), "10:30:00 termina");
		var c = r.Copy();
		Check(c.Text() == r.Text() && c.Finished && !ReferenceEquals(c, r), "copia para la foto de la gráfica");

		// La barra 10:25-10:30 no confirma; la 10:20-10:25 sí.
		var a = new ReentryTracker(d, 1000, 1040, 960);
		a.Add(T(9, 30, 0), 950, 950, 950); a.Add(T(10, 24, 59), 950, 950, 950); a.Add(T(10, 25, 0), 970, 970, 970);
		Check(a.Result == "SIN_REINGRESO" && a.Text() == "RTH: VAL tocado 10:25:00 · sin reingreso confirmado hasta 10:25", "desde las 10:25 ya no hay confirmación");
		a.Add(T(10, 29, 59), 970, 970, 970); a.Add(T(10, 30, 0), 970, 970, 970);
		Check(a.Result == "SIN_REINGRESO" && a.Finished, "un cierre adentro recién a las 10:30 no cuenta");
		var b = new ReentryTracker(d, 1000, 1040, 960);
		b.Add(T(9, 30, 0), 950, 950, 950); b.Add(T(10, 24, 59), 970, 970, 970); b.Add(T(10, 25, 0), 975, 975, 975);
		Check(b.Result == "EN_CARRERA" && b.ConfirmNy == T(10, 25, 0), "el cierre de 10:20-10:25 adentro confirma a las 10:25");
		b.Add(T(10, 30, 0), 975, 975, 975);
		Check(b.Result == "NINGUNO" && b.Text().EndsWith("ni POC ni debajo del VAL hasta 10:30"), "a las 10:30 sin POC ni VAL - 1: NINGUNO");

		// El POC tocado antes de confirmar no cuenta para la carrera.
		var p = new ReentryTracker(d, 1000, 1040, 960);
		p.Add(T(9, 30, 0), 950, 950, 950); p.Add(T(9, 31, 0), 1000, 1000, 1000); p.Add(T(9, 34, 59), 950, 950, 950); p.Add(T(9, 35, 0), 950, 950, 950);
		p.Add(T(9, 39, 59), 965, 965, 965); p.Add(T(9, 40, 0), 970, 970, 970); p.Add(T(9, 41, 0), 959, 959, 959);
		Check(p.PocTouchNy == T(9, 31, 0) && p.ConfirmNy == T(9, 40, 0) && p.Result == "VAL_PRIMERO", "POC a las 09:31 antes de confirmar (09:40): la carrera solo mira desde la confirmación");
		var q = new ReentryTracker(d, 1000, 1040, 960);
		q.Add(T(9, 30, 0), 950, 950, 950); q.Add(T(9, 34, 59), 1005, 1005, 1005); q.Add(T(9, 35, 0), 1005, 1005, 1005);
		Check(q.Result == "REINGRESO_EN_POC_O_ARRIBA" && q.Text() == "RTH: VAL tocado 09:34:59 · reingreso confirmado 09:35 con cierre en el POC o arriba", "confirmación ya en el POC");
		var z = new ReentryTracker(d, 1000, 1040, 960);
		z.Add(T(9, 30, 0), 950, 950, 950); z.Add(T(9, 34, 59), 970, 970, 970); z.Add(T(9, 35, 0), 1000, 959, 980);   // máximo 1000 (POC), mínimo 959 (VAL - 1), cierre 980
		Check(z.Result == "AMBIGUO", "con barras: un segundo que toca el POC y debajo del VAL es AMBIGUO");
		Console.WriteLine("ReentryCheck: pruebas internas " + (checks - fails) + " ok, " + fails + " fallas (C#, src/MapaCore.cs ReentryTracker)");
	}

	// ---------------------------------------------------------------- datos exportados por contexto.py
	sealed class Case
	{
		public int Id;
		public DateTime Date;
		public CtxLevels P, P2;
		public bool HasNight;
		public long Open;
		public readonly List<string[]> Night = new List<string[]>();
		public readonly List<string[]> Secs = new List<string[]>();
	}

	static SortedDictionary<int, Case> Load(string dir)
	{
		var cases = new SortedDictionary<int, Case>();
		string[] lines = File.ReadAllLines(Path.Combine(dir, "reing_casos.csv"));
		for (int i = 1; i < lines.Length; i++)
		{
			string[] f = lines[i].Split(',');   // id,fecha,p_ok,p_fecha,p_poc,p_vah,p_val,p_max,p_min,p2_ok,...,con_noche,apertura
			var c = new Case { Id = int.Parse(f[0], Inv), Date = D(f[1]), P = Lv(f, 2), P2 = Lv(f, 9), HasNight = f[16] == "1", Open = L(f[17]) };
			cases[c.Id] = c;
		}
		foreach (string line in File.ReadLines(Path.Combine(dir, "reing_noche.csv")))
		{
			string[] f = line.Split(',');
			int id;
			if (int.TryParse(f[0], NumberStyles.Integer, Inv, out id)) cases[id].Night.Add(f);
		}
		foreach (string line in File.ReadLines(Path.Combine(dir, "reing_segundos.csv")))
		{
			string[] f = line.Split(',');   // id,s,ny,h,l,c
			int id;
			if (int.TryParse(f[0], NumberStyles.Integer, Inv, out id)) cases[id].Secs.Add(f);
		}
		return cases;
	}

	static string Row(Case c, ReentryTracker r)
	{
		string text = r.Text();
		return c.Id.ToString(Inv) + "," + c.Date.ToString("yyyy-MM-dd", Inv) + "," + r.Result + "," + F(r.ValTouchNy, "yyyy-MM-dd HH:mm:ss") + "," + F(r.PocTouchNy, "yyyy-MM-dd HH:mm:ss")
			+ "," + F(r.ConfirmNy, "yyyy-MM-dd HH:mm") + "," + (r.ConfirmNy != DateTime.MinValue ? r.ConfirmClose.ToString(Inv) : "") + "," + F(r.EndNy, "yyyy-MM-dd HH:mm:ss")
			+ ",\"" + text.Replace("\"", "\"\"") + "\"";
	}

	static int Cruce(string dir)
	{
		SortedDictionary<int, Case> cases = Load(dir);
		var sb = new StringBuilder("id,fecha,resultado,toque_val_ny,toque_poc_ny,confirmacion_ny,cierre_ticks,fin_ny,texto\n");
		foreach (Case c in cases.Values)
		{
			var r = new ReentryTracker(c.Date, c.P.Poc, c.P.Vah, c.P.Val);
			foreach (string[] f in c.Secs) r.Add(Ny(f[2]), L(f[3]), L(f[4]), L(f[5]));
			r.Finish();
			sb.Append(Row(c, r) + "\n");
		}
		File.WriteAllText(Path.Combine(dir, "reing_obtenido.csv"), sb.ToString(), new UTF8Encoding(false));
		Console.WriteLine("ReentryCheck: " + cases.Count + " casos con barras de 1 segundo (C#, src/MapaCore.cs ReentryTracker) -> reing_obtenido.csv");
		return 0;
	}

	// ---------------------------------------------------------------- el panel instante por instante
	static string Panel(Case c, OvernightVisits n, bool hasOpen, ReentryTracker r)
	{
		string t = AmtContext.Brief(c.Date, c.P, c.P2, n, hasOpen, c.Open);
		return r != null ? t + "\n" + r.Text() : t;
	}

	static int Linea(string dir, string date, string facts)
	{
		SortedDictionary<int, Case> cases = Load(dir);
		Case c = null;
		foreach (Case x in cases.Values) if (x.Date.ToString("yyyy-MM-dd", Inv) == date) c = x;
		if (c == null) { Console.WriteLine(date + ": no está entre los casos exportados (¿abrió debajo del VAL de ayer?)"); return 1; }
		// (instante, texto del panel en ese instante). De noche, el estado al terminar cada minuto (las barras son de 1 minuto);
		// desde las 09:30, el estado al terminar cada segundo.
		var timeline = new List<KeyValuePair<DateTime, string>>();
		OvernightVisits n = c.HasNight ? new OvernightVisits(c.P.Poc, c.P.Vah, c.P.Val) : null;
		foreach (string[] f in c.Night)
		{
			DateTime m = DateTime.ParseExact(f[1], "yyyy-MM-dd HH:mm", Inv);
			n.Add(m, L(f[2]), L(f[3]), L(f[4]));
			timeline.Add(new KeyValuePair<DateTime, string>(m.AddSeconds(59), Panel(c, n, false, null)));
		}
		DateTime open = c.Date.AddHours(9).AddMinutes(30);
		timeline.Add(new KeyValuePair<DateTime, string>(open.AddSeconds(-1), Panel(c, n, false, null)));
		ReentryTracker r = null;
		int k = 0;
		for (int s = 0; s <= ReentryTracker.RaceEndS; s++)
		{
			DateTime t = open.AddSeconds(s);
			while (k < c.Secs.Count && int.Parse(c.Secs[k][1], Inv) == s)
			{
				string[] f = c.Secs[k++];
				if (r == null) r = new ReentryTracker(c.Date, c.P.Poc, c.P.Vah, c.P.Val);
				r.Add(Ny(f[2]), L(f[3]), L(f[4]), L(f[5]));
			}
			timeline.Add(new KeyValuePair<DateTime, string>(t, Panel(c, n, r != null, r)));
		}
		var outp = new List<string>();
		Action<string> say = s => { Console.WriteLine(s); outp.Add(s); };
		say("LÍNEA DE TIEMPO DEL PANEL (renglón Contexto, Compacto) " + date + " — simulación de laboratorio con el núcleo C# de MNQMapa (src/MapaCore.cs),");
		say("alimentado con las barras de 1 minuto de la noche y de 1 segundo de la RTH. No es una observación en NinjaTrader.");
		say("");
		say("Cambios del texto (hora NY del instante en que aparece | renglón nuevo | el mismo renglón en el instante anterior):");
		for (int i = 1; i < timeline.Count; i++)
		{
			if (timeline[i].Value == timeline[i - 1].Value) continue;
			string[] now = timeline[i].Value.Split('\n'), before = timeline[i - 1].Value.Split('\n');
			for (int j = 0; j < now.Length; j++)
			{
				string b = j < before.Length ? before[j] : "(no había renglón)";
				if (now[j] == b) continue;
				say("  " + timeline[i].Key.ToString("HH:mm:ss", Inv) + " | " + now[j]);
				say("           antes (" + timeline[i - 1].Key.ToString("HH:mm:ss", Inv) + "): " + b);
			}
		}
		say("");
		say("Hechos: hora esperada (laboratorio) | hora observada (simulación) | texto del panel | ¿el instante anterior ya lo mostraba?");
		int bad = 0;
		foreach (string fact in facts.Split(';'))
		{
			int eq = fact.IndexOf('=');
			string want = fact.Substring(0, eq), text = fact.Substring(eq + 1);
			int first = -1;
			for (int i = 0; i < timeline.Count; i++) if (timeline[i].Value.Contains(text)) { first = i; break; }
			string seen = first < 0 ? "nunca" : timeline[first].Key.ToString("HH:mm:ss", Inv);
			string line = "";
			if (first >= 0) foreach (string l in timeline[first].Value.Split('\n')) if (l.Contains(text)) line = l;
			bool leak = first > 0 && timeline[first - 1].Value.Contains(text);
			// De noche hay barras de 1 minuto: la hora esperada es el minuto (HH:mm) y el instante simulado es el final de ese minuto.
			bool ok = (want.Length == 5 ? seen.StartsWith(want + ":", StringComparison.Ordinal) : seen == want) && !leak;
			if (!ok) bad++;
			say("  " + want + " | " + seen + " | " + line + " | " + (first <= 0 ? "-" : "antes (" + timeline[first - 1].Key.ToString("HH:mm:ss", Inv) + ") no") + (ok ? "  -> OK" : "  -> DIFERENTE"));
		}
		say("Resultado: " + (bad == 0 ? "cada hecho aparece en su hora y no antes" : bad + " hechos fuera de hora"));
		File.WriteAllText(Path.Combine(dir, "linea_" + date + ".txt"), string.Join("\n", outp) + "\n", new UTF8Encoding(false));
		return bad == 0 ? 0 : 1;
	}

	// ---------------------------------------------------------------- operaciones reales en orden (captura con Tick Replay o en vivo)
	static int Ticks(string trades, string dir)
	{
		SortedDictionary<int, Case> cases = Load(dir);
		var byDate = new Dictionary<string, Case>();
		foreach (Case c in cases.Values) byDate[c.Date.ToString("yyyy-MM-dd", Inv)] = c;
		var trk = new Dictionary<string, ReentryTracker>();
		long n = 0;
		using (var sr = new StreamReader(trades))
		{
			Dictionary<string, int> h = Header(sr.ReadLine());
			int iD = h["trade_date"], iS = h["segment"], iNy = h["ny_time"], iP = h["price"], iV = h["volume"], count = h.Count;
			string line;
			while ((line = sr.ReadLine()) != null)
			{
				string[] f = line.Split(',');
				if (f.Length != count || f[iS] != "RTH" || !byDate.ContainsKey(f[iD])) continue;
				long vol;
				if (!long.TryParse(f[iV], NumberStyles.Integer, Inv, out vol) || vol <= 0) continue;
				long px = (long)Math.Round(double.Parse(f[iP], Inv) / 0.25);
				Case c = byDate[f[iD]];
				ReentryTracker r;
				if (!trk.TryGetValue(f[iD], out r)) trk[f[iD]] = r = new ReentryTracker(c.Date, c.P.Poc, c.P.Vah, c.P.Val);
				r.Add(DateTime.ParseExact(f[iNy].Substring(0, 19), "yyyy-MM-ddTHH:mm:ss", Inv), px, px, px);
				n++;
			}
		}
		var lab = new Dictionary<string, string>();
		string[] ev = File.ReadAllLines(Path.Combine(dir, "reing_esperado.csv"));
		for (int i = 1; i < ev.Length; i++) { string[] f = ev[i].Split(','); lab[f[1]] = f[2] + " " + f[3] + " " + f[5] + " " + f[7]; }
		int bad = 0;
		foreach (KeyValuePair<string, ReentryTracker> kv in trk)
		{
			ReentryTracker r = kv.Value;
			r.Finish();
			string got = r.Result + " " + F(r.ValTouchNy, "yyyy-MM-dd HH:mm:ss") + " " + F(r.ConfirmNy, "yyyy-MM-dd HH:mm") + " " + F(r.EndNy, "yyyy-MM-dd HH:mm:ss");
			bool same = lab.ContainsKey(kv.Key) && lab[kv.Key] == got;
			if (!same) bad++;
			Console.WriteLine("  " + kv.Key + ": operaciones " + got + " | laboratorio (segundos) " + (lab.ContainsKey(kv.Key) ? lab[kv.Key] : "-") + (same ? "  -> igual" : "  -> DIFERENTE"));
		}
		Console.WriteLine("Reingreso con operaciones reales (" + n.ToString("#,##0", Inv) + " operaciones RTH de " + trk.Count + " fechas) vs laboratorio: "
			+ (trk.Count == 0 ? "ninguna fecha de la captura abrió debajo del VAL de ayer" : bad == 0 ? "COINCIDE" : bad + " fechas DIFERENTES"));
		return bad == 0 ? 0 : 1;
	}

	static int Main(string[] args)
	{
		Internal();
		if (fails > 0) return 1;
		if (args.Length == 2 && args[0] == "cruce") return Cruce(args[1]);
		if (args.Length == 4 && args[0] == "linea") return Linea(args[1], args[2], args[3]);
		if (args.Length == 3 && args[0] == "ticks") return Ticks(args[1], args[2]);
		return 0;
	}
}
