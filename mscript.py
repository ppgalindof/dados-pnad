"""Atualiza a bronze, a silver por UF e a gold por município da PNAD Contínua."""

import argparse
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--periodo", help="Trimestre AAAA0T. Padrão: último publicado.")
    parser.add_argument("--ano-renda", help="Ano da renda. Padrão: seleção automática da bronze.")
    parser.add_argument("--somente-gold", action="store_true", help="Usa a silver já publicada.")
    parser.add_argument("--referencia-local", action="store_true",
                        help="Usa os pesos municipais de 2026 incluídos no projeto.")
    args = parser.parse_args()

    scripts = Path(__file__).resolve().parent / "scripts"
    gold = [sys.executable, str(scripts / "gerar_pnadc_gold.py")]
    if args.referencia_local:
        gold.append("--referencia-local")
    if args.somente_gold:
        if args.periodo or args.ano_renda:
            parser.error("--periodo e --ano-renda se aplicam somente à extração bronze.")
        return subprocess.run(gold).returncode
    bronze = [sys.executable, str(scripts / "extrair_populacao_pnadc.py")]
    if args.periodo is not None:
        bronze.extend(["--periodo", args.periodo])
    if args.ano_renda is not None:
        bronze.extend(["--ano-renda", args.ano_renda])

    resultado = subprocess.run(bronze)
    if resultado.returncode != 0:
        return resultado.returncode
    resultado = subprocess.run([sys.executable, str(scripts / "tratar_pnadc_silver.py")])
    if resultado.returncode != 0:
        return resultado.returncode
    return subprocess.run(gold).returncode


if __name__ == "__main__":
    sys.exit(main())
