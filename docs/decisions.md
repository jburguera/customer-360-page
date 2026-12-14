# Decisiones

Por qué el proyecto está hecho así, y qué deja fuera.

## Publicar solo si pasan las ocho comprobaciones

Una página de clientes se usa para hablar con clientes. Si un día enseña una persona repetida o le faltan ventas, alguien actuará con datos falsos sin saberlo. Si la página es la de ayer, como mucho le faltará lo último, y eso se sabe: la fecha de los datos está arriba.

Por eso no hay términos medios: o pasan las ocho, o no se publica nada. Cuando se bloquea, `site/` no se toca, la noche queda apuntada en `build/blocked.jsonl` con las comprobaciones que fallaron, y la orden termina con código 1 para que quien la lance se entere.

Todas las comprobaciones se pasan siempre, aunque falle la primera: así el informe dice de una vez todo lo que está mal, no solo lo primero.

## Construir antes de decidir

G7 (privacidad) y G8 (tamaño) miran la página ya hecha, no los datos. Por eso la página se construye siempre como candidata en `build/candidate/` y solo después se decide. Lo que se publica es exactamente lo que se ha comprobado.

## Publicación atómica

La candidata se copia a `site/index.html.tmp` y se renombra a `site/index.html`. Renombrar dentro de una misma carpeta es una operación de un solo paso: quien abra la página ve la vieja o la nueva, nunca media. La página que se sustituye se guarda en `build/history/`.

## Un solo fichero

Estilos, código y datos van dentro de `index.html`. Se abre con doble clic, sin servidor y sin internet, y se puede mandar o archivar como un único fichero. Además es fácil de comprobar: G7 y G8 miran un solo fichero, y su huella (`sha256`) identifica exactamente qué se publicó.

El precio es el tamaño: todos los datos van dentro. Con 320 personas pesa unos 0,4 MB; G8 para la publicación si pasa de 5 MB.

## Enmascarar aunque los datos sean inventados

El proyecto enseña cómo se haría con datos reales, y con datos reales el correo, el teléfono y el documento completos no deben estar en una página que se reparte. Si se enmascarara solo "cuando los datos sean de verdad", esa parte nunca estaría probada.

El dato completo no llega nunca al HTML: se enmascara antes de pintar la página. G7 lo comprueba al final buscando documentos enteros o 9 cifras seguidas, por si algún cambio futuro se lo salta. Para poder buscar por correo sin guardarlo, la página lleva una huella corta de cada correo y calcula la misma huella con lo que se escribe en el buscador.

Los datos van en un bloque `<script type="application/json">` con un filtro que escapa `<`, `>` y `&`, y la plantilla escapa el texto: un nombre con `</script>` no rompe la página (hay un test).

## La hora es un parámetro

Las comprobaciones que dependen del tiempo (G5: la extracción tiene menos de 26 horas) usan la hora que se pasa con `--now`, nunca el reloj del ordenador. Así la demostración da el mismo resultado hoy y dentro de un año, los tests no dependen del día en que se ejecuten, y una noche se puede repetir para investigar un fallo con la hora en que ocurrió.

## Importes exactos

Los CSV se leen como texto, para no perder ceros iniciales, y los importes se suman como decimales exactos de 2 cifras (`DECIMAL(12,2)`), nunca como números con decimales flotantes. G4 compara al céntimo con lo que dice cada sistema de origen.

## Límites

- Tres noches de datos inventados. No se ha probado con volúmenes reales; con muchos miles de personas habría que partir la página o cargar los datos de otra forma.
- G6 compara solo el número de personas con la última publicación y solo avisa si baja. No mira ventas ni subidas raras.
- La huella del correo es corta (8 caracteres): quien conozca un correo puede comprobar si está en la página. Vale para la demostración; con datos reales habría que buscar en un servicio con acceso controlado.
- El código postal se muestra entero.
- No hay control de acceso: la página es un fichero, y quien lo tenga lo ve todo.
- La página solo se ha visto en un navegador (la captura de `docs/screenshot.png`); la parte que formatea importes tiene su propio test.
- El fichero de integración continua está escrito pero no se ha ejecutado en ningún servidor.
