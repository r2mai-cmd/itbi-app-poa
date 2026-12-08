#!/usr/bin/env python3
"""Atualiza exclusivamente as bases oficiais de ITBI de São Paulo e Belo Horizonte."""
import sys
from atualizar_outras_cidades import update_bh, update_sp

def main():
    failures = []
    for city, task in (("Belo Horizonte", update_bh), ("São Paulo", update_sp)):
        try:
            task()
        except Exception as exc:
            failures.append((city, str(exc)))
            print(f"::error::{city}: {exc}", file=sys.stderr)
    if failures:
        raise RuntimeError("; ".join(f"{city}: {reason}" for city, reason in failures))

if __name__ == "__main__":
    main()
