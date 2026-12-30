// Herramienta offline (sin NinjaTrader) que usa el MISMO núcleo MnqAmt.Core del indicador.
//   MnqOffline.exe niveles <captura_trades.csv> <salida_niveles.csv>
//       Por fecha operativa: perfil de volumen de la SESIÓN completa y de RTH (VWAP, POC, VAH/VAL 70 %, IB y estado).
//   MnqOffline.exe minutos <captura_trades.csv> <salida_minutos.csv>
//       Barras de 1 minuto con perfil (mismo formato que <captura>_minutos.csv del indicador v0.5), para capturas anteriores.
//   MnqOffline.exe segundos <captura_trades.csv> <salida_segundos.csv>
//       Barras de 1 segundo del horario RTH (mismo formato que <captura>_segundos.csv de MNQHistoria 0.2).
// Solo usa precio y volumen (válidos también en histórico); el flujo por minuto se copia de las columnas side/sweep.
// Procesa UNA captura por vez para no duplicar operaciones. Lee aunque NinjaTrader siga escribiendo el archivo.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using MnqAmt.Core;

static class MnqOffline
{
	const double Tick = 0.25;

	static int Main(string[] args)
	{
		if (args.Length != 3 || (args[0] != "niveles" && args[0] != "minutos" && args[0] != "segundos"))
		{
			Console.Error.WriteLine("Uso: MnqOffline.exe niveles|minutos|segundos <captura_trades.csv> <salida.csv>");
			return 2;
		}
		var clock = new SessionClock(SessionClock.FindNewYork());
		bool levelsMode = args[0] == "niveles";
		bool secondsMode = args[0] == "segundos";
		var b = new LevelsBuilder(clock, Tick);
		var mb = new MinuteBarBuilder(clock, Tick);
		var sbld = new SecondBarBuilder(clock, Tick);
		StreamWriter minutesOut = null;
		long rows = 0, truncated = 0, bars = 0;
		DateTime segMinute = DateTime.MinValue;
		SessionSegment segment = SessionSegment.Closed;

		try
		{
			if (!levelsMode)
			{
				minutesOut = new StreamWriter(args[2], false, new UTF8Encoding(false), 1 << 16);
				minutesOut.WriteLine(secondsMode ? SecondCsv.Header : MinuteCsv.Header);
			}
			using (var fs = new FileStream(args[1], FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
			using (var sr = new StreamReader(fs, Encoding.UTF8))
			{
				string header = sr.ReadLine();
				if (header == null) { Console.Error.WriteLine("Archivo vacío"); return 1; }
				string[] h = header.Split(',');
				var idx = new Dictionary<string, int>();
				for (int i = 0; i < h.Length; i++) idx[h[i]] = i;
				foreach (string req in new[] { "seq", "source", "utc", "price", "volume", "day_type", "side" })
					if (!idx.ContainsKey(req)) { Console.Error.WriteLine("Falta la columna " + req); return 1; }
				int iSweep = idx.ContainsKey("sweep") ? idx["sweep"] : -1; // capturas v0.1/v0.2 no la tienen

				string line;
				while ((line = sr.ReadLine()) != null)
				{
					string[] f = line.Split(',');
					if (f.Length != h.Length) { truncated++; continue; } // línea incompleta (archivo en escritura)
					rows++;
					DateTime utc = DateTime.ParseExact(f[idx["utc"]], "yyyy-MM-dd'T'HH:mm:ss.fffffff'Z'", CultureInfo.InvariantCulture,
						DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal);
					string source = f[idx["source"]];
					double price = double.Parse(f[idx["price"]], CultureInfo.InvariantCulture);
					long volume = long.Parse(f[idx["volume"]], CultureInfo.InvariantCulture);
					DayType day = ParseDayType(f[idx["day_type"]]);
					if (levelsMode)
					{
						b.Add(long.Parse(f[idx["seq"]], CultureInfo.InvariantCulture), source, utc, price, volume, day);
						continue;
					}
					if (secondsMode)
					{
						DateTime m = MinuteBarBuilder.MinuteOf(utc);
						if (m != segMinute) { segMinute = m; segment = clock.Describe(m).Segment; }   // el segmento cambia solo en minutos exactos
						SecondBar sc = sbld.Add(source, utc, price, volume, segment);
						if (sc != null) { minutesOut.WriteLine(SecondCsv.Format(sc, Tick)); bars++; }
						continue;
					}
					string side = f[idx["side"]];
					string sweep = iSweep >= 0 ? f[iSweep] : "NONE";
					MinuteBar closed = mb.Add(source, utc, price, volume, day,
						side == "BUY_AT_ASK" ? Side.Buy : side == "SELL_AT_BID" ? Side.Sell : Side.Unclassified,
						sweep == "BUY_SWEEP" ? SweepSide.Buy : sweep == "SELL_SWEEP" ? SweepSide.Sell : SweepSide.None);
					if (closed != null) { minutesOut.WriteLine(MinuteCsv.Format(closed, Tick)); bars++; }
				}
			}

			if (secondsMode)
			{
				SecondBar lastSec = sbld.Flush();
				if (lastSec != null) { minutesOut.WriteLine(SecondCsv.Format(lastSec, Tick)); bars++; }
				minutesOut.Dispose();
				minutesOut = null;
				Console.WriteLine(string.Format(CultureInfo.InvariantCulture, "MnqOffline: filas={0} incompletas_ignoradas={1} invalidas_rth={2} segundos={3} -> {4}",
					rows, truncated, sbld.InvalidTrades, bars, args[2]));
				return 0;
			}
			if (!levelsMode)
			{
				MinuteBar last = mb.Flush();
				if (last != null) { minutesOut.WriteLine(MinuteCsv.Format(last, Tick)); bars++; }
				minutesOut.Dispose();
				minutesOut = null;
				Console.WriteLine(string.Format(CultureInfo.InvariantCulture, "MnqOffline: filas={0} incompletas_ignoradas={1} invalidas={2} minutos={3} -> {4}",
					rows, truncated, mb.InvalidTrades, bars, args[2]));
				return 0;
			}
		}
		finally
		{
			if (minutesOut != null) minutesOut.Dispose();
		}

		var sb = new StringBuilder();
		sb.AppendLine(LevelsCsv.Header);
		int sessions = 0;
		foreach (SessionLevelsEntry e in b.Entries)
		{
			sb.AppendLine(LevelsCsv.Format(b, e, Tick));
			sessions++;
		}
		File.WriteAllText(args[2], sb.ToString(), new UTF8Encoding(false));
		Console.WriteLine(string.Format(CultureInfo.InvariantCulture, "MnqOffline: filas={0} incompletas_ignoradas={1} invalidas={2} perfiles={3} -> {4}",
			rows, truncated, b.InvalidRows, sessions, args[2]));
		return 0;
	}

	static DayType ParseDayType(string s)
	{
		switch (s)
		{
			case "REGULAR": return DayType.Regular;
			case "FERIADO": return DayType.Holiday;
			case "CIERRE_ESPECIAL": return DayType.SpecialClose;
			default: return DayType.Unknown;
		}
	}
}
