"""Extrai população, idade, escolaridade e renda domiciliar total por UF na PNAD Contínua."""

import argparse
import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlencode
from urllib.request import urlopen
from zipfile import BadZipFile

if __package__:
    from .perfil_pnadc import CONVIVENCIA, ESCOLA, RENDA, extrair_perfil, extrair_renda
else:
    from perfil_pnadc import CONVIVENCIA, ESCOLA, RENDA, extrair_perfil, extrair_renda


TABELA = "https://servicodados.ibge.gov.br/api/v3/agregados/6462"
PASTA_PADRAO = Path(__file__).resolve().parents[1] / "dados"
SIGLAS = {
    "11": "RO", "12": "AC", "13": "AM", "14": "RR", "15": "PA", "16": "AP",
    "17": "TO", "21": "MA", "22": "PI", "23": "CE", "24": "RN", "25": "PB",
    "26": "PE", "27": "AL", "28": "SE", "29": "BA", "31": "MG", "32": "ES",
    "33": "RJ", "35": "SP", "41": "PR", "42": "SC", "43": "RS", "50": "MS",
    "51": "MT", "52": "GO", "53": "DF",
}


def consultar(url):
    """Lê uma resposta JSON do serviço público de agregados do IBGE."""
    with urlopen(url, timeout=60) as resposta:
        return json.load(resposta)


def extrair(periodo=None):
    if periodo is None:
        catalogo = consultar(f"{TABELA}/periodos")
        periodos = [str(item["id"]) for item in catalogo]
        if not periodos or not all(re.fullmatch(r"[0-9]{4}0[1-4]", p) for p in periodos):
            raise ValueError("Catálogo vazio ou com código de trimestre inesperado.")
        periodo = max(periodos)

    filtros = urlencode({"localidades": "N1[all]|N3[all]"})
    url = f"{TABELA}/periodos/{periodo}/variaveis/606?{filtros}"
    indicador, = consultar(url)
    if str(indicador["id"]) != "606" or indicador["unidade"].casefold() != "mil pessoas":
        raise ValueError("Variável ou unidade diferente da esperada para população.")
    resultado, = indicador["resultados"]
    coleta = datetime.now(timezone.utc).isoformat(timespec="seconds")
    ufs = {}
    brasil = None
    for item in resultado["series"]:
        local = item["localidade"]
        codigo = str(local["id"])
        valor = item["serie"][periodo]
        if not re.fullmatch(r"[0-9]+", str(valor)) or int(valor) <= 0:
            raise ValueError(f"População inválida para {local['nome']} em {periodo}: {valor!r}")
        pessoas = int(valor) * 1000
        nivel = local["nivel"]["id"]
        if nivel == "N1" and codigo == "1" and brasil is None:
            brasil = pessoas
        elif nivel == "N3" and codigo in SIGLAS and codigo not in ufs:
            ufs[codigo] = {
                "periodo": periodo, "codigo_uf": codigo, "sigla_uf": SIGLAS[codigo],
                "nome_uf": local["nome"], "populacao_mil_pessoas": int(valor),
                "populacao_pessoas": pessoas, "extraido_em_utc": coleta, "url_fonte": url,
            }
        else:
            raise ValueError(f"Localidade duplicada ou inesperada: {nivel}/{codigo}")
    if brasil is None or ufs.keys() != SIGLAS.keys():
        raise ValueError(f"Cobertura incompleta para {periodo}. UFs ausentes: {sorted(SIGLAS.keys() - ufs.keys())}. Total Brasil: {brasil}")
    return periodo, [ufs[codigo] for codigo in sorted(ufs)], brasil


# Os rótulos das categorias vêm do mesmo dicionário usado na tabulação.
COLUNAS_ESCOLA = dict(zip(ESCOLA, (
    "escolaridade_menor_5_anos", "escolaridade_sem_instrucao_menos_1_ano",
    "escolaridade_fundamental_incompleto", "escolaridade_fundamental_completo",
    "escolaridade_medio_incompleto", "escolaridade_medio_completo",
    "escolaridade_superior_incompleto", "escolaridade_superior_completo",
    "escolaridade_sem_informacao",
)))
def consolidar(totais, perfil, renda):
    por_uf = {}
    for total in totais:
        uf = total["codigo_uf"]
        por_uf[uf] = {
            "codigo_uf": uf, "sigla_uf": total["sigla_uf"], "nome_uf": total["nome_uf"],
            "trimestre_populacao_idade_escolaridade": total["periodo"],
            "populacao_total": total["populacao_pessoas"],
            "fonte_populacao": total["url_fonte"], "coleta_populacao_utc": total["extraido_em_utc"],
        }

    for item in perfil:
        linha = por_uf[item["codigo_uf"]]
        if item["periodo"] != linha["trimestre_populacao_idade_escolaridade"]:
            raise ValueError("Perfil e população têm trimestres diferentes.")
        coluna = (f"idade_{int(item['categoria']):03d}" if item["dimensao"] == "idade"
                  else COLUNAS_ESCOLA[item["categoria"]])
        if coluna in linha:
            raise ValueError(f"Categoria duplicada para {item['codigo_uf']}: {coluna}")
        linha[coluna] = item["pessoas_estimadas"]
        linha["fonte_perfil"] = item["url_fonte"]
        linha["coleta_perfil_utc"] = item["extraido_em_utc"]

    for item in renda:
        linha = por_uf[item["codigo_uf"]]
        coluna = item["coluna_renda"]
        if coluna in linha:
            raise ValueError(f"Faixa duplicada para {item['codigo_uf']}: {coluna}")
        linha[coluna] = item["pessoas_estimadas"]
        linha.update(ano_renda=item["ano"], visita_renda=item["visita"],
                     fonte_renda=item["url_fonte"], layout_renda=item["url_layout"],
                     coleta_renda_utc=item["extraido_em_utc"])

    idades = sorted({k for linha in por_uf.values() for k in linha if k.startswith("idade_")})
    colunas = ["codigo_uf", "sigla_uf", "nome_uf", "trimestre_populacao_idade_escolaridade",
               "ano_renda", "populacao_total", *RENDA, *COLUNAS_ESCOLA.values(),
               *idades, *CONVIVENCIA.values(), "visita_renda", "fonte_populacao", "fonte_perfil", "fonte_renda",
               "layout_renda", "coleta_populacao_utc", "coleta_perfil_utc", "coleta_renda_utc"]
    return [{k: por_uf[uf][k] for k in colunas} for uf in sorted(por_uf)]


def gravar(destino, linhas):
    """Publica o CSV completo em uma única substituição no diretório de destino."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    arquivo = NamedTemporaryFile(dir=destino.parent, delete=False, mode="w",
                                 newline="", encoding="utf-8-sig")
    temporario = Path(arquivo.name)
    try:
        with arquivo:
            escritor = csv.DictWriter(arquivo, fieldnames=linhas[0].keys(), delimiter=";")
            escritor.writeheader()
            escritor.writerows(linhas)
        temporario.replace(destino)
    finally:
        temporario.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--periodo", help="Trimestre no formato AAAA0T. Padrão: último publicado.")
    parser.add_argument("--saida", type=Path, help="Caminho completo ou relativo do arquivo CSV.")
    parser.add_argument("--ano-renda", help="Ano da base de renda domiciliar total.")
    parser.add_argument("--somente-total", action="store_true", help="Consulta apenas a população no SIDRA.")
    args = parser.parse_args()
    if args.ano_renda and not re.fullmatch(r"[0-9]{4}", args.ano_renda):
        parser.error("Use AAAA em --ano-renda.")
    if args.periodo and not re.fullmatch(r"[0-9]{4}0[1-4]", args.periodo):
        parser.error("Use AAAA01, AAAA02, AAAA03 ou AAAA04 em --periodo.")
    try:
        periodo, linhas, brasil = extrair(args.periodo)
        nome_csv = f"populacao_uf_{periodo}.csv"
        if not args.somente_total:
            nome_csv = "pnadc_por_uf.csv"
        pasta = PASTA_PADRAO if args.somente_total else PASTA_PADRAO / "bronze"
        destino = args.saida or pasta / nome_csv
        if not args.somente_total:
            ano = args.ano_renda
            if ano is None:
                anos = consultar("https://servicodados.ibge.gov.br/api/v3/agregados/7521/periodos")
                elegiveis = [str(a["id"]) for a in anos if re.fullmatch(r"[0-9]{4}", str(a["id"]))
                             and str(a["id"]) <= periodo[:4]]
                if not elegiveis:
                    raise ValueError("Sem referência anual de renda até o ano do trimestre.")
                ano = max(elegiveis)
            perfil = extrair_perfil(periodo, linhas)
            renda = extrair_renda(ano, linhas)
            linhas = consolidar(linhas, perfil, renda)
        gravar(destino, linhas)
    except (OSError, BadZipFile, ValueError, KeyError, TypeError, AttributeError) as erro:
        parser.exit(1, f"Falha na extração da PNAD Contínua: {erro}\n")
    print(f"{periodo[-1]}º trimestre de {periodo[:4]} | Brasil: {brasil:,} pessoas".replace(",", "."))
    print(f"{len(linhas)} linhas para 27 UFs gravadas em {destino.resolve()}")


if __name__ == "__main__":
    main()
