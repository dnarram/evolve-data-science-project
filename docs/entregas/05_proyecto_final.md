# Proyecto de Data Science / IA

## Proyecto final — MVP funcional e integrado

> **Borrador.** El formato y la fecha de esta entrega están pendientes de confirmar con el profesor. La auditoría independiente contra la rúbrica todavía no se ha hecho: el recuento del apartado 4 es la lectura del autor.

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
| Resultado | Una aplicación web en un contenedor, que sirve las páginas diseñadas en la Entrega 4 y una interfaz para otros programas |
| Snapshot de datos | 2026-12-09T10:00:05 (fecha en que ClinicalTrials.gov procesó los datos) |

Esta entrega convierte el diseño de la [Entrega 4](04_diseno_frontal_ux.md) en una aplicación que funciona, con los datos de la [Entrega 2](02_datos_y_preparacion.md) y el modelo de la [Entrega 3](03_machine_learning.md).

## 1. Qué hace el MVP y para quién

**Para quién.** Para quien prepara la selección de centros de un ensayo clínico de oncología en un promotor pequeño o mediano, una CRO de tamaño medio o un grupo académico. La Entrega 4 describe a esa persona y su tarea.

**Qué hace.** Responde a una pregunta: dada una indicación y, si se quiere, una fase, qué centros españoles han participado en ensayos parecidos y cuáles son esos ensayos. El recorrido es el que se diseñó:

1. Buscar por indicación y fase.
2. Ver los centros, cada uno con los ensayos que acreditan su experiencia, enlazados al registro.
3. Abrir un centro y comprobar qué nombres del registro se le atribuyen.
4. Descargar la lista.

Las mismas respuestas se ofrecen en formato JSON para otro programa. Esa interfaz también puntúa, a petición, si dos nombres del registro son el mismo centro.

**Con qué datos.** Con una cohorte de 3.185 ensayos de oncología con centros en España. El registro nombra sus centros con 2.810 nombres distintos, una vez normalizados, que el producto resuelve en 921 centros. Los une un clasificador de pares entrenado con nombres anotados a mano por el autor.

**Qué enseña de su propia incertidumbre.** El producto no esconde lo que no sabe:

- 138 centros llevan la marca △: pueden incluir más de un hospital.
- 478 parejas de centros llevan la marca ≈: tienen nombres parecidos que no se han unido, y sus ensayos no se suman.
- Cuatro cautelas fijas acompañan a todas las páginas.

**Qué no hace.** No mide rendimiento: el registro no publica cuántos pacientes reclutó cada centro, así que experiencia no es rendimiento. No predice reclutamiento ni recomienda una cartera de centros; eso queda como trabajo futuro.

## 2. Cómo ejecutarlo

**Con Docker, sin nada más.** La imagen se construye solo con lo que hay en el repositorio y sirve una demostración con 25 ensayos reales:

```bash
docker build -t siteforge .
docker run --rm -p 8000:8000 siteforge     # abrir http://localhost:8000
```

Todas las páginas avisan de que es una demostración, y el punto de salud dice qué datos se sirven, de qué fecha y con qué huella.

**Con la cohorte completa.** Son una descarga y un comando. El extracto congelado del registro está adjunto a la publicación `entrega-03` del repositorio:

```bash
curl -L -O https://github.com/dnarram/evolve-data-science-project/releases/download/entrega-03/studies.jsonl.gz
uv run python scripts/prepare_cohort.py studies.jsonl.gz
uv run siteforge serve
```

El comando comprueba que el fichero es el extracto esperado antes de escribir nada. Después construye las tablas, entrena el modelo y resuelve los centros. Cada paso se compara con su registro versionado, y el comando se detiene en el primero que no coincida.

**Qué se comprueba solo.**

| Momento | Qué se comprueba | Si no coincide |
|---|---|---|
| Al construir la imagen | Que el modelo entrenado es el del registro de modelos: misma huella de entrenamiento y mismo umbral, y métricas casi idénticas | La construcción falla |
| Al arrancar la aplicación | Que cada tabla es la que fijan los manifiestos, y el modelo el que resolvió los centros | La aplicación no arranca |
| En cada cambio del código | Pruebas, estilo, tipos, cobertura mínima del 90 %, dependencias vulnerables, secretos, y que la imagen se construye y responde | La comprobación falla, a la vista en la propuesta de cambio |

## 3. Qué cambió desde la Entrega 4

**Del mockup a la aplicación.** Las páginas son las mismas plantillas que generaron el mockup, ahora servidas por una aplicación que responde a cualquier búsqueda y abre cualquier centro. El mockup sigue en el repositorio tal como se entregó.

**Los ensayos retirados ya no cuentan como experiencia.** La Entrega 4 lo dejó como decisión pendiente. Un ensayo que el registro da por retirado se canceló antes de reclutar a nadie, así que no acredita experiencia de ningún centro.

- **La regla** lee el estado que publica el registro, no el número de pacientes. Un ensayo terminado antes de tiempo sí reclutó, y se sigue contando.
- **En la cohorte** quedan fuera 24 ensayos retirados. La interfaz lo declara en una cautela fija.
- **En el ejemplo de la Entrega 4**, cáncer de pulmón no microcítico, se pasa de 264 centros en 279 ensayos a 262 centros en 276 ensayos. Cambian de cifra 16 centros, ninguno en más de 2 ensayos, y 2 de ellos se quedan sin ninguno y salen del ejemplo ([registro](../../reports/withdrawn_effect.json)).

**La aplicación dice qué sirve.** Cada página y el punto de salud indican si los datos son la muestra o la cohorte, su fecha y la huella del manifiesto.

**Lo que no cambió.** El clasificador, la manera de formar los centros y la anotación son los de la Entrega 4. Los datos de prueba no se han vuelto a usar.

**Lo que se añadió alrededor.**

| Pieza | Qué hace |
|---|---|
| Imagen y Compose | Un solo servicio, con usuario sin privilegios y comprobación de salud |
| Registros de actividad | Una línea JSON por petición y por par puntuado; un nombre con título de médico nunca se escribe en claro |
| Métrica | Peticiones por ruta y estado, y el histograma de puntuaciones, derivados de esos registros |
| Deriva y alerta | Comparación de las puntuaciones de nombres nuevos del registro con las de la cohorte |
| Reentrenamiento | Manual, con sus desencadenantes y sus pasos escritos |
| Publicación | Preparada y probada, pendiente de la orden del autor |

## 4. La rúbrica MLOps, con su evidencia

El proyecto se diagnostica con la rúbrica de madurez MLOps del curso: un ítem vale si se cumple y se puede verificar en el repositorio. El [detalle ítem a ítem](../plan/rubric-checklist.md) da la evidencia de cada uno.

**Qué aplica.** La base profesional, el ciclo de vida del modelo y la observabilidad: 72 líneas. No aplican la operación, porque no hay nada desplegado más allá de un contenedor en local, ni LLMOps, porque el proyecto no usa ningún modelo de lenguaje.

| Bloque | Cumplidos | Evidencia principal |
|---|---|---|
| Estructura del proyecto | 14 de 14 | Paquete instalable, pruebas, datos, cuadernos y scripts, cada uno en su carpeta |
| Documentación | 13 de 13 | README con entorno, entrenamiento, predicción, Docker, rutas y arquitectura; ficha del modelo |
| Reproducibilidad | 5 de 5 | Dependencias fijadas; manifiestos con huellas; extracto congelado descargable |
| Empaquetado con Docker | 5 de 5 | La CI construye la imagen, la arranca y lee su punto de salud |
| Publicación | 1 de 3 | Repositorio público. El paquete y la imagen esperan la orden del autor |
| Seguimiento de experimentos | 5 de 5 | MLflow y registros versionados; la primera versión registrada es una línea base |
| Gestión y promoción | 5 de 5 | Alias de campeón y aspirante; una regla escrita decide la promoción |
| Inferencia consumible | 6 de 6 | Interfaz tipada con pruebas, entrada inválida rechazada y latencia acotada |
| CI con controles de calidad | 10 de 10 | Cada control hace fallar la ejecución |
| Observabilidad | 6 de 6 | Registros, métrica, alerta probada, deriva y estrategia de reentrenamiento |

**Recuento.** Se cumplen 70 de las 72 líneas. Las 2 que faltan son las publicaciones, que están preparadas: con ellas serían 72. El resumen de la propia rúbrica cuenta una línea menos en la base profesional de las que lista; aquí se cuentan todas.

**Dos advertencias sobre la evidencia.**

- **El tráfico es simulado.** Nadie ha usado la aplicación. La métrica sale de repetir contra el servicio las búsquedas y los pares de la muestra. La deriva compara un extracto posterior del registro con la cohorte.
- **La primera medida de deriva dice poco.** El extracto posterior es de cinco días después y trae 3 nombres nuevos. Se puntuaron los 2.492 pares que contienen alguno, frente a los 782.683 de la cohorte. El índice fue 0,025 y la alerta, fijada en 0,25, no saltó ([registro](../../reports/drift.md)). Eso demuestra que la comprobación funciona con datos reales, no que el modelo sea estable en el tiempo.

## 5. Límites

**No se ha probado con usuarios.** El diseño procede de la experiencia del autor en operaciones de ensayos clínicos.

**Una cifra puede quedarse corta.** Revisada sobre los datos de prueba ya vistos, la manera elegida de formar los centros une hospitales distintos pocas veces (precisión de 0,857), pero deja sin unir la mitad de los nombres de un mismo hospital (exhaustividad de 0,495). Por eso existe la marca ≈.

**Cómo se eligió esa manera.** La regla que la eligió se fijó conociendo ya los resultados de la Entrega 3, así que no es un prerregistro. Sus cifras sobre los datos de prueba son un análisis posterior a la evaluación y no una segunda evaluación.

**No está desplegado.** Se ejecuta en una máquina, como proceso o como contenedor. La imagen que se publicará es para una sola arquitectura y ocupa más de un gigabyte, casi todo librerías científicas.

**La interfaz tiene pendientes.** Las indicaciones están en inglés, como las publica el registro. En pantallas estrechas la tabla se desplaza de lado. El detalle de un centro marcado con △ no dice qué grupos de nombres lo forman.

**Trabajo futuro.** Buscar un centro por su nombre, sinónimos en español de las indicaciones, pruebas con usuarios y, fuera del alcance de este MVP, la predicción de reclutamiento.

---

- [README](../../README.md): cómo ejecutar cada paso, las rutas de la aplicación y la arquitectura
- [Rúbrica, ítem a ítem](../plan/rubric-checklist.md)
- [Ficha del modelo](../model_card.md) y [estrategia de reentrenamiento](../retraining.md)
- [Efecto de excluir los ensayos retirados](../../reports/withdrawn_effect.json) y [medida de deriva](../../reports/drift.md)
- [Elección de la agrupación](../../reports/clustering_selection.md) y [análisis posterior a la evaluación](../../reports/er_post_evaluation.md)
- [Decisiones de diseño (ADR)](../plan/decisions.md): ADR-013 (alcance), ADR-018 (frontal), ADR-019 (servicio, imagen y publicación) y ADR-020 (observabilidad)
