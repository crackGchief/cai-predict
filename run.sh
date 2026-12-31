#!/usr/bin/env bash
# Built with PriorLabs-TabPFN
set -euo pipefail

project=$(cd -- "$(dirname -- "$0")" && pwd)
compose=(docker compose -f "$project/docker/compose.yaml")
service=cpu
args=()
input=""
default_input=true

while (( $# )); do
    case "$1" in
        --device|--device=*)
            if [[ "$1" == --device ]]; then
                shift
                device=${1:-}
            else
                device=${1#--device=}
            fi
            case "$device" in
                cpu) service=cpu ;;
                cuda) service=gpu ;;
                *) echo "Укажите --device cpu или --device cuda." >&2; exit 2 ;;
            esac
            ;;
        --input|--input=*)
            if [[ -n "$input" ]]; then
                echo "Укажите только один файл через --input." >&2
                exit 2
            fi
            if [[ "$1" == --input ]]; then
                shift
                input=${1:-}
            else
                input=${1#--input=}
            fi
            if [[ -z "$input" ]]; then
                echo "Укажите путь к CSV после --input." >&2
                exit 2
            fi
            ;;
        --example|--example=*|--area|--area=*|-h|--help)
            default_input=false
            args+=("$1")
            ;;
        *) args+=("$1") ;;
    esac
    shift
done

# Внешние CSV передаём через stdin, чтобы не подключать их родительские каталоги.
if [[ -z "$input" && "$default_input" == true ]]; then
    input="${DEFFECTS_INPUT_DIR:-$project/input}/input.csv"
    if [[ ! -f "$input" && -z "${DEFFECTS_INPUT_DIR:-}" && -f "$project/input.csv" ]]; then
        input="$project/input.csv"
    fi
fi
if [[ -n "$input" ]]; then
    if [[ "$input" != - ]]; then
        if [[ ! -f "$input" || ! -r "$input" ]]; then
            printf 'Не удаётся прочитать %s. Пример запуска с данными LTPP\n' "$input" >&2
            echo './run.sh --input resources/examples.csv --section 18-3003' >&2
            exit 2
        fi
        exec <"$input"
    fi
    args+=(--input -)
else
    exec </dev/null
fi

export DEFFECTS_UID DEFFECTS_GID DEFFECTS_INPUT_DIR DEFFECTS_OUTPUT_DIR
DEFFECTS_UID=$(id -u)
DEFFECTS_GID=$(id -g)
image=$("${compose[@]}" config --images "$service")
if ! docker image inspect "$image" >/dev/null; then
    printf 'Проверьте доступ к Docker. Для сборки образа выполните из корня проекта\n' >&2
    if [[ "$service" == gpu ]]; then
        printf 'docker build -f docker/Dockerfile --build-arg DEVICE=cuda -t %s .\n' "$image" >&2
    else
        printf 'docker build -f docker/Dockerfile -t %s .\n' "$image" >&2
    fi
    exit 1
fi

mkdir -p "${DEFFECTS_INPUT_DIR:-$project/input}" "${DEFFECTS_OUTPUT_DIR:-$project/out}"
DEFFECTS_INPUT_DIR=$(cd -- "${DEFFECTS_INPUT_DIR:-$project/input}" && pwd)
DEFFECTS_OUTPUT_DIR=$(cd -- "${DEFFECTS_OUTPUT_DIR:-$project/out}" && pwd)
exec "${compose[@]}" run --rm -T --no-deps --pull never "$service" ${args[@]+"${args[@]}"}
