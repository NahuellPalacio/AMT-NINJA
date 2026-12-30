// MNQBotH2 - estrategia del setup H2-v1 (NinjaTrader 8). De fábrica está en modo OBSERVAR: NO envía ninguna orden; simula la orden
// del plan con las reglas del backtest (src\BotCore.cs: BotShadow) y suma el resultado en una 50K de evaluación simulada desde 50.000
// (BotLucidSim): en la gráfica muestra cuánto habría ganado y en cuántos días. Solo con Modo = OrdenesSoloSim envía órdenes, y
// únicamente en Sim101 o Playback101 (BotAccounts): con cualquier otra cuenta no envía nada, lo avisa y lo registra. Las órdenes
// están solo en la región ÓRDENES y cada método de esa región empieza preguntando CanTrade ("mnq.ps1 probar" lo controla).
// Señal: la misma de MNQH2 y del backtest (src\H2Core.cs = tools/setups.py), con el mismo armado de días: perfil RTH del día
// anterior y escala U con una serie de 1 tick. Gestión: la plantilla del plan elegido (src\BotCore.cs = tools/backtest_lucid.py):
// en la aceptación, orden límite en el borde del valor hasta las 15:30 ET con el stop y el objetivo de la plantilla; al 50 % del
// objetivo el stop pasa a entrada + 1 tick y sigue de a 4 ticks; salida por tiempo 15:55 ET; red de seguridad 16:40 ET;
// una orden por día. Registra evidencia\bot_h2_senales_<instrumento>.csv (columnas de h2_grafica, para h2_cruce.py --grafica)
// y evidencia\bot_h2_operaciones_<OBSERVAR|cuenta>_<instrumento>.csv (para tools/bot_contraste.py).
// 0.3.0 — E2S-v1 SOLO en modo Observar (candidato de CAND-v1, sin ninguna orden): ruptura por 1 tick del máximo o del mínimo RTH
// de ayer antes de las 15:30 ET, a favor, a mercado con 1 tick de deslizamiento (src\BotCore.cs: BotE2Day = tools/candidatos.py);
// plantilla por estructura (2U + 2 ticks) y la misma gestión. Se suma con H2 en la 50K simulada (día = suma; lo peor = suma).
// 0.4.0 — E2S también con órdenes, SOLO en Sim101 / Playback101 (el mismo candado CanTrade): entrada A MERCADO en el momento de
// la ruptura (SendMarketEntry, en la región ÓRDENES), stop y objetivo de la plantilla, misma gestión. Una posición a la vez: si
// H2 tiene una orden o una posición abierta, E2S no opera ese día, y al revés (queda anotado OCUPADO).
// 0.5.0 — «Operar H2» (de fábrica NO; decisión del usuario del 03/12: la base es E2S y H2 queda observando, porque H2 no se confirmó
// en el contrato ciego y es la pieza que quema la 50K en el backtest). Con «Operar H2» en No, H2 se sigue simulando y registrando
// aparte (BotShadow, sin órdenes en ningún modo): no envía órdenes, no suma en la 50K simulada y no ocupa el lugar de E2S.
// 0.6.0 — UN BOT POR CUENTA (pedido del usuario del 04/12). Plan 125/175 para las cuentas de 25K (Only25K x1/x2/x5; la cuenta
// simulada pasa a ser la 25K). Modo OrdenesCuentaReal: órdenes en la cuenta de ESA instancia, solo si el usuario cargó a mano en
// esa instancia la autorización (los últimos 4 caracteres de esa cuenta), un alias y el límite de pérdida de la cuenta
// (BotAccounts.Lock); de fábrica todo eso está vacío y el modo sigue siendo Observar. En Sim101 / Playback101 ese modo es un
// ensayo (mismas protecciones, sin autorización). Antes de ABRIR una operación (nunca frena una salida): la cuenta tiene que
// estar sin posición en el instrumento y, en OrdenesCuentaReal, el margen al límite de pérdida tiene que cubrir el riesgo del
// plan + 20 % (BotAccounts.EntryLock): el bot no abre una operación cuyo stop pueda llegar a ese límite. Una sola instancia con
// órdenes por cuenta. La cuenta real aparece siempre con su alias (panel, registro y nombre del archivo), nunca con su identificador.
// 0.7.0 — EL STOP SE PUEDE MOVER A MANO (pedido del usuario del 08/12: «que tome la operativa pero que nos deje modificar el
// stop»). Hasta la 0.6.0 el stop y el objetivo eran los métodos Set de NinjaTrader: los vuelve a poner en el precio del bot en
// cada barra, y con la serie de 1 tick eso es cada tick (el 08/12 el usuario movió el stop dos veces, Tradovate lo aceptó y
// volvió al precio del bot; además hubo miles de pedidos internos de cambio). Ahora son órdenes de salida propias del bot (stop
// a mercado y límite, vivas hasta cancelarlas, en la región ÓRDENES), colocadas con la ejecución de la entrada. El bot
// las cambia solo si el precio de su regla es otro y no hay un pedido en curso (BotExits.NeedsSend). Si el usuario mueve el
// stop o el objetivo, el bot lo detecta (BotOrderWatch) y deja ese precio por el resto de la operación (no lo vuelve a mover;
// solo ajusta la cantidad a la posición); las salidas de las 15:55 y 16:40 siguen. Si el usuario cancela el stop y la cuenta
// sigue en posición, a los 2 s avisa fuerte y el panel dice CANCELADO; no lo repone (el bot no ve un stop que el usuario haya
// puesto aparte y dos stops darían vuelta la cuenta). Si el usuario cierra la posición a mano, el bot cancela lo suyo, lo
// registra (CERRADA_MANUAL) y se apaga: para NinjaTrader la estrategia sigue en posición y al cierre de la sesión mandaría una
// salida que dejaría la cuenta al revés. Ni el stop, ni el objetivo, ni una salida del bot cubren más de lo que la cuenta tiene.
// 0.8.0 — PLAN QUE CAMBIA SEGÚN EL MARGEN (pedido del usuario del 08/12 para remontar la 50K-Warning: 387 de margen, meta 50.900).
// Plan P125_175_a_250_350: en cada señal, 125/175 si el margen de la cuenta (saldo - límite de pérdida cargado) es menor que
// «Margen para pasar a 250/350» (600 de fábrica) y 250/350 si llega (BotPlans.Effective). Si una pérdida lo baja del umbral, la
// señal siguiente vuelve a 125/175. Las protecciones son las de siempre con los montos del momento (BotAccounts.EntryLock). Sin
// margen conocido (Observar usa la 50K simulada; el recorrido histórico con órdenes no tiene margen) usa 125/175. Cada fila del
// registro lleva el plan con el que se operó. Lectura REMONTAR-v0 (tools/remontar_50k.py): desde 387 de margen, llegar a 50.900
// en el 49 % de los arranques contra 41 % con 125/175 fijo y 17 % con 250/350 fijo; ninguno se quema con la protección.
// 0.8.1 — AL APAGARSE CANCELA SU ORDEN DE ENTRADA PENDIENTE (pedido del usuario del 10/12). El 09/12 la 50K-Warning se deshabilitó
// con la orden límite de H2 (viva hasta cancelarla) en el mercado; la opción de NinjaTrader «cancelar órdenes de entrada al
// deshabilitar» estaba apagada, la orden quedó viva y se ejecutó 25 minutos después sin stop (el bot apagado no lo pone). Ahora,
// al pasar a Terminated (deshabilitar, quitar, recargar NinjaScript, cerrar NinjaTrader), si la estrategia llegó a tiempo real y
// una orden de entrada suya sigue enviada, viva o ejecutándose en parte (BotExits.EntryLeftAtStop), pide cancelarla a la cuenta
// (Cancel de la cuenta con ESA orden: es lo único que el bot hace sobre la cuenta, y solo desde la región ÓRDENES detrás de CanTrade),
// lo anota en el registro (CANCELADA_AL_APAGAR si no se había ejecutado nada) y lo avisa. El stop y el objetivo de una posición
// abierta NO se tocan: quedan protegiéndola, como hasta ahora.
// 0.9.0 — LA SESIÓN DE NOCHE (pedido del usuario del 11/12 después de E2S-ASIA-v1 y E2S-ASIA-SEG-v1). «Operar la noche (Asia)», de
// fábrica en NO: con Sí, la misma regla E2S entre las 21:00 y las 03:00 hora argentina (domingo a jueves) con el máximo y el mínimo de
// la RTH que acaba de terminar y su U (src\BotCore.cs: BotNight + BotE2Day): entradas hasta las 02:30, salida por tiempo 02:55, red
// de seguridad 03:05, una operación por noche. Es la regla PRINCIPAL del estudio, no la variante con stops a la escala de la noche.
// Usa exactamente el mismo camino que E2S de día: en modo Observar se simula y suma en la cuenta simulada (en la fecha operativa
// siguiente, que es el día de la cuenta); con órdenes, entrada a mercado detrás de CanTrade y de EntryBlock (candado de la cuenta,
// cuenta sin posición, margen al límite de pérdida), stop y objetivo propios movibles a mano, una posición a la vez. La gráfica
// tiene que tener el horario completo (ETH): con un horario solo RTH no llegan precios de noche y no opera.
// 0.9.1 — E2S EL PRIMER DÍA DEL CONTRATO (pedido del usuario del 14/12, primer día del MNQ 03-27: el bot no operó la ruptura del
// máximo de ayer porque el viernes era de antes del rollover). Ese día, y la noche anterior, la referencia de E2S es la RTH del día
// hábil anterior de ESTE contrato (src\BotCore.cs: BotRollover.E2RefOk). Los días anteriores al rollover siguen sin ser evaluables
// y H2 no cambia. Ficha E2S-ROLL-v1 (evidencia\e2s_rollover_ficha.md): 14 días del rollover con datos, 7 señales, SIN ALARMA.
// 0.10.0 — PLAN 125/1000 PARA LA LUCIDPRO 25K (pedido del usuario del 15/12: «una cuenta PRO de 25K ... riesgo de 125_1000 bien
// agresiva»). Plan P125_1000 (número 4, al final): pierde 125 / gana 1.000 con las mismas cantidades que 125/175 (Pro25K x1/x2/x5),
// así que entra en las mismas señales y cambia solo la salida; el stop se mueve con la misma regla (al 50 % del objetivo = +500 USD).
// En Observar suma en una LucidPro 25K simulada (objetivo 1.250, MLL 1.000 por cierre, SIN DLL, SIN consistencia: BotLucidSim.
// EvalPro25K). Protecciones de entrada iguales a 125/175 (margen 150). Lectura PRO25-v0 (evidencia\pro25k_ficha.md, descriptiva).
// 0.11.0 — PLAN 200/450 PARA LA 50K (pedido del usuario del 16/12: «200 stop y take profit 450 ... para la de 50k»). Plan P200_450
// (número 5, al final): pierde 200 / gana 450 con P200 x1/x2/x4/x8 (la regla de PASE-v1: x4 y x8 con el stop a la distancia de x5 y
// x10 del 250/350, más dos), así que toma todas las señales del 250/350 y además las de 251 a 400 ticks con x1; el stop se mueve con
// la misma regla (al 50 % del objetivo). En Observar suma en la 50K simulada (BotLucidSim.Eval50K). Protecciones de entrada de 50K:
// margen 240 (200 + 20 %), no abre con saldo menor a 40.000. Lectura P200-v0 (evidencia\p200_ficha.md, descriptiva).
// 0.12.0 — LA LLAVE DE ENTRADA COMPARTIDA CON EL COPIADOR (21/12, junto con MNQCopiador 0.1.0: el usuario copia sus operaciones manuales
// de una cuenta principal a las otras cuentas de evaluación). El bot y el copiador pueden estar en la misma cuenta; los dos abren solo
// con la cuenta sin posición, pero si deciden en el mismo instante los dos la verían sin posición. Antes de abrir, el bot pide la llave
// de la cuenta (src\BotCore.cs: BotGate): si el copiador la pidió hace menos de 10 s, no abre (BLOQUEADA, con el motivo). Es lo único que
// cambia: ni las señales, ni el stop que sigue (el trailing del bot queda igual), ni las salidas.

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
using MnqAmt.H1;
using MnqAmt.H2;
using MnqAmt.Bot;
#endregion

namespace NinjaTrader.NinjaScript.Strategies
{
	public class MNQBotH2 : Strategy
	{
		public const string H2Version = "H2-v1";
		public const string BotVersion = "0.12.0";
		private const string StopName = "Stop bot";          // órdenes de salida propias (0.7.0): se pueden mover a mano
		private const string TargetName = "Objetivo bot";
		private const string TimeExitName = "H2_tiempo_1555";
		private const string FlatExitName = "H2_red_1640";
		private const string NightTimeExitName = "N_tiempo_0255";   // 0.9.0: las salidas por hora de la noche (hora argentina)
		private const string NightFlatExitName = "N_red_0305";
		private const int ObserveSlipTicks = 1;   // como el backtest: 1 tick en stops y en la salida por tiempo
		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");
		private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

		public override string DisplayName { get { return "MNQBotH2"; } }

		// Armado de días: igual que MNQH2 (perfil RTH, rangos de 1 minuto para U, minutos para H2Day).
		private sealed class DayData
		{
			public DateTime TradeDate;
			public readonly MnqAmt.Core.VolumeProfile Rth = new MnqAmt.Core.VolumeProfile();
			public readonly List<long> Ranges = new List<long>();
			public readonly H1MinuteAggregator Agg = new H1MinuteAggregator();
			public DateTime FirstNy = DateTime.MaxValue, LastNy = DateTime.MinValue;
			public bool Done, StartOk;
			public int LastFedMinute = -1;
			public H2Day H2;
			public bool Tried;
			public double U = double.NaN;
			public string RefDate = "", RefNote = "";
			public bool BuyAcceptHandled, SellAcceptHandled, SignalLogged;
			public string BuyTpl = "", SellTpl = "";
			public BotE2Day E2;               // modo Observar con E2S: detector del día (null si el día no es evaluable)
			public bool E2Tried;
		}

		// 0.9.0: una noche (franja 21:00-03:00 hora argentina). E2 = null si la noche no es evaluable (Note dice por qué).
		private sealed class NightData
		{
			public DateTime Night, TradeDate;
			public int FirstSecond;
			public BotE2Day E2;
			public string Note = "";
		}

		// Una orden del bot (o un motivo para no enviarla) en un día.
		private sealed class BotTrade
		{
			public DateTime TradeDate;
			public string Setup = H2Version;
			public string Mode = "", Side = "", Signal = "", Reason = "", Note = "", ExitOrder = "";
			public int Dir;
			public DateTime AcceptNy, SubmitNy, FillNy, ExitNy;
			public long Level, StructuralTicks, StopInit, Target;
			public BotTemplate Tpl;
			public BotPlan Plan;              // 0.8.0: el plan con el que se eligió la plantilla (con el plan mixto, el del margen de ese momento)
			public BotTrail Trail;
			public BotShadow Shadow;          // modo Observar: la orden simulada (no hay orden en NinjaTrader)
			public double WorstUsd;
			public Order EntryOrder, StopOrder, TargetOrder;
			public BotOrderWatch StopW, TargetW;   // 0.7.0: qué pidió el bot y qué hizo el usuario con el stop y el objetivo
			public int FilledQty, ExitedQty;
			public double EntryValue, ExitValue;
			public bool Open, Done, CancelSent, TimeExitSent, FlatSent;
			public bool LiveFill;                  // la entrada se ejecutó en tiempo real (solo ahí hay una posición de la cuenta que mirar)
			public DateTime FlatSinceUtc, StopGoneUtc;   // desde cuándo la cuenta no tiene la posición / el stop fue cancelado a mano
			public bool Void;                 // E2S: los dos lados rompieron en el mismo segundo; no cuenta como operación
			public bool Night;                // 0.9.0: operación de la noche; sus horarios se cuentan desde las 21:00 de NightDate
			public DateTime NightDate;
			public double EntryAvg { get { return FilledQty > 0 ? EntryValue / FilledQty : 0; } }
			public double ExitAvg { get { return ExitedQty > 0 ? ExitValue / ExitedQty : 0; } }
		}

		private SessionClock clock;
		private TimeZoneInfo ntTz, ny;
		private double tickSize, tickValue, pointValue;
		private bool instrumentOk;
		private DateTime contractFrom = DateTime.MinValue, contractTo = DateTime.MaxValue;
		private readonly SortedDictionary<DateTime, DayData> days = new SortedDictionary<DateTime, DayData>();
		private readonly Dictionary<DateTime, DayType> dayTypes = new Dictionary<DateTime, DayType>();
		private readonly List<BotTrade> trades = new List<BotTrade>();
		private readonly HashSet<DateTime> orderDays = new HashSet<DateTime>();
		private readonly Dictionary<DateTime, NightData> nights = new Dictionary<DateTime, NightData>();
		private NightData lastNight;
		private DayData active;
		private BotTrade current, shadow, shadowE2, shadowNight;
		private BotLucidSim lucid;
		private DateTime firstDay = DateTime.MinValue, lastDay = DateTime.MinValue;
		private SimpleFont panelFont;
		private string signalsLog, evidenceDir, lastError, lastBlocked;
		private long outOfOrder;
		private bool stopping;            // 0.7.0: el usuario cerró a mano la posición del bot; la estrategia se apaga (ManualClose)
		private bool wentRealtime;        // 0.8.1: la estrategia llegó a tiempo real (solo ahí puede tener órdenes en la cuenta)
		// Una sola instancia con órdenes por cuenta: la primera que pregunta queda como dueña hasta que termina (ver OtherOwner).
		private static readonly Dictionary<string, MNQBotH2> orderOwners = new Dictionary<string, MNQBotH2>(StringComparer.Ordinal);
		private readonly string tmpTag = Guid.NewGuid().ToString("N").Substring(0, 8);   // archivo temporal propio: varias instancias escriben a la vez

		protected override void OnStateChange()
		{
			if (State == State.SetDefaults)
			{
				Description = "E2S-v1 (base) + H2-v1 (de fábrica solo observado). De fábrica OBSERVA: no envía órdenes; simula las del plan y muestra cuánto habría ganado y en cuántos días. Con Modo = OrdenesSoloSim opera E2S (y H2 solo si «Operar H2» está en Sí), SOLO en Sim101 / Playback101 y una posición a la vez. Con Modo = OrdenesCuentaReal opera en la cuenta de esta instancia, solo si cargaste acá su autorización, su alias y su límite de pérdida (un bot por cuenta).";
				Name = "MNQBotH2";
				Calculate = Calculate.OnBarClose;
				EntriesPerDirection = 1;
				EntryHandling = EntryHandling.AllEntries;
				IsExitOnSessionCloseStrategy = true;
				ExitOnSessionCloseSeconds = 30;
				IsFillLimitOnTouch = false;          // histórico: el límite se ejecuta si el precio lo atraviesa, como el backtest
				MaximumBarsLookBack = MaximumBarsLookBack.TwoHundredFiftySix;
				OrderFillResolution = OrderFillResolution.Standard;
				Slippage = 1;                        // histórico: 1 tick en stops y salidas a mercado, como el backtest
				StartBehavior = StartBehavior.WaitUntilFlat;
				TimeInForce = TimeInForce.Gtc;
				TraceOrders = true;
				RealtimeErrorHandling = RealtimeErrorHandling.StopCancelClose;
				StopTargetHandling = StopTargetHandling.PerEntryExecution;
				BarsRequiredToTrade = 0;
				IsInstantiatedOnEachOptimizationIteration = true;

				RunMode = BotMode.Observar;             // de fábrica NO envía órdenes ("mnq.ps1 probar" lo controla)
				IncludeE2S = true;                      // Observar: se simula; OrdenesSoloSim: a mercado, detrás del mismo CanTrade
				TradeH2 = false;                        // H2 solo se observa aparte (03/12): ni órdenes ni suma en la 50K simulada
				TradeNight = false;                     // 0.9.0: la sesión de noche solo si el usuario la activa en esa instancia
				TradePlan = BotPlan.P250_350;
				SwitchRoomUsd = BotPlans.SwitchRoomDefault;   // solo para el plan P125_175_a_250_350
				AccountAlias = string.Empty;            // cuenta real: sin alias, sin autorización y sin límite de pérdida no envía nada
				AccountKey = string.Empty;
				AccountFloor = 0;
				CommissionPerContract = 1.0;
				InfoPanel = MnqPanelMode.Compacto;
				PanelPosition = TextPosition.TopLeft;
				PanelFontSize = 11;
				WriteLog = true;
			}
			else if (State == State.Configure)
			{
				AddDataSeries(BarsPeriodType.Tick, 1);
			}
			else if (State == State.DataLoaded)
			{
				try
				{
					ntTz = Core.Globals.GeneralOptions.TimeZoneInfo;
					ny = SessionClock.FindNewYork();
					clock = new SessionClock(ny);
					MasterInstrument mi = Instrument.MasterInstrument;
					tickSize = mi.TickSize;
					pointValue = mi.PointValue;
					tickValue = mi.TickSize * mi.PointValue;
					instrumentOk = mi.Name == "MNQ" && Math.Abs(mi.TickSize - 0.25) < 1e-9 && Math.Abs(mi.PointValue - 2.0) < 1e-9;
					contractFrom = FindContractFrom(mi);
					contractTo = FindContractTo(mi);
					panelFont =new SimpleFont("Consolas", PanelFontSize);
					lucid = BotLucidSim.ForPlan(TradePlan);   // 125/1000 -> la LucidPro 25K; 125/175 -> la 25K; los demás planes (200/450 incluido) -> la 50K
					evidenceDir = ResolveEvidenceDir();
					if (WriteLog)
						signalsLog = Path.Combine(evidenceDir, "bot_h2_senales_" + InstrumentFileName() + ".csv");
					CheckAccountAtStart("al cargar");
				}
				catch (Exception ex)
				{
					lastError = "inicio: " + ex.Message;
				}
			}
			else if (State == State.Realtime)
			{
				wentRealtime = true;
				CheckAccountAtStart("al pasar a tiempo real");
			}
			else if (State == State.Terminated)
			{
				if (clock != null) { CancelLeftEntries(); WriteSignalsFile(); WriteTradesFile(); }
				ReleaseOwner();
			}
		}

		protected override void OnBarUpdate()
		{
			if (clock == null || stopping)
				return;
			try
			{
				if (BarsInProgress == 1)
					OnTick();
				else if (BarsInProgress == 0 && (State == State.Realtime || CurrentBars[0] >= BarsArray[0].Count - 2))
					DrawInfo();
			}
			catch (Exception ex)
			{
				lastError = ex.Message;
			}
		}

		#region Cuenta
		private string AccountName()
		{
			return Account == null ? null : Account.Name;
		}

		/// <summary>True si la cuenta es de simulación de NinjaTrader (Sim101 / Playback101, nombre exacto).</summary>
		private bool AccountAllowed()
		{
			return BotAccounts.IsAllowed(AccountName());
		}

		/// <summary>El candado de la cuenta para el modo elegido: null si esta instancia puede enviar órdenes ahí; si no, el motivo.
		/// OrdenesSoloSim: solo Sim101 / Playback101. OrdenesCuentaReal: la autorización, el alias y el límite de pérdida que el
		/// usuario cargó a mano en esta instancia (BotAccounts.Lock).</summary>
		private string AccountLock()
		{
			return BotAccounts.Lock(RunMode, AccountName(), AccountKey, AccountAlias, AccountFloor);
		}

		/// <summary>Cómo aparece la cuenta en el panel, en el registro y en el nombre del archivo: las de simulación, con su nombre;
		/// una cuenta real, con el alias que cargó el usuario (nunca su identificador); sin alias válido, enmascarada.</summary>
		private string AccountLabel()
		{
			string a = AccountName();
			if (BotAccounts.IsAllowed(a))
				return a;
			return BotAccounts.AliasOk(AccountAlias, a) ? AccountAlias.Trim() : BotAccounts.Mask(a);
		}

		/// <summary>True si OTRA instancia viva del bot ya envía órdenes en esta misma cuenta (dos bots en una cuenta duplicarían el
		/// riesgo). La primera que pregunta queda como dueña; una instancia terminada o en modo Observar no cuenta.</summary>
		private bool OtherOwner()
		{
			string a = AccountName();
			if (a == null)
				return false;
			lock (orderOwners)
			{
				MNQBotH2 o;
				if (orderOwners.TryGetValue(a, out o) && !ReferenceEquals(o, this) && o.State != State.Terminated && o.State != State.Finalized
					&& o.RunMode != BotMode.Observar)
					return true;
				orderOwners[a] = this;
				return false;
			}
		}

		private void ReleaseOwner()
		{
			string a = AccountName();
			if (a == null)
				return;
			lock (orderOwners)
			{
				MNQBotH2 o;
				if (orderOwners.TryGetValue(a, out o) && ReferenceEquals(o, this))
					orderOwners.Remove(a);
			}
		}

		/// <summary>null si puede operar; si no, por qué. Se calcula cada vez (el modo y la cuenta se leen en el momento).</summary>
		private string BlockReason()
		{
			if (RunMode == BotMode.Observar)
				return "OBSERVANDO: modo Observar, no envía órdenes";
			string why = AccountLock();
			if (why != null)
				return "BLOQUEADO: " + why + "; no se envía nada";
			if (!instrumentOk)
				return "BLOQUEADO: el instrumento no es MNQ (tick 0,25, USD 2/pt)";
			if (OtherOwner())
				return "BLOQUEADO: ya hay otro MNQBotH2 con órdenes en esta cuenta; este no envía nada";
			return null;
		}

		/// <summary>Saldo de la cuenta en USD (solo lectura); NaN si no se puede leer.</summary>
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

		/// <summary>Antes de ABRIR una operación en tiempo real (nunca se consulta para una salida): null si se puede; si no, el motivo.
		/// La cuenta tiene que estar sin posición en el instrumento (una posición ahí no es del bot: una operación manual u otra
		/// estrategia) y, en modo OrdenesCuentaReal, el saldo tiene que dejar margen al límite de pérdida (BotAccounts.EntryLock).
		/// 0.12.0: al final, la llave de entrada de la cuenta (BotGate): si el copiador acaba de abrir ahí, no abre. Se pide solo
		/// cuando todo lo demás dejó abrir, porque pedirla es anunciar que se va a abrir.</summary>
		private string EntryBlock()
		{
			if (State != State.Realtime)
				return null;      // en histórico no hay órdenes en la cuenta: es el recorrido de NinjaTrader sobre los datos cargados
			for (int i = 0; i < PositionsAccount.Length; i++)
				if (PositionsAccount[i] != null && PositionsAccount[i].MarketPosition != MarketPosition.Flat)
					return "la cuenta ya tiene una posición en el instrumento (no es del bot)";
			if (RunMode == BotMode.OrdenesCuentaReal)
			{
				string why = BotAccounts.EntryLock(TradePlan, AccountBalance(), AccountFloor, SwitchRoomUsd);
				if (why != null)
					return why;
			}
			string holder;
			if (!BotGate.TryClaim(AccountName(), "MNQBotH2 " + tmpTag, DateTime.UtcNow, out holder))
				return "otra pieza (" + holder + ") acaba de abrir una operación en esta cuenta";
			return null;
		}

		/// <summary>El plan con el que se opera una señal ahora (BotPlans.Effective). Los planes fijos son ellos mismos. El mixto: con
		/// órdenes y en tiempo real, según el margen de la cuenta (saldo - límite de pérdida cargado); en modo Observar, según el margen
		/// de la 50K simulada; en el recorrido histórico con órdenes (operaciones virtuales) o sin margen conocido, 125/175.</summary>
		private BotPlan PlanNow()
		{
			if (!BotPlans.IsMixed(TradePlan))
				return TradePlan;
			double room = double.NaN;
			if (RunMode == BotMode.Observar)
			{
				if (lucid != null) room = lucid.Balance - lucid.MllLevel;
			}
			else if (State == State.Realtime && AccountFloor > 0)
				room = AccountBalance() - AccountFloor;
			return BotPlans.Effective(TradePlan, room, SwitchRoomUsd);
		}

		/// <summary>El plan en el panel: el fijo; el mixto, con los montos de ahora y el umbral.</summary>
		private string PlanText()
		{
			if (!BotPlans.IsMixed(TradePlan))
				return BotPlans.Label(TradePlan);
			return BotPlans.Label(PlanNow()) + " (mixto: 250/350 con margen " + SwitchRoomUsd.ToString("#,##0", Ar) + ")";
		}

		/// <summary>True solo si el modo envía órdenes, la cuenta pasa su candado (AccountLock), el instrumento es MNQ y no hay otro
		/// bot con órdenes en la cuenta. Lo pregunta cada método de ÓRDENES.</summary>
		private bool CanTrade(string what)
		{
			string why = BlockReason();
			if (why == null)
				return true;
			if (why != lastBlocked)
			{
				lastBlocked = why;
				Print("MNQBotH2 (" + what + "): " + why);
			}
			return false;
		}

		private void CheckAccountAtStart(string when)
		{
			if (RunMode == BotMode.Observar)
			{
				Print("MNQBotH2 " + when + ": modo Observar, no envía órdenes (simula las del plan " + BotPlans.Label(TradePlan) + ")");
				return;
			}
			string why = BlockReason();
			if (why == null)
			{
				// Queda asentado en el registro de NinjaTrader cada vez que una instancia pasa a enviar órdenes en una cuenta real.
				if (RunMode == BotMode.OrdenesCuentaReal && State == State.Realtime)
					Log("MNQBotH2 " + BotVersion + ": órdenes habilitadas en " + (AccountAllowed() ? "ENSAYO " : "la cuenta REAL ") + AccountLabel() + " · plan "
						+ BotPlans.Label(TradePlan) + " · límite de pérdida " + AccountFloor.ToString("#,##0.##", Ar), LogLevel.Information);
				return;
			}
			Print("MNQBotH2 " + when + ": " + why);
			if (State == State.Realtime)
				Alert("MNQBotH2_bloqueado", Priority.High, "MNQBotH2 " + why, Path.Combine(Core.Globals.InstallDir, "sounds", "Alert4.wav"), 0,
					Brushes.DarkRed, Brushes.White);
		}
		#endregion

		#region Datos (igual que MNQH2)
		private void OnTick()
		{
			bool amb, inv;
			DateTime utc = TimeConv.ToUtc(Times[1][0], ntTz, out amb, out inv);
			SessionInfo s = clock.Describe(utc);
			long px = PriceGrid.ToTicks(Closes[1][0], tickSize);
			bool validPx = PriceGrid.IsValidPrice(Closes[1][0], tickSize);
			long vol = (long)Volumes[1][0];
			if (validPx)
				ManageOpen(s, utc, px);
			if (stopping)
				return;           // ManualClose apagó la estrategia: no se procesa nada más
			FeedDay(s, utc, px, vol, validPx);
			// Modo Observar: la orden simulada mira el mismo precio después de armar el día (la aceptación pudo cerrarse con este tick).
			if (validPx && vol > 0)
			{
				ShadowTick(s, px);
				if (s.Segment == SessionSegment.Rth)
					E2Tick(s, px);
				if (TradeNight)
					NightTick(s, utc, px);
			}
		}

		private void FeedDay(SessionInfo s, DateTime utc, long px, long vol, bool validPx)
		{
			if (active != null && !active.Done && (s.TradeDate > active.TradeDate || (s.TradeDate == active.TradeDate && s.NyLocal.TimeOfDay >= SessionClock.RthEnd)))
				FinishDay(active);
			if (s.Segment != SessionSegment.Rth)
				return;
			if (vol <= 0 || !validPx)
				return;
			DayData d = GetDay(s.TradeDate);
			if (d.Done)
				return;
			active = d;
			d.Rth.Add(px, vol, utc);
			if (s.NyLocal < d.FirstNy) d.FirstNy = s.NyLocal;
			if (s.NyLocal > d.LastNy) d.LastNy = s.NyLocal;
			// E2S necesita sus niveles desde el primer precio de la RTH (muchas rupturas son en el primer minuto): se prepara acá.
			if (!d.E2Tried)
			{
				d.E2Tried = true;
				if (IncludeE2S)
					PrepareE2(d);
			}

			DateTime rthStart = s.NyLocal.Date.Add(SessionClock.RthStart);
			int m = (int)Math.Floor((s.NyLocal - rthStart).TotalMinutes);
			H1Minute closed;
			if (d.Agg.Add(m, rthStart.AddMinutes(m), px, vol, out closed))
				OnMinute(d, closed);
		}

		private DayData GetDay(DateTime tradeDate)
		{
			DayData d;
			if (!days.TryGetValue(tradeDate, out d))
			{
				d = new DayData { TradeDate = tradeDate };
				days[tradeDate] = d;
			}
			return d;
		}

		private void FinishDay(DayData d)
		{
			H1Minute closed;
			if (d.Agg.Flush(out closed))
				OnMinute(d, closed);
			if (d.H2 != null)
				d.H2.Finish();
			d.Done = true;
			CloseShadows(d);                    // las órdenes simuladas terminan con el día, en cualquier modo (H2 observado, o todo en Observar)
			if (RunMode == BotMode.Observar)
				CloseObservedDay(d);
			WriteSignalsFile();
		}

		private void OnMinute(DayData d, H1Minute b)
		{
			if (b.M <= d.LastFedMinute) { outOfOrder++; return; }
			d.LastFedMinute = b.M;
			d.Ranges.Add(b.H - b.L);
			if (!d.Tried)
			{
				d.Tried = true;
				d.StartOk = d.FirstNy <= d.TradeDate.Add(SessionClock.RthStart).AddMinutes(5);
				PrepareH2(d);
			}
			if (d.H2 == null)
				return;
			d.H2.Add(b);
			// Aceptación = la orden se arma. VENTA antes que COMPRA, como H2Day y MNQH2.
			H2Day h = d.H2;
			if (h.Sell.AcceptMinute >= 0 && !d.SellAcceptHandled) { d.SellAcceptHandled = true; OnAccept(d, h.Sell); }
			if (h.Buy.AcceptMinute >= 0 && !d.BuyAcceptHandled) { d.BuyAcceptHandled = true; OnAccept(d, h.Buy); }
			if (h.Signal != null && !d.SignalLogged) { d.SignalLogged = true; WriteSignalsFile(); }
		}

		/// <summary>Referencia = RTH del día hábil anterior, completo. Mismos motivos que MNQH2 (h2_cruce.py los reconoce).</summary>
		private void PrepareH2(DayData d)
		{
			DateTime p = PreviousWeekday(d.TradeDate);
			d.RefDate = p.ToString("yyyy-MM-dd", Inv);
			DayData pd;
			string why = null;
			if (d.TradeDate > contractTo) why = "el contrato ya no era el principal (después del rollover)";
			else if (!d.StartOk) why = "el día empezó a cargarse tarde (falta el inicio de la RTH)";
			else if (!days.TryGetValue(p, out pd) || !pd.Done) why = "el día anterior no está cargado (subí 'Días a cargar')";
			else if (!IsComplete(pd)) why = "el día anterior no está completo (" + CompletenessNote(pd) + ")";
			else if (LookupDayType(d.TradeDate) != DayType.Regular) why = "día especial o feriado";
			if (why != null) { d.RefNote = why; return; }

			pd = days[p];
			long val, vah;
			pd.Rth.ValueArea(LevelsBuilder.ValueAreaPercent, out val, out vah);
			double u = H1Rules.UnitTicks(pd.Ranges);
			int probe, entryOff, stopOff;
			if (!H2Rules.Params(u, out probe, out entryOff, out stopOff)) { d.RefNote = "sin escala del día anterior"; return; }
			d.U = u;
			d.H2 = new H2Day(vah, val, probe, entryOff, stopOff);
			d.RefNote = "U " + Pts(u) + " pts";
		}

		/// <summary>E2S: máximo y mínimo RTH del día hábil anterior y 2U. Las mismas condiciones de día evaluable que PrepareH2
		/// (inicio a tiempo, ayer cargado y completo, día regular, U conocida), miradas en el primer precio de la RTH.</summary>
		private void PrepareE2(DayData d)
		{
			DateTime p = PreviousWeekday(d.TradeDate);
			DayData pd;
			if (d.TradeDate > contractTo) return;       // el contrato ya no era el principal: no es un día evaluable
			if (d.FirstNy > d.TradeDate.Add(SessionClock.RthStart).AddMinutes(5)) return;
			if (!days.TryGetValue(p, out pd) || !pd.Done || !BotRollover.E2RefOk(d.TradeDate, contractFrom, CompletenessNote(pd))) return;   // 0.9.1
			if (LookupDayType(d.TradeDate) != DayType.Regular) return;
			double u = H1Rules.UnitTicks(pd.Ranges);
			if (double.IsNaN(u) || pd.Rth.IsEmpty) return;
			d.E2 = new BotE2Day(pd.Rth.HighTicks, pd.Rth.LowTicks, H1Rules.Scaled(u, 2.0), ObserveSlipTicks);
		}

		private bool IsComplete(DayData d)
		{
			return CompletenessNote(d) == null;
		}

		private string CompletenessNote(DayData d)
		{
			if (!d.Done) return "en curso";
			if (d.FirstNy > d.TradeDate.Add(SessionClock.RthStart).AddMinutes(5)) return "inicio tardío";
			if (d.LastNy < d.TradeDate.Add(SessionClock.RthEnd).AddMinutes(-5)) return "fin temprano";
			if (LookupDayType(d.TradeDate) != DayType.Regular) return "feriado o cierre especial";
			if (contractFrom != DateTime.MinValue && d.TradeDate < contractFrom) return BotRollover.BeforeRollover;
			return null;
		}
		#endregion

		#region Decisiones (sin órdenes: deciden y llaman a ÓRDENES)
		/// <summary>Una aceptación: se envía la orden límite si el día no tuvo orden y la plantilla cubre la estructura.</summary>
		private void OnAccept(DayData d, H2SideInfo s)
		{
			BotPlan plan = PlanNow();
			BotTemplate tpl = BotPlans.Choose(plan, s.RiskTicks, tickValue);
			string tplText = tpl == null ? "ninguna cubre la estructura" : tpl.Name;
			if (s.Direction > 0) d.BuyTpl = tplText; else d.SellTpl = tplText;
			BotTrade t = new BotTrade
			{
				TradeDate = d.TradeDate, Mode = ModeName(), Side = s.Name, Dir = s.Direction, AcceptNy = s.AcceptNy, Level = s.Level,
				StructuralTicks = s.RiskTicks, Tpl = tpl, Plan = plan
			};
			trades.Add(t);
			// H2 se simula (sin órdenes) en modo Observar y también con órdenes cuando «Operar H2» está en No: ahí no ocupa el lugar
			// de E2S (no es una posición de la cuenta), así que solo la frena otra orden simulada de H2 todavía abierta.
			bool observeH2 = RunMode == BotMode.Observar || !TradeH2;
			string entryWhy;
			if (orderDays.Contains(d.TradeDate)) { t.Reason = "OTRO_LADO_IGNORADO"; t.Note = "ya hubo una orden hoy (máximo una por día)"; t.Done = true; }
			else if ((!observeH2 && current != null && !current.Done) || (shadow != null && !shadow.Done)) { t.Reason = "OCUPADO"; t.Note = "orden o posición de otro día todavía abierta"; t.Done = true; }
			else if (tpl == null) { t.Reason = "NO_OPERA_ESTRUCTURA"; t.Note = "el stop estructural (" + Pts(s.RiskTicks) + " pts) supera el stop más amplio del plan"; t.Done = true; }
			else if (observeH2)
			{
				// Sin órdenes: la orden límite se simula con las reglas del backtest (BotShadow).
				t.Signal = "OBS_" + (s.Direction > 0 ? "C" : "V") + "_" + d.TradeDate.ToString("yyyyMMdd", Inv);
				t.StopInit = s.Level - s.Direction * tpl.StopTicks;
				t.Target = s.Level + s.Direction * tpl.TargetTicks;
				t.SubmitNy = NowNy();
				t.Shadow = new BotShadow(s.Direction, s.Level, tpl, s.FromMinute, ObserveSlipTicks);
				t.Note = RunMode == BotMode.Observar ? "simulada: no se envió ninguna orden" : "simulada: H2 solo observa (no se envió ninguna orden)";
				orderDays.Add(d.TradeDate);
				shadow = t;
			}
			else if (!CanTrade("orden")) { t.Reason = "BLOQUEADA"; t.Note = BlockReason() ?? ""; t.Done = true; }
			else if ((entryWhy = EntryBlock()) != null) { t.Reason = "BLOQUEADA"; t.Note = "no abre: " + entryWhy; t.Done = true; }
			else
			{
				t.Signal = "H2_" + (s.Direction > 0 ? "C" : "V") + "_" + d.TradeDate.ToString("yyyyMMdd", Inv);
				t.StopInit = s.Level - s.Direction * tpl.StopTicks;
				t.Target = s.Level + s.Direction * tpl.TargetTicks;
				t.SubmitNy = NowNy();
				orderDays.Add(d.TradeDate);
				current = t;
				SendEntry(t);
				if (t.EntryOrder == null && t.Reason.Length == 0) t.Note = "NinjaTrader no devolvió la orden (ver la ventana de salida: TraceOrders)";
			}
			WriteTradesFile();
		}

		/// <summary>Cada tick: mira si el usuario cerró la posición o canceló el stop a mano, lleva el stop (salvo que el usuario lo
		/// haya movido), vence la orden a las 15:30, sale a las 15:55 y, por las dudas, a las 16:40.</summary>
		private void ManageOpen(SessionInfo s, DateTime utc, long px)
		{
			BotTrade t = current;
			if (t == null || t.Done)
				return;
			// De día, minutos desde las 09:30 ET del día de la orden; de noche (0.9.0), desde las 21:00 hora argentina de esa noche.
			int m = t.Night ? BotNight.Minute(t.NightDate, utc) : (int)Math.Floor((s.NyLocal - t.TradeDate.Add(SessionClock.RthStart)).TotalMinutes);
			int entryLastEnd = t.Night ? BotNight.ExitEnd : BotSchedule.EntryLastEnd;
			int exitEnd = t.Night ? BotNight.ExitEnd : BotSchedule.ExitEnd;
			int flatEnd = t.Night ? BotNight.FlatEnd : BotSchedule.FlatEnd;
			if (t.Open && WatchManual(t))
				return;          // la posición se cerró a mano: ManualClose ya hizo todo
			if (t.Open && t.Trail != null)
			{
				t.Trail.OnPrice(px);     // la regla del bot (con el stop manual la regla sigue, pero su precio no se envía)
				SyncExits(t);
			}
			// 15:30 (de noche, 02:55): se cancela lo que no se ejecutó (todo, o el resto de una ejecución parcial)
			if (t.FilledQty < t.Tpl.Quantity && !t.CancelSent && m >= entryLastEnd)
			{
				t.CancelSent = true;
				CancelEntry(t);
			}
			if (t.Open && !t.TimeExitSent && m >= exitEnd)
			{
				t.TimeExitSent = true;
				ExitNow(t, t.Night ? NightTimeExitName : TimeExitName);
			}
			if (t.Open && !t.FlatSent && m >= flatEnd)
			{
				t.FlatSent = true;
				ExitNow(t, t.Night ? NightFlatExitName : FlatExitName);
			}
		}

		/// <summary>Modo Observar, cada precio operado: la orden simulada del día se ejecuta, sale o vence (no hay órdenes).</summary>
		private void ShadowTick(SessionInfo s, long px)
		{
			BotTrade t = shadow;
			if (t == null || t.Done || t.Shadow == null || s.TradeDate != t.TradeDate)
				return;
			int m = (int)Math.Floor((s.NyLocal - t.TradeDate.Add(SessionClock.RthStart)).TotalMinutes);
			if (t.Shadow.OnPrice(m, px))
				SyncShadow(t, s.NyLocal);
		}

		/// <summary>E2S, cada precio operado de la RTH: detecta la ruptura del máximo o del mínimo de ayer. En modo Observar lleva la
		/// posición simulada que entra a mercado en ese precio (sin órdenes). En modo OrdenesSoloSim decide la orden a mercado
		/// (StartE2Order), que solo sale si la cuenta es Sim101 o Playback101.</summary>
		private void E2Tick(SessionInfo s, long px)
		{
			DayData d;
			if (!IncludeE2S || !days.TryGetValue(s.TradeDate, out d) || d.E2 == null || d.Done)
				return;
			int sec = (int)Math.Floor((s.NyLocal - d.TradeDate.Add(SessionClock.RthStart)).TotalSeconds);
			if (sec < 0)
				return;
			int m = sec / 60;
			if (d.E2.OnPrice(sec, px))
			{
				if (RunMode == BotMode.Observar) StartE2Shadow(d, s.NyLocal, m, px);
				else StartE2Order(d, s.NyLocal);
				return;
			}
			if (RunMode != BotMode.Observar)
				return;       // con órdenes, la posición la lleva ManageOpen con las ejecuciones reales del simulador
			BotTrade t = shadowE2;
			if (t == null || t.Done || t.Shadow == null || t.TradeDate != d.TradeDate)
				return;
			if (d.E2.Cancelled)
			{
				// El otro lado también rompió en el mismo segundo: el backtest (barras de 1 segundo) no cuenta ese día.
				t.Void = true;
				t.Open = false;
				t.Done = true;
				t.FilledQty = 0;
				t.EntryValue = 0;
				t.Reason = "DOS_LADOS_MISMO_SEGUNDO";
				t.Note = "el máximo y el mínimo de ayer se rompieron en el mismo segundo: no cuenta";
				WriteTradesFile();
				return;
			}
			if (t.Shadow.OnPrice(m, px))
				SyncShadow(t, s.NyLocal);
		}

		/// <summary>El evento de E2S con órdenes (solo Sim101 / Playback101): entrada A MERCADO en el momento de la ruptura, como la
		/// simulación, con el stop y el objetivo de la plantilla. Una posición a la vez: si H2 tiene una orden o una posición
		/// abierta, E2S no opera ese día (queda anotado OCUPADO). En el modo simple de NinjaTrader no pueden convivir dos entradas
		/// pendientes en sentidos contrarios, y la cuenta tiene una sola posición neta.</summary>
		private void StartE2Order(DayData d, DateTime nyNow)
		{
			BotE2Day e = d.E2;
			BotPlan plan = PlanNow();
			BotTemplate tpl = BotPlans.Choose(plan, e.RiskTicks, tickValue);
			BotTrade t = new BotTrade
			{
				Setup = BotE2Day.Setup, TradeDate = d.TradeDate, Mode = ModeName(), Side = e.Direction > 0 ? "COMPRA" : "VENTA", Dir = e.Direction,
				AcceptNy = nyNow, Level = e.Entry, StructuralTicks = e.RiskTicks, Tpl = tpl, Plan = plan
			};
			trades.Add(t);
			string entryWhy;
			if (tpl == null) { t.Reason = "NO_OPERA_ESTRUCTURA"; t.Note = "el stop estructural (" + Pts(e.RiskTicks) + " pts) supera el stop más amplio del plan"; t.Done = true; }
			else if (current != null && !current.Done) { t.Reason = "OCUPADO"; t.Note = "hay una orden o una posición de " + current.Setup + " abierta (una posición a la vez)"; t.Done = true; }
			else if (!CanTrade("orden E2S")) { t.Reason = "BLOQUEADA"; t.Note = BlockReason() ?? ""; t.Done = true; }
			else if ((entryWhy = EntryBlock()) != null) { t.Reason = "BLOQUEADA"; t.Note = "no abre: " + entryWhy; t.Done = true; }
			else
			{
				t.Signal = "E2_" + (e.Direction > 0 ? "C" : "V") + "_" + d.TradeDate.ToString("yyyyMMdd", Inv);
				t.StopInit = e.Entry - e.Direction * tpl.StopTicks;
				t.Target = e.Entry + e.Direction * tpl.TargetTicks;
				t.SubmitNy = nyNow;
				t.Note = "a mercado; rompe el " + (e.Direction > 0 ? "máximo" : "mínimo") + " de ayer " + P(e.Level);
				current = t;
				SendMarketEntry(t);
				if (t.EntryOrder == null && t.Reason.Length == 0) t.Note += " | NinjaTrader no devolvió la orden (ver la ventana de salida: TraceOrders)";
			}
			WriteTradesFile();
		}

		/// <summary>El evento de E2S: elige la plantilla por estructura (2U + 2 ticks) y abre la posición simulada en la entrada.</summary>
		private void StartE2Shadow(DayData d, DateTime nyNow, int m, long px)
		{
			BotE2Day e = d.E2;
			BotPlan plan = PlanNow();
			BotTemplate tpl = BotPlans.Choose(plan, e.RiskTicks, tickValue);
			BotTrade t = new BotTrade
			{
				Setup = BotE2Day.Setup, TradeDate = d.TradeDate, Mode = ModeName(), Side = e.Direction > 0 ? "COMPRA" : "VENTA", Dir = e.Direction,
				AcceptNy = nyNow, Level = e.Entry, StructuralTicks = e.RiskTicks, Tpl = tpl, Plan = plan
			};
			trades.Add(t);
			if (tpl == null)
			{
				t.Reason = "NO_OPERA_ESTRUCTURA";
				t.Note = "el stop estructural (" + Pts(e.RiskTicks) + " pts) supera el stop más amplio del plan";
				t.Done = true;
				WriteTradesFile();
				return;
			}
			t.Signal = "OBS_E2_" + (e.Direction > 0 ? "C" : "V") + "_" + d.TradeDate.ToString("yyyyMMdd", Inv);
			t.StopInit = e.Entry - e.Direction * tpl.StopTicks;
			t.Target = e.Entry + e.Direction * tpl.TargetTicks;
			t.SubmitNy = nyNow;
			t.Shadow = BotShadow.Market(e.Direction, e.Entry, tpl, ObserveSlipTicks, m, e.AdverseTicks, px);
			t.Note = "simulada: no se envió ninguna orden; rompe el " + (e.Direction > 0 ? "máximo" : "mínimo") + " de ayer " + P(e.Level);
			shadowE2 = t;
			SyncShadow(t, nyNow);
		}

		/// <summary>0.9.0 — la noche, cada precio operado con «Operar la noche (Asia)» en Sí: dentro de la franja de 21:00 a 03:00 hora
		/// argentina (domingo a jueves) detecta la ruptura del máximo o del mínimo de la RTH que acaba de terminar (el mismo detector de
		/// E2S, con entradas hasta las 02:30). En modo Observar lleva la posición simulada; con órdenes decide la entrada a mercado
		/// (StartNightOrder), detrás de los mismos candados que E2S de día.</summary>
		private void NightTick(SessionInfo s, DateTime utc, long px)
		{
			DateTime night;
			int sec;
			if (!BotNight.Slot(utc, out night, out sec))
			{
				CloseNightShadow(s.NyLocal);     // fuera de la franja: la posición simulada de la noche no sigue abierta
				return;
			}
			NightData n;
			if (!nights.TryGetValue(night, out n))
			{
				n = new NightData { Night = night, TradeDate = BotNight.TradeDate(night), FirstSecond = sec };
				nights[night] = n;
				lastNight = n;
				PrepareNight(n);
			}
			if (n.E2 == null)
				return;
			int m = sec / 60;
			if (n.E2.OnPrice(sec, px))
			{
				if (RunMode == BotMode.Observar) StartNightShadow(n, s.NyLocal, m, px);
				else StartNightOrder(n, s.NyLocal);
				return;
			}
			if (RunMode != BotMode.Observar)
				return;       // con órdenes, la posición la lleva ManageOpen con las ejecuciones reales
			BotTrade t = shadowNight;
			if (t == null || t.Done || t.Shadow == null || t.NightDate != night)
				return;
			if (n.E2.Cancelled)
			{
				// El otro lado también rompió en el mismo segundo: el estudio (barras de 1 segundo) no cuenta esa noche.
				t.Void = true;
				t.Open = false;
				t.Done = true;
				t.FilledQty = 0;
				t.EntryValue = 0;
				t.Reason = "DOS_LADOS_MISMO_SEGUNDO";
				t.Note = "el máximo y el mínimo de la RTH anterior se rompieron en el mismo segundo: no cuenta";
				WriteTradesFile();
				return;
			}
			if (t.Shadow.OnPrice(m, px))
				SyncShadow(t, s.NyLocal);
		}

		/// <summary>Los niveles de la noche: máximo y mínimo de la RTH del día hábil más reciente (la que acaba de terminar; el domingo,
		/// la del viernes) y 2U de esa RTH, igual que E2S-ASIA-v1. La noche no es evaluable si el contrato ya no es el principal, si la
		/// franja empezó a verse tarde o si esa RTH no está cargada y completa.</summary>
		private void PrepareNight(NightData n)
		{
			DateTime p = BotNight.RefDate(n.Night);
			DayData pd;
			if (n.TradeDate > contractTo) { n.Note = "el contrato ya no era el principal (después del rollover)"; return; }
			if (n.FirstSecond > BotNight.LateStartSeconds) { n.Note = "la franja empezó a cargarse tarde (falta el inicio de las 21:00)"; return; }
			if (!days.TryGetValue(p, out pd) || !pd.Done) { n.Note = "la RTH anterior no está cargada (subí 'Días a cargar')"; return; }
			string refNote = CompletenessNote(pd);
			if (!BotRollover.E2RefOk(n.TradeDate, contractFrom, refNote)) { n.Note = "la RTH anterior no está completa (" + refNote + ")"; return; }   // 0.9.1
			double u = H1Rules.UnitTicks(pd.Ranges);
			if (double.IsNaN(u) || pd.Rth.IsEmpty) { n.Note = "sin escala de la RTH anterior"; return; }
			n.E2 = new BotE2Day(pd.Rth.HighTicks, pd.Rth.LowTicks, H1Rules.Scaled(u, 2.0), ObserveSlipTicks, BotNight.EntryLastSecond);
			n.Note = "máximo " + P(pd.Rth.HighTicks) + " · mínimo " + P(pd.Rth.LowTicks) + " · U " + Pts(u) + " pts"
				+ (refNote != null ? " · primer día del contrato: RTH de antes del rollover" : "");
		}

		/// <summary>El evento de la noche con órdenes: entrada A MERCADO en la ruptura, con el stop y el objetivo de la plantilla, por el
		/// mismo camino que E2S de día (CanTrade, EntryBlock, una posición a la vez).</summary>
		private void StartNightOrder(NightData n, DateTime nyNow)
		{
			BotE2Day e = n.E2;
			BotPlan plan = PlanNow();
			BotTemplate tpl = BotPlans.Choose(plan, e.RiskTicks, tickValue);
			BotTrade t = new BotTrade
			{
				Setup = BotNight.Setup, TradeDate = n.TradeDate, Night = true, NightDate = n.Night, Mode = ModeName(), Side = e.Direction > 0 ? "COMPRA" : "VENTA",
				Dir = e.Direction, AcceptNy = nyNow, Level = e.Entry, StructuralTicks = e.RiskTicks, Tpl = tpl, Plan = plan
			};
			trades.Add(t);
			string entryWhy;
			if (tpl == null) { t.Reason = "NO_OPERA_ESTRUCTURA"; t.Note = "el stop estructural (" + Pts(e.RiskTicks) + " pts) supera el stop más amplio del plan"; t.Done = true; }
			else if (current != null && !current.Done) { t.Reason = "OCUPADO"; t.Note = "hay una orden o una posición de " + current.Setup + " abierta (una posición a la vez)"; t.Done = true; }
			else if (!CanTrade("orden E2S de noche")) { t.Reason = "BLOQUEADA"; t.Note = BlockReason() ?? ""; t.Done = true; }
			else if ((entryWhy = EntryBlock()) != null) { t.Reason = "BLOQUEADA"; t.Note = "no abre: " + entryWhy; t.Done = true; }
			else
			{
				t.Signal = "E2N_" + (e.Direction > 0 ? "C" : "V") + "_" + n.Night.ToString("yyyyMMdd", Inv);
				t.StopInit = e.Entry - e.Direction * tpl.StopTicks;
				t.Target = e.Entry + e.Direction * tpl.TargetTicks;
				t.SubmitNy = nyNow;
				t.Note = "a mercado; de noche, rompe el " + (e.Direction > 0 ? "máximo" : "mínimo") + " de la RTH anterior " + P(e.Level);
				current = t;
				SendMarketEntry(t);
				if (t.EntryOrder == null && t.Reason.Length == 0) t.Note += " | NinjaTrader no devolvió la orden (ver la ventana de salida: TraceOrders)";
			}
			WriteTradesFile();
		}

		/// <summary>El evento de la noche en modo Observar: elige la plantilla por estructura y abre la posición simulada, que sale por
		/// tiempo a las 02:55 hora argentina.</summary>
		private void StartNightShadow(NightData n, DateTime nyNow, int m, long px)
		{
			BotE2Day e = n.E2;
			BotPlan plan = PlanNow();
			BotTemplate tpl = BotPlans.Choose(plan, e.RiskTicks, tickValue);
			BotTrade t = new BotTrade
			{
				Setup = BotNight.Setup, TradeDate = n.TradeDate, Night = true, NightDate = n.Night, Mode = ModeName(), Side = e.Direction > 0 ? "COMPRA" : "VENTA",
				Dir = e.Direction, AcceptNy = nyNow, Level = e.Entry, StructuralTicks = e.RiskTicks, Tpl = tpl, Plan = plan
			};
			trades.Add(t);
			if (tpl == null)
			{
				t.Reason = "NO_OPERA_ESTRUCTURA";
				t.Note = "el stop estructural (" + Pts(e.RiskTicks) + " pts) supera el stop más amplio del plan";
				t.Done = true;
				WriteTradesFile();
				return;
			}
			t.Signal = "OBS_E2N_" + (e.Direction > 0 ? "C" : "V") + "_" + n.Night.ToString("yyyyMMdd", Inv);
			t.StopInit = e.Entry - e.Direction * tpl.StopTicks;
			t.Target = e.Entry + e.Direction * tpl.TargetTicks;
			t.SubmitNy = nyNow;
			t.Shadow = BotShadow.Market(e.Direction, e.Entry, tpl, ObserveSlipTicks, m, e.AdverseTicks, px, BotNight.ExitEnd);
			t.Note = "simulada: no se envió ninguna orden; de noche, rompe el " + (e.Direction > 0 ? "máximo" : "mínimo") + " de la RTH anterior " + P(e.Level);
			shadowNight = t;
			SyncShadow(t, nyNow);
		}

		/// <summary>Un precio fuera de la franja con la posición simulada de la noche todavía abierta (no hubo precios después de las
		/// 02:55): sale en el último precio de la franja (TIEMPO).</summary>
		private void CloseNightShadow(DateTime nyNow)
		{
			BotTrade t = shadowNight;
			if (t == null || t.Done || t.Shadow == null)
				return;
			if (t.Shadow.EndOfDay(BotNight.WindowMinutes))
				SyncShadow(t, nyNow);
		}

		/// <summary>Pasa el estado de la orden simulada a la fila del registro (mismas columnas que una orden real).</summary>
		private void SyncShadow(BotTrade t, DateTime ny)
		{
			BotShadow sh = t.Shadow;
			int q = t.Tpl.Quantity;
			if (sh.Filled && t.FilledQty == 0)
			{
				t.FilledQty = q;
				t.EntryValue = sh.Level * tickSize * q;
				t.FillNy = ny;
				t.Open = true;
				t.Trail = sh.Trail;
			}
			if (sh.Done)
			{
				t.Open = false;
				t.Done = true;
				t.Reason = sh.Reason;
				if (sh.Filled)
				{
					t.ExitedQty = q;
					t.ExitValue = sh.Exit * tickSize * q;
					t.ExitNy = ny;
					t.ExitOrder = "simulada";
					t.WorstUsd = sh.WorstUsd(tickValue, CommissionPerContract);
				}
			}
			WriteTradesFile();
		}

		/// <summary>Fin de un día, en cualquier modo: cierra las órdenes simuladas que sigan abiertas (todas en modo Observar; la de
		/// H2 cuando solo se observa).</summary>
		private void CloseShadows(DayData d)
		{
			foreach (BotTrade t in new[] { shadow, shadowE2 })
				if (t != null && !t.Done && t.Shadow != null && t.TradeDate == d.TradeDate && t.Shadow.EndOfDay(390))
					SyncShadow(t, d.TradeDate.Add(SessionClock.RthEnd));
		}

		/// <summary>True si la operación simulada suma en la 50K simulada: E2S siempre; H2 solo con «Operar H2» en Sí.</summary>
		private bool CountsInAccount(BotTrade x)
		{
			return x.Setup == BotE2Day.Setup || x.Setup == BotNight.Setup || TradeH2;
		}

		/// <summary>Fin de un día en modo Observar: suma el día en la 50K simulada (solo los días evaluables, con referencia del día
		/// anterior, como el backtest). Las órdenes simuladas ya se cerraron en CloseShadows.</summary>
		private void CloseObservedDay(DayData d)
		{
			if (d.H2 == null || lucid == null || lucid.Finished)
				return;   // sin referencia no es día evaluable; pasada o quemada, la cuenta simulada queda fija
			// El día es la suma de sus operaciones simuladas que cuentan (E2S, y H2 si opera); lo peor del día, la suma de lo peor de
			// cada una (como CAND-v1).
			int n = 0, wins = 0;
			double net = 0, worst = 0;
			foreach (BotTrade x in trades)
			{
				if (x.TradeDate != d.TradeDate || x.Void || x.Shadow == null || !x.Shadow.Filled || !x.Shadow.Done || !CountsInAccount(x)) continue;
				double one = x.Shadow.NetUsd(tickValue, CommissionPerContract);
				n++;
				if (one > 0) wins++;
				net += one;
				worst += x.WorstUsd;
			}
			lucid.AddDay(n, wins, net, worst);
			if (firstDay == DateTime.MinValue) firstDay = d.TradeDate;
			lastDay = d.TradeDate;
		}
		#endregion

		#region ÓRDENES (único lugar con órdenes; cada método empieza con CanTrade)
		/// <summary>H2: orden límite en el borde del valor. El stop y el objetivo se colocan con la ejecución (SyncExits).</summary>
		private void SendEntry(BotTrade t)
		{
			if (!CanTrade("entrada")) return;
			t.EntryOrder = t.Dir > 0
				? EnterLongLimit(1, true, t.Tpl.Quantity, t.Level * tickSize, t.Signal)
				: EnterShortLimit(1, true, t.Tpl.Quantity, t.Level * tickSize, t.Signal);
		}

		/// <summary>E2S: entrada a mercado en la ruptura. El stop y el objetivo de la plantilla se colocan con la ejecución, desde el
		/// precio real de entrada (SyncExits).</summary>
		private void SendMarketEntry(BotTrade t)
		{
			if (!CanTrade("entrada a mercado")) return;
			t.EntryOrder = t.Dir > 0
				? EnterLong(1, t.Tpl.Quantity, t.Signal)
				: EnterShort(1, t.Tpl.Quantity, t.Signal);
		}

		/// <summary>Coloca o cambia el stop del bot (orden propia, viva hasta cancelarla: el usuario la puede mover a mano y queda
		/// donde la deja). El pedido se anota ANTES de enviarlo: NinjaTrader informa los estados dentro de este mismo llamado.</summary>
		private void PlaceStop(BotTrade t, long px, int qty)
		{
			if (!CanTrade("stop")) return;
			t.StopW.Request(px, qty);
			if (t.Dir > 0) ExitLongStopMarket(1, true, qty, px * tickSize, StopName, t.Signal);
			else ExitShortStopMarket(1, true, qty, px * tickSize, StopName, t.Signal);
		}

		/// <summary>Coloca o cambia el objetivo del bot (orden límite propia, viva hasta cancelarla).</summary>
		private void PlaceTarget(BotTrade t, long px, int qty)
		{
			if (!CanTrade("objetivo")) return;
			t.TargetW.Request(px, qty);
			if (t.Dir > 0) ExitLongLimit(1, true, qty, px * tickSize, TargetName, t.Signal);
			else ExitShortLimit(1, true, qty, px * tickSize, TargetName, t.Signal);
		}

		/// <summary>Cancela lo que quede del stop y del objetivo (posición cerrada). La cancelación se anota antes: no es del usuario.</summary>
		private void CancelExits(BotTrade t)
		{
			if (!CanTrade("cancelar el stop y el objetivo")) return;
			if (t.StopOrder != null && t.StopW != null && !t.StopW.Done)
			{
				t.StopW.RequestCancel();
				CancelOrder(t.StopOrder);
			}
			if (t.TargetOrder != null && t.TargetW != null && !t.TargetW.Done)
			{
				t.TargetW.RequestCancel();
				CancelOrder(t.TargetOrder);
			}
		}

		private void CancelEntry(BotTrade t)
		{
			if (!CanTrade("cancelar la orden")) return;
			if (t.EntryOrder != null)
				CancelOrder(t.EntryOrder);
		}

		/// <summary>0.8.1: la estrategia se está apagando y su orden de entrada sigue en el mercado (CancelLeftEntries). Se pide la
		/// cancelación a la cuenta con ESA orden y nada más: los métodos de órdenes de la estrategia ya no la manejan al apagarse.
		/// True si se pidió.</summary>
		private bool CancelEntryAtStop(Order order)
		{
			if (!CanTrade("cancelar la entrada al apagar")) return false;
			if (order == null || Account == null) return false;
			Account.Cancel(new[] { order });
			return true;
		}

		/// <summary>Salida a mercado (15:55, 16:40). Nunca cierra más de lo que la cuenta tiene en la dirección del bot (BotExits.SafeExitQty):
		/// si el usuario cerró todo o parte a mano, una salida por el total dejaría la cuenta al revés.</summary>
		private void ExitNow(BotTrade t, string name)
		{
			if (!CanTrade("salida")) return;
			int q = ExitQty(t);
			if (q <= 0) return;
			if (t.Dir > 0) ExitLong(1, q, name, t.Signal);
			else ExitShort(1, q, name, t.Signal);
		}
		#endregion // ÓRDENES

		#region Intervención manual (0.7.0: el usuario puede mover el stop y el objetivo, o cerrar a mano)
		/// <summary>Coloca el stop y el objetivo con la primera ejecución y después los mantiene: el stop en el precio de la regla
		/// (BotTrail) salvo que el usuario lo haya movido; la cantidad, en lo que queda de la posición (nunca más de lo que la cuenta
		/// tiene en esa dirección: BotExits.ProtectQty). No envía nada mientras haya un pedido en curso ni si el precio ya es el que
		/// corresponde (BotExits.NeedsSend).</summary>
		private void SyncExits(BotTrade t)
		{
			if (!t.Open || t.Trail == null || t.Done)
				return;
			int qty = t.FilledQty - t.ExitedQty;
			if (State == State.Realtime && t.LiveFill)
				qty = BotExits.ProtectQty(t.Dir, qty, AccountQty());
			if (qty <= 0)
				return;
			if (t.StopW == null) t.StopW = new BotOrderWatch();
			if (t.TargetW == null) t.TargetW = new BotOrderWatch();
			long px;
			if (BotExits.NeedsSend(t.StopW, t.Trail.Stop, qty, out px))
				PlaceStop(t, px, qty);
			if (BotExits.NeedsSend(t.TargetW, t.Trail.Target, qty, out px))
				PlaceTarget(t, px, qty);
		}

		/// <summary>Cuántos contratos puede cerrar el bot: lo que le queda; en tiempo real, nunca más de lo que la cuenta tiene en su
		/// dirección.</summary>
		private int ExitQty(BotTrade t)
		{
			int left = t.FilledQty - t.ExitedQty;
			if (State != State.Realtime || !t.LiveFill)
				return left;
			return BotExits.SafeExitQty(t.Dir, left, AccountQty());
		}

		/// <summary>La posición de la cuenta en el instrumento (solo lectura): + comprado, - vendido, 0 sin posición.</summary>
		private int AccountQty()
		{
			Position p = PositionsAccount != null && PositionsAccount.Length > 0 ? PositionsAccount[0] : null;
			if (p == null || p.MarketPosition == MarketPosition.Flat)
				return 0;
			return p.MarketPosition == MarketPosition.Long ? p.Quantity : -p.Quantity;
		}

		/// <summary>Cada tick con la posición abierta (tiempo real): si la cuenta ya no tiene la posición del bot durante 2 s, el usuario
		/// la cerró a mano (ManualClose; devuelve true). Si el usuario canceló el stop y la cuenta sigue en posición, a los 2 s avisa
		/// fuerte que la posición quedó sin el stop del bot. No lo repone: el bot no ve un stop que el usuario haya puesto aparte, y
		/// dos stops ejecutados darían vuelta la cuenta.</summary>
		private bool WatchManual(BotTrade t)
		{
			if (State != State.Realtime || !t.LiveFill)
				return false;
			DateTime now = DateTime.UtcNow;
			int left = t.FilledQty - t.ExitedQty;
			if (BotExits.SafeExitQty(t.Dir, left, AccountQty()) <= 0)
			{
				if (t.FlatSinceUtc == DateTime.MinValue) t.FlatSinceUtc = now;
				else if ((now - t.FlatSinceUtc).TotalSeconds >= BotExits.ManualGraceSeconds)
				{
					ManualClose(t);
					return true;
				}
				return false;
			}
			t.FlatSinceUtc = DateTime.MinValue;
			if (t.StopW != null && t.StopW.CancelledByUser && t.StopGoneUtc != DateTime.MinValue
				&& (now - t.StopGoneUtc).TotalSeconds >= BotExits.ManualGraceSeconds)
			{
				t.StopGoneUtc = DateTime.MinValue;     // se avisa una vez
				AddNote(t, "stop cancelado a mano " + NowNy().ToString("HH:mm:ss", Inv) + "; la posición quedó sin el stop del bot");
				string msg = "MNQBotH2 " + AccountLabel() + ": cancelaste el stop del bot y la posición sigue abierta SIN ese stop. Si no pusiste"
					+ " uno propio, poné uno o cerrá la posición (el bot sale igual a las " + ExitClock(t) + ").";
				Print(msg);
				Alert("MNQBotH2_sin_stop", Priority.High, msg, Path.Combine(Core.Globals.InstallDir, "sounds", "Alert4.wav"), 0, Brushes.DarkRed, Brushes.White);
				WriteTradesFile();
			}
			return false;
		}

		/// <summary>El usuario cerró a mano la posición del bot. Se cancela lo que quede del bot, se registra CERRADA_MANUAL (el bot no
		/// conoce el precio de esa salida: la ve el saldo de la cuenta) y la estrategia se apaga: para NinjaTrader sigue en posición y,
		/// al cierre de la sesión o ante un error, mandaría una salida que dejaría la cuenta al revés.</summary>
		private void ManualClose(BotTrade t)
		{
			AddNote(t, "posición cerrada a mano " + NowNy().ToString("HH:mm:ss", Inv) + "; el bot no conoce el precio de esa salida");
			CancelExits(t);
			t.Open = false;
			t.Done = true;
			t.Reason = "CERRADA_MANUAL";
			current = null;
			WriteTradesFile();
			string msg = "MNQBotH2 " + AccountLabel() + ": cerraste la posición a mano; el bot se apaga para no mandar una salida sobre una posición"
				+ " que ya no existe. Volvé a activarlo antes de la próxima rueda.";
			Print(msg);
			Log(msg, LogLevel.Warning);
			Alert("MNQBotH2_manual", Priority.High, msg, Path.Combine(Core.Globals.InstallDir, "sounds", "Alert4.wav"), 0, Brushes.DarkOrange, Brushes.Black);
			if (Position.MarketPosition != MarketPosition.Flat)
			{
				stopping = true;
				SetState(State.Terminated);
			}
		}

		/// <summary>0.8.1: al apagarse la estrategia, cancela cada orden de ENTRADA suya que siga en el mercado (BotExits.EntryLeftAtStop):
		/// apagado, el bot no pondría el stop si se ejecuta (09/12, 50K-Warning). El stop y el objetivo de una posición abierta no se
		/// tocan. Lo anota en el registro y lo avisa en la ventana de salida y en el registro de NinjaTrader.</summary>
		private void CancelLeftEntries()
		{
			try
			{
				foreach (BotTrade t in trades)
				{
					Order o = t.EntryOrder;
					if (o == null || !BotExits.EntryLeftAtStop(wentRealtime, o.IsBacktestOrder, MapState(o.OrderState), o.Quantity, o.Filled))
						continue;
					if (!CancelEntryAtStop(o))
						continue;
					string when = clock.Describe(DateTime.UtcNow).NyLocal.ToString("HH:mm:ss", Inv);
					int left = o.Quantity - o.Filled;
					AddNote(t, "orden de entrada cancelada al apagar el bot " + when + (o.Filled > 0 ? " (faltaban " + left + " de " + o.Quantity + "; el stop y el objetivo de lo ejecutado quedan)" : ""));
					if (o.Filled == 0 && t.FilledQty == 0)
					{
						t.Reason = "CANCELADA_AL_APAGAR";
						t.Done = true;
						if (ReferenceEquals(current, t)) current = null;
					}
					string msg = "MNQBotH2 " + AccountLabel() + ": al apagarse pidió cancelar su orden de entrada pendiente (" + t.Setup + " " + t.Side + " x" + left
						+ "); apagado no podría poner el stop. Confirmalo en la pestaña Órdenes.";
					Print(msg);
					Log(msg, LogLevel.Warning);
				}
			}
			catch (Exception ex)
			{
				lastError = "al apagar: " + ex.Message;
				Print("MNQBotH2 " + AccountLabel() + ": NO pude cancelar la orden de entrada al apagar (" + ex.Message + "); revisá la pestaña Órdenes.");
			}
		}

		/// <summary>OnOrderUpdate de una salida del bot: el estado pasa por BotOrderWatch; si revela que el usuario la tocó, se anota.</summary>
		private void OnExitOrder(BotTrade t, Order order, bool isStop, double limitPrice, double stopPrice, int quantity, int filled, OrderState orderState)
		{
			Order prev = isStop ? t.StopOrder : t.TargetOrder;
			if (isStop) t.StopOrder = order; else t.TargetOrder = order;
			BotOrderWatch w = isStop ? t.StopW : t.TargetW;
			if (w == null)
				return;
			BotOrderState st = MapState(orderState);
			// Otra orden del bot con el mismo nombre después de que la anterior figuró cancelada: NinjaTrader la reemplazó. Se sigue
			// con la nueva (no es una cancelación del usuario ni hay que avisar «sin stop»).
			if (w.Done && prev != null && !ReferenceEquals(prev, order) && (st == BotOrderState.Pending || st == BotOrderState.Live))
			{
				w.Adopt();
				if (isStop) t.StopGoneUtc = DateTime.MinValue;
			}
			double price = isStop ? stopPrice : limitPrice;
			long px = price > 0 ? PriceGrid.ToTicks(price, tickSize) : (w.HasLive ? w.Live : w.Requested);
			// En un cambio en curso, el precio pedido (el 08/12 el trace lo mostró así: stopPriceChanged=26679 con el precio viejo informado).
			long asked = 0;
			if (st == BotOrderState.Pending)
			{
				double a = isStop ? order.StopPriceChanged : order.LimitPriceChanged;
				if (a > 0) asked = PriceGrid.ToTicks(a, tickSize);
			}
			BotOrderNews news = w.Update(st, px, Math.Max(0, quantity - filled), asked);
			if (news == BotOrderNews.ManualChange)
			{
				string what = isStop ? "stop" : "objetivo";
				long shown = w.UserAsked > 0 ? w.UserAsked : w.Live;
				AddNote(t, what + " movido a mano " + NowNy().ToString("HH:mm:ss", Inv) + " (" + P(shown) + "); el bot ya no lo mueve");
				Print("MNQBotH2 " + AccountLabel() + ": " + what + " movido a mano a " + Price(shown) + "; el bot lo deja ahí (sí sale a las " + ExitClock(t) + ")");
				WriteTradesFile();
			}
			else if (news == BotOrderNews.ManualCancel && isStop && t.Open && !t.Done)
				t.StopGoneUtc = DateTime.UtcNow;    // WatchManual decide a los 2 s: cierre a mano o reponer el stop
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

		private static void AddNote(BotTrade t, string text)
		{
			t.Note = t.Note.Length > 0 ? t.Note + " | " + text : text;
		}

		/// <summary>La hora de la salida por tiempo de esa operación, para los avisos: 15:55 (Nueva York) o, de noche, 02:55 (Argentina).</summary>
		private static string ExitClock(BotTrade t)
		{
			return t.Night ? "02:55 hora argentina" : "15:55";
		}

		/// <summary>El nombre corto del setup en el panel.</summary>
		private static string SetupShort(string setup)
		{
			return setup == BotE2Day.Setup ? "E2S" : (setup == BotNight.Setup ? "E2S noche" : "H2");
		}
		#endregion

		#region Eventos de órdenes (registran; con la posición abierta mantienen el stop y el objetivo)
		protected override void OnOrderUpdate(Order order, double limitPrice, double stopPrice, int quantity, int filled, double averageFillPrice,
			OrderState orderState, DateTime time, ErrorCode error, string nativeError)
		{
			try
			{
				BotTrade t = current;
				if (t == null || order == null) return;
				if (order.FromEntrySignal == t.Signal && (order.Name == StopName || order.Name == TargetName))
				{
					OnExitOrder(t, order, order.Name == StopName, limitPrice, stopPrice, quantity, filled, orderState);
					if (orderState == OrderState.Rejected)
					{
						AddNote(t, order.Name + " rechazada: " + error + " " + nativeError);
						WriteTradesFile();
					}
				}
				else if (order.Name == t.Signal)
				{
					t.EntryOrder = order;
					if (orderState == OrderState.Rejected)
					{
						t.Reason = "RECHAZADA"; t.Note = "entrada rechazada: " + error + " " + nativeError; t.Done = true; current = null;
						WriteTradesFile();
					}
					else if (orderState == OrderState.Cancelled && t.FilledQty == 0)
					{
						t.Reason = t.CancelSent ? (t.Night ? "CANCELADA_0255" : "CANCELADA_1530") : "CANCELADA"; t.Done = true; current = null;
						WriteTradesFile();
					}
				}
				else if (order.FromEntrySignal == t.Signal && orderState == OrderState.Rejected)
				{
					AddNote(t, order.Name + " rechazada: " + error + " " + nativeError);
					WriteTradesFile();
				}
			}
			catch (Exception ex) { lastError = "orden: " + ex.Message; }
		}

		protected override void OnExecutionUpdate(Execution execution, string executionId, double price, int quantity, MarketPosition marketPosition,
			string orderId, DateTime time)
		{
			try
			{
				BotTrade t = current;
				if (t == null || execution == null || execution.Order == null) return;
				bool a, i;
				DateTime nyTime = clock.Describe(TimeConv.ToUtc(time, ntTz, out a, out i)).NyLocal;
				if (execution.Order.Name == t.Signal)
				{
					if (t.FilledQty == 0)
					{
						t.FillNy = nyTime;
						// stop y objetivo desde el precio real de entrada (en Sim101 puede ser mejor que el límite; a mercado, distinto del teórico)
						t.Trail = new BotTrail(t.Dir, PriceGrid.ToTicks(price, tickSize), t.Tpl);
						t.LiveFill = State == State.Realtime;
					}
					t.FilledQty += quantity;
					t.EntryValue += price * quantity;
					t.Open = true;
					SyncExits(t);         // coloca el stop y el objetivo (o suma la ejecución parcial a su cantidad)
				}
				else if (execution.Order.FromEntrySignal == t.Signal)
				{
					t.ExitedQty += quantity;
					t.ExitValue += price * quantity;
					t.ExitOrder = execution.Order.Name;
					t.ExitNy = nyTime;
					if (t.ExitedQty >= t.FilledQty)
					{
						t.Open = false;
						t.Done = true;
						t.Reason = ExitReason(t);
						current = null;
						CancelExits(t);   // lo que quede del stop o del objetivo (cancelación del bot, no del usuario)
					}
					else
						SyncExits(t);     // salida parcial: la otra orden baja a lo que queda de la posición
				}
				WriteTradesFile();
			}
			catch (Exception ex) { lastError = "ejecución: " + ex.Message; }
		}

		private static string ExitReason(BotTrade t)
		{
			string n = t.ExitOrder ?? "";
			if (n == StopName)
				return t.StopW != null && t.StopW.Manual ? "STOP_MANUAL" : (t.Trail != null && t.Trail.Active ? "STOP_MOVIDO" : "STOP");
			if (n == TargetName) return t.TargetW != null && t.TargetW.Manual ? "OBJETIVO_MANUAL" : "OBJETIVO";
			if (n == TimeExitName || n == NightTimeExitName) return "TIEMPO";
			if (n == FlatExitName) return "FLAT_1640";
			if (n == NightFlatExitName) return "FLAT_0305";
			if (n == "Exit on session close") return "CIERRE_SESION";
			return "OTRA:" + n;
		}
		#endregion

		#region Panel
		private void DrawInfo()
		{
			if (InfoPanel == MnqPanelMode.Oculto)
				return;
			string text;
			if (RunMode == BotMode.Observar)
			{
				text = ObserveText();
				if (lastError != null) text += "\nerror: " + lastError;
				Draw.TextFixed(this, "MNQBotH2_panel", text, PanelPosition, Brushes.White, panelFont, Brushes.Transparent, Brushes.Black, 75);
				return;
			}
			// La cuenta: las de simulación con su nombre; una real, con su alias y la palabra REAL (ENSAYO = modo de cuenta real en simulación).
			string head = "BOT " + ActiveSetups() + " · " + (RunMode == BotMode.OrdenesCuentaReal ? (AccountAllowed() ? "ENSAYO " : "REAL ") : "") + AccountLabel()
				+ " · " + PlanText();
			string why = BlockReason();
			string cur = current == null ? "" : SetupShort(current.Setup) + " ";
			// Con la posición cerrada: si hoy el saldo no deja abrir, se avisa ahora y no recién cuando llegue la señal.
			string noEntry = why == null && (current == null || current.Done) && RunMode == BotMode.OrdenesCuentaReal && State == State.Realtime
				? BotAccounts.EntryLock(TradePlan, AccountBalance(), AccountFloor, SwitchRoomUsd) : null;
			if (why != null) text = head + " · " + why;
			else if (!TradeH2 && !IncludeE2S && !TradeNight) text = head + " · ningún setup opera (activá «Sumar E2S», «Operar H2» u «Operar la noche»)";
			else if (noEntry != null) text = head + " · NO ABRE: " + noEntry;
			else if (current != null && current.Open && current.Trail != null)
				text = head + " · EN POSICIÓN " + cur + current.Side + " x" + current.FilledQty + " · stop " + ExitText(current.StopW, current.Trail.Stop)
					+ " · objetivo " + ExitText(current.TargetW, current.Trail.Target);
			else if (current != null && !current.Done)
				text = head + (current.Setup != H2Version
					? " · A MERCADO " + SetupShort(current.Setup) + " " + current.Side + " x" + current.Tpl.Quantity
					: " · LÍMITE H2 " + current.Side + " " + Price(current.Level) + " x" + current.Tpl.Quantity + " hasta 15:30");
			else
			{
				// Lo último del día entre lo que opera; lo que solo se observa (H2 simulado) no va al renglón. La noche lleva la fecha
				// operativa siguiente (el día de la cuenta): por eso vale también una fecha posterior a la del último día armado.
				BotTrade last = null;
				for (int i = trades.Count - 1; i >= 0 && last == null; i--)
					if (trades[i].Shadow == null && (trades[i].Setup != H2Version || TradeH2)) last = trades[i];
				text = head + (last != null && active != null && last.TradeDate >= active.TradeDate
					? " · hoy: " + SetupShort(last.Setup) + " " + (last.Reason.Length > 0 ? last.Reason.Replace('_', ' ') : "orden enviada")
						+ (last.Reason == "BLOQUEADA" && last.Note.Length > 0 ? " — " + last.Note : "")     // una señal que no se operó: se dice por qué
					: " · esperando una señal");
			}
			if (InfoPanel == MnqPanelMode.Completo)
			{
				text += "\nv" + BotVersion + " · " + ActiveSetups() + " · plantilla por estructura, stop al 50 %, salida 15:55 ET" + (TradeNight ? " (de noche, 02:55 hora argentina)" : "")
					+ " · stop y objetivo movibles a mano · una posición a la vez · filas del registro: " + trades.Count
					+ (outOfOrder > 0 ? " · minutos fuera de orden " + outOfOrder : "");
				if (TradeNight)
					text += "\n" + NightText();
				if (RunMode == BotMode.OrdenesCuentaReal && State == State.Realtime)
				{
					double bal = AccountBalance();
					text += "\ncuenta: saldo " + (double.IsNaN(bal) ? "?" : bal.ToString("#,##0.##", Ar)) + " · límite de pérdida " + AccountFloor.ToString("#,##0.##", Ar)
						+ " · margen " + (double.IsNaN(bal) ? "?" : (bal - AccountFloor).ToString("#,##0.##", Ar)) + " (para abrir hacen falta "
						+ BotAccounts.RoomNeeded(PlanNow()).ToString("#,##0", Ar) + ")";
				}
				if (!TradeH2)
				{
					int nObs = 0;
					double uObs = 0;
					foreach (BotTrade x in trades)
					{
						if (x.Setup != H2Version || x.Shadow == null || !x.Shadow.Filled || !x.Shadow.Done) continue;
						nObs++;
						uObs += x.Shadow.NetUsd(tickValue, CommissionPerContract);
					}
					text += "\nH2 solo observado (simulado, sin órdenes): " + nObs.ToString(Ar) + " op. " + Usd(uObs);
				}
			}
			if (lastError != null) text += "\nerror: " + lastError;
			Draw.TextFixed(this, "MNQBotH2_panel", text, PanelPosition, Brushes.White, panelFont, Brushes.Transparent, Brushes.Black, 75);
		}

		/// <summary>El stop o el objetivo en el renglón: el precio vivo de la orden; «a mano» si el usuario lo movió (el bot ya no lo
		/// toca); «sin stop» / «sin objetivo» si se canceló y todavía no se repuso.</summary>
		private string ExitText(BotOrderWatch w, long rulePx)
		{
			if (w == null || (!w.HasLive && !w.Busy))
				return w != null && w.CancelledByUser ? "CANCELADO" : Price(rulePx);
			if (w.Done && w.CancelledByUser)
				return "CANCELADO";
			return Price(w.HasLive ? w.Live : w.Requested) + (w.Manual ? " a mano" : "");
		}

		/// <summary>Los setups que operan (o que suman en la 50K simulada): E2S si está sumado, H2 solo con «Operar H2» en Sí.</summary>
		private string ActiveSetups()
		{
			string day = TradeH2 && IncludeE2S ? "H2 + E2S" : (IncludeE2S ? "E2S" : (TradeH2 ? "H2" : ""));
			if (TradeNight) return day.Length > 0 ? day + " + noche" : "E2S noche";
			return day.Length > 0 ? day : "(sin setups)";
		}

		/// <summary>0.9.0, panel Completo con «Operar la noche (Asia)» en Sí: la última noche que el bot vio y por qué opera o no.</summary>
		private string NightText()
		{
			NightData n = lastNight;
			if (n == null)
				return "noche (21:00 a 03:00 hora argentina, domingo a jueves): todavía no llegó ningún precio de la franja (la gráfica necesita el horario completo, ETH)";
			string head = "noche del " + n.Night.ToString("dd/MM", Inv) + ": ";
			if (n.E2 == null)
				return head + "no evaluable — " + n.Note;
			return head + n.Note + (n.E2.HasEvent ? " · ruptura del " + (n.E2.Direction > 0 ? "máximo" : "mínimo") : " · sin ruptura (vale hasta las 02:30)");
		}

		/// <summary>Modo Observar: cuánto habría ganado y en cuántos días (50K simulada desde 50.000); Completo agrega el detalle.</summary>
		private string ObserveText()
		{
			BotLucidSim a = lucid;
			string who = ActiveSetups() + " observa (sin órdenes)";
			if (a == null) return who;
			string text = who + " · " + BotPlans.Label(TradePlan) + " · " + Usd(a.Profit) + " USD en " + a.Days.ToString(Ar)
				+ (a.Days == 1 ? " día" : " días") + " · " + a.Trades.ToString(Ar) + " op.";
			if (a.Result == "PASA") text += " · PASA el día " + a.EndDay.ToString(Ar);
			else if (a.Result == "QUEMADA") text += " · QUEMADA el día " + a.EndDay.ToString(Ar);
			foreach (BotTrade t in new[] { shadow, shadowE2, shadowNight })
			{
				if (t == null || t.Done || t.Shadow == null || !CountsInAccount(t)) continue;   // H2 solo observado no va al renglón
				string name = SetupShort(t.Setup);
				text += t.Shadow.Filled
					? " · hoy " + name + " " + t.Side + " x" + t.Tpl.Quantity.ToString(Ar) + " simulada, stop " + Price(t.Shadow.Trail.Stop)
					: " · hoy " + name + " límite " + t.Side + " " + Price(t.Level) + " simulado";
			}
			if (InfoPanel == MnqPanelMode.Completo)
			{
				// Cuánto aportó cada setup en los días ya sumados (las operaciones del día en curso todavía no cuentan).
				int nH2 = 0, nE2 = 0, nNight = 0;
				double uH2 = 0, uE2 = 0, uNight = 0;
				foreach (BotTrade x in trades)
				{
					if (x.Void || x.Shadow == null || !x.Shadow.Filled || !x.Shadow.Done || lastDay == DateTime.MinValue || x.TradeDate > lastDay) continue;
					double one = x.Shadow.NetUsd(tickValue, CommissionPerContract);
					if (x.Setup == BotE2Day.Setup) { nE2++; uE2 += one; }
					else if (x.Setup == BotNight.Setup) { nNight++; uNight += one; }
					else { nH2++; uH2 += one; }
				}
				if (IncludeE2S || !TradeH2)
					text += "\n" + (TradeH2 ? "H2 " : "H2 solo observado, no suma: ") + nH2.ToString(Ar) + " op. " + Usd(uH2)
						+ (IncludeE2S ? " · E2S (ruptura del máximo o mínimo de ayer) " + nE2.ToString(Ar) + " op. " + Usd(uE2) : "");
				if (TradeNight)
					text += "\nE2S de noche (21:00 a 03:00 hora argentina) " + nNight.ToString(Ar) + " op. " + Usd(uNight) + " · " + NightText();
				text += "\n" + BotPlans.AccountSize(TradePlan) + " simulada: " + a.Balance.ToString("#,##0.##", Ar) + (a.Finished ? "" : " (faltan " + Math.Max(0, a.TargetUsd - a.Profit).ToString("#,##0.##", Ar) + ")")
					+ " · MLL " + a.MllLevel.ToString("#,##0.##", Ar) + " · ganadoras " + a.Wins.ToString(Ar) + "/" + a.Trades.ToString(Ar)
					+ " · peor caída " + a.MaxDrawdown.ToString("#,##0.##", Ar)
					+ (firstDay == DateTime.MinValue ? "" : " · " + firstDay.ToString("dd/MM", Inv) + "–" + lastDay.ToString("dd/MM", Inv));
				text += "\nv" + BotVersion + " · " + ActiveSetups() + " · comisión " + CommissionPerContract.ToString("0.##", Ar)
					+ " por contrato · reglas del backtest (límite atravesado, 1 tick de deslizamiento)";
			}
			return text;
		}

		private static string Usd(double v)
		{
			return v.ToString("+#,##0;-#,##0;0", Ar);
		}
		#endregion

		#region Registro
		private string ModeName()
		{
			return State == State.Historical ? "HISTORICO" : "TIEMPO_REAL";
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

		/// <summary>Las mismas columnas que h2_grafica_*.csv de MNQH2: tools/h2_cruce.py --grafica compara la señal con Python.</summary>
		private void WriteSignalsFile()
		{
			if (signalsLog == null)
				return;
			var sb = new StringBuilder();
			sb.AppendLine("version,indicador,fecha,referencia,nota,vah,val,u_ticks,salida_ticks,entrada_off_ticks,stop_off_ticks,resultado,lado,aceptacion_ny,"
				+ "entrada_ny,entrada,stop,objetivo,riesgo_ticks,recompensa_ticks,plantilla_50k,plantilla_25k,dia_completo");
			foreach (DayData d in days.Values)
			{
				H2Day h = d.H2;
				if (h == null && d.RefNote.Length == 0) continue;
				H2Signal s = h == null ? null : h.Signal;
				sb.AppendLine(string.Join(",", new[]
				{
					H2Version, "bot-" + BotVersion, d.TradeDate.ToString("yyyy-MM-dd", Inv), d.RefDate, Csv(d.RefNote),
					h == null ? "" : P(h.Vah), h == null ? "" : P(h.Val), double.IsNaN(d.U) ? "" : d.U.ToString("0.##", Inv),
					h == null ? "" : h.ProbeTicks.ToString(Inv), h == null ? "" : h.EntryOffsetTicks.ToString(Inv), h == null ? "" : h.StopOffsetTicks.ToString(Inv),
					h == null ? "sin_referencia" : (d.Done || s != null ? h.Reason : "en_curso"),
					s == null ? "" : s.Side, s == null ? "" : s.AcceptNy.ToString("yyyy-MM-dd HH:mm", Inv), s == null ? "" : s.FillNy.ToString("yyyy-MM-dd HH:mm", Inv),
					s == null ? "" : P(s.Entry), s == null ? "" : P(s.Stop), s == null ? "" : P(s.Target),
					s == null ? "" : s.RiskTicks.ToString(Inv), s == null ? "" : s.RewardTicks.ToString(Inv),
					s == null ? "" : Csv(s.Direction > 0 ? d.BuyTpl : d.SellTpl), "",
					d.Done ? (IsComplete(d) ? "1" : "0") : ""
				}));
			}
			WriteAtomic(signalsLog, sb.ToString(), true);
		}

		/// <summary>Una fila por aceptación (orden enviada o motivo para no enviarla). Lo compara tools/bot_contraste.py.</summary>
		private void WriteTradesFile()
		{
			if (!WriteLog || evidenceDir == null)
				return;
			// El modo y la cuenta se leen al escribir: en modo Observar el archivo se llama ..._OBSERVAR_... (operaciones simuladas);
			// con órdenes y una cuenta que no pasa su candado, ..._BLOQUEADA_... y no hay órdenes. Una cuenta real va con su ALIAS
			// (AccountLabel), nunca con su identificador: ni en el nombre del archivo ni en la columna cuenta.
			string who = RunMode == BotMode.Observar ? "OBSERVAR" : (AccountLock() == null ? AccountLabel() : "BLOQUEADA");
			string tradesLog = Path.Combine(evidenceDir, "bot_h2_operaciones_" + who + "_" + InstrumentFileName() + ".csv");
			var sb = new StringBuilder();
			sb.AppendLine("version,bot,cuenta,modo,plan,fecha,lado,aceptacion_ny,limite,estructura_ticks,plantilla,cantidad,stop_inicial,objetivo,orden_ny,"
				+ "ejecucion_ny,entrada,cantidad_ejecutada,movimientos_stop,ultimo_stop,salida_ny,salida,orden_salida,motivo,ticks_por_contrato,usd_bruto,"
				+ "comision,usd_neto,nota,setup");
			string acct = RunMode == BotMode.Observar ? "OBSERVAR" : AccountLabel();
			foreach (BotTrade t in trades)
			{
				// Cerrada por el bot entera. Una posición cerrada a mano (toda o en parte) no tiene resultado acá: el bot no ve esa
				// salida (CERRADA_MANUAL; el resultado lo da el saldo de la cuenta).
				bool closed = t.Done && t.ExitedQty > 0 && t.ExitedQty >= t.FilledQty;
				long ticks = closed ? (long)Math.Round((t.ExitAvg - t.EntryAvg) * t.Dir / tickSize) : 0;
				long lastStop = t.StopW != null && t.StopW.Live != 0 ? t.StopW.Live : (t.Trail == null ? 0 : t.Trail.Stop);
				double gross = closed ? (t.ExitAvg - t.EntryAvg) * t.Dir * pointValue * t.FilledQty : 0;
				double comm = closed ? CommissionPerContract * t.FilledQty : 0;
				string reason = t.Reason.Length > 0 ? t.Reason : (t.Open ? "EN_POSICION" : "ORDEN_ACTIVA");
				sb.AppendLine(string.Join(",", new[]
				{
					// una fila simulada (H2 solo observado) dentro del registro de una cuenta lleva OBSERVAR: bot_contraste.py la separa
					H2Version, BotVersion, t.Shadow != null ? "OBSERVAR" : Csv(acct), t.Mode, BotPlans.Label(t.Plan), t.TradeDate.ToString("yyyy-MM-dd", Inv), t.Side,
					t.AcceptNy.ToString("yyyy-MM-dd HH:mm", Inv), P(t.Level), t.StructuralTicks.ToString(Inv), t.Tpl == null ? "-" : t.Tpl.Name,
					t.Tpl == null ? "" : t.Tpl.Quantity.ToString(Inv), t.Tpl == null ? "" : P(t.StopInit), t.Tpl == null ? "" : P(t.Target),
					t.Signal.Length == 0 ? "" : t.SubmitNy.ToString("yyyy-MM-dd HH:mm:ss", Inv),
					t.FilledQty == 0 ? "" : t.FillNy.ToString("yyyy-MM-dd HH:mm:ss", Inv), t.FilledQty == 0 ? "" : t.EntryAvg.ToString("0.00", Inv),
					// movimientos: los cambios de precio que el bot envió de verdad (desde la 0.7.0; con el stop a mano, los de antes)
					t.FilledQty.ToString(Inv), t.Trail == null ? "" : (t.StopW != null ? t.StopW.Changes : t.Trail.Moves).ToString(Inv), t.Trail == null ? "" : P(lastStop),
					t.ExitedQty == 0 ? "" : t.ExitNy.ToString("yyyy-MM-dd HH:mm:ss", Inv), t.ExitedQty == 0 ? "" : t.ExitAvg.ToString("0.00", Inv),
					Csv(t.ExitOrder), reason, closed ? ticks.ToString(Inv) : "", closed ? gross.ToString("0.00", Inv) : "",
					closed ? comm.ToString("0.00", Inv) : "", closed ? (gross - comm).ToString("0.00", Inv) : "", Csv(t.Note), t.Setup
				}));
			}
			WriteAtomic(tradesLog, sb.ToString());
		}

		/// <summary>Escribe el archivo entero y lo reemplaza de una vez. El temporal es propio de la instancia: con un bot por cuenta,
		/// varias instancias escriben a la vez. shared = el archivo de señales, que todas las instancias del mismo instrumento
		/// escriben con el mismo contenido: si otra lo está reemplazando en ese instante, alcanza con que el archivo exista.</summary>
		private void WriteAtomic(string path, string text, bool shared = false)
		{
			string tmp = path + "." + tmpTag + ".tmp";
			try
			{
				File.WriteAllText(tmp, text, new UTF8Encoding(false));
				for (int attempt = 0; ; attempt++)
				{
					try
					{
						if (File.Exists(path)) File.Replace(tmp, path, null);
						else File.Move(tmp, path);
						return;
					}
					catch (IOException)
					{
						if (attempt >= 2)
						{
							if (shared && File.Exists(path)) return;
							throw;
						}
						System.Threading.Thread.Sleep(20);
					}
				}
			}
			catch (Exception ex)
			{
				lastError = "registro: " + ex.Message;
			}
			finally
			{
				try { if (File.Exists(tmp)) File.Delete(tmp); } catch (Exception) { }
			}
		}

		private static string Csv(string s)
		{
			if (string.IsNullOrEmpty(s)) return "";
			return s.IndexOfAny(new[] { ',', '"', '\n' }) < 0 ? s : "\"" + s.Replace("\"", "\"\"") + "\"";
		}
		#endregion

		#region Utilidades
		private DateTime NowNy()
		{
			bool a, i;
			return clock.Describe(TimeConv.ToUtc(Times[1][0], ntTz, out a, out i)).NyLocal;
		}

		private string Price(long ticks) { return (ticks * tickSize).ToString("#,##0.00", Ar); }
		private string P(long ticks) { return (ticks * tickSize).ToString("0.##", Inv); }
		private string Pts(double ticks) { return (ticks * tickSize).ToString("0.##", Ar); }

		private static DateTime PreviousWeekday(DateTime d)
		{
			d = d.AddDays(-1);
			while (d.DayOfWeek == DayOfWeek.Saturday || d.DayOfWeek == DayOfWeek.Sunday) d = d.AddDays(-1);
			return d;
		}

		private DayType LookupDayType(DateTime tradeDate)
		{
			DayType dt;
			if (dayTypes.TryGetValue(tradeDate, out dt))
				return dt;
			dt = DayType.Regular;
			try
			{
				TradingHours th = Bars.TradingHours;
				if (th == null) dt = DayType.Unknown;
				else if (th.Holidays != null && th.Holidays.ContainsKey(tradeDate)) dt = DayType.Holiday;
				else if (th.PartialHolidays != null && th.PartialHolidays.ContainsKey(tradeDate)) dt = DayType.SpecialClose;
			}
			catch (Exception)
			{
				dt = DayType.Unknown;
			}
			dayTypes[tradeDate] = dt;
			return dt;
		}

		private DateTime FindContractFrom(MasterInstrument mi)
		{
			try
			{
				if (mi.RolloverCollection == null || Instrument.FullName.Contains("##"))
					return DateTime.MinValue;
				foreach (Rollover r in mi.RolloverCollection)
					if (r.ContractMonth.Year == Instrument.Expiry.Year && r.ContractMonth.Month == Instrument.Expiry.Month)
						return r.Date.Date;
			}
			catch (Exception) { }
			return DateTime.MinValue;
		}

		/// <summary>Último día en que este contrato fue el principal: el día anterior al rollover del contrato siguiente (MaxValue si
		/// todavía lo es o no se conoce). Igual que MNQHistoria: después de esa fecha su volumen ya no representa al mercado.</summary>
		private DateTime FindContractTo(MasterInstrument mi)
		{
			try
			{
				if (mi.RolloverCollection == null || Instrument.FullName.Contains("##"))
					return DateTime.MaxValue;
				DateTime best = DateTime.MaxValue, bestMonth = DateTime.MaxValue;
				var exp = new DateTime(Instrument.Expiry.Year, Instrument.Expiry.Month, 1);
				foreach (Rollover r in mi.RolloverCollection)
				{
					var month = new DateTime(r.ContractMonth.Year, r.ContractMonth.Month, 1);
					if (month > exp && month < bestMonth) { bestMonth = month; best = r.Date.Date.AddDays(-1); }
				}
				return best;
			}
			catch (Exception) { }
			return DateTime.MaxValue;
		}
		#endregion

		#region Properties
		[Display(Name = "Modo", Description = "Observar (de fábrica): NO envía ninguna orden; simula la del plan con las reglas del backtest y muestra cuánto habría ganado y en cuántos días. OrdenesSoloSim: envía órdenes, únicamente en Sim101 o Playback101. OrdenesCuentaReal: envía órdenes en la cuenta elegida para esta instancia, solo si completaste el grupo «4. Cuenta real» (alias, autorización y límite de pérdida); en Sim101 / Playback101 es un ensayo.", GroupName = "1. Bot", Order = 0)]
		public BotMode RunMode { get; set; }

		[Display(Name = "Plan (montos por operación)", Description = "P250_350: cuentas de 50K, las plantillas Only50K de NinjaTrader (x2/x5/x10). P150_250: cuentas de 50K con menos riesgo, la del análisis PASE-v1 (x1/x2/x3/x6). P125_175: cuentas de 25K, las plantillas Only25K (x1/x2/x5). P125_175_a_250_350: una 50K para remontar: 125/175 mientras el margen al límite de pérdida sea menor que «Margen para pasar a 250/350» y 250/350 desde ahí; se decide en cada señal. P125_1000: la LucidPro 25K, pierde 125 / gana 1.000 (Pro25K x1/x2/x5: las mismas entradas que 125/175, otra salida; el stop se mueve al llegar a +500). P200_450: cuentas de 50K, pierde 200 / gana 450 (P200 x1/x2/x4/x8: todas las señales del 250/350 y además las de estructura de 251 a 400 ticks; el stop se mueve al 50 % del objetivo). Se elige la de más contratos cuyo stop cubre la estructura.", GroupName = "1. Bot", Order = 1)]
		public BotPlan TradePlan { get; set; }

		[Display(Name = "Sumar E2S", Description = "E2S-v1: ruptura del máximo o del mínimo RTH de ayer antes de las 15:30 ET, a favor (candidato CAND-v1, NO VALIDADO). En modo Observar se simula y se suma con H2 en la 50K simulada. En modo OrdenesSoloSim entra a mercado en la ruptura, solo en Sim101 o Playback101, y una posición a la vez con H2.", GroupName = "1. Bot", Order = 2)]
		public bool IncludeE2S { get; set; }

		[Display(Name = "Operar H2", Description = "No (de fábrica desde la 0.5.0): H2 solo se observa aparte; se simula y se registra, pero no envía órdenes en ningún modo, no suma en la 50K simulada y no ocupa el lugar de E2S. Sí: H2 opera como antes (orden límite en el borde del valor; en modo Observar suma en la 50K simulada). H2 no se confirmó en el contrato ciego y es la pieza que quema la 50K en el backtest.", GroupName = "1. Bot", Order = 3)]
		public bool TradeH2 { get; set; }

		[Display(Name = "Operar la noche (Asia)", Description = "No (de fábrica). Sí: además opera E2S de noche, de 21:00 a 03:00 hora argentina (domingo a jueves): ruptura del máximo o del mínimo de la RTH que acaba de terminar, entradas hasta las 02:30, salida por tiempo 02:55, una operación por noche, con el mismo modo, el mismo plan y las mismas protecciones que de día (E2S-ASIA-v1, 11/12/2026: ventaja chica, una operación cada cuatro noches). La gráfica tiene que tener el horario completo (ETH) y la PC y NinjaTrader tienen que quedar prendidos y conectados. Para operar SOLO de noche, poné «Sumar E2S» y «Operar H2» en No.", GroupName = "1. Bot", Order = 6)]
		public bool TradeNight { get; set; }

		[Range(300, 5000)]
		[Display(Name = "Margen para pasar a 250/350 (USD)", Description = "Solo con el plan P125_175_a_250_350: en cada señal opera 250/350 si el margen de la cuenta (saldo - límite de pérdida) llega a este número y 125/175 si no. 600 de fábrica (lectura REMONTAR-v0). Mínimo 300: es lo que 250/350 necesita para abrir.", GroupName = "1. Bot", Order = 5)]
		public double SwitchRoomUsd { get; set; }

		[Range(0, 100)]
		[Display(Name = "Comisión por contrato (USD, ida y vuelta)", Description = "Para el resultado simulado y el registro (la misma supuesta en el backtest hasta confirmarla).", GroupName = "1. Bot", Order = 4)]
		public double CommissionPerContract { get; set; }

		[Display(Name = "Panel", Description = "Compacto: un renglón (Observar: plan, USD, días y operaciones; con órdenes: cuenta, plan y estado). Completo: además la 50K simulada, versión y reglas. Oculto: sin panel.", GroupName = "2. Gráfica", Order = 0)]
		public MnqPanelMode InfoPanel { get; set; }

		[Display(Name = "Posición del panel", GroupName = "2. Gráfica", Order = 1)]
		public TextPosition PanelPosition { get; set; }

		[Range(8, 24)]
		[Display(Name = "Tamaño de fuente", GroupName = "2. Gráfica", Order = 2)]
		public int PanelFontSize { get; set; }

		[Display(Name = "Registrar en evidencia", Description = "bot_h2_senales_<instrumento>.csv y bot_h2_operaciones_<OBSERVAR|cuenta o alias>_<instrumento>.csv en la carpeta de capturas.", GroupName = "3. Registro", Order = 0)]
		public bool WriteLog { get; set; }

		[Display(Name = "Alias de la cuenta", Description = "Solo para OrdenesCuentaReal. El nombre corto con el que esta cuenta aparece en el panel y en el registro, por ejemplo 50K-A o 25K-sinDLL: 2 a 16 letras, números o guiones. No escribas el identificador de la cuenta.", GroupName = "4. Cuenta real", Order = 0)]
		public string AccountAlias { get; set; }

		[Display(Name = "Autorizo esta cuenta (últimos 4)", Description = "Solo para OrdenesCuentaReal. Los últimos 4 caracteres del nombre de la cuenta elegida para esta instancia: es tu autorización para que el bot envíe órdenes en ESA cuenta. Si no coincide, no envía nada. En Sim101 / Playback101 no hace falta (ensayo).", GroupName = "4. Cuenta real", Order = 1)]
		public string AccountKey { get; set; }

		[Range(0, 10000000)]
		[Display(Name = "Límite de pérdida de la cuenta (MLL, USD)", Description = "Solo para OrdenesCuentaReal. El saldo en el que esta cuenta se pierde (el MLL que muestra Lucid; no la distancia). El bot no abre una operación si el saldo menos este límite no cubre el riesgo del plan + 20 %. Actualizalo cuando Lucid lo suba.", GroupName = "4. Cuenta real", Order = 2)]
		public double AccountFloor { get; set; }
		#endregion
	}
}
