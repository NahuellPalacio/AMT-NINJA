// MNQ AMT / Mapa - datos del mapa AMT de la gráfica: nodos de volumen (HVN/LVN), tramos del histograma y ubicación de la
// apertura. Núcleo puro (sin NinjaTrader). Los nodos usan la misma regla que tools/volumen_amt.py (VOL-v1, find_nodes) y
// "mnq.ps1 probar" contrasta ambos con perfiles al azar. No contiene lógica de órdenes: solo calcula a partir de volúmenes.

using System;
using System.Collections.Generic;

namespace MnqAmt.Mapa
{
	/// <summary>Nodos de un perfil: niveles (en ticks, centro del tramo) y ancho del tramo.</summary>
	public sealed class MapNodes
	{
		public long[] Hvn = new long[0];
		public long[] Lvn = new long[0];
		public long[] Neutral = new long[0];
		public int WidthTicks = 4;
	}

	public static class MapNodeFinder
	{
		public const int NBins = 100;       // tramos del perfil (ancho = rango / 100, mínimo 4 ticks)
		public const int Smooth = 2;        // media móvil centrada de 5 tramos
		public const int Window = 10;       // máximo o mínimo dentro de +/- 10 tramos
		public const int Edge = 10;         // tramos excluidos en cada punta
		public const double HvnMult = 1.25, LvnMult = 0.5;
		public const int NeutralStep = 5, NeutralGap = 5;

		/// <summary>Ancho del tramo en ticks. Redondeo al par más cercano en el medio, como round() de Python.</summary>
		public static int BinWidth(long lowTicks, long highTicks)
		{
			return Math.Max(4, (int)Math.Round((highTicks - lowTicks + 1) / (double)NBins, MidpointRounding.ToEven));
		}

		/// <summary>volume[i] = volumen negociado en el tick lowTicks + i (el primero y el último tienen volumen).</summary>
		public static MapNodes Find(long lowTicks, long[] volume)
		{
			var r = new MapNodes();
			if (volume == null || volume.Length == 0) return r;
			int w = BinWidth(lowTicks, lowTicks + volume.Length - 1);
			r.WidthTicks = w;
			int n = (volume.Length - 1) / w + 1;
			var raw = new long[n];
			for (int i = 0; i < volume.Length; i++) raw[i / w] += volume[i];
			var sm = new double[n];
			for (int i = 0; i < n; i++)
			{
				int lo = Math.Max(0, i - Smooth), hi = Math.Min(n - 1, i + Smooth);
				long sum = 0;
				for (int j = lo; j <= hi; j++) sum += raw[j];
				sm[i] = sum / (double)(hi - lo + 1);
			}
			var sorted = (double[])sm.Clone();
			Array.Sort(sorted);
			double med = n % 2 == 1 ? sorted[n / 2] : (sorted[n / 2 - 1] + sorted[n / 2]) / 2;

			var hvn = new List<int>();
			var lvn = new List<int>();
			for (int i = Edge; i <= n - 1 - Edge; i++)
			{
				int lo = Math.Max(0, i - Window), hi = Math.Min(n - 1, i + Window);
				bool isMax = sm[i] >= HvnMult * med, isMin = sm[i] <= LvnMult * med;
				for (int j = lo; j <= hi && (isMax || isMin); j++)
				{
					if (sm[i] < sm[j] || (j < i && sm[i] <= sm[j])) isMax = false;
					if (sm[i] > sm[j] || (j < i && sm[i] >= sm[j])) isMin = false;
				}
				if (isMax) hvn.Add(i);
				if (isMin) lvn.Add(i);
			}
			var neutral = new List<int>();
			for (int i = Edge; i <= n - 1 - Edge; i++)
			{
				if (i % NeutralStep != 0) continue;
				bool far = true;
				foreach (int j in hvn) if (Math.Abs(i - j) < NeutralGap) far = false;
				foreach (int j in lvn) if (Math.Abs(i - j) < NeutralGap) far = false;
				if (far) neutral.Add(i);
			}
			Func<List<int>, long[]> levels = list =>
			{
				var a = new long[list.Count];
				for (int k = 0; k < a.Length; k++) a[k] = lowTicks + (long)list[k] * w + w / 2;
				return a;
			};
			r.Hvn = levels(hvn);
			r.Lvn = levels(lvn);
			r.Neutral = levels(neutral);
			return r;
		}
	}

	/// <summary>Tramos del histograma para dibujar: agrupa ticks en tramos de binTicks alineados a múltiplos absolutos.</summary>
	public sealed class MapBins
	{
		public int BinTicks;
		public long FirstBin;      // índice absoluto del primer tramo: piso(tick / BinTicks)
		public long[] Volume;
		public long Max;

		public static MapBins Build(long lowTicks, long[] volume, int binTicks)
		{
			if (binTicks < 1) throw new ArgumentException("binTicks < 1");
			var b = new MapBins { BinTicks = binTicks };
			if (volume == null || volume.Length == 0) { b.Volume = new long[0]; return b; }
			b.FirstBin = FloorDiv(lowTicks, binTicks);
			long last = FloorDiv(lowTicks + volume.Length - 1, binTicks);
			b.Volume = new long[last - b.FirstBin + 1];
			for (int i = 0; i < volume.Length; i++)
				b.Volume[FloorDiv(lowTicks + i, binTicks) - b.FirstBin] += volume[i];
			foreach (long v in b.Volume) if (v > b.Max) b.Max = v;
			return b;
		}

		public static long FloorDiv(long a, long b)
		{
			long q = a / b;
			return (a % b != 0 && (a < 0) != (b < 0)) ? q - 1 : q;
		}
	}

	/// <summary>Dónde van los perfiles: en el borde de la gráfica (hoy y ayer) o cada sesión anclada al comienzo de su día.</summary>
	public enum MapLayout { Automatico = 0, Bordes = 1, PorSesion = 2 }

	/// <summary>Cómo se dibuja el perfil del día anterior cuando los perfiles van en el borde.</summary>
	public enum MapPrevStyle { Contorno = 0, Barras = 1 }

	/// <summary>Qué POC se dibuja. Los estudios (H2, contexto, E1, E2) usan siempre el de 1 tick.</summary>
	public enum MapPocMode { FilaConMasVolumen = 0, UnTick = 1 }

	/// <summary>
	/// Filas del perfil que se dibuja (0.4.0): ticks agrupados en filas de RowTicks, alineadas a múltiplos absolutos, con la fila de
	/// más volumen (el POC que se dibuja). Empate: la fila más cercana al centro del rango de filas; si persiste, la más baja (la
	/// misma regla que el POC de 1 tick de VolumeProfile). Solo dibujo: los niveles de los estudios siguen saliendo del perfil de 1 tick.
	/// tools/mapa_cruce.py lo recalcula por su cuenta y "mnq.ps1 probar" compara.
	/// </summary>
	public sealed class ProfileRows
	{
		public int RowTicks = 1;
		public long FirstRow;          // índice absoluto de la primera fila: piso(tick / RowTicks)
		public long[] Volume = new long[0];
		public long Max, Total;
		public int PocIndex = -1;

		public bool IsEmpty { get { return Volume.Length == 0 || Max <= 0; } }
		public long RowLow(int i) { return (FirstRow + i) * RowTicks; }
		public long RowHigh(int i) { return (FirstRow + i) * RowTicks + RowTicks - 1; }
		public long PocLow { get { return RowLow(PocIndex); } }
		public long PocHigh { get { return RowHigh(PocIndex); } }
		/// <summary>Centro de la fila del POC, en ticks (con medio tick si la fila tiene una cantidad par de ticks).</summary>
		public double PocCenter { get { return RowLow(PocIndex) + (RowTicks - 1) / 2.0; } }
		/// <summary>Fila que contiene ese tick (puede caer fuera de 0..Volume.Length-1).</summary>
		public long IndexOf(long tick) { return MapBins.FloorDiv(tick, RowTicks) - FirstRow; }

		/// <summary>volume[i] = volumen negociado en el tick lowTicks + i.</summary>
		public static ProfileRows Build(long lowTicks, long[] volume, int rowTicks)
		{
			if (rowTicks < 1) throw new ArgumentException("rowTicks < 1");
			var r = new ProfileRows { RowTicks = rowTicks };
			if (volume == null || volume.Length == 0) return r;
			r.FirstRow = MapBins.FloorDiv(lowTicks, rowTicks);
			long last = MapBins.FloorDiv(lowTicks + volume.Length - 1, rowTicks);
			r.Volume = new long[last - r.FirstRow + 1];
			for (int i = 0; i < volume.Length; i++)
				r.Volume[MapBins.FloorDiv(lowTicks + i, rowTicks) - r.FirstRow] += volume[i];
			r.Seal();
			return r;
		}

		/// <summary>Las mismas filas agrupadas de a mult (para cuando en pantalla una fila quedaría demasiado fina). mult = 1 devuelve b.</summary>
		public static ProfileRows Group(ProfileRows b, int mult)
		{
			if (mult < 1) throw new ArgumentException("mult < 1");
			if (mult == 1 || b.Volume.Length == 0) return b;
			var r = new ProfileRows { RowTicks = b.RowTicks * mult };
			r.FirstRow = MapBins.FloorDiv(b.FirstRow, mult);
			long last = MapBins.FloorDiv(b.FirstRow + b.Volume.Length - 1, mult);
			r.Volume = new long[last - r.FirstRow + 1];
			for (int i = 0; i < b.Volume.Length; i++)
				r.Volume[MapBins.FloorDiv(b.FirstRow + i, mult) - r.FirstRow] += b.Volume[i];
			r.Seal();
			return r;
		}

		/// <summary>Compuesto: suma fila por fila de varios perfiles con el mismo alto de fila. Los vacíos se saltean.</summary>
		public static ProfileRows Sum(IList<ProfileRows> parts)
		{
			var r = new ProfileRows();
			long first = long.MaxValue, last = long.MinValue;
			foreach (ProfileRows p in parts)
			{
				if (p == null || p.Volume.Length == 0) continue;
				if (first == long.MaxValue) r.RowTicks = p.RowTicks;
				else if (p.RowTicks != r.RowTicks) throw new ArgumentException("filas de distinto alto");
				if (p.FirstRow < first) first = p.FirstRow;
				if (p.FirstRow + p.Volume.Length - 1 > last) last = p.FirstRow + p.Volume.Length - 1;
			}
			if (first == long.MaxValue) return r;
			r.FirstRow = first;
			r.Volume = new long[last - first + 1];
			foreach (ProfileRows p in parts)
			{
				if (p == null || p.Volume.Length == 0) continue;
				for (int i = 0; i < p.Volume.Length; i++) r.Volume[p.FirstRow + i - first] += p.Volume[i];
			}
			r.Seal();
			return r;
		}

		/// <summary>
		/// Área de valor por filas (solo para el compuesto, que no tiene perfil de 1 tick propio): desde la fila del POC, en cada paso se
		/// agrega la fila vecina con más volumen (empate: las dos; una fila sin operaciones cuenta 0) hasta llegar a percent % del total.
		/// </summary>
		public void ValueArea(int percent, out int loRow, out int hiRow)
		{
			loRow = hiRow = PocIndex;
			if (IsEmpty) return;
			long va = Volume[PocIndex];
			while (va * 100 < (long)percent * Total)
			{
				bool canUp = hiRow < Volume.Length - 1, canDn = loRow > 0;
				if (!canUp && !canDn) break;
				long up = canUp ? Volume[hiRow + 1] : -1, dn = canDn ? Volume[loRow - 1] : -1;
				if (up > dn) { hiRow++; va += up; }
				else if (dn > up) { loRow--; va += dn; }
				else { hiRow++; loRow--; va += up + dn; }
			}
		}

		private void Seal()
		{
			Max = 0; Total = 0; PocIndex = -1;
			int n = Volume.Length;
			long bestDist = long.MaxValue;
			for (int i = 0; i < n; i++)
			{
				long v = Volume[i];
				Total += v;
				long dist = Math.Abs(2L * i - (n - 1));           // 2 x distancia al centro, en enteros
				if (PocIndex < 0 || v > Max || (v == Max && dist < bestDist))
				{
					PocIndex = i;
					Max = v;
					bestDist = dist;
				}
			}
		}
	}

	/// <summary>De a cuántas filas se agrupa para dibujar: el multiplicador más chico con el que una fila mide minPixels o más.</summary>
	public static class RowStep
	{
		private static readonly int[] Mults = { 1, 2, 4, 10, 20, 40, 100, 200, 400, 1000 };

		public static int Choose(int rowTicks, double ticksPerPixel, double minPixels)
		{
			if (!(ticksPerPixel > 0) || rowTicks < 1) return 1;
			foreach (int m in Mults)
				if (rowTicks * (double)m / ticksPerPixel >= minPixels) return m;
			return Mults[Mults.Length - 1];
		}

		/// <summary>
		/// 0.4.1 (pedido del usuario del 21/12: «el perfil de volumen de 1 min está muy grande»; con el zoom de su gráfica de 1 minuto una
		/// fila de 20 ticks medía 50 px): alto de fila, en ticks, que se dibuja con el zoom actual. Si una fila de rowTicks mediría más de
		/// maxPixels, el divisor más grande de rowTicks con el que mide maxPixels o menos (20 -> 10, 5, 4, 2, 1; las filas siguen alineadas a
		/// múltiplos absolutos); si mediría menos de minPixels, rowTicks agrupado de a 2, 4, 10... (Choose); si no, rowTicks.
		/// </summary>
		public static int Shown(int rowTicks, double ticksPerPixel, double minPixels, double maxPixels)
		{
			if (rowTicks < 1) return 1;
			if (!(ticksPerPixel > 0)) return rowTicks;
			if (rowTicks / ticksPerPixel > maxPixels)
			{
				for (int d = rowTicks - 1; d >= 1; d--)
					if (rowTicks % d == 0 && d / ticksPerPixel <= maxPixels) return d;
				return 1;
			}
			return rowTicks * Choose(rowTicks, ticksPerPixel, minPixels);
		}
	}

	/// <summary>El perfil va "detrás" de las velas: cada fila se pinta en los tramos que quedan libres entre las velas que la cruzan.</summary>
	public static class RowCuts
	{
		/// <summary>
		/// Tramos libres de [x0, x1) después de sacar los cortes [cutA[i], cutB[i]) (ordenados por inicio; pueden pisarse o salirse).
		/// Escribe pares (inicio, fin) en segs, que debe tener lugar para 2 x (cuts + 1) valores, y devuelve cuántos tramos escribió.
		/// </summary>
		public static int Free(float x0, float x1, float[] cutA, float[] cutB, int cuts, float[] segs)
		{
			int n = 0;
			float cur = x0;
			for (int i = 0; i < cuts && cur < x1; i++)
			{
				float a = cutA[i], b = cutB[i];
				if (b <= cur || a >= x1) continue;
				if (a > cur) { segs[2 * n] = cur; segs[2 * n + 1] = a; n++; }
				if (b > cur) cur = b;
			}
			if (cur < x1) { segs[2 * n] = cur; segs[2 * n + 1] = x1; n++; }
			return n;
		}
	}

	/// <summary>Primera vela que cierra después de una hora (las velas llevan la hora de cierre, en orden).</summary>
	public static class BarSearch
	{
		/// <summary>Menor i en 0..count-1 con timeAt(i) > t; count si no hay ninguna.</summary>
		public static int FirstAfter(int count, Func<int, long> timeAt, long t)
		{
			int lo = 0, hi = count;
			while (lo < hi)
			{
				int mid = lo + (hi - lo) / 2;
				if (timeAt(mid) > t) hi = mid; else lo = mid + 1;
			}
			return lo;
		}
	}

	/// <summary>Perfil por sesión: ancho y lugar de cada uno.</summary>
	public static class SessionLayout
	{
		/// <summary>Ancho del perfil: una fracción del tramo de la sesión en pantalla, con tope.</summary>
		public static float Width(float spanPx, float fraction, float capPx)
		{
			return Math.Max(0f, Math.Min(spanPx * fraction, capPx));
		}

		/// <summary>Dónde empieza: en su ancla; si así no entra antes de xLimit (la sesión en curso), corrido a la izquierda lo necesario.</summary>
		public static float Start(float anchorX, float width, float xLimit, float xMin)
		{
			float x = anchorX;
			if (x + width > xLimit) x = xLimit - width;
			return x < xMin ? xMin : x;
		}
	}

	/// <summary>Foto inmutable de un día para dibujar (la arma el hilo de datos; la lee el hilo de la gráfica).</summary>
	public sealed class MapSnapshot
	{
		public ProfileRows Rows;                // filas del perfil RTH que se dibuja (null si no hay RTH)
		public ProfileRows NightRows;           // filas del perfil de la noche (18:00 -> 09:30 ET); null si no se pidió o no hay
		public long NightLowTicks;              // 0.4.1: el perfil de la noche de 1 tick (para dividir sus filas con el zoom cercano)
		public long[] NightVolume = new long[0];
		public DateTime TradeDate;
		public bool HasRth;
		public long LowTicks, HighTicks;
		public long[] Volume = new long[0];     // perfil RTH: Volume[i] = volumen en LowTicks + i
		public long TotalVolume, PocTicks, ValTicks, VahTicks;
		public double VwapTicks = double.NaN;
		public bool HasOpen;
		public long OpenTicks;
		public bool HasOvernight;
		public long OvernightHigh, OvernightLow;
		public bool HasIb, IbDone;
		public long IbHigh, IbLow;
		public bool Done;                       // la RTH terminó
		public string Incomplete;               // null = día completo; si no, el motivo
		public MapNodes Nodes;                  // solo cuando la RTH terminó
		public string Context;                  // lectura de contexto a las 09:30 (AmtContext.Reading); null si no se pudo armar
		public string ContextBrief;             // la misma lectura en 3 renglones cortos (AmtContext.Brief) para el panel Compacto
		public string Reentry;                  // reingreso desde abajo en la RTH (ReentryTracker.Text); null si no abrió debajo del VAL de ayer
		public string ReentryBrief;             // el reingreso en pocas palabras mientras se resuelve (ReentryTracker.Brief); null si no hay o ya terminó
		public E1Tracker E1;                    // copia del seguimiento E1-v2 del día (null si no hay IB completo)
		public int Version;
	}

	public static class MapText
	{
		/// <summary>Dónde abre la RTH de hoy respecto del día anterior (rango y área de valor).</summary>
		public static string OpenLocation(long open, long prevVah, long prevVal, long prevHigh, long prevLow)
		{
			if (open > prevHigh) return "ARRIBA DEL RANGO de ayer";
			if (open < prevLow) return "ABAJO DEL RANGO de ayer";
			if (open > prevVah) return "ARRIBA del valor de ayer";
			if (open < prevVal) return "ABAJO del valor de ayer";
			return "DENTRO del valor de ayer";
		}

		/// <summary>
		/// Estado del rango inicial (E1) con el máximo y mínimo RTH de hoy: después de las 10:30 cualquier precio fuera del IB es una
		/// ruptura (el IB ya contiene todo lo anterior). No dice cuál lado se rompió primero.
		/// </summary>
		public static string IbStatus(bool ibDone, long ibHigh, long ibLow, long high, long low)
		{
			if (!ibDone) return "IB en curso";
			bool up = high >= ibHigh + 1, dn = low <= ibLow - 1;
			return up && dn ? "IB roto de los dos lados" : up ? "IB roto ARRIBA" : dn ? "IB roto ABAJO" : "IB sin romper";
		}

		/// <summary>
		/// Estado de E1-v2 para el panel. Antes de la ruptura muestra los dos objetivos y el stop A que correspondería a cada lado;
		/// después, el lado roto con su objetivo, su stop A y qué se tocó primero. px = formato de precio.
		/// </summary>
		public static string E1Status(bool ibDone, long ibh, long ibl, E1Tracker e, Func<long, string> px)
		{
			var inv = System.Globalization.CultureInfo.InvariantCulture;
			var ar = System.Globalization.CultureInfo.GetCultureInfo("es-AR");
			if (!ibDone) return "E1-v2: IB en curso (09:30-10:30)";
			if (e == null) return "E1-v2: sin seguimiento (falta el inicio del IB en la gráfica)";
			double r = ibh - ibl;
			if (e.Side == 0)
				return "E1-v2: " + (e.Closed ? "sin ruptura hasta las 15:55" : "sin ruptura todavía") + " | si rompe arriba: objetivo " + px(E1v2.Target(ibh, ibl, 1))
					+ ", stop A teórico " + px(E1v2.StopA(ibh, ibl, 1)) + " | si rompe abajo: objetivo " + px(E1v2.Target(ibh, ibl, -1)) + ", stop A teórico " + px(E1v2.StopA(ibh, ibl, -1));
			string head = "E1-v2: rompió " + (e.Side > 0 ? "ARRIBA" : "ABAJO") + " " + e.BreakNy.ToString("HH:mm:ss", inv) + " → objetivo " + px(e.Target) + " · stop A teórico " + px(e.Stop) + " | ";
			string exc = "a favor " + (r > 0 ? (e.BestFavor / r).ToString("0.00", ar) : "-") + " IB, en contra " + (r > 0 ? (e.WorstAgainst / r).ToString("0.00", ar) : "-") + " IB";
			switch (e.Result)
			{
				case "OBJETIVO_PRIMERO": return head + "OBJETIVO primero " + e.EndNy.ToString("HH:mm:ss", inv);
				case "STOP_PRIMERO": return head + "STOP A teórico primero " + e.EndNy.ToString("HH:mm:ss", inv);
				case "NINGUNO": return head + "ninguno hasta las 15:55 (" + exc + ")";
				default: return head + "en curso (" + exc + ")";
			}
		}

		/// <summary>
		/// E1-v2 en un renglón corto (panel Compacto): los precios ya están en las etiquetas de las líneas, así que solo dice el lado,
		/// la hora y qué se tocó primero (o, abierta, cuánto se movió a favor y en contra en unidades de IB).
		/// </summary>
		public static string E1Brief(bool ibDone, long ibh, long ibl, E1Tracker e)
		{
			var inv = System.Globalization.CultureInfo.InvariantCulture;
			var ar = System.Globalization.CultureInfo.GetCultureInfo("es-AR");
			if (!ibDone) return "E1: IB en curso (hasta 10:30)";
			if (e == null) return "E1: sin seguimiento";
			if (e.Side == 0) return e.Closed ? "E1: sin ruptura" : "E1: sin ruptura todavía";
			double r = ibh - ibl;
			string head = "E1 " + (e.Side > 0 ? "ARRIBA" : "ABAJO") + " " + e.BreakNy.ToString("HH:mm:ss", inv) + " → ";
			string exc = "a favor " + (r > 0 ? (e.BestFavor / r).ToString("0.00", ar) : "-") + " · en contra " + (r > 0 ? (e.WorstAgainst / r).ToString("0.00", ar) : "-") + " IB";
			switch (e.Result)
			{
				case "OBJETIVO_PRIMERO": return head + "OBJETIVO " + e.EndNy.ToString("HH:mm:ss", inv);
				case "STOP_PRIMERO": return head + "stop A teórico " + e.EndNy.ToString("HH:mm:ss", inv);
				case "NINGUNO": return head + "ninguno (" + exc + ")";
				default: return head + "en curso (" + exc + ")";
			}
		}

		/// <summary>Dónde abrió, en pocas palabras (para el renglón único del panel Compacto).</summary>
		public static string OpenShort(long open, long prevVah, long prevVal, long prevHigh, long prevLow)
		{
			return open > prevHigh ? "arriba del rango de ayer" : open < prevLow ? "debajo del rango de ayer" : open > prevVah ? "arriba del VAH"
				: open < prevVal ? "debajo del VAL" : "dentro del valor";
		}

		/// <summary>E1-v2 en pocas palabras: el lado roto y qué pasó; null sin ruptura (las dos líneas de objetivo ya lo muestran).</summary>
		public static string E1Short(bool ibDone, E1Tracker e)
		{
			if (!ibDone) return "IB en curso";
			if (e == null || e.Side == 0) return null;
			string head = "E1 " + (e.Side > 0 ? "↑" : "↓") + " ";
			switch (e.Result)
			{
				case "OBJETIVO_PRIMERO": return head + "objetivo primero";
				case "STOP_PRIMERO": return head + "stop A primero";
				case "NINGUNO": return head + "sin resolver";
				default: return head + "en curso";
			}
		}

		/// <summary>E2 en pocas palabras: solo lo roto en la RTH (abrir afuera no es romper; eso lo dice la apertura). null si nada.</summary>
		public static string E2Short(long prevHigh, long prevLow, long open, long high, long low)
		{
			bool hi = open < prevHigh + 1 && high >= prevHigh + 1, lo = open > prevLow - 1 && low <= prevLow - 1;
			return hi && lo ? "E2 máx y mín rotos" : hi ? "E2 máx roto" : lo ? "E2 mín roto" : null;
		}

		/// <summary>
		/// Renglón único del panel Compacto de MNQMapa: dónde abrió, el reingreso mientras se resuelve, E1 y E2 de hoy, y si ayer está
		/// incompleto. Sin precios (están en las líneas), sin distancias en ticks, horas ni excursiones (en Completo). null = nada que
		/// decir (antes de la apertura, con ayer completo).
		/// </summary>
		public static string Glance(MapSnapshot today, MapSnapshot prev, bool context, bool studies)
		{
			var parts = new List<string>();
			if (today != null && today.HasOpen && prev != null)
				parts.Add("abrió " + OpenShort(today.OpenTicks, prev.VahTicks, prev.ValTicks, prev.HighTicks, prev.LowTicks));
			if (context && today != null && today.ReentryBrief != null)
				parts.Add(today.ReentryBrief);
			if (studies && today != null)
			{
				string e1 = today.HasIb ? E1Short(today.IbDone, today.E1) : null;
				if (e1 != null) parts.Add(e1);
				string e2 = today.HasOpen && today.HasRth && prev != null ? E2Short(prev.HighTicks, prev.LowTicks, today.OpenTicks, today.HighTicks, today.LowTicks) : null;
				if (e2 != null) parts.Add(e2);
			}
			if (prev != null && prev.Incomplete != null)
				parts.Add("ayer incompleto (" + prev.Incomplete + ")");
			return parts.Count == 0 ? null : string.Join(" · ", parts.ToArray());
		}

		/// <summary>E2 en un renglón corto: "E2 máx intacto · mín ROTO".</summary>
		public static string E2Brief(long prevHigh, long prevLow, long open, long high, long low)
		{
			string hi = open >= prevHigh + 1 ? "abrió arriba" : high >= prevHigh + 1 ? "ROTO" : "intacto";
			string lo = open <= prevLow - 1 ? "abrió abajo" : low <= prevLow - 1 ? "ROTO" : "intacto";
			return "E2 máx " + hi + " · mín " + lo;
		}

		/// <summary>Estado del máximo y del mínimo RTH de ayer (E2) con la apertura y el rango RTH de hoy.</summary>
		public static string PrevHighLowStatus(long prevHigh, long prevLow, long open, long high, long low)
		{
			string hi = open >= prevHigh + 1 ? "abrió arriba del máx de ayer" : high >= prevHigh + 1 ? "máx de ayer ROTO" : "máx de ayer intacto";
			string lo = open <= prevLow - 1 ? "abrió abajo del mín de ayer" : low <= prevLow - 1 ? "mín de ayer ROTO" : "mín de ayer intacto";
			return hi + " · " + lo;
		}

		/// <summary>
		/// Lectura principal de E1-v2 con los conteos de todas las rupturas (filas "conteo" de evidencia\e1v2_resumen.csv, tools/e1.py):
		/// "E1-v2 · Corte 15:55 ET · 100 rupturas · Objetivo primero 44 · Stop A primero 22 · Sin resolver 34 · NO VALIDADO".
		/// Sin porcentaje ni referencia: la referencia "sin ventaja" supone esperar hasta tocar una barrera y el estudio corta a las 15:55.
		/// </summary>
		public static string E1Counts(Dictionary<string, StudyRate> rates)
		{
			StudyRate all, obj, stop, none, amb;
			if (rates == null || !rates.TryGetValue("E1-v2|conteo|RUPTURAS", out all) || !rates.TryGetValue("E1-v2|conteo|OBJETIVO_PRIMERO", out obj)
				|| !rates.TryGetValue("E1-v2|conteo|STOP_PRIMERO", out stop) || !rates.TryGetValue("E1-v2|conteo|NINGUNO", out none))
				return "E1-v2 sin conteos (correr mnq.ps1 e1)";
			string st = "NO VALIDADO";
			foreach (KeyValuePair<string, StudyRate> kv in rates)
				if (kv.Key.StartsWith("E1-v2|estado|", StringComparison.Ordinal))
					st = kv.Key.Substring("E1-v2|estado|".Length).Replace('_', ' ');
			int a = rates.TryGetValue("E1-v2|conteo|AMBIGUO", out amb) ? amb.Hits : 0;
			return "E1-v2 · Corte " + new DateTime(2000, 1, 1).Add(E1v2.Cutoff).ToString("HH:mm", System.Globalization.CultureInfo.InvariantCulture) + " ET · "
				+ all.Hits + " rupturas · Objetivo primero " + obj.Hits + " · Stop A primero " + stop.Hits + " · Sin resolver " + none.Hits
				+ (a > 0 ? " · Ambiguas " + a : "") + " · " + st;
		}

		/// <summary>"E1 63 % (26/41) NO VALIDADO" con la fila TODOS y la fila de estado de estudios_resumen.csv.</summary>
		public static string StudyRate(Dictionary<string, StudyRate> rates, string study)
		{
			StudyRate all;
			if (rates == null || !rates.TryGetValue(study + "|TODOS|TODOS", out all) || all.Resolved == 0)
				return study + " sin medición";
			string st = "NO VALIDADO";
			foreach (KeyValuePair<string, StudyRate> kv in rates)
				if (kv.Key.StartsWith(study + "|estado|", StringComparison.Ordinal))
					st = kv.Key.Substring((study + "|estado|").Length).Replace('_', ' ');
			return study + " " + (100.0 * all.Hits / all.Resolved).ToString("0", System.Globalization.CultureInfo.InvariantCulture) + " % ("
				+ all.Hits + "/" + all.Resolved + ") " + st;
		}
	}

	/// <summary>
	/// E1-v2 (ficha congelada el 29/11/2026, stop A elegido antes de septiembre): los mismos precios que tools/e1.py levels(..., "A").
	/// R = IBH - IBL en ticks. Objetivo: borde roto + techo(0,5 R). Stop A: borde roto - techo(0,6 R), hacia adentro del IB.
	/// </summary>
	public static class E1v2
	{
		public static readonly TimeSpan BreakFrom = new TimeSpan(10, 30, 0);
		public static readonly TimeSpan Cutoff = new TimeSpan(15, 55, 0);
		public static long CeilFrac(long r, long num, long den) { return (r * num + den - 1) / den; }
		public static long Target(long ibh, long ibl, int d) { long t = CeilFrac(ibh - ibl, 1, 2); return d > 0 ? ibh + t : ibl - t; }
		public static long StopA(long ibh, long ibl, int d) { long s = CeilFrac(ibh - ibl, 6, 10); return d > 0 ? ibh - s : ibl + s; }
	}

	/// <summary>
	/// E1-v2 en vivo, operación por operación: primera ruptura del IB desde las 10:30 (1 tick afuera), una por día, y qué nivel se toca
	/// primero (objetivo o stop A) hasta las 15:55. Con operaciones ordenadas no hay segundos ambiguos: si un segundo rompe los dos
	/// lados o toca los dos niveles, gana el que llegó primero (en el laboratorio, sin ticks, ese caso queda AMBIGUO o fuera).
	/// Es un estudio de niveles tocados, no una ejecución de la ATM.
	/// </summary>
	public sealed class E1Tracker
	{
		public readonly long Ibh, Ibl;
		public int Side;                          // 0 sin ruptura, +1 arriba, -1 abajo
		public DateTime BreakNy, EndNy;           // hora de NY al segundo
		public long Target, Stop;
		public string Result = "SIN_RUPTURA";     // SIN_RUPTURA, EN_CURSO, OBJETIVO_PRIMERO, STOP_PRIMERO, NINGUNO
		public bool Closed;                       // pasó el corte de las 15:55 o terminó la RTH
		public long BestFavor, WorstAgainst;      // ticks desde el borde roto: máximo a favor y máximo en contra (>= 0)

		public E1Tracker(long ibh, long ibl) { Ibh = ibh; Ibl = ibl; }

		/// <summary>True si esta operación cambia el estado (ruptura o resolución): el indicador calcula entonces la hora exacta.</summary>
		public bool Triggers(long px)
		{
			if (Closed) return false;
			if (Side == 0) return px >= Ibh + 1 || px <= Ibl - 1;
			return Result == "EN_CURSO" && (Side > 0 ? px >= Target || px <= Stop : px <= Target || px >= Stop);
		}

		/// <summary>Una operación RTH, en orden, con su hora de NY.</summary>
		public void Add(DateTime ny, long px)
		{
			if (Closed) return;
			TimeSpan t = ny.TimeOfDay;
			if (t < E1v2.BreakFrom) return;
			if (t >= E1v2.Cutoff) { Finish(); return; }
			if (Side == 0)
			{
				int d = px >= Ibh + 1 ? 1 : px <= Ibl - 1 ? -1 : 0;
				if (d == 0) return;
				Side = d;
				BreakNy = Sec(ny);
				Target = E1v2.Target(Ibh, Ibl, d);
				Stop = E1v2.StopA(Ibh, Ibl, d);
				Result = "EN_CURSO";
			}
			if (Result != "EN_CURSO") return;
			long edge = Side > 0 ? Ibh : Ibl;
			long fav = (px - edge) * Side, adv = (edge - px) * Side;
			if (fav > BestFavor) BestFavor = fav;
			if (adv > WorstAgainst) WorstAgainst = adv;
			if (Side > 0 ? px >= Target : px <= Target) { Result = "OBJETIVO_PRIMERO"; EndNy = Sec(ny); }
			else if (Side > 0 ? px <= Stop : px >= Stop) { Result = "STOP_PRIMERO"; EndNy = Sec(ny); }
		}

		/// <summary>Corte de las 15:55 o fin de la RTH: una ruptura sin resolver queda NINGUNO.</summary>
		public void Finish()
		{
			Closed = true;
			if (Result == "EN_CURSO") Result = "NINGUNO";
		}

		private static DateTime Sec(DateTime t) { return new DateTime(t.Year, t.Month, t.Day, t.Hour, t.Minute, t.Second); }

		/// <summary>Copia para la foto inmutable que lee el hilo de la gráfica.</summary>
		public E1Tracker Copy()
		{
			return new E1Tracker(Ibh, Ibl) { Side = Side, BreakNy = BreakNy, EndNy = EndNy, Target = Target, Stop = Stop, Result = Result, Closed = Closed,
				BestFavor = BestFavor, WorstAgainst = WorstAgainst };
		}
	}

	/// <summary>Niveles RTH de una sesión para la lectura de contexto (ayer o anteayer). Ok = sesión RTH completa del mismo contrato.</summary>
	public struct CtxLevels
	{
		public bool Ok;
		public DateTime Date;
		public long Poc, Vah, Val, High, Low;
	}

	public sealed class LevelVisit
	{
		public string Name;
		public long Level;
		public bool Visited;
		public DateTime FirstNy;     // minuto (hora de NY) de la primera visita
		public int Side;             // +1 llegó desde arriba, -1 desde abajo, 0 la noche abrió en el nivel
	}

	/// <summary>
	/// Visitas de la noche (18:00 ET del día anterior a 09:30 ET) al POC, VAH y VAL de ayer. Visitar = el rango negociado desde el
	/// inicio de la noche (mínimo y máximo acumulados) contiene el nivel: una operación exacta y un salto por encima del nivel
	/// cuentan igual, y con operaciones o con barras de 1 minuto da el mismo minuto. Lado = de qué lado del nivel fue la primera
	/// operación de la noche (antes de la primera visita todo quedó de ese lado). Mismo cálculo que tools/contexto.py.
	/// </summary>
	public sealed class OvernightVisits
	{
		public readonly LevelVisit Poc, Vah, Val;
		public bool HasData;
		public long FirstPrice, Low, High;
		public DateTime FirstNy, LastNy;     // minutos (hora de NY) de la primera y la última operación vistas

		public OvernightVisits(long poc, long vah, long val)
		{
			Poc = new LevelVisit { Name = "POC", Level = poc };
			Vah = new LevelVisit { Name = "VAH", Level = vah };
			Val = new LevelVisit { Name = "VAL", Level = val };
		}

		/// <summary>Una operación (first = high = low = precio) o una barra de 1 minuto (apertura, máximo, mínimo), en orden.</summary>
		public void Add(DateTime ny, long first, long high, long low)
		{
			DateTime m = new DateTime(ny.Year, ny.Month, ny.Day, ny.Hour, ny.Minute, 0);
			if (!HasData) { HasData = true; FirstPrice = first; Low = low; High = high; FirstNy = m; }
			else { if (low < Low) Low = low; if (high > High) High = high; }
			if (m > LastNy) LastNy = m;
			Mark(Poc, m);
			Mark(Vah, m);
			Mark(Val, m);
		}

		private void Mark(LevelVisit v, DateTime m)
		{
			if (v.Visited || Low > v.Level || High < v.Level) return;
			v.Visited = true;
			v.FirstNy = m;
			v.Side = FirstPrice > v.Level ? 1 : FirstPrice < v.Level ? -1 : 0;
		}
	}

	/// <summary>
	/// Lectura de contexto AMT a las 09:30 ET (CTX-v1), con información disponible a esa hora: ayer y anteayer (sesiones RTH
	/// completas), la noche y la apertura. El mismo texto sale de tools/contexto.py; "mnq.ps1 probar" compara los dos.
	/// </summary>
	public static class AmtContext
	{
		private static readonly System.Globalization.CultureInfo Inv = System.Globalization.CultureInfo.InvariantCulture;

		/// <summary>Noche completa: primera operación en el minuto 18:05 ET del día anterior o antes, y última en 09:25 ET o después.</summary>
		public static bool NightComplete(OvernightVisits n, DateTime tradeDate)
		{
			return n != null && n.HasData && n.FirstNy <= tradeDate.Date.AddDays(-1).Add(new TimeSpan(18, 5, 0))
				&& n.LastNy >= tradeDate.Date.Add(new TimeSpan(9, 25, 0));
		}

		/// <summary>Ticks de precio comunes a las dos áreas de valor (bordes incluidos).</summary>
		public static long OverlapTicks(CtxLevels a, CtxLevels b)
		{
			return Math.Max(0, Math.Min(a.Vah, b.Vah) - Math.Max(a.Val, b.Val) + 1);
		}

		/// <summary>Solapamiento en % del ancho del área de valor de ayer (VAH - VAL + 1 ticks), redondeado al entero (0,5 hacia arriba).</summary>
		public static long OverlapPercent(CtxLevels p, CtxLevels p2)
		{
			long w = p.Vah - p.Val + 1;
			return w <= 0 ? 0 : (200 * OverlapTicks(p, p2) + w) / (2 * w);
		}

		public static string Relation(CtxLevels p, CtxLevels p2)
		{
			if (p.Val == p2.Val && p.Vah == p2.Vah) return "igual al de anteayer";
			if (p.Val > p2.Vah) return "más arriba, sin superposición";
			if (p.Vah < p2.Val) return "más abajo, sin superposición";
			if (p.Val >= p2.Val && p.Vah <= p2.Vah) return "adentro del de anteayer";
			if (p.Val <= p2.Val && p.Vah >= p2.Vah) return "envuelve al de anteayer";
			return p.Vah > p2.Vah ? "superpuesto y más arriba" : "superpuesto y más abajo";
		}

		public static string Signed(long d) { return d == 0 ? "0" : d.ToString("+0;-0", Inv); }

		public static string OpenText(long open, CtxLevels p)
		{
			string where = open > p.High ? "Abrió arriba del rango de ayer"
				: open < p.Low ? "Abrió debajo del rango de ayer"
				: open > p.Vah ? "Abrió arriba del VAH de ayer, dentro de su rango"
				: open < p.Val ? "Abrió debajo del VAL de ayer, dentro de su rango"
				: "Abrió dentro del valor de ayer";
			return where + " (POC " + Signed(open - p.Poc) + ", VAH " + Signed(open - p.Vah) + ", VAL " + Signed(open - p.Val) + " ticks).";
		}

		private static string JoinNames(List<string> names)
		{
			if (names.Count == 1) return names[0];
			return string.Join(", ", names.GetRange(0, names.Count - 1).ToArray()) + " y " + names[names.Count - 1];
		}

		/// <summary>inProgress = antes de las 09:30: si la noche empezó a tiempo, lo no visitado es "todavía sin visitar".</summary>
		public static string NightText(OvernightVisits n, DateTime tradeDate, bool inProgress)
		{
			if (n == null || !n.HasData) return "Noche: sin datos.";
			bool complete = NightComplete(n, tradeDate);
			bool live = !complete && inProgress && n.FirstNy <= tradeDate.Date.AddDays(-1).Add(new TimeSpan(18, 5, 0));
			var items = new List<string>();
			var rest = new List<string>();
			foreach (LevelVisit v in new[] { n.Poc, n.Vah, n.Val })
			{
				if (!v.Visited) { rest.Add(v.Name); continue; }
				items.Add(v.Name + " visitado " + v.FirstNy.ToString("HH:mm", Inv) + " ET " + (v.Side > 0 ? "desde arriba" : v.Side < 0 ? "desde abajo" : "(la noche abrió en el nivel)"));
			}
			if (rest.Count > 0) items.Add(JoinNames(rest) + (complete ? " sin visitar" : live ? " todavía sin visitar" : " sin datos"));
			return "Noche: " + string.Join("; ", items.ToArray()) + (complete ? "" : live ? " (noche en curso)" : " (datos nocturnos incompletos)") + ".";
		}

		public static string PriorText(CtxLevels p, CtxLevels p2)
		{
			if (!p2.Ok) return "Anteayer (" + p2.Date.ToString("dd/MM", Inv) + ") no disponible.";
			long shift = p.Poc - p2.Poc;
			string poc = shift == 0 ? "POC de ayer igual al de anteayer" : "POC de ayer " + Math.Abs(shift).ToString(Inv) + " ticks " + (shift > 0 ? "arriba" : "abajo") + " del de anteayer";
			return "Ayer " + p.Date.ToString("dd/MM", Inv) + " vs anteayer " + p2.Date.ToString("dd/MM", Inv) + ": " + poc + "; valor " + Relation(p, p2) + ", "
				+ OverlapPercent(p, p2).ToString(Inv) + " % superpuesto.";
		}

		/// <summary>Lectura completa. hasOpen = false antes de las 09:30 (la apertura todavía no existe).</summary>
		public static string Reading(DateTime tradeDate, CtxLevels p, CtxLevels p2, OvernightVisits n, bool hasOpen, long open)
		{
			string head = tradeDate.ToString("dd/MM", Inv) + ": ";
			if (!p.Ok) return head + "sin lectura de contexto: ayer (" + p.Date.ToString("dd/MM", Inv) + ") no es una sesión RTH completa del mismo contrato.";
			return head + (hasOpen ? OpenText(open, p) : "Apertura pendiente (09:30 ET).") + " " + NightText(n, tradeDate, !hasOpen) + " " + PriorText(p, p2);
		}

		// ---- Lectura breve (panel Compacto): los mismos datos que Reading en 3 renglones cortos. Espejo de brief() en tools/contexto.py.
		private static string LocBrief(long open, CtxLevels p)
		{
			return open > p.High ? "arriba del rango de ayer" : open < p.Low ? "debajo del rango de ayer" : open > p.Vah ? "arriba del VAH, en el rango"
				: open < p.Val ? "debajo del VAL, en el rango" : "dentro del valor de ayer";
		}

		private static string RelBrief(string relation)
		{
			switch (relation)
			{
				case "igual al de anteayer": return "igual";
				case "más arriba, sin superposición": return "más arriba";
				case "más abajo, sin superposición": return "más abajo";
				case "adentro del de anteayer": return "adentro";
				case "envuelve al de anteayer": return "envuelve";
				default: return relation;   // "superpuesto y más arriba" / "superpuesto y más abajo"
			}
		}

		public static string NightBrief(OvernightVisits n, DateTime tradeDate, bool inProgress)
		{
			if (n == null || !n.HasData) return "Noche: sin datos";
			bool complete = NightComplete(n, tradeDate);
			bool live = !complete && inProgress && n.FirstNy <= tradeDate.Date.AddDays(-1).Add(new TimeSpan(18, 5, 0));
			var items = new List<string>();
			var rest = new List<string>();
			foreach (LevelVisit v in new[] { n.Poc, n.Vah, n.Val })
			{
				if (!v.Visited) { rest.Add(v.Name); continue; }
				items.Add(v.Name + " visitado " + v.FirstNy.ToString("HH:mm", Inv) + " " + (v.Side > 0 ? "desde arriba" : v.Side < 0 ? "desde abajo" : "abrió en el nivel"));
			}
			if (rest.Count > 0) items.Add(JoinNames(rest) + (complete ? " sin visitar" : live ? " todavía sin visitar" : " sin datos"));
			return "Noche: " + string.Join(" · ", items.ToArray()) + (complete ? "" : live ? " (en curso)" : " (incompleta)");
		}

		public static string PriorBrief(CtxLevels p, CtxLevels p2)
		{
			if (!p2.Ok) return "Anteayer (" + p2.Date.ToString("dd/MM", Inv) + ") no disponible";
			return "Ayer vs anteayer: valor " + RelBrief(Relation(p, p2)) + " (" + OverlapPercent(p, p2).ToString(Inv) + " % en común) · POC " + Signed(p.Poc - p2.Poc) + " ticks";
		}

		/// <summary>Lectura breve: apertura, noche y ayer contra anteayer, un renglón cada uno (separados por \n).</summary>
		public static string Brief(DateTime tradeDate, CtxLevels p, CtxLevels p2, OvernightVisits n, bool hasOpen, long open)
		{
			string d = tradeDate.ToString("dd/MM", Inv);
			if (!p.Ok) return d + " · sin lectura de contexto: ayer (" + p.Date.ToString("dd/MM", Inv) + ") no es RTH completa del mismo contrato";
			string l1 = d + " · " + (hasOpen ? "abrió " + LocBrief(open, p) + " · POC " + Signed(open - p.Poc) + " · VAH " + Signed(open - p.Vah) + " · VAL " + Signed(open - p.Val) + " ticks"
				: "apertura pendiente (09:30 ET)");
			return l1 + "\n" + NightBrief(n, tradeDate, !hasOpen) + "\n" + PriorBrief(p, p2);
		}
	}

	/// <summary>
	/// Reingreso desde abajo (CTX-v1), en vivo: para una apertura debajo del VAL de ayer, primer toque del VAL y del POC (09:30-10:29:59),
	/// confirmación con el primer cierre de 5 min dentro del valor [VAL, VAH] que termine hasta las 10:25, y después qué llega primero
	/// hasta las 10:30: el POC o una operación debajo del VAL (VAL - 1 tick). Mismo cálculo que reentry() y first_touches() de
	/// tools/contexto.py. Solo usa lo ya ocurrido: el cierre de una barra de 5 min se conoce con la primera operación de una barra
	/// posterior (nunca antes de que termine), y la carrera solo mira operaciones desde la confirmación.
	/// Add recibe una operación (máximo = mínimo = cierre = precio) o una barra (de 1 segundo, para el laboratorio). Con barras, si un
	/// mismo segundo toca el POC y debajo del VAL, el resultado es AMBIGUO; con operaciones en orden no puede pasar.
	/// </summary>
	public sealed class ReentryTracker
	{
		public const int ConfirmLastEndMin = 55;     // minutos desde las 09:30: la barra de confirmación termina hasta las 10:25
		public const int RaceEndS = 3600;            // 10:30:00
		private static readonly TimeSpan Open = new TimeSpan(9, 30, 0);
		public readonly DateTime TradeDate;
		public readonly long Poc, Vah, Val;
		public string Result = "ESPERANDO";           // ESPERANDO, EN_CARRERA, SIN_REINGRESO, REINGRESO_EN_POC_O_ARRIBA, POC_PRIMERO, VAL_PRIMERO, NINGUNO, AMBIGUO
		public DateTime ValTouchNy = DateTime.MinValue, PocTouchNy = DateTime.MinValue, ConfirmNy = DateTime.MinValue, EndNy = DateTime.MinValue;
		public long ConfirmClose;
		public bool Finished;                         // llegó una operación de las 10:30 o después (o terminó la RTH)
		private int bucket = -1;
		private long bucketClose;

		public ReentryTracker(DateTime tradeDate, long poc, long vah, long val) { TradeDate = tradeDate.Date; Poc = poc; Vah = vah; Val = val; }

		/// <summary>True si esta operación puede fijar una hora (toque o resolución): el indicador calcula entonces la hora exacta.</summary>
		public bool Triggers(long px)
		{
			if (Finished) return false;
			return (ValTouchNy == DateTime.MinValue && px >= Val) || (PocTouchNy == DateTime.MinValue && px >= Poc)
				|| (Result == "EN_CARRERA" && (px >= Poc || px <= Val - 1));
		}

		/// <summary>Una operación o barra RTH en orden, con hora de NY. Devuelve true si cambió lo que muestra el panel.</summary>
		public bool Add(DateTime ny, long high, long low, long close)
		{
			if (Finished) return false;
			int s = (int)Math.Floor((ny - TradeDate.Add(Open)).TotalSeconds);
			if (s < 0) return false;
			string before = Signature();
			int b = s / 300;
			if (Result == "ESPERANDO" && bucket >= 0 && b != bucket) CloseBucket();   // terminó la barra de 5 min anterior
			if (s >= RaceEndS) { Finish(); return Signature() != before; }
			DateTime t = new DateTime(ny.Year, ny.Month, ny.Day, ny.Hour, ny.Minute, ny.Second);
			if (ValTouchNy == DateTime.MinValue && high >= Val) ValTouchNy = t;
			if (PocTouchNy == DateTime.MinValue && high >= Poc) PocTouchNy = t;
			if (Result == "ESPERANDO")
			{
				if ((b + 1) * 5 > ConfirmLastEndMin) Result = "SIN_REINGRESO";      // desde las 10:25 ya no hay barra que pueda confirmar
				else { bucket = b; bucketClose = close; }
			}
			else if (Result == "EN_CARRERA")
			{
				bool hit = high >= Poc, bad = low <= Val - 1;
				if (hit && !bad) { Result = "POC_PRIMERO"; EndNy = t; }
				else if (bad && !hit) { Result = "VAL_PRIMERO"; EndNy = t; }
				else if (hit && bad) { Result = "AMBIGUO"; EndNy = t; }
			}
			return Signature() != before;
		}

		/// <summary>10:30 o fin de la RTH: sin confirmación = SIN_REINGRESO; carrera abierta = NINGUNO.</summary>
		public void Finish()
		{
			if (Finished) return;
			if (Result == "ESPERANDO" && bucket >= 0) CloseBucket();
			if (Result == "ESPERANDO") Result = "SIN_REINGRESO";
			else if (Result == "EN_CARRERA") Result = "NINGUNO";
			Finished = true;
		}

		private void CloseBucket()
		{
			if (bucketClose < Val || bucketClose > Vah) return;
			ConfirmNy = TradeDate.Add(Open).AddMinutes((bucket + 1) * 5);
			ConfirmClose = bucketClose;
			Result = bucketClose >= Poc ? "REINGRESO_EN_POC_O_ARRIBA" : "EN_CARRERA";
		}

		private string Signature()
		{
			return Result + "|" + ValTouchNy.Ticks + "|" + PocTouchNy.Ticks + "|" + ConfirmNy.Ticks + "|" + EndNy.Ticks + "|" + Finished;
		}

		public ReentryTracker Copy()
		{
			var c = new ReentryTracker(TradeDate, Poc, Vah, Val) { Result = Result, ValTouchNy = ValTouchNy, PocTouchNy = PocTouchNy, ConfirmNy = ConfirmNy,
				EndNy = EndNy, ConfirmClose = ConfirmClose, Finished = Finished };
			c.bucket = bucket;
			c.bucketClose = bucketClose;
			return c;
		}

		/// <summary>
		/// El reingreso en pocas palabras para el renglón único del panel Compacto, solo mientras se resuelve (09:30-10:30); null al
		/// terminar (el resultado con sus horas sigue en Completo, Text()).
		/// </summary>
		public string Brief()
		{
			if (Finished) return null;
			switch (Result)
			{
				case "ESPERANDO": return ValTouchNy != DateTime.MinValue ? "reingreso: VAL tocado, sin confirmar" : "reingreso: VAL sin tocar";
				case "SIN_REINGRESO": return "sin reingreso";
				case "EN_CARRERA": return "reingreso confirmado: ¿POC o debajo del VAL?";
				case "REINGRESO_EN_POC_O_ARRIBA": return "reingreso en el POC o arriba";
				case "POC_PRIMERO": return "reingreso: POC primero";
				case "VAL_PRIMERO": return "reingreso: debajo del VAL primero";
				case "NINGUNO": return "reingreso sin resolver";
				default: return "reingreso ambiguo";
			}
		}

		/// <summary>
		/// Renglón del panel: "RTH: ..." para distinguir el toque de la sesión regular de la visita nocturna ("Noche: ..."). Estado y hora
		/// de cada hecho. Mismo texto que reentry_text() de tools/contexto.py para los resultados finales.
		/// </summary>
		public string Text()
		{
			var inv = System.Globalization.CultureInfo.InvariantCulture;
			string head = "RTH: " + (ValTouchNy != DateTime.MinValue ? "VAL tocado " + ValTouchNy.ToString("HH:mm:ss", inv) : "VAL sin tocar");
			string conf = ConfirmNy != DateTime.MinValue ? " · reingreso confirmado " + ConfirmNy.ToString("HH:mm", inv) : "";
			string end = EndNy != DateTime.MinValue ? EndNy.ToString("HH:mm:ss", inv) : "";
			switch (Result)
			{
				case "ESPERANDO": return head + (ValTouchNy != DateTime.MinValue ? " · reingreso sin confirmar" : "");
				case "SIN_REINGRESO": return head + " · sin reingreso confirmado hasta 10:25";
				case "EN_CARRERA": return head + conf + " · POC o debajo del VAL: en curso hasta 10:30";
				case "REINGRESO_EN_POC_O_ARRIBA": return head + conf + " con cierre en el POC o arriba";
				case "POC_PRIMERO": return head + conf + " · POC " + end + " antes de volver debajo del VAL";
				case "VAL_PRIMERO": return head + conf + " · debajo del VAL " + end + " antes del POC";
				case "NINGUNO": return head + conf + " · ni POC ni debajo del VAL hasta 10:30";
				default: return head + conf + " · POC y debajo del VAL en el mismo segundo " + end + " (ambiguo)";
			}
		}
	}

	/// <summary>Una fila de estudios_resumen.csv (tools/estudios.py): casos que siguieron, casos resueltos e IC 95 %.</summary>
	public sealed class StudyRate
	{
		public int Hits, Resolved;
		public double Low = double.NaN, High = double.NaN;
	}

	public static class StudyCsv
	{
		/// <summary>Clave "estudio|division|valor" (por ejemplo "E1|TODOS|TODOS", "E1|estado|NO_VALIDADO"). Filas mal formadas se ignoran.</summary>
		public static Dictionary<string, StudyRate> Parse(IEnumerable<string> lines)
		{
			var r = new Dictionary<string, StudyRate>(StringComparer.Ordinal);
			var inv = System.Globalization.CultureInfo.InvariantCulture;
			int iStudy = -1, iDiv = -1, iVal = -1, iHits = -1, iRes = -1, iLo = -1, iHi = -1;
			bool header = true;
			foreach (string raw in lines)
			{
				string[] f = raw.TrimEnd('\r', '\n').TrimStart('﻿').Split(',');
				if (header)
				{
					header = false;
					for (int i = 0; i < f.Length; i++)
						switch (f[i].Trim())
						{
							case "estudio": iStudy = i; break;
							case "division": iDiv = i; break;
							case "valor": iVal = i; break;
							case "sigue": iHits = i; break;
							case "resueltos": iRes = i; break;
							case "ic_bajo": iLo = i; break;
							case "ic_alto": iHi = i; break;
						}
					if (iStudy < 0 || iDiv < 0 || iVal < 0 || iHits < 0 || iRes < 0) return r;
					continue;
				}
				int need = Math.Max(Math.Max(iStudy, iDiv), Math.Max(iVal, Math.Max(iHits, iRes)));
				if (f.Length <= need) continue;
				int hits, res;
				if (!int.TryParse(f[iHits], System.Globalization.NumberStyles.Integer, inv, out hits) ||
					!int.TryParse(f[iRes], System.Globalization.NumberStyles.Integer, inv, out res) || hits < 0 || res < hits)
					continue;
				var s = new StudyRate { Hits = hits, Resolved = res };
				double v;
				if (iLo >= 0 && iLo < f.Length && double.TryParse(f[iLo], System.Globalization.NumberStyles.Float, inv, out v)) s.Low = v;
				if (iHi >= 0 && iHi < f.Length && double.TryParse(f[iHi], System.Globalization.NumberStyles.Float, inv, out v)) s.High = v;
				r[f[iStudy] + "|" + f[iDiv] + "|" + f[iVal]] = s;
			}
			return r;
		}
	}
}
