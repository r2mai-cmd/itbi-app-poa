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


def rebuild_sp_statistics():
    """Rebuild complete-month SP dashboard aggregates while preserving prior history."""
    import csv
    import json
    import re
    from collections import defaultdict
    from datetime import datetime

    csv_path = DATA / "itbi-sp-2026.csv"
    json_path = DATA / "estatisticas-sao-paulo.json"
    with json_path.open("r", encoding="utf-8") as stream:
        previous = json.load(stream)

    groups = defaultdict(lambda: {
        "ano": 2026, "mes": 0, "bairro": "", "transacoes": 0,
        "soma_valor": 0.0, "soma_area": 0.0, "qtd_area": 0,
        "faixas_metragem": {"0-50": 0, "50-100": 0, "100-200": 0, "200-500": 0, "500+": 0}
    })
    month_counts = defaultdict(int)

    def number(value):
        text = str(value or "").strip().replace(" ", "")
        if "," in text and "." in text:
            text = text.replace(".", "").replace(",", ".") if text.rfind(",") > text.rfind(".") else text.replace(",", "")
        elif "," in text:
            text = text.replace(",", ".")
        try:
            return float(text)
        except ValueError:
            return None

    with csv_path.open("r", encoding="utf-8-sig", errors="replace", newline="") as stream:
        reader = csv.reader(stream, delimiter=";", quotechar='"')
        for row in reader:
            if len(row) < 18:
                continue
            payment_date = None
            for candidate in (row[1], row[0]):
                try:
                    payment_date = datetime.strptime(str(candidate).strip()[:10], "%d/%m/%Y").date()
                    break
                except ValueError:
                    continue
            if payment_date is None or payment_date.year != 2026 or payment_date.month not in (9, 10):
                continue

            value, area = number(row[2]), number(row[13])
            if value is None or area is None or value < 30000 or area < 20:
                continue
            if re.search(r"BOX|GARAGEM|VAGA|ESTACIONAMENTO|ESTAC", (row[4] or "") + " " + (row[8] or ""), re.I):
                continue
            price_per_m2 = value / area
            if not 1200 <= price_per_m2 <= 35000:
                continue

            neighborhood = re.sub(r"\s+", " ", str(row[9] or "").replace("\u00a0", " ").strip()).upper() or "NÃO INFORMADO"
            key = (payment_date.month, neighborhood)
            item = groups[key]
            item["mes"] = payment_date.month
            item["bairro"] = neighborhood
            item["transacoes"] += 1
            item["soma_valor"] += value
            item["soma_area"] += area
            item["qtd_area"] += 1
            if area < 50:
                item["faixas_metragem"]["0-50"] += 1
            elif area < 100:
                item["faixas_metragem"]["50-100"] += 1
            elif area < 200:
                item["faixas_metragem"]["100-200"] += 1
            elif area < 500:
                item["faixas_metragem"]["200-500"] += 1
            else:
                item["faixas_metragem"]["500+"] += 1
            month_counts[payment_date.month] += 1

    if month_counts[9] < 1000 or month_counts[10] < 1000:
        raise RuntimeError(f"São Paulo: estatísticas incompletas para setembro/outubro: {dict(month_counts)}")

    new_months = []
    for item in groups.values():
        n = item["transacoes"]
        area_sum = item["soma_area"]
        value_sum = item["soma_valor"]
        item["soma_valor"] = round(value_sum, 2)
        item["soma_area"] = round(area_sum, 2)
        item["ticket_medio"] = round(value_sum / n, 2) if n else 0
        item["m2_medio"] = round(value_sum / area_sum, 2) if area_sum else 0
        item["area_media"] = round(area_sum / item["qtd_area"], 1) if item["qtd_area"] else 0
        new_months.append(item)

    history = [item for item in previous.get("historico_mensal", [])
               if not (int(item.get("ano", 0)) == 2026 and int(item.get("mes", 0)) in (9, 10))]
    history.extend(new_months)
    history.sort(key=lambda item: (int(item["ano"]), int(item["mes"]), str(item["bairro"])))
    neighborhoods = sorted(set(previous.get("bairros", [])) | {item["bairro"] for item in new_months})
    output = dict(previous)
    output["bairros"] = neighborhoods
    output["anos_disponiveis"] = sorted(set(previous.get("anos_disponiveis", [])) | {2026})
    output["historico_mensal"] = history

    temporary = json_path.with_suffix(".json.tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(output, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    temporary.replace(json_path)
    print(f"São Paulo: estatísticas atualizadas até 10/2026; setembro={month_counts[9]:,} registros; outubro={month_counts[10]:,} registros; {len(new_months)} grupos bairro/mês.")

def main():
    failures = []
    for city, task in (("São Paulo", lambda: (update_sp_from_validated_clone(), rebuild_sp_statistics())),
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
