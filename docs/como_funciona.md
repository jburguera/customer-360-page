# Cómo funciona, en una página

**Qué es.** Una página web con la ficha de cada cliente de una empresa inventada, Ciclos Ejemplo: cómo contactarle, en qué sistemas tiene cuenta (tienda online, mostrador y el sistema de gestión) y qué ha comprado. Es un solo fichero que se abre con doble clic. Todos los datos son inventados.

**De dónde salen los datos.** Cada noche, cada sistema deja una extracción: una lista de personas, una de cuentas, una de ventas y un resumen de cuánto dice cada sistema que vendió (los "totales de control"). En este proyecto esas extracciones las fabrica un generador, siempre iguales, para tres noches de ejemplo.

**Qué pasa cada noche.** Un programa hace cuatro cosas en orden:

1. **Carga** los ficheros de esa noche en una base de datos local.
2. **Comprueba** que los datos estén sanos: que no falte ningún fichero ni columna, que nadie esté repetido, que cada venta y cada cuenta sean de alguien que existe, que las ventas sumen lo mismo que dicen los sistemas, que la extracción sea reciente y que no hayan desaparecido clientes de golpe.
3. **Construye** la página, con el correo, el teléfono y el documento tapados en parte (`a•••@correo.example`, `••• ••• 938`, `•••••324S`), y comprueba que no se haya colado ningún dato entero y que no pese demasiado.
4. **Decide.** Si todo está bien, pone la página nueva en lugar de la vieja de golpe, para que nadie vea nunca una página a medias, y lo apunta. Si algo falla, deja la página de ayer y apunta qué ha fallado.

**Por qué así.** Es mejor que el equipo vea datos de ayer correctos que datos de hoy equivocados. La página dice siempre de qué día son sus datos.

**Las tres noches de ejemplo.**

- **Noche 1:** todo bien. Se publica la página con 300 personas.
- **Noche 2:** llegan tres errores a propósito: una persona repetida, 12 ventas que no han llegado y una extracción de hace tres días. El programa los detecta los tres, dice cuántas ventas y cuántos euros faltan, y no publica. Sigue puesta la página de la noche 1.
- **Noche 3:** todo bien, con 20 clientes nuevos. Se publica la página con 320 personas.

**Cómo se sabe que funciona.** Unos tests comprueban cada pieza, y cada comprobación se prueba también con datos rotos a propósito para ver que de verdad salta. Al final de la demostración, un script compara todas las cifras con las esperadas y las escribe en [results.md](results.md).

**Cómo se usa la página.** Se escribe en el buscador un nombre, un identificador (`P00052`) o un correo completo, sin importar mayúsculas ni tildes, y se elige a la persona en la lista. Su ficha enseña contacto, cuentas, totales y sus 20 últimas ventas.
