"""Publica a visão municipal de população, renda, idade e convivência conjugal."""

import csv
from collections import defaultdict

from gerar_pnadc_gold import PASTA_PADRAO, SIGLAS, gravar, repartir
from tratar_pnadc_silver import CONJUGES, TRIMESTRE, cabecalhos_renda


IDENTIFICACAO = ("codigo_municipio", "nome_municipio", "codigo_uf", "sigla_uf", "nome_uf")
FAIXAS_RENDA = {c: origem for c, origem in cabecalhos_renda().items()
                if origem in ("renda_total_b1", "renda_total_b2", "renda_total_c1", "renda_total_c2")}
FAIXAS_IDADE = ((15, 19), (20, 24), (25, 29), (30, 34), (35, 39))
SAIDA = PASTA_PADRAO.parent / "visões" / "populacao_total.csv"


def ler_csv(caminho):
    with caminho.open(encoding="utf-8-sig", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=";", strict=True))


def gerar_visao(bronze, gold):
    estados = {linha["codigo_uf"]: linha for linha in bronze}
    municipios = defaultdict(list)
    for linha in sorted(gold, key=lambda registro: registro["codigo_municipio"]):
        municipios[linha["codigo_uf"]].append(linha)

    if (len(bronze) != len(SIGLAS) or set(estados) != set(SIGLAS)
            or estados.keys() != municipios.keys()
            or len({linha["codigo_municipio"] for linha in gold}) != len(gold)):
        raise ValueError("Cobertura estadual ou códigos municipais inválidos.")

    colunas_conferidas = {"populacao_total": "populacao_total",
                          **FAIXAS_RENDA, **{c: c for c in CONJUGES}}
    visao = []
    for uf, grupo in sorted(municipios.items()):
        estado = estados[uf]
        ano = estado["ano_renda"]
        if any(linha["ano_renda"] != ano or linha["ano_convivencia_pnadc"] != ano
               for linha in grupo):
            raise ValueError(f"Anos de renda ou convivência divergentes na UF {uf}.")
        for coluna, origem in colunas_conferidas.items():
            if sum(int(linha[coluna]) for linha in grupo) != int(estado[origem]):
                raise ValueError(f"As bases divergem na UF {uf} para {coluna}.")

        idades = [0] * len(grupo)
        for inicio, fim in FAIXAS_IDADE:
            coluna = f"de {inicio} a {fim} anos"
            contagens = [int(linha[coluna]) for linha in grupo]
            total = sum(int(estado[f"idade_{idade:03d}"]) for idade in range(inicio, fim + 1))
            if sum(contagens) != total:
                raise ValueError(f"As bases divergem na UF {uf} para {coluna}.")
            if inicio < 18 or fim > 35:
                subtotal = sum(int(estado[f"idade_{idade:03d}"])
                               for idade in range(max(inicio, 18), min(fim, 35) + 1))
                contagens = repartir(subtotal, contagens)
            idades = [anterior + atual for anterior, atual in zip(idades, contagens)]

        for linha, idade in zip(grupo, idades):
            renda = {origem: int(linha[coluna]) for coluna, origem in FAIXAS_RENDA.items()}
            visao.append({
                **{c: linha[c] for c in IDENTIFICACAO},
                TRIMESTRE: estado[TRIMESTRE],
                "ano_renda": ano,
                "ano_convivencia_pnadc": linha["ano_convivencia_pnadc"],
                "populacao_total": int(linha["populacao_total"]),
                "populacao_faixa_b": renda["renda_total_b1"] + renda["renda_total_b2"],
                "populacao_faixa_c": renda["renda_total_c1"] + renda["renda_total_c2"],
                "populacao_18_a_35_anos": idade,
                **{c: int(linha[c]) for c in CONJUGES},
            })
    return visao


if __name__ == "__main__":
    try:
        bronze = ler_csv(PASTA_PADRAO / "bronze" / "pnadc_por_uf.csv")
        gold = ler_csv(PASTA_PADRAO / "gold" / "pnadc_por_municipio.csv")
        linhas = gerar_visao(bronze, gold)
        gravar(SAIDA, linhas)
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as erro:
        raise SystemExit(f"Falha na geração da visão de população: {erro}") from erro
    print(f"Visão publicada com {len(linhas)} localidades em {SAIDA}.")
