#!/usr/bin/env python3
"""Publica SP a partir do CSV validado no clone e valida BH sem sobrescrever sua base."""
import csv
import io
import sys
from datetime import datetime
from atualizar_outras_cidades import (
    DATA, decode_csv, get, validate_rows, write_atomic
)

CLONE_SP_URL = "https://raw.githubusercontent.com/r2mai-cmd/Itbidata-clone-tester/main/docs/data/itbi-sp-2026.csv?v=20261208-3"

def read_semicolon_csv(text):
    return list(csv.reader(io.StringIO(text), delimiter=";", quotechar='"'))

def row_latest_date(row):
    parsed = []
    for value in row[:2]:
        value = str(value or "").strip()[:19]
        for fmt in ("%d/%m/%Y", "%Y/%m/%d %H:%M:%S", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S"):
            try:
                parsed.append(datetime.strptime(value[:len(datetime.now().strftime(fmt))], fmt).date())
                break
            except ValueError:
                continue
    return max(parsed) if parsed else None

def update_sp_from_validated_clone():
    old_path = DATA / "itbi-sp-2026.csv"
    old_rows = read_semicolon_csv(decode_csv(old_path.read_bytes()))
    new_rows = read_semicolon_csv(decode_csv(get(CLONE_SP_URL)))
    if not new_rows or max(len(row) for row in new_rows) < 18:
        raise RuntimeError("O CSV de São Paulo do clone veio vazio ou fora do layout de 18 colunas")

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

    dates = [row_latest_date(row) for row in new_rows]
    dates = [value for value in dates if value is not None]
    if len(merged) < 1000 or not dates:
        raise RuntimeError(f"São Paulo: base consolidada inválida ({len(merged)} linhas; datas válidas: {len(dates)})")
    latest = max(dates)
    if latest.year != 2026 or latest.month < 11:
        raise RuntimeError(f"São Paulo: data mais recente inesperada: {latest}; registros consolidados: {len(merged)}")
    write_atomic(old_path, merged)
    print(f"São Paulo: {len(merged)} registros; histórico anterior a 2025 preservado; data mais recente {latest}")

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
