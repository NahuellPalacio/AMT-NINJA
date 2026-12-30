// MNQ AMT / Imbalance - núcleo puro (sin dependencias de NinjaTrader) del indicador MNQImbalance, regla IMB-v0.2.1
// (investigacion/orderflow/fase2/36 y 36b). Traducción línea por línea de la clase Motor de fase2/imb_nucleo.py, que es la
// referencia: tools/ImbalanceCheck.cs los contrasta al 100 % sobre los mismos ticks.
// No contiene lógica de órdenes. El lado agresor es INFERIDO de la cotización (regla FP-v0.1), no lo informa el mercado.
//
// Unidades: horas en unidades de 100 ns (las de NinjaTrader), precios en ticks, contratos enteros. El motor no sabe de zonas
// horarias: quien lo usa le dice cuándo es la noche (Night), la apertura (Open), la RTH (Tick) y el cierre (Finish). Las piezas
// del indicador que sí dependen de la hora o de archivos (ImbCalendar, ImbLogCursor, ImbContract, ImbFileLock, ImbTickCapture)
// están al final, también sin tipos de NinjaTrader, para probarlas fuera de él (ImbalanceCheck pruebas / ventanas / continuo).
// C# 5: sin interpolación de textos, sin miembros con =>, sin inicializadores de propiedades.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;

namespace MnqAmt.Imbalance
{
	/// <summary>Parámetros de IMB-v0.2.1. Los valores de fábrica son los aprobados (36 §1).</summary>
	public sealed class ImbConfig
	{
		public int BarSeconds = 30;            // velas de reloj: 30 (principal) o 15
		public bool Diagonal = true;           // false = horizontal
		public int Ratio = 5;
		public string Vmin = "K2";             // "A5", "A10", "A20" (fijo) o "K2", "K3" (adaptativo)
		public int Stack = 3;
		public bool ZerosInfinite = true;      // ceros "infinito" (FP-v0.1); false = "excluir"
		public bool SkippedAsZero = true;      // saltados "cero" (FP-v0.1); false = "excluir"
		public bool F1 = true;                 // solo del lado correcto
		public bool F2 = false;                // publicación demorada: descartar si la vela siguiente la toca
		public int ExpirySeconds = 1800;
		public bool TickRule = false;          // regla del tick (solo sensibilidad)
		public string Init = "nocturno";       // "nocturno" (v0.2) | "ninguno" (v0.1) | "esperar20"

		public bool Adaptive { get { return Vmin.StartsWith("K", StringComparison.Ordinal); } }
		public int VminNumber { get { return int.Parse(Vmin.Substring(1), CultureInfo.InvariantCulture); } }

		/// <summary>Texto canónico de la configuración (para la huella y los registros).</summary>
		public string Canonical()
		{
			return string.Format(CultureInfo.InvariantCulture, "IMB-v0.2.1|P{0}|{1}|r{2}|{3}|S{4}|ceros_{5}|salt_{6}|F1_{7}|F2_{8}|E{9}|lado_{10}|ini_{11}",
				BarSeconds, Diagonal ? "diag" : "hori", Ratio, Vmin, Stack, ZerosInfinite ? "inf" : "excl", SkippedAsZero ? "cero" : "excl",
				F1 ? 1 : 0, F2 ? 1 : 0, ExpirySeconds, TickRule ? "tick" : "cotizacion", Init);
		}

		/// <summary>FNV-1a de 64 bits del texto canónico.</summary>
		public string Hash()
		{
			ulong h = 14695981039346656037UL;
			foreach (byte b in Encoding.UTF8.GetBytes(Canonical())) { h ^= b; h *= 1099511628211UL; }
			return h.ToString("x16", CultureInfo.InvariantCulture);
		}
	}

	public sealed class ImbZone
	{
		public string Id;
		public int Side;                 // +1 compradora, -1 vendedora
		public long Lo, Hi;              // banda en ticks
		public int Levels;
		public long RatioNum, RatioDen;  // razón máxima como fracción exacta; RatioDen = 0 -> "∞"
		public long StackVolume, TradedVolume;
		public int ZeroDen, Skipped;
		public long BarClose, Tf, Vmin;
		public int Overlap;              // "solapa"
	}

	public struct ImbEvent
	{
		public string ZoneId;
		public string State;             // ACTIVA, TOCADA, MITIGADA, VENCIDA, FIN_SESION
		public long Time;
	}

	public static class ImbRules
	{
		public const int VminFloor = 5;
		public const int Window = 20;
		public const int MinNight = 10;
		public const long Sec = 10000000L;
		public const long NightWindow = 3600L * Sec;
		public const long GapLimit = 300L * Sec;

		/// <summary>Vmin de una vela: fijo, o máx(5, techo(k · mediana)) de los valores de las velas del grupo; sin valores, 5.</summary>
		public static long VminOf(ImbConfig c, IList<long[]> pool)
		{
			if (!c.Adaptive) return c.VminNumber;
			int n = 0;
			foreach (long[] x in pool) n += x.Length;
			if (n == 0) return VminFloor;
			long[] all = new long[n];
			int k = 0;
			foreach (long[] x in pool) { Array.Copy(x, 0, all, k, x.Length); k += x.Length; }
			Array.Sort(all);
			double m = (n % 2 == 1) ? all[n / 2] : (all[n / 2 - 1] + all[n / 2]) / 2.0;
			long v = (long)Math.Ceiling(c.VminNumber * m);
			return Math.Max(VminFloor, v);
		}

		/// <summary>36 §2: estado de inicio y grupo inicial (últimas 20 velas nocturnas de la ventana).</summary>
		public static string InitState(ImbConfig c, int nightBars, bool missing, List<long[]> night, out List<long[]> pool0)
		{
			pool0 = new List<long[]>();
			if (!c.Adaptive) return "NO_APLICA";
			if (c.Init == "ninguno") return "NINGUNO";
			if (c.Init == "esperar20") return "ESPERA20";
			if (missing || nightBars < MinNight) return "SIN_INICIAR";
			int from = Math.Max(0, night.Count - Window);
			for (int i = from; i < night.Count; i++) pool0.Add(night[i]);
			if (VminOf(c, pool0) == VminFloor) { pool0 = new List<long[]>(); return "SIN_INICIAR"; }
			return nightBars >= Window ? "INICIADO" : "PARCIAL";
		}

		public static bool Allowed(string state, int poolCount)
		{
			return state == "NO_APLICA" || state == "NINGUNO" || poolCount >= Window;
		}

		/// <summary>36b §1: datos faltantes por huecos en [start, open): sin ticks, o más de 300 s antes del primero, entre dos, o
		/// después del último. times en orden de llegada. maxGapSeconds = el hueco mayor.</summary>
		public static bool MissingByGaps(IList<long> times, long start, long open, out double maxGapSeconds)
		{
			long first = long.MinValue, last = long.MinValue, prev = long.MinValue, maxIn = 0;
			bool any = false;
			foreach (long t in times)
			{
				if (t < start || t >= open) continue;
				if (!any) { first = t; any = true; }
				else if (t - prev > maxIn) maxIn = t - prev;
				prev = t;
				last = t;
			}
			if (!any) { maxGapSeconds = (open - start) / (double)Sec; return true; }
			long g = Math.Max(Math.Max(first - start, open - last), maxIn);
			maxGapSeconds = g / (double)Sec;
			return g > GapLimit;
		}

		static long[] PoolValues(long[] C, long[] V)
		{
			List<long> v = new List<long>();
			foreach (long x in C) if (x > 0) v.Add(x);
			foreach (long x in V) if (x > 0) v.Add(x);
			return v.ToArray();
		}

		public static long[] PoolOf(long[] C, long[] V) { return PoolValues(C, V); }

		/// <summary>Zonas candidatas de una vela cerrada (antes de F2). Arreglos desde L (índice 0) hasta H.</summary>
		public static List<ImbZone> ZonesOfBar(long L, long[] C, long[] V, long[] N, long closePx, long barClose, ImbConfig c, long vmin)
		{
			int n = C.Length;
			long[] tot = new long[n];
			for (int i = 0; i < n; i++) tot[i] = C[i] + V[i] + N[i];
			List<ImbZone> outp = new List<ImbZone>();
			for (int pass = 0; pass < 2; pass++)
			{
				int side = pass == 0 ? 1 : -1;
				long[] num = side == 1 ? C : V;
				long[] den = new long[n];
				bool[] valid = new bool[n], sk = new bool[n], mask = new bool[n];
				for (int i = 0; i < n; i++)
				{
					if (c.Diagonal)
					{
						if (side == 1) { valid[i] = i >= 1; if (i >= 1) { den[i] = V[i - 1]; sk[i] = tot[i - 1] == 0; } }
						else { valid[i] = i <= n - 2; if (i <= n - 2) { den[i] = C[i + 1]; sk[i] = tot[i + 1] == 0; } }
						if (!c.SkippedAsZero && sk[i]) valid[i] = false;
					}
					else
					{
						valid[i] = true;
						den[i] = side == 1 ? V[i] : C[i];
					}
					mask[i] = valid[i] && num[i] > 0 && num[i] >= vmin
						&& ((den[i] > 0 && num[i] >= c.Ratio * den[i]) || (den[i] == 0 && c.ZerosInfinite));
				}
				int a = 0;
				while (a < n)
				{
					if (!mask[a]) { a++; continue; }
					int b = a;
					while (b + 1 < n && mask[b + 1]) b++;
					if (b - a + 1 >= c.Stack)
					{
						long lo = L + a, hi = L + b;
						bool keep = !c.F1 || (side == 1 ? hi < closePx : lo > closePx);
						if (keep)
						{
							ImbZone z = new ImbZone();
							z.Side = side; z.Lo = lo; z.Hi = hi; z.Levels = b - a + 1; z.BarClose = barClose; z.Vmin = vmin;
							long bn = 0, bd = 1;
							bool inf = false;
							for (int k = a; k <= b; k++)
							{
								z.StackVolume += num[k];
								z.TradedVolume += tot[k];
								if (den[k] == 0) { z.ZeroDen++; inf = true; }
								if (sk[k]) z.Skipped++;
								if (den[k] > 0 && (bn == 0 || num[k] * bd > bn * den[k])) { bn = num[k]; bd = den[k]; }
							}
							if (inf) { z.RatioNum = 1; z.RatioDen = 0; }
							else { long g = Gcd(bn, bd); z.RatioNum = bn / g; z.RatioDen = bd / g; }
							outp.Add(z);
						}
					}
					a = b + 1;
				}
			}
			return outp;
		}

		static long Gcd(long a, long b) { while (b != 0) { long t = a % b; a = b; b = t; } return Math.Abs(a); }

		public static string ZoneId(string date, long tf, int side, long lo)
		{
			return date + "|" + tf.ToString(CultureInfo.InvariantCulture) + "|" + (side == 1 ? "C" : "V") + "|" + lo.ToString(CultureInfo.InvariantCulture);
		}
	}

	/// <summary>Motor tick por tick (= Motor de imb_nucleo.py). Una instancia por fecha operativa.</summary>
	public sealed class ImbEngine
	{
		readonly ImbConfig cfg;
		readonly string date;
		readonly long ps, expiry;
		bool hasCur;
		long cur;
		readonly SortedDictionary<long, long[]> cells = new SortedDictionary<long, long[]>();
		long lastPx;
		bool hasPrev;
		long prevPx;
		int prevSide;
		readonly List<long[]> pool = new List<long[]>();
		List<ImbZone> pend = new List<ImbZone>();
		readonly List<KeyValuePair<long, long[]>> night = new List<KeyValuePair<long, long[]>>();
		readonly List<ImbZone> live = new List<ImbZone>();
		readonly List<bool> touched = new List<bool>();

		public readonly List<ImbZone> Zones = new List<ImbZone>();
		public readonly List<ImbEvent> Events = new List<ImbEvent>();
		public string InitState;
		public int NightBars;
		public long VminInitial = -1;     // -1 = sin grupo inicial
		public int Suppressed;
		public long TicksSeen;
		public bool IsOpen;               // ya pasó la apertura (Open)

		/// <summary>Velas nocturnas ya cerradas mientras se acumula la noche (solo lectura, para el panel).</summary>
		public int NightBarsSoFar { get { return night.Count; } }

		/// <summary>Vmin que usaría la próxima vela (solo lectura, para el panel); -1 si todavía no hay grupo o la sesión espera.</summary>
		public long VminNow
		{
			get
			{
				if (!IsOpen || !ImbRules.Allowed(InitState, pool.Count)) return -1;
				if (cfg.Adaptive && pool.Count == 0) return -1;
				return ImbRules.VminOf(cfg, pool);
			}
		}

		public ImbEngine(ImbConfig c, string tradeDate)
		{
			cfg = c;
			date = tradeDate;
			ps = c.BarSeconds * ImbRules.Sec;
			expiry = c.ExpirySeconds * ImbRules.Sec;
			List<long[]> p0;
			InitState = ImbRules.InitState(c, 0, false, new List<long[]>(), out p0);
		}

		int SideOf(long p, long b, long a)
		{
			if (cfg.TickRule)
			{
				int s;
				if (!hasPrev) s = 0;
				else if (p > prevPx) s = 1;
				else if (p < prevPx) s = -1;
				else s = prevSide;
				hasPrev = true; prevPx = p; prevSide = s;
				return s;
			}
			if (b >= a) return 0;
			return p >= a ? 1 : (p <= b ? -1 : 0);
		}

		void Add(long p, long v, int s)
		{
			long[] c;
			if (!cells.TryGetValue(p, out c)) { c = new long[3]; cells[p] = c; }
			c[s == 1 ? 0 : (s == -1 ? 1 : 2)] += v;
		}

		void Arrays(out long L, out long H, out long[] C, out long[] V, out long[] N)
		{
			L = long.MaxValue; H = long.MinValue;
			foreach (long px in cells.Keys) { if (px < L) L = px; if (px > H) H = px; }
			int m = (int)(H - L + 1);
			C = new long[m]; V = new long[m]; N = new long[m];
			foreach (KeyValuePair<long, long[]> kv in cells)
			{
				int i = (int)(kv.Key - L);
				C[i] = kv.Value[0]; V[i] = kv.Value[1]; N[i] = kv.Value[2];
			}
		}

		/// <summary>Tick nocturno (ventana anterior a la apertura): arma velas para el grupo del Vmin; no forma zonas.</summary>
		public void Night(long t, long p, long v, long b, long a)
		{
			int s = SideOf(p, b, a);
			long close = (t / ps + 1) * ps;
			if (!hasCur) { cur = close; hasCur = true; }
			else if (close > cur) { CloseNight(); cur = close; }
			Add(p, v, s);
			lastPx = p;
			TicksSeen++;
		}

		void CloseNight()
		{
			if (cells.Count > 0)
			{
				long L, H; long[] C, V, N;
				Arrays(out L, out H, out C, out V, out N);
				night.Add(new KeyValuePair<long, long[]>(cur, ImbRules.PoolOf(C, V)));
			}
			cells.Clear();
		}

		/// <summary>Apertura RTH (36 §2): cierra la última vela nocturna y elige el estado de inicio.</summary>
		public void Open(long tOpen, bool missing)
		{
			if (hasCur && cur <= tOpen) CloseNight();
			hasCur = false;
			cells.Clear();
			List<long[]> window = new List<long[]>();
			foreach (KeyValuePair<long, long[]> kv in night)
				if (tOpen - ImbRules.NightWindow < kv.Key && kv.Key <= tOpen) window.Add(kv.Value);
			List<long[]> p0;
			if (cfg.Init == "nocturno" && cfg.Adaptive)
			{
				NightBars = window.Count;
				InitState = ImbRules.InitState(cfg, window.Count, missing, window, out p0);
			}
			else
			{
				NightBars = 0;
				InitState = ImbRules.InitState(cfg, 0, missing, new List<long[]>(), out p0);
			}
			VminInitial = p0.Count > 0 ? ImbRules.VminOf(cfg, p0) : -1;
			pool.Clear();
			pool.AddRange(p0);
			night.Clear();
			IsOpen = true;
		}

		void PushPool(long[] x)
		{
			pool.Add(x);
			if (pool.Count > ImbRules.Window) pool.RemoveAt(0);
		}

		ImbZone Create(ImbZone z, long tf)
		{
			z.Tf = tf;
			z.Id = ImbRules.ZoneId(date, tf, z.Side, z.Lo);
			int ov = 0;
			foreach (ImbZone o in live)
				if (o.Side == z.Side && !(o.Hi < z.Lo || o.Lo > z.Hi)) { ov = 1; break; }
			z.Overlap = ov;
			Zones.Add(z);
			ImbEvent e; e.ZoneId = z.Id; e.State = "ACTIVA"; e.Time = tf;
			Events.Add(e);
			return z;
		}

		void CloseBar()
		{
			if (cells.Count == 0) return;
			long L, H; long[] C, V, N;
			Arrays(out L, out H, out C, out V, out N);
			long vm = ImbRules.VminOf(cfg, pool);
			List<ImbZone> nuevas;
			if (ImbRules.Allowed(InitState, pool.Count)) nuevas = ImbRules.ZonesOfBar(L, C, V, N, lastPx, cur, cfg, vm);
			else { nuevas = new List<ImbZone>(); Suppressed++; }
			List<ImbZone> created = new List<ImbZone>();
			if (cfg.F2)
			{
				foreach (ImbZone z in pend)
					if (H < z.Lo || L > z.Hi) created.Add(Create(z, cur));
				pend = nuevas;
			}
			else
			{
				foreach (ImbZone z in nuevas) created.Add(Create(z, cur));
			}
			foreach (ImbZone z in created) { live.Add(z); touched.Add(false); }
			PushPool(ImbRules.PoolOf(C, V));
			cells.Clear();
		}

		void Expire(long t, bool le)
		{
			for (int i = 0; i < live.Count; )
			{
				long et = live[i].Tf + expiry;
				if (le ? et <= t : et < t)
				{
					ImbEvent e; e.ZoneId = live[i].Id; e.State = "VENCIDA"; e.Time = et;
					Events.Add(e);
					live.RemoveAt(i); touched.RemoveAt(i);
				}
				else i++;
			}
		}

		/// <summary>Tick de la RTH: 1) cierre de vela y zonas, 2) vencimientos, 3) el precio actualiza los estados.</summary>
		public void Tick(long t, long p, long v, long b, long a)
		{
			int s = SideOf(p, b, a);
			long close = (t / ps + 1) * ps;
			if (!hasCur) { cur = close; hasCur = true; }
			else if (close > cur) { CloseBar(); cur = close; }
			Expire(t, true);
			for (int i = 0; i < live.Count; )
			{
				ImbZone z = live[i];
				bool mit = z.Side == 1 ? p < z.Lo : p > z.Hi;
				if (!touched[i] && (mit || (z.Lo <= p && p <= z.Hi)))
				{
					touched[i] = true;
					ImbEvent e; e.ZoneId = z.Id; e.State = "TOCADA"; e.Time = t;
					Events.Add(e);
				}
				if (mit)
				{
					ImbEvent e2; e2.ZoneId = z.Id; e2.State = "MITIGADA"; e2.Time = t;
					Events.Add(e2);
					live.RemoveAt(i); touched.RemoveAt(i);
				}
				else i++;
			}
			Add(p, v, s);
			lastPx = p;
			TicksSeen++;
		}

		/// <summary>Cierre: final = fin de la RTH (vencimientos con <=, FIN_SESION); si no, corte (vencimientos con <).</summary>
		public void Finish(long tEnd, bool final)
		{
			if (hasCur && cur <= tEnd) { CloseBar(); hasCur = false; }
			if (final) pend = new List<ImbZone>();
			Expire(tEnd, final);
			if (final)
			{
				foreach (ImbZone z in live)
				{
					ImbEvent e; e.ZoneId = z.Id; e.State = "FIN_SESION"; e.Time = tEnd;
					Events.Add(e);
				}
				live.Clear(); touched.Clear();
			}
		}

		/// <summary>Zonas vivas (ACTIVA o TOCADA) para dibujar; el segundo valor dice si está TOCADA.</summary>
		public IEnumerable<KeyValuePair<ImbZone, bool>> Live()
		{
			for (int i = 0; i < live.Count; i++) yield return new KeyValuePair<ImbZone, bool>(live[i], touched[i]);
		}
	}

	/// <summary>Conduce un flujo continuo de ticks (varias fechas, sin separar de antemano) con las ventanas de cada fecha
	/// operativa: noche [NightStart, Open), RTH [Open, End). Crea un motor por fecha y lo cierra a la hora de cierre.</summary>
	public sealed class ImbSessionDriver
	{
		public sealed class Window { public string Date; public long NightStart, Open, End; }

		readonly ImbConfig cfg;
		readonly List<Window> windows;
		int wi;
		ImbEngine eng;
		bool opened;
		readonly List<long> nightTimes = new List<long>();
		long firstData = long.MinValue;
		public readonly List<ImbEngine> Finished = new List<ImbEngine>();
		public readonly List<double> MaxNightGap = new List<double>();

		public ImbSessionDriver(ImbConfig c, List<Window> w) { cfg = c; windows = w; }

		/// <summary>Motor de la fecha en curso (null antes de la primera noche); solo lectura, para dibujar.</summary>
		public ImbEngine Current { get { return eng; } }
		public string CurrentDate { get { return wi < windows.Count ? windows[wi].Date : null; } }
		/// <summary>Ventanas: quien conduce puede agregar fechas al final mientras llegan ticks (tiempo real).</summary>
		public List<Window> Windows { get { return windows; } }

		void Advance(long t)
		{
			while (wi < windows.Count && t >= windows[wi].End)
			{
				Window w = windows[wi];
				if (eng == null) eng = new ImbEngine(cfg, w.Date);
				if (!opened) OpenNow(w);
				eng.Finish(w.End, true);
				Finished.Add(eng);
				eng = null; opened = false; nightTimes.Clear();
				wi++;
			}
		}

		void OpenNow(Window w)
		{
			double g;
			bool missing = ImbRules.MissingByGaps(nightTimes, w.NightStart, w.Open, out g);
			if (firstData > w.NightStart) missing = true;               // 36b §1.2: el primer dato cargado es posterior a las 08:30
			MaxNightGap.Add(g);
			eng.Open(w.Open, missing);
			opened = true;
		}

		public void OnTick(long t, long p, long v, long b, long a)
		{
			if (firstData == long.MinValue) firstData = t;
			Advance(t);
			if (wi >= windows.Count) return;
			Window w = windows[wi];
			if (t < w.NightStart) return;
			if (eng == null) eng = new ImbEngine(cfg, w.Date);
			if (t < w.Open) { nightTimes.Add(t); eng.Night(t, p, v, b, a); return; }
			if (!opened) OpenNow(w);
			eng.Tick(t, p, v, b, a);
		}

		public void Flush()
		{
			Advance(long.MaxValue);
		}
	}

	/// <summary>
	/// Calendario de sesiones del indicador. Estaba en MNQImbalance.cs; pasó al núcleo para probarlo fuera de NinjaTrader
	/// (revisión del código, 42 §3, M8). Ventana de una fecha operativa d: noche [08:30, 09:30) ET y RTH [09:30, 16:00) ET, en la hora
	/// de NinjaTrader. Fecha operativa de un tick: la de Nueva York, más un día desde las 18:00 ET (la regla de SessionClock en
	/// MnqAmtCore.cs y de amt_levels.py). Solo se agrega la ventana de la fecha de un tick que llega antes de su cierre: un feriado
	/// sin ticks no crea una sesión vacía.
	/// ContractFrom: con la fusión de contratos de NinjaTrader ("Merge back adjusted"), las fechas anteriores al rollover del contrato
	/// del gráfico traen ticks de OTRO contrato, con precios ajustados. Esos ticks no se procesan y se cuentan en BeforeContract.
	/// </summary>
	public sealed class ImbCalendar
	{
		static readonly TimeSpan EthStart = new TimeSpan(18, 0, 0);
		readonly TimeZoneInfo ny, nt;
		long cacheFrom = long.MaxValue, cacheTo = long.MinValue;
		DateTime cacheDate;
		public DateTime ContractFrom = DateTime.MinValue;   // primera fecha operativa admitida
		public long BeforeContract;                         // ticks descartados por ser de una fecha anterior al contrato

		public ImbCalendar(TimeZoneInfo newYork, TimeZoneInfo ntZone)
		{
			if (newYork == null) throw new ArgumentNullException("newYork");
			if (ntZone == null) throw new ArgumentNullException("ntZone");
			ny = newYork;
			nt = ntZone;
		}

		/// <summary>Hora local de una zona a UTC, como TimeConv.ToUtc de MnqAmtCore.cs (una hora inexistente por el cambio de horario va con el desfase base).</summary>
		public static DateTime ToUtc(DateTime local, TimeZoneInfo tz)
		{
			DateTime u = DateTime.SpecifyKind(local, DateTimeKind.Unspecified);
			if (tz.IsInvalidTime(u)) return DateTime.SpecifyKind(u - tz.BaseUtcOffset, DateTimeKind.Utc);
			return TimeZoneInfo.ConvertTimeToUtc(u, tz);
		}

		public long NtOfNy(DateTime nyLocal)
		{
			return TimeZoneInfo.ConvertTimeFromUtc(ToUtc(nyLocal, ny), nt).Ticks;
		}

		public DateTime TradeDateOf(long ntTicks)
		{
			if (ntTicks >= cacheFrom && ntTicks < cacheTo) return cacheDate;
			DateTime l = TimeZoneInfo.ConvertTimeFromUtc(ToUtc(new DateTime(ntTicks), nt), ny);
			DateTime td = l.TimeOfDay >= EthStart ? l.Date.AddDays(1) : l.Date;
			cacheFrom = NtOfNy(td.AddDays(-1).Add(EthStart));     // la fecha operativa td va de las 18:00 ET del día anterior
			cacheTo = NtOfNy(td.Add(EthStart));                    // a las 18:00 ET de td
			cacheDate = td;
			return td;
		}

		public static string Key(DateTime d) { return d.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture); }

		public ImbSessionDriver.Window WindowOf(DateTime d)
		{
			ImbSessionDriver.Window w = new ImbSessionDriver.Window();
			w.Date = Key(d);
			w.NightStart = NtOfNy(d.Date.AddHours(8).AddMinutes(30));
			w.Open = NtOfNy(d.Date.AddHours(9).AddMinutes(30));
			w.End = NtOfNy(d.Date.AddHours(16));
			return w;
		}

		/// <summary>
		/// Se llama con cada tick, antes de pasarlo al conductor: agrega, si hace falta, la ventana de su fecha operativa.
		/// false = el tick es de una fecha anterior a ContractFrom y no se procesa.
		/// </summary>
		public bool Admit(List<ImbSessionDriver.Window> ws, long t)
		{
			if (ws.Count > 0 && t < ws[ws.Count - 1].End) return true;
			DateTime td = TradeDateOf(t);
			if (td < ContractFrom.Date) { BeforeContract++; return false; }
			if (ws.Count > 0 && string.CompareOrdinal(ws[ws.Count - 1].Date, Key(td)) >= 0) return true;
			if (td.DayOfWeek == DayOfWeek.Saturday || td.DayOfWeek == DayOfWeek.Sunday) return true;
			ImbSessionDriver.Window w = WindowOf(td);
			if (t < w.End) ws.Add(w);
			return true;
		}
	}

	/// <summary>
	/// Cursor del registro en vivo: qué zonas y eventos del conductor ya se escribieron. Recorre primero los motores que pasaron a
	/// Finished desde la última confirmación, para no perder el cierre de las 16:00 (la última vela, los VENCIDA del cierre y los
	/// FIN_SESION), y después el motor en curso. Pending no avanza el cursor: se avanza con Commit, y solo si la escritura salió
	/// bien. Invariante, probada fuera de NinjaTrader: lo que había al fijar la base, más todo lo confirmado después, es todo, sin
	/// repetidos.
	/// </summary>
	public sealed class ImbLogCursor
	{
		public sealed class Mark { internal ImbEngine Eng; internal int Zones, Events, Finished; }
		Mark cur;

		public bool HasBase { get { return cur != null; } }

		static Mark Snap(ImbSessionDriver d)
		{
			Mark m = new Mark();
			m.Finished = d.Finished.Count;
			m.Eng = d.Current;
			if (m.Eng != null) { m.Zones = m.Eng.Zones.Count; m.Events = m.Eng.Events.Count; }
			return m;
		}

		/// <summary>Fija la base: lo que ya existe se da por registrado (lo escribe el archivo del histórico).</summary>
		public void Baseline(ImbSessionDriver d) { cur = Snap(d); }

		/// <summary>Agrega a las listas lo nuevo desde la última confirmación, sin confirmarlo. Devuelve la marca para Commit.</summary>
		public Mark Pending(ImbSessionDriver d, List<ImbZone> zones, List<ImbEvent> events)
		{
			if (cur == null) throw new InvalidOperationException("cursor sin base");
			for (int i = cur.Finished; i < d.Finished.Count; i++) Take(d.Finished[i], zones, events);
			if (d.Current != null) Take(d.Current, zones, events);
			return Snap(d);
		}

		void Take(ImbEngine e, List<ImbZone> zones, List<ImbEvent> events)
		{
			bool same = ReferenceEquals(e, cur.Eng);
			for (int i = same ? cur.Zones : 0; i < e.Zones.Count; i++) zones.Add(e.Zones[i]);
			for (int i = same ? cur.Events : 0; i < e.Events.Count; i++) events.Add(e.Events[i]);
		}

		public void Commit(Mark m) { cur = m; }
	}

	/// <summary>
	/// Guarda de contrato por vencimiento, no por nombre: en NinjaTrader 8.1.9.1 Instrument.FullName es "MNQ DEC26" (el formato
	/// "MNQ 12-26" es el de las carpetas de db\tick), y el continuo es "MNQ". Los vencimientos 2026-09 y 2026-12 están reservados
	/// para la investigación y nunca se calculan, aunque figuren en la lista. El continuo tampoco.
	/// </summary>
	public static class ImbContract
	{
		static readonly string[] Months = { "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC" };

		public static bool IsReserved(int year, int month) { return year == 2026 && (month == 9 || month == 12); }

		/// <summary>"MNQ MAR27", "MNQ 03-27", "MAR27" o "03-27" -> año y mes. false si no se entiende.</summary>
		public static bool Parse(string s, out int year, out int month)
		{
			year = 0;
			month = 0;
			if (s == null) return false;
			string x = s.Trim().ToUpperInvariant();
			if (x.StartsWith("MNQ", StringComparison.Ordinal)) x = x.Substring(3).Trim();
			if (x.Length != 5) return false;
			int yy, mm;
			if (!int.TryParse(x.Substring(3), NumberStyles.None, CultureInfo.InvariantCulture, out yy)) return false;
			if (char.IsLetter(x[0]))
			{
				mm = Array.IndexOf(Months, x.Substring(0, 3)) + 1;
				if (mm < 1) return false;
			}
			else
			{
				if (x[2] != '-' || !int.TryParse(x.Substring(0, 2), NumberStyles.None, CultureInfo.InvariantCulture, out mm) || mm < 1 || mm > 12) return false;
			}
			year = 2000 + yy;
			month = mm;
			return true;
		}

		/// <summary>null = se puede calcular; si no, el motivo que se muestra.</summary>
		public static string Check(string master, string fullName, int expYear, int expMonth, string allowed)
		{
			string ms = (master ?? "").Trim();
			if (ms != "MNQ") return "solo MNQ: sin cálculo";
			string f = (fullName ?? "").Trim();
			if (f.Length == 0 || f.Contains("##") || f == ms) return "contrato continuo: sin cálculo";
			if (IsReserved(expYear, expMonth)) return "contrato reservado para la investigación: sin cálculo";
			foreach (string a in (allowed ?? "").Split(new[] { ',', ';' }, StringSplitOptions.RemoveEmptyEntries))
			{
				int y, m;
				if (Parse(a, out y, out m) && !IsReserved(y, m) && y == expYear && m == expMonth) return null;
			}
			return "contrato fuera de la lista permitida: sin cálculo";
		}
	}

	/// <summary>
	/// Candado de un solo escritor (el mismo esquema que BigLogLock de BigTradesCore.cs): un archivo abierto en exclusiva mientras
	/// la instancia vive, que se borra solo al soltarlo. Sirve entre instancias, entre ensamblados recompilados y entre procesos.
	/// </summary>
	public sealed class ImbFileLock : IDisposable
	{
		FileStream stream;

		public bool Held { get { return stream != null; } }

		/// <summary>true si ya lo tenía o lo consiguió ahora; false si lo tiene otro.</summary>
		public bool TryAcquire(string path)
		{
			if (stream != null) return true;
			try
			{
				stream = new FileStream(path, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None, 1, FileOptions.DeleteOnClose);
				return true;
			}
			catch (IOException) { }
			catch (UnauthorizedAccessException) { }
			return false;
		}

		public void Dispose()
		{
			FileStream s = stream;
			stream = null;
			if (s == null) return;
			try { s.Dispose(); }
			catch (Exception) { }
		}
	}

	/// <summary>
	/// Captura binaria de los ticks que el indicador procesó desde la transición al tiempo real (39 §11: con ella se decide si una
	/// diferencia entre el vivo y la recarga es atribuible a los insumos). Archivo: "IMBT" y la versión (int32 = 1); después,
	/// registros de 25 bytes: hora (int64, unidades de 100 ns de NinjaTrader), precio, contratos, bid y ask (int32; precios en
	/// ticks; bid sin dato = int.MaxValue, ask sin dato = int.MinValue) y fuente (byte: 1 = tiempo real, 2 = transición).
	/// Little-endian. Solo se agrega al final. Cada registro se escribe en una sola llamada de 25 bytes, así que el búfer nunca
	/// lo corta; si un archivo quedó con un registro a medias (caída de NinjaTrader), al reabrirlo se recorta al último registro
	/// entero (Truncated = bytes quitados) antes de seguir agregando. Un archivo con otro encabezado no se toca.
	/// </summary>
	public sealed class ImbTickCapture : IDisposable
	{
		public const int Magic = 0x54424D49;     // "IMBT"
		public const int Version = 1;
		public const int RecordSize = 25;
		public const int HeaderSize = 8;
		FileStream fs;
		readonly byte[] rec = new byte[RecordSize];
		public string FilePath;
		public long Written;
		public long Truncated;
		public string Error;

		public bool IsOpen { get { return fs != null; } }

		public bool Open(string path)
		{
			Dispose();
			Error = null;
			Truncated = 0;
			try
			{
				fs = new FileStream(path, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.Read, 1 << 16);
				long len = fs.Length;
				if (len >= HeaderSize)
				{
					byte[] h = new byte[HeaderSize];
					fs.Position = 0;
					int got = 0;
					while (got < HeaderSize) { int k = fs.Read(h, got, HeaderSize - got); if (k <= 0) break; got += k; }
					if (got < HeaderSize || BitConverter.ToInt32(h, 0) != Magic || BitConverter.ToInt32(h, 4) != Version)
						throw new InvalidDataException("el archivo de captura existe con otro formato: no se toca");
					long whole = HeaderSize + (len - HeaderSize) / RecordSize * RecordSize;
					if (whole != len) { Truncated = len - whole; fs.SetLength(whole); }
				}
				else
				{
					fs.SetLength(0);
					byte[] h = new byte[HeaderSize];
					Array.Copy(BitConverter.GetBytes(Magic), 0, h, 0, 4);
					Array.Copy(BitConverter.GetBytes(Version), 0, h, 4, 4);
					fs.Write(h, 0, HeaderSize);
				}
				fs.Seek(0, SeekOrigin.End);
				FilePath = path;
				return true;
			}
			catch (Exception ex)
			{
				Error = ex.Message;
				Dispose();
				return false;
			}
		}

		static int Clamp(long x) { return x > int.MaxValue ? int.MaxValue : (x < int.MinValue ? int.MinValue : (int)x); }

		static void Put(byte[] buf, int at, long x, int n)
		{
			for (int i = 0; i < n; i++) { buf[at + i] = (byte)(x & 0xFF); x >>= 8; }
		}

		public void Add(long t, long p, long v, long b, long a, byte src)
		{
			if (fs == null) return;
			Put(rec, 0, t, 8);
			Put(rec, 8, Clamp(p), 4);
			Put(rec, 12, Clamp(v), 4);
			Put(rec, 16, Clamp(b), 4);
			Put(rec, 20, Clamp(a), 4);
			rec[24] = src;
			fs.Write(rec, 0, RecordSize);
			Written++;
		}

		public void Flush() { if (fs != null) fs.Flush(); }

		public void Dispose()
		{
			FileStream f = fs;
			fs = null;
			try { if (f != null) f.Dispose(); }
			catch (Exception) { }
		}
	}
}
