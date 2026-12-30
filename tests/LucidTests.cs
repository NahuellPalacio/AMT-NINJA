// Pruebas del núcleo MnqAmt.Lucid (src/LucidCore.cs) con casos SINTÉTICOS calculados a mano.
// Validan reglas, horarios y cuentas; no usan datos de ninguna cuenta real.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using MnqAmt.Lucid;

static class LucidTests
{
	static int pass, fail;
	static TimeZoneInfo ny;

	static void Check(bool cond, string name)
	{
		if (cond) pass++;
		else { fail++; Console.WriteLine("FALLA: " + name); }
	}

	static bool Near(double a, double b) { return Math.Abs(a - b) < 1e-6; }

	static int Main(string[] args)
	{
		ny = LucidClock.FindNewYork();
		Rules();
		Rules25K();
		Clock();
		Exposures();
		Guard();
		Guard25K();
		Book();
		Atm();
		Coverage();
		BriefPanel();
		Sim101Expected(args.Length > 0 && args[0] == "--sim101");
		Console.WriteLine(string.Format(CultureInfo.InvariantCulture, "PRUEBAS LUCID (sintéticas): {0} ok, {1} fallas", pass, fail));
		return fail == 0 ? 0 : 1;
	}

	static DateTime NyUtc(int y, int mo, int d, int h, int mi) { return LucidClock.NyToUtc(new DateTime(y, mo, d, h, mi, 0), ny); }

	static void Rules()
	{
		LucidRules r = LucidRules.Flex(LucidPlan.FlexEvaluacion50K, 1200, 40);
		Check(Near(r.MllFor(50000), 48000), "MLL inicial 48.000");
		Check(Near(r.MllFor(49000), 48000), "MLL no baja con cierres menores al inicial");
		Check(Near(r.MllFor(51234.5), 49234.5), "MLL sigue al mayor cierre");
		Check(Near(r.MllFor(52100), 50100), "MLL en el umbral 52.100");
		Check(Near(r.MllFor(60000), 50100), "MLL fijo en 50.100 por encima del umbral");
		Check(!r.IsMllLocked(52099.99) && r.IsMllLocked(52100), "bloqueo del MLL en 52.100");
		Check(r.MaxMicrosFor(double.NaN) == 40 && r.MaxMicrosFor(53000) == 40, "evaluación: 40 micros fijos");
		Check(Near(r.ProfitTarget, 3000) && Near(r.ConsistencyMax, 0.40), "evaluación: objetivo 3.000 y consistencia 40 %");
		LucidRules f = LucidRules.Flex(LucidPlan.FlexFondeada50K, 0, 40);
		Check(f.MaxMicrosFor(double.NaN) == 20 && f.MaxMicrosFor(49000) == 20 && f.MaxMicrosFor(50999.99) == 20, "fondeada: 20 micros bajo 1.000 de ganancia");
		Check(f.MaxMicrosFor(51000) == 30 && f.MaxMicrosFor(51999) == 30, "fondeada: 30 micros entre 1.000 y 1.999");
		Check(f.MaxMicrosFor(52000) == 40 && f.MaxMicrosFor(60000) == 40, "fondeada: 40 micros desde 2.000");
		Check(Near(f.ProfitTarget, 0) && Near(f.ConsistencyMax, 0) && Near(f.DailyLossLimit, 0), "fondeada: sin objetivo, sin consistencia, sin DLL");
		f.MllLockedByPayout = true;
		Check(Near(f.MllFor(50500), 50100), "retiro: MLL fijo en 50.100");
	}

	static void Rules25K()
	{
		LucidRules r = LucidRules.Flex(LucidPlan.FlexEvaluacion25K, 0, 40);
		Check(r.Name == "LucidFlex 25K evaluación" && Near(r.StartBalance, 25000) && Near(r.MaxLossLimit, 1000), "25K: saldo 25.000, MLL 1.000");
		Check(Near(r.MllFor(25000), 24000) && Near(r.MllFor(24500), 24000) && Near(r.MllFor(25800), 24800), "25K: MLL 24.000 y sigue al mayor cierre");
		Check(Near(r.MllFor(26100), 25100) && Near(r.MllFor(30000), 25100), "25K: MLL fijo en 25.100");
		Check(!r.IsMllLocked(26099.99) && r.IsMllLocked(26100), "25K: bloqueo del MLL en 26.100");
		Check(r.MaxMicrosFor(double.NaN) == 20 && r.MaxMicrosFor(27000) == 20, "25K evaluación: 20 micros fijos");
		Check(Near(r.ProfitTarget, 1250) && Near(r.ConsistencyMax, 0.40), "25K evaluación: objetivo 1.250 y consistencia 40 %");
		LucidRules f = LucidRules.Flex(LucidPlan.FlexFondeada25K, 0, 40);
		Check(f.Name == "LucidFlex 25K fondeada" && Near(f.ProfitTarget, 0) && Near(f.ConsistencyMax, 0), "25K fondeada: sin objetivo ni consistencia");
		Check(f.MaxMicrosFor(double.NaN) == 10 && f.MaxMicrosFor(24000) == 10 && f.MaxMicrosFor(25999.99) == 10, "25K fondeada: 10 micros bajo 1.000 de ganancia");
		Check(f.MaxMicrosFor(26000) == 20 && f.MaxMicrosFor(40000) == 20, "25K fondeada: 20 micros desde 1.000");
		f.MllLockedByPayout = true;
		Check(Near(f.MllFor(25300), 25100), "25K retiro: MLL fijo en 25.100");
		bool threw = false;
		try { LucidRules.Flex((LucidPlan)9, 0, 40); } catch (ArgumentException) { threw = true; }
		Check(threw, "plan desconocido: error");
	}

	static void Guard25K()
	{
		LucidRules r = LucidRules.Flex(LucidPlan.FlexEvaluacion25K, 0, 40);
		DateTime t1500 = NyUtc(2026, 11, 30, 15, 0);
		GuardReport g = LucidGuard.Evaluate(r, Flat(t1500, 25000, 25000, 25000), ny);
		Check(Near(g.Mll, 24000) && Near(g.Room, 980) && g.NewTradeOk && g.Level == GuardLevel.Ok, "25K inicio: MLL 24.000, margen 980, permitida");
		g = LucidGuard.Evaluate(r, Flat(t1500, 24250, 25000, 25000), ny);
		Check(Near(g.DistanceToMll, 250) && Near(g.Room, 230) && !g.NewTradeOk && g.Alerts.Any(a => a.StartsWith("NO ENTRAR") && a.EndsWith("MLL")), "25K tras 3 stops de 250: NO ENTRAR por MLL");

		GuardInput p15 = Flat(t1500, 25000, 25000, 25000);
		p15.Exposure = ExposureCalc.Compute(new[] { Pos("MNQ", 15, 21000, 2) }, new[] { Stop("MNQ", true, 20992, 15) });
		g = LucidGuard.Evaluate(r, p15, ny);
		Check(g.MaxMicros == 20 && g.Level == GuardLevel.Ok && Near(g.EquityAtStops, 24760), "25K: 15 MNQ con stop de 8 puntos (-240), dentro del máximo");
		p15.Exposure = ExposureCalc.Compute(new[] { Pos("MNQ", 25, 21000, 2) }, new[] { Stop("MNQ", true, 20999, 25) });
		g = LucidGuard.Evaluate(r, p15, ny);
		Check(g.Alerts.Any(a => a.StartsWith("tamaño 25 micros supera el máximo de 20")), "25K: 25 MNQ supera 20 micros");

		// Plantilla equivocada: en la 25K se configura 125 por operación
		GuardInput wrong = Flat(t1500, 25000, 25000, 25000);
		wrong.RiskPerTrade = 125;
		wrong.Exposure = ExposureCalc.Compute(new[] { Pos("MNQ", 5, 21000, 2) }, new[] { Stop("MNQ", true, 20975, 5) });
		g = LucidGuard.Evaluate(r, wrong, ny);
		Check(g.Alerts.Any(a => a.StartsWith("el stop arriesga USD 250,00, más que USD 125,00")), "25K con plantilla de 50K (stop -250, riesgo 125): ALTO");
		wrong.Exposure = ExposureCalc.Compute(new[] { Pos("MNQ", 5, 21000, 2) }, new[] { Stop("MNQ", true, 20987.5, 5) });
		g = LucidGuard.Evaluate(r, wrong, ny);
		Check(g.Level == GuardLevel.Ok && Near(g.EquityAtStops, 24875), "25K con Only25K x5 (stop -125): OK");
		wrong.Exposure = ExposureCalc.Compute(new[] { Pos("MNQ", 5, 21000, 2) }, new[] { Stop("MNQ", true, 21010, 5) });
		g = LucidGuard.Evaluate(r, wrong, ny);
		Check(g.Level == GuardLevel.Ok && Near(g.EquityAtStops, 25100), "stop ya movido a favor: sin aviso de riesgo");

		GuardInput done = Flat(t1500, 26250, 26250, 26250);
		done.BestDayProfit = 700;
		g = LucidGuard.Evaluate(r, done, ny);
		Check(Near(g.Mll, 25100) && g.MllLocked && Near(g.Consistency, 0.56) && g.Warnings.Any(w => w.StartsWith("objetivo alcanzado, pero la consistencia")), "25K objetivo 1.250 con mejor día 700 (56 %): se demora");
		done.BestDayProfit = 500;
		g = LucidGuard.Evaluate(r, done, ny);
		Check(g.Notes.Any(n => n.StartsWith("objetivo alcanzado")) && g.Level == GuardLevel.Ok, "25K objetivo con mejor día 500 (40 %): OK");

		LucidRules fr = LucidRules.Flex(LucidPlan.FlexFondeada25K, 0, 0);
		GuardInput fin = Flat(t1500, 25400, 25400, 25400);
		fin.LastClosingBalance = 25400;
		fin.Exposure = ExposureCalc.Compute(new[] { Pos("MNQ", 12, 21000, 2) }, new[] { Stop("MNQ", true, 20999, 12) });
		g = LucidGuard.Evaluate(fr, fin, ny);
		Check(g.MaxMicros == 10 && g.Alerts.Any(a => a.StartsWith("tamaño 12 micros supera el máximo de 10")), "25K fondeada con 400 de ganancia: máximo 10");
	}

	static void Clock()
	{
		LucidRules r = LucidRules.Flex(LucidPlan.FlexEvaluacion50K, 1200, 40);
		Check(LucidClock.TradingDay(new DateTime(2026, 11, 29, 19, 0, 0)) == new DateTime(2026, 11, 30), "domingo 19:00 ET pertenece al lunes");
		Check(LucidClock.TradingDay(new DateTime(2026, 11, 27, 10, 0, 0)) == new DateTime(2026, 11, 27), "viernes 10:00 ET");
		Check(LucidClock.TradingDay(new DateTime(2026, 11, 26, 18, 0, 0)) == new DateTime(2026, 11, 27), "jueves 18:00 ET pertenece al viernes");
		Func<int, int, int, int, int, bool> win = (y, mo, d, h, mi) => LucidClock.InTradingWindow(new DateTime(y, mo, d, h, mi, 0), r);
		Check(win(2026, 11, 30, 10, 0), "lunes 10:00 dentro");
		Check(LucidClock.InTradingWindow(new DateTime(2026, 11, 30, 16, 44, 59), r), "lunes 16:44:59 dentro");
		Check(!win(2026, 11, 30, 16, 45), "lunes 16:45 fuera");
		Check(!win(2026, 11, 30, 17, 59), "lunes 17:59 fuera");
		Check(win(2026, 11, 30, 18, 0), "lunes 18:00 dentro (día siguiente)");
		Check(!win(2026, 11, 27, 16, 45) && !win(2026, 11, 27, 20, 0), "viernes desde 16:45 fuera");
		Check(!win(2026, 11, 28, 12, 0), "sábado fuera");
		Check(!win(2026, 11, 29, 17, 59) && win(2026, 11, 29, 18, 0), "domingo reabre 18:00");
		Check(LucidClock.FlatDeadlineNy(new DateTime(2026, 11, 30, 19, 0, 0), r) == new DateTime(2026, 12, 1, 16, 45, 0), "plazo flat del día siguiente");
		// Horario de verano: 16:45 ET = 20:45Z (EDT) el 9/3/2026 y 21:45Z (EST) el 6/3/2026
		Check(!LucidClock.InTradingWindow(LucidClock.ToNy(new DateTime(2026, 3, 9, 20, 45, 0, DateTimeKind.Utc), ny), r), "EDT: 20:45Z fuera");
		Check(LucidClock.InTradingWindow(LucidClock.ToNy(new DateTime(2026, 3, 9, 20, 44, 0, DateTimeKind.Utc), ny), r), "EDT: 20:44Z dentro");
		Check(LucidClock.InTradingWindow(LucidClock.ToNy(new DateTime(2026, 3, 6, 21, 44, 0, DateTimeKind.Utc), ny), r), "EST: 21:44Z dentro");
		Check(!LucidClock.InTradingWindow(LucidClock.ToNy(new DateTime(2026, 3, 6, 21, 45, 0, DateTimeKind.Utc), ny), r), "EST: 21:45Z fuera");
	}

	static PositionInfo Pos(string master, int qty, double avg, double pv)
	{
		return new PositionInfo { Key = master + " 12-26", Master = master, Quantity = qty, AveragePrice = avg, PointValue = pv };
	}

	static StopInfo Stop(string master, bool sells, double price, int qty)
	{
		return new StopInfo { Key = master + " 12-26", Sells = sells, StopPrice = price, Quantity = qty };
	}

	static OrderView Ord(string acct, string key, bool sells, double stop, int qty, CoverOrderStatus st, string state, int filled = 0, string oco = "",
		bool isStop = true, bool stopLimit = false, int minute = 0)
	{
		return new OrderView { Account = acct, Key = key, Master = key.Split(' ')[0], Sells = sells, IsStop = isStop, IsStopLimit = stopLimit, IsLimit = !isStop,
			Status = st, StateName = state, Quantity = qty, Filled = filled, StopPrice = stop, Oco = oco, Name = isStop ? "Stop1" : "Target1",
			Time = new DateTime(2026, 11, 30, 10, 41, 5).AddMinutes(minute) };
	}

	// Cobertura verificada por órdenes (MNQLucidGuard 0.3.0): completa, parcial, ausente y no verificable; riesgo contra la cuenta.
	static void Coverage()
	{
		const string A = "Sim101", K = "MNQ 12-26";
		PositionInfo[] two = { Pos("MNQ", 2, 21000, 2) };
		CoverageReport c = CoverageCalc.Evaluate(A, true, two, new[] { Ord(A, K, true, 20975, 1, CoverOrderStatus.Active, "Working") });
		PositionCoverage p = c.Positions[0];
		Check(p.Status == CoverageStatus.Parcial && p.Covered == 1 && p.Uncovered == 1 && Near(p.RiskAtStopUsd, 50) && p.States == "Working",
			"2 micros con stop para 1: PARCIAL, 1 cubierto, riesgo estimado 50 para ese 1");
		LucidRules r50 = LucidRules.Flex(LucidPlan.FlexEvaluacion50K, 1200, 40);
		GuardInput gi = Flat(NyUtc(2026, 11, 30, 11, 0), 50000, 50000, 50000);
		gi.Coverage = c;
		gi.Exposure = ExposureCalc.Compute(two, CoverageCalc.CoveringStops(A, new[] { Ord(A, K, true, 20975, 1, CoverOrderStatus.Active, "Working") }));
		GuardReport g = LucidGuard.Evaluate(r50, gi, ny);
		Check(g.Alerts.Any(a => a == "MNQ largo: stop activo solo para 1 de 2 (1 sin cubrir)") && !g.NewTradeOk
			&& g.NewTradeReason == "la posición abierta no tiene cobertura completa verificada" && g.RiskVerdict.Contains("para 1 de 2"),
			"guardián: alerta de cobertura parcial, otra operación NO y el riesgo dice que es solo para 1 de 2");

		c = CoverageCalc.Evaluate(A, true, two, new[] { Ord(A, K, true, 20975, 2, CoverOrderStatus.Cancelled, "Cancelled") });
		Check(c.Positions[0].Status == CoverageStatus.Ausente && c.Positions[0].Notes.Any(n => n == "último stop CANCELADO (10:41:05): no cubre"),
			"stop cancelado: AUSENTE y lo dice");
		c = CoverageCalc.Evaluate(A, true, two, new[] { Ord(A, K, true, 20975, 2, CoverOrderStatus.Cancelled, "Cancelled"),
			Ord(A, K, true, 20970, 2, CoverOrderStatus.Rejected, "Rejected", minute: 1) });
		Check(c.Positions[0].Status == CoverageStatus.Ausente && c.Positions[0].Notes.Any(n => n.StartsWith("último stop RECHAZADO (10:42:05)")),
			"stop rechazado (el último): AUSENTE y RECHAZADO");
		gi.Coverage = c;
		gi.Exposure = ExposureCalc.Compute(two, new StopInfo[0]);
		g = LucidGuard.Evaluate(r50, gi, ny);
		Check(g.Alerts.Any(a => a == "MNQ largo SIN stop activo: 2 sin cubrir") && g.RiskVerdict == "sin stop activo: riesgo NO acotado", "guardián: sin stop, riesgo no acotado");

		c = CoverageCalc.Evaluate(A, true, two, new[] { Ord("Sim102", K, true, 20975, 2, CoverOrderStatus.Active, "Working") });
		Check(c.OtherAccountOrders == 1 && c.Positions[0].Status == CoverageStatus.Ausente && c.Positions[0].Notes.Any(n => n.Contains("de otra cuenta ignorada")),
			"orden de OTRA cuenta en el mismo contrato: no cubre");

		// 25K y 50K: la misma posición (5 MNQ, stop a 25 puntos = 250) con cobertura completa
		PositionInfo[] five = { Pos("MNQ", 5, 21000, 2) };
		OrderView[] stop5 = { Ord(A, K, true, 20975, 5, CoverOrderStatus.Active, "Working") };
		c = CoverageCalc.Evaluate(A, true, five, stop5);
		Check(c.Positions[0].Status == CoverageStatus.Completa && Near(c.Positions[0].RiskAtStopUsd, 250), "5 MNQ con stop completo: COMPLETA, riesgo estimado 250");
		gi = Flat(NyUtc(2026, 11, 30, 11, 0), 50000, 50000, 50000);
		gi.Coverage = c;
		gi.Exposure = ExposureCalc.Compute(five, CoverageCalc.CoveringStops(A, stop5));
		g = LucidGuard.Evaluate(r50, gi, ny);
		Check(g.Level == GuardLevel.Ok && g.RiskVerdict == "≈ USD 250,00 (estimado) vs previsto 50K USD 250,00: dentro de lo previsto", "50K: cubierta y dentro de lo previsto");
		LucidRules r25 = LucidRules.Flex(LucidPlan.FlexEvaluacion25K, 600, 40);
		GuardInput g25 = Flat(NyUtc(2026, 11, 30, 11, 0), 25000, 25000, 25000);
		g25.RiskPerTrade = 125;
		g25.Coverage = c;
		g25.Exposure = gi.Exposure;
		g = LucidGuard.Evaluate(r25, g25, ny);
		Check(g.RiskVerdict.EndsWith("vs previsto 25K USD 125,00: EXCEDE") && g.Alerts.Any(a => a.StartsWith("riesgo al stop ≈ USD 250,00 (estimado) excede lo previsto para la 25K"))
			&& !g.Alerts.Any(a => a.Contains("SIN stop") || a.Contains("solo para")), "25K: cobertura COMPLETA y riesgo EXCEDE, las dos cosas a la vez");
		g25.RiskPerTrade = 250;
		g = LucidGuard.Evaluate(r25, g25, ny);
		Check(g.Warnings.Any(w => w.StartsWith("configuración: 'Riesgo por operación' USD 250,00 no coincide con lo previsto para la 25K (USD 125,00")),
			"cambio de plan a 25K sin cambiar el riesgo (250): el guardián lo dice");
		Check(Near(r25.PlannedRiskUsd, 125) && Near(r50.PlannedRiskUsd, 250) && r25.AccountSize == "25K" && r50.AccountSize == "50K", "riesgo previsto: 12,5 % del MLL");

		// Transiciones
		c = CoverageCalc.Evaluate(A, true, two, new[] { Ord(A, K, true, 20975, 2, CoverOrderStatus.Pending, "Submitted") });
		Check(c.Positions[0].Status == CoverageStatus.NoVerificable && c.Positions[0].InTransition == 2, "stop recién enviado (Submitted): NO VERIFICABLE");
		c = CoverageCalc.Evaluate(A, true, two, new[] { Ord(A, K, true, 20975, 2, CoverOrderStatus.Cancelling, "CancelPending") });
		Check(c.Positions[0].Status == CoverageStatus.NoVerificable, "stop cancelándose (CancelPending): NO VERIFICABLE");
		c = CoverageCalc.Evaluate(A, true, two, new[] { Ord(A, K, true, 20975, 2, CoverOrderStatus.Unknown, "Unknown") });
		Check(c.Positions[0].Status == CoverageStatus.NoVerificable, "estado desconocido: NO VERIFICABLE");
		c = CoverageCalc.Evaluate(A, true, two, new[] { Ord(A, K, true, 20975, 2, CoverOrderStatus.Active, "Working"), Ord(A, K, true, 20970, 1, CoverOrderStatus.Pending, "Submitted") });
		Check(c.Positions[0].Status == CoverageStatus.Completa && c.Positions[0].Notes.Any(n => n.StartsWith("stop en transición")), "completa con un stop extra en transición: COMPLETA y lo anota");
		c = CoverageCalc.Evaluate(A, true, two, new[] { Ord(A, K, true, 20980, 2, CoverOrderStatus.Changing, "ChangeSubmitted") });
		Check(c.Positions[0].Status == CoverageStatus.Completa && c.Positions[0].Notes.Any(n => n.StartsWith("stop en modificación")), "stop en modificación (trailing): sigue cubriendo y lo avisa");
		gi.Coverage = CoverageCalc.Evaluate(A, true, two, new[] { Ord(A, K, true, 20975, 2, CoverOrderStatus.Pending, "Submitted") });
		g = LucidGuard.Evaluate(r50, gi, ny);
		Check(g.Warnings.Any(w => w.StartsWith("MNQ largo: cobertura NO VERIFICABLE")) && !g.NewTradeOk, "guardián: no verificable es ATENCIÓN y no admite otra operación");
		c = CoverageCalc.Evaluate(A, false, two, stop5);
		Check(!c.Verifiable && c.Positions[0].Status == CoverageStatus.NoVerificable && c.WhyNotVerifiable.StartsWith("cuenta desconectada"), "cuenta desconectada: NO VERIFICABLE");

		// Lado, contrato y cantidad
		c = CoverageCalc.Evaluate(A, true, two, new[] { Ord(A, K, false, 21025, 2, CoverOrderStatus.Active, "Working") });
		Check(c.Positions[0].Status == CoverageStatus.Ausente && c.Positions[0].Notes.Any(n => n.Contains("del mismo lado")), "stop de compra sobre un largo: no protege");
		c = CoverageCalc.Evaluate(A, true, two, new[] { Ord(A, "MNQ 03-27", true, 20975, 2, CoverOrderStatus.Active, "Working") });
		Check(c.Positions[0].Status == CoverageStatus.Ausente && c.Positions[0].Notes.Any(n => n.Contains("en OTRO contrato")), "stop en otro contrato (03-27): no cubre 12-26");
		c = CoverageCalc.Evaluate(A, true, two, new[] { Ord(A, K, true, 20975, 3, CoverOrderStatus.Active, "Working") });
		Check(c.Positions[0].Status == CoverageStatus.Completa && c.Positions[0].ExcessStop == 1 && Near(c.Positions[0].RiskAtStopUsd, 100), "stop por 3 sobre 2: completa, avisa el exceso, riesgo de 2");
		c = CoverageCalc.Evaluate(A, true, new[] { Pos("MNQ", -2, 21000, 2) }, new[] { Ord(A, K, false, 21010, 2, CoverOrderStatus.Active, "Accepted") });
		Check(c.Positions[0].Status == CoverageStatus.Completa && Near(c.Positions[0].RiskAtStopUsd, 40), "corto con stop de compra: completa, riesgo 40");
		c = CoverageCalc.Evaluate(A, true, new[] { Pos("MNQ", 1, 21000, 2) }, new[] { Ord(A, K, true, 20990, 2, CoverOrderStatus.Active, "PartFilled", filled: 1) });
		Check(c.Positions[0].Status == CoverageStatus.Completa && c.Positions[0].Covered == 1, "stop parcialmente ejecutado: cuenta lo pendiente");
		c = CoverageCalc.Evaluate(A, true, two, new[] { Ord(A, K, true, 20975, 2, CoverOrderStatus.Filled, "Filled") });
		Check(c.Positions[0].Status == CoverageStatus.Ausente && c.Positions[0].Notes.Count == 0, "un stop ya ejecutado no cubre ni se reporta como cancelado");
		c = CoverageCalc.Evaluate(A, true, two, new[] { Ord(A, K, true, 21010, 2, CoverOrderStatus.Active, "Working") });
		gi.Coverage = c;
		gi.Exposure = ExposureCalc.Compute(two, CoverageCalc.CoveringStops(A, new[] { Ord(A, K, true, 21010, 2, CoverOrderStatus.Active, "Working") }));
		g = LucidGuard.Evaluate(r50, gi, ny);
		Check(g.RiskVerdict.StartsWith("stop en ganancia, asegura ≈ USD 40,00"), "stop movido a favor: asegura 40");
		// Vínculo observable con la posición
		c = CoverageCalc.Evaluate(A, true, two, new[] { Ord(A, K, true, 20975, 2, CoverOrderStatus.Active, "Working", oco: "X1"),
			Ord(A, K, true, 21050, 2, CoverOrderStatus.Active, "Working", oco: "X1", isStop: false) });
		Check(c.Positions[0].Link == "OCO con un objetivo (bracket)", "stop y objetivo con el mismo OCO: bracket");
		c = CoverageCalc.Evaluate(A, true, two, new[] { Ord(A, K, true, 20975, 2, CoverOrderStatus.Active, "Working", oco: "X1") });
		Check(c.Positions[0].Link == "OCO sin objetivo activo", "OCO sin objetivo activo");
		c = CoverageCalc.Evaluate(A, true, two, new[] { Ord(A, K, true, 20975, 2, CoverOrderStatus.Active, "Working", stopLimit: true) });
		Check(c.Positions[0].Link == "stop suelto (sin OCO)" && c.Positions[0].Notes.Any(n => n.StartsWith("stop límite")), "stop suelto y stop límite");
		// La plantilla elegida no acredita cobertura: sin órdenes, sin cobertura
		c = CoverageCalc.Evaluate(A, true, two, new OrderView[0]);
		Check(c.Positions[0].Status == CoverageStatus.Ausente && c.Overall == CoverageStatus.Ausente, "sin órdenes observables: AUSENTE (elegir una ATM no cuenta)");
		Check(CoverageCalc.Evaluate(A, true, new PositionInfo[0], stop5).Positions.Count == 0, "sin posición: nada que cubrir");
	}

	static void Exposures()
	{
		Exposure e = ExposureCalc.Compute(new[] { Pos("MNQ", 5, 21050.25, 2) }, new[] { Stop("MNQ", true, 21025.25, 5) });
		Check(Near(e.PnlAtStops, -250) && e.MicrosOpen == 5 && e.UnprotectedMicros == 0, "largo 5 MNQ con stop a 25 pts: -250");
		e = ExposureCalc.Compute(new[] { Pos("NQ", -2, 21000, 20) }, new[] { Stop("NQ", false, 21010, 2) });
		Check(Near(e.PnlAtStops, -400) && e.MicrosOpen == 20, "corto 2 NQ con stop a 10 pts: -400 y 20 micros");
		e = ExposureCalc.Compute(new[] { Pos("MNQ", 5, 21050.25, 2) }, new[] { Stop("MNQ", true, 21025.25, 3) });
		Check(e.UnprotectedMicros == 2 && Near(e.PnlAtStops, -150) && e.Positions[0].Protected == 3, "stop parcial: 2 sin cubrir");
		e = ExposureCalc.Compute(new[] { Pos("MNQ", 5, 21050.25, 2) }, new[] { Stop("MNQ", true, 21040, 3), Stop("MNQ", true, 21030, 5) });
		Check(Near(e.PnlAtStops, -202.5) && e.UnprotectedMicros == 0 && Near(e.Positions[0].WorstStop, 21030), "stops de más: se toma el peor primero");
		e = ExposureCalc.Compute(new[] { Pos("MNQ", 5, 21050.25, 2) }, new[] { Stop("MNQ", false, 21025.25, 5), Stop("MES", true, 6000, 5) });
		Check(e.UnprotectedMicros == 5 && Near(e.PnlAtStops, 0), "stop del lado equivocado u otro instrumento: sin cubrir");
		e = ExposureCalc.Compute(new[] { Pos("XYZ", 1, 100, 10) }, new StopInfo[0]);
		Check(e.UnknownInstrument && e.MicrosOpen == 10 && e.UnprotectedMicros == 10, "instrumento desconocido cuenta como mini");
		e = ExposureCalc.Compute(new[] { Pos("MNQ", 5, 21000, 2) }, new[] { Stop("MNQ", true, 21017.75, 5) });
		Check(Near(e.PnlAtStops, 177.5), "stop movido a favor asegura +177,50");
		e = ExposureCalc.Compute(new PositionInfo[0], null);
		Check(e.MicrosOpen == 0 && e.Positions.Count == 0, "sin posiciones");
	}

	// Lo que debería mostrar el panel Compacto (GuardPanel, el mismo texto del indicador) en cada ensayo manual de Sim101.
	// Casos SINTÉTICOS con montos de una 50K recién empezada (saldo 50.000): en Sim101 el renglón "al MLL" depende de su saldo real.
	static void Sim101Expected(bool print)
	{
		const string A = "Sim101", K = "MNQ 12-26";
		LucidRules r50 = LucidRules.Flex(LucidPlan.FlexEvaluacion50K, 1200, 40);
		LucidRules r25 = LucidRules.Flex(LucidPlan.FlexEvaluacion25K, 600, 40);
		DateTime t = NyUtc(2026, 12, 1, 11, 0);
		Func<LucidRules, PositionInfo[], OrderView[], double, string[]> run = (rules, pos, ords, risk) =>
		{
			CoverageReport c = CoverageCalc.Evaluate(A, true, pos, ords);
			GuardInput gi = Flat(t, rules.StartBalance, rules.StartBalance, rules.StartBalance);
			gi.RiskPerTrade = risk;
			gi.Coverage = c;
			gi.Exposure = ExposureCalc.Compute(pos, CoverageCalc.CoveringStops(A, ords));
			GuardReport g = LucidGuard.Evaluate(rules, gi, ny);
			string covered = c.Positions.Count == 0 ? "-" : c.Positions[0].Covered + " de " + c.Positions[0].Abs + " (" + CoverageCalc.StatusText(c.Positions[0].Status) + ")";
			return new[] { GuardPanel.Compact(rules, A, true, g, c, risk, null), covered, g.Alerts.Count > 0 ? string.Join("; ", g.Alerts) : "(ninguna)",
				g.Warnings.Count > 0 ? string.Join("; ", g.Warnings) : "(ninguno)" };
		};
		PositionInfo[] two = { Pos("MNQ", 2, 21000, 2) };
		PositionInfo[] five = { Pos("MNQ", 5, 21000, 2) };
		var cases = new List<KeyValuePair<string, string[]>>();
		// 1) 2 micros con stop para 1 (orden suelta, sin ATM)
		cases.Add(new KeyValuePair<string, string[]>("1) 2 MNQ comprados, stop de venta por 1 (Working)",
			run(r50, two, new[] { Ord(A, K, true, 20975, 1, CoverOrderStatus.Active, "Working") }, 250)));
		// 2) ese stop cancelado
		cases.Add(new KeyValuePair<string, string[]>("2) el stop cancelado",
			run(r50, two, new[] { Ord(A, K, true, 20975, 1, CoverOrderStatus.Cancelled, "Cancelled") }, 250)));
		// 3) un stop rechazado (por ejemplo, un stop de venta por encima del precio)
		cases.Add(new KeyValuePair<string, string[]>("3) stop rechazado",
			run(r50, two, new[] { Ord(A, K, true, 21050, 2, CoverOrderStatus.Rejected, "Rejected") }, 250)));
		// 4) ATM Only50K x2 (stop 62,5 pts = USD 250, objetivo 87,5 pts) mientras el trailing mueve el stop, y después
		string oco = "ATM1";
		cases.Add(new KeyValuePair<string, string[]>("4a) ATM Only50K x2 con stop y objetivo (bracket)",
			run(r50, two, new[] { Ord(A, K, true, 20937.5, 2, CoverOrderStatus.Active, "Working", oco: oco), Ord(A, K, true, 21087.5, 2, CoverOrderStatus.Active, "Working", oco: oco, isStop: false) }, 250)));
		cases.Add(new KeyValuePair<string, string[]>("4b) el trailing está moviendo el stop (ChangeSubmitted)",
			run(r50, two, new[] { Ord(A, K, true, 21000.25, 2, CoverOrderStatus.Changing, "ChangeSubmitted", oco: oco), Ord(A, K, true, 21087.5, 2, CoverOrderStatus.Active, "Working", oco: oco, isStop: false) }, 250)));
		cases.Add(new KeyValuePair<string, string[]>("4c) stop ya movido a entrada + 1 tick (Working)",
			run(r50, two, new[] { Ord(A, K, true, 21000.25, 2, CoverOrderStatus.Active, "Working", oco: oco), Ord(A, K, true, 21087.5, 2, CoverOrderStatus.Active, "Working", oco: oco, isStop: false) }, 250)));
		// 5) Only50K x5 (stop 25 pts = USD 250) y el guardián pasado de 50K a 25K: primero sin cambiar el riesgo, después con 125
		OrderView[] x5 = { Ord(A, K, true, 20975, 5, CoverOrderStatus.Active, "Working", oco: oco), Ord(A, K, true, 21035, 5, CoverOrderStatus.Active, "Working", oco: oco, isStop: false) };
		cases.Add(new KeyValuePair<string, string[]>("5a) Only50K x5, guardián en 50K (riesgo 250)", run(r50, five, x5, 250)));
		cases.Add(new KeyValuePair<string, string[]>("5b) mismo, guardián cambiado a 25K sin tocar el riesgo (250)", run(r25, five, x5, 250)));
		cases.Add(new KeyValuePair<string, string[]>("5c) mismo, guardián en 25K con riesgo 125", run(r25, five, x5, 125)));

		Func<string, string[]> get = k => cases.First(kv => kv.Key.StartsWith(k)).Value;
		Check(get("1)")[1] == "1 de 2 (PARCIAL)" && get("1)")[2] == "MNQ largo: stop activo solo para 1 de 2 (1 sin cubrir)", "Sim101 1: 1 de 2 cubierto, alerta parcial");
		Check(get("2)")[1] == "0 de 2 (AUSENTE)" && get("2)")[0].Contains("último stop CANCELADO") && get("2)")[2] == "MNQ largo SIN stop activo: 2 sin cubrir", "Sim101 2: cancelado = AUSENTE");
		Check(get("3)")[1] == "0 de 2 (AUSENTE)" && get("3)")[0].Contains("último stop RECHAZADO"), "Sim101 3: rechazado = AUSENTE");
		Check(get("4a)")[1] == "2 de 2 (COMPLETA)" && get("4a)")[2] == "(ninguna)" && get("4a)")[0].Contains("OCO con un objetivo (bracket)"), "Sim101 4a: bracket completo");
		Check(get("4b)")[1] == "2 de 2 (COMPLETA)" && get("4b)")[0].Contains("(ChangeSubmitted)") && get("4b)")[0].Contains("stop en modificación"), "Sim101 4b: el trailing no deja la posición sin cubrir");
		Check(get("4c)")[0].Contains("stop en ganancia, asegura ≈ USD 1,00"), "Sim101 4c: stop a entrada + 1 tick asegura 1,00");
		Check(get("5a)")[0].Contains("vs previsto 50K USD 250,00: dentro de lo previsto") && get("5a)")[2] == "(ninguna)", "Sim101 5a: 50K dentro de lo previsto");
		Check(get("5b)")[3].StartsWith("configuración: 'Riesgo por operación' USD 250,00 no coincide con lo previsto para la 25K")
			&& get("5b)")[0].Contains("vs previsto 25K USD 125,00: EXCEDE") && get("5b)")[2].StartsWith("riesgo al stop ≈ USD 250,00 (estimado) excede lo previsto para la 25K (USD 125,00)"),
			"Sim101 5b: cambiar a 25K sin tocar el riesgo compara contra el plan (125) y avisa la configuración");
		Check(get("5c)")[2].StartsWith("riesgo al stop ≈ USD 250,00 (estimado) excede lo previsto para la 25K"), "Sim101 5c: EXCEDE");
		if (!print) return;
		Console.WriteLine("PANEL ESPERADO DEL GUARDIÁN EN CADA ENSAYO DE SIM101 (laboratorio, GuardPanel de src/LucidCore.cs; saldo de una 50K/25K recién empezada)");
		foreach (KeyValuePair<string, string[]> kv in cases)
		{
			Console.WriteLine();
			Console.WriteLine("== " + kv.Key + " | cubierto: " + kv.Value[1] + " | alerta: " + kv.Value[2] + " | aviso: " + kv.Value[3]);
			Console.WriteLine(kv.Value[0]);
		}
	}

	// Panel Compacto del indicador (GuardPanel.Brief): un renglón solo cuando todo está en orden; si no, los cinco renglones (Compact).
	static void BriefPanel()
	{
		const string A = "Sim101", K = "MNQ 12-26";
		LucidRules r = LucidRules.Flex(LucidPlan.FlexEvaluacion50K, 1200, 40);
		Func<DateTime, double, PositionInfo[], OrderView[], bool, string, string[]> run = (utc, balance, pos, ords, connected, err) =>
		{
			CoverageReport c = CoverageCalc.Evaluate(A, connected, pos, ords);
			GuardInput gi = Flat(utc, balance, 50000, 50000);
			gi.Connected = connected;
			gi.Coverage = c;
			gi.Exposure = ExposureCalc.Compute(pos, CoverageCalc.CoveringStops(A, ords));
			GuardReport g = LucidGuard.Evaluate(r, gi, ny);
			return new[] { GuardPanel.Brief(r, A, connected, g, c, 250, err), GuardPanel.Compact(r, A, connected, g, c, 250, err), g.Level.ToString() };
		};
		var none = new PositionInfo[0];
		var noOrders = new OrderView[0];
		DateTime t1500 = NyUtc(2026, 11, 30, 15, 0), t1710 = NyUtc(2026, 11, 30, 17, 10);
		string[] x = run(t1500, 50000, none, noOrders, true, null);
		Check(!x[0].Contains("\n") && x[0].StartsWith(r.Name + " · Sim101 · OK · otra operación SÍ (stop 250) · DLL resta 1.200 · flat 16:45 ET (") && x[1].Split('\n').Length == 5,
			"panel breve: sin posición y en horario, un renglón (el de cinco queda para cuando haga falta)");
		x = run(t1710, 50000, none, noOrders, true, null);
		Check(x[2] == "Ok" && x[0] == r.Name + " · Sim101 · OK · otra operación NO — fuera del horario de Lucid · DLL resta 1.200", "panel breve: fuera de horario y flat, un renglón");
		x = run(t1500, 49100, none, noOrders, true, null);
		Check(x[0] == r.Name + " · Sim101 · OK · otra operación SÍ (stop 250) · DLL resta 300 · flat 16:45 ET (" + x[0].Substring(x[0].LastIndexOf('(') + 1), "panel breve: con pérdida en el día sigue en un renglón si la operación entra");
		x = run(t1500, 48900, none, noOrders, true, null);
		Check(x[0] == x[1] && x[0].Contains("1) Otra operación: NO — "), "panel breve: si en horario no entra otra operación, los cinco renglones");
		PositionInfo[] two = { Pos("MNQ", 2, 21000, 2) };
		x = run(t1500, 50000, two, new[] { Ord(A, K, true, 20937.5, 2, CoverOrderStatus.Active, "Working") }, true, null);
		Check(x[0] == x[1] && x[0].Contains("2) Cobertura: "), "panel breve: con posición, aunque esté cubierta, los cinco renglones");
		x = run(t1500, 50000, none, noOrders, true, "falla de prueba");
		Check(x[0] == x[1] && x[0].Contains("error interno: falla de prueba"), "panel breve: con un error, los cinco renglones y el error");
		// Desconectada y sin nada más que avisar (Sim101 con el Playback activo): un renglón; el de cinco sigue siendo el de Compact.
		x = run(t1500, 50000, none, noOrders, false, null);
		Check(!x[0].Contains("\n") && x[0] == r.Name + " · Sim101 · DESCONECTADA · sin posición · valores congelados" && x[1].Contains("(DESCONECTADA)") && x[2] == "Atencion",
			"panel breve: cuenta desconectada sin posición ni otros avisos, un renglón (Compact sigue con los cinco)");
		{
			CoverageReport c = CoverageCalc.Evaluate(A, false, none, noOrders);
			GuardInput gi = Flat(t1500, 50000, double.NaN, 50000);   // sin saldo de inicio del día: aviso que también sale de la desconexión
			gi.Connected = false;
			gi.Coverage = c;
			GuardReport g = LucidGuard.Evaluate(r, gi, ny);
			Check(GuardPanel.QuietDisconnected(false, g, c, null) && g.Warnings.Count == 2
				&& GuardPanel.Brief(r, A, false, g, c, 250, null, true) == r.Name + " · Sim101 · desconectada (Playback activo) · sin posición",
				"panel breve: desconectada por el Playback, sin saldo de inicio, un renglón que lo dice");
			gi.RiskPerTrade = 125;                                    // aviso de configuración: no es consecuencia de la desconexión
			g = LucidGuard.Evaluate(r, gi, ny);
			Check(!GuardPanel.QuietDisconnected(false, g, c, null) && GuardPanel.Brief(r, A, false, g, c, 125, null, true).Contains("configuración: 'Riesgo por operación'"),
				"panel breve: desconectada con otro aviso, los cinco renglones y el aviso");
		}
		x = run(t1500, 50000, none, noOrders, false, "falla de prueba");
		Check(x[0] == x[1] && x[0].Contains("error interno: falla de prueba"), "panel breve: desconectada con un error, los cinco renglones y el error");
		x = run(t1500, 50000, two, new[] { Ord(A, K, true, 20937.5, 2, CoverOrderStatus.Active, "Working") }, false, null);
		Check(x[0] == x[1] && x[0].Contains("(DESCONECTADA)") && x[0].Contains("2) Cobertura: "), "panel breve: desconectada con posición, los cinco renglones");
		x = run(t1500, 47900, none, noOrders, false, null);
		Check(x[0] == x[1] && x[2] == "Alto" && x[0].Contains("MLL alcanzado"), "panel breve: desconectada con una alerta ALTO, los cinco renglones");
	}

	static GuardInput Flat(DateTime utc, double balance, double dayStart, double maxClose)
	{
		return new GuardInput { Utc = utc, Balance = balance, DayStart = dayStart, MaxClosingBalance = maxClose, RiskPerTrade = 250, SafetyMargin = 20 };
	}

	static void Guard()
	{
		LucidRules r = LucidRules.Flex(LucidPlan.FlexEvaluacion50K, 1200, 40);
		DateTime t1500 = NyUtc(2026, 11, 30, 15, 0);
		Check(t1500 == new DateTime(2026, 11, 30, 20, 0, 0), "15:00 ET = 20:00Z en noviembre");

		GuardReport g = LucidGuard.Evaluate(r, Flat(t1500, 50000, 50000, 50000), ny);
		Check(Near(g.Mll, 48000) && Near(g.DistanceToMll, 2000) && Near(g.DllRemaining, 1200) && Near(g.Room, 1180), "inicio: MLL 48.000, DLL 1.200, margen 1.180");
		Check(g.NewTradeOk && g.Level == GuardLevel.Ok && g.InWindow && Near(g.MinutesToDeadline, 105), "inicio: permitida, OK, 105 min al cierre");

		g = LucidGuard.Evaluate(r, Flat(t1500, 49100, 50000, 50000), ny);
		Check(Near(g.DayPnl, -900) && Near(g.DllRemaining, 300) && Near(g.Room, 280) && g.NewTradeOk, "-900 en el día: margen 280, permitida");
		g = LucidGuard.Evaluate(r, Flat(t1500, 49040, 50000, 50000), ny);
		Check(!g.NewTradeOk && g.Level == GuardLevel.Alto && g.Alerts.Any(a => a.StartsWith("NO ENTRAR") && a.EndsWith("DLL")), "-960 en el día: NO ENTRAR por DLL");
		g = LucidGuard.Evaluate(r, Flat(t1500, 48800, 50000, 50000), ny);
		Check(g.Alerts.Any(a => a.StartsWith("DLL alcanzado")), "DLL alcanzado");

		GuardInput pin = Flat(t1500, 50000, 50000, 50000);
		pin.Unrealized = -50;
		pin.Exposure = ExposureCalc.Compute(new[] { Pos("MNQ", 5, 21050.25, 2) }, new[] { Stop("MNQ", true, 21025.25, 5) });
		g = LucidGuard.Evaluate(r, pin, ny);
		Check(Near(g.Equity, 49950) && Near(g.EquityAtStops, 49750) && Near(g.DistanceToMllAtStops, 1750) && Near(g.DllRemainingAtStops, 950) && Near(g.Room, 930), "posición con stop: cuentas a stop");
		Check(g.HasPosition && g.Level == GuardLevel.Ok, "posición con stop a las 15:00: OK");

		pin.Exposure = ExposureCalc.Compute(new[] { Pos("MNQ", 5, 21050.25, 2) }, new StopInfo[0]);
		g = LucidGuard.Evaluate(r, pin, ny);
		Check(g.Alerts.Any(a => a.Contains("SIN stop")) && double.IsNaN(g.EquityAtStops) && double.IsNaN(g.Room) && !g.NewTradeOk, "posición sin stop: ALTO");

		GuardInput late = Flat(NyUtc(2026, 11, 30, 16, 35), 50000, 50000, 50000);
		late.Exposure = ExposureCalc.Compute(new[] { Pos("MNQ", 5, 21050.25, 2) }, new[] { Stop("MNQ", true, 21025.25, 5) });
		g = LucidGuard.Evaluate(r, late, ny);
		Check(g.Alerts.Any(a => a.StartsWith("cerrar antes de las 16:45")), "16:35 con posición: cerrar");
		g = LucidGuard.Evaluate(r, Flat(NyUtc(2026, 11, 30, 16, 20), 50000, 50000, 50000), ny);
		Check(g.Level == GuardLevel.Atencion && g.Warnings.Any(w => w.StartsWith("cierre obligatorio a las 16:45")), "16:20 sin posición: atención");
		late.Utc = NyUtc(2026, 11, 30, 17, 0);
		g = LucidGuard.Evaluate(r, late, ny);
		Check(!g.InWindow && g.Alerts.Any(a => a.StartsWith("fuera del horario")), "17:00 con posición: fuera de horario");
		g = LucidGuard.Evaluate(r, Flat(NyUtc(2026, 11, 30, 17, 0), 50000, 50000, 50000), ny);
		Check(!g.InWindow && g.Level == GuardLevel.Ok && !g.NewTradeOk, "17:00 sin posición: OK pero sin operar");

		GuardInput big = Flat(t1500, 50000, 50000, 50000);
		big.Exposure = ExposureCalc.Compute(new[] { Pos("MNQ", 50, 21000, 2) }, new[] { Stop("MNQ", true, 20999, 50) });
		g = LucidGuard.Evaluate(r, big, ny);
		Check(g.Alerts.Any(a => a.StartsWith("tamaño 50 micros supera el máximo de 40")), "50 MNQ supera 40 micros");

		g = LucidGuard.Evaluate(r, Flat(t1500, 49600, 49900, 51500), ny);
		Check(Near(g.Mll, 49500) && Near(g.DistanceToMll, 100) && Near(g.Room, 80) && g.Alerts.Any(a => a.StartsWith("NO ENTRAR") && a.EndsWith("MLL")), "MLL arrastrado: NO ENTRAR por MLL");
		g = LucidGuard.Evaluate(r, Flat(t1500, 49500, 49900, 51500), ny);
		Check(g.Alerts.Any(a => a.StartsWith("MLL alcanzado")), "MLL alcanzado");

		g = LucidGuard.Evaluate(r, Flat(t1500, 50000, double.NaN, 50000), ny);
		Check(g.Level == GuardLevel.Atencion && double.IsNaN(g.Room) && !g.NewTradeOk && g.Warnings.Any(w => w.StartsWith("no se conoce el saldo")), "sin saldo de inicio: DLL no controlable");
		LucidRules noDll = LucidRules.Flex(LucidPlan.FlexEvaluacion50K, 0, 40);
		g = LucidGuard.Evaluate(noDll, Flat(t1500, 50000, double.NaN, 50000), ny);
		Check(g.Level == GuardLevel.Ok && Near(g.Room, 1980) && g.NewTradeOk, "sin DLL: margen = distancia al MLL - margen");

		GuardInput pass1 = Flat(t1500, 53100, 53100, 53100);
		pass1.BestDayProfit = 1500;
		g = LucidGuard.Evaluate(r, pass1, ny);
		Check(Near(g.Mll, 50100) && g.MllLocked && Near(g.Consistency, 1500 / 3100.0) && g.Warnings.Any(w => w.StartsWith("objetivo alcanzado, pero la consistencia")), "objetivo con consistencia 48 %: se demora");
		pass1.BestDayProfit = 1000;
		g = LucidGuard.Evaluate(r, pass1, ny);
		Check(g.Notes.Any(n => n.StartsWith("objetivo alcanzado")) && g.Level == GuardLevel.Ok, "objetivo con consistencia 32 %: OK");
		GuardInput today = Flat(t1500, 53100, 51500, 51500);
		today.BestDayProfit = 900;
		g = LucidGuard.Evaluate(r, today, ny);
		Check(Near(g.Consistency, 1600 / 3100.0), "el día en curso cuenta para la consistencia");

		GuardInput hol = Flat(NyUtc(2026, 11, 27, 12, 50), 50000, 50000, 50000);
		hol.Exposure = ExposureCalc.Compute(new[] { Pos("MNQ", 5, 21050.25, 2) }, new[] { Stop("MNQ", true, 21025.25, 5) });
		hol.SessionEndUtc = NyUtc(2026, 11, 27, 13, 0);
		g = LucidGuard.Evaluate(r, hol, ny);
		Check(g.DeadlineNy == new DateTime(2026, 11, 27, 13, 0, 0) && g.Alerts.Any(a => a.StartsWith("cerrar antes de las 13:00")), "cierre anticipado por feriado: plazo 13:00");
		hol.SessionEndUtc = NyUtc(2026, 11, 27, 17, 0);
		g = LucidGuard.Evaluate(r, hol, ny);
		Check(g.DeadlineNy == new DateTime(2026, 11, 27, 16, 45, 0), "sesión que cierra 17:00: plazo 16:45");

		LucidRules fr = LucidRules.Flex(LucidPlan.FlexFondeada50K, 0, 0);
		GuardInput fin = Flat(t1500, 51200, 51200, 51200);
		fin.LastClosingBalance = 51200;
		fin.Exposure = ExposureCalc.Compute(new[] { Pos("MNQ", 35, 21000, 2) }, new[] { Stop("MNQ", true, 20999, 35) });
		g = LucidGuard.Evaluate(fr, fin, ny);
		Check(g.MaxMicros == 30 && g.Alerts.Any(a => a.StartsWith("tamaño 35 micros supera el máximo de 30")), "fondeada con 1.200 de ganancia: máximo 30");
	}

	static void Book()
	{
		ClosingBook b = new ClosingBook();
		b.Set(new DateTime(2026, 11, 23), 50200);
		b.Set(new DateTime(2026, 11, 24), 50100);
		b.Set(new DateTime(2026, 11, 25), 50900);
		b.Set(new DateTime(2026, 11, 27), 51000);
		Check(Near(b.MaxClose(50000), 51000), "mayor cierre");
		Check(Near(b.LastCloseBefore(new DateTime(2026, 11, 27)), 50900) && double.IsNaN(b.LastCloseBefore(new DateTime(2026, 11, 23))), "último cierre anterior");
		int n;
		double best = b.BestDayProfit(50000, false, out n);
		Check(Near(best, 800) && n == 2, "mejor día solo con días consecutivos (falta el jueves)");
		best = b.BestDayProfit(50000, true, out n);
		Check(Near(best, 800) && n == 3, "primer día contra el saldo inicial");
		b.Set(new DateTime(2026, 11, 30), 51500);
		best = b.BestDayProfit(50000, false, out n);
		Check(Near(best, 800) && n == 3, "lunes contra viernes");
		ClosingBook c = ClosingBook.FromCsv(b.ToCsv());
		Check(c.Count == 5 && c.ToCsv() == b.ToCsv(), "CSV ida y vuelta");
		Check(ClosingBook.PreviousWeekday(new DateTime(2026, 11, 30)) == new DateTime(2026, 11, 27), "día hábil anterior al lunes");
	}

	static void Atm()
	{
		AtmPlan p = AtmPlan.Build("Only50K",250, 350, 5, 0.25, 0.5, 0.5, 1, 4);
		Check(p.StopTicks == 100 && p.TargetTicks == 140 && p.TriggerTicks == 70 && p.TrailTicks == 69 && p.FrequencyTicks == 4, "x5: 100/140, mueve a +70 a 69");
		Check(Near(p.RiskUsd, 250) && Near(p.TargetUsd, 350) && Near(p.TriggerUsd, 175) && Near(p.LockedAtTriggerUsd, 2.5) && p.Name == "Only50K x5", "x5: montos");
		p = AtmPlan.Build("Only50K",250, 350, 2, 0.25, 0.5, 0.5, 1, 4);
		Check(p.StopTicks == 250 && p.TargetTicks == 350 && p.TriggerTicks == 175 && p.TrailTicks == 174, "x2: 250/350");
		p = AtmPlan.Build("Only50K",250, 350, 10, 0.25, 0.5, 0.5, 1, 4);
		Check(p.StopTicks == 50 && p.TargetTicks == 70 && p.TriggerTicks == 35 && p.TrailTicks == 34, "x10: 50/70");
		p = AtmPlan.Build("Only50K",250, 350, 4, 0.25, 0.5, 0.5, 1, 4);
		Check(p.StopTicks == 125 && p.TargetTicks == 175 && p.TriggerTicks == 87, "x4: el disparador se redondea hacia abajo");
		p = AtmPlan.Build("Only50K",250, 350, 3, 0.25, 0.5, 0.5, 1, 4);
		Check(p.StopTicks == 166 && Near(p.RiskUsd, 249) && p.TargetTicks == 233 && Near(p.TargetUsd, 349.5), "x3: riesgo nunca mayor al pedido");

		LucidRules r = LucidRules.Flex(LucidPlan.FlexEvaluacion50K, 1200, 40);
		Check(AtmPlan.Build("A", 250, 350, 5, 0.25, 0.5, 0.5, 1, 4).Check(r, 20, 1).Count == 0, "x5 cumple en evaluación");
		Check(AtmPlan.Build("A", 250, 350, 50, 0.25, 0.5, 0.5, 1, 4).Check(r, 20, 1).Any(s => s.Contains("supera el máximo")), "x50 supera 40 micros");
		Check(AtmPlan.Build("A", 1200, 1500, 5, 0.25, 0.5, 0.5, 1, 4).Check(r, 20, 1).Any(s => s.Contains("DLL")), "stop de 1.200 + margen supera el DLL");
		List<string> nq = AtmPlan.Build("A", 250, 350, 5, 0.25, 0.5, 0.5, 1, 4).Check(r, 20, 10);
		Check(nq.Any(s => s.Contains("DLL")) && nq.Any(s => s.Contains("MLL")), "la misma plantilla en NQ viola DLL y MLL");
		LucidRules fr = LucidRules.Flex(LucidPlan.FlexFondeada50K, 0, 0);
		Check(AtmPlan.Build("A", 250, 350, 25, 0.25, 0.5, 0.5, 1, 4).Check(fr, 20, 1).Any(s => s.Contains("escalado inicial")), "fondeada: x25 supera el escalado inicial");
		LucidRules r25 = LucidRules.Flex(LucidPlan.FlexEvaluacion25K, 0, 40);
		Check(AtmPlan.Build("A", 250, 350, 10, 0.25, 0.5, 0.5, 1, 4).Check(r25, 20, 1).Count == 0, "25K evaluación: x10 cumple");
		p = AtmPlan.Build("Only25K", 125, 175, 1, 0.25, 0.5, 0.5, 1, 4);
		Check(p.Name == "Only25K x1" && p.StopTicks == 250 && p.TargetTicks == 350 && p.TriggerTicks == 175 && p.TrailTicks == 174 && Near(p.RiskUsd, 125) && Near(p.TargetUsd, 175), "Only25K x1: 250/350 ticks = 125/175");
		p = AtmPlan.Build("Only25K", 125, 175, 2, 0.25, 0.5, 0.5, 1, 4);
		Check(p.StopTicks == 125 && p.TargetTicks == 175 && p.TriggerTicks == 87 && p.TrailTicks == 86 && Near(p.RiskUsd, 125) && Near(p.TargetUsd, 175), "Only25K x2: 125/175 ticks");
		p = AtmPlan.Build("Only25K", 125, 175, 5, 0.25, 0.5, 0.5, 1, 4);
		Check(p.StopTicks == 50 && p.TargetTicks == 70 && p.TriggerTicks == 35 && p.TrailTicks == 34 && p.Check(r25, 20, 1).Count == 0, "Only25K x5: 50/70 ticks, cumple 25K");
		Check(AtmPlan.Build("A", 250, 350, 25, 0.25, 0.5, 0.5, 1, 4).Check(r25, 20, 1).Any(s => s.Contains("supera el máximo de 20")), "25K evaluación: x25 supera 20 micros");
		Check(AtmPlan.Build("A", 250, 350, 5, 0.25, 0.5, 0.5, 1, 4).Check(r25, 20, 10).Any(s => s.Contains("MLL")), "25K: la plantilla x5 en NQ (2.500) alcanza el MLL");
		LucidRules f25 = LucidRules.Flex(LucidPlan.FlexFondeada25K, 0, 0);
		Check(AtmPlan.Build("A", 250, 350, 10, 0.25, 0.5, 0.5, 1, 4).Check(f25, 20, 1).Count == 0, "25K fondeada: x10 cumple el escalado inicial");
		Check(AtmPlan.Build("A", 250, 350, 15, 0.25, 0.5, 0.5, 1, 4).Check(f25, 20, 1).Any(s => s.Contains("escalado inicial")), "25K fondeada: x15 supera el escalado inicial (10)");

		bool threw = false;
		try { AtmPlan.Build("A", 250, 350, 5, 0.25, 0.5, 0.5, 70, 4); } catch (ArgumentException) { threw = true; }
		Check(threw, "colchón >= disparador: error");
		threw = false;
		try { AtmPlan.Build("A", 0.4, 350, 1, 0.25, 0.5, 0.5, 1, 4); } catch (ArgumentException) { threw = true; }
		Check(threw, "riesgo menor a 1 tick: error");
		threw = false;
		try { AtmPlan.Build("A", 250, 350, 5, 0.25, 0.5, 1.0, 1, 4); } catch (ArgumentException) { threw = true; }
		Check(threw, "fracción 1,0: error");
	}
}
