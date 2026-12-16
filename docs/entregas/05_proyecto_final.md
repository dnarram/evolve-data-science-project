# Proyecto de Data Science / IA

## Proyecto final — MVP funcional e integrado

> **Borrador.** El formato y la fecha de esta entrega están pendientes de confirmar con el profesor. Para cerrarla faltan la versión `1.0.0`, la etiqueta final y las dos publicaciones, que esperan la orden del autor.

| **Campo** | **Detalle** |
|---|---|
| Autor | David Naranjo Ramírez |
| Programa | Máster en Data Science e IA — Evolve Academy |
| Entrega | Proyecto final — MVP funcional e integrado |
| Fichero del repositorio | docs/entregas/05_proyecto_final.md |
| Repositorio | github.com/dnarram/evolve-data-science-project.git |
| Fecha | Diciembre de 2026 |
| Idea seleccionada | SiteForge |
| Decisión núcleo | Dado un protocolo (indicación y fase), qué centros españoles tienen experiencia demostrable en ensayos parecidos, y qué ensayos lo acreditan |
| Resultado | Una aplicación web en un contenedor, que sirve las páginas diseñadas en la Entrega 4 y una API JSON |
| Snapshot de datos | 2026-12-09T10:00:05 (fecha en que ClinicalTrials.gov procesó los datos) |

Esta entrega convierte el diseño de la [Entrega 4](04_diseno_frontal_ux.md) en una aplicación que funciona, con los datos de la [Entrega 2](02_datos_y_preparacion.md) y el modelo de la [Entrega 3](03_machine_learning.md).

## 1. Qué hace el MVP y para quién

**Para quién.** Para quien prepara la selección de centros de un ensayo clínico de oncología en un promotor pequeño o mediano, una CRO de tamaño medio o un grupo académico. La Entrega 4 describe a esa persona y su tarea.

**Qué hace.** Responde a una pregunta: dada una indicación y, si se quiere, una fase, qué centros españoles han participado en ensayos parecidos y cuáles son esos ensayos.

1. Buscar por indicación y fase.
2. Ver los centros, cada uno con los ensayos que acreditan su experiencia, enlazados al registro.
3. Abrir un centro y comprobar qué nombres del registro se le atribuyen.
4. Descargar la lista.

![La aplicación con la cohorte completa: 262 centros con experiencia en cáncer de pulmón no microcítico, con las cuatro cautelas y los ensayos que acreditan cada cifra](img/05_resultados.png)

Las mismas respuestas se ofrecen en una API JSON para otro programa, que además puntúa si dos nombres del registro son el mismo centro.

**Qué no hace.** No mide rendimiento: el registro no publica cuántos pacientes reclutó cada centro. No predice reclutamiento ni recomienda una cartera de centros; eso queda como trabajo futuro.

**Qué está hecho.** Todo lo que la Entrega 4 anunció para la presentación final: el recorrido completo, el detalle de cada centro, una página para los fallos del servicio y una aplicación web en un contenedor.

## 2. Cómo está construido y qué mide

**Las piezas.** Cada entrega aporta una:

- **Datos (Entrega 2).** Una cohorte de 3.185 ensayos de oncología con centros en España, extraída de la API pública de ClinicalTrials.gov y limpiada en tablas Parquet.
- **Modelo (Entrega 3).** Una regresión logística que puntúa si dos nombres del registro son el mismo centro, entrenada con nombres etiquetados a partir de una propuesta asistida, con una nota por nombre, que el autor revisó y aceptó, y gestionada con MLflow. Las Entregas 2 y 3 llaman manual a esa anotación; esto las corrige.
- **Centros (Entrega 4).** Una agrupación por enlace promedio sobre esas puntuaciones resuelve los 2.810 nombres distintos del registro en 921 centros.
- **Aplicación (esta entrega).** Un servicio FastAPI sirve el resultado en páginas y en la API, dentro de una imagen Docker.

**Qué calidad tiene el modelo.** Se evaluó una sola vez sobre los datos de prueba, en la Entrega 3. Su F1 fue de 0,723, frente a 0,628 de la mejor línea base sin entrenar, y la supera en los dos estratos que exigía la regla fijada de antemano (0,653 frente a 0,564, y 0,693 frente a 0,592), con intervalos que excluyen el cero.

**Cómo muestra su incertidumbre.**

- 138 centros llevan la marca △: pueden incluir más de un hospital.
- 478 parejas de centros llevan la marca ≈: tienen nombres parecidos que no se han unido, y sus ensayos no se suman.
- Cuatro cautelas fijas acompañan a la búsqueda y al detalle: experiencia no es rendimiento; cada cifra depende de qué nombres unió el modelo; los datos son parciales, porque faltan los ensayos que aún reclutan y solo el 70,6 % de las filas de centros lleva un nombre identificable; y los ensayos retirados no cuentan.

![El detalle de un centro: los nombres del registro que se le atribuyen, los nombres parecidos que no se han sumado y sus ensayos](img/05_detalle_de_centro.png)

**Qué se comprueba automáticamente.**

| Momento | Qué se comprueba | Si no coincide |
|---|---|---|
| Al construir la imagen | Que el modelo, entrenado de nuevo desde la anotación, es el del registro de modelos: misma huella de entrenamiento y mismo umbral, y métricas casi idénticas | La construcción falla |
| Al arrancar la aplicación | Que cada tabla es la que fijan los manifiestos versionados, y el modelo el que resolvió los centros | La aplicación no arranca |
| En cada cambio del código | Pruebas, estilo, tipos, cobertura mínima del 90 %, los dos cuadernos, dependencias vulnerables, secretos, y que la imagen se construye y responde | La comprobación falla, visible en la *pull request* |

**Otras garantías.**

- El contenedor se ejecuta sin privilegios y no contiene datos de la cohorte ni la anotación.
- Un nombre del registro que lleva el título de un médico no se muestra en las páginas, ni en la API, ni en los logs.
- Las páginas funcionan sin JavaScript.
- Una prueba contrasta cada cifra de este documento con los ficheros versionados de donde sale.

## 3. Cómo ejecutarlo y qué probar

**Con Docker, sin nada más.** La imagen se construye solo con lo que hay en el repositorio y sirve una demostración con 25 ensayos reales:

```bash
docker build -t siteforge .
docker run --rm -p 8000:8000 siteforge     # abrir http://localhost:8000
curl -s localhost:8000/health              # qué datos se sirven, de qué fecha
curl -s localhost:8000/api/pairs -H 'content-type: application/json' \
     -d '{"name_a": "Hospital Vall d Hebron", "name_b": "Vall d Hebron University Hospital"}'
```

Las cifras de este documento son de la cohorte completa. La demostración resuelve 94 nombres en 71 centros y lo avisa en sus páginas; para probarla, busque «Breast Neoplasms».

**Con la cohorte completa.** Son una descarga y un comando. El extracto congelado del registro está adjunto a la versión (*release*) `entrega-03` del repositorio:

```bash
curl -L -O https://github.com/dnarram/evolve-data-science-project/releases/download/entrega-03/studies.jsonl.gz
uv run python scripts/prepare_cohort.py studies.jsonl.gz
uv run siteforge serve
```

El comando comprueba que el fichero es el extracto esperado antes de escribir nada. Después construye las tablas, entrena el modelo y resuelve los centros, en torno a un minuto en un portátil. Cada paso se compara con su fichero versionado, y el comando se detiene en el primero que no coincida.

## 4. Qué cambió desde la Entrega 4

**Del mockup a la aplicación.** Las páginas salen de las plantillas del mockup, con tres añadidos: el aviso de demostración, una cuarta cautela y la procedencia de los datos al pie. El mockup sigue en el repositorio tal como se entregó.

**Los ensayos retirados ya no cuentan como experiencia.** La Entrega 4 lo dejó como decisión pendiente. Un ensayo que el registro da por retirado se canceló antes de reclutar a nadie, así que no acredita experiencia de ningún centro.

- **La regla** lee el estado que publica el registro, no el número de pacientes. Un ensayo terminado antes de tiempo sí reclutó, y se sigue contando.
- **En la cohorte** quedan fuera 24 ensayos retirados con algún centro identificado. La interfaz lo declara en la cuarta cautela.
- **En el ejemplo de la Entrega 4**, cáncer de pulmón no microcítico, se pasa de 264 centros en 279 ensayos a 262 centros en 276 ensayos. Cambian de cifra 16 centros, ninguno en más de 2 ensayos, y 2 de ellos se quedan sin ninguno y salen del ejemplo ([fichero](../../reports/withdrawn_effect.json)).

**Lo que no cambió.** El clasificador, la manera de formar los centros y la anotación son los de la Entrega 4. Ningún fichero de evaluación ha cambiado desde la etiqueta `entrega-04`.

**Lo que se añadió alrededor.**

| Pieza | Qué hace |
|---|---|
| Imagen y Compose | Un solo servicio, con usuario sin privilegios y comprobación de salud |
| Logs | Una línea JSON por petición y por par puntuado |
| Métrica | Peticiones por ruta y estado, y el histograma de puntuaciones, derivados de los logs |
| Deriva y alerta | Comparación de las puntuaciones de nombres nuevos del registro con las de la cohorte |
| Reentrenamiento | Manual, con sus desencadenantes y sus pasos escritos |
| Publicación | Ensayada: el paquete se publicó en TestPyPI y se instaló desde allí, y su contenido está probado. Las dos publicaciones reales esperan la orden del autor |

## 5. La rúbrica MLOps, con su evidencia

El proyecto se diagnostica con la rúbrica de madurez MLOps del curso: un ítem vale si se cumple y se puede verificar en el repositorio. El [detalle ítem a ítem](../plan/rubric-checklist.md) da la evidencia de cada uno.

**Qué aplica.** La base profesional, el ciclo de vida del modelo y la observabilidad: 72 ítems. La rúbrica lista 40 de base profesional y su tabla de recuento dice 39; aquí se cuentan los 40. LLMOps no aplica, porque el proyecto no usa ningún modelo de lenguaje. La operación tampoco, porque no hay nada desplegado ni programado; consultado, el profesor dejó la decisión al autor. Si se contase, serían 6 ítems más.

| Bloque | Cumplidos | Evidencia principal |
|---|---|---|
| Estructura del proyecto | 14 de 14 | Paquete instalable, pruebas, datos, cuadernos y scripts, cada uno en su carpeta |
| Documentación | 13 de 13 | README con entorno, entrenamiento, predicción, Docker, rutas y arquitectura; ficha del modelo |
| Reproducibilidad | 5 de 5 | Dependencias fijadas; manifiestos con huellas; extracto congelado descargable |
| Empaquetado con Docker | 5 de 5 | La CI construye la imagen, la arranca y lee la ruta `/health` |
| Publicación | 1 de 3 | Repositorio público. Faltan el paquete en PyPI y la imagen en Docker Hub |
| Seguimiento de experimentos | 5 de 5 | MLflow y ficheros versionados; la primera versión registrada es una línea base |
| Gestión y promoción | 5 de 5 | Alias de campeón y aspirante (*champion*, *challenger*); una regla escrita decide la promoción |
| Inferencia consumible | 6 de 6 | API tipada con pruebas, entrada inválida rechazada y latencia acotada |
| CI con controles de calidad | 10 de 10 | Cada control hace fallar la ejecución |
| Observabilidad | 6 de 6 | Logs, métrica, alerta probada, deriva y estrategia de reentrenamiento |

**Recuento.** Se cumplen 70 de los 72 ítems: 9,7 sobre 10. Con las dos publicaciones serían los 72.

**Quién lo ha contado.** Una revisión independiente auditó el repositorio ítem a ítem y un clon limpio en Linux siguió el README. La revisión dio 69 por cumplidos y uno por dudoso: faltaba el comando para servir la demostración sin Docker. Se corrigió, junto con el resto de sus hallazgos. Señaló también que la rama principal no estaba protegida; desde entonces exige las dos comprobaciones de la CI, también a los administradores.

**Dos advertencias sobre la evidencia.**

- **El tráfico es simulado.** Nadie ha usado la aplicación. La métrica sale de repetir contra el servicio las búsquedas y los pares de la muestra. La deriva compara un extracto posterior del registro con la cohorte.
- **La primera medida de deriva dice poco.** El extracto posterior se tomó cinco días después y contiene 3 nombres nuevos. Se puntuaron los 2.492 pares que contienen alguno, frente a los 782.683 de la cohorte. El índice fue 0,025 y la alerta, fijada en 0,25, no saltó ([informe](../../reports/drift.md)). Eso demuestra que la comprobación funciona con datos reales, no que el modelo sea estable en el tiempo.

## 6. Límites y trabajo futuro

**No se ha probado con usuarios.** El diseño procede de la experiencia del autor en operaciones de ensayos clínicos.

**Una cifra puede quedarse corta.** Revisada sobre los datos de prueba ya vistos, la agrupación elegida acierta en seis de cada siete pares que une (precisión de 0,857; intervalo de 0,630 a 0,987), pero deja sin unir la mitad de los pares de nombres de un mismo hospital (exhaustividad de 0,495; intervalo de 0,353 a 0,686). Por eso existe la marca ≈.

**Cómo se eligió la agrupación.** La regla que la eligió se fijó conociendo ya los resultados de la Entrega 3, así que no es un prerregistro. Sus cifras sobre los datos de prueba son un análisis posterior a la evaluación y no una segunda evaluación.

**Lo que el modelo entrenado aporta al sistema completo no está demostrado.** Con 64 centros de prueba, el sistema completo con el modelo entrenado no se distingue del mismo sistema alimentado por la línea base B3 (diferencia 0,049, intervalo de −0,036 a 0,134): lo que el modelo aporta al sistema completo no está demostrado. Es un análisis posterior sobre datos de prueba ya vistos. Alimentada por B3, la misma agrupación acierta más en lo que une (precisión de 0,932 frente a 0,857) y une menos (exhaustividad de 0,419 frente a 0,495).

**La marca △ separa poco.** Con las etiquetas de entrenamiento, la precisión de los pares es de 0,987 dentro de los centros marcados y de 0,995 fuera de ellos. La marca dice dónde mirar, no que haya un error.

**Un solo anotador.** Las etiquetas son del autor, sin una segunda persona que mida el acuerdo.

**No está desplegado.** Se ejecuta en una máquina, como proceso o como contenedor. La imagen que se publicará es para una sola arquitectura y ocupa más de un gigabyte, casi todo librerías científicas.

**Pendientes de la interfaz.** Las indicaciones están en inglés, como las publica el registro. En pantallas estrechas la tabla se desplaza de lado. El detalle de un centro marcado con △ no dice qué grupos de nombres lo forman.

**Trabajo futuro.** Buscar un centro por su nombre, sinónimos en español de las indicaciones, pruebas con usuarios y, fuera del alcance de este MVP, la predicción de reclutamiento.

---

- [README](../../README.md): cómo ejecutar cada paso, las rutas de la aplicación y la arquitectura
- [Rúbrica, ítem a ítem](../plan/rubric-checklist.md), con la auditoría
- [Ficha del modelo](../model_card.md) y [estrategia de reentrenamiento](../retraining.md)
- [Efecto de excluir los ensayos retirados](../../reports/withdrawn_effect.json) y [medida de deriva](../../reports/drift.md)
- [Elección de la agrupación](../../reports/clustering_selection.md) y [análisis posterior a la evaluación](../../reports/er_post_evaluation.md)
- [Decisiones de diseño (ADR)](../plan/decisions.md): ADR-013 (alcance), ADR-018 (frontal), ADR-019 (servicio, imagen y publicación) y ADR-020 (observabilidad)
