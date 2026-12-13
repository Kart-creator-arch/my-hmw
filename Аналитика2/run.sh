#!/usr/bin/env bash
# То же, что make, но не требует установленного make.
# Использование:  bash run.sh up|gen|load|metric|check|test|segments|down

set -euo pipefail
cd "$(dirname "$0")"

CH="docker compose exec -T clickhouse clickhouse-client"

case "${1:-help}" in
    up)
        docker compose up -d
        echo "Grafana:    http://localhost:3000 (admin / admin)"
        echo "ClickHouse: http://localhost:8123"
        ;;
    gen)
        # период зафиксирован под выводы; другую дату: END_DATE=2026-12-01 bash run.sh gen
        python3 generator/generate_events.py --days 60 \
            --end-date "${END_DATE:-2026-12-04}" --out data/events_raw.jsonl
        ;;
    load)
        mkdir -p data
        $CH --query "TRUNCATE TABLE IF EXISTS analytics.events_raw"
        $CH --query "INSERT INTO analytics.events_raw FORMAT JSONEachRow" < data/events_raw.jsonl
        $CH --multiquery < sql/queries/02_build_events.sql
        ;;
    metric)
        $CH --multiquery < sql/queries/03_metric_daily.sql
        ;;
    segments)
        $CH --multiquery < sql/queries/04_segments.sql
        ;;
    check)
        bash tests/run_checks.sh
        ;;
    test)
        python3 tests/compare_with_truth.py
        ;;
    down)
        docker compose down
        ;;
    *)
        echo "Использование: bash run.sh up|gen|load|metric|segments|check|test|down"
        ;;
esac
