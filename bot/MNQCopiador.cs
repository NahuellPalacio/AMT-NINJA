// MNQCopiador - estrategia que COPIA en la cuenta de esta instancia las operaciones manuales de una cuenta principal (NinjaTrader 8).
// Pedido del usuario del 21/12/2026: «tomar un trade y que este se replique en otra cuenta, respetando el riesgo-beneficio de esa
// cuenta», solo entre las cuentas de evaluación (la fondeada queda afuera: se opera y se cierra a mano). Una instancia por cuenta COPIA,
// en una gráfica de MNQ; la cuenta principal (la que el usuario opera a mano con el Chart Trader y sus plantillas ATM) se elige en
// «Cuenta principal» y de ella SOLO SE LEE (posición, órdenes, conexión). Las reglas están en src\CopyCore.cs (CopyEngine, CopyRules):
//   - copia una operación que la principal abre desde cero y que tiene stop: misma dirección, a mercado, con el stop y el objetivo en
//     los MISMOS PRECIOS que la principal y los contratos que entran en el riesgo de esta cuenta (hacia abajo, nunca más que la
//     proporción con la principal, ni que el máximo de la cuenta, ni que el margen al límite de pérdida con su 20 %);
//   - sigue los movimientos del stop y del objetivo de la principal; si la principal cierra (a mano, por su stop o su objetivo), a los
//     2 s cierra lo que quede de la copia: primero cancela su stop y su objetivo y recién después sale a mercado, así nunca hay una
//     salida a mercado con el stop vivo (dos salidas darían vuelta la cuenta);
//   - no copia las operaciones del bot ni de otro copiador, ni una que ya estaba abierta, ni cierres parciales ni agregados;
//   - si el usuario mueve a mano el stop o el objetivo de la COPIA, quedan donde los deja (BotOrderWatch, como el bot 0.7.0); si cierra
//     la copia a mano, el copiador cancela lo suyo y no la vuelve a abrir.
// Modos (los mismos del bot, BotMode / BotAccounts): Observar (de fábrica: NO envía ninguna orden; dice qué copiaría), OrdenesSoloSim
// (solo si la cuenta de esta instancia es Sim101 o Playback101) y OrdenesCuentaReal (solo con el alias, la autorización = últimos 4
// caracteres de ESTA cuenta y su límite de pérdida, que carga el usuario). Órdenes no administradas (IsUnmanaged): el copiador decide
// cada orden y no hay salida automática al cierre de la sesión (la decide la principal). Las órdenes están solo en la región ÓRDENES y
// cada método empieza con CanTrade ("mnq.ps1 probar" lo controla). Antes de abrir pide la llave de la cuenta (BotGate): si el bot acaba
// de abrir en esta cuenta, no copia. Registro: evidencia\copiador_<alias>_<instrumento>.csv.
// 0.1.0 — 21/12/2026, primera versión. Ensayo del 21/12 (principal Sim101, copia SimAccount1): copió una venta x5 de la principal como
// x2 a 0,6 s, siguió tres movimientos del stop y del objetivo y salió por su stop al mismo precio que la principal.
// 0.1.1 — 21/12/2026: sin avisos falsos al saltar el stop de la principal. En el ensayo, en el instante en que se ejecutó el stop de la
// principal sus órdenes ya no estaban y su posición todavía sí, y el copiador avisó con sonido «la principal quedó sin stop» y «sacó el
// objetivo». Ahora esos avisos (y los de cierre parcial y agregado) salen solo si la situación dura 2 s (src\CopyCore.cs: Lasts).

#region Using declarations
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.ComponentModel.DataAnnotations;
using System.Globalization;
using System.IO;
using System.Text;
using System.Windows.Media;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.Gui;
using NinjaTrader.Gui.Chart;
using NinjaTrader.Gui.Tools;
using NinjaTrader.NinjaScript.DrawingTools;
using MnqAmt.Core;
using MnqAmt.Bot;
using MnqAmt.Copy;
#endregion

namespace NinjaTrader.NinjaScript.Strategies
{
	public class MNQCopiador : Strategy
	{
		public const string CopierVersion = "0.1.1";
		private const string EntryName = "Copia entrada";     // CopyRules.IsForeignName reconoce el prefijo «Copia »
		private const string StopName = "Copia stop";
		private const string TargetName = "Copia objetivo";
		private const string ExitName = "Copia cierre";
		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");
		private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

		public override string DisplayName { get { return "MNQCopiador"; } }

		private CopyEngine engine;
		private CopyConfig cfg;
		private Account principal;            // la cuenta principal: solo se lee
		private bool subscribed;
		private double tickSize;
		private bool instrumentOk;
		private long lastPx;
		// La operación copiada en curso (NewTrade las reinicia).
		private Order entryOrder, stopOrder, targetOrder, exitOrder;
		private BotOrderWatch stopW, targetW;
		private string oco = string.Empty;
		private int entryFilled, exitedQty;
		private bool entryClosed, cancelSent, exitSent;
		private string lastError, lastBlocked, logPath, drawnText;
		private SimpleFont panelFont;
		private readonly string tag = Guid.NewGuid().ToString("N").Substring(0, 8);
		// Un solo copiador con órdenes por cuenta: el primero que pregunta queda como dueño hasta que termina.
		private static readonly Dictionary<string, MNQCopiador> owners = new Dictionary<string, MNQCopiador>(StringComparer.Ordinal);

		protected override void OnStateChange()
		{
			if (State == State.SetDefaults)
			{
				Description = "Copia en la cuenta de esta instancia las operaciones manuales de la «Cuenta principal» (de ella solo lee): misma dirección, mismos precios de stop y objetivo, contratos según el riesgo de esta cuenta; sigue los movimientos y el cierre de la principal; de fábrica OBSERVA (no envía órdenes). OrdenesSoloSim: solo si esta cuenta es Sim101 / Playback101. OrdenesCuentaReal: solo con el alias, la autorización y el límite de pérdida de esta cuenta.";
				Name = "MNQCopiador";
				Calculate = Calculate.OnEachTick;
				IsUnmanaged = true;
				IsExitOnSessionCloseStrategy = false;   // el cierre lo decide la principal
				EntriesPerDirection = 1;
				BarsRequiredToTrade = 0;
				StartBehavior = StartBehavior.ImmediatelySubmit;
				RealtimeErrorHandling = RealtimeErrorHandling.IgnoreAllErrors;   // un rechazo lo maneja OnOrderUpdate (cerrar la posición de la estrategia podría dar vuelta la cuenta)
				TimeInForce = TimeInForce.Gtc;
				TraceOrders = true;
				MaximumBarsLookBack = MaximumBarsLookBack.TwoHundredFiftySix;
				IsInstantiatedOnEachOptimizationIteration = true;

				RunMode = BotMode.Observar;             // de fábrica NO envía órdenes ("mnq.ps1 probar" lo controla)
				LeaderAccountName = string.Empty;
				LeaderAlias = string.Empty;
				FollowerSize = CopyAccountSize.Cuenta25K;
				RiskUsd = 125;
				LeaderRiskUsd = 250;
				AccountAlias = string.Empty;            // cuenta real: sin alias, sin autorización y sin límite de pérdida no envía nada
				AccountKey = string.Empty;
				AccountFloor = 0;
				InfoPanel = MnqPanelMode.Compacto;
				PanelPosition = TextPosition.TopRight;
				PanelFontSize = 11;
				WriteLog = true;
			}
			else if (State == State.DataLoaded)
			{
				try
				{
					MasterInstrument mi = Instrument.MasterInstrument;
					tickSize = mi.TickSize;
					instrumentOk = mi.Name == "MNQ" && Math.Abs(mi.TickSize - 0.25) < 1e-9 && Math.Abs(mi.PointValue - 2.0) < 1e-9;
					cfg = new CopyConfig
					{
						RiskUsd = RiskUsd,
						LeaderRiskUsd = LeaderRiskUsd,
						MaxQty = CopyRules.MaxMicros(FollowerSize),
						TickSize = mi.TickSize,
						TickValue = mi.TickSize * mi.PointValue
					};
					engine = new CopyEngine();
					panelFont = new SimpleFont("Consolas", PanelFontSize);
					if (WriteLog)
						logPath = Path.Combine(ResolveEvidenceDir(), "copiador_" + FileLabel() + "_" + InstrumentFileName() + ".csv");
				}
				catch (Exception ex)
				{
					lastError = "inicio: " + ex.Message;
				}
			}
			else if (State == State.Realtime)
			{
				ConnectLeader();
				CheckAtStart();
			}
			else if (State == State.Terminated)
			{
				DisconnectLeader();
				ReleaseOwner();
			}
		}

		protected override void OnBarUpdate()
		{
			if (BarsInProgress != 0)
				return;
			if (tickSize > 0 && Close[0] > 0)
				lastPx = (long)Math.Round(Close[0] / tickSize);
			if (State != State.Realtime)
				return;     // el copiador no hace nada con los datos históricos
			StepNow();
		}

		#region Cuenta
		private string AccountName()
		{
			return Account == null ? null : Account.Name;
		}

		private bool AccountAllowed()
		{
			return BotAccounts.IsAllowed(AccountName());
		}

		/// <summary>El candado de la cuenta copia para el modo elegido (el mismo del bot): null si puede enviar órdenes; si no, el motivo.</summary>
		private string AccountLock()
		{
			return BotAccounts.Lock(RunMode, AccountName(), AccountKey, AccountAlias, AccountFloor);
		}

		/// <summary>Cómo aparece la cuenta copia: las de simulación con su nombre; una real, con su alias (nunca su identificador).</summary>
		private string AccountLabel()
		{
			string a = AccountName();
			if (BotAccounts.IsAllowed(a))
				return a;
			return BotAccounts.AliasOk(AccountAlias, a) ? AccountAlias.Trim() : BotAccounts.Mask(a);
		}

		/// <summary>Cómo aparece la principal: su alias si es válido; si no, enmascarada (las de simulación, con su nombre).</summary>
		private string LeaderLabel()
		{
			if (string.IsNullOrEmpty(LeaderAccountName))
				return "(sin principal)";
			if (BotAccounts.IsAllowed(LeaderAccountName))
				return LeaderAccountName;
			return BotAccounts.AliasOk(LeaderAlias, LeaderAccountName) ? LeaderAlias.Trim() : BotAccounts.Mask(LeaderAccountName);
		}

		private string FileLabel()
		{
			string s = BotAccounts.CleanAlias(AccountLabel().Replace('*', 'x'));
			return s.Length == 0 ? "cuenta" : s;
		}

		/// <summary>True si OTRO copiador vivo con órdenes ya está en esta misma cuenta (dos copias duplicarían el riesgo).</summary>
		private bool OtherOwner()
		{
			string a = AccountName();
			if (a == null)
				return false;
			lock (owners)
			{
				MNQCopiador o;
				if (owners.TryGetValue(a, out o) && !ReferenceEquals(o, this) && o.State != State.Terminated && o.State != State.Finalized
					&& o.RunMode != BotMode.Observar)
					return true;
				owners[a] = this;
				return false;
			}
		}

		private void ReleaseOwner()
		{
			string a = AccountName();
			if (a == null)
				return;
			lock (owners)
			{
				MNQCopiador o;
				if (owners.TryGetValue(a, out o) && ReferenceEquals(o, this))
					owners.Remove(a);
			}
		}

		/// <summary>Problemas de la cuenta principal que impiden copiar: null si está bien elegida y existe.</summary>
		private string LeaderProblem()
		{
			if (string.IsNullOrEmpty(LeaderAccountName))
				return "falta elegir la cuenta principal";
			if (LeaderAccountName == AccountName())
				return "la cuenta principal es esta misma cuenta";
			if (principal == null && FindLeader() == null)
				return "la cuenta principal no está en NinjaTrader (¿conectada?)";
			return null;
		}

		/// <summary>null si puede operar; si no, por qué. Se calcula cada vez.</summary>
		private string BlockReason()
		{
			if (RunMode == BotMode.Observar)
				return "OBSERVANDO: modo Observar, no envía órdenes";
			string why = AccountLock();
			if (why != null)
				return "BLOQUEADO: " + why + "; no se envía nada";
			if (!instrumentOk)
				return "BLOQUEADO: el instrumento no es MNQ (tick 0,25, USD 2/pt)";
			string lw = LeaderProblem();
			if (lw != null)
				return "BLOQUEADO: " + lw;
			if (OtherOwner())
				return "BLOQUEADO: ya hay otro MNQCopiador con órdenes en esta cuenta; este no envía nada";
			return null;
		}

		/// <summary>True solo si el modo envía órdenes y nada lo bloquea. Lo pregunta cada método de ÓRDENES.</summary>
		private bool CanTrade(string what)
		{
			string why = BlockReason();
			if (why == null)
				return true;
			if (why != lastBlocked)
			{
				lastBlocked = why;
				Print("MNQCopiador (" + what + "): " + why);
			}
			return false;
		}

		private double AccountBalance()
		{
			try
			{
				return Account == null ? double.NaN : Account.Get(AccountItem.CashValue, Currency.UsDollar);
			}
			catch (Exception)
			{
				return double.NaN;
			}
		}

		/// <summary>Margen de esta cuenta al límite de pérdida cargado (NaN si no hay límite cargado o no se lee el saldo).</summary>
		private double RoomNow()
		{
			if (!(AccountFloor > 0))
				return double.NaN;
			double b = AccountBalance();
			return double.IsNaN(b) ? double.NaN : b - AccountFloor;
		}

		/// <summary>Antes de ABRIR una copia (nunca para una salida): null si se puede; si no, el motivo. Esta cuenta sin posición en el
		/// instrumento; en modo de cuenta real, saldo y límite con sentido (CopyRules.AccountCheck); al final, la llave de la cuenta.</summary>
		private string EntryBlock()
		{
			if (State != State.Realtime)
				return "solo en tiempo real";
			for (int i = 0; i < PositionsAccount.Length; i++)
				if (PositionsAccount[i] != null && PositionsAccount[i].MarketPosition != MarketPosition.Flat)
					return "esta cuenta ya tiene una posición en el instrumento";
			if (RunMode == BotMode.OrdenesCuentaReal)
			{
				string why = CopyRules.AccountCheck(FollowerSize, AccountBalance(), AccountFloor);
				if (why != null)
					return why;
			}
			string holder;
			if (!BotGate.TryClaim(AccountName(), "MNQCopiador " + tag, DateTime.UtcNow, out holder))
				return "otra pieza (" + holder + ") acaba de abrir una operación en esta cuenta";
			return null;
		}

		/// <summary>La posición de esta cuenta en el instrumento (solo lectura): + comprado, - vendido, 0 sin posición.</summary>
		private int AccountQty()
		{
			Position p = PositionsAccount != null && PositionsAccount.Length > 0 ? PositionsAccount[0] : null;
			if (p == null || p.MarketPosition == MarketPosition.Flat)
				return 0;
			return p.MarketPosition == MarketPosition.Long ? p.Quantity : -p.Quantity;
		}

		private void CheckAtStart()
		{
			string head = "MNQCopiador " + CopierVersion + " " + LeaderLabel() + " -> " + AccountLabel();
			if (RunMode == BotMode.Observar)
			{
				Print(head + ": modo Observar, no envía órdenes (dice qué copiaría)");
				return;
			}
			string why = BlockReason();
			if (why == null)
			{
				Log(head + ": órdenes habilitadas en " + (AccountAllowed() ? "" : (RunMode == BotMode.OrdenesCuentaReal ? "la cuenta REAL " : "")) + AccountLabel()
					+ " · riesgo " + CopyRules.Usd(RiskUsd) + " (principal " + CopyRules.Usd(LeaderRiskUsd) + ")", LogLevel.Information);
				return;
			}
			Print(head + ": " + why);
			Alert("MNQCopiador_bloqueado", Priority.High, "MNQCopiador " + why, Path.Combine(Core.Globals.InstallDir, "sounds", "Alert4.wav"), 0,
				Brushes.DarkRed, Brushes.White);
		}
		#endregion

		#region Principal (solo lectura)
		private Account FindLeader()
		{
			if (string.IsNullOrEmpty(LeaderAccountName))
				return null;
			lock (NinjaTrader.Cbi.Account.All)
				foreach (Account a in NinjaTrader.Cbi.Account.All)
					if (a.Name == LeaderAccountName)
						return a;
			return null;
		}

		/// <summary>Busca la principal y escucha sus eventos (solo para despertar al copiador enseguida; lo que hace sale de leerla).</summary>
		private void ConnectLeader()
		{
			if (subscribed || LeaderProblem() != null)
				return;
			principal = FindLeader();
			if (principal == null)
				return;
			principal.OrderUpdate += OnLeaderOrder;
			principal.PositionUpdate += OnLeaderPosition;
			principal.ExecutionUpdate += OnLeaderExecution;
			subscribed = true;
		}

		private void DisconnectLeader()
		{
			if (principal != null && subscribed)
			{
				principal.OrderUpdate -= OnLeaderOrder;
				principal.PositionUpdate -= OnLeaderPosition;
				principal.ExecutionUpdate -= OnLeaderExecution;
			}
			subscribed = false;
		}

		private void OnLeaderOrder(object sender, OrderEventArgs e) { Wake(); }
		private void OnLeaderPosition(object sender, PositionEventArgs e) { Wake(); }
		private void OnLeaderExecution(object sender, ExecutionEventArgs e) { Wake(); }

		/// <summary>Los eventos de otra cuenta llegan en otro hilo: el paso se hace en el de la estrategia (TriggerCustomEvent).</summary>
		private void Wake()
		{
			try
			{
				if (State == State.Realtime)
					TriggerCustomEvent(o => StepNow(), null);
			}
			catch (Exception ex)
			{
				lastError = "evento: " + ex.Message;
			}
		}

		private static bool IsLive(OrderState s)
		{
			switch (s)
			{
				case OrderState.Initialized:
				case OrderState.Submitted:
				case OrderState.AcceptedByRisk:
				case OrderState.Accepted:
				case OrderState.Working:
				case OrderState.TriggerPending:
				case OrderState.ChangePending:
				case OrderState.ChangeSubmitted:
				case OrderState.PartFilled:
					return true;
				default:
					return false;
			}
		}

		/// <summary>Lo que se ve de la principal en el instrumento de la gráfica: posición, precio promedio, stops y objetivos vivos del
		/// lado de la salida (por precio distinto) y si hay órdenes del bot o de otro copiador.</summary>
		private CopyLeaderView ReadLeader()
		{
			CopyLeaderView v = new CopyLeaderView();
			if (principal == null)
				ConnectLeader();
			if (principal == null)
			{
				v.Problem = LeaderProblem() ?? "cuenta principal no encontrada";
				return v;
			}
			if (principal.ConnectionStatus != ConnectionStatus.Connected)
			{
				v.Problem = "principal desconectada";
				return v;
			}
			string inst = Instrument.FullName;
			lock (principal.Positions)
				foreach (Position p in principal.Positions)
					if (p.Instrument.FullName == inst && p.MarketPosition != MarketPosition.Flat && p.Quantity > 0)
					{
						v.Qty = p.MarketPosition == MarketPosition.Long ? p.Quantity : -p.Quantity;
						v.AvgTicks = (long)Math.Round(p.AveragePrice / tickSize);
					}
			int dir = Math.Sign(v.Qty);
			HashSet<long> stops = new HashSet<long>(), targets = new HashSet<long>();
			lock (principal.Orders)
				foreach (Order o in principal.Orders)
				{
					if (o.Instrument.FullName != inst || !IsLive(o.OrderState))
						continue;
					if (CopyRules.IsForeignName(o.Name))
						v.Foreign = true;
					if (dir == 0)
						continue;
					bool sells = o.OrderAction == OrderAction.Sell || o.OrderAction == OrderAction.SellShort;
					if (dir > 0 ? !sells : sells)
						continue;   // solo el lado de la salida
					if (o.OrderType == OrderType.StopMarket || o.OrderType == OrderType.StopLimit)
						stops.Add((long)Math.Round(o.StopPrice / tickSize));
					else if (o.OrderType == OrderType.Limit)
						targets.Add((long)Math.Round(o.LimitPrice / tickSize));
				}
			v.Stops = stops.Count;
			foreach (long s in stops) v.StopTicks = s;
			v.Targets = targets.Count;
			foreach (long t in targets) v.TargetTicks = t;
			v.Known = true;
			return v;
		}
		#endregion

		#region Decisiones (sin órdenes: deciden y llaman a ÓRDENES)
		/// <summary>Un paso del copiador: lee la principal y esta cuenta, el núcleo decide, y se abren / mantienen / cierran las órdenes.</summary>
		private void StepNow()
		{
			if (engine == null || State != State.Realtime)
				return;
			try
			{
				CopyLeaderView l = ReadLeader();
				int fq = AccountQty();
				CopySizing s;
				if (engine.Step(DateTime.UtcNow, l, fq, lastPx, RoomNow(), cfg, out s))
					StartCopy(s);
				DriveExits(fq);
				FlushNotes();
				DrawPanel();
			}
			catch (Exception ex)
			{
				lastError = ex.Message;
			}
		}

		/// <summary>El núcleo pidió abrir la copia: en Observar solo se anota; con órdenes, el candado, la protección de entrada y la llave.</summary>
		private void StartCopy(CopySizing s)
		{
			string entryWhy;
			if (RunMode == BotMode.Observar)
				engine.EntryResult(0, "modo Observar, no se envió nada (copiaría " + CopyRules.Side(engine.Dir) + " x" + s.Qty + ")", false);
			else if (!CanTrade("entrada"))
				engine.EntryResult(0, BlockReason() ?? "bloqueado");
			else if ((entryWhy = EntryBlock()) != null) engine.EntryResult(0, "no abre: " + entryWhy);
			else
			{
				NewTrade();
				SendEntry(engine.Dir, s.Qty);
				if (entryOrder == null && !entryClosed)
					engine.EntryResult(0, "NinjaTrader no devolvió la orden de entrada");
			}
		}

		private void NewTrade()
		{
			entryOrder = stopOrder = targetOrder = exitOrder = null;
			stopW = new BotOrderWatch();
			targetW = new BotOrderWatch();
			oco = "COPIA_" + Guid.NewGuid().ToString("N").Substring(0, 12);
			entryFilled = exitedQty = 0;
			entryClosed = cancelSent = exitSent = false;
		}

		private bool ExitsLive()
		{
			return (stopOrder != null && stopW != null && !stopW.Done) || (targetOrder != null && targetW != null && !targetW.Done);
		}

		/// <summary>
		/// Con la copia abierta (o ejecutándose): el stop y el objetivo en los precios que pide el núcleo, salvo que el usuario los haya
		/// movido a mano en esta cuenta (BotExits.NeedsSend), con la cantidad de lo que queda (nunca más que la posición de la cuenta).
		/// Cerrando: primero cancela el stop y el objetivo; cuando ya no están vivos, si la cuenta sigue en posición, sale a mercado por lo
		/// que tiene (BotExits.SafeExitQty). Terminada la copia: un stop u objetivo que quede vivo se cancela (abriría una posición nueva).
		/// </summary>
		private void DriveExits(int fq)
		{
			if (RunMode == BotMode.Observar || stopW == null)
				return;
			CopyState st = engine.State;
			int left = entryFilled - exitedQty;
			if ((st == CopyState.Open || st == CopyState.Entering) && left > 0)
			{
				int qty = BotExits.ProtectQty(engine.Dir, left, fq);
				long px;
				if (engine.Stop > 0 && BotExits.NeedsSend(stopW, engine.Stop, qty, out px))
					PlaceStop(px, qty);
				if (engine.Target > 0 && BotExits.NeedsSend(targetW, engine.Target, qty, out px))
					PlaceTarget(px, qty);
				return;
			}
			if (st == CopyState.Closing && engine.WantFlat)
			{
				if (ExitsLive())
				{
					if (!cancelSent) { cancelSent = true; CancelExits(); }
					return;
				}
				if (!exitSent)
				{
					int q = BotExits.SafeExitQty(engine.Dir, left, fq);
					if (q > 0) { exitSent = true; ExitMarket(q); }
				}
				return;
			}
			if (st != CopyState.Entering && st != CopyState.Open && st != CopyState.Closing && ExitsLive() && !cancelSent)
			{
				cancelSent = true;
				CancelExits();
			}
		}
		#endregion

		#region ÓRDENES (único lugar con órdenes; cada método empieza con CanTrade)
		/// <summary>Entrada de la copia a mercado (órdenes no administradas: el copiador decide cada orden).</summary>
		private void SendEntry(int dir, int qty)
		{
			if (!CanTrade("entrada")) return;
			entryOrder = SubmitOrderUnmanaged(0, dir > 0 ? OrderAction.Buy : OrderAction.SellShort, OrderType.Market, qty, 0, 0, string.Empty, EntryName);
		}

		/// <summary>Coloca o mueve el stop de la copia. El pedido se anota ANTES de enviarlo (NinjaTrader informa dentro del llamado).
		/// El stop y el objetivo comparten un OCO: si se ejecuta uno, NinjaTrader cancela el otro.</summary>
		private void PlaceStop(long px, int qty)
		{
			if (!CanTrade("stop")) return;
			stopW.Request(px, qty);
			if (stopOrder == null)
				stopOrder = SubmitOrderUnmanaged(0, engine.Dir > 0 ? OrderAction.Sell : OrderAction.BuyToCover, OrderType.StopMarket, qty, 0, px * tickSize, oco, StopName);
			else
				ChangeOrder(stopOrder, qty, 0, px * tickSize);
		}

		/// <summary>Coloca o mueve el objetivo de la copia (orden límite, mismo OCO que el stop).</summary>
		private void PlaceTarget(long px, int qty)
		{
			if (!CanTrade("objetivo")) return;
			targetW.Request(px, qty);
			if (targetOrder == null)
				targetOrder = SubmitOrderUnmanaged(0, engine.Dir > 0 ? OrderAction.Sell : OrderAction.BuyToCover, OrderType.Limit, qty, px * tickSize, 0, oco, TargetName);
			else
				ChangeOrder(targetOrder, qty, px * tickSize, 0);
		}

		/// <summary>Cancela lo que quede vivo del stop y del objetivo de la copia (la cancelación se anota antes: no es del usuario).</summary>
		private void CancelExits()
		{
			if (!CanTrade("cancelar el stop y el objetivo")) return;
			if (stopOrder != null && !stopW.Done) { stopW.RequestCancel(); CancelOrder(stopOrder); }
			if (targetOrder != null && !targetW.Done) { targetW.RequestCancel(); CancelOrder(targetOrder); }
		}

		/// <summary>Cierre espejo a mercado, solo con el stop y el objetivo ya cancelados y por lo que la cuenta tiene (DriveExits).</summary>
		private void ExitMarket(int qty)
		{
			if (!CanTrade("cierre")) return;
			exitOrder = SubmitOrderUnmanaged(0, engine.Dir > 0 ? OrderAction.Sell : OrderAction.BuyToCover, OrderType.Market, qty, 0, 0, string.Empty, ExitName);
		}
		#endregion // ÓRDENES

		#region Eventos de órdenes (registran y avisan; las decisiones salen del próximo paso)
		protected override void OnOrderUpdate(Order order, double limitPrice, double stopPrice, int quantity, int filled, double averageFillPrice,
			OrderState orderState, DateTime time, ErrorCode error, string nativeError)
		{
			try
			{
				if (order == null || engine == null)
					return;
				string n = order.Name ?? string.Empty;
				if (n == EntryName)
				{
					entryOrder = order;
					if (!entryClosed && (orderState == OrderState.Filled || orderState == OrderState.Cancelled || orderState == OrderState.Rejected))
					{
						entryClosed = true;
						engine.EntryResult(filled, orderState == OrderState.Filled ? string.Empty
							: (orderState == OrderState.Rejected ? "rechazada: " + error + " " + nativeError : "cancelada"));
					}
				}
				else if (n == StopName || n == TargetName)
				{
					bool isStop = n == StopName;
					if (isStop) stopOrder = order; else targetOrder = order;
					BotOrderWatch w = isStop ? stopW : targetW;
					if (w == null)
						return;
					BotOrderState st = MapState(orderState);
					double price = isStop ? stopPrice : limitPrice;
					long px = price > 0 ? (long)Math.Round(price / tickSize) : (w.HasLive ? w.Live : w.Requested);
					long asked = 0;
					if (st == BotOrderState.Pending)
					{
						double a = isStop ? order.StopPriceChanged : order.LimitPriceChanged;
						if (a > 0) asked = (long)Math.Round(a / tickSize);
					}
					BotOrderNews news = w.Update(st, px, Math.Max(0, quantity - filled), asked);
					if (news == BotOrderNews.ManualChange)
						Note(false, (isStop ? "stop" : "objetivo") + " de la copia movido a mano: queda ahí y ya no sigue a la principal");
					else if (news == BotOrderNews.ManualCancel && isStop && engine.State == CopyState.Open)
						Note(true, "cancelaste el stop de la copia y la posición sigue abierta SIN stop: poné uno o cerrala");
					if (orderState == OrderState.Rejected)
					{
						string why = (error + " " + nativeError).Trim();
						if (isStop)
							engine.ForceFlat(DateTime.UtcNow, "el stop de la copia fue rechazado (" + why + "): se cierra la copia a mercado");
						else
							Note(true, "el objetivo de la copia fue rechazado (" + why + "): la copia sigue con su stop");
					}
				}
				else if (n == ExitName && orderState == OrderState.Rejected)
					Note(true, "el cierre de la copia fue rechazado (" + error + " " + nativeError + "): cerrala a mano");
			}
			catch (Exception ex)
			{
				lastError = "orden: " + ex.Message;
			}
		}

		protected override void OnExecutionUpdate(Execution execution, string executionId, double price, int quantity, MarketPosition marketPosition,
			string orderId, DateTime time)
		{
			try
			{
				if (execution == null || execution.Order == null)
					return;
				string n = execution.Order.Name ?? string.Empty;
				if (n == EntryName)
				{
					entryFilled += quantity;
					WriteLine("ejecución", "entrada x" + quantity + " a " + price.ToString("#,##0.00", Ar));
				}
				else if (n == StopName || n == TargetName || n == ExitName)
				{
					exitedQty += quantity;
					WriteLine("ejecución", (n == StopName ? "stop" : n == TargetName ? "objetivo" : "cierre espejo") + " x" + quantity + " a " + price.ToString("#,##0.00", Ar));
				}
			}
			catch (Exception ex)
			{
				lastError = "ejecución: " + ex.Message;
			}
		}

		private static BotOrderState MapState(OrderState s)
		{
			switch (s)
			{
				case OrderState.Initialized:
				case OrderState.Submitted:
				case OrderState.ChangePending:
				case OrderState.ChangeSubmitted:
					return BotOrderState.Pending;
				case OrderState.Accepted:
				case OrderState.Working:
				case OrderState.TriggerPending:
					return BotOrderState.Live;
				case OrderState.PartFilled: return BotOrderState.PartFilled;
				case OrderState.Filled: return BotOrderState.Filled;
				case OrderState.Cancelled: return BotOrderState.Cancelled;
				case OrderState.Rejected: return BotOrderState.Rejected;
				default: return BotOrderState.Other;
			}
		}
		#endregion

		#region Avisos, panel y registro
		private void FlushNotes()
		{
			foreach (CopyNote n in engine.TakeNotes())
				Note(n.Warn, n.Text);
		}

		private void Note(bool warn, string text)
		{
			string msg = "MNQCopiador " + LeaderLabel() + " -> " + AccountLabel() + ": " + text;
			Print(msg);
			WriteLine(warn ? "AVISO" : "info", text);
			if (warn && State == State.Realtime)
				Alert("MNQCopiador_aviso", Priority.High, msg, Path.Combine(Core.Globals.InstallDir, "sounds", "Alert4.wav"), 0, Brushes.DarkOrange, Brushes.Black);
		}

		private string ModeText()
		{
			if (RunMode == BotMode.Observar)
				return "OBSERVA (sin órdenes)";
			if (RunMode == BotMode.OrdenesSoloSim)
				return "SIM";
			return AccountAllowed() ? "ENSAYO" : "REAL";
		}

		private string StateText()
		{
			switch (engine.State)
			{
				case CopyState.Idle: return "esperando a la principal";
				case CopyState.WaitingStop: return "la principal abrió: esperando su stop";
				case CopyState.Entering: return "abriendo la copia";
				case CopyState.Open:
					return "COPIA " + CopyRules.Side(engine.Dir) + " x" + engine.Qty + " · stop " + (engine.Stop > 0 ? CopyRules.Price(engine.Stop, cfg) : "-")
						+ " · objetivo " + (engine.Target > 0 ? CopyRules.Price(engine.Target, cfg) : "-");
				case CopyState.Closing: return "cerrando la copia";
				default: return "esta operación de la principal no se copia";
			}
		}

		private void DrawPanel()
		{
			if (InfoPanel == MnqPanelMode.Oculto || engine == null)
				return;
			string why = RunMode == BotMode.Observar ? null : BlockReason();
			string head = "COPIA " + LeaderLabel() + " -> " + AccountLabel() + " · " + ModeText();
			string text = why != null ? head + " · " + why : head + " · " + StateText();
			string last = engine.LastText ?? string.Empty;
			if (InfoPanel == MnqPanelMode.Compacto && last.Length > 90)
				last = last.Substring(0, 87) + "...";
			if (last.Length > 0)
				text += "\n" + last;
			if (InfoPanel == MnqPanelMode.Completo)
				text += "\nv" + CopierVersion + " · riesgo " + CopyRules.Usd(RiskUsd) + " (principal " + CopyRules.Usd(LeaderRiskUsd) + ") · máximo "
					+ cfg.MaxQty + " MNQ · copias " + engine.Copies + (AccountFloor > 0 ? " · límite " + AccountFloor.ToString("#,##0", Ar) : "");
			if (lastError != null)
				text += "\nerror: " + lastError;
			if (text == drawnText)
				return;
			drawnText = text;
			Draw.TextFixed(this, "MNQCopiador_panel", text, PanelPosition, Brushes.White, panelFont, Brushes.Transparent, Brushes.Black, 75);
		}

		private string ResolveEvidenceDir()
		{
			string defaultDir = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", "captures");
			string configPath = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", CaptureFolder.ConfigFileName);
			string configText = File.Exists(configPath) ? File.ReadAllText(configPath) : null;
			string origin;
			string dir = CaptureFolder.Resolve(configText, defaultDir, Directory.Exists, out origin);
			Directory.CreateDirectory(dir);
			return dir;
		}

		private string InstrumentFileName()
		{
			string inst = Instrument.FullName.Replace(' ', '_').Replace('#', 'X');
			foreach (char c in Path.GetInvalidFileNameChars())
				inst = inst.Replace(c, '_');
			return inst;
		}

		/// <summary>Una fila por aviso o ejecución (se agrega al final; la cuenta, siempre con su alias o enmascarada).</summary>
		private void WriteLine(string kind, string text)
		{
			if (logPath == null)
				return;
			try
			{
				bool header = !File.Exists(logPath);
				string row = string.Join(",", new[]
				{
					DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss", Inv), CopierVersion, ModeText(), Csv(LeaderLabel()), Csv(AccountLabel()),
					engine == null ? "" : engine.State.ToString(), kind, Csv(text)
				}) + "\r\n";
				File.AppendAllText(logPath, (header ? "hora_pc,version,modo,principal,copia,estado,tipo,texto\r\n" : "") + row, new UTF8Encoding(false));
			}
			catch (Exception ex)
			{
				lastError = "registro: " + ex.Message;
			}
		}

		private static string Csv(string s)
		{
			s = s ?? "";
			return s.IndexOfAny(new[] { ',', '"', '\n', '\r' }) >= 0 ? "\"" + s.Replace("\"", "\"\"").Replace('\r', ' ').Replace('\n', ' ') + "\"" : s;
		}
		#endregion

		#region Properties
		[Display(Name = "Modo", Description = "Observar (de fábrica): NO envía ninguna orden; dice qué copiaría. OrdenesSoloSim: copia, únicamente si la cuenta de esta instancia es Sim101 o Playback101 (la principal puede ser cualquiera: solo se lee). OrdenesCuentaReal: copia en la cuenta de esta instancia, solo si completaste el grupo «4. Cuenta real»; en Sim101 / Playback101 es un ensayo.", GroupName = "1. Copiador", Order = 0)]
		public BotMode RunMode { get; set; }

		[TypeConverter(typeof(NinjaTrader.NinjaScript.AccountNameConverter))]
		[Display(Name = "Cuenta principal", Description = "La cuenta que operás a mano (Chart Trader y plantillas ATM). De ella SOLO SE LEE la posición, las órdenes y la conexión; no se le envía nada. Tiene que ser otra cuenta que la de esta instancia.", GroupName = "1. Copiador", Order = 1)]
		public string LeaderAccountName { get; set; }

		[Display(Name = "Alias de la principal", Description = "Opcional: el nombre corto de la principal en el panel y el registro, por ejemplo 50K-A. No escribas el identificador de la cuenta.", GroupName = "1. Copiador", Order = 2)]
		public string LeaderAlias { get; set; }

		[Display(Name = "Tamaño de esta cuenta", Description = "Cuenta25K: máximo 20 MNQ y MLL 1.000 para los controles. Cuenta50K: máximo 40 MNQ, MLL 2.000 y no copia con saldo menor a 40.000.", GroupName = "1. Copiador", Order = 3)]
		public CopyAccountSize FollowerSize { get; set; }

		[Range(1, 5000)]
		[Display(Name = "Riesgo por operación de esta cuenta (USD)", Description = "Lo máximo que puede perder la copia si salta el stop (en los precios de la principal). 125 para una 25K, 250 para una 50K (tus plantillas Only25K / Only50K). Los contratos se redondean hacia abajo.", GroupName = "1. Copiador", Order = 4)]
		public double RiskUsd { get; set; }

		[Range(1, 5000)]
		[Display(Name = "Riesgo por operación de la principal (USD)", Description = "El de la cuenta principal (250 si es una 50K con Only50K, 125 si es una 25K). La copia nunca lleva más contratos que la proporción: contratos de la principal x riesgo de esta cuenta / este número.", GroupName = "1. Copiador", Order = 5)]
		public double LeaderRiskUsd { get; set; }

		[Display(Name = "Panel", Description = "Compacto: dos renglones (estado y último aviso). Completo: además versión, riesgo y copias. Oculto: sin panel.", GroupName = "2. Gráfica", Order = 0)]
		public MnqPanelMode InfoPanel { get; set; }

		[Display(Name = "Posición del panel", GroupName = "2. Gráfica", Order = 1)]
		public TextPosition PanelPosition { get; set; }

		[Range(8, 24)]
		[Display(Name = "Tamaño de fuente", GroupName = "2. Gráfica", Order = 2)]
		public int PanelFontSize { get; set; }

		[Display(Name = "Registrar en evidencia", Description = "copiador_<alias>_<instrumento>.csv en la carpeta de capturas: cada aviso y cada ejecución de la copia.", GroupName = "3. Registro", Order = 0)]
		public bool WriteLog { get; set; }

		[Display(Name = "Alias de la cuenta", Description = "Solo para OrdenesCuentaReal. El nombre corto de ESTA cuenta (la copia) en el panel y en el registro, por ejemplo 25K-B: 2 a 16 letras, números o guiones. No escribas el identificador de la cuenta.", GroupName = "4. Cuenta real", Order = 0)]
		public string AccountAlias { get; set; }

		[Display(Name = "Autorizo esta cuenta (últimos 4)", Description = "Solo para OrdenesCuentaReal. Los últimos 4 caracteres del nombre de la cuenta de ESTA instancia: es tu autorización para que el copiador envíe órdenes en ESA cuenta. Si no coincide, no envía nada. En Sim101 / Playback101 no hace falta (ensayo).", GroupName = "4. Cuenta real", Order = 1)]
		public string AccountKey { get; set; }

		[Range(0, 10000000)]
		[Display(Name = "Límite de pérdida de la cuenta (MLL, USD)", Description = "Solo para OrdenesCuentaReal. El saldo en el que ESTA cuenta se pierde (el MLL que muestra Lucid; no la distancia). La copia nunca arriesga más que el margen (saldo - límite) / 1,2. Actualizalo cuando Lucid lo suba.", GroupName = "4. Cuenta real", Order = 2)]
		public double AccountFloor { get; set; }
		#endregion
	}
}
