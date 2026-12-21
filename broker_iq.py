"""
broker_iq.py
================================================================================
Conector contra https://github.com/iqoptionapi/iqoptionapi (la libreria no
oficial que confirmaste que usas). Verificado contra el codigo fuente real
de stable_api.py en este entorno:

    IQ_Option(email, password, account_type="PRACTICE"/"REAL")
    .connect() -> bool
    .check_connect() -> bool
    .change_balance("PRACTICE"|"REAL")
    .get_balance() -> float
    .get_realtime_candles(ACTIVE, size) -> {from_ts: {open,close,max,min,...}}
    .start_candles_stream(ACTIVE, size, maxdict)
    .buy(price, ACTIVES, ACTION, expirations) -> (bool_ok, order_id)
    .check_win_v4(order_id) -> (win_status, profit)   # bloqueante hasta resultado

*** LIMITACION IMPORTANTE (ticks reconstruidos, no ticks reales del server) ***
lector_velas.py fue calibrado (PAUSA_SEG=1.85s, TAG_GAP_MAX=1.05s, etc.)
contra ticks capturados directo del feed original de IQ Option (capturador
legado). Esta libreria no oficial NO expone un stream de ticks crudo
documentado de forma estable -- lo que SI expone es la vela de 60s
"en formacion", cuyo campo 'close' se actualiza en vivo con cada cambio de
precio real. Este modulo reconstruye "ticks" por SONDEO (polling) de ese
campo a alta frecuencia (config.POLL_INTERVAL_SEG, default 0.2s) y trata
cada cambio de precio detectado como un tick, con timestamp = momento de
RECEPCION LOCAL -- exactamente la misma convencion que ya usan tus
capturadores de Pepperstone/IBKR (timestamp local, no timestamp de server).

Consecuencia practica: la resolucion temporal real esta acotada por
POLL_INTERVAL_SEG, no por el timing real del servidor. Dos movimientos de
precio que ocurran mas rapido que el intervalo de sondeo se veran como UN
solo tick en vez de dos -- esto puede subestimar 'latigazo' (que exige
dt<=1.05s) en mercados muy rapidos, o fusionar eventos que deberian contar
como pausa. Antes de operar con dinero real, se recomienda correr el bot en
PRACTICE una temporada y comparar la distribucion de dt contra los CSVs de
tu capturador legado para validar que el sondeo no esta distorsionando el
conteo de goles. Esto NO esta validado todavia -- es una limitacion nueva
que no existia en el pipeline original basado en CSV.
"""
import time
import config

from iqoptionapi.stable_api import IQ_Option


class BrokerIQ:
    def __init__(self):
        self.iq = None

    def conectar(self):
        self.iq = IQ_Option(config.IQ_EMAIL, config.IQ_PASSWORD)
        ok, motivo = self.iq.connect()
        if not ok:
            raise RuntimeError(f"No se pudo conectar a IQ Option: {motivo}")
        # reintentos si la conexion cae justo al iniciar (patron comun de esta libreria)
        intentos = 0
        while not self.iq.check_connect() and intentos < 5:
            time.sleep(2)
            self.iq.connect()
            intentos += 1
        if not self.iq.check_connect():
            raise RuntimeError("Conexion inestable con IQ Option tras varios reintentos.")
        self.iq.change_balance(config.IQ_ACCOUNT_TYPE)
        return True

    def balance(self):
        return self.iq.get_balance()

    def _vela_actual(self, activo):
        data = self.iq.get_realtime_candles(activo, 60)
        if not data:
            return None
        cur_from = max(data.keys())
        return cur_from, data[cur_from]

    def capturar_vela_cerrada(self, activo):
        """
        Bloquea hasta que una vela de 60s termine, sondeando el precio en
        vivo. Devuelve (ticks, open_px, close_px, t0_epoch, from_ts) de la
        vela que ACABA de cerrar. ticks = lista de (timestamp_local, precio).
        """
        self.iq.start_candles_stream(activo, 60, 1)
        try:
            last_from = None
            ticks = []
            open_px = None
            last_price = None
            t0 = None

            while True:
                info = self._vela_actual(activo)
                if info is None:
                    time.sleep(config.POLL_INTERVAL_SEG)
                    continue
                cur_from, vela = info

                if last_from is None:
                    last_from = cur_from
                    open_px = vela["open"]
                    last_price = vela["open"]
                    t0 = time.time()
                    ticks = [(t0, open_px)]
                elif cur_from != last_from:
                    close_px = last_price
                    return ticks, open_px, close_px, t0, last_from
                else:
                    p = vela["close"]
                    if p != last_price:
                        ticks.append((time.time(), p))
                        last_price = p

                time.sleep(config.POLL_INTERVAL_SEG)
        finally:
            self.iq.stop_candles_stream(activo, 60)

    def operar(self, direccion, activo, monto, expiracion_min):
        """
        direccion: 'VERDE' (compra/call) o 'ROJA' (venta/put).
        Devuelve (ok, order_id).
        """
        accion = "call" if direccion == "VERDE" else "put"
        ok, order_id = self.iq.buy(monto, activo, accion, expiracion_min)
        return ok, order_id

    def esperar_resultado(self, order_id):
        """Bloqueante: espera a que la operacion expire y devuelve (resultado, profit)."""
        return self.iq.check_win_v4(order_id)
