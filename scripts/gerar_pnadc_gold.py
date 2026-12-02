"""Distribui as estimativas estaduais da silver pelos municípios de cada UF."""

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlencode

if __package__:
    from .extrair_populacao_pnadc import PASTA_PADRAO, SIGLAS, consultar, gravar
    from .tratar_pnadc_silver import CONJUGES, ESCOLA, NOMES, cabecalhos_renda
else:
    from extrair_populacao_pnadc import PASTA_PADRAO, SIGLAS, consultar, gravar
    from tratar_pnadc_silver import CONJUGES, ESCOLA, NOMES, cabecalhos_renda


REFERENCIA = PASTA_PADRAO / "referencia" / "populacao_municipal_2026.json"
TABELA = "https://servicodados.ibge.gov.br/api/v3/agregados/6579"
CHAVES = ("codigo_uf", "sigla_uf", "nome_uf", "ano_renda")
ANUAL = "populacao_anual_renda"
CLASSIFICADA = "pessoas_com_renda_classificada"
COBERTURA = ("renda_sem_informacao", "renda_fora_do_universo")


def carregar_referencia(local):
    with REFERENCIA.open(encoding="utf-8") as arquivo:
        copia = json.load(arquivo)
    if local:
        return copia
    try:
        ano = max(int(p["id"]) for p in consultar(f"{TABELA}/periodos"))
        if ano < copia["ano"]:
            return copia
        filtros = urlencode({"localidades": "N3[all]|N6[all]"})
        url = f"{TABELA}/periodos/{ano}/variaveis/9324?{filtros}"
        indicador, = consultar(url)
    except OSError as erro:
        print(f"SIDRA indisponível ({erro}). Usando referência IBGE local de {copia['ano']}.",
              file=sys.stderr)
        return copia
    if str(indicador["id"]) != "9324" or indicador["unidade"].casefold() != "pessoas":
        raise ValueError("Indicador ou unidade inesperada na tabela 6579.")
    resultado, = indicador["resultados"]
    totais, municipios = {}, []
    for item in resultado["series"]:
        localidade = item["localidade"]
        codigo = str(localidade["id"])
        nivel = localidade["nivel"]["id"]
        pessoas = int(item["serie"][str(ano)])
        if nivel == "N3" and codigo not in totais:
            totais[codigo] = pessoas
        elif nivel == "N6":
            nome = re.sub(r" - [A-Z]{2}$| \([A-Z]{2}\)$", "", localidade["nome"])
            municipios.append((codigo, nome, pessoas))
        else:
            raise ValueError(f"Localidade inesperada ou duplicada: {nivel}/{codigo}.")
    return {"ano": ano, "fonte": url, "totais_uf": totais, "municipios": municipios}


def municipios_por_uf(referencia):
    grupos = {uf: [] for uf in SIGLAS}
    vistos = set()
    for codigo, nome, pessoas in referencia["municipios"]:
        uf = codigo[:2]
        if (not re.fullmatch(r"[0-9]{7}", codigo) or uf not in grupos or codigo in vistos
                or not nome.strip() or not isinstance(pessoas, int) or pessoas <= 0):
            raise ValueError(f"Registro municipal inválido ou duplicado: {codigo}.")
        grupos[uf].append((codigo, nome, pessoas))
        vistos.add(codigo)
    if set(referencia["totais_uf"]) != set(grupos):
        raise ValueError("A referência municipal precisa cobrir as 27 UFs.")
    if referencia["ano"] == 2026 and len(vistos) != 5571:
        raise ValueError("A referência de 2026 precisa cobrir as 5.571 localidades.")
    for uf, grupo in grupos.items():
        if not grupo or sum(p for _, _, p in grupo) != referencia["totais_uf"][uf]:
            raise ValueError(f"A soma municipal diverge da referência do IBGE em {SIGLAS[uf]}.")
        grupo.sort()
    return grupos


def repartir(total, pesos):
    """Método dos maiores restos com desempate pela ordem dos municípios."""
    if total == 0:
        return [0] * len(pesos)
    denominador = sum(pesos)
    parcelas, restos = [], []
    for peso in pesos:
        parcela, resto = divmod(total * peso, denominador)
        parcelas.append(parcela)
        restos.append(resto)
    faltam = total - sum(parcelas)
    for i in sorted(range(len(pesos)), key=restos.__getitem__, reverse=True)[:faltam]:
        parcelas[i] += 1
    return parcelas


def repartir_grupo(origem, campos, pesos):
    """Fecha tanto as categorias estaduais como o total municipal do grupo."""
    saldos = repartir(sum(origem[c] for c in campos), pesos)
    parcelas = {}
    # Deixa a categoria mais numerosa absorver os resíduos de arredondamento.
    for campo in sorted(campos, key=origem.__getitem__):
        parcelas[campo] = repartir(origem[campo], saldos)
        saldos = [s - p for s, p in zip(saldos, parcelas[campo])]
    return parcelas


def extrapolar(entrada, referencia):
    grupos = municipios_por_uf(referencia)
    linhas = []
    vistos, anos = set(), set()
    with entrada.open(encoding="utf-8-sig", newline="") as arquivo:
        leitor = csv.DictReader(arquivo, delimiter=";", strict=True)
        colunas = leitor.fieldnames or []
        idades = [c for c in colunas if re.fullmatch(r"de \d+ a \d+ anos", c)]
        faixas = list(cabecalhos_renda())
        # Aceita uma silver anterior de seis faixas com os mesmos cortes em reais.
        antigos = {c.split(" - ", 1)[1]: c for c in faixas}
        colunas = [antigos.get(c, c) for c in colunas]
        leitor.fieldnames = colunas
        if not set(faixas).issubset(colunas):
            raise ValueError("A gold requer as seis faixas de renda domiciliar total. "
                             "Atualize a bronze e a silver com mscript.py.")
        conceito = "renda domiciliar total (aproximação ABEP 2026)"
        campos = ("populacao_total", ANUAL, CLASSIFICADA, *faixas, *COBERTURA, *ESCOLA, *idades)
        tem_convivencia = "ano_convivencia_pnadc" in colunas
        chaves = (*CHAVES, "ano_convivencia_pnadc") if tem_convivencia else CHAVES
        if tem_convivencia:
            campos = (*campos, *CONJUGES)
        if (not idades or set(colunas) != set((*chaves, *campos))
                or len(colunas) != len(set(colunas))):
            raise ValueError("Cabeçalho da silver incompleto, duplicado ou inesperado.")
        for registro in leitor:
            uf = registro["codigo_uf"]
            if (uf in vistos or uf not in grupos or SIGLAS[uf] != registro["sigla_uf"]
                    or NOMES[SIGLAS[uf]] != registro["nome_uf"]):
                raise ValueError(f"UF inválida ou repetida na silver: {uf}.")
            if (None in registro or not re.fullmatch(r"[0-9]{4}", registro["ano_renda"] or "")
                    or any(not re.fullmatch(r"[0-9]+", registro[c] or "") for c in campos)):
                raise ValueError(f"Campos inválidos na silver de {SIGLAS[uf]}.")
            vistos.add(uf)
            anos.add(registro["ano_renda"])
            origem = {c: int(registro[c]) for c in campos}
            if (origem[CLASSIFICADA] != sum(origem[c] for c in faixas)
                    or origem[ANUAL] != origem[CLASSIFICADA] + sum(origem[c] for c in COBERTURA)):
                raise ValueError(f"Subtotais de renda inconsistentes na silver de {SIGLAS[uf]}.")
            municipios = grupos[uf]
            pesos = [p for _, _, p in municipios]
            parcelas = {"populacao_total": repartir(origem["populacao_total"], pesos)}
            for grupo in (idades, ESCOLA, (*faixas, *COBERTURA)):
                parcelas.update(repartir_grupo(origem, grupo, pesos))
            if tem_convivencia:
                if registro["ano_convivencia_pnadc"] != registro["ano_renda"]:
                    raise ValueError(f"Anos de convivência e renda divergentes em {uf}.")
                demais = origem[ANUAL] - sum(origem[c] for c in CONJUGES)
                if demais < 0:
                    raise ValueError(f"Contagem de cônjuges acima da população anual em {uf}.")
                grupo_convivencia = {c: origem[c] for c in CONJUGES}
                grupo_convivencia["demais_moradores"] = demais
                distribuicao = repartir_grupo(grupo_convivencia, tuple(grupo_convivencia), pesos)
                parcelas.update((c, distribuicao[c]) for c in CONJUGES)
            for i, (codigo, nome, peso) in enumerate(municipios):
                linha = {c: registro[c] for c in chaves}
                linha.update(codigo_municipio=codigo, nome_municipio=nome,
                             ano_populacao_ibge=referencia["ano"], populacao_municipal_ibge=peso,
                             metodo_perfil="extrapolação proporcional da UF", conceito_renda=conceito,
                             fonte_pesos=referencia["fonte"])
                valores = {c: vetor[i] for c, vetor in parcelas.items()}
                valores[CLASSIFICADA] = sum(valores[c] for c in faixas)
                valores[ANUAL] = valores[CLASSIFICADA] + sum(valores[c] for c in COBERTURA)
                linha.update((c, valores[c]) for c in campos)
                linhas.append(linha)
    if vistos != set(SIGLAS) or len(anos) != 1:
        raise ValueError("A silver precisa cobrir as 27 UFs em um mesmo ano de renda.")
    return sorted(linhas, key=lambda linha: linha["codigo_municipio"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entrada", type=Path, default=PASTA_PADRAO / "silver" / "pnadc_por_uf.csv")
    parser.add_argument("--saida", type=Path, default=PASTA_PADRAO / "gold" / "pnadc_por_municipio.csv")
    parser.add_argument("--referencia-local", action="store_true",
                        help="Reproduz os pesos da publicação municipal de 2026 incluída no projeto.")
    args = parser.parse_args()
    try:
        if args.saida.resolve() in (args.entrada.resolve(), REFERENCIA.resolve()):
            raise ValueError("A saída deve ser distinta dos arquivos de entrada.")
        referencia = carregar_referencia(args.referencia_local)
        linhas = extrapolar(args.entrada, referencia)
        gravar(args.saida, linhas)
    except (OSError, csv.Error, ValueError, KeyError) as erro:
        parser.exit(1, f"Falha na geração da gold: {erro}\n")
    print(f"Gold publicada: {len(linhas)} localidades, pesos de {referencia['ano']}, "
          f"{linhas[0]['conceito_renda']}. Arquivo: {args.saida.resolve()}")


if __name__ == "__main__":
    main()
