#!/usr/bin/env bash
# Script chay kiem thu va an danh CV tren Linux / Ubuntu Server VM
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
INPUT_DIR="${PROJECT_ROOT}/private_inputs"
OUTPUT_DIR="${PROJECT_ROOT}/private_outputs"
REVIEW_DIR="${PROJECT_ROOT}/protected_reviews"
VENV_DIR="${PROJECT_ROOT}/.venv"

mkdir -p "$INPUT_DIR" "$OUTPUT_DIR" "$REVIEW_DIR"

# Tu dong kiem tra va khoi tao moi truong ao neu chua co
if [ ! -d "$VENV_DIR" ]; then
    echo "=== Khoi tao moi truong ao (.venv) lan dau ==="
    python3 -m venv "$VENV_DIR"
    "$VENV_DIR/bin/pip" install --upgrade pip
    "$VENV_DIR/bin/pip" install -r "${PROJECT_ROOT}/requirements.txt"
    "$VENV_DIR/bin/pip" install -e "${PROJECT_ROOT}"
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

echo "=== 1. Dang an danh toan bo CV trong thu muc $INPUT_DIR ==="
"$PYTHON_BIN" -m cv_privacy_processor.cli process --input "$INPUT_DIR" --output "$OUTPUT_DIR"

echo "=== 2. Dang tao file bao cao review bao mat ==="
for file in "${files[@]}"; do
    if [ -f "$file" ]; then
        "$PYTHON_BIN" -m cv_privacy_processor.cli review --input "$file" --output "$REVIEW_DIR"
    fi
done

echo ""
echo "=== HOAN TAT! ==="
echo "- CV da an danh nam tai: $OUTPUT_DIR"
echo "- File review nam tai: $REVIEW_DIR"
echo "- Bang mapping file nam tai: ${PROJECT_ROOT}/mapping.csv"
