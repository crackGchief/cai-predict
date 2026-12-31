# Прогноз трещин на участке

**Built with PriorLabs-TabPFN** · TabPFN 2.0 · один осмотр · прогноз на 1 и 2 года

## Первый запуск на CPU

На Windows запустите [Docker Desktop в режиме Linux-контейнеров](https://docs.docker.com/desktop/setup/install/windows-install/) и откройте PowerShell. На Linux нужен Docker с Compose v2, на macOS подойдёт Docker Desktop. Python устанавливается внутри образа.

**1. Скачайте проект.** Замените `URL_РЕПОЗИТОРИЯ` ссылкой для клонирования. Если уже скачали проект, откройте каталог с `README.md`, `docker/` и `src/` и переходите к шагу 2.

```bash
git clone "URL_РЕПОЗИТОРИЯ" deffects
cd deffects
```

**2. Подготовьте папки.** Выполните блок для своей системы.

Windows · PowerShell

```powershell
New-Item -ItemType Directory -Force -Path input,out | Out-Null
```

Linux и macOS · Bash

```bash
mkdir -p input out
export DEFFECTS_UID="$(id -u)" DEFFECTS_GID="$(id -g)"
```

**3. Соберите образ.** Дальше команды одинаковы в PowerShell и Bash. При первой сборке нужен интернет.

```bash
docker build -f docker/Dockerfile -t tabpfn-deffects:1.0.0-cpu .
```

[Dockerfile](docker/Dockerfile) устанавливает зависимости и проверяет загруженные веса TabPFN 2.0 по SHA-256. Версии общих пакетов закреплены в [requirements.lock](docker/requirements.lock). После сборки прогноз работает без сети.

**4. Проверьте запуск на встроенном примере.** Свои данные для этого шага не нужны.

```bash
docker compose -f docker/compose.yaml run --rm cpu --input resources/examples.csv --section 18-3003
```

В `out/forecast.csv` появятся три строки данных для секции `18-3003` за 2010-07-20. Ориентиры для проверки округлены до сотых.

| Класс | Через 1 год | Через 2 года |
|---|---:|---:|
| Сетка, м² | 87,81 | 82,87 |
| Продольные, м | 309,89 | 309,54 |
| Поперечные, м | 83,97 | 90,38 |

## Запуск на своих данных

Сохраните [свой CSV](#свой-датасет) как `input/input.csv`. Для прогноза по всем строкам выполните

```bash
docker compose -f docker/compose.yaml run --rm cpu
```

[Compose](docker/compose.yaml) читает `input/` и записывает результат в `out/forecast.csv` на компьютере. Каждый успешный запуск заменяет этот файл. При смене данных достаточно повторить команду запуска. После изменения кода, встроенных ресурсов или зависимостей повторите сборку из шага 3.

## Свой датасет

Пример файла `input/input.csv` для двух участков.

```csv
section_id,date,kind,road_area,deffect_area
road_001,2026-07-14,fatigue,500,20
road_001,2026-07-14,longitudinal,500,40
road_001,2026-07-14,transverse,500,15
road_002,2026-07-15,fatigue,650,12
```

Одна строка — сумма по одному классу на обследованной полосе за один проезд. [Примеры LTPP](resources/examples.csv) имеют этот же формат. Кодировка UTF-8, разделитель — запятая, десятичный знак — точка. В Excel сохраняйте `section_id` как текст, чтобы не потерять начальные нули.

| Поле | Что передавать |
|---|---|
| `section_id` | Идентификатор участка полосы |
| `date` | Дата осмотра в формате ГГГГ-ММ-ДД. Обязательна для повторных осмотров секции |
| `kind` | `fatigue` — сетка, `longitudinal` — продольные, `transverse` — поперечные |
| `road_area` | Обследованная площадь полосы в м², одна для всех классов осмотра |
| `deffect_area` | Для сетки суммарная площадь в м², для продольных и поперечных трещин суммарная длина в м |

Номер секции должен однозначно задавать участок и полосу. Для каждой даты передавайте одну сумму на класс. Дубли одного класса вызывают ошибку. Размеры должны быть положительными. Классы без замеров пропускайте. Площадь рамки детектора может отличаться от площади повреждения по методике LTPP. Готовить плотности и указывать будущие размеры не требуется.

Поддерживается и прежний CSV с одной строкой на осмотр. Для него тоже можно добавить колонку `date`.

```csv
section_id,road_area,fatigue_m2,longitudinal_m,transverse_m
road_001,500,20,40,15
road_002,650,12,,
```

## Выбор осмотра

Без `--section` обрабатываются все осмотры файла. `--input` принимает путь внутри контейнера. Если файл лежит в `input` на Windows, передайте `input/имя.csv` с прямой косой чертой. Для встроенной таблицы укажите `resources/examples.csv`.

В `--section` передавайте точный `section_id`. По умолчанию выбираются все классы последнего осмотра этой секции. Для другого проезда укажите `--date`.

```bash
docker compose -f docker/compose.yaml run --rm cpu --input "input/Мои замеры.csv"
docker compose -f docker/compose.yaml run --rm cpu --input "input/Мои замеры.csv" --section road_001 --date 2026-07-14
docker compose -f docker/compose.yaml run --rm cpu --area 500 --fatigue 20 --longitudinal 40 --transverse 15
```

## Результат

Каждый успешный запуск заменяет `out/forecast.csv`. Одна строка соответствует одному классу за один осмотр. В CSV сохраняются будущие размеры без округления. Для сетки единица измерения — м², для продольных и поперечных трещин — м. Если входные даты отсутствуют, поле `date` остаётся пустым.

```csv
section_id,date,kind,forecast_1y,forecast_2y
```

Для обработки всех примеров запустите

```bash
docker compose -f docker/compose.yaml run --rm cpu --input resources/examples.csv
```

Получится один файл на 142 строки данных для 125 осмотров. Для одного осмотра консоль дополнительно показывает текущие и будущие размеры. Чтобы подключить другие каталоги, задайте абсолютные пути в `DEFFECTS_INPUT_DIR` и `DEFFECTS_OUTPUT_DIR`.

## NVIDIA GPU

Для GPU нужен компьютер x86-64 с совместимым драйвером NVIDIA. На Windows включите [WSL 2 в Docker Desktop](https://docs.docker.com/desktop/features/gpu/). На Linux настройте [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html).

```bash
docker build -f docker/Dockerfile --build-arg DEVICE=cuda -t tabpfn-deffects:1.0.0-cu126 .
docker compose -f docker/compose.yaml run --rm gpu --input resources/examples.csv --section 18-3003
docker compose -f docker/compose.yaml run --rm gpu
```

Сервис `gpu` запрашивает одну карту и использует PyTorch с CUDA 12.6. Если карта недоступна, запуск завершится ошибкой. Для CPU доступен отдельный образ под x86-64 и ARM64.

## Запуск через Bash

Скрипт `run.sh` запускает тот же Compose с правами текущего пользователя и создаёт каталоги при необходимости. Он также принимает внешний файл через `--input` и поддерживает прежний путь `input.csv` в корне, если нет `input/input.csv`.

```bash
./run.sh
./run.sh --input "/путь/к/осмотрам.csv"
./run.sh --input resources/examples.csv --section 06-8156 --date 2003-02-18
./run.sh --device cuda --input resources/examples.csv --section 18-3003
```

## Как устроен прогноз

Классы одной секции на одну дату выводятся вместе. Для каждого класса запрос содержит два признака — его размер, делённый на площадь полосы, и код класса. Прогноз по каждому сроку строится от исходного осмотра. Размеры других классов той же секции в признаки не входят.

- `resources/context.csv` — фиксированные пары ручных осмотров [LTPP](https://data.transportation.gov/Roadways-and-Bridges/Long-Term-Pavement-Performance-LTPP-/mmv8-jgga) США и Канады. Положительные размеры на обе даты, без зарегистрированных работ и флагов A/B/C. Окна 331–365 и 640–820 дней. После двустороннего фильтра 1,5 × IQR по изменению плотности внутри класса и срока осталось 323 и 1 073 пары.
- `true_value` — фактическое изменение размера (повторный замер минус `deffect_area`). В `fit` поступают плотность, код класса и известное изменение плотности. Медиану прогноза умножаем на площадь полосы и прибавляем к текущему размеру. Веса фиксированы.
- `resources/examples.csv` — 142 замера без будущих значений, 125 осмотров на 107 секциях. Один исходный замер из 143 исключённых пар повторялся для обоих сроков и сохранён один раз.
- Проект примера `18-3003` отсутствует в контексте. У 11 пар тот же замер есть в контексте другого срока. Примеры выбраны по исходу и служат только для демонстрации.

В проекте используется библиотека `tabpfn==10.3.0` с [весами v2.0](https://huggingface.co/Prior-Labs/TabPFN-v2-reg/blob/main/tabpfn-v2-regressor-v2_default.ckpt). Условия распространения приведены в [лицензии Prior Labs](resources/LICENSE-TabPFN.txt).
