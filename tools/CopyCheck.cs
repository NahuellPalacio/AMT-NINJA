// CopyCheck - pruebas del núcleo del copiador (src\CopyCore.cs: CopyRules, CopyEngine) con escenarios SINTÉTICOS.
// Uso: CopyCheck.exe   (código de salida: 0 = todo bien, 1 = fallas)
// Cada escenario arma lo que se ve de la principal y de la copia tick por tick (sin NinjaTrader) y controla lo que decide el núcleo:
// tamaño, espera del stop, cuándo copia y cuándo no, el espejo del stop y del objetivo, el cierre espejo y sus esperas.

using System;
using System.Collections.Generic;
using MnqAmt.Copy;

public static class CopyCheck
{
	private static int ok, bad;
	private static readonly List<string> fails = new List<string>();
	private static readonly DateTime T0 = new DateTime(2026, 12, 21, 15, 0, 0, DateTimeKind.Utc);

	private static void Check(bool cond, string name)
	{
		if (cond) ok++;
		else { bad++; fails.Add(name); }
	}

	private static CopyConfig Cfg25() { return new CopyConfig { RiskUsd = 125, LeaderRiskUsd = 250, MaxQty = 20 }; }

	private static CopyLeaderView Flat() { return new CopyLeaderView { Known = true }; }

	private static CopyLeaderView Pos(int qty, long avg, long stop, long target)
	{
		CopyLeaderView v = new CopyLeaderView { Known = true, Qty = qty, AvgTicks = avg };
		if (stop > 0) { v.Stops = 1; v.StopTicks = stop; }
		if (target > 0) { v.Targets = 1; v.TargetTicks = target; }
		return v;
	}

	private static DateTime At(double s) { return T0.AddSeconds(s); }

	private static bool Step(CopyEngine e, double s, CopyLeaderView l, int copyQty, long px, out CopySizing enter)
	{
		return e.Step(At(s), l, copyQty, px, double.NaN, Cfg25(), out enter);
	}

	private static bool Step(CopyEngine e, double s, CopyLeaderView l, int copyQty, long px)
	{
		CopySizing x;
		return Step(e, s, l, copyQty, px, out x);
	}

	public static int Main(string[] args)
	{
		Sizing();
		ForeignNames();
		Accounts();
		FullCopyLong();
		FullCopyShort();
		NoStop();
		NotCopied();
		CopyEndsAlone();
		Reversal();
		Unknown();
		Settle();
		Closing();
		StopFillInstant();
		Console.WriteLine("CopyCheck: " + ok + " ok, " + bad + " fallas");
		foreach (string f in fails) Console.WriteLine("  FALLA: " + f);
		return bad == 0 ? 0 : 1;
	}

	private static void Sizing()
	{
		CopyConfig c = Cfg25();
		// Las plantillas del usuario: 50K x2 (250 ticks), x5 (100), x10 (50) -> 25K.
		CopySizing s = CopyRules.Size(2, 250, 350, c, double.NaN);
		Check(s.Qty == 1 && Math.Abs(s.RiskUsd - 125) < 1e-9 && Math.Abs(s.RewardUsd - 175) < 1e-9, "50K x2 -> 25K x1, 125/175");
		s = CopyRules.Size(5, 100, 140, c, double.NaN);
		Check(s.Qty == 2 && Math.Abs(s.RiskUsd - 100) < 1e-9 && Math.Abs(s.RewardUsd - 140) < 1e-9, "50K x5 -> 25K x2, 100/140 (hacia abajo)");
		s = CopyRules.Size(10, 50, 70, c, double.NaN);
		Check(s.Qty == 5 && Math.Abs(s.RiskUsd - 125) < 1e-9, "50K x10 -> 25K x5, 125");
		// Un contrato de la principal con stop de 250 ticks: la proporción da 0,5 -> no se copia.
		s = CopyRules.Size(1, 250, 0, c, double.NaN);
		Check(s.Qty == 0 && s.Why.Contains("proporción"), "principal x1 a 250 ticks: no llega a 1 contrato por proporción");
		// Stop muy ancho: 1 contrato arriesga más que la cuenta.
		s = CopyRules.Size(4, 300, 0, c, double.NaN);
		Check(s.Qty == 0 && s.Why.Contains("arriesga"), "stop de 300 ticks: 1 contrato arriesga 150 > 125");
		// Tope por máximo de contratos.
		s = CopyRules.Size(100, 2, 0, c, double.NaN);
		Check(s.Qty == 20 && s.Limit.Contains("máximo"), "tope del máximo de 20");
		// Margen: 400 de margen, 50K copia de 50K x5 (100 ticks): por riesgo 5, por margen floor(400/1,2/50) = 6 -> 5; con 250 -> 4.
		CopyConfig c50 = new CopyConfig { RiskUsd = 250, LeaderRiskUsd = 250, MaxQty = 40 };
		Check(CopyRules.Size(5, 100, 0, c50, 400).Qty == 5, "margen 400: no limita (5)");
		s = CopyRules.Size(5, 100, 0, c50, 250);
		Check(s.Qty == 4 && s.Limit.Contains("margen"), "margen 250: limita a 4");
		s = CopyRules.Size(2, 250, 0, c, 130);
		Check(s.Qty == 0 && s.Why.Contains("margen"), "margen 130 con 1 contrato de 125 (+20 %): no se copia");
		Check(CopyRules.Size(2, 0, 0, c, double.NaN).Qty == 0, "distancia 0: no se copia");
		// Copia de una 25K a una 50K: proporción 2 (Only25K x1 -> 2 contratos a 250 ticks = Only50K x2).
		CopyConfig up = new CopyConfig { RiskUsd = 250, LeaderRiskUsd = 125, MaxQty = 40 };
		Check(CopyRules.Size(1, 250, 0, up, double.NaN).Qty == 2, "25K x1 (250 ticks) -> 50K x2");
		Check(CopyRules.Size(2, 125, 0, up, double.NaN).Qty == 4, "25K x2 (125 ticks) -> 50K x4");
	}

	private static void ForeignNames()
	{
		Check(CopyRules.IsForeignName("Stop bot") && CopyRules.IsForeignName("Objetivo bot"), "salidas del bot");
		Check(CopyRules.IsForeignName("E2_C_20261221") && CopyRules.IsForeignName("E2N_V_20261221") && CopyRules.IsForeignName("H2_V_20260101"), "entradas del bot");
		Check(CopyRules.IsForeignName("Copia stop") && CopyRules.IsForeignName("Copia entrada"), "órdenes de otro copiador");
		Check(!CopyRules.IsForeignName("Entry") && !CopyRules.IsForeignName("Stop1") && !CopyRules.IsForeignName("Target1") && !CopyRules.IsForeignName(""), "ATM manual no es ajena");
		Check(!CopyRules.IsForeignName("E2_X_20261221") && !CopyRules.IsForeignName("E2_C_2026122") && !CopyRules.IsForeignName("H2_C_2026122a"), "nombres parecidos no son del bot");
	}

	private static void Accounts()
	{
		Check(CopyRules.AccountCheck(CopyAccountSize.Cuenta25K, 25300, 24100) == null, "25K con margen 1.200 ok");
		Check(CopyRules.AccountCheck(CopyAccountSize.Cuenta25K, 25300, 0) != null, "sin límite cargado");
		Check(CopyRules.AccountCheck(CopyAccountSize.Cuenta25K, 25300, 25300) != null, "saldo en el límite");
		Check(CopyRules.AccountCheck(CopyAccountSize.Cuenta50K, 25300, 24100) != null, "50K con saldo de 25K");
		Check(CopyRules.AccountCheck(CopyAccountSize.Cuenta25K, 25300, 1000) != null, "límite cargado como distancia (margen enorme)");
		Check(CopyRules.AccountCheck(CopyAccountSize.Cuenta25K, double.NaN, 24000) != null, "saldo ilegible");
	}

	/// <summary>Compra copiada de punta a punta: espera del stop, entrada, espejo del stop y del objetivo, cierre espejo.</summary>
	private static void FullCopyLong()
	{
		CopyEngine e = new CopyEngine();
		CopySizing s;
		Check(!Step(e, 0, Flat(), 0, 4000), "arranque sin posición");
		Check(e.State == CopyState.Idle, "arranca esperando");
		// La principal compra 2 a 4000 (ticks); el stop todavía no está.
		Check(!Step(e, 1, Pos(2, 4000, 0, 0), 0, 4001), "sin stop no copia");
		Check(e.State == CopyState.WaitingStop, "esperando el stop");
		// Aparece el stop y el objetivo (Only50K x2: 250 / 350 ticks), pero la posición cambió hace menos de 0,3 s.
		Check(!Step(e, 1.1, Pos(2, 4000, 3750, 4350), 0, 4001), "posición recién cambiada: espera 0,3 s");
		Check(Step(e, 1.5, Pos(2, 4000, 3750, 4350), 0, 4002, out s), "con stop y quieta: copia");
		Check(s != null && s.Qty == 1 && e.Dir == 1 && e.Stop == 3750 && e.Target == 4350 && e.State == CopyState.Entering, "copia x1 con los precios de la principal");
		e.EntryResult(1, "");
		Check(e.State == CopyState.Open && e.Qty == 1, "copia abierta x1");
		// La principal mueve el stop y el objetivo: la copia los sigue.
		Step(e, 2, Pos(2, 4000, 3900, 4350), 1, 4100);
		Check(e.Stop == 3900 && e.Target == 4350, "stop movido 3750 -> 3900");
		Step(e, 3, Pos(2, 4000, 3900, 4500), 1, 4200);
		Check(e.Target == 4500, "objetivo movido 4350 -> 4500");
		// La principal queda sin stop: la copia conserva el suyo; el aviso, recién si dura 2 s (0.1.1).
		e.TakeNotes();
		Step(e, 4, Pos(2, 4000, 0, 4500), 1, 4200);
		Check(e.Stop == 3900 && e.State == CopyState.Open, "principal sin stop: la copia conserva 3900");
		bool early = false;
		foreach (CopyNote n in e.TakeNotes()) if (n.Warn) early = true;
		Check(!early, "principal sin stop hace 0 s: todavía sin aviso");
		Step(e, 6.1, Pos(2, 4000, 0, 4500), 1, 4200);
		bool warned = false;
		foreach (CopyNote n in e.TakeNotes()) if (n.Warn && n.Text.Contains("sin stop")) warned = true;
		Check(warned, "principal sin stop hace 2,1 s: aviso");
		// La principal cierra a mano; la copia sigue abierta: a los 2 s se pide el cierre.
		Step(e, 10, Flat(), 1, 4210);
		Check(e.State == CopyState.Open && !e.WantFlat, "cierre espejo espera 2 s (1.º tick)");
		Step(e, 11.5, Flat(), 1, 4210);
		Check(e.State == CopyState.Open, "todavía no (1,5 s)");
		Step(e, 12.1, Flat(), 1, 4210);
		Check(e.State == CopyState.Closing && e.WantFlat, "a los 2 s: cerrar la copia");
		Step(e, 12.5, Flat(), 0, 4210);
		Check(e.State == CopyState.Idle && !e.WantFlat, "copia cerrada: vuelve a esperar");
		Check(e.Copies == 1, "una copia");
	}

	/// <summary>Venta: 50K x5 (100 / 140 ticks) -> 25K x2, stop arriba, objetivo abajo.</summary>
	private static void FullCopyShort()
	{
		CopyEngine e = new CopyEngine();
		CopySizing s;
		Step(e, 0, Flat(), 0, 8000);
		Step(e, 1, Pos(-5, 8000, 8100, 7860), 0, 7999);
		Check(e.State == CopyState.WaitingStop, "venta: espera 0,3 s");
		Check(Step(e, 1.4, Pos(-5, 8000, 8100, 7860), 0, 7999, out s) && s.Qty == 2 && e.Dir == -1 && e.Stop == 8100 && e.Target == 7860, "venta x2 con stop 8100 y objetivo 7860");
		e.EntryResult(2, "");
		// El stop de la principal se ejecuta y el de la copia también (mismo precio): sin cierre espejo.
		Step(e, 5, Flat(), 0, 8100);
		Check(e.State == CopyState.Open, "las dos sin posición: espera 2 s");
		Step(e, 7.1, Flat(), 0, 8101);
		Check(e.State == CopyState.Idle && !e.WantFlat, "las dos salieron por el stop: sin cierre espejo");
	}

	private static void NoStop()
	{
		CopyEngine e = new CopyEngine();
		Step(e, 0, Flat(), 0, 4000);
		Step(e, 1, Pos(2, 4000, 0, 4350), 0, 4000);
		Step(e, 3.9, Pos(2, 4000, 0, 4350), 0, 4000);
		Check(e.State == CopyState.WaitingStop, "sin stop a los 2,9 s: sigue esperando");
		Step(e, 4.1, Pos(2, 4000, 0, 4350), 0, 4000);
		Check(e.State == CopyState.Skipped, "sin stop a los 3 s: no se copia");
		Check(!Step(e, 5, Pos(2, 4000, 3750, 4350), 0, 4000), "el stop llega tarde: igual no se copia");
		Step(e, 6, Flat(), 0, 4000);
		Check(e.State == CopyState.Idle, "la principal cierra: vuelve a esperar");
		// Cierra antes de tener stop.
		Step(e, 7, Pos(2, 4000, 0, 0), 0, 4000);
		Step(e, 7.5, Flat(), 0, 4000);
		Check(e.State == CopyState.Idle && e.Copies == 0, "cerró antes del stop: nada que copiar");
	}

	private static void NotCopied()
	{
		// Operación del bot en la principal.
		CopyEngine e = new CopyEngine();
		Step(e, 0, Flat(), 0, 4000);
		CopyLeaderView bot = Pos(2, 4000, 3750, 4350);
		bot.Foreign = true;
		Check(!Step(e, 1, bot, 0, 4000) && !Step(e, 2, bot, 0, 4000) && e.State == CopyState.Skipped, "operación del bot: no se copia");
		// La cuenta copia ya tiene una posición.
		e = new CopyEngine();
		Step(e, 0, Flat(), 0, 4000);
		Check(!Step(e, 1, Pos(2, 4000, 3750, 4350), 1, 4000) && e.State == CopyState.Skipped, "copia con posición: no se copia");
		// La principal ya estaba en posición al encender.
		e = new CopyEngine();
		Step(e, 0, Pos(2, 4000, 3750, 4350), 0, 4000);
		Check(e.State == CopyState.Skipped && !Step(e, 1, Pos(2, 4000, 3750, 4350), 0, 4000), "ya estaba en posición: no se copia");
		Step(e, 2, Flat(), 0, 4000);
		CopySizing s;
		Step(e, 3, Pos(2, 4000, 3750, 4350), 0, 4000);
		Check(Step(e, 3.5, Pos(2, 4000, 3750, 4350), 0, 4000, out s) && s.Qty == 1, "la siguiente sí se copia");
		// El precio ya está en el stop de la principal.
		e = new CopyEngine();
		Step(e, 0, Flat(), 0, 4000);
		Step(e, 1, Pos(2, 4000, 3750, 4350), 0, 3750);
		Check(!Step(e, 1.5, Pos(2, 4000, 3750, 4350), 0, 3750) && e.State == CopyState.Skipped, "precio en el stop: no se copia");
		// Stop del lado equivocado (arriba de la entrada en una compra).
		e = new CopyEngine();
		Step(e, 0, Flat(), 0, 4000);
		Step(e, 1, Pos(2, 4000, 4010, 0), 0, 4005);
		Check(!Step(e, 1.5, Pos(2, 4000, 4010, 0), 0, 4005) && e.State == CopyState.Skipped, "stop del lado de la ganancia: no se copia");
		// Stops en precios distintos.
		e = new CopyEngine();
		Step(e, 0, Flat(), 0, 4000);
		CopyLeaderView two = Pos(2, 4000, 3750, 4350);
		two.Stops = 2;
		Step(e, 1, two, 0, 4000);
		Check(!Step(e, 1.5, two, 0, 4000) && e.State == CopyState.Skipped, "dos stops en precios distintos: no se copia");
		// Tamaño 0 (principal x1 con stop de 250 ticks -> 25K: 0,5).
		e = new CopyEngine();
		Step(e, 0, Flat(), 0, 4000);
		Step(e, 1, Pos(1, 4000, 3750, 4350), 0, 4000);
		Check(!Step(e, 1.5, Pos(1, 4000, 3750, 4350), 0, 4000) && e.State == CopyState.Skipped, "tamaño 0: no se copia");
		// Entrada rechazada.
		e = new CopyEngine();
		Step(e, 0, Flat(), 0, 4000);
		Step(e, 1, Pos(2, 4000, 3750, 4350), 0, 4000);
		Step(e, 1.5, Pos(2, 4000, 3750, 4350), 0, 4000);
		e.EntryResult(0, "rechazada");
		Check(e.State == CopyState.Skipped && e.Stop == 0, "entrada rechazada: no se copia esta operación");
		// Observar: EntryResult(0, ..., false) sin aviso fuerte.
		e = new CopyEngine();
		Step(e, 0, Flat(), 0, 4000);
		Step(e, 1, Pos(2, 4000, 3750, 4350), 0, 4000);
		Step(e, 1.5, Pos(2, 4000, 3750, 4350), 0, 4000);
		e.TakeNotes();
		e.EntryResult(0, "modo Observar", false);
		bool anyWarn = false;
		foreach (CopyNote n in e.TakeNotes()) if (n.Warn) anyWarn = true;
		Check(!anyWarn && e.State == CopyState.Skipped, "Observar: sin aviso fuerte");
	}

	/// <summary>La copia sale sola (su stop) o se cierra a mano mientras la principal sigue: no se vuelve a abrir.</summary>
	private static void CopyEndsAlone()
	{
		CopyEngine e = new CopyEngine();
		Step(e, 0, Flat(), 0, 4000);
		Step(e, 1, Pos(2, 4000, 3750, 4350), 0, 4000);
		Step(e, 1.5, Pos(2, 4000, 3750, 4350), 0, 4000);
		e.EntryResult(1, "");
		Step(e, 3, Pos(2, 4000, 3750, 4350), 0, 3900);
		Check(e.State == CopyState.Open, "copia sin posición: espera 2 s");
		Step(e, 4, Pos(2, 4000, 3750, 4350), 1, 3900);
		Check(e.State == CopyState.Open, "vuelve la posición (era el instante de la ejecución): sigue");
		Step(e, 5, Pos(2, 4000, 3750, 4350), 0, 3900);
		Step(e, 7.1, Pos(2, 4000, 3750, 4350), 0, 3900);
		Check(e.State == CopyState.Skipped && e.Stop == 0, "copia cerrada a mano: no se vuelve a abrir");
		Check(!Step(e, 8, Pos(2, 4000, 3750, 4350), 0, 3900), "sin nueva entrada mientras la principal sigue");
		Step(e, 9, Flat(), 0, 3900);
		Check(e.State == CopyState.Idle, "la principal cierra: vuelve a esperar");
	}

	private static void Reversal()
	{
		CopyEngine e = new CopyEngine();
		Step(e, 0, Flat(), 0, 4000);
		Step(e, 1, Pos(2, 4000, 3750, 4350), 0, 4000);
		Step(e, 1.5, Pos(2, 4000, 3750, 4350), 0, 4000);
		e.EntryResult(1, "");
		Step(e, 3, Pos(-2, 4050, 4300, 3700), 1, 4050);
		Step(e, 5.1, Pos(-2, 4050, 4300, 3700), 1, 4050);
		Check(e.State == CopyState.Closing && e.WantFlat, "la principal da vuelta: se cierra la copia");
		Step(e, 6, Pos(-2, 4050, 4300, 3700), 0, 4050);
		Check(e.State == CopyState.Skipped, "lo nuevo no se copia");
		Step(e, 7, Flat(), 0, 4050);
		Check(e.State == CopyState.Idle, "y después vuelve a esperar");
		// Cierre parcial de la principal: aviso, la copia sigue entera.
		e = new CopyEngine();
		Step(e, 0, Flat(), 0, 4000);
		Step(e, 1, Pos(10, 4000, 3950, 4070), 0, 4000);
		Step(e, 1.5, Pos(10, 4000, 3950, 4070), 0, 4000);
		e.EntryResult(5, "");
		e.TakeNotes();
		Step(e, 2, Pos(5, 4000, 3950, 4070), 5, 4010);
		bool part = false;
		foreach (CopyNote n in e.TakeNotes()) if (n.Warn) part = true;
		Check(!part && e.State == CopyState.Open, "cierre parcial recién: todavía sin aviso");
		Step(e, 4.1, Pos(5, 4000, 3950, 4070), 5, 4010);
		foreach (CopyNote n in e.TakeNotes()) if (n.Warn && n.Text.Contains("parte")) part = true;
		Check(part && e.State == CopyState.Open && !e.WantFlat, "cierre parcial que dura 2 s: aviso, la copia no cierra");
	}

	private static void Unknown()
	{
		CopyEngine e = new CopyEngine();
		Step(e, 0, Flat(), 0, 4000);
		Step(e, 1, Pos(2, 4000, 0, 0), 0, 4000);
		Step(e, 1.5, new CopyLeaderView { Known = false, Problem = "principal desconectada" }, 0, 4000);
		Check(e.State == CopyState.Skipped, "principal ilegible mientras espera el stop: no se copia");
		e = new CopyEngine();
		Step(e, 0, Flat(), 0, 4000);
		Step(e, 1, Pos(2, 4000, 3750, 4350), 0, 4000);
		Step(e, 1.5, Pos(2, 4000, 3750, 4350), 0, 4000);
		e.EntryResult(1, "");
		Step(e, 3, new CopyLeaderView { Known = false, Problem = "principal desconectada" }, 1, 4000);
		Step(e, 9, new CopyLeaderView { Known = false, Problem = "principal desconectada" }, 1, 4000);
		Check(e.State == CopyState.Open && !e.WantFlat && e.Stop == 3750, "principal ilegible con la copia abierta: sigue con su stop, no cierra");
	}

	private static void Settle()
	{
		// La principal se llena en partes (1 y después 2) y la ATM pone un stop por ejecución en el mismo precio.
		CopyEngine e = new CopyEngine();
		CopySizing s;
		Step(e, 0, Flat(), 0, 4000);
		Check(!Step(e, 1, Pos(1, 4000, 3750, 4350), 0, 4000), "primera ejecución (x1) con stop: espera");
		Check(!Step(e, 1.1, Pos(2, 4000, 3750, 4350), 0, 4000), "segunda ejecución (x2): espera de nuevo");
		Check(!Step(e, 1.3, Pos(2, 4000, 3750, 4350), 0, 4000), "0,2 s quieta: todavía no");
		Check(Step(e, 1.45, Pos(2, 4000, 3750, 4350), 0, 4000, out s) && s.Qty == 1, "0,35 s quieta con x2: copia x1 (no se perdió por el x1 de la primera ejecución)");
	}

	/// <summary>0.1.1 — lo que pasó en el ensayo del 21/12 a las 16:20:34: salta el stop de la principal (venta x5); por un instante la
	/// principal ya no tiene stop ni objetivo pero todavía figura la posición (en partes: x5, x2), después queda sin posición; el stop de
	/// la copia se ejecuta 0,09 s después. No tiene que haber ningún aviso fuerte.</summary>
	private static void StopFillInstant()
	{
		CopyEngine e = new CopyEngine();
		Step(e, 0, Flat(), 0, 8000);
		Step(e, 1, Pos(-5, 8000, 8100, 7860), 0, 8000);
		Step(e, 1.5, Pos(-5, 8000, 8100, 7860), 0, 8000);
		e.EntryResult(2, "");
		e.TakeNotes();
		Step(e, 300.000, Pos(-5, 8000, 0, 0), -2, 8100);
		Step(e, 300.010, Pos(-2, 8000, 0, 0), -2, 8100);
		Step(e, 300.074, Flat(), -2, 8100);
		Step(e, 300.165, Flat(), 0, 8100);
		Step(e, 302.3, Flat(), 0, 8100);
		bool anyWarn = false;
		foreach (CopyNote n in e.TakeNotes()) if (n.Warn) anyWarn = true;
		Check(!anyWarn && e.State == CopyState.Idle && !e.WantFlat, "salta el stop de la principal: sin avisos falsos, la copia sale por su stop, sin cierre espejo");
	}

	private static void Closing()
	{
		CopyEngine e = new CopyEngine();
		Step(e, 0, Flat(), 0, 4000);
		Step(e, 1, Pos(2, 4000, 3750, 4350), 0, 4000);
		Step(e, 1.5, Pos(2, 4000, 3750, 4350), 0, 4000);
		e.EntryResult(1, "");
		Step(e, 3, Flat(), 1, 4000);
		Step(e, 5.1, Flat(), 1, 4000);
		Check(e.State == CopyState.Closing, "cerrando");
		e.TakeNotes();
		Step(e, 14, Flat(), 1, 4000);
		bool none = true;
		foreach (CopyNote n in e.TakeNotes()) if (n.Warn) none = false;
		Check(none, "a los 8,9 s todavía sin aviso");
		Step(e, 15.2, Flat(), 1, 4000);
		bool warned = false;
		foreach (CopyNote n in e.TakeNotes()) if (n.Warn && n.Text.Contains("sigue abierta")) warned = true;
		Check(warned && e.State == CopyState.Closing, "a los 10 s sin cerrar: aviso");
		// Stop rechazado: ForceFlat.
		e = new CopyEngine();
		Step(e, 0, Flat(), 0, 4000);
		Step(e, 1, Pos(2, 4000, 3750, 4350), 0, 4000);
		Step(e, 1.5, Pos(2, 4000, 3750, 4350), 0, 4000);
		e.EntryResult(1, "");
		e.ForceFlat(At(2), "stop rechazado");
		Check(e.State == CopyState.Closing && e.WantFlat, "stop rechazado: cerrar la copia");
	}
}
