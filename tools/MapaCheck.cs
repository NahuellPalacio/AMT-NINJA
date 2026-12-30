// MapaCheck - aplica src/MapaCore.cs (los nodos del indicador MNQMapa) a los perfiles que genera tools/mapa_cruce.py y
// escribe obtenido.csv; mapa_cruce.py lo compara con tools/volumen_amt.py (find_nodes, VOL-v1). También corre pruebas
// internas de los tramos del histograma y de la ubicación de la apertura. No usa NinjaTrader.
// 0.4.0: además escribe obtenido_filas.csv con las filas del perfil que se dibuja (ProfileRows: filas, POC por fila, área de
// valor por filas y agrupado), que mapa_cruce.py recalcula por su cuenta; el alto de fila y el agrupado de cada perfil salen de su
// número de orden (las dos listas de abajo, iguales en mapa_cruce.py).
// Uso: MapaCheck.exe <carpeta con perfiles.csv>

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using MnqAmt.Mapa;

static class MapaCheck
{
	static int fails, checks;

	static void Check(bool cond, string name)
	{
		checks++;
		if (!cond) { fails++; Console.WriteLine("FALLA: " + name); }
	}

	static readonly int[] RowTicksByOrder = { 20, 8, 4, 40, 1 };
	static readonly int[] MultByOrder = { 1, 2, 4, 10 };

	static long Checksum(long[] v)
	{
		long s = 0;
		for (int i = 0; i < v.Length; i++) s = (s + (i + 1) % 1000000007L * (v[i] % 1000000007L)) % 1000000007L;
		return s;
	}

	static void RowTests()
	{
		// Filas del perfil (valores calculados a mano)
		ProfileRows r = ProfileRows.Build(10, new long[] { 1, 2, 3, 4, 5, 6, 7 }, 4);  // ticks 10..16 -> filas 2 (8-11), 3 (12-15), 4 (16-19)
		Check(r.FirstRow == 2 && r.Volume.SequenceEqual(new long[] { 3, 18, 7 }) && r.Max == 18 && r.Total == 28 && r.PocIndex == 1
			&& r.PocLow == 12 && r.PocHigh == 15 && r.PocCenter == 13.5 && r.IndexOf(16) == 2 && r.IndexOf(7) == -1 && !r.IsEmpty, "filas de 4 ticks: 3, 18, 7; POC en 12-15");
		Check(ProfileRows.Build(0, new long[0], 20).IsEmpty && ProfileRows.Build(0, null, 20).Volume.Length == 0, "perfil vacío: sin filas");
		Check(ProfileRows.Build(0, new long[] { 5, 0, 0, 5 }, 1).PocIndex == 0, "POC por fila, empate a igual distancia del centro: la fila más baja");
		Check(ProfileRows.Build(0, new long[] { 5, 5, 1 }, 1).PocIndex == 1 && ProfileRows.Build(0, new long[] { 1, 5, 5, 5, 1 }, 1).PocIndex == 2
			&& ProfileRows.Build(0, new long[] { 9, 5, 5, 9, 1, 1 }, 1).PocIndex == 3, "POC por fila, empate: la fila más cercana al centro");
		ProfileRows b2 = ProfileRows.Build(10, new long[] { 1, 2, 3, 4, 5, 6, 7 }, 2);  // filas 5 (10-11) 3, 6 (12-13) 7, 7 (14-15) 11, 8 (16-17) 7
		ProfileRows g = ProfileRows.Group(b2, 2);
		Check(b2.FirstRow == 5 && b2.Volume.SequenceEqual(new long[] { 3, 7, 11, 7 }) && g.RowTicks == 4 && g.FirstRow == 2
			&& g.Volume.SequenceEqual(new long[] { 3, 18, 7 }) && g.PocIndex == 1 && ReferenceEquals(ProfileRows.Group(b2, 1), b2), "agrupar de a 2 = filas del doble de alto");
		ProfileRows sum = ProfileRows.Sum(new List<ProfileRows> { ProfileRows.Build(0, new long[] { 1, 1, 1, 1 }, 2), null, new ProfileRows(), ProfileRows.Build(4, new long[] { 3, 3 }, 2) });
		Check(sum.RowTicks == 2 && sum.FirstRow == 0 && sum.Volume.SequenceEqual(new long[] { 2, 2, 6 }) && sum.Max == 6 && sum.PocIndex == 2 && sum.Total == 10
			&& ProfileRows.Sum(new List<ProfileRows>()).IsEmpty, "compuesto: suma fila por fila (los vacíos se saltean)");
		int lo, hi;
		ProfileRows.Build(0, new long[] { 1, 2, 10, 3, 1 }, 1).ValueArea(70, out lo, out hi);
		Check(lo == 2 && hi == 3, "área de valor por filas: 10 + 3 = 13 de 17 (76 %)");
		ProfileRows.Build(0, new long[] { 2, 10, 2 }, 1).ValueArea(70, out lo, out hi);
		Check(lo == 1 && hi == 1, "área de valor por filas: el POC solo ya tiene el 71 %");
		ProfileRows.Build(0, new long[] { 5, 10, 5, 1 }, 1).ValueArea(70, out lo, out hi);
		Check(lo == 0 && hi == 2, "área de valor por filas: empate arriba y abajo, entran las dos");
		Check(RowStep.Choose(20, 3.36, 4) == 1 && RowStep.Choose(20, 15.8, 4) == 4 && RowStep.Choose(20, 5.0, 4) == 1 && RowStep.Choose(20, 5.01, 4) == 2
			&& RowStep.Choose(20, 0, 4) == 1 && RowStep.Choose(1, 1e9, 4) == 1000, "agrupado para que una fila mida 4 px o más: 1, 2, 4, 10...");
		// 0.4.1: la gráfica de 1 minuto del usuario (21/12) tenía 2,52 px por tick: 20 ticks = 50,4 px -> se dibujan filas de 4 ticks (10,1 px).
		double tpp1m = 1 / 2.52;
		Check(RowStep.Shown(20, tpp1m, 4, 12) == 4, "1 minuto, 50 px por fila de 20: se divide en filas de 4 ticks (10 px)");
		Check(RowStep.Shown(20, 1 / 0.13, 4, 12) == 40, "60 minutos (0,13 px por tick: fila de 20 = 2,6 px): 20 x 2 = 40, 5,2 px (como la 0.4.0)");
		Check(RowStep.Shown(20, 20 / 8.0, 4, 12) == 20, "fila de 20 de 8 px: queda en 20");
		Check(RowStep.Shown(20, 20 / 12.0, 4, 12) == 20 && RowStep.Shown(20, 20 / 12.01, 4, 12) == 10, "justo 12 px queda; 12,01 px se divide en 10");
		Check(RowStep.Shown(20, 1 / 30.0, 4, 12) == 1, "zoom extremo (30 px por tick): 1 tick aunque mida más de 12");
		Check(RowStep.Shown(20, 20 / 30.0, 4, 12) == 5, "30 px por fila de 20: 10 daría 15 px, 5 da 7,5 px");
		Check(RowStep.Shown(7, 7 / 20.0, 4, 12) == 1, "un alto primo (7): solo se puede dividir en 1");
		Check(RowStep.Shown(20, 0, 4, 12) == 20 && RowStep.Shown(0, 1, 4, 12) == 1, "sin escala: el alto elegido; alto inválido: 1");
		bool allIn = true;
		for (double pxPerTick = 0.05; pxPerTick < 12; pxPerTick *= 1.07)
		{
			int s = RowStep.Shown(20, 1 / pxPerTick, 4, 12);
			double px = s * pxPerTick;
			bool aligned = s % 20 == 0 || 20 % s == 0;
			if (!aligned || (s > 1 && px > 12 + 1e-9) || (s < 20 && px < 4 - 1e-9 && s != 1)) allIn = false;
		}
		Check(allIn, "en todo el rango de zoom: la fila dibujada divide o es múltiplo de 20 y mide entre 4 y 12 px (salvo 1 tick)");
		var segs = new float[16];
		int n = RowCuts.Free(0, 100, new float[] { 10, 15, 50 }, new float[] { 20, 30, 60 }, 3, segs);
		Check(n == 3 && segs.Take(6).SequenceEqual(new float[] { 0, 10, 30, 50, 60, 100 }), "fila detrás de las velas: tramos libres entre cortes que se pisan");
		Check(RowCuts.Free(0, 100, new float[] { -5 }, new float[] { 5 }, 1, segs) == 1 && segs[0] == 5 && segs[1] == 100
			&& RowCuts.Free(0, 100, new float[] { -1 }, new float[] { 200 }, 1, segs) == 0
			&& RowCuts.Free(0, 100, new float[0], new float[0], 0, segs) == 1 && segs[0] == 0 && segs[1] == 100
			&& RowCuts.Free(0, 100, new float[] { 120 }, new float[] { 130 }, 1, segs) == 1 && segs[1] == 100
			&& RowCuts.Free(0, 100, new float[] { 90 }, new float[] { 100 }, 1, segs) == 1 && segs[0] == 0 && segs[1] == 90, "fila detrás de las velas: cortes en los bordes, afuera y total");
		long[] times = { 10, 20, 20, 30, 40 };
		Func<int, long> at = i => times[i];
		Check(BarSearch.FirstAfter(5, at, 5) == 0 && BarSearch.FirstAfter(5, at, 10) == 1 && BarSearch.FirstAfter(5, at, 20) == 3 && BarSearch.FirstAfter(5, at, 39) == 4
			&& BarSearch.FirstAfter(5, at, 40) == 5 && BarSearch.FirstAfter(0, at, 1) == 0, "primera vela que cierra después de una hora (ninguna = cantidad)");
		Check(SessionLayout.Width(100, 0.5f, 40) == 40 && SessionLayout.Width(100, 0.5f, 80) == 50 && SessionLayout.Width(-5, 0.5f, 80) == 0
			&& SessionLayout.Start(900, 100, 950, 0) == 850 && SessionLayout.Start(100, 100, 950, 0) == 100 && SessionLayout.Start(10, 2000, 950, 0) == 0,
			"perfil por sesión: ancho con tope y corrimiento de la sesión en curso");
	}

	static int Main(string[] args)
	{
		if (args.Length != 1) { Console.Error.WriteLine("uso: MapaCheck <carpeta>"); return 2; }
		var inv = CultureInfo.InvariantCulture;
		RowTests();

		// Pruebas internas (valores calculados a mano)
		MapBins b = MapBins.Build(10, new long[] { 1, 2, 3, 4, 5, 6, 7 }, 4);        // ticks 10..16 -> tramos 2 (8-11), 3 (12-15), 4 (16-19)
		Check(b.FirstBin == 2 && b.Volume.SequenceEqual(new long[] { 3, 18, 7 }) && b.Max == 18, "tramos de 4 ticks: 3, 18, 7");
		b = MapBins.Build(10, new long[] { 1, 2, 3 }, 1);
		Check(b.FirstBin == 10 && b.Volume.SequenceEqual(new long[] { 1, 2, 3 }) && b.Max == 3, "tramos de 1 tick");
		Check(MapBins.Build(0, new long[0], 4).Volume.Length == 0, "perfil vacío");
		Check(MapBins.FloorDiv(-1, 4) == -1 && MapBins.FloorDiv(7, 4) == 1 && MapBins.FloorDiv(-8, 4) == -2, "división hacia abajo");
		Check(MapNodeFinder.BinWidth(0, 239) == 4 && MapNodeFinder.BinWidth(0, 4000) == 40 && MapNodeFinder.BinWidth(0, 4049) == 40
			&& MapNodeFinder.BinWidth(0, 4149) == 42, "ancho del tramo: mínimo 4, 4001/100 -> 40, 40,5 -> 40 y 41,5 -> 42 (al par)");
		Check(MapText.OpenLocation(105, 100, 90, 110, 80).StartsWith("ARRIBA del valor") && MapText.OpenLocation(111, 100, 90, 110, 80).StartsWith("ARRIBA DEL RANGO")
			&& MapText.OpenLocation(95, 100, 90, 110, 80).StartsWith("DENTRO") && MapText.OpenLocation(85, 100, 90, 110, 80).StartsWith("ABAJO del valor")
			&& MapText.OpenLocation(79, 100, 90, 110, 80).StartsWith("ABAJO DEL RANGO") && MapText.OpenLocation(100, 100, 90, 110, 80).StartsWith("DENTRO"),
			"ubicación de la apertura");
		Check(MapNodeFinder.Find(0, new long[0]).Hvn.Length == 0, "nodos de un perfil vacío");
		// Estudios E1/E2 en la gráfica
		Check(MapText.IbStatus(false, 110, 100, 120, 90) == "IB en curso" && MapText.IbStatus(true, 110, 100, 110, 100) == "IB sin romper"
			&& MapText.IbStatus(true, 110, 100, 111, 100) == "IB roto ARRIBA" && MapText.IbStatus(true, 110, 100, 110, 99) == "IB roto ABAJO"
			&& MapText.IbStatus(true, 110, 100, 111, 99) == "IB roto de los dos lados", "estado del IB: hace falta 1 tick afuera");
		Check(MapText.PrevHighLowStatus(110, 100, 105, 111, 100) == "máx de ayer ROTO · mín de ayer intacto"
			&& MapText.PrevHighLowStatus(110, 100, 111, 115, 95) == "abrió arriba del máx de ayer · mín de ayer ROTO"
			&& MapText.PrevHighLowStatus(110, 100, 99, 105, 98) == "máx de ayer intacto · abrió abajo del mín de ayer", "estado del máximo y mínimo de ayer");
		var rates = StudyCsv.Parse(new[] { "﻿version,estudio,division,valor,sigue,resueltos,ic_bajo,ic_alto", "EST-v1,E1,TODOS,TODOS,26,41,0.480,0.760",
			"EST-v1,E1,estado,NO_VALIDADO,26,41,0.480,0.760", "EST-v1,E2,TODOS,TODOS,0,0,,", "fila,mal", "EST-v1,E9,TODOS,TODOS,5,3,," });
		Check(rates.Count == 3 && rates["E1|TODOS|TODOS"].Hits == 26 && Math.Abs(rates["E1|TODOS|TODOS"].High - 0.76) < 1e-9 && !rates.ContainsKey("E9|TODOS|TODOS")
			&& MapText.StudyRate(rates, "E1") == "E1 63 % (26/41) NO VALIDADO" && MapText.StudyRate(rates, "E2") == "E2 sin medición"
			&& MapText.StudyRate(null, "E1") == "E1 sin medición", "resumen de estudios: lectura y texto (filas mal formadas o imposibles se ignoran)");
		// Renglón único del panel Compacto (MapText.Glance y sus partes): sin precios, solo lo que cambia en el día.
		Check(MapText.OpenShort(105, 100, 90, 110, 80) == "arriba del VAH" && MapText.OpenShort(111, 100, 90, 110, 80) == "arriba del rango de ayer"
			&& MapText.OpenShort(95, 100, 90, 110, 80) == "dentro del valor" && MapText.OpenShort(85, 100, 90, 110, 80) == "debajo del VAL"
			&& MapText.OpenShort(79, 100, 90, 110, 80) == "debajo del rango de ayer" && MapText.OpenShort(100, 100, 90, 110, 80) == "dentro del valor", "apertura en pocas palabras");
		Check(MapText.E2Short(110, 100, 105, 111, 100) == "E2 máx roto" && MapText.E2Short(110, 100, 111, 115, 95) == "E2 mín roto"
			&& MapText.E2Short(110, 100, 105, 110, 100) == null && MapText.E2Short(110, 100, 105, 111, 99) == "E2 máx y mín rotos", "E2 en pocas palabras: abrir afuera no es romper");
		var e1 = new E1Tracker(110, 100);
		DateTime d0 = new DateTime(2026, 12, 1);
		Check(MapText.E1Short(false, e1) == "IB en curso" && MapText.E1Short(true, null) == null && MapText.E1Short(true, e1) == null, "E1 sin ruptura: nada (las dos líneas ya lo muestran)");
		e1.Add(d0.AddHours(10).AddMinutes(40), 111);
		Check(MapText.E1Short(true, e1) == "E1 ↑ en curso", "E1 roto arriba, en curso");
		e1.Add(d0.AddHours(11), E1v2.Target(110, 100, 1));
		Check(MapText.E1Short(true, e1) == "E1 ↑ objetivo primero", "E1 objetivo primero");
		var prevS = new MapSnapshot { HasRth = true, VahTicks = 100, ValTicks = 90, HighTicks = 110, LowTicks = 80 };
		var todayS = new MapSnapshot { HasRth = true, HasOpen = true, OpenTicks = 105, HighTicks = 111, LowTicks = 95, HasIb = true, IbDone = true, IbHigh = 110, IbLow = 100, E1 = e1 };
		Check(MapText.Glance(todayS, prevS, true, true) == "abrió arriba del VAH · E1 ↑ objetivo primero · E2 máx roto", "renglón Compacto del mapa");
		Check(MapText.Glance(todayS, prevS, true, false) == "abrió arriba del VAH", "renglón Compacto sin estudios");
		var re = new ReentryTracker(d0, 100, 110, 90);
		Check(re.Brief() == "reingreso: VAL sin tocar", "reingreso en pocas palabras mientras se resuelve");
		re.Finish();
		Check(re.Brief() == null, "reingreso terminado: fuera del renglón Compacto (queda en Completo)");
		todayS.ReentryBrief = "reingreso: VAL tocado, sin confirmar";
		Check(MapText.Glance(todayS, prevS, true, false) == "abrió arriba del VAH · reingreso: VAL tocado, sin confirmar"
			&& MapText.Glance(todayS, prevS, false, false) == "abrió arriba del VAH", "renglón Compacto con el reingreso en curso (solo con la lectura de contexto)");
		prevS.Incomplete = "fin temprano";
		Check(MapText.Glance(new MapSnapshot(), prevS, true, true) == "ayer incompleto (fin temprano)"
			&& MapText.Glance(new MapSnapshot(), new MapSnapshot { HasRth = true }, true, true) == null,
			"renglón Compacto antes de la apertura: solo el aviso de ayer incompleto, o nada");

		string dir = args[0];
		var sb = new StringBuilder("id,ancho,hvn,lvn,neutro\n");
		var sbRows = new StringBuilder("id,fila_ticks,mult,primera,filas,max,total,poc_bajo,va_bajo,va_alto,suma,g_primera,g_filas,g_max,g_poc_bajo,g_suma\n");
		int n = 0, hvn = 0, lvn = 0;
		bool header = true;
		foreach (string line in File.ReadLines(Path.Combine(dir, "perfiles.csv")))
		{
			if (header) { header = false; continue; }
			string[] f = line.Split(',');                 // id,low,volúmenes separados por espacio
			long low = long.Parse(f[1], inv);
			long[] vol = f[2].Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries).Select(x => long.Parse(x, inv)).ToArray();
			MapNodes nd = MapNodeFinder.Find(low, vol);
			// Filas del perfil que se dibuja, con el alto y el agrupado que le tocan a este perfil por su orden.
			int rowTicks = RowTicksByOrder[n % RowTicksByOrder.Length], mult = MultByOrder[n % MultByOrder.Length];
			ProfileRows rows = ProfileRows.Build(low, vol, rowTicks), grp = ProfileRows.Group(rows, mult);
			int vaLo, vaHi;
			rows.ValueArea(70, out vaLo, out vaHi);
			// Agrupar las filas tiene que dar lo mismo que armarlas directamente con el alto mayor.
			ProfileRows direct = ProfileRows.Build(low, vol, rowTicks * mult);
			Check(grp.FirstRow == direct.FirstRow && grp.Volume.SequenceEqual(direct.Volume) && grp.PocIndex == direct.PocIndex, "perfil " + f[0] + ": agrupar de a " + mult + " = filas de " + (rowTicks * mult) + " ticks");
			sbRows.Append(string.Join(",", new[] { f[0], rowTicks.ToString(inv), mult.ToString(inv), rows.FirstRow.ToString(inv), rows.Volume.Length.ToString(inv), rows.Max.ToString(inv),
				rows.Total.ToString(inv), rows.PocLow.ToString(inv), rows.RowLow(vaLo).ToString(inv), rows.RowHigh(vaHi).ToString(inv), Checksum(rows.Volume).ToString(inv),
				grp.FirstRow.ToString(inv), grp.Volume.Length.ToString(inv), grp.Max.ToString(inv), grp.PocLow.ToString(inv), Checksum(grp.Volume).ToString(inv) }) + "\n");
			n++; hvn += nd.Hvn.Length; lvn += nd.Lvn.Length;
			Func<long[], string> j = a => string.Join(" ", a.Select(x => x.ToString(inv)));
			sb.Append(f[0] + "," + nd.WidthTicks.ToString(inv) + "," + j(nd.Hvn) + "," + j(nd.Lvn) + "," + j(nd.Neutral) + "\n");
		}
		File.WriteAllText(Path.Combine(dir, "obtenido.csv"), sb.ToString(), new UTF8Encoding(false));
		File.WriteAllText(Path.Combine(dir, "obtenido_filas.csv"), sbRows.ToString(), new UTF8Encoding(false));
		Console.WriteLine("MapaCheck: pruebas internas " + (checks - fails) + " ok, " + fails + " fallas | " + n + " perfiles, " + hvn + " HVN, " + lvn + " LVN (C#, src/MapaCore.cs)");
		return fails == 0 ? 0 : 1;
	}
}
