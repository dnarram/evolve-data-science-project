# Guion del vídeo: explicación y demostración de SiteForge

Guion para grabar el vídeo de la entrega final, de 8 a 10 minutos. Combina la [presentación](06_presentacion.pptx), cuyas notas del orador contienen este mismo texto diapositiva a diapositiva, con una demostración en directo de la aplicación. La [tesis](06_trabajo_fin_de_master.md) desarrolla cada punto.

## Antes de grabar

Hágalo una sola vez, con tiempo. Cada paso es un comando que se copia y se pega en la terminal, desde la carpeta del repositorio.

1. **Prepare la cohorte completa**, si no lo ha hecho ya. Tarda alrededor de un minuto:

   ```bash
   curl -L -O https://github.com/dnarram/evolve-data-science-project/releases/download/entrega-03/studies.jsonl.gz
   uv run python scripts/prepare_cohort.py studies.jsonl.gz
   ```

   Debe terminar con la frase `The cohort is ready and every step reproduced its record.`

2. **Arranque la aplicación** y déjela abierta en esa terminal:

   ```bash
   uv run siteforge serve
   ```

3. **Abra el navegador** en <http://127.0.0.1:8000>. Debe aparecer la pregunta «¿Qué centros tienen experiencia demostrable en una indicación?», sin ningún aviso de demostración.

4. **Abra una segunda terminal** para los dos comandos de la demostración y auméntele el tamaño de letra.

5. **Abra la presentación** en modo presentador, para leer las notas.

6. **Ensaye una vez** con un cronómetro. Si se pasa de diez minutos, acorte los bloques 2 y 7, nunca la demostración.

## El vídeo, bloque a bloque

| Bloque | Minutos | En pantalla |
|---|---|---|
| 1. Presentación | 0:00 a 0:30 | Diapositiva 1 |
| 2. El problema y la pregunta | 0:30 a 1:45 | Diapositivas 2 y 3 |
| 3. Datos y método | 1:45 a 3:00 | Diapositivas 4 y 5 |
| 4. Resultados | 3:00 a 4:45 | Diapositivas 6, 7 y 8 |
| 5. Demostración | 4:45 a 8:00 | Navegador y terminal |
| 6. Ingeniería | 8:00 a 8:45 | Diapositiva 11 |
| 7. Límites y cierre | 8:45 a 9:30 | Diapositivas 12 y 13 |

Las diapositivas 9 y 10 son capturas del producto: en el vídeo las sustituye la demostración. Sirven de respaldo si la aplicación falla durante la grabación.

### Bloque 1. Presentación (30 segundos)

> Soy David Naranjo. Este es SiteForge, mi Trabajo Fin de Máster: un producto que ayuda a elegir hospitales para un ensayo clínico usando solo datos públicos. Voy a contar el problema, cómo lo resolví, qué funcionó y qué falló, y a enseñar el producto en marcha.

### Bloque 2. El problema y la pregunta (75 segundos)

> Elegir mal un centro es caro. En un estudio con cerca de dieciséis mil centros, uno de cada diez no incluyó a ningún paciente. Quien prepara la lista de centros parte de los que ya conoce y de cuestionarios que rellenan los propios centros.
>
> El registro público ClinicalTrials.gov dice dónde se hizo cada ensayo, pero no identifica los hospitales: cada promotor escribe el nombre a su manera. Este es el mismo hospital escrito de tres formas.
>
> El proyecto empezó con más ambición. La revisión pidió una sola decisión, sólida y medible, y el alcance se redujo a esta pregunta: dada una indicación y una fase, qué centros españoles tienen experiencia demostrable y qué ensayos lo acreditan. El registro no publica el reclutamiento por centro, así que mido experiencia, no rendimiento.

### Bloque 3. Datos y método (75 segundos)

> La cohorte son 3.185 ensayos de oncología con centros en España, con 21.511 filas de centro. No se pide ningún dato de personas. Solo el setenta por ciento de las filas tiene un nombre identificable, y esa cobertura se declara en el producto.
>
> El método tiene cinco pasos: normalizar los nombres, elegir qué pares comparar, compararlos con tres similitudes de texto, clasificar cada par con una regresión logística y agrupar los pares en centros.
>
> Las etiquetas parten de una propuesta asistida que revisé y acepté nombre a nombre: 476 nombres. El reparto es por centro, para evaluar con hospitales que el modelo no ha visto. Y las reglas de decisión se escribieron antes de medir: el criterio de éxito, una sola evaluación y resultados que no se sobrescriben.

### Bloque 4. Resultados (105 segundos)

> El clasificador cumple su criterio. En la evaluación única obtiene un F1 de 0,723, frente a 0,628 de la mejor línea base sin entrenamiento, y la supera en los nombres poco frecuentes con intervalos que excluyen el cero. La mejora es real, pero puede ser pequeña.
>
> Pero el sistema completo falla. El producto no muestra pares, muestra centros, y de extremo a extremo la precisión era de 0,050. La agrupación unía todo lo que estuviera conectado, y una cadena de nombres parecidos juntaba hospitales distintos: un solo «centro» reunía 3.255 grafías. Como las reglas estaban escritas, no lo corregí en ese momento; lo presenté tal cual.
>
> Después comparé cuatro maneras de agrupar, con una regla escrita y solo con las etiquetas de entrenamiento. Ganó el enlace promedio. La precisión sube a 0,857, pero tiene un precio: deja sin unir la mitad de los pares de un mismo hospital. Y estas cifras son un análisis posterior, no una evaluación, porque los datos de prueba ya se habían visto.

### Bloque 5. Demostración (3 minutos y 15 segundos)

Pase al navegador. Hable mientras hace cada paso; no hace falta leer.

| Paso | Qué hacer | Qué decir |
|---|---|---|
| 1 | Mostrar la página de inicio | «Esta es la aplicación con la cohorte completa. La pregunta es el titular.» |
| 2 | Escribir `Carcinoma` en el campo, elegir «Carcinoma, Non-Small-Cell Lung» y pulsar «Buscar centros» | «Las indicaciones son los términos del registro, en inglés. Busco cáncer de pulmón no microcítico.» |
| 3 | Señalar las cuatro cautelas | «Antes que los resultados, cuatro avisos que no se pueden plegar: experiencia no es rendimiento, cada cifra depende del modelo, los datos son parciales y los ensayos retirados no cuentan.» |
| 4 | Señalar el resumen y la primera fila | «Hay 262 centros. Cada fila dice cuántos ensayos acreditan al centro y enlaza los más recientes. No hay columna de puesto: el orden no mide calidad.» |
| 5 | Pulsar un identificador NCT de la primera fila; volver | «Cada ensayo se abre en ClinicalTrials.gov. Esa es la evidencia.» |
| 6 | Pulsar el nombre del primer centro | «Este es el detalle. Arriba, las formas en que el registro escribe este hospital, que el modelo ha unido.» |
| 7 | Bajar hasta «nombres parecidos sin sumar» | «Y aquí lo que el modelo no ha unido. Esta grafía es claramente el mismo hospital y no se sumó: son 36 ensayos de esta indicación. El producto no los esconde. Otras son de otros hospitales, y por eso decide el usuario.» |
| 8 | Volver y pulsar «Descargar la lista» | «La lista se descarga con todos los ensayos de cada centro, para el informe.» |
| 9 | En la segunda terminal, ejecutar el primer comando de abajo | «La aplicación dice siempre qué datos sirve: la cohorte, su fecha y la huella que los identifica.» |
| 10 | Ejecutar el segundo comando | «Y la API puntúa dos nombres a petición: aquí el modelo los da por el mismo centro.» |

Los dos comandos de la segunda terminal:

```bash
curl -s http://127.0.0.1:8000/health
```

```bash
curl -s http://127.0.0.1:8000/api/pairs -H 'content-type: application/json' -d '{"name_a": "Hospital Vall d Hebron", "name_b": "Vall d Hebron University Hospital"}'
```

El primero debe responder con `"dataset":"cohort"`. El segundo, con `"same_site":true`.

### Bloque 6. Ingeniería (45 segundos)

> Todo se reproduce desde el repositorio. La imagen de Docker se construye sola y falla si el modelo que entrena no es el registrado. La aplicación no arranca si una tabla no es la que espera. Y cada cambio pasa más de ochocientas pruebas automáticas; una de ellas contrasta cada cifra de la tesis con el fichero del que sale. Nadie ha usado todavía la aplicación, así que la observabilidad se probó con tráfico simulado, y así se declara.

### Bloque 7. Límites y cierre (45 segundos)

> Los límites: el producto mide experiencia, no rendimiento; las etiquetas parten de una propuesta que revisó una sola persona; hay pocos centros de prueba, y por eso los intervalos son anchos.
>
> Lo que deja el trabajo: que evaluar los pares no es evaluar el sistema, y que escribir las reglas antes de medir cuesta, pero hace que cada cifra signifique lo que dice. Y lo que el modelo aporta al sistema completo, medido después contra la línea base, no está demostrado con 64 centros de prueba.
>
> El repositorio es público y la demostración se arranca con dos comandos. Gracias.

## Si algo falla al grabar

- **La aplicación no arranca** y dice `Refused to start`: falta preparar la cohorte. Repita el paso 1 de «Antes de grabar».
- **La página muestra un aviso de «muestra de 25 ensayos»**: está sirviendo la demostración, no la cohorte. Cierre la aplicación y arránquela con `uv run siteforge serve`, sin nada más.
- **El navegador no abre un ensayo**: es ClinicalTrials.gov, no la aplicación. Dígalo y siga.
- **No da tiempo**: use las diapositivas 9 y 10 en lugar de la demostración completa, y haga solo los pasos 2, 6 y 7.

## Después de grabar

Suba el vídeo donde le indique el profesor y pase el enlace para añadirlo al README, en el índice de la entrega.
