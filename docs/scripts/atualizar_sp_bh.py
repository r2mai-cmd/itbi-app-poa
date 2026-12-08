#!/usr/bin/env python3
"""Publica SP a partir do CSV já validado no clone e valida BH sem sobrescrever sua base."""
import csv
import io
import sys
from atualizar_outras_cidades import (
    DATA, decode_csv, get, parse_date, validate_rows, write_atomic
)

CLONE_SP_URL = "https://raw.githubusercontent.com/r2mai-cmd/Itbidata-clone-tester/main/docs/data/itbi-sp-2026.csv"

def read_semicolon_csv(text):
    return list(csv.reader(io.StringIO(text), delimiter=";", quotechar='"'))

def row_latest_date(row):
    parsed = [parse_date(value) for value in row[:2]]
    parsed = [value for value in parsed if value is not None]
    return max(parsed) if parsed else None

def update_sp_from_validated_clone():
    old_path = DATA / "itbi-sp-2026.csv"
    old_rows = read_semicolon_csv(decode_csv(old_path.read_bytes()))
    new_rows = read_semicolon_csv(decode_csv(get(CLONE_SP_URL)))
    if not new_rows or max(len(row) for row in new_rows) < 18:
        raise RuntimeError("O CSV de São Paulo do clone veio vazio ou fora do layout de 18 colunas")

    # Mantém todo o histórico anterior a 2025 que existe somente na produção.
    legacy = []
    for row in old_rows:
        latest = row_latest_date(row)
        if latest is None or latest.year < 2025:
            legacy.append(row)

    merged, seen = [], set()
    for row in legacy + new_rows:
        if not row or not any(str(value).strip() for value in row):
            continue
        normalized = tuple(str(value or "").strip() for value in row)
        if normalized not in seen:
            seen.add(normalized)
            merged.append(list(normalized))

    latest, count = validate_rows(merged, "São Paulo consolidado", min_rows=1000)
    if latest.year != 2026:
        raise RuntimeError(f"São Paulo: data mais recente inesperada: {latest}; registros consolidados: {count}")
    write_atomic(old_path, merged)
    print(f"São Paulo: {count} registros; histórico anterior a 2025 preservado; data mais recente {latest}")

def validate_bh_production():
    path = DATA / "itbi-bh-2026.csv"
    rows = read_semicolon_csv(decode_csv(path.read_bytes()))
    latest, count = validate_rows(rows, "Belo Horizonte em produção")
    if latest.year != 2026 or latest.month < 10:
        raise RuntimeError(f"BH ainda não está consolidado até outubro: {latest}")
    print(f"Belo Horizonte: {count} registros já publicados; data mais recente {latest}; sem sobrescrever o CSV")

def main():
    failures = []
    for city, task in (("São Paulo", update_sp_from_validated_clone),
                       ("Belo Horizonte", validate_bh_production)):
        try:
            task()
        except Exception as exc:
            failures.append((city, str(exc)))
            print(f"::error::{city}: {exc}", file=sys.stderr)
    if failures:
        raise RuntimeError("; ".join(f"{city}: {reason}" for city, reason in failures))

if __name__ == "__main__":
    main()
