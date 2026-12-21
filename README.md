# Bot IQ Option — motor mecánico (lector_velas + lector_pulso)

Automatiza el motor **mecánico** de tu proyecto (goles, retardo, apagón,
override por tag, solitario) para operar EUR/USD OTC en IQ Option vía
`iqoptionapi`. **No incluye** el marco cualitativo narrativo del `.md` —
por decisión explícita tuya, la decisión de cada vela la toma únicamente
`lector_velas.py` + `lector_pulso.py` (este último solo aporta datos de
diagnóstico al log, no influye en la decisión).

## Instalación

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Configuración (variables de entorno)

```bash
export IQ_EMAIL="tu_correo@ejemplo.com"
export IQ_PASSWORD="tu_password"
export IQ_ACCOUNT_TYPE="PRACTICE"      # "REAL" para dinero real -- ver advertencia abajo
export IQ_ACTIVE="EURUSD-OTC"
export IQ_STAKE=1.0
export IQ_EXPIRATION_MIN=1
export IQ_MAX_DAILY_LOSS=20.0          # 0 = sin tope (no recomendado)
export IQ_MAX_CONSECUTIVE_LOSSES=4     # 0 = sin tope
export IQ_POLL_INTERVAL=0.2            # segundos entre sondeos de precio
```

Ver `config.py` para la lista completa y sus defaults.

## Ejecutar

```bash
python3 main.py
```

El bot corre en loop indefinido: captura la vela en curso, evalúa la que
acaba de cerrar, decide si opera la siguiente, espera el resultado, lo
registra, repite. `Ctrl+C` para parar limpio.

## Qué es exactamente lo automatizado

- **`lector_velas.py` y `lector_pulso.py` están copiados sin modificar.**
  `signal_engine.py` los importa y llama directamente — no reescribe
  ningún mecanismo (goles, retardo, tags, turnos, proporción). Solo
  cambia la orquestación de `diagnostico()`: en vez de imprimir a
  consola, devuelve un diccionario estructurado.
- El **cooldown de riesgo** (10 min de suspensión tras un fallo de ALTA
  CONFIANZA) es el mismo mecanismo oficial del script original —
  persiste en `cooldown_estado.json`, sobrevive reinicios.
- Los **topes de pérdida diaria / racha de pérdidas** (`risk_manager.py`)
  son nuevos, agregados para este bot — no existían en el pipeline de
  backtesting porque ahí no hacía falta.

## Limitaciones que debes conocer antes de operar en `REAL`

### 1. Los "ticks" no son ticks reales del servidor
`iqoptionapi` no expone un stream de ticks crudo estable. El bot
reconstruye ticks **sondeando** (polling) el precio de la vela en
formación cada `IQ_POLL_INTERVAL` segundos (default 0.2s) y tratando
cada cambio de precio detectado como un tick, con timestamp de
**recepción local** — la misma convención que ya usas en tus
capturadores de Pepperstone/IBKR. Pero la resolución real está acotada
por la frecuencia de sondeo, no por el timing real del servidor. Dos
movimientos más rápidos que el intervalo de sondeo se ven como uno solo.
Esto puede subestimar latigazos (`dt<=1.05s`) o fusionar eventos que
deberían contar como pausa (`PAUSA_SEG=1.85s`).

**Recomendación concreta:** antes de operar en `REAL`, correr el bot en
`PRACTICE` una temporada, exportar `logs/senales_evaluadas.csv`, y
comparar la distribución de `dt` / número de goles contra vela
equivalente capturada con tu pipeline original de CSV, para confirmar
que el sondeo no está distorsionando el conteo.

### 2. Inconsistencia heredada del archivo original: Apagón sin Respuesta
El glosario de `lector_velas.py` dice que este mecanismo **no** debe
usarse en el veredicto ("por instrucción del autor"), pero el código
real de `diagnostico()` sí lo usa activamente. Es una discrepancia entre
comentario y código que ya existía en tu archivo — no algo introducido
acá. Este bot, por defecto, **respeta la intención documentada**
(`USAR_APAGON_SIN_RESPUESTA = False` en `config.py`, controlable con
`IQ_USAR_APAGON=1`). Si quieres el comportamiento exacto de
`diagnostico()` tal cual está hoy (con el bug), actívalo explícitamente.

### 3. El sistema mecánico, en tus propios backtests, no bate el punto de equilibrio
2,790 pares de velas: 49.4% general, 47.7% en Alta Confianza. Con el
payout típico de OTC (85-92%), el punto de equilibrio ronda 54-55%. Este
bot no cambia esa realidad — solo la ejecuta más rápido. Los topes de
riesgo (`IQ_MAX_DAILY_LOSS`, `IQ_MAX_CONSECUTIVE_LOSSES`) están para
acotar cuánto puede costar confirmar esto en vivo, no para arreglarlo.

### 4. No pude probar la conexión real
Este entorno no tiene acceso de red al dominio de IQ Option, así que
todo lo de arriba está verificado por: (a) lectura del código fuente
real de `iqoptionapi` instalado en este sandbox, y (b) pruebas
unitarias del motor de señal con datos simulados. La primera corrida
real con tus credenciales es la prueba de fuego — correla primero en
`PRACTICE`.

## Estructura

```
config.py          configuración vía variables de entorno
lector_velas.py     motor de goles/retardo/tags/solitario (sin modificar)
lector_pulso.py     turnos/proporción/descanso (sin modificar, solo informativo)
signal_engine.py    adapta ticks en vivo al formato de lector_velas, orquesta veredicto
broker_iq.py         conector real contra iqoptionapi
risk_manager.py      topes de pérdida diaria / racha de pérdidas
trade_logger.py      CSV de señales evaluadas y operaciones ejecutadas
main.py               loop principal
logs/                 se crea al correr — senales_evaluadas.csv, operaciones_ejecutadas.csv
```
