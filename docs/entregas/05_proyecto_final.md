# Proyecto de Data Science / IA

## Proyecto final — MVP funcional e integrado

| **Campo** | **Detalle** |
|---|---|
| Autor | David Naranjo Ramírez |
| Programa | Máster en Data Science e IA — Evolve Academy |
| Entrega | Proyecto final — MVP funcional e integrado |
| Fichero del repositorio | docs/entregas/05_proyecto_final.md |
| Repositorio | github.com/dnarram/evolve-data-science-project.git |
| Fecha | Diciembre de 2026 |
| Idea seleccionada | SiteForge |
| Decisión núcleo | Dado un protocolo (indicación y fase), qué centros españoles tienen participación registrada en ensayos parecidos, y en qué ensayos |
| Resultado | Una aplicación web en un contenedor, que sirve las páginas diseñadas en la Entrega 4 y una API JSON, con la versión 3 del sistema |
| Snapshot de datos | 2026-12-15T10:00:05 (fecha en que ClinicalTrials.gov procesó los datos de la versión 3) |

Esta entrega convierte el diseño de la [Entrega 4](04_diseno_frontal_ux.md) en una aplicación que funciona, con los datos de la [Entrega 2](02_datos_y_preparacion.md) y el modelo de la [Entrega 3](03_machine_learning.md), y la lleva a una tercera versión evaluada sobre nombres nuevos.

## 1. Qué hace el MVP y para quién

**Para quién.** Para quien prepara la selección de centros de un ensayo clínico de oncología en un promotor pequeño o mediano, una CRO de tamaño medio o un grupo académico.

**Qué hace.** Responde a una pregunta: dada una indicación y, si se quiere, una fase, qué centros españoles tienen participación registrada en ensayos parecidos y cuáles son esos ensayos.

1. Buscar por indicación y fase.
2. Ver los centros, cada uno con los ensayos del registro en que figura, enlazados al registro.
3. Abrir un centro y comprobar qué nombres del registro reúne y en qué municipios se registraron.
4. Descargar la lista.

![La página de resultados con la versión 3: los avisos y los centros de una indicación, con sus nombres del registro, sus municipios y sus ensayos](img/05_resultados.png)

Una API JSON da las mismas respuestas a otro programa y puntúa si dos nombres son el mismo centro.

**Para qué sirve la lista.** Es un punto de partida para la viabilidad, que se comprueba en el registro y con cada centro. No selecciona centros ni demuestra que un centro o sus investigadores sean idóneos: eso lo valora cada Estado miembro con la documentación del promotor, que incluye el currículum de cada investigador y una declaración de la dirección de cada centro sobre su idoneidad (Reglamento (UE) n.º 536/2014, artículo 7, apartado 1, letras e y f, artículos 49 y 50, y anexo I, puntos 64, 65 y 67; ICH E6(R3), sección 3.7.1).

**Qué no hace.** No mide rendimiento: el registro no publica cuántos pacientes reclutó cada centro. No predice reclutamiento ni recomienda una cartera de centros.

## 2. Cómo está construido y qué mide

**Las piezas.**

- **Datos.** Un extracto del registro de 2026-12-15: 3.717 ensayos de intervención con centros en España, de los que las reglas de la versión 3 dejan 3.602 ([registro](../../reports/v3/cohort.md)).
- **Modelo.** Una regresión logística que puntúa si dos nombres del registro son el mismo centro, con cuatro similitudes, una de ellas por la rareza de cada palabra, entrenada con los 476 nombres anotados y gestionada con MLflow.
- **Centros.** Una agrupación por enlace promedio que no une nombres de provincias distintas y junta después dos grupos de una provincia unidos por al menos 10 enlaces fuertes: los 2.993 nombres del registro forman 522 centros ([manifiesto](../../data/manifests/v3/resolution_bronze.json)).
- **Aplicación.** Un servicio FastAPI, en páginas y en una API, dentro de una imagen Docker.

**Cómo se eligió la versión 3.** Una regla fijada antes de medir comparó 36 sistemas, en cinco particiones por centro sobre los 476 nombres anotados ([registro](../../reports/version_3_selection.md)). El elegido tuvo allí una precisión de 1,000 y un F1 de 0,931, frente al 0,627 de la receta de la versión 2.

**Qué calidad tiene.** Se evaluó una sola vez sobre 375 nombres que ninguna versión había visto ([registro](../../reports/er_evaluation_v3.md)). La lectura, con la frase fijada antes de medir:

> Sobre nombres nuevos, la versión 3 da un F1 de extremo a extremo mayor que la versión 2 (diferencia 0,263, intervalo de 0,113 a 0,416): corrige más de lo que estropea.

| Nombres nuevos, de extremo a extremo | Precisión | Exhaustividad | F1 (intervalo del 95 %) |
|---|---|---|---|
| Versión 2 | 0,849 | 0,313 | 0,457 (0,381 a 0,571) |
| Versión 3 | 0,702 | 0,738 | 0,720 (0,526 a 0,863) |

La ganancia está en la exhaustividad, que pasa de 0,313 a 0,738; la precisión baja de 0,849 a 0,702. La versión 3 une más nombres de cada hospital, y también más nombres de hospitales distintos: unos 3 de cada 10 pares que une son de hospitales distintos. En los datos de desarrollo su precisión fue 1,000; sobre nombres que no había visto, 0,702, y esta es la cifra que describe el producto. Los registros solo dan intervalos para el F1.

Las cifras cuentan pares de nombres, no ensayos. Los nombres más frecuentes, los de los hospitales con más ensayos, apenas están medidos: 19 pares positivos, con un intervalo de F1 de 0,000 a 1,000. Los nombres vistos durante el diseño quedaron fuera de la prueba.

**De dónde salen las etiquetas.** Las de desarrollo son las de la Entrega 3: una propuesta asistida, con una nota por nombre, que el autor revisó y aceptó. Las de la prueba son una propuesta automática: dos anotadores automáticos independientes etiquetaron los 375 nombres y un tercero resolvió los 16 en que discrepaban; el autor revisó las 375 etiquetas y no cambió ninguna. Su acuerdo (95,7 %; kappa de Cohen de 0,96) es entre anotadores automáticos, no entre personas.

**Cómo muestra su incertidumbre.**

- Una cautela abre la lista: una fila puede incluir ensayos de otro hospital, con las tasas medidas sobre nombres nuevos.
- Cada fila muestra los nombres del registro que reúne y los municipios en que se registraron, para que quien conoce la ciudad vea una unión errónea, el error que más pesa al seleccionar centros.
- La marca ≈ lista otros centros de la misma provincia con nombre parecido, cuyos ensayos no se suman.
- La marca △ ya no se muestra: en los datos de desarrollo señaló 38 centros y ninguno mezclaba hospitales.

![El detalle de un centro: sus municipios y los nombres del registro que reúne, con sus ensayos](img/05_detalle_de_centro.png)

**Qué se comprueba automáticamente.**

| Momento | Qué se comprueba | Si no coincide |
|---|---|---|
| Al construir la imagen | Que los modelos de las versiones 2 y 3, reentrenados, son los de sus registros | La construcción falla |
| Al arrancar | Que cada tabla y el modelo son los que fijan los manifiestos y el registro | La aplicación no arranca |
| En cada cambio | Pruebas, estilo, tipos, cobertura del 90 %, cuadernos, dependencias, secretos y la imagen | La CI falla |

**Otras garantías.** El contenedor se ejecuta sin privilegios y sin datos de la cohorte. Un nombre que lleva el título de un médico no se muestra en las páginas, la API ni los logs. Una prueba contrasta cada cifra de este documento con su fichero versionado.

## 3. Cómo ejecutarlo y qué probar

**Con Docker, sin nada más.** La imagen se construye solo con lo que hay en el repositorio y sirve la versión 3 sobre su muestra, 24 ensayos de la cohorte del producto, y lo avisa en sus páginas:

```bash
docker build -t siteforge .
docker run --rm -p 8000:8000 siteforge     # abrir http://localhost:8000
curl -s localhost:8000/health              # qué datos se sirven, de qué fecha, con qué modelo
```

Para probarla, busque «Carcinoma, Non-Small-Cell Lung», abra un centro y descargue la lista.

**Con la cohorte completa.** Con el extracto de la versión 3 en `data/v3/bronze`, un comando construye el producto y lo compara con sus manifiestos versionados, y otro lo sirve:

```bash
uv run python scripts/build_experience_profile.py --version 3
SITEFORGE_VERSION=3 SITEFORGE_DATA_DIR=data/v3 uv run siteforge serve
```

La versión 2 se reconstruye desde su extracto congelado, adjunto a la versión (*release*) `entrega-03`, con `scripts/prepare_cohort.py`.

## 4. Qué cambió desde la Entrega 4

**Del mockup a la aplicación.** Las páginas salen de las plantillas del mockup, con el aviso de demostración, más cautelas y la procedencia de los datos al pie.

**Los ensayos retirados ya no cuentan como experiencia.** Un ensayo que el registro da por retirado se canceló antes de reclutar a nadie, así que no acredita experiencia de ningún centro.

- **La regla** lee el estado que publica el registro, no el número de pacientes. Un ensayo terminado antes de tiempo sí reclutó, y se sigue contando.
- **En la cohorte de la versión 2** quedan fuera 24 ensayos retirados con algún centro identificado; en la de la versión 3, 30.
- **En el ejemplo de la Entrega 4**, cáncer de pulmón no microcítico, se pasa de 264 centros en 279 ensayos a 262 centros en 276 ensayos. Cambian de cifra 16 centros, ninguno en más de 2 ensayos, y 2 de ellos se quedan sin ninguno y salen del ejemplo ([fichero](../../reports/withdrawn_effect.json)).

**La versión 3.** Una revisión del dominio encontró en las primeras filas hospitales de provincias distintas en una fila y hospitales partidos en dos. La versión 3 añade:

- **Un extracto nuevo y una regla de cohorte revisada**, con las neoplasias mielodisplásicas y mieloproliferativas, 32 ensayos mal indexados fuera y 460 de los 470 ensayos sin término MeSH admitidos por una tabla de expresiones.
- **La provincia de cada fila**, por código postal, el padrón del INE o una tabla breve: puede separar dos nombres, nunca unirlos.
- **18 reglas de campus** con fuente oficial, y **una muestra de prueba** de 375 nombres nuevos, sorteada una vez.

*Una ilustración, no un resultado* ([registro](../../reports/head_of_lists.md)). En las 15 primeras filas de las cinco indicaciones con más ensayos, ninguna fila de la versión 3 tiene el 5 % o más de sus filas fuera de su provincia principal; la versión 2 tenía 8 de 75. Quedan uniones dentro de una provincia. La fila que el producto nombra por el Hospital Duran i Reynals reúne filas registradas en Badalona, Barcelona y L'Hospitalet de Llobregat, y ocupa del segundo al cuarto puesto en las cinco indicaciones. La de La Paz reúne 46 filas registradas en Alcorcón. El error es de la agrupación del producto, no de los hospitales.

**Lo que se añadió alrededor.**

| Pieza | Qué hace |
|---|---|
| Imagen y Compose | Un servicio sin privilegios, con comprobación de salud |
| Logs y métrica | Una línea JSON por petición y por par; peticiones y puntuaciones derivadas de ellas |
| Deriva y alerta | Puntuaciones de nombres nuevos del registro frente a las de la cohorte |
| Reentrenamiento | Manual, con sus desencadenantes y pasos escritos |
| Publicación | Ensayada: el paquete se publicó en TestPyPI y se instaló desde allí, y su contenido está probado. Las dos publicaciones reales esperan la orden del autor |

## 5. La rúbrica MLOps, con su evidencia

El proyecto se diagnostica con la rúbrica de madurez MLOps del curso: un ítem vale si se cumple y se puede verificar en el repositorio. El [detalle ítem a ítem](../plan/rubric-checklist.md) da la evidencia de cada uno.

**Qué aplica.** La base profesional, el ciclo de vida del modelo y la observabilidad: 72 ítems. La rúbrica lista 40 de base profesional y su tabla de recuento dice 39; aquí se cuentan los 40. LLMOps no aplica, porque el proyecto no usa ningún modelo de lenguaje. La operación tampoco, porque no hay nada desplegado ni programado; consultado, el profesor dejó la decisión al autor. Si se contase, serían 6 ítems más.

| Bloque | Cumplidos | Evidencia principal |
|---|---|---|
| Estructura del proyecto | 14 de 14 | Paquete instalable, pruebas, datos, cuadernos y scripts, cada uno en su carpeta |
| Documentación | 13 de 13 | README con entorno, entrenamiento, predicción, Docker, rutas y arquitectura; ficha del modelo |
| Reproducibilidad | 5 de 5 | Dependencias fijadas; manifiestos con huellas; registros que se reproducen |
| Empaquetado con Docker | 5 de 5 | La CI construye la imagen, la arranca y lee la ruta `/health` |
| Publicación | 1 de 3 | Repositorio público. Faltan el paquete en PyPI y la imagen en Docker Hub |
| Seguimiento de experimentos | 5 de 5 | MLflow y ficheros versionados; la primera versión registrada es una línea base |
| Gestión y promoción | 5 de 5 | Alias de campeón y aspirante (*champion*, *challenger*); una regla escrita decide la promoción, y en la versión 3 la elección |
| Inferencia consumible | 6 de 6 | API tipada con pruebas, entrada inválida rechazada y latencia acotada |
| CI con controles de calidad | 10 de 10 | Cada control hace fallar la ejecución |
| Observabilidad | 6 de 6 | Logs, métrica, alerta probada, deriva y estrategia de reentrenamiento |

**Recuento.** Se cumplen 70 de los 72 ítems: 9,7 sobre 10. Con las dos publicaciones serían los 72.

**Quién lo ha contado.** Una revisión automatizada auditó el repositorio ítem a ítem y un clon limpio en Linux siguió el README. Dio 69 por cumplidos y uno por dudoso, que se corrigió con el resto de sus hallazgos. Señaló también que la rama principal no estaba protegida; desde entonces exige las dos comprobaciones de la CI, también a los administradores.

**Dos advertencias sobre la evidencia.**

- **El tráfico es simulado.** Nadie ha usado la aplicación. La métrica sale de repetir contra el servicio las búsquedas y los pares de la muestra.
- **La primera medida de deriva dice poco.** Un extracto cinco días posterior al de la versión 2 trae 3 nombres nuevos: 2.492 pares, frente a los 782.683 de la cohorte. El índice fue 0,025 y la alerta, en 0,25, no saltó ([informe](../../reports/drift.md)): la comprobación funciona con datos reales, pero eso no prueba que el modelo sea estable.

## 6. Límites y trabajo futuro

**No se ha probado con usuarios.** El diseño procede de la experiencia del autor en operaciones de ensayos clínicos.

**La salvaguarda de la regla no se trasladó a los nombres nuevos.** La regla solo admitía sistemas con una precisión de desarrollo de al menos 0,990, para no elegir ninguno que uniera peor que la versión 2; sobre nombres nuevos, la versión 3 une peor (0,702 frente a 0,849). Los nombres de desarrollo se vieron durante el diseño y las etiquetas de la prueba se hicieron de otra manera; los registros no separan esas causas.

**Las reglas de campus no mostraron efecto.** Sin ellas, la versión 3 da las mismas cifras sobre nombres nuevos (F1 de 0,720; intervalo de la diferencia de −0,008 a 0,004). Se mantienen porque cada una es un hecho con su fuente sobre un nombre; actúan sobre el nombre, nunca sobre su grupo, así que no separan dos grupos.

**Las versiones anteriores.** La agrupación de la versión 2 se eligió con una regla fijada conociendo ya los resultados de la Entrega 3, así que no es un prerregistro, y sus cifras sobre los datos de prueba ya vistos son un análisis posterior a la evaluación y no una segunda evaluación.

**No está desplegado.** Se ejecuta en una máquina, como proceso o como contenedor.

**Pendientes de la interfaz.** Las indicaciones están en inglés, como las publica el registro. En pantallas estrechas la tabla se desplaza de lado.

**Trabajo futuro.** Buscar un centro por su nombre, sinónimos en español de las indicaciones, pruebas con usuarios y, fuera del alcance de este MVP, la predicción de reclutamiento.

---

- [README](../../README.md): cómo ejecutar cada paso
- [Rúbrica, ítem a ítem](../plan/rubric-checklist.md), con la auditoría
- [Ficha del modelo](../model_card.md) y [estrategia de reentrenamiento](../retraining.md)
- [Elección de la versión 3](../../reports/version_3_selection.md), [evaluación única](../../reports/er_evaluation_v3.md) y [cabecera de las listas](../../reports/head_of_lists.md)
- [Decisiones de diseño (ADR)](../plan/decisions.md): ADR-013 (alcance), ADR-018 (frontal), ADR-019 (servicio, imagen y publicación), ADR-020 (observabilidad) y ADR-021 (versión 3)
