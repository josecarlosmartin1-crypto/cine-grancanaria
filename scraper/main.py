import cloudscraper
import json
import re
import os
import sys
import datetime
import time
try:
    from zoneinfo import ZoneInfo
except ImportError:
    ZoneInfo = None
from bs4 import BeautifulSoup

# Forzamos encoding UTF-8 para consola en Windows si es necesario
if sys.stdout.encoding != 'utf-8':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# Configuración TMDb
TMDB_API_KEY = "f93979c3b2100a4a37b08d7c1228f32c"
CACHE_FILE = "scraper/tmdb_cache.json"
TMDB_CACHE = {} 
GENRE_MAP = {} # ID -> Nombre
DEFAULT_CINEMAS = [
    "Cine Yelmo Vecindario",
    "Cine Yelmo Las Arenas",
    "Cine Yelmo Premium Alisios",
    "Artesiete Las Terrazas",
    "Ocine Premium Siete Palmas",
]


def get_canary_today():
    """Devuelve la fecha actual en Atlantic/Canary (con fallback al reloj local)."""
    if ZoneInfo is not None:
        try:
            return datetime.datetime.now(ZoneInfo("Atlantic/Canary")).date()
        except Exception:
            pass
    return datetime.date.today()


def extract_js_json(content, var_name):
    """Extrae un objeto JSON asignado a `export const <var_name> = ...` en data.js."""
    match = re.search(rf'export\s+const\s+{re.escape(var_name)}\s*=\s*', content)
    if not match:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(content, match.end())
        return obj
    except json.JSONDecodeError:
        return None


LIVE_REFRESH_URL = "https://cine-grancanaria.vercel.app/api/refresh"


def fetch_live_refresh_fallback(today_str):
    """Fallback para cines bloqueados en CI usando el endpoint en vivo de Vercel."""
    print(f"  -> Consultando fallback en vivo ({LIVE_REFRESH_URL})...")
    try:
        scraper = cloudscraper.create_scraper()
        res = scraper.get(LIVE_REFRESH_URL, headers={"Cache-Control": "no-cache"}, timeout=25)
        if res.status_code != 200:
            print(f"     Fallback HTTP {res.status_code}")
            return {}, {}
        payload = res.json()
        if payload.get("updatedAt") != today_str:
            print(f"     Fallback desfasado (updatedAt={payload.get('updatedAt')}, esperado={today_str})")
            return {}, {}
        movie_data = payload.get("movieData")
        if not isinstance(movie_data, dict):
            return {}, {}
        cinema_updated = payload.get("cinemaUpdatedAt")
        if not isinstance(cinema_updated, dict):
            cinema_updated = {
                k: today_str
                for k, v in movie_data.items()
                if isinstance(v, list) and len(v) > 0
            }
        return movie_data, cinema_updated
    except Exception as e:
        print(f"     Error consultando fallback: {e}")
        return {}, {}

def load_cache():
    """Carga la memoria histórica de TMDb desde el archivo JSON."""
    global TMDB_CACHE
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                TMDB_CACHE = json.load(f)
            print(f"  -> Memoria histórica cargada ({len(TMDB_CACHE)} películas recordadas).")
        except Exception as e:
            print(f"     Error cargando caché: {e}")
            TMDB_CACHE = {}
    else:
        print("  -> Iniciando memoria nueva (sin historial previo).")

def save_cache():
    """Guarda la memoria actualizada en el archivo JSON."""
    try:
        # Aseguramos que la carpeta exista
        os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(TMDB_CACHE, f, indent=2, ensure_ascii=False)
        print(f"  -> Memoria actualizada y guardada en {CACHE_FILE}.")
    except Exception as e:
        print(f"     Error guardando caché: {e}")

def get_tmdb_genres():
    """Descarga la lista maestra de géneros de TMDb al inicio."""
    global GENRE_MAP
    print("  -> Obteniendo catálogo de géneros de TMDb...")
    url = "https://api.themoviedb.org/3/genre/movie/list"
    params = {"api_key": TMDB_API_KEY, "language": "es-ES"}
    try:
        scraper = cloudscraper.create_scraper()
        res = scraper.get(url, params=params, timeout=10)
        if res.status_code == 200:
            genres_list = res.json().get("genres", [])
            GENRE_MAP = {g["id"]: g["name"] for g in genres_list}
            print(f"     Catálogo de géneros cargado ({len(GENRE_MAP)} categorías).")
    except Exception as e:
        print(f"     Error cargando géneros: {e}")

def get_movie_tmdb_info(title, fallback_summary=""):
    """Busca nota, poster, resumen y géneros en TMDb con caché persistente."""
    clean_title = re.sub(r'\(.*?\)', '', title).strip()
    clean_title = clean_title.replace("¡", "").replace("!", "")
    
    if clean_title in TMDB_CACHE:
        # Si ya la conocemos, no preguntamos a internet
        return TMDB_CACHE[clean_title]
    
    print(f"  -> Consultando TMDb (NUEVA): {clean_title}...")
    url = "https://api.themoviedb.org/3/search/movie"
    params = {"api_key": TMDB_API_KEY, "query": clean_title, "language": "es-ES"}
    
    try:
        scraper = cloudscraper.create_scraper()
        res = scraper.get(url, params=params, timeout=10)
        if res.status_code == 200:
            results = res.json().get("results", [])
            if results:
                movie = results[0]
                genre_ids = movie.get("genre_ids", [])
                genres = [GENRE_MAP.get(gid) for gid in genre_ids if GENRE_MAP.get(gid)][:3]
                
                info = {
                    "rating": round(movie.get("vote_average", 0), 1),
                    "poster": f"https://image.tmdb.org/t/p/w342{movie.get('poster_path')}" if movie.get("poster_path") else None,
                    "summary": movie.get("overview", fallback_summary) or fallback_summary,
                    "genres": genres
                }
                TMDB_CACHE[clean_title] = info
                return info
    except Exception as e:
        print(f"    Error TMDb: {e}")
    
    # Si falla la búsqueda, devolvemos un objeto vacío con el resumen original si existe
    fallback = {"rating": 0, "poster": None, "summary": fallback_summary, "genres": []}
    TMDB_CACHE[clean_title] = fallback
    return fallback

def scrape_yelmo_api(today):
    print("Obteniendo cartelera: Yelmo Cines...")
    base_url = "https://yelmocines.es"
    warmup_url = f"{base_url}/cartelera/las-palmas/las-arenas"
    url = f"{base_url}/now-playing.aspx/GetNowPlaying"
    scraper = cloudscraper.create_scraper()
    headers = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Content-Type": "application/json; charset=UTF-8",
        "X-Requested-With": "XMLHttpRequest",
        "Origin": base_url,
        "Referer": warmup_url
    }
    payload = {"cityKey": "las-palmas"}
    results = {"Cine Yelmo Vecindario": [], "Cine Yelmo Las Arenas": [], "Cine Yelmo Premium Alisios": []}
    
    # 1. Preparar fechas de búsqueda (Yelmo usa "01 diciembre" / "23 noviembre")
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    today_candidates = {f"{today.day:02d} {meses[today.month-1]}", f"{today.day} {meses[today.month-1]}"}
    
    try:
        # Visita previa para obtener cookies de sesión y evitar 403 Forbidden
        scraper.get(warmup_url, timeout=15)
        res = scraper.post(url, headers=headers, json=payload, timeout=20)
        if res.status_code == 200:
            for c in res.json().get("d", {}).get("Cinemas", []):
                name = c.get("Name", "")
                target = None
                if "Vecindario" in name: target = "Cine Yelmo Vecindario"
                elif "Las Arenas" in name: target = "Cine Yelmo Las Arenas"
                elif "Alisios" in name: target = "Cine Yelmo Premium Alisios"
                if target:
                    dates = c.get("Dates", [])
                    # Buscamos estrictamente el objeto Date que coincida con hoy
                    target_date_obj = next(
                        (
                            d for d in dates
                            if " ".join((d.get("ShowtimeDate") or "").split()).lower() in today_candidates
                        ),
                        None
                    )
                    
                    if not target_date_obj:
                        available = [d.get("ShowtimeDate") for d in dates]
                        print(f"  Aviso Yelmo ({target}): No hay cartelera confirmada para hoy ({sorted(today_candidates)}). Disponibles: {available}")
                        continue
                    
                    for m in target_date_obj.get("Movies", []):
                        title = m.get("Title", "").title()
                        info = get_movie_tmdb_info(title, m.get("Synopsis", ""))
                        times = sorted(list(set([s.get("Time", "") for f in m.get("Formats", []) for s in f.get("Showtimes", []) if s.get("Time")])))
                        for t in times:
                            results[target].append({
                                "title": title, "time": t, "rating": info["rating"],
                                "poster": info["poster"], "summary": info["summary"], "genres": info["genres"]
                            })
        else:
            print(f"  Error Yelmo: Status {res.status_code}")
    except Exception as e: print(f"  Error Yelmo: {e}")
    return results

def scrape_ocine_api(today):
    print("Obteniendo cartelera: Ocine Siete Palmas...")
    base_api = "https://tickets.ocinepremium7palmas.es/api/v1"
    url_web = "https://tickets.ocinepremium7palmas.es/?nocap=1"
    scraper = cloudscraper.create_scraper()
    results = {"Ocine Premium Siete Palmas": []}
    now_str = today.strftime("%Y-%m-%d")

    try:
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "Origin": "https://tickets.ocinepremium7palmas.es",
            "Referer": "https://tickets.ocinepremium7palmas.es/"
        }

        # 1. Inicializar sesión y obtener token
        init_res = scraper.post(
            f"{base_api}/init",
            headers=headers,
            json={"idioma": "es", "plan": "", "app": "", "cli": "", "urlWeb": url_web, "nomesbar": "N"},
            timeout=15
        )
        if init_res.status_code != 200:
            raise RuntimeError(f"Init HTTP {init_res.status_code}: {init_res.text[:300]}")
        token = init_res.json().get("token", "")

        # 2. Obtener catálogo de películas en cartelera
        sess_res = scraper.post(
            f"{base_api}/sessions",
            headers=headers,
            json={"token": token, "idioma": "es", "urlWeb": url_web},
            timeout=20
        )
        if sess_res.status_code != 200:
            raise RuntimeError(f"Sessions HTTP {sess_res.status_code}: {sess_res.text[:300]}")

        pelicules = sess_res.json().get("pelicules", [])
        movie_entries = []
        available_dates = set()

        # 3. Obtener sesiones detalladas por película
        for p in pelicules:
            pid = p.get("id")
            if not pid:
                continue
            det_res = scraper.get(f"{base_api}/pelicula/{pid}?lang=es", headers=headers, timeout=15)
            if det_res.status_code != 200:
                continue
            det = det_res.json()

            title = (det.get("titol") or p.get("titol") or "").strip().title()
            if not title:
                continue
            synopsis = (det.get("sinopsis") or p.get("sinopsis") or "").strip()

            # Recoger sesiones tanto directas como de subPelicules (ATMOS, KIDS, etc.)
            raw_sessions = list(det.get("sessions") or [])
            for sub in det.get("subPelicules") or []:
                raw_sessions.extend(sub.get("sessions") or [])

            for s in raw_sessions:
                s_date = (s.get("data") or "").strip()
                s_time = (s.get("hora") or "").strip()
                if s_date and s_time:
                    available_dates.add(s_date)
                    movie_entries.append((title, synopsis, s_date, ":".join(s_time.split(":")[:2])))

        sorted_dates = sorted(available_dates)
        if now_str in available_dates:
            print(f"  Ocine: Sesiones encontradas para hoy ({now_str})")
        else:
            error_msg = f"ERROR: Ocine no tiene sesiones confirmadas para hoy ({now_str}). Encontradas: {sorted_dates}"
            print(f"  {error_msg}")
            with open("scraper/ocine_last_error.log", "w", encoding="utf-8") as f:
                f.write(f"TIMESTAMP: {datetime.datetime.now().isoformat()}\n")
                f.write("REASON: NO_TODAY_DATES\n")
                f.write(f"AVAILABLE_DATES: {sorted_dates}\n")
            return results

        # Deduplicar (título, hora) si varias salas/versiones coinciden o mantener cada pase único
        seen = set()
        info_cache = {}
        for title, synopsis, s_date, s_time in movie_entries:
            if s_date != now_str:
                continue
            key = (title, s_time)
            if key in seen:
                continue
            seen.add(key)
            if title not in info_cache:
                info_cache[title] = get_movie_tmdb_info(title, synopsis)
            info = info_cache[title]
            results["Ocine Premium Siete Palmas"].append({
                "title": title, "time": s_time,
                "rating": info["rating"], "poster": info["poster"],
                "summary": info["summary"], "genres": info["genres"]
            })

        print(f"  Ocine: {len(results['Ocine Premium Siete Palmas'])} sesiones capturadas.")
        if os.path.exists("scraper/ocine_last_error.log"):
            os.remove("scraper/ocine_last_error.log")
    except Exception as e:
        print(f"  Error Ocine: {e}")
        with open("scraper/ocine_last_error.log", "w", encoding="utf-8") as f:
            f.write(f"TIMESTAMP: {datetime.datetime.now().isoformat()}\n")
            f.write(f"EXCEPTION: {str(e)}\n")
    return results

def scrape_artesiete(today):
    print("Obteniendo cartelera: Artesiete Las Terrazas...")
    url = "https://terrazas.artesiete.es/Cine/1/ARTESIETE%20Las%20Terrazas/Total"
    scraper = cloudscraper.create_scraper()
    results = {"Artesiete Las Terrazas": []}
    today_str = today.strftime("%d/%m")
    try:
        res = scraper.get(url, timeout=20)
        if res.status_code == 200:
            soup = BeautifulSoup(res.text, "html.parser")
            for img in soup.find_all('img'):
                alt = img.get('alt', '')
                if 'posters' in img.get('src', '').lower() and alt:
                    clean_alt = re.sub(r'\(.*?\)', '', alt).strip().title()
                    # Evitamos procesar la misma película dos veces si tiene varias imágenes
                    if any(m["title"] == clean_alt for m in results["Artesiete Las Terrazas"]):
                        continue

                    # Buscamos el contenedor raíz de la película (el grid)
                    card = None
                    tp = img.parent
                    while tp and tp.name != 'body':
                        if tp.name == 'div' and 'grid' in tp.get('class', []):
                            card = tp
                            break
                        tp = tp.parent
                    
                    if card:
                        # 1. ¿Es venta anticipada?
                        if card.find(string=re.compile(r'\d{2}/\d{2}/2\d{3}')):
                            continue
                            
                        # 2. Localizar el ID de HOY (sin fallback a id="0" para no mezclar otros días)
                        today_tab = card.select_one(f'a[mostrar*="/{today_str}"], a:-soup-contains("{today_str}")')
                        if not today_tab:
                            continue
                        target_id = today_tab.get('id')
                        if not target_id:
                            continue
                        
                        # 3. ¿Tiene sesiones para ese ID?
                        day_div = card.find('div', id=target_id)
                        if day_div:
                            times = day_div.find_all(string=re.compile(r'\b\d{1,2}:\d{2}\b'))
                            if times:
                                info = get_movie_tmdb_info(clean_alt)
                                movie_times = sorted(list(set([ti.strip() for ti in times if ":" in ti])))
                                for t in movie_times:
                                    results["Artesiete Las Terrazas"].append({
                                        "title": clean_alt, "time": t, "rating": info["rating"],
                                        "poster": info["poster"], "summary": info["summary"], "genres": info["genres"]
                                    })
        else:
            print(f"  Error Artesiete: Status {res.status_code}")
    except Exception as e: print(f"  Error Artesiete: {e}")
    return results

def main():
    only_ocine = "--only-ocine" in sys.argv
    retry_missing = "--retry-missing" in sys.argv
    force = "--force" in sys.argv

    today = get_canary_today()
    today_str = today.strftime("%Y-%m-%d")

    # Leemos los datos actuales y las fechas reales por cine
    existing_data = {}
    existing_dates = {}
    existing_last_updated = ""
    has_per_cinema_dates = False
    try:
        if os.path.exists("src/data.js"):
            with open("src/data.js", "r", encoding="utf-8") as f:
                content = f.read()
            parsed_movies = extract_js_json(content, "MOVIE_DATA")
            if isinstance(parsed_movies, dict):
                existing_data = parsed_movies
            last_match = re.search(r'export\s+const\s+LAST_UPDATED\s*=\s*"(\d{4}-\d{2}-\d{2})"', content)
            if last_match:
                existing_last_updated = last_match.group(1)
            parsed_dates = extract_js_json(content, "CINEMA_UPDATED_AT")
            if isinstance(parsed_dates, dict):
                existing_dates = parsed_dates
                has_per_cinema_dates = True
    except Exception as e:
        print(f"  Aviso: No se pudo leer data.js actual: {e}")

    ordered_keys = list(DEFAULT_CINEMAS)
    for k in existing_data.keys():
        if k not in ordered_keys:
            ordered_keys.append(k)

    all_data = {k: list(existing_data.get(k, [])) for k in ordered_keys}
    cinema_dates = {}
    for k in ordered_keys:
        if k in existing_dates:
            cinema_dates[k] = existing_dates[k] if all_data[k] else ""
        elif all_data[k] and existing_last_updated and existing_last_updated < today_str:
            cinema_dates[k] = existing_last_updated
        else:
            cinema_dates[k] = ""

    yelmo_cinemas = [
        "Cine Yelmo Vecindario",
        "Cine Yelmo Las Arenas",
        "Cine Yelmo Premium Alisios",
    ]
    artesiete_cinema = "Artesiete Las Terrazas"
    ocine_cinema = "Ocine Premium Siete Palmas"

    def needs_update(cinema_name):
        return (not all_data.get(cinema_name)) or (cinema_dates.get(cinema_name) != today_str)

    if retry_missing and not force:
        run_yelmo = any(needs_update(c) for c in yelmo_cinemas)
        run_artesiete = needs_update(artesiete_cinema)
        run_ocine = needs_update(ocine_cinema)
    elif only_ocine:
        run_yelmo = False
        run_artesiete = False
        run_ocine = force or needs_update(ocine_cinema)
    else:
        run_yelmo = True
        run_artesiete = True
        run_ocine = True

    if not (run_yelmo or run_artesiete or run_ocine) and has_per_cinema_dates:
        print(f"Todos los cines ya tienen datos confirmados para hoy ({today_str}). Nada que actualizar.")
        return

    requested_cinemas = []
    if run_yelmo:
        requested_cinemas.extend(yelmo_cinemas)
    if run_artesiete:
        requested_cinemas.append(artesiete_cinema)
    if run_ocine:
        requested_cinemas.append(ocine_cinema)

    load_cache() # 1. Cargamos memoria histórica
    get_tmdb_genres() # 2. Cargamos catálogo de géneros

    updated_cinemas = []

    def apply_results(scraped_dict):
        for cinema_name, sessions in scraped_dict.items():
            if sessions:
                all_data[cinema_name] = sessions
                cinema_dates[cinema_name] = today_str
                updated_cinemas.append(cinema_name)
                print(f"  {cinema_name}: Actualizado ({len(sessions)} sesiones de {today_str}).")
            else:
                prev_date = cinema_dates.get(cinema_name) or "sin fecha"
                if all_data.get(cinema_name):
                    print(f"  {cinema_name}: Fallo o sin sesiones para hoy. Manteniendo datos previos ({prev_date}).")
                else:
                    all_data[cinema_name] = []
                    cinema_dates[cinema_name] = ""
                    print(f"  {cinema_name}: Sin sesiones capturadas y sin datos previos.")

    # 3. Ejecución selectiva de scrapers
    if run_yelmo or run_artesiete:
        print("\n--- Actualización General ---")
        if run_yelmo:
            apply_results(scrape_yelmo_api(today))
        if run_artesiete:
            apply_results(scrape_artesiete(today))

    if run_ocine:
        print("\n--- Actualización Ocine ---")
        apply_results(scrape_ocine_api(today))

    failed_requested = [c for c in requested_cinemas if c not in updated_cinemas]
    if failed_requested:
        print("\n--- Fallback en vivo para cines bloqueados/fallidos ---")
        fb_movies, fb_dates = fetch_live_refresh_fallback(today_str)
        for cinema_name in failed_requested:
            sessions = fb_movies.get(cinema_name)
            if isinstance(sessions, list) and len(sessions) > 0 and fb_dates.get(cinema_name) == today_str:
                all_data[cinema_name] = sessions
                cinema_dates[cinema_name] = today_str
                updated_cinemas.append(cinema_name)
                print(f"  {cinema_name}: Recuperado vía /api/refresh ({len(sessions)} sesiones de {today_str}).")
            else:
                prev_date = cinema_dates.get(cinema_name) or "sin fecha"
                print(f"  {cinema_name}: Sin recuperación en fallback. Manteniendo estado previo ({prev_date}).")

    if not updated_cinemas and has_per_cinema_dates:
        print("\nNingún cine obtuvo datos nuevos para hoy. No se modifica src/data.js.")
        save_cache()
        return

    valid_dates = [
        cinema_dates.get(c, "")
        for c in all_data.keys()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", cinema_dates.get(c, "") or "")
    ]
    if valid_dates:
        overall_last_updated = min(valid_dates)
    elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", existing_last_updated or ""):
        overall_last_updated = existing_last_updated
    else:
        overall_last_updated = ""

    # 4. Guardado final
    with open("src/data.js", "w", encoding="utf-8") as f:
        f.write(f"export const MOVIE_DATA = {json.dumps(all_data, indent=2, ensure_ascii=False)};\n")
        f.write(f"export const CINEMA_UPDATED_AT = {json.dumps(cinema_dates, indent=2, ensure_ascii=False)};\n")
        f.write("export const movieData = MOVIE_DATA;\nexport const cinemas = Object.keys(MOVIE_DATA);\n")
        f.write(f'export const LAST_UPDATED = "{overall_last_updated}";\n')
    
    save_cache() # 5. Guardamos la memoria actualizada
    print("\nActualizacion completada.")

if __name__ == "__main__":
    main()
