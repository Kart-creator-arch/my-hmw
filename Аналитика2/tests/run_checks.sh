#!/usr/bin/env bash
# Прогоняет sql/queries/05_checks.sql и падает, если хотя бы одна
# проверка вернула не ноль.
#
# Запуск:  bash tests/run_checks.sh

set -uo pipefail

SQL_FILE="sql/queries/05_checks.sql"

if [ ! -f "$SQL_FILE" ]; then
    echo "Не найден $SQL_FILE — запускайте из корня репозитория"
    exit 1
fi

OUTPUT=$(docker compose exec -T clickhouse clickhouse-client --multiquery < "$SQL_FILE")
STATUS=$?
if [ $STATUS -ne 0 ]; then
    echo "Не удалось выполнить проверки (код $STATUS)"
    exit 1
fi

echo "Проверка                                      нарушений"
echo "--------------------------------------------------------"

FAILED=0
while IFS=$'\t' read -r name value; do
    [ -z "${name:-}" ] && continue
    printf "%-45s %10s\n" "$name" "$value"
    if [ "$value" != "0" ]; then
        FAILED=$((FAILED + 1))
    fi
done <<< "$OUTPUT"

echo "--------------------------------------------------------"
if [ "$FAILED" -eq 0 ]; then
    echo "OK: все проверки пройдены"
    exit 0
else
    echo "ПРОВАЛ: проверок с нарушениями — $FAILED"
    exit 1
fi
