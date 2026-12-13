-- =====================================================================
-- 03_metric_daily.sql — ГЛАВНАЯ МЕТРИКА: конверсия поиска в просмотр
--
-- Определение:
--   Поисковая сессия — сессия, в которой пользователь сделал хотя бы один
--   поиск (event_type = 'search_performed').
--   Конверсия = доля поисковых сессий, в которых потом открыли хотя бы
--   одну карточку товара из выдачи (event_type = 'product_viewed'
--   и source = 'search').
--
-- Формула:
--   CR = сессии с просмотром после поиска / все сессии с поиском * 100%
--
-- Почему считаем по сессиям, а не по отдельным поискам:
--   пользователь может искать 2-3 раза за сессию и открыть товар после
--   второго запроса. Если считать «на каждый поиск», пришлось бы гадать,
--   к какому именно запросу относится просмотр. Сессия — однозначная
--   единица анализа.
-- =====================================================================

WITH search_sessions AS (
    SELECT
        session_id,
        toDate(min(event_time))                                        AS day,
        countIf(event_type = 'search_performed')                       AS searches,
        countIf(event_type = 'product_viewed' AND source = 'search')   AS views
    FROM analytics.events
    WHERE event_type IN ('search_performed', 'product_viewed')
    GROUP BY session_id
    HAVING searches > 0
)
SELECT
    toDateTime(day)                                AS time,
    count()                                        AS search_sessions,
    countIf(views > 0)                             AS converted_sessions,
    round(100.0 * countIf(views > 0) / count(), 1) AS cr_pct,
    sum(searches)                                  AS total_searches,
    round(sum(searches) / count(), 2)              AS searches_per_session
FROM search_sessions
GROUP BY day
ORDER BY day;
