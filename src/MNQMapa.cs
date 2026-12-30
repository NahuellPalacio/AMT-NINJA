// MNQMapa - indicador observador del mapa AMT (NinjaTrader 8).
// NO envía, cancela ni modifica órdenes y NO lee cuentas: solo dibuja contexto, no señales.
// Con una serie de 1 tick (cada operación, sin Tick Replay ni licencias de Order Flow) arma el perfil de volumen RTH de cada
// día con el VolumeProfile de MnqAmtCore.cs (el mismo cálculo de las capturas) y dibuja, para el día de la última vela visible:
//   0.4.0, perfil más grande y legible: filas de precio de alto fijo (5 puntos de fábrica), detrás de las velas, la fila con más
//   volumen marcada como POC, el POC/VAH/VAL de hoy mientras se forman y el día anterior como contorno del mismo lado. Con las
//   aperturas de dos sesiones o más a la vista (gráfica de contexto), un perfil por sesión anclado a su día, el compuesto de las
//   sesiones a la vista y, si se pide, el perfil de cada noche. Los niveles de los estudios siguen saliendo del perfil de 1 tick.
//   área de valor, POC y nodos HVN/LVN del día anterior (regla VOL-v1, src/MapaCore.cs, contrastada con Python)
//   máximo y mínimo de la sesión nocturna · rango inicial (IB) de hoy · VWAP de la RTH (línea)
//   0.2: estudios EST-v1 — mitad del IB y extensiones de 1,5 x IB (E1), máximo y mínimo RTH de ayer (E2), estado de hoy y el
//        porcentaje histórico de evidencia\estudios_resumen.csv (tools/estudios.py). Es contexto medido, no una señal.

#region Using declarations
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.ComponentModel.DataAnnotations;
using System.Globalization;
using System.IO;
using System.Text;
using System.Windows.Media;
using System.Xml.Serialization;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.Gui;
using NinjaTrader.Gui.Chart;
using NinjaTrader.Gui.Tools;
using NinjaTrader.NinjaScript.DrawingTools;
using MnqAmt.Core;
using MnqAmt.Mapa;
#endregion

// This namespace holds indicators in this folder and is required. Do not change it.
namespace NinjaTrader.NinjaScript.Indicators
{
	public class MNQMapa : Indicator
	{
		public const string MapVersion = "0.4.1";   // 0.4.1 (21/12, «el perfil de volumen de 1 min está muy grande»): con el zoom cercano las filas se dividen (20 -> 10, 5, 4, 2, 1 ticks) hasta medir 12 px o menos (en la gráfica de 1 minuto del usuario una fila de 20 ticks medía 50 px); los perfiles en los bordes usan su propio ancho, «Ancho en los bordes» (16 % de fábrica; antes el 28 % de «Ancho máximo», que queda para los perfiles por sesión). El POC que se dibuja sigue siendo la fila de «Alto de la fila» con más volumen. 0.4.0: perfil rediseñado (filas de alto fijo detrás de las velas, POC = fila con más volumen, niveles de hoy en desarrollo, ayer como contorno, un perfil por sesión con compuesto y noche opcional; nodos, IB y objetivos de E1 apagados de fábrica). 0.3.6: Compacto en un renglón (apertura, reingreso en curso, E1 y E2 de hoy, sin precios ni ticks), etiquetas sin precio (el precio aparece al acercar el puntero a la línea; con todo en Completo) y las que se pisan, juntas en una; sin nombre en el renglón de indicadores salvo en Completo; dibujo más liviano (pinceles y textos reutilizados, nada en la prueba de clic, sin leer archivos de estudios en Compacto). 0.3.5: Compacto con menos texto: del contexto breve solo el renglón de la apertura (la noche y anteayer pasan a Completo) y etiquetas de E1 cortas; 0.3.4: perfil de hoy a la izquierda en violeta y gris; POC/VAH/VAL y noche en violeta claro, llenas y gruesas; 0.3.3: reingreso en el renglón Contexto, hechos publicados al instante, conteos de E1-v2 y "Stop A teórico"; 0.3.2: panel Compacto corto (lectura breve) y nombre corto en la gráfica; 0.3.1: E1-v2 (objetivo y stop A, sin la mitad del IB); 0.3.0: contexto CTX-v1; 0.2.0: E1/E2
		private static readonly CultureInfo Ar = CultureInfo.GetCultureInfo("es-AR");
		private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

		// Nombre en el renglón de indicadores de la gráfica: vacío mientras corre en la gráfica con el panel en Compacto u Oculto (menos
		// texto); con el panel en Completo, la «Etiqueta» (Name). Fuera de la gráfica (ventana Indicadores, que trabaja con copias que no
		// pasan de SetDefaults/Configure) siempre con nombre, para identificarlo.
		public override string DisplayName
		{
			get
			{
				bool onChart = State == State.DataLoaded || State == State.Historical || State == State.Transition || State == State.Realtime;
				return onChart && InfoPanel != MnqPanelMode.Completo ? string.Empty : (string.IsNullOrEmpty(Name) ? "MNQMapa" : Name);
			}
		}

		/// <summary>Etiqueta de un nivel: corta (Compacto), larga (Completo) y lo que va después del precio en Completo.</summary>
		private struct MapLabel
		{
			public double Pos;          // dónde va, en ticks (el POC por fila cae en el centro de su fila)
			public long Lo, Hi;         // precio que muestra: uno solo (Lo = Hi) o el rango de la fila
			public string Short, Long, Suffix;
		}

		/// <summary>Una sesión con perfil y las velas donde empiezan su RTH y su noche (-1 = no hay), con sus x en pantalla.</summary>
		private struct SessItem
		{
			public MapSnapshot S;
			public int Rth, Night;
			public float XRth, XNight, XEnd;
		}

		private sealed class DayData
		{
			public DateTime TradeDate;
			// Nombre completo: NinjaTrader tiene su propio VolumeProfile en este espacio de nombres.
			public readonly MnqAmt.Core.VolumeProfile Rth = new MnqAmt.Core.VolumeProfile();
			// Perfil de la noche previa (18:00 -> 09:30 ET); solo se llena si se pidió «Perfil de la noche».
			public readonly MnqAmt.Core.VolumeProfile NightVp = new MnqAmt.Core.VolumeProfile();
			public int NightVersion, NightRowsVersion = -1;
			public ProfileRows NightRows;
			public long NightLow;                 // 0.4.1: el perfil de 1 tick de esas filas (para dividirlas con el zoom cercano)
			public long[] NightVol = new long[0];
			public DateTime FirstNy = DateTime.MaxValue, LastNy = DateTime.MinValue;
			public bool HasOpen, HasOvernight, HasIb, Done;
			public long OpenTicks, OvernightHigh, OvernightLow, IbHigh, IbLow;
			public int Version, PublishedVersion = -1;
			public CtxLevels Levels;           // niveles RTH al terminar el día (para la lectura de contexto de los días siguientes)
			public OvernightVisits Night;      // visitas de la noche previa a esta fecha al POC/VAH/VAL del día hábil anterior
			public bool NightTried;
			public E1Tracker E1;               // E1-v2: ruptura del IB, objetivo y stop A (null si el IB no está completo en la gráfica)
			public bool E1Tried;
			public ReentryTracker Reentry;     // reingreso desde abajo (solo si abrió debajo del VAL de ayer y la RTH se cargó desde las 09:30)
			public bool ReentryTried;
		}

		// Hilo de datos
		private SessionClock clock;
		private TimeZoneInfo ntTz;
		private double tickSize;
		private DateTime contractFrom = DateTime.MinValue;
		private readonly Dictionary<DateTime, DayData> days = new Dictionary<DateTime, DayData>();
		private readonly Dictionary<DateTime, DayType> dayTypes = new Dictionary<DateTime, DayType>();
		private DayData rthDay, lastDay;
		private long winFrom, winTo;              // minuto (hora de NinjaTrader) para el que vale winSession
		private const long LivePublishTicks = 15 * TimeSpan.TicksPerSecond;
		private long lastLivePublish;             // hora (de NinjaTrader) de la última foto publicada por tiempo, en vivo
		private SessionInfo winSession;
		private DateTime winUtc;
		private string lastError;

		// Fotos inmutables que lee el hilo de la gráfica
		private readonly object snapSync = new object();
		private readonly SortedDictionary<DateTime, MapSnapshot> snapshots = new SortedDictionary<DateTime, MapSnapshot>();
		private DateTime latestSnap = DateTime.MinValue;   // fecha de la foto más reciente (dentro de snapSync)

		// Hilo de la gráfica
		private SharpDX.DirectWrite.TextFormat labelFormat, panelFormat;
		private SharpDX.Direct2D1.StrokeStyle dashStyle;
		private string renderError;
		// Perfil 0.4.0 (hilo de la gráfica). Una fila que en pantalla mediría menos de MinRowPixels se agrupa de a 2, 4, 10...
		// 0.4.1: una que mediría más de MaxRowPixels se divide (RowStep.Shown).
		private const double MinRowPixels = 4.0;
		private const double MaxRowPixels = 12.0;
		private readonly List<MapSnapshot> sessBuf = new List<MapSnapshot>();
		private readonly List<SessItem> sessItems = new List<SessItem>();
		private NinjaTrader.Data.Bars anchorBars;
		private readonly Dictionary<DateTime, int> rthAnchors = new Dictionary<DateTime, int>(), nightAnchors = new Dictionary<DateTime, int>();
		private readonly Dictionary<ProfileRows, ProfileRows> groupCache = new Dictionary<ProfileRows, ProfileRows>();
		private int groupTicks = 0;              // 0.4.1: alto de la fila que se dibuja con el zoom actual (agrupada o dividida)
		// Velas a la vista (x del centro, alto de la mecha y del cuerpo en píxeles): el perfil no se pinta encima de ellas.
		private float[] cutX = new float[256], cutTop = new float[256], cutBot = new float[256], cutBodyTop = new float[256], cutBodyBot = new float[256];
		private float[] rowCutA = new float[64], rowCutB = new float[64], rowSegs = new float[130];
		private int cutCount;
		private float cutHalf;
		private readonly List<ProfileRows> compParts = new List<ProfileRows>();
		private ProfileRows compRows;
		private MapSnapshot compFirst, compLast;
		private int compCount, compLo, compHi;
		private string compLabel, compText;
		private float compLabelY;
		private float gL, gT, gR, gB;            // panel de precios del cuadro que se está dibujando
		private ChartScale gScale;
		// Estado en evidencia (lo escribe el hilo de la gráfica, como mucho cada 10 s): qué versión corre, qué dibujó y si hubo error.
		private string statusPath, statusSig, statusError, primaryLabel = "?";
		private DateTime statusNextUtc = DateTime.MinValue, statusForcedUtc = DateTime.MinValue;
		private bool stPerSession;
		private int stOpens, stMult = 1, stRowTicks, stShownTicks, stBars, stSessions, stComposite, stLabels, stLoaded;
		private float stRowPx, stMaxW, stPanelW, stPanelH;
		private DateTime stTd;
		private MapSnapshot stToday, stPrev;
		// Estudios (hilo de la gráfica): evidencia\estudios_resumen.csv, releído como mucho cada 10 s y solo si cambió.
		private string evidenceDir, studyStamp;
		private DateTime nextStudyCheckUtc = DateTime.MinValue;
		private Dictionary<string, StudyRate> studyRates;
		// Colores elegidos en las propiedades, leídos una vez al cargar (el hilo de la gráfica no toca los pinceles de WPF).
		private SharpDX.Color4 cTodayVa, cOutside, cTodayPoc, cLevels, cNight;
		// Reutilizado entre dibujos (antes se creaba todo en cada cuadro): pinceles por color (dependen del RenderTarget y se sueltan
		// cuando cambia), textos ya medidos de las etiquetas y del panel, el texto del panel mientras no cambie nada de lo que muestra,
		// y el día de la última vela visible mientras esa vela sea la misma.
		private readonly Dictionary<SharpDX.Color4, SharpDX.Direct2D1.SolidColorBrush> dxBrushes = new Dictionary<SharpDX.Color4, SharpDX.Direct2D1.SolidColorBrush>();
		private SharpDX.Direct2D1.RenderTarget dxBrushesTarget;
		private readonly Dictionary<string, SharpDX.DirectWrite.TextLayout> labelLayouts = new Dictionary<string, SharpDX.DirectWrite.TextLayout>(StringComparer.Ordinal);
		private float labelLineH;
		private SharpDX.DirectWrite.TextLayout panelLayout;
		private string panelLayoutText;
		private float panelLayoutW, panelLayoutH;
		private bool ptValid;
		private string ptText, ptErr;
		private MapSnapshot ptToday, ptPrev;
		private int ptLoaded, ptBin;
		private DateTime ptTd, ptLatest;
		private Dictionary<string, StudyRate> ptRates;
		private DateTime tdBarTime = DateTime.MinValue, tdCached;
		private readonly List<MapLabel> labelBuf = new List<MapLabel>();
		private readonly StringBuilder labelSb = new StringBuilder();
		private float[] labelY = new float[32];
		private int[] labelOrder = new int[32];
		// Puntero (Compacto): al acercarlo a una línea su etiqueta muestra el precio. Se redibuja solo cuando cambia la etiqueta señalada.
		private ChartPanel mousePanel;
		private volatile bool mouseInside, mouseFailed;
		private volatile int mouseY = -1;
		private float[] hoverYs = new float[32];
		private int[] hoverGroups = new int[32];
		private int hoverCount, renderedHoverGroup = -1;

		private static SolidColorBrush Frozen(byte r, byte g, byte b)
		{
			var x = new SolidColorBrush(System.Windows.Media.Color.FromRgb(r, g, b));
			x.Freeze();
			return x;
		}

		private static SharpDX.Color4 ToColor4(Brush brush, SharpDX.Color4 fallback)
		{
			try
			{
				var s = brush as SolidColorBrush;
				if (s == null) return fallback;
				if (!s.IsFrozen && s.CanFreeze) s.Freeze();
				System.Windows.Media.Color c = s.Color;
				return new SharpDX.Color4(c.R / 255f, c.G / 255f, c.B / 255f, c.A / 255f * (float)s.Opacity);
			}
			catch (Exception)
			{
				return fallback;
			}
		}

		protected override void OnStateChange()
		{
			if (State == State.SetDefaults)
			{
				Description = "Mapa AMT sin órdenes: perfil de volumen del día anterior y de hoy, área de valor, POC, nodos HVN/LVN, sesión nocturna, rango inicial y VWAP.";
				Name = "MNQMapa";
				Calculate = Calculate.OnBarClose;
				IsOverlay = true;
				IsAutoScale = false;
				DisplayInDataBox = true;
				DrawOnPricePanel = true;
				PaintPriceMarkers = true;
				IsSuspendedWhileInactive = false;

				// Las propiedades nuevas de la 0.4.0 llevan nombre nuevo a propósito: una gráfica guardada conserva el valor de las
				// propiedades que ya existían, así que solo con otro nombre toman el valor de fábrica nuevo al recargar.
				ProfileLayout = MapLayout.Automatico;
				ShowPrevProfile = true;
				ShowTodayProfile = true;
				PrevProfileStyle = MapPrevStyle.Contorno;
				TodayProfileLeft = true;
				ProfileWidthPercent = 28;
				EdgeWidthPercent = 16;                      // 0.4.1: perfiles en los bordes (la gráfica de 1 minuto)
				ProfileRowTicks = 20;                       // 5 puntos en MNQ
				ProfileBehindBars = true;
				ProfileOpacity = 85;
				PocDrawMode = MapPocMode.FilaConMasVolumen;
				ShowTodayLevels = true;
				ShowNightProfile = false;
				ShowComposite = true;
				LogStatus = true;
				TodayVaBrush = Frozen(139, 92, 246);       // violeta
				OutsideBrush = Frozen(120, 118, 142);      // gris violáceo: 3 a 1 o más de contraste sobre fondo negro (el gris anterior daba 1,7)
				TodayPocBrush = Frozen(233, 213, 255);     // lavanda casi blanca: resalta sobre el violeta
				LevelsBrush = Frozen(196, 181, 253);       // violeta claro
				LevelsWidth = 2;
				PocWidth = 3;
				NightBrush = Frozen(240, 171, 252);        // lila claro (punteado, para no confundirla con VAH/VAL)
				NightWidth = 2;
				ShowValueArea = true;
				ShowNodeBands = false;
				ShowOvernight = true;
				ShowIbLines = false;
				ShowE1Targets = false;
				ShowPrevHighLow = true;
				ShowStudies = true;
				ShowContext = true;
				ShowLabels = true;
				InfoPanel = MnqPanelMode.Compacto;
				PanelPosition = TextPosition.BottomRight;
				PanelFontSize = 11;

				AddPlot(new Stroke(Brushes.Gold, 2), PlotStyle.Line, "VWAP RTH");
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
					tickSize = Instrument.MasterInstrument.TickSize;
					contractFrom = FindContractFrom(Instrument.MasterInstrument);
					clock = new SessionClock(SessionClock.FindNewYork());
					string defaultDir = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", "captures");
					string configPath = Path.Combine(Core.Globals.UserDataDir, "MNQAMT", CaptureFolder.ConfigFileName);
					string origin;
					evidenceDir = CaptureFolder.Resolve(File.Exists(configPath) ? File.ReadAllText(configPath) : null, defaultDir, Directory.Exists, out origin);
					primaryLabel = BarsArray[0].BarsPeriod.ToString();
					if (LogStatus)
						statusPath = Path.Combine(evidenceDir, "mapa_grafica_" + SafeName(Instrument.FullName) + "_" + SafeName(primaryLabel) + "_estado.txt");
					cTodayVa = ToColor4(TodayVaBrush, new SharpDX.Color4(0.55f, 0.36f, 0.96f, 1f));
					cOutside = ToColor4(OutsideBrush, new SharpDX.Color4(0.47f, 0.46f, 0.56f, 1f));
					cTodayPoc = ToColor4(TodayPocBrush, new SharpDX.Color4(0.91f, 0.84f, 1f, 1f));
					cLevels = ToColor4(LevelsBrush, new SharpDX.Color4(0.77f, 0.71f, 0.99f, 1f));
					cNight = ToColor4(NightBrush, new SharpDX.Color4(0.94f, 0.67f, 0.99f, 1f));
				}
				catch (Exception ex)
				{
					lastError = "inicio: " + ex.Message;
				}
			}
			else if (State == State.Terminated)
			{
				DetachMouse();
				DisposeDxBrushes();
				DisposeLayouts();
				if (labelFormat != null) { labelFormat.Dispose(); labelFormat = null; }
				if (panelFormat != null) { panelFormat.Dispose(); panelFormat = null; }
				if (dashStyle != null) { dashStyle.Dispose(); dashStyle = null; }
			}
		}

		protected override void OnBarUpdate()
		{
			if (clock == null)
				return;
			try
			{
				if (BarsInProgress == 1)
					OnTick();
				else if (BarsInProgress == 0)
					OnPrimaryBar();
			}
			catch (Exception ex)
			{
				lastError = ex.Message;
			}
		}

		#region Datos (hilo de datos)
		private void OnTick()
		{
			DateTime nt = Times[1][0];
			long tt = nt.Ticks;
			if (tt < winFrom || tt >= winTo)
			{
				// La sesión se calcula una vez por minuto (la conversión de zona horaria es lo más caro de cada operación).
				bool amb, inv;
				winUtc = TimeConv.ToUtc(nt, ntTz, out amb, out inv);
				winSession = clock.Describe(winUtc);
				winFrom = tt - tt % TimeSpan.TicksPerMinute;
				winTo = winFrom + TimeSpan.TicksPerMinute;
			}
			SessionInfo s = winSession;

			// La RTH del día en curso terminó (llegó una operación posterior a las 16:00 ET o de otra fecha): se cierra y se publica.
			if (rthDay != null && !rthDay.Done && (s.TradeDate > rthDay.TradeDate || (s.TradeDate == rthDay.TradeDate && s.NyLocal.TimeOfDay >= SessionClock.RthEnd)))
			{
				rthDay.Done = true;
				rthDay.Version++;
				if (rthDay.E1 != null) rthDay.E1.Finish();
				if (rthDay.Reentry != null) rthDay.Reentry.Finish();
				FreezeLevels(rthDay);
				Publish(rthDay);
			}
			if (s.NominalClosed)
				return;
			double price = Closes[1][0];
			long vol = (long)Volumes[1][0];
			if (vol <= 0 || !PriceGrid.IsValidPrice(price, tickSize))
				return;
			long px = PriceGrid.ToTicks(price, tickSize);
			DayData d;
			if (!days.TryGetValue(s.TradeDate, out d))
			{
				d = new DayData { TradeDate = s.TradeDate };
				days[s.TradeDate] = d;
			}
			lastDay = d;
			// En tiempo real la foto del día en curso se renueva también cada 15 s de mercado: con velas largas (la gráfica de contexto),
			// una vez por vela dejaba el perfil en desarrollo hasta una hora atrasado. Lleva lo acumulado hasta la operación anterior.
			if (State == State.Realtime && d.Version != d.PublishedVersion && (tt - lastLivePublish >= LivePublishTicks || tt < lastLivePublish))
			{
				lastLivePublish = tt;
				Publish(d);
			}

			// Hechos que el panel debe mostrar en el momento (no al cierre de la vela de 1 minuto): apertura, visita nocturna, toque,
			// confirmación y resolución del reingreso, ruptura y resolución de E1. Se publica con esta operación.
			bool fact = false;
			if (s.Segment == SessionSegment.Rth)
			{
				if (d.Done)
					return;
				if (!d.HasOpen) { d.HasOpen = true; d.OpenTicks = px; fact = true; }
				d.Rth.Add(px, vol, winUtc);
				if (s.NyLocal < d.FirstNy) d.FirstNy = s.NyLocal;
				if (s.NyLocal > d.LastNy) d.LastNy = s.NyLocal;
				// Reingreso desde abajo (CTX-v1): con la primera operación RTH, si abrió debajo del VAL de ayer y la carga empezó a las 09:30.
				if (!d.ReentryTried)
				{
					d.ReentryTried = true;
					CtxLevels y = LevelsOf(PreviousWeekday(d.TradeDate));
					if (y.Ok && d.OpenTicks < y.Val && d.FirstNy < d.TradeDate.Add(SessionClock.RthStart).AddMinutes(1))
						d.Reentry = new ReentryTracker(d.TradeDate, y.Poc, y.Vah, y.Val);
				}
				if (d.Reentry != null && !d.Reentry.Finished)
				{
					// La hora del minuto alcanza para las barras de 5 min y el corte de las 10:30 (bordes de minuto); en un toque o una
					// resolución se calcula la hora exacta de esta operación. La primera operación de cada minuto ya tiene su hora exacta.
					DateTime nyR = s.NyLocal;
					if (d.Reentry.Triggers(px))
					{
						bool a2, i2;
						nyR = clock.Describe(TimeConv.ToUtc(Times[1][0], ntTz, out a2, out i2)).NyLocal;
					}
					if (d.Reentry.Add(nyR, px, px, px)) fact = true;
				}
				if (s.InInitialBalance)
				{
					if (!d.HasIb) { d.HasIb = true; d.IbHigh = px; d.IbLow = px; }
					else { if (px > d.IbHigh) d.IbHigh = px; if (px < d.IbLow) d.IbLow = px; }
				}
				else
				{
					// E1-v2 desde las 10:30, con el IB completo (la RTH empezó a cargarse a tiempo).
					if (!d.E1Tried)
					{
						d.E1Tried = true;
						if (d.HasIb && d.IbHigh > d.IbLow && d.FirstNy <= d.TradeDate.Add(SessionClock.RthStart).AddMinutes(5))
							d.E1 = new E1Tracker(d.IbHigh, d.IbLow);
					}
					if (d.E1 != null && !d.E1.Closed)
					{
						DateTime nyT = s.NyLocal;     // hora del minuto; alcanza salvo en una ruptura o resolución
						if (d.E1.Triggers(px))
						{
							bool a1, i1;
							nyT = clock.Describe(TimeConv.ToUtc(Times[1][0], ntTz, out a1, out i1)).NyLocal;   // hora exacta de esta operación
							fact = true;
						}
						d.E1.Add(nyT, px);
					}
				}
				rthDay = d;
				d.Version++;
				if (fact) PublishFact(d);
			}
			else
			{
				// Sesión nocturna previa a la RTH de esta fecha operativa: 18:00 ET del día anterior -> 09:30 ET.
				TimeSpan t = s.NyLocal.TimeOfDay;
				if (t >= SessionClock.EthStart || t < SessionClock.RthStart)
				{
					if (!d.HasOvernight) { d.HasOvernight = true; d.OvernightHigh = px; d.OvernightLow = px; }
					else { if (px > d.OvernightHigh) d.OvernightHigh = px; if (px < d.OvernightLow) d.OvernightLow = px; }
					if (ShowNightProfile) { d.NightVp.Add(px, vol, winUtc); d.NightVersion++; }
					// Visitas al POC/VAH/VAL de ayer: el día hábil anterior ya terminó (esta operación lo cerró arriba si hacía falta).
					if (!d.NightTried)
					{
						d.NightTried = true;
						DayData pd;
						if (days.TryGetValue(PreviousWeekday(d.TradeDate), out pd) && pd.Done && pd.Levels.Ok)
							d.Night = new OvernightVisits(pd.Levels.Poc, pd.Levels.Vah, pd.Levels.Val);
					}
					if (d.Night != null)
					{
						int seen = (d.Night.Poc.Visited ? 1 : 0) + (d.Night.Vah.Visited ? 1 : 0) + (d.Night.Val.Visited ? 1 : 0);
						d.Night.Add(s.NyLocal, px, px, px);
						if ((d.Night.Poc.Visited ? 1 : 0) + (d.Night.Vah.Visited ? 1 : 0) + (d.Night.Val.Visited ? 1 : 0) != seen) fact = true;
					}
					d.Version++;
					if (fact) PublishFact(d);
				}
			}
		}

		private void OnPrimaryBar()
		{
			// VWAP de la RTH del día de esta vela (la vela cierra en Times[0][0]; un segundo antes está dentro de ella).
			bool amb, inv;
			SessionInfo bs = clock.Describe(TimeConv.ToUtc(Times[0][0].AddSeconds(-1), ntTz, out amb, out inv));
			DayData d;
			if (bs.Segment == SessionSegment.Rth && days.TryGetValue(bs.TradeDate, out d) && !d.Rth.IsEmpty)
				Values[0][0] = d.Rth.VwapTicks * tickSize;

			// El día en curso se publica una vez por vela, solo al final de la carga y en tiempo real.
			if (lastDay != null && lastDay.Version != lastDay.PublishedVersion && (State == State.Realtime || CurrentBars[0] >= BarsArray[0].Count - 2))
				Publish(lastDay);
		}

		/// <summary>Un hecho nuevo (apertura, visita, toque, confirmación, resolución): foto nueva ya, y en tiempo real, redibujar.</summary>
		private void PublishFact(DayData d)
		{
			Publish(d);
			if (State == State.Realtime)
				ForceRefresh();
		}

		private void Publish(DayData d)
		{
			var s = new MapSnapshot
			{
				TradeDate = d.TradeDate, Done = d.Done, Version = d.Version,
				HasOpen = d.HasOpen, OpenTicks = d.OpenTicks,
				HasOvernight = d.HasOvernight, OvernightHigh = d.OvernightHigh, OvernightLow = d.OvernightLow,
				HasIb = d.HasIb, IbHigh = d.IbHigh, IbLow = d.IbLow,
				IbDone = d.Done || (d.LastNy != DateTime.MinValue && d.LastNy.TimeOfDay >= SessionClock.IbEnd),
				Incomplete = CompletenessNote(d),
				E1 = d.E1 != null ? d.E1.Copy() : null,
				Reentry = d.Reentry != null ? d.Reentry.Text() : null,
				ReentryBrief = d.Reentry != null ? d.Reentry.Brief() : null
			};
			MnqAmt.Core.VolumeProfile p = d.Rth;
			if (!p.IsEmpty)
			{
				s.HasRth = true;
				s.LowTicks = p.LowTicks;
				s.HighTicks = p.HighTicks;
				var v = new long[p.HighTicks - p.LowTicks + 1];
				for (int i = 0; i < v.Length; i++) v[i] = p.VolumeAt(p.LowTicks + i);
				s.Volume = v;
				s.TotalVolume = p.TotalVolume;
				s.PocTicks = p.PocTicks;
				long val, vah;
				p.ValueArea(LevelsBuilder.ValueAreaPercent, out val, out vah);
				s.ValTicks = val;
				s.VahTicks = vah;
				s.VwapTicks = p.VwapTicks;
				if (d.Done) s.Nodes = MapNodeFinder.Find(s.LowTicks, v);
				s.Rows = ProfileRows.Build(s.LowTicks, v, Math.Max(1, ProfileRowTicks));   // las filas que se dibujan y su POC
			}
			if (ShowNightProfile && !d.NightVp.IsEmpty)
			{
				// La noche cambia solo hasta las 09:30: mientras no cambie, la foto reutiliza las mismas filas.
				if (d.NightRows == null || d.NightRowsVersion != d.NightVersion)
				{
					MnqAmt.Core.VolumeProfile np = d.NightVp;
					var nv = new long[np.HighTicks - np.LowTicks + 1];
					for (int i = 0; i < nv.Length; i++) nv[i] = np.VolumeAt(np.LowTicks + i);
					d.NightRows = ProfileRows.Build(np.LowTicks, nv, Math.Max(1, ProfileRowTicks));
					d.NightLow = np.LowTicks;
					d.NightVol = nv;
					d.NightRowsVersion = d.NightVersion;
				}
				s.NightRows = d.NightRows;
				s.NightLowTicks = d.NightLow;
				s.NightVolume = d.NightVol;
			}
			try
			{
				DateTime p1 = PreviousWeekday(d.TradeDate);
				CtxLevels l1 = LevelsOf(p1), l2 = LevelsOf(PreviousWeekday(p1));
				s.Context = AmtContext.Reading(d.TradeDate, l1, l2, d.Night, d.HasOpen, d.OpenTicks);
				s.ContextBrief = AmtContext.Brief(d.TradeDate, l1, l2, d.Night, d.HasOpen, d.OpenTicks);
			}
			catch (Exception ex)
			{
				s.Context = null;
				s.ContextBrief = null;
				lastError = "contexto: " + ex.Message;
			}
			d.PublishedVersion = d.Version;
			lock (snapSync)
			{
				snapshots[d.TradeDate] = s;
				if (d.TradeDate > latestSnap) latestSnap = d.TradeDate;
			}
		}

		/// <summary>Niveles RTH del día al terminar (mismo perfil de 1 tick y 70 % que las capturas). Ok = RTH completa.</summary>
		private void FreezeLevels(DayData d)
		{
			var lv = new CtxLevels { Date = d.TradeDate, Ok = CompletenessNote(d) == null };
			if (!d.Rth.IsEmpty)
			{
				long val, vah;
				d.Rth.ValueArea(LevelsBuilder.ValueAreaPercent, out val, out vah);
				lv.Poc = d.Rth.PocTicks; lv.Vah = vah; lv.Val = val; lv.High = d.Rth.HighTicks; lv.Low = d.Rth.LowTicks;
			}
			else lv.Ok = false;
			d.Levels = lv;
		}

		private CtxLevels LevelsOf(DateTime tradeDate)
		{
			DayData x;
			if (days.TryGetValue(tradeDate, out x) && x.Done)
				return x.Levels;
			return new CtxLevels { Ok = false, Date = tradeDate };
		}

		private static DateTime PreviousWeekday(DateTime d)
		{
			d = d.Date.AddDays(-1);
			while (d.DayOfWeek == DayOfWeek.Saturday || d.DayOfWeek == DayOfWeek.Sunday) d = d.AddDays(-1);
			return d;
		}

		/// <summary>null = RTH completa (misma regla que 'COMPLETO' en las capturas); si no, el motivo.</summary>
		private string CompletenessNote(DayData d)
		{
			if (d.Rth.IsEmpty) return "sin RTH";
			if (!d.Done) return "en curso";
			if (d.FirstNy > d.TradeDate.Add(SessionClock.RthStart).AddMinutes(5)) return "inicio tardío";
			if (d.LastNy < d.TradeDate.Add(SessionClock.RthEnd).AddMinutes(-5)) return "fin temprano";
			if (LookupDayType(d.TradeDate) != DayType.Regular) return "feriado o cierre especial";
			if (contractFrom != DateTime.MinValue && d.TradeDate < contractFrom) return "antes del rollover";
			return null;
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
		#endregion

		#region Dibujo (hilo de la gráfica)
		protected override void OnRender(ChartControl chartControl, ChartScale chartScale)
		{
			base.OnRender(chartControl, chartScale);   // la línea del VWAP
			// IsInHitTest: NinjaTrader redibuja para saber si un clic cayó sobre el indicador; el mapa no hace falta para eso (el VWAP sí
			// se dibuja arriba, así el indicador se sigue pudiendo seleccionar con un clic en su línea).
			if (IsInHitTest || clock == null || ChartBars == null || ChartPanel == null || RenderTarget == null || chartControl == null)
				return;
			try
			{
				if (InfoPanel == MnqPanelMode.Compacto && ShowLabels && mousePanel == null && !mouseFailed)
				{
					// El precio al señalar una línea es un agregado: si no se puede enganchar el puntero, el mapa se dibuja igual.
					try { AttachMouse(ChartPanel); }
					catch (Exception ex) { mouseFailed = true; lastError = "puntero: " + ex.Message; }
				}
				RenderMap(chartControl, chartScale);
				renderError = null;
			}
			catch (Exception ex)
			{
				renderError = ex.Message;
			}
			WriteStatusIfDue();
		}

		private static string SafeName(string s)
		{
			var sb = new StringBuilder(s.Length);
			foreach (char c in s) sb.Append(char.IsLetterOrDigit(c) ? c : '_');
			return sb.ToString();
		}

		/// <summary>
		/// Estado del mapa en evidencia\mapa_grafica_&lt;instrumento&gt;_&lt;velas&gt;_estado.txt: versión, dónde quedaron los perfiles, tamaños en
		/// píxeles, niveles dibujados y el error de dibujo si lo hubo. Se escribe cuando cambia algo de eso (no más de una vez cada 10 s) y,
		/// sin cambios, una vez por minuto. Es para comprobar desde afuera qué se dibujó; un problema al escribirlo no frena el dibujo.
		/// </summary>
		private void WriteStatusIfDue()
		{
			if (statusPath == null)
				return;
			try
			{
				DateTime now = DateTime.UtcNow;
				if (now < statusNextUtc)
					return;
				string sig = (stPerSession ? "S" : "B") + "|" + stShownTicks.ToString(Inv) + "|" + stOpens.ToString(Inv) + "|" + stTd.Ticks.ToString(Inv) + "|" + ((int)stPanelW).ToString(Inv) + "x"
					+ ((int)stPanelH).ToString(Inv) + "|" + stSessions.ToString(Inv) + "|" + (renderError ?? "") + "|" + (lastError ?? "");
				if (sig == statusSig && now < statusForcedUtc)
					return;
				statusSig = sig;
				statusNextUtc = now.AddSeconds(10);
				statusForcedUtc = now.AddSeconds(60);
				Func<double, string> px = t => (t * tickSize).ToString("0.00", Inv);
				var sb = new StringBuilder();
				sb.Append("version=" + MapVersion + "\r\ninstrumento=" + Instrument.FullName + "\r\nserie_principal=" + primaryLabel);
				sb.Append("\r\nubicacion=" + (stPerSession ? "PorSesion" : "Bordes") + "\r\nubicacion_elegida=" + ProfileLayout.ToString() + "\r\naperturas_a_la_vista=" + stOpens.ToString(Inv));
				sb.Append("\r\npanel_px=" + ((int)stPanelW).ToString(Inv) + "x" + ((int)stPanelH).ToString(Inv) + "\r\nvelas_a_la_vista=" + stBars.ToString(Inv));
				sb.Append("\r\nfila_ticks=" + stRowTicks.ToString(Inv) + "\r\nagrupado=" + stMult.ToString(Inv) + "\r\nfila_dibujada_ticks=" + stShownTicks.ToString(Inv)
					+ "\r\nfila_en_pantalla_px=" + stRowPx.ToString("0.0", Inv)
					+ "\r\nancho_max_px=" + stMaxW.ToString("0", Inv) + "\r\nancho_max_pct=" + ProfileWidthPercent.ToString(Inv) + "\r\nancho_bordes_pct=" + EdgeWidthPercent.ToString(Inv));
				sb.Append("\r\ndetras_de_las_velas=" + (ProfileBehindBars ? "1" : "0") + "\r\npoc_dibujado=" + PocDrawMode.ToString() + "\r\ndia_anterior_como=" + PrevProfileStyle.ToString());
				sb.Append("\r\ndias_con_datos=" + stLoaded.ToString(Inv) + "\r\nsesiones_con_perfil=" + stSessions.ToString(Inv) + "\r\ncompuesto_sesiones=" + stComposite.ToString(Inv)
					+ "\r\nperfil_de_la_noche=" + (ShowNightProfile ? "1" : "0"));
				sb.Append("\r\ndia_mostrado=" + (stTd == DateTime.MinValue ? "" : stTd.ToString("yyyy-MM-dd", Inv)));
				MapSnapshot t = stToday, y = stPrev;
				if (t != null && t.HasRth && t.Rows != null && !t.Rows.IsEmpty)
					sb.Append("\r\nhoy_rth=" + (t.Done ? "terminada" : "en_curso") + "\r\nhoy_poc_fila=" + px(t.Rows.PocLow) + "-" + px(t.Rows.PocHigh) + "\r\nhoy_poc_1tick=" + px(t.PocTicks)
						+ "\r\nhoy_val=" + px(t.ValTicks) + "\r\nhoy_vah=" + px(t.VahTicks) + "\r\nhoy_volumen=" + t.TotalVolume.ToString(Inv) + "\r\nhoy_filas=" + t.Rows.Volume.Length.ToString(Inv));
				else
					sb.Append("\r\nhoy_rth=sin_perfil");
				if (y != null && y.Rows != null && !y.Rows.IsEmpty)
					sb.Append("\r\nayer=" + y.TradeDate.ToString("yyyy-MM-dd", Inv) + "\r\nayer_poc_fila=" + px(y.Rows.PocLow) + "-" + px(y.Rows.PocHigh) + "\r\nayer_poc_1tick=" + px(y.PocTicks)
						+ "\r\nayer_val=" + px(y.ValTicks) + "\r\nayer_vah=" + px(y.VahTicks) + "\r\nayer_volumen=" + y.TotalVolume.ToString(Inv) + "\r\nayer_filas=" + y.Rows.Volume.Length.ToString(Inv));
				else
					sb.Append("\r\nayer=");
				sb.Append("\r\nniveles=valor_ayer:" + (ShowValueArea ? "1" : "0") + ";hoy:" + (ShowTodayLevels ? "1" : "0") + ";noche:" + (ShowOvernight ? "1" : "0") + ";max_min_ayer:" + (ShowPrevHighLow ? "1" : "0")
					+ ";nodos:" + (ShowNodeBands ? "1" : "0") + ";ib:" + (ShowIbLines ? "1" : "0") + ";e1:" + (ShowE1Targets ? "1" : "0"));
				sb.Append("\r\netiquetas=" + stLabels.ToString(Inv) + "\r\npanel=" + InfoPanel.ToString());
				sb.Append("\r\nescrito_utc=" + TimeConv.IsoUtc(now) + "\r\nerror=" + (lastError ?? "") + "\r\nerror_de_dibujo=" + (renderError ?? "") + "\r\nerror_del_estado=" + (statusError ?? "") + "\r\n");
				Directory.CreateDirectory(evidenceDir);
				using (var fs = new FileStream(statusPath, FileMode.Create, FileAccess.Write, FileShare.ReadWrite))
				{
					byte[] bytes = new UTF8Encoding(false).GetBytes(sb.ToString());
					fs.Write(bytes, 0, bytes.Length);
				}
				statusError = null;
			}
			catch (Exception ex)
			{
				statusError = ex.Message;
				statusNextUtc = DateTime.UtcNow.AddSeconds(30);
			}
		}

		private void RenderMap(ChartControl cc, ChartScale scale)
		{
			NinjaTrader.Data.Bars bars = ChartBars.Bars;
			int last = ChartBars.ToIndex, first = Math.Max(0, ChartBars.FromIndex);
			if (bars == null || last < 0 || last >= bars.Count || first > last)
				return;
			// Día mostrado = fecha operativa de la última vela visible (al desplazar la gráfica, el mapa acompaña). La conversión de zona
			// horaria se hace solo cuando cambia esa vela.
			DateTime lastBarTime = bars.GetTime(last);
			if (lastBarTime != tdBarTime)
			{
				bool amb, inv;
				tdCached = clock.Describe(TimeConv.ToUtc(lastBarTime.AddSeconds(-1), ntTz, out amb, out inv)).TradeDate;
				tdBarTime = lastBarTime;
			}
			DateTime td = tdCached;
			MapSnapshot today = null, prev = null;
			int loaded;
			DateTime latest;
			sessBuf.Clear();
			lock (snapSync)
			{
				loaded = snapshots.Count;
				latest = latestSnap;
				snapshots.TryGetValue(td, out today);
				foreach (KeyValuePair<DateTime, MapSnapshot> kv in snapshots)       // en orden de fecha
				{
					sessBuf.Add(kv.Value);
					if (kv.Key < td && kv.Value.HasRth) prev = kv.Value;
				}
			}

			bool full = InfoPanel == MnqPanelMode.Completo;
			if (ShowStudies && full)
				ReloadStudiesIfChanged();   // los históricos de los estudios solo se muestran en Completo: en Compacto no se mira el disco
			if (labelFormat == null)
			{
				// SimpleFont (los otros paneles) mide en puntos; DirectWrite en 1/96 de pulgada: x 96/72 para que se vean del mismo tamaño.
				labelFormat = new SharpDX.DirectWrite.TextFormat(Core.Globals.DirectWriteFactory, "Consolas", PanelFontSize * 96f / 72f * 0.9f);
				panelFormat = new SharpDX.DirectWrite.TextFormat(Core.Globals.DirectWriteFactory, "Consolas", PanelFontSize * 96f / 72f);
				dashStyle = new SharpDX.Direct2D1.StrokeStyle(Core.Globals.D2DFactory,
					new SharpDX.Direct2D1.StrokeStyleProperties { DashStyle = SharpDX.Direct2D1.DashStyle.Dash });
			}

			float left = ChartPanel.X, top = ChartPanel.Y, width = ChartPanel.W, height = ChartPanel.H;
			if (width < 50 || height < 50)
				return;
			double ticksPerPixel = (scale.MaxValue - scale.MinValue) / tickSize / height;
			if (!(ticksPerPixel > 0))
				return;
			gL = left; gT = top; gR = left + width; gB = top + height; gScale = scale;
			// Filas del perfil: el alto elegido en las propiedades; si en pantalla una fila quedara de menos de MinRowPixels, de a 2, 4, 10...
			// y (0.4.1) si quedara de más de MaxRowPixels, dividida en filas más chicas (RowStep.Shown).
			int rowTicks = Math.Max(1, ProfileRowTicks);
			int shown = RowStep.Shown(rowTicks, ticksPerPixel, MinRowPixels, MaxRowPixels);
			int mult = shown >= rowTicks ? shown / rowTicks : 1;
			if (shown != groupTicks) { groupCache.Clear(); groupTicks = shown; }
			float op = ProfileOpacity / 100f;
			float barDistance = (float)cc.Properties.BarDistance;

			// Sesiones con perfil y la vela donde empieza cada una. Con las aperturas de dos sesiones o más a la vista, un perfil por sesión.
			if (!ReferenceEquals(anchorBars, bars)) { anchorBars = bars; rthAnchors.Clear(); nightAnchors.Clear(); }
			sessItems.Clear();
			int opens = 0;
			for (int i = 0; i < sessBuf.Count; i++)
			{
				MapSnapshot s = sessBuf[i];
				var it = new SessItem { S = s, Rth = -1, Night = -1 };
				if (s.HasRth && s.Rows != null && !s.Rows.IsEmpty) it.Rth = Anchor(bars, s.TradeDate, true);
				if (ShowNightProfile && s.NightRows != null && !s.NightRows.IsEmpty) it.Night = Anchor(bars, s.TradeDate, false);
				if (it.Rth < 0 && it.Night < 0) continue;
				if (it.Rth >= first && it.Rth <= last) opens++;
				sessItems.Add(it);
			}
			bool perSession = ProfileLayout == MapLayout.PorSesion || (ProfileLayout == MapLayout.Automatico && opens >= 2);
			// 0.4.1: los perfiles en los bordes (la gráfica de operación) tienen su propio ancho; los de cada sesión, «Ancho máximo».
			float maxW = width * (perSession ? ProfileWidthPercent : EdgeWidthPercent) / 100f;
			stPerSession = perSession; stOpens = opens; stMult = mult; stRowTicks = rowTicks; stShownTicks = shown; stBars = last - first + 1; stSessions = sessItems.Count; stComposite = 0;
			stRowPx = (float)(shown / ticksPerPixel); stMaxW = maxW; stPanelW = width; stPanelH = height; stTd = td; stToday = today; stPrev = prev; stLoaded = loaded;

			// Velas a la vista: el perfil no se pinta donde hay una vela (así queda detrás de las velas y las líneas, adelante).
			cutCount = 0;
			if (ProfileBehindBars)
			{
				int count = last - first + 1;
				if (cutX.Length < count)
				{
					int size = count + 64;
					cutX = new float[size]; cutTop = new float[size]; cutBot = new float[size]; cutBodyTop = new float[size]; cutBodyBot = new float[size];
				}
				cutHalf = cc.GetBarPaintWidth(ChartBars) / 2f + 1f;
				for (int i = first; i <= last; i++)
				{
					float yo = scale.GetYByValue(bars.GetOpen(i)), yc = scale.GetYByValue(bars.GetClose(i));
					cutX[cutCount] = cc.GetXByBarIndex(ChartBars, i);
					cutTop[cutCount] = scale.GetYByValue(bars.GetHigh(i)) - 1f;
					cutBot[cutCount] = scale.GetYByValue(bars.GetLow(i)) + 1f;
					cutBodyTop[cutCount] = Math.Min(yo, yc) - 1f;
					cutBodyBot[cutCount] = Math.Max(yo, yc) + 1f;
					cutCount++;
				}
			}

			labelBuf.Clear();
			SharpDX.Direct2D1.AntialiasMode oldMode = RenderTarget.AntialiasMode;
			try
			{
				RenderTarget.AntialiasMode = SharpDX.Direct2D1.AntialiasMode.Aliased;
				SharpDX.Direct2D1.Brush white = Mk(1f, 1f, 1f, 1f), dark = Mk(0f, 0f, 0f, 0.70f);
				float xDay = left, labelX;
				compLabel = null;
				if (perSession)
					labelX = DrawSessions(cc, bars, td, first, last, maxW, barDistance, op, out xDay);
				else
					labelX = DrawEdges(today, prev, maxW, op);
				DrawDayLevels(today, prev, perSession, xDay);
				stLabels = labelBuf.Count;
				RenderTarget.AntialiasMode = oldMode;

				if (ShowLabels)
				{
					DrawLabels(scale, labelX, white, dark, top, gB, full);
					if (compLabel != null)
						DrawLabel(compLabel, left + 6f, compLabelY, white, dark, top, gB);
				}
				else
					hoverCount = 0;
				if (InfoPanel != MnqPanelMode.Oculto)
				{
					string err = (lastError != null ? " | error: " + lastError : "") + (renderError != null ? " | error de dibujo: " + renderError : "");
					int shownTicks = shown;
					// El texto se arma de nuevo solo si cambió algo de lo que muestra (las fotos cambian como mucho una vez por vela o con un hecho).
					if (!ptValid || !ReferenceEquals(ptToday, today) || !ReferenceEquals(ptPrev, prev) || ptLoaded != loaded || ptBin != shownTicks || ptTd != td
						|| ptLatest != latest || !ReferenceEquals(ptRates, studyRates) || ptErr != err)
					{
						ptText = PanelText(td, today, prev, loaded, shownTicks, latest, err);
						ptToday = today; ptPrev = prev; ptLoaded = loaded; ptBin = shownTicks; ptTd = td; ptLatest = latest; ptRates = studyRates; ptErr = err;
						ptValid = true;
					}
					if (ptText != null)
						DrawInfoPanel(ptText, white, dark, left, top, width, height);
				}
			}
			finally
			{
				RenderTarget.AntialiasMode = oldMode;
			}
		}

		/// <summary>
		/// Índice de la primera vela que cierra después del comienzo de la RTH (09:30 ET) o de la noche (18:00 ET del día anterior) de esa
		/// fecha operativa: la vela que contiene las primeras operaciones de esa sesión. -1 si la gráfica todavía no llegó a esa hora.
		/// </summary>
		private int Anchor(NinjaTrader.Data.Bars bars, DateTime tradeDate, bool rth)
		{
			Dictionary<DateTime, int> cache = rth ? rthAnchors : nightAnchors;
			int idx;
			if (cache.TryGetValue(tradeDate, out idx))
				return idx;
			DateTime utc = rth ? TimeConv.NyToUtc(tradeDate.Date.Add(SessionClock.RthStart), clock.NewYork) : clock.SessionStartUtc(tradeDate);
			idx = FirstBarAfter(bars, TimeZoneInfo.ConvertTimeFromUtc(utc, ntTz).Ticks);
			if (idx < 0)
				return -1;                       // no se guarda: puede aparecer con la vela siguiente
			cache[tradeDate] = idx;
			return idx;
		}

		private static int FirstBarAfter(NinjaTrader.Data.Bars bars, long ntTicks)
		{
			int n = bars.Count;
			int idx = BarSearch.FirstAfter(n, i => bars.GetTime(i).Ticks, ntTicks);
			return idx >= n ? -1 : idx;
		}

		/// <summary>X del centro de una vela, también fuera de lo visible (ahí, por distancia entre velas desde la primera o la última visible).</summary>
		private float BarX(ChartControl cc, int idx, int first, int last, float barDistance)
		{
			if (idx >= first && idx <= last) return cc.GetXByBarIndex(ChartBars, idx);
			return idx < first ? cc.GetXByBarIndex(ChartBars, first) - (first - idx) * barDistance : cc.GetXByBarIndex(ChartBars, last) + (idx - last) * barDistance;
		}

		private SharpDX.Direct2D1.SolidColorBrush Mk(float r, float g, float b, float a) { return DxBrush(new SharpDX.Color4(r, g, b, a)); }
		private SharpDX.Direct2D1.SolidColorBrush Mc(SharpDX.Color4 c, float a) { return DxBrush(new SharpDX.Color4(c.Red, c.Green, c.Blue, c.Alpha * a)); }
		private float YOf(double ticks) { return gScale.GetYByValue(ticks * tickSize); }

		/// <summary>Las filas tal como se dibujan con el zoom actual (agrupadas para llegar a groupTicks); se guardan mientras no cambie
		/// el zoom. Si groupTicks es más chico que las filas (zoom cercano), quedan como están: dividirlas necesita el perfil de 1 tick (Shown).</summary>
		private ProfileRows Grouped(ProfileRows rows)
		{
			if (rows == null || groupTicks <= rows.RowTicks || groupTicks % rows.RowTicks != 0) return rows;
			ProfileRows g;
			if (groupCache.TryGetValue(rows, out g)) return g;
			if (groupCache.Count > 256) groupCache.Clear();
			g = ProfileRows.Group(rows, groupTicks / rows.RowTicks);
			groupCache[rows] = g;
			return g;
		}

		/// <summary>0.4.1: las filas de un perfil con el zoom actual. Con el zoom cercano (groupTicks más chico que las filas) se arman de
		/// nuevo desde su perfil de 1 tick con filas de groupTicks (divisor del alto elegido: siguen alineadas a múltiplos absolutos); si no,
		/// agrupadas como en la 0.4.0. Se guardan en el mismo caché, que se vacía cuando cambia el alto que se dibuja.</summary>
		private ProfileRows Shown(ProfileRows rows, long lowTicks, long[] tickVolume)
		{
			if (rows == null || groupTicks >= rows.RowTicks || tickVolume == null || tickVolume.Length == 0)
				return Grouped(rows);
			ProfileRows g;
			if (groupCache.TryGetValue(rows, out g)) return g;
			if (groupCache.Count > 256) groupCache.Clear();
			g = ProfileRows.Build(lowTicks, tickVolume, Math.Max(1, groupTicks));
			groupCache[rows] = g;
			return g;
		}

		private ProfileRows ShownRth(MapSnapshot s) { return s == null ? null : Shown(s.Rows, s.LowTicks, s.Volume); }
		private ProfileRows ShownNight(MapSnapshot s) { return s == null ? null : Shown(s.NightRows, s.NightLowTicks, s.NightVolume); }

		/// <summary>POC que se dibuja, en ticks: el centro de la fila con más volumen, o el POC de 1 tick (propiedad «POC que se dibuja»).</summary>
		private double PocPos(MapSnapshot s)
		{
			return PocDrawMode == MapPocMode.FilaConMasVolumen && s.Rows != null && !s.Rows.IsEmpty ? s.Rows.PocCenter : s.PocTicks;
		}

		private void AddPocLabel(MapSnapshot s, string shortText, string longText)
		{
			if (PocDrawMode == MapPocMode.FilaConMasVolumen && s.Rows != null && !s.Rows.IsEmpty)
				labelBuf.Add(new MapLabel { Pos = s.Rows.PocCenter, Lo = s.Rows.PocLow, Hi = s.Rows.PocHigh, Short = shortText, Long = longText, Suffix = "" });
			else
				AddLabel(s.PocTicks, shortText, longText, "");
		}

		/// <summary>
		/// Perfiles en el borde de la gráfica (la de operación): hoy en filas, del lado elegido; ayer como contorno del mismo lado o en
		/// barras del lado contrario. Antes de las 09:30, si se pidió, el perfil de la noche en el lugar del de hoy. Devuelve la x de las etiquetas.
		/// </summary>
		private float DrawEdges(MapSnapshot today, MapSnapshot prev, float maxW, float op)
		{
			bool todayLeft = TodayProfileLeft;
			ProfileRows todayRows = null;
			bool night = false;
			if (today != null && ShowTodayProfile)
			{
				if (today.HasRth && today.Rows != null && !today.Rows.IsEmpty) todayRows = today.Rows;
				else if (ShowNightProfile && today.NightRows != null && !today.NightRows.IsEmpty) { todayRows = today.NightRows; night = true; }
			}
			bool hasPrev = prev != null && ShowPrevProfile && prev.Rows != null && !prev.Rows.IsEmpty;
			bool contour = hasPrev && PrevProfileStyle == MapPrevStyle.Contorno, prevBars = hasPrev && PrevProfileStyle == MapPrevStyle.Barras;
			float edge = todayLeft ? gL : gR;

			if (prev != null)
			{
				if (ShowValueArea)
					DrawBand(prev.ValTicks, prev.VahTicks, Mc(cLevels, 0.08f), gL, gR - gL);
				if (ShowNodeBands && prev.Nodes != null)
				{
					int w = prev.Nodes.WidthTicks;
					foreach (long lv in prev.Nodes.Hvn)
					{
						DrawBand(lv - w / 2, lv - w / 2 + w - 1, Mk(1.00f, 0.55f, 0.00f, 0.22f), gL, gR - gL);
						AddLabel(lv, "HVN", "HVN", "");
					}
					foreach (long lv in prev.Nodes.Lvn)
					{
						DrawBand(lv - w / 2, lv - w / 2 + w - 1, Mk(0.00f, 0.80f, 0.80f, 0.20f), gL, gR - gL);
						AddLabel(lv, "LVN", "LVN", "");
					}
				}
				if (prevBars)   // ayer en barras, del lado contrario al de hoy (como hasta la 0.3.6, con más contraste)
					DrawProfile(ShownRth(prev), todayLeft ? gR : gL, !todayLeft, maxW * 0.7f, prev.ValTicks, prev.VahTicks, PocPos(prev),
						Mk(0.33f, 0.39f, 0.54f, 0.85f * op), Mk(0.31f, 0.50f, 0.88f, 0.85f * op), Mc(cLevels, 0.95f * op));
				if (contour)
					DrawContour(ShownRth(prev), edge, todayLeft, maxW, Mc(cLevels, 0.07f), null);
			}
			if (todayRows != null)
			{
				if (night)
				{
					SharpDX.Direct2D1.Brush nb = Mk(0.25f, 0.65f, 0.71f, 0.55f * op);
					DrawProfile(ShownNight(today), edge, todayLeft, maxW, long.MaxValue, long.MinValue, todayRows.PocCenter, nb, nb, Mk(0.62f, 0.90f, 0.94f, 0.85f * op));
				}
				else
					DrawProfile(ShownRth(today), edge, todayLeft, maxW, today.ValTicks, today.VahTicks, PocPos(today),
						Mc(cOutside, op), Mc(cTodayVa, op), Mc(cTodayPoc, Math.Min(1f, op + 0.10f)));
			}
			if (contour)   // el borde del contorno, después de las filas de hoy para que no lo tapen
				DrawContour(ShownRth(prev), edge, todayLeft, maxW, null, Mc(cLevels, 0.90f));

			// POC, VAH y VAL de hoy mientras se forman: líneas cortas, del ancho del perfil.
			if (ShowTodayLevels && todayRows != null && !night)
			{
				float x1 = todayLeft ? gL : gR - maxW - 4f, x2 = todayLeft ? gL + maxW + 4f : gR;
				bool dev = !today.Done;
				DrawHLine(today.VahTicks, Mc(cLevels, 1f), 1f, false, x1, x2);
				DrawHLine(today.ValTicks, Mc(cLevels, 1f), 1f, false, x1, x2);
				DrawHLine(PocPos(today), Mc(cTodayPoc, 1f), 2f, false, x1, x2);
				AddLabel(today.VahTicks, "VAH hoy", dev ? "VAH hoy (en desarrollo)" : "VAH hoy", "");
				AddLabel(today.ValTicks, "VAL hoy", dev ? "VAL hoy (en desarrollo)" : "VAL hoy", "");
				AddPocLabel(today, "POC hoy", dev ? "POC hoy (en desarrollo)" : "POC hoy");
			}
			bool leftUsed = todayLeft ? (todayRows != null || contour) : prevBars;
			return gL + (leftUsed ? (todayLeft ? maxW : maxW * 0.7f) : 0f) + 8f;
		}

		/// <summary>
		/// Un perfil por sesión (la gráfica de contexto): cada RTH empieza en la vela de su apertura y ocupa hasta el 60 % del tramo de su
		/// día; el de la sesión en curso se corre a la izquierda lo necesario para entrar. Con las propiedades: el perfil de cada noche
		/// desde su vela de las 18:00 ET, el compuesto de las sesiones a la vista en el borde izquierdo, el POC/VAH/VAL de cada sesión a lo
		/// largo de su día y, punteados, sobre el día siguiente. Devuelve la x de las etiquetas; xDay = desde dónde van las líneas del día mostrado.
		/// </summary>
		private float DrawSessions(ChartControl cc, NinjaTrader.Data.Bars bars, DateTime td, int first, int last, float maxW, float barDistance, float op, out float xDay)
		{
			int n = sessItems.Count;
			float half = barDistance / 2f;
			for (int i = 0; i < n; i++)
			{
				SessItem it = sessItems[i];
				it.XRth = it.Rth >= 0 ? BarX(cc, it.Rth, first, last, barDistance) - half : float.NaN;
				it.XNight = it.Night >= 0 ? BarX(cc, it.Night, first, last, barDistance) - half : float.NaN;
				it.XEnd = gR;
				sessItems[i] = it;
			}
			for (int i = 0; i < n; i++)                 // el día de una sesión termina donde abre la RTH siguiente
			{
				SessItem it = sessItems[i];
				for (int j = i + 1; j < n; j++)
					if (sessItems[j].Rth >= 0) { it.XEnd = sessItems[j].XRth; break; }
				sessItems[i] = it;
			}
			int lastRth = -1, lastNight = -1;
			for (int i = 0; i < n; i++) { if (sessItems[i].Rth >= 0) lastRth = i; if (sessItems[i].Night >= 0) lastNight = i; }

			// Compuesto: suma de las RTH cuyo día toca la pantalla, en el borde izquierdo.
			float compW = 0f;
			if (ShowComposite && ShowTodayProfile)
			{
				compParts.Clear();
				MapSnapshot cf = null, cl = null;
				for (int i = 0; i < n; i++)
				{
					SessItem it = sessItems[i];
					if (it.Rth < 0 || it.XEnd < gL || it.XRth > gR) continue;
					compParts.Add(it.S.Rows);
					if (cf == null) cf = it.S;
					cl = it.S;
				}
				if (compParts.Count >= 2)
				{
					if (compRows == null || compCount != compParts.Count || !ReferenceEquals(compFirst, cf) || !ReferenceEquals(compLast, cl))
					{
						compRows = ProfileRows.Sum(compParts);
						compRows.ValueArea(LevelsBuilder.ValueAreaPercent, out compLo, out compHi);
						compCount = compParts.Count; compFirst = cf; compLast = cl;
						compText = "Compuesto " + compCount.ToString(Inv) + " d";
					}
					if (!compRows.IsEmpty)
					{
						compW = maxW * 0.4f;
						DrawProfile(Grouped(compRows), gL, true, compW, compRows.RowLow(compLo), compRows.RowHigh(compHi), compRows.PocCenter,
							Mk(0.79f, 0.78f, 0.85f, 0.45f * op), Mk(0.95f, 0.71f, 0.35f, 0.55f * op), Mk(1f, 1f, 1f, 0.75f * op));
					}
				}
			}

			// Perfiles: primero las noches, después las RTH (quedan arriba).
			if (ShowNightProfile)
			{
				SharpDX.Direct2D1.Brush nb = Mk(0.25f, 0.65f, 0.71f, 0.50f * op);
				float prevSpanN = float.NaN;
				for (int i = 0; i < n; i++)
				{
					SessItem it = sessItems[i];
					if (it.Night < 0) continue;
					if (it.XNight > gR) { if (it.Rth >= 0) prevSpanN = it.XRth - it.XNight; continue; }   // empieza a la derecha de lo visible
					bool running = it.Rth < 0 && i == lastNight;                   // la noche en curso: todavía no abrió su RTH
					float span = it.Rth >= 0 ? it.XRth - it.XNight : (!float.IsNaN(prevSpanN) ? prevSpanN : gR - it.XNight);
					if (it.Rth >= 0) prevSpanN = span;
					float w = SessionLayout.Width(span, 0.5f, maxW);
					float xs = running ? SessionLayout.Start(it.XNight, w, gR - 4f, gL) : it.XNight;
					if (w >= 2f && xs + w >= gL && xs <= gR)
						DrawProfile(ShownNight(it.S), xs, true, w, long.MaxValue, long.MinValue, double.NaN, nb, nb, nb);
				}
			}
			if (ShowTodayProfile)
			{
				SharpDX.Direct2D1.Brush bOut = Mc(cOutside, 0.95f * op), bVa = Mc(cTodayVa, 0.95f * op), bPoc = Mc(cTodayPoc, Math.Min(1f, op + 0.10f));
				float prevSpan = float.NaN;
				for (int i = 0; i < n; i++)
				{
					SessItem it = sessItems[i];
					if (it.Rth < 0) continue;
					if (it.XRth > gR) continue;                                    // abre a la derecha de lo visible (gráfica desplazada hacia atrás)
					bool running = i == lastRth;                                   // la última sesión cargada: puede no tener lugar a su derecha
					float span = !running ? it.XEnd - it.XRth : (!float.IsNaN(prevSpan) ? prevSpan : gR - it.XRth);
					if (!running) prevSpan = span;
					float w = SessionLayout.Width(span, 0.6f, maxW);
					float xs = running ? SessionLayout.Start(it.XRth, w, gR - 4f, gL) : it.XRth;
					if (w >= 2f && xs + w >= gL && xs <= gR)
						DrawProfile(ShownRth(it.S), xs, true, w, it.S.ValTicks, it.S.VahTicks, PocPos(it.S), bOut, bVa, bPoc);
				}
			}

			// Niveles de cada sesión a lo largo de su día y, punteados y tenues, sobre el día siguiente.
			for (int i = 0; i < n; i++)
			{
				SessItem it = sessItems[i];
				if (it.Rth < 0) continue;
				float x1 = Math.Max(gL, it.XRth), x2 = Math.Min(gR, it.XEnd);
				if (ShowTodayLevels && x2 > x1)
				{
					DrawHLine(it.S.VahTicks, Mc(cLevels, 0.90f), 1f, false, x1, x2);
					DrawHLine(it.S.ValTicks, Mc(cLevels, 0.90f), 1f, false, x1, x2);
					DrawHLine(PocPos(it.S), Mc(cTodayPoc, 1f), 2f, false, x1, x2);
				}
				if (ShowValueArea && it.XEnd < gR)
				{
					float x3 = gR;
					for (int j = i + 1; j < n; j++)
						if (sessItems[j].Rth >= 0) { x3 = Math.Min(gR, sessItems[j].XEnd); break; }
					float xa = Math.Max(gL, it.XEnd);
					if (x3 > xa)
					{
						DrawHLine(it.S.VahTicks, Mc(cLevels, 0.55f), 1f, true, xa, x3);
						DrawHLine(it.S.ValTicks, Mc(cLevels, 0.55f), 1f, true, xa, x3);
						DrawHLine(PocPos(it.S), Mc(cTodayPoc, 0.60f), 1f, true, xa, x3);
					}
				}
			}

			// Las líneas del día mostrado (noche, máximo y mínimo de ayer, IB, E1) van desde el comienzo de su noche, no de borde a borde.
			xDay = gL;
			int na = Anchor(bars, td, false);
			if (na >= 0)
				xDay = Math.Max(gL, Math.Min(gR - 60f, BarX(cc, na, first, last, barDistance) - half));
			if (compW > 0f)
			{
				// Rótulo corto del compuesto, arriba de su fila más alta (o contra el borde de arriba). Se dibuja con las etiquetas.
				compLabel = compText;
				stComposite = compCount;
				compLabelY = Math.Max(gT + 24f, YOf(compRows.RowHigh(compRows.Volume.Length - 1) + 0.5));
			}
			return Math.Max(xDay + 6f, gL + (compW > 0f ? compW + 8f : 8f));
		}

		/// <summary>
		/// Líneas del día mostrado, después de los perfiles para que ninguna fila las tape: valor de ayer (de borde a borde solo con los
		/// perfiles en el borde; por sesión ya está punteado sobre el día), noche, rango inicial, E1-v2 y máximo y mínimo de ayer.
		/// </summary>
		private void DrawDayLevels(MapSnapshot today, MapSnapshot prev, bool perSession, float xDay)
		{
			float x1 = perSession ? xDay : gL, x2 = gR;
			if (prev != null && ShowValueArea)
			{
				if (!perSession)
				{
					SharpDX.Direct2D1.Brush lv = Mc(cLevels, 1f);
					DrawHLine(prev.VahTicks, lv, LevelsWidth, false, x1, x2);
					DrawHLine(prev.ValTicks, lv, LevelsWidth, false, x1, x2);
					DrawHLine(PocPos(prev), lv, PocWidth, false, x1, x2);
				}
				AddLabel(prev.VahTicks, "VAH ayer", "VAH ayer", "");
				AddLabel(prev.ValTicks, "VAL ayer", "VAL ayer", "");
				AddPocLabel(prev, "POC ayer", "POC ayer");
			}
			if (today != null)
			{
				if (ShowOvernight && today.HasOvernight)
				{
					SharpDX.Direct2D1.Brush nb = Mc(cNight, 1f);
					DrawHLine(today.OvernightHigh, nb, NightWidth, true, x1, x2);
					DrawHLine(today.OvernightLow, nb, NightWidth, true, x1, x2);
					AddLabel(today.OvernightHigh, "Noche máx", "Nocturna máx", "");
					AddLabel(today.OvernightLow, "Noche mín", "Nocturna mín", "");
				}
				if (ShowIbLines && today.HasIb)
				{
					SharpDX.Direct2D1.Brush teal = Mk(0.00f, 0.50f, 0.50f, 0.95f);
					DrawHLine(today.IbHigh, teal, 1f, false, x1, x2);
					DrawHLine(today.IbLow, teal, 1f, false, x1, x2);
					// Compacto: "IB máx"/"IB mín" (que sigue en curso lo dice el renglón del panel hasta las 10:30).
					AddLabel(today.IbHigh, "IB máx", today.IbDone ? "IB máx" : "IB (en curso) máx", "");
					AddLabel(today.IbLow, "IB mín", today.IbDone ? "IB mín" : "IB (en curso) mín", "");
				}
				// E1-v2 (ficha congelada, stop A): con el IB cerrado, los dos objetivos; después de la ruptura, el objetivo y el stop A
				// del lado roto. Los mismos precios que tools/e1.py (E1v2 en MapaCore.cs).
				if (ShowE1Targets && today.HasIb && today.IbDone && today.IbHigh > today.IbLow)
				{
					SharpDX.Direct2D1.Brush tealSoft = Mk(0.00f, 0.50f, 0.50f, 0.70f), orange = Mk(0.95f, 0.55f, 0.10f, 0.85f);
					E1Tracker e = today.E1;
					if (e == null || e.Side == 0)
					{
						long up = E1v2.Target(today.IbHigh, today.IbLow, 1), dn = E1v2.Target(today.IbHigh, today.IbLow, -1);
						DrawHLine(up, tealSoft, 1f, true, x1, x2);
						DrawHLine(dn, tealSoft, 1f, true, x1, x2);
						AddLabel(up, "E1 obj ↑", "Objetivo teórico de E1-v2 si rompe arriba", "");
						AddLabel(dn, "E1 obj ↓", "Objetivo teórico de E1-v2 si rompe abajo", "");
					}
					else
					{
						DrawHLine(e.Target, tealSoft, 1.5f, true, x1, x2);
						DrawHLine(e.Stop, orange, 1.5f, true, x1, x2);
						string side = e.Side > 0 ? "arriba" : "abajo";
						// "teórico": es el nivel del estudio, no el stop activo de la ATM (ese lo controla el guardián con las órdenes).
						AddLabel(e.Target, "E1 objetivo", "Objetivo teórico de E1-v2 (rompió " + side + ")", "");
						AddLabel(e.Stop, "E1 stop A", "Stop A teórico de E1-v2", "");
					}
				}
			}
			// E2: máximo y mínimo RTH de ayer.
			if (ShowPrevHighLow && prev != null)
			{
				SharpDX.Direct2D1.Brush red = Mk(0.88f, 0.28f, 0.28f, 0.95f), green = Mk(0.21f, 0.69f, 0.38f, 0.95f);
				string inc = prev.Incomplete != null ? " (ayer incompleto)" : "";
				DrawHLine(prev.HighTicks, red, 1.5f, true, x1, x2);
				DrawHLine(prev.LowTicks, green, 1.5f, true, x1, x2);
				// Compacto: que ayer está incompleto lo dice el renglón del panel (una vez, no en cada etiqueta).
				AddLabel(prev.HighTicks, "Máx ayer", "E2 máx ayer", inc);
				AddLabel(prev.LowTicks, "Mín ayer", "E2 mín ayer", inc);
			}
		}

		private void AddLabel(long ticks, string shortText, string longText, string suffix)
		{
			labelBuf.Add(new MapLabel { Pos = ticks, Lo = ticks, Hi = ticks, Short = shortText, Long = longText, Suffix = suffix });
		}

		/// <summary>Precio de una etiqueta: uno solo, o el rango de la fila cuando el nivel es una fila del perfil (el POC por fila).</summary>
		private string LabelPrice(MapLabel l)
		{
			return l.Hi > l.Lo ? P(l.Lo) + "–" + P(l.Hi) : P(l.Lo);
		}

		/// <summary>
		/// Etiquetas de las líneas visibles. Las que quedarían una encima de otra van juntas en una sola ("IB mín · VAH ayer"), arriba de
		/// la línea más alta del grupo. Compacto: solo el nombre; con el puntero a ±5 px de una línea, su grupo muestra los precios.
		/// Completo: nombre largo y precio, como antes.
		/// </summary>
		private void DrawLabels(ChartScale scale, float x, SharpDX.Direct2D1.Brush fg, SharpDX.Direct2D1.Brush bg, float top, float bottom, bool full)
		{
			int n = labelBuf.Count;
			if (labelY.Length < n) { labelY = new float[n * 2]; labelOrder = new int[n * 2]; }
			if (hoverYs.Length < n) { hoverYs = new float[n * 2]; hoverGroups = new int[n * 2]; }
			int m = 0;
			for (int i = 0; i < n; i++)
			{
				float y = scale.GetYByValue(labelBuf[i].Pos * tickSize);
				if (y < top || y > bottom) continue;
				labelY[m] = y;
				labelOrder[m] = i;
				m++;
			}
			for (int i = 1; i < m; i++)           // de arriba hacia abajo (son pocas: inserción)
			{
				float ky = labelY[i];
				int ko = labelOrder[i], j = i - 1;
				while (j >= 0 && labelY[j] > ky) { labelY[j + 1] = labelY[j]; labelOrder[j + 1] = labelOrder[j]; j--; }
				labelY[j + 1] = ky;
				labelOrder[j + 1] = ko;
			}
			if (labelLineH <= 0)
				labelLineH = LabelLayout("ÁgVAH").Metrics.Height;
			int hoverLine = -1;
			if (!full && mouseInside)
			{
				float best = 5.5f;
				int my = mouseY;
				for (int i = 0; i < m; i++)
				{
					float dist = Math.Abs(labelY[i] - my);
					if (dist < best) { best = dist; hoverLine = i; }
				}
			}
			int group = 0, hoverGroup = -1, start = 0;
			while (start < m)
			{
				int end = start;
				while (end + 1 < m && labelY[end + 1] - labelY[end] < labelLineH + 2) end++;
				bool hovered = hoverLine >= start && hoverLine <= end;
				labelSb.Length = 0;
				for (int k = start; k <= end; k++)
				{
					MapLabel l = labelBuf[labelOrder[k]];
					if (k > start) labelSb.Append(" · ");
					if (full) labelSb.Append(l.Long).Append(' ').Append(LabelPrice(l)).Append(l.Suffix);
					else if (hovered) labelSb.Append(l.Short).Append(' ').Append(LabelPrice(l));
					else labelSb.Append(l.Short);
					hoverYs[k] = labelY[k];
					hoverGroups[k] = group;
				}
				if (hovered) hoverGroup = group;
				DrawLabel(labelSb.ToString(), x, labelY[start], fg, bg, top, bottom);
				group++;
				start = end + 1;
			}
			hoverCount = full ? 0 : m;
			renderedHoverGroup = hoverGroup;
		}

		private void DrawBand(long lowTicks, long highTicks, SharpDX.Direct2D1.Brush brush, float left, float width)
		{
			float y1 = Math.Max(gT, YOf(highTicks + 0.5));
			float y2 = Math.Min(gB, YOf(lowTicks - 0.5));
			if (y2 > y1)
				RenderTarget.FillRectangle(new SharpDX.RectangleF(left, y1, width, y2 - y1), brush);
		}

		private void DrawHLine(double ticks, SharpDX.Direct2D1.Brush brush, float strokeWidth, bool dashed, float x1, float x2)
		{
			float y = YOf(ticks);
			if (y < gT || y > gB || x2 <= x1)
				return;
			if (dashed)
				RenderTarget.DrawLine(new SharpDX.Vector2(x1, y), new SharpDX.Vector2(x2, y), brush, strokeWidth, dashStyle);
			else
				RenderTarget.DrawLine(new SharpDX.Vector2(x1, y), new SharpDX.Vector2(x2, y), brush, strokeWidth);
		}

		/// <summary>
		/// Filas de un perfil desde xEdge (hacia la derecha o hacia la izquierda), largo proporcional al volumen de la fila más larga.
		/// valLo..valHi: área de valor en ticks (las filas que la tocan van con "inside"; valLo > valHi = sin área de valor).
		/// pocPos: el POC que se dibuja, en ticks (la fila que lo contiene va con "poc"; NaN = ninguna). Con las filas del alto elegido
		/// y el POC por fila, esa es la fila más larga.
		/// </summary>
		private void DrawProfile(ProfileRows rows, float xEdge, bool growRight, float maxW, long valLo, long valHi, double pocPos,
			SharpDX.Direct2D1.Brush outside, SharpDX.Direct2D1.Brush inside, SharpDX.Direct2D1.Brush poc)
		{
			if (rows == null || rows.IsEmpty || maxW < 2f)
				return;
			long pocRow = double.IsNaN(pocPos) ? long.MinValue : rows.IndexOf((long)Math.Floor(pocPos));
			for (int i = 0; i < rows.Volume.Length; i++)
			{
				long v = rows.Volume[i];
				if (v <= 0)
					continue;
				long lo = rows.RowLow(i), hi = rows.RowHigh(i);
				float y1 = YOf(hi + 0.5), y2 = YOf(lo - 0.5);
				if (y2 < gT || y1 > gB)
					continue;
				float h = y2 - y1;
				h = h >= 4 ? h - 1 : Math.Max(1f, h);           // 1 píxel de separación entre filas
				float w = Math.Max(2f, maxW * v / rows.Max);
				SharpDX.Direct2D1.Brush b = i == pocRow ? poc : (hi >= valLo && lo <= valHi ? inside : outside);
				FillRow(growRight ? xEdge : xEdge - w, y1, w, h, b);
			}
		}

		/// <summary>Rectángulo de una fila, salteando las velas que lo cruzan (RowCuts): el perfil queda detrás de las velas.</summary>
		private void FillRow(float x, float y, float w, float h, SharpDX.Direct2D1.Brush b)
		{
			int n = cutCount;
			float x1 = x + w, yb = y + h, half = cutHalf;
			int k = 0;
			if (n > 0)
			{
				// Primera vela cuya columna puede tocar la fila: búsqueda binaria (las x crecen con el índice).
				int lo = 0, hi = n;
				while (lo < hi)
				{
					int mid = (lo + hi) / 2;
					if (cutX[mid] + half <= x) lo = mid + 1; else hi = mid;
				}
				for (int i = lo; i < n && cutX[i] - half < x1; i++)
				{
					if (cutTop[i] >= yb || cutBot[i] <= y) continue;
					// A la altura del cuerpo se saltea el ancho de la vela; a la altura de la mecha, solo la mecha con 1 px de aire.
					float hw = cutBodyTop[i] >= yb || cutBodyBot[i] <= y ? 1.5f : half;
					if (k >= rowCutA.Length) { Array.Resize(ref rowCutA, k * 2); Array.Resize(ref rowCutB, k * 2); }
					rowCutA[k] = cutX[i] - hw;
					rowCutB[k] = cutX[i] + hw;
					k++;
				}
			}
			if (k == 0)
			{
				RenderTarget.FillRectangle(new SharpDX.RectangleF(x, y, w, h), b);
				return;
			}
			if (rowSegs.Length < 2 * (k + 1)) rowSegs = new float[4 * (k + 1)];
			int m = RowCuts.Free(x, x1, rowCutA, rowCutB, k, rowSegs);
			for (int j = 0; j < m; j++)
				RenderTarget.FillRectangle(new SharpDX.RectangleF(rowSegs[2 * j], y, rowSegs[2 * j + 1] - rowSegs[2 * j], h), b);
		}

		/// <summary>
		/// Contorno de un perfil (el del día anterior, del mismo lado que el de hoy): con "fill", el relleno tenue; con "stroke", el
		/// borde de 1 píxel que une las puntas de las filas. Sin barras: se lee la forma de ayer sin tapar la de hoy.
		/// </summary>
		private void DrawContour(ProfileRows rows, float xEdge, bool growRight, float maxW, SharpDX.Direct2D1.Brush fill, SharpDX.Direct2D1.Brush stroke)
		{
			if (rows == null || rows.IsEmpty || maxW < 2f)
				return;
			float dir = growRight ? 1f : -1f, prevTip = xEdge, lastBottom = float.NaN;
			for (int i = rows.Volume.Length - 1; i >= 0; i--)            // de arriba hacia abajo
			{
				float tip = xEdge + dir * maxW * rows.Volume[i] / rows.Max;
				float y1 = YOf(rows.RowHigh(i) + 0.5), y2 = YOf(rows.RowLow(i) - 0.5);
				bool visible = y2 >= gT && y1 <= gB;
				if (visible && fill != null && tip != xEdge)
					RenderTarget.FillRectangle(new SharpDX.RectangleF(Math.Min(xEdge, tip), y1, Math.Abs(tip - xEdge), y2 - y1), fill);
				if (visible && stroke != null)
				{
					if (tip != prevTip)
						RenderTarget.DrawLine(new SharpDX.Vector2(prevTip, y1), new SharpDX.Vector2(tip, y1), stroke, 1f);
					RenderTarget.DrawLine(new SharpDX.Vector2(tip, y1), new SharpDX.Vector2(tip, y2), stroke, 1f);
				}
				prevTip = tip;
				lastBottom = y2;
			}
			if (stroke != null && !float.IsNaN(lastBottom) && lastBottom >= gT && lastBottom <= gB && prevTip != xEdge)
				RenderTarget.DrawLine(new SharpDX.Vector2(prevTip, lastBottom), new SharpDX.Vector2(xEdge, lastBottom), stroke, 1f);
		}

		private void DrawLabel(string text, float x, float y, SharpDX.Direct2D1.Brush fg, SharpDX.Direct2D1.Brush bg, float top, float bottom)
		{
			if (y < top || y > bottom)
				return;
			SharpDX.DirectWrite.TextLayout layout = LabelLayout(text);   // medido una vez por texto (antes, en cada cuadro)
			float w = layout.Metrics.Width, h = layout.Metrics.Height;
			float yy = y - h - 1;                             // arriba de la línea; si no entra, abajo
			if (yy < top) yy = y + 1;
			if (yy + h > bottom)
				return;
			RenderTarget.FillRectangle(new SharpDX.RectangleF(x - 2, yy, w + 4, h), bg);
			RenderTarget.DrawTextLayout(new SharpDX.Vector2(x, yy), layout, fg);
		}

		private void DrawInfoPanel(string text, SharpDX.Direct2D1.Brush fg, SharpDX.Direct2D1.Brush bg, float left, float top, float width, float height)
		{
			// Compacto: como mucho la mitad del ancho (un renglón largo se parte en lugar de cruzar la gráfica y tapar el panel del guardián).
			float maxW = InfoPanel == MnqPanelMode.Compacto ? Math.Max(280f, width * 0.5f - 24f) : width - 24f;
			float layoutW = Math.Max(120f, Math.Min(maxW, width - 24f));
			if (panelLayout == null || panelLayoutText != text || panelLayoutW != layoutW || panelLayoutH != height)
			{
				// Se mide de nuevo solo si cambió el texto o el tamaño de la gráfica.
				if (panelLayout != null) panelLayout.Dispose();
				panelLayout = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, text, panelFormat, layoutW, height);
				panelLayoutText = text;
				panelLayoutW = layoutW;
				panelLayoutH = height;
			}
			SharpDX.DirectWrite.TextLayout layout = panelLayout;
			float w = layout.Metrics.Width, h = layout.Metrics.Height, x, y;
			switch (PanelPosition)
			{
				case TextPosition.TopLeft: x = left + 8; y = top + 8; break;
				case TextPosition.TopRight: x = left + width - w - 12; y = top + 8; break;
				case TextPosition.BottomLeft: x = left + 8; y = top + height - h - 10; break;
				case TextPosition.Center: x = left + (width - w) / 2; y = top + (height - h) / 2; break;
				default: x = left + width - w - 12; y = top + height - h - 10; break;
			}
			RenderTarget.FillRectangle(new SharpDX.RectangleF(x - 5, y - 3, w + 10, h + 6), bg);
			RenderTarget.DrawTextLayout(new SharpDX.Vector2(x, y), layout, fg);
		}

		/// <summary>Texto de etiqueta ya medido. Tope de 96 textos distintos (en Completo los precios del IB en curso van cambiando).</summary>
		private SharpDX.DirectWrite.TextLayout LabelLayout(string text)
		{
			SharpDX.DirectWrite.TextLayout l;
			if (labelLayouts.TryGetValue(text, out l))
				return l;
			if (labelLayouts.Count >= 96)
			{
				foreach (SharpDX.DirectWrite.TextLayout x in labelLayouts.Values) x.Dispose();
				labelLayouts.Clear();
			}
			l = new SharpDX.DirectWrite.TextLayout(Core.Globals.DirectWriteFactory, text, labelFormat, 420f, 40f);
			labelLayouts[text] = l;
			return l;
		}

		private void DisposeLayouts()
		{
			foreach (SharpDX.DirectWrite.TextLayout x in labelLayouts.Values) x.Dispose();
			labelLayouts.Clear();
			if (panelLayout != null) { panelLayout.Dispose(); panelLayout = null; }
			panelLayoutText = null;
		}

		/// <summary>Pincel de un color, creado una vez por RenderTarget (los colores de esta instancia son fijos: una veintena como mucho).</summary>
		private SharpDX.Direct2D1.SolidColorBrush DxBrush(SharpDX.Color4 c)
		{
			if (!ReferenceEquals(dxBrushesTarget, RenderTarget))
			{
				DisposeDxBrushes();
				dxBrushesTarget = RenderTarget;
			}
			SharpDX.Direct2D1.SolidColorBrush b;
			if (!dxBrushes.TryGetValue(c, out b))
			{
				b = new SharpDX.Direct2D1.SolidColorBrush(RenderTarget, c);
				dxBrushes[c] = b;
			}
			return b;
		}

		private void DisposeDxBrushes()
		{
			foreach (SharpDX.Direct2D1.SolidColorBrush b in dxBrushes.Values) b.Dispose();
			dxBrushes.Clear();
			dxBrushesTarget = null;
		}

		public override void OnRenderTargetChanged()
		{
			DisposeDxBrushes();   // los pinceles pertenecen al RenderTarget anterior
		}

		private void AttachMouse(ChartPanel cp)
		{
			if (mousePanel != null || cp == null)
				return;
			cp.MouseMove += OnPanelMouseMove;
			cp.MouseLeave += OnPanelMouseLeave;
			mousePanel = cp;
		}

		private void DetachMouse()
		{
			ChartPanel cp = mousePanel;
			if (cp == null)
				return;
			mousePanel = null;
			try
			{
				cp.Dispatcher.InvokeAsync(() =>
				{
					cp.MouseMove -= OnPanelMouseMove;
					cp.MouseLeave -= OnPanelMouseLeave;
				});
			}
			catch (Exception) { }
		}

		/// <summary>Redibuja solo cuando cambia la etiqueta señalada (no en cada movimiento del puntero).</summary>
		private void OnPanelMouseMove(object sender, System.Windows.Input.MouseEventArgs e)
		{
			try
			{
				ChartPanel cp = mousePanel;
				ChartControl cc = ChartControl;
				if (cp == null || cc == null)
					return;
				System.Windows.Point p = e.GetPosition(cp);
				int y = cp.Y + ChartingExtensions.ConvertToVerticalPixels(p.Y, cc.PresentationSource);
				mouseY = y;
				mouseInside = true;
				float[] ys = hoverYs;
				int[] gs = hoverGroups;
				int g = -1, count = Math.Min(hoverCount, Math.Min(ys.Length, gs.Length));
				float best = 5.5f;
				for (int i = 0; i < count; i++)
				{
					float dist = Math.Abs(ys[i] - y);
					if (dist < best) { best = dist; g = gs[i]; }
				}
				if (g != renderedHoverGroup)
					ForceRefresh();
			}
			catch (Exception) { }
		}

		private void OnPanelMouseLeave(object sender, System.Windows.Input.MouseEventArgs e)
		{
			mouseInside = false;
			try
			{
				if (renderedHoverGroup != -1)
					ForceRefresh();
			}
			catch (Exception) { }
		}

		/// <summary>
		/// Compacto: UN renglón con lo que cambia en el día y no está dibujado (MapText.Glance): dónde abrió, el reingreso mientras se
		/// resuelve, E1 y E2 de hoy, y si ayer está incompleto. Sin precios (están en las líneas; al señalar una línea, su etiqueta los
		/// muestra), sin distancias en ticks, horas ni excursiones. La fecha solo si el día mostrado no es el último (gráfica desplazada).
		/// null = sin panel (antes de la apertura, sin avisos). La noche, anteayer, los históricos y los niveles en texto, en Completo.
		/// </summary>
		private string CompactText(DateTime td, MapSnapshot today, MapSnapshot prev, int loaded, DateTime latest, string err)
		{
			string line;
			if (loaded == 0)
				line = "Mapa: cargando operaciones…";
			else if (prev == null)
				line = "Mapa: sin día anterior cargado (subí 'Días a cargar')";
			else
				line = MapText.Glance(today, prev, ShowContext, ShowStudies);
			if (line != null && loaded > 0 && td < latest)
				line = td.ToString("dd/MM", Inv) + " · " + line;
			if (err.Length > 0)
				line = (line ?? "Mapa") + err;
			return line;
		}

		private string PanelText(DateTime td, MapSnapshot today, MapSnapshot prev, int loaded, int binTicks, DateTime latest, string err)
		{
			var sb = new StringBuilder();
			if (InfoPanel == MnqPanelMode.Compacto)
				return CompactText(td, today, prev, loaded, latest, err);
			string head = "Mapa AMT " + td.ToString("dd/MM", Inv) + " (contexto, sin órdenes)";
			if (loaded == 0)
				return head + ": cargando operaciones…" + err;
			if (prev == null)
				sb.Append(head + " | sin día anterior cargado (subí 'Días a cargar')");
			else
				sb.Append(head + " | ayer " + prev.TradeDate.ToString("dd/MM", Inv) + (prev.Incomplete != null ? " (" + prev.Incomplete.ToUpperInvariant() + ")" : "")
					+ ": VAH " + P(prev.VahTicks) + " · VAL " + P(prev.ValTicks) + " · POC " + P(prev.PocTicks));
			sb.AppendLine(err);

			var parts = new List<string>();
			if (today != null && today.HasOvernight)
				parts.Add("Nocturna " + P(today.OvernightLow) + "–" + P(today.OvernightHigh));
			if (today != null && today.HasOpen)
				parts.Add("abre " + P(today.OpenTicks) + (prev != null ? ": " + MapText.OpenLocation(today.OpenTicks, prev.VahTicks, prev.ValTicks, prev.HighTicks, prev.LowTicks) : ""));
			else
				parts.Add("la RTH todavía no abrió");
			if (today != null && today.HasRth)
				parts.Add("hoy" + (today.Done ? "" : " (en desarrollo)") + ": VAH " + P(today.VahTicks) + " · VAL " + P(today.ValTicks) + " · POC " + P(today.PocTicks));
			sb.Append(string.Join(" | ", parts));

			// Estudios: lectura principal con los conteos de E1-v2 (todas las rupturas, corte 15:55) y E2; después, el estado de hoy.
			// Contexto medido, no una señal.
			if (ShowStudies)
			{
				sb.AppendLine();
				sb.Append("Estudios: " + MapText.E1Counts(studyRates) + " | " + MapText.StudyRate(studyRates, "E2") + " sigue 2U");
				var st = new List<string>();
				if (today != null && today.HasIb)
					st.Add(MapText.E1Status(today.IbDone, today.IbHigh, today.IbLow, today.E1, P));
				if (today != null && today.HasOpen && today.HasRth && prev != null)
					st.Add(MapText.PrevHighLowStatus(prev.HighTicks, prev.LowTicks, today.OpenTicks, today.HighTicks, today.LowTicks));
				if (st.Count > 0)
				{
					sb.AppendLine();
					sb.Append("Hoy: " + string.Join(" | ", st));
				}
			}

			// Contexto CTX-v1: lo disponible a las 09:30 (ayer, anteayer, la noche y la apertura) y, si abrió debajo del VAL de ayer,
			// el reingreso de la RTH con la hora de cada hecho ("RTH: ...", distinto de la visita nocturna "Noche: ...").
			if (ShowContext && today != null && today.Context != null)
			{
				sb.AppendLine();
				sb.Append("Contexto " + today.Context + (today.Reentry != null ? " " + today.Reentry + "." : ""));
			}

			{
				sb.AppendLine();
				var more = new List<string>();
				if (today != null && today.HasRth)
					more.Add("VWAP " + (today.VwapTicks * tickSize).ToString("#,##0.00", Ar) + " · volumen RTH " + today.TotalVolume.ToString("#,##0", Ar));
				if (today != null && today.HasIb)
					more.Add("IB" + (today.IbDone ? "" : " (en curso)") + " " + P(today.IbLow) + "–" + P(today.IbHigh));
				if (more.Count > 0) sb.AppendLine(string.Join(" | ", more));
				if (prev != null)
				{
					sb.Append("Ayer: rango " + P(prev.LowTicks) + "–" + P(prev.HighTicks) + " · volumen RTH " + prev.TotalVolume.ToString("#,##0", Ar));
					if (prev.Nodes != null)
						sb.Append(" | HVN " + JoinLevels(prev.Nodes.Hvn) + " | LVN " + JoinLevels(prev.Nodes.Lvn) + " (tramos de " + (prev.Nodes.WidthTicks * tickSize).ToString("0.##", Ar) + " pts)");
					sb.AppendLine();
				}
				if (PocDrawMode == MapPocMode.FilaConMasVolumen)
				{
					// El POC que se dibuja (la fila con más volumen), con su rango; arriba van los niveles de 1 tick que usan los estudios.
					var rowPoc = new List<string>();
					if (prev != null && prev.Rows != null && !prev.Rows.IsEmpty) rowPoc.Add("ayer " + P(prev.Rows.PocLow) + "–" + P(prev.Rows.PocHigh));
					if (today != null && today.HasRth && today.Rows != null && !today.Rows.IsEmpty) rowPoc.Add("hoy " + P(today.Rows.PocLow) + "–" + P(today.Rows.PocHigh));
					if (rowPoc.Count > 0) sb.AppendLine("POC dibujado (fila con más volumen): " + string.Join(" · ", rowPoc) + " | los estudios usan el POC de 1 tick");
				}
				sb.Append("MNQMapa v" + MapVersion + " | días con datos: " + loaded.ToString(Inv) + " | fila del perfil en pantalla: " + (binTicks * tickSize).ToString("0.##", Ar) + " pts");
			}
			return sb.ToString();
		}

		private string JoinLevels(long[] a)
		{
			if (a == null || a.Length == 0) return "ninguno";
			var parts = new string[a.Length];
			for (int i = 0; i < a.Length; i++) parts[i] = P(a[i]);
			return string.Join(", ", parts);
		}

		private string P(long ticks) { return (ticks * tickSize).ToString("#,##0.00", Ar); }
		private string PD(double ticks) { return (ticks * tickSize).ToString("#,##0.00", Ar); }

		/// <summary>Relee evidencia\estudios_resumen.csv si cambió (como mucho cada 10 s). Lo escribe tools/estudios.py.</summary>
		private void ReloadStudiesIfChanged()
		{
			DateTime now = DateTime.UtcNow;
			if (now < nextStudyCheckUtc || evidenceDir == null)
				return;
			nextStudyCheckUtc = now.AddSeconds(10);
			// estudios_resumen.csv (EST-v1: E2) y e1v2_resumen.csv (E1-v2, tools/e1.py): las claves no se pisan ("E2|..." y "E1-v2|...").
			string[] files = { Path.Combine(evidenceDir, "estudios_resumen.csv"), Path.Combine(evidenceDir, "e1v2_resumen.csv") };
			string s = "";
			foreach (string f in files)
				s += (File.Exists(f) ? File.GetLastWriteTimeUtc(f).Ticks.ToString(Inv) + "/" + new FileInfo(f).Length.ToString(Inv) : "-") + ";";
			if (s == studyStamp)
				return;
			studyStamp = s;
			try
			{
				var merged = new Dictionary<string, StudyRate>(StringComparer.Ordinal);
				foreach (string f in files)
				{
					if (!File.Exists(f)) continue;
					var lines = new List<string>();
					using (var fs = new FileStream(f, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
					using (var sr = new StreamReader(fs, Encoding.UTF8))
					{
						string l;
						while ((l = sr.ReadLine()) != null) lines.Add(l);
					}
					foreach (KeyValuePair<string, StudyRate> kv in StudyCsv.Parse(lines)) merged[kv.Key] = kv.Value;
				}
				studyRates = merged.Count == 0 ? null : merged;
			}
			catch (Exception) { studyRates = null; studyStamp = null; }
		}
		#endregion

		#region Properties
		[Display(Name = "Ubicación de los perfiles", Description = "Automatico: con las aperturas de dos sesiones o más a la vista (gráfica de contexto, o la de operación muy alejada), un perfil por sesión anclado al comienzo de su día; si no, el perfil del día mostrado en el borde. Bordes: siempre en el borde. PorSesion: siempre un perfil por sesión.", GroupName = "1. Perfil", Order = 0)]
		public MapLayout ProfileLayout { get; set; }

		[Display(Name = "Perfil de hoy", Description = "Perfil de volumen por precio de la RTH del día mostrado, en desarrollo si es el día en curso: filas del área de valor en violeta, fuera del valor en gris, fila del POC en lavanda. Por sesión, el de cada día a la vista.", GroupName = "1. Perfil", Order = 1)]
		public bool ShowTodayProfile { get; set; }

		[Display(Name = "Perfil del día anterior", Description = "Solo con los perfiles en el borde: el perfil de la RTH anterior (por sesión, cada día ya tiene el suyo).", GroupName = "1. Perfil", Order = 2)]
		public bool ShowPrevProfile { get; set; }

		[Display(Name = "Día anterior como", Description = "Contorno: solo el borde de su forma, del mismo lado que el perfil de hoy (se comparan de un vistazo y queda libre el lado donde está el precio). Barras: en barras azules del lado contrario, como hasta la 0.3.6.", GroupName = "1. Perfil", Order = 3)]
		public MapPrevStyle PrevProfileStyle { get; set; }

		[Display(Name = "Perfil de hoy a la izquierda", Description = "Sí: el perfil de hoy en el borde izquierdo. No: en el derecho.", GroupName = "1. Perfil", Order = 4)]
		public bool TodayProfileLeft { get; set; }

		[Range(8, 50)]
		[Display(Name = "Ancho máximo por sesión (% del panel)", Description = "Perfiles por sesión (la gráfica de contexto): el tope de cada perfil, que además no pasa del 60 % del tramo de su día. Los perfiles en los bordes (la gráfica de operación) usan «Ancho en los bordes».", GroupName = "1. Perfil", Order = 5)]
		public int ProfileWidthPercent { get; set; }

		[Range(5, 50)]
		[Display(Name = "Ancho en los bordes (% del panel)", Description = "0.4.1: largo de la fila con más volumen cuando los perfiles van en los bordes de la gráfica (hoy en un borde, ayer en el contorno o en el otro): 16 de fábrica. En la 0.4.0 usaban el 28 % de «Ancho máximo» y en la gráfica de 1 minuto quedaban muy grandes.", GroupName = "1. Perfil", Order = 5)]
		public int EdgeWidthPercent { get; set; }

		[Range(1, 400)]
		[Display(Name = "Alto de la fila (ticks)", Description = "Cada fila del perfil junta esta cantidad de ticks: 20 = 5 puntos en MNQ, y la fila de 20 con más volumen es el POC que se dibuja. Con el zoom, la fila se ajusta para medir entre 4 y 12 píxeles: si mediría menos se agrupan de a 2, 4, 10...; si mediría más (zoom cercano, 0.4.1) se divide en filas de 10, 5, 4, 2 o 1 tick.", GroupName = "1. Perfil", Order = 6)]
		public int ProfileRowTicks { get; set; }

		[Display(Name = "Perfil detrás de las velas", Description = "Sí: las filas no se pintan donde hay una vela, así el perfil nunca tapa el precio (las líneas y las etiquetas siguen adelante). No: encima de las velas, como hasta la 0.3.6.", GroupName = "1. Perfil", Order = 7)]
		public bool ProfileBehindBars { get; set; }

		[Range(10, 100)]
		[Display(Name = "Opacidad (%)", GroupName = "1. Perfil", Order = 8)]
		public int ProfileOpacity { get; set; }

		[Display(Name = "POC que se dibuja", Description = "FilaConMasVolumen: el POC es la fila más larga del perfil (su línea va por el centro de la fila y la etiqueta muestra el rango). UnTick: el precio único con más volumen, como hasta la 0.3.6. Los estudios (H2, contexto, E1, E2) usan siempre el de 1 tick; VAH y VAL no cambian.", GroupName = "1. Perfil", Order = 9)]
		public MapPocMode PocDrawMode { get; set; }

		[Display(Name = "POC, VAH y VAL de hoy", Description = "Los niveles del perfil de hoy mientras se forman: líneas cortas del ancho del perfil. Por sesión, los de cada día a lo largo de su día.", GroupName = "1. Perfil", Order = 10)]
		public bool ShowTodayLevels { get; set; }

		[Display(Name = "Perfil de la noche", Description = "Perfil de la sesión nocturna (18:00 a 09:30 ET) en turquesa. En el borde, ocupa el lugar del de hoy hasta que abre la RTH; por sesión, va anclado a la vela de las 18:00. Hay que recargar el indicador para que junte el volumen de la noche.", GroupName = "1. Perfil", Order = 11)]
		public bool ShowNightProfile { get; set; }

		[Display(Name = "Compuesto de las sesiones a la vista", Description = "Solo por sesión: la suma de los perfiles RTH de los días que se ven, en el borde izquierdo (área de valor en ámbar). Muestra dónde se negoció más en todo el tramo visible.", GroupName = "1. Perfil", Order = 12)]
		public bool ShowComposite { get; set; }

		[XmlIgnore]
		[Display(Name = "Color del área de valor", GroupName = "1. Perfil", Order = 13)]
		public Brush TodayVaBrush { get; set; }

		[Browsable(false)]
		public string TodayVaBrushSerializable { get { return Serialize.BrushToString(TodayVaBrush); } set { TodayVaBrush = Serialize.StringToBrush(value); } }

		[XmlIgnore]
		[Display(Name = "Color fuera del valor", GroupName = "1. Perfil", Order = 14)]
		public Brush OutsideBrush { get; set; }

		[Browsable(false)]
		public string OutsideBrushSerializable { get { return Serialize.BrushToString(OutsideBrush); } set { OutsideBrush = Serialize.StringToBrush(value); } }

		[XmlIgnore]
		[Display(Name = "Color del POC", GroupName = "1. Perfil", Order = 15)]
		public Brush TodayPocBrush { get; set; }

		[Browsable(false)]
		public string TodayPocBrushSerializable { get { return Serialize.BrushToString(TodayPocBrush); } set { TodayPocBrush = Serialize.StringToBrush(value); } }

		[Display(Name = "Área de valor y POC de ayer", Description = "En el borde: banda del área de valor tenue, VAH, VAL y POC de ayer en línea llena de lado a lado (el POC más grueso). Por sesión: los niveles de cada día, punteados, sobre el día siguiente. Color y grosor abajo.", GroupName = "2. Niveles", Order = 1)]
		public bool ShowValueArea { get; set; }

		[XmlIgnore]
		[Display(Name = "Color de POC, VAH y VAL de ayer", GroupName = "2. Niveles", Order = 6)]
		public Brush LevelsBrush { get; set; }

		[Browsable(false)]
		public string LevelsBrushSerializable { get { return Serialize.BrushToString(LevelsBrush); } set { LevelsBrush = Serialize.StringToBrush(value); } }

		[Range(1, 8)]
		[Display(Name = "Grosor de VAH y VAL (píxeles)", GroupName = "2. Niveles", Order = 7)]
		public int LevelsWidth { get; set; }

		[Range(1, 8)]
		[Display(Name = "Grosor del POC (píxeles)", GroupName = "2. Niveles", Order = 8)]
		public int PocWidth { get; set; }

		[XmlIgnore]
		[Display(Name = "Color de la sesión nocturna (máx y mín)", Description = "Línea punteada, para distinguirla de VAH y VAL.", GroupName = "2. Niveles", Order = 9)]
		public Brush NightBrush { get; set; }

		[Browsable(false)]
		public string NightBrushSerializable { get { return Serialize.BrushToString(NightBrush); } set { NightBrush = Serialize.StringToBrush(value); } }

		[Range(1, 8)]
		[Display(Name = "Grosor de la sesión nocturna (píxeles)", GroupName = "2. Niveles", Order = 10)]
		public int NightWidth { get; set; }

		[Display(Name = "Nodos de ayer (HVN / LVN)", Description = "Bandas de lado a lado en las zonas de mucho volumen (naranja) y de poco volumen (turquesa) del perfil anterior, con la regla VOL-v1. Apagado de fábrica desde la 0.4.0 (solo con los perfiles en el borde).", GroupName = "2. Niveles", Order = 2)]
		public bool ShowNodeBands { get; set; }

		[Display(Name = "Sesión nocturna (máximo y mínimo)", Description = "Desde las 18:00 ET del día anterior hasta las 09:30 ET.", GroupName = "2. Niveles", Order = 3)]
		public bool ShowOvernight { get; set; }

		[Display(Name = "Rango inicial de hoy (IB)", Description = "Máximo y mínimo de 09:30 a 10:30 ET. Apagado de fábrica desde la 0.4.0.", GroupName = "2. Niveles", Order = 4)]
		public bool ShowIbLines { get; set; }

		[Display(Name = "Etiquetas de los niveles", Description = "Compacto: solo el nombre (VAH ayer, Noche máx, IB mín, E1 stop A...); al acercar el puntero a una línea, su etiqueta muestra el precio. Completo: nombre largo y precio. Las etiquetas que quedarían una encima de otra van juntas en una.", GroupName = "2. Niveles", Order = 5)]
		public bool ShowLabels { get; set; }

		[Display(Name = "E1-v2: objetivo y stop A teóricos", Description = "Con el IB cerrado (10:30 ET): el objetivo de cada lado (borde + medio IB). Tras la primera ruptura: el objetivo y el stop A (borde roto - 0,6 IB, hacia adentro) de ese lado. Son niveles del estudio (ficha congelada E1-v2, tools/e1.py), no el stop activo de la ATM. Apagado de fábrica desde la 0.4.0.", GroupName = "4. Estudios", Order = 1)]
		public bool ShowE1Targets { get; set; }

		[Display(Name = "E2: máximo y mínimo RTH de ayer", Description = "Rojo: máximo de ayer. Verde: mínimo de ayer (estudio E2).", GroupName = "4. Estudios", Order = 2)]
		public bool ShowPrevHighLow { get; set; }

		[Display(Name = "Renglón de estudios en el panel", Description = "Compacto: E1/E2 de hoy. Completo: además la lectura principal de E1-v2 con los conteos de todas las rupturas (corte 15:55 ET; evidencia\\e1v2_resumen.csv) y E2 (evidencia\\estudios_resumen.csv), con su estado de validación.", GroupName = "4. Estudios", Order = 3)]
		public bool ShowStudies { get; set; }

		[Display(Name = "Lectura de contexto en el panel", Description = "A las 09:30 ET: dónde abre respecto de ayer (y distancias en ticks), visitas nocturnas al POC/VAH/VAL de ayer y ayer contra anteayer (POC y área de valor). Si abrió debajo del VAL de ayer, un renglón 'RTH:' con el toque del VAL, la confirmación del reingreso (cierre de 5 min adentro hasta las 10:25) y qué llegó primero hasta las 10:30 (POC o debajo del VAL), cada uno con su hora. Mismo cálculo que tools/contexto.py (CTX-v1). Hacen falta 3 días cargados o más.", GroupName = "5. Contexto", Order = 1)]
		public bool ShowContext { get; set; }

		[Display(Name = "Panel", Description = "Compacto: un renglón sin precios (dónde abrió, el reingreso mientras se resuelve, E1 y E2 de hoy, y si ayer está incompleto), como mucho la mitad del ancho; antes de la apertura, sin panel. Etiquetas sin precio (aparece al acercar el puntero a la línea) y sin nombre en el renglón de indicadores. Completo: todo el texto (niveles, distancias en ticks, horas, la noche y anteayer, históricos de los estudios, VWAP, IB, nodos y volúmenes), etiquetas con precio y el nombre en el renglón de indicadores. Oculto: sin texto (el dibujo sigue).", GroupName = "3. Panel", Order = 0)]
		public MnqPanelMode InfoPanel { get; set; }

		[Display(Name = "Posición del panel", GroupName = "3. Panel", Order = 1)]
		public TextPosition PanelPosition { get; set; }

		[Range(8, 24)]
		[Display(Name = "Tamaño de fuente", GroupName = "3. Panel", Order = 2)]
		public int PanelFontSize { get; set; }

		[Display(Name = "Estado en evidencia", Description = "Escribe mapa_grafica_<instrumento>_<velas>_estado.txt en la carpeta de capturas: versión, dónde quedaron los perfiles, tamaños en píxeles, niveles dibujados y el error de dibujo si lo hubo. No guarda operaciones ni datos de cuentas.", GroupName = "3. Panel", Order = 3)]
		public bool LogStatus { get; set; }
		#endregion
	}
}

#region NinjaScript generated code. Neither change nor remove.

namespace NinjaTrader.NinjaScript.Indicators
{
	public partial class Indicator : NinjaTrader.Gui.NinjaScript.IndicatorRenderBase
	{
		private MNQMapa[] cacheMNQMapa;
		public MNQMapa MNQMapa()
		{
			return MNQMapa(Input);
		}

		public MNQMapa MNQMapa(ISeries<double> input)
		{
			if (cacheMNQMapa != null)
				for (int idx = 0; idx < cacheMNQMapa.Length; idx++)
					if (cacheMNQMapa[idx] != null &&  cacheMNQMapa[idx].EqualsInput(input))
						return cacheMNQMapa[idx];
			return CacheIndicator<MNQMapa>(new MNQMapa(), input, ref cacheMNQMapa);
		}
	}
}

namespace NinjaTrader.NinjaScript.MarketAnalyzerColumns
{
	public partial class MarketAnalyzerColumn : MarketAnalyzerColumnBase
	{
		public Indicators.MNQMapa MNQMapa()
		{
			return indicator.MNQMapa(Input);
		}

		public Indicators.MNQMapa MNQMapa(ISeries<double> input )
		{
			return indicator.MNQMapa(input);
		}
	}
}

namespace NinjaTrader.NinjaScript.Strategies
{
	public partial class Strategy : NinjaTrader.Gui.NinjaScript.StrategyRenderBase
	{
		public Indicators.MNQMapa MNQMapa()
		{
			return indicator.MNQMapa(Input);
		}

		public Indicators.MNQMapa MNQMapa(ISeries<double> input )
		{
			return indicator.MNQMapa(input);
		}
	}
}

#endregion
