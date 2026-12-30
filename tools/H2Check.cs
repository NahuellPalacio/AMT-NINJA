// H2Check - aplica src/H2Core.cs (la lógica del indicador MNQH2) a los días SINTÉTICOS que genera tools/h2_cruce.py
// y escribe obtenido.csv; h2_cruce.py lo compara con tools/setups.py (la lógica del backtest). No usa NinjaTrader.
// Uso: H2Check.exe <carpeta con dias.csv y minutos.csv>

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using MnqAmt.H1;
using MnqAmt.H2;

static class H2Check
{
	static int Main(string[] args)
	{
		if (args.Length != 1) { Console.Error.WriteLine("uso: H2Check <carpeta>"); return 2; }
		var inv = CultureInfo.InvariantCulture;
		string dir = args[0];
		var days = new SortedDictionary<int, string[]>();
		bool header = true;
		foreach (string line in File.ReadLines(Path.Combine(dir, "dias.csv")))
		{
			if (header) { header = false; continue; }
			string[] f = line.Split(',');
			days[int.Parse(f[0], inv)] = f;            // id,vah,val
		}
		var prevRanges = new Dictionary<int, List<long>>();
		var dayMinutes = new Dictionary<int, List<H1Minute>>();
		DateTime baseNy = new DateTime(2026, 1, 5, 9, 30, 0);
		header = true;
		foreach (string line in File.ReadLines(Path.Combine(dir, "minutos.csv")))
		{
			if (header) { header = false; continue; }
			string[] f = line.Split(',');              // id,tipo,m,o,h,l,c
			int id = int.Parse(f[0], inv);
			int m = int.Parse(f[2], inv);
			long o = long.Parse(f[3], inv), h = long.Parse(f[4], inv), l = long.Parse(f[5], inv), c = long.Parse(f[6], inv);
			if (f[1] == "P")
			{
				List<long> r;
				if (!prevRanges.TryGetValue(id, out r)) prevRanges[id] = r = new List<long>();
				r.Add(h - l);
			}
			else
			{
				List<H1Minute> r;
				if (!dayMinutes.TryGetValue(id, out r)) dayMinutes[id] = r = new List<H1Minute>();
				r.Add(new H1Minute { M = m, O = o, H = h, L = l, C = c, Volume = 1, NyStart = baseNy.AddMinutes(m) });
			}
		}

		var sb = new StringBuilder("id,u,episodio,entrada_off,stop_off,resultado,lado,entrada_m,entrada,stop,objetivo,riesgo,recompensa,aceptacion_m\n");
		int signals = 0;
		foreach (KeyValuePair<int, string[]> kv in days)
		{
			string[] f = kv.Value;
			List<long> pr;
			prevRanges.TryGetValue(kv.Key, out pr);
			double u = H1Rules.UnitTicks(pr);
			int probe, entryOff, stopOff;
			if (!H2Rules.Params(u, out probe, out entryOff, out stopOff))
			{
				sb.Append(kv.Key.ToString(inv) + ",,,,,sin_escala_de_referencia,,,,,,,,\n");
				continue;
			}
			var day = new H2Day(long.Parse(f[1], inv), long.Parse(f[2], inv), probe, entryOff, stopOff);
			List<H1Minute> mins;
			if (dayMinutes.TryGetValue(kv.Key, out mins))
				foreach (H1Minute b in mins) day.Add(b);
			day.Finish();
			H2Signal s = day.Signal;
			if (s != null) signals++;
			sb.Append(string.Join(",", new[]
			{
				kv.Key.ToString(inv), u.ToString("0.##", inv), probe.ToString(inv), entryOff.ToString(inv), stopOff.ToString(inv), day.Reason,
				s == null ? "" : s.Side, s == null ? "" : s.FillMinute.ToString(inv), s == null ? "" : s.Entry.ToString(inv),
				s == null ? "" : s.Stop.ToString(inv), s == null ? "" : s.Target.ToString(inv), s == null ? "" : s.RiskTicks.ToString(inv),
				s == null ? "" : s.RewardTicks.ToString(inv), s == null ? "" : s.AcceptMinute.ToString(inv)
			}) + "\n");
		}
		File.WriteAllText(Path.Combine(dir, "obtenido.csv"), sb.ToString(), new UTF8Encoding(false));
		Console.WriteLine("H2Check: " + days.Count + " días, " + signals + " señales (C#, src/H2Core.cs)");
		return 0;
	}
}
