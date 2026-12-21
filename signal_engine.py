"""
signal_engine.py
================================================================================
Puente entre datos EN VIVO (lista de ticks capturados por broker_iq.py) y la
logica YA VALIDADA de lector_velas.py + lector_pulso.py. Este modulo NO
reimplementa ningun mecanismo (goles, retardo, apagon, tags, turnos,
proporcion) -- llama exactamente a las mismas funciones que ya usa el script
de backtesting, para que el bot en vivo decida con el mismo criterio que ya
fue validado offline, no con una version paralela que pueda divergir.

Lo unico que se reescribe es la ORQUESTACION de diagnostico() (lector_velas.py),
porque esa funcion esta hecha para imprimir a consola y leer un CSV -- aca se
necesita un dict estructurado para que main.py decida sin parsear texto.

*** ADVERTENCIA IMPORTANTE (leer antes de operar en real) ***
El glosario de lector_velas.py dice literalmente: "por instruccion del autor,
NO se usa activamente en el veredicto todavia" sobre el mecanismo de Apagon
sin Respuesta. Pero el codigo real de diagnostico() SI lo usa (fija
prediccion_final si detecta apagon). Es una inconsistencia entre la
documentacion y el codigo del archivo original -- no algo que este modulo
haya introducido. Por defecto, este bot sigue la INTENCION documentada
(config.USAR_APAGON_SIN_RESPUESTA = False) y no la usa para decidir en vivo.
Si se quiere replicar el comportamiento exacto del script original (con el
apagon activo pese al comentario), poner IQ_USAR_APAGON=1.
"""
import config
import lector_velas as lv
import lector_pulso as lp


def construir_eventos_desde_ticks(ticks, open_px):
    """
    ticks: lista de (timestamp_epoch_local, precio) en orden cronologico.
    timestamp = momento de RECEPCION LOCAL del tick (misma convencion que
    ya usan los capturadores de Pepperstone/IBKR: preserva el dt sub-segundo
    necesario para pausa/tag/latigazo; no es el timestamp del servidor).

    Reproduce el bucle interno de cargar_eventos() (lector_velas.py) tal
    cual, solo que la fuente es una lista en memoria en vez de un CSV.
    """
    if not ticks:
        return []
    t0 = ticks[0][0]
    eventos = []
    prev_p, prev_t = None, None
    for t, p in ticks:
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
    return eventos


def evaluar_vela(ticks, open_px, close_px, t0_vela, vela_id="live"):
    """
    Puerto NO interactivo de diagnostico() (lector_velas.py). Misma
    jerarquia de decision (retardo > [apagon opcional] > override tag >
    conteo simple de goles > empate por solitario), pero devuelve un dict
    en vez de imprimir. Cada mecanismo individual (goles, retardo, tags,
    solitario) se llama tal cual desde lector_velas.py -- nada de esa
    logica se reescribe aqui.
    """
    eventos_crudos = construir_eventos_desde_ticks(ticks, open_px)
    eventos = lv.anotar_eventos(eventos_crudos, open_px=open_px)
    color = "VERDE" if close_px > open_px else ("ROJA" if close_px < open_px else "DOJI")

    resultado = {
        "vela_id": vela_id,
        "color_vela_actual": color,
        "n_eventos": len(eventos),
        "eventos": eventos,
        "prediccion_final": None,
        "mecanismos": [],
        "detalle": [],
        "en_cooldown": False,
        "cooldown_info": None,
        "n_mecanismos": 0,
        "alta_confianza": False,
    }

    if len(eventos) < 2:
        resultado["detalle"].append(
            "Muy pocos ticks reales capturados en la vela -- no se puede "
            "evaluar con confianza (posible perdida de conexion/polling)."
        )
        return resultado

    # --- Cooldown de riesgo (reutiliza el estado persistente del script original) ---
    lv.cerrar_cooldown_si_vencido(t0_vela)
    en_cooldown, cooldown_info = lv.cooldown_check(t0_vela)
    if en_cooldown:
        resultado["en_cooldown"] = True
        resultado["cooldown_info"] = cooldown_info
        resultado["detalle"].append(
            f"COOLDOWN DE RIESGO ACTIVO -- ~{cooldown_info['restante_seg']:.0f}s "
            f"restantes tras un fallo de ALTA CONFIANZA reciente. Sin veredicto."
        )
        return resultado

    goles = lv.contar_goles_en_contra(eventos)
    tags_info = lv.contar_tags_y_degradacion(eventos)
    resultado["goles"] = goles
    resultado["tags_info"] = tags_info
    n_comp, n_vend = len(goles["COMPRADOR"]), len(goles["VENDEDOR"])

    mecanismos = []
    prediccion_final = None

    # 1) RETARDO -- maxima prioridad, decide solo.
    retardo_aplicado = False
    retardos = lv.detectar_retardo(eventos)
    if retardos:
        r = max(retardos, key=lambda x: x["silencio_seg"])
        prediccion_final = "ROJA" if r["grupo"] == "COMPRADOR" else "VERDE"
        resultado["detalle"].append(
            f"RETARDO: {r['grupo']} en silencio {r['silencio_seg']}s "
            f"(desde t={r['desde']}s), remato en t={r['remate_en']}s "
            f"({r['remate_pips']:+.1f}p), faltaban {r['faltaban_seg']}s."
        )
        mecanismos.append("retardo")
        retardo_aplicado = True

    # 2) APAGON SIN RESPUESTA -- opcional, ver advertencia arriba del archivo.
    apagon_aplicado = False
    if not retardo_aplicado and config.USAR_APAGON_SIN_RESPUESTA:
        apagones = lv.detectar_apagon_sin_respuesta(eventos)
        if apagones:
            a = apagones[0]
            prediccion_final = "ROJA" if a["grupo_debil"] == "COMPRADOR" else "VERDE"
            resultado["detalle"].append(
                f"APAGON SIN RESPUESTA: {a['grupo_debil']} se apaga "
                f"(ultimo mov t={a['ultimo_mov_debil']}s), contrario cierra "
                f"{a['cierre_contrario_pips']:+.1f}p en t={a['cierre_contrario_en']}s "
                f"sin respuesta."
            )
            mecanismos.append("apagon")
            apagon_aplicado = True

    # 3) OVERRIDE POR TAG DECISIVO en los ultimos 2s de la vela.
    override_aplicado = False
    if not retardo_aplicado and not apagon_aplicado:
        fin_vela = eventos[-1]["elapsed"]
        tag_decisivo = None
        for e in reversed(eventos):
            if e["elapsed"] < fin_vela - 2.0:
                break
            if e["tag"]:
                tag_decisivo = e
                break
        if tag_decisivo is not None:
            tageador = tag_decisivo["direccion"]
            tageado = "VENDEDOR" if tageador == "COMPRADOR" else "COMPRADOR"
            idx_tag = eventos.index(tag_decisivo)
            respondio = any(
                ev["direccion"] == tageado and not ev["imperceptible"]
                for ev in eventos[idx_tag + 1:]
            )
            if not respondio:
                prediccion_final = "ROJA" if tageado == "COMPRADOR" else "VERDE"
                resultado["detalle"].append(
                    f"OVERRIDE TAG DECISIVO: {tageador} tageo a {tageado} en "
                    f"t={tag_decisivo['elapsed']}s ({tag_decisivo['d_pips']:+.1f}p) "
                    f"sin respuesta antes del cierre."
                )
                mecanismos.append("tag_decisivo")
                override_aplicado = True

    # 4) CONTEO SIMPLE DE GOLES (con desempate por solitario) -- solo si
    #    nada de lo anterior aplico.
    if not (retardo_aplicado or apagon_aplicado or override_aplicado):
        if n_comp == 0 and n_vend == 0:
            resultado["detalle"].append(
                "REGIMEN 2 (0-0 goles, timing puro). El script original "
                "requiere revision manual del dialogo -- este bot NO opera "
                "esta vela por falta de mecanismo automatico confiable."
            )
        elif n_comp == n_vend:
            eventos_reales = [e for e in eventos if not e["imperceptible"]]
            ultimo_comp = max((e["elapsed"] for e in eventos_reales if e["direccion"] == "COMPRADOR"), default=None)
            ultimo_vend = max((e["elapsed"] for e in eventos_reales if e["direccion"] == "VENDEDOR"), default=None)
            comp_solitario = vend_solitario = False
            if ultimo_comp is not None and ultimo_vend is not None:
                if ultimo_comp > ultimo_vend:
                    comp_solitario = lv.detectar_solitario(eventos, ultimo_vend + 0.01) == "VENDEDOR"
                elif ultimo_vend > ultimo_comp:
                    vend_solitario = lv.detectar_solitario(eventos, ultimo_comp + 0.01) == "COMPRADOR"

            if comp_solitario and not vend_solitario:
                nat = lv.clasificar_naturaleza_solitario(eventos, ultimo_vend + 0.01, "COMPRADOR")
                if nat == "DEGENERATIVO":
                    prediccion_final = "ROJA"
                    mecanismos.append("solitario_degenerativo")
                else:
                    prediccion_final = "VERDE"
                    mecanismos.append("solitario_sano")
                resultado["detalle"].append(f"EMPATE {n_comp}-{n_vend}, desempate solitario COMPRADOR ({nat}).")
            elif vend_solitario and not comp_solitario:
                nat = lv.clasificar_naturaleza_solitario(eventos, ultimo_comp + 0.01, "VENDEDOR")
                if nat == "DEGENERATIVO":
                    prediccion_final = "VERDE"
                    mecanismos.append("solitario_degenerativo")
                else:
                    prediccion_final = "ROJA"
                    mecanismos.append("solitario_sano")
                resultado["detalle"].append(f"EMPATE {n_comp}-{n_vend}, desempate solitario VENDEDOR ({nat}).")
            else:
                resultado["detalle"].append(
                    f"EMPATE {n_comp}-{n_vend} sin desempate por solitario -- "
                    f"requiere revision manual (dialogo sano/insano). Sin operar."
                )
        else:
            debil = "COMPRADOR" if n_comp > n_vend else "VENDEDOR"
            margen = abs(n_comp - n_vend)
            prediccion_final = "ROJA" if debil == "COMPRADOR" else "VERDE"
            mecanismos.append("conteo_simple")
            resultado["detalle"].append(
                f"{debil} mas debil ({max(n_comp, n_vend)} vs {min(n_comp, n_vend)} goles), margen {margen}."
            )
            if margen in (2, 3):
                resultado["detalle"].append(
                    "[CONFIANZA BAJA] margen 2-3 -- zona historicamente peor "
                    "(33-44% de acierto en la validacion original de 67 velas)."
                )

    # --- Mecanismos corroboradores secundarios (igual que diagnostico()) ---
    if prediccion_final is not None:
        if "conteo_simple" not in mecanismos and n_comp != n_vend:
            debil_simple = "COMPRADOR" if n_comp > n_vend else "VENDEDOR"
            direccion_simple = "ROJA" if debil_simple == "COMPRADOR" else "VERDE"
            if direccion_simple == prediccion_final:
                mecanismos.append("conteo_simple")

        comp_tend = tags_info["COMPRADOR"]["tendencia_ante_tags"]
        vend_tend = tags_info["VENDEDOR"]["tendencia_ante_tags"]
        direccion_tags = None
        if "DEGRADACION" in comp_tend and "DEGRADACION" not in vend_tend:
            direccion_tags = "ROJA"
        elif "DEGRADACION" in vend_tend and "DEGRADACION" not in comp_tend:
            direccion_tags = "VERDE"
        if direccion_tags is not None and direccion_tags == prediccion_final:
            mecanismos.append("tags")

    resultado["prediccion_final"] = prediccion_final
    resultado["mecanismos"] = mecanismos
    resultado["n_mecanismos"] = len(mecanismos)
    resultado["alta_confianza"] = len(mecanismos) >= lv.COOLDOWN_MECANISMOS_MIN

    # --- Datos de lector_pulso.py: SOLO informativos, NO alteran la decision
    #     (el usuario pidio motor mecanico puro, sin juicio narrativo) ---
    try:
        turnos = lp.agrupar_turnos(eventos)
        turnos = lp.anotar_proporcion_rebote(turnos)
        turnos = lp.anotar_descanso(turnos)
        resultado["pulso_turnos"] = turnos
    except Exception as e:
        resultado["pulso_turnos"] = None
        resultado["detalle"].append(f"(pulso no calculado: {e})")

    return resultado


def registrar_resultado_real(t0_vela, vela_id, mecanismos, prediccion, resultado_real):
    """Delega directamente al cooldown oficial de lector_velas.py -- misma
    ventana de 10 min tras un fallo de ALTA CONFIANZA (>=3 mecanismos)."""
    return lv.registrar_resultado_real(t0_vela, vela_id, mecanismos, prediccion, resultado_real)
