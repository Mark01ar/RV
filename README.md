# MR Renta Variable

Analizador de CEDEARs. El sitio es `index.html` y lee los archivos de `data/`, que generan los scripts de `scripts/` con GitHub Actions.

## Actualizaciones automáticas

| Workflow | Cuándo | Qué hace |
|---|---|---|
| Actualizar datos (`actualizar.yml`) | Sábados | Precios, fichas, notas, Modelo, seguimiento, control de datos y archivos públicos |
| Fichas (`fichas.yml`) | Manual | Fichas y notas; vuelve a agregar los campos públicos de `empresas.json` |
| Técnico (`tecnico.yml`) | Días hábiles | Datos técnicos, radar y `series.json` |
| Hoy (`hoy.yml`) | Días hábiles | Mercado del día, noticias y recomendaciones |

GitHub suele largar las corridas programadas con varias horas de demora.

## Archivos públicos para otros sitios

Los genera `scripts/publicar.py`. No contienen datos de clientes. Las claves existentes no cambian de nombre; solo se agregan claves nuevas.

### `data/empresas.json`

Además de los campos del analizador, cada empresa tiene:

| Clave | Ejemplo | Descripción |
|---|---|---|
| `ticker_byma` | `"HWM"` | Ticker del CEDEAR en BYMA (igual a `byma`) |
| `ratio` | `"52:1"` | Ratio del CEDEAR tal como lo publica BYMA (texto, ya existía) |
| `ratio_num` | `52` | El mismo ratio como número: cuántos CEDEARs equivalen a una acción |
| `grupo` | `"tecnologia"` | `"tecnologia"` o `"resto"` (criterio abajo) |
| `sector` | `"Tecnología"` | Sector en español |
| `sector_en` | `"Technology"` | Sector en inglés (Yahoo Finance) |
| `industria` | `"Semiconductors"` | Industria (Yahoo Finance, en inglés) |
| `pais` | `"United States"` | País de la empresa (Yahoo Finance, en inglés) |

**Criterio de `grupo`.** `"tecnologia"` es lo que se compara contra el Nasdaq 100; `"resto"`, lo que se compara contra el S&P 500.

Es `"tecnologia"` si cumple alguna de estas condiciones:

- El sector es Technology (tecnología, semiconductores, software, hardware).
- El sector es Communication Services (plataformas de internet, medios, videojuegos), salvo las operadoras de telecomunicaciones (industria "Telecom Services", por ejemplo TMUS).
- La industria es "Internet Retail" (AMZN, MELI, BABA, JD, etc.).
- Es una de estas plataformas o empresas tecnológicas fuera de esos sectores: TSLA, ABNB, BKNG, EXPE, DASH, UBER, LYFT.

Todo lo demás es `"resto"`.

### `data/etfs.json`

```
{"actualizado": "...", "etfs": [ {...}, ... ]}
```

Todos los ETFs que cotizan como CEDEAR en BYMA (59 a la fecha, según `data/universo_rv.csv`). Por cada uno:

| Clave | Descripción |
|---|---|
| `ticker_byma` | Ticker en BYMA |
| `ticker_us` | Ticker en EE.UU. |
| `nombre` | Nombre del ETF |
| `ratio`, `ratio_num` | Ratio del CEDEAR, como texto y como número |
| `benchmark` | `spx`, `ndx`, `dow`, `russell2000`, `midcap`, `em`, `desarrollados`, `global`, `oro`, `plata`, `bitcoin`, `ethereum`, `petroleo`, `agro`, `commodities`, `vix` o `sector` |
| `grupo` | `"tecnologia"` (QQQ, TQQQ, PSQ, XLK, XLC, SMH, CIBR, ARKK) o `"resto"` |
| `holdings` | Hasta 10 principales: `[{"ticker", "nombre", "peso"}]`, con `peso` como fracción (0,08 = 8%) |
| `r1m`, `r3m`, `ytd`, `r12m` | Rendimiento en USD del precio en EE.UU., como fracción, con dividendos reinvertidos |

Los ETFs de materias primas, cripto, inversos y apalancados no publican holdings: queda `[]`.

### `data/series.json`

```
{"actualizado": "...", "desde": "2025-01-01", "fechas": [...], "mep": [...], "ccl": [...], "canje": [...],
 "series": {"SPY": {"usd": [...], "ars": [...]}, ...}}
```

- Cierres diarios desde 2025-01-01 para SPY, QQQ, EEM, GLD, DIA, IWM, RSP y los sectoriales XLB, XLC, XLE, XLF, XLI, XLK, XLP, XLRE, XLU, XLV, XLY.
- `fechas`: todas las ruedas de EE.UU. o de BYMA, ordenadas. Todas las listas tienen el mismo largo que `fechas`, con `null` donde no hay dato (por ejemplo, feriados de un solo país).
- `usd`: cierre en el mercado de EE.UU. (Yahoo Finance, sin ajustar por dividendos).
- `ars`: cierre del CEDEAR en pesos en BYMA (data912). data912 no tiene histórico de GLD, RSP ni de los sectoriales salvo XLE y XLF: para esos, el archivo junta el cierre de cada día desde el 11/12/2026 en adelante y antes queda en `null`.
- `mep` y `ccl`: dólar MEP ("bolsa") y contado con liqui, venta (argentinadatos.com).
- `canje`: `ccl / mep - 1`.

Se actualiza los sábados y, para sumar el cierre del día, en cada corrida de Técnico.

### `data/precios_mensuales.json`

```
{"actualizado": "...", "fechas": ["2024-12-30", "2025-01-31", ...], "tipos": {"SPY": "cedear", "YPFD": "accion_arg", ...},
 "precios": {"SPY": [...], "YPFD": [...]}, "cambios_ratio": [...], "sin_datos": [...]}
```

- **Universo:** todos los CEDEARs que cotizan en pesos en BYMA (acciones y ETFs), más los de `universo_rv.csv` marcados como incluidos y las acciones argentinas que publica data912 (panel líder y general). Las especies en dólares (sufijos C y D) quedan afuera.
- **`fechas`:** el último día hábil de BYMA de cada mes, desde diciembre de 2024 hasta el último mes cerrado. La última fecha es el último cierre disponible, si es de un mes que todavía no terminó.
- **`precios`:** precio de cierre en pesos en BYMA, **sin ajustar** por cambios de ratio, splits ni dividendos: el precio tal cual cotizó ese día (fuente: data912, `/historical/cedears/{ticker}` y `/historical/stocks/{ticker}`).
  - Si una especie no operó justo ese día, se toma su último cierre dentro del mismo mes. Si no operó en todo el mes, queda `null`.
  - Todas las listas tienen el mismo largo que `fechas`.
- **`tipos`:** `"cedear"` o `"accion_arg"`.
- **`cambios_ratio`:** saltos de precio de un día a otro mayores al 40% hacia abajo o al 60% hacia arriba, que no se explican por el movimiento del activo en EE.UU. Cada uno tiene:
  - `ticker` y `fecha` (primer día con el precio nuevo);
  - `precio_antes` y `precio_despues`;
  - `factor` = precio después / precio antes, corregido por el movimiento en EE.UU. cuando lo hay;
  - `tipo`:
    - `"ratio"`: BYMA cambió el ratio del CEDEAR. `antes` y `despues` son los ratios: el `despues` del último cambio es el ratio actual y los anteriores se reconstruyen hacia atrás. Ejemplo: SPY, 2026-05-29, 20 → 60.
    - `"split_subyacente"`: la acción en EE.UU. hizo un split y el ratio del CEDEAR no cambió (`antes` = `despues`). Ejemplo: NFLX, 2025-11-17.
    - `"split"`: acción argentina con split o dividendo en acciones; `antes` y `despues` quedan en `null` y el `factor` indica el salto.
- **`sin_datos`:** tickers que cotizan pero de los que no se consiguió ningún precio. No aparecen en `precios`.
- **Faltantes:** data912 no tiene la historia completa de todos los CEDEARs. Muchos tienen datos desde noviembre de 2025 y otros solo desde fines de 2026; los meses anteriores quedan en `null`. Desde ahora, cada sábado se guarda el cierre del mes para todos, así que los huecos dejan de crecer. BYMA publica una historia más larga, pero ajustada por ratio y splits, por eso no se usa.
- **Cómo usar los `null`:** significan "sin dato", nunca 0% de variación. Un rendimiento que necesita un mes en `null` no se calcula (queda vacío), y no se rellena con el mes anterior ni con el siguiente.
- Se actualiza con la corrida de los sábados.
