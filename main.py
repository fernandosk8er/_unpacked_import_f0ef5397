"""
main.py
================================================================================
Loop principal:
    1. Captura la vela EN CURSO tick a tick (broker_iq.capturar_vela_cerrada
       bloquea hasta que esa vela cierra).
    2. Evalua la vela recien cerrada con el motor mecanico validado
       (signal_engine.evaluar_vela -> lector_velas.py + lector_pulso.py).
    3. Si hay prediccion y el gestor de riesgo lo permite, abre la operacion
       para la vela SIGUIENTE (que ya empezo en el instante en que la
       anterior cerro).
    4. Espera el resultado real de esa operacion (bloqueante) y lo registra
       -- tanto en el log CSV como en el cooldown oficial de goles
       (lector_velas.registrar_resultado_real), para que el cooldown de
       riesgo por fallo de ALTA CONFIANZA siga activo entre corridas.

Uso:
    export IQ_EMAIL=... IQ_PASSWORD=... IQ_ACCOUNT_TYPE=PRACTICE
    python3 main.py
"""
import sys
import time
import traceback

import config
import broker_iq
import signal_engine
import risk_manager
import trade_logger


def log(msg):
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}", flush=True)


def main():
    config.validar()

    if config.IQ_ACCOUNT_TYPE == "REAL":
        log("=" * 70)
        log("*** CUENTA REAL -- SE VA A OPERAR CON DINERO REAL ***")
        log("Backtests propios del proyecto: ~53-54% de acierto operacional, "
            "no distinguible de azar (p>0.05). Con payout tipico 85-92%, el "
            "punto de equilibrio ronda 54-55%. Este bot NO tiene ventaja "
            "estadistica demostrada todavia.")
        log("=" * 70)
        time.sleep(5)  # ventana breve para cancelar (Ctrl+C) antes de conectar

    broker = broker_iq.BrokerIQ()
    riesgo = risk_manager.RiskManager()

    log(f"Conectando a IQ Option ({config.IQ_ACCOUNT_TYPE})...")
    broker.conectar()
    log(f"Conectado. Balance actual: {broker.balance()}")
    log(f"Activo: {config.IQ_ACTIVE} | Stake: {config.IQ_STAKE} | "
        f"Expiracion: {config.IQ_EXPIRATION_MIN}min | Poll: {config.POLL_INTERVAL_SEG}s")

    orden_pendiente = None  # (order_id, vela_id, direccion, monto)

    while True:
        try:
            log("Capturando vela en curso...")
            ticks, open_px, close_px, t0_epoch, from_ts = broker.capturar_vela_cerrada(config.IQ_ACTIVE)
            vela_id = f"{config.IQ_ACTIVE}_{from_ts}"
            log(f"Vela {vela_id} cerrada: open={open_px} close={close_px} "
                f"({len(ticks)} ticks capturados)")

            # --- Si habia una operacion abierta de la vela anterior, resolverla ---
            if orden_pendiente is not None:
                order_id, vela_prev_id, direccion_prev, monto_prev = orden_pendiente
                log(f"Esperando resultado de la operacion {order_id} ({vela_prev_id})...")
                try:
                    resultado_op, profit = broker.esperar_resultado(order_id)
                except Exception as e:
                    log(f"ERROR obteniendo resultado de {order_id}: {e}")
                    resultado_op, profit = "error", 0.0

                riesgo.registrar_resultado(profit)
                trade_logger.log_operacion(
                    vela_prev_id, direccion_prev, monto_prev, order_id,
                    resultado_op, profit, riesgo.pnl_dia
                )
                log(f"Resultado {vela_prev_id}: {resultado_op} profit={profit} "
                    f"(pnl del dia: {riesgo.pnl_dia:.2f})")

                color_real_siguiente = "VERDE" if close_px > open_px else ("ROJA" if close_px < open_px else "DOJI")
                signal_engine.registrar_resultado_real(
                    t0_epoch, vela_prev_id, [], direccion_prev, color_real_siguiente
                )
                orden_pendiente = None

            # --- Evaluar la vela que acaba de cerrar, para decidir la SIGUIENTE ---
            evalu = signal_engine.evaluar_vela(ticks, open_px, close_px, t0_epoch, vela_id=vela_id)
            trade_logger.log_señal(evalu)
            for linea in evalu["detalle"]:
                log(f"  {linea}")

            prediccion = evalu["prediccion_final"]
            if prediccion is None:
                log("Sin prediccion accionable para esta vela -- no se opera.")
                continue

            puede, motivos = riesgo.puede_operar()
            if not puede:
                for m in motivos:
                    log(f"BLOQUEADO por gestor de riesgo: {m}")
                continue

            log(f"PREDICCION: {prediccion} | mecanismos={evalu['mecanismos']} "
                f"| alta_confianza={evalu['alta_confianza']}")

            ok, order_id = broker.operar(
                prediccion, config.IQ_ACTIVE, config.IQ_STAKE, config.IQ_EXPIRATION_MIN
            )
            if not ok:
                log(f"ERROR al abrir la operacion (buy() devolvio ok=False).")
                continue

            log(f"Operacion abierta: {order_id} direccion={prediccion} monto={config.IQ_STAKE}")
            orden_pendiente = (order_id, vela_id, prediccion, config.IQ_STAKE)

        except KeyboardInterrupt:
            log("Interrumpido por el usuario. Saliendo.")
            break
        except Exception as e:
            log(f"ERROR no manejado en el loop: {e}")
            traceback.print_exc()
            time.sleep(5)  # evitar loop de error a maxima velocidad


if __name__ == "__main__":
    main()
