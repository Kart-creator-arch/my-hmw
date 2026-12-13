# Управление проектом. Все команды запускаются из корня репозитория.
#
#   make up      — поднять ClickHouse и Grafana
#   make gen     — сгенерировать события за 60 дней
#   make load    — залить события в ClickHouse и очистить/дедуплицировать
#   make metric  — посчитать метрику по дням
#   make check   — прогнать проверки качества данных
#   make test    — сверить SQL с эталоном, который знает генератор
#   make down    — остановить контейнеры (данные сохраняются в volume)

SHELL := /bin/bash
CH := docker compose exec -T clickhouse clickhouse-client

# Период данных зафиксирован, чтобы цифры совпадали с выводами.
# Другую дату можно передать: make gen END_DATE=2026-12-01
END_DATE ?= 2026-12-04

.DEFAULT_GOAL := help

help:
	@echo "make up      — поднять инфраструктуру"
	@echo "make gen     — сгенерировать данные"
	@echo "make load    — загрузить данные в ClickHouse"
	@echo "make metric  — посчитать метрику"
	@echo "make check   — проверки качества"
	@echo "make test    — сверка с эталоном"
	@echo "make down    — остановить"

up:
	docker compose up -d
	@echo ""
	@echo "Grafana:    http://localhost:3000  (admin / admin)"
	@echo "ClickHouse: http://localhost:8123"

down:
	docker compose down

gen:
	python3 generator/generate_events.py --days 60 --end-date $(END_DATE) --out data/events_raw.jsonl

load:
	$(CH) --query "TRUNCATE TABLE IF EXISTS analytics.events_raw"
	$(CH) --query "INSERT INTO analytics.events_raw FORMAT JSONEachRow" < data/events_raw.jsonl
	$(CH) --multiquery < sql/queries/02_build_events.sql

metric:
	$(CH) --multiquery < sql/queries/03_metric_daily.sql

segments:
	$(CH) --multiquery < sql/queries/04_segments.sql

check:
	bash tests/run_checks.sh

test:
	python3 tests/compare_with_truth.py

shell:
	docker compose exec clickhouse clickhouse-client
