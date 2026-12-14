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

Esta entrega diseña cómo se usa lo construido en la [Entrega 2](02_datos_y_preparacion.md) (los datos) y la [Entrega 3](03_machine_learning.md) (el modelo).

## 1. Utilidad y valor del producto

**A quién se dirige.** A quien prepara la selección de centros de un ensayo clínico: la persona responsable de viabilidad (*feasibility*), de puesta en marcha o de operaciones clínicas en un promotor pequeño o mediano, una CRO de tamaño medio o un grupo académico. Son organizaciones sin acceso a las plataformas comerciales de inteligencia de centros.

**Su tarea.** Esta descripción procede de la experiencia del autor en operaciones de ensayos clínicos; no se han hecho entrevistas ni pruebas con usuarios. Con un protocolo nuevo, esa persona debe proponer una lista de centros candidatos y defenderla ante su equipo. Hoy parte de los centros que ya conoce y de cuestionarios que los propios centros rellenan. Comprobar en el registro público dónde se hizo antes un ensayo parecido es lento: cada hospital aparece escrito de decenas de formas, y hay que buscarlo nombre a nombre.

**Qué resuelve.** SiteForge responde a una pregunta: dada una indicación y, si se quiere, una fase, qué centros españoles han participado en ensayos parecidos y cuáles son esos ensayos.

**Funciones esenciales del MVP.**
- Buscar por indicación y fase.
- Ver los centros con los ensayos que acreditan su experiencia, cada uno enlazado al registro.
- Abrir un centro y comprobar qué nombres del registro se le atribuyen.
- Descargar la lista.

**Qué podrá decidir.** A qué centros enviar primero el cuestionario de viabilidad, y con qué evidencia defender esa preselección: los ensayos concretos, que cualquiera puede abrir en el registro. También verá centros con experiencia que no conocía. El producto no decide por el usuario: la experiencia no es rendimiento, porque el registro no publica cuántos pacientes reclutó cada centro.

## 2. Flujo de usuario

Un único recorrido, sin cuenta ni configuración:

1. **Entra.** Ve la pregunta, el buscador y las indicaciones más frecuentes (figura 1).
2. **Elige** una indicación de la lista que aparece al escribir y, si quiere, una fase.
3. **Recibe** la tabla de centros: cuántos ensayos acreditan a cada uno, en qué periodo y cuáles son (figura 2).
4. **Comprueba.** Abre un centro para ver sus grafías y sus ensayos (figura 3), o abre un ensayo en ClinicalTrials.gov.
5. **Se lleva** la lista en CSV, con todos los ensayos de cada centro, para su informe de viabilidad.

```mermaid
flowchart LR
    A[Entrar] --> B[Elegir indicación y fase]
    B --> C[Tabla de centros]
    B -. término desconocido o sin resultados .-> B
    C --> D[Detalle de un centro]
    C --> E[Ensayo en el registro]
    D --> E
    C --> F[Descargar CSV]
```

Si el término no existe o el filtro no deja resultados, la página dice qué hacer y el usuario sigue en el paso 2. La dirección de cada página contendrá la búsqueda, así que un resultado se podrá compartir con un enlace.

![Pantalla de inicio](img/04_inicio.png)

*Figura 1. Inicio: la pregunta, el buscador, las tres cautelas y las indicaciones frecuentes.*

## 3. Diseño del frontal

El mockup no es un dibujo: son las plantillas del producto alimentadas con su salida real y guardadas como [páginas navegables](../mockup/index.html). Los ejemplos no los eligió el autor, sino una regla fijada de antemano: la indicación que más ensayos de la cohorte llevan como propia y el primer centro de su tabla.

![Pantalla principal](img/04_pantalla_principal.png)

*Figura 2. Pantalla principal: centros con experiencia en «Carcinoma, Non-Small-Cell Lung». Se muestran los diez primeros de 264.*

De arriba abajo, la pantalla principal contiene:

- **La pregunta y el buscador.** La indicación, con sugerencias al escribir, y la fase.
- **Tres cautelas siempre visibles**, cada una enlazada a su explicación completa al pie.
- **El resumen**: 264 centros, 279 ensayos, y el aviso de que el orden no es una clasificación.
- **La tabla.** Cada fila es un centro: su nombre más frecuente en el registro, sus grafías y sus marcas de incertidumbre; el número de ensayos, con una barra; el periodo, y los tres ensayos más recientes enlazados al registro, con cuántos hay además.
- **El pie**: la fuente, su fecha y la versión del modelo.

**Datos y modelo en pantalla.** Los ensayos, las fases y las fechas salen de las tablas de la Entrega 2. Qué nombres forman un centro es un resultado del modelo de la Entrega 3; las marcas △ y ≈ son su incertidumbre (apartado 4).

![Detalle de un centro](img/04_detalle_de_centro.png)

*Figura 3. Detalle: las 170 grafías atribuidas a Vall d'Hebron (se muestran las 20 más frecuentes), sus 13 posibles variantes no unidas y sus 828 ensayos en todas las indicaciones; 127 son de la indicación buscada.*

## 4. Experiencia de usuario

**El principio.** El usuario debe poder comprobar lo que ve y saber cuánto fiarse. Por eso la evidencia va en la propia fila y la duda se dice con palabras. Cada decisión de pantalla se tomó frente a una alternativa:

| Decisión | Alternativa descartada | Motivo |
|---|---|---|
| Indicación elegida entre los términos MeSH del registro, con sugerencias | Texto libre en español | No hay tabla de sinónimos; se inventarían coincidencias |
| Un filtro de fase; por defecto, todas | Varias casillas | Un ensayo de fase 1/2 cuenta en ambas; más estados sin beneficio |
| Resultados en tabla | Tarjetas o mapa | Comparar cifras exige columnas; las coordenadas del registro son centroides municipales |
| Sin columna de puesto | Clasificación numerada | Afirmaría una precisión que el modelo no tiene |
| Tres ensayos enlazados por fila y «N más» | Evidencia tras un clic, o todos los identificadores | Comprobar es el argumento del producto; cientos de identificadores no se leen |
| Cautelas siempre visibles | Nota plegable | Una cautela que nadie abre no avisa |
| Un único gráfico: la barra de cada fila | Serie por años | La cohorte infrarrepresenta los años recientes; parecería un declive |
| Incertidumbre con símbolo y palabras | Puntuación de confianza en color, u ocultar los dudosos | La puntuación no está calibrada; el color solo excluye lectores; ocultar quita evidencia |
| El detalle es una página propia | Panel superpuesto | Una página tiene dirección compartible |
| Después: abrir el ensayo y descargar | Listas guardadas y cuentas | Exigen almacenamiento e identidad, fuera del MVP |

**Resultados inciertos.** Un «centro» es un grupo de nombres que el modelo considera el mismo hospital, y puede equivocarse de dos maneras. Cada una tiene su señal:

- **△ Posible mezcla de centros.** El centro reúne nombres que solo unen enlaces débiles, con puntuación inferior a 0,60. La llevan 138 de los 921 centros. Medida en el conjunto de entrenamiento, separa poco: la precisión de los pares unidos es 0,987 dentro de los centros marcados y 0,995 fuera. En el ejemplo, el autor leyó las grafías de los diez centros: cinco reúnen nombres de otros hospitales, y los cinco llevan la marca. Son diez filas, no una medida.
- **≈ Posibles variantes no unidas.** Nombres que el modelo cree del mismo hospital pero no unió: 478 pares de centros. En entrenamiento, 79 de 81 lo eran de verdad. Sus ensayos nunca se suman a los del centro; decide el usuario. También falla: entre las 13 variantes de Vall d'Hebron propone el Hospital Clínic de Barcelona.

Además, un rótulo genérico que no nombra ningún centro («Facility 1») se marca con †, y un nombre que contiene un título personal no se muestra.

**Errores.** Un término desconocido conserva lo escrito, explica que los términos están en inglés y propone los que lo contienen (figura 4). Una búsqueda sin resultados dice cuántos centros hay sin el filtro y ofrece quitarlo (figura 5).

![Indicación desconocida](img/04_indicacion_desconocida.png)

*Figura 4. Término desconocido: el mensaje, junto al campo, dice qué hacer.*

![Sin resultados](img/04_sin_resultados.png)

*Figura 5. Sin resultados: la página ofrece la misma búsqueda sin el filtro de fase.*

**Gráficos y controles.** El único gráfico es la barra de cada fila: deja ver de un vistazo cuánto cae la experiencia de un centro al siguiente, y el número va siempre escrito. Los controles son dos, un campo con sugerencias y una lista de fases, porque la pregunta solo tiene dos datos.

**Claridad y facilidad de uso.** El titular es la pregunta del usuario y la respuesta es la tabla; nada más compite con ellas. Hay una sola tipografía y dos colores con función: el cobre subraya lo enlazable y el azul dibuja la barra. Los controles son nativos y la página se recorre con el teclado, sin JavaScript. Una prueba automática calcula que cada color de texto alcanza el contraste AA. Ninguna señal depende solo del color.

**Límites.** Las indicaciones están en inglés, como las publica el registro. El diseño no se ha probado con usuarios. En pantallas estrechas, la tabla se desplaza en horizontal.

## 5. Continuidad hacia el MVP final

**Se implementará para la presentación final.** El recorrido completo del apartado 2: búsqueda, tabla, detalle de cualquier centro, estados de error y descarga, servidos por una aplicación FastAPI en un contenedor. No habrá que rehacer el diseño: la aplicación servirá las mismas vistas y plantillas que generan el mockup (`src/siteforge/api/`), ya cubiertas por pruebas.

**Mejoras futuras.** Buscar un centro por su nombre; comparar dos nombres con el modelo desde la interfaz; sinónimos en español de las indicaciones; un segundo idioma; una tabla adaptada al móvil, y pruebas con usuarios. El mapa y la predicción de reclutamiento siguen fuera del alcance.

**Conexión con los datos y el modelo.**

| Lo que se ve | De dónde sale |
|---|---|
| Indicaciones, ensayos, fases y fechas | Tablas de la Entrega 2 |
| Qué nombres forman un centro | Clasificador de pares de la Entrega 3 y la agrupación que une sus enlaces |
| Marcas △ y ≈ | Puntuaciones del clasificador, leídas con su umbral estricto |
| «El 70,6 % de las filas lleva un nombre identificable» | Manifiesto de datos |

**Qué cambió desde la Entrega 3.** Aquella entrega concluyó que el sistema no era utilizable: la agrupación encadenaba hospitales, con una precisión de 0,050 de extremo a extremo y un «centro» de 3.255 grafías. Un frontal no podía mostrar eso. Sin tocar el clasificador, se compararon cuatro maneras de formar los centros usando solo el conjunto de entrenamiento, y una regla eligió el enlace medio. Esa regla se fijó conociendo ya los resultados de la Entrega 3, así que no es un prerregistro. Sobre el conjunto de prueba ya visto, lo que es un análisis posterior a la evaluación y no una segunda evaluación, la nueva agrupación alcanza una precisión de 0,857 y una exhaustividad de 0,495: ya no encadena, pero parte hospitales. Por eso existe la señal ≈. El mayor centro reúne ahora 183 grafías.

---

- [Mockup navegable](../mockup/index.html): [resultados](../mockup/resultados.html), [detalle](../mockup/centro.html) y [descarga](../mockup/preseleccion.csv)
- [Registro de datos del mockup](../../reports/mockup_data.json)
- [Elección de la agrupación](../../reports/clustering_selection.md) y [análisis posterior a la evaluación](../../reports/er_post_evaluation.md)
- [Ejemplo de perfil de experiencia](../../reports/experience_profile.md) y [ficha del modelo](../model_card.md)
- [Decisiones de diseño (ADR)](../plan/decisions.md): ADR-013 (alcance y agrupación) y ADR-018 (reglas del frontal)
