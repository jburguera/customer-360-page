# Resultados de la demostración

Escrito por `scripts/write_results.py` tras `make demo`: las tres noches seguidas sobre un `site/` vacío.
No lo edites a mano.

## Cifras de cada noche

| Cifra | Noche 1 (2026-06-01) | Noche 2 (2026-06-02) | Noche 3 (2026-06-03) |
|---|---|---|---|
| Filas de personas | 300 | 301 | 320 |
| Personas distintas | 300 | 300 | 320 |
| Cuentas | 450 | 450 | 480 |
| Ventas | 2400 | 2388 | 2560 |
| Ventas sin cliente identificado | 150 | 150 | 160 |
| Comprobaciones que fallan | 0 | 3 | 0 |
| Cuáles | — | G2, G4, G5 | — |
| Ventas que faltan | 0 | 12 | 0 |
| Se publica | sí | no | sí |
| Código de salida de la orden | 0 | 1 | 0 |

## Otras comprobaciones

| Qué | Valor | Cuadra |
|---|---|---|
| Diferencia en euros de la noche 2 = importe de las 12 ventas quitadas | 10.520,17 € = 10.520,17 € | sí |
| Tras la noche 2, `site/index.html` sigue siendo la página de la noche 1 | página de la noche 1 guardada en el historial: `363d0e01da00…` | sí |
| `site/PUBLISHED.jsonl` tiene 2 líneas y `build/blocked.jsonl` 1 | 2 y 1 | sí |
| La página publicada es la última de `PUBLISHED.jsonl` | `97115afd18d6…` | sí |
| Las tres personas de control cuadran en la página de la noche 3 | tabla de abajo | sí |
| Ningún enlace, `src` ni `href` apunta fuera | ninguno | sí |

## Por qué se bloqueó la noche 2

| Comprobación | Resultado | Detalle |
|---|---|---|
| G1_schema | pasa | all files and columns present |
| G2_unique_person | **falla** | repeated person_id: P00056 |
| G3_links | pasa | every link resolves |
| G4_reconciliation | **falla** | control total minus extract, webshop: 12 sales, 10520.17 EUR |
| G5_freshness | **falla** | extract is 74.0 h old (limit 26 h) |
| G6_volume | pasa | 300 persons vs 300 last published (+0.0%) |
| G7_privacy | pasa | no full tax id, email or run of 9 digits |
| G8_size | pasa | page is 0.41 MB (limit 5 MB) |

## Personas de control (página publicada de la noche 3)

| Persona | Cuentas | Ventas | Importe | Cuadra |
|---|---|---|---|---|
| P00052 | 3 | 13 | 8.953,73 € | sí |
| P00213 | 3 | 13 | 6.866,27 € | sí |
| P00227 | 3 | 12 | 8.566,49 € | sí |

**Resultado:** todo cuadra.
