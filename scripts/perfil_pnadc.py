"""Tabulação de pessoas por UF nos microdados de largura fixa do IBGE."""

import math
import re
import shutil
from bisect import bisect_left
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryFile
from urllib.request import urlopen
from zipfile import ZipFile

BASE = ("https://ftp.ibge.gov.br/Trabalho_e_Rendimento/"
        "Pesquisa_Nacional_por_Amostra_de_Domicilios_continua/Trimestral/Microdados")
LAYOUT = BASE + "/Documentacao/Dicionario_e_input_20221031.zip"
ESCOLA = ["Menor de 5 anos", "Sem instrução e menos de 1 ano de estudo",
          "Fundamental incompleto ou equivalente", "Fundamental completo ou equivalente",
          "Médio incompleto ou equivalente", "Médio completo ou equivalente",
          "Superior incompleto ou equivalente", "Superior completo", "Sem informação"]
# Médias domiciliares mensais do CCEB 2026 em centavos, na ordem crescente.
MEDIAS_RENDA = (117755, 264830, 452688, 787472, 1363618, 2833126)
CORTES_RENDA = tuple((a + b) // 2 for a, b in zip(MEDIAS_RENDA, MEDIAS_RENDA[1:]))
CLASSES_RENDA = ("DE", "C2", "C1", "B2", "B1", "A")
RENDA = (*("renda_total_" + classe.lower() for classe in CLASSES_RENDA),
         "renda_sem_informacao", "renda_fora_do_universo")
CONVIVENCIA = {
    2: "conjuge_ou_companheiro_do_responsavel_sexo_diferente",
    3: "conjuge_ou_companheiro_do_responsavel_mesmo_sexo",
}
CAMPOS = ("Ano", "Trimestre", "UF", "V1028", "V2009", "VD3004")
ANUAL = BASE.split("/Trimestral/")[0] + "/Anual/Microdados/Visita"
CAMPOS_RENDA = ("Ano", "Trimestre", "UF", "V1032", "V2005", "VD5001")


def ler_layout(texto, nomes):
    campos = {}
    for pos, nome, largura in re.findall(rb"@(\d+)\s+(\w+)\s+\$?(\d+)\.", texto):
        inicio = int(pos) - 1
        campos[nome.decode("ascii")] = slice(inicio, inicio + int(largura))
    return [campos[nome] for nome in nomes]


def tabular(registros, campos, periodo, totais):
    contagens = defaultdict(Counter)
    idades = set()
    for linha in registros:
        ano, tri, uf, peso, idade, escola = (linha[c].strip() for c in campos)
        codigo = uf.decode("ascii")
        if ano.decode() != periodo[:4] or tri.decode() != periodo[-1] or codigo not in totais:
            raise ValueError("Registro fora do trimestre ou das UFs selecionadas.")
        peso = float(peso)
        idade = int(idade)
        if not math.isfinite(peso) or peso <= 0 or not 0 <= idade <= 130:
            raise ValueError("Idade ou peso inválido nos microdados.")
        if escola and escola not in (b"1", b"2", b"3", b"4", b"5", b"6", b"7"):
            raise ValueError(f"VD3004 inesperado: {escola!r}")
        nivel = 0 if idade < 5 else int(escola or 8)
        idades.add(idade)
        grupos = contagens[codigo]
        grupos["idade", idade] += peso
        grupos["escolaridade", nivel] += peso

    categorias = {"idade": [(i, str(i)) for i in sorted(idades)],
                  "escolaridade": list(enumerate(ESCOLA))}
    for uf, total in totais.items():
        for dimensao, grupos in categorias.items():
            estimativa = sum(contagens[uf][dimensao, i] for i, _ in grupos)
            if abs(estimativa - total["populacao_pessoas"]) > 500.01:
                raise ValueError(f"{uf}/{dimensao}: soma dos pesos {estimativa:.2f} diverge do SIDRA.")
    return contagens, categorias


@contextmanager
def registros_zip(url, prefixo):
    with TemporaryFile() as temporario:
        with urlopen(url, timeout=180) as resposta:
            shutil.copyfileobj(resposta, temporario)
        with ZipFile(temporario) as pacote:
            entrada, = [n for n in pacote.namelist() if Path(n).stem.upper().startswith(prefixo.upper())
                        and n.lower().endswith(".txt")]
            with pacote.open(entrada) as registros:
                yield registros


def extrair_perfil(periodo, linhas):
    arquivo = f"PNADC_{periodo[4:]}{periodo[:4]}"
    url = f"{BASE}/{periodo[:4]}/{arquivo}.zip"
    with urlopen(LAYOUT, timeout=120) as resposta, ZipFile(BytesIO(resposta.read())) as zip_layout:
        entrada, = [n for n in zip_layout.namelist()
                    if Path(n).name.lower().startswith("input_pnadc_trimestral") and n.lower().endswith(".txt")]
        campos = ler_layout(zip_layout.read(entrada), CAMPOS)
    totais = {l["codigo_uf"]: l for l in linhas}
    with registros_zip(url, arquivo) as registros:
        contagens, categorias = tabular(registros, campos, periodo, totais)
    coleta = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return [
        {"periodo": periodo, "codigo_uf": uf, "sigla_uf": total["sigla_uf"],
         "nome_uf": total["nome_uf"], "dimensao": dimensao, "categoria": descricao,
         "pessoas_estimadas": round(contagens[uf][dimensao, i]),
         "extraido_em_utc": coleta, "url_fonte": url}
        for uf, total in totais.items() for dimensao, grupos in categorias.items()
        for i, descricao in grupos
    ]


def localizar(diretorio, padrao):
    """Seleciona a última revisão datada da base ou do layout no índice do IBGE."""
    with urlopen(diretorio, timeout=60) as resposta:
        html = resposta.read().decode("latin1")
    nomes = [n for n in re.findall(r'href="([^"/]+)"', html, re.I)
             if re.fullmatch(padrao, n, re.I)]
    if not nomes:
        raise ValueError(f"Arquivo {padrao} ausente em {diretorio}")
    return diretorio + max(nomes)


def tabular_renda(registros, campos, ano, totais):
    contagens = defaultdict(Counter)
    trimestres = defaultdict(set)
    for linha in registros:
        ref, tri, uf, peso, condicao, renda = (linha[c].strip() for c in campos)
        uf = uf.decode("ascii")
        if ref.decode() != ano or uf not in totais or tri not in (b"1", b"2", b"3", b"4"):
            raise ValueError("Ano, trimestre ou UF inesperados no arquivo de renda.")
        peso = float(peso)
        if not math.isfinite(peso) or peso <= 0:
            raise ValueError("Peso anual inválido.")
        if not condicao.isdigit():
            raise ValueError(f"V2005 inesperado: {condicao!r}")
        codigo_condicao = int(condicao)
        if not 1 <= codigo_condicao <= 19:
            raise ValueError(f"V2005 inesperado: {condicao!r}")
        relacao = CONVIVENCIA.get(codigo_condicao)
        if relacao is not None:
            contagens[uf][relacao] += peso
        if codigo_condicao >= 17:
            categoria = len(CLASSES_RENDA) + 1
        elif not renda:
            categoria = len(CLASSES_RENDA)
        else:
            if not re.fullmatch(rb"[0-9]+(?:\.[0-9]+)?", renda):
                raise ValueError(f"VD5001 inesperado: {renda!r}")
            centavos = int((Decimal(renda.decode("ascii")) * 100).to_integral_value(rounding=ROUND_HALF_UP))
            categoria = bisect_left(CORTES_RENDA, centavos)
        contagens[uf][categoria] += peso
        trimestres[uf].add(tri)
    if any(len(trimestres[uf]) != 4 for uf in totais):
        raise ValueError("Microdados anuais incompletos para as 27 UFs e os quatro trimestres.")
    return contagens


def selecionar_visita(ano):
    """Compara a data de publicação dos ZIPs anuais nos índices de dados do IBGE."""
    candidatos = []
    for visita in (1, 5):
        diretorio = f"{ANUAL}/Visita_{visita}/Dados/"
        with urlopen(diretorio, timeout=60) as resposta:
            indice = resposta.read().decode("latin1")
        padrao = (rf'href="(PNADC_{ano}_visita{visita}(?:_\d{{8}})?\.zip)"'
                  r'[^\n]*?(\d{4}-\d{2}-\d{2})')
        for nome, data in re.findall(padrao, indice, re.I):
            candidatos.append((data, visita, diretorio + nome))
        if re.search(rf'href="PNADC_{ano}_visita{visita}(?:_\d{{8}})?\.zip"', indice, re.I
                     ) and not any(c[1] == visita for c in candidatos):
            raise ValueError(f"Data de publicação ausente no índice {diretorio}.")
    if not candidatos:
        raise ValueError(f"Sem microdados da primeira ou quinta visita para {ano}.")
    _, visita, url = max(candidatos)
    return visita, url


def extrair_renda(ano, linhas):
    visita, url = selecionar_visita(ano)
    pasta = f"{ANUAL}/Visita_{visita}/"
    prefixo = f"PNADC_{ano}_visita{visita}"
    anos_layout = "2012_a_2014" if int(ano) <= 2014 else ano
    layout = localizar(pasta + "Documentacao/",
                       rf"input_PNADC_{anos_layout}_visita{visita}(?:_\d{{8}})?\.txt")
    with urlopen(layout, timeout=60) as resposta:
        campos = ler_layout(resposta.read(), CAMPOS_RENDA)
    totais = {l["codigo_uf"]: l for l in linhas}
    with registros_zip(url, prefixo) as registros:
        contagens = tabular_renda(registros, campos, ano, totais)
    coleta = datetime.now(timezone.utc).isoformat(timespec="seconds")
    categorias = dict(enumerate(RENDA))
    categorias.update((coluna, coluna) for coluna in CONVIVENCIA.values())
    return [{"ano": ano, "visita": visita, "codigo_uf": uf, "sigla_uf": total["sigla_uf"],
             "nome_uf": total["nome_uf"], "coluna_renda": descricao,
             "pessoas_estimadas": round(contagens[uf][i]), "extraido_em_utc": coleta,
             "url_fonte": url, "url_layout": layout}
            for uf, total in totais.items() for i, descricao in categorias.items()]
