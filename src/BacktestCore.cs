// MNQ AMT / Backtest - lectura de los archivos del backtest (tools/backtest_lucid.py) para dibujarlos en la gráfica con el
// indicador MNQBacktest. Núcleo puro (sin NinjaTrader). No contiene lógica de órdenes ni de señales: solo lee resultados.
//   backtest_grafica.csv  una fila por setup, fecha y cuenta: entrada, stop, objetivo, salida y resultado
//   backtest_resumen.csv  una fila por setup y cuenta: operaciones, ganadoras, total y resultado de la evaluación
//   historia_niveles.csv  niveles por fecha operativa (se usan los perfiles RTH)

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace MnqAmt.Backtest
{
	public enum BtAccount { Cuenta50K = 0, Cuenta25K = 1 }

	public sealed class BtTrade
	{
		public string Setup, Account, Side, OwnReason, Template, Reason;
		public DateTime TradeDate;
		public DateTime EntryNy, ExitNy;          // hora de Nueva York, inicio del minuto
		public int Direction, Quantity;
		public double Entry, StructuralStop, SetupTarget, OwnR, TemplateStop, TemplateTarget, Exit, Usd;
		public bool HasTemplate, HasExit, Ambiguous;
	}

	public sealed class BtSummary
	{
		public string Setup, Account, Evaluation;
		public int Days, Signals, Trades, NoTemplate, Wins, EvaluationDay, WindowsPass, WindowsBurn, WindowsOpen;
		public double TotalUsd, ControlGe = double.NaN;
	}

	public sealed class BtDayLevels
	{
		public DateTime TradeDate;
		public string Status;
		public double Vah, Val, Poc;
	}

	public static class BtCsv
	{
		private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

		public static string AccountCode(BtAccount a) { return a == BtAccount.Cuenta25K ? "25K" : "50K"; }

		/// <summary>Separa una línea CSV (comillas dobles opcionales, "" = comilla).</summary>
		public static List<string> Split(string line)
		{
			var r = new List<string>();
			var sb = new StringBuilder();
			bool quoted = false;
			for (int i = 0; i < line.Length; i++)
			{
				char c = line[i];
				if (quoted)
				{
					if (c == '"' && i + 1 < line.Length && line[i + 1] == '"') { sb.Append('"'); i++; }
					else if (c == '"') quoted = false;
					else sb.Append(c);
				}
				else if (c == '"') quoted = true;
				else if (c == ',') { r.Add(sb.ToString()); sb.Length = 0; }
				else sb.Append(c);
			}
			r.Add(sb.ToString());
			return r;
		}

		private sealed class Table
		{
			public readonly Dictionary<string, int> Index = new Dictionary<string, int>(StringComparer.Ordinal);
			public readonly List<List<string>> Rows = new List<List<string>>();
			public string Get(List<string> row, string col) { int i; return Index.TryGetValue(col, out i) && i < row.Count ? row[i] : ""; }
		}

		private static Table Read(IEnumerable<string> lines, string[] required, List<string> errors, string what)
		{
			var t = new Table();
			bool header = true;
			foreach (string raw in lines)
			{
				string line = raw.TrimEnd('\r', '\n');
				if (header)
				{
					header = false;
					List<string> h = Split(line.TrimStart('﻿'));
					for (int i = 0; i < h.Count; i++) t.Index[h[i].Trim()] = i;
					foreach (string c in required)
						if (!t.Index.ContainsKey(c)) { errors.Add(what + ": falta la columna " + c); return null; }
					continue;
				}
				if (line.Length > 0) t.Rows.Add(Split(line));
			}
			if (header) { errors.Add(what + ": archivo vacío"); return null; }
			return t;
		}

		private static bool Num(string s, out double v) { return double.TryParse(s, NumberStyles.Float, Inv, out v); }
		private static int Int(string s) { int v; return int.TryParse(s, NumberStyles.Integer, Inv, out v) ? v : 0; }
		private static bool Time(string s, out DateTime t)
		{
			return DateTime.TryParseExact(s.Length > 16 ? s.Substring(0, 16) : s, "yyyy-MM-dd HH:mm", Inv, DateTimeStyles.None, out t);
		}

		public static List<BtTrade> ParseTrades(IEnumerable<string> lines, List<string> errors)
		{
			var r = new List<BtTrade>();
			Table t = Read(lines, new[] { "setup", "cuenta", "fecha", "lado", "entrada_ny", "entrada", "stop_estructural", "objetivo_setup", "plantilla",
				"cantidad", "stop_plantilla", "objetivo_plantilla", "salida_ny", "salida", "motivo", "usd_neto" }, errors, "backtest_grafica.csv");
			if (t == null) return r;
			int n = 1;
			foreach (List<string> row in t.Rows)
			{
				n++;
				var x = new BtTrade { Setup = t.Get(row, "setup"), Account = t.Get(row, "cuenta"), Side = t.Get(row, "lado"), Template = t.Get(row, "plantilla"),
					Reason = t.Get(row, "motivo"), OwnReason = t.Get(row, "resultado_setup"), Quantity = Int(t.Get(row, "cantidad")),
					Ambiguous = t.Get(row, "ambiguo") == "1" };
				x.Direction = x.Side == "COMPRA" ? 1 : x.Side == "VENTA" ? -1 : 0;
				double own;
				x.OwnR = Num(t.Get(row, "R_setup"), out own) ? own : double.NaN;
				if (x.Direction == 0 || !DateTime.TryParseExact(t.Get(row, "fecha"), "yyyy-MM-dd", Inv, DateTimeStyles.None, out x.TradeDate)
					|| !Time(t.Get(row, "entrada_ny"), out x.EntryNy) || !Num(t.Get(row, "entrada"), out x.Entry)
					|| !Num(t.Get(row, "stop_estructural"), out x.StructuralStop) || !Num(t.Get(row, "objetivo_setup"), out x.SetupTarget))
				{
					errors.Add("backtest_grafica.csv: fila " + n.ToString(Inv) + " inválida");
					continue;
				}
				x.HasTemplate = x.Template.Length > 0 && x.Template != "-" && Num(t.Get(row, "stop_plantilla"), out x.TemplateStop)
					&& Num(t.Get(row, "objetivo_plantilla"), out x.TemplateTarget);
				x.HasExit = x.HasTemplate && Time(t.Get(row, "salida_ny"), out x.ExitNy) && Num(t.Get(row, "salida"), out x.Exit);
				double usd;
				x.Usd = Num(t.Get(row, "usd_neto"), out usd) ? usd : double.NaN;
				r.Add(x);
			}
			return r;
		}

		public static List<BtSummary> ParseSummary(IEnumerable<string> lines, List<string> errors)
		{
			var r = new List<BtSummary>();
			Table t = Read(lines, new[] { "setup", "cuenta", "dias_evaluables", "senales", "operaciones", "ganadoras", "total_usd", "evaluacion" }, errors, "backtest_resumen.csv");
			if (t == null) return r;
			foreach (List<string> row in t.Rows)
			{
				var s = new BtSummary { Setup = t.Get(row, "setup"), Account = t.Get(row, "cuenta"), Evaluation = t.Get(row, "evaluacion"),
					Days = Int(t.Get(row, "dias_evaluables")), Signals = Int(t.Get(row, "senales")), Trades = Int(t.Get(row, "operaciones")),
					NoTemplate = Int(t.Get(row, "sin_plantilla")), Wins = Int(t.Get(row, "ganadoras")), EvaluationDay = Int(t.Get(row, "dia_evaluacion")),
					WindowsPass = Int(t.Get(row, "ventanas_pasa")), WindowsBurn = Int(t.Get(row, "ventanas_quema")), WindowsOpen = Int(t.Get(row, "ventanas_sin_terminar")) };
				double v;
				s.TotalUsd = Num(t.Get(row, "total_usd"), out v) ? v : 0;
				s.ControlGe = Num(t.Get(row, "control_mayor_o_igual"), out v) ? v : double.NaN;
				r.Add(s);
			}
			return r;
		}

		/// <summary>Perfiles RTH por fecha operativa.</summary>
		public static Dictionary<DateTime, BtDayLevels> ParseLevels(IEnumerable<string> lines, List<string> errors)
		{
			var r = new Dictionary<DateTime, BtDayLevels>();
			Table t = Read(lines, new[] { "trade_date", "perfil", "estado", "vah", "val", "poc" }, errors, "historia_niveles.csv");
			if (t == null) return r;
			foreach (List<string> row in t.Rows)
			{
				if (t.Get(row, "perfil") != "RTH") continue;
				var d = new BtDayLevels { Status = t.Get(row, "estado") };
				if (DateTime.TryParseExact(t.Get(row, "trade_date"), "yyyy-MM-dd", Inv, DateTimeStyles.None, out d.TradeDate)
					&& Num(t.Get(row, "vah"), out d.Vah) && Num(t.Get(row, "val"), out d.Val) && Num(t.Get(row, "poc"), out d.Poc))
					r[d.TradeDate] = d;
			}
			return r;
		}

		public static DateTime PreviousWeekday(DateTime d)
		{
			d = d.Date.AddDays(-1);
			while (d.DayOfWeek == DayOfWeek.Saturday || d.DayOfWeek == DayOfWeek.Sunday) d = d.AddDays(-1);
			return d;
		}

		public static string SetupName(string setup)
		{
			if (setup.StartsWith("H1", StringComparison.Ordinal)) return "H1 rechazo";
			if (setup.StartsWith("H2", StringComparison.Ordinal)) return "H2 aceptación";
			if (setup.StartsWith("H3", StringComparison.Ordinal)) return "H3 rotación";
			return setup;
		}

		public static string ReasonText(string reason)
		{
			switch (reason)
			{
				case "OBJETIVO": return "objetivo";
				case "STOP": return "stop";
				case "STOP_MOVIDO": return "stop movido a favor";
				case "TIEMPO": return "cierre 15:55";
				case "FIN_DATOS": return "fin de datos";
				case "NO_OPERA_ESTRUCTURA": return "sin plantilla";
				default: return reason;
			}
		}
	}
}
