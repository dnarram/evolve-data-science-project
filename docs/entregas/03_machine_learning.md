# Proyecto de Data Science / IA

## Entrega 3 — Machine Learning

| **Campo** | **Detalle** |
|---|---|
| Autor | David Naranjo Ramírez |
| Programa | Máster en Data Science e IA — Evolve Academy |
| Entrega | Entrega 3 — Machine Learning |
| Fichero del repositorio | docs/entregas/03_machine_learning.md |
| Repositorio | github.com/dnarram/evolve-data-science-project.git |
| Fecha | Diciembre de 2026 |
| Idea seleccionada | SiteForge |
| Decisión núcleo | Dado un protocolo (indicación y fase), qué centros españoles tienen experiencia demostrable en ensayos parecidos, y qué ensayos lo acreditan |
| Modelo elegido | Regresión logística sobre tres similitudes entre dos nombres de centro |
| Resultado | Supera a las tres líneas base en los estratos medio y de cola, con intervalos que excluyen el cero; el sistema completo aún no es utilizable |
| Snapshot de datos | 2026-12-09T10:00:05 (fecha en que ClinicalTrials.gov procesó los datos) |

Esta entrega parte del Gold de la [Entrega 2](02_datos_y_preparacion.md): la tabla `name_pairs`, ahora con toda la muestra anotada, 476 nombres de los tres estratos de frecuencia.

## 1. Qué problema resuelve el modelo

**La funcionalidad.** El perfil de experiencia de un centro son los ensayos en que ha participado en una indicación, con sus identificadores (NCT). Pero el registro no identifica los centros: un hospital aparece con decenas de grafías («Hospital Universitari Vall d'Hebron», «Hosp Univ Vall D Hebron»…). La normalización determinista solo reduce los 5.735 nombres distintos a 3.607. Sin unirlos, la experiencia de un hospital queda repartida entre sus grafías y parece menor de lo que es.

**Quién lo usa y para qué.** Lo usa el promotor de un ensayo pequeño o mediano, o un grupo académico, que busca centros españoles con experiencia en una indicación. Con el resultado preselecciona centros y ve los ensayos que acreditan su experiencia, sin rastrear el registro a mano.

**Tipo de problema.** Clasificación binaria de pares de nombres: ¿designan el mismo centro? Después, una regla determinista, no aprendida, agrupa los pares en centros.

## 2. Datos de entrada y salida

**Entrada.** La anotación se reparte por centros entre entrenamiento y prueba, y cada fila de `name_pairs` combina dos nombres anotados del mismo conjunto: 40.030 pares. En entrenamiento hay 701 positivos y 12.994 negativos; en prueba, 689 positivos entre 26.335. El modelo solo usa tres similitudes entre los dos nombres normalizados, de 0 a 1: `token_set` (palabras en común, sin importar el orden), `jaro_winkler` (caracteres, premiando un comienzo común) y `char_trigram` (grupos de tres letras en común).

**Objetivo y salida.** El objetivo es `same_site`: verdadero si el autor anotó los dos nombres con el mismo centro. El modelo devuelve una puntuación de 0 a 1 y la decisión «mismo centro» cuando alcanza el umbral.

**Disponible al usarlo.** Solo los dos nombres: la normalización y las similitudes se calculan en el momento, sin la etiqueta, la ciudad ni el ensayo.

**Fugas controladas.**
- Reparto **por centro**: cada centro anotado está entero en entrenamiento (44 centros, 166 nombres) o en prueba (64 centros, 230 nombres), así que el modelo se mide con hospitales que no ha visto.
- La validación cruzada también va por centro, y el umbral se elige fuera de pliegue.
- Muestra, etiquetas, reparto y diccionario de campus (cada instituto de investigación con su hospital) se congelaron antes del primer ajuste; el conjunto de prueba se evaluó una sola vez.
- Los dos nombres de centros de prueba que sirvieron para desarrollar la normalización no entran en ningún par.
- No hay variables geográficas: la ciudad está mal informada y no prueba la identidad.

**Sesgos y calidad.**
- Solo se resuelven nombres identificables: el 70,6 % de las filas de centro.
- La muestra está estratificada por frecuencia: 276 nombres frecuentes (10 apariciones o más), 100 medios (de 2 a 9) y 100 de cola (una). Los resultados se dan por estrato.
- Anotó una sola persona. De los 476 nombres, 61 son rótulos de promotor que no nombran ningún centro («Research Site») y 17, ambiguos.
- Un solo centro aporta el 19,7 % de los positivos de prueba.

## 3. Baseline y selección de modelos

Tres líneas base sin entrenamiento y dos modelos, medidos sobre los mismos pares:

- **B1**: el mismo nombre tal como se registró.
- **B2**: el mismo nombre tras normalizar.
- **B3**: la media de las tres similitudes alcanza 0,85.
- **Regresión logística**: lineal e interpretable.
- **Árboles potenciados** (`HistGradientBoostingClassifier`): captan relaciones no lineales.

Cada línea base aísla una pieza: el registro tal cual, la normalización y las similitudes sin aprendizaje; si el modelo no supera a B3, entrenar no aporta nada.

Los dos modelos usan su configuración por defecto, sin búsqueda de hiperparámetros. La validación cruzada tiene cinco pliegues por centro dentro del conjunto de entrenamiento. Solo se validan los pares con los dos nombres en el mismo pliegue: 2.992, entre ellos los 701 positivos. Por eso cada par de centros distintos pesa 5,5, lo que recupera la proporción de clases del entrenamiento. La regla de elección se fijó antes de ajustar nada (ADR-013): los árboles solo ganan si su F1 supera al de la logística en más de lo que esta varía entre pliegues.

| Sistema | Precisión | Exhaustividad | F1 | Umbral |
|---|---|---|---|---|
| B1 | — | 0,000 | 0,000 | — |
| B2 | 1,000 | 0,174 | 0,296 | — |
| B3 | 0,932 | 0,643 | 0,761 | 0,85 |
| **Regresión logística** | 0,950 | 0,750 | **0,839** | 0,35 |
| Árboles potenciados | 0,958 | 0,722 | 0,823 | 0,80 |

*Tabla 1. Resultados fuera de pliegue, en el conjunto de entrenamiento.*

Los árboles quedan 0,015 por debajo y la logística varía 0,240 entre pliegues: **se elige la regresión logística**.

![F1 fuera de pliegue según el umbral](img/03_f1_por_umbral.png)

*Figura 1. F1 fuera de pliegue frente al umbral, con el umbral que eligió cada familia.*

**Calibración y coeficientes.** La puntuación de la logística no es una probabilidad calibrada: ningún par del mismo centro llega a 0,95. La guarda de cadenas, que impide que un enlace débil una dos grupos de 10 nombres o más, exigía 0,95. Tras ver las puntuaciones fuera de pliegue, y antes del ajuste final y de la evaluación, se enmendó para leer ese valor como la proporción observada de aciertos, lo que da un umbral estricto de 0,60. El coeficiente de Jaro-Winkler es negativo en todos los ajustes (−7,942 en el final), porque las tres similitudes están correlacionadas; la variable se conserva.

**Registro de modelos.** En MLflow, la logística (versión 2) sustituyó a B3 (versión 1) como modelo en uso, el «campeón», antes de evaluar: su F1 fuera de pliegue era mayor (0,839 frente a 0,761).

## 4. Validación y evaluación

**Estrategia.** El conjunto de prueba, 64 de los 108 centros anotados, no se usó para ajustar ni elegir nada y se evaluó **una sola vez**; `scripts/run_er_evaluation.py --verify` lo reproduce sin escribir nada. Las métricas son precisión, exhaustividad y F1 de la clase «mismo centro», que es rara: del 2,3 % al 2,8 % de los pares de prueba. Una unión falsa atribuye a un centro ensayos ajenos y una perdida le resta experiencia; el F1 equilibra ambos errores. Cada cifra tiene un intervalo del 95 % sobre 1.000 remuestreos de centros de prueba (figura 2), porque los pares de un mismo centro no son independientes.

| Estrato | B1 | B2 | B3 | Clasificador |
|---|---|---|---|---|
| Medio | 0,000 | 0,253 | 0,564 | **0,653** |
| Cola | 0,000 | 0,308 | 0,592 | **0,693** |
| Frecuente | 0,000 | 0,391 | 0,683 | 0,781 |
| Todos | 0,000 | 0,332 | 0,628 | 0,723 |

*Tabla 2. F1 en el conjunto de prueba. El estrato de un par es el de su nombre menos frecuente.*

**Veredicto: criterio cumplido.** El criterio de éxito, fijado antes de empezar (ADR-013), exige superar a las tres líneas base en F1 en los estratos medio y de cola, con un intervalo de la diferencia que excluya el cero. Se cumple en los seis casos. Las diferencias menores son frente a B3: 0,089 en el medio (de 0,007 a 0,189) y 0,101 en la cola (de 0,043 a 0,186).

![F1 en prueba por estrato y sistema](img/03_f1_por_estrato.png)

*Figura 2. F1 en el conjunto de prueba, con su intervalo del 95 %. Los intervalos de dos sistemas se solapan, pero el de su diferencia, medida sobre los mismos remuestreos, excluye el cero.*

**Del par al centro.** El bloqueo elige qué pares de la cohorte comparar, el clasificador los puntúa, una agrupación los une y el diccionario de campus añade los institutos. El bloqueo conserva 613 de los 689 pares positivos de prueba (0,890). Pero, de extremo a extremo, la precisión cae a 0,050 con una exhaustividad de 0,974; sin la guarda, a 0,029. La agrupación es transitiva: basta una cadena de enlaces, cada uno entre nombres parecidos, para unir hospitales distintos. En la cohorte completa, el mayor centro resuelto reúne 3.255 de las 5.735 grafías distintas, rótulos de promotor incluidos. Según la tabla `sites` del perfil, entre ellas están las del 12 de Octubre, La Paz, el Clínico San Carlos, el Gregorio Marañón, el Virgen del Rocío y Vall d'Hebron, que la anotación separa.

![De las filas de centro a los centros resueltos](img/03_embudo_de_nombres.png)

*Figura 3. El embudo de la Entrega 2, ampliado: 2.812 nombres normalizados asignados a un centro forman 384 centros resueltos, uno de ellos encadenado.*

**Errores.** En prueba hay 75 uniones falsas y 256 perdidas; el bloqueo nunca propuso 76 de estas. El autor leyó las 20 uniones falsas con mayor puntuación y las 20 perdidas con menor puntuación, con una lista cerrada de categorías fijada antes de evaluar:

| Categoría | Uniones falsas | Uniones perdidas |
|---|---|---|
| `generic` | 20 | 0 |
| `abbreviation` | 0 | 13 |
| `campus` | 0 | 7 |

*Tabla 3. Lectura de los errores: `generic`, nombre genérico; `abbreviation`, sigla; `campus`, instituto o servicio frente a su hospital.*

Las uniones falsas emparejan nombres genéricos que solo se distinguen por la ciudad: 11 de las 20 incluyen «Complexo Hospitalario Universitario», que ni siquiera la nombra. Las perdidas son solo dos centros, con nombres sin ninguna palabra en común y puntuación 0,000: la sigla «IVO» frente a «Instituto Valenciano de Oncología», y «ICO Badalona» frente a «Hospital Germans Trias i Pujol», donde está ese servicio de oncología. La ciudad, excluida por mal informada, es candidata para la siguiente versión. Ninguna lectura pone en duda la anotación.

**Limitaciones.**
- El conjunto de prueba es pequeño: 64 centros.
- El intervalo frente a B3 en el estrato medio empieza en 0,007: la mejora es positiva, pero podría ser pequeña.
- Se escapan algunos rótulos de promotor (exhaustividad 0,833 en el estrato medio y 0,941 en la cola), que pasan por centros.
- La selección optimizó el F1 por pares, no la calidad de los centros que salen de agruparlos.

## 5. Decisión y uso en el producto

**Solución elegida.** La regresión logística, versión 2 del registro de modelos. Ganó con la regla fijada de antemano, es el modelo más sencillo y, en prueba, supera a las tres líneas base donde el producto más lo necesita: los nombres poco frecuentes, que son la mayoría.

**Qué mejora.** Frente a B3, la mejor línea base, el F1 en prueba sube de 0,628 a 0,723; la precisión, de 0,745 a 0,852, y la exhaustividad, de 0,543 a 0,628.

**¿Basta para el MVP? Todavía no.** El clasificador cumple; el sistema completo, no. En el ejemplo de perfil («Carcinoma, Non-Small-Cell Lung», 279 ensayos), el centro encadenado se atribuye 274. Las reglas fijadas antes de evaluar (ADR-017) impiden cambiar nada en esta entrega. La siguiente versión sustituirá la agrupación por otra que no encadene, por ejemplo aplicando la guarda a toda unión con un grupo grande, y se evaluará sobre un conjunto de prueba ya visto, lo que se declarará.

**Lo que consumirá el frontal.**

| Salida | Significado | Cautela |
|---|---|---|
| Puntuación de un par (0 a 1) y decisión con umbral 0,35 | Confianza en que son el mismo centro | No calibrada: refleja el equilibrio de clases del entrenamiento |
| Centro resuelto: identificador, nombre y grafías | Qué nombres trata el sistema como un hospital | Lo forma la agrupación, que hoy encadena hospitales distintos |
| Perfil de experiencia | Por centro e indicación (y fase, si se pide), el número de ensayos y sus NCT | Experiencia no es rendimiento; la cohorte es parcial; los nombres vacíos y los rótulos de promotor no tienen predicción |

La inferencia es por lotes: `scripts/predict_pairs.py` puntúa un fichero de pares con el campeón del registro de modelos. El notebook 02 reproduce la selección y el entrenamiento sin datos locales.

---

- [Notebook: el clasificador de pares](../../notebooks/02_pair_classifier.ipynb)
- [Selección de modelos](../../reports/model_selection.md), [entrenamiento](../../reports/training.md) y [evaluación](../../reports/er_evaluation.md)
- [Ejemplo de perfil de experiencia](../../reports/experience_profile.md)
- [Ficha del modelo](../model_card.md) y [registro de versiones](../../models/registry.json)
- [Gold de la Entrega 2: diccionario de datos](../data/data_dictionary.md)
- [Decisiones de diseño (ADR)](../plan/decisions.md)
