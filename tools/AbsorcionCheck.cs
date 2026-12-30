// AbsorcionCheck - prueba src/AbsorcionCore.cs (lo que marca el indicador MNQAbsorcion) fuera de NinjaTrader.
//   AbsorcionCheck.exe
//       pruebas internas con ticks SINTÉTICOS: lado, velas de 1 minuto, cada condición de la absorción en su borde, horario,
//       niveles (ayer, noche, día, VWAP), día evaluable, lunes con viernes, feriado, sesión incompleta, verano, índices repetidos.
//   AbsorcionCheck.exe ticks <ticks.csv> <senales.csv> <dias.csv> [--tz "<zona de NinjaTrader>"] [--borde N]
//       pasa CADA fila de un archivo de ticks (t_nt,precio_ticks,volumen,bid_ticks,ask_ticks; t_nt = hora de NinjaTrader en unidades
//       de 100 ns) por la misma clase que usa el indicador y escribe las señales y una fila por fecha operativa.
//       tools/absorcion.py las contrasta con su propia cuenta, hecha aparte en Python.
// No usa NinjaTrader.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using MnqAmt.Core;
using MnqAmt.Absorcion;

static class AbsorcionCheck
{
	static int fails, checks;
	static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
	const double Tick = 0.25;
	const string ArgTz = "Argentina Standard Time";
	const long B = 104000;                     // 26.000,00 en ticks: precio base de la sesión de «ayer»
	static readonly TimeZoneInfo NyTz = SessionClock.FindNewYork();
	static readonly TimeZoneInfo NtTz = TimeZoneInfo.FindSystemTimeZoneById(ArgTz);

	static void Check(bool cond, string name)
	{
		checks++;
		if (!cond) { fails++; Console.WriteLine("FALLA: " + name); }
	}

	/// <summary>Hora de NinjaTrader (Argentina) de una hora de Nueva York.</summary>
	static DateTime Nt(DateTime day, int minuteOfDay, int second, int ms)
	{
		DateTime ny = day.Date.AddMinutes(minuteOfDay).AddSeconds(second).AddMilliseconds(ms);
		return TimeZoneInfo.ConvertTime(DateTime.SpecifyKind(ny, DateTimeKind.Unspecified), NyTz, NtTz);
	}

	sealed class Feed
	{
		public readonly AbsEngine E = new AbsEngine(Tick, new SessionClock(NyTz), NtTz);
		public long Index = -1, RthPv, RthVol;
		DateTime rthDay = DateTime.MinValue;

		/// <summary>side: +1 compra al ask, -1 venta al bid, 0 adentro del spread.</summary>
		public bool T(DateTime day, int minuteOfDay, int second, int ms, long priceTicks, long vol, int side)
		{
			double p = priceTicks * Tick, bid, ask;
			if (side > 0) { bid = p - Tick; ask = p; }
			else if (side < 0) { bid = p; ask = p + Tick; }
			else { bid = p - Tick; ask = p + Tick; }
			if (minuteOfDay >= 570 && minuteOfDay < 960)
			{
				if (day.Date != rthDay) { rthDay = day.Date; RthPv = 0; RthVol = 0; }
				RthPv += priceTicks * vol;
				RthVol += vol;
			}
			return E.Add(++Index, Nt(day, minuteOfDay, second, ms), p, vol, bid, ask, false);
		}

		/// <summary>Sesión regular pareja: cada minuto una venta de 3 en 'price' y una compra de 3 en price + 8 (rango 8, delta 0).</summary>
		public void FullDay(DateTime day, long price, int from = 0, int to = 389)
		{
			for (int m = from; m <= to; m++)
			{
				T(day, 570 + m, 5, 0, price, 3, -1);
				T(day, 570 + m, 30, 0, price + 8, 3, 1);
			}
		}

		/// <summary>Velas tranquilas: una compra de 'delta' en 'price' y 1 contrato sin lado en price + 8 (rango 8, delta = +delta).</summary>
		public void Quiet(DateTime day, int from, int to, long price, long delta)
		{
			for (int m = from; m <= to; m++)
			{
				T(day, 570 + m, 5, 0, price, delta, 1);
				T(day, 570 + m, 30, 0, price + 8, 1, 0);
			}
		}

		/// <summary>Vela con absorción compradora: abre en top, vende 'each' en los tres precios de abajo (low = top - depth) y cierra en low + closeUp.</summary>
		public void AbsorbBuy(DateTime day, int minute, long top, long depth, long each, long closeUp)
		{
			long low = top - depth;
			T(day, 570 + minute, 1, 0, top, 1, 0);
			T(day, 570 + minute, 10, 0, low + 2, each, -1);
			T(day, 570 + minute, 11, 0, low + 1, each, -1);
			T(day, 570 + minute, 12, 0, low, each, -1);
			T(day, 570 + minute, 40, 0, low + closeUp, 1, 0);
		}

		/// <summary>Espejo: abre en bottom, compra 'each' en los tres precios de arriba (high = bottom + height) y cierra en high - closeDown.</summary>
		public void AbsorbSell(DateTime day, int minute, long bottom, long height, long each, long closeDown)
		{
			long high = bottom + height;
			T(day, 570 + minute, 1, 0, bottom, 1, 0);
			T(day, 570 + minute, 10, 0, high - 2, each, 1);
			T(day, 570 + minute, 11, 0, high - 1, each, 1);
			T(day, 570 + minute, 12, 0, high, each, 1);
			T(day, 570 + minute, 40, 0, high - closeDown, 1, 0);
		}
	}

	static readonly DateTime Fri = new DateTime(2026, 11, 20), Mon = new DateTime(2026, 11, 23), Tue = new DateTime(2026, 11, 24), Wed = new DateTime(2026, 11, 25);

	/// <summary>Lunes completo en B (niveles: máximo B + 8, mínimo B, VAH B + 8, VAL B, POC B; U = 8), noche en 'night' y martes tranquilo en P hasta el minuto 'quietTo'.</summary>
	static Feed Base(long p, int quietTo, long quietDelta = 4, long night = B + 60)
	{
		var f = new Feed();
		f.FullDay(Mon, B);
		f.T(Mon, 16 * 60 + 30, 0, 0, B + 4, 1, 0);          // 16:30: la sesión regular del lunes ya terminó
		f.T(Mon, 20 * 60, 0, 0, night, 2, 0);               // 20:00 del lunes: noche del martes
		f.T(Tue, 8 * 60, 0, 0, night, 2, 0);
		f.Quiet(Tue, 0, quietTo, p, quietDelta);
		return f;
	}

	static AbsSignal Only(Feed f)
	{
		return f.E.Signals.Count == 1 ? f.E.Signals[0] : null;
	}

	static int Main(string[] args)
	{
		if (args.Length >= 1 && args[0] == "ticks")
			return Ticks(args);
		if (args.Length != 0) { Console.Error.WriteLine("uso: AbsorcionCheck [ticks <ticks.csv> <senales.csv> <dias.csv>] [--tz zona] [--borde N]"); return 2; }
		SelfTest();
		Console.WriteLine("AbsorcionCheck: pruebas internas " + (checks - fails) + " ok, " + fails + " fallas (C#, src/AbsorcionCore.cs, " + AbsRule.Version + ")");
		return fails == 0 ? 0 : 1;
	}

	static void SelfTest()
	{
		// 1) Lado por cotización, dos veces la mediana y día hábil anterior.
		Check(AbsRule.Side(100, 99, 100) == 1 && AbsRule.Side(101, 99, 100) == 1 && AbsRule.Side(99, 99, 100) == -1 && AbsRule.Side(98, 99, 100) == -1, "lado: en el ask o arriba compra, en el bid o abajo venta");
		Check(AbsRule.Side(100, 99, 101) == 0 && AbsRule.Side(100, 100, 100) == 0 && AbsRule.Side(100, 101, 100) == 0 && AbsRule.Side(100, 0, 0) == 0, "lado: adentro del spread, bloqueada, cruzada o sin cotización -> sin lado");
		Check(AbsRule.TwiceMedian(new List<long> { 5, 1, 9 }) == 10 && AbsRule.TwiceMedian(new List<long> { 4, 1, 9, 6 }) == 10 && AbsRule.TwiceMedian(new List<long> { 3, 4 }) == 7 && AbsRule.TwiceMedian(new List<long>()) == 0,
			"dos veces la mediana: impar 2 x el del medio, par la suma de los dos del medio");
		Check(AbsRule.PrevWeekday(Mon) == Fri && AbsRule.PrevWeekday(Tue) == Mon && AbsRule.PrevWeekday(new DateTime(2026, 11, 22)) == Fri, "día hábil anterior: del lunes (y del domingo) el viernes");

		// 2) Caso base: absorción compradora en el mínimo de ayer. Martes en B + 14; la vela 09:55 baja 16 ticks, venden 3 x 20 abajo y cierra 12 arriba del mínimo.
		Feed f = Base(B + 14, 24);
		f.AbsorbBuy(Tue, 25, B + 14, 16, 20, 12);
		Check(f.E.Signals.Count == 0, "la vela todavía no cerró: sin señal");
		f.Quiet(Tue, 26, 26, B + 14, 4);
		AbsSignal s = Only(f);
		Check(s != null && s.Side == 1 && s.Minute == 26 && s.RefTicks == B - 2 && s.Net == 60 && s.Threshold == 30 && s.HighTicks == B + 14 && s.LowTicks == B - 2 && s.LastTicks == B + 10,
			"caso base: compradora, minuto 26, referencia en el mínimo, venta neta 60, umbral 30");
		Check(s != null && s.Evaluable && s.AtLevel && s.Level == "MIN_AYER" && s.UTimes2 == 16 && s.TradeDate == Tue && s.CloseNt == new DateTime(2026, 11, 24, 11, 56, 0),
			"caso base: en un nivel (mínimo de ayer, a 2 ticks con tolerancia 4), U = 8, cierra 09:56 ET = 11:56 de la gráfica");
		AbsSummary mon = f.E.SummaryOf(Mon);
		Check(mon != null && mon.Complete && mon.Bars == 390 && mon.HighTicks == B + 8 && mon.LowTicks == B && mon.PocTicks == B && mon.ValTicks == B && mon.VahTicks == B + 8 && mon.UTimes2 == 16
			&& mon.FirstMinute == 0 && mon.LastMinute == 389, "resumen de ayer: 390 velas, máximo, mínimo, POC, VAL, VAH y U");
		Check(f.E.Current.TradeDate == Tue && f.E.Current.Prev == mon && f.E.Current.NightAny && f.E.Current.NightHighTicks == B + 60 && f.E.Current.NightLowTicks == B + 60
			&& f.E.Current.Absorptions == 1 && f.E.Current.AtLevel == 1, "día en curso: niveles de ayer, noche y cuentas");
		string row = AbsCsv.Format(s);
		Check(row == "2026-11-24,1,26,2026-11-24T11:56:00.0000000,103998,60,30,104014,103998,104010,1,1,MIN_AYER,16,HIST", "fila del registro: " + row);
		Check(AbsCsv.Header.Split(',').Length == row.Split(',').Length, "el encabezado tiene tantas columnas como la fila");
		string dayRow = AbsCsv.FormatDay(f.E.Days[0]);
		Check(dayRow == "2026-11-23,0,,,1,390,0,389,1,1,104008,104000,104008,104000,104000,16,,0,0", "fila del día de ayer: " + dayRow);
		Check(AbsCsv.DayHeader.Split(',').Length == dayRow.Split(',').Length, "el encabezado de los días tiene tantas columnas como la fila");

		// 3) Cada condición en su borde.
		f = Base(B + 14, 24); f.AbsorbBuy(Tue, 25, B + 14, 16, 20, 7); f.Quiet(Tue, 26, 26, B + 14, 4);
		Check(f.E.Signals.Count == 0, "cierra en la mitad de abajo (7 de 16): sin señal");
		f = Base(B + 14, 24); f.AbsorbBuy(Tue, 25, B + 14, 16, 20, 8); f.Quiet(Tue, 26, 26, B + 14, 4);
		Check(f.E.Signals.Count == 1, "cierra justo en la mitad (8 de 16): señal");
		f = Base(B + 14, 24); f.AbsorbBuy(Tue, 25, B + 14, 11, 20, 9); f.Quiet(Tue, 26, 26, B + 14, 4);
		Check(f.E.Signals.Count == 0, "rango de 11 ticks: sin señal");
		f = Base(B + 14, 24); f.AbsorbBuy(Tue, 25, B + 14, 12, 20, 9); f.Quiet(Tue, 26, 26, B + 14, 4);
		Check(f.E.Signals.Count == 1 && f.E.Signals[0].RefTicks == B + 2, "rango de 12 ticks: señal");
		f = Base(B + 14, 24); f.AbsorbBuy(Tue, 25, B + 14, 16, 9, 12); f.Quiet(Tue, 26, 26, B + 14, 4);
		Check(f.E.Signals.Count == 0, "venta neta 27 (piso 30): sin señal");
		f = Base(B + 14, 24); f.AbsorbBuy(Tue, 25, B + 14, 16, 10, 12); f.Quiet(Tue, 26, 26, B + 14, 4);
		Check(f.E.Signals.Count == 1 && f.E.Signals[0].Net == 30, "venta neta 30: señal");
		f = Base(B + 14, 24, 45); f.AbsorbBuy(Tue, 25, B + 14, 16, 29, 12); f.Quiet(Tue, 26, 26, B + 14, 45);
		Check(f.E.Signals.Count == 0, "delta típico 45: umbral 90, venta neta 87 -> sin señal");
		f = Base(B + 14, 24, 45); f.AbsorbBuy(Tue, 25, B + 14, 16, 30, 12); f.Quiet(Tue, 26, 26, B + 14, 45);
		Check(f.E.Signals.Count == 1 && f.E.Signals[0].Threshold == 90 && f.E.Signals[0].Net == 90, "delta típico 45: umbral 90, venta neta 90 -> señal");
		// El mínimo tiene que ser nuevo respecto de las 10 velas anteriores (de la 15 a la 24): la 14 no cuenta, la 15 sí.
		f = Base(B + 14, 13); f.Quiet(Tue, 14, 14, B - 10, 4); f.Quiet(Tue, 15, 24, B + 14, 4); f.AbsorbBuy(Tue, 25, B + 14, 16, 20, 12); f.Quiet(Tue, 26, 26, B + 14, 4);
		Check(f.E.Signals.Count == 1, "un mínimo más bajo 11 velas atrás no impide la señal");
		f = Base(B + 14, 14); f.Quiet(Tue, 15, 15, B - 10, 4); f.Quiet(Tue, 16, 24, B + 14, 4); f.AbsorbBuy(Tue, 25, B + 14, 16, 20, 12); f.Quiet(Tue, 26, 26, B + 14, 4);
		Check(f.E.Signals.Count == 0, "un mínimo más bajo 10 velas atrás: no es mínimo nuevo, sin señal");
		// Un tick en el tercio de abajo que compra resta; uno más arriba del tercio no cuenta.
		f = Base(B + 14, 24); f.AbsorbBuy(Tue, 25, B + 14, 16, 20, 12); f.T(Tue, 595, 45, 0, B + 3, 31, 1); f.T(Tue, 595, 50, 0, B + 10, 1, 0); f.Quiet(Tue, 26, 26, B + 14, 4);
		Check(f.E.Signals.Count == 0, "compras de 31 en el tercio de abajo (hasta mínimo + 5): venta neta 29, sin señal");
		f = Base(B + 14, 24); f.AbsorbBuy(Tue, 25, B + 14, 16, 20, 12); f.T(Tue, 595, 45, 0, B + 4, 500, 1); f.T(Tue, 595, 50, 0, B + 10, 1, 0); f.Quiet(Tue, 26, 26, B + 14, 4);
		Check(f.E.Signals.Count == 1 && f.E.Signals[0].Net == 60, "compras un tick más arriba del tercio: no cuentan");

		// 4) Horario: primera vela posible 09:50-09:51 con 20 velas antes; última, la que cierra 15:30.
		f = Base(B + 14, 18); f.AbsorbBuy(Tue, 19, B + 14, 16, 20, 12); f.Quiet(Tue, 20, 20, B + 14, 4);
		Check(f.E.Signals.Count == 0, "vela 09:49-09:50 (minuto 19): demasiado temprano");
		f = Base(B + 14, 19); f.AbsorbBuy(Tue, 20, B + 14, 16, 20, 12); f.Quiet(Tue, 21, 21, B + 14, 4);
		Check(f.E.Signals.Count == 1 && f.E.Signals[0].Minute == 21 && f.E.Signals[0].CloseNt == new DateTime(2026, 11, 24, 11, 51, 0), "vela 09:50-09:51: primera señal posible");
		f = Base(B + 14, 358); f.AbsorbBuy(Tue, 359, B + 14, 16, 20, 12); f.Quiet(Tue, 360, 360, B + 14, 4);
		Check(f.E.Signals.Count == 1 && f.E.Signals[0].Minute == 360, "vela que cierra 15:30: última señal posible");
		f = Base(B + 14, 359); f.AbsorbBuy(Tue, 360, B + 14, 16, 20, 12); f.Quiet(Tue, 361, 361, B + 14, 4);
		Check(f.E.Signals.Count == 0, "vela que cierra 15:31: fuera de horario");
		// Con minutos sin ticks: hacen falta 20 VELAS CON DATOS antes, no 20 minutos.
		f = Base(B + 14, 9); f.Quiet(Tue, 20, 24, B + 14, 4); f.AbsorbBuy(Tue, 25, B + 14, 16, 20, 12); f.Quiet(Tue, 26, 26, B + 14, 4);
		Check(f.E.Signals.Count == 0, "solo 15 velas con datos antes: sin señal");

		// 5) Vendedora (espejo) en el máximo de ayer: martes en B - 10 (máximos en B - 2), la vela sube hasta B + 10.
		f = Base(B - 10, 24); f.AbsorbSell(Tue, 25, B - 6, 16, 20, 12); f.Quiet(Tue, 26, 26, B - 10, 4);
		s = Only(f);
		Check(s != null && s.Side == -1 && s.RefTicks == B + 10 && s.Net == 60 && s.AtLevel && s.Level == "MAX_AYER", "vendedora: referencia en el máximo, compra neta 60 arriba, a 2 ticks del máximo de ayer");

		// 6) Niveles.
		f = Base(B + 200, 24); f.AbsorbBuy(Tue, 25, B + 200, 16, 20, 12); f.Quiet(Tue, 26, 26, B + 200, 4);
		s = Only(f);
		Check(s != null && s.Evaluable && !s.AtLevel && s.Level == "" && f.E.Current.Absorptions == 1 && f.E.Current.AtLevel == 0, "lejos de todo: absorción fuera de nivel");
		f = Base(B + 200, 24, 4, B + 189); f.AbsorbBuy(Tue, 25, B + 200, 16, 20, 12); f.Quiet(Tue, 26, 26, B + 200, 4);
		s = Only(f);
		Check(s != null && s.Evaluable && !s.AtLevel && s.Level == "", "a 5 ticks de la noche (tolerancia 4): fuera de nivel");
		f = Base(B + 200, 24, 4, B + 188); f.AbsorbBuy(Tue, 25, B + 200, 16, 20, 12); f.Quiet(Tue, 26, 26, B + 200, 4);
		s = Only(f);
		Check(s != null && s.AtLevel && s.Level == "MAX_NOCHE", "a 4 ticks de la noche (tolerancia 4, incluida): en nivel; con máximo y mínimo iguales gana el primero de la lista");
		// Mínimo del día antes de la vela: una vela temprana bajó hasta B + 185; la absorción hace el mínimo en B + 184.
		f = Base(B + 200, 1); f.Quiet(Tue, 2, 2, B + 185, 4); f.Quiet(Tue, 3, 24, B + 200, 4); f.AbsorbBuy(Tue, 25, B + 200, 16, 20, 12); f.Quiet(Tue, 26, 26, B + 200, 4);
		s = Only(f);
		Check(s != null && s.AtLevel && s.Level == "MIN_DIA", "a 1 tick del mínimo del día anterior a la vela: en nivel");
		// VWAP antes de la vela: el mínimo del día queda lejos (B + 160) y la vela baja de B + 210 a B + 198 con el VWAP en B + 200.
		// (24 velas con 4 contratos en B + 200 y 1 en B + 208, y una con 4 en B + 160 y 1 en B + 168: 25.000 / 125 = 200.)
		f = Base(B + 200, 1); f.Quiet(Tue, 2, 2, B + 160, 4); f.Quiet(Tue, 3, 24, B + 200, 4);
		double vwap = (double)f.RthPv / f.RthVol;
		f.AbsorbBuy(Tue, 25, B + 210, 12, 20, 9); f.Quiet(Tue, 26, 26, B + 200, 4);
		s = Only(f);
		Check(vwap == B + 200 && s != null && s.RefTicks == B + 198 && s.AtLevel && s.Level == "VWAP", "a 2 ticks del VWAP anterior a la vela (" + (vwap - B).ToString("0.00", Inv) + " sobre la base): en nivel");

		// 7) Día evaluable.
		var g = new Feed();                                    // sin día anterior cargado
		g.Quiet(Tue, 0, 24, B + 14, 4); g.AbsorbBuy(Tue, 25, B + 14, 16, 20, 12); g.Quiet(Tue, 26, 26, B + 14, 4);
		s = Only(g);
		Check(s != null && !s.Evaluable && !s.AtLevel && s.Level == "" && g.E.Current.Prev == null && g.E.Current.PrevProblem == "falta la sesión regular del 23/11" && AbsCsv.Format(s).EndsWith(",0,0,,,HIST"),
			"sin la sesión de ayer: la absorción se registra pero no es evaluable");
		Check(AbsText.DayWarning(g.E.Current) != null && AbsText.DayWarning(f.E.Current) == null, "aviso del día: solo cuando faltan los niveles de ayer");
		g = new Feed();                                        // ayer empezó a las 10:00
		g.FullDay(Mon, B, 30, 389); g.Quiet(Tue, 0, 24, B + 14, 4); g.AbsorbBuy(Tue, 25, B + 14, 16, 20, 12); g.Quiet(Tue, 26, 26, B + 14, 4);
		Check(g.E.Signals.Count == 1 && !g.E.Signals[0].Evaluable && g.E.Current.PrevProblem == "la sesión regular del 23/11 está incompleta" && !g.E.SummaryOf(Mon).Complete, "ayer empezó a las 10:00: incompleta, día no evaluable");
		g = new Feed();                                        // ayer terminó a las 13:00 (cierre anticipado)
		g.FullDay(Mon, B, 0, 209); g.Quiet(Tue, 0, 24, B + 14, 4); g.AbsorbBuy(Tue, 25, B + 14, 16, 20, 12); g.Quiet(Tue, 26, 26, B + 14, 4);
		Check(g.E.Signals.Count == 1 && !g.E.Signals[0].Evaluable && !g.E.SummaryOf(Mon).Complete, "ayer cerró a las 13:00: incompleta, día no evaluable");
		g = new Feed();                                        // empieza 09:34 y termina 15:55: completa
		g.FullDay(Mon, B, 4, 385); g.Quiet(Tue, 0, 24, B + 14, 4); g.AbsorbBuy(Tue, 25, B + 14, 16, 20, 12); g.Quiet(Tue, 26, 26, B + 14, 4);
		Check(g.E.Signals.Count == 1 && g.E.Signals[0].Evaluable && g.E.SummaryOf(Mon).Complete, "ayer de 09:34 a 15:55: completa");
		g = new Feed();                                        // lunes: usa el viernes, con el fin de semana cerrado en el medio
		g.FullDay(Fri, B);
		Check(!g.T(new DateTime(2026, 11, 21), 12 * 60, 0, 0, B + 500, 5, 0) && g.E.ClosedEvents == 1, "sábado: mercado cerrado, el tick no entra");
		g.T(new DateTime(2026, 11, 22), 19 * 60, 0, 0, B + 60, 1, 0);       // domingo 19:00: noche del lunes
		g.Quiet(Mon, 0, 24, B + 14, 4); g.AbsorbBuy(Mon, 25, B + 14, 16, 20, 12); g.Quiet(Mon, 26, 26, B + 14, 4);
		s = Only(g);
		Check(s != null && s.Evaluable && s.Level == "MIN_AYER" && s.TradeDate == Mon && g.E.Current.NightAny && g.E.Current.Prev.TradeDate == Fri, "lunes: los niveles de ayer son los del viernes y la noche empieza el domingo");
		g = new Feed();                                        // feriado: el martes no hubo sesión regular; el miércoles no es evaluable
		g.FullDay(Mon, B);
		g.T(Tue, 8 * 60, 0, 0, B + 60, 1, 0);
		g.Quiet(Wed, 0, 24, B + 14, 4); g.AbsorbBuy(Wed, 25, B + 14, 16, 20, 12); g.Quiet(Wed, 26, 26, B + 14, 4);
		Check(g.E.Signals.Count == 1 && !g.E.Signals[0].Evaluable && g.E.Current.PrevProblem == "falta la sesión regular del 24/11", "después de un día sin sesión regular: no evaluable (no se usa el lunes)");

		// 8) Velas: un tick justo en el límite es de la vela siguiente; la hora que retrocede se suma en la vela en curso.
		f = Base(B + 14, 24); f.AbsorbBuy(Tue, 25, B + 14, 16, 20, 12);
		f.T(Tue, 596, 0, 0, B - 40, 1, 0);                   // 09:56:00,000: ya es la vela siguiente
		s = Only(f);
		Check(s != null && s.LowTicks == B - 2 && f.E.Current.Bars.Count == 27 && f.E.Current.Bars[26].LowTicks == B - 40, "tick a las 09:56:00,000: no entra en la vela 09:55");
		f = Base(B + 14, 24); f.AbsorbBuy(Tue, 25, B + 14, 16, 20, 12);
		f.T(Tue, 594, 59, 0, B - 3, 50, -1);                 // llega tarde con hora de la vela anterior: se suma en la 09:55
		f.T(Tue, 595, 59, 0, B + 10, 1, 0);
		f.Quiet(Tue, 26, 26, B + 14, 4);
		s = Only(f);
		Check(s != null && s.LowTicks == B - 3 && s.Net == 110 && f.E.Current.Bars.Count == 27, "hora que retrocede dentro de la sesión: el tick se suma en la vela en curso");
		// Tick de la sesión regular después de cerrada (16:30 ya llegó): no entra.
		f = Base(B + 14, 24);
		f.T(Tue, 16 * 60 + 30, 0, 0, B, 1, 0);
		Check(!f.T(Tue, 600, 0, 0, B, 1, 0) && f.E.OutOfOrder == 1 && f.E.Current.RthFinished, "tick de la sesión regular que llega después del cierre: fuera de orden");
		Check(!f.T(Mon, 600, 0, 0, B, 1, 0) && f.E.OutOfOrder == 2, "tick de una fecha operativa anterior: fuera de orden");

		// 9) Índices repetidos, saltos e inválidos.
		f = Base(B + 14, 24);
		long before = f.E.Events;
		Check(!f.E.Add(f.Index, Nt(Tue, 596, 0, 0), 26000.0, 5, 25999.75, 26000.0, false) && f.E.Repeated == 1 && f.E.Events == before, "índice repetido: ignorado");
		Check(!f.E.Add(f.Index + 1, Nt(Tue, 596, 0, 0), 26000.0, 0, 25999.75, 26000.0, false) && !f.E.Add(f.Index + 2, Nt(Tue, 596, 0, 0), 26000.10, 5, 25999.75, 26000.0, false) && f.E.InvalidEvents == 2,
			"volumen cero o precio fuera de la grilla: ignorados y contados");
		Check(f.E.Add(f.Index + 10, Nt(Tue, 596, 0, 0), 26000.0, 5, double.NaN, double.NaN, true) && f.E.IndexGaps == 7 && f.E.RtEvents == 1 && f.E.Current.Bars[f.E.Current.Bars.Count - 1].Delta == 0
			&& f.E.Current.Bars[f.E.Current.Bars.Count - 1].Realtime, "salto de índice contado; sin cotización el tick entra sin lado; marca de tiempo real");

		// 10) Verano de Nueva York: el 14/07/2026 (UTC-4) la sesión regular abre a las 10:30 de la gráfica (Argentina UTC-3).
		DateTime jm = new DateTime(2026, 7, 13), jt = new DateTime(2026, 7, 14);
		g = new Feed();
		g.FullDay(jm, B); g.Quiet(jt, 0, 24, B + 14, 4); g.AbsorbBuy(jt, 25, B + 14, 16, 20, 12); g.Quiet(jt, 26, 26, B + 14, 4);
		s = Only(g);
		Check(s != null && s.Evaluable && s.Minute == 26 && s.CloseNt == new DateTime(2026, 7, 14, 10, 56, 0), "verano: la vela 09:55 ET cierra 10:56 en la gráfica");

		// 11) Textos.
		Check(AbsText.LevelLabel("MIN_AYER") == "mín. de ayer" && AbsText.LevelLabel("VWAP") == "VWAP" && AbsText.LevelLabel("X") == "X", "nombres de los niveles");
		Check(AbsText.DayLine(g.E.Current, s) == "Absorción en un nivel: 1 de 1 hoy · última compradora en mín. de ayer · sin ventaja confirmada", "línea del panel: " + AbsText.DayLine(g.E.Current, s));
	}

	// ---------------------------------------------------------------------------------------------------------------
	static int Ticks(string[] args)
	{
		if (args.Length < 4) { Console.Error.WriteLine("uso: AbsorcionCheck ticks <ticks.csv> <senales.csv> <dias.csv> [--tz zona] [--borde N]"); return 2; }
		string path = args[1], outSignals = args[2], outDays = args[3], tzId = ArgTz;
		int border = 0;
		for (int i = 4; i + 1 < args.Length; i += 2)
		{
			if (args[i] == "--tz") tzId = args[i + 1];
			else if (args[i] == "--borde") border = int.Parse(args[i + 1], Inv);
			else { Console.Error.WriteLine("argumento desconocido: " + args[i]); return 2; }
		}
		var engine = new AbsEngine(Tick, new SessionClock(NyTz), TimeZoneInfo.FindSystemTimeZoneById(tzId));
		var tail = new Queue<long[]>();
		long idx = -1, badRows = 0;
		using (var fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite, 1 << 20))
		using (var sr = new StreamReader(fs, Encoding.UTF8, false, 1 << 20))
		{
			string line = sr.ReadLine();
			if (line == null || line.TrimStart('﻿') != "t_nt,precio_ticks,volumen,bid_ticks,ask_ticks") { Console.Error.WriteLine("encabezado inesperado en " + path); return 2; }
			while ((line = sr.ReadLine()) != null)
			{
				string[] c = line.Split(',');
				if (c.Length != 5) { badRows++; continue; }
				idx++;
				long[] r = { idx, long.Parse(c[0], Inv), long.Parse(c[1], Inv), long.Parse(c[2], Inv), long.Parse(c[3], Inv), long.Parse(c[4], Inv) };
				if (border > 0)
				{
					tail.Enqueue(r);
					if (tail.Count > border) tail.Dequeue();
				}
				engine.Add(r[0], new DateTime(r[1]), r[2] * Tick, r[3], r[4] * Tick, r[5] * Tick, false);
			}
		}
		// Borde: los últimos N eventos ofrecidos otra vez (recarga, paso de histórico a vivo) no pueden cambiar nada.
		int signalsBefore = engine.Signals.Count, offered = tail.Count;
		long repeatedBefore = engine.Repeated, rthBefore = engine.RthEvents;
		foreach (long[] r in tail) engine.Add(r[0], new DateTime(r[1]), r[2] * Tick, r[3], r[4] * Tick, r[5] * Tick, false);
		using (var sw = new StreamWriter(outSignals, false, new UTF8Encoding(false)))
		{
			sw.Write(AbsCsv.Header + "\n");
			foreach (AbsSignal s in engine.Signals) sw.Write(AbsCsv.Format(s) + "\n");
		}
		using (var sw = new StreamWriter(outDays, false, new UTF8Encoding(false)))
		{
			sw.Write(AbsCsv.DayHeader + "\n");
			foreach (AbsDay d in engine.Days) sw.Write(AbsCsv.FormatDay(d) + "\n");
		}
		int atLevel = 0, evaluable = 0;
		foreach (AbsSignal s in engine.Signals) { if (s.AtLevel) atLevel++; if (s.Evaluable) evaluable++; }
		Console.WriteLine(string.Format(Inv,
			"AbsorcionCheck ticks: regla={0} filas={1} sesion_regular={2} noche={3} cerrado={4} invalidos={5} fuera_de_orden={6} filas_malas={7} dias={8} absorciones={9} evaluables={10} en_nivel={11} "
			+ "| borde: ofrecidos_de_nuevo={12} ignorados={13}",
			AbsRule.Version, engine.Events, rthBefore, engine.NightEvents, engine.ClosedEvents, engine.InvalidEvents, engine.OutOfOrder, badRows, engine.Days.Count, signalsBefore, evaluable, atLevel,
			offered, engine.Repeated - repeatedBefore));
		return (engine.Signals.Count == signalsBefore && engine.Repeated - repeatedBefore == offered && engine.RthEvents == rthBefore) ? 0 : 1;
	}
}
