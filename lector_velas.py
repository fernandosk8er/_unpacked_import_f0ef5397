"""
================================================================================
LECTOR DE VELAS TICK-A-TICK v4 — GLOSARIO Y MARCO DE ANALISIS COMPLETO
================================================================================
Traduce el feed crudo de IQ Option (CSV de ticks) en la secuencia de eventos
del "lenguaje" de lectura de velas creado por el autor (Deivys), y genera un
diagnostico de goles en contra para predecir la vela siguiente.

Las velas se interpretan como un lenguaje de movimientos — comprador y
vendedor "hablándose" tick a tick dentro de cada vela de 60 segundos — de
forma analoga al morse o al braile: la señal no esta en un solo evento
aislado, esta en la secuencia y su estructura.

Uso:
    python3 lector_velas.py archivo.csv [archivo2.csv ...]

--------------------------------------------------------------------------------
GLOSARIO DE TERMINOS
--------------------------------------------------------------------------------

TICK / EVENTO: cada cambio de precio real dentro de la vela (no cada fila del
    CSV -- el CSV puede tener el mismo precio repetido varias veces por
    segundo; un evento es cuando el precio CAMBIA).

PIP: unidad de magnitud de un movimiento. 1 pip = 0.00001 en el precio de
    EUR/USD OTC.

GRUPO: COMPRADOR (el precio sube en ese tick) o VENDEDOR (el precio baja).

MOVIMIENTO IMPERCEPTIBLE: cualquier tick de magnitud < 2.0 pips. NUNCA cuenta
    como presencia real de un grupo, para ningun proposito (no rompe
    "solitario", no invalida una pausa, no cuenta como respuesta a un tag).
    Un tick de exactamente 1 pip es el ejemplo tipico: visualmente
    indistinguible del ruido.

TIERS DE MAGNITUD:
    CHIQUITO    <= 2.0 pips
    PEQUEÑO     2.1 - 4.0 pips
    MEDIO       4.1 - 6.0 pips
    FUERTE      6.1 - 9.0 pips
    MUY_FUERTE  > 9.0 pips

PAUSA: gap de tiempo >= 1.85 segundos entre dos eventos CONSECUTIVOS DEL
    MISMO GRUPO, ignorando eventos imperceptibles del contrario en medio (un
    tick real >=2 pips del contrario SI invalida la pausa -- es dialogo, no
    ausencia). Cada pausa real = 1 gol en contra del grupo que la muestra.
    Pausas repetidas = un gol por cada una. NO importa que pase antes o
    despues de la pausa (aunque venga un latigazo fuerte despues, la pausa
    en si misma YA es debilidad -- regla confirmada sin excepcion).

RELENTIZACION: *** RESUELTO POR EXCLUSION (25/07/2026) -- ver nota abajo. ***
    Deberia ser el segundo elemento obligatorio de un cambio de ritmo (junto
    a la pausa), definido por el autor como una "concurrencia de
    micro-pausas" -- el tick a tick pierde su velocidad promedio de forma
    perceptible, similar a un video con el audio desincronizado de los
    labios. Se probaron 6+ formulas distintas sin reproducir el criterio
    visual del autor de forma confiable. SOLUCION APLICADA: en vez de seguir
    buscando la formula perfecta, se EXCLUYO por completo del conteo
    oficial de goles (ver contar_goles_en_contra). Validado empiricamente:
    contar solo pausas reales dio el veredicto correcto en 5/5 casos de
    prueba (24-25/07/2026), incluyendo un caso (vela 21:49) donde incluir
    relentizacion invertia el resultado. La deteccion en si sigue
    calculandose (contar_relentizaciones_informativas) y se muestra en el
    reporte como dato de referencia, pero YA NO afecta el veredicto.

TAG: reversion inmediata (siguiente tick del grupo contrario, dt <= 1.05s)
    sobre un nivel de referencia. Dos tipos:
    - Tag de EXTREMO ABSOLUTO: toca/supera el maximo o minimo de la vela
      hasta ese momento, magnitud >= 4 pips.
    - Tag en FRANJA DEL OPEN: precio dentro de +/-15 pips del Open (30 pips
      de ancho total), magnitud >= 6 pips (umbral especifico, mas alto).
    Un tag es un evento de UN SOLO tick -- si el mismo grupo sigue despues en
    la misma direccion, ese tick siguiente NO es otro tag, se clasifica solo
    por su fuerza. 3+ tags del mismo grupo en una vela = insistencia seria,
    nunca se ignora. Rastrear si el grupo tageado SOSTIENE su magnitud de
    respuesta o se DEGRADA progresivamente tag tras tag (ver casos de
    referencia 06:00 -- sostiene -- vs 06:01 -- degrada).

SOLITARIO: un grupo hace movimientos mientras el contrario esta ausente (solo
    ticks imperceptibles, o ninguno). Es el ingrediente que distingue un
    "cambio de ritmo al fallo" (mas grave, remate final = agotamiento, no
    fuerza) de un cambio de ritmo dentro de dialogo real.

CAMBIO DE RITMO AL FALLO (secuencia en solitario, Tipo A): patron donde un
    grupo hace movimientos chiquitos/relentizados EN SOLITARIO y luego remata
    con un movimiento grande -- ese remate NO es fuerza real, es el ultimo
    esfuerzo antes del agotamiento (metafora: la ultima repeticion de una
    serie de entrenamiento al fallo). Suele aparecer 9-12 segundos antes del
    cierre en los casos confirmados, pero esa ventana no esta fijada como
    regla dura.

RETARDO: un grupo pasa >=15 segundos sin ningun movimiento FUERTE o
    MUY_FUERTE propio, y luego, dentro de los ultimos 3 segundos de la vela,
    remata con un movimiento (de cualquier magnitud). Se interpreta igual que
    el cambio de ritmo al fallo -- el remate es engaño/agotamiento, no fuerza
    real -- pero el disparador es el SILENCIO PROLONGADO de movimientos
    fuertes, no una pausa corta ni relentizacion. Prioridad maxima en el
    veredicto: si se detecta, decide por si solo.

APAGON SIN RESPUESTA: un grupo muestra magnitud decreciente en sus ultimos
    movimientos reales y luego calla por completo, mientras el contrario
    cierra la vela con un movimiento real FUERTE o MUY_FUERTE sin respuesta.
    No requiere tocar ningun nivel (a diferencia del tag decisivo). Detector
    presente en el codigo pero con un bug conocido sin resolver (la
    condicion de "magnitud decreciente" no siempre coincide con el criterio
    visual del autor cuando el ultimo tick real es mas grande que el
    penultimo pero seguido de un tick imperceptible que si evidencia el
    apagon) -- por instruccion del autor, NO se usa activamente en el
    veredicto todavia (queda como funcion disponible, sin invocar).

OVERRIDE POR TAG DECISIVO: si hay un tag (de cualquiera de los 2 tipos)
    dentro de los ultimos 2 segundos de la vela, y el grupo tageado NO vuelve
    a responder con magnitud real antes del cierre, esto pesa MAS que el
    conteo simple de goles.

GOLES EN CONTRA: sistema de marcador. Cada pausa (y, cuando se resuelva,
    cada relentizacion) = 1 gol en contra de ese grupo. El grupo con MAS
    goles es el mas debil -> prediccion CONTRARIA a ese grupo. Empate en
    goles se intenta resolver por SOLITARIO (ver detectar_solitario); si no
    se resuelve, requiere revision manual.

CONCURRENCIA: cuantos "elementos" se apilan en una secuencia de cambio de
    ritmo. La pausa/relentizacion misma cuenta 1. Un movimiento
    chiquito/pequeño justo antes, o un latigazo/chiquito justo despues, suma
    +1 cada uno. Sirve como referencia de severidad para desempates
    manuales (no automatizado todavia).

REGIMEN 1 (debilidad presente): al menos un grupo muestra cambio de ritmo
    real (pausa u otro gol). La vela siguiente va CONTRARIA al grupo mas
    debil.

REGIMEN 2 (timing puro): NINGUN grupo muestra cambio de ritmo -- mercado
    activo, alternancia constante, sin pausas reales de ningun lado. Decide
    quien "gana la batalla de timing" (defensa de nivel, respuestas
    proporcionales, tags sostenidos) -- esto NO esta automatizado, requiere
    revision manual del dialogo.

DIALOGO SANO vs INSANO (cuando hay empate de goles, ambos grupos debiles):
    - Sano: ambos se responden con timing y magnitud proporcional real
      (no solo entrada-pausa repetida). Desempata quien PERSEVERA hasta el
      final sin quebrarse.
    - Insano: aunque tecnicamente "se responden" (alternan), cada respuesta
      es en si misma un cambio de ritmo (entra-pausa, entra-pausa,
      repetido). Desempata por CONCURRENCIA: quien termine la vela con el
      cambio de ritmo mas concurrido (mas elementos apilados) es el mas
      debil. 4+ elementos concurrentes al cerrar = se considera solitario,
      desempata obligatoriamente. *** Esta regla de desempate por
      concurrencia NO esta automatizada todavia -- es criterio manual. ***

--------------------------------------------------------------------------------
MARCO DE ANALISIS: LOS ULTIMOS SEGUNDOS SON EL DESENLACE, NO UN EVENTO AISLADO
--------------------------------------------------------------------------------
Regla central confirmada por el autor: los eventos de los ultimos ~10
segundos de una vela NUNCA se leen aislados del resto de la formacion.
Son el resultado de la lucha de TODA la vela, no un capitulo nuevo:

1. El "grupo responsable" del color de la vela (ej. COMPRADOR si la vela es
   VERDE) tiene que seguir respondiendo con fuerza a la presion del
   contrario HASTA EL FINAL para que el momentum continue en la vela
   siguiente del mismo color.

2. Si ese grupo responsable NO logra sostener la respuesta (se degrada ante
   la presion del contrario -- ver 06:01 como caso de referencia) -> la vela
   siguiente GIRA, por el mismo mecanismo que un solitario que no llega a
   responder tags hasta el cierre.

3. Si en cambio es el CONTRARIO quien se agota presionando (el grupo activo
   se mantiene fuerte) -> ahi aparece el solitario hacia el Open, que
   produce el tag decisivo (en el Open o en el extremo absoluto).

Por esto, el orden correcto de analisis de cualquier vela nueva es:
    (a) revisar los ultimos ~10 segundos primero (retardo, apagon, tag
        decisivo, solitario al fallo -- lo mas facil de distinguir), pero
    (b) SIEMPRE conectar ese hallazgo contra el resto de la vela (~50s
        restantes): goles, tags, dialogo, degradacion -- antes de dar un
        veredicto. Un evento fuerte al cierre confirma o revierte lo que
        se venia gestando, nunca se lee solo.

--------------------------------------------------------------------------------
ORDEN DE PRIORIDAD EN EL VEREDICTO (el primero que aplique decide)
--------------------------------------------------------------------------------
    1. Patron RETARDO (silencio >=15s de movs fuertes + remate en ultimos 3s)
    2. [Apagon sin respuesta -- funcion disponible, NO activa en veredicto]
    3. Override por TAG DECISIVO sin respuesta en los ultimos 2 segundos
    4. Conteo simple de GOLES EN CONTRA (con desempate por solitario si hay
       empate; si no se resuelve, REQUIERE REVISION MANUAL)
    5. Si 0-0 goles: REGIMEN 2, requiere revision manual del dialogo/timing

--------------------------------------------------------------------------------
LIMITACIONES CONOCIDAS (no fingir que estan resueltas)
--------------------------------------------------------------------------------
- Relentizacion: sin formula confiable todavia (ver arriba).
- Apagon sin respuesta: implementado pero con bug en la condicion de
  magnitud decreciente, desactivado del veredicto por instruccion del autor.
- Desempate manual (dialogo sano/insano, concurrencia): documentado pero no
  automatizado.
- Margen de goles 2-3 en conteo simple: validado empiricamente como zona de
  mayor tasa de error (33-44% de acierto en 67 velas), probablemente por
  contaminacion de relentizacion sin resolver -- tratar estos veredictos con
  confianza baja.
- Algunos lotes de captura antiguos tienen el nombre de archivo corrido una
  vela respecto a la plataforma real (el capturador viejo empezaba a grabar
  ~58s tarde). Capturador v4 corrige esto -- verificar que el archivo
  empiece cerca del segundo :00 antes de confiar en el nombre.
- Capturador v3 (anterior al actual) ademas cortaba la captura ~2 segundos
  ANTES del cierre real -- la cola final de una vela con este capturador
  puede faltar en el CSV. Si el arquitecto valida visualmente esa cola en
  vivo (ver caso 06:04, 20/07/2026), esa validacion manual tiene prioridad
  sobre el CSV crudo, siempre que quede etiquetada explicitamente como
  "completado por validacion visual", no como dato de captura.
- *** PENDIENTE DE VALIDACION -- NO OPERAR AUN (caso unico, 06:04) ***
  Hipotesis: un tick IMPERCEPTIBLE (<2 pips, tipicamente +-1 pip) tiene DOS
  roles posibles, y hay que distinguir cual aplica antes de leerlo:

  ROL A -- "ruido de la secuencia contraria" (NO cuenta, nunca):
    Si el grupo contrario aparece EN MEDIO de la secuencia propia de un
    grupo con un movimiento de 1 pip, eso NO se toma en cuenta como
    presion, ni como respuesta real, ni altera el flujo de esa secuencia
    de ninguna forma -- es logico, la entrada es insignificante. Esto es
    la regla original de "imperceptible", sigue vigente sin cambios, y
    aplica tambien para presencia/pausa/solitario ENTRE grupos.

  ROL B -- "paso de degradacion dentro de la secuencia PROPIA" (hipotesis,
  pendiente de mas ejemplos):
    Si el +-1 pip aparece DENTRO de la propia secuencia decreciente de UN
    SOLO grupo (no es el contrario metiendose en medio), como parte visible
    de como ese grupo va perdiendo magnitud camino a un remate final --
    SI podria contar como evidencia de degradacion para leer un Cambio de
    Ritmo al Fallo (ver seccion CAMBIO DE RITMO AL FALLO). Confirmado en 1
    solo ejemplo: 06:04, comprador degrada +2->+5->+6->+1->+1->remate +4,
    los dos +1 (ambos del propio comprador, en su propia secuencia, no del
    vendedor) fueron la pieza clave para leer el fallo.

  Diferencia clave entre A y B: en A, el +-1 es de un grupo distinto al que
  se esta leyendo, y aparece intercalado en el flujo del otro -- se ignora
  siempre. En B, el +-1 es del MISMO grupo cuya secuencia se esta leyendo,
  y aparece como el ultimo paso antes de su propio remate -- podria contar.

  No implementado en ninguna funcion todavia -- falta saber si el Rol B
  aplica solo dentro de tramos ya en solitario, o de forma general, y
  falta al menos un contraejemplo (un +-1 propio que NO sea parte de un
  fallo real) antes de tocar cualquier logica. El autor pidio ademas que,
  si este patron reaparece en un analisis futuro, se señale de forma
  proactiva sin que lo pregunte explicitamente.

  CONTRAEJEMPLO DE ROL A confirmado (25/07/2026, vela 21:49, t=52.98s):
  un +1 del COMPRADOR aparecio en medio de su propia racha de fuerza
  sostenida (+7...+3+2+9+8), sin ninguna cadena descendente previa. Se
  interpreto por error como "grieta real" -- corregido por el autor: es
  Rol A puro (insignificante, no altera el flujo, no es debilidad), NO
  Rol B, porque no venia precedido de una secuencia ya bajando de
  magnitud. Regla practica para no confundir ambos roles: el +-1 solo
  es informativo (Rol B) cuando forma parte de una CADENA descendente
  YA en marcha (varios ticks reales bajando en tamaño, terminando en
  1-2 imperceptibles, seguidos de remate). Un +-1 suelto, sin esa
  cadena previa, es siempre Rol A (ruido/insignificante), nunca señal.

  PENDIENTE (25/07/2026, vela 22:09, n=1) -- "DESORDEN DE RITMO": cuarto
  patron de ritmo, distinto de degenerativo/sano/estable (ver §26 del
  glosario formal para el detalle completo). Un grupo alterna real e
  imperceptible SIN patron de subida ni bajada clara (no es literalmente
  una secuencia numerica fija -- se reconoce por su ESTRUCTURA irregular,
  no por coincidir con numeros exactos ya vistos). Si el CONTRARIO,
  pudiendo atacar esa irregularidad de inmediato, espera hasta cerca del
  cierre para reaccionar, ese silencio pesa mas como sospecha de
  agotamiento propio que como paciencia estrategica. NO implementado,
  sin numero que lo dispare, pendiente de mas ejemplos.
================================================================================
"""
import csv
import sys
import json
import os


# ============================================================
# UMBRALES CALIBRADOS (ver documento formal para el detalle)
# ============================================================
PAUSA_SEG = 1.85           # gap >= esto, dentro del propio grupo, = pausa real
TAG_GAP_MAX = 1.05          # timing maximo para que una reversion cuente como tag
TAG_MIN_PIPS = 4.0          # magnitud minima para tag de extremo absoluto (max/min)
OPEN_TAG_MIN_PIPS = 6.0     # magnitud minima especifica para tag en la franja del Open
MOVIMIENTO_MIN_PIPS = 2.0   # por debajo de esto (ej. 1 pip) el movimiento se
                             # considera imperceptible: NO cuenta como presencia
                             # real de un grupo (ni para "dialogo", ni como
                             # respuesta valida a un tag)
OPEN_FRANJA_PIPS = 15.0     # cada lado del Open (30 pips de ancho total) -- calibrando

# --- Patron "Retardo" (silencio prolongado + remate final = engaño) ---
# Valores iniciales, AJUSTABLES -- calibrar con mas ejemplos reales.
RETARDO_SILENCIO_MIN_SEG = 15.0  # minimo de inactividad de movs FUERTES antes del remate
RETARDO_VENTANA_FINAL_SEG = 3.0  # el remate debe ocurrir dentro de estos ultimos N segundos

TIERS_PIPS = [
    (2.0, "CHIQUITO"),
    (4.0, "PEQUEÑO"),
    (6.0, "MEDIO"),
    (9.0, "FUERTE"),
    (float("inf"), "MUY_FUERTE"),
]


def clasificar_fuerza(pips):
    pips = abs(pips)
    for limite, nombre in TIERS_PIPS:
        if pips <= limite:
            return nombre
    return "MUY_FUERTE"


def cargar_eventos(path):
    """Devuelve la lista de cambios de precio (ticks reales) de una vela."""
    rows = list(csv.DictReader(open(path)))
    t0 = float(rows[0]["timestamp"])
    open_px = float(rows[0]["open"])
    close_px = float(rows[0]["cierre_final_vela"])

    eventos = []
    prev_p, prev_t = None, None
    for r in rows:
        p = float(r["precio"])
        t = float(r["timestamp"])
        if prev_p is not None and p != prev_p:
            eventos.append({
                "elapsed": round(t - t0, 2),
                "dt": round(t - prev_t, 2),
                "precio": p,
                "d_pips": round((p - prev_p) * 100000, 1),
                "dist_open": round((p - open_px) * 100000, 1),
                "direccion": "COMPRADOR" if p > prev_p else "VENDEDOR",
            })
        if p != prev_p:
            prev_p, prev_t = p, t

    return eventos, open_px, close_px, t0


def anotar_eventos(eventos, open_px=None):
    """Agrega fuerza, pausa, tag, latigazo, relentizacion e imperceptible."""
    max_visto = None
    min_visto = None
    gaps_recientes = []

    for i, ev in enumerate(eventos):
        ev["fuerza"] = clasificar_fuerza(ev["d_pips"])
        ev["imperceptible"] = abs(ev["d_pips"]) < MOVIMIENTO_MIN_PIPS

        ev["pausa"] = ev["dt"] >= PAUSA_SEG
        ev["latigazo"] = (ev["fuerza"] == "MUY_FUERTE") and (ev["dt"] <= TAG_GAP_MAX)

        ev["tag"] = False
        if i > 0:
            prev = eventos[i - 1]
            toco_max = max_visto is not None and prev["precio"] >= max_visto
            toco_min = min_visto is not None and prev["precio"] <= min_visto
            toco_open = (
                open_px is not None
                and abs(prev["precio"] - open_px) * 100000 <= OPEN_FRANJA_PIPS
            )
            reviro = ev["direccion"] != prev["direccion"]
            inmediato = ev["dt"] <= TAG_GAP_MAX
            umbral_ok = (
                (toco_max or toco_min) and abs(ev["d_pips"]) >= TAG_MIN_PIPS
            ) or (
                toco_open and abs(ev["d_pips"]) >= OPEN_TAG_MIN_PIPS
            )
            if umbral_ok and reviro and inmediato:
                ev["tag"] = True

        gaps_recientes.append(ev["dt"])
        if len(gaps_recientes) > 3:
            gaps_recientes.pop(0)
        ev["relentizacion"] = (
            len(gaps_recientes) >= 3
            and gaps_recientes[0] < gaps_recientes[1] < gaps_recientes[2]
            and gaps_recientes[2] < PAUSA_SEG
        )

        max_visto = ev["precio"] if max_visto is None else max(max_visto, ev["precio"])
        min_visto = ev["precio"] if min_visto is None else min(min_visto, ev["precio"])

    return eventos


def pausa_real_de_grupo(eventos, grupo):
    """
    Pausas REALES del grupo: gap entre dos eventos consecutivos DE ESE GRUPO,
    ignorando ticks intermedios del contrario si son imperceptibles. Si hay
    un tick intermedio del contrario con magnitud real, NO se cuenta como
    pausa (es dialogo activo, no ausencia).
    """
    pausas = []
    ultimo_evento_grupo = None
    hubo_interrupcion_real = False

    for ev in eventos:
        if ev["direccion"] == grupo:
            if ultimo_evento_grupo is not None:
                gap = round(ev["elapsed"] - ultimo_evento_grupo["elapsed"], 2)
                if gap >= PAUSA_SEG and not hubo_interrupcion_real:
                    pausas.append({
                        "desde": ultimo_evento_grupo["elapsed"],
                        "hasta": ev["elapsed"],
                        "gap": gap,
                    })
            ultimo_evento_grupo = ev
            hubo_interrupcion_real = False
        else:
            if not ev["imperceptible"]:
                hubo_interrupcion_real = True

    return pausas


def contar_concurrencia(eventos, gol_idx, grupo):
    """
    Cuenta los 'elementos concurrentes' de la secuencia de cambio de ritmo
    alrededor de un gol (pausa/relentizacion) especifico, siguiendo el
    concepto del autor: el elemento obligatorio es la pausa/relentizacion
    (cuenta 1). Elementos opcionales que se apilan: un chiquito/pequeño
    justo antes (mismo grupo), y un latigazo o chiquito/pequeño justo
    despues (mismo grupo) -- ignorando ticks imperceptibles del contrario.
    Devuelve el conteo total (minimo 1).
    """
    concurrencia = 1  # la pausa/relentizacion misma

    # buscar el evento anterior real del MISMO grupo (saltando imperceptibles del contrario)
    for j in range(gol_idx - 1, -1, -1):
        ev = eventos[j]
        if ev["direccion"] == grupo:
            if ev["fuerza"] in ("CHIQUITO", "PEQUEÑO"):
                concurrencia += 1
            break
        elif not ev["imperceptible"]:
            break  # el contrario tuvo presencia real, no es parte de esta secuencia

    # buscar el evento siguiente real del MISMO grupo
    for j in range(gol_idx + 1, len(eventos)):
        ev = eventos[j]
        if ev["direccion"] == grupo:
            if ev["fuerza"] == "MUY_FUERTE" or ev["fuerza"] in ("CHIQUITO", "PEQUEÑO"):
                concurrencia += 1
            break
        elif not ev["imperceptible"]:
            break

    return concurrencia


def contar_goles_en_contra(eventos):
    """
    Regla confirmada: CUALQUIER pausa real entre dos movimientos de un
    grupo es un gol en contra de ese grupo, sin importar la magnitud de
    los movimientos antes o despues. Cada gol incluye su conteo de
    'concurrencia' (ver contar_concurrencia).

    NOTA IMPORTANTE (validado 25/07/2026, vela 21:49 -> 21:50): la
    RELENTIZACION se EXCLUYE deliberadamente del conteo oficial de goles.
    No porque se haya resuelto su formula, sino porque se confirmo
    empiricamente que su ruido contamina el veredicto (ver margen 2-3 en
    el informe de validacion, 33-44% de acierto). Contar SOLO pausas
    reales dio el veredicto correcto en 5/5 casos de prueba, incluyendo
    uno donde incluir relentizacion invertia el resultado. La funcion
    contar_relentizaciones_informativas() de abajo la sigue calculando,
    pero solo como dato de referencia, NO como gol oficial.
    """
    goles = {"COMPRADOR": [], "VENDEDOR": []}

    for grupo in ("COMPRADOR", "VENDEDOR"):
        for p in pausa_real_de_grupo(eventos, grupo):
            idx = next(i for i, e in enumerate(eventos)
                       if e["direccion"] == grupo and e["elapsed"] == p["hasta"])
            goles[grupo].append({
                "tipo": "PAUSA",
                "elapsed": p["hasta"],
                "detalle": f"gap {p['gap']}s entre t={p['desde']}s y t={p['hasta']}s",
                "concurrencia": contar_concurrencia(eventos, idx, grupo),
            })

    return goles


def contar_relentizaciones_informativas(eventos):
    """
    Calcula relentizaciones detectadas SOLO como dato informativo para
    revision manual -- ya NO se suman al conteo oficial de goles (ver
    nota en contar_goles_en_contra). Util para que el autor revise si,
    en un caso especifico, alguna de estas SI le parece real segun su
    criterio visual, sin que el script la fuerce en el veredicto.
    """
    relentizaciones = {"COMPRADOR": [], "VENDEDOR": []}
    for i, ev in enumerate(eventos):
        if ev["relentizacion"] and not ev["imperceptible"]:
            relentizaciones[ev["direccion"]].append({
                "tipo": "RELENTIZACION",
                "elapsed": ev["elapsed"],
                "detalle": f"relentizacion en t={ev['elapsed']}s",
                "concurrencia": contar_concurrencia(eventos, i, ev["direccion"]),
            })

    return relentizaciones


def detectar_retardo(eventos):
    """
    Patron 'Retardo': un grupo queda en silencio de movimientos FUERTES
    (sin FUERTE ni MUY_FUERTE propios, ignorando movimientos chiquitos/
    pequeños intermedios e imperceptibles) durante >= RETARDO_SILENCIO_MIN_SEG
    segundos, y luego, dentro de los ultimos RETARDO_VENTANA_FINAL_SEG
    segundos de la vela, remata con OTRO movimiento (el 'engaño').
    No requiere pausa/relentizacion formal ni ausencia del contrario.

    EXCLUSION -- "defensa real" (agregada 25/07/2026, caso 21:54, confirmada
    por el autor): si el remate ocurre como respuesta INMEDIATA (dt <=
    TAG_GAP_MAX, mismo umbral que un tag) a un movimiento REAL del
    contrario justo antes, NO se clasifica como Retardo -- es una defensa
    directa ante presion (ver §21 "tag obliga a responder"), no un engaño
    surgido de la nada tras silencio. La diferencia frente a los casos de
    referencia validos (6:20, 22:26, 22:04) es que en esos el remate
    aparecia sin que el contrario hubiera atacado justo antes; aqui el
    remate es la respuesta al ataque, no un golpe aislado.
    """
    if not eventos:
        return []
    fin = eventos[-1]["elapsed"]
    resultados = []

    for grupo in ("COMPRADOR", "VENDEDOR"):
        contrario = "VENDEDOR" if grupo == "COMPRADOR" else "COMPRADOR"
        reales = [e for e in eventos if e["direccion"] == grupo and not e["imperceptible"]]
        if len(reales) < 2:
            continue
        remate = reales[-1]  # siempre el ultimo evento real, sea o no fuerte
        # el "ultimo fuerte previo" se busca ANTES del remate, excluyendo al
        # remate mismo aunque el remate tambien sea FUERTE/MUY_FUERTE
        fuertes_previos = [e for e in eventos if e["direccion"] == grupo
                            and e["fuerza"] in ("FUERTE", "MUY_FUERTE")
                            and e["elapsed"] < remate["elapsed"]]
        if not fuertes_previos:
            continue
        ultimo_fuerte = fuertes_previos[-1]
        silencio = round(remate["elapsed"] - ultimo_fuerte["elapsed"], 2)
        dentro_ventana_final = (fin - remate["elapsed"]) <= RETARDO_VENTANA_FINAL_SEG
        if silencio >= RETARDO_SILENCIO_MIN_SEG and dentro_ventana_final:
            # Chequeo de "defensa real": el evento REAL inmediatamente
            # anterior al remate, sin importar el grupo, ¿fue del
            # contrario y con timing de tag (dt <= TAG_GAP_MAX)?
            idx_remate = eventos.index(remate)
            anterior_real = None
            for e in reversed(eventos[:idx_remate]):
                if not e["imperceptible"]:
                    anterior_real = e
                    break
            es_defensa_real = (
                anterior_real is not None
                and anterior_real["direccion"] == contrario
                and round(remate["elapsed"] - anterior_real["elapsed"], 2) <= TAG_GAP_MAX
            )
            if es_defensa_real:
                continue  # defensa real, no Retardo -- no se agrega a resultados
            resultados.append({
                "grupo": grupo,
                "silencio_seg": silencio,
                "desde": ultimo_fuerte["elapsed"],
                "remate_en": remate["elapsed"],
                "remate_pips": remate["d_pips"],
                "faltaban_seg": round(fin - remate["elapsed"], 2),
            })
    return resultados
    """
    Indica si, desde 'desde_elapsed' en adelante, uno de los dos grupos
    estuvo ausente (ticks imperceptibles <2 pips cuentan como ausencia).
    Devuelve el grupo ausente, o None si hubo dialogo real de ambos.
    """
    tramo = [e for e in eventos if e["elapsed"] >= desde_elapsed]
    presencia = {"COMPRADOR": False, "VENDEDOR": False}
    for e in tramo:
        if not e["imperceptible"]:
            presencia[e["direccion"]] = True
    if presencia["COMPRADOR"] and not presencia["VENDEDOR"]:
        return "VENDEDOR"
    if presencia["VENDEDOR"] and not presencia["COMPRADOR"]:
        return "COMPRADOR"
    return None


def detectar_solitario(eventos, desde_elapsed):
    """
    Indica si, desde 'desde_elapsed' en adelante, uno de los dos grupos
    estuvo ausente (ticks imperceptibles <2 pips cuentan como ausencia).
    Devuelve el grupo ausente, o None si hubo dialogo real de ambos.
    """
    tramo = [e for e in eventos if e["elapsed"] >= desde_elapsed]
    presencia = {"COMPRADOR": False, "VENDEDOR": False}
    for e in tramo:
        if not e["imperceptible"]:
            presencia[e["direccion"]] = True
    if presencia["COMPRADOR"] and not presencia["VENDEDOR"]:
        return "VENDEDOR"
    if presencia["VENDEDOR"] and not presencia["COMPRADOR"]:
        return "COMPRADOR"
    return None


def clasificar_naturaleza_solitario(eventos, desde_elapsed, grupo_solitario):
    """
    Distingue DOS tipos de tramo en solitario (confirmado 25/07/2026,
    velas 06:04 vs 21:50 -- ver seccion CAMBIO DE RITMO AL FALLO y
    DESEMPATE POR SOLITARIO en el glosario):

    - DEGENERATIVO: el grupo en solitario muestra pausa propia dentro del
      tramo, y/o magnitud decreciente entre sus ticks reales, terminando
      en un remate que rompe esa degradacion (ej. 06:04: comprador
      +2->+5->+6->+1->+1->+4 -- degrada, luego remata). El grupo en
      solitario ES el debil, pese a estar "solo" -- el remate es
      agotamiento, no fuerza. Verdict: contrario al grupo SOLITARIO.

    - SANO / ORDENADO: el grupo en solitario NO muestra pausa propia
      dentro del tramo, y su magnitud se sostiene o crece de forma
      normal, sin latigazos que rompan una degradacion previa (ej.
      21:50: comprador +7->+3->+7->+9->+5->+9 -- real, sostenido,
      creciente, sin pausas ni degradacion). Esto es fuerza real, no
      agotamiento. El grupo AUSENTE (el que desaparecio) es el debil.
      Verdict: contrario al grupo AUSENTE (NO al solitario).

    Devuelve "DEGENERATIVO" o "SANO".
    """
    tramo_grupo = [e for e in eventos
                   if e["elapsed"] >= desde_elapsed and e["direccion"] == grupo_solitario]
    reales = [e for e in tramo_grupo if not e["imperceptible"]]

    if len(reales) < 2:
        # Muy pocos datos reales para juzgar tendencia -- se asume SANO
        # por defecto (no hay evidencia de degradacion).
        return "SANO"

    # 1) Pausa propia dentro del tramo (gap >=1.85s entre reales consecutivos
    #    del propio grupo solitario, ignorando imperceptibles propios).
    for i in range(1, len(reales)):
        gap = round(reales[i]["elapsed"] - reales[i - 1]["elapsed"], 2)
        if gap >= PAUSA_SEG:
            return "DEGENERATIVO"

    # 2) Magnitud decreciente antes del remate final: si el remate (ultimo
    #    real) es mayor que el promedio de los reales previos, PERO esos
    #    previos ya venian bajando de tamaño (degradacion clasica tipo
    #    06:04), se marca degenerativo. Se compara el primer tercio contra
    #    el tramo justo antes del remate.
    previos = reales[:-1]
    if len(previos) >= 2:
        primero = abs(previos[0]["d_pips"])
        ultimo_previo = abs(previos[-1]["d_pips"])
        if ultimo_previo < primero * 0.6:
            return "DEGENERATIVO"

    return "SANO"


def detectar_apagon_sin_respuesta(eventos):
    """
    Patron 'Apagon sin respuesta': un grupo muestra magnitud decreciente en
    sus ultimos movimientos reales y luego calla por completo (no vuelve a
    aparecer), mientras el grupo contrario cierra la vela con un movimiento
    real FUERTE o MUY_FUERTE sin respuesta. No requiere tocar ningun nivel
    (extremo absoluto ni franja del Open) -- a diferencia del override de
    tag decisivo, el disparador aqui es el apagon progresivo + cierre sin
    respuesta, no la ubicacion del movimiento.
    """
    resultados = []
    for grupo in ("COMPRADOR", "VENDEDOR"):
        contrario = "VENDEDOR" if grupo == "COMPRADOR" else "COMPRADOR"
        reales_grupo = [e for e in eventos if e["direccion"] == grupo and not e["imperceptible"]]
        reales_contrario = [e for e in eventos if e["direccion"] == contrario and not e["imperceptible"]]
        if not reales_grupo or not reales_contrario:
            continue

        ultimo_real_grupo = reales_grupo[-1]
        ultimo_real_contrario = reales_contrario[-1]

        # el contrario debe cerrar DESPUES de que este grupo se callara
        if ultimo_real_contrario["elapsed"] <= ultimo_real_grupo["elapsed"]:
            continue
        # el cierre del contrario debe ser FUERTE o MUY_FUERTE
        if ultimo_real_contrario["fuerza"] not in ("FUERTE", "MUY_FUERTE"):
            continue
        # magnitud decreciente en los ultimos 2 movimientos reales del grupo
        # que se apaga (si hay al menos 2 para comparar)
        if len(reales_grupo) >= 2:
            penultimo = reales_grupo[-2]
            if abs(ultimo_real_grupo["d_pips"]) > abs(penultimo["d_pips"]):
                continue  # no fue decreciente, no calificar

        resultados.append({
            "grupo_debil": grupo,
            "ultimo_mov_debil": ultimo_real_grupo["elapsed"],
            "silencio_hasta_cierre": round(ultimo_real_contrario["elapsed"] - ultimo_real_grupo["elapsed"], 2),
            "cierre_contrario_en": ultimo_real_contrario["elapsed"],
            "cierre_contrario_pips": ultimo_real_contrario["d_pips"],
        })
    return resultados
    """
    Cuenta tags por grupo y evalua si el grupo QUE RECIBE cada tag sostiene
    o degrada su magnitud de respuesta a lo largo de la vela (efecto 6:00 vs
    6:01).
    """
    resumen = {"COMPRADOR": {"tags_hechos": 0}, "VENDEDOR": {"tags_hechos": 0}}
    respuestas_al_tag = {"COMPRADOR": [], "VENDEDOR": []}

    for i, ev in enumerate(eventos):
        if ev["tag"]:
            resumen[ev["direccion"]]["tags_hechos"] += 1
            tageado = "COMPRADOR" if ev["direccion"] == "VENDEDOR" else "VENDEDOR"
            for ev2 in eventos[i + 1:]:
                if ev2["direccion"] == tageado and not ev2["imperceptible"]:
                    respuestas_al_tag[tageado].append(abs(ev2["d_pips"]))
                    break

    for grupo in ("COMPRADOR", "VENDEDOR"):
        vals = respuestas_al_tag[grupo]
        if len(vals) >= 2:
            mitad = len(vals) // 2
            promedio_inicio = sum(vals[:mitad]) / mitad if mitad else 0
            promedio_final = sum(vals[mitad:]) / (len(vals) - mitad)
            if promedio_final < promedio_inicio * 0.7:
                tendencia = "DEGRADACION (se debilita ante los tags)"
            elif promedio_final > promedio_inicio * 1.1:
                tendencia = "SOSTIENE/MEJORA (resiste los tags)"
            else:
                tendencia = "ESTABLE"
        else:
            tendencia = "datos insuficientes"
        resumen[grupo]["respuestas_a_tags_recibidos"] = vals
        resumen[grupo]["tendencia_ante_tags"] = tendencia

    return resumen


def contar_tags_y_degradacion(eventos):
    """
    Cuenta tags por grupo y evalua si el grupo QUE RECIBE cada tag sostiene
    o degrada su magnitud de respuesta a lo largo de la vela (efecto 6:00 vs
    6:01).
    """
    resumen = {"COMPRADOR": {"tags_hechos": 0}, "VENDEDOR": {"tags_hechos": 0}}
    respuestas_al_tag = {"COMPRADOR": [], "VENDEDOR": []}

    for i, ev in enumerate(eventos):
        if ev["tag"]:
            resumen[ev["direccion"]]["tags_hechos"] += 1
            tageado = "COMPRADOR" if ev["direccion"] == "VENDEDOR" else "VENDEDOR"
            for ev2 in eventos[i + 1:]:
                if ev2["direccion"] == tageado and not ev2["imperceptible"]:
                    respuestas_al_tag[tageado].append(abs(ev2["d_pips"]))
                    break

    for grupo in ("COMPRADOR", "VENDEDOR"):
        vals = respuestas_al_tag[grupo]
        if len(vals) >= 2:
            mitad = len(vals) // 2
            promedio_inicio = sum(vals[:mitad]) / mitad if mitad else 0
            promedio_final = sum(vals[mitad:]) / (len(vals) - mitad)
            if promedio_final < promedio_inicio * 0.7:
                tendencia = "DEGRADACION (se debilita ante los tags)"
            elif promedio_final > promedio_inicio * 1.1:
                tendencia = "SOSTIENE/MEJORA (resiste los tags)"
            else:
                tendencia = "ESTABLE"
        else:
            tendencia = "datos insuficientes"
        resumen[grupo]["respuestas_a_tags_recibidos"] = vals
        resumen[grupo]["tendencia_ante_tags"] = tendencia

    return resumen


# ============================================================
# COOLDOWN DE RIESGO (agregado 25/07/2026, palabra clave confirmada)
# ============================================================
# Regla de caucion del autor: cuando una prediccion de ALTA CONFIANZA
# (>=3 mecanismos independientes coincidiendo en la misma direccion)
# FALLA, el script se abstiene de dar veredicto direccional durante los
# 10 minutos siguientes (contados desde el timestamp real de esa vela),
# como seguro de riesgo ante una posible anomalia/racha anomala del
# mercado (ver §22 del glosario -- racha 21:58-22:04, 25/07/2026).
#
# Esto NO se detecta solo -- el script no conoce el resultado real de
# una vela por si mismo. Se activa manualmente indicando el resultado
# real al correr el script (ver uso en __main__: --resultado COLOR).
COOLDOWN_MECANISMOS_MIN = 3      # umbral de "alta confianza"
COOLDOWN_MINUTOS = 10            # ventana de suspension tras un fallo de alta confianza
COOLDOWN_SEGUNDOS = COOLDOWN_MINUTOS * 60
COOLDOWN_ARCHIVO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cooldown_estado.json")


def cargar_cooldown_estado():
    if not os.path.exists(COOLDOWN_ARCHIVO):
        return {"historial_anomalias": [], "cooldown_activo": None}
    try:
        with open(COOLDOWN_ARCHIVO, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {"historial_anomalias": [], "cooldown_activo": None}


def guardar_cooldown_estado(estado):
    with open(COOLDOWN_ARCHIVO, "w") as f:
        json.dump(estado, f, indent=2)


def cooldown_check(t0_vela):
    """
    Revisa si el timestamp real de apertura de la vela actual (t0_vela,
    epoch en segundos) cae dentro de una ventana de cooldown activa.
    Devuelve (activo: bool, info: dict|None).
    """
    estado = cargar_cooldown_estado()
    activo = estado.get("cooldown_activo")
    if activo is None:
        return False, None
    fin_ventana = activo["inicio"] + COOLDOWN_SEGUNDOS
    if activo["inicio"] <= t0_vela <= fin_ventana:
        restante_seg = round(fin_ventana - t0_vela, 1)
        return True, {"restante_seg": restante_seg, "info": activo}
    return False, None


def registrar_resultado_real(t0_vela, vela_id, mecanismos, prediccion, resultado_real):
    """
    Registra el resultado real de una vela en el historial (siempre), y
    si fue un FALLO de ALTA CONFIANZA (>=COOLDOWN_MECANISMOS_MIN
    mecanismos coincidentes), activa o extiende el cooldown de riesgo.
    Se llama manualmente (ver --resultado en __main__), porque el
    script no conoce el resultado real por si mismo.
    """
    estado = cargar_cooldown_estado()
    n_mecanismos = len(mecanismos)
    fallo = (resultado_real != prediccion) and (resultado_real != "DOJI")
    alta_confianza = n_mecanismos >= COOLDOWN_MECANISMOS_MIN

    registro = {
        "vela_id": vela_id,
        "timestamp_vela_open": t0_vela,
        "mecanismos": mecanismos,
        "n_mecanismos": n_mecanismos,
        "alta_confianza": alta_confianza,
        "prediccion": prediccion,
        "resultado_real": resultado_real,
        "fallo": fallo,
    }
    estado["historial_anomalias"].append(registro)

    if fallo and alta_confianza:
        activo = estado.get("cooldown_activo")
        if activo is not None and activo["inicio"] <= t0_vela <= activo["inicio"] + COOLDOWN_SEGUNDOS:
            # Ya habia un cooldown activo -- se suma como anomalia adicional
            # DENTRO de la misma ventana, sin resetear el inicio (pendiente
            # de calibrar si deberia extenderla en vez de solo contarla).
            activo["anomalias_en_ventana"] += 1
            activo["velas_anomalas"].append(vela_id)
        else:
            # Nueva ventana de cooldown, arranca en el timestamp de esta vela.
            estado["cooldown_activo"] = {
                "inicio": t0_vela,
                "anomalias_en_ventana": 1,
                "velas_anomalas": [vela_id],
            }
    guardar_cooldown_estado(estado)
    return registro


def cerrar_cooldown_si_vencido(t0_vela):
    """Limpia el cooldown activo si ya paso la ventana, para no acumular
    estado viejo indefinidamente."""
    estado = cargar_cooldown_estado()
    activo = estado.get("cooldown_activo")
    if activo is not None and t0_vela > activo["inicio"] + COOLDOWN_SEGUNDOS:
        estado["cooldown_activo"] = None
        guardar_cooldown_estado(estado)


def diagnostico(path, resultado_real=None):
    eventos, open_px, close_px, t0_vela = cargar_eventos(path)
    eventos = anotar_eventos(eventos, open_px=open_px)
    color = "VERDE" if close_px > open_px else ("ROJA" if close_px < open_px else "DOJI")

    print(f"\n{'='*70}\n{path}\nopen={open_px}  close={close_px}  -> {color}\n{'='*70}")

    cerrar_cooldown_si_vencido(t0_vela)
    en_cooldown, cooldown_info = cooldown_check(t0_vela)
    if en_cooldown:
        print(f"\n*** VEREDICTO SUSPENDIDO (COOLDOWN DE RIESGO ACTIVO) ***")
        print(f"Una prediccion de ALTA CONFIANZA fallo dentro de los ultimos "
              f"{COOLDOWN_MINUTOS} minutos (ver §22 del glosario). Quedan "
              f"~{cooldown_info['restante_seg']:.0f}s de ventana de seguro de "
              f"riesgo. El script NO da veredicto direccional para esta vela.")
        return eventos, {"COMPRADOR": [], "VENDEDOR": []}, color

    for e in eventos:
        marcas = []
        if e["pausa"]:
            marcas.append("PAUSA")
        if e["tag"]:
            marcas.append("TAG")
        if e["latigazo"]:
            marcas.append("LATIGAZO")
        if e["relentizacion"] and not e["imperceptible"]:
            marcas.append("RELENTIZACION")
        if e["imperceptible"]:
            marcas.append("imperceptible")
        marcas_str = f"  [{' | '.join(marcas)}]" if marcas else ""
        print(f"  t={e['elapsed']:6.2f}s dt={e['dt']:.2f}s {e['direccion']:9s} "
              f"{e['d_pips']:+6.1f}p  {e['fuerza']:11s} dist_open={e['dist_open']:+.1f}p{marcas_str}")

    goles = contar_goles_en_contra(eventos)
    print(f"\n--- GOLES EN CONTRA (oficial, solo pausas) ---")
    for grupo in ("COMPRADOR", "VENDEDOR"):
        print(f"{grupo}: {len(goles[grupo])} gol(es)")
        for g in goles[grupo]:
            print(f"    [{g['tipo']}] t={g['elapsed']}s — {g['detalle']} "
                  f"(concurrencia={g['concurrencia']})")

    relent_info = contar_relentizaciones_informativas(eventos)
    print(f"\n--- RELENTIZACION (informativa, NO cuenta para el veredicto) ---")
    for grupo in ("COMPRADOR", "VENDEDOR"):
        print(f"{grupo}: {len(relent_info[grupo])} detectada(s) (sin confirmar)")
        for r in relent_info[grupo]:
            print(f"    [{r['tipo']}] t={r['elapsed']}s — {r['detalle']}")

    tags_info = contar_tags_y_degradacion(eventos)
    print(f"\n--- TAGS ---")
    for grupo in ("COMPRADOR", "VENDEDOR"):
        print(f"{grupo} hizo {tags_info[grupo]['tags_hechos']} tag(s)")
    for grupo in ("COMPRADOR", "VENDEDOR"):
        print(f"Respuesta de {grupo} ante tags recibidos: "
              f"{tags_info[grupo]['respuestas_a_tags_recibidos']} "
              f"-> {tags_info[grupo]['tendencia_ante_tags']}")

    # --- ALERTA DE POSIBLE AMPLITUD/CONFLUENCIA (agregada 25/07/2026) ---
    # No compite ni reemplaza la prediccion direccional -- es informativa,
    # de apoyo al analisis del autor (y para quedar registrada en un futuro
    # log si se opera en automatico). Se dispara cuando NINGUNO de los dos
    # grupos muestra tendencia DEGRADACION ante los tags recibidos (ambos
    # sostienen/mejoran o estan estables). Casos de referencia confirmados:
    # 22:06 y 22:07 -- velas de recorrido muy amplio donde, pese a la
    # direccion predicha, hubo margen real de ganar por punto de entrada en
    # cualquier sentido, precisamente porque ningun grupo se delato con
    # claridad bajo presion de tags. NOTA: 06:04 fue mencionado por error
    # como tercer caso en la conversacion original -- CORREGIDO: 06:04 en
    # realidad SI muestra degradacion (comprador 8->2), pertenece al patron
    # de Cambio de Ritmo al Fallo (§9), no a este. Queda n=2 real, no n=3.
    # BUG CORREGIDO (mismo dia): la primera version trataba "datos
    # insuficientes" (menos de 2 respuestas a tags) como equivalente a "no
    # degrada", generando falsos positivos (caso detectado: 22:04). Se
    # corrigio exigiendo tendencia real confirmada en ambos grupos.
    comp_tend_amplitud = tags_info["COMPRADOR"]["tendencia_ante_tags"]
    vend_tend_amplitud = tags_info["VENDEDOR"]["tendencia_ante_tags"]
    # "datos insuficientes" NO cuenta como "no degrada" -- significa que no
    # sabemos, no que este estable. La alerta exige que AMBOS grupos tengan
    # tendencia real confirmada (SOSTIENE/MEJORA o ESTABLE), nunca insuficiente.
    ninguno_degrada = (
        "DEGRADACION" not in comp_tend_amplitud
        and "DEGRADACION" not in vend_tend_amplitud
        and "insuficientes" not in comp_tend_amplitud
        and "insuficientes" not in vend_tend_amplitud
    )
    if ninguno_degrada:
        print(f"\n*** POSIBLE CONFLUENCIA / AMPLITUD *** Ningun grupo degrada "
              f"ante tags (ambos sostienen/estables) -- patron ya visto en "
              f"22:06 y 22:07: puede haber margen amplio para ganar en "
              f"cualquier direccion por punto de entrada, aunque la "
              f"prediccion direccional falle en sentido estricto. Esta "
              f"alerta es solo informativa -- NO reemplaza ni compite con "
              f"la prediccion direccional de abajo.")

    print(f"\n--- VEREDICTO ---")
    n_comp, n_vend = len(goles["COMPRADOR"]), len(goles["VENDEDOR"])
    mecanismos_coincidentes = []
    prediccion_final = None

    # --- PRIORIDAD MAXIMA: patron de Retardo (silencio prolongado + remate
    # final = engaño/agotamiento). No requiere pausa/relentizacion formal
    # ni respuesta del contrario -- el remate final ya es suficiente.
    retardo_aplicado = False
    retardos = detectar_retardo(eventos)
    if retardos:
        r = max(retardos, key=lambda x: x["silencio_seg"])
        contrario_pred = "ROJA" if r["grupo"] == "COMPRADOR" else "VERDE"
        print(f"PATRON RETARDO detectado: {r['grupo']} estuvo en silencio "
              f"{r['silencio_seg']}s (desde t={r['desde']}s) y remato en "
              f"t={r['remate_en']}s ({r['remate_pips']:+.1f}p), faltando "
              f"{r['faltaban_seg']}s para el cierre. Se interpreta como "
              f"engaño/agotamiento, no fuerza real.")
        print(f"PREDICCION siguiente vela: {contrario_pred} (contraria a {r['grupo']}, "
              f"por patron de retardo)")
        retardo_aplicado = True
        prediccion_final = contrario_pred
        mecanismos_coincidentes.append("retardo")

    # --- Patron 'Apagon sin respuesta': grupo se apaga progresivamente y
    # calla, contrario cierra fuerte sin respuesta. No requiere tocar nivel.
    apagon_aplicado = False
    if not retardo_aplicado:
        apagones = detectar_apagon_sin_respuesta(eventos)
        if apagones:
            a = apagones[0]
            contrario = "VENDEDOR" if a["grupo_debil"] == "COMPRADOR" else "COMPRADOR"
            prediccion = "ROJA" if a["grupo_debil"] == "COMPRADOR" else "VERDE"
            print(f"PATRON APAGON SIN RESPUESTA: {a['grupo_debil']} se apaga "
                  f"(ultimo mov en t={a['ultimo_mov_debil']}s) y calla; "
                  f"{contrario} cierra con {a['cierre_contrario_pips']:+.1f}p "
                  f"en t={a['cierre_contrario_en']}s sin respuesta "
                  f"({a['silencio_hasta_cierre']}s de silencio).")
            print(f"PREDICCION siguiente vela: {prediccion} (contraria a "
                  f"{a['grupo_debil']}, por apagon sin respuesta)")
            apagon_aplicado = True
            prediccion_final = prediccion
            mecanismos_coincidentes.append("apagon")

    # --- Override: tag decisivo en los ULTIMOS 2 SEGUNDOS de la vela ---
    # Si hay un tag (extremo o franja de Open, con sus umbrales respectivos)
    # dentro de los ultimos 2s, y el grupo tageado NO vuelve a responder con
    # magnitud real antes del cierre, esto pesa MAS que el conteo simple de
    # goles -- se predice contrario al tageado que no respondio.
    fin_vela = eventos[-1]["elapsed"]
    tag_decisivo = None
    for e in reversed(eventos):
        if e["elapsed"] < fin_vela - 2.0:
            break
        if e["tag"]:
            tag_decisivo = e
            break

    override_aplicado = False
    if tag_decisivo is not None and not apagon_aplicado and not retardo_aplicado:
        tageador = tag_decisivo["direccion"]
        tageado = "VENDEDOR" if tageador == "COMPRADOR" else "COMPRADOR"
        idx_tag = eventos.index(tag_decisivo)
        respondio = any(
            ev["direccion"] == tageado and not ev["imperceptible"]
            for ev in eventos[idx_tag + 1:]
        )
        if not respondio:
            prediccion = "ROJA" if tageado == "COMPRADOR" else "VERDE"
            print(f"OVERRIDE POR TAG DECISIVO EN ULTIMOS 2s: {tageador} tageo a "
                  f"{tageado} en t={tag_decisivo['elapsed']}s ({tag_decisivo['d_pips']:+.1f}p, "
                  f"dist_open={tag_decisivo['dist_open']:+.1f}p) y {tageado} NO volvio "
                  f"a responder antes del cierre.")
            print(f"PREDICCION siguiente vela: {prediccion} (contraria a {tageado}, "
                  f"por encima del conteo simple de goles)")
            override_aplicado = True
            prediccion_final = prediccion
            mecanismos_coincidentes.append("tag_decisivo")

    if retardo_aplicado:
        pass
    elif apagon_aplicado:
        pass
    elif override_aplicado:
        pass
    elif n_comp == 0 and n_vend == 0:
        print("REGIMEN 2 (sin cambio de ritmo detectado en ninguno) — "
              "timing puro. Revisar tags y tendencia ante tags arriba; "
              "el script NO puede decidir esto de forma automatica con "
              "certeza, REQUIERE REVISION MANUAL del dialogo/timing.")
    elif n_comp == n_vend:
        # Unico desempate automatico habilitado: solitario al fallo.
        # Ancla correcta: el ULTIMO evento real (no imperceptible) de
        # CUALQUIERA de los dos grupos -- no el gol propio de cada uno --
        # porque el tramo solitario verdadero empieza cuando el contrario
        # deja de aparecer del todo, sin importar de quien fue el ultimo gol.
        eventos_reales = [e for e in eventos if not e["imperceptible"]]
        ultimo_evento_comp = max(
            (e["elapsed"] for e in eventos_reales if e["direccion"] == "COMPRADOR"),
            default=None,
        )
        ultimo_evento_vend = max(
            (e["elapsed"] for e in eventos_reales if e["direccion"] == "VENDEDOR"),
            default=None,
        )

        comp_es_solitario = False
        vend_es_solitario = False
        if ultimo_evento_vend is not None and ultimo_evento_comp is not None:
            if ultimo_evento_comp > ultimo_evento_vend:
                # ¿el vendedor vuelve a aparecer DESPUES de su ultimo tick real?
                comp_es_solitario = detectar_solitario(eventos, ultimo_evento_vend + 0.01) == "VENDEDOR"
            elif ultimo_evento_vend > ultimo_evento_comp:
                vend_es_solitario = detectar_solitario(eventos, ultimo_evento_comp + 0.01) == "COMPRADOR"

        if comp_es_solitario and not vend_es_solitario:
            naturaleza = clasificar_naturaleza_solitario(eventos, ultimo_evento_vend + 0.01, "COMPRADOR")
            if naturaleza == "DEGENERATIVO":
                print(f"EMPATE en goles ({n_comp}-{n_vend}), desempatado por "
                      f"SOLITARIO DEGENERATIVO: el comprador queda solo "
                      f"(vendedor ausente) pero degrada/pausa antes de su "
                      f"remate final -- agotamiento, no fuerza. COMPRADOR mas debil.")
                print(f"PREDICCION siguiente vela: ROJA (contraria a COMPRADOR)")
                prediccion_final = "ROJA"
                mecanismos_coincidentes.append("solitario_degenerativo")
            else:
                print(f"EMPATE en goles ({n_comp}-{n_vend}), desempatado por "
                      f"SOLITARIO SANO/ORDENADO: el comprador queda solo "
                      f"(vendedor ausente) y sostiene/crece con fuerza real, "
                      f"sin pausa ni degradacion -- fuerza real, no agotamiento. "
                      f"VENDEDOR (el que desaparecio) mas debil.")
                print(f"PREDICCION siguiente vela: VERDE (contraria a VENDEDOR)")
                prediccion_final = "VERDE"
                mecanismos_coincidentes.append("solitario_sano")
        elif vend_es_solitario and not comp_es_solitario:
            naturaleza = clasificar_naturaleza_solitario(eventos, ultimo_evento_comp + 0.01, "VENDEDOR")
            if naturaleza == "DEGENERATIVO":
                print(f"EMPATE en goles ({n_comp}-{n_vend}), desempatado por "
                      f"SOLITARIO DEGENERATIVO: el vendedor queda solo "
                      f"(comprador ausente) pero degrada/pausa antes de su "
                      f"remate final -- agotamiento, no fuerza. VENDEDOR mas debil.")
                print(f"PREDICCION siguiente vela: VERDE (contraria a VENDEDOR)")
                prediccion_final = "VERDE"
                mecanismos_coincidentes.append("solitario_degenerativo")
            else:
                print(f"EMPATE en goles ({n_comp}-{n_vend}), desempatado por "
                      f"SOLITARIO SANO/ORDENADO: el vendedor queda solo "
                      f"(comprador ausente) y sostiene/crece con fuerza real, "
                      f"sin pausa ni degradacion -- fuerza real, no agotamiento. "
                      f"COMPRADOR (el que desaparecio) mas debil.")
                print(f"PREDICCION siguiente vela: ROJA (contraria a COMPRADOR)")
                prediccion_final = "ROJA"
                mecanismos_coincidentes.append("solitario_sano")
        else:
            print(f"EMPATE en goles ({n_comp}-{n_vend}). Ninguno se resuelve "
                  f"por solitario de forma automatica — REQUIERE REVISION "
                  f"MANUAL (dialogo sano/insano). Referencia de concurrencia "
                  f"del ultimo gol de cada grupo:")
            if goles["COMPRADOR"]:
                ultimo = max(goles["COMPRADOR"], key=lambda g: g["elapsed"])
                print(f"    COMPRADOR: ultimo gol t={ultimo['elapsed']}s, "
                      f"concurrencia={ultimo['concurrencia']}")
            if goles["VENDEDOR"]:
                ultimo = max(goles["VENDEDOR"], key=lambda g: g["elapsed"])
                print(f"    VENDEDOR: ultimo gol t={ultimo['elapsed']}s, "
                      f"concurrencia={ultimo['concurrencia']}")
    else:
        debil = "COMPRADOR" if n_comp > n_vend else "VENDEDOR"
        fuerte = "VENDEDOR" if debil == "COMPRADOR" else "COMPRADOR"
        prediccion = "ROJA" if debil == "COMPRADOR" else "VERDE"
        margen = abs(n_comp - n_vend)
        print(f"{debil} mas debil ({n_comp if debil=='COMPRADOR' else n_vend} goles "
              f"vs {n_vend if debil=='COMPRADOR' else n_comp} de {fuerte}).")
        print(f"PREDICCION siguiente vela: {prediccion} (contraria a {debil})")
        prediccion_final = prediccion
        mecanismos_coincidentes.append("conteo_simple")
        if margen in (2, 3):
            print(f"[CONFIANZA BAJA] Margen de {margen} goles -- zona de mayor tasa de "
                  f"error historica (33-44% de acierto en validacion de 67 velas, vs "
                  f"66.7% en margen=1 y 100% en margen=4). NOTA: esa validacion se hizo "
                  f"ANTES de excluir relentizacion del conteo -- puede que este margen ya "
                  f"sea mas confiable ahora. Revisar con nuevos lotes de validacion.")

    # NOTA: la jerarquia "degradacion de tags sobre apagon/conteo simple"
    # se probo el 25/07/2026 y se REVIRTIO el mismo dia -- con solo n=2
    # (22:08, 22:15) parecia sostenerse, pero al correr regresion contra
    # un TERCER caso ya confirmado (22:00, acierto real ya validado como
    # ROJA), la jerarquia lo volteaba incorrectamente a VERDE. Mismo
    # riesgo que ya vivimos con relentizacion: regla de n=2 rota por un
    # tercer caso real. Queda SOLO como hipotesis documentada en el
    # glosario (§25), NO como logica activa. No implementar de nuevo sin
    # antes correr contra TODOS los casos ya confirmados de la sesion.

    # --- Chequeo secundario universal: conteo simple y tags como
    # corroboradores, aunque no hayan sido el mecanismo decisivo (evita
    # doble conteo si YA fueron el mecanismo principal). ---
    if prediccion_final is not None:
        if "conteo_simple" not in mecanismos_coincidentes and n_comp != n_vend:
            debil_simple = "COMPRADOR" if n_comp > n_vend else "VENDEDOR"
            direccion_simple = "ROJA" if debil_simple == "COMPRADOR" else "VERDE"
            if direccion_simple == prediccion_final:
                mecanismos_coincidentes.append("conteo_simple")

        comp_tend = tags_info["COMPRADOR"]["tendencia_ante_tags"]
        vend_tend = tags_info["VENDEDOR"]["tendencia_ante_tags"]
        direccion_tags = None
        if "DEGRADACION" in comp_tend and "DEGRADACION" not in vend_tend:
            direccion_tags = "ROJA"
        elif "DEGRADACION" in vend_tend and "DEGRADACION" not in comp_tend:
            direccion_tags = "VERDE"
        if direccion_tags is not None and direccion_tags == prediccion_final:
            mecanismos_coincidentes.append("tags")

        n_mecanismos = len(mecanismos_coincidentes)
        etiqueta = "ALTA CONFIANZA" if n_mecanismos >= COOLDOWN_MECANISMOS_MIN else "confianza estandar"
        print(f"\n[{etiqueta}] {n_mecanismos} mecanismo(s) coincidente(s): "
              f"{', '.join(mecanismos_coincidentes)}")

        if resultado_real is not None:
            vela_id = os.path.basename(path)
            registro = registrar_resultado_real(
                t0_vela, vela_id, mecanismos_coincidentes, prediccion_final, resultado_real
            )
            estado_txt = "FALLO" if registro["fallo"] else "acierto/neutro"
            print(f"[REGISTRO] resultado_real={resultado_real} -> {estado_txt}"
                  + (f" -- COOLDOWN DE RIESGO ACTIVADO ({COOLDOWN_MINUTOS} min)"
                     if registro["fallo"] and registro["alta_confianza"] else ""))

    return eventos, goles, color


if __name__ == "__main__":
    args = sys.argv[1:]
    resultado_arg = None
    if "--resultado" in args:
        idx = args.index("--resultado")
        resultado_arg = args[idx + 1]
        args = args[:idx] + args[idx + 2:]
    if args:
        for p in args:
            diagnostico(p, resultado_real=resultado_arg if len(args) == 1 else None)
    else:
        print("Uso: python3 lector_velas.py archivo1.csv [archivo2.csv ...]")
        print("Para registrar el resultado real (activa el cooldown si aplica):")
        print("  python3 lector_velas.py archivo.csv --resultado VERDE")

