# Proyecto de Data Science / IA

<img src="../img/dnr.png" alt="DNR" width="140" align="right">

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
| Snapshot de datos | 2026-12-15T10:00:05 (fecha en que ClinicalTrials.gov procesó los datos) |

Esta entrega convierte el diseño de la [Entrega 4](04_diseno_frontal_ux.md) en una aplicación web en un contenedor, con los datos de la [Entrega 2](02_datos_y_preparacion.md) y el modelo de la [Entrega 3](03_machine_learning.md), y la lleva a una tercera versión evaluada sobre nombres nuevos.

## 1. Qué hace el MVP y para quién

**Para quién.** Para quien prepara la selección de centros de un ensayo clínico de oncología en un promotor pequeño o mediano, una CRO mediana o un grupo académico.

**Qué hace.** Dada una indicación y, opcionalmente, una fase, lista los centros españoles con participación registrada en ensayos parecidos: cada uno con sus ensayos, enlazados al registro, los nombres que reúne y los municipios en que se registraron. La lista se descarga, y una API JSON da las mismas respuestas y puntúa si dos nombres son el mismo centro.

![Los resultados de una búsqueda con la versión 3](img/05_resultados.png)

**Para qué sirve la lista.** Es un punto de partida para la viabilidad, que se comprueba en el registro y con cada centro. No selecciona centros ni demuestra que un centro o sus investigadores sean idóneos: eso lo valora cada Estado miembro implicado con la documentación del promotor, que incluye el currículum de cada investigador y una declaración sobre la idoneidad de cada centro, de su dirección u otra persona responsable (Reglamento (UE) n.º 536/2014, artículos 7, 49 y 50 y anexo I, puntos 64, 65 y 67; ICH E6(R3), anexo 1, sección 3.7.1).

**Qué no hace.** No mide rendimiento: el registro no publica cuántos pacientes reclutó cada centro. No predice reclutamiento.

## 2. Cómo está construido y qué mide

**Las piezas.**

- **Datos.** Un extracto del registro de 2026-12-15: 3.717 ensayos de intervención con centros en España, de los que la versión 3 deja 3.602 ([registro](../../reports/v3/cohort.md)).
- **Modelo.** Una regresión logística que puntúa si dos nombres son el mismo centro, con cuatro similitudes, entrenada con los 476 nombres anotados y gestionada con MLflow.
- **Centros.** Un enlace promedio que no une nombres de provincias distintas y junta después dos grupos de una provincia con al menos 10 enlaces fuertes: los 2.993 nombres forman 522 centros ([manifiesto](../../data/manifests/v3/resolution_bronze.json)).
- **Aplicación.** Un servicio FastAPI dentro de una imagen Docker.

**Cómo se eligió la versión 3.** Una regla escrita antes de medir comparó 36 sistemas, en cinco particiones por centro sobre los 476 nombres anotados ([registro](../../reports/version_3_selection.md)). El elegido tuvo allí una precisión de 1,000 y un F1 de 0,931, frente al 0,627 de la receta de la versión 2. No es un prerregistro en sentido estricto: los candidatos salieron de una exploración de esos mismos nombres, ajena al repositorio.

**Qué calidad tiene.** Se evaluó una sola vez sobre 375 nombres que ninguna versión había visto ([registro](../../reports/er_evaluation_v3.md)). La lectura, con la frase fijada antes de medir:

> Sobre nombres nuevos, la versión 3 da un F1 de extremo a extremo mayor que la versión 2 (diferencia 0,263, intervalo de 0,113 a 0,416): corrige más de lo que estropea.

La frase habla del F1, que pesa igual los dos errores. Por el error que este documento considera más costoso, la unión errónea, la versión 3 es peor que la versión 2 sobre nombres nuevos (precisión de 0,702 frente a 0,849). El suelo de precisión de la regla de elección se cumplió con 1,000 en los datos de desarrollo y no se trasladó.

| Nombres nuevos, de extremo a extremo | Precisión (intervalo del 95 %) | Exhaustividad | F1 (intervalo del 95 %) |
|---|---|---|---|
| Versión 2 | 0,849 (0,693 a 0,961) | 0,313 | 0,457 (0,381 a 0,571) |
| Versión 3 | 0,702 (0,413 a 0,974) | 0,738 | 0,720 (0,526 a 0,863) |

La ganancia está en la exhaustividad; la precisión baja de 0,849 a 0,702. La versión 3 une más nombres de cada hospital, y también de hospitales distintos: unos 3 de cada 10 pares que une, una estimación puntual de intervalo amplio. El intervalo de la diferencia de precisión no se registró, y ninguno incluye el error de las etiquetas. En desarrollo no se podía ver el error que la prueba mide: un nombre nuevo unido a un hospital ya conocido.

Las cifras cuentan pares de nombres, no ensayos, y nadie ha auditado a mano las primeras filas. Los nombres más frecuentes, los de los hospitales con más ensayos, apenas están medidos: 19 pares positivos, con un intervalo de F1 de 0,000 a 1,000.

**De dónde salen las etiquetas.** Las de desarrollo son las de la Entrega 3: una propuesta asistida que el autor revisó y aceptó. Las de la prueba son una propuesta automática: dos anotadores automáticos independientes etiquetaron los 375 nombres y un tercero resolvió los 16 en que discrepaban. El autor aceptó las 375 etiquetas tras una revisión de menos de una hora y no cambió ninguna: es la aceptación de una propuesta automática, no una anotación independiente, y la evaluación mide por tanto el acuerdo con etiquetas automáticas. El acuerdo de los anotadores (95,7 %; kappa de Cohen de 0,96) es entre anotadores automáticos, no entre personas.

**Cómo muestra su incertidumbre.**

- Una cautela abre la lista: una fila puede incluir ensayos de otro hospital, con las tasas medidas.
- Cada fila muestra sus nombres del registro y sus municipios, para que quien conoce la ciudad vea una unión errónea.
- La marca ≈ lista otros centros de la provincia con nombre parecido, sin sumar sus ensayos.
- La marca △ ya no se muestra: no se pudo probar en los datos de desarrollo, donde el sistema elegido no hizo ninguna unión falsa y no había mezcla que encontrar.

![El detalle de un centro](img/05_detalle_de_centro.png)

**Qué se comprueba automáticamente.** Al construir la imagen, que los modelos reentrenados de las versiones 2 y 3 son los de sus registros. Al arrancar, que cada tabla es la de su manifiesto, y que la huella de entrenamiento, la familia y el umbral que declara el modelo son los del registro; no se comprueban sus coeficientes. En cada cambio, la CI. El contenedor se ejecuta sin privilegios y sin datos de la cohorte; un nombre con el título de un médico solo se muestra si es el oficial de un hospital del Catálogo Nacional de Hospitales, y nunca en los logs; y una prueba contrasta cada cifra de este documento con su registro.

## 3. Cómo ejecutarlo y qué probar

**En línea:** <https://siteforge-hjlf.onrender.com>.

**Con Docker, sin nada más.** La imagen se construye solo con el repositorio y sirve la versión 3 sobre su muestra de 24 ensayos, y lo avisa en sus páginas:

```bash
docker build -t siteforge .
docker run --rm -p 127.0.0.1:8000:8000 siteforge     # abrir http://localhost:8000
curl -s localhost:8000/health              # qué datos se sirven, de qué fecha, con qué modelo
```

Para probarla, busque «Carcinoma, Non-Small-Cell Lung», abra un centro y descargue la lista.

**Con la cohorte completa.** El extracto de la versión 3, de 2026-12-15, está adjunto a la versión `v1.0.0`, con su huella. Con él, el README da los comandos. La versión 2 se reconstruye desde su extracto, adjunto a `entrega-03`. No se pueden reproducir desde el repositorio la lista de nombres vistos durante el diseño, que también leyó revisiones locales del autor, ni la exploración que motivó los candidatos.

## 4. Qué cambió desde la Entrega 4

**Del mockup a la aplicación.** Las mismas plantillas, con más cautelas y la procedencia al pie.

**Los ensayos retirados ya no cuentan como experiencia.** Un ensayo retirado se canceló antes de reclutar a nadie. La regla lee el estado que publica el registro, no el número de pacientes: un ensayo terminado antes de tiempo sí reclutó, y se sigue contando. En la cohorte de la versión 2 quedan fuera 24 ensayos retirados con algún centro identificado; en la de la versión 3, 30. En el ejemplo de la Entrega 4, cáncer de pulmón no microcítico, se pasa de 264 centros en 279 ensayos a 262 centros en 276 ensayos. Cambian de cifra 16 centros, ninguno en más de 2 ensayos, y 2 de ellos salen del ejemplo ([fichero](../../reports/withdrawn_effect.json)).

**La versión 3.** Una revisión del dominio encontró en las primeras filas hospitales de provincias distintas en una fila y hospitales partidos en dos. La versión 3 añade:

- **Un extracto nuevo y una regla de cohorte revisada**: 32 ensayos mal indexados fuera y 460 de los 470 sin término MeSH admitidos por una tabla de expresiones, muchos bajo un término más amplio que su enfermedad.
- **La provincia de cada fila**, por código postal, el padrón del INE o una tabla breve: puede separar dos nombres, nunca unirlos.
- **18 reglas de campus** con fuente pública, aprobadas por una revisión automatizada que el autor delegó, y **una muestra de prueba** de 375 nombres nuevos.

*Una ilustración, no un resultado* ([registro](../../reports/head_of_lists.md)). En las 15 primeras filas de las cinco indicaciones con más ensayos, ninguna fila de la versión 3 tiene el 5 % o más de sus filas fuera de su provincia principal; la versión 2 tenía 8 de 75. Es así por construcción: la versión 3 no une nombres de provincias distintas. La fila que va del segundo al cuarto puesto une dos centros distintos del Institut Català d'Oncologia: el del Hospital Universitari Germans Trias i Pujol (Badalona), nombre con que la muestra el producto, y el del Hospital Duran i Reynals (L'Hospitalet), nombre normalizado con que la lista el registro; la versión 2 mantenía el primero como fila propia. La de La Paz reúne 46 filas registradas en Alcorcón. Vall d'Hebron, el caso que motivó la versión 3, queda en tres filas. El error es de la agrupación, no de los hospitales.

## 5. La rúbrica MLOps, con su evidencia

El proyecto se diagnostica con la rúbrica de madurez MLOps del curso: un ítem vale si se cumple y se puede verificar en el repositorio ([detalle ítem a ítem](../plan/rubric-checklist.md)).

**Qué aplica.** La base profesional, el ciclo de vida del modelo y la observabilidad: 72 ítems. La rúbrica lista 40 de base profesional y su tabla de recuento dice 39; aquí se cuentan los 40. LLMOps no aplica, porque el producto no llama a ningún modelo de lenguaje al ejecutarse, ni la operación: lo desplegado es solo una demostración; consultado, el profesor dejó la decisión al autor. Serían 6 ítems más.

| Bloque | Cumplidos | Evidencia principal |
|---|---|---|
| Estructura del proyecto | 14 de 14 | Paquete, pruebas, datos, cuadernos y scripts |
| Documentación | 13 de 13 | README y ficha del modelo |
| Reproducibilidad | 5 de 5 | Dependencias y manifiestos fijados; los registros de la versión 3 se reproducen con su extracto, adjunto a `v1.0.0` |
| Empaquetado con Docker | 5 de 5 | La CI construye la imagen y lee `/health` |
| Publicación | 3 de 3 | Repositorio público; el paquete en PyPI y la imagen en Docker Hub, desde la etiqueta `v1.0.0` |
| Seguimiento de experimentos | 5 de 5 | MLflow; la primera versión es una línea base |
| Gestión y promoción | 5 de 5 | Alias de campeón y aspirante; una regla escrita |
| Inferencia consumible | 6 de 6 | API tipada y probada |
| CI con controles de calidad | 10 de 10 | Cada control hace fallar la ejecución |
| Observabilidad | 6 de 6 | Logs, métrica, alerta, deriva y reentrenamiento manual |

**Recuento.** Se cumplen 72 de los 72 ítems: 10,0 sobre 10, con las dos publicaciones.

**Quién lo ha contado.** Una revisión automatizada auditó el repositorio el 2026-12-15, antes de la versión 3, y un clon limpio en Linux siguió el README: 69 cumplidos y uno dudoso, que se corrigió. Señaló que la rama principal no estaba protegida; desde entonces exige las dos comprobaciones de la CI.

**Dos advertencias sobre la evidencia.**

- **El tráfico es simulado.** Nadie ha usado la aplicación: la métrica sale de repetir las búsquedas y los pares de la muestra.
- **La primera medida de deriva dice poco.** Un extracto cinco días posterior al de la versión 2 trae 3 nombres nuevos. El índice fue 0,025 y la alerta, en 0,25, no saltó ([informe](../../reports/drift.md)): eso no prueba que el modelo sea estable.

## 6. Límites y trabajo futuro

**No se ha probado con usuarios.** El diseño procede de la experiencia del autor en operaciones de ensayos clínicos.

**Cómo se hizo.** El repositorio se escribió con un asistente de programación de IA, un modelo de lenguaje grande, que también hizo las revisiones automatizadas y las propuestas de etiquetas; el autor lo dirigió, y suyos son la pregunta, el alcance, las decisiones no delegadas, la aceptación de las etiquetas y cada fusión ([README](../../README.md#how-it-was-built)).

**Lo que la evaluación no establece** ([ficha del modelo](../model_card.md)).

- **Desarrollo y prueba no se miden igual**: cambian los pares leídos, los umbrales y la mezcla de estratos, y los registros no separan esas causas.
- **La prueba es el residuo no visto, no una muestra del producto**: estratos con tasas distintas y agregados sin pesos, sesgo en los dos sentidos, y sobre todo grafías nuevas de hospitales ya conocidos.
- **La regla distinguió diferencias que caben en el ruido**, y su suelo de precisión, 0,990, apenas excluyó candidatos.
- **Los intervalos** son percentiles sobre centros remuestreados, pocos centros concentran los pares positivos y no se alcanzó la anchura prevista.
- **El mayor centro reúne 463 nombres**, frente a 183 en la versión 2: es la fila unida de la ilustración.
- **La tabla de frecuencias de palabras** se contó también con los nombres de la prueba; las cifras secundarias son descriptivas.
- **Las reglas de campus no mostraron efecto**: sin ellas, la versión 3 da las mismas cifras (F1 de 0,720; intervalo de la diferencia de −0,008 a 0,004).

**Límites del producto.** Las filas registradas como «Seville» no muestran municipio. Faltan encabezados organizadores en su lista, y la regla de oncología conserva tumores hipofisarios benignos. A cada fila le falta el promotor, el número de ensayo de la UE, el grupo de edad y la actividad reciente. Las indicaciones están en inglés.

**Las versiones anteriores.** La agrupación de la versión 2 se eligió con una regla fijada conociendo ya los resultados de la Entrega 3, así que no es un prerregistro, y sus cifras sobre los datos de prueba ya vistos son un análisis posterior a la evaluación y no una segunda evaluación. Con 64 centros de prueba, el sistema completo con el modelo entrenado no se distingue del mismo sistema alimentado por la línea base B3 (diferencia 0,049, intervalo de −0,036 a 0,134): lo que el modelo aporta al sistema completo no está demostrado. Es un análisis posterior sobre datos de prueba ya vistos. La versión 3 no tiene esa comparación con una puntuación sin entrenar, y su sistema completo no se distingue del clasificador v3 por pares (intervalo de −0,111 a 0,187).

**Trabajo futuro.** Revisar a mano las etiquetas de prueba, una regla de red anclada en el municipio, buscar un centro por su nombre, sinónimos en español de las indicaciones, pruebas con usuarios y, fuera de este MVP, la predicción de reclutamiento.

---

- [README](../../README.md), [ficha del modelo](../model_card.md), [reentrenamiento](../retraining.md) y [rúbrica](../plan/rubric-checklist.md)
- [Elección](../../reports/version_3_selection.md), [evaluación](../../reports/er_evaluation_v3.md) y [cabecera de las listas](../../reports/head_of_lists.md)
- [Decisiones de diseño (ADR)](../plan/decisions.md)
