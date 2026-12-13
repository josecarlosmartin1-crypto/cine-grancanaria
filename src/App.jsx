import React, { useState, useEffect, useRef } from 'react';
import {
    cinemas as defaultCinemas,
    movieData as defaultMovieData,
    CINEMA_UPDATED_AT as defaultCinemaUpdatedAt,
    LAST_UPDATED
} from './data';
import './App.css';

const LEGACY_CACHE_KEY = 'cine_gc_live_cache_v1';
const CACHE_KEY = 'cine_gc_live_cache_v2';

function getCanaryTodayIso() {
    const parts = new Intl.DateTimeFormat('en-CA', {
        timeZone: 'Atlantic/Canary',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit'
    }).formatToParts(new Date());
    const map = Object.fromEntries(parts.map((p) => [p.type, p.value]));
    return `${map.year}-${map.month}-${map.day}`;
}

function formatDateEs(isoDate) {
    if (!isoDate) return '';
    const [year, month, day] = isoDate.split('-').map(Number);
    const dateObj = new Date(Date.UTC(year, month - 1, day, 12, 0, 0));
    const formatted = dateObj.toLocaleDateString('es-ES', {
        timeZone: 'Atlantic/Canary',
        weekday: 'long',
        day: 'numeric',
        month: 'long'
    });
    return formatted.charAt(0).toUpperCase() + formatted.slice(1);
}

function formatTimeCanary(isoTimestamp) {
    if (!isoTimestamp) return '';
    const date = new Date(isoTimestamp);
    if (Number.isNaN(date.getTime())) return '';
    return date.toLocaleTimeString('es-ES', {
        timeZone: 'Atlantic/Canary',
        hour: '2-digit',
        minute: '2-digit'
    });
}

function buildEffectiveState(liveCache) {
    const activeCinemas = [...defaultCinemas];
    for (const key of Object.keys(liveCache?.movieData || {})) {
        if (!activeCinemas.includes(key)) {
            activeCinemas.push(key);
        }
    }

    const activeMovieData = {};
    const cinemaDates = {};
    const cinemaFetchedAt = {};

    for (const cinema of activeCinemas) {
        const bundleSessions = Array.isArray(defaultMovieData?.[cinema]) ? defaultMovieData[cinema] : [];
        const hasExplicitBundleDate =
            defaultCinemaUpdatedAt && Object.prototype.hasOwnProperty.call(defaultCinemaUpdatedAt, cinema);
        const bundleDate = hasExplicitBundleDate
            ? (defaultCinemaUpdatedAt[cinema] || '')
            : (bundleSessions.length > 0 ? (LAST_UPDATED || '') : '');

        const cachedSessions = liveCache?.movieData?.[cinema];
        const cachedDate = liveCache?.cinemaUpdatedAt?.[cinema] || '';
        const useCache =
            Array.isArray(cachedSessions) &&
            cachedSessions.length > 0 &&
            Boolean(cachedDate) &&
            (!bundleDate || cachedDate >= bundleDate);

        if (useCache) {
            activeMovieData[cinema] = cachedSessions;
            cinemaDates[cinema] = cachedDate;
            cinemaFetchedAt[cinema] = liveCache?.cinemaFetchedAt?.[cinema] || '';
        } else {
            activeMovieData[cinema] = bundleSessions;
            cinemaDates[cinema] = bundleSessions.length > 0 ? bundleDate : '';
            cinemaFetchedAt[cinema] = '';
        }
    }

    return { activeCinemas, activeMovieData, cinemaDates, cinemaFetchedAt };
}

const CINEMA_LINKS = {
    "Cine Yelmo Premium Alisios": "https://yelmocines.es/cartelera/las-palmas/premium-alisios",
    "Cine Yelmo Las Arenas": "https://yelmocines.es/cartelera/las-palmas/las-arenas",
    "Cine Yelmo Vecindario": "https://yelmocines.es/cartelera/las-palmas/vecindario",
    "Ocine Premium Siete Palmas": "https://www.ocinepremium7palmas.es/",
    "Artesiete Las Terrazas": "https://terrazas.artesiete.es/Cine/1/ARTESIETE%20Las%20Terrazas/Total"
};

const CinemaSelector = ({ selected, onSelect, cinemas }) => (
    <div className="cinema-header-sticky">
        <div className="cinema-select-container">
            <select
                className="cinema-select"
                value={selected}
                onChange={(e) => onSelect(e.target.value)}
            >
                {cinemas.map((cinema) => (
                    <option key={cinema} value={cinema}>
                        {cinema}
                    </option>
                ))}
            </select>
        </div>
        <a href={CINEMA_LINKS[selected]} target="_blank" rel="noopener noreferrer" className="buy-button">
            Comprar
        </a>
    </div>
);

const GenrePills = ({ genres }) => {
    if (!genres || genres.length === 0) return null;
    return (
        <div className="genre-pills">
            {genres.map((genre, idx) => (
                <span key={idx} className="genre-pill">{genre}</span>
            ))}
        </div>
    );
};

const Modal = ({ movie, onClose }) => {
    if (!movie) return null;
    return (
        <div className="modal-overlay" onClick={onClose}>
            <div className="modal-content" onClick={(e) => e.stopPropagation()}>
                <button className="close-button" onClick={onClose}>&times;</button>
                <div className="modal-header-info">
                    <img src={movie.poster} alt={movie.title} className="modal-poster" />
                    <div className="modal-text-header">
                        <h2>{movie.title}</h2>
                        <div className="modal-meta">
                            <span className="modal-time">{movie.time}</span>
                            <span className="modal-rating">⭐ {movie.rating}</span>
                        </div>
                        <GenrePills genres={movie.genres} />
                    </div>
                </div>
                <div className="modal-body">
                    <h3>Sinopsis</h3>
                    <p>{movie.summary}</p>
                </div>
            </div>
        </div>
    );
};

const MovieCard = ({ movie, onShowSummary }) => {
    const getRatingColor = (rating) => {
        if (rating >= 7.5) return '#4caf50';
        if (rating >= 5.5) return '#ffc107';
        if (rating > 0) return '#ff5722';
        return '#888';
    };

    return (
        <div className="movie-card" onClick={() => onShowSummary(movie)}>
            <div className="movie-card-inner">
                {movie.poster ? (
                    <div className="movie-poster-container">
                        <img src={movie.poster} alt={movie.title} className="movie-poster" loading="lazy" />
                    </div>
                ) : (
                    <div className="movie-poster-placeholder">🍿</div>
                )}
                
                <div className="movie-details">
                    <div className="movie-header">
                        <span className="movie-time">{movie.time}</span>
                        <div 
                            className="movie-rating-badge" 
                            style={{ backgroundColor: getRatingColor(movie.rating) }}
                        >
                            {movie.rating > 0 ? movie.rating : 'N/A'}
                        </div>
                    </div>
                    <h2 className="movie-title">{movie.title}</h2>
                    
                    <GenrePills genres={movie.genres} />

                    <div className="movie-summary-tap">
                        <p className="movie-summary">{movie.summary || "Ver detalles en web."}</p>
                        <span className="tap-hint">Pulsa para leer más</span>
                    </div>
                </div>
            </div>
        </div>
    );
};

function App() {
    const [todayIso, setTodayIso] = useState(() => getCanaryTodayIso());
    const [selectedCinema, setSelectedCinema] = useState("Artesiete Las Terrazas");
    const [selectedMovieForSummary, setSelectedMovieForSummary] = useState(null);
    const [liveCache, setLiveCache] = useState(() => {
        try {
            localStorage.removeItem(LEGACY_CACHE_KEY);
            const raw = localStorage.getItem(CACHE_KEY);
            if (raw) {
                const parsed = JSON.parse(raw);
                if (
                    parsed &&
                    typeof parsed === 'object' &&
                    parsed.movieData &&
                    typeof parsed.movieData === 'object' &&
                    parsed.cinemaUpdatedAt &&
                    typeof parsed.cinemaUpdatedAt === 'object'
                ) {
                    return parsed;
                }
            }
        } catch {
            // Ignorar errores de localStorage
        }
        return null;
    });
    const [isRefreshing, setIsRefreshing] = useState(false);
    const [refreshError, setRefreshError] = useState("");
    const [partialFailedCinemas, setPartialFailedCinemas] = useState([]);

    const lastAutoRefreshDateRef = useRef("");
    const refreshInFlightRef = useRef(false);

    useEffect(() => {
        if (liveCache) {
            try {
                localStorage.setItem(CACHE_KEY, JSON.stringify(liveCache));
            } catch {
                // Ignorar si el almacenamiento está lleno
            }
        }
    }, [liveCache]);

    useEffect(() => {
        const syncToday = () => {
            const current = getCanaryTodayIso();
            setTodayIso((prev) => (prev === current ? prev : current));
        };
        const handleVisibility = () => {
            if (document.visibilityState === 'visible') {
                syncToday();
            }
        };
        window.addEventListener('focus', syncToday);
        document.addEventListener('visibilitychange', handleVisibility);
        const timer = setInterval(syncToday, 60000);
        return () => {
            window.removeEventListener('focus', syncToday);
            document.removeEventListener('visibilitychange', handleVisibility);
            clearInterval(timer);
        };
    }, []);

    const { activeCinemas, activeMovieData, cinemaDates, cinemaFetchedAt } = buildEffectiveState(liveCache);
    const selectedCinemaDate = cinemaDates[selectedCinema] || "";
    const selectedCinemaFetchedAt = cinemaFetchedAt[selectedCinema] || "";
    const isSelectedOutdated = !selectedCinemaDate || selectedCinemaDate < todayIso;
    const hasAnyOutdated = activeCinemas.some((c) => !cinemaDates[c] || cinemaDates[c] < todayIso);
    const willAutoRefresh = hasAnyOutdated && lastAutoRefreshDateRef.current !== todayIso && !refreshError;
    const hideOldMovies = isSelectedOutdated && (isRefreshing || willAutoRefresh);

    const handleRefresh = async () => {
        if (refreshInFlightRef.current) return;
        refreshInFlightRef.current = true;
        setIsRefreshing(true);
        setRefreshError("");
        setPartialFailedCinemas([]);

        try {
            const res = await fetch('/api/refresh', { cache: 'no-store' });
            let payload = null;
            try {
                payload = await res.json();
            } catch {
                payload = null;
            }

            if (!res.ok) {
                throw new Error(payload?.error || `HTTP ${res.status}`);
            }
            if (!payload?.movieData || typeof payload.movieData !== 'object') {
                throw new Error("Respuesta inválida");
            }

            const payloadDates = payload.cinemaUpdatedAt || {};
            const fetchedAt = payload.fetchedAt || new Date().toISOString();
            const updatedNames = [];
            const failedNames = new Set(Array.isArray(payload.failedCinemas) ? payload.failedCinemas : []);

            for (const [cinema, sessions] of Object.entries(payload.movieData)) {
                const cinemaDate = payloadDates[cinema];
                if (Array.isArray(sessions) && sessions.length > 0 && cinemaDate) {
                    updatedNames.push(cinema);
                    failedNames.delete(cinema);
                } else {
                    failedNames.add(cinema);
                }
            }

            if (updatedNames.length === 0) {
                throw new Error(payload?.error || "No se pudo obtener cartelera de hoy.");
            }

            setLiveCache((prev) => {
                const nextMovieData = { ...(prev?.movieData || {}) };
                const nextDates = { ...(prev?.cinemaUpdatedAt || {}) };
                const nextFetchedAt = { ...(prev?.cinemaFetchedAt || {}) };

                for (const cinema of updatedNames) {
                    nextMovieData[cinema] = payload.movieData[cinema];
                    nextDates[cinema] = payloadDates[cinema];
                    nextFetchedAt[cinema] = fetchedAt;
                }

                return {
                    movieData: nextMovieData,
                    cinemaUpdatedAt: nextDates,
                    cinemaFetchedAt: nextFetchedAt
                };
            });

            setPartialFailedCinemas([...failedNames]);
        } catch {
            setRefreshError("No se pudo actualizar ahora.");
        } finally {
            refreshInFlightRef.current = false;
            setIsRefreshing(false);
        }
    };

    useEffect(() => {
        if (hasAnyOutdated && lastAutoRefreshDateRef.current !== todayIso && !refreshInFlightRef.current) {
            lastAutoRefreshDateRef.current = todayIso;
            handleRefresh();
        }
    }, [hasAnyOutdated, todayIso]);

    const movies = activeMovieData[selectedCinema] || [];
    const sortedMovies = [...movies].sort((a, b) => a.time.localeCompare(b.time));
    const formattedDate = formatDateEs(selectedCinemaDate);
    const fetchedTimeLabel = formatTimeCanary(selectedCinemaFetchedAt);

    return (
        <div className="app-container">
            <header>
                <h1>Cine GC</h1>
                <div className="date-refresh-row">
                    {hideOldMovies ? (
                        <p className="date-label">Actualizando cartelera de hoy...</p>
                    ) : selectedCinemaDate ? (
                        <p className="date-label">
                            Cartelera del {formattedDate}
                            {isSelectedOutdated && <span className="outdated-badge">Desactualizada</span>}
                        </p>
                    ) : (
                        <p className="date-label">
                            Cartelera sin fecha
                            <span className="outdated-badge">Desactualizada</span>
                        </p>
                    )}
                    <button
                        type="button"
                        className="refresh-button"
                        onClick={handleRefresh}
                        disabled={isRefreshing}
                        title="Actualizar cartelera ahora"
                    >
                        <span className={isRefreshing ? "spin" : ""}>↻</span>
                        {isRefreshing ? " Actualizando..." : " Actualizar"}
                    </button>
                </div>
                {!hideOldMovies && !isSelectedOutdated && fetchedTimeLabel && (
                    <p className="updated-time">Actualizado hoy a las {fetchedTimeLabel}</p>
                )}
                {!hideOldMovies && refreshError && <p className="refresh-error">{refreshError}</p>}
                {!hideOldMovies && !refreshError && partialFailedCinemas.includes(selectedCinema) && (
                    <p className="refresh-error">
                        No se pudo actualizar {selectedCinema} ahora. Mostrando la última cartelera disponible.
                    </p>
                )}
                <p style={{ color: '#999', fontSize: '11px', marginTop: '4px' }}>Notas, Géneros y Sinopsis por TMDb</p>
            </header>

            <CinemaSelector selected={selectedCinema} onSelect={setSelectedCinema} cinemas={activeCinemas} />

            <div className="movie-list">
                {hideOldMovies ? (
                    <div className="loading-state">
                        <div className="loading-spinner" aria-hidden="true" />
                        <p>Actualizando cartelera de hoy...</p>
                    </div>
                ) : sortedMovies.length > 0 ? (
                    sortedMovies.map((movie, index) => (
                        <MovieCard 
                            key={`${movie.title}-${movie.time}-${index}`} 
                            movie={movie} 
                            onShowSummary={setSelectedMovieForSummary} 
                        />
                    ))
                ) : (
                    <div className="empty-state">
                        {isSelectedOutdated
                            ? "No hay cartelera disponible para este cine."
                            : "No hay películas programadas para hoy."}
                    </div>
                )}
            </div>

            <Modal 
                movie={hideOldMovies ? null : selectedMovieForSummary} 
                onClose={() => setSelectedMovieForSummary(null)} 
            />
        </div>
    );
}

export default App;
