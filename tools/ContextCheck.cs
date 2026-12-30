// ContextCheck - arma la lectura de contexto con src/MapaCore.cs (AmtContext + OvernightVisits, lo que muestra MNQMapa) para
// los casos que exporta tools/contexto.py (sintéticos o fechas reales) y escribe obtenido.csv; contexto.py compara el texto
// (la lectura completa y la breve del panel Compacto).
// Además prueba que alimentar la noche operación por operación da lo mismo que por barras de 1 minuto. No usa NinjaTrader.
// Uso: ContextCheck.exe <carpeta con casos.csv y noche.csv>

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using MnqAmt.Mapa;

static class ContextCheck
{
	static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

	static List<string> Split(string line)
	{
		var r = new List<string>();
		var sb = new StringBuilder();
		bool q = false;
		for (int i = 0; i < line.Length; i++)
		{
			char c = line[i];
			if (q) { if (c == '"' && i + 1 < line.Length && line[i + 1] == '"') { sb.Append('"'); i++; } else if (c == '"') q = false; else sb.Append(c); }
			else if (c == '"') q = true;
			else if (c == ',') { r.Add(sb.ToString()); sb.Length = 0; }
			else sb.Append(c);
		}
		r.Add(sb.ToString());
		return r;
	}

	static DateTime D(string s) { return DateTime.ParseExact(s, "yyyy-MM-dd", Inv); }
	static long L(string s) { return long.Parse(s, Inv); }

	static CtxLevels Lv(List<string> f, int i)
	{
		return new CtxLevels { Ok = f[i] == "1", Date = D(f[i + 1]), Poc = L(f[i + 2]), Vah = L(f[i + 3]), Val = L(f[i + 4]), High = L(f[i + 5]), Low = L(f[i + 6]) };
	}

	static int Main(string[] args)
	{
		if (args.Length != 1) { Console.Error.WriteLine("uso: ContextCheck <carpeta>"); return 2; }
		string dir = args[0];
		int fails = 0;
		// Prueba interna: operación por operación = barra de 1 minuto (mismo minuto y lado de la primera visita).
		var byTick = new OvernightVisits(1000, 1040, 960);
		var byBar = new OvernightVisits(1000, 1040, 960);
		DateTime t0 = new DateTime(2026, 11, 24, 18, 0, 0);
		foreach (long px in new long[] { 990, 995, 990 }) byTick.Add(t0.AddSeconds(10), px, px, px);
		foreach (long px in new long[] { 1006, 1010, 1041 }) byTick.Add(t0.AddMinutes(1).AddSeconds(20), px, px, px);
		byBar.Add(t0, 990, 995, 990);
		byBar.Add(t0.AddMinutes(1), 1006, 1041, 1006);
		if (!(byTick.Poc.FirstNy == byBar.Poc.FirstNy && byTick.Poc.Side == byBar.Poc.Side && byTick.Vah.FirstNy == byBar.Vah.FirstNy
			&& byTick.Poc.Visited && byTick.Vah.Visited && !byTick.Val.Visited && byTick.Poc.Side == -1))
		{ fails++; Console.WriteLine("FALLA: operación por operación no coincide con la barra de 1 minuto"); }

		var cases = new SortedDictionary<int, List<string>>();
		bool header = true;
		foreach (string line in File.ReadLines(Path.Combine(dir, "casos.csv")))
		{
			if (header) { header = false; continue; }
			List<string> f = Split(line);
			cases[int.Parse(f[0], Inv)] = f;
		}
		var nights = new Dictionary<int, List<string[]>>();
		header = true;
		foreach (string line in File.ReadLines(Path.Combine(dir, "noche.csv")))
		{
			if (header) { header = false; continue; }
			string[] f = line.Split(',');
			int id = int.Parse(f[0], Inv);
			List<string[]> l;
			if (!nights.TryGetValue(id, out l)) nights[id] = l = new List<string[]>();
			l.Add(f);
		}
		var sb = new StringBuilder("id,lectura,breve\n");
		foreach (KeyValuePair<int, List<string>> kv in cases)
		{
			List<string> f = kv.Value;   // id,fecha,p_ok,p_fecha,p_poc,p_vah,p_val,p_max,p_min,p2_ok,...,con_noche,apertura
			DateTime d = D(f[1]);
			CtxLevels p = Lv(f, 2), p2 = Lv(f, 9);
			OvernightVisits n = null;
			List<string[]> rows;
			if (f[16] == "1" && p.Ok && nights.TryGetValue(kv.Key, out rows))
			{
				n = new OvernightVisits(p.Poc, p.Vah, p.Val);
				foreach (string[] r in rows)
					n.Add(DateTime.ParseExact(r[1], "yyyy-MM-dd HH:mm", Inv), L(r[2]), L(r[3]), L(r[4]));
			}
			else if (f[16] == "1" && p.Ok)
				n = new OvernightVisits(p.Poc, p.Vah, p.Val);   // noche sin minutos: igual que Python (sin datos)
			bool hasOpen = f[17].Length > 0;
			string text = AmtContext.Reading(d, p, p2, n, hasOpen, hasOpen ? L(f[17]) : 0);
			string brief = AmtContext.Brief(d, p, p2, n, hasOpen, hasOpen ? L(f[17]) : 0);
			sb.Append(kv.Key.ToString(Inv) + ",\"" + text.Replace("\"", "\"\"") + "\",\"" + brief.Replace("\"", "\"\"") + "\"\n");
		}
		File.WriteAllText(Path.Combine(dir, "obtenido.csv"), sb.ToString(), new UTF8Encoding(false));
		Console.WriteLine("ContextCheck: " + cases.Count + " casos (C#, src/MapaCore.cs) | prueba operación por operación vs minuto: " + (fails == 0 ? "ok" : "FALLA"));
		return fails == 0 ? 0 : 1;
	}
}
