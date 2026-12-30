// MNQ AMT / FootprintView - presentación de la huella («vista de lectura»), núcleo puro sin dependencias de NinjaTrader.
// Usa FootRows de FootprintCore.cs tal como las entrega la regla FP-v0.1: NO cambia la clasificación de operaciones, el delta,
// los niveles, la agrupación, la regla de ceros, el POC, las zonas ni los registros. Solo decide CÓMO se dibuja lo que ya está
// calculado. Se compila dentro de NinjaTrader.Custom.dll junto con MNQFootprint.cs y también en FootprintViewCheck.cs, que lo
// prueba fuera de NinjaTrader.
// No contiene lógica de órdenes. Las marcas son una ayuda visual: no son señales.
//
// LECT-v0.1 (solo presentación):
//   Diagonal con dos trazos. La regla FP-v0.1 marca una fila con la razón base (propiedad «Desequilibrio: razón») y el mínimo de
//   contratos: compra = Ask de la fila contra Bid de la fila de abajo; venta = Bid de la fila contra Ask de la fila de arriba.
//   Con el modo doble activo, cada marca de la regla base se dibuja con trazo CONTINUO si además alcanza el segundo umbral
//   (propio >= segundo umbral x contraparte, con los volúmenes exactos) y PUNTEADO si no. El conjunto de marcas es exactamente
//   el de la razón base; el de trazo continuo es exactamente el que daría la misma regla con el segundo umbral.
//   Sin modo doble, todas las marcas van con trazo continuo (el umbral es uno solo). Con razón base 0 no hay bordes.
//   El modo doble solo se activa si el segundo umbral es mayor que la razón base; si no, se dibuja la base sola y se avisa.
//   Aviso «Revisar volumen»: en una vela cerrada, si la suma de la huella (Bid + Ask + sin lado) y el volumen de la vela de la
//   gráfica están los dos disponibles y difieren, se muestran los dos valores. No se reemplaza ninguno ni se recalcula el delta.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace MnqAmt.Footprint
{
	/// <summary>Cómo se dibuja la marca de un lado de una fila.</summary>
	public enum FootMark { Ninguna = 0, Punteada = 1, Continua = 2 }

	/// <summary>Umbrales activos de la diagonal en la vista de lectura.</summary>
	public sealed class FootViewRule
	{
		public const string ViewVersion = "LECT-v0.1";

		public double BaseRatio;          // razón de la regla FP-v0.1 (la propiedad de siempre)
		public double HighRatio;          // segundo umbral: solo cambia el trazo
		public long MinVolume;
		public bool DualRequested;
		public bool Enabled;              // hay bordes (razón base mayor que 0)
		public bool Dual;                 // se dibujan dos trazos
		public string Problem;            // por qué no se activó el modo doble pedido; null si no hay nada que avisar

		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");

		public static string RatioText(double ratio)
		{
			return ratio.ToString("0.##", Ar) + "×";
		}

		private static bool Finite(double v)
		{
			return !double.IsNaN(v) && !double.IsInfinity(v);
		}

		/// <summary>
		/// baseRatio y minVolume son los de la regla (no se ajustan ni se ignoran). El modo doble se activa solo si se pidió, hay
		/// razón base y el segundo umbral es mayor que ella.
		/// </summary>
		public static FootViewRule Resolve(double baseRatio, long minVolume, bool dualRequested, double highRatio)
		{
			var r = new FootViewRule { BaseRatio = baseRatio, HighRatio = highRatio, MinVolume = minVolume, DualRequested = dualRequested };
			r.Enabled = Finite(baseRatio) && baseRatio > 0;
			if (!r.Enabled)
			{
				if (dualRequested) r.Problem = "dos umbrales pedidos, pero la razón base es 0: no se marca ninguna diagonal";
				return r;
			}
			if (!dualRequested)
				return r;
			if (Finite(highRatio) && highRatio > baseRatio)
				r.Dual = true;
			else
				r.Problem = "dos umbrales pedidos, pero el segundo (" + (Finite(highRatio) ? RatioText(highRatio) : "sin valor") + ") no es mayor que la razón base (" + RatioText(baseRatio)
					+ "): se dibuja solo la base";
			return r;
		}

		/// <summary>Los umbrales activos, en una línea.</summary>
		public string Legend()
		{
			if (!Enabled)
				return "diagonal apagada (razón 0)" + (Problem != null ? " · " + Problem : "");
			string min = "mín. " + MinVolume.ToString("#,##0", Ar);
			if (Dual)
				return "diagonal: punteado " + RatioText(BaseRatio) + " a <" + RatioText(HighRatio) + ", continuo ≥" + RatioText(HighRatio) + ", " + min;
			return "diagonal: continuo ≥" + RatioText(BaseRatio) + ", " + min + (Problem != null ? " · " + Problem : "");
		}
	}

	/// <summary>Los dos números que compara la diagonal de un lado de una fila.</summary>
	public struct FootDiagonal
	{
		public bool HasNeighbor;          // existe la fila vecina (abajo para compra, arriba para venta)
		public long Own, Other;           // propio y contraparte, volúmenes exactos
		public long OtherLowTicks;        // precio más bajo (en ticks) de la fila vecina
		public FootMark Mark;
	}

	public static class FootView
	{
		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");
		private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
		private static readonly string[] Small = new string[10000];

		/// <summary>Texto de un número de celda, sin separadores. Los menores que 10.000 se arman una sola vez.</summary>
		public static string Num(long v)
		{
			if (v < 0 || v >= Small.Length)
				return v.ToString(Inv);
			string s = Small[v];
			if (s == null)
				Small[v] = s = v.ToString(Inv);
			return s;
		}

		public static int Digits(long v)
		{
			if (v < 0) v = -v;
			int n = 1;
			while (v >= 10) { v /= 10; n++; }
			return n;
		}

		/// <summary>
		/// Marca compradora de la fila k. Parte de la marca de la regla base (r.AskImbalance, calculada por FootprintCore con la
		/// razón base y el mínimo): si no está, no hay marca. El trazo sale de los volúmenes exactos contra el segundo umbral.
		/// </summary>
		public static FootMark BuyMark(FootRows r, int k, FootViewRule rule)
		{
			if (rule == null || !rule.Enabled || r == null || k < 1 || k >= r.Count || !r.AskImbalance[k])
				return FootMark.Ninguna;
			if (!rule.Dual)
				return FootMark.Continua;
			return r.Ask[k] >= rule.HighRatio * r.Bid[k - 1] ? FootMark.Continua : FootMark.Punteada;
		}

		/// <summary>Marca vendedora de la fila k: Bid de la fila contra Ask de la fila de arriba.</summary>
		public static FootMark SellMark(FootRows r, int k, FootViewRule rule)
		{
			if (rule == null || !rule.Enabled || r == null || k < 0 || k >= r.Count - 1 || !r.BidImbalance[k])
				return FootMark.Ninguna;
			if (!rule.Dual)
				return FootMark.Continua;
			return r.Bid[k] >= rule.HighRatio * r.Ask[k + 1] ? FootMark.Continua : FootMark.Punteada;
		}

		public static FootDiagonal Buy(FootRows r, int k, FootViewRule rule)
		{
			var d = new FootDiagonal { Own = r.Ask[k], HasNeighbor = k > 0, Mark = BuyMark(r, k, rule) };
			if (d.HasNeighbor) { d.Other = r.Bid[k - 1]; d.OtherLowTicks = r.LowTicksOf(k - 1); }
			return d;
		}

		public static FootDiagonal Sell(FootRows r, int k, FootViewRule rule)
		{
			var d = new FootDiagonal { Own = r.Bid[k], HasNeighbor = k < r.Count - 1, Mark = SellMark(r, k, rule) };
			if (d.HasNeighbor) { d.Other = r.Ask[k + 1]; d.OtherLowTicks = r.LowTicksOf(k + 1); }
			return d;
		}

		/// <summary>
		/// Escalón de intensidad del fondo de una fila: el mismo cálculo que usa MNQFootprint desde la 0.1 (delta de la fila contra el
		/// mayor delta absoluto de la vela). −1 = sin delta (fondo neutro). No depende de la razón ni del umbral.
		/// </summary>
		public static int ShadeLevel(long delta, long maxAbsDelta, int levels)
		{
			if (delta == 0 || maxAbsDelta <= 0 || levels < 2)
				return -1;
			return (int)Math.Round((double)Math.Abs(delta) / maxAbsDelta * (levels - 1));
		}

		/// <summary>
		/// Razón para mostrar, con dos decimales. Se redondea para leer, pero nunca hasta cruzar un umbral activo que los volúmenes
		/// exactos no alcanzan: 1.199 contra 300 se muestra 3,99× y no 4,00×.
		/// </summary>
		public static string RatioText(long own, long other, FootViewRule rule)
		{
			if (other <= 0)
				return "frente a cero";
			long c = (own * 200 + other) / (other * 2);                 // centésimas, redondeo al más cercano
			if (rule != null && rule.Enabled)
			{
				c = Below(c, own, other, rule.BaseRatio);
				if (rule.Dual) c = Below(c, own, other, rule.HighRatio);
			}
			return (c / 100).ToString(Inv) + "," + (c % 100).ToString("00", Inv) + "×";
		}

		private static long Below(long c, long own, long other, double threshold)
		{
			if (own >= threshold * other)
				return c;
			long limit = (long)Math.Ceiling(threshold * 100) - 1;       // el mayor valor con dos decimales que queda por debajo del umbral
			return c > limit ? limit : c;
		}

		public static string Price(long ticks, double tickSize)
		{
			return (ticks * tickSize).ToString("#,##0.00", Ar);
		}

		/// <summary>Base y rango de una fila: del precio más bajo al más alto que cubre.</summary>
		public static string RowRange(FootRows r, int k, double tickSize)
		{
			long low = r.LowTicksOf(k);
			return r.RowTicks <= 1 ? Price(low, tickSize) : Price(low, tickSize) + "–" + Price(low + r.RowTicks - 1, tickSize);
		}

		/// <summary>Agrupación efectiva: cuántos ticks por fila y si es fija o la eligió el zoom.</summary>
		public static string GroupText(int rowTicks, bool automatic, double tickSize)
		{
			string n = rowTicks == 1 ? "filas de 1 tick" : "filas de " + rowTicks.ToString(Inv) + " ticks";
			return n + (automatic ? " (automáticas: cambian con el zoom)" : " (fijas)");
		}

		private static string Signed(long v)
		{
			return (v > 0 ? "+" : v < 0 ? "−" : "") + Math.Abs(v).ToString("#,##0", Ar);
		}

		private static string Side(string name, string own, string other, string where, FootDiagonal d, FootViewRule rule)
		{
			var sb = new StringBuilder(name);
			sb.Append(": ");
			if (!d.HasNeighbor)
				return sb.Append("sin fila ").Append(where).Append(": no se compara").ToString();
			sb.Append(own).Append(' ').Append(d.Own.ToString(Inv)).Append(" contra ").Append(other).Append(' ').Append(d.Other.ToString(Inv)).Append(" de la fila ").Append(where)
				.Append(" = ").Append(RatioText(d.Own, d.Other, rule)).Append(" · ");
			if (rule == null || !rule.Enabled)
				return sb.Append("diagonal apagada").ToString();
			if (d.Mark == FootMark.Ninguna)
				return sb.Append(d.Own < rule.MinVolume ? "sin marca (menos de " + rule.MinVolume.ToString(Inv) + " contratos)" : "sin marca (menos de " + FootViewRule.RatioText(rule.BaseRatio) + ")").ToString();
			if (!rule.Dual)
				return sb.Append("marca, trazo continuo (").Append(FootViewRule.RatioText(rule.BaseRatio)).Append(" o más)").ToString();
			return sb.Append(d.Mark == FootMark.Continua
				? "marca, trazo continuo (" + FootViewRule.RatioText(rule.HighRatio) + " o más)"
				: "marca, trazo punteado (" + FootViewRule.RatioText(rule.BaseRatio) + " a menos de " + FootViewRule.RatioText(rule.HighRatio) + ")").ToString();
		}

		/// <summary>
		/// Lo que se muestra de una fila bajo el cursor: base y rango, agrupación efectiva, Bid, Ask y delta, la cuenta de cada
		/// diagonal y, si corresponde, que es el POC de fila de la vela (que no es el POC de sesión de MNQMapa).
		/// </summary>
		public static string Describe(FootRows r, int k, FootViewRule rule, double tickSize, bool automaticRows)
		{
			var sb = new StringBuilder();
			sb.Append("Fila ").Append(RowRange(r, k, tickSize)).Append(" · ").Append(GroupText(r.RowTicks, automaticRows, tickSize));
			sb.Append(Environment.NewLine).Append("Bid ").Append(r.Bid[k].ToString("#,##0", Ar)).Append(" · Ask ").Append(r.Ask[k].ToString("#,##0", Ar)).Append(" · Δ fila ").Append(Signed(r.Delta(k)));
			if (r.Neutral[k] > 0)
				sb.Append(" · sin lado ").Append(r.Neutral[k].ToString("#,##0", Ar));
			sb.Append(Environment.NewLine).Append(Side("Compra", "Ask", "Bid", "de abajo", Buy(r, k, rule), rule));
			sb.Append(Environment.NewLine).Append(Side("Venta", "Bid", "Ask", "de arriba", Sell(r, k, rule), rule));
			if (k == r.PocRow && r.MaxTotal > 0)
				sb.Append(Environment.NewLine).Append("POC de fila de esta vela (la fila con más volumen). No es el POC de sesión de MNQMapa.");
			return sb.ToString();
		}

		/// <summary>La línea fija de la vista: qué muestra cada celda, la agrupación efectiva y los umbrales activos.</summary>
		public static string Legend(FootViewRule rule, int rowTicks, bool automaticRows, double tickSize)
		{
			return "Bid | Ask · " + GroupText(rowTicks, automaticRows, tickSize) + " · " + rule.Legend() + " · recuadro: POC de fila de la vela";
		}
	}

	/// <summary>Medidas del texto tomadas con el motor de dibujo real (DirectWrite), en las unidades del destino de render.</summary>
	public struct FootTextMetrics
	{
		public float CellDigit;           // avance del dígito más ancho con la letra de las celdas
		public float LabelBid, LabelAsk;  // ancho de los rótulos BID y ASK con esa letra
		public float TotalDigit, TotalSeparator, SigmaPrefix, DeltaPrefix, DeltaSign;   // con la letra de Σ y Δ
		public float VolumePrefix;        // ancho de «vela » (la línea del aviso de volumen), con esa misma letra
		public float LineHeight;          // alto de una línea de Σ / Δ
	}

	/// <summary>Qué entra y qué no en el ancho y el alto disponibles. Nunca se recorta un valor: o entra entero o no se dibuja.</summary>
	public sealed class FootPlan
	{
		public bool Numbers;              // entran Bid y Ask en las celdas
		public bool Labels;               // entran los rótulos BID y ASK
		public bool Totals;               // entran Σ y Δ en su franja
		public float Half;                // ancho de cada mitad de la celda (el divisor ocupa 1 px entre las dos)
		public float NeededCell;          // ancho de celda que haría falta para los números
		public float NeededSlot;          // distancia entre velas que haría falta para Σ y Δ
		public float StripHeight;         // alto de la franja reservada para Σ, Δ y el aviso de volumen (0 si no se dibuja)
		public readonly List<string> Notes = new List<string>();
	}

	public static class FootLayout
	{
		public const float Border = 3f;   // marca de la diagonal, en el borde exterior de cada mitad
		public const float Gap = 4f;      // del número al divisor
		public const float Pad = 1f;      // del número al borde
		public const float Divider = 1f;
		public const float StripPad = 4f;

		private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

		public static float HalfNeeded(int digits, float digitWidth)
		{
			return Border + Pad + digits * digitWidth + Gap;
		}

		/// <summary>Ancho de «Σ 14.457» o «Δ −1.425» con las medidas reales: prefijo, signo, dígitos y separadores de miles.</summary>
		public static float TotalWidth(long value, bool signed, FootTextMetrics m)
		{
			int n = FootView.Digits(value);
			return (signed ? m.DeltaPrefix + (value != 0 ? m.DeltaSign : 0f) : m.SigmaPrefix) + n * m.TotalDigit + ((n - 1) / 3) * m.TotalSeparator;
		}

		/// <summary>Ancho de «vela 14.650» (la línea del aviso de volumen).</summary>
		public static float VolumeLineWidth(long barVolume, FootTextMetrics m)
		{
			int n = FootView.Digits(barVolume);
			return m.VolumePrefix + n * m.TotalDigit + ((n - 1) / 3) * m.TotalSeparator;
		}

		/// <summary>
		/// cellWidth = ancho útil de la celda; slotWidth = distancia entre una vela y la siguiente; rowHeight = alto de una fila;
		/// fontPx = tamaño de la letra de las celdas. maxBidDigits / maxAskDigits = cifras del mayor Bid y del mayor Ask a la vista.
		/// maxTotal / maxAbsDelta = el mayor Σ y el mayor |Δ| a la vista. volumeLine = se reserva una tercera línea para el aviso de
		/// volumen (maxBarVolume = el mayor volumen de vela a la vista).
		/// Prioridad con poco ancho: primero Σ y Δ (franja propia, usa la distancia entre velas), después los números.
		/// </summary>
		public static FootPlan Plan(float cellWidth, float slotWidth, float rowHeight, float fontPx, int maxBidDigits, int maxAskDigits, long maxTotal, long maxAbsDelta,
			bool showTotals, bool volumeLine, long maxBarVolume, FootTextMetrics m)
		{
			var p = new FootPlan();
			p.Half = (float)Math.Floor((cellWidth - Divider) / 2f);
			float needHalf = HalfNeeded(Math.Max(maxBidDigits, maxAskDigits), m.CellDigit);
			p.NeededCell = 2f * needHalf + Divider;
			bool wide = p.Half >= needHalf, tall = rowHeight >= fontPx + 1f;
			p.Numbers = wide && tall;
			p.Labels = p.Numbers && p.Half >= Math.Max(m.LabelBid, m.LabelAsk) + Gap + Pad;
			float totalsWidth = Math.Max(TotalWidth(maxTotal, false, m), TotalWidth(maxAbsDelta, true, m));
			if (volumeLine)
				totalsWidth = Math.Max(totalsWidth, VolumeLineWidth(Math.Max(0, maxBarVolume), m));
			p.NeededSlot = totalsWidth + StripPad;
			p.Totals = showTotals && slotWidth >= p.NeededSlot;
			p.StripHeight = p.Totals ? (volumeLine ? 3 : 2) * m.LineHeight + StripPad : 0f;
			if (!wide)
				p.Notes.Add("falta ancho para los números: la celda mide " + Math.Max(0f, cellWidth).ToString("0", Inv) + " px y hacen falta " + Math.Ceiling(p.NeededCell).ToString("0", Inv)
					+ (showTotals && p.Totals ? " (Σ y Δ se siguen mostrando)" : ""));
			else if (!tall)
				p.Notes.Add("falta alto para los números: la fila mide " + rowHeight.ToString("0.#", Inv) + " px y hacen falta " + (fontPx + 1f).ToString("0.#", Inv)
					+ (showTotals && p.Totals ? " (Σ y Δ se siguen mostrando)" : ""));
			if (showTotals && !p.Totals)
				p.Notes.Add("falta ancho para Σ y Δ: hay " + Math.Max(0f, slotWidth).ToString("0", Inv) + " px entre velas y hacen falta " + Math.Ceiling(p.NeededSlot).ToString("0", Inv));
			return p;
		}
	}

	public enum FootVolumeState { Diferida = 0, Coincide = 1, Revisar = 2 }

	/// <summary>
	/// Aviso de integridad del volumen. Compara dos números que ya existen (la suma de la huella y el volumen de la vela de la
	/// gráfica): no procesa ticks, no escribe nada y no cambia ninguna cifra.
	/// </summary>
	public static class FootVolumeCheck
	{
		public const string Label = "Revisar volumen";
		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");
		private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

		/// <summary>
		/// barClosed: la vela ya cerró (hay una posterior). synchronized: la huella y la vela son del mismo instrumento y de la misma
		/// hora de cierre. footTotal / barVolume: negativos si no se conocen. Con cualquier dato faltante la comparación se difiere.
		/// La fuente de los eventos (histórico o vivo) no participa: el paso de uno a otro, solo, nunca es un error.
		/// </summary>
		public static FootVolumeState Evaluate(bool barClosed, bool synchronized, long footTotal, long barVolume)
		{
			if (!barClosed || !synchronized || footTotal < 0 || barVolume < 0)
				return FootVolumeState.Diferida;
			return footTotal == barVolume ? FootVolumeState.Coincide : FootVolumeState.Revisar;
		}

		/// <summary>«Revisar volumen · 24/12 11:32 · huella 14.457 · vela 14.650». others = otras velas a la vista con diferencia.</summary>
		public static string Notice(DateTime closeNt, long footTotal, long barVolume, int others)
		{
			return Label + " · " + closeNt.ToString("dd/MM HH:mm", Inv) + " · huella " + footTotal.ToString("#,##0", Ar) + " · vela " + barVolume.ToString("#,##0", Ar)
				+ (others > 0 ? " (y " + others.ToString(Inv) + " más a la vista)" : "");
		}

		/// <summary>Tercera línea debajo de Σ y Δ de la vela con diferencia: el otro valor, entero.</summary>
		public static string BarLine(long barVolume)
		{
			return "vela " + barVolume.ToString("#,##0", Ar);
		}
	}
}
