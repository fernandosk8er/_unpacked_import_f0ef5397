"""
risk_manager.py
================================================================================
Topes de riesgo simples, independientes de la logica de señal. Su unico
trabajo es decidir si el bot tiene PERMITIDO abrir una operacion mas hoy --
nunca decide la direccion, eso es exclusivamente de signal_engine.py.

Se resetea por dia calendario (hora local del proceso). Si se corre el bot
en varias sesiones el mismo dia, el conteo persiste dentro del proceso -- no
hay persistencia a disco aqui (a diferencia del cooldown de goles, que si
persiste en cooldown_estado.json via lector_velas.py). Si necesitas que el
tope de perdida diaria sobreviva un reinicio del proceso, hay que sumarle
persistencia -- avisar si hace falta.
"""
import datetime
import config


class RiskManager:
    def __init__(self):
        self._reset_dia()

    def _reset_dia(self):
        self.fecha_actual = datetime.date.today()
        self.pnl_dia = 0.0
        self.perdidas_consecutivas = 0
        self.trades_hoy = 0

    def _chequear_rollover_dia(self):
        if datetime.date.today() != self.fecha_actual:
            self._reset_dia()

    def puede_operar(self):
        self._chequear_rollover_dia()
        motivos_bloqueo = []

        if config.IQ_MAX_DAILY_LOSS > 0 and self.pnl_dia <= -abs(config.IQ_MAX_DAILY_LOSS):
            motivos_bloqueo.append(
                f"Tope de perdida diaria alcanzado ({self.pnl_dia:.2f} <= "
                f"-{config.IQ_MAX_DAILY_LOSS:.2f}). Sin mas operaciones hoy."
            )

        if config.IQ_MAX_CONSECUTIVE_LOSSES > 0 and self.perdidas_consecutivas >= config.IQ_MAX_CONSECUTIVE_LOSSES:
            motivos_bloqueo.append(
                f"Racha de {self.perdidas_consecutivas} perdidas consecutivas "
                f">= tope ({config.IQ_MAX_CONSECUTIVE_LOSSES}). Pausa preventiva."
            )

        if config.IQ_MAX_TRADES_PER_DAY > 0 and self.trades_hoy >= config.IQ_MAX_TRADES_PER_DAY:
            motivos_bloqueo.append(
                f"Tope de {config.IQ_MAX_TRADES_PER_DAY} operaciones/dia alcanzado."
            )

        return (len(motivos_bloqueo) == 0), motivos_bloqueo

    def registrar_resultado(self, profit):
        """profit: positivo si gano, negativo o 0 si perdio/empato (segun
        lo que devuelva check_win_v4 de la libreria)."""
        self._chequear_rollover_dia()
        self.pnl_dia += profit
        self.trades_hoy += 1
        if profit <= 0:
            self.perdidas_consecutivas += 1
        else:
            self.perdidas_consecutivas = 0
