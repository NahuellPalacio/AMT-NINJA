// BotCheck - pruebas del núcleo del bot H2 (src\BotCore.cs) con datos SINTÉTICOS.
// Uso:
//   BotCheck.exe                    pruebas internas (plantillas, elección, movimiento del stop, salida emulada, orden simulada,
//                                   50K simulada, cuentas)
//   BotCheck.exe cuenta <carpeta>   lee <carpeta>\cuenta.csv (bot_contraste.py --generar-cuenta) y escribe obtenido_cuenta.csv
//                                   con BotLucidSim, para compararlo con backtest_lucid.run_account.
//   BotCheck.exe e2 <carpeta>       lee <carpeta>\e2_casos.csv (bot_contraste.py --generar-e2) y escribe e2_obtenido.csv con el
//                                   detector de E2S y la posición simulada a mercado, para compararlo con tools/candidatos.py.
//   BotCheck.exe trail <carpeta>    lee <carpeta>\caminos.csv (lo escribe tools/bot_contraste.py --generar-trail) y escribe
//                                   <carpeta>\obtenido.csv con la salida emulada de cada camino, para compararla con simulate_atm.
// Código de salida: 0 = todo bien, 1 = fallas, 2 = uso.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using MnqAmt.Bot;

public static class BotCheck
{
	private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
	private const double TickValue = 0.5;   // MNQ: USD 0,50 por tick
	private static int ok, bad;
	private static readonly List<string> fails = new List<string>();

	private static void Check(bool cond, string name)
	{
		if (cond) ok++;
		else { bad++; fails.Add(name); }
	}

	public static int Main(string[] args)
	{
		if (args.Length == 0) return Internal();
		if (args.Length == 2 && args[0] == "trail") return Trail(args[1]);
		if (args.Length == 2 && args[0] == "cuenta") return Account(args[1]);
		if (args.Length == 2 && args[0] == "e2") return E2(args[1], false);
		if (args.Length == 2 && args[0] == "e2noche") return E2(args[1], true);
		Console.Error.WriteLine("Uso: BotCheck.exe | BotCheck.exe trail <carpeta> | BotCheck.exe cuenta <carpeta> | BotCheck.exe e2 <carpeta> | BotCheck.exe e2noche <carpeta>");
		return 2;
	}

	/// <summary>e2_casos.csv: id,plan,max_ayer,min_ayer,dos_u,precios ("segundo:precio" separados por ';'), lo escribe bot_contraste.py
	/// --generar-e2. e2_obtenido.csv: lo que hace el bot en modo Observar con cada día: BotE2Day -> plantilla -> BotShadow.Market.
	/// night (0.9.0, bot_contraste.py --generar-e2 ... --noche): lo mismo con los horarios de la noche (BotNight): el segundo se
	/// cuenta desde las 21:00, entradas hasta las 02:30, salida 02:55 y la franja termina en el minuto 360.</summary>
	private static int E2(string dir, bool night)
	{
		string inPath = Path.Combine(dir, "e2_casos.csv");
		if (!File.Exists(inPath)) { Console.Error.WriteLine("Falta " + inPath); return 2; }
		StringBuilder sb = new StringBuilder();
		sb.Append("id,motivo,direccion,segundo,entrada,riesgo,plantilla,motivo_salida,salida,ticks,neto,peor\n");
		int n = 0;
		bool header = true;
		foreach (string line in File.ReadLines(inPath, Encoding.UTF8))
		{
			if (header) { header = false; continue; }
			if (line.Length == 0) continue;
			string[] f = line.Split(',');
			BotPlan plan = (BotPlan)Enum.Parse(typeof(BotPlan), f[1]);
			BotE2Day e = night
				? new BotE2Day(long.Parse(f[2], Inv), long.Parse(f[3], Inv), int.Parse(f[4], Inv), 1, BotNight.EntryLastSecond)
				: new BotE2Day(long.Parse(f[2], Inv), long.Parse(f[3], Inv), int.Parse(f[4], Inv), 1);
			BotShadow pos = null;
			BotTemplate tpl = null;
			foreach (string tick in f[5].Split(';'))
			{
				int cut = tick.IndexOf(':');
				int s = int.Parse(tick.Substring(0, cut), Inv);
				long px = long.Parse(tick.Substring(cut + 1), Inv);
				if (e.OnPrice(s, px))
				{
					tpl = BotPlans.Choose(plan, e.RiskTicks, TickValue);
					if (tpl != null)
						pos = night
							? BotShadow.Market(e.Direction, e.Entry, tpl, 1, s / 60, e.AdverseTicks, px, BotNight.ExitEnd)
							: BotShadow.Market(e.Direction, e.Entry, tpl, 1, s / 60, e.AdverseTicks, px);
					continue;
				}
				if (pos != null && !pos.Done) pos.OnPrice(s / 60, px);
			}
			if (pos != null && !pos.Done) pos.EndOfDay(night ? BotNight.WindowMinutes : 390);
			sb.Append(f[0]).Append(',').Append(e.Reason);
			if (!e.HasEvent || e.Cancelled) sb.Append(",,,,,,,,,,");
			else
			{
				sb.Append(',').Append(e.Direction.ToString(Inv)).Append(',').Append(e.EventSecond.ToString(Inv)).Append(',').Append(e.Entry.ToString(Inv))
					.Append(',').Append(e.RiskTicks.ToString(Inv));
				if (tpl == null) sb.Append(",-,NO_OPERA_ESTRUCTURA,,,,");
				else
					sb.Append(',').Append(tpl.Name).Append(',').Append(pos.Reason).Append(',').Append(pos.Exit.ToString(Inv)).Append(',')
						.Append(pos.TicksPerContract.ToString(Inv)).Append(',').Append(pos.NetUsd(TickValue, 1.0).ToString("0.00", Inv)).Append(',')
						.Append(pos.WorstUsd(TickValue, 1.0).ToString("0.00", Inv));
			}
			sb.Append('\n');
			n++;
		}
		File.WriteAllText(Path.Combine(dir, "e2_obtenido.csv"), sb.ToString(), new UTF8Encoding(false));
		Console.WriteLine("BotCheck " + (night ? "e2noche: " + n + " noches SINTÉTICAS" : "e2: " + n + " días SINTÉTICOS") + " -> " + Path.Combine(dir, "e2_obtenido.csv"));
		return 0;
	}

	/// <summary>cuenta.csv: id,dias (cada día "-" sin operación o "neto:peor", separados por ';'), lo escribe bot_contraste.py
	/// --generar-cuenta. obtenido_cuenta.csv: id,resultado,dia,operaciones,saldo,dll con BotLucidSim (50K de evaluación).</summary>
	private static int Account(string dir)
	{
		string inPath = Path.Combine(dir, "cuenta.csv");
		if (!File.Exists(inPath)) { Console.Error.WriteLine("Falta " + inPath); return 2; }
		StringBuilder sb = new StringBuilder();
		sb.Append("id,resultado,dia,operaciones,saldo,dll\n");
		int n = 0;
		bool header = true;
		foreach (string line in File.ReadLines(inPath, Encoding.UTF8))
		{
			if (header) { header = false; continue; }
			if (line.Length == 0) continue;
			string[] f = line.Split(',');
			string kind = f.Length > 2 ? f[2] : "";
			BotLucidSim a = kind == "25K" ? BotLucidSim.Eval25K() : (kind == "PRO-125/1000" ? BotLucidSim.EvalPro25K() : BotLucidSim.Eval50K());
			foreach (string day in f[1].Split(';'))
			{
				if (day == "-") { a.AddDay(false, 0, 0); continue; }
				string[] nw = day.Split(':');
				a.AddDay(true, double.Parse(nw[0], Inv), double.Parse(nw[1], Inv));
			}
			sb.Append(f[0]).Append(',').Append(a.Result).Append(',').Append((a.Finished ? a.EndDay : a.Days).ToString(Inv)).Append(',')
				.Append(a.Trades.ToString(Inv)).Append(',').Append(a.Balance.ToString("R", Inv)).Append(',').Append(a.DllHits.ToString(Inv)).Append('\n');
			n++;
		}
		File.WriteAllText(Path.Combine(dir, "obtenido_cuenta.csv"), sb.ToString(), new UTF8Encoding(false));
		Console.WriteLine("BotCheck cuenta: " + n + " caminos SINTÉTICOS -> " + Path.Combine(dir, "obtenido_cuenta.csv"));
		return 0;
	}

	private static string T(BotTemplate t)
	{
		return t == null ? "null" : t.Name + " " + t.StopTicks + "/" + t.TargetTicks + "/" + t.TriggerTicks + "/" + t.TrailTicks + "/" + t.FreqTicks;
	}

	/// <summary>Bot 0.12.0 / MNQCopiador 0.1.0: la llave de entrada de una cuenta (BotGate).</summary>
	private static void GateChecks()
	{
		BotGate.ResetForTests();
		DateTime t = new DateTime(2026, 12, 21, 14, 30, 1, DateTimeKind.Utc);
		string h;
		Check(BotGate.TryClaim("CUENTA-A", "MNQBotH2 a", t, out h) && h == null, "llave: la primera pieza abre");
		Check(!BotGate.TryClaim("CUENTA-A", "MNQCopiador b", t.AddSeconds(0.2), out h) && h == "MNQBotH2 a", "llave: otra pieza 0,2 s después no abre (y dice quién)");
		Check(BotGate.TryClaim("CUENTA-A", "MNQBotH2 a", t.AddSeconds(1), out h), "llave: la misma pieza puede volver a pedirla");
		Check(BotGate.TryClaim("CUENTA-B", "MNQCopiador b", t.AddSeconds(1), out h), "llave: es por cuenta (otra cuenta abre)");
		Check(!BotGate.TryClaim("CUENTA-A", "MNQCopiador b", t.AddSeconds(10.9), out h), "llave: a los 9,9 s de la última, todavía no");
		Check(BotGate.TryClaim("CUENTA-A", "MNQCopiador b", t.AddSeconds(11.1), out h), "llave: pasados 10 s, la otra pieza abre");
		Check(!BotGate.TryClaim("CUENTA-A", "MNQBotH2 a", t.AddSeconds(12), out h) && h == "MNQCopiador b", "llave: ahora la tiene el copiador");
		Check(BotGate.TryClaim(null, "x", t, out h) && BotGate.TryClaim("", "x", t, out h), "llave: sin cuenta no frena");
		BotGate.ResetForTests();
	}

	private static int Internal()
	{
		// Plantillas: los mismos números que la autoprueba de backtest_lucid.py
		Dictionary<int, BotTemplate> a = new Dictionary<int, BotTemplate>(), b = new Dictionary<int, BotTemplate>();
		foreach (BotTemplate t in BotPlans.Templates(BotPlan.P250_350, TickValue)) a[t.Quantity] = t;
		foreach (BotTemplate t in BotPlans.Templates(BotPlan.P150_250, TickValue)) b[t.Quantity] = t;
		Check(T(a[2]) == "Only50K x2 250/350/175/174/4" && T(a[5]) == "Only50K x5 100/140/70/69/4" && T(a[10]) == "Only50K x10 50/70/35/34/4",
			"plantillas 250/350 = Only50K x2/x5/x10");
		Check(T(b[1]) == "P150 x1 300/500/250/249/4" && T(b[2]) == "P150 x2 150/250/125/124/4" && T(b[3]) == "P150 x3 100/166/83/82/4"
			&& T(b[6]) == "P150 x6 50/83/41/40/4", "plantillas 150/250 = x1/x2/x3/x6");
		Check(BotPlans.Choose(BotPlan.P250_350, 80, TickValue).Quantity == 5 && BotPlans.Choose(BotPlan.P250_350, 40, TickValue).Quantity == 10
			&& BotPlans.Choose(BotPlan.P250_350, 250, TickValue).Quantity == 2 && BotPlans.Choose(BotPlan.P250_350, 251, TickValue) == null,
			"elección 250/350 por estructura (80 -> x5, 40 -> x10, 250 -> x2, 251 -> ninguna)");
		Check(BotPlans.Choose(BotPlan.P150_250, 100, TickValue).Quantity == 3 && BotPlans.Choose(BotPlan.P150_250, 101, TickValue).Quantity == 2
			&& BotPlans.Choose(BotPlan.P150_250, 50, TickValue).Quantity == 6 && BotPlans.Choose(BotPlan.P150_250, 300, TickValue).Quantity == 1
			&& BotPlans.Choose(BotPlan.P150_250, 301, TickValue) == null, "elección 150/250 por estructura");
		// Plan de las cuentas de 25K (bot 0.6.0): los mismos números que la autoprueba de backtest_lucid.py para Only25K
		Dictionary<int, BotTemplate> c25 = new Dictionary<int, BotTemplate>();
		foreach (BotTemplate t in BotPlans.Templates(BotPlan.P125_175, TickValue)) c25[t.Quantity] = t;
		Check(c25.Count == 3 && T(c25[1]) == "Only25K x1 250/350/175/174/4" && T(c25[2]) == "Only25K x2 125/175/87/86/4" && T(c25[5]) == "Only25K x5 50/70/35/34/4",
			"plantillas 125/175 = Only25K x1/x2/x5");
		Check(BotPlans.Choose(BotPlan.P125_175, 100, TickValue).Quantity == 2 && BotPlans.Choose(BotPlan.P125_175, 50, TickValue).Quantity == 5
			&& BotPlans.Choose(BotPlan.P125_175, 126, TickValue).Quantity == 1 && BotPlans.Choose(BotPlan.P125_175, 250, TickValue).Quantity == 1
			&& BotPlans.Choose(BotPlan.P125_175, 251, TickValue) == null, "elección 125/175 por estructura (50 -> x5, 100 -> x2, 126 y 250 -> x1, 251 -> ninguna)");
		Check(BotPlans.Label(BotPlan.P125_175) == "125/175" && BotPlans.BacktestAccount(BotPlan.P125_175) == "25K" && BotPlans.AccountSize(BotPlan.P125_175) == "25K"
			&& BotPlans.Is25K(BotPlan.P125_175) && !BotPlans.Is25K(BotPlan.P250_350) && !BotPlans.Is25K(BotPlan.P150_250)
			&& BotPlans.AccountSize(BotPlan.P250_350) == "50K" && BotPlans.AccountSize(BotPlan.P150_250) == "50K"
			&& (int)BotPlan.P250_350 == 0 && (int)BotPlan.P150_250 == 1 && (int)BotPlan.P125_175 == 2,
			"plan 125/175: cuenta 25K; los números de los planes guardados no cambian (0, 1, 2)");
		bool sizes = true;
		foreach (BotPlan p in new[] { BotPlan.P250_350, BotPlan.P150_250, BotPlan.P125_175 })
			foreach (BotTemplate t in BotPlans.Templates(p, TickValue))
				sizes &= t.Quantity <= BotPlans.MaxMicrosFor(p) && t.StopTicks * TickValue * t.Quantity <= BotPlans.RiskUsd(p) + 1e-9
					&& t.TargetTicks * TickValue * t.Quantity <= BotPlans.RewardUsd(p) + 1e-9;
		Check(sizes && BotPlans.MaxMicrosFor(BotPlan.P125_175) == 20 && BotPlans.MaxMicrosFor(BotPlan.P250_350) == 40,
			"ninguna plantilla pasa su riesgo, su objetivo ni el máximo de micros de su cuenta (40 en la 50K, 20 en la 25K)");
		Check(Math.Abs(BotPlans.NetUsd(28, 5, TickValue, 1.0) - 65.0) < 1e-9 && Math.Abs(BotPlans.NetUsd(-101, 5, TickValue, 1.0) + 257.5) < 1e-9,
			"USD: +28 ticks x5 - 5 = 65; -101 ticks x5 - 5 = -257,50");

		// Movimiento del stop, compra x5 desde 1000 (stop 900, objetivo 1140, disparador +70, distancia 69, paso 4)
		BotTrail tr = new BotTrail(1, 1000, a[5]);
		bool m1 = tr.OnPrice(1069);
		bool m2 = tr.OnPrice(1070);
		long s2 = tr.Stop;
		tr.OnPrice(1079);
		long s3 = tr.Stop;
		bool m4 = tr.OnPrice(1060);
		tr.OnPrice(1100);
		Check(!m1 && m2 && s2 == 1001 && s3 == 1009 && !m4 && tr.Stop == 1029 && tr.Moves == 3 && tr.Active && tr.Target == 1140,
			"compra x5: +69 no mueve; +70 -> 1001; +79 -> 1009; vuelve a +60 sin cambio; +100 -> 1029");
		// Venta x10 desde 2000 (stop 2050, objetivo 1930, disparador -35, distancia 34)
		BotTrail ts = new BotTrail(-1, 2000, a[10]);
		ts.OnPrice(1965);
		long v1 = ts.Stop;
		ts.OnPrice(1931);
		Check(v1 == 1999 && ts.Stop == 1999 - 32 && ts.Target == 1930, "venta x10: -35 -> 1999; -69 (anclaje 67) -> 1967");

		// Salida emulada (deslizamiento 1 tick en stops)
		BotExitSim e = new BotExitSim(1, 1000, a[5], 1);
		foreach (long px in new long[] { 1070, 1079, 1100, 1029 }) if (e.OnPrice(px)) break;
		Check(e.Done && e.Reason == "STOP_MOVIDO" && e.Exit == 1028 && e.TicksPerContract == 28, "salida: stop movido a 1029 -> sale 1028 (+28)");
		e = new BotExitSim(1, 1000, a[5], 1);
		foreach (long px in new long[] { 1050, 1140, 1141 }) if (e.OnPrice(px)) break;
		Check(e.Done && e.Reason == "OBJETIVO" && e.Exit == 1140, "salida: el objetivo cuenta recién al atravesarlo (1141)");
		e = new BotExitSim(-1, 2000, a[10], 1);
		foreach (long px in new long[] { 2010, 2050 }) if (e.OnPrice(px)) break;
		Check(e.Done && e.Reason == "STOP" && e.Exit == 2051 && e.TicksPerContract == -51, "salida: venta toca el stop 2050 -> sale 2051 (-51)");
		e = new BotExitSim(1, 1000, a[5], 1);
		e.OnPrice(1010);
		e.End(1005);
		Check(e.Done && e.Reason == "FIN_DATOS" && e.Exit == 1004, "salida: fin de datos en 1005 -> 1004");

		// Cuentas: solo Sim101 y Playback101, comparación exacta
		Check(BotAccounts.IsAllowed("Sim101") && BotAccounts.IsAllowed("Playback101") && !BotAccounts.IsAllowed("sim101")
			&& !BotAccounts.IsAllowed("Sim1011") && !BotAccounts.IsAllowed(" Sim101") && !BotAccounts.IsAllowed("LFE0000042")
			&& !BotAccounts.IsAllowed("") && !BotAccounts.IsAllowed(null), "cuentas permitidas: solo Sim101 y Playback101 exactos");
		Check(BotAccounts.Mask("LFE0000042") == "LFE***42" && BotAccounts.Mask("Sim101") == "Sim101" && BotAccounts.Mask(null) == "(sin cuenta)",
			"máscara de cuentas no permitidas");

		// El candado por cuenta (bot 0.6.0). Cuenta real de ejemplo SINTÉTICA: "LFE0000042" (autorización "0042").
		const string Real = "LFE0000042";
		Check(BotAccounts.Lock(BotMode.Observar, "Sim101", "", "", 0) != null && BotAccounts.Lock(BotMode.Observar, Real, "0042", "50K-A", 48000) != null
			&& BotAccounts.Lock((BotMode)3, Real, "0042", "50K-A", 48000) != null && BotAccounts.Lock((BotMode)(-1), "Sim101", "", "", 48000) != null,
			"candado: Observar y un modo desconocido nunca envían, con cualquier cuenta y aunque esté todo cargado");
		Check(BotAccounts.Lock(BotMode.OrdenesSoloSim, "Sim101", null, null, 0) == null && BotAccounts.Lock(BotMode.OrdenesSoloSim, "Playback101", "", "", 0) == null
			&& BotAccounts.Lock(BotMode.OrdenesSoloSim, Real, "0042", "50K-A", 48000) != null && BotAccounts.Lock(BotMode.OrdenesSoloSim, null, "", "", 0) != null,
			"candado: OrdenesSoloSim sigue siendo solo Sim101 / Playback101, aunque la cuenta real tenga todo cargado");
		Check(BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "0042", "50K-A", 48000) == null
			&& BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, " 0042 ", "50K-A", 48000) == null, "candado: cuenta real con autorización, alias y límite -> opera");
		Check(BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "", "50K-A", 48000) != null && BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, null, "50K-A", 48000) != null
			&& BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "0043", "50K-A", 48000) != null && BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "042", "50K-A", 48000) != null
			&& BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "00042", "50K-A", 48000) != null && BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "0 42", "50K-A", 48000) != null
			&& BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "LFE0", "50K-A", 48000) != null,
			"candado: sin autorización, con otra, más corta, más larga, con espacio o con el principio del nombre -> no opera");
		Check(BotAccounts.Lock(BotMode.OrdenesCuentaReal, "LFE0000099", "0042", "50K-A", 48000) != null,
			"candado: la autorización de una cuenta no sirve en otra (configuración copiada)");
		Check(BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "0042", "", 48000) != null && BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "0042", null, 48000) != null
			&& BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "0042", "A", 48000) != null && BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "0042", "50K_A", 48000) != null
			&& BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "0042", "observar", 48000) != null && BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "0042", "Sim101", 48000) != null
			&& BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "0042", Real, 48000) != null && BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "0042", "lfe00", 48000) != null
			&& BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "0042", "12345678901234567", 48000) != null,
			"candado: sin alias, alias de 1 carácter, con '_', reservado, igual o parecido al identificador, o de más de 16 -> no opera");
		Check(BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "0042", "50K-A", 0) != null && BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "0042", "50K-A", -1) != null
			&& BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "0042", "50K-A", double.NaN) != null && BotAccounts.Lock(BotMode.OrdenesCuentaReal, "Sim101", "", "", 0) != null,
			"candado: sin límite de pérdida (0, negativo o NaN) no opera, tampoco en el ensayo");
		Check(BotAccounts.Lock(BotMode.OrdenesCuentaReal, "Sim101", "", "", 98000) == null && BotAccounts.Lock(BotMode.OrdenesCuentaReal, "Playback101", null, null, 98000) == null
			&& BotAccounts.Lock(BotMode.OrdenesCuentaReal, "sim101", "", "", 98000) != null && BotAccounts.Lock(BotMode.OrdenesCuentaReal, "LFE42", "FE42", "50K-A", 48000) != null
			&& BotAccounts.Lock(BotMode.OrdenesCuentaReal, "", "", "50K-A", 48000) != null,
			"candado: ensayo en Sim101 / Playback101 sin autorización; un nombre parecido o de menos de 6 caracteres no se autoriza");
		Check(BotAccounts.IsAuthorized("AB1234", "1234") && !BotAccounts.IsAuthorized("B1234", "1234") && !BotAccounts.IsAuthorized("AB1234", "1235")
			&& !BotAccounts.IsAuthorized("AB1234", "ab1234") && BotAccounts.IsAuthorized("LFE-123-01", "3-01") && !BotAccounts.IsAuthorized("LFE-123-01", "3-02"),
			"autorización: exactamente los últimos 4 caracteres, con guiones incluidos; nombres de 6 caracteres o más");
		Check(BotAccounts.CleanAlias(" 50K_A/b-1 ") == "50KAb-1" && BotAccounts.CleanAlias(null) == "" && BotAccounts.AliasOk("25K-sinDLL", Real)
			&& BotAccounts.AliasOk("0042", Real) && !BotAccounts.AliasOk("00042", Real) && !BotAccounts.AliasOk("BLOQUEADA", Real),
			"alias: solo letras, números y guiones; hasta 4 caracteres del identificador se aceptan, más no");
		string lockText = (BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "0043", "50K-A", 48000) ?? "") + (BotAccounts.Lock(BotMode.OrdenesCuentaReal, Real, "", "50K-A", 48000) ?? "")
			+ (BotAccounts.Lock(BotMode.OrdenesSoloSim, Real, "", "", 0) ?? "");
		Check(lockText.Contains("LFE***42") && !lockText.Contains(Real) && !lockText.Contains("0000042"), "candado: los motivos muestran la cuenta enmascarada, nunca el identificador");

		// Protección de saldo antes de abrir (modo OrdenesCuentaReal). La cuenta del usuario cerca del límite: saldo 49.971, MLL 48.997.
		Check(Math.Abs(BotAccounts.RoomNeeded(BotPlan.P250_350) - 300) < 1e-9 && Math.Abs(BotAccounts.RoomNeeded(BotPlan.P150_250) - 180) < 1e-9
			&& Math.Abs(BotAccounts.RoomNeeded(BotPlan.P125_175) - 150) < 1e-9, "margen para abrir = riesgo del plan + 20 % (300 / 180 / 150)");
		Check(BotAccounts.EntryLock(BotPlan.P250_350, 49971, 48997) == null && BotAccounts.EntryLock(BotPlan.P250_350, 49297, 48997) == null
			&& BotAccounts.EntryLock(BotPlan.P250_350, 49296.99, 48997) != null && BotAccounts.EntryLock(BotPlan.P250_350, 49212, 48997) != null,
			"saldo: con 974 de margen abre; con 300 justos abre; con 299,99 o con 215 (después de 3 stops) no abre");
		double bal = 49971;
		int stops = 0;
		while (BotAccounts.EntryLock(BotPlan.P250_350, bal, 48997) == null && stops < 50) { bal -= 253; stops++; }
		Check(stops == 3 && bal > 48997, "saldo: desde 49.971 con MLL 48.997 el bot deja de abrir después de 3 stops de 253 y la cuenta sigue viva");
		bal = 25000;
		stops = 0;
		while (BotAccounts.EntryLock(BotPlan.P125_175, bal, 24000) == null && stops < 50) { bal -= 127; stops++; }
		Check(stops == 7 && bal > 24000, "saldo: una 25K nueva (MLL 24.000) deja de abrir después de 7 stops de 127 y sigue viva");
		Check(BotAccounts.EntryLock(BotPlan.P250_350, 48997, 48997) != null && BotAccounts.EntryLock(BotPlan.P250_350, 48000, 48997) != null,
			"saldo: en el límite o por debajo no abre");
		Check(BotAccounts.EntryLock(BotPlan.P250_350, double.NaN, 48997) != null && BotAccounts.EntryLock(BotPlan.P250_350, 0, 48997) != null
			&& BotAccounts.EntryLock(BotPlan.P250_350, double.PositiveInfinity, 48997) != null && BotAccounts.EntryLock(BotPlan.P250_350, 49971, 0) != null,
			"saldo: si no se puede leer el saldo o falta el límite, no abre");
		Check(BotAccounts.EntryLock(BotPlan.P250_350, 25000, 24000) != null && BotAccounts.EntryLock(BotPlan.P150_250, 25000, 24000) != null
			&& BotAccounts.EntryLock(BotPlan.P125_175, 25000, 24000) == null && BotAccounts.EntryLock(BotPlan.P125_175, 50000, 48000) == null,
			"saldo: un plan de 50K no abre en una cuenta de 25K; el de 25K abre en cualquiera de las dos");
		Check(BotAccounts.EntryLock(BotPlan.P250_350, 49971, 4899) != null && BotAccounts.EntryLock(BotPlan.P250_350, 54000, 48000) == null
			&& BotAccounts.EntryLock(BotPlan.P250_350, 54000.01, 48000) != null && BotAccounts.EntryLock(BotPlan.P125_175, 27000.01, 24000) != null,
			"saldo: un límite al que le falta un dígito (margen mayor que 3 veces el MLL) no abre");
		BotLucidSim s25 = BotLucidSim.Eval25K();
		s25.AddDay(true, 500, 500); s25.AddDay(true, 400, 400); s25.AddDay(true, 350, 350);
		Check(s25.Result == "PASA" && s25.EndDay == 3 && Math.Abs(s25.Balance - 26250) < 1e-9 && Math.Abs(s25.MllLevel - 25100) < 1e-9,
			"25K simulada: +1.250 pasa (mejor día 500 = 40 %) y el MLL queda bloqueado en 25.100");
		s25 = BotLucidSim.Eval25K();
		s25.AddDay(true, -300, -300); s25.AddDay(true, -300, -300); s25.AddDay(true, -300, -300); s25.AddDay(true, -100, -150);
		Check(s25.Result == "QUEMADA" && s25.EndDay == 4 && BotLucidSim.ForPlan(BotPlan.P125_175).Start == 25000 && BotLucidSim.ForPlan(BotPlan.P250_350).Start == 50000
			&& BotLucidSim.ForPlan(BotPlan.P150_250).MllUsd == 2000, "25K simulada: 3 pérdidas de 300 y un flotante de -150 tocan el MLL 24.000; cada plan usa su cuenta");
		Check((int)BotMode.Observar == 0 && (int)BotMode.OrdenesSoloSim == 1 && (int)BotMode.OrdenesCuentaReal == 2, "modos: los números guardados no cambian (0, 1, 2)");
		Check(BotSchedule.EntryLastEnd == 360 && BotSchedule.ExitEnd == 385 && BotSchedule.FlatEnd == 430, "horarios 15:30 / 15:55 / 16:40 ET");
		Check(BotMode.Observar == default(BotMode), "el modo de fábrica de un enum sin asignar es Observar");

		// Orden simulada (modo Observar): compra x5 en 1000, vale desde el minuto 40
		BotShadow sh = new BotShadow(1, 1000, a[5], 40, 1);
		bool f0 = sh.OnPrice(39, 990);       // antes de que valga
		bool f1 = sh.OnPrice(40, 1000);      // toca el límite: no alcanza
		bool f2 = sh.OnPrice(41, 999);       // lo atraviesa: se ejecuta
		bool f3 = sh.OnPrice(42, 1141);      // atraviesa el objetivo
		Check(!f0 && !f1 && f2 && sh.FillMinute == 41 && f3 && sh.Done && sh.Reason == "OBJETIVO" && sh.Exit == 1140 && sh.TicksPerContract == 140
			&& Math.Abs(sh.NetUsd(TickValue, 1.0) - 345.0) < 1e-9 && sh.MaeTicks == 1 && Math.Abs(sh.WorstUsd(TickValue, 1.0) + 7.5) < 1e-9,
			"simulada: tocar el límite no ejecuta, atravesarlo sí; objetivo +140 = 345 USD; lo peor -1 tick = -7,50");
		sh = new BotShadow(1, 1000, a[5], 40, 1);
		sh.OnPrice(100, 1005);
		bool c1 = sh.OnPrice(360, 1001);
		Check(c1 && sh.Done && !sh.Filled && sh.Reason == "CANCELADA_1530", "simulada: sin ejecución, vence a las 15:30");
		sh = new BotShadow(1, 1000, a[5], 40, 1);
		sh.OnPrice(100, 999);
		sh.OnPrice(384, 1030);
		bool t1 = sh.OnPrice(385, 1050);
		Check(t1 && sh.Reason == "TIEMPO" && sh.Exit == 1029 && sh.TicksPerContract == 29, "simulada: 15:55 sale en el último precio anterior (1030) - 1 = 1029");
		sh = new BotShadow(-1, 2000, a[10], 40, 1);
		sh.OnPrice(50, 2001);
		sh.OnPrice(51, 2030);
		sh.OnPrice(52, 2050);
		Check(sh.Done && sh.Reason == "STOP" && sh.Exit == 2051 && sh.MaeTicks == 51 && Math.Abs(sh.NetUsd(TickValue, 1.0) + 265.0) < 1e-9
			&& Math.Abs(sh.WorstUsd(TickValue, 1.0) + 265.0) < 1e-9, "simulada: venta x10 al stop 2050 -> 2051, -265 USD");
		sh = new BotShadow(1, 1000, a[5], 40, 1);
		sh.OnPrice(60, 890);
		Check(sh.Done && sh.Reason == "STOP" && sh.Exit == 899, "simulada: se ejecuta saltando el stop -> sale en el stop - 1");
		sh = new BotShadow(1, 1000, a[5], 40, 1);
		sh.OnPrice(60, 999);
		sh.OnPrice(61, 1012);
		bool e1 = sh.EndOfDay(390);
		Check(e1 && sh.Reason == "TIEMPO" && sh.Exit == 1011, "simulada: fin del día sin precio después de las 15:55 -> último - 1");

		// 50K simulada (reglas de run_account)
		BotLucidSim l = BotLucidSim.Eval50K();
		l.AddDay(true, 1000, 1000); l.AddDay(false, 0, 0); l.AddDay(true, 1000, 1000); l.AddDay(true, 1000, 1000);
		Check(l.Result == "PASA" && l.EndDay == 4 && l.Days == 4 && l.Trades == 3 && Math.Abs(l.Balance - 53000) < 1e-9, "50K: +1.000 x3 pasa el día 4");
		l = BotLucidSim.Eval50K();
		l.AddDay(true, 1300, 1300); l.AddDay(true, 1000, 1000); l.AddDay(true, 700, 700);
		bool notYet = !l.Finished;
		l.AddDay(true, 300, 300);
		Check(notYet && l.Result == "PASA" && l.EndDay == 4, "50K: consistencia 40 % (1.300 > 1.200 a los 3.000; pasa a los 3.300)");
		l = BotLucidSim.Eval50K();
		l.AddDay(true, -100, -2000);
		Check(l.Result == "SIN_TERMINAR" && l.DllHits == 1 && Math.Abs(l.Balance - 48800) < 1e-9, "50K: desde 50.000, -2.000 lo corta la DLL en 48.800");
		l = BotLucidSim.Eval50K();
		l.AddDay(true, -900, -900);
		l.AddDay(true, -100, -1100);
		Check(l.Result == "QUEMADA" && l.EndDay == 2 && Math.Abs(l.Balance - 48000) < 1e-9, "50K: 49.100 y lo peor -1.100 llega al MLL 48.000 -> quemada");
		l = BotLucidSim.Eval50K();
		l.AddDay(true, 2100, 2100);
		l.AddDay(true, -1000, -1000);
		l.AddDay(true, -1000, -1000);
		Check(l.Result == "QUEMADA" && l.EndDay == 3 && Math.Abs(l.MllLevel - 50100) < 1e-9 && Math.Abs(l.Balance - 50100) < 1e-9,
			"50K: el MLL se bloquea en 50.100 (52.100 -> 51.100 -> 50.100 quemada)");
		l = BotLucidSim.Eval50K();
		l.AddDay(true, 1500, 1500);
		l.AddDay(true, -1300, -1300);
		l.AddDay(true, 50, 50);
		Check(l.Result == "SIN_TERMINAR" && l.DllHits == 1 && Math.Abs(l.Balance - 50350) < 1e-9 && l.Days == 3, "50K: la DLL corta la pérdida en -1.200");
		l.AddDay(true, -100, -2000);
		int daysAfter = l.Days;
		l.AddDay(true, 5000, 5000);
		Check(l.Result == "QUEMADA" && l.Days == daysAfter && l.EndDay == 4, "50K: quemada queda fija");
		l = BotLucidSim.Eval50K();
		l.AddDay(2, 1, 100, -300);
		l.AddDay(0, 0, 0, 0);
		Check(l.Trades == 2 && l.Wins == 1 && l.Days == 2 && Math.Abs(l.Balance - 50100) < 1e-9, "50K: un día con dos operaciones (suma +100) cuenta 2 operaciones y 1 ganadora");

		// E2S: máximo de ayer 1200, mínimo 1000, 2U = 20, deslizamiento 1
		BotE2Day e2 = new BotE2Day(1200, 1000, 20, 1);
		bool g0 = e2.OnPrice(0, 1150);
		bool g1 = e2.OnPrice(4000, 1195);
		bool g2 = e2.OnPrice(4000, 1200);     // tocar el máximo no alcanza: hay que superarlo por 1 tick
		bool g3 = e2.OnPrice(4000, 1201);
		bool g4 = e2.OnPrice(4001, 1230);     // un solo evento por día
		Check(!g0 && !g1 && !g2 && g3 && !g4 && e2.HasEvent && e2.Direction == 1 && e2.Level == 1200 && e2.Entry == 1202 && e2.Stop == 1180
			&& e2.Target == 1220 && e2.RiskTicks == 22 && e2.EventSecond == 4000 && e2.AdverseTicks == 7 && e2.Reason == "evento",
			"E2S: supera 1200 por 1 tick -> compra en 1202, stop 1180, objetivo 1220, estructura 22; lo peor del segundo 1195 = 7 ticks");
		e2 = new BotE2Day(1200, 1000, 20, 1);
		bool h0 = e2.OnPrice(0, 1201);        // la RTH abre arriba del máximo: ese lado no cuenta
		bool h1 = e2.OnPrice(10, 1250);
		bool h2 = e2.OnPrice(20, 999);
		Check(!h0 && !h1 && h2 && e2.Direction == -1 && e2.Entry == 998 && e2.Stop == 1020 && e2.Target == 980 && e2.RiskTicks == 22,
			"E2S: abre afuera por arriba, ese lado no cuenta; rompe el mínimo -> venta en 998");
		e2 = new BotE2Day(1200, 1000, 20, 1);
		e2.OnPrice(0, 1150);
		bool late = e2.OnPrice(BotE2Day.LastSecond, 1201);
		Check(!late && !e2.HasEvent && e2.Reason == "sin_evento", "E2S: una ruptura a las 15:30 ya no cuenta");
		e2 = new BotE2Day(1003, 1000, 20, 1);
		e2.OnPrice(0, 1002);
		bool both1 = e2.OnPrice(500, 1004);
		e2.OnPrice(500, 999);
		BotE2Day e2b = new BotE2Day(1003, 1000, 20, 1);
		e2b.OnPrice(0, 1002);
		e2b.OnPrice(500, 1004);
		e2b.OnPrice(501, 999);
		Check(both1 && e2.Cancelled && e2.Reason == "dos_lados_en_el_mismo_segundo" && !e2b.Cancelled && e2b.Direction == 1,
			"E2S: los dos lados en el mismo segundo -> el día no cuenta; en el segundo siguiente sí vale el primero");
		// Posición a mercado desde 1202 con Only50K x10 (stop 1152, objetivo 1272), con 7 ticks en contra en el segundo de la entrada
		BotShadow mk = BotShadow.Market(1, 1202, a[10], 1, 66, 7, 1201);
		bool k1 = mk.OnPrice(67, 1273);
		Check(mk.Filled && k1 && mk.Reason == "OBJETIVO" && mk.Exit == 1272 && mk.TicksPerContract == 70 && Math.Abs(mk.NetUsd(TickValue, 1.0) - 340.0) < 1e-9
			&& mk.MaeTicks == 7 && Math.Abs(mk.WorstUsd(TickValue, 1.0) + 45.0) < 1e-9, "a mercado: objetivo 1272 atravesado = 340 USD; lo peor 7 ticks x 10 + comisión = -45");
		mk = BotShadow.Market(1, 1202, a[10], 1, 66, 0, 1201);
		bool k2 = mk.OnPrice(385, 1215);
		Check(k2 && mk.Reason == "TIEMPO" && mk.Exit == 1200, "a mercado: sin más precios hasta las 15:55 sale en el precio del evento (1201) - 1");

		// 0.9.0 — la noche (BotNight): franja de 21:00 a 03:00 hora argentina = 00:00 a 06:00 UTC del día siguiente, domingo a jueves.
		// 11/12/2026 es viernes, 13/12 domingo y 14/12 lunes.
		DateTime nNight;
		int nSec;
		bool n0 = BotNight.Slot(new DateTime(2026, 12, 15, 0, 0, 0), out nNight, out nSec);          // lunes 14/12, 21:00 hora argentina
		Check(n0 && nNight == new DateTime(2026, 12, 14) && nSec == 0, "noche: las 21:00 hora argentina del lunes son el segundo 0 de esa noche");
		bool n1 = BotNight.Slot(new DateTime(2026, 12, 15, 2, 59, 59), out nNight, out nSec);        // 23:59:59
		Check(n1 && nNight == new DateTime(2026, 12, 14) && nSec == 10799, "noche: 23:59:59 -> segundo 10.799");
		bool n2 = BotNight.Slot(new DateTime(2026, 12, 15, 3, 0, 0), out nNight, out nSec);          // 00:00 del martes
		Check(n2 && nNight == new DateTime(2026, 12, 14) && nSec == 10800, "noche: las 00:00 siguen siendo la noche que empezó el día anterior");
		bool n3 = BotNight.Slot(new DateTime(2026, 12, 15, 5, 59, 59), out nNight, out nSec);        // 02:59:59
		bool n4 = BotNight.Slot(new DateTime(2026, 12, 15, 6, 0, 0), out nNight, out nSec);          // 03:00
		bool n5 = BotNight.Slot(new DateTime(2026, 12, 14, 23, 59, 59), out nNight, out nSec);       // 20:59:59
		Check(n3 && !n4 && !n5, "noche: 02:59:59 es de la franja; 03:00 y 20:59:59 no");
		bool n6 = BotNight.Slot(new DateTime(2026, 12, 12, 1, 0, 0), out nNight, out nSec);          // viernes 11/12, 22:00
		bool n7 = BotNight.Slot(new DateTime(2026, 12, 13, 1, 0, 0), out nNight, out nSec);          // sábado 12/12, 22:00
		bool n9 = BotNight.Slot(new DateTime(2026, 12, 12, 4, 0, 0), out nNight, out nSec);          // sábado 01:00: madrugada de la noche del viernes
		bool n8 = BotNight.Slot(new DateTime(2026, 12, 14, 1, 0, 0), out nNight, out nSec);          // domingo 13/12, 22:00
		Check(!n6 && !n7 && !n9 && n8 && nNight == new DateTime(2026, 12, 13) && nSec == 3600, "noche: viernes y sábado no hay (tampoco la madrugada del sábado); domingo sí");
		Check(BotNight.RefDate(new DateTime(2026, 12, 13)) == new DateTime(2026, 12, 11) && BotNight.RefDate(new DateTime(2026, 12, 14)) == new DateTime(2026, 12, 14)
			&& BotNight.TradeDate(new DateTime(2026, 12, 13)) == new DateTime(2026, 12, 14), "noche: la referencia del domingo es el viernes y la del lunes el lunes; fecha operativa = día siguiente");
		Check(BotNight.Minute(new DateTime(2026, 12, 14), new DateTime(2026, 12, 15, 5, 55, 0)) == 355 && BotNight.Minute(new DateTime(2026, 12, 14), new DateTime(2026, 12, 15, 5, 54, 59)) == 354
			&& BotNight.Minute(new DateTime(2026, 12, 14), new DateTime(2026, 12, 15, 6, 5, 0)) == 365, "noche: minutos desde las 21:00 (02:55 = 355; 03:05 = 365)");
		Check(BotNight.EntryLastSecond == 19800 && BotNight.ExitEnd == 355 && BotNight.FlatEnd == 365 && BotNight.WindowMinutes == 360 && BotNight.Setup == "E2S-ASIA-v1",
			"noche: entradas hasta las 02:30, salida 02:55, red de seguridad 03:05");
		BotE2Day en = new BotE2Day(1200, 1000, 20, 1, BotNight.EntryLastSecond);
		en.OnPrice(0, 1150);
		bool en1 = en.OnPrice(19800, 1201);
		Check(!en1 && !en.HasEvent, "noche: una ruptura a las 02:30 ya no cuenta");
		en = new BotE2Day(1200, 1000, 20, 1, BotNight.EntryLastSecond);
		en.OnPrice(0, 1150);
		bool en2 = en.OnPrice(19799, 1201);
		Check(en2 && en.Entry == 1202 && en.RiskTicks == 22, "noche: una ruptura a las 02:29:59 sí cuenta (compra en 1202)");
		BotE2Day ed = new BotE2Day(1200, 1000, 20, 1);
		ed.OnPrice(0, 1150);
		Check(ed.OnPrice(19800, 1201), "CONTROL: de día el segundo 19.800 (15:00 ET) sí es un evento");
		mk = BotShadow.Market(1, 1202, a[10], 1, 66, 0, 1201, BotNight.ExitEnd);
		bool kn1 = mk.OnPrice(354, 1210);
		bool kn2 = mk.OnPrice(355, 1215);
		Check(!kn1 && kn2 && mk.Reason == "TIEMPO" && mk.Exit == 1209, "noche: la posición simulada sale por tiempo a las 02:55 en el último precio anterior (1210) - 1");
		mk = BotShadow.Market(1, 1202, a[10], 1, 66, 0, 1201);
		Check(!mk.OnPrice(355, 1215) && !mk.Done && mk.ExitEnd == 385, "CONTROL: de día la misma posición no sale en el minuto 355");

		ManualChecks();
		MixedPlanChecks();
		ProPlanChecks();
		P200PlanChecks();
		RolloverChecks();
		GateChecks();

		Console.WriteLine("BotCheck (núcleo del bot H2, SINTÉTICO): " + ok + " ok, " + bad + " fallas" + (bad > 0 ? ": " + string.Join(", ", fails.ToArray()) : ""));
		return bad == 0 ? 0 : 1;
	}

	/// <summary>Bot 0.9.1: E2S el primer día del contrato (BotRollover.E2RefOk). Fechas del rollover del MNQ 03-27: primer día lunes
	/// 14/12/2026, viernes 11/12 de antes del rollover; noche del domingo 13/12 = día de la cuenta 14/12.</summary>
	private static void RolloverChecks()
	{
		DateTime from = new DateTime(2026, 12, 14), mon = new DateTime(2026, 12, 14), tue = new DateTime(2026, 12, 15), fri = new DateTime(2026, 12, 11);
		string before = BotRollover.BeforeRollover;
		Check(before == "antes del rollover", "rollover: el motivo conserva el texto que reconoce h2_cruce.py");
		Check(BotRollover.E2RefOk(mon, from, before), "rollover: el primer día del contrato usa la RTH de ayer de este contrato aunque sea de antes del rollover");
		Check(BotRollover.E2RefOk(BotNight.TradeDate(new DateTime(2026, 12, 13)), from, before),
			"rollover: la noche del domingo (día de la cuenta = lunes, primer día) también");
		Check(BotRollover.E2RefOk(tue, from, null) && BotRollover.E2RefOk(tue, DateTime.MinValue, null), "rollover: un día normal con la referencia completa sigue igual");
		Check(!BotRollover.E2RefOk(fri, from, before) && !BotRollover.E2RefOk(new DateTime(2026, 12, 13, 23, 0, 0), from, before),
			"CONTROL: un día de antes del rollover (viernes, o el domingo como día de la cuenta) no es evaluable");
		Check(!BotRollover.E2RefOk(mon, from, "inicio tardío") && !BotRollover.E2RefOk(mon, from, "fin temprano")
			&& !BotRollover.E2RefOk(mon, from, "feriado o cierre especial") && !BotRollover.E2RefOk(mon, from, "en curso"),
			"CONTROL: el primer día no acepta una referencia a la que le falta otra cosa");
		Check(BotRollover.E2RefOk(new DateTime(2026, 12, 14, 9, 30, 0), from, before), "rollover: la hora del día no cambia la fecha (se compara la fecha)");
	}

	/// <summary>Bot 0.8.0: plan P125_175_a_250_350 (125/175 hasta que el margen llega al umbral, después 250/350), con los números de la
	/// 50K-Warning del 08/12 (saldo 49.564, límite 49.177) y controles negativos.</summary>
	private static void MixedPlanChecks()
	{
		BotPlan mx = BotPlan.P125_175_a_250_350;
		const double Sw = BotPlans.SwitchRoomDefault;
		Check((int)mx == 3 && (int)BotPlan.P125_175 == 2 && Sw == 600, "mixto: número 3 al final (los planes guardados no cambian) y umbral 600 de fábrica");
		Check(BotPlans.Effective(mx, 387, Sw) == BotPlan.P125_175 && BotPlans.Effective(mx, 599.99, Sw) == BotPlan.P125_175
			&& BotPlans.Effective(mx, 600, Sw) == BotPlan.P250_350 && BotPlans.Effective(mx, 1500, Sw) == BotPlan.P250_350,
			"mixto: margen 387 y 599,99 -> 125/175; 600 y 1.500 -> 250/350");
		Check(BotPlans.Effective(mx, double.NaN, Sw) == BotPlan.P125_175, "mixto: margen desconocido -> 125/175 (lo prudente)");
		Check(BotPlans.Effective(mx, 700, 900) == BotPlan.P125_175 && BotPlans.Effective(mx, 900, 900) == BotPlan.P250_350, "mixto: el umbral se respeta si se cambia (900)");
		Check(BotPlans.Effective(BotPlan.P250_350, 100, Sw) == BotPlan.P250_350 && BotPlans.Effective(BotPlan.P125_175, 5000, Sw) == BotPlan.P125_175
			&& BotPlans.Effective(BotPlan.P150_250, 400, Sw) == BotPlan.P150_250, "mixto: los planes fijos no cambian con el margen");
		Check(!BotPlans.Is25K(mx) && BotPlans.AccountSize(mx) == "50K" && BotPlans.MaxMicrosFor(mx) == 40 && BotPlans.Label(mx) == "125/175→250/350"
			&& BotLucidSim.ForPlan(mx).Start == 50000, "mixto: es un plan de 50K (cuenta simulada 50K, 40 micros)");
		Check(BotPlans.RiskUsd(mx) == 125 && BotPlans.Choose(mx, 126, TickValue).Name == "Only25K x1",
			"mixto sin resolver: montos del chico (no debería usarse así, pero si pasa es lo prudente)");
		// La 50K-Warning del 08/12: margen 387 -> 125/175, abre (necesita 150).
		Check(BotAccounts.EntryLock(mx, 49564, 49177, Sw) == null, "mixto 50K-Warning: margen 387 -> 125/175 y abre");
		Check(BotAccounts.EntryLock(mx, 49327, 49177, Sw) == null && BotAccounts.EntryLock(mx, 49326, 49177, Sw) != null,
			"mixto: con 125/175 abre desde 150 de margen y no con 149");
		// Pasa a 250/350 con 600: necesita 300, abre. Con 599 sigue en 125/175 y también abre.
		Check(BotAccounts.EntryLock(mx, 49777, 49177, Sw) == null && BotAccounts.EntryLock(mx, 49776, 49177, Sw) == null,
			"mixto: con 600 (250/350) y con 599 (125/175) abre");
		string why = BotAccounts.EntryLock(mx, 49200, 49177, Sw);
		Check(why != null && why.Contains("150"), "mixto: margen 23 -> no abre y dice que hacen falta 150");
		// Control negativo: el plan mixto en una cuenta de 25K con margen alto pasaría a 250/350 y lo frena la protección de 50K.
		string w25 = BotAccounts.EntryLock(mx, 25800, 25000, Sw);
		Check(w25 != null && w25.Contains("50K"), "mixto en una 25K: con margen 800 pasaría a 250/350 y no abre (plan de 50K)");
		// Lo que motivó el plan mixto: 250/350 fijo abre con 387, pero después de una pérdida (margen ~134) ya no; el mixto sigue.
		Check(BotAccounts.EntryLock(BotPlan.P250_350, 49564, 49177) == null && BotAccounts.EntryLock(BotPlan.P250_350, 49564 - 253, 49177) != null
			&& BotAccounts.EntryLock(mx, 49564 - 127, 49177, Sw) == null,
			"250/350 fijo: tras una pérdida (margen 134) no abre; el mixto tras una pérdida de 125/175 (margen 260) sí");
		Check(BotAccounts.EntryLock(mx, 49564, 49177) == null, "mixto: sin umbral explícito usa el de fábrica");
	}

	/// <summary>Bot 0.10.0: plan P125_1000 para la LucidPro 25K (pedido del usuario del 15/12), con los números de tools/pro25k.py
	/// (PRO25-v0) y controles negativos contra la Flex 25K.</summary>
	private static void ProPlanChecks()
	{
		BotPlan pro = BotPlan.P125_1000;
		Check((int)pro == 4 && (int)BotPlan.P250_350 == 0 && (int)BotPlan.P150_250 == 1 && (int)BotPlan.P125_175 == 2 && (int)BotPlan.P125_175_a_250_350 == 3,
			"PRO: número 4 al final (los planes guardados no cambian)");
		Dictionary<int, BotTemplate> p = new Dictionary<int, BotTemplate>();
		foreach (BotTemplate t in BotPlans.Templates(pro, TickValue)) p[t.Quantity] = t;
		Check(p.Count == 3 && T(p[1]) == "Pro25K x1 250/2000/1000/999/4" && T(p[2]) == "Pro25K x2 125/1000/500/499/4" && T(p[5]) == "Pro25K x5 50/400/200/199/4",
			"plantillas 125/1000 = Pro25K x1/x2/x5 (los mismos números que pro25k.py)");
		bool same = true;
		foreach (long st in new long[] { 1, 50, 51, 100, 125, 126, 250, 251, 400 })
		{
			BotTemplate x = BotPlans.Choose(pro, st, TickValue), y = BotPlans.Choose(BotPlan.P125_175, st, TickValue);
			same &= (x == null) == (y == null) && (x == null || (x.Quantity == y.Quantity && x.StopTicks == y.StopTicks));
		}
		Check(same && BotPlans.Choose(pro, 251, TickValue) == null, "125/1000 elige la misma cantidad y el mismo stop que 125/175 para cada estructura (mismas entradas)");
		Check(BotPlans.Label(pro) == "125/1000" && BotPlans.AccountSize(pro) == "25K PRO" && BotPlans.Is25K(pro) && BotPlans.IsPro(pro)
			&& !BotPlans.IsPro(BotPlan.P125_175) && !BotPlans.IsPro(BotPlan.P125_175_a_250_350) && !BotPlans.IsMixed(pro)
			&& BotPlans.MaxMicrosFor(pro) == 20 && BotPlans.RiskUsd(pro) == 125 && BotPlans.RewardUsd(pro) == 1000
			&& BotPlans.BacktestAccount(pro) == "PRO-125/1000" && BotPlans.Effective(pro, 5000, 600) == pro
			&& BotPlans.AccountSize(BotPlan.P125_175) == "25K" && BotPlans.RewardUsd(BotPlan.P125_175) == 175,
			"PRO: etiqueta 125/1000, cuenta 25K PRO, 20 micros, riesgo 125, objetivo 1.000, no es mixto; 125/175 sigue igual");
		bool sizes = true;
		foreach (BotTemplate t in BotPlans.Templates(pro, TickValue))
			sizes &= t.Quantity <= 20 && t.StopTicks * TickValue * t.Quantity <= 125 + 1e-9 && t.TargetTicks * TickValue * t.Quantity <= 1000 + 1e-9;
		Check(sizes, "PRO: ninguna plantilla pasa 125 de riesgo, 1.000 de objetivo ni 20 micros");

		// Stop móvil con el objetivo de 1.000: compra x5 desde 1000 (stop 950, objetivo 1400, disparador +200, distancia 199, paso 4).
		BotTrail tr = new BotTrail(1, 1000, p[5]);
		bool m1 = tr.OnPrice(1199);
		bool m2 = tr.OnPrice(1200);
		long s2 = tr.Stop;
		tr.OnPrice(1220);
		Check(!m1 && m2 && s2 == 1001 && tr.Stop == 1021 && tr.Target == 1400 && tr.Stop > 1000,
			"PRO x5: +199 no mueve; +200 (+500 USD) -> 1001; +220 -> 1021; objetivo 1400");
		BotExitSim e = new BotExitSim(1, 1000, p[5], 1);
		foreach (long px in new long[] { 1100, 1205, 1220, 1210, 1020 }) if (e.OnPrice(px)) break;
		Check(e.Done && e.Reason == "STOP_MOVIDO" && e.TicksPerContract == 20, "PRO x5: llega a +220 y vuelve: stop movido 1021 -> sale 1020 (+20), como pro25k.py");
		e = new BotExitSim(-1, 5000, p[2], 1);
		foreach (long px in new long[] { 4800, 4000, 3999 }) if (e.OnPrice(px)) break;
		Check(e.Done && e.Reason == "OBJETIVO" && e.Exit == 4000 && Math.Abs(BotPlans.NetUsd(e.TicksPerContract, 2, TickValue, 1.0) - 998) < 1e-9,
			"PRO x2 venta: objetivo a 1.000 ticks -> +1.000 menos 2 de comisión = 998");
		e = new BotExitSim(1, 1000, p[1], 1);
		foreach (long px in new long[] { 900, 751, 750 }) if (e.OnPrice(px)) break;
		Check(e.Done && e.Reason == "STOP" && Math.Abs(BotPlans.NetUsd(e.TicksPerContract, 1, TickValue, 1.0) + 126.5) < 1e-9,
			"PRO x1: stop a 250 ticks -> -125 - 0,50 de deslizamiento - 1 de comisión = -126,50");

		// La cuenta simulada LucidPro 25K: sin consistencia y sin DLL (controles contra la Flex 25K).
		BotLucidSim s = BotLucidSim.ForPlan(pro);
		Check(s.Start == 25000 && s.MllUsd == 1000 && s.TrailLock == 26100 && s.TargetUsd == 1250 && s.DllUsd == 0 && double.IsPositiveInfinity(s.Consistency)
			&& BotLucidSim.ForPlan(BotPlan.P125_175).DllUsd == 600, "PRO: cuenta simulada LucidPro 25K (objetivo 1.250, MLL 1.000, bloqueo 26.100, sin DLL, sin consistencia)");
		s.AddDay(true, 995, -60);
		s.AddDay(true, 270, -30);
		BotLucidSim f = BotLucidSim.Eval25K();
		f.AddDay(true, 995, -60);
		f.AddDay(true, 270, -30);
		Check(s.Result == "PASA" && s.EndDay == 2 && Math.Abs(s.MllLevel - 25100) < 1e-9 && f.Result == "SIN_TERMINAR",
			"PRO: +995 y +270 pasa el día 2 y el MLL queda en 25.100; CONTROL: la Flex 25K (consistencia 40 %) con lo mismo no pasa");
		s = BotLucidSim.EvalPro25K();
		s.AddDay(2, 2, 1255, -100);
		Check(s.Result == "PASA" && s.EndDay == 1, "PRO: noche + NY el mismo día suman 1.255 -> pasa en un día");
		s = BotLucidSim.EvalPro25K();
		s.AddDay(true, -700, -900);
		f = BotLucidSim.Eval25K();
		f.AddDay(true, -700, -900);
		Check(s.Result == "SIN_TERMINAR" && Math.Abs(s.Balance - 24300) < 1e-9 && s.DllHits == 0 && Math.Abs(f.Balance - 24400) < 1e-9 && f.DllHits == 1,
			"PRO: un día de -700 queda en -700 (sin DLL); CONTROL: la Flex 25K lo corta en -600");
		s = BotLucidSim.EvalPro25K();
		for (int i = 0; i < 7; i++) s.AddDay(true, -126, -126);
		bool alive7 = s.Result == "SIN_TERMINAR";
		s.AddDay(true, -126, -126);
		Check(alive7 && s.Result == "QUEMADA" && s.EndDay == 8, "PRO: 7 stops de 126 dejan 24.118; el 8º toca el MLL de 24.000 (como pro25k.py)");

		// Protección de saldo antes de abrir: la misma que 125/175 (riesgo 125 + 20 % = 150).
		Check(Math.Abs(BotAccounts.RoomNeeded(pro) - 150) < 1e-9 && BotAccounts.EntryLock(pro, 25000, 24000) == null
			&& BotAccounts.EntryLock(pro, 24150, 24000) == null && BotAccounts.EntryLock(pro, 24149.99, 24000) != null,
			"PRO: abre desde 150 de margen (riesgo 125 + 20 %), no con 149,99");
		double bal = 25000;
		int stops = 0;
		while (BotAccounts.EntryLock(pro, bal, 24000) == null && stops < 50) { bal -= 127; stops++; }
		Check(stops == 7 && bal > 24000, "PRO: una cuenta nueva deja de abrir después de 7 stops de 127 y sigue viva");
		Check(BotAccounts.EntryLock(pro, 27000.01, 24000) != null && BotAccounts.EntryLock(pro, 26900, 25100) == null,
			"PRO: un límite mal cargado (margen > 3.000) no abre; con el MLL ya bloqueado en 25.100 y saldo 26.900 abre");
	}

	/// <summary>Bot 0.11.0: plan P200_450 para la 50K (pedido del usuario del 16/12), con los números de tools/p200.py (P200-v0) y
	/// controles negativos contra el 250/350.</summary>
	private static void P200PlanChecks()
	{
		BotPlan p2 = BotPlan.P200_450, p3 = BotPlan.P250_350;
		Check((int)p2 == 5 && (int)BotPlan.P125_1000 == 4 && (int)BotPlan.P125_175_a_250_350 == 3 && (int)BotPlan.P125_175 == 2
			&& (int)BotPlan.P150_250 == 1 && (int)p3 == 0, "200/450: número 5 al final (los planes guardados no cambian)");
		Dictionary<int, BotTemplate> p = new Dictionary<int, BotTemplate>();
		foreach (BotTemplate t in BotPlans.Templates(p2, TickValue)) p[t.Quantity] = t;
		Check(p.Count == 4 && T(p[1]) == "P200 x1 400/900/450/449/4" && T(p[2]) == "P200 x2 200/450/225/224/4"
			&& T(p[4]) == "P200 x4 100/225/112/111/4" && T(p[8]) == "P200 x8 50/112/56/55/4",
			"plantillas 200/450 = P200 x1/x2/x4/x8 (los mismos números que p200.py)");
		string picks = "";
		foreach (long st in new long[] { 1, 50, 51, 100, 101, 200, 201, 250, 251, 400, 401 })
		{
			BotTemplate x = BotPlans.Choose(p2, st, TickValue);
			picks += (x == null ? "-" : x.Quantity.ToString(Inv)) + " ";
		}
		Check(picks == "8 8 4 4 2 2 1 1 1 1 - ", "200/450 elige: 1-50 x8, 51-100 x4, 101-200 x2, 201-400 x1, 401 ninguna (" + picks.Trim() + ")");
		bool superset = true, sameStop = true;
		for (long st = 1; st <= 260; st++)
		{
			BotTemplate x = BotPlans.Choose(p2, st, TickValue), y = BotPlans.Choose(p3, st, TickValue);
			if (y != null) superset &= x != null;
			if (st <= 100) sameStop &= x != null && y != null && x.StopTicks == y.StopTicks;
		}
		Check(superset && sameStop && BotPlans.Choose(p3, 251, TickValue) == null && BotPlans.Choose(p2, 251, TickValue).Quantity == 1,
			"200/450 toma toda señal del 250/350, con estructura de hasta 100 ticks con el stop a la misma distancia; CONTROL: 251 ticks solo 200/450 (x1)");
		Check(BotPlans.Label(p2) == "200/450" && BotPlans.AccountSize(p2) == "50K" && !BotPlans.Is25K(p2) && !BotPlans.IsPro(p2) && !BotPlans.IsMixed(p2)
			&& BotPlans.MaxMicrosFor(p2) == 40 && BotPlans.RiskUsd(p2) == 200 && BotPlans.RewardUsd(p2) == 450
			&& BotPlans.BacktestAccount(p2) == "50K-200/450" && BotPlans.Effective(p2, 50, 600) == p2,
			"200/450: etiqueta, cuenta 50K, 40 micros, riesgo 200, objetivo 450, no es 25K ni PRO ni mixto");
		Check(BotPlans.RiskUsd(p3) == 250 && BotPlans.RewardUsd(p3) == 350 && T(BotPlans.Choose(p3, 50, TickValue)) == "Only50K x10 50/70/35/34/4"
			&& BotPlans.Label(p3) == "250/350", "CONTROL: el 250/350 sigue igual (Only50K x10 50/70)");
		bool sizes = true;
		foreach (BotTemplate t in BotPlans.Templates(p2, TickValue))
			sizes &= t.Quantity <= 40 && t.StopTicks * TickValue * t.Quantity <= 200 + 1e-9 && t.TargetTicks * TickValue * t.Quantity <= 450 + 1e-9;
		Check(sizes, "200/450: ninguna plantilla pasa 200 de riesgo, 450 de objetivo ni 40 micros");

		// Stop móvil: compra x4 desde 1000 (stop 900, objetivo 1225, disparador +112, distancia 111, paso 4).
		BotTrail tr = new BotTrail(1, 1000, p[4]);
		bool m1 = tr.OnPrice(1111);
		bool m2 = tr.OnPrice(1112);
		long s2 = tr.Stop;
		tr.OnPrice(1130);
		Check(!m1 && m2 && s2 == 1001 && tr.Stop == 1017 && tr.Target == 1225,
			"200/450 x4: +111 no mueve; +112 (+224 USD) -> 1001; +130 -> 1017; objetivo 1225");
		BotExitSim e = new BotExitSim(1, 1000, p[4], 1);
		foreach (long px in new long[] { 1060, 1112, 1130, 1125, 1010 }) if (e.OnPrice(px)) break;
		Check(e.Done && e.Reason == "STOP_MOVIDO" && e.TicksPerContract == 16, "200/450 x4: llega a +130 y vuelve: stop movido 1017 -> +16, como p200.py");
		e = new BotExitSim(-1, 5000, p[8], 1);
		bool touch = false;
		foreach (long px in new long[] { 4950, 4889, 4888, 4887 }) { if (e.OnPrice(px)) break; touch = px == 4888 && !e.Done; }
		Check(touch && e.Done && e.Reason == "OBJETIVO" && e.Exit == 4888 && Math.Abs(BotPlans.NetUsd(e.TicksPerContract, 8, TickValue, 1.0) - 440) < 1e-9,
			"200/450 x8 venta: tocar el objetivo (4888) no alcanza; al pasarlo sale en 4888: 112 ticks -> +448 menos 8 de comisión = 440");
		e = new BotExitSim(1, 1000, p[1], 1);
		foreach (long px in new long[] { 800, 601, 600 }) if (e.OnPrice(px)) break;
		Check(e.Done && e.Reason == "STOP" && Math.Abs(BotPlans.NetUsd(e.TicksPerContract, 1, TickValue, 1.0) + 201.5) < 1e-9,
			"200/450 x1: stop a 400 ticks -> -200 - 0,50 de deslizamiento - 1 de comisión = -201,50");

		// La cuenta simulada es la 50K (DLL 1.200, consistencia 40 %).
		BotLucidSim s = BotLucidSim.ForPlan(p2);
		Check(s.Start == 50000 && s.MllUsd == 2000 && s.TrailLock == 52100 && s.TargetUsd == 3000 && s.DllUsd == 1200 && s.Consistency == 0.40,
			"200/450: cuenta simulada 50K (objetivo 3.000, MLL 2.000, bloqueo 52.100, DLL 1.200, consistencia 40 %)");
		for (int i = 0; i < 9; i++) s.AddDay(true, -212, -212);
		bool alive9 = s.Result == "SIN_TERMINAR" && Math.Abs(s.Balance - 48092) < 1e-9;
		s.AddDay(true, -212, -212);
		Check(alive9 && s.Result == "QUEMADA" && s.EndDay == 10, "200/450: 9 stops de x8 (-212) dejan 48.092; el 10º toca el MLL de 48.000 (como p200.py)");
		s = BotLucidSim.ForPlan(p2);
		s.AddDay(true, 2000, -50);
		s.AddDay(true, 1100, -50);
		bool held = s.Result == "SIN_TERMINAR";
		s.AddDay(true, 1000, -50);
		bool held2 = s.Result == "SIN_TERMINAR";
		s.AddDay(true, 1000, -50);
		Check(held && held2 && s.Result == "PASA" && s.EndDay == 4,
			"200/450: +2.000 +1.100 llega a 3.100 y no pasa (consistencia 40 %); con 4.100 tampoco (2.000 > 1.640); con 5.100 pasa el día 4");

		// Protección de saldo antes de abrir: riesgo 200 + 20 % = 240; protecciones de 50K.
		Check(Math.Abs(BotAccounts.RoomNeeded(p2) - 240) < 1e-9 && BotAccounts.EntryLock(p2, 50000, 48000) == null
			&& BotAccounts.EntryLock(p2, 48240, 48000) == null && BotAccounts.EntryLock(p2, 48239.99, 48000) != null
			&& BotAccounts.EntryLock(p2, 48239.99, 48000).Contains("240"),
			"200/450: abre desde 240 de margen (riesgo 200 + 20 %), no con 239,99 y dice que hacen falta 240");
		double bal = 50000;
		int stops = 0;
		while (BotAccounts.EntryLock(p2, bal, 48000) == null && stops < 50) { bal -= 212; stops++; }
		Check(stops == 9 && Math.Abs(bal - 48092) < 1e-9, "200/450: una 50K nueva abre el 9º stop con margen 304 y después no (margen 92): sigue viva en 48.092");
		string w25 = BotAccounts.EntryLock(p2, 25000, 24000);
		Check(w25 != null && w25.Contains("50K") && BotAccounts.EntryLock(p2, 56001, 50000) != null && BotAccounts.EntryLock(p2, 56000, 50000) == null,
			"CONTROL 200/450: en una 25K no abre (plan de 50K); un límite mal cargado (margen > 6.000) no abre; 6.000 sí");
	}

	/// <summary>Bot 0.7.0: el stop y el objetivo se pueden mover a mano. Secuencias SINTÉTICAS de estados de NinjaTrader (las que se
	/// vieron en el registro del 08/12 con Tradovate) para BotOrderWatch y las reglas de BotExits, con controles negativos.</summary>
	private static void ManualChecks()
	{
		BotOrderNews n;
		long px;
		const BotOrderState P = BotOrderState.Pending, L = BotOrderState.Live;

		// Colocación del bot: Submitted -> Accepted -> Working al precio pedido = nada manual.
		BotOrderWatch w = new BotOrderWatch();
		Check(BotExits.NeedsSend(w, 1000, 1, out px) && px == 1000, "manual: sin enviar todavía -> hay que colocarla al precio del bot");
		w.Request(1000, 1);
		Check(!BotExits.NeedsSend(w, 1004, 1, out px), "manual: con un pedido en curso no se envía otro (sin cola de cambios)");
		n = w.Update(P, 1000, 1);
		BotOrderNews n2 = w.Update(L, 1000, 1);
		BotOrderNews n3 = w.Update(L, 1000, 1);
		Check(n == BotOrderNews.None && n2 == BotOrderNews.None && n3 == BotOrderNews.None && !w.Manual && !w.Busy && w.HasLive && w.Live == 1000 && w.Changes == 0,
			"manual: la colocación del bot confirmada no es manual");
		Check(!BotExits.NeedsSend(w, 1000, 1, out px), "manual: el precio ya es el de la regla -> no se envía nada");

		// Cambio del bot (la regla movió el stop): ChangePending -> ChangeSubmitted -> Accepted -> Working al precio nuevo.
		Check(BotExits.NeedsSend(w, 1004, 1, out px) && px == 1004, "manual: la regla movió el stop -> se envía el precio nuevo");
		w.Request(1004, 1);
		Check(!BotExits.NeedsSend(w, 1008, 1, out px), "manual: con un cambio en curso no se manda otro aunque la regla siga moviéndose (08/12: miles en cola)");
		n = w.Update(P, 1004, 1); n2 = w.Update(P, 1004, 1); n3 = w.Update(L, 1004, 1);
		Check(n == BotOrderNews.None && n2 == BotOrderNews.None && n3 == BotOrderNews.None && !w.Manual && w.Live == 1004 && w.Changes == 1,
			"manual: un cambio del bot confirmado no es manual y cuenta un movimiento");
		// Un Working viejo que llega antes de que el cambio empiece no es del usuario.
		w.Request(1008, 1);
		n = w.Update(L, 1004, 1);
		Check(n == BotOrderNews.None && w.Busy && !w.Manual, "manual: un estado anterior al pedido no se toma como cambio manual");
		w.Update(P, 1008, 1); w.Update(L, 1008, 1);

		// El usuario arrastra el stop (sin pedido del bot): se detecta por el precio confirmado.
		n = w.Update(P, 1008, 1);
		Check(n == BotOrderNews.ManualChange && w.Manual, "manual: un cambio que empieza sin pedido del bot es del usuario");
		n2 = w.Update(L, 990, 1);
		Check(n2 == BotOrderNews.None && w.Live == 990, "manual: el precio del usuario queda como el vivo (y no se avisa dos veces)");
		Check(!BotExits.NeedsSend(w, 1012, 1, out px), "manual: con el stop a mano la regla ya no lo mueve");
		Check(BotExits.NeedsSend(w, 1012, 2, out px) && px == 990, "manual: si cambia la posición solo se ajusta la cantidad, al precio del usuario");

		// Caso del 08/12: el cambio del usuario llega como Pending y NinjaTrader confirma el precio VIEJO; igual es manual.
		BotOrderWatch q = new BotOrderWatch();
		q.Request(10675, 1); q.Update(P, 10675, 1); q.Update(L, 10675, 1);
		n = q.Update(P, 10675, 1);
		n2 = q.Update(L, 10675, 1);
		Check(n == BotOrderNews.ManualChange && n2 == BotOrderNews.None && q.Manual && !BotExits.NeedsSend(q, 10679, 1, out px),
			"manual: cambio del usuario con el precio viejo informado (08/12) -> manual y el bot no lo pisa");

		// Con el precio pedido conocido: el del usuario (08/12: pidió 10671 con 10675 vivo) es manual y queda anotado; un «Change
		// submitted» repetido al mismo precio vivo (08/12, 11:36:40) no lo es.
		BotOrderWatch k = new BotOrderWatch();
		k.Request(10675, 1); k.Update(P, 10675, 1); k.Update(L, 10675, 1);
		n = k.Update(P, 10675, 1, 10675);
		n2 = k.Update(L, 10675, 1);
		Check(n == BotOrderNews.None && n2 == BotOrderNews.None && !k.Manual, "manual: cambio repetido al mismo precio vivo (sin pedido del bot) no es del usuario");
		n = k.Update(P, 10675, 1, 10671);
		n2 = k.Update(L, 10675, 1);
		Check(n == BotOrderNews.ManualChange && n2 == BotOrderNews.None && k.Manual && k.UserAsked == 10671 && !BotExits.NeedsSend(k, 10679, 1, out px),
			"manual: el usuario pide otro precio -> manual con su precio anotado, aunque se informe el viejo");

		// Precio confirmado distinto sin ningún Pending visto (otro camino del adaptador) = manual.
		BotOrderWatch r = new BotOrderWatch();
		r.Request(500, 1); r.Update(P, 500, 1); r.Update(L, 500, 1);
		Check(r.Update(L, 496, 1) == BotOrderNews.ManualChange && r.Manual, "manual: precio confirmado distinto sin pedido del bot = manual");
		// Pedido del bot confirmado con otro precio (el usuario se cruzó con el cambio) = manual.
		BotOrderWatch s = new BotOrderWatch();
		s.Request(500, 1); s.Update(P, 500, 1); s.Update(L, 500, 1);
		s.Request(504, 1); s.Update(P, 504, 1);
		Check(s.Update(L, 498, 1) == BotOrderNews.ManualChange, "manual: pedido del bot confirmado con otro precio = manual");

		// Control negativo: la cantidad sola (ejecución parcial) no es un cambio manual.
		BotOrderWatch pf = new BotOrderWatch();
		pf.Request(700, 3); pf.Update(P, 700, 3); pf.Update(L, 700, 3);
		n = pf.Update(BotOrderState.PartFilled, 700, 1);
		Check(n == BotOrderNews.None && !pf.Manual && pf.PartFilled && pf.LiveQty == 1 && !BotExits.NeedsSend(pf, 700, 1, out px),
			"manual: una ejecución parcial no es manual y la orden que se ejecuta no se toca");

		// Cancelaciones: la del bot no es del usuario; la otra sí. Actualizaciones tardías se ignoran.
		BotOrderWatch c = new BotOrderWatch();
		c.Request(800, 1); c.Update(P, 800, 1); c.Update(L, 800, 1);
		c.RequestCancel();
		Check(c.Update(BotOrderState.Other, 800, 1) == BotOrderNews.None && c.Update(BotOrderState.Cancelled, 800, 1) == BotOrderNews.None && !c.CancelledByUser && c.Done,
			"manual: la cancelación pedida por el bot no es del usuario");
		Check(c.Update(L, 790, 1) == BotOrderNews.None && !c.Manual, "manual: una actualización tardía de una orden terminada se ignora");
		BotOrderWatch u = new BotOrderWatch();
		u.Request(800, 1); u.Update(P, 800, 1); u.Update(L, 800, 1);
		n = u.Update(BotOrderState.Other, 800, 1);
		n2 = u.Update(BotOrderState.Cancelled, 800, 1);
		Check(n == BotOrderNews.None && n2 == BotOrderNews.ManualCancel && u.CancelledByUser && !BotExits.NeedsSend(u, 800, 1, out px),
			"manual: el usuario cancela el stop -> ManualCancel y no se repone solo en cada tick");
		// NinjaTrader reemplaza la orden (la vieja figura cancelada y aparece otra con el mismo nombre): se sigue con la nueva,
		// conserva el precio del usuario y no se vuelve a enviar.
		BotOrderWatch rp = new BotOrderWatch();
		rp.Request(800, 1); rp.Update(P, 800, 1); rp.Update(L, 800, 1);
		rp.Update(P, 800, 1); rp.Update(L, 795, 1);
		rp.Update(BotOrderState.Cancelled, 795, 1);
		rp.Adopt();
		n = rp.Update(P, 795, 1); n2 = rp.Update(L, 795, 1);
		Check(n == BotOrderNews.None && n2 == BotOrderNews.None && rp.Manual && !rp.Done && !rp.CancelledByUser && rp.Live == 795
			&& !BotExits.NeedsSend(rp, 812, 1, out px), "manual: orden reemplazada por NinjaTrader -> se adopta, sin avisos ni reenvío");
		BotOrderWatch ad = new BotOrderWatch();
		ad.Request(800, 1); ad.Update(P, 800, 1); ad.Update(L, 800, 1);
		ad.Update(BotOrderState.Cancelled, 800, 1);
		ad.Adopt();
		Check(!BotExits.NeedsSend(ad, 804, 1, out px), "manual: adoptada todavía sin confirmar -> no se envía otra");
		// Rechazo y ejecución terminan la orden.
		BotOrderWatch rj = new BotOrderWatch();
		rj.Request(900, 1); rj.Update(P, 900, 1);
		Check(rj.Update(BotOrderState.Rejected, 900, 1) == BotOrderNews.None && rj.Done && !BotExits.NeedsSend(rj, 900, 1, out px), "manual: rechazada = terminada");
		BotOrderWatch fl = new BotOrderWatch();
		fl.Request(900, 1); fl.Update(P, 900, 1); fl.Update(L, 900, 1);
		Check(fl.Update(BotOrderState.Filled, 900, 1) == BotOrderNews.None && fl.Filled && fl.Done, "manual: ejecutada = terminada");
		Check(!BotExits.NeedsSend(null, 900, 0, out px), "manual: sin posición no se envía nada");

		// Salidas a mercado sin dar vuelta la cuenta.
		Check(BotExits.SafeExitQty(1, 2, 2) == 2 && BotExits.SafeExitQty(1, 2, 5) == 2, "salida: comprado, la cuenta tiene lo del bot o más -> cierra lo del bot");
		Check(BotExits.SafeExitQty(1, 2, 1) == 1, "salida: el usuario cerró uno de dos a mano -> cierra solo el que queda");
		Check(BotExits.SafeExitQty(1, 2, 0) == 0 && BotExits.SafeExitQty(1, 2, -1) == 0, "salida: la cuenta sin la posición (o al revés) -> no manda nada");
		Check(BotExits.SafeExitQty(-1, 3, -3) == 3 && BotExits.SafeExitQty(-1, 3, -1) == 1 && BotExits.SafeExitQty(-1, 3, 2) == 0, "salida: vendido, mismas reglas");
		Check(BotExits.SafeExitQty(1, 0, 3) == 0, "salida: el bot sin posición no cierra nada (la posición de la cuenta no es suya)");
		// Cantidad del stop y del objetivo: nunca más que la cuenta en esa dirección (cierre parcial a mano).
		Check(BotExits.ProtectQty(1, 2, 2) == 2 && BotExits.ProtectQty(1, 2, 5) == 2, "protección: la cuenta tiene lo del bot o más -> lo del bot");
		Check(BotExits.ProtectQty(1, 2, 1) == 1 && BotExits.ProtectQty(-1, 3, -2) == 2, "protección: el usuario cerró una parte a mano -> lo que queda en la cuenta");
		Check(BotExits.ProtectQty(1, 2, 0) == 2 && BotExits.ProtectQty(1, 2, -1) == 2, "protección: cuenta sin la posición (instante de la ejecución) -> lo del bot; el cierre a mano lo decide la espera");
		Check(BotExits.ProtectQty(1, 0, 2) == 0, "protección: el bot sin posición -> 0");
		Check(BotExits.ManualGraceSeconds >= 1 && BotExits.ManualGraceSeconds <= 5, "manual: espera de 1 a 5 s antes de dar por cerrada a mano o reponer");

		// 0.8.1: al apagarse la estrategia se cancela la orden de entrada que siga en el mercado (09/12: la límite de H2 de la
		// 50K-Warning quedó viva con el bot deshabilitado y se ejecutó sin stop).
		Check(BotExits.EntryLeftAtStop(true, false, BotOrderState.Live, 3, 0), "al apagar: límite de entrada viva sin ejecutar -> se cancela (caso del 09/12)");
		Check(BotExits.EntryLeftAtStop(true, false, BotOrderState.Pending, 3, 0), "al apagar: entrada enviada o cambiando de precio (Pending) -> se cancela");
		Check(BotExits.EntryLeftAtStop(true, false, BotOrderState.PartFilled, 3, 1), "al apagar: entrada ejecutada en parte -> se cancela lo que falta");
		Check(!BotExits.EntryLeftAtStop(true, false, BotOrderState.Filled, 3, 3), "al apagar: entrada ejecutada -> nada (el stop y el objetivo quedan)");
		Check(!BotExits.EntryLeftAtStop(true, false, BotOrderState.PartFilled, 3, 3), "al apagar: sin nada por ejecutar -> nada");
		Check(!BotExits.EntryLeftAtStop(true, false, BotOrderState.Cancelled, 3, 0) && !BotExits.EntryLeftAtStop(true, false, BotOrderState.Rejected, 3, 0)
			&& !BotExits.EntryLeftAtStop(true, false, BotOrderState.Other, 3, 0), "al apagar: cancelada, rechazada o ya cancelándose -> nada");
		Check(!BotExits.EntryLeftAtStop(false, false, BotOrderState.Live, 3, 0), "al apagar: la estrategia nunca llegó a tiempo real -> nada");
		Check(!BotExits.EntryLeftAtStop(true, true, BotOrderState.Live, 3, 0), "al apagar: orden del recorrido histórico (no está en la cuenta) -> nada");
	}

	/// <summary>caminos.csv: id,plan,cantidad,direccion,entrada,precios (separados por ';'). obtenido.csv: id,salida,motivo,ticks,movido.</summary>
	private static int Trail(string dir)
	{
		string inPath = Path.Combine(dir, "caminos.csv");
		if (!File.Exists(inPath)) { Console.Error.WriteLine("Falta " + inPath); return 2; }
		StringBuilder sb = new StringBuilder();
		sb.Append("id,salida,motivo,ticks,movido\n");
		int n = 0;
		bool header = true;
		foreach (string line in File.ReadLines(inPath, Encoding.UTF8))
		{
			if (header) { header = false; continue; }
			if (line.Length == 0) continue;
			string[] f = line.Split(',');
			BotPlan plan = (BotPlan)Enum.Parse(typeof(BotPlan), f[1]);
			BotTemplate t = BotPlans.Build(plan, int.Parse(f[2], Inv), TickValue);
			int d = int.Parse(f[3], Inv);
			long entry = long.Parse(f[4], Inv);
			BotExitSim e = new BotExitSim(d, entry, t, 1);
			long last = entry;
			foreach (string p in f[5].Split(';'))
			{
				last = long.Parse(p, Inv);
				if (e.OnPrice(last)) break;
			}
			e.End(last);
			sb.Append(f[0]).Append(',').Append(e.Exit.ToString(Inv)).Append(',').Append(e.Reason).Append(',')
				.Append(e.TicksPerContract.ToString(Inv)).Append(',').Append(e.Trail.Active ? "1" : "0").Append('\n');
			n++;
		}
		File.WriteAllText(Path.Combine(dir, "obtenido.csv"), sb.ToString(), new UTF8Encoding(false));
		Console.WriteLine("BotCheck trail: " + n + " caminos SINTÉTICOS -> " + Path.Combine(dir, "obtenido.csv"));
		return 0;
	}
}
