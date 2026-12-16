<div class="cover" markdown="1">

# SiteForge: centros de ensayos clínicos con experiencia demostrable, a partir del registro público ClinicalTrials.gov

**Trabajo Fin de Máster**

Máster en Data Science e Inteligencia Artificial — Evolve Academy

**Autor:** David Naranjo Ramírez

Diciembre de 2026

Repositorio: <https://github.com/dnarram/evolve-data-science-project>

</div>

## Resumen

Antes de empezar un ensayo clínico hay que decidir en qué hospitales se hará. Quien prepara esa lista en un promotor pequeño o en un grupo académico suele partir de los centros que ya conoce y de cuestionarios que rellenan los propios centros. El registro público ClinicalTrials.gov dice dónde se hizo cada ensayo, pero no identifica los hospitales: cada promotor escribe el nombre a su manera, y un mismo centro aparece con decenas de grafías.

Este trabajo construye SiteForge, un producto que responde a una pregunta: dada una indicación oncológica y, si se quiere, una fase, qué centros españoles han participado en ensayos parecidos y qué ensayos lo acreditan. Sobre una cohorte de 3.185 ensayos, un clasificador de pares de nombres, entrenado con nombres etiquetados a partir de una propuesta asistida que el autor revisó y aceptó, decide qué grafías designan el mismo centro, y una agrupación por enlace promedio forma los centros.

El clasificador se evaluó una sola vez sobre centros que no había visto. Su F1 fue de 0,723, frente a 0,628 de la mejor línea base sin entrenamiento, y la superó en los estratos de nombres poco frecuentes con intervalos que excluyen el cero. El sistema completo, en cambio, falló en su primera versión: la agrupación encadenaba hospitales distintos, con una precisión de extremo a extremo de 0,050. Una segunda agrupación, elegida con una regla escrita y solo con las etiquetas de entrenamiento, alcanza una precisión de 0,857 y una exhaustividad de 0,495 sobre los datos de prueba ya vistos; son cifras con intervalos anchos, que se presentan como análisis posterior y no como evaluación. El producto resuelve 2.810 nombres en 921 centros y señala su incertidumbre en cada fila.

El resultado es una aplicación web en un contenedor, reproducible desde el repositorio: cada cifra procede de un fichero versionado y cada paso se compara con él. El trabajo documenta también lo que no consigue: mide experiencia, no rendimiento; tiene un solo anotador; y nadie ha usado todavía el producto.

**Palabras clave:** ensayos clínicos, selección de centros, resolución de entidades, enlace de registros, ClinicalTrials.gov, MLOps, reproducibilidad.

## Abstract

Before a clinical trial starts, someone has to decide in which hospitals it will run. In a small sponsor or an academic group, that list usually starts from the sites already known and from questionnaires the sites fill in themselves. The public registry ClinicalTrials.gov says where each trial ran, but it does not identify hospitals: each sponsor writes the name its own way, and one site appears under dozens of spellings.

This thesis builds SiteForge, a product that answers one question: given an oncology indication and, optionally, a phase, which Spanish sites have taken part in similar trials, and which trials prove it. On a cohort of 3,185 trials, a classifier of pairs of names, trained on names labelled from an assisted proposal that the author reviewed and accepted, decides which spellings refer to the same site, and an average-linkage clustering forms the sites.

The classifier was evaluated once, on sites it had not seen. Its F1 was 0.723, against 0.628 for the best untrained baseline, and it beat that baseline in the strata of infrequent names with intervals that exclude zero. The whole system, however, failed in its first version: the clustering chained different hospitals together, with an end-to-end precision of 0.050. A second clustering, chosen by a written rule and with the training labels alone, reaches a precision of 0.857 and a recall of 0.495 on test data already seen; these figures have wide intervals, and are presented as a post-evaluation analysis and not as an evaluation. The product resolves 2,810 names into 921 sites and flags its uncertainty on every row.

The result is a web application in a container, reproducible from the repository: every figure comes from a versioned file, and every step is compared with it. The thesis also documents what it does not achieve: it measures experience, not performance; it has a single annotator; and nobody has used the product yet.

**Keywords:** clinical trials, site selection, entity resolution, record linkage, ClinicalTrials.gov, MLOps, reproducibility.

## Índice

1. [Introducción](#1-introducción)
2. [Contexto y trabajos relacionados](#2-contexto-y-trabajos-relacionados)
3. [Datos](#3-datos)
4. [Método: identificar los centros](#4-método-identificar-los-centros)
5. [Evaluación y resultados](#5-evaluación-y-resultados)
6. [El producto](#6-el-producto)
7. [Ingeniería y MLOps](#7-ingeniería-y-mlops)
8. [Discusión](#8-discusión)
9. [Conclusiones y trabajo futuro](#9-conclusiones-y-trabajo-futuro)
10. [Referencias](#referencias)
11. [Anexos](#anexos)

## 1. Introducción

### 1.1 El problema

Un ensayo clínico se hace en hospitales, y elegirlos es una de las primeras decisiones de su puesta en marcha. Activar un centro tiene un coste fijo: el contrato, la aprobación del comité de ética, la formación del equipo, el envío de la medicación y la visita de inicio. Si el centro no recluta, ese coste se pierde y el calendario del estudio se retrasa. No es un caso raro: en un estudio sobre cerca de 16.000 centros de 151 ensayos, uno de cada diez no incluyó a ningún paciente (Getz, 2012).

Quien prepara esa selección, la persona responsable de viabilidad o de puesta en marcha, parte de dos fuentes. Una son los centros que su organización ya conoce. La otra son los cuestionarios de viabilidad, en los que cada centro estima cuántos pacientes podrá incluir. Esta descripción procede de la experiencia del autor, que ha trabajado en operaciones de ensayos clínicos; no se han hecho entrevistas ni pruebas con usuarios para este trabajo.

Existe una tercera fuente, pública y gratuita: el registro ClinicalTrials.gov, donde cada ensayo declara en qué centros se realiza. Con él se podría comprobar en qué hospitales se ha hecho antes un ensayo parecido. En la práctica es lento, porque el registro no tiene un identificador de centro. Cada promotor escribe el nombre a su manera, y el mismo hospital aparece como «Hospital Universitari Vall d'Hebron», «Hosp Univ Vall D Hebron» o «Vall d'Hebron Institute of Oncology». Sin unir esas grafías, la experiencia de un hospital queda repartida entre ellas y parece menor de lo que es.

### 1.2 La pregunta y el alcance

El trabajo empezó con un alcance mayor: predecir el reclutamiento de cada centro, clasificar los motivos por los que se paran los ensayos y optimizar una cartera de centros. La revisión de la propuesta inicial pidió una sola decisión como núcleo del producto, demostrada de forma sólida y medible y con un componente relevante de datos; el profesor añadió después que prefería un componente entrenado con etiquetas. El alcance se redujo entonces a una pregunta:

> Dado un protocolo, es decir, una indicación y una fase, ¿qué centros españoles tienen experiencia demostrable en ensayos parecidos, y qué ensayos lo acreditan?

Esa decisión se escribió cuando ya existía la extracción de los datos, y antes de preparar las tablas, de anotar ningún nombre y de construir el modelo y el producto.

Dos hechos de los datos refuerzan el recorte. El registro publica el reclutamiento por ensayo, no por centro, así que el rendimiento de un centro no se puede medir con él. Y el obstáculo real, identificar los centros, es un problema de datos con etiquetas que se pueden crear a mano y con un resultado que se puede medir.

Quedan fuera, como trabajo futuro, la predicción del reclutamiento, la clasificación de los ensayos parados y la optimización de la cartera. La cohorte se limita a un área, la oncología, y a un país, España, para que una persona pueda comprobar a mano la identidad de los centros.

### 1.3 Objetivos

El objetivo general es construir un producto mínimo viable que responda a esa pregunta con datos públicos, y demostrar con medidas hasta dónde responde bien. Se concreta en cinco objetivos:

1. **Datos.** Extraer del registro una cohorte reproducible y preparar las tablas que necesita la pregunta, sin solicitar datos de personas.
2. **Modelo.** Entrenar un clasificador que decida si dos nombres del registro designan el mismo centro, y evaluarlo una sola vez, sobre centros no vistos, contra líneas base sin entrenamiento y con un criterio de éxito fijado de antemano.
3. **Sistema.** Convertir las decisiones sobre pares en centros, y medir el resultado de extremo a extremo.
4. **Producto.** Diseñar y construir una aplicación que muestre los centros con la evidencia que acredita cada cifra y con su incertidumbre.
5. **Ingeniería.** Dejar todo reproducible: cada cifra, en un fichero versionado; cada paso, comparado con ese fichero; y el producto, empaquetado y con pruebas automáticas.

El capítulo 9 vuelve sobre los cinco y dice hasta dónde se cumple cada uno.

### 1.4 Contribuciones

- Una cohorte de 3.185 ensayos con sus 21.511 filas de centro, extraída de la API oficial y fijada por una huella de su contenido.
- Una anotación de 476 nombres de centro, estratificada por frecuencia, hecha a partir de una propuesta asistida, con una nota por nombre, que el autor revisó y aceptó, con su reparto por centro entre entrenamiento y prueba.
- Un clasificador de pares que supera a las líneas base informativas en una evaluación única, con intervalos calculados por remuestreo de centros.
- La medida de un fallo y de su corrección: una agrupación que encadenaba hospitales, y una segunda, elegida con una regla escrita, que no lo hace.
- Una aplicación web, con una API, que señala su incertidumbre y se construye sola desde el repositorio.
- Un método de trabajo, descrito en la sección 1.5, en el que las reglas de decisión se escriben antes de medir y las cifras de los documentos se contrastan automáticamente con los ficheros de los que proceden.

### 1.5 Método de trabajo

El proyecto se organizó en fases cortas, cada una con un documento que fija sus tareas, sus decisiones cerradas y sus criterios de aceptación, expresados como comandos que se pueden ejecutar. Las decisiones de diseño se anotaron en un cuaderno de decisiones, con su fecha, su motivo y sus enmiendas; cuando una decisión cambió, se enmendó por escrito antes de cambiar el código.

Tres reglas gobernaron el trabajo con datos y modelos:

- **La regla antes que la medida.** El criterio de éxito, la regla para elegir el modelo y la regla para elegir la agrupación se escribieron antes de calcular lo que debían decidir.
- **Los resultados no se sobrescriben.** Cada selección, entrenamiento o evaluación se guarda en un fichero versionado. Una ejecución posterior compara lo que calcula con ese fichero y se detiene si difiere; solo una versión posterior puede volver a escribirlo, en un cambio propio que dice por qué.
- **El conjunto de prueba no ajusta nada.** Se evaluó una vez, y lo que se calculó después sobre él se guarda aparte y se rotula como análisis posterior.

El anexo D resume el calendario, las tecnologías elegidas y sus motivos.

### 1.6 Estructura del documento

El capítulo 2 sitúa el problema y repasa los trabajos en que se apoya. El capítulo 3 describe los datos. El capítulo 4 especifica el método para identificar los centros, y el 5, su evaluación y sus resultados. El capítulo 6 presenta el producto, y el 7, la ingeniería que lo hace reproducible. El capítulo 8 discute los resultados, sus límites y su validez. El capítulo 9 recoge las conclusiones y el trabajo futuro. El anexo C es un glosario con los términos y las siglas.

## 2. Contexto y trabajos relacionados

### 2.1 La selección de centros

La selección de centros forma parte del estudio de viabilidad de un ensayo. La iniciativa CTTI propone planificar el reclutamiento desde el diseño del protocolo, y trata la viabilidad y la selección de centros como una de sus tres áreas, junto al diseño del ensayo y la comunicación (Huang et al., 2018). Los datos de rendimiento que maneja la industria confirman que la elección importa, como muestra la cifra de Getz (2012) citada en la introducción.

Este trabajo no mide ese rendimiento. El registro público no lo publica por centro, y una herramienta que lo aparentase engañaría a quien la usa. Lo que sí ofrece el registro es la experiencia: en qué ensayos ha participado un centro. Es una señal más débil, pero comprobable, y es la que se propone como punto de partida de la preselección.

Existen plataformas comerciales que reúnen información sobre centros para los promotores que pueden pagarlas. Hasta donde el autor ha podido comprobar, no publican ni su método para identificar centros ni una evaluación de sus errores, así que no sirven de referencia medible. El producto de este trabajo se dirige a quien no tiene acceso a ellas.

### 2.2 El registro y otras fuentes

ClinicalTrials.gov es el registro de estudios clínicos de la Biblioteca Nacional de Medicina de Estados Unidos. Zarin et al. (2011) describen su base de resultados y advierten de que su utilidad depende de que quienes registran los estudios aporten datos exactos e informativos. Esa advertencia vale para los nombres de centro, que son texto libre.

La base AACT es una copia relacional del registro, creada para facilitar su análisis agregado (Tasneem et al., 2012). Existen además registros europeos y uno español. Este trabajo usa solo ClinicalTrials.gov, por su API abierta y documentada; no ha evaluado los otros como fuente, y combinarlos es una ampliación natural.

Otra vía para identificar centros sería enlazar cada nombre con un catálogo que ya asigne identificadores a las organizaciones. Se descartó como método principal por dos motivos. El catálogo oficial de hospitales españoles solo recoge hospitales con camas, no los institutos de investigación que aparecen en el registro. Y enlazar un texto libre con un catálogo es, de nuevo, un problema de resolución de entidades, con la misma necesidad de etiquetas para medirlo.

### 2.3 Resolución de entidades

Decidir qué fichas de una base de datos designan la misma entidad se conoce como enlace de registros (*record linkage*) o resolución de entidades. Su formulación clásica es la de Fellegi y Sunter (1969), que comparan las fichas por pares y deciden con una razón de verosimilitud. Christen (2012) ordena el proceso en pasos: limpiar y normalizar, seleccionar qué pares comparar, comparar, clasificar y evaluar. Binette y Steorts (2022) repasan el campo y subrayan un punto que aquí resultó decisivo: las decisiones sobre pares no forman por sí solas entidades coherentes, y el paso de los pares a los grupos es un problema propio.

**Comparar nombres.** Las medidas de similitud de cadenas tienen una larga tradición en este campo; Winkler (1990) extendió la de Jaro premiando los comienzos comunes. Este trabajo usa tres: una de palabras, la de Jaro-Winkler y una de trigramas de caracteres.

**Elegir qué comparar.** Comparar todos los pares es inviable en cuanto los nombres son miles. El bloqueo (*blocking*) restringe las comparaciones a los pares con más probabilidad de coincidir (Papadakis et al., 2020), y su coste es que un par que nunca se propone nunca se une.

**Clasificar.** Köpcke et al. (2010) compararon métodos con y sin aprendizaje sobre problemas reales y encontraron diferencias notables de calidad. Por eso aquí el modelo entrenado se mide contra líneas base sin entrenamiento que usan las mismas similitudes: si no las supera, entrenar no aporta nada. Existen también métodos que aprenden la representación de los textos con redes profundas. No se probaron: exigen más pares etiquetados de los que este trabajo tiene, que son 701 positivos en entrenamiento, y con tan pocos centros la variación entre repartos ya domina la comparación entre dos modelos sencillos.

**Evaluar.** En este problema casi todos los pares son de entidades distintas, así que la exactitud no informa. Se usan la precisión, la exhaustividad y su media armónica, el F1. Hand y Christen (2018) advierten de que el F1 pondera precisión y exhaustividad de una forma que depende del método evaluado; por eso la tabla principal de resultados da las dos junto al F1.

**Agrupar.** Para pasar de pares a grupos, lo más simple es unir todo lo que esté conectado, que equivale al enlace simple. Su defecto es el encadenamiento: basta una cadena de enlaces para unir elementos muy distintos. El enlace promedio (*average linkage*), que exige que los grupos se parezcan en conjunto, lo atenúa (Hastie et al., 2009). La primera versión de este sistema sufrió ese defecto y la segunda lo corrige.

### 2.4 Fuga de información e incertidumbre en la evaluación

Dos precauciones recorren el trabajo. La primera es la fuga de información: usar al entrenar algo que no estará disponible al usar el modelo (Kaufman et al., 2012). Aquí la fuga más probable es que las grafías de un mismo hospital caigan a ambos lados del reparto, y se evita repartiendo por centro, no por par. La segunda es la incertidumbre: los pares de un mismo centro no son independientes, así que los intervalos se calculan remuestreando centros enteros, con el método *bootstrap* (Efron y Tibshirani, 1993).

### 2.5 Ingeniería de sistemas con aprendizaje automático

Sculley et al. (2015) mostraron que, en un sistema con aprendizaje automático, el modelo es una parte pequeña y el coste de mantenimiento está en lo que lo rodea: los datos, la configuración y las dependencias. Kreuzberger et al. (2023) reúnen los principios de lo que se llama MLOps, entre ellos la reproducibilidad, el versionado de datos, código y modelos, y la monitorización. Este trabajo adopta esos principios a su escala, con herramientas habituales: scikit-learn (Pedregosa et al., 2011) para el modelo y MLflow (Zaharia et al., 2018) para el seguimiento de los experimentos. La documentación del modelo sigue la propuesta de las fichas de modelo (Mitchell et al., 2019).

Para vigilar si los datos cambian se usa el índice de estabilidad de la población. Sus umbrales habituales, 0,10 y 0,25, son convenciones sin una tasa de error asociada (Yurdakul y Naranjo, 2020), y como tales se tratan.

### 2.6 Posición de este trabajo

| Enfoque | Qué necesita | En este trabajo |
|---|---|---|
| Reglas y normalización deterministas | Conocimiento del dominio | Adoptado como primer paso y como línea base |
| Similitudes de cadenas con un umbral fijo | Elegir el umbral | Adoptado como línea base |
| Clasificador supervisado sobre similitudes | Cientos de pares etiquetados | Adoptado: es el modelo |
| Emparejamiento con redes profundas | Miles de pares etiquetados | No probado: faltan etiquetas |
| Enlace con un catálogo de organizaciones | Un catálogo que cubra hospitales e institutos | Descartado como método; el catálogo de hospitales sirvió de ayuda al anotar |
| Agrupación por componentes conectados | Nada más | Probada en la versión 1; encadena |
| Agrupación por enlace promedio | Las puntuaciones de los pares | Adoptada en la versión 2 |

*Tabla 1. Enfoques posibles y lugar que ocupan en este trabajo.*

No se ha encontrado un trabajo publicado y abierto que resuelva los nombres de los centros de un país en ClinicalTrials.gov y mida el resultado con etiquetas. La búsqueda no fue sistemática: se limitó a consultas sobre el tema en buscadores académicos. Ese es el hueco que aborda este proyecto, a pequeña escala.

## 3. Datos

### 3.1 La fuente

La fuente es la API oficial de ClinicalTrials.gov, en su versión 2. Es pública, no exige cuenta ni clave y se actualiza a diario. El proyecto empezó con AACT, su copia relacional, y la sustituyó por la API en diciembre de 2026 por un problema de acceso a su servicio alojado; la API ofrece los mismos datos sin cuenta. Los datos de este trabajo son los que el registro había procesado el 9 de diciembre de 2026.

Hay dos fuentes auxiliares. El Catálogo Nacional de Hospitales, del Ministerio de Sanidad, se consultó al anotar, y su fichero no se versiona. La anotación, que describe la sección 4.3, es un dato propio del proyecto.

### 3.2 La cohorte

La cohorte son los ensayos intervencionistas de oncología con algún centro en España, iniciados a partir de 2010, con reclutamiento real comunicado y fecha de fin. «Oncología» es aquí lo que el registro indexa bajo el árbol *Neoplasms* del vocabulario MeSH, el tesauro médico con que el registro clasifica las enfermedades; incluye también unos pocos tumores benignos.

La búsqueda de la API trabaja por palabras, así que solo se usa para traer un conjunto amplio: los ensayos que coinciden con la condición y el país. Todos los filtros, incluidos esos dos, se aplican después en el código de forma exacta.

| Paso | Ensayos |
|---|---|
| Oncología con algún centro en España | 6.046 |
| Intervencionistas | 5.361 |
| Con reclutamiento real | 3.885 |
| Iniciados desde 2010 | 3.186 |
| Con fecha de fin | 3.185 |

*Tabla 2. De la búsqueda a la cohorte.*

Exigir reclutamiento real deja fuera los ensayos que aún no lo han comunicado, que son sobre todo los recientes. Es un sesgo conocido de la cohorte: la experiencia reciente está infrarrepresentada.

Cada extracción queda fijada por un **manifiesto**: un fichero versionado con la fecha en que el registro procesó los datos, la búsqueda, los filtros, los recuentos y una **huella** del contenido, que cambia si cambia un solo dato. El extracto en sí no se versiona, porque los datos del registro no se redistribuyen en el repositorio salvo una muestra pequeña. Para que cualquiera reproduzca las cifras, el extracto congelado se adjunta a una versión publicada del repositorio, y una muestra de 25 ensayos, versionada, permite ejecutar todo el flujo sin red.

### 3.3 Condiciones de uso y datos personales

Los datos del registro son abiertos. Sus condiciones de uso piden, al redistribuirlos, citar la fuente, indicar la fecha en que se procesaron, describir las modificaciones y no reclamar derechos sobre ellos (ClinicalTrials.gov, 2023). La aplicación cita la fuente y la fecha en sus páginas, y los informes de datos del repositorio también. El proyecto modifica solo por selección, sin cambiar ningún valor, y aplica su licencia únicamente al código.

El registro contiene nombres, teléfonos y correos de contactos e investigadores. El producto trabaja con instituciones, así que esos datos **no se solicitan**: la extracción pide una lista cerrada de campos, y una prueba automática falla si aparece un campo de persona. Queda un caso límite. En 187 filas, que corresponden a 107 nombres, el nombre del centro lleva el título de un médico, casi siempre porque así se llama el hospital o la consulta. Esos nombres se conservan como los publica el registro, no se cruzan con ninguna otra fuente y no se muestran en las páginas, en la API ni en los logs de la aplicación.

### 3.4 Del dato bruto al dato utilizable

Los datos pasan por tres capas, que el proyecto llama Bronze, Silver y Gold, cada una con una regla clara sobre lo que puede cambiar:

| Capa | Qué contiene | Regla |
|---|---|---|
| Bronze | Las fichas de los ensayos de la cohorte tal como las devuelve la API | Nada se toca |
| Silver | Tres tablas con tipos: ensayos, filas de centro y términos MeSH | Cambian los tipos, nunca los valores; las filas se marcan, no se descartan |
| Gold | Las tablas que consume el modelado: nombres de centro, pares anotados, participaciones y términos | Aquí se normalizan los nombres y se fusionan las repeticiones |

*Tabla 3. Las tres capas de datos.*

Cada tabla tiene un **contrato**: la lista de sus columnas, sus tipos y sus valores admitidos. Si una tabla lo incumple, el flujo se detiene. La unidad de observación es la participación de un centro en un ensayo: la cohorte tiene 21.511 filas de centro y 40.521 filas de término MeSH por ensayo.

### 3.5 La calidad de los nombres

El análisis exploratorio midió los problemas antes de decidir qué hacer con cada uno:

| Problema | Regla | Efecto medido |
|---|---|---|
| Nombre de centro vacío | La fila se conserva, marcada | 1.007 filas (4,7 %) |
| Rótulo del promotor en lugar del nombre, como «Research Site» | Marcada con una lista cerrada de patrones; nunca se empareja | 5.323 filas (24,7 %) en 887 ensayos |
| Región casi siempre vacía | No se imputa | Falta en el 77,2 % de las filas |
| Un nombre repetido dentro de un ensayo | Cuenta una vez | 78 filas |
| Ciudad y coordenadas poco fiables | Se miden, no se corrigen, y nunca prueban la identidad | Un solo punto de Madrid reúne 5.400 filas y 1.457 nombres |

*Tabla 4. Problemas de calidad de las filas de centro.*

La última fila merece una explicación. Las coordenadas del registro no señalan el edificio del hospital, sino el centro del municipio, de modo que todos los hospitales de Madrid comparten un mismo punto. Y el campo de ciudad contiene erratas y errores. Por eso la posición nunca se usa como prueba de que dos nombres sean el mismo centro.

De las 21.511 filas, 15.181 tienen un nombre identificable: el 70,6 %. Es la **cobertura** del producto, y se declara en sus páginas, porque un ensayo cuyos centros no tienen nombre identificable no puede acreditar la experiencia de ninguno. La cobertura es además un techo: la lista de patrones no detecta todos los rótulos de promotor, como mide la sección 5.3.

La cadena de recuentos que lleva de las filas a los centros es esta:

| Paso | Cuántos |
|---|---|
| Filas de centro de la cohorte | 21.511 |
| Filas con un nombre identificable | 15.181 |
| Participaciones, al contar una vez cada nombre repetido en un ensayo | 15.103 |
| Nombres distintos, tal como se escribieron | 4.843 |
| Nombres distintos tras normalizar | 2.810 |
| Centros resueltos | 921 |

*Tabla 5. De las filas de centro a los centros. Los nombres son solo los identificables; con los rótulos de promotor, las grafías distintas son 5.735.*

### 3.6 Qué cuenta como experiencia

La experiencia de un centro en una indicación son los ensayos en que ha participado y que llevan esa indicación. Tres reglas la definen:

- **Indicación.** Un ensayo cuenta para un término MeSH si lo lleva como propio o como antecesor en el árbol. Un ensayo de un subtipo de cáncer de pulmón cuenta también para el cáncer de pulmón.
- **Fase.** Un ensayo de fase 1 y 2 cuenta para las dos fases.
- **Ensayos retirados.** Un ensayo que el registro da por retirado se canceló antes de incluir a nadie, así que no acredita la experiencia de ningún centro. La regla lee el estado que publica el registro, no el número de pacientes: un ensayo terminado antes de tiempo sí reclutó, y se sigue contando.

La tercera regla se adoptó tarde, después de diseñar las pantallas, y la sección 5.8 mide su efecto.

## 4. Método: identificar los centros

### 4.1 Planteamiento

El problema se plantea como una clasificación binaria de pares: dados dos nombres del registro, ¿designan el mismo centro? Después, una regla que no se aprende agrupa los pares en centros. El proceso tiene cinco pasos: los cuatro primeros son los de la literatura (Christen, 2012), y el quinto, agrupar, es el que aquí resultó decisivo.

1. **Normalizar** cada nombre.
2. **Bloquear**: elegir qué pares de nombres se comparan.
3. **Comparar**: calcular tres similitudes para cada par.
4. **Clasificar**: puntuar cada par y decidir.
5. **Agrupar** los pares en centros.

A lo largo del capítulo, **nombre** es el texto con que un ensayo designa un centro, **grafía** es cada forma distinta de escribirlo y **centro** es la entidad: el hospital con sus institutos.

### 4.2 Normalización

La normalización es determinista y no decide identidades: dos nombres que normalizan igual se tratan como el mismo, y todo lo demás queda para el clasificador. Aplica reglas que unifican los apóstrofos, quitan los códigos que añade el promotor, quitan el servicio o departamento añadido al nombre, pasan a minúsculas, pliegan los acentos y desarrollan las abreviaturas de las formas hospitalarias.

| Nombre de ejemplo | Tras normalizar |
|---|---|
| `Hosp. Univ. Vall d'Hebron; Servicio de Oncologia` | `hospital universitario vall d'hebron` |
| `Hospital Universitario 12 de Octubre ( Site 0401)` | `hospital universitario 12 de octubre` |
| `HOSPITAL UNIVERSITARIO LA PAZ - Oncology Dept.` | `hospital universitario la paz` |
| `C.H.U. de Santiago` | `complejo hospitalario universitario de santiago` |
| `Vall d’Hebron University Hospital` | `vall d'hebron university hospital` |

*Tabla 6. Ejemplos de normalización, con nombres construidos para ilustrar cada regla.*

La primera fila y la última muestran el límite de las reglas: los dos nombres designan el mismo hospital y siguen siendo distintos tras normalizar. Unirlos es trabajo del clasificador.

### 4.3 La anotación

Las etiquetas salen de una muestra de 476 nombres, sorteada una sola vez y estratificada por frecuencia, porque la mayoría de los nombres aparece muy pocas veces y una muestra al azar apenas los incluiría:

| Estrato | Apariciones del nombre | Nombres en la cohorte | Nombres en la muestra |
|---|---|---|---|
| Frecuente | 10 o más | 276 | 276 |
| Medio | De 2 a 9 | 1.332 | 100 |
| Cola | Una | 4.127 | 100 |

*Tabla 7. La muestra anotada, por estrato de frecuencia.*

Cada nombre recibió su centro a partir de una propuesta asistida, con una nota por nombre, que el autor revisó y aceptó; la anotación no se cronometró. El criterio de identidad es el campus: un hospital, sus institutos de investigación y su fundación son un solo centro, porque comparten investigadores y pacientes, que es lo que determina la experiencia. Dos nombres del mismo centro forman un par positivo; dos de centros distintos, uno negativo.

De los 476 nombres, 61 resultaron ser rótulos de promotor que no nombran ningún centro y 17 eran ambiguos: designan más de un centro. Los 398 restantes nombran 108 centros.

Un diccionario de campus, cuyas filas aprobó el autor una a una, recoge los institutos cuyo nombre no comparte ninguna palabra con el de su hospital. Ninguna similitud de nombres puede unir esos casos. El diccionario se aplica después de agrupar, para que el nombre de un campus no arrastre nombres ajenos durante la agrupación.

La anotación tiene dos límites que conviene declarar desde el principio. La revisó una sola persona, sin una segunda que permita medir el acuerdo. Y partió de una propuesta asistida: las etiquetas son las que el autor aceptó, y lo que la propuesta tuviera por parecido pudo pasar a ellas donde el autor no lo corrigió.

### 4.4 El reparto por centro

La anotación se reparte entre entrenamiento y prueba **por centro, no por par**: cada centro va entero a un lado. Así el modelo se mide con hospitales que no ha visto, que es lo que ocurrirá al usarlo, y se evita la fuga que describe la sección 2.4.

El reparto asigna el 40 % de los centros a entrenamiento y el 60 % a prueba, por sorteo estratificado y con semilla fija. La prueba recibe más centros porque el modelo es sencillo y lo escaso son los datos para evaluarlo. Hay una excepción deliberada: los centros con cuyos nombres se desarrollaron las reglas de normalización van siempre a entrenamiento, porque ya se habían mirado. Dos nombres usados en ese desarrollo pertenecen a centros que el sorteo llevó a prueba, y no entran en ningún par; por eso la tabla 8 cuenta dos nombres menos que esos 398.

| Conjunto | Centros | Nombres | Pares | Pares positivos |
|---|---|---|---|---|
| Entrenamiento | 44 | 166 | 13.695 | 701 |
| Prueba | 64 | 230 | 26.335 | 689 |

*Tabla 8. El reparto de la anotación.*

La muestra, las etiquetas, el reparto y el diccionario de campus se congelaron antes del primer ajuste. Sus huellas quedan guardadas con el modelo: un entrenamiento hecho con otros ficheros no reproduce el resultado guardado, y el programa se detiene sin escribir nada.

### 4.5 Bloqueo

Con 2.810 nombres normalizados hay casi cuatro millones de pares posibles. El bloqueo propone como candidatos solo los pares que comparten alguna **clave**. Cada nombre genera claves de tres familias:

- **Palabras.** Cada palabra significativa del nombre, sin las muy comunes como «hospital». Sobrevive a una ciudad mal escrita.
- **Prefijo y ciudad.** Las primeras cuatro letras de la palabra más larga, unidas a cada ciudad con que se registró el nombre.
- **Trigramas.** Los grupos de tres letras de cada palabra significativa. Sobreviven a una errata o a una grafía pegada.

Una clave compartida por demasiados nombres se descarta, porque generaría sola decenas de miles de pares sin información. El resultado son 782.683 pares candidatos.

La ciudad interviene aquí, y solo aquí: como pista para proponer pares, nunca como prueba de identidad. El clasificador no usa ninguna variable geográfica.

### 4.6 Similitudes

El modelo recibe tres similitudes entre los dos nombres normalizados, todas entre 0 y 1, calculadas con la biblioteca RapidFuzz:

- **De palabras** (`token_set`). Compara los conjuntos de palabras de los dos nombres: las que comparten y las que le sobran a cada uno, sin importar el orden ni las repeticiones.
- **De Jaro-Winkler**. Cuenta los caracteres comunes y sus transposiciones, y premia que los dos nombres empiecen igual.
- **De trigramas** (`char_trigram`). El coseno entre los perfiles de grupos de tres letras de los dos nombres.

Cada una capta un tipo de variación: el orden de las palabras, las erratas y las abreviaturas.

### 4.7 Modelos y líneas base

Se compararon tres líneas base sin entrenamiento y dos familias de modelos, todas sobre los mismos pares:

- **B1**: los dos nombres son iguales tal como se registraron.
- **B2**: son iguales tras normalizar.
- **B3**: la media de las tres similitudes alcanza 0,85, un umbral fijado antes de anotar.
- **Regresión logística**: lineal e interpretable.
- **Árboles potenciados por gradiente** (*gradient boosting*): captan relaciones no lineales.

Cada línea base aísla una pieza: el registro tal cual, la normalización y las similitudes sin aprendizaje. B1 vale cero por construcción, porque cada par anotado une dos nombres distintos; se mantiene como referencia, pero las comparaciones informativas son las de B2 y B3.

La regresión logística estima la probabilidad de que un par sea del mismo centro como

`p = σ(β₀ + β₁·palabras + β₂·jaro_winkler + β₃·trigramas)`

donde σ es la función logística. El par se une si `p` alcanza un umbral de decisión.

Los dos modelos usan su configuración por defecto, los árboles sin parada temprana, y no se buscan hiperparámetros: con 701 pares positivos, una búsqueda ajustaría el ruido.

**Validación cruzada.** Tiene cinco pliegues, formados también por centro, dentro del conjunto de entrenamiento. Como los pliegues se forman por centro, solo pueden validarse los pares cuyos dos nombres caen en el mismo pliegue: 2.992 de los 13.695, entre ellos los 701 positivos. Para compensar los negativos que así se pierden, cada par negativo se pondera por 5,5, lo que recupera aproximadamente la proporción de clases del entrenamiento. Las predicciones que cada modelo hace sobre el pliegue que no vio al ajustarse se llaman aquí **fuera de pliegue** (*out of fold*).

**Umbral.** El umbral de decisión de cada modelo es el que maximiza su F1 fuera de pliegue, sobre una rejilla de valores.

### 4.8 Reglas escritas antes de medir

Tres reglas se fijaron por escrito antes de ajustar ningún modelo, para que el resultado no pudiera elegir la regla:

- **Elección de familia.** Los árboles solo ganan si su F1 supera al de la logística en más de lo que esta varía entre pliegues. Ante la duda, gana el modelo más sencillo.
- **Criterio de éxito.** El clasificador debe superar a las tres líneas base en F1 en los estratos medio y de cola, con un intervalo de la diferencia que excluya el cero. Son los estratos que importan: la mayoría de los nombres es poco frecuente.
- **Una sola evaluación.** El conjunto de prueba se evalúa una vez. Cualquier ejecución posterior debe declararse, con su motivo.

### 4.9 De los pares a los centros

El último paso convierte los pares puntuados en centros. Hubo dos versiones.

**Versión 1.** Se unían todos los nombres conectados por algún par que alcanzase el umbral de decisión: un enlace simple. Para frenar las cadenas tenía una **guarda**: un enlace con puntuación inferior a un **umbral estricto** no podía unir dos grupos de diez nombres o más. El umbral estricto es la puntuación mínima a partir de la cual, fuera de pliegue, al menos el 95 % de los pares son del mismo centro.

**Versión 2.** Tras ver que la versión 1 encadenaba hospitales distintos, se compararon cuatro maneras de formar los centros, de la más sencilla a la más elaborada:

- **B2**: el nombre normalizado, sin agrupar nada.
- **C0**: la agrupación de la versión 1.
- **C1**: como C0, pero un enlace débil nunca une un grupo de diez nombres o más con otro, sea cual sea el tamaño de este.
- **C2**: enlace promedio sobre los pares candidatos puntuados.

El enlace promedio funciona así. Al principio cada nombre es un grupo. En cada paso se calcula, para cada pareja de grupos, la media de las puntuaciones de los pares candidatos que hay entre ellos, y se fusiona la pareja con la media más alta. El proceso termina cuando ninguna media alcanza el umbral de decisión. Un par que el bloqueo nunca propuso no tiene puntuación y no cuenta, ni a favor ni en contra. La diferencia con el enlace simple es que un solo par parecido ya no basta: los dos grupos deben parecerse en promedio. Al terminar se aplica el diccionario de campus.

La regla de elección también se escribió antes de medir las candidatas. Usa solo las etiquetas de entrenamiento. Una candidata es elegible si su precisión de extremo a extremo no cae más de 0,05 por debajo de la de B2, cuya precisión medida es 1,000; es decir, la agrupación no puede añadir muchas uniones falsas a las que ya comete el clasificador. Entre las elegibles gana la de mayor F1, y en caso de empate, la más sencilla.

Esta regla tiene una debilidad que se declara: se fijó conociendo ya los resultados de la versión 1 sobre los datos de prueba. No es, por tanto, un prerregistro.

### 4.10 Las señales de incertidumbre

Un centro resuelto es un grupo de nombres que el sistema trata como un hospital, y puede equivocarse de dos maneras. Cada una tiene su **señal**, definida con el umbral estricto y fijada antes de medir:

- **Posible mezcla.** Si los nombres de un centro, unidos solo por enlaces que alcanzan el umbral estricto, forman más de un grupo, el centro puede incluir más de un hospital.
- **Variantes sin unir.** Si dos centros distintos están conectados por algún par de nombres que alcanza el umbral estricto y que la agrupación no fusionó, uno puede ser una grafía del otro, y su experiencia no se ha sumado.

En la aplicación, cada señal se muestra con una **marca** junto al centro.

## 5. Evaluación y resultados

### 5.1 Selección del modelo

La selección se hizo con la validación cruzada de la sección 4.7, dentro del conjunto de entrenamiento.

| Sistema | Precisión | Exhaustividad | F1 | Umbral |
|---|---|---|---|---|
| B1 | — | 0,000 | 0,000 | — |
| B2 | 1,000 | 0,174 | 0,296 | — |
| B3 | 0,932 | 0,643 | 0,761 | 0,85, fijo |
| **Regresión logística** | 0,950 | 0,750 | **0,839** | 0,35 |
| Árboles potenciados | 0,958 | 0,722 | 0,823 | 0,80 |

*Tabla 9. Resultados fuera de pliegue, en el conjunto de entrenamiento.*

Los árboles quedan 0,015 por debajo de la logística. El F1 de la logística va de 0,699 a 0,939 según el pliegue, una variación de 0,240, y la regla elige la regresión logística. Esa variación es en sí un resultado: con tan pocos centros, el F1 depende mucho de cuáles caen en cada pliegue.

La regla tiene un defecto que se vio al aplicarla. Con una variación de 0,240, los árboles habrían necesitado un F1 superior a 1 para ganar: la regla no podía elegirlos. La elección se sostiene por otra vía, porque los árboles tampoco superan a la logística en ningún pliegue ni en ningún estrato, pero una regla futura debe poder elegir cualquiera de las dos familias.

![F1 fuera de pliegue según el umbral](img/03_f1_por_umbral.png)

*Figura 1. F1 fuera de pliegue frente al umbral de decisión, para cada familia, con el umbral elegido.*

**Los coeficientes.** El ajuste final, sobre todos los pares de entrenamiento, da estos coeficientes:

| Término | Coeficiente |
|---|---|
| Constante | −7,286 |
| Similitud de palabras | 7,734 |
| Similitud de Jaro-Winkler | −7,942 |
| Similitud de trigramas | 8,877 |

*Tabla 10. Coeficientes de la regresión logística.*

El coeficiente de Jaro-Winkler es negativo, y lo es en los cinco pliegues. No significa que parecerse reste: las tres similitudes están correlacionadas, y el modelo usa esta para corregir a las otras dos. Una lectura plausible es que dos nombres con el mismo comienzo, como dos «Hospital Universitario» distintos, tienen un Jaro-Winkler alto sin ser el mismo centro. La variable se conserva, y el modelo se juzga por lo que predice.

**La puntuación no es una probabilidad calibrada.** La figura 1 muestra el umbral elegido, 0,35. Fuera de pliegue, de los pares con puntuación entre 0,3 y 0,4 son del mismo centro el 0,560; entre 0,5 y 0,6, el 0,887; y a partir de 0,6, todos. Ningún par llega a 0,9. Por eso el umbral estricto de la sección 4.9, que el plan inicial fijaba en una puntuación de 0,95, se reformuló antes del ajuste final y de la evaluación como una proporción observada de aciertos, lo que para este modelo da 0,60.

**Promoción.** En el registro de modelos, la regresión logística sustituyó a B3 como modelo en uso antes de evaluar, por una regla de promoción escrita: su F1 fuera de pliegue era mayor sobre los mismos pares.

### 5.2 La evaluación única

El conjunto de prueba, 64 centros, no se usó para ajustar ni para elegir nada, y se evaluó una sola vez. La clase «mismo centro» es rara: del 2,3 % al 2,8 % de los pares de prueba, según el estrato. Cada cifra lleva un intervalo del 95 % calculado sobre 1.000 remuestreos de centros.

| Sistema | Precisión | Exhaustividad | F1 |
|---|---|---|---|
| B2 | 1,000 | 0,199 (0,133 a 0,293) | 0,332 (0,234 a 0,453) |
| B3 | 0,745 (0,505 a 0,922) | 0,543 (0,413 a 0,685) | 0,628 (0,481 a 0,751) |
| **Clasificador** | 0,852 (0,667 a 0,973) | 0,628 (0,510 a 0,757) | **0,723** (0,611 a 0,819) |

*Tabla 11. Los sistemas por pares sobre los 26.335 pares de prueba, con su intervalo del 95 %. B1 vale cero por construcción.*

| Estrato | B2 | B3 | Clasificador |
|---|---|---|---|
| Medio | 0,253 | 0,564 | **0,653** |
| Cola | 0,308 | 0,592 | **0,693** |
| Frecuente | 0,391 | 0,683 | 0,781 |

*Tabla 12. F1 en el conjunto de prueba, por estrato. El estrato de un par es el de su nombre menos frecuente.*

**El criterio de éxito se cumple.** El clasificador supera a las líneas base en los estratos medio y de cola, y el intervalo de la diferencia excluye el cero en todos los casos. Las diferencias menores son frente a B3: 0,089 en el estrato medio, con un intervalo de 0,007 a 0,189, y 0,101 en la cola, de 0,043 a 0,186. Sobre todos los pares, la diferencia de F1 frente a B3 tiene un intervalo de 0,036 a 0,179.

La figura 2 muestra por qué hay que mirar el intervalo de la diferencia y no los de cada sistema: los intervalos del clasificador y de B3 se solapan, pero la diferencia, medida sobre los mismos remuestreos, es positiva.

![F1 en prueba por estrato y sistema](img/03_f1_por_estrato.png)

*Figura 2. F1 en el conjunto de prueba, con su intervalo del 95 %.*

Dos reservas acompañan a este resultado. La mejora es real, pero puede ser pequeña: el intervalo del estrato medio empieza en 0,007. Y la comparación con B3 mezcla dos cosas, porque el umbral de B3 se fijó de antemano y el del clasificador se eligió con los datos de entrenamiento. No se midió qué parte de la mejora se debe al aprendizaje y qué parte a la elección del umbral.

### 5.3 Los errores

En el conjunto de prueba hubo 75 uniones falsas y 256 uniones perdidas.

**El bloqueo.** De las uniones perdidas, 76 son pares que el bloqueo nunca propuso. El bloqueo conserva 613 de los 689 pares positivos de prueba, una exhaustividad de 0,890: 0,915 en el estrato frecuente, 0,849 en el medio y 0,885 en la cola. Es un techo para todo lo que viene después.

**Lectura de los errores.** El autor leyó las 20 uniones falsas con mayor puntuación y las 20 perdidas con menor puntuación, con una lista cerrada de categorías fijada antes de evaluar:

| Categoría | Uniones falsas | Uniones perdidas |
|---|---|---|
| Nombre genérico | 20 | 0 |
| Sigla | 0 | 13 |
| Instituto o servicio frente a su hospital | 0 | 7 |

*Tabla 13. Lectura de los errores más claros.*

Las uniones falsas emparejan nombres genéricos que solo se distinguen por la ciudad: 11 de las 20 incluyen «Complexo Hospitalario Universitario» sin ciudad. Las perdidas son de solo dos centros, con nombres que no comparten ninguna palabra: una sigla frente a su nombre completo, y un servicio de oncología frente al hospital que lo alberga. Ninguna similitud de nombres puede resolver esos casos. La ciudad, que el clasificador no usa por estar mal informada, es la candidata natural para una versión posterior.

**Los rótulos de promotor.** La lista de patrones de la sección 3.5 detectó 57 de los 61 rótulos que el autor marcó al anotar: una exhaustividad de 0,934, que baja a 0,833 en el estrato medio y es de 0,941 en la cola. Los que escapan pasan por centros.

### 5.4 De extremo a extremo: el fallo de la versión 1

El clasificador cumplía su criterio, pero el producto no muestra pares: muestra centros. Medido de extremo a extremo sobre los pares de prueba, tras bloquear, clasificar y agrupar, el sistema de la versión 1 tuvo una precisión de 0,050 con una exhaustividad de 0,974. Sin la guarda, la precisión era de 0,029. El diccionario de campus no cambió ninguna de esas cifras.

La causa es la transitividad. Basta una cadena de enlaces, cada uno entre dos nombres parecidos, para unir hospitales distintos, y los nombres genéricos de la tabla 13 son eslabones excelentes. En la cohorte completa, el mayor «centro» resuelto reunía 3.255 de las 4.843 grafías con nombre identificable, el 67,2 %, y entre ellas las de tres grandes hospitales que la anotación separa.

Las reglas escritas antes de evaluar impedían cambiar nada en ese momento, y el resultado se presentó tal cual: el clasificador cumple, el sistema no basta todavía. La selección había optimizado el F1 por pares, y no la calidad de los centros que salen de agruparlos.

### 5.5 La elección de la agrupación

La regla de la sección 4.9 se aplicó sobre los 13.695 pares de entrenamiento:

| Candidata | Precisión | Exhaustividad | F1 | Elegible | Grafías del mayor centro |
|---|---|---|---|---|---|
| B2: sin agrupar | 1,000 | 0,174 | 0,296 | Sí | 59 |
| C0: la de la versión 1 | 0,075 | 0,996 | 0,139 | No | 3.255 |
| C1: con freno a los grupos grandes | 0,103 | 0,969 | 0,186 | No | 2.764 |
| **C2: enlace promedio** | 0,991 | 0,626 | **0,767** | Sí | 183 |

*Tabla 14. Elección de la agrupación, de extremo a extremo, con las etiquetas de entrenamiento.*

Las dos variantes del enlace simple encadenan y no son elegibles. El enlace promedio conserva casi toda la precisión y gana con claridad a no agrupar. El mayor centro pasa de 3.255 grafías a 183.

Una advertencia sobre la comparación: las agrupaciones se miden sobre pares con los que se entrenó el clasificador, y B2 no usa el clasificador. Ese sesgo favorece a las agrupaciones.

### 5.6 La versión 2 sobre los datos de prueba

La versión 2 se revisó después sobre el conjunto de prueba, que ya se había visto. No es una segunda evaluación: es un análisis posterior a la evaluación, guardado en su propio fichero y rotulado así. La tabla 15 reúne todos los sistemas sobre los mismos pares.

| Sistema | Medido | Precisión | Exhaustividad | F1 |
|---|---|---|---|---|
| B3 | Por pares | 0,745 | 0,543 | 0,628 |
| Clasificador | Por pares | 0,852 | 0,628 | 0,723 |
| Versión 1 | De extremo a extremo | 0,050 | 0,974 | 0,095 |
| Versión 2, análisis posterior | De extremo a extremo | 0,857 (0,630 a 0,987) | 0,495 (0,353 a 0,686) | 0,627 (0,480 a 0,773) |

*Tabla 15. Todos los sistemas sobre los pares de prueba. Las dos primeras filas son la evaluación única; la última, un análisis posterior.*

Cuatro lecturas de esa tabla, ninguna cómoda:

- **La versión 2 corrige el fallo.** Acierta en seis de cada siete pares que une, cuando la versión 1 acertaba en uno de cada veinte.
- **Agrupar cuesta exhaustividad y no da precisión.** De extremo a extremo, la versión 2 tiene prácticamente la misma precisión que el clasificador por pares y menos exhaustividad: 0,495 frente a 0,628. La diferencia de F1 entre ambos tiene un intervalo de −0,095 a 0,251, que incluye el cero.
- **El F1 de extremo a extremo de la versión 2, 0,627, es el de B3 por pares, 0,628.** Después se midió la misma agrupación alimentada por B3 en lugar del clasificador. Con 64 centros de prueba, el sistema completo con el modelo entrenado no se distingue del mismo sistema alimentado por la línea base B3 (diferencia 0,049, intervalo de −0,036 a 0,134): lo que el modelo aporta al sistema completo no está demostrado. Es un análisis posterior sobre datos de prueba ya vistos. Alimentada por B3, la agrupación acierta más en lo que une (precisión de 0,932 frente a 0,857) y une menos (exhaustividad de 0,419 frente a 0,495).
- **Las cifras de entrenamiento eran optimistas.** La precisión pasa de 0,991 en entrenamiento a 0,857 en prueba, y el F1, de 0,767 a 0,627.

Por estrato, el F1 de la versión 2 es de 0,664 en el frecuente, 0,549 en el medio y 0,632 en la cola.

Para quien usa el producto, la consecuencia es que la cifra de un centro puede quedarse corta: la versión 2 deja sin unir la mitad de los pares de nombres de un mismo hospital. Es un error preferible al de la versión 1, que atribuía a un hospital los ensayos de otros, y es el que justifica la señal de variantes sin unir.

### 5.7 Los centros resueltos

Con la versión 2, los 2.810 nombres por resolver forman 921 centros. Al unir nombres, las 15.103 participaciones quedan en 14.902 filas de centro y ensayo.

El centro con más grafías reúne 183 y lleva la señal de posible mezcla; el hospital con más ensayos del ejemplo reúne 170.

Las dos señales de incertidumbre se midieron con las etiquetas de entrenamiento:

- **Posible mezcla.** La llevan 138 de los 921 centros, aproximadamente uno de cada siete. Distingue poco: la precisión de los pares es de 0,987 dentro de los centros con la señal y de 0,995 fuera. Sirve para decir dónde mirar, no para afirmar un error.
- **Variantes sin unir.** Hay 478 parejas de centros conectadas, que afectan a 337 centros, más de un tercio. De los 81 pares de nombres de entrenamiento que hay tras esos enlaces, 79 eran del mismo centro. La señal acierta casi siempre, y aun así falla: en el detalle del hospital con más ensayos del ejemplo aparecen, entre sus nombres parecidos, los de otros dos hospitales.

Un caso muestra lo que cuesta la exhaustividad. De las tres grafías de la introducción, una, «Hosp Univ Vall D Hebron», no se unió a su hospital: aparece entre sus nombres parecidos sin sumar, con 36 ensayos de la indicación de ejemplo (figura 4). El producto no los suma; los muestra al lado para que el usuario decida.

No hay una referencia externa con que comprobar si 921 centros es un número plausible para España: el producto cuenta como centros distintos los hospitales cuyas grafías no ha unido, así que el número real es menor.

### 5.8 El efecto de excluir los ensayos retirados

La regla de la sección 3.6 cambió las cifras del producto. En la cohorte quedan fuera 24 ensayos retirados con algún centro identificado, y la experiencia pasa de 14.902 a 14.815 filas de centro y ensayo.

En la indicación de ejemplo, cáncer de pulmón no microcítico, se pasa de 264 centros en 279 ensayos a 262 centros en 276. Cambian de cifra 16 centros, ninguno en más de 2 ensayos, y 2 de ellos se quedan sin ninguno. La indicación figura en 459 ensayos de la cohorte: 276 acreditan la experiencia de algún centro, y los demás, cuatro de cada diez, no tienen ningún centro con nombre identificable o se retiraron.

## 6. El producto

### 6.1 Para quién y para qué

El producto se dirige a quien prepara la selección de centros de un ensayo de oncología en un promotor pequeño o mediano, una empresa de investigación por contrato de tamaño medio o un grupo académico. Con un protocolo nuevo, esa persona debe proponer una lista de centros candidatos y defenderla ante su equipo.

El producto le permite decidir a qué centros enviar primero el cuestionario de viabilidad, y con qué evidencia defender esa preselección: los ensayos concretos, que cualquiera puede abrir en el registro. No decide por ella.

### 6.2 El recorrido

El recorrido es uno solo, sin cuenta ni configuración:

1. **Buscar** una indicación, elegida entre los términos del registro con sugerencias al escribir, y una fase si se quiere.
2. **Ver** la tabla de centros: cuántos ensayos acreditan a cada uno, en qué años y cuáles (figura 3).
3. **Comprobar**: abrir un centro para ver sus ensayos y los nombres del registro que se le atribuyen (figura 4), o abrir un ensayo en el registro.
4. **Descargar** la lista, con todos los ensayos de cada centro.

Los centros se ordenan por número de ensayos. La página dice que ese orden no es una clasificación: no mide calidad ni capacidad de reclutamiento.

![La pantalla principal de la aplicación](img/05_resultados.png)

*Figura 3. La pantalla principal con la cohorte completa: los centros con experiencia en cáncer de pulmón no microcítico, las cuatro cautelas y los ensayos que acreditan cada cifra.*

### 6.3 Decisiones de diseño

El principio del diseño es que el usuario debe poder comprobar lo que ve y saber cuánto fiarse. Cada decisión de pantalla se tomó frente a una alternativa:

| Decisión | Alternativa descartada | Motivo |
|---|---|---|
| Indicación elegida entre los términos del registro | Texto libre en español | Sin coincidencia exacta parecería que no hay centros cuando sí los hay |
| Resultados en tabla | Tarjetas o mapa | Comparar cifras exige columnas; el registro da la ciudad, no la posición del hospital |
| Sin columna de puesto | Clasificación numerada | El puesto se leería como calidad del centro |
| Tres ensayos enlazados por fila y un enlace a los demás | Evidencia tras un clic | Poder verificar cada cifra es la propuesta de valor del producto |
| Cautelas siempre visibles | Nota plegable | Una nota plegada pasa inadvertida |
| Incertidumbre con símbolo y palabras | Puntuación en color, u ocultar los dudosos | La puntuación no es una probabilidad; el color solo excluye a quien no lo distingue; ocultar quita evidencia |
| Un único gráfico: la barra de cada fila | Serie por años | Los datos infrarrepresentan los años recientes y parecería un declive |
| Descargar la lista | Listas guardadas y cuentas | La tarea termina en un informe hecho fuera |

*Tabla 16. Decisiones de diseño y sus alternativas.*

Cuatro **cautelas** fijas acompañan a la búsqueda y al detalle: experiencia no es rendimiento; cada cifra depende de qué nombres unió el modelo; los datos son parciales; y los ensayos retirados no cuentan.

![El detalle de un centro](img/05_detalle_de_centro.png)

*Figura 4. El detalle de un centro: los nombres del registro que se le atribuyen, los nombres parecidos que no se han sumado y sus ensayos.*

Las señales de la sección 4.10 llegan al usuario como dos marcas. La marca △, «puede incluir otro hospital», acompaña a los centros con posible mezcla e invita a revisar sus nombres. La marca ≈, «nombres parecidos sin sumar», lista los centros conectados que no se han unido, cada uno con sus ensayos, para que el usuario decida si son el mismo hospital. Un nombre genérico se marca aparte, y un nombre que lleva el título de un médico no se muestra.

Las páginas están en español, funcionan sin JavaScript y se manejan con el teclado. Una prueba automática comprueba que cada color de texto alcanza el contraste AA de las pautas de accesibilidad (W3C, 2018).

### 6.4 La aplicación

La aplicación es un único servicio que sirve las páginas y una API JSON a partir de las mismas funciones:

| Ruta | Qué devuelve |
|---|---|
| `/` | La búsqueda y sus resultados |
| `/centro/{id}` | El detalle de un centro |
| `/preseleccion.csv` | La descarga de una búsqueda |
| `/api/indications`, `/api/sites`, `/api/sites/{id}` | Lo mismo, en JSON |
| `/api/pairs` | La puntuación y la decisión del modelo para dos nombres |
| `/health` | El estado del servicio y qué datos sirve |

*Tabla 17. Las rutas de la aplicación.*

La inferencia es, por tanto, de dos tipos. Por lotes, los centros de toda la cohorte se resuelven una vez y se guardan. En línea, la API puntúa un par de nombres a petición.

Dos decisiones sostienen la fiabilidad de la aplicación. Antes de servir nada, comprueba cada tabla contra los manifiestos versionados y el modelo contra el registro de modelos, y se niega a arrancar si algo no coincide. Y dice siempre qué sirve: las páginas y la ruta de salud indican si los datos son la muestra de demostración o la cohorte completa, su fecha y la huella del manifiesto.

## 7. Ingeniería y MLOps

El producto es un único servicio, sin base de datos ni orquestador. Todo lo que ocurre antes de él es un paso por lotes que deja un fichero y, versionado, un resumen de ese fichero con su huella (figura 5). Este capítulo describe cómo se garantiza que esos pasos se pueden repetir, cómo se gestiona el modelo y cómo se empaqueta y se vigila el producto.

![La arquitectura de SiteForge](img/06_arquitectura.svg)

*Figura 5. La arquitectura. Los pasos por lotes dejan cada uno un fichero y su resumen versionado; un único servicio sirve el resultado a una persona, a otro programa y a los logs.*

### 7.1 Reproducibilidad

El principio de todo el proyecto es que un resultado solo vale si otra persona puede reproducirlo. Se concreta en cuatro prácticas:

- **Dependencias fijadas.** Cada biblioteca tiene su versión exacta, y un fichero de bloqueo fija también las indirectas.
- **Datos fijados por su huella.** Cada extracción y cada tabla tienen un manifiesto versionado. Los datos no se versionan; lo que se versiona es cómo obtenerlos y cómo saber que son los mismos.
- **Resultados que no se sobrescriben**, como describe la sección 1.5.
- **Semillas fijas** en todo lo que tiene azar.

Un camino corto lleva del repositorio a la cohorte completa: se descarga el extracto congelado y un solo comando comprueba su huella, construye las tablas, entrena el modelo y resuelve los centros, comparando cada paso con su fichero versionado. En un portátil tarda alrededor de un minuto.

### 7.2 El ciclo de vida del modelo

Los experimentos se siguen con MLflow, y el modelo se guarda en su registro de modelos con dos alias: el modelo en uso (*champion*) y el aspirante (*challenger*). La primera versión es una línea base, B3. La segunda, la regresión logística, la sustituyó por una regla de promoción escrita: el aspirante solo gana si su F1 fuera de pliegue es estrictamente mayor sobre los mismos pares. Una copia versionada guarda las versiones, las huellas de los datos de entrenamiento y la decisión.

El reentrenamiento es manual, y sus desencadenantes están escritos: que salte la alerta de deriva, que se congele una nueva ronda de anotación o que se adopte un extracto posterior como cohorte.

### 7.3 Calidad e integración continua

Cada cambio pasa por una revisión automática antes de entrar en la rama principal, que está protegida y exige que esa revisión pase. Comprueba el estilo, los tipos, más de ochocientas pruebas automáticas con una cobertura mínima del 90 %, los dos cuadernos, las dependencias con vulnerabilidades conocidas y la presencia de secretos. Además construye la imagen del contenedor, la arranca y lee su ruta de salud.

Una clase de pruebas merece mención. Cada entrega del proyecto desde la segunda, la ficha del modelo y este documento tienen una prueba que extrae sus cifras decimales y las mayores de cien y comprueba que todas están en un fichero versionado. Un documento no puede citar una medida que el proyecto no haya guardado.

### 7.4 Empaquetado

El producto se empaqueta en una imagen de contenedor que se construye solo con lo que hay en el repositorio. Su construcción ejecuta los pasos del producto sobre la muestra de 25 ensayos, que resuelve 94 nombres en 71 centros: construye las tablas, entrena el modelo desde la anotación y resuelve los centros. **Si el modelo entrenado no es el del registro de modelos, la construcción falla.** La imagen final contiene solo lo que la aplicación sirve; la anotación se queda en la etapa de construcción. Se ejecuta con un usuario sin privilegios y tiene una comprobación de salud.

La imagen sirve solo la muestra e indica en sus páginas que son datos de demostración. La cohorte completa nunca viaja dentro de una imagen: se monta como un volumen, y la aplicación la comprueba igual que la muestra.

El código está preparado para distribuirse también como paquete de Python, que no contiene datos, ni anotación, ni modelo. Su publicación y la de la imagen se hacen desde un flujo automático que solo se dispara con una etiqueta creada por el autor. La publicación del paquete se ensayó en un índice de pruebas; la de la imagen no se ha ejecutado todavía.

### 7.5 Observabilidad

La aplicación escribe una línea JSON en sus logs por cada petición y por cada par puntuado. Un nombre con el título de un médico se sustituye por un marcador también ahí. De esas líneas se deriva una métrica: las peticiones por ruta y estado, y el histograma de las puntuaciones.

Para la deriva se compara el histograma de las puntuaciones que el modelo da a los nombres nuevos de un extracto posterior del registro con el de la cohorte, mediante el índice de estabilidad de la población, y salta una alerta a partir de 0,25.

Dos advertencias son obligadas. **El tráfico es simulado**: nadie ha usado la aplicación, y la métrica se obtuvo repitiendo contra el servicio las búsquedas y los pares de la muestra. Y la primera medida de deriva dice poco: el extracto posterior se tomó cinco días después y contenía 3 nombres nuevos; se puntuaron los 2.492 pares que contienen alguno, frente a los 782.683 de la cohorte, y el índice fue de 0,025. Eso demuestra que la comprobación funciona con datos reales, no que el modelo sea estable en el tiempo.

El anexo E recoge el diagnóstico de madurez con que el máster evalúa esta parte.

## 8. Discusión

### 8.1 Qué dicen los resultados

**Sobre el modelo.** El resultado coincide con lo que la literatura hace esperar de un problema con pocas etiquetas. Un clasificador sencillo sobre similitudes de cadenas supera a las mismas similitudes con un umbral fijo, como en las comparaciones de Köpcke et al. (2010), y un modelo más flexible no lo mejora. Con 44 centros de entrenamiento, la diferencia entre familias es menor que la variación entre repartos.

**Sobre el sistema.** El fallo de la versión 1 es el que describen Binette y Steorts (2022): decisiones razonables sobre pares que, al cerrarse por transitividad, forman entidades absurdas. La corrección también es la del manual, el enlace promedio. Lo que este trabajo añade es la medida de ambos en un caso real, y la constatación de que el criterio de éxito, definido sobre pares, no protegía contra ese fallo.

**Sobre la medida.** La advertencia de Hand y Christen (2018) sobre el F1 se cumple aquí de forma práctica. Dos sistemas con el mismo F1, B3 por pares y la versión 2 de extremo a extremo, cometen errores muy distintos: uno une con poca precisión y el otro con poca exhaustividad. Para el usuario no son equivalentes, y por eso el producto se diseñó alrededor del error que comete: cifras que pueden quedarse cortas, con las grafías pendientes a la vista.

**Sobre el producto.** El producto no afirma «estos son los centros con experiencia». Afirma algo más modesto y comprobable: «estos ensayos, que puede abrir, se hicieron en centros cuyos nombres el modelo considera el mismo hospital; revise los que llevan una marca».

### 8.2 Límites

- **Experiencia no es rendimiento.** El producto dice dónde ha trabajado un centro, no cuántos pacientes incluyó ni con qué calidad.
- **La cobertura es parcial, y es un techo.** Solo el 70,6 % de las filas de centro tiene un nombre identificable, algunos rótulos de promotor escapan a la lista y pasan por centros, y la cohorte deja fuera los ensayos que aún no han comunicado su reclutamiento.
- **Un solo anotador, sobre una propuesta.** Las etiquetas son las que el autor aceptó de una propuesta asistida, sin una segunda persona que mida el acuerdo. Todas las medidas dependen de ellas.
- **Pocos centros.** El conjunto de prueba tiene 64 centros, y un solo centro aporta el 19,7 % de sus pares positivos. Los intervalos son anchos y reflejan esa escasez.
- **La aportación del modelo al sistema no está aislada.** Falta medir la agrupación de la versión 2 alimentada por la línea base B3.
- **Un país y un área.** Nada garantiza que el modelo sirva para otros países, con otras lenguas y otras convenciones de nombres.
- **Sin usuarios.** El diseño procede de la experiencia del autor. No se ha probado con las personas a las que se dirige.
- **Sin despliegue.** El producto se ejecuta en una máquina. La observabilidad descansa en tráfico simulado.

### 8.3 Amenazas a la validez

**De las conclusiones sobre el modelo.** El conjunto de prueba se evaluó una sola vez, y esa evaluación es la única que sostiene la afirmación de que el clasificador supera a las líneas base. Todo lo que se decidió después, incluida la agrupación de la versión 2, se decidió sabiendo ya cómo había ido esa evaluación. La regla de la versión 2 usa solo etiquetas de entrenamiento, pero su diseño no es independiente de lo visto. Por eso sus cifras de prueba no se presentan como evaluación.

**De la comparación con las líneas base.** El umbral de B3 es fijo y el del clasificador se eligió con datos; la mejora medida mezcla ambas cosas. Y la regla de elección de familia no podía elegir los árboles.

**De la medida.** El F1 por pares da más peso a los centros con muchos nombres, porque generan más pares. Los resultados por estrato y los intervalos por centro mitigan ese efecto sin eliminarlo.

**De la muestra frente a la cohorte.** Los pares anotados salen de una muestra con todos los nombres frecuentes y solo una pequeña parte de los de cola. La proporción de pares positivos y la mezcla de casos no son las de la cohorte, así que la precisión y la exhaustividad medidas no se trasladan directamente a los 921 centros.

**De la anotación.** Un error sistemático del anotador, por ejemplo al tratar los institutos de investigación, se trasladaría a todas las medidas. Además, quien anotó es quien diseñó la normalización y las similitudes: su idea de qué nombres se parecen pudo influir en las etiquetas. Y las etiquetas partieron de una propuesta asistida, cuyo criterio pudo quedarse en ellas.

**De la generalización.** La cohorte es una foto fechada del registro. El registro cambia a diario, y la comprobación de deriva es por ahora solo un mecanismo.

### 8.4 Ética y privacidad

El proyecto trabaja con instituciones y evita por diseño los datos de personas: no los solicita, y una prueba automática lo comprueba. Es la aplicación directa del principio de minimización de datos del Reglamento General de Protección de Datos (Unión Europea, 2016). Los nombres de centro que llevan el título de un médico son nombres de instituciones tal como los publica el registro; aun así, la aplicación no los muestra y no se cruzan con otras fuentes.

Hay un riesgo de otro tipo: que una lista ordenada se lea como una clasificación de calidad. Un centro pequeño y excelente puede tener poca experiencia registrada, y un centro con muchas grafías unidas puede parecer mejor de lo que es. El diseño responde quitando la columna de puesto, diciendo en la propia página que el orden no mide calidad y mostrando la evidencia de cada cifra. Eso reduce el riesgo, pero no lo elimina.

Los datos son públicos y se usan según las condiciones del registro, con su atribución en las páginas de la aplicación.

## 9. Conclusiones y trabajo futuro

### 9.1 Los objetivos, uno a uno

| Objetivo | Resultado | Dónde |
|---|---|---|
| 1. Datos | Cumplido: cohorte fijada por su huella, tablas con contrato, ningún dato de personas solicitado | Capítulo 3 |
| 2. Modelo | Cumplido: el clasificador supera a las líneas base en una evaluación única, con el criterio fijado de antemano. La mejora puede ser pequeña | Secciones 5.1 y 5.2 |
| 3. Sistema | Cumplido a medias: la versión 2 forma centros utilizables, pero pierde la mitad de las uniones y solo tiene un análisis posterior, no una evaluación | Secciones 5.4 a 5.7 |
| 4. Producto | Cumplido como construcción: la aplicación existe y señala su incertidumbre. No se ha probado con usuarios | Capítulo 6 |
| 5. Ingeniería | Cumplido: todo se reproduce desde el repositorio. La publicación está pendiente | Capítulo 7 y anexo E |

*Tabla 18. Grado de cumplimiento de los objetivos de la sección 1.3.*

### 9.2 Conclusiones

1. **La pregunta se puede responder con datos públicos, con límites que hay que mostrar.** El registro permite saber dónde se hizo cada ensayo, y un clasificador sencillo une buena parte de las grafías de cada hospital. Lo que no permite es medir el rendimiento de un centro.
2. **Un modelo sencillo basta para comparar nombres.** Una regresión logística sobre tres similitudes supera a las líneas base y no es superada por un modelo más complejo. Con pocos centros anotados, la variación entre pliegues pesa más que la elección de familia.
3. **Evaluar los pares no es evaluar el sistema.** El resultado más útil del trabajo es un fallo: un clasificador que cumplía su criterio alimentaba una agrupación con una precisión de 0,050. Lo que ve el usuario son centros, y es ahí donde hay que medir.
4. **Escribir las reglas antes de medir tiene un coste y merece la pena.** Impidió corregir la versión 1 en el momento, y obligó a presentar un resultado incómodo. A cambio, cada cifra de este documento significa lo que dice.
5. **La incertidumbre se puede diseñar.** Un sistema que se equivoca puede seguir siendo útil si dice dónde puede estar equivocado y deja comprobarlo.

### 9.3 Trabajo futuro

- **Aislar la aportación del modelo** con más centros de prueba: alimentada por B3, la agrupación ya se midió y no se distingue con 64. Falta un B3 con el umbral elegido con datos.
- **Mejorar la exhaustividad.** Usar la ciudad como señal del clasificador, una vez limpiada, y ampliar el diccionario de siglas e institutos, que son los errores que la lectura identificó.
- **Una evaluación limpia de la agrupación.** Anotar un conjunto nuevo de centros, no visto, para medir la versión 2 sin la reserva que hoy tiene.
- **Un segundo anotador**, para medir el acuerdo y la calidad de las etiquetas.
- **Probar el producto con usuarios**, empezando por si las dos marcas de incertidumbre se entienden como se pretende.
- **Buscar un centro por su nombre** y ofrecer sinónimos en español de las indicaciones.
- **Ampliar la cohorte** a otras áreas terapéuticas, otros países y otros registros, midiendo de nuevo en cada uno.
- **Retomar el alcance original**: la predicción del reclutamiento exigiría una fuente que publique el reclutamiento por centro, que el registro no ofrece.

## Referencias

Binette, O., y Steorts, R. C. (2022). (Almost) all of entity resolution. *Science Advances*, 8(12), eabi8021. <https://doi.org/10.1126/sciadv.abi8021>

Christen, P. (2012). *Data matching: Concepts and techniques for record linkage, entity resolution, and duplicate detection*. Springer. <https://doi.org/10.1007/978-3-642-31164-2>

ClinicalTrials.gov. (2023). *Terms and conditions*. U.S. National Library of Medicine. <https://clinicaltrials.gov/about-site/terms-conditions>

Efron, B., y Tibshirani, R. J. (1993). *An introduction to the bootstrap*. Chapman & Hall.

Fellegi, I. P., y Sunter, A. B. (1969). A theory for record linkage. *Journal of the American Statistical Association*, 64(328), 1183–1210.

Getz, K. A. (2012). Enrollment performance: Weighing the "facts". *Applied Clinical Trials*, 21(5).

Hand, D., y Christen, P. (2018). A note on using the F-measure for evaluating record linkage algorithms. *Statistics and Computing*, 28(3), 539–547. <https://doi.org/10.1007/s11222-017-9746-6>

Hastie, T., Tibshirani, R., y Friedman, J. (2009). *The elements of statistical learning: Data mining, inference, and prediction* (2.ª ed.). Springer.

Huang, G. D., Bull, J., Johnston McKee, K., Mahon, E., Harper, B., y Roberts, J. N. (2018). Clinical trials recruitment planning: A proposed framework from the Clinical Trials Transformation Initiative. *Contemporary Clinical Trials*, 66, 74–79. <https://doi.org/10.1016/j.cct.2018.01.003>

Kaufman, S., Rosset, S., Perlich, C., y Stitelman, O. (2012). Leakage in data mining: Formulation, detection, and avoidance. *ACM Transactions on Knowledge Discovery from Data*, 6(4), artículo 15. <https://doi.org/10.1145/2382577.2382579>

Köpcke, H., Thor, A., y Rahm, E. (2010). Evaluation of entity resolution approaches on real-world match problems. *Proceedings of the VLDB Endowment*, 3(1), 484–493. <https://doi.org/10.14778/1920841.1920904>

Kreuzberger, D., Kühl, N., y Hirschl, S. (2023). Machine learning operations (MLOps): Overview, definition, and architecture. *IEEE Access*, 11, 31866–31879. <https://doi.org/10.1109/ACCESS.2023.3262138>

Mitchell, M., Wu, S., Zaldivar, A., Barnes, P., Vasserman, L., Hutchinson, B., Spitzer, E., Raji, I. D., y Gebru, T. (2019). Model cards for model reporting. En *Proceedings of the Conference on Fairness, Accountability, and Transparency* (pp. 220–229). <https://doi.org/10.1145/3287560.3287596>

Papadakis, G., Skoutas, D., Thanos, E., y Palpanas, T. (2020). Blocking and filtering techniques for entity resolution: A survey. *ACM Computing Surveys*, 53(2), artículo 31. <https://doi.org/10.1145/3377455>

Pedregosa, F., Varoquaux, G., Gramfort, A., Michel, V., Thirion, B., Grisel, O., et al. (2011). Scikit-learn: Machine learning in Python. *Journal of Machine Learning Research*, 12, 2825–2830.

Sculley, D., Holt, G., Golovin, D., Davydov, E., Phillips, T., Ebner, D., et al. (2015). Hidden technical debt in machine learning systems. En *Advances in Neural Information Processing Systems 28* (pp. 2503–2511).

Tasneem, A., Aberle, L., Ananth, H., Chakraborty, S., Chiswell, K., McCourt, B. J., y Pietrobon, R. (2012). The database for aggregate analysis of ClinicalTrials.gov (AACT) and subsequent regrouping by clinical specialty. *PLoS ONE*, 7(3), e33677. <https://doi.org/10.1371/journal.pone.0033677>

Unión Europea. (2016). Reglamento (UE) 2016/679 del Parlamento Europeo y del Consejo, de 27 de abril de 2016, relativo a la protección de las personas físicas en lo que respecta al tratamiento de datos personales (Reglamento General de Protección de Datos). *Diario Oficial de la Unión Europea*, L 119.

W3C. (2018). *Web Content Accessibility Guidelines (WCAG) 2.1*. World Wide Web Consortium. <https://www.w3.org/TR/WCAG21/>

Winkler, W. E. (1990). String comparator metrics and enhanced decision rules in the Fellegi-Sunter model of record linkage. En *Proceedings of the Section on Survey Research Methods*. American Statistical Association.

Yurdakul, B., y Naranjo, J. (2020). Statistical properties of the population stability index. *Journal of Risk Model Validation*, 14(4), 89–100. <https://doi.org/10.21314/JRMV.2020.227>

Zaharia, M., Chen, A., Davidson, A., Ghodsi, A., Hong, S. A., Konwinski, A., et al. (2018). Accelerating the machine learning lifecycle with MLflow. *IEEE Data Engineering Bulletin*, 41(4), 39–45.

Zarin, D. A., Tse, T., Williams, R. J., Califf, R. M., e Ide, N. C. (2011). The ClinicalTrials.gov results database — Update and key issues. *New England Journal of Medicine*, 364(9), 852–860. <https://doi.org/10.1056/NEJMsa1012065>

## Anexos

### Anexo A. Cómo reproducir los resultados

Con Docker, la demostración sobre 25 ensayos:

```bash
docker build -t siteforge .
docker run --rm -p 8000:8000 siteforge     # abrir http://localhost:8000
```

Con la cohorte completa, desde un clon del repositorio:

```bash
uv sync
curl -L -O https://github.com/dnarram/evolve-data-science-project/releases/download/entrega-03/studies.jsonl.gz
uv run python scripts/prepare_cohort.py studies.jsonl.gz
uv run siteforge serve
```

El [README](../../README.md) del repositorio detalla cada paso y cada comprobación.

### Anexo B. Dónde está cada cosa

| Qué | Dónde |
|---|---|
| Código del producto | `src/siteforge/` |
| Pruebas automáticas | `tests/` |
| Decisiones de diseño, con su fecha y su motivo | [`docs/plan/decisions.md`](../plan/decisions.md) |
| Selección, entrenamiento y evaluación del modelo | [`reports/model_selection.md`](../../reports/model_selection.md), [`reports/training.md`](../../reports/training.md), [`reports/er_evaluation.md`](../../reports/er_evaluation.md) |
| Elección de la agrupación y análisis posterior | [`reports/clustering_selection.md`](../../reports/clustering_selection.md), [`reports/er_post_evaluation.md`](../../reports/er_post_evaluation.md) |
| Ficha del modelo | [`docs/model_card.md`](../model_card.md) |
| Calidad de los datos | [`reports/eda_data_quality.md`](../../reports/eda_data_quality.md) |
| Diagnóstico de madurez, ítem a ítem | [`docs/plan/rubric-checklist.md`](../plan/rubric-checklist.md) |
| Documentos intermedios del proyecto | [Propuesta](01_ideas_producto.md), [datos](02_datos_y_preparacion.md), [modelo](03_machine_learning.md), [diseño](04_diseno_frontal_ux.md) y [resumen final](05_proyecto_final.md) |

### Anexo C. Glosario y siglas

**Términos del dominio**

- **Centro.** El hospital o instituto donde se realiza un ensayo. El registro lo llama *facility*.
- **Indicación.** La enfermedad que estudia un ensayo; aquí, un término del vocabulario MeSH.
- **Promotor.** La organización responsable de un ensayo.
- **Viabilidad** (*feasibility*). El estudio previo de si un ensayo podrá hacerse y dónde.
- **Rótulo de promotor.** Un texto genérico, como «Research Site», que algunos promotores escriben en lugar del nombre del centro.

**Términos del método**

- **Par positivo.** Dos nombres que designan el mismo centro.
- **Precisión.** De los pares que el sistema une, la proporción que es correcta.
- **Exhaustividad** (*recall*). De los pares que debían unirse, la proporción que el sistema une.
- **F1.** La media armónica de precisión y exhaustividad.
- **Bloqueo** (*blocking*). La selección de los pares que se comparan.
- **Fuera de pliegue** (*out of fold*). Dicho de una predicción hecha por un modelo sobre datos que no vio al ajustarse, dentro de una validación cruzada.
- **Enlace promedio** (*average linkage*). Una agrupación que une dos grupos solo si se parecen en conjunto.
- **Guarda.** En la versión 1, la regla que impedía a un enlace débil unir dos grupos grandes.
- **Umbral estricto.** La puntuación a partir de la cual casi todos los pares son del mismo centro; para este modelo, 0,60.
- **De extremo a extremo.** Medido tras todos los pasos, sobre lo que ve el usuario.
- **Señal, marca y cautela.** Una señal es una propiedad calculada de un centro; una marca es cómo la muestra la aplicación; una cautela es un aviso fijo de las páginas.

**Términos de ingeniería**

- **Huella.** Un resumen criptográfico del contenido de un fichero, que cambia si el fichero cambia.
- **Manifiesto.** Un fichero versionado que describe unos datos sin contenerlos: su fecha, sus recuentos y su huella.
- **Contrato.** La lista de columnas, tipos y valores admitidos de una tabla.
- **Bronze, Silver, Gold.** Las tres capas de datos: tal como llegan, con tipos, y listos para modelar.
- **Registro de modelos.** El almacén donde se guardan las versiones del modelo y cuál está en uso.

**Siglas**

- **AACT.** *Aggregate Analysis of ClinicalTrials.gov*, la copia relacional del registro.
- **API.** Interfaz de programación de aplicaciones.
- **CTTI.** *Clinical Trials Transformation Initiative*.
- **MeSH.** *Medical Subject Headings*, el vocabulario médico de la Biblioteca Nacional de Medicina de Estados Unidos.
- **MLOps.** Las prácticas de ingeniería para poner y mantener en uso sistemas con aprendizaje automático.
- **NCT.** El identificador de un ensayo en el registro.

### Anexo D. Planificación y tecnologías

**Calendario.** La propuesta inicial, con tres ideas de producto, es de agosto de 2026. El desarrollo se concentró en diciembre de 2026 y siguió este orden, que es también el de las dependencias entre las partes:

| Etapa | Qué se hizo | Documento intermedio |
|---|---|---|
| Datos | Extracción, análisis de calidad, tablas y muestra para anotar | Datos y preparación |
| Anotación | Propuesta asistida, revisada y aceptada por el autor, en dos rondas, y reparto por centro | — |
| Modelo | Bloqueo, similitudes, selección, entrenamiento y evaluación única | Aprendizaje automático |
| Versión 2 | Elección de la agrupación y señales de incertidumbre | Diseño del frontal |
| Producto | Aplicación, imagen, observabilidad y preparación de la publicación | Resumen final |

*Tabla 19. Etapas del desarrollo.*

Cada etapa se dividió en fases con criterios de aceptación ejecutables, y cada cambio entró en la rama principal a través de una propuesta revisada por la integración continua.

**Tecnologías.** Se eligió en cada caso la opción más sencilla que permitía medir y reproducir:

| Necesidad | Elección | Motivo |
|---|---|---|
| Lenguaje y dependencias | `Python 3.12` con `uv` | Versiones fijadas y entorno reproducible con un comando |
| Extracción | `httpx` contra la API del registro | Sin cuenta ni base de datos |
| Tablas | `pandas`, ficheros Parquet y contratos con `pandera` | Datos pequeños: no hace falta un servidor de base de datos |
| Similitudes | `rapidfuzz` | Implementaciones rápidas y conocidas |
| Modelo | `scikit-learn` | Modelos sencillos, bien documentados |
| Seguimiento y registro de modelos | `MLflow` con un fichero local | Suficiente para un solo autor |
| Aplicación | `FastAPI` con plantillas `Jinja2`, sin JavaScript | Un solo servicio para páginas y API |
| Empaquetado | Docker | Una imagen que se construye y se comprueba sola |
| Calidad | `ruff`, `mypy`, `pytest` y GitHub Actions | Control automático en cada cambio |

*Tabla 20. Tecnologías y motivo de cada elección.*

### Anexo E. Diagnóstico de madurez MLOps

El máster diagnostica los proyectos con una rúbrica de madurez MLOps, en la que un ítem cuenta si se cumple y se puede verificar en el repositorio. Se aplican tres de sus dimensiones: la base profesional, el ciclo de vida del modelo y la observabilidad, con 72 ítems. No se aplican la de operación, porque no hay nada desplegado ni programado, ni la de modelos de lenguaje, porque el proyecto no usa ninguno.

Además del recuento del autor, se hizo una revisión independiente del repositorio, ítem a ítem, y un clon limpio en Linux siguió las instrucciones del README. La revisión dio 69 ítems por cumplidos y uno por dudoso, que se corrigió después. El recuento del autor es de 70 de 72; no es el diagnóstico oficial, que corresponde al evaluador. Los dos ítems que faltan son la publicación del paquete y la de la imagen.

El [detalle ítem a ítem](../plan/rubric-checklist.md) da la evidencia de cada uno y lo que encontró la revisión.
