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
