# Proyecto de Data Science / IA

## Entrega 4 — Diseño del frontal y experiencia de usuario

| **Campo** | **Detalle** |
|---|---|
| Autor | David Naranjo Ramírez |
| Programa | Máster en Data Science e IA — Evolve Academy |
| Entrega | Entrega 4 — Diseño del frontal y experiencia de usuario |
| Fichero del repositorio | docs/entregas/04_diseno_frontal_ux.md |
| Repositorio | github.com/dnarram/evolve-data-science-project.git |
| Fecha | Diciembre de 2026 |
| Idea seleccionada | SiteForge |
| Decisión núcleo | Dado un protocolo (indicación y fase), qué centros españoles tienen experiencia demostrable en ensayos parecidos, y qué ensayos lo acreditan |
| Resultado | Mockup navegable de cinco pantallas, generado con las plantillas del producto y su salida real |
| Snapshot de datos | 2026-12-09T10:00:05 (fecha en que ClinicalTrials.gov procesó los datos) |

Esta entrega diseña cómo se usan los datos de la [Entrega 2](02_datos_y_preparacion.md) y el modelo de la [Entrega 3](03_machine_learning.md).

## 1. Utilidad y valor del producto

**A quién se dirige.** A quien prepara la selección de centros de un ensayo clínico de oncología: la persona responsable de viabilidad (*feasibility*), de puesta en marcha o de operaciones clínicas en un promotor pequeño o mediano, una empresa de investigación por contrato (CRO) de tamaño medio o un grupo académico. Suelen trabajar sin las plataformas comerciales que reúnen esta información.

**Su tarea.** Con un protocolo nuevo, esa persona debe proponer una lista de centros candidatos y defenderla ante su equipo. Hoy empieza por los centros que ya conoce y por cuestionarios que rellenan los propios centros. Comprobar en el registro público dónde se hizo antes un ensayo parecido es lento: cada hospital aparece escrito de decenas de formas, y hay que buscarlo nombre a nombre. Esta descripción procede de la experiencia del autor en operaciones de ensayos clínicos; no se han hecho entrevistas ni pruebas con usuarios.

**Qué resuelve.** SiteForge responde a una pregunta: dada una indicación oncológica y, si se quiere, una fase, qué centros españoles han participado en ensayos parecidos y cuáles son esos ensayos.

**Funciones esenciales del MVP.**
- Buscar por indicación y fase.
- Ver los centros con los ensayos que acreditan su experiencia, cada uno enlazado al registro.
- Abrir un centro y comprobar qué nombres del registro se le atribuyen.
- Descargar la lista.

**Qué podrá decidir.** A qué centros enviar primero el cuestionario de viabilidad, y con qué evidencia defender esa preselección: los ensayos concretos, que cualquiera puede abrir en el registro. También verá centros con experiencia que no conocía. El producto no decide por él: experiencia no es rendimiento, porque el registro no publica cuántos pacientes reclutó cada centro.

## 2. Flujo de usuario

**Un caso de uso.** Una responsable de viabilidad recibe un protocolo de cáncer de pulmón no microcítico. Escribe «Carcinoma, Non-Small-Cell Lung», ve 264 centros, abre el primero, revisa qué nombres reúne, descarta un nombre parecido que es otro hospital y descarga la lista para enviar los primeros cuestionarios.

El recorrido es uno solo, sin cuenta ni configuración:

1. **Entra.** Ve la pregunta que responde el producto, el buscador y las indicaciones frecuentes (figura 1).
2. **Elige** una indicación de la lista que aparece al escribir y, si quiere, una fase.
3. **Recibe** la tabla de centros: cuántos ensayos acreditan a cada uno, en qué años y cuáles (figura 2).
4. **Comprueba.** Abre un centro para ver esos ensayos y los nombres que reúne (figura 3), o abre un ensayo en ClinicalTrials.gov.
5. **Se lleva** la lista en CSV, con todos los ensayos de cada centro, para su informe.

```mermaid
flowchart LR
    A[Entrar] --> B[Elegir indicación y fase]
    A -. indicación frecuente .-> C
    B --> C[Tabla de centros]
    B -. término desconocido .-> B
    C -. sin resultados .-> B
    C --> D[Detalle de un centro]
    D -. volver .-> C
    C --> E[Ensayo en el registro]
    D --> E
    C --> F[Descargar CSV]
```

Si el término no existe o el filtro no deja resultados, la página dice qué hacer (apartado 4). La dirección de cada página incluirá la búsqueda, así que un resultado se podrá compartir.

![Pantalla de inicio](img/04_inicio.png)

*Figura 1. Inicio, antes de buscar.*

## 3. Diseño del frontal

El mockup no es un dibujo: lo generan las plantillas del producto con su salida real, guardada como [páginas navegables](../mockup/index.html). Es una maqueta estática: solo está enlazado el recorrido del ejemplo, que no eligió el autor, sino una regla fijada de antemano: la indicación que más ensayos llevan como diagnóstico propio y el primer centro de su tabla.

![Pantalla principal](img/04_pantalla_principal.png)

*Figura 2. Pantalla principal: centros con experiencia en «Carcinoma, Non-Small-Cell Lung». Se muestran los diez primeros de 264.*

De arriba abajo, la pantalla principal contiene:

- **La pregunta y el buscador**: la indicación, con sugerencias al escribir, y la fase.
- **Tres cautelas siempre visibles**, cada una enlazada a su explicación, más abajo en la página.
- **El resumen.** Los 264 centros figuran en 279 de los 459 ensayos de la indicación; los demás no tienen ningún centro con nombre identificable. Avisa de que el orden no es una clasificación.
- **La tabla.** Cada fila es un centro: su nombre más frecuente en el registro, de cuántas formas se escribe y sus marcas de incertidumbre; el número de ensayos, con una barra; los años de inicio, y los tres ensayos más recientes enlazados al registro, con un enlace a los demás.
- **El pie**: la fuente y su fecha.

![Detalle de un centro](img/04_detalle_de_centro.png)

*Figura 3. Detalle, abierto desde la primera fila: las 170 formas de escribir Vall d'Hebron, sus 13 nombres parecidos sin sumar y los 127 ensayos de la indicación buscada. En todas las indicaciones suma 828.*

El detalle es donde se comprueba una fila: lista todos los ensayos que cuenta, con su título, fase, año de inicio y estado.

## 4. Experiencia de usuario

**El principio.** El usuario debe poder comprobar lo que ve y saber cuánto fiarse. Por eso la evidencia va en la propia fila y la duda se dice con palabras. Cada decisión de pantalla se tomó frente a una alternativa:

| Decisión | Alternativa descartada | Motivo |
|---|---|---|
| Indicación elegida entre los términos del registro, con sugerencias | Texto libre en español | Sin coincidencia exacta, parecería que no hay centros cuando sí los hay |
| Un filtro de fase; por defecto, todas | Varias casillas | La pregunta habitual es una fase; «todas» cubre el resto |
| Resultados en tabla | Tarjetas o mapa | Comparar cifras exige columnas; el registro da la ciudad, no la posición del hospital |
| Sin columna de puesto | Clasificación numerada | El puesto se leería como calidad del centro, y el modelo no da esa precisión |
| Tres ensayos enlazados por fila y un enlace a los demás | Evidencia tras un clic, o cientos de identificadores | Comprobar es el argumento del producto, y la fila debe poder leerse |
| Cautelas siempre visibles | Nota plegable | Una cautela que nadie abre no avisa |
| Un único gráfico: la barra de cada fila | Serie por años | Los datos infrarrepresentan los años recientes; parecería un declive |
| Incertidumbre con símbolo y palabras | Puntuación en color, u ocultar los dudosos | La puntuación no mide probabilidad; el color solo excluye a quien no lo distingue; ocultar quita evidencia |
| El detalle es una página propia | Panel superpuesto | Funciona el botón de volver y permite abrir dos centros a la vez |
| Después: descargar la lista | Listas guardadas y cuentas | La tarea termina en un informe hecho fuera; un CSV entra en él sin crear cuenta |

**Resultados inciertos.** Un «centro» es un grupo de nombres que el modelo considera el mismo hospital, y se equivoca de dos maneras. Cada una tiene su señal:

- **△ Puede incluir otro hospital.** Algunos nombres del centro se unieron con poca seguridad. La llevan 138 de los 921 centros. Invita a revisar los nombres; no es un veredicto. Medida con los datos de entrenamiento distingue poco: la precisión de las uniones es 0,987 dentro de los centros marcados y 0,995 fuera. En el ejemplo, cinco de los diez centros reúnen nombres de otros hospitales; los cinco llevan la marca, y también un sexto que no mezcla nada.
- **≈ Nombres parecidos sin sumar.** El modelo los encuentra parecidos, pero no los unió: son 478 pares de centros. Sus ensayos no se suman, así que la cifra de un centro puede quedarse corta: un solo nombre parecido a Vall d'Hebron tiene 36 ensayos de la indicación. De los pares de nombres de entrenamiento tras estos enlaces, 79 de 81 eran del mismo centro. También falla: entre los 13 de Vall d'Hebron hay dos nombres del Hospital Clínic de Barcelona y uno del General de Elche. Por eso decide el usuario.

Las diez filas del ejemplo llevan ≈, porque son los hospitales con más nombres; las distingue el número. Además, un nombre genérico («Facility 1») se marca con †, uno con el título de una persona no se muestra, y un ensayo retirado antes de reclutar se cuenta, pero se indica.

**Errores.** Un término desconocido conserva lo escrito, explica que los términos están en inglés y propone los más parecidos (figura 4). Una búsqueda sin resultados dice cuántos centros hay sin el filtro y ofrece quitarlo (figura 5).

![Indicación desconocida](img/04_indicacion_desconocida.png)

*Figura 4. Término desconocido.*

![Sin resultados](img/04_sin_resultados.png)

*Figura 5. Sin resultados con el filtro de fase.*

**Gráficos y controles.** El único gráfico es la barra de cada fila: deja ver de un vistazo cuánto cae la experiencia de un centro al siguiente, y el número va siempre escrito. Hay dos controles, un campo con sugerencias y una lista de fases, porque la pregunta solo tiene dos datos.

**Claridad y facilidad de uso.** El titular es la pregunta del usuario y la respuesta es la tabla. Hay una sola tipografía y dos colores con función: el cobre marca enlaces y avisos; el azul, la barra y el foco del teclado. Los controles son los del navegador: se manejan con el teclado y funcionan sin JavaScript. Una prueba automática comprueba que cada color de texto alcanza el contraste AA.

**Límites.**
- Las indicaciones están en inglés, y algunos términos del registro no son diagnósticos («Recurrence»).
- Los nombres se muestran como los escribe el registro, con sus erratas.
- Si un ensayo retirado debe contar como experiencia es una decisión pendiente.
- En pantallas estrechas la tabla se desplaza en horizontal.
- El diseño no se ha probado con usuarios.

## 5. Continuidad hacia el MVP final

**Se implementará para la presentación final.** El recorrido completo del apartado 2, con el detalle de cualquier centro y una página para los fallos del servicio, servido por una aplicación web en un contenedor. La aplicación usará las mismas plantillas que generan el mockup, ya cubiertas por pruebas.

**Mejoras futuras.** Buscar un centro por su nombre; elegir qué centros van a la descarga; sinónimos en español de las indicaciones; una tabla adaptada al móvil, y pruebas con usuarios.

**Conexión con los datos y el modelo.**

| Lo que se ve | De dónde sale |
|---|---|
| Indicaciones, ensayos, fases, fechas y estados | Tablas de la Entrega 2 |
| Qué nombres forman un centro | El clasificador de pares de la Entrega 3, sin cambios, y una agrupación nueva de sus enlaces |
| Marcas △ y ≈ | Las puntuaciones del clasificador: una unión por debajo de 0,60 es poco segura |

**Qué cambió desde la Entrega 3.** Aquella entrega concluyó que el sistema completo aún no bastaba para el MVP: la agrupación unía hospitales distintos en cadena y formaba un «centro» de 3.255 nombres, que un frontal no podía mostrar. Sin cambiar el clasificador, se compararon cuatro maneras de formar los centros y una regla eligió otra, usando solo las etiquetas de entrenamiento. La regla se fijó conociendo ya los resultados de la Entrega 3, así que no es un prerregistro. Revisada después sobre los datos de prueba ya vistos, lo que es un análisis posterior a la evaluación y no una segunda evaluación, une hospitales distintos mucho menos (precisión de extremo a extremo de 0,857, frente a 0,050), pero deja sin unir la mitad de los nombres del mismo hospital (exhaustividad de 0,495, frente a 0,974). Para el usuario, una cifra puede quedarse corta: por eso importa la señal ≈. El mayor centro reúne ahora 183 nombres.

---

- [Mockup navegable](../mockup/index.html): [resultados](../mockup/resultados.html), [detalle](../mockup/centro.html) y [descarga](../mockup/preseleccion.csv) de los diez centros mostrados
- [Registro de datos del mockup](../../reports/mockup_data.json)
- [Elección de la agrupación](../../reports/clustering_selection.md) y [análisis posterior a la evaluación](../../reports/er_post_evaluation.md)
- [Ficha del modelo](../model_card.md)
- [Decisiones de diseño (ADR)](../plan/decisions.md): ADR-013 (alcance y agrupación) y ADR-018 (reglas del frontal)
