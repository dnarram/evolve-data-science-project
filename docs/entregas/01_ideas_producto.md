# Proyecto de Data Science / IA

## Entrega 1 — Propuesta inicial de ideas de producto

| **Campo**               | **Detalle**                                              |
|-------------------------|----------------------------------------------------------|
| Autor                   | David Naranjo Ramírez                                    |
| Programa                | Máster en Data Science e IA — Evolve Academy             |
| Entrega                 | Entrega 1 — Propuesta inicial de ideas de producto       |
| Fichero del repositorio | docs/entregas/01_ideas_producto.md                       |
| Repositorio             | github.com/dnarram/evolve-data-science-project.git       |
| Fecha                   | Agosto de 2026                                           |

## Criterio de selección de las ideas

Las tres propuestas de este documento se han filtrado con cuatro criterios, aplicados en este orden:

- **1. Existe una decisión real con dueño.** Cada idea mejora una decisión concreta que hoy toma una persona identificable dentro de una organización, no un análisis genérico sin destinatario.

- **2. El dato es el núcleo, no el adorno.** En las tres, la recogida, el procesamiento y la limpieza del dato son el trabajo principal y la mayor fuente de dificultad técnica.

- **3. Los datos existen, son públicos y son masivos.** Ninguna idea depende de conseguir acceso a datos privados ni de simular datos sintéticos para poder arrancar.

- **4. Supera la prueba de ChatGPT.** Cada idea responde explícitamente a la pregunta "¿esto no lo hace ya un asistente generalista?". Si la respuesta fuese que sí, la idea queda descartada.

Al final del documento se incluye un anexo con las ideas valoradas y descartadas y el motivo del descarte para dejar trazabilidad del proceso de ideación.

*Nota sobre el hilo conductor: las tres ideas se sitúan en el sector de la investigación clínica y farmacéutica. David Naranjo Ramírez tiene cinco años de experiencia operativa en ese sector (soporte a ensayos clínicos de Pfizer, Medidata y Novo Nordisk, certificación ICH GCP E6(R2)), lo que aporta un conocimiento de dominio difícil de adquirir desde fuera y permite formular el problema con precisión antes de tocar una sola línea de código.*

## Idea 1 — SiteForge: selección de centros investigadores para ensayos clínicos con datos públicos

### Problema que resuelve

**Qué ocurre actualmente.** Antes de lanzar un ensayo clínico, el promotor (o la CRO que lo gestiona) debe decidir en qué hospitales y centros de investigación se llevará a cabo, en qué países y cuántos. Esa decisión, llamada "feasibility" o selección de centros, se toma hoy combinando tres fuentes poco fiables: cuestionarios de viabilidad que los propios centros rellenan estimando cuántos pacientes creen que podrán reclutar, las relaciones previas del promotor con determinados investigadores y el criterio personal del equipo de operaciones clínicas. Las estimaciones de los centros son sistemáticamente optimistas y casi nunca se contrastan contra su historial real de reclutamiento.

**Por qué supone un problema.** El reclutamiento de pacientes es la principal causa de retraso de los ensayos clínicos y una de las causas más frecuentes de enmienda de protocolo. Activar un centro tiene un coste fijo elevado y en gran medida irreversible: negociación del contrato, aprobación del comité ético, formación del equipo investigador, envío de material y medicación, visita de inicio y monitorización posterior. Cuando un centro activado acaba reclutando cero o un solo paciente, ese coste se pierde íntegro y, lo que es más caro, el calendario del estudio se desplaza. En un ensayo pivotal, cada mes de retraso tiene un coste de oportunidad muy superior al coste directo del propio centro.

**Qué decisión o proceso podría mejorar con datos.** Cuatro decisiones concretas y encadenadas: (a) qué centros incluir y cuáles descartar; (b) en qué países y en qué proporción distribuirlos; (c) cuántos centros hacen falta para alcanzar el tamaño muestral en el plazo previsto; y (d) qué criterios de inclusión y exclusión del protocolo conviene revisar si el modelo anticipa un reclutamiento insuficiente. Las cuatro se apoyan hoy en juicio experto y podrían apoyarse en evidencia histórica verificable.

**Por qué no es un ejercicio técnico.** La decisión existe, se toma varias veces al año en cada promotor, tiene un responsable con nombre y cargo (feasibility manager, study start-up manager, director de operaciones clínicas) y tiene presupuesto asignado. El problema no hay que inventarlo ni justificarlo: hay un mercado comercial maduro construido específicamente para resolverlo, lo que confirma que el dolor es real y que alguien paga por aliviarlo.

### Motivación para realizar el proyecto

- **Relevancia social y económica.** Acortar la fase de reclutamiento acelera la disponibilidad de tratamientos para pacientes y reduce el coste del desarrollo clínico, que es uno de los componentes que más presiona el precio final de los medicamentos.

- **Interés profesional.** El autor ha trabajado cinco años dentro del ecosistema de ensayos clínicos (soporte a estudios de Pfizer y Novo Nordisk, software de Medidata, gestión de desenmascaramientos y emergencias médicas) y está certificado en ICH GCP E6(R2). Conoce el vocabulario, los actores y los cuellos de botella operativos del problema desde dentro, lo que permite formular hipótesis mucho más finas que las de un enfoque puramente exploratorio.

- **Interés técnico.** La idea encadena de forma natural casi todas las competencias del máster: ingesta y modelado relacional en PostgreSQL, limpieza y resolución de entidades a escala, análisis exploratorio, procesamiento de lenguaje natural sobre campos de texto libre, aprendizaje supervisado con etiquetas reales, optimización combinatoria con restricciones, visualización y despliegue de una aplicación web.

- **Utilidad para un colectivo concreto.** Promotores sin acceso a inteligencia comercial de pago: biotecnológicas pequeñas, grupos cooperativos académicos, ensayos iniciados por investigador y fundaciones de investigación.

- **Existencia de datos.** La base de datos AACT (Aggregate Analysis of ClinicalTrials.gov), mantenida por la Clinical Trials Transformation Initiative —una colaboración entre la FDA y la Universidad de Duke—, es una base PostgreSQL pública y gratuita con toda la información de protocolo y resultados de cada estudio registrado en ClinicalTrials.gov. Contiene más de cuarenta tablas (estudios, centros, localizaciones, promotores, investigadores, condiciones, intervenciones, criterios de elegibilidad, resultados y eventos adversos), cubre más de veinte años y se actualiza a diario. Puede consultarse en la nube o descargarse como copia estática para trabajar en local.

### A quién impacta

- **Usuario directo del producto:** responsables de feasibility, study start-up y operaciones clínicas de promotores pequeños y medianos, y de CROs de tamaño medio.

- **Organizaciones beneficiadas:** biotecnológicas en fase clínica sin departamento de inteligencia competitiva, grupos cooperativos de investigación académica, unidades de ensayos clínicos hospitalarias, fundaciones de investigación biomédica y promotores de ensayos iniciados por investigador. Es decir, exactamente el segmento que no puede permitirse licenciar las plataformas comerciales existentes.

- **Beneficiario indirecto:** los pacientes candidatos a participar, ya que una selección de centros mejor informada acorta el tiempo hasta que un tratamiento en investigación queda disponible y reduce el número de ensayos que se cancelan por reclutamiento insuficiente.

- **Beneficiario secundario:** los propios centros investigadores infravalorados. Un centro pequeño con excelente historial en una indicación concreta pero sin relación previa con el promotor es hoy invisible; un sistema basado en historial público lo hace visible.

### Por qué tiene valor

- **Mejor toma de decisiones.** Sustituye una estimación autoinformada y optimista por evidencia histórica contrastable del rendimiento previo de cada centro en la indicación concreta del estudio.

- **Reducción de costes.** Evitar la activación de centros con alta probabilidad de no reclutar elimina un coste fijo íntegro por cada acierto.

- **Detección de riesgos.** Permite identificar de antemano centros y países con historial de estudios terminados anticipadamente por reclutamiento lento, y protocolos cuyos criterios de elegibilidad son tan restrictivos que anticipan problemas de reclutamiento.

- **Mejora de la planificación.** Aporta una previsión de la curva de reclutamiento (pacientes por centro y mes) sobre la que construir el calendario del estudio en lugar de asumir una tasa uniforme.

- **Transparencia.** Cada recomendación se acompaña de los identificadores NCT concretos que la justifican, de modo que el usuario puede verificar la evidencia en el registro público en lugar de confiar en una puntuación opaca.

- **Generación de conocimiento.** La pregunta de fondo —cuánto rendimiento de selección de centros se puede alcanzar usando exclusivamente datos abiertos— no tiene hoy una respuesta publicada, y es interesante con independencia del resultado.

### Viabilidad de datos (valoración preliminar)

La viabilidad es alta y este es el principal argumento a favor de la idea. AACT aporta simultáneamente las variables predictoras y la variable objetivo, sin necesidad de datos sintéticos ni de acuerdos de confidencialidad. El histórico por centro se reconstruye a partir de las tablas de centros y localizaciones; la variable objetivo se obtiene del estado final del estudio, del campo de texto libre en el que el promotor explica por qué se detuvo, y de la comparación entre la matrícula prevista y la real. Clasificar automáticamente ese texto libre para distinguir las paradas por reclutamiento insuficiente de las paradas por otros motivos es en sí mismo un subproblema de procesamiento de lenguaje natural con valor propio.

### ¿Esto no lo hace ya ChatGPT?

No, y el motivo no es la capacidad del modelo sino la naturaleza del problema. Primero, el volumen: una base relacional de más de cuarenta tablas y dos décadas de historia no cabe en una conversación, ni siquiera troceada. Segundo, la naturaleza de la tarea: elegir la mejor combinación de centros bajo restricciones de presupuesto, número y distribución geográfica es un problema de optimización combinatoria, no de generación de texto; un asistente generalista selecciona de forma voraz, centro a centro, lo que produce carteras sistemáticamente peores que la solución óptima conjunta. Tercero, el determinismo: la misma consulta repetida devuelve ordenaciones distintas, algo inaceptable para una decisión que después hay que justificar ante un comité. Y cuarto, la trazabilidad: el sistema propuesto ancla cada afirmación a registros públicos verificables, mientras que un asistente puede atribuir a un centro una experiencia que no consta en ningún sitio.

### Posicionamiento frente a las soluciones existentes

Este mercado existe y está dominado por actores consolidados: Citeline (Sitetrove y Trialtrove, con inteligencia sobre cientos de miles de investigadores y centros, y desde 2024 con módulos que aplican aprendizaje automático y grandes modelos de lenguaje al diseño de protocolo y a la selección de investigadores), IQVIA (identificación de centros mediante datos de vida real y modelado predictivo) y Medidata AI (analítica de viabilidad y previsión de reclutamiento).

Los productos comerciales se apoyan en datos propietarios curados manualmente, tras licencias de coste elevado, y devuelven recomendaciones que el cliente no puede auditar ni reproducir. La propuesta aquí es la alternativa abierta y reproducible: mismos objetivos, exclusivamente datos públicos, metodología y métricas publicadas, y evidencia verificable por el usuario. El valor no está en superar a los incumbentes, sino en cuantificar cuánto de su rendimiento es alcanzable sin sus datos y en servir al segmento que nunca los va a licenciar.

### Riesgos y limitaciones reconocidas

- **Ausencia de identificador único de centro.** Un mismo hospital aparece en el registro con múltiples grafías, abreviaturas e idiomas. Normalizar y deduplicar centros a lo largo de veinte años y ciento setenta países es un problema de vinculación de registros no trivial, y previsiblemente consumirá una parte importante del esfuerzo del proyecto. Es un riesgo, pero también una de las aportaciones técnicas más sólidas del trabajo.

- **Sesgo de registro.** ClinicalTrials.gov cubre con mucha mayor densidad los ensayos estadounidenses y los sujetos a obligación legal de registro. La cobertura de centros europeos y de ensayos académicos es menor, lo que limita la generalización de las conclusiones y debe declararse.

- **Ausencia de datos de pacientes.** El registro no contiene información epidemiológica ni de volumen de pacientes por centro, que es precisamente la ventaja de los proveedores comerciales. El modelo predice a partir de comportamiento histórico observado, no de disponibilidad real de pacientes.

- **Contexto regulatorio en movimiento.** La normativa estadounidense (FDORA) obliga a los promotores de determinados estudios pivotales a presentar un plan de diversidad con objetivos de matriculación desglosados por edad, sexo, raza y etnia. Sin embargo, la guía de implementación de la FDA sigue en fase de borrador y el requisito de presentación se activará meses después de que se publique la versión final. Por tanto, la restricción de representatividad demográfica se incorporará al optimizador como funcionalidad opcional y parametrizable, justificada por generalización científica, y no como un requisito legal ya vigente.

## Idea 2 — SentinelaPV: detección y priorización de señales de seguridad de medicamentos

### Problema que resuelve

**Qué ocurre actualmente.** Una vez que un medicamento se comercializa, su seguridad se vigila a través de bases de notificación espontánea: profesionales sanitarios, pacientes y fabricantes notifican sospechas de reacciones adversas a las agencias reguladoras. La base estadounidense —FAERS, actualmente en proceso de integración en el nuevo sistema AEMS de la FDA— publica ficheros trimestrales con demografía, fármacos, reacciones codificadas y desenlaces. Detectar en ese flujo una señal de seguridad, es decir, una asociación entre un fármaco y una reacción que aparece con una frecuencia desproporcionada, exige integrar los ficheros en una base relacional, limpiarlos y aplicar estadística de desproporcionalidad, seguido de revisión médica experta.

**Por qué supone un problema.** Los datos son masivos y están notablemente sucios. El mismo caso puede aparecer duplicado a través de varias notificaciones sucesivas; el nombre del fármaco se recoge en texto libre, mezclando marcas comerciales, denominaciones genéricas, combinaciones y errores ortográficos en varios idiomas; y la información de dosis y fechas es irregular. Las suites comerciales de detección de señales son caras y quedan fuera del alcance de laboratorios pequeños, fabricantes de genéricos, consultoras de farmacovigilancia y grupos académicos, que acaban trabajando con el panel público de consulta o directamente con hojas de cálculo.

**Qué decisión o proceso podría mejorar con datos.** Qué asociaciones fármaco-reacción priorizar para revisión médica en el ciclo de trabajo semanal o mensual del departamento de farmacovigilancia. Es una decisión de triaje: el volumen de asociaciones posibles supera con mucho la capacidad de revisión humana, de modo que ordenar bien la cola es exactamente donde el dato aporta valor.

**Por qué no es un ejercicio técnico.** La farmacovigilancia es una obligación legal para todo titular de autorización de comercialización, con una figura responsable designada ante la agencia. El proceso existe, es obligatorio, consume recursos y hoy se resuelve con herramientas caras o con métodos manuales.

### Motivación para realizar el proyecto

- **Relevancia social.** La detección temprana de un problema de seguridad tiene un impacto directo y medible en salud pública. Es uno de los pocos casos en los que un proyecto de datos puede argumentar un beneficio en términos de daño evitado.

- **Interés profesional y personal.** El autor trabajó durante cinco años en soporte a proyectos farmacéuticos, incluida la recepción y gestión de comunicaciones de seguridad y emergencias médicas. Conoce el origen del dato: cómo se recoge una notificación, qué se pregunta, qué campos quedan incompletos y por qué el ruido tiene la forma que tiene. Esa perspectiva es poco frecuente en quien analiza estas bases desde fuera.

- **Interés técnico.** El proyecto es intensivo en ingeniería de datos: descarga y versionado de ficheros trimestrales, modelado relacional, deduplicación a escala, normalización de entidades farmacológicas contra vocabularios estandarizados, estadística de desproporcionalidad, análisis temporal de la evolución de una señal y visualización.

- **Utilidad para un colectivo concreto.** Departamentos de farmacovigilancia sin presupuesto para suites comerciales, y grupos de investigación académica en seguridad de medicamentos.

- **Existencia de datos.** La FDA publica los ficheros trimestrales en formato ASCII y XML de forma abierta, con histórico desde 2004, y ofrece además una API pública que devuelve los mismos datos en formato JSON. El volumen y la estructura relacional de la fuente encajan directamente con el trabajo en PostgreSQL.

### A quién impacta

- **Usuario directo:** responsables y técnicos de farmacovigilancia de laboratorios pequeños y medianos, fabricantes de genéricos y consultoras especializadas que prestan el servicio de forma externalizada.

- **Organizaciones beneficiadas:** grupos de investigación académica en seguridad de medicamentos, servicios de farmacia hospitalaria y centros autonómicos de farmacovigilancia.

- **Beneficiario indirecto:** pacientes y profesionales prescriptores, a través de una detección más temprana de riesgos.

- **Uso divulgativo:** periodismo de datos sanitario y asociaciones de pacientes, que hoy carecen de una herramienta accesible para explorar estas bases con rigor metodológico.

### Por qué tiene valor

- **Detección de riesgos.** Es el propósito central del sistema: anticipar la identificación de una asociación potencialmente peligrosa.

- **Automatización de tareas.** Sustituye un proceso manual de descarga, integración y cálculo que hoy se repite cada trimestre en muchas organizaciones.

- **Ahorro de costes.** Ofrece una alternativa abierta a herramientas comerciales de precio elevado para el segmento que no puede acceder a ellas.

- **Mejor toma de decisiones.** Convierte una cola de revisión inabarcable en una lista priorizada con criterios estadísticos explícitos y reproducibles.

- **Transparencia.** Publicar el método y el código permite que un tercero reproduzca exactamente el mismo resultado, algo que las herramientas propietarias no permiten.

### Viabilidad de datos (valoración preliminar)

Alta en cuanto a disponibilidad y volumen, con una salvedad importante que conviene verificar antes de comprometerse: los términos de reacción de la base están codificados con un diccionario médico regulatorio cuya redistribución está sujeta a licencia. El proyecto debe diseñarse de modo que el análisis y el código sean públicos sin redistribuir el diccionario en sí.

### ¿Esto no lo hace ya ChatGPT?

No. La detección de señales es un cálculo estadístico sobre millones de registros: no es un problema de lenguaje, sino de agregación y contraste sobre tablas de contingencia. Un asistente generalista no puede ingerir el volumen, no puede garantizar la exhaustividad del cálculo y no puede deduplicar casos de forma reproducible. Además, la parte más difícil y la que más determina la calidad del resultado —normalizar nombres de fármacos en texto libre y eliminar duplicados— es precisamente trabajo de ingeniería de datos, no de conversación.

### Riesgos y limitaciones reconocidas

- **Sesgos estructurales de la notificación espontánea.** Existe infranotificación, y la notificación aumenta artificialmente cuando un riesgo se hace público o mediático. Además, no hay denominador: se desconoce cuántos pacientes tomaron el fármaco, por lo que no se puede calcular incidencia ni establecer causalidad. El producto debe presentarse explícitamente como un sistema de priorización de hipótesis para revisión humana, nunca como un detector de relaciones causales.

- **Duplicados.** La eliminación de casos duplicados condiciona por completo la validez de los estadísticos; es el punto crítico del pipeline.

- **Campo académico muy poblado.** Existe abundante literatura y varios paquetes de código abierto que hacen análisis de desproporcionalidad. La aportación diferencial debe estar en el producto y en la calidad del pipeline de limpieza, no en el método estadístico, que es conocido.

## Idea 3 — LinguaSafe: auditoría multilingüe de la información de producto de medicamentos

*Esta es la idea más original de las tres y la que menos se parece a lo que existe en el mercado. Nace de una intersección de perfil: traducción profesional, industria farmacéutica y ciencia de datos.*

### Problema que resuelve

**Qué ocurre actualmente.** Todo medicamento autorizado por procedimiento centralizado en la Unión Europea publica su información de producto —ficha técnica para profesionales, etiquetado y prospecto para pacientes— en las veinticuatro lenguas oficiales de la UE, además de islandés y noruego. Esas versiones no son traducciones libres: deben ser fieles al texto inglés adoptado y ajustarse a una plantilla común y a un repertorio de declaraciones y términos estándar que la agencia europea publica en todos los idiomas. La revisión lingüística la realizan los estados miembros y las empresas en plazos muy comprimidos, y cada modificación posterior del medicamento obliga a rehacer y revisar de nuevo el conjunto completo de anexos en todos los idiomas.

**Por qué supone un problema.** El proceso es manual, repetitivo y se realiza bajo presión de calendario, sobre un material en el que un error tiene consecuencias clínicas: una dosis mal transcrita, una contraindicación omitida, una frecuencia de administración alterada o una advertencia suavizada en una lengua concreta son causas potenciales de error de medicación. A ello se suma que el prospecto está sujeto a requisitos de legibilidad y de comprobación con pacientes, y existe evidencia de que muchos prospectos siguen resultando difíciles de entender para el público al que van dirigidos.

**Qué decisión o proceso podría mejorar con datos.** Dónde concentrar el esfuerzo limitado de revisión lingüística humana. En lugar de revisar veintiséis versiones con la misma intensidad, el sistema señala qué secciones y qué idiomas presentan divergencias respecto al original o desviaciones de la terminología estándar, y ordena la revisión por riesgo. Es, de nuevo, un problema de triaje sobre un recurso escaso.

**Por qué no es un ejercicio técnico.** La revisión lingüística de la información de producto es un paso obligatorio del procedimiento regulatorio europeo, con actores y plazos definidos, y con un sector de servicios lingüísticos especializados que factura por realizarla. El problema no es hipotético: es un proceso industrial existente.

### Motivación para realizar el proyecto

- **Encaje único con el perfil del autor.** Licenciado en Traducción e Interpretación, con dominio de español, inglés, francés y portugués, cinco años de experiencia en la industria farmacéutica y formación en ciencia de datos. Los tres componentes del problema —lengua, regulación farmacéutica y análisis de datos— convergen exactamente en ese punto, lo que hace que este proyecto sea difícilmente replicable por otro perfil.

- **Relevancia social.** La calidad y la comprensibilidad de la información que acompaña a un medicamento afecta directamente a la seguridad del paciente, y de forma desigual: el paciente que lee el prospecto en una lengua minoritaria depende por completo de la calidad de esa traducción.

- **Interés técnico.** El proyecto es intensivo en procesamiento de lenguaje natural aplicado: extracción de texto de documentos con estructura compleja, segmentación por secciones, alineación de textos paralelos, representaciones vectoriales multilingües para detectar divergencias semánticas, comprobaciones deterministas de coherencia numérica y métricas de legibilidad adaptadas a cada idioma.

- **Utilidad para un colectivo concreto.** Departamentos de asuntos regulatorios, proveedores de servicios lingüísticos del sector de ciencias de la vida y revisores de agencias nacionales.

- **Existencia de datos.** La agencia europea publica la información de producto de los medicamentos autorizados centralmente en todas las lenguas oficiales, junto con las plantillas y las declaraciones estándar traducidas, y ofrece descargas de datos estructurados sobre los medicamentos evaluados. Existe además un corpus paralelo de referencia ampliamente utilizado en investigación de traducción automática construido a partir de estos mismos documentos, útil como material de contraste y evaluación.

### A quién impacta

- **Usuario directo:** gestores de asuntos regulatorios de titulares de autorización de comercialización, responsables de calidad de proveedores de traducción especializada en ciencias de la vida y revisores lingüísticos de agencias nacionales de medicamentos.

- **Organizaciones beneficiadas:** laboratorios que gestionan carteras amplias de productos con actualizaciones frecuentes, para los que el coste acumulado de la revisión multilingüe es significativo; y empresas de localización médica, que pueden usarlo como control de calidad previo a la entrega.

- **Beneficiario indirecto:** pacientes y profesionales sanitarios de países cuya lengua recibe menos escrutinio, que son precisamente los más expuestos a un error de traducción no detectado.

- **Uso investigador:** grupos de traductología, terminología médica y comunicación en salud, que hoy carecen de una medición sistemática de la divergencia interlingüística en este corpus.

### Por qué tiene valor

- **Detección de riesgos.** Identifica discrepancias con potencial impacto clínico, con especial fiabilidad en las comprobaciones numéricas, que son objetivas, automatizables y críticas.

- **Ahorro de tiempo.** Concentra la revisión humana donde hay indicios de problema en lugar de repartirla uniformemente entre veintiséis versiones.

- **Automatización de tareas.** Sustituye comprobaciones repetitivas y mecánicas que hoy se hacen leyendo documentos en paralelo.

- **Mejor experiencia de usuario final.** La medición de legibilidad por idioma y sección permite señalar los prospectos objetivamente más difíciles y orientar su mejora.

- **Generación de conocimiento.** Cuantificar de forma sistemática cuánta divergencia existe entre las versiones lingüísticas de la información de producto europea es una pregunta con interés académico propio y sin respuesta publicada a gran escala.

### Viabilidad de datos (valoración preliminar)

Alta en disponibilidad: el corpus es público, masivo, multilingüe y está alineado por construcción, ya que cada versión lingüística corresponde al mismo documento y sigue la misma plantilla de secciones. La dificultad no está en conseguir los datos sino en procesarlos: la extracción de texto de documentos con maquetación compleja en veintiséis idiomas es un trabajo sucio y laborioso, y constituye el núcleo real del esfuerzo de ingeniería.

### ¿Esto no lo hace ya ChatGPT?

Parcialmente, y esa parte no es el producto. Un asistente generalista compara bien dos párrafos que se le peguen en una conversación. Lo que no puede hacer es auditar de forma exhaustiva, determinista y reproducible miles de documentos en veintiséis idiomas, garantizar que ninguna cifra ha quedado sin comprobar, ni producir el mismo resultado dos veces sobre la misma entrada. En un contexto regulado, un hallazgo que no se puede reproducir no sirve como evidencia de control de calidad. Además, el componente más valioso del sistema —la comprobación de coherencia numérica y de terminología estándar— es determinista por diseño, precisamente para no depender del criterio variable de un modelo generativo.

### Riesgos y limitaciones reconocidas

- **Calidad de la extracción.** Los documentos originales tienen estructuras heterogéneas; una segmentación defectuosa por secciones generaría falsos positivos en cascada. Conviene validar la extracción antes de construir nada encima.

- **Validación de los hallazgos.** Confirmar que una divergencia detectada es realmente un error requiere competencia en la lengua evaluada. Mitigación: limitar la validación cualitativa a los idiomas que el autor domina (español, inglés, francés y portugués) y apoyar el resto en comprobaciones objetivas —cifras, unidades, presencia o ausencia de secciones y declaraciones estándar— que no dependen del juicio lingüístico.

- **Riesgo de sobredimensionar el alcance.** Auditar veintiséis idiomas y todas las secciones desde el principio es inabordable. La versión mínima viable debería acotarse a un subconjunto de medicamentos y a las comprobaciones de mayor impacto clínico.

## Comparativa y valoración de las tres ideas

| **Criterio**                 | **SiteForge**               | **SentinelaPV**            | **LinguaSafe**           |
|------------------------------|-----------------------------|----------------------------|--------------------------|
| Claridad del comprador       | Alta                        | Alta                       | Media-alta               |
| Disponibilidad de datos      | Muy alta                    | Muy alta                   | Alta                     |
| Dificultad de la ingeniería  |                             |                            |                          |
| de datos                     | Alta                        | Muy alta                   | Alta                     |
| Riqueza metodológica         | Muy alta (ML + optimización)| Media-alta (estadística)   | Alta (PLN multilingüe)   |
| Originalidad frente al       |                             |                            |                          |
| mercado                      | Baja (mercado maduro)       | Media                      | Alta                     |
| Encaje con el perfil del     |                             |                            |                          |
| autor                        | Muy alto                    | Muy alto                   | Único                    |
| Riesgo principal             | Normalización de centros    | Duplicados y licencia      | Extracción y validación  |
|                              |                             | del diccionario multilingüe|                          |

### Recomendación para la Entrega 2

**Primera opción: SiteForge.** Es la propuesta con mejor relación entre valor demostrable y riesgo controlado. La fuente de datos aporta a la vez las variables predictoras y la variable objetivo real, lo que permite una evaluación cuantitativa honesta con métricas comparables frente a alternativas más simples. Encadena el mayor número de competencias del máster y se dirige a un comprador identificable. Su punto débil, la existencia de competencia comercial madura, se convierte en fortaleza si el proyecto se plantea como pregunta de investigación —cuánto rendimiento se alcanza solo con datos abiertos— en lugar de como afirmación de superioridad.

**Alternativa fuerte: LinguaSafe.** Es la opción más distintiva y la que produce un portafolio menos comparable con el de cualquier otro alumno. Recomendable si se prioriza la originalidad y la diferenciación profesional sobre la solidez del componente de modelado predictivo. Requiere acotar el alcance con disciplina desde el primer día.

**Tercera opción: SentinelaPV.** Sólida y socialmente relevante, pero es la que compite con más literatura previa y con más herramientas de código abierto ya existentes, y arrastra una incógnita de licencia que conviene resolver antes de comprometerse.

## Anexo — Ideas valoradas y descartadas

Se recogen aquí las alternativas consideradas durante la fase de ideación y el motivo de su descarte, para dejar constancia del criterio aplicado.

| **Idea considerada**                | **Motivo del descarte**                                                      |
|-------------------------------------|------------------------------------------------------------------------------|
| Tutor personalizado de chino con IA | Alcance difícil de contener y evaluación débil: sin usuarios reales, la      |
|                                     | personalización solo puede demostrarse con datos simulados. Mercado saturado |
|                                     | y componente de datos secundario frente al de contenido.                     |
| Guía turística inteligente          | Existe una aplicación previa del autor sobre la que construir, pero el dato  | 
| personalizada                       | es escaso y habría que generarlo desde cero. El componente de ciencia de     | 
|                                     | datos quedaría subordinado al desarrollo web.                                |
| Motor genérico de composición de    | Requiere datos personales sensibles a los que no hay acceso, obligando a     |
| equipos a partir de currículums     | trabajar con currículums sintéticos; el mercado de plataformas internas de   |
|                                     | talento está muy poblado y los sistemas de IA aplicados a selección de       | 
|                                     | personal son de alto riesgo bajo la normativa europea, lo que añade una      |
|                                     | carga de cumplimiento desproporcionada para un proyecto académico.           |
| Motor de composición de equipos     | Mantiene el problema de fondo: sin datos reales de recursos humanos, la      |
| verticalizado a investigación       | evaluación depende íntegramente de datos sintéticos generados por el propio  |
| clínica                             | autor, lo que debilita la credibilidad de los resultados frente a las tres   |
|                                     | ideas seleccionadas, que se apoyan en datos públicos reales.                 |

## Próximos pasos hacia la Entrega 2

- Realizar un sondeo técnico de la fuente de datos de la idea preferida antes de comprometerse: conectarse, medir volumen real, comprobar el porcentaje de valores ausentes en los campos críticos y evaluar el grado de suciedad de los identificadores.

- Verificar las condiciones de licencia y uso de todas las fuentes implicadas, especialmente de los vocabularios y diccionarios controlados.

- Definir la versión mínima viable y lo que queda explícitamente fuera de alcance.

- Establecer el protocolo de evaluación —métricas, alternativas de referencia y criterio de éxito— antes de construir el modelo.
