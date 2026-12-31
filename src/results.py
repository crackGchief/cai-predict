"""Запись результатов всех осмотров в один CSV."""

import csv
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from model import Forecast, NAMES, Survey, UNITS


def save_results(visits: list[Survey], results: list[list[Forecast]]) -> Path:
    output = Path(os.getenv("FORECAST_DIR", "out"))
    output.mkdir(exist_ok=True, parents=True)
    target = output / "forecast.csv"

    # Заменяем прежний прогноз только после успешной записи всего файла.
    stream = NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=output, delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            writer = csv.writer(stream)
            writer.writerow(["section_id", "date", "kind", "forecast_1y", "forecast_2y"])
            for visit, predictions in zip(visits, results, strict=True):
                for item in predictions:
                    writer.writerow([visit.section, visit.date, item.kind, item.year1, item.year2])
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)
    return target


def report(visits: list[Survey], results: list[list[Forecast]], target: Path) -> None:
    if len(visits) == 1:
        visit = visits[0]
        print(f"{visit.section} · {visit.date}" if visit.date else visit.section)
        print(f"{'Дефект':<23} {'Сейчас':>12} {'Через 1 год':>14} {'Через 2 года':>14}")
        for item in results[0]:
            label = f"{NAMES[item.kind]}, {UNITS[item.kind]}"
            values = f"{item.current:>12.2f} {item.year1:>14.2f} {item.year2:>14.2f}"
            print(f"{label:<23} {values.replace('.', ',')}")
    print(f"{target} · Осмотров {len(visits)} · Строк данных {sum(map(len, results))}")
