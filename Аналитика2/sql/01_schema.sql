-- =====================================================================
-- 01_schema.sql — структура хранения событий
-- Выполняется автоматически при первом старте контейнера ClickHouse
-- (файлы из /docker-entrypoint-initdb.d выполняются по порядку).
--
-- Две таблицы:
--   analytics.events_raw — «сырые» события, как пришли от клиентов.
--   analytics.events     — вычищенные и дедуплицированные события,
--                          по ним считаются все метрики.
-- =====================================================================

CREATE DATABASE IF NOT EXISTS analytics;

-- ---------------------------------------------------------------------
-- 1. Сырой слой (bronze). Здесь допустим мусор: дубликаты, пустые id,
--    кривое время. Мы ничего не теряем и можем разобраться, что пришло.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS analytics.events_raw
(
    event_id        String,
    event_time      DateTime('UTC'),
    event_type      String,
    user_id         Nullable(UInt64),
    anonymous_id    String,
    session_id      String,
    device_type     String,
    platform        String,
    app_version     String,
    country         String,
    search_query    Nullable(String),
    results_count   Nullable(UInt16),
    product_id      Nullable(UInt64),
    category_id     Nullable(UInt16),
    source          Nullable(String),
    price           Nullable(Float32)
)
ENGINE = MergeTree
ORDER BY tuple();          -- порядок не важен: эту таблицу только заливаем и читаем целиком


-- ---------------------------------------------------------------------
-- 2. Чистый слой (silver). Одна широкая таблица со всеми событиями.
--
-- Почему так:
--   * event_date хранится как MATERIALIZED — не дублируем данные руками
--     и физически партиционируем по месяцу.
--   * LowCardinality для полей с малым числом уникальных значений
--     (event_type, device_type...) — ClickHouse хранит их словарём,
--     это экономит память и ускоряет GROUP BY.
--   * ORDER BY (event_date, event_type, user_id) — главный ключ сортировки.
--     Почти все запросы начинаются с фильтра по дате и типу события,
--     поэтому такие данные читаются минимальным числом гранул.
--   * Одна широкая таблица, а не отдельная на каждое событие:
--     метрики считаются по нескольким типам событий сразу (воронки),
--     и JOIN'ы между узкими таблицами были бы дороже и сложнее.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS analytics.events
(
    event_id        String,
    event_time      DateTime('UTC'),
    event_date      Date MATERIALIZED toDate(event_time),
    event_type      LowCardinality(String),
    user_id         Nullable(UInt64),
    anonymous_id    String,
    session_id      String,
    device_type     LowCardinality(String),
    platform        LowCardinality(String),
    app_version     LowCardinality(String),
    country         LowCardinality(String),
    search_query    Nullable(String),
    results_count   Nullable(UInt16),
    product_id      Nullable(UInt64),
    category_id     Nullable(UInt16),
    source          LowCardinality(Nullable(String)),
    price           Nullable(Float32)
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(event_date)
ORDER BY (event_date, event_type, user_id)
SETTINGS index_granularity = 8192,
         -- user_id в ключе сортировки бывает NULL (анонимные сессии).
         -- ClickHouse по умолчанию такое запрещает — разрешаем явно.
         allow_nullable_key = 1;
