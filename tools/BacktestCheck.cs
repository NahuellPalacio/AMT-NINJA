// BacktestCheck - lee con src/BacktestCore.cs (el código del indicador MNQBacktest) la muestra SINTÉTICA que escribe
// tools/backtest_lucid.py --muestra, y comprueba los valores esperados. Detecta cualquier cambio de formato entre el backtest
// (Python) y lo que dibuja la gráfica (C#). No usa NinjaTrader.
// Uso: BacktestCheck.exe <carpeta con backtest_grafica.csv, backtest_resumen.csv e historia_niveles.csv>

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using MnqAmt.Backtest;

static class BacktestCheck
{
	static int fails, checks;

	static void Check(bool cond, string name)
	{
		checks++;
		if (!cond) { fails++; Console.WriteLine("FALLA: " + name); }
	}

	static bool Near(double a, double b) { return Math.Abs(a - b) < 1e-9; }

	static int Main(string[] args)
	{
		if (args.Length != 1) { Console.Error.WriteLine("uso: BacktestCheck <carpeta>"); return 2; }
		string dir = args[0];
		var errors = new List<string>();
		List<BtTrade> trades = BtCsv.ParseTrades(File.ReadLines(Path.Combine(dir, "backtest_grafica.csv"), Encoding.UTF8), errors);
		List<BtSummary> summary = BtCsv.ParseSummary(File.ReadLines(Path.Combine(dir, "backtest_resumen.csv"), Encoding.UTF8), errors);
		Dictionary<DateTime, BtDayLevels> levels = BtCsv.ParseLevels(File.ReadLines(Path.Combine(dir, "historia_niveles.csv"), Encoding.UTF8), errors);
		Check(errors.Count == 0, "sin errores de lectura" + (errors.Count > 0 ? ": " + string.Join("; ", errors) : ""));

		// Muestra: venta H1-v2 del 24/11 (escenario de la autoprueba de backtest_lucid.py)
		BtTrade t = trades.FirstOrDefault(x => x.Account == "50K" && x.Setup.StartsWith("H1"));
		Check(trades.Count == 2 && t != null, "2 operaciones (50K y 25K)");
		if (t != null)
		{
			Check(t.Side == "VENTA" && t.Direction == -1 && t.TradeDate == new DateTime(2026, 11, 24) && t.EntryNy == new DateTime(2026, 11, 24, 9, 41, 0), "venta del 24/11 a las 09:41");
			Check(Near(t.Entry, 99.0) && Near(t.StructuralStop, 101.25) && Near(t.SetupTarget, 96.0) && t.OwnReason == "OBJETIVO" && Near(t.OwnR, 1.333), "entrada 99, stop estructural 101,25, objetivo 96");
			Check(t.HasTemplate && t.Template == "Only50K x10" && t.Quantity == 10 && Near(t.TemplateStop, 111.5) && Near(t.TemplateTarget, 81.5), "plantilla Only50K x10: stop 111,5 y objetivo 81,5");
			Check(t.HasExit && t.ExitNy == new DateTime(2026, 11, 24, 9, 44, 0) && Near(t.Exit, 96.25) && t.Reason == "FIN_DATOS" && Near(t.Usd, 45.0) && !t.Ambiguous, "salida 09:44 en 96,25: USD 45");
		}
		BtTrade t25 = trades.FirstOrDefault(x => x.Account == "25K");
		Check(t25 != null && t25.Template == "Only25K x5" && Near(t25.Usd, 22.5), "25K: Only25K x5, USD 22,50");
		BtSummary s = summary.FirstOrDefault(x => x.Account == "50K" && x.Setup.StartsWith("H1"));
		Check(summary.Count == 6 && s != null && s.Days == 1 && s.Signals == 1 && s.Trades == 1 && s.Wins == 1 && Near(s.TotalUsd, 45.0)
			&& s.Evaluation == "SIN_TERMINAR" && s.WindowsOpen == 1 && Near(s.ControlGe, 0.5), "resumen H1 50K");
		BtSummary h2 = summary.FirstOrDefault(x => x.Account == "25K" && x.Setup.StartsWith("H2"));
		Check(h2 != null && h2.Trades == 0 && double.IsNaN(h2.ControlGe), "resumen H2 25K sin operaciones");
		BtDayLevels lv;
		Check(levels.Count == 2 && levels.TryGetValue(new DateTime(2026, 11, 23), out lv) && lv.Status == "COMPLETO" && Near(lv.Vah, 100) && Near(lv.Val, 95) && Near(lv.Poc, 96), "niveles del 23/11");

		// Casos de formato
		var e2 = new List<string>();
		Check(BtCsv.ParseTrades(new[] { "setup,cuenta" }, e2).Count == 0 && e2.Count == 1 && e2[0].Contains("falta la columna"), "columna faltante: error claro");
		e2.Clear();
		Check(BtCsv.ParseTrades(new string[0], e2).Count == 0 && e2.Count == 1, "archivo vacío: error claro");
		Check(BtCsv.Split("a,\"b,c\",\"d\"\"e\",").SequenceEqual(new[] { "a", "b,c", "d\"e", "" }), "comillas en CSV");
		string head = "setup,cuenta,fecha,lado,entrada_ny,entrada,stop_estructural,objetivo_setup,resultado_setup,R_setup,plantilla,cantidad,stop_plantilla,objetivo_plantilla,salida_ny,salida,motivo,ambiguo,usd_neto";
		e2.Clear();
		List<BtTrade> nt = BtCsv.ParseTrades(new[] { head, "H2-v1,50K,2026-11-25,COMPRA,2026-11-25 14:05,26120.00,26050.00,26300.00,STOP,-1.000,-,0,,,,,NO_OPERA_ESTRUCTURA,0," }, e2);
		Check(e2.Count == 0 && nt.Count == 1 && !nt[0].HasTemplate && !nt[0].HasExit && nt[0].Direction == 1 && double.IsNaN(nt[0].Usd) && Near(nt[0].OwnR, -1), "señal sin plantilla");
		e2.Clear();
		Check(BtCsv.ParseTrades(new[] { head, "H2-v1,50K,2026-11-25,??,x,1,2,3,,,,,,,,,,," }, e2).Count == 0 && e2.Count == 1, "fila inválida: se informa y se saltea");
		Check(BtCsv.PreviousWeekday(new DateTime(2026, 11, 30)) == new DateTime(2026, 11, 27) && BtCsv.PreviousWeekday(new DateTime(2026, 11, 25)) == new DateTime(2026, 11, 24), "día hábil anterior");
		Check(BtCsv.SetupName("H2-v1") == "H2 aceptación" && BtCsv.ReasonText("STOP_MOVIDO") == "stop movido a favor" && BtCsv.AccountCode(BtAccount.Cuenta25K) == "25K", "textos");

		Console.WriteLine("BacktestCheck (lector de MNQBacktest sobre la muestra SINTÉTICA de backtest_lucid.py): " + (checks - fails) + " ok, " + fails + " fallas");
		return fails == 0 ? 0 : 1;
	}
}
