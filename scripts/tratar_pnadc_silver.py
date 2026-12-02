"""Trata a bronze consolidada da PNAD Contínua e publica um CSV silver por UF."""

import argparse
import csv
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

if __package__:
    from .extrair_populacao_pnadc import COLUNAS_ESCOLA, PASTA_PADRAO, SIGLAS, gravar
    from .perfil_pnadc import CLASSES_RENDA, CONVIVENCIA, CORTES_RENDA, RENDA
else:
    from extrair_populacao_pnadc import COLUNAS_ESCOLA, PASTA_PADRAO, SIGLAS, gravar
    from perfil_pnadc import CLASSES_RENDA, CONVIVENCIA, CORTES_RENDA, RENDA


TRIMESTRE = "trimestre_populacao_idade_escolaridade"
ESCOLA = tuple(COLUNAS_ESCOLA.values())
CONJUGES = tuple(CONVIVENCIA.values())
FONTES = ("fonte_populacao", "fonte_perfil", "fonte_renda", "layout_renda")
COLETAS = ("coleta_populacao_utc", "coleta_perfil_utc", "coleta_renda_utc")
FIXAS = ("codigo_uf", "sigla_uf", "nome_uf", TRIMESTRE, "ano_renda", "populacao_total",
         *RENDA, *ESCOLA, "visita_renda", *FONTES, *COLETAS)
NOMES = {
    "RO": "Rondônia", "AC": "Acre", "AM": "Amazonas", "RR": "Roraima", "PA": "Pará",
    "AP": "Amapá", "TO": "Tocantins", "MA": "Maranhão", "PI": "Piauí", "CE": "Ceará",
    "RN": "Rio Grande do Norte", "PB": "Paraíba", "PE": "Pernambuco", "AL": "Alagoas",
    "SE": "Sergipe", "BA": "Bahia", "MG": "Minas Gerais", "ES": "Espírito Santo",
    "RJ": "Rio de Janeiro", "SP": "São Paulo", "PR": "Paraná", "SC": "Santa Catarina",
    "RS": "Rio Grande do Sul", "MS": "Mato Grosso do Sul", "MT": "Mato Grosso",
    "GO": "Goiás", "DF": "Distrito Federal",
}


def formatar_reais(centavos):
    reais, fracao = divmod(centavos, 100)
    return f"R$ {reais:,}".replace(",", ".") + f",{fracao:02d}"


def cabecalhos_renda():
    cabecalhos = {}
    for i in reversed(range(len(CLASSES_RENDA))):
        classe = CLASSES_RENDA[i]
        if i == len(CORTES_RENDA):
            faixa = f"acima de {formatar_reais(CORTES_RENDA[-1])}"
        else:
            inferior = CORTES_RENDA[i - 1] + 1 if i else 0
            faixa = f"de {formatar_reais(inferior)} até {formatar_reais(CORTES_RENDA[i])}"
        cabecalhos[f"Renda domiciliar total - {classe} ({faixa})"] = RENDA[i]
    return cabecalhos


def chave_nome(nome):
    texto = unicodedata.normalize("NFD", " ".join(nome.casefold().split()))
    return "".join(c for c in texto if not unicodedata.combining(c))


def validar_cabecalho(colunas):
    faltantes = set(FIXAS) - set(colunas)
    idades = sorted(c for c in colunas if re.fullmatch(r"idade_[0-9]{3}", c) and int(c[-3:]) <= 130)
    extras = set(colunas) - set(FIXAS) - set(idades) - set(CONJUGES)
    if set(colunas).intersection(CONJUGES) and not set(CONJUGES).issubset(colunas):
        raise ValueError("As duas colunas de convivência devem aparecer juntas.")
    if "renda_ate_1_4_sm" in colunas:
        raise ValueError("Bronze anterior com faixas per capita. Reextraia os microdados com mscript.py.")
    if len(colunas) != len(set(colunas)):
        raise ValueError("Cabeçalho com colunas duplicadas.")
    if faltantes or extras or not idades:
        raise ValueError(f"Esquema incompatível. Faltantes: {sorted(faltantes)}. "
                         f"Inesperadas: {sorted(extras)}. Colunas de idade: {len(idades)}.")
    return idades


def tratar(linha, idades):
    codigo = linha["codigo_uf"]
    sigla = linha["sigla_uf"].upper()
    if SIGLAS.get(codigo) != sigla or chave_nome(linha["nome_uf"]) != chave_nome(NOMES[sigla]):
        raise ValueError(f"Identificação territorial incompatível: {codigo}, {sigla}, {linha['nome_uf']}.")
    linha.update(sigla_uf=sigla, nome_uf=NOMES[sigla])

    periodo = linha[TRIMESTRE]
    if not re.fullmatch(r"[0-9]{4}0[1-4]", periodo) or not re.fullmatch(r"[0-9]{4}", linha["ano_renda"]):
        raise ValueError("Trimestre ou ano de renda inválido.")
    if periodo.startswith("0000"):
        raise ValueError("Ano do trimestre inválido.")
    visita = linha["visita_renda"]
    ano = linha["ano_renda"]
    if visita not in ("1", "5"):
        raise ValueError("A amostra anual de renda deve indicar a primeira ou a quinta visita.")
    for campo, pasta, nome, extensao in (
        ("fonte_renda", "Dados", f"PNADC_{ano}", "zip"),
        ("layout_renda", "Documentacao", "input_PNADC_" + ("2012_a_2014" if int(ano) <= 2014 else ano), "txt"),
    ):
        caminho = urlsplit(linha[campo]).path
        if not re.search(rf"/Visita_{visita}/{pasta}/{nome}_visita{visita}(?:_\d{{8}})?\.{extensao}$", caminho, re.I):
            raise ValueError(f"{campo} diverge da visita ou do ano declarado.")

    conjuges = tuple(c for c in CONJUGES if c in linha)
    for campo in ("populacao_total", *RENDA, *ESCOLA, *idades, *conjuges):
        if not re.fullmatch(r"[0-9]+", linha[campo]):
            raise ValueError(f"{campo} precisa conter uma contagem inteira não negativa.")
        linha[campo] = int(linha[campo])
    total = linha["populacao_total"]
    if not total or total % 1000:
        raise ValueError("Total SIDRA incompatível com a publicação em milhares.")
    for grupo in (idades, ESCOLA):
        diferenca = sum(linha[c] for c in grupo) - total
        if abs(diferenca) > 500 + len(grupo) / 2:
            raise ValueError(f"Soma de {grupo[0].split('_')[0]} incompatível com o total ({diferenca:+d}).")

    menores = [c for c in idades if int(c[-3:]) < 5]
    diferenca_menores = sum(linha[c] for c in menores) - linha["escolaridade_menor_5_anos"]
    if abs(diferenca_menores) > (len(menores) + 1) / 2:
        raise ValueError("Menores de cinco anos divergem entre idade e escolaridade.")

    linha["populacao_anual_renda"] = sum(linha[c] for c in RENDA)
    if sum(linha[c] for c in conjuges) > linha["populacao_anual_renda"]:
        raise ValueError("Contagem de cônjuges acima da população anual.")
    linha["pessoas_com_renda_classificada"] = (linha["populacao_anual_renda"]
                                               - linha["renda_sem_informacao"]
                                               - linha["renda_fora_do_universo"])
    if not linha["populacao_anual_renda"]:
        raise ValueError("Distribuição anual de renda vazia.")
    for campo in COLETAS:
        instante = datetime.fromisoformat(linha[campo].replace("Z", "+00:00"))
        if instante.tzinfo is None:
            raise ValueError(f"{campo} precisa indicar o fuso horário.")
    for campo in FONTES:
        url = urlsplit(linha[campo])
        if url.scheme != "https" or not url.hostname or not url.hostname.endswith(".ibge.gov.br"):
            raise ValueError(f"{campo} precisa identificar uma fonte HTTPS do IBGE.")
    return linha


def processar(entrada, saida):
    if entrada.resolve() == saida.resolve():
        raise ValueError("Escolha caminhos distintos para a bronze e a silver.")
    por_uf = {}
    referencias = set()
    with entrada.open(encoding="utf-8-sig", newline="") as arquivo:
        leitor = csv.DictReader(arquivo, delimiter=";", strict=True)
        idades = validar_cabecalho(leitor.fieldnames or [])
        for registro in leitor:
            if None in registro or any(v is None or not v.strip() for v in registro.values()):
                raise ValueError(f"Linha {leitor.line_num} incompleta ou com campos excedentes.")
            try:
                linha = tratar({k: v.strip() for k, v in registro.items()}, idades)
            except ValueError as erro:
                raise ValueError(f"Linha {leitor.line_num}: {erro}") from erro
            codigo = linha["codigo_uf"]
            if codigo in por_uf:
                raise ValueError(f"UF duplicada: {codigo}.")
            por_uf[codigo] = linha
            referencias.add(tuple(linha[k] for k in (TRIMESTRE, "ano_renda", "visita_renda", *FONTES)))
    if set(por_uf) != set(SIGLAS):
        raise ValueError(f"UFs ausentes: {sorted(set(SIGLAS) - set(por_uf))}.")
    if len(referencias) != 1:
        raise ValueError("As UFs apresentam referências ou fontes diferentes.")
    colunas_renda = cabecalhos_renda()
    faixas_idade = {}
    for coluna in idades:
        inicio = (int(coluna[-3:]) // 5) * 5
        faixa = f"de {inicio} a {inicio + 4} anos"
        faixas_idade.setdefault(faixa, []).append(coluna)
    principais = ("codigo_uf", "sigla_uf", "nome_uf", "ano_renda", "populacao_total",
                  "populacao_anual_renda", "pessoas_com_renda_classificada")
    linhas = []
    for uf in sorted(por_uf):
        origem = por_uf[uf]
        linha = {k: origem[k] for k in principais}
        linha.update({rotulo: origem[campo] for rotulo, campo in colunas_renda.items()})
        for campo in ("renda_sem_informacao", "renda_fora_do_universo", *ESCOLA):
            linha[campo] = origem[campo]
        for faixa, colunas in faixas_idade.items():
            linha[faixa] = sum(origem[c] for c in colunas)
        if all(c in origem for c in CONJUGES):
            linha["ano_convivencia_pnadc"] = origem["ano_renda"]
            linha.update((c, origem[c]) for c in CONJUGES)
        linhas.append(linha)
    gravar(saida, linhas)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    bronze = PASTA_PADRAO / "bronze" / "pnadc_por_uf.csv"
    parser.add_argument("--entrada", type=Path, default=bronze if bronze.exists() else PASTA_PADRAO / bronze.name)
    parser.add_argument("--saida", type=Path, default=PASTA_PADRAO / "silver" / "pnadc_por_uf.csv")
    args = parser.parse_args()
    try:
        processar(args.entrada, args.saida)
    except (OSError, ValueError, csv.Error) as erro:
        parser.exit(1, f"Falha no tratamento silver: {erro}\n")
    print(f"Silver validada e publicada: 27 UFs em {args.saida.resolve()}")


if __name__ == "__main__":
    main()
