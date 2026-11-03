#!/usr/bin/env bash
# Script chay kiem thu va an danh CV tren Linux / Ubuntu Server VM
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODULE_ROOT="$(dirname "$SCRIPT_DIR")"
REPOSITORY_ROOT="$(cd "${MODULE_ROOT}/../.." && pwd)"
RUNTIME_ROOT="${CV_ANONYMIZER_RUNTIME_DIR:-${REPOSITORY_ROOT}/data/private}"
INPUT_DIR="${RUNTIME_ROOT}/cv/raw"
OUTPUT_DIR="${RUNTIME_ROOT}/cv/anonymized"
REVIEW_DIR="${RUNTIME_ROOT}/cv/reviews"
MAPPING_FILE="${RUNTIME_ROOT}/cv/audit/anonymize-mapping.csv"
VENV_DIR="${MODULE_ROOT}/.venv"

mkdir -p "$OUTPUT_DIR" "$REVIEW_DIR" "$(dirname "$MAPPING_FILE")"
export CV_ANONYMIZER_RUNTIME_DIR="$RUNTIME_ROOT"

# Tu dong kiem tra va khoi tao moi truong ao neu chua co
if [ ! -d "$VENV_DIR" ]; then
    echo "=== Khoi tao moi truong ao (.venv) lan dau ==="
    python3 -m venv "$VENV_DIR"
    "$VENV_DIR/bin/pip" install --upgrade pip
    "$VENV_DIR/bin/pip" install -r "${MODULE_ROOT}/requirements.txt"
    "$VENV_DIR/bin/pip" install -e "${MODULE_ROOT}"
    echo "=== Cai dat moi truong hoan tat! ==="
fi

PYTHON_BIN="$VENV_DIR/bin/python"

# Kiem tra file dau vao
shopt -s nullglob
files=("$INPUT_DIR"/*.pdf "$INPUT_DIR"/*.docx "$INPUT_DIR"/*.png "$INPUT_DIR"/*.txt)
shopt -u nullglob

if [ ${#files[@]} -eq 0 ]; then
    echo "CHUA CO FILE: Vui long dat cac file CV can test vao thu muc: $INPUT_DIR"
    exit 1
fi

echo "=== 1. Dang che du lieu va xuat file PDF da an danh ==="
"$PYTHON_BIN" -m cv_privacy_processor.cli anonymize-all

echo "=== 2. Dang tao file bao cao review bao mat ==="
for file in "${files[@]}"; do
    if [ -f "$file" ]; then
        "$PYTHON_BIN" -m cv_privacy_processor.cli review --input "$file" --output "$REVIEW_DIR"
    fi
done

echo ""
echo "=== HOAN TAT! ==="
echo "- File PDF da an danh nam tai: $OUTPUT_DIR"
echo "- File review nam tai: $REVIEW_DIR"
echo "- Bang mapping file nam tai: ${MAPPING_FILE}"
