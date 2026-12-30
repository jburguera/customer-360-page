# customer-360-page

> **Aviso:** todos los datos de este proyecto son sintéticos, generados por el propio repositorio. No hay datos de personas ni de empresas reales. *English version: [README.en.md](README.en.md).*

**Qué hace:** genera cada noche una página con la ficha de cada cliente de una empresa inventada, Ciclos Ejemplo (contacto, cuentas en cada sistema y compras), y **solo la publica si los datos pasan ocho comprobaciones**.

**Tecnologías:** Python, DuckDB, SQL, Jinja2, HTML y JavaScript sin librerías, pytest y GitHub Actions.

**Qué demuestra:** control de calidad que bloquea una publicación mala, cuadre de ventas al céntimo, protección de datos personales y publicación sin páginas a medias.

![La página publicada, con la ficha de una persona abierta](docs/screenshot.png)

## El problema

El equipo quiere ver en un solo sitio todo lo de cada cliente. Pero los datos llegan cada noche de varios sistemas, y alguna noche llegan rotos: filas repetidas, ventas que faltan o una extracción vieja. Si la página se publicara sin mirar, el equipo trabajaría con cifras equivocadas sin saberlo.

La regla de este proyecto: **es mejor enseñar los datos de ayer correctos que los de hoy equivocados.** Si algo falla, la página de ayer se queda puesta y queda escrito qué falló.

## Qué pasa cada noche

```
  extracción de la noche
  (personas, cuentas, ventas, totales de control)
            │
            ▼
  1. CARGAR      los CSV, leídos como texto, a una base de datos local
            │
            ▼
  2. COMPROBAR   G1–G6 sobre los datos
            │
            ▼
  3. CONSTRUIR   la página candidata, con correo, teléfono y documento enmascarados
            │
            ▼
  4. COMPROBAR   G7–G8 sobre la página (privacidad y tamaño)
            │
     ┌──────┴──────┐
  ¿pasan las 8?    │
     sí            no
     │             │
     ▼             ▼
  PUBLICAR       BLOQUEAR
  site/index.html  site/ no se toca
  (cambio atómico) apunta el fallo en build/blocked.jsonl
  apunta en        y termina con código 1
  site/PUBLISHED.jsonl
```

| Código | Comprueba |
|---|---|
| G1 | Que estén todos los ficheros y columnas |
| G2 | Que ninguna persona esté repetida |
| G3 | Que cuentas y ventas apunten a personas que existen, y que cada persona tenga cuenta |
| G4 | Que el número y el importe de ventas cuadren, al céntimo, con lo que dice cada sistema |
| G5 | Que la extracción tenga menos de 26 horas |
| G6 | Que las personas no bajen más de un 5 % respecto a la última publicación |
| G7 | Que la página no lleve ningún correo, documento ni teléfono entero |
| G8 | Que la página pese menos de 5 MB |

## Cómo ejecutarlo

Hace falta Python 3.11 o superior y `make`. Todo corre en local y sin red; la página se abre con doble clic.

```
make setup      # entorno virtual y dependencias con versión fija
make all        # datos, tests, las tres noches y docs/results.md
# después, abre site/index.html con doble clic
```

Otras órdenes: `make demo` (solo las tres noches), `make test`, `make screenshot` (la captura de arriba; necesita un navegador basado en Chromium ya instalado) y `make clean`. Una noche suelta:

```
.venv/bin/python -m customer360 nightly --snapshot 2026-06-01 --now 2026-06-01T04:00:00Z
```

## Resultados

`make demo` ejecuta tres noches seguidas sobre una carpeta `site/` vacía:

| Noche | Qué simula | Resultado |
|---|---|---|
| 2026-06-01 | Noche normal: 300 personas, 2.400 ventas | Pasan las 8. **Publicada** |
| 2026-06-02 | Noche rota: una persona repetida, 12 ventas que faltan, extracción de hace 3 días | Fallan G2, G4 y G5. **Bloqueada**: sigue puesta la página de la noche 1 |
| 2026-06-03 | Noche normal con clientes nuevos: 320 personas, 2.560 ventas | Pasan las 8. **Publicada** |

G4 detecta en la noche 2 exactamente las 12 ventas que faltan y su importe, 10.520,17 €. Todas las cifras, comprobadas contra lo esperado, están en [docs/results.md](docs/results.md), que escribe un script después de cada demo.

## Los tres proyectos

Forman una serie sobre la misma empresa inventada, Ciclos Ejemplo. Cada uno trae sus propios datos sintéticos y funciona solo, sin necesitar a los otros.

| | Proyecto | Qué hace |
|---|---|---|
| 1 | [customer-identity-resolution](https://github.com/jburguera/customer-identity-resolution) | Une las cuentas repetidas y crea una ficha por persona |
| 2 | [warehouse-writeback](https://github.com/jburguera/warehouse-writeback) | Devuelve los datos corregidos a los sistemas de origen |
| 3 | **customer-360-page** (este proyecto) | Enseña la ficha de cada cliente, si los datos de la noche son fiables |

## Límites

- Son datos inventados y solo tres noches. No se ha probado con volúmenes reales: con muchos miles de personas la página pasaría de 5 MB y G8 la bloquearía.
- G6 solo mira si bajan las personas; no detecta otros cambios raros de volumen.
- Buscar por correo funciona con una huella corta del correo, no con el correo; quien conozca un correo podría comprobar si está. Para datos reales haría falta otra solución.
- El código postal se ve entero: el enmascarado solo cubre correo, teléfono y documento.
- La página no tiene control de acceso: quien tenga el fichero, lo ve todo.

Más detalle en [docs/decisions.md](docs/decisions.md) y una explicación sencilla en [docs/como_funciona.md](docs/como_funciona.md).
