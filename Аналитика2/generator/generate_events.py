#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Генератор тестовых событий маркетплейса.

Пишет data/events_raw.jsonl: по одному JSON-событию на строку.
В данных заложены сценарии, которые потом видно на дашборде:
  - пользователей и сессий становится больше к концу периода;
  - в выходные трафик ниже;
  - с середины периода ломается поиск на мобильных;
  - в лог попадает немного мусора (дубликаты, битые события, время из будущего).

Зависимостей нет, только стандартная библиотека Python 3.
"""

import argparse
import json
import os
import random
import uuid
from datetime import datetime, timedelta, timezone

SEED = 42
APP_VERSION = "1.4.2"

DEVICES = [("mobile", 0.60), ("desktop", 0.30), ("tablet", 0.10)]
PLATFORMS = {
    "mobile": [("ios", 0.55), ("android", 0.45)],
    "desktop": [("web", 1.00)],
    "tablet": [("android", 0.55), ("ios", 0.45)],
}
COUNTRIES = [("RU", 0.80), ("KZ", 0.12), ("BY", 0.08)]

# Поисковые запросы: текст, категория, примерная цена
QUERIES = [
    ("iphone", 1, 60000), ("наушники", 1, 5000), ("ноутбук", 1, 70000),
    ("планшет", 1, 25000), ("смарт-часы", 1, 9000), ("телевизор 4k", 1, 50000),
    ("платье", 2, 3000), ("джинсы", 2, 3500), ("куртка зимняя", 2, 8000),
    ("кроссовки", 2, 5000), ("футболка", 2, 1500),
    ("диван", 3, 30000), ("кресло", 3, 15000), ("стол кухонный", 3, 12000),
    ("шкаф", 6, 20000), ("кровать", 6, 25000), ("табурет", 6, 3000),
    ("коляска", 4, 18000), ("конструктор", 4, 2500),
    ("зимняя резина", 5, 7000), ("аккумулятор", 5, 8000),
    ("дрель", 11, 4000), ("шуруповёрт", 11, 6000),
    ("корм для кошек", 9, 1200), ("крем для лица", 8, 1800),
    ("шампунь", 8, 700), ("духи", 8, 4000), ("учебник", 10, 900),
    ("роман", 10, 600), ("велотренажёр", 7, 15000), ("гантели", 7, 3500),
]

# Активность по часам: утром и вечером людей больше
HOURS = list(range(7, 23))
HOUR_WEIGHTS = [2, 3, 5, 6, 6, 6, 6, 5, 5, 5, 5, 5, 6, 7, 7, 6]

ANON_SHARE = 0.12          # доля сессий без авторизации
SEARCH_SESSION_SHARE = 0.55
SEARCH_COUNTS = [1, 2, 3]      # 1.34 запроса на сессию в среднем
SEARCH_COUNT_WEIGHTS = [72, 22, 6]
VIEW_COUNTS = [1, 2, 3]
VIEW_COUNT_WEIGHTS = [62, 30, 8]

ZERO_MOBILE_BEFORE = 0.04  # доля пустых выдач на мобильных до аварии
ZERO_MOBILE_AFTER = 0.20   # и после
ZERO_OTHER = 0.02          # на десктопе и планшетах
MOBILE_CLICK_PENALTY = 0.80  # во сколько раз хуже кликают на мобильных после аварии

CLICK_BY_RESULTS = {"1-5": 0.45, "6-20": 0.62, "21+": 0.55}

FAVORITE_SHARE = 0.06      # доля просмотров, после которых добавили в избранное
CONTACT_SHARE = 0.06       # доля просмотров, после которых написали продавцу
SELLER_SHARE = 0.10        # доля пользователей, которые что-то публикуют
LISTING_SHARE = 0.10       # доля их сессий, где появилось объявление


def pick(pairs):
    """Случайный выбор из пар (значение, вес)."""
    return random.choices([p[0] for p in pairs], [p[1] for p in pairs])[0]


def new_user(user_id):
    device = pick(DEVICES)
    return {
        "id": user_id,
        "anon": "anon-" + uuid.uuid4().hex[:12],
        "device": device,
        "platform": pick(PLATFORMS[device]),
        "country": pick(COUNTRIES),
        "seller": random.random() < SELLER_SHARE,
    }


def add_event(events, ts, event_type, session_id, user, is_anon, **fields):
    events.append({
        "event_id": str(uuid.uuid4()),
        "event_time": ts.strftime("%Y-%m-%d %H:%M:%S"),
        "event_type": event_type,
        "user_id": None if is_anon else user["id"],
        "anonymous_id": user["anon"],
        "session_id": session_id,
        "device_type": user["device"],
        "platform": user["platform"],
        "app_version": APP_VERSION,
        "country": user["country"],
        "search_query": fields.get("search_query"),
        "results_count": fields.get("results_count"),
        "product_id": fields.get("product_id"),
        "category_id": fields.get("category_id"),
        "source": fields.get("source"),
        "price": fields.get("price"),
    })


def draw_results(device, after_incident):
    """Сколько товаров нашлось по запросу."""
    if device == "mobile":
        zero_p = ZERO_MOBILE_AFTER if after_incident else ZERO_MOBILE_BEFORE
    else:
        zero_p = ZERO_OTHER
    if random.random() < zero_p:
        return 0
    r = random.random()
    if r < 0.30:
        return random.randint(1, 5)
    if r < 0.80:
        return random.randint(6, 20)
    return random.randint(21, 120)


def click_probability(results):
    if results <= 5:
        return CLICK_BY_RESULTS["1-5"]
    if results <= 20:
        return CLICK_BY_RESULTS["6-20"]
    return CLICK_BY_RESULTS["21+"]


def run_session(events, stats, user, day_dt, day_index, incident_day):
    session_id = "s-" + uuid.uuid4().hex[:16]
    is_anon = random.random() < ANON_SHARE
    hour = random.choices(HOURS, weights=HOUR_WEIGHTS)[0]
    ts = day_dt + timedelta(hours=hour,
                            minutes=random.randint(0, 59),
                            seconds=random.randint(0, 59))
    add_event(events, ts, "session_start", session_id, user, is_anon)

    st = stats.setdefault((day_index, user["device"]), {
        "sessions": 0, "search_sessions": 0, "converted_sessions": 0,
        "searches": 0, "zero_searches": 0, "views_from_search": 0,
    })
    st["sessions"] += 1

    after_incident = day_index >= incident_day
    penalty = (MOBILE_CLICK_PENALTY
               if after_incident and user["device"] == "mobile" else 1.0)

    if random.random() < SEARCH_SESSION_SHARE:
        st["search_sessions"] += 1
        converted = False
        for _ in range(random.choices(SEARCH_COUNTS, weights=SEARCH_COUNT_WEIGHTS)[0]):
            ts += timedelta(seconds=random.randint(5, 60))
            query, category, base_price = random.choice(QUERIES)
            results = draw_results(user["device"], after_incident)
            add_event(events, ts, "search_performed", session_id, user, is_anon,
                      search_query=query, results_count=results,
                      category_id=category)
            st["searches"] += 1
            if results == 0:
                st["zero_searches"] += 1
                continue
            if random.random() >= click_probability(results) * penalty:
                continue

            converted = True
            st["views_from_search"] += 1
            product_id = category * 1000 + random.randint(1, min(results, 400))
            price = round(base_price * random.uniform(0.7, 1.3), 2)
            for _ in range(random.choices(VIEW_COUNTS, weights=VIEW_COUNT_WEIGHTS)[0]):
                ts += timedelta(seconds=random.randint(10, 180))
                add_event(events, ts, "product_viewed", session_id, user, is_anon,
                          product_id=product_id, category_id=category,
                          source="search", price=price)
                if random.random() < FAVORITE_SHARE:
                    ts += timedelta(seconds=random.randint(5, 20))
                    add_event(events, ts, "product_favorited", session_id, user,
                              is_anon, product_id=product_id, category_id=category)
                if random.random() < CONTACT_SHARE:
                    ts += timedelta(seconds=random.randint(10, 90))
                    add_event(events, ts, "seller_contacted", session_id, user,
                              is_anon, product_id=product_id, category_id=category)
        if converted:
            st["converted_sessions"] += 1

    elif random.random() < 0.50:
        query, category, base_price = random.choice(QUERIES)
        price = round(base_price * random.uniform(0.7, 1.3), 2)
        for _ in range(random.randint(1, 2)):
            ts += timedelta(seconds=random.randint(10, 120))
            add_event(events, ts, "product_viewed", session_id, user, is_anon,
                      product_id=category * 1000 + random.randint(1, 80),
                      category_id=category, source="catalog", price=price)

    if user["seller"] and random.random() < LISTING_SHARE:
        query, category, base_price = random.choice(QUERIES)
        ts += timedelta(seconds=random.randint(30, 300))
        add_event(events, ts, "listing_published", session_id, user, is_anon,
                  product_id=category * 1000 + random.randint(1, 80),
                  category_id=category,
                  price=round(base_price * random.uniform(0.7, 1.3), 2))


def inject_dirty_data(events):
    """Добавить то, что бывает в реальных логах."""
    dirty = {"duplicates": 0, "future": 0, "broken": 0}
    n = len(events)

    for ev in random.sample(events, max(1, int(n * 0.003))):
        copy = dict(ev)
        time = datetime.strptime(ev["event_time"], "%Y-%m-%d %H:%M:%S")
        copy["event_time"] = (time + timedelta(seconds=random.randint(5, 300))
                              ).strftime("%Y-%m-%d %H:%M:%S")
        events.append(copy)
        dirty["duplicates"] += 1

    for ev in random.sample(events, max(1, int(n * 0.0005))):
        copy = dict(ev)
        copy["event_id"] = str(uuid.uuid4())
        future = datetime.now().replace(microsecond=0) + timedelta(days=random.randint(2, 30))
        copy["event_time"] = future.strftime("%Y-%m-%d %H:%M:%S")
        events.append(copy)
        dirty["future"] += 1

    for ev in random.sample(events, max(1, int(n * 0.0005))):
        copy = dict(ev)
        if random.random() < 0.5:
            copy["event_id"] = ""
        else:
            copy["event_type"] = ""
        events.append(copy)
        dirty["broken"] += 1

    random.shuffle(events)
    return dirty


def write_truth(stats, start_date, days_path, devices_path):
    """Эталон: сколько сессий генератор создал и сколько из них «должны» конвертироваться."""
    by_day, by_device = {}, {}
    for (day_index, device), st in stats.items():
        day = (start_date + timedelta(days=day_index)).isoformat()
        row = by_day.setdefault(day, dict.fromkeys(
            ("searches", "search_sessions", "converted_sessions",
             "zero_searches", "sessions"), 0))
        for key in row:
            row[key] += st[key]
        dev = by_device.setdefault(device, dict.fromkeys(
            ("search_sessions", "converted_sessions"), 0))
        dev["search_sessions"] += st["search_sessions"]
        dev["converted_sessions"] += st["converted_sessions"]

    with open(days_path, "w", encoding="utf-8") as f:
        f.write("date\tsearches\tsearch_sessions\tconverted_sessions\t"
                "zero_searches\tsessions\tcr_pct\n")
        for day in sorted(by_day):
            r = by_day[day]
            cr = 100.0 * r["converted_sessions"] / r["search_sessions"] if r["search_sessions"] else 0
            f.write(f"{day}\t{r['searches']}\t{r['search_sessions']}\t"
                    f"{r['converted_sessions']}\t{r['zero_searches']}\t"
                    f"{r['sessions']}\t{cr:.2f}\n")

    with open(devices_path, "w", encoding="utf-8") as f:
        f.write("device\tsearch_sessions\tconverted_sessions\tcr_pct\n")
        for device in sorted(by_device):
            r = by_device[device]
            cr = 100.0 * r["converted_sessions"] / r["search_sessions"] if r["search_sessions"] else 0
            f.write(f"{device}\t{r['search_sessions']}\t{r['converted_sessions']}\t{cr:.2f}\n")


def main():
    parser = argparse.ArgumentParser(description="Генератор событий маркетплейса")
    parser.add_argument("--days", type=int, default=60, help="сколько дней генерировать")
    parser.add_argument("--end-date", default=None,
                        help="последний день, YYYY-MM-DD (по умолчанию сегодня)")
    parser.add_argument("--out", default="data/events_raw.jsonl", help="файл с событиями")
    args = parser.parse_args()

    random.seed(SEED)
    if args.end_date:
        end_date = datetime.strptime(args.end_date, "%Y-%m-%d").date()
    else:
        end_date = datetime.now(timezone.utc).date()
    start_date = end_date - timedelta(days=args.days - 1)
    incident_day = int(args.days * 0.67)

    # У маркетплейса уже есть база пользователей до начала периода.
    users = [new_user(100001 + i) for i in range(1800)]
    next_user_id = 100001 + len(users)
    events, stats = [], {}

    for day_index in range(args.days):
        day = start_date + timedelta(days=day_index)
        day_dt = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
        weekday = day.weekday()

        for _ in range(int(40 + 0.5 * day_index + random.randint(-5, 5))):
            users.append(new_user(next_user_id))
            next_user_id += 1

        dau = int((520 + 4 * day_index) * (0.85 if weekday == 5 else
                                           0.75 if weekday == 6 else 1.0))
        for user in random.sample(users, min(dau, len(users))):
            run_session(events, stats, user, day_dt, day_index, incident_day)

    dirty = inject_dirty_data(events)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        for ev in events:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")

    data_dir = os.path.dirname(os.path.abspath(args.out))
    write_truth(stats, start_date,
                os.path.join(data_dir, "truth_by_day.tsv"),
                os.path.join(data_dir, "truth_by_device.tsv"))

    search_sessions = sum(s["search_sessions"] for s in stats.values())
    converted = sum(s["converted_sessions"] for s in stats.values())
    print(f"Период: {start_date} — {end_date}, авария с "
          f"{start_date + timedelta(days=incident_day)}")
    print(f"Событий в файле: {len(events)} (дубликатов {dirty['duplicates']}, "
          f"из будущего {dirty['future']}, битых {dirty['broken']})")
    print(f"Поисковых сессий: {search_sessions}, конверсия: "
          f"{100.0 * converted / search_sessions:.1f}%")


if __name__ == "__main__":
    main()
