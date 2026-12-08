#!/usr/bin/env python3
"""Publica SP a partir do CSV já validado no clone e valida BH sem sobrescrever sua base."""
import csv
import sys
from pathlib import Path
from atualizar_outras_cidades import (
    DATA, decode_csv, get, parse_date, rows_from_csv, validate_rows, write_atomic
)

CLONE_SP_URL = "https://raw.githubusercontent.com/r2mai-cmd/Itbidata-clone-tester/main/docs/data/itbi-sp-2026.csv"

def row_latest_date(row):
    parsed = [parse_date(value) for value in row[:2]]
    parsed = [value for value in parsed if value is not None]
    return max(parsed) if parsed else None

def update_sp_from_validated_clone():
    # Mantém o histórico anterior a 2025 que existe somente na produção.
    old_path = DATA / "itbi-sp-2026.csv"
    old_rows = rows_from_csv(decode_csv(old_path.read_bytes()))
    new_rows = rows_from_csv(decode_csv(get(CLONE_SP_URL)))
    if not new_rows:
        raise RuntimeError("O CSV de São Paulo do clone veio vazio")

    legacy = []
    for row in old_rows:
        latest = row_latest_date(row)
        if latest is None or latest.year < 2025:
            legacy.append(row)

    merged = []
    seen = set()
    for row in legacy + new_rows:
        if not row or not any(str(value).strip() for value in row):
            continue
        normalized = tuple(str(value or "").strip() for value in row)
        if normalized not in seen:
            seen.add(normalized)
            merged.append(list(normalized))

    latest, count = validate_rows(merged, "São Paulo consolidado", min_rows=1000)
    if latest.year != 2026:
        raise RuntimeError(f"São Paulo: data mais recente inesperada: {latest}")
    write_atomic(old_path, merged)
    print(f"São Paulo: {count} registros; histórico anterior a 2025 preservado; data mais recente {latest}")

def validate_bh_production():
    path = DATA / "itbi-bh-2026.csv"
    rows = rows_from_csv(decode_csv(path.read_bytes()))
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
