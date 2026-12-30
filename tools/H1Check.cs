// H1Check - aplica src/H1Core.cs (la lógica del indicador MNQH1) a los días SINTÉTICOS que genera tools/h1_cruce.py
// y escribe obtenido.csv; h1_cruce.py lo compara con tools/fase_b.py (la lógica del backtest). No usa NinjaTrader.
// Uso: H1Check.exe <carpeta con dias.csv y minutos.csv>

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using MnqAmt.H1;

static class H1Check
{
	static int Main(string[] args)
	{
		if (args.Length != 1) { Console.Error.WriteLine("uso: H1Check <carpeta>"); return 2; }
		var inv = CultureInfo.InvariantCulture;
		string dir = args[0];
		var days = new SortedDictionary<int, string[]>();
		bool header = true;
		foreach (string line in File.ReadLines(Path.Combine(dir, "dias.csv")))
		{
			if (header) { header = false; continue; }
			string[] f = line.Split(',');
			days[int.Parse(f[0], inv)] = f;            // id,version,vah,val,poc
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

		var sb = new StringBuilder("id,u,sonda,colchon,resultado,lado,gatillo_m,entrada,stop,objetivo,riesgo,recompensa,sonda_m,rechazo_m\n");
		int signals = 0;
		foreach (KeyValuePair<int, string[]> kv in days)
		{
			string[] f = kv.Value;
			bool v2 = f[1] == "H1-v2";
			List<long> pr;
			prevRanges.TryGetValue(kv.Key, out pr);
			double u = H1Rules.UnitTicks(pr);
			int probe = H1Rules.V1ProbeTicks, stop = H1Rules.V1StopTicks;
			if (v2 && !H1Rules.V2Params(u, out probe, out stop))
			{
				sb.Append(kv.Key.ToString(inv) + ",,,,sin_escala_de_referencia,,,,,,,,,\n");
				continue;
			}
			var day = new H1Day(long.Parse(f[2], inv), long.Parse(f[3], inv), long.Parse(f[4], inv), probe, stop);
			List<H1Minute> mins;
			if (dayMinutes.TryGetValue(kv.Key, out mins))
				foreach (H1Minute b in mins) day.Add(b);
			day.Finish();
			H1Signal s = day.Signal;
			if (s != null) signals++;
			Func<DateTime, string> mm = t => ((int)(t - baseNy).TotalMinutes).ToString(inv);
			sb.Append(string.Join(",", new[]
			{
				kv.Key.ToString(inv), v2 ? u.ToString("0.##", inv) : "", probe.ToString(inv), stop.ToString(inv), day.Reason,
				s == null ? "" : s.Side, s == null ? "" : s.TriggerMinute.ToString(inv), s == null ? "" : s.Entry.ToString(inv),
				s == null ? "" : s.Stop.ToString(inv), s == null ? "" : s.Target.ToString(inv), s == null ? "" : s.RiskTicks.ToString(inv),
				s == null ? "" : s.RewardTicks.ToString(inv), s == null ? "" : mm(s.ProbeNy), s == null ? "" : mm(s.RejNy)
			}) + "\n");
		}
		File.WriteAllText(Path.Combine(dir, "obtenido.csv"), sb.ToString(), new UTF8Encoding(false));
		Console.WriteLine("H1Check: " + days.Count + " días, " + signals + " señales (C#, src/H1Core.cs)");
		return 0;
	}
}
