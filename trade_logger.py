"""
trade_logger.py
================================================================================
Registra CADA vela evaluada (se opere o no) y CADA operacion ejecutada, en
CSV, con el mismo criterio de auditoria que ya exige el resto del proyecto:
todo fallo se registra con el mismo rigor que un acierto, nada se descarta
en silencio.
"""
import csv
import os
import datetime
import config


def _asegurar_dir():
    os.makedirs(config.LOG_DIR, exist_ok=True)


def _archivo(nombre):
    _asegurar_dir()
    return os.path.join(config.LOG_DIR, nombre)


SEÑALES_CSV = "senales_evaluadas.csv"
OPERACIONES_CSV = "operaciones_ejecutadas.csv"

_CAMPOS_SEÑAL = [
    "timestamp_utc", "vela_id", "color_vela_actual", "n_eventos",
    "n_goles_comprador", "n_goles_vendedor", "prediccion_final",
    "mecanismos", "n_mecanismos", "alta_confianza", "en_cooldown", "detalle",
]

_CAMPOS_OPERACION = [
    "timestamp_utc", "vela_id", "direccion", "monto", "order_id",
    "resultado", "profit", "pnl_dia_acumulado",
]


def log_señal(resultado_eval):
    _asegurar_dir()
    path = _archivo(SEÑALES_CSV)
    existe = os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=_CAMPOS_SEÑAL)
        if not existe:
            w.writeheader()
        goles = resultado_eval.get("goles", {"COMPRADOR": [], "VENDEDOR": []})
        w.writerow({
            "timestamp_utc": datetime.datetime.utcnow().isoformat(),
            "vela_id": resultado_eval.get("vela_id"),
            "color_vela_actual": resultado_eval.get("color_vela_actual"),
            "n_eventos": resultado_eval.get("n_eventos"),
            "n_goles_comprador": len(goles.get("COMPRADOR", [])),
            "n_goles_vendedor": len(goles.get("VENDEDOR", [])),
            "prediccion_final": resultado_eval.get("prediccion_final"),
            "mecanismos": "|".join(resultado_eval.get("mecanismos", [])),
            "n_mecanismos": resultado_eval.get("n_mecanismos"),
            "alta_confianza": resultado_eval.get("alta_confianza"),
            "en_cooldown": resultado_eval.get("en_cooldown"),
            "detalle": " // ".join(resultado_eval.get("detalle", [])),
        })


def log_operacion(vela_id, direccion, monto, order_id, resultado, profit, pnl_dia_acumulado):
    _asegurar_dir()
    path = _archivo(OPERACIONES_CSV)
    existe = os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=_CAMPOS_OPERACION)
        if not existe:
            w.writeheader()
        w.writerow({
            "timestamp_utc": datetime.datetime.utcnow().isoformat(),
            "vela_id": vela_id,
            "direccion": direccion,
            "monto": monto,
            "order_id": order_id,
            "resultado": resultado,
            "profit": profit,
            "pnl_dia_acumulado": pnl_dia_acumulado,
        })
