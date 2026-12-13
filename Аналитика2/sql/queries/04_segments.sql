-- =====================================================================
-- 04_segments.sql — разрезы метрики, которые объясняют «почему»
--
-- Здесь четыре несвязанных запроса (запускаются по одному):
--   A. Конверсия по устройствам      — где именно упало
--   B. Доля поисков с пустой выдачей — возможная причина
--   C. Конверсия новых / вернувшихся / анонимных пользователей
--   D. Топ запросов без результатов  — что искать перестало получаться
-- =====================================================================


-- ---------------------------------------------------------------- A
-- Конверсия поиска в просмотр по типам устройств, по дням.
-- Именно этот график на дашборде показывает, что после «аварии»
-- просели мобильные, а десктоп остался на месте.
WITH search_sessions AS (
    SELECT
        session_id,
        toDate(min(event_time))      AS day,
        any(device_type)             AS device,
        countIf(event_type = 'search_performed')                     AS searches,
        countIf(event_type = 'product_viewed' AND source = 'search') AS views
    FROM analytics.events
    WHERE event_type IN ('search_performed', 'product_viewed')
    GROUP BY session_id
    HAVING searches > 0
)
SELECT
    toDateTime(day)                                AS time,
    device,
    count()                                        AS search_sessions,
    round(100.0 * countIf(views > 0) / count(), 1) AS cr_pct
FROM search_sessions
GROUP BY time, device
ORDER BY time, device;


-- ---------------------------------------------------------------- B
-- Доля поисков с нулевой выдачей по устройствам, по дням, %.
-- Формула: поиски, где results_count = 0 / все поиски * 100
WITH searches AS (
    SELECT
        toDate(event_time) AS day,
        device_type        AS device,
        results_count
    FROM analytics.events
    WHERE event_type = 'search_performed'
)
SELECT
    toDateTime(day)                                           AS time,
    device,
    count()                                                   AS searches,
    round(100.0 * countIf(results_count = 0) / count(), 1)     AS zero_result_pct
FROM searches
GROUP BY time, device
ORDER BY time, device;


-- ---------------------------------------------------------------- C
-- Конверсия по типу пользователя:
--   new       — это его первое появление в логах (первый визит)
--   returning — уже был раньше
--   anonymous — сессия без авторизации (user_id пустой)
WITH search_sessions AS (
    SELECT
        session_id,
        toDate(min(event_time))      AS day,
        any(user_id)                 AS user_id,
        countIf(event_type = 'search_performed')                     AS searches,
        countIf(event_type = 'product_viewed' AND source = 'search') AS views
    FROM analytics.events
    WHERE event_type IN ('search_performed', 'product_viewed')
    GROUP BY session_id
    HAVING searches > 0
),
first_seen AS (
    SELECT user_id, min(event_date) AS first_day
    FROM analytics.events
    WHERE user_id IS NOT NULL
    GROUP BY user_id
)
SELECT
    toDateTime(s.day) AS time,
    multiIf(s.user_id IS NULL, 'anonymous',
            s.day = f.first_day, 'new',
            'returning')                         AS user_type,
    count()                                      AS search_sessions,
    round(100.0 * countIf(s.views > 0) / count(), 1) AS cr_pct
FROM search_sessions AS s
LEFT JOIN first_seen AS f ON s.user_id = f.user_id
GROUP BY time, user_type
ORDER BY time, user_type;


-- ---------------------------------------------------------------- D
-- Топ-10 запросов, которые чаще всего заканчивались пустой выдачей.
-- Помогает продуктовой команде понять, какие группы товаров
-- выпали из каталога.
SELECT
    search_query,
    count()                                        AS searches,
    countIf(results_count = 0)                     AS zero_searches,
    round(100.0 * countIf(results_count = 0) / count(), 1) AS zero_pct
FROM analytics.events
WHERE event_type = 'search_performed'
  AND event_date >= (SELECT max(event_date) FROM analytics.events) - 30  -- последний месяц данных
GROUP BY search_query
HAVING searches >= 20
ORDER BY zero_searches DESC
LIMIT 10;
