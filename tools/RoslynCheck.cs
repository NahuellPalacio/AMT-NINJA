// Herramienta de verificación: compila fuentes C# con el Roslyn incluido en NinjaTrader 8.
// Escrita en C# 5 para poder compilarla con el csc.exe de .NET Framework (sin SDK adicional).
// NO reemplaza la compilación dentro del NinjaScript Editor; es una comprobación previa.
//
// Uso:
//   RoslynCheck.exe --ntbin <dir> --out <archivo> --kind exe|dll [--lang 13.0]
//                   [--ref <dll>]... [--refdir <dir>]... [--src <archivo|dir>]... [--exclude <nombre.cs>]...

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;

static class Program
{
	static string ntBin;

	static int Main(string[] args)
	{
		var opts = new Options();
		for (int i = 0; i < args.Length; i++)
		{
			string a = args[i];
			string v = i + 1 < args.Length ? args[i + 1] : null;
			switch (a)
			{
				case "--ntbin": opts.NtBin = v; i++; break;
				case "--out": opts.Out = v; i++; break;
				case "--kind": opts.Kind = v; i++; break;
				case "--lang": opts.Lang = v; i++; break;
				case "--ref": opts.Refs.Add(v); i++; break;
				case "--refdir": opts.RefDirs.Add(v); i++; break;
				case "--src": opts.Sources.Add(v); i++; break;
				case "--exclude": opts.Excludes.Add(v); i++; break;
				case "--focus": opts.Focus.Add(v); i++; break;
				default: Console.Error.WriteLine("Argumento desconocido: " + a); return 2;
			}
		}
		if (opts.NtBin == null || opts.Out == null || opts.Sources.Count == 0)
		{
			Console.Error.WriteLine("Faltan --ntbin, --out o --src");
			return 2;
		}
		ntBin = opts.NtBin;
		AppDomain.CurrentDomain.AssemblyResolve += Resolve;
		return Run(opts);
	}

	static Assembly Resolve(object sender, ResolveEventArgs e)
	{
		string name = new AssemblyName(e.Name).Name;
		string p = Path.Combine(ntBin, name + ".dll");
		return File.Exists(p) ? Assembly.LoadFrom(p) : null;
	}

	[MethodImpl(MethodImplOptions.NoInlining)]
	static int Run(Options o)
	{
		return Compiler.Compile(o);
	}
}

class Options
{
	public string NtBin, Out, Kind = "dll", Lang = "13.0";
	public List<string> Refs = new List<string>();
	public List<string> RefDirs = new List<string>();
	public List<string> Sources = new List<string>();
	public List<string> Excludes = new List<string>();
	public List<string> Focus = new List<string>();
}

static class Compiler
{
	public static int Compile(Options o)
	{
		var files = new List<string>();
		foreach (string s in o.Sources)
		{
			if (Directory.Exists(s))
				files.AddRange(Directory.GetFiles(s, "*.cs", SearchOption.AllDirectories));
			else if (File.Exists(s))
				files.Add(Path.GetFullPath(s));
			else
			{
				Console.Error.WriteLine("No existe: " + s);
				return 2;
			}
		}
		files = files
			.Where(f => !o.Excludes.Any(x => IsExcluded(f, x)))
			.Distinct(StringComparer.OrdinalIgnoreCase)
			.OrderBy(f => f, StringComparer.OrdinalIgnoreCase)
			.ToList();

		Microsoft.CodeAnalysis.CSharp.LanguageVersion lv;
		if (!Microsoft.CodeAnalysis.CSharp.LanguageVersionFacts.TryParse(o.Lang, out lv))
		{
			Console.Error.WriteLine("LangVersion inválida: " + o.Lang);
			return 2;
		}
		var parse = new Microsoft.CodeAnalysis.CSharp.CSharpParseOptions(lv);
		var trees = files.Select(f => Microsoft.CodeAnalysis.CSharp.CSharpSyntaxTree.ParseText(File.ReadAllText(f), parse, f)).ToList();

		// Referencias: archivos explícitos + todos los ensamblados administrados de los directorios indicados,
		// sin repetir nombre simple (gana el primero encontrado, en el orden dado).
		var refsByName = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
		foreach (string r in o.Refs)
			AddRef(refsByName, r, true);
		foreach (string d in o.RefDirs)
			foreach (string f in Directory.GetFiles(d, "*.dll"))
				AddRef(refsByName, f, false);
		var refs = refsByName.Values.Select(p => (Microsoft.CodeAnalysis.MetadataReference)Microsoft.CodeAnalysis.MetadataReference.CreateFromFile(p)).ToList();

		var kind = o.Kind == "exe" ? Microsoft.CodeAnalysis.OutputKind.ConsoleApplication : Microsoft.CodeAnalysis.OutputKind.DynamicallyLinkedLibrary;
		// CS1701/CS1702: unificación de versiones de ensamblados (p.ej. mscorlib 2.0 -> 4.0); inocuas en .NET Framework.
		var suppress = new Dictionary<string, Microsoft.CodeAnalysis.ReportDiagnostic>();
		suppress["CS1701"] = Microsoft.CodeAnalysis.ReportDiagnostic.Suppress;
		suppress["CS1702"] = Microsoft.CodeAnalysis.ReportDiagnostic.Suppress;
		var copts = new Microsoft.CodeAnalysis.CSharp.CSharpCompilationOptions(kind)
			.WithPlatform(Microsoft.CodeAnalysis.Platform.X64)
			.WithOptimizationLevel(Microsoft.CodeAnalysis.OptimizationLevel.Debug)
			.WithAllowUnsafe(true)
			.WithSpecificDiagnosticOptions(suppress);
		var comp = Microsoft.CodeAnalysis.CSharp.CSharpCompilation.Create(Path.GetFileNameWithoutExtension(o.Out), trees, refs, copts);

		Microsoft.CodeAnalysis.Emit.EmitResult result;
		using (var fs = File.Create(o.Out))
			result = comp.Emit(fs);

		// Errores: siempre se muestran. Advertencias: solo las de archivos bajo --focus (si se indicó); el resto se cuenta.
		int errors = 0, warnings = 0, focusWarnings = 0;
		foreach (var d in result.Diagnostics.OrderBy(x => x.Location.SourceTree == null ? "" : x.Location.SourceTree.FilePath))
		{
			bool isError = d.Severity == Microsoft.CodeAnalysis.DiagnosticSeverity.Error;
			if (isError) errors++;
			else if (d.Severity == Microsoft.CodeAnalysis.DiagnosticSeverity.Warning) warnings++;
			else continue;
			string file = d.Location.SourceTree == null ? "" : Path.GetFullPath(d.Location.SourceTree.FilePath);
			bool inFocus = o.Focus.Count == 0 || o.Focus.Any(f => file.StartsWith(Path.GetFullPath(f), StringComparison.OrdinalIgnoreCase));
			if (!isError && inFocus) focusWarnings++;
			if (isError || inFocus)
				Console.WriteLine(d.ToString());
		}
		Console.WriteLine(string.Format("RESULTADO: {0} | archivos={1} | referencias={2} | errores={3} | advertencias={4} (en foco={5}) | lang={6} | roslyn={7}",
			result.Success ? "OK" : "FALLA", files.Count, refs.Count, errors, warnings, focusWarnings, lv,
			typeof(Microsoft.CodeAnalysis.Compilation).Assembly.GetName().Version));
		if (!result.Success)
		{
			try { File.Delete(o.Out); } catch (Exception) { }
		}
		return result.Success ? 0 : 1;
	}

	// Un valor con separador de directorio excluye esa ruta exacta; sin separador, excluye por nombre de archivo.
	static bool IsExcluded(string file, string exclude)
	{
		if (exclude.IndexOf('\\') >= 0 || exclude.IndexOf('/') >= 0)
			return string.Equals(Path.GetFullPath(file), Path.GetFullPath(exclude), StringComparison.OrdinalIgnoreCase);
		return string.Equals(Path.GetFileName(file), exclude, StringComparison.OrdinalIgnoreCase);
	}

	static void AddRef(Dictionary<string, string> refs, string path, bool explicitRef)
	{
		try
		{
			string name = AssemblyName.GetAssemblyName(path).Name;
			if (!refs.ContainsKey(name))
				refs[name] = path;
		}
		catch (BadImageFormatException)
		{
			if (explicitRef) Console.Error.WriteLine("Referencia no administrada ignorada: " + path);
		}
	}
}
