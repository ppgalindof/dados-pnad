"""Reconta pessoas nos microdados anuais e confere bronze, silver e gold."""

import argparse
import csv
from collections import Counter
from contextlib import ExitStack
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

if __package__:
    from .extrair_populacao_pnadc import PASTA_PADRAO, SIGLAS
    from .perfil_pnadc import CAMPOS_RENDA, ler_layout
    from .tratar_pnadc_silver import cabecalhos_renda
else:
    from extrair_populacao_pnadc import PASTA_PADRAO, SIGLAS
    from perfil_pnadc import CAMPOS_RENDA, ler_layout
    from tratar_pnadc_silver import cabecalhos_renda


# Limites inclusivos em reais derivados das médias documentadas no README.
# Esta conferência usa comparação direta e soma decimal dos pesos.
LIMITES = [(Decimal(x), c) for x, c in (
    ("1912.92", "de"), ("3587.59", "c2"), ("6200.80", "c1"),
    ("10755.45", "b2"), ("20983.72", "b1"), ("Infinity", "a"))]


def ler_csv(arquivo):
    with arquivo.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";", strict=True))


def conferir(bronze, silver, gold, microdados, layout):
    br, si, go = (ler_csv(p) for p in (bronze, silver, gold))
    for base in (br, si):
        if len(base) != 27 or {l["codigo_uf"] for l in base} != set(SIGLAS):
            raise ValueError("Cobertura estadual inválida.")
    (ano, visita, fonte), = {(l["ano_renda"], l["visita_renda"], l["fonte_renda"]) for l in br}
    campos = ler_layout(layout.read_bytes(), CAMPOS_RENDA)
    pesos, trimestres = Counter(), set()
    registros = 0
    with ExitStack() as arquivos:
        if microdados.suffix.lower() == ".zip":
            if microdados.name != fonte.rsplit("/", 1)[1]:
                raise ValueError("A revisão do ZIP diverge da fonte da bronze.")
            pacote = arquivos.enter_context(ZipFile(microdados))
            nome, = [n for n in pacote.namelist()
                     if Path(n).name.lower() == f"pnadc_{ano}_visita{visita}.txt"]
            pessoas = arquivos.enter_context(pacote.open(nome))
        else:
            pessoas = arquivos.enter_context(microdados.open("rb"))
        for linha in pessoas:
            ref, tri, uf, peso, condicao, renda = [linha[c].strip().decode("ascii") for c in campos]
            if ref != ano or uf not in SIGLAS or tri not in ("1", "2", "3", "4"):
                raise ValueError("Referência inválida nos microdados da conferência.")
            trimestres.add((uf, tri))
            condicao, peso = int(condicao), Decimal(peso)
            if not 1 <= condicao <= 19 or not peso.is_finite() or peso <= 0:
                raise ValueError("Peso ou condição de moradia inválidos.")
            if condicao >= 17:
                coluna = "renda_fora_do_universo"
            elif not renda:
                coluna = "renda_sem_informacao"
            else:
                valor = Decimal(renda)
                if valor < 0 or valor != valor.quantize(Decimal("0.01")):
                    raise ValueError("Renda fora da precisão esperada no arquivo anual.")
                coluna = "renda_total_" + next(c for limite, c in LIMITES if valor <= limite)
            pesos[uf, coluna] += peso
            registros += 1
    if len(trimestres) != 27 * 4:
        raise ValueError("Faltam trimestres nos microdados.")
    rotulos = cabecalhos_renda()
    cobertura = ("renda_sem_informacao", "renda_fora_do_universo")
    anual, classificada = "populacao_anual_renda", "pessoas_com_renda_classificada"
    agrupado, codigos = Counter(), set()
    for linha in si + go:
        contagens = {c: int(linha[c]) for c in (*rotulos, *cobertura, anual, classificada)}
        if (linha["ano_renda"] != ano or min(contagens.values()) < 0
                or sum(contagens[c] for c in rotulos) != contagens[classificada]
                or sum(contagens[c] for c in (*rotulos, *cobertura)) != contagens[anual]):
            raise ValueError(f"Subtotais ou ano de renda divergentes em {linha['codigo_uf']}.")
        if "codigo_municipio" in linha:
            codigo = linha["codigo_municipio"]
            if codigo in codigos or codigo[:2] != linha["codigo_uf"]:
                raise ValueError(f"Código municipal inválido ou repetido: {codigo}.")
            codigos.add(codigo)
            for c, n in contagens.items():
                agrupado[linha["codigo_uf"], c] += n
    bronze_uf = {l["codigo_uf"]: l for l in br}
    for linha in si:
        uf = linha["codigo_uf"]
        for c, chave in {**rotulos, **{c: c for c in cobertura}}.items():
            valor = round(pesos[uf, chave])
            if valor != int(bronze_uf[uf][chave]) or valor != int(linha[c]):
                raise ValueError(f"Microdados, bronze e silver divergem em {uf}/{chave}.")
        for c in (*rotulos, *cobertura, anual, classificada):
            if agrupado[uf, c] != int(linha[c]):
                raise ValueError(f"Gold e silver divergem em {uf}/{c}.")
    print(f"{registros} registros, {len(trimestres)} pares UF/trimestre, "
          f"{len(si)} UFs e {len(codigos)} localidades conferidos.")
    for c in (*rotulos, *cobertura, classificada, anual):
        print(f"{c}: {sum(int(l[c]) for l in si)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for nome, arquivo in (("bronze", "bronze/pnadc_por_uf.csv"), ("silver", "silver/pnadc_por_uf.csv"),
                          ("gold", "gold/pnadc_por_municipio.csv")):
        parser.add_argument("--" + nome, type=Path, default=PASTA_PADRAO / arquivo)
    parser.add_argument("--microdados", required=True, type=Path, help="ZIP oficial ou TXT extraído dele.")
    parser.add_argument("--layout", required=True, type=Path, help="Input SAS do mesmo ano e visita.")
    conferir(**vars(parser.parse_args()))
