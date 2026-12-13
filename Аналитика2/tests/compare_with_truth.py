#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Сверка SQL-расчёта с эталоном.

Идея: генератор знает наперёд, сколько поисковых сессий он создал и
сколько из них должно сконвертироваться. Он сохраняет это в
data/truth_by_day.tsv. Здесь мы считаем ту же метрику в ClickHouse и
сравниваем построчно.

Если расходится — значит SQL считает не то (или данные потерялись
при загрузке). Это проверка №5 из требований: «согласованность метрик
с исходными логами».

Запуск: python3 tests/compare_with_truth.py
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TRUTH = ROOT / "data" / "truth_by_day.tsv"
SQL = ROOT / "sql" / "queries" / "03_metric_daily.sql"

# Метрика округлена до 0.1%, поэтому допускаем небольшое расхождение
CR_TOLERANCE = 0.2


def run_clickhouse(sql_text: str) -> str:
    """Выполнить SQL в контейнере ClickHouse и вернуть TSV-ответ."""
    result = subprocess.run(
        ["docker", "compose", "exec", "-T", "clickhouse",
         "clickhouse-client", "--multiquery"],
        cwd=ROOT,
        input=sql_text.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if result.returncode != 0:
        print("ClickHouse вернул ошибку:")
        print(result.stderr.decode("utf-8", "replace"))
        sys.exit(1)
    return result.stdout.decode("utf-8")


def main() -> int:
    if not TRUTH.exists():
        print(f"Нет эталонного файла {TRUTH}.")
        print("Сначала выполните: make gen")
        return 1

    truth = {}
    for line in TRUTH.read_text(encoding="utf-8").splitlines()[1:]:
        # date  searches  search_sessions  converted_sessions  zero  sessions  cr_pct
        parts = line.split("\t")
        truth[parts[0]] = (int(parts[2]), int(parts[3]), float(parts[6]))

    # ClickHouse: time, search_sessions, converted_sessions, cr_pct, ...
    raw = run_clickhouse(SQL.read_text(encoding="utf-8"))
    ch = {}
    for line in raw.strip().splitlines():
        parts = line.split("\t")
        if len(parts) < 4:
            continue
        date = parts[0][:10]
        ch[date] = (int(parts[1]), int(parts[2]), float(parts[3]))

    errors = []
    missing = sorted(set(truth) - set(ch))
    extra = sorted(set(ch) - set(truth))
    if missing:
        errors.append(f"в ClickHouse нет дней: {missing[:5]}")
    if extra:
        errors.append(f"в ClickHouse лишние дни: {extra[:5]}")

    for date in sorted(set(truth) & set(ch)):
        t_sessions, t_conv, t_cr = truth[date]
        c_sessions, c_conv, c_cr = ch[date]
        if (t_sessions, t_conv) != (c_sessions, c_conv):
            errors.append(
                f"{date}: сессии {t_sessions}/{c_sessions}, "
                f"конвертированные {t_conv}/{c_conv}")
        elif abs(t_cr - c_cr) > CR_TOLERANCE:
            errors.append(f"{date}: CR {t_cr}% != {c_cr}%")

    total_sessions = sum(v[0] for v in truth.values())
    total_conv = sum(v[1] for v in truth.values())
    print(f"Дней сверено: {len(set(truth) & set(ch))}")
    print(f"Поисковых сессий по эталону: {total_sessions}")
    print(f"Из них с просмотром:         {total_conv}")
    print(f"Общая конверсия:             {100.0 * total_conv / total_sessions:.1f}%")

    if errors:
        print("\nРАСХОЖДЕНИЯ:")
        for e in errors[:20]:
            print("  -", e)
        if len(errors) > 20:
            print(f"  ... и ещё {len(errors) - 20}")
        return 1

    print("\nOK: SQL совпадает с эталоном генератора по всем дням")
    return 0


if __name__ == "__main__":
    sys.exit(main())
