"""Генератор CSV и загрузочного SQL для проекта №111. Требуется только Python 3."""

import argparse
import csv
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = "news_platform"
START = datetime(2026, 9, 1, 9, tzinfo=timezone(timedelta(hours=3)))
COLUMNS = {
    "users": ("user_id", "email", "registered_at"),
    "newsletters": ("newsletter_id", "created_at"),
    "newsletter_versions": (
        "newsletter_version_id", "newsletter_id", "title", "description",
        "start_dttm", "end_dttm",
    ),
    "articles": ("article_id", "newsletter_id", "title", "published_at"),
    "email_deliveries": (
        "delivery_id", "user_id", "newsletter_id", "is_trial", "sent_at",
        "delivered_at", "opened_at",
    ),
    "clicks": ("click_id", "delivery_id", "target_url", "clicked_at"),
    "reads": ("read_id", "user_id", "article_id", "read_at"),
    "subscriptions": ("subscription_id", "user_id", "newsletter_id", "subscribed_at"),
}
TOPICS = (
    "Технологии", "Наука", "Культура", "Город", "Экономика",
    "Книги", "Образование", "Спорт",
)


def generate(seed, demo):
    rng = random.Random(seed)
    rows = {table: [] for table in COLUMNS}

    def add(table, *values):
        record_id = len(rows[table]) + 1
        rows[table].append((record_id, *values))
        return record_id

    def send(user_id, newsletter_id, article_id, sent, trial, delivered, opened, click_count):
        delivered_at = sent + timedelta(minutes=1) if delivered else None
        opened_at = sent + timedelta(minutes=10) if opened else None
        delivery_id = add(
            "email_deliveries", user_id, newsletter_id, trial, sent, delivered_at, opened_at
        )

        first_click = None
        for offset in range(click_count):
            clicked_at = opened_at + timedelta(minutes=1 + offset * 2)
            add("clicks", delivery_id, f"https://example.com/articles/{article_id}", clicked_at)
            if offset == 0:
                first_click = clicked_at
                add("reads", user_id, article_id, clicked_at + timedelta(minutes=1))
        return first_click

    user_count = 11 if demo else 320
    topics = TOPICS[:1] if demo else TOPICS
    for i in range(1, user_count + 1):
        registered_at = START - timedelta(days=rng.randint(1, 45))
        add("users", f"reader{i:04d}@example.com", registered_at)

    articles_by_newsletter = {}
    for topic in topics:
        newsletter_id = add("newsletters", START)
        revised_at = START + timedelta(days=4)
        add("newsletter_versions", newsletter_id, topic, None, START, revised_at)
        add(
            "newsletter_versions", newsletter_id, f"{topic} — дайджест",
            "Еженедельная подборка" if newsletter_id % 3 else None,
            revised_at, None,
        )
        articles_by_newsletter[newsletter_id] = [
            add("articles", newsletter_id, f"{topic}: выпуск {number}", START + timedelta(days=number))
            for number in range(1, 2 if demo else 9)
        ]

    if demo:
        article_id = articles_by_newsletter[1][0]
        sent = START + timedelta(days=10)
        for user_id in range(1, 12):
            click_count = 2 if user_id == 1 else int(user_id == 2)
            clicked = send(user_id, 1, article_id, sent, True, user_id <= 10, user_id <= 4, click_count)
            if user_id == 1:
                add("subscriptions", user_id, 1, clicked + timedelta(days=1))
        return rows

    active_users = range(1, user_count - 20 + 1)
    for user_id in active_users:
        for newsletter_id, article_ids in articles_by_newsletter.items():
            if rng.random() < 0.16:
                continue
            sent = START + timedelta(days=rng.randint(9, 18), hours=rng.randrange(10))
            delivered = rng.random() < 0.96
            opened = delivered and rng.random() < 0.28 + 0.06 * newsletter_id
            clicked = opened and rng.random() < 0.18 + 0.06 * newsletter_id
            click_count = rng.choices((1, 2, 3), weights=(75, 20, 5))[0] if clicked else 0
            first_click = send(
                user_id, newsletter_id, rng.choice(article_ids), sent, True, delivered, opened, click_count
            )
            if first_click is None or rng.random() >= 0.10 + 0.045 * newsletter_id:
                continue
            delay = rng.randint(8, 10) if rng.random() < 0.12 else rng.randint(1, 6)
            subscribed_at = first_click + timedelta(days=delay)
            add("subscriptions", user_id, newsletter_id, subscribed_at)

            opened = rng.random() < 0.64
            send(
                user_id, newsletter_id, rng.choice(article_ids),
                subscribed_at + timedelta(days=2), False, True, opened,
                int(opened and rng.random() < 0.50),
            )

    all_articles = [article for group in articles_by_newsletter.values() for article in group]
    for user_id in active_users:
        read_count = 80 if user_id in (1, 2) else rng.randint(0, 5)
        for _ in range(read_count):
            read_at = START + timedelta(days=rng.randint(9, 34), minutes=rng.randrange(1440))
            add("reads", user_id, rng.choice(all_articles), read_at)

    return rows


def csv_value(value):
    if isinstance(value, datetime):
        return value.isoformat(sep=" ", timespec="seconds")
    if isinstance(value, bool):
        return str(value).lower()
    return value


def sql_value(value):
    if value is None:
        return "NULL"
    if isinstance(value, (bool, int)):
        return str(value).lower()
    return "'" + csv_value(value).replace("'", "''") + "'"


def export(rows, output, demo):
    output.mkdir(parents=True, exist_ok=True)
    with (output / "load_data.sql").open("w", encoding="utf-8", newline="\n") as sql:
        sql.write("-- Загрузка в существующие пустые таблицы проекта №111.\nBEGIN;\n")
        for table, columns in COLUMNS.items():
            with (output / f"{table}.csv").open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(columns)
                writer.writerows([csv_value(value) for value in row] for row in rows[table])
            if not rows[table]:
                continue
            sql.write(f"\nINSERT INTO {SCHEMA}.{table} ({', '.join(columns)}) VALUES\n")
            values = ("    (" + ", ".join(map(sql_value, row)) + ")" for row in rows[table])
            sql.write(",\n".join(values) + ";\n")
        if demo:
            sql.write("ROLLBACK;\n")
        else:
            sql.write("\nCOMMIT;\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=111, help="Начальное значение генератора")
    parser.add_argument("--demo", action="store_true", help="Небольшой набор для проверки")
    parser.add_argument("--output", type=Path, help="Папка для CSV и SQL")
    args = parser.parse_args()

    rows = generate(args.seed, args.demo)
    output = args.output or Path("demo_data" if args.demo else "project_data")
    export(rows, output, args.demo)
    for table, records in rows.items():
        print(f"{table}: {len(records)}")
    print(f"Всего: {sum(map(len, rows.values()))}. Папка: {output.resolve()}")


if __name__ == "__main__":
    main()
