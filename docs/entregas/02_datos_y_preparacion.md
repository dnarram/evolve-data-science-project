# Proyecto de Data Science / IA

## Entrega 2 — Datos y preparación

| **Campo** | **Detalle** |
|---|---|
| Autor | David Naranjo Ramírez |
| Programa | Máster en Data Science e IA — Evolve Academy |
| Entrega | Entrega 2 — Datos y preparación |
| Fichero del repositorio | docs/entregas/02_datos_y_preparacion.md |
| Repositorio | github.com/dnarram/evolve-data-science-project.git |
| Fecha | Diciembre de 2026 |
| Idea seleccionada | SiteForge |
| Decisión núcleo | Dado un protocolo (indicación y fase), qué centros españoles tienen experiencia demostrable en ensayos parecidos, y qué ensayos lo acreditan |
| Métrica de demostración | Precisión, exhaustividad y F1 por pares de un clasificador («¿son el mismo centro?») sobre nombres anotados que no ha visto, frente a tres líneas base (nombre exacto, solo normalización, similitud sin entrenar); y cobertura: filas con nombre identificable. El clasificador se medirá al modelar |
| Snapshot de datos | 2026-12-09T10:00:05 (fecha en que ClinicalTrials.gov procesó los datos) |

La revisión de la Entrega 1 pidió una única decisión como núcleo del MVP, demostrada de forma sólida y medible y con un componente relevante de datos; el profesor añadió después que prefería un componente entrenado con etiquetas. Por eso, la predicción del reclutamiento, la clasificación de los ensayos parados, la elección de una cartera de centros y la interfaz quedan como trabajo futuro; esta entrega prepara los datos de una sola cosa: saber qué nombres del registro son el mismo centro.

Dos cambios respecto a la Entrega 1: la fuente es ahora la API oficial del registro, no su copia relacional AACT; y la tasa de reclutamiento por centro deja de ser el objetivo, porque el registro publica el reclutamiento por ensayo, no por centro.

**Estado.** El flujo de datos está construido y probado de extremo a extremo. De los 476 nombres de la muestra están anotados los 276 más frecuentes; los otros 200 siguen sin etiquetas.

## 1. Qué datos necesita el producto

**Una observación** es la participación de un centro en un ensayo: una fila por cada centro que un ensayo declara en el registro. El perfil de experiencia de un centro son sus participaciones en una indicación, con los identificadores de ensayo (NCT) que las acreditan.

**El obstáculo** es que el registro no tiene identificador de centro: cada ensayo escribe el nombre a su manera. Por eso la unidad del modelo es otra: **un par de nombres de centro, con la etiqueta «mismo centro» o «centros distintos»**.

| | Datos | Para qué |
|---|---|---|
| Imprescindible | Identificador del ensayo; nombre del centro tal como se registró; país; indicación (términos MeSH); fase; fecha de inicio | Construir el perfil de experiencia y justificarlo con los NCT |
| Imprescindible | Identidad, anotada a mano, de una muestra de nombres | Etiquetar los pares de entrenamiento y de evaluación |
| Deseable | Ciudad, región, código postal y coordenadas; catálogo oficial de hospitales | Ayudan a anotar y a decidir qué nombres comparar; nunca prueban la identidad |
| No se usa | La cifra de reclutamiento, la duración y el motivo de parada; contactos e investigadores | No sirven a la decisión núcleo; los datos de personas no se solicitan |

**Granularidad e histórico.** Centro × ensayo. La cohorte son los ensayos intervencionistas de oncología con algún centro en España, iniciados a partir de 2010, con reclutamiento real y fecha de fin: 3.185 ensayos y 21.511 filas de centro. «Oncología» es aquí lo que el registro indexa bajo el árbol MeSH *Neoplasms*, que incluye también unos pocos tumores benignos. Se acota a un país y a un área para poder comprobar a mano la identidad de los centros.

## 2. Fuentes reales y viabilidad

| Fuente | Tipo y acceso | Cobertura | Actualización | Estabilidad | Alternativa |
|---|---|---|---|---|---|
| **API v2 de ClinicalTrials.gov** (principal) | API pública, sin cuenta ni clave | Todo el registro; la cohorte se filtra en código | Diaria | API oficial y versionada (2.0.5); el flujo se detiene si cambia lo que devuelve | AACT; además, la muestra y los manifiestos versionados |
| **AACT** (copia equivalente) | Base PostgreSQL alojada, con cuenta gratuita | El mismo registro, en tablas relacionales | Diaria | En diciembre rechazó repetidamente credenciales válidas: por eso no es la principal | La API |
| **Catálogo Nacional de Hospitales** (auxiliar) | Fichero del Ministerio de Sanidad; consulta manual | Solo hospitales con camas, no institutos de investigación | Anual: situación a 31 de diciembre | Alta: fuente oficial | Anotar sin código de catálogo: la identidad no depende de él |
| **Anotación manual** (datos propios) | CSV versionado en el repositorio | Muestra estratificada de 476 de los 5.735 nombres; anotados los 276 más frecuentes | Manual, según avanza el autor | Sorteo único: ningún script lo repite ni modifica el fichero | Sin sustituto; si queda incompleta, se evalúa con lo anotado y se declara |

Cada extracción queda fijada por un manifiesto versionado (fecha de los datos, búsqueda, filtros y recuentos) y por una huella (hash) de su contenido. El embudo: de 6.046 ensayos de oncología con algún centro en España quedan 5.361 intervencionistas, 3.885 con reclutamiento real, 3.186 iniciados desde 2010 y 3.185 con fecha de fin. Una extracción nueva trae los datos del día; lo reproducible con exactitud es la muestra versionada, y la cohorte si se conserva el extracto que la huella identifica.

## 3. Uso, privacidad y datos personales

**Condiciones de uso.** Los datos de ClinicalTrials.gov son gratuitos y abiertos. Sus condiciones (actualizadas el 31 de enero de 2023) piden, al redistribuirlos, citar la fuente, mostrar la fecha en que el registro los procesó, describir las modificaciones y mantenerlos al día, y prohíben reclamar derechos sobre ellos. El repositorio cita fuente y fecha en `data/README.md`, en el informe de calidad y en cada manifiesto; solo modifica por selección (ensayos y campos; ningún valor cambia); y aplica la licencia MIT solo al código. Una copia fija no puede estar al día: se presenta como foto fechada, con el comando que la regenera.

**Datos personales.** El registro contiene nombres, teléfonos y correos de contactos e investigadores. SiteForge trabaja a nivel de institución, así que **no se solicitan**: la extracción pide una lista cerrada de campos, y una prueba falla si aparece un campo de persona. Caso límite: 137 filas (88 nombres) llevan un título como «Dr.» porque el hospital se llama así; se conservan como los publica el registro, sin cruzarlos con otras fuentes ni listarlos en los informes.

**Minimización.** La cifra de reclutamiento solo sirve para filtrar la cohorte y no pasa de Bronze. El catálogo de hospitales permite la reproducción no comercial citando la fuente; su fichero no se versiona.

## 4. Del dato bruto al dato utilizable

```mermaid
flowchart LR
    API[API de ClinicalTrials.gov] --> B[Bronze<br/>registros tal como llegan]
    B --> S[Silver<br/>tres tablas con tipos]
    S --> G[Gold<br/>cuatro tablas]
    A[Anotación manual<br/>y reparto por centro] --> G
```

| Capa | Qué es | Dónde | Filas |
|---|---|---|---|
| **Bronze** | Los registros de la cohorte tal como los devuelve la API, con su manifiesto y su huella | `data/bronze/`, sin versionar; una muestra de 25 ensayos en `data/sample/` | 3.185 ensayos |
| **Silver** | `trials`, `facility_rows` y `trial_conditions`: lo mismo, con tipos y comprobaciones | `data/silver/` | 3.185 · 21.511 · 40.521 |
| **Gold** | Las cuatro tablas que consume la fase de modelado | `data/gold/` | Ver más abajo |

**Silver cambia tipos, nunca valores, y no elimina filas: las marca.** Un contrato por tabla (columnas, tipos y valores admitidos) detiene el flujo si se incumple; la cohorte completa los pasa todos. La normalización de nombres y la fusión de repeticiones se hacen al construir Gold.

| Problema | Regla | Efecto medido |
|---|---|---|
| Fechas como texto, a veces solo con mes | Tipo fecha y una columna con su precisión; sin día, cuenta el día 1 | 497 fechas de inicio y 526 de fin solo con mes |
| Nombre de centro vacío | La fila se conserva, marcada `blank` | 1.007 filas (4,7 %) |
| Rótulo de promotor en lugar del nombre («Research Site») | Marcada `masked` con una lista cerrada de patrones; nunca se empareja | 5.323 filas (24,7 %) en 887 ensayos |
| Columnas casi vacías | No se imputan; la que llega siempre vacía no pasa a Silver | La región falta en el 77,2 % de las filas; la situación de reclutamiento del centro, en el 100 % |
| Repeticiones | Un centro que un ensayo incluye dos veces cuenta como una | Ninguna fila idéntica repetida; 78 repeticiones con otra grafía, fusionadas en `site_trials` |
| Un mismo hospital con cientos de grafías | Normalización determinista: apóstrofos, códigos del promotor, servicio añadido al nombre, acentos y formas jurídicas | De 5.735 nombres distintos a 3.608 |
| Ciudad y coordenadas poco fiables | Se miden, no se corrigen, y nunca prueban la identidad | Un solo punto de Madrid reúne 5.400 filas y 1.457 nombres |

![De las filas de centro a los nombres normalizados](img/02_nombres_de_centro.png)

*Figura 1. Las 21.511 filas de centro (1.007 sin nombre) se escriben con 5.735 nombres distintos, rótulos de promotor incluidos; la normalización los reduce a 3.608. Unir el resto es el trabajo del clasificador.*

| Tabla Gold | Una fila es… | Columnas principales | Para qué se usará | Filas |
|---|---|---|---|---|
| `site_names` | Un nombre de centro distinto | Nombre, nombre normalizado, apariciones, estrato (según su frecuencia), si es un rótulo de promotor | Los nombres que el modelo resolverá; de aquí se sorteó la muestra a anotar | 5.735 |
| `name_pairs` | Un par de nombres anotados del mismo conjunto | Los dos nombres, sus centros anotados, la etiqueta `same_site`, el conjunto `split` y el estrato del par | Entrenar (`train`) y evaluar (`test`) el clasificador | 14.952 (solo estrato frecuente) |
| `site_trials` | La participación de un centro en un ensayo | Clave de centro, NCT, fecha de inicio, fase | El perfil de experiencia | 15.103 |
| `trial_conditions` | Un término MeSH de un ensayo | NCT, término, origen (propio del ensayo o más general) | Filtrar la experiencia por indicación | 40.521 |

La clave de centro es, por ahora, el nombre normalizado; el clasificador la sustituirá por la identidad resuelta. De las 21.511 filas, 15.181 tienen un nombre identificable: es la **cobertura**, el 70,6 %. Quedan fuera 1.007 sin nombre y 5.323 enmascaradas; al contar una sola vez las 78 filas en que un ensayo repite un centro, `site_trials` queda en 15.103 filas.

**Etiquetas y reparto.** Las etiquetas salen de una muestra de 476 nombres, estratificada por frecuencia: los 276 que aparecen 10 veces o más, 100 de los 1.332 que aparecen de 2 a 9 veces y 100 de los 4.127 que aparecen una vez. El autor asigna a cada nombre su centro; dos nombres del mismo centro forman un par positivo, y dos de centros distintos, uno negativo. El reparto es **por centro, no por par**: cada centro va entero a entrenamiento (40 %) o a prueba (60 %), para evaluar con centros que el modelo no ha visto (más prueba que entrenamiento: el modelo es sencillo y lo escaso es la evaluación). **Estado actual: 276 de los 476 nombres anotados, todo el estrato frecuente.** 241 nombran uno de 79 centros y forman los pares; 26 son rótulos de promotor y 9 son ambiguos: designan más de un centro. El reparto deja 32 centros en entrenamiento (4.656 pares, 239 positivos) y 47 en prueba (10.296 pares, 284 positivos). **Los estratos medio y de cola, 200 nombres, siguen sin etiquetas**: hoy una evaluación solo cubriría los nombres frecuentes. En esta entrega no se entrena ningún modelo.

**Para reproducirlo:**

```bash
uv sync
uv run siteforge pipeline --source sample    # sin red: 25 ensayos versionados
uv run python scripts/extract_bronze.py && uv run siteforge pipeline --source bronze    # la cohorte completa
```

Dos ejecuciones sobre la misma entrada producen el mismo manifiesto, byte a byte; el notebook enlazado al final recorre el flujo.

## 5. Riesgos y limitaciones

- **Dato que falta.** El registro no identifica los centros ni publica el reclutamiento por centro: la identidad se infiere de los nombres, y el MVP perfila centros en vez de predecir su reclutamiento.
- **Sesgo.** Solo el 70,6 % de las filas tiene un nombre identificable, y la cohorte conserva 3.185 de 6.046 ensayos: faltan sobre todo los que aún no han comunicado su reclutamiento real, es decir, la experiencia reciente.
- **Pocas etiquetas.** Solo las tienen los nombres frecuentes; los menos repetidos, la mayoría de los 5.735, no. Los pares positivos son pocos y dependientes entre sí; los resultados se darán por estrato y con intervalos.
- **Interpretación.** Experiencia no es rendimiento: el perfil dice dónde ha trabajado un centro, no cuántos pacientes reclutará.
- **Si falla la fuente.** La muestra y los manifiestos versionados mantienen el flujo ejecutable; AACT, si recupera el acceso, es una copia equivalente del registro.

---

- [Informe de calidad de datos](../../reports/eda_data_quality.md)
- [Diccionario de datos](../data/data_dictionary.md)
- [Notebook: de Bronze a Gold](../../notebooks/01_bronze_to_gold.ipynb)
- [Decisiones de diseño (ADR)](../plan/decisions.md)
- [Ejecuciones de integración continua](https://github.com/dnarram/evolve-data-science-project/actions)
