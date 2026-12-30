// AtmLucid - genera y revisa plantillas ATM de NinjaTrader 8 para MNQ con las reglas de Lucid (src/LucidCore.cs).
// Escribe y RELEE los tramos (Brackets) con las clases y el XmlSerializer de NinjaTrader.Core.dll, así el formato es el de NinjaTrader.
// No se conecta a nada y no toca órdenes ni cuentas: solo lee/escribe archivos XML de plantillas.
//
// Uso:
//   AtmLucid.exe --ntbin <dir> --dir <carpeta templates\AtmStrategy> --base <tools\atm_base.xml>
//                --juego "prefijo;plan;riesgo;objetivo;contratos;dll" [--juego ...]
//                [--escribir] [--respaldo <dir>] [--report <txt>] [--mover 0.5] [--colchon 1] [--frecuencia 4] [--consistencia 40] [--margen 20]
//                [--sin-trailing]
//   Ejemplo: --juego "Only50K;eval;250;350;2,5,10;1200" --juego "Only25K;eval25;125;175;1,2,5;600"
//   plan: eval | fondeada (50K) | eval25 | fondeada25 (25K). Prefijos permitidos: los de OwnedPrefixes (solo se escriben esos).
//   --sin-trailing (pedido del usuario del 21/12: «el trailing tiene que estar cuando el bot está activo»; las plantillas son las de
//   la operación MANUAL, el bot no las usa): stop y objetivo fijos, sin Auto trail ni breakeven, con el mismo formato que NinjaTrader
//   escribe para un stop fijo (el tramo sin <StopStrategy>). Sin la opción, como hasta ahora (--mover / --colchon / --frecuencia).
// Sin --escribir solo revisa lo que hay en la carpeta. Cada plantilla propia se controla contra las reglas de SU juego;
// las ajenas, contra las de todos los juegos. Código de salida 1 si una plantilla generada no coincide o viola las reglas.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Security.Cryptography;
using System.Text;
using System.Xml;
using System.Xml.Linq;
using System.Xml.Serialization;
using MnqAmt.Lucid;

static class AtmLucid
{
	// Únicos prefijos que esta herramienta escribe (y que mnq.ps1 lista y retira).
	public static readonly string[] OwnedPrefixes = { "Only50K", "Only25K" };
	const double TickSize = 0.25, TickValue = 0.5;   // MNQ
	static string ntBin;
	static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");
	static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

	sealed class TemplateSet
	{
		public string Prefix;
		public LucidPlan Plan;
		public double Risk, Target, Dll;
		public List<int> Quantities;
		public LucidRules Rules;
	}

	sealed class Options
	{
		public string Dir, Base, Backup, Report;
		public bool Write, NoTrail;
		public double Move = 0.5, Consistency = 40, Margin = 20;
		public int Cushion = 1, Frequency = 4;
		public List<TemplateSet> Sets = new List<TemplateSet>();
	}

	static LucidPlan ParsePlan(string p)
	{
		switch (p)
		{
			case "eval": return LucidPlan.FlexEvaluacion50K;
			case "fondeada": return LucidPlan.FlexFondeada50K;
			case "eval25": return LucidPlan.FlexEvaluacion25K;
			case "fondeada25": return LucidPlan.FlexFondeada25K;
			default: throw new ArgumentException("plan desconocido: " + p + " (eval, fondeada, eval25, fondeada25)");
		}
	}

	static TemplateSet ParseSet(string s)
	{
		string[] f = s.Split(';');
		if (f.Length != 6) throw new ArgumentException("--juego espera \"prefijo;plan;riesgo;objetivo;contratos;dll\": " + s);
		TemplateSet t = new TemplateSet();
		t.Prefix = f[0].Trim();
		if (!OwnedPrefixes.Contains(t.Prefix)) throw new ArgumentException("prefijo no permitido: '" + t.Prefix + "' (solo " + string.Join(", ", OwnedPrefixes) + ")");
		t.Plan = ParsePlan(f[1].Trim());
		t.Risk = D(f[2].Trim());
		t.Target = D(f[3].Trim());
		t.Quantities = f[4].Split(new[] { ',', ' ' }, StringSplitOptions.RemoveEmptyEntries).Select(q => int.Parse(q, Inv)).Distinct().OrderBy(q => q).ToList();
		if (t.Quantities.Count == 0) throw new ArgumentException("--juego sin cantidades: " + s);
		t.Dll = D(f[5].Trim());
		return t;
	}

	static TemplateSet OwnerOf(Options o, string name)
	{
		return o.Sets.FirstOrDefault(t => name.StartsWith(t.Prefix + " x", StringComparison.Ordinal));
	}

	static List<string> RuleIssues(LucidRules r, int entryQty, double risk, double margin)
	{
		List<string> issues = new List<string>();
		if (entryQty > r.MaxMicros) issues.Add(entryQty + " MNQ supera el máximo de " + r.MaxMicros + " micros");
		else if (r.Scaling && entryQty > r.MaxMicrosFor(r.StartBalance)) issues.Add(entryQty + " MNQ supera el escalado inicial de " + r.MaxMicrosFor(r.StartBalance) + " micros");
		if (r.DailyLossLimit > 0 && risk + margin > r.DailyLossLimit) issues.Add("en MNQ el stop supera el DLL");
		if (risk + margin >= r.MaxLossLimit) issues.Add("en MNQ el stop alcanza el MLL");
		return issues;
	}

	static int Main(string[] args)
	{
		Options o = new Options();
		try
		{
			for (int i = 0; i < args.Length; i++)
			{
				string a = args[i];
				Func<string> v = () => { if (i + 1 >= args.Length) throw new ArgumentException("falta valor para " + a); return args[++i]; };
				switch (a)
				{
					case "--ntbin": ntBin = v(); break;
					case "--dir": o.Dir = v(); break;
					case "--base": o.Base = v(); break;
					case "--respaldo": o.Backup = v(); break;
					case "--report": o.Report = v(); break;
					case "--escribir": o.Write = true; break;
					case "--sin-trailing": o.NoTrail = true; break;
					case "--juego": o.Sets.Add(ParseSet(v())); break;
					case "--mover": o.Move = D(v()); break;
					case "--colchon": o.Cushion = int.Parse(v(), Inv); break;
					case "--frecuencia": o.Frequency = int.Parse(v(), Inv); break;
					case "--consistencia": o.Consistency = D(v()); break;
					case "--margen": o.Margin = D(v()); break;
					default: throw new ArgumentException("argumento desconocido: " + a);
				}
			}
			if (ntBin == null || o.Dir == null || (o.Write && o.Base == null)) throw new ArgumentException("faltan --ntbin, --dir o --base");
			if (o.Sets.Count == 0) throw new ArgumentException("falta al menos un --juego");
			if (o.Sets.Select(t => t.Prefix).Distinct().Count() != o.Sets.Count) throw new ArgumentException("hay dos juegos con el mismo prefijo");
		}
		catch (Exception ex)
		{
			Console.Error.WriteLine("AtmLucid: " + ex.Message);
			return 2;
		}
		AppDomain.CurrentDomain.AssemblyResolve += (s, e) =>
		{
			string n = new AssemblyName(e.Name).Name;
			string path = Path.Combine(ntBin, n + ".dll");
			return File.Exists(path) ? Assembly.LoadFrom(path) : null;
		};
		try { return Run(o); }
		catch (Exception ex) { Console.Error.WriteLine("AtmLucid: ERROR " + ex); return 1; }
	}

	static double D(string s) { return double.Parse(s.Replace(',', '.'), NumberStyles.Float, Inv); }

	[MethodImpl(MethodImplOptions.NoInlining)]
	static int Run(Options o)
	{
		List<string> lines = new List<string>();
		Action<string> say = s => { lines.Add(s); Console.WriteLine(s); };
		bool failed = false;
		say("AtmLucid " + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss", Inv) + " (hora local de la PC)");
		foreach (TemplateSet t in o.Sets)
		{
			t.Rules = LucidRules.Flex(t.Plan, t.Dll, o.Consistency);
			LucidRules r = t.Rules;
			say("Juego '" + t.Prefix + " x...': " + r.Name + " | MLL " + U(r.MaxLossLimit) + " por cierre diario | DLL " + (r.DailyLossLimit > 0 ? U(r.DailyLossLimit) + " (a confirmar en el panel de Lucid)" : "sin controlar")
				+ " | máximo " + r.MaxMicros + " micros | margen " + U(o.Margin));
			say("  perder " + U(t.Risk) + " si salta el stop (" + (t.Risk / r.MaxLossLimit * 100).ToString("0.#", Inv) + " % del MLL) y ganar " + U(t.Target) + " en el objetivo; cantidades: " + string.Join(", ", t.Quantities) + " MNQ");
		}
		if (o.NoTrail)
			say("En todas: stop y objetivo FIJOS (sin Auto trail ni breakeven); el stop se mueve solo si lo movés a mano. El bot no usa estas plantillas: su stop sigue moviéndose con su propia regla.");
		else
			say("En todas: al llegar al " + (o.Move * 100).ToString("0", Inv) + " % del objetivo el stop pasa a la entrada + " + o.Cushion + " tick(s) y desde ahí sigue al precio de a " + o.Frequency + " ticks.");
		say("Montos brutos para MNQ (tick 0,25 = USD 0,50 por contrato), sin comisiones ni deslizamiento del stop.");
		say("");

		XmlSerializer ser = new XmlSerializer(typeof(NinjaTrader.Cbi.Bracket[]), new XmlRootAttribute("Brackets"));
		Dictionary<string, AtmPlan> generated = new Dictionary<string, AtmPlan>(StringComparer.OrdinalIgnoreCase);
		if (o.Write)
		{
			Directory.CreateDirectory(o.Dir);
			foreach (TemplateSet t in o.Sets)
			foreach (int q in t.Quantities)
			{
				AtmPlan plan;
				try { plan = AtmPlan.Build(t.Prefix, t.Risk, t.Target, q, TickSize, TickValue, o.Move, o.Cushion, o.Frequency); }
				catch (ArgumentException ex) { say("NO generada " + t.Prefix + " x" + q + ": " + ex.Message); failed = true; continue; }
				List<string> problems = plan.Check(t.Rules, o.Margin, 1);
				if (problems.Count > 0) { say("NO generada " + plan.Name + ": " + string.Join("; ", problems)); failed = true; continue; }
				string xml = BuildTemplate(o.Base, plan, ser, o.NoTrail);
				string path = Path.Combine(o.Dir, plan.Name + ".xml");
				if (OwnerOf(o, Path.GetFileNameWithoutExtension(path)) != t) throw new InvalidOperationException("nombre fuera del prefijo: " + path);
				byte[] bytes = Encoding.UTF8.GetPreamble().Concat(Encoding.UTF8.GetBytes(xml)).ToArray();
				if (File.Exists(path))
				{
					byte[] old = File.ReadAllBytes(path);
					if (old.SequenceEqual(bytes)) { say("Sin cambios: " + plan.Name); generated[plan.Name] = plan; continue; }
					if (o.Backup != null)
					{
						Directory.CreateDirectory(o.Backup);
						File.Copy(path, Path.Combine(o.Backup, Path.GetFileName(path)), true);
						say("  respaldo: " + Path.Combine(o.Backup, Path.GetFileName(path)));
					}
				}
				File.WriteAllBytes(path, bytes);
				say("Escrita: " + path);
				generated[plan.Name] = plan;
			}
			say("");
		}

		say("Plantillas ATM en " + o.Dir + ":");
		if (!Directory.Exists(o.Dir)) { say("  (no existe la carpeta)"); return o.Write ? 1 : 0; }
		foreach (string file in Directory.GetFiles(o.Dir, "*.xml").OrderBy(f => f, StringComparer.OrdinalIgnoreCase))
		{
			string name = Path.GetFileNameWithoutExtension(file);
			try
			{
				XDocument doc = XDocument.Load(file);
				XElement atm = doc.Root == null ? null : doc.Root.Element("AtmStrategy");
				if (atm == null) { say("  " + name + ": no es una plantilla ATM"); continue; }
				string template = (string)atm.Element("Template") ?? "?";
				string mode = (string)atm.Element("CalculationMode") ?? "?";
				int entryQty = (int?)atm.Element("EntryQuantity") ?? 0;
				XElement bx = atm.Element("Brackets");
				NinjaTrader.Cbi.Bracket[] brackets = bx == null ? new NinjaTrader.Cbi.Bracket[0]
					: (NinjaTrader.Cbi.Bracket[])ser.Deserialize(bx.CreateReader());
				StringBuilder sb = new StringBuilder("  " + name + (template != name ? " (Template='" + template + "')" : "") + ": " + entryQty + " contratos, " + brackets.Length + " tramo(s), modo " + mode);
				TemplateSet owner = OwnerOf(o, name);
				// Propias: contra las reglas de su juego. Ajenas: contra las de cada juego (una vez por plan).
				List<TemplateSet> against = owner != null ? new List<TemplateSet> { owner }
					: o.Sets.GroupBy(t => t.Plan).Select(gr => gr.First()).ToList();
				List<string> issues = new List<string>();
				if (mode == "Ticks")
				{
					double risk = 0, tgt = 0; int qsum = 0;
					foreach (NinjaTrader.Cbi.Bracket b in brackets)
					{
						qsum += b.Quantity;
						risk += b.Quantity * b.StopLoss * TickValue;
						tgt += b.Quantity * b.Target * TickValue;
						sb.Append(" | " + b.Quantity + " x stop " + b.StopLoss.ToString("0.##", Inv) + " / objetivo " + b.Target.ToString("0.##", Inv) + " ticks");
						NinjaTrader.Cbi.StopStrategy ss = b.StopStrategy;
						if (ss == null || ((ss.AutoTrailSteps == null || ss.AutoTrailSteps.Length == 0) && ss.AutoBreakEvenProfitTrigger <= 0))
							sb.Append(" (stop fijo: no se mueve a favor)");
						else
						{
							if (ss.AutoBreakEvenProfitTrigger > 0)
								sb.Append(" (breakeven a +" + ss.AutoBreakEvenProfitTrigger.ToString("0.##", Inv) + " ticks, entrada +" + ss.AutoBreakEvenPlus.ToString("0.##", Inv) + ")");
							if (ss.AutoTrailSteps != null)
								foreach (NinjaTrader.Cbi.AutoTrailStep t in ss.AutoTrailSteps)
									sb.Append(" (trailing desde +" + t.ProfitTrigger.ToString("0.##", Inv) + " ticks a " + t.StopLoss.ToString("0.##", Inv) + " ticks, de a " + t.Frequency.ToString("0.##", Inv) + ")");
						}
					}
					if (qsum != entryQty) issues.Add("la suma de los tramos (" + qsum + ") no coincide con la cantidad de entrada");
					sb.Append(" | en MNQ: riesgo " + U(risk) + ", objetivo " + U(tgt) + " | en NQ: riesgo " + U(risk * 10));
					if (risk * 10 + o.Margin >= against.Min(t => t.Rules.MaxLossLimit)) sb.Append(" (en NQ un solo stop alcanzaría el MLL: usar solo en MNQ)");
					foreach (TemplateSet t in against)
					{
						List<string> ri = RuleIssues(t.Rules, entryQty, risk, o.Margin);
						if (owner != null) issues.AddRange(ri);
						else sb.Append(" | en " + t.Rules.Name + ": " + (ri.Count == 0 ? "OK" : "NO CUMPLE: " + string.Join("; ", ri)));
					}
				}
				else
					sb.Append(" | modo " + mode + ": no se calcula en USD");

				AtmPlan plan;
				if (generated.TryGetValue(name, out plan))
				{
					bool sameSize = mode == "Ticks" && entryQty == plan.Quantity && brackets.Length == 1 && template == plan.Name
						&& brackets[0].Quantity == plan.Quantity && brackets[0].StopLoss == plan.StopTicks && brackets[0].Target == plan.TargetTicks;
					NinjaTrader.Cbi.StopStrategy rs = brackets.Length == 1 ? brackets[0].StopStrategy : null;
					bool sameStop = o.NoTrail
						// Sin trailing: ni Auto trail ni breakeven (NinjaTrader escribe el tramo sin <StopStrategy>).
						? rs == null || ((rs.AutoTrailSteps == null || rs.AutoTrailSteps.Length == 0) && rs.AutoBreakEvenProfitTrigger <= 0)
						: rs != null && rs.AutoBreakEvenProfitTrigger == 0
							&& rs.AutoTrailSteps != null && rs.AutoTrailSteps.Length == 1
							&& rs.AutoTrailSteps[0].ProfitTrigger == plan.TriggerTicks
							&& rs.AutoTrailSteps[0].StopLoss == plan.TrailTicks
							&& rs.AutoTrailSteps[0].Frequency == plan.FrequencyTicks;
					bool same = sameSize && sameStop;
					sb.Append(" | releída con las clases de NinjaTrader: " + (same ? "COINCIDE" : "NO COINCIDE"));
					if (!same) failed = true;
					if (!o.NoTrail)
						sb.Append(" | a +" + U(plan.TriggerUsd) + " el stop asegura " + U(plan.LockedAtTriggerUsd));
				}
				if (owner != null && mode == "Ticks")
				{
					if (issues.Count > 0)
					{
						sb.Append(" | " + owner.Rules.Name + ": NO CUMPLE: " + string.Join("; ", issues));
						if (generated.ContainsKey(name)) failed = true;
					}
					else
						sb.Append(" | " + owner.Rules.Name + ": OK");
				}
				else if (issues.Count > 0)
					sb.Append(" | AVISO: " + string.Join("; ", issues));
				say(sb.ToString());
			}
			catch (Exception ex)
			{
				say("  " + name + ": ERROR al leer (" + ex.Message + ")");
				if (generated.ContainsKey(name)) failed = true;
			}
		}
		say("");
		say("RESULTADO: " + (failed ? "HAY PROBLEMAS" : "OK"));
		if (o.Report != null)
			File.WriteAllText(o.Report, string.Join("\r\n", lines) + "\r\n", new UTF8Encoding(true));
		return failed ? 1 : 0;
	}

	/// <summary>Plantilla completa: la base escrita por NinjaTrader con nombre, cantidad, modo, selector y tramos reemplazados.</summary>
	[MethodImpl(MethodImplOptions.NoInlining)]
	static string BuildTemplate(string basePath, AtmPlan plan, XmlSerializer ser, bool noTrail)
	{
		XDocument doc = XDocument.Load(basePath, LoadOptions.PreserveWhitespace);
		XElement atm = doc.Root.Element("AtmStrategy");
		if (atm == null) throw new InvalidOperationException("la base no es una plantilla ATM");
		Set(atm, "Template", plan.Name);
		Set(atm, "EntryQuantity", plan.Quantity.ToString(Inv));
		Set(atm, "CalculationMode", "Ticks");
		Set(atm, "AtmSelector", Selector(plan.Name));

		NinjaTrader.Cbi.Bracket b = new NinjaTrader.Cbi.Bracket();
		b.Quantity = plan.Quantity;
		b.StopLoss = plan.StopTicks;
		b.Target = plan.TargetTicks;
		if (noTrail)
			b.StopStrategy = null;   // stop fijo: el tramo sin <StopStrategy>, como la plantilla fija que escribe NinjaTrader (atm_base.xml)
		else
		{
			b.StopStrategy = new NinjaTrader.Cbi.StopStrategy();
			b.StopStrategy.AutoTrailSteps = new[] { new NinjaTrader.Cbi.AutoTrailStep { ProfitTrigger = plan.TriggerTicks, StopLoss = plan.TrailTicks, Frequency = plan.FrequencyTicks } };
		}
		StringBuilder sb = new StringBuilder();
		XmlWriterSettings ws = new XmlWriterSettings { OmitXmlDeclaration = true, Indent = true, IndentChars = "  " };
		using (XmlWriter w = XmlWriter.Create(sb, ws))
		{
			XmlSerializerNamespaces ns = new XmlSerializerNamespaces();
			ns.Add("", "");
			ser.Serialize(w, new[] { b }, ns);
		}
		XElement newBrackets = XElement.Parse(sb.ToString());
		XElement old = atm.Element("Brackets");
		if (old == null) throw new InvalidOperationException("la base no tiene <Brackets>");
		old.ReplaceWith(newBrackets);

		// Reindentar igual que NinjaTrader (2 espacios, CRLF) y declarar utf-8.
		XmlWriterSettings outSettings = new XmlWriterSettings { Indent = true, IndentChars = "  ", NewLineChars = "\r\n", Encoding = new UTF8Encoding(false) };
		XDocument clean = XDocument.Parse(doc.ToString(SaveOptions.DisableFormatting));
		using (MemoryStream ms = new MemoryStream())
		{
			using (XmlWriter w = XmlWriter.Create(ms, outSettings))
				clean.Save(w);
			return Encoding.UTF8.GetString(ms.ToArray());
		}
	}

	static void Set(XElement parent, string name, string value)
	{
		XElement e = parent.Element(name);
		if (e == null) throw new InvalidOperationException("la base no tiene <" + name + ">");
		e.Value = value;
	}

	// Selector estable por nombre (32 hex como los que escribe NinjaTrader): regenerar no cambia el archivo.
	static string Selector(string name)
	{
		using (MD5 md5 = MD5.Create())
			return new Guid(md5.ComputeHash(Encoding.UTF8.GetBytes("MNQAMT|" + name))).ToString("N");
	}

	static string U(double v) { return LucidGuard.Usd(v); }
}
