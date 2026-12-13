# Protocolo de Mantenimiento de Scrapers (Cine Gran Canaria)

Este documento detalla las reglas de oro y las soluciones técnicas implementadas para garantizar que la captura de datos sea robusta, especialmente durante el cambio de día (medianoche y 8:00 AM).

## 1. Reglas de Gestión de Fechas (Sincronización Total)

Para evitar que los cines muestren datos del día anterior o listas vacías durante las primeras horas de la mañana, TODOS los scrapers deben ignorar la "fecha por defecto" de las webs de los cines y forzar la fecha actual de Canarias (`Atlantic/Canary`), sin fallbacks silenciosos a otros días.

### A. Artesiete Las Terrazas
- **Lógica**: La web usa IDs rotativos para las pestañas de los días. 
- **Solución**: Se busca el elemento `<a>` cuyo atributo `mostrar` contiene el texto de la fecha de hoy (formato `dd/mm`). Del ID de ese elemento se extrae el contenedor correcto.
- **Punto Crítico**: Nunca usar `id="0"` fijo ni hacer fallback a `id="0"` si no aparece la pestaña de hoy, ya que mezclaría pases de otros días.

### B. Yelmo Cines (Vecindario, Alisios, Las Arenas)
- **Lógica**: La API devuelve un array de objetos `Dates`. El primero (`index 0`) suele ser el día anterior hasta que el cine "rota" su sistema (aprox. 3:00 AM).
- **Solución**: El scraper busca estrictamente en el array `Dates` el objeto cuyo campo `ShowtimeDate` coincida con hoy (aceptando tanto `DD mes` con cero inicial, ej. `"01 diciembre"`, como `D mes`).
- **Punto Crítico (Sesión previa)**: `https://www.yelmocines.es/now-playing.aspx/GetNowPlaying` sin cookies de sesión devuelve `403 Forbidden`. Es obligatorio hacer un `GET` previo a `https://yelmocines.es/cartelera/las-palmas/las-arenas` y enviar el `POST` a `https://yelmocines.es/now-playing.aspx/GetNowPlaying` con `Origin` y `Referer`.
- **Sin fallback engañoso**: Si no encuentra la fecha exacta de hoy, devuelve vacío para ese cine y conserva su fecha anterior en `CINEMA_UPDATED_AT` en lugar de usar `dates[0]`.

### C. Ocine Siete Palmas
- **Lógica**: La web principal (`https://ocinepremium7palmas.es/`) migró a una SPA que embebe un iframe de `https://tickets.ocinepremium7palmas.es/` (el antiguo `/components/com_cines/json/es_cartellera.json` devuelve HTML).
- **Solución**:
    - Se llama a `POST https://tickets.ocinepremium7palmas.es/api/v1/init` para obtener el `token`.
    - Se consulta `POST https://tickets.ocinepremium7palmas.es/api/v1/sessions` para listar `pelicules`.
    - Para cada película se consulta `GET https://tickets.ocinepremium7palmas.es/api/v1/pelicula/{id}?lang=es` leyendo tanto `sessions` como `subPelicules[*].sessions`.
    - **Coincidencia estricta de hoy**: Solo se aceptan sesiones de la fecha real de hoy (`YYYY-MM-DD`). Si Ocine aún no publicó pases para hoy o falla la captura, `main.py` conserva los datos previos y su fecha real anterior en `CINEMA_UPDATED_AT`.

## 2. Enriquecimiento de Datos (TMDb)

### Caché Persistente (`scraper/tmdb_cache.json`)
Para evitar exceder los límites de la API de TMDb y acelerar el proceso, se mantiene un historial de películas:
- Si una película ya ha sido buscada antes, se recupera su poster, nota y resumen del JSON.
- Las nuevas películas se añaden automáticamente a la memoria al finalizar el scraping.

### Limpieza de Títulos
Antes de buscar en TMDb, el script limpia los títulos de coletillas como "(Atmos)", "(Vose)" o "¡!".

## 3. Despliegue, Automatización y Refresco en Vivo
- El scraper se ejecuta automáticamente vía **GitHub Actions** cada día a las **09:23 UTC** (`--force`), con reintentos a las **10:23** y **11:23 UTC** usando `python scraper/main.py --retry-missing` para reintentar únicamente los cines que sigan desactualizados o vacíos.
- Los datos se guardan en `src/data.js` con `MOVIE_DATA`, `CINEMA_UPDATED_AT` (fecha real por cada cine) y `LAST_UPDATED` (fecha mínima común). Si ningún cine obtiene datos nuevos de hoy, `main.py` no modifica `src/data.js` ni falsea las fechas.
- Si CloudFront o un bloqueo de IP impide capturar algún cine directamente desde GitHub Actions (por ejemplo, Yelmo 403), `scraper/main.py` consulta automáticamente como respaldo `https://cine-grancanaria.vercel.app/api/refresh` validando la fecha de hoy; si tampoco se recupera, conserva los datos previos y su fecha real anterior en `CINEMA_UPDATED_AT`.
- Al abrir la web (o al volver a una pestaña de otro día), si algún cine no tiene fecha de hoy, la app llama automáticamente a la Serverless Function `api/refresh.js` (`/api/refresh` en Vercel, excluida de rewrites en `vercel.json`) ocultando las sesiones antiguas mientras actualiza, y guarda por cine en `localStorage` (`cine_gc_live_cache_v2`) únicamente los cines actualizados con éxito.

---
> [!NOTE]
> Si algún cine cambia su estructura web, empezar siempre revisando los scripts de depuración en `scratch/` para identificar nuevos selectores CSS o estructuras JSON.
