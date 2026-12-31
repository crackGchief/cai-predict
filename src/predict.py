"""Прогноз суммарного размера трещин на один и два года по CSV с осмотрами."""

import argparse
import csv
import math
import os
import sys
from contextlib import nullcontext
from datetime import date
from itertools import chain
from pathlib import Path

from checkpoint import RESOURCES, ROOT
from model import CODES, NAMES, UNITS, Survey, forecast_many
from results import report, save_results

DEFAULT_INPUT = ROOT / "input" / "input.csv"
EXAMPLES = RESOURCES / "examples.csv"
FIELDS = {"fatigue": "fatigue_m2", "longitudinal": "longitudinal_m", "transverse": "transverse_m"}


def parse_date(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise ValueError("Укажите date в формате ГГГГ-ММ-ДД, например 2026-07-14.") from None


def positive(row: dict, field: str) -> float:
    try:
        value = float(row[field])
    except ValueError:
        raise ValueError(f"{field} должно быть числом с десятичной точкой.") from None
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{field} должно быть положительным числом.")
    return value


def parse_row(row: dict, long_format: bool) -> Survey:
    if None in row or None in row.values():
        raise ValueError("Число полей не совпадает с заголовком CSV.")
    row = {k: v.strip() for k, v in row.items()}
    section = row["section_id"]
    if not section or not section.isprintable():
        raise ValueError("Укажите section_id без управляющих символов.")
    when = parse_date(row["date"]) if row.get("date") else ""
    area = positive(row, "road_area")
    if long_format:
        kind = row["kind"]
        if kind not in CODES:
            raise ValueError(f"Допустимые значения kind — {', '.join(CODES)}.")
        sizes = {kind: positive(row, "deffect_area")}
    else:
        sizes = {k: positive(row, field) for k, field in FIELDS.items() if row.get(field)}
    return Survey(section, area, sizes, when)


def read_surveys(path: Path) -> list[Survey]:
    """Один осмотр объединяет классы одной секции на одну дату."""
    source = nullcontext(sys.stdin) if str(path) == "-" else path.open(encoding="utf-8", newline="")
    visits = {}
    dated = {}
    with source as stream:
        header = stream.readline().removeprefix("\ufeff")
        reader = csv.DictReader(chain([header], stream), strict=True)
        fields = [s.strip() for s in reader.fieldnames or []]
        reader.fieldnames = ["road_area" if c == "area_m2" else c for c in fields]
        columns = set(reader.fieldnames)
        values = columns - {"section_id", "date", "road_area"}
        long_format = values == {"kind", "deffect_area"}
        wide_format = bool(values) and values <= set(FIELDS.values())
        if (len(columns) != len(fields) or not {"section_id", "road_area"} <= columns
                or not (long_format or wide_format)):
            raise ValueError("Проверьте заголовок CSV. Пример — section_id,date,kind,road_area,deffect_area")
        for row in reader:
            try:
                visit = parse_row(row, long_format)
                if dated.setdefault(visit.section, bool(visit.date)) != bool(visit.date):
                    raise ValueError(f"Для секции {visit.section} заполните date во всех строках.")
                key = (visit.section, visit.date)
                previous = visits.get(key)
                if previous is not None:
                    if not long_format:
                        raise ValueError("Повтор осмотра с теми же section_id и date.")
                    if visit.area != previous.area:
                        raise ValueError("В одном осмотре указаны разные значения road_area.")
                    duplicate = previous.sizes.keys() & visit.sizes.keys()
                    if duplicate:
                        raise ValueError(f"Повтор класса {next(iter(duplicate))} на одну дату.")
                    visit = Survey(visit.section, visit.area, previous.sizes | visit.sizes, visit.date)
                visits[key] = visit
            except ValueError as exc:
                raise ValueError(f"Строка {reader.line_num}. {exc}") from None
    if not visits:
        raise ValueError("В CSV нет осмотров.")
    return list(visits.values())


def select(visits: list[Survey], section: str, when: str | None) -> Survey:
    """Если дата не задана, берём последний осмотр секции целиком."""
    by_date = {v.date: v for v in visits if v.section == section}
    if not by_date:
        raise ValueError(f"В CSV нет секции {section}.")
    if when is None:
        return by_date[max(by_date)]
    when = parse_date(when)
    if when not in by_date:
        if "" in by_date:
            raise ValueError(f"Для секции {section} в CSV не указана дата.")
        raise ValueError(f"Для секции {section} доступны даты {', '.join(sorted(by_date))}.")
    return by_date[when]


def get_surveys(args) -> list[Survey]:
    sizes = {k: getattr(args, k) for k in CODES if getattr(args, k) is not None}
    if sizes and args.area is None:
        raise ValueError("Для ввода размеров укажите --area.")
    if args.area is not None:
        if args.section is not None or args.date is not None:
            raise ValueError("Для выбора секции и даты нужен CSV.")
        return [Survey("Новый участок", args.area, sizes)]
    path, section, when = args.input, args.section, args.date
    # Старые команды с --example используют тот же загрузчик CSV.
    if args.example is not None:
        if section is not None:
            raise ValueError("Укажите секцию один раз.")
        path = EXAMPLES
        section, separator, compact_date = args.example.partition("/")
        if separator:
            if when is not None:
                raise ValueError("Укажите дату один раз.")
            when = compact_date
    if when is not None and section is None:
        raise ValueError("Для --date укажите секцию через --section.")
    if path is None:
        path = DEFAULT_INPUT if DEFAULT_INPUT.is_file() else ROOT / "input.csv"
        if not path.is_file():
            raise ValueError("Положите CSV в input/input.csv или укажите --input с путём к файлу.")
    visits = read_surveys(path)
    return visits if section is None else [select(visits, section, when)]


def main():
    parser = argparse.ArgumentParser(
        description="Прогноз суммарного размера трещин через 1 и 2 года.",
        epilog="Пример LTPP — --input resources/examples.csv --section 18-3003.",
        allow_abbrev=False,
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--input", type=Path, metavar="CSV", help="Путь к файлу, по умолчанию input/input.csv")
    source.add_argument("--example", metavar="ID", help=argparse.SUPPRESS)
    source.add_argument("--area", type=float, help="Площадь обследованной полосы в м² для ручного ввода")
    parser.add_argument("--section", metavar="ID", help="Отобрать одну секцию. Без фильтра — все осмотры файла")
    parser.add_argument("--date", metavar="ГГГГ-ММ-ДД", help="Дата для --section, по умолчанию последняя")
    for kind in CODES:
        parser.add_argument("--" + kind, type=float, help=NAMES[kind] + ", " + UNITS[kind])
    parser.add_argument("--device", choices=["cpu", "cuda"], default=os.getenv("FORECAST_DEVICE", "cpu"),
                        help="Устройство для расчёта, по умолчанию %(default)s")
    args = parser.parse_args()
    try:
        visits = get_surveys(args)
        predictions = forecast_many(visits, args.device)
        path = save_results(visits, predictions)
        report(visits, predictions, path)
    except (ValueError, OSError, csv.Error) as exc:
        parser.exit(2, f"Ошибка. {exc}\n")


if __name__ == "__main__":
    main()
