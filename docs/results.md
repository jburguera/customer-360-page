# Resultados de la demostración

Escrito por `scripts/write_results.py` tras `make demo`: las tres noches seguidas sobre un `site/` vacío.
No lo edites a mano.

## Cifras del apartado 8

| Cifra | Noche 1 (2026-06-01) | Noche 2 (2026-06-02) | Noche 3 (2026-06-03) |
|---|---|---|---|
| `persons_rows` | 300 | 301 | 320 |
| `persons_unique` | 300 | 300 | 320 |
| `accounts` | 450 | 450 | 480 |
| `sales_rows` | 2400 | 2388 | 2560 |
| `sales_anonymous` | 150 | 150 | 160 |
| `checks_failed` | 0 | 3 | 0 |
| `failed_codes` | — | G2, G4, G5 | — |
| `reconciliation_diff_sales` | 0 | 12 | 0 |
| `published` | sí | no | sí |
| `nightly_exit_code` | 0 | 1 | 0 |

## Otras comprobaciones

| Qué | Valor | Cuadra |
|---|---|---|
| Diferencia en euros de la noche 2 = importe de las 12 ventas quitadas | 21.222,57 € = 21.222,57 € | sí |
| Tras la noche 2, `site/index.html` sigue siendo la página de la noche 1 | página de la noche 1 guardada en el historial: `045613faf4fc…` | sí |
| `site/PUBLISHED.jsonl` tiene 2 líneas y `build/blocked.jsonl` 1 | 2 y 1 | sí |
| La página publicada es la última de `PUBLISHED.jsonl` | `ee184557769d…` | sí |
| Las tres personas de control cuadran en la página de la noche 3 | tabla de abajo | sí |
| Ningún enlace, `src` ni `href` apunta fuera | ninguno | sí |

## Por qué se bloqueó la noche 2

| Comprobación | Resultado | Detalle |
|---|---|---|
| G1_schema | pasa | all files and columns present |
| G2_unique_person | **falla** | repeated person_id: P00056 |
| G3_links | pasa | every link resolves |
| G4_reconciliation | **falla** | control minus extract — webshop: 12 sales, 21222.57 EUR |
| G5_freshness | **falla** | extract is 74.0 h old (limit 26 h) |
| G6_volume | pasa | 300 persons vs 300 last published (+0.0%) |
| G7_privacy | pasa | no full tax id and no run of 9 digits |
| G8_size | pasa | page is 0.41 MB (limit 5 MB) |

## Personas de control (página publicada de la noche 3)

| Persona | Cuentas | Ventas | Importe | Cuadra |
|---|---|---|---|---|
| P00052 | 3 | 13 | 22.275,02 € | sí |
| P00213 | 3 | 13 | 24.173,83 € | sí |
| P00227 | 3 | 12 | 19.765,74 € | sí |

**Resultado:** todo cuadra.
