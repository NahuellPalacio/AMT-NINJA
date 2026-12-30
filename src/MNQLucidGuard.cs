// MNQLucidGuard - indicador observador de las reglas de Lucid (NinjaTrader 8).
// NO envía, cancela ni modifica órdenes y NO cambia la cuenta ni sus límites: solo LEE saldo, posiciones y stops
// de la cuenta elegida, calcula contra las reglas de LucidFlex 25K o 50K y avisa (panel + alerta de NinjaTrader).
// Una instancia por cuenta: varias en el mismo gráfico no se pisan (panel, alertas y registro de cierres van por cuenta).
// La lógica vive en LucidCore.cs (namespace MnqAmt.Lucid) y se prueba fuera de NinjaTrader (tests/LucidTests.cs).

#region Using declarations
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.ComponentModel.DataAnnotations;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Media;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.Gui;
using NinjaTrader.Gui.Chart;
using NinjaTrader.Gui.Tools;
using NinjaTrader.NinjaScript.DrawingTools;
using MnqAmt.Lucid;
#endregion

// This namespace holds indicators in this folder and is required. Do not change it.
namespace NinjaTrader.NinjaScript.Indicators
{
	public class MNQLucidGuard : Indicator
	{
		public const string GuardVersion = "0.3.4";   // 0.3.4: Compacto de un renglón también con la cuenta desconectada y nada más que avisar (Sim101 durante el Playback, en gris); los renglones largos se parten a media gráfica para no tapar el panel de MNQMapa; el panel se redibuja solo si cambió (antes, la gráfica entera cada segundo); sin nombre en el renglón de indicadores salvo en Completo. 0.3.3: Compacto de un renglón mientras todo está en orden (GuardPanel.Brief); con posición, aviso o error, los cinco renglones. 0.3.2: texto del panel en LucidCore (GuardPanel), el mismo que imprimen las pruebas; 0.3.1: panel Compacto corto y nombre corto en la gráfica; 0.3.0: cobertura verificada por órdenes y panel en tres preguntas; 0.2.1: paneles
		private const string PanelTagBase = "MNQLucidGuardPanel";
		private string panelTag = PanelTagBase, accountKey = "";
		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");

		// Nombre en el renglón de indicadores de la gráfica: vacío mientras corre en la gráfica con el panel en Compacto u Oculto (menos
		// texto); con el panel en Completo, la «Etiqueta» (Name) y el nombre corto si se puso uno (50K-A, 25K...). Fuera de la gráfica
		// (ventana Indicadores, que trabaja con copias que no pasan de SetDefaults/Configure) siempre con nombre, para identificarlo.
		public override string DisplayName
		{
			get
			{
				string n = string.IsNullOrEmpty(Name) ? "MNQLucidGuard" : Name;
				string a = Alias == null ? "" : Alias.Trim();
				string full = a.Length > 0 ? n + " " + a : n;
				bool onChart = State == State.DataLoaded || State == State.Historical || State == State.Transition || State == State.Realtime;
				return onChart && InfoPanel != MnqAmt.Core.MnqPanelMode.Completo ? string.Empty : full;
			}
		}

		private TimeZoneInfo ny, ntTz;
		private LucidRules rules;
		private ClosingBook book;
		private string bookPath;
		private bool bookDirty;
		private DateTime lastBookSaveUtc = DateTime.MinValue;
		private SessionIterator sessionIterator;
		private long sessionEndTicks;          // cierre de la sesión actual (UTC), según la plantilla de horario del gráfico
		private System.Windows.Threading.DispatcherTimer timer;
		private System.Windows.Threading.Dispatcher timerDispatcher;
		private SimpleFont panelFont;
		private string lastError;
		private readonly Dictionary<string, DateTime> alertedUtc = new Dictionary<string, DateTime>();
		// Lo último dibujado: el reloj corre cada segundo, pero el panel se vuelve a dibujar (y la gráfica se refresca) solo si cambió.
		private string drawnText;
		private Brush drawnBrush;
		private bool quietDisconnected, playbackActive;

		protected override void OnStateChange()
		{
			if (State == State.SetDefaults)
			{
				Description = "Guardián de reglas Lucid sin órdenes: lee saldo, posiciones y stops de la cuenta y avisa (MLL, DLL, tamaño, horario, consistencia).";
				Name = "MNQLucidGuard";
				Calculate = Calculate.OnBarClose;
				IsOverlay = true;
				IsChartOnly = true;
				DisplayInDataBox = false;
				DrawOnPricePanel = true;
				PaintPriceMarkers = false;
				IsSuspendedWhileInactive = false;
				MaximumBarsLookBack = MaximumBarsLookBack.TwoHundredFiftySix;

				AccountName = "Sim101";
				Alias = "";
				Plan = LucidPlan.FlexEvaluacion50K;
				DailyLossLimitUsd = 1200;
				ConsistencyPercent = 40;
				MllLockedByPayout = false;
				RiskPerTradeUsd = 250;
				TargetPerTradeUsd = 350;
				SafetyMarginUsd = 20;
				ManualMaxClosingBalance = 0;
				ManualDayStartBalance = 0;
				ManualBestDayProfit = 0;
				SoundAlerts = true;
				PanelPosition = TextPosition.BottomLeft;
				PanelFontSize = 11;
				InfoPanel = MnqAmt.Core.MnqPanelMode.Compacto;
			}
			else if (State == State.DataLoaded)
			{
				try
				{
					ny = LucidClock.FindNewYork();
					ntTz = Core.Globals.GeneralOptions.TimeZoneInfo;
					rules = LucidRules.Flex(Plan, DailyLossLimitUsd, ConsistencyPercent);
					rules.MllLockedByPayout = MllLockedByPayout;
					accountKey = ShortHash(AccountName);
					panelTag = PanelTagBase + "_" + accountKey;
					sessionIterator = new SessionIterator(Bars);
					panelFont = new SimpleFont("Consolas", PanelFontSize);
					string dir = Path.Combine(Core.Globals.UserDataDir, "MNQAMT");
					Directory.CreateDirectory(dir);
					bookPath = Path.Combine(dir, "lucid_cierres_" + accountKey + ".csv");
					book = File.Exists(bookPath) ? ClosingBook.FromCsv(File.ReadAllText(bookPath, Encoding.UTF8)) : new ClosingBook();
				}
				catch (Exception ex)
				{
					lastError = ex.Message;
				}
			}
			else if (State == State.Historical)
			{
				StartPanelTimer();
			}
			else if (State == State.Terminated)
			{
				StopPanelTimer();
				SaveBook(true);
			}
		}

		protected override void OnBarUpdate()
		{
			// Solo para conocer el cierre de la sesión (feriados o cierres anticipados) según la plantilla del gráfico.
			if (sessionIterator == null || CurrentBar < 0)
				return;
			if (State == State.Historical && CurrentBar < Count - 2)
				return;
			try
			{
				sessionIterator.GetNextSession(Time[0], true);
				DateTime endLocal = DateTime.SpecifyKind(sessionIterator.ActualSessionEnd, DateTimeKind.Unspecified);
				DateTime endUtc = TimeZoneInfo.ConvertTimeToUtc(endLocal, ntTz);
				Interlocked.Exchange(ref sessionEndTicks, endUtc.Ticks);
			}
			catch (Exception ex)
			{
				lastError = "sesión: " + ex.Message;
			}
		}

		#region Panel
		private void StartPanelTimer()
		{
			if (ChartControl == null || timer != null)
				return;
			timerDispatcher = ChartControl.Dispatcher;
			timerDispatcher.InvokeAsync(() =>
			{
				if (timer != null)
					return;
				timer = new System.Windows.Threading.DispatcherTimer { Interval = TimeSpan.FromSeconds(1) };
				timer.Tick += OnTimerTick;
				timer.Start();
			});
		}

		private void StopPanelTimer()
		{
			System.Windows.Threading.Dispatcher d = timerDispatcher;
			if (d == null)
				return;
			d.InvokeAsync(() =>
			{
				if (timer == null)
					return;
				timer.Stop();
				timer.Tick -= OnTimerTick;
				timer = null;
			});
		}

		private void OnTimerTick(object sender, EventArgs e)
		{
			try
			{
				if (rules == null || ChartControl == null)
					return;
				GuardReport g;
				playbackActive = Connection.PlaybackConnection != null;
				string text = BuildPanel(out g);
				// Gris: sin datos de la cuenta (no encontrada, o desconectada porque el Playback está activo y no hay nada más que avisar).
				Brush brush = g == null || (quietDisconnected && playbackActive) ? Brushes.LightGray
					: g.Level == GuardLevel.Alto ? Brushes.Red
					: g.Level == GuardLevel.Atencion ? Brushes.Orange : Brushes.LimeGreen;
				if (InfoPanel == MnqAmt.Core.MnqPanelMode.Compacto)
					text = WrapLines(text, MaxPanelChars());
				// Oculto: sin panel; las alertas y el registro de cierres siguen. Antes se redibujaba la gráfica entera cada segundo aunque
				// el texto fuera el mismo; ahora solo cuando cambia (en calma, como mucho una vez por minuto: el renglón muestra minutos).
				if (InfoPanel != MnqAmt.Core.MnqPanelMode.Oculto && (text != drawnText || !ReferenceEquals(brush, drawnBrush)))
				{
					Draw.TextFixed(this, panelTag, text, PanelPosition, brush, panelFont, Brushes.Transparent, Brushes.Black, 80);
					drawnText = text;
					drawnBrush = brush;
					ForceRefresh();
				}
				if (g != null && SoundAlerts && State == State.Realtime)
					RaiseAlerts(g);
				SaveBook(false);
			}
			catch (Exception ex)
			{
				lastError = ex.Message;
			}
		}

		private Account FindAccount()
		{
			lock (Account.All)
				foreach (Account a in Account.All)
					if (a.Name == AccountName)
						return a;
			return null;
		}

		/// <summary>Estado de NinjaTrader -> estado para verificar la cobertura (ver CoverOrderStatus en LucidCore.cs).</summary>
		private static CoverOrderStatus MapState(OrderState s)
		{
			switch (s)
			{
				case OrderState.Accepted:
				case OrderState.Working:
				case OrderState.TriggerPending:
				case OrderState.PartFilled:
					return CoverOrderStatus.Active;
				case OrderState.ChangePending:
				case OrderState.ChangeSubmitted:
					return CoverOrderStatus.Changing;
				case OrderState.Initialized:
				case OrderState.Submitted:
				case OrderState.AcceptedByRisk:
					return CoverOrderStatus.Pending;
				case OrderState.CancelPending:
				case OrderState.CancelSubmitted:
					return CoverOrderStatus.Cancelling;
				case OrderState.Cancelled:
					return CoverOrderStatus.Cancelled;
				case OrderState.Rejected:
					return CoverOrderStatus.Rejected;
				case OrderState.Filled:
					return CoverOrderStatus.Filled;
				default:
					return CoverOrderStatus.Unknown;
			}
		}

		private string BuildPanel(out GuardReport g)
		{
			g = null;
			quietDisconnected = false;
			StringBuilder sb = new StringBuilder();
			Account acct = FindAccount();
			if (acct == null)
				return "LUCID (guardián v" + GuardVersion + ", solo lectura): cuenta " + Shown() + " no encontrada. ¿Está conectada?";

			bool connected = acct.ConnectionStatus == ConnectionStatus.Connected;
			double balance = acct.Get(AccountItem.CashValue, Currency.UsDollar);
			double unreal = acct.Get(AccountItem.UnrealizedProfitLoss, Currency.UsDollar);
			double realized = acct.Get(AccountItem.RealizedProfitLoss, Currency.UsDollar);
			double sod = acct.Get(AccountItem.SodCashValue, Currency.UsDollar);
			double provDll = acct.Get(AccountItem.DailyLossLimit, Currency.UsDollar);
			double provTrail = acct.Get(AccountItem.TrailingMaxDrawdown, Currency.UsDollar);

			List<PositionInfo> positions = new List<PositionInfo>();
			lock (acct.Positions)
				foreach (Position p in acct.Positions)
				{
					if (p.MarketPosition == MarketPosition.Flat || p.Quantity == 0)
						continue;
					positions.Add(new PositionInfo
					{
						Key = p.Instrument.FullName,
						Master = p.Instrument.MasterInstrument.Name,
						Quantity = p.MarketPosition == MarketPosition.Long ? p.Quantity : -p.Quantity,
						AveragePrice = p.AveragePrice,
						PointValue = p.Instrument.MasterInstrument.PointValue
					});
				}
			// Órdenes observables de ESTA cuenta (la colección de la cuenta elegida). El núcleo igual descarta las de otra cuenta.
			List<OrderView> orders = new List<OrderView>();
			string acctName = acct.Name;
			lock (acct.Orders)
				foreach (Order o in acct.Orders)
				{
					orders.Add(new OrderView
					{
						Account = acctName,
						Key = o.Instrument.FullName,
						Master = o.Instrument.MasterInstrument.Name,
						Sells = o.OrderAction == OrderAction.Sell || o.OrderAction == OrderAction.SellShort,
						IsStop = o.OrderType == OrderType.StopMarket || o.OrderType == OrderType.StopLimit,
						IsStopLimit = o.OrderType == OrderType.StopLimit,
						IsLimit = o.OrderType == OrderType.Limit || o.OrderType == OrderType.MIT,
						Status = MapState(o.OrderState),
						StateName = o.OrderState.ToString(),
						Quantity = o.Quantity,
						Filled = o.Filled,
						StopPrice = o.StopPrice,
						Oco = o.Oco ?? "",
						Name = o.Name ?? "",
						Time = o.Time
					});
				}
			CoverageReport coverage = CoverageCalc.Evaluate(acctName, connected, positions, orders);
			Exposure x = ExposureCalc.Compute(positions, CoverageCalc.CoveringStops(acctName, orders));

			DateTime nowUtc = DateTime.UtcNow;
			DateTime nowNy = LucidClock.ToNy(nowUtc, ny);
			DateTime tradingDay = LucidClock.TradingDay(nowNy);
			bool inWindow = LucidClock.InTradingWindow(nowNy, rules);

			// Registro de cierres: fuera del horario y sin posición, el saldo es el cierre del último día operativo.
			if (!inWindow && positions.Count == 0 && connected && balance > 0)
			{
				DateTime closed = nowNy.Date;
				if (closed.DayOfWeek == DayOfWeek.Saturday) closed = closed.AddDays(-1);
				else if (closed.DayOfWeek == DayOfWeek.Sunday) closed = closed.AddDays(-2);
				double prev;
				if (!book.TryGet(closed, out prev) || Math.Abs(prev - balance) > 0.004)
				{
					book.Set(closed, balance);
					bookDirty = true;
				}
			}

			// Saldo al inicio del día operativo: manual > proveedor (SodCashValue) > cierre registrado > saldo - P&L realizado (NT)
			double dayStart = double.NaN;
			string dayStartSource = "desconocido";
			double lastClose = book.LastCloseBefore(tradingDay);
			if (ManualDayStartBalance > 0) { dayStart = ManualDayStartBalance; dayStartSource = "manual"; }
			else if (sod > 0) { dayStart = sod; dayStartSource = "proveedor (SOD)"; }
			else if (!double.IsNaN(lastClose) && ClosingBook.PreviousWeekday(tradingDay) == LastCloseDay(tradingDay)) { dayStart = lastClose; dayStartSource = "cierre registrado"; }
			else if (connected) { dayStart = balance - realized; dayStartSource = "saldo - realizado (NT)"; }

			int bestDays;
			double bestBook = book.BestDayProfit(rules.StartBalance, false, out bestDays);
			double best = ManualBestDayProfit > 0 ? Math.Max(ManualBestDayProfit, double.IsNaN(bestBook) ? 0 : bestBook) : bestBook;

			GuardInput input = new GuardInput
			{
				Utc = nowUtc,
				Connected = connected,
				Balance = balance,
				Unrealized = unreal,
				DayStart = dayStart,
				MaxClosingBalance = Math.Max(ManualMaxClosingBalance, book.MaxClose(rules.StartBalance)),
				LastClosingBalance = lastClose,
				BestDayProfit = best,
				Exposure = x,
				RiskPerTrade = RiskPerTradeUsd,
				SafetyMargin = SafetyMarginUsd,
				SessionEndUtc = new DateTime(Interlocked.Read(ref sessionEndTicks), DateTimeKind.Utc),
				Coverage = coverage
			};
			if (input.SessionEndUtc.Ticks == 0)
				input.SessionEndUtc = DateTime.MinValue;
			g = LucidGuard.Evaluate(rules, input, ny);
			quietDisconnected = GuardPanel.QuietDisconnected(connected, g, coverage, lastError);

			if (InfoPanel == MnqAmt.Core.MnqPanelMode.Compacto)
				// Un renglón mientras todo está en orden o mientras la cuenta está desconectada sin nada más que avisar (Sim101 con el
				// Playback activo); con posición, aviso o error, los cinco renglones de GuardPanel.Compact (el mismo texto que imprimen las
				// pruebas para los ensayos en Sim101).
				return GuardPanel.Brief(rules, Shown(), connected, g, coverage, RiskPerTradeUsd, lastError, playbackActive);

			sb.AppendLine("LUCID " + rules.Name + " | cuenta " + Shown() + (connected ? "" : " (DESCONECTADA)") + " | guardián v" + GuardVersion + " (solo lectura, sin órdenes)");
			sb.AppendLine("Saldo " + U(balance) + " | flotante " + U(unreal) + " | día " + U(g.DayPnl) + " (inicio: " + dayStartSource + ")");
			sb.AppendLine("MLL " + U(g.Mll) + (g.MllLocked ? " (fijo)" : " (sigue al mayor cierre " + U(input.MaxClosingBalance) + ")") + " | distancia " + U(g.DistanceToMll));
			if (rules.DailyLossLimit > 0)
				sb.AppendLine("DLL " + U(rules.DailyLossLimit) + " | restan " + U(g.DllRemaining) + "   (monto a confirmar en el panel de Lucid)");
			else
				sb.AppendLine("DLL: cuenta sin DLL");
			if (provDll > 0 || provTrail > 0)
				sb.AppendLine("Informado por el proveedor: DLL " + U(provDll) + " | trailing " + U(provTrail));
			if (x.Positions.Count == 0)
				sb.AppendLine("Posición: sin posición | máximo " + g.MaxMicros.ToString(CultureInfo.InvariantCulture) + " micros");
			foreach (PositionCoverage pc in coverage.Positions)
			{
				sb.Append("Posición: " + pc.Abs.ToString(CultureInfo.InvariantCulture) + " " + pc.Key + (pc.Quantity > 0 ? " largo @ " : " corto @ ")
					+ pc.AveragePrice.ToString("#,##0.00", Ar));
				if (pc.Covered > 0)
					sb.Append(" | peor stop activo " + pc.WorstStop.ToString("#,##0.00", Ar));
				sb.AppendLine(" | " + x.MicrosOpen.ToString(CultureInfo.InvariantCulture) + "/" + g.MaxMicros.ToString(CultureInfo.InvariantCulture) + " micros");
			}
			sb.AppendLine(Question1(g) + " | plantilla prevista: stop " + U(RiskPerTradeUsd) + " / objetivo " + U(TargetPerTradeUsd));
			sb.AppendLine(Question2(coverage));
			sb.AppendLine(Question3(g, coverage));
			if (g.InWindow)
			{
				DateTime deadlineUtc = LucidClock.NyToUtc(g.DeadlineNy, ny);
				DateTime deadlineNt = TimeZoneInfo.ConvertTimeFromUtc(deadlineUtc, ntTz);
				sb.AppendLine("Horario: flat antes de las " + g.DeadlineNy.ToString("HH:mm", CultureInfo.InvariantCulture) + " ET (" + deadlineNt.ToString("HH:mm", CultureInfo.InvariantCulture)
					+ " hora NT) | faltan " + LucidGuard.Minutes(g.MinutesToDeadline));
			}
			else
				sb.AppendLine("Horario: fuera del horario de Lucid (reabre 18:00 ET)");
			if (rules.ProfitTarget > 0)
				sb.AppendLine("Objetivo " + U(rules.ProfitTarget) + ": " + U(g.Profit) + " | consistencia " + LucidGuard.Pct(g.Consistency) + " (máx. " + LucidGuard.Pct(rules.ConsistencyMax)
					+ ", días registrados: " + bestDays.ToString(CultureInfo.InvariantCulture) + ")");
			foreach (string n in g.Notes)
				sb.AppendLine("Nota: " + n);
			sb.Append(StatusText(g));
			return sb.ToString();
		}

		// Pregunta 1: ¿la cuenta admite otra operación según sus límites? (MLL, DLL, tamaño, horario y cobertura de lo abierto)
		private string Question1(GuardReport g)
		{
			return "1) ¿Otra operación? " + (g.NewTradeOk ? "PERMITIDA (stop " + U(RiskPerTradeUsd) + ", margen " + U(g.Room) + ")" : "NO — " + g.NewTradeReason);
		}

		// Pregunta 2: ¿qué cantidad de la posición tiene un stop activo verificable? (solo órdenes observables; la plantilla ATM no cuenta)
		private static string Question2(CoverageReport c) { return GuardPanel.CoverageLine(c); }

		// Pregunta 3: ¿el riesgo observado coincide con lo previsto para la 25K o la 50K? (estimación: precio promedio contra el stop)
		private string Question3(GuardReport g, CoverageReport c)
		{
			if (c.Positions.Count == 0)
				return "3) Riesgo al stop: sin posición | previsto " + rules.AccountSize + ": " + U(RiskPerTradeUsd) + " por operación";
			return "3) Riesgo al stop: " + (g.RiskVerdict.Length > 0 ? g.RiskVerdict : "sin dato") + " (sin deslizamiento ni comisión)";
		}

		private string StatusText(GuardReport g) { return GuardPanel.Status(g, lastError); }

		private DateTime LastCloseDay(DateTime tradingDay)
		{
			DateTime r = DateTime.MinValue;
			foreach (KeyValuePair<DateTime, double> kv in book.Items)
			{
				if (kv.Key >= tradingDay.Date) break;
				r = kv.Key;
			}
			return r;
		}

		private void RaiseAlerts(GuardReport g)
		{
			DateTime now = DateTime.UtcNow;
			foreach (string msg in g.Alerts)
			{
				string key = AlertKey(msg);
				DateTime last;
				if (alertedUtc.TryGetValue(key, out last) && (now - last).TotalSeconds < 60)
					continue;
				alertedUtc[key] = now;
				string id = "MNQLucidGuard_" + accountKey + "_" + key;
				string text = "Lucid " + Shown() + ": " + msg;
				TriggerCustomEvent(o =>
				{
					Alert(id, Priority.High, text, Path.Combine(Core.Globals.InstallDir, "sounds", "Alert2.wav"), 60, Brushes.DarkRed, Brushes.White);
				}, null);
			}
		}

		// Clave estable por tipo de aviso: el texto hasta el primer dígito (los números cambian cada segundo).
		private static string AlertKey(string msg)
		{
			StringBuilder k = new StringBuilder();
			foreach (char c in msg)
			{
				if (char.IsDigit(c)) break;
				if (char.IsLetter(c)) k.Append(c);
				if (k.Length >= 40) break;
			}
			return k.ToString();
		}

		private void SaveBook(bool force)
		{
			try
			{
				if (book == null || bookPath == null || !bookDirty)
					return;
				if (!force && (DateTime.UtcNow - lastBookSaveUtc).TotalSeconds < 60)
					return;
				string tmp = bookPath + ".tmp";
				File.WriteAllText(tmp, book.ToCsv(), new UTF8Encoding(false));
				if (File.Exists(bookPath))
					File.Replace(tmp, bookPath, null);
				else
					File.Move(tmp, bookPath);
				bookDirty = false;
				lastBookSaveUtc = DateTime.UtcNow;
			}
			catch (Exception ex)
			{
				lastError = "registro de cierres: " + ex.Message;
			}
		}

		private static string U(double v) { return LucidGuard.Usd(v); }

		/// <summary>
		/// Caracteres por renglón para que el panel ocupe menos de media gráfica (el de MNQMapa va abajo a la derecha): Consolas mide
		/// ≈ 0,55 em de ancho y SimpleFont va en puntos (x 96/72). Aproximado: con escalado de Windows el renglón puede quedar algo más corto.
		/// </summary>
		private int MaxPanelChars()
		{
			double charW = PanelFontSize * 96.0 / 72.0 * 0.55;
			ChartPanel cp = ChartPanel;
			double w = cp != null && cp.W > 0 ? cp.W : 1500;
			return Math.Max(48, (int)((w * 0.45 - 24) / charW));
		}

		/// <summary>Parte en palabras los renglones más largos que max (la continuación, con sangría). Solo cambia la presentación.</summary>
		private static string WrapLines(string text, int max)
		{
			if (string.IsNullOrEmpty(text) || max < 20)
				return text;
			var outLines = new List<string>();
			foreach (string raw in text.Replace("\r\n", "\n").Split('\n'))
			{
				string line = raw;
				string indent = "";
				while (line.Length + indent.Length > max)
				{
					int room = max - indent.Length;
					int cut = line.LastIndexOf(' ', Math.Min(room, line.Length - 1));
					if (cut < room / 3) cut = room;                 // sin espacio razonable: corte duro
					outLines.Add(indent + line.Substring(0, cut).TrimEnd());
					line = line.Substring(cut).TrimStart();
					indent = "  ";
				}
				outLines.Add(indent + line);
			}
			return string.Join(Environment.NewLine, outLines.ToArray());
		}

		private string Shown()
		{
			string a = Alias == null ? "" : Alias.Trim();
			return a.Length > 0 ? "'" + a + "' (" + Mask(AccountName) + ")" : Mask(AccountName);
		}

		// Nunca se muestra el identificador completo de una cuenta real: 3 primeros y 2 últimos caracteres (para distinguir varias cuentas).
		private static string Mask(string name)
		{
			if (string.IsNullOrEmpty(name)) return "?";
			if (name.StartsWith("Sim", StringComparison.OrdinalIgnoreCase) || name == "Playback101") return name;
			if (name.Length < 8) return name.Substring(0, Math.Min(2, name.Length)) + "***";
			return name.Substring(0, 3) + "***" + name.Substring(name.Length - 2);
		}

		private static string ShortHash(string s)
		{
			using (SHA256 h = SHA256.Create())
			{
				byte[] b = h.ComputeHash(Encoding.UTF8.GetBytes(s ?? ""));
				return BitConverter.ToString(b, 0, 4).Replace("-", "").ToLowerInvariant();
			}
		}
		#endregion

		#region Properties
		[TypeConverter(typeof(NinjaTrader.NinjaScript.AccountNameConverter))]
		[Display(Name = "Cuenta", Description = "Cuenta que se LEE (saldo, posiciones, stops). El indicador no opera ni cambia nada.", GroupName = "1. Cuenta y reglas", Order = 1)]
		public string AccountName { get; set; }

		[Display(Name = "Nombre corto (panel y alertas)", Description = "Opcional, para distinguir cuentas: por ejemplo 50K-A, 50K-B, 25K. No es el número de cuenta.", GroupName = "1. Cuenta y reglas", Order = 2)]
		public string Alias { get; set; }

		[Display(Name = "Plan Lucid", Description = "25K evaluación: objetivo USD 1.250, MLL 1.000, máximo 20 micros. 50K evaluación: objetivo USD 3.000, MLL 2.000, máximo 40 micros. Fondeada: escalado según ganancia al cierre (25K: 10/20 micros; 50K: 20/30/40).", GroupName = "1. Cuenta y reglas", Order = 3)]
		public LucidPlan Plan { get; set; }

		[Range(0, 100000)]
		[Display(Name = "DLL (USD, 0 = sin DLL)", Description = "Límite de pérdida diaria elegido al comprar. Lucid no publica el monto: confirmalo en tu panel de Lucid para cada cuenta.", GroupName = "1. Cuenta y reglas", Order = 4)]
		public double DailyLossLimitUsd { get; set; }

		[Range(0, 100)]
		[Display(Name = "Consistencia máx. (%)", Description = "Evaluación: 40 (o 50 con el agregado pago).", GroupName = "1. Cuenta y reglas", Order = 5)]
		public double ConsistencyPercent { get; set; }

		[Display(Name = "MLL fijado por retiro (fondeada)", Description = "Al pedir un retiro, Lucid fija el MLL en el saldo inicial + 100 (USD 25.100 / 50.100).", GroupName = "1. Cuenta y reglas", Order = 6)]
		public bool MllLockedByPayout { get; set; }

		[Range(1, 100000)]
		[Display(Name = "Riesgo por operación (USD)", Description = "Pérdida si salta el stop de la plantilla ATM: 250 en las 50K (Only50K), 125 en la 25K (Only25K). Dice si cabe otra operación y avisa si el stop abierto arriesga más (plantilla de otra cuenta).", GroupName = "2. Operación", Order = 1)]
		public double RiskPerTradeUsd { get; set; }

		[Range(1, 100000)]
		[Display(Name = "Objetivo por operación (USD)", Description = "Solo informativo (lo aplica la plantilla ATM): 350 en las 50K, 175 en la 25K.", GroupName = "2. Operación", Order = 2)]
		public double TargetPerTradeUsd { get; set; }

		[Range(0, 10000)]
		[Display(Name = "Margen deslizamiento + comisiones (USD)", Description = "Se descuenta del margen libre antes de MLL/DLL.", GroupName = "2. Operación", Order = 3)]
		public double SafetyMarginUsd { get; set; }

		[Range(0, 10000000)]
		[Display(Name = "Mayor saldo de cierre (panel Lucid)", Description = "0 = automático (saldo inicial y cierres registrados por este indicador). Si es mayor, se usa este valor.", GroupName = "3. Datos de Lucid (opcional)", Order = 1)]
		public double ManualMaxClosingBalance { get; set; }

		[Range(0, 10000000)]
		[Display(Name = "Saldo al inicio del día", Description = "0 = automático (proveedor, cierre registrado o saldo - realizado).", GroupName = "3. Datos de Lucid (opcional)", Order = 2)]
		public double ManualDayStartBalance { get; set; }

		[Range(0, 10000000)]
		[Display(Name = "Mejor día hasta ahora (USD)", Description = "Para la consistencia. 0 = solo días registrados por este indicador.", GroupName = "3. Datos de Lucid (opcional)", Order = 3)]
		public double ManualBestDayProfit { get; set; }

		[Display(Name = "Alerta sonora", Description = "Alerta de NinjaTrader (ventana Alertas + sonido) para los avisos ALTO; se repite cada 60 s como máximo.", GroupName = "4. Panel", Order = 1)]
		public bool SoundAlerts { get; set; }

		[Display(Name = "Panel", Description = "Compacto: un renglón mientras todo está en orden (sin posición, estado OK, sin errores) o mientras la cuenta está desconectada sin nada más que avisar (por ejemplo Sim101 con el Playback activo: en gris); con una posición abierta, un aviso o un error, 5 renglones (cuenta y estado, márgenes y horario, las tres preguntas) y los avisos, partidos para no pasar de media gráfica. Sin nombre en el renglón de indicadores. Completo: todo el detalle y el nombre en el renglón de indicadores. Oculto: sin panel (las alertas siguen).", GroupName = "4. Panel", Order = 0)]
		public MnqAmt.Core.MnqPanelMode InfoPanel { get; set; }

		[Display(Name = "Posición del panel", GroupName = "4. Panel", Order = 2)]
		public TextPosition PanelPosition { get; set; }

		[Range(8, 24)]
		[Display(Name = "Tamaño de fuente", GroupName = "4. Panel", Order = 3)]
		public int PanelFontSize { get; set; }
		#endregion
	}
}

#region NinjaScript generated code. Neither change nor remove.

namespace NinjaTrader.NinjaScript.Indicators
{
	public partial class Indicator : NinjaTrader.Gui.NinjaScript.IndicatorRenderBase
	{
		private MNQLucidGuard[] cacheMNQLucidGuard;
		public MNQLucidGuard MNQLucidGuard()
		{
			return MNQLucidGuard(Input);
		}

		public MNQLucidGuard MNQLucidGuard(ISeries<double> input)
		{
			if (cacheMNQLucidGuard != null)
				for (int idx = 0; idx < cacheMNQLucidGuard.Length; idx++)
					if (cacheMNQLucidGuard[idx] != null &&  cacheMNQLucidGuard[idx].EqualsInput(input))
						return cacheMNQLucidGuard[idx];
			return CacheIndicator<MNQLucidGuard>(new MNQLucidGuard(), input, ref cacheMNQLucidGuard);
		}
	}
}

namespace NinjaTrader.NinjaScript.MarketAnalyzerColumns
{
	public partial class MarketAnalyzerColumn : MarketAnalyzerColumnBase
	{
		public Indicators.MNQLucidGuard MNQLucidGuard()
		{
			return indicator.MNQLucidGuard(Input);
		}

		public Indicators.MNQLucidGuard MNQLucidGuard(ISeries<double> input )
		{
			return indicator.MNQLucidGuard(input);
		}
	}
}

namespace NinjaTrader.NinjaScript.Strategies
{
	public partial class Strategy : NinjaTrader.Gui.NinjaScript.StrategyRenderBase
	{
		public Indicators.MNQLucidGuard MNQLucidGuard()
		{
			return indicator.MNQLucidGuard(Input);
		}

		public Indicators.MNQLucidGuard MNQLucidGuard(ISeries<double> input )
		{
			return indicator.MNQLucidGuard(input);
		}
	}
}

#endregion
