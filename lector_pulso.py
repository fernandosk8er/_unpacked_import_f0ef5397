"""
================================================================================
LECTOR DE PULSO — asistente mecanico para el marco cualitativo de Deivys
================================================================================
Este modulo NO reemplaza lector_velas.py ni su logica de veredicto (goles,
retardo, apagon, override, defensa exitosa -- todo eso sigue intacto y
validado). Es una capa adicional que hace el trabajo MECANICO del marco
cualitativo ("lenguaje de pulso", ver lenguaje_lectura_de_velas.md) para
que sea mas facil narrar la vela: agrupar en turnos, calcular proporcion
tipo "pelota de goma" contra el turno anterior, detectar si hubo descanso
sano despues de un latigazo, y comparar a cada grupo contra su PROPIO
estandar en el resto de la vela vs. su tramo final.

El JUICIO narrativo final (que significa todo esto, quien "tiene el
aliento" al cierre) lo sigue dando quien lea el reporte -- Deivys o
cualquier chat de Claude con el documento lenguaje_lectura_de_velas.md
como contexto. Este script organiza los datos, no decide el veredicto.

Uso:
    python3 lector_pulso.py archivo.csv
"""
import sys
from lector_velas import cargar_eventos, anotar_eventos, PAUSA_SEG


VENTANA_FINAL_SEG = 15.0  # tramo final a comparar contra el resto de la vela


def agrupar_turnos(eventos):
    """
    Agrupa la secuencia de ticks en TURNOS: rachas consecutivas de ticks
    REALES (no imperceptibles) del mismo grupo. Un tick imperceptible no
    rompe ni extiende un turno -- se ignora para efectos de agrupacion
    (regla Rol A del glosario: ruido de la secuencia contraria no cuenta).
    Un turno termina quando el grupo contrario aparece con un tick real.
    """
    reales = [e for e in eventos if not e["imperceptible"]]
    turnos = []
    actual = None

    for e in reales:
        if actual is None or e["direccion"] != actual["grupo"]:
            if actual is not None:
                turnos.append(actual)
            actual = {"grupo": e["direccion"], "ticks": [], "inicio": e["elapsed"]}
        actual["ticks"].append(e)
        actual["fin"] = e["elapsed"]

    if actual is not None:
        turnos.append(actual)

    for t in turnos:
        t["magnitud_neta"] = round(sum(tk["d_pips"] for tk in t["ticks"]), 1)
        t["magnitud_abs"] = round(sum(abs(tk["d_pips"]) for tk in t["ticks"]), 1)
        t["n_ticks"] = len(t["ticks"])
        t["tiene_latigazo"] = any(tk["fuerza"] == "MUY_FUERTE" for tk in t["ticks"])
        t["tiene_tag"] = any(tk["tag"] for tk in t["ticks"])
        t["pausa_interna"] = False
        for i in range(1, len(t["ticks"])):
            gap = round(t["ticks"][i]["elapsed"] - t["ticks"][i - 1]["elapsed"], 2)
            if gap >= PAUSA_SEG:
                t["pausa_interna"] = True

    return turnos


def anotar_proporcion_rebote(turnos):
    """
    Para cada turno (salvo el primero), calcula su magnitud absoluta como
    proporcion de la magnitud absoluta del turno INMEDIATAMENTE anterior
    (del grupo contrario). Esta es la version mecanica de "pelota de
    goma": no juzga en pips absolutos, juzga contra lo que lo provoco.

    Bandas (ajustables, sin validar aun a gran escala -- ver limitaciones
    al final del archivo):
        <0.5        posible claudicacion / rebote muy debil
        0.5 - 0.85  mas debil que lo esperado
        0.85 - 1.15 proporcional (rebote sano)
        1.15 - 2.0  mas fuerte que lo que lo provoco
        >2.0        escalada desproporcionada -- vigilar que sigue
    """
    for i, t in enumerate(turnos):
        if i == 0:
            t["proporcion_vs_anterior"] = None
            t["lectura_proporcion"] = "primer turno de la vela, sin referencia previa"
            continue
        anterior = turnos[i - 1]
        mag_ant = anterior["magnitud_abs"]
        mag_this = t["magnitud_abs"]
        if mag_ant == 0:
            t["proporcion_vs_anterior"] = None
            t["lectura_proporcion"] = "turno anterior sin magnitud medible"
            continue
        ratio = round(mag_this / mag_ant, 2)
        t["proporcion_vs_anterior"] = ratio
        if ratio < 0.5:
            t["lectura_proporcion"] = "mucho mas debil que lo que lo provoco (posible claudicacion)"
        elif ratio < 0.85:
            t["lectura_proporcion"] = "algo mas debil, dentro de rango razonable"
        elif ratio <= 1.15:
            t["lectura_proporcion"] = "proporcional (pelota de goma sana)"
        elif ratio <= 2.0:
            t["lectura_proporcion"] = "mas fuerte que lo que lo provoco"
        else:
            t["lectura_proporcion"] = "escalada desproporcionada -- vigilar que sigue"
    return turnos


def anotar_descanso(turnos):
    """
    Para cada turno que contiene un latigazo, mide el gap antes de que el
    grupo contrario vuelva a aparecer. Gap >= PAUSA_SEG se lee como
    "descanso sano" (patron esperado de alguien fuerte, NO debilidad).
    Gap corto se marca solo como dato -- no es automaticamente malo, pero
    es lo que Deivys senala como "vigilar" cuando el contrario responde
    de inmediato de forma desproporcionada.
    """
    for i in range(len(turnos) - 1):
        t = turnos[i]
        siguiente = turnos[i + 1]
        gap = round(siguiente["inicio"] - t["fin"], 2)
        t["gap_antes_respuesta"] = gap
        if t["tiene_latigazo"]:
            if gap >= PAUSA_SEG:
                t["lectura_descanso"] = f"descanso de {gap}s tras su latigazo antes de que respondieran -- patron sano"
            else:
                t["lectura_descanso"] = f"respuesta casi inmediata a su latigazo ({gap}s) -- ver si fue proporcional"
        else:
            t["lectura_descanso"] = None
    if turnos:
        turnos[-1]["gap_antes_respuesta"] = None
        turnos[-1]["lectura_descanso"] = "ultimo turno de la vela (cierre)"
    return turnos


def comparar_contra_si_mismo(turnos, grupo, fin_vela, ventana_final_seg=VENTANA_FINAL_SEG):
    """
    Compara la magnitud promedio de los turnos de UN grupo en el tramo
    final de la vela contra su propio promedio en el RESTO de la vela.
    Esta es la version mecanica de "compara a cada grupo contra si mismo,
    no solo contra el otro" -- el criterio que decidio las 3 lecturas
    validadas (20:26, 20:27, 20:28).
    """
    propios = [t for t in turnos if t["grupo"] == grupo]
    if not propios:
        return {"grupo": grupo, "lectura": "sin turnos de este grupo en la vela"}

    finales = [t for t in propios if t["fin"] >= fin_vela - ventana_final_seg]
    resto = [t for t in propios if t["fin"] < fin_vela - ventana_final_seg]

    prom_final = round(sum(t["magnitud_abs"] for t in finales) / len(finales), 1) if finales else 0.0
    prom_resto = round(sum(t["magnitud_abs"] for t in resto) / len(resto), 1) if resto else None

    resultado = {
        "grupo": grupo,
        "promedio_magnitud_tramo_final": prom_final,
        "n_turnos_tramo_final": len(finales),
        "promedio_magnitud_resto_vela": prom_resto,
        "n_turnos_resto_vela": len(resto),
    }

    if prom_resto is None or prom_resto == 0:
        resultado["ratio_final_vs_resto"] = None
        resultado["lectura"] = "sin suficientes turnos previos del grupo para comparar (vela corta o grupo tardio)"
        return resultado

    ratio = round(prom_final / prom_resto, 2)
    resultado["ratio_final_vs_resto"] = ratio
    if ratio < 0.6:
        resultado["lectura"] = "se apaga con claridad hacia el cierre comparado con su propio estandar"
    elif ratio < 0.9:
        resultado["lectura"] = "algo mas debil al cierre que en el resto de la vela"
    elif ratio <= 1.3:
        resultado["lectura"] = "sostiene su nivel hacia el cierre"
    else:
        resultado["lectura"] = "mas fuerte al cierre que en el resto de la vela"

    return resultado


def reporte_pulso(path):
    eventos, open_px, close_px, t0 = cargar_eventos(path)
    eventos = anotar_eventos(eventos, open_px=open_px)
    color = "VERDE" if close_px > open_px else ("ROJA" if close_px < open_px else "DOJI")
    fin_vela = eventos[-1]["elapsed"]

    turnos = agrupar_turnos(eventos)
    turnos = anotar_proporcion_rebote(turnos)
    turnos = anotar_descanso(turnos)

    print(f"\n{'='*70}\n{path}\nopen={open_px}  close={close_px}  -> {color}\n{'='*70}")
    print(f"\n--- TURNOS (agrupados, {len(turnos)} en total) ---")
    for i, t in enumerate(turnos):
        marcas = []
        if t["tiene_latigazo"]:
            marcas.append("LATIGAZO")
        if t["tiene_tag"]:
            marcas.append("TAG")
        if t["pausa_interna"]:
            marcas.append("pausa interna")
        marcas_str = f" [{' | '.join(marcas)}]" if marcas else ""
        print(f"\nTurno {i+1}: {t['grupo']}  t={t['inicio']}s-{t['fin']}s  "
              f"({t['n_ticks']} ticks, neto {t['magnitud_neta']:+.1f}p, "
              f"abs {t['magnitud_abs']:.1f}p){marcas_str}")
        if t["proporcion_vs_anterior"] is not None:
            print(f"    proporcion vs turno anterior: {t['proporcion_vs_anterior']}x -> {t['lectura_proporcion']}")
        else:
            print(f"    {t['lectura_proporcion']}")
        if t.get("lectura_descanso"):
            print(f"    {t['lectura_descanso']}")

    print(f"\n--- CADA GRUPO CONTRA SI MISMO (tramo final {VENTANA_FINAL_SEG}s vs resto de la vela) ---")
    for grupo in ("COMPRADOR", "VENDEDOR"):
        cmp = comparar_contra_si_mismo(turnos, grupo, fin_vela)
        print(f"\n{grupo}:")
        print(f"    tramo final: {cmp.get('n_turnos_tramo_final', 0)} turno(s), "
              f"magnitud promedio {cmp.get('promedio_magnitud_tramo_final', 0)}p")
        print(f"    resto de la vela: {cmp.get('n_turnos_resto_vela', 0)} turno(s), "
              f"magnitud promedio {cmp.get('promedio_magnitud_resto_vela')}p")
        if cmp.get("ratio_final_vs_resto") is not None:
            print(f"    ratio final/resto: {cmp['ratio_final_vs_resto']}x -> {cmp['lectura']}")
        else:
            print(f"    {cmp['lectura']}")

    print(f"\n--- NOTA ---")
    print("Este reporte organiza los datos del marco cualitativo (turnos, "
          "proporcion, descanso, comparacion contra si mismo). NO da un "
          "veredicto -- eso requiere leer la secuencia completa igual que "
          "en las narrativas de referencia (ver lenguaje_lectura_de_velas.md), "
          "prestando atencion a quien tiene la ultima palabra real y el "
          "mejor aliento hacia el cierre.")

    return turnos, color


# ============================================================
# LIMITACIONES CONOCIDAS DE ESTE MODULO (no fingir que estan resueltas)
# ============================================================
# - Las bandas de proporcion (0.5/0.85/1.15/2.0) y de comparacion contra
#   si mismo (0.6/0.9/1.3) son un PRIMER intento razonable, NO calibradas
#   contra un lote amplio de casos -- a diferencia de los umbrales del
#   script principal (PAUSA_SEG, TAG_MIN_PIPS, etc.) que si vienen de
#   validacion empirica. Tratar estas bandas con la misma cautela que
#   cualquier hipotesis de n bajo: no ajustarlas sin varios casos, y no
#   asumir que son definitivas.
# - La agrupacion de turnos ignora TODOS los imperceptibles, incluyendo
#   la excepcion Rol B (un +-1 propio dentro de una cadena descendente ya
#   en marcha puede ser evidencia de degradacion, ver glosario). Este
#   modulo no distingue Rol A de Rol B todavia -- queda pendiente si se
#   confirma que hace falta para la lectura cualitativa.
# - VENTANA_FINAL_SEG=15.0 es un valor de partida (mismo orden de magnitud
#   que RETARDO_SILENCIO_MIN_SEG del script principal), no un numero
#   confirmado especificamente para este marco. Ajustable con mas casos.
# - Este modulo NO decide el veredicto direccional. Si en algun momento
#   se quiere automatizar tambien esa parte, habria que validarla contra
#   un lote amplio antes de confiar en ella -- mismo principio de
#   regresion obligatoria que rige el resto del proyecto.


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python3 lector_pulso.py archivo.csv")
    else:
        for p in sys.argv[1:]:
            reporte_pulso(p)
