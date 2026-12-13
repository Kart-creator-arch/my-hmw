-- =====================================================================
-- 02_build_events.sql — из «сырых» событий собрать чистую таблицу
--
-- Что делает:
--   1) выбрасывает события, у которых нет обязательных полей;
--   2) выбрасывает события из будущего (у устройства сбиты часы);
--   3) удаляет дубликаты по event_id (клиент отправил событие повторно).
--
-- Ключевой приём — `LIMIT 1 BY event_id`: это ClickHouse-специфичная
-- конструкция, которая оставляет по одной строке на каждое значение
-- event_id. Работает быстрее, чем GROUP BY по всем колонкам.
-- =====================================================================

TRUNCATE TABLE IF EXISTS analytics.events;

INSERT INTO analytics.events
SELECT * EXCEPT (event_date)
FROM analytics.events_raw
WHERE event_id     != ''                               -- обязательное поле
  AND event_type   != ''                               -- обязательное поле
  AND session_id   != ''                               -- обязательное поле
  AND device_type IN ('mobile', 'desktop', 'tablet')   -- допустимые значения
  AND event_time  <= now() + INTERVAL 1 MINUTE         -- защита от «будущего»
ORDER BY event_id
LIMIT 1 BY event_id;

-- ---------------------------------------------------------------------
-- Отчёт о загрузке: сколько строк пришло, сколько осталось и почему.
-- ---------------------------------------------------------------------
SELECT
    'строк в сыром слое'                        AS metric,
    toUInt64(count())                           AS value
FROM analytics.events_raw

UNION ALL

SELECT
    'строк в чистом слое',
    toUInt64(count())
FROM analytics.events

UNION ALL

SELECT
    'отброшено: битые поля',
    toUInt64(count())
FROM analytics.events_raw
WHERE event_id = '' OR event_type = '' OR session_id = ''
   OR device_type NOT IN ('mobile', 'desktop', 'tablet')

UNION ALL

SELECT
    'отброшено: время из будущего',
    toUInt64(count())
FROM analytics.events_raw
WHERE event_time > now() + INTERVAL 1 MINUTE

UNION ALL

SELECT
    'удалено дубликатов event_id',
    toUInt64(count() - uniqExact(event_id))
FROM analytics.events_raw
WHERE event_id != '' AND event_type != '' AND session_id != ''
  AND device_type IN ('mobile', 'desktop', 'tablet')
  AND event_time <= now() + INTERVAL 1 MINUTE;
