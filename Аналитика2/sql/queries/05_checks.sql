-- =====================================================================
-- 05_checks.sql — проверки качества данных и корректности метрики
--
-- Каждая строка результата — одна проверка.
-- Колонка violations = сколько нарушений найдено.
-- ЗДОРОВАЯ система возвращает везде 0.
-- Скрипт tests/run_checks.sh запускает это и падает, если хоть где-то > 0.
-- =====================================================================

WITH search_sessions AS (
    SELECT
        session_id,
        toDate(min(event_time))                                      AS day,
        countIf(event_type = 'search_performed')                     AS searches,
        countIf(event_type = 'product_viewed' AND source = 'search') AS views
    FROM analytics.events
    WHERE event_type IN ('search_performed', 'product_viewed')
    GROUP BY session_id
    HAVING searches > 0
)

-- 1. Нет событий из будущего (сбитые часы устройства)
SELECT '1. События из будущего'                AS check_name,
       toUInt64(count())                       AS violations
FROM analytics.events
WHERE event_time > now() + INTERVAL 1 MINUTE

UNION ALL

-- 2. Обязательные поля заполнены у всех событий
SELECT '2. Пустые обязательные поля',
       toUInt64(count())
FROM analytics.events
WHERE event_id = '' OR event_type = '' OR session_id = ''
   OR anonymous_id = '' OR device_type = ''

UNION ALL

-- 3. Нет дубликатов: один event_id встречается ровно один раз
SELECT '3. Дубликаты event_id',
       toUInt64(count())
FROM (
    SELECT event_id
    FROM analytics.events
    GROUP BY event_id
    HAVING count() > 1
)

UNION ALL

-- 4. Просмотр «из поиска» не может существовать в сессии без поиска
SELECT '4. Просмотр из поиска без поиска в сессии',
       toUInt64(count())
FROM analytics.events AS v
WHERE v.event_type = 'product_viewed'
  AND v.source = 'search'
  AND v.session_id NOT IN (
        SELECT session_id
        FROM analytics.events
        WHERE event_type = 'search_performed'
  )

UNION ALL

-- 5. Метрика в допустимых границах: 0% <= CR <= 100% на каждый день
SELECT '5. Конверсия вне диапазона 0..100',
       toUInt64(count())
FROM (
    SELECT round(100.0 * countIf(views > 0) / count(), 1) AS cr_pct
    FROM search_sessions
    GROUP BY day
)
WHERE cr_pct < 0 OR cr_pct > 100

UNION ALL

-- 6. Метрика согласована с логами: число поисковых сессий в метрике
--    равно числу уникальных сессий с событием поиска в таблице
SELECT '6. Расхождение метрики с логами',
       toUInt64(abs(
           (SELECT uniqExact(session_id) FROM analytics.events
            WHERE event_type = 'search_performed')
         - (SELECT count() FROM search_sessions)
       ))

UNION ALL

-- 7. results_count заполняется только у поисковых событий
SELECT '7. results_count у не-поискового события',
       toUInt64(count())
FROM analytics.events
WHERE event_type != 'search_performed'
  AND results_count IS NOT NULL

UNION ALL

-- 8. У каждого поиска есть текст запроса
SELECT '8. Поиск без текста запроса',
       toUInt64(count())
FROM analytics.events
WHERE event_type = 'search_performed'
  AND (search_query IS NULL OR search_query = '')

UNION ALL

-- 9. Конвертированных сессий не больше, чем поисковых
SELECT '9. Конвертированных больше, чем поисковых',
       toUInt64(count())
FROM (
    SELECT day
    FROM search_sessions
    GROUP BY day
    HAVING countIf(views > 0) > count()
)

UNION ALL

-- 10. Все события попадают в известный набор типов (нет опечаток в названиях)
SELECT '10. Неизвестный тип события',
       toUInt64(count())
FROM analytics.events
WHERE event_type NOT IN (
    'session_start', 'user_registered', 'search_performed',
    'product_viewed', 'product_favorited', 'seller_contacted',
    'listing_published'
)
