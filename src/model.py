"""TabPFN 2.0 с отдельным фиксированным контекстом LTPP на каждый срок."""

import csv
import math
import os
from dataclasses import dataclass

from checkpoint import MODEL_SHA, RESOURCES, WEIGHTS, verify

CONTEXT = RESOURCES / "context.csv"
CONTEXT_SHA = "486b547f8f97e51dc613a77fe467608c623e853036f62bd285feadadd85eb825"
SAMPLES = {365: 323, 730: 1073}
CODES = {"fatigue": 0, "longitudinal": 1, "transverse": 2}
NAMES = {"fatigue": "Сетка трещин", "longitudinal": "Продольные трещины",
         "transverse": "Поперечные трещины"}
UNITS = {"fatigue": "м²", "longitudinal": "м", "transverse": "м"}


@dataclass(frozen=True)
class Survey:
    section: str
    area: float
    sizes: dict[str, float]
    date: str = ""

    def __post_init__(self):
        if not math.isfinite(self.area) or self.area <= 0:
            raise ValueError("Площадь обследованной полосы должна быть положительной.")
        if not self.sizes or not self.sizes.keys() <= CODES.keys():
            raise ValueError("Укажите хотя бы один измеренный класс трещин.")
        for kind, size in self.sizes.items():
            if not math.isfinite(size) or size <= 0:
                raise ValueError(f"{NAMES[kind]} — нужен положительный замер. Отсутствующий класс пропустите.")
        if self.sizes.get("fatigue", 0) > self.area:
            raise ValueError("Площадь сетки превышает площадь полосы.")


@dataclass(frozen=True)
class Forecast:
    kind: str
    current: float
    year1: float
    year2: float


def contexts():
    """Признаки контекста — плотность и класс, цель — изменение плотности."""
    import numpy as np

    rows = {days: [] for days in SAMPLES}
    with verify(CONTEXT, CONTEXT_SHA).open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            area = float(row["road_area"])
            rows[int(row["horizon_days"])].append(
                (float(row["deffect_area"]) / area, CODES[row["kind"]], float(row["true_value"]) / area)
            )
    for days, block in rows.items():
        if len(block) != SAMPLES[days]:
            raise ValueError(f"Неполный контекст на {days} дней.")
        packed = np.asarray(block, dtype=np.float64)
        yield days, packed[:, :2].copy(), packed[:, 2].copy()


def forecast(survey: Survey, device: str = "cpu") -> list[Forecast]:
    """Прогноз для одного осмотра."""
    return forecast_many([survey], device)[0]


def forecast_many(surveys: list[Survey], device: str = "cpu") -> list[list[Forecast]]:
    """Два прогноза для каждого осмотра в порядке входного файла."""
    if not surveys:
        raise ValueError("Нет осмотров для прогноза.")
    os.environ.update(HF_HUB_OFFLINE="1", TABPFN_DISABLE_TELEMETRY="1", CUDA_CACHE_DISABLE="1")
    if not WEIGHTS.is_file():
        raise ValueError("Отсутствуют веса. Один раз выполните python src/checkpoint.py.")
    path = verify(WEIGHTS, MODEL_SHA)
    import numpy as np
    import torch
    from tabpfn import TabPFNRegressor
    from tabpfn.settings import settings

    if device == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA недоступна. Используйте --device cpu.")
    settings.tabpfn.allow_cpu_large_dataset = True
    settings.tabpfn.max_batched_estimator_rows = 0
    torch.set_num_threads(min(4, torch.get_num_threads()))
    torch.set_float32_matmul_precision("highest")

    # Одна строка запроса соответствует одному классу на одном осмотре.
    keys = [(i, k) for i, survey in enumerate(surveys) for k in CODES if k in survey.sizes]
    initial = np.asarray([surveys[i].sizes[k] for i, k in keys], dtype=np.float64)
    areas = np.asarray([surveys[i].area for i, _ in keys], dtype=np.float64)
    codes = np.asarray([CODES[k] for _, k in keys])
    query = np.column_stack((initial / areas, codes))
    ceiling = np.where(codes == CODES["fatigue"], areas, np.inf)
    future = {}
    for days, x, y in contexts():
        model = TabPFNRegressor(
            model_path=path, device=device, n_estimators=8, random_state=42,
            categorical_features_indices=[1], inference_precision=torch.float32,
            softmax_temperature=0.9, memory_saving_mode="auto",
        )
        # В fit попадают только пары LTPP. Большой запрос делим на части для экономии памяти.
        model.fit(x, y)
        density_change = np.empty_like(initial)
        batch_size = 512
        for start in range(0, len(query), batch_size):
            batch = query[start:start + batch_size]
            result = model.predict(batch, output_type="main", quantiles=[0.5])
            median = np.asarray(result["median"], dtype=np.float64).reshape(-1)
            if len(median) != len(batch) or not np.isfinite(median).all():
                raise ValueError("Некорректный результат TabPFN.")
            density_change[start:start + len(batch)] = median
        future[days] = np.clip(initial + density_change * areas, 0.0, ceiling)
        del model

    forecasts = [[] for _ in surveys]
    for row, (idx, kind) in enumerate(keys):
        forecasts[idx].append(Forecast(kind, float(initial[row]), float(future[365][row]),
                                       float(future[730][row])))
    return forecasts
