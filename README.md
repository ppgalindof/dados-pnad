# População, renda, escolaridade e idade por UF e município

O script consulta a população estimada pelo IBGE para os 26 estados e o Distrito Federal no trimestre civil mais recente publicado na tabela 6462 do SIDRA. A execução padrão grava um único CSV com os totais, o perfil trimestral por idade e escolaridade e a distribuição anual por faixa de renda domiciliar mensal total. O terminal informa a estimativa do Brasil para o trimestre selecionado. [Tabela 6462 no SIDRA](https://sidra.ibge.gov.br/tabela/6462)

## Camadas bronze, silver e gold

A **bronze** reúne a extração estadual do IBGE. A **silver** contém as estimativas tratadas por UF. A **gold** distribui os indicadores da silver entre os municípios e reúne todos os resultados municipais em [um único CSV](dados/gold/pnadc_por_municipio.csv).

| Etapa | Script | Entrada | Saída |
| --- | --- | --- | --- |
| Bronze | [extrair_populacao_pnadc.py](scripts/extrair_populacao_pnadc.py) | SIDRA e microdados do IBGE | `dados/bronze/pnadc_por_uf.csv` |
| Silver | [tratar_pnadc_silver.py](scripts/tratar_pnadc_silver.py) | CSV completo da bronze | `dados/silver/pnadc_por_uf.csv` |
| Gold | [gerar_pnadc_gold.py](scripts/gerar_pnadc_gold.py) | Silver e estimativas municipais do IBGE | `dados/gold/pnadc_por_municipio.csv` |

Para atualizar as três camadas, execute o [script principal](mscript.py) na raiz do projeto.

```powershell
python mscript.py
```

O script executa a extração bronze, que usa [perfil_pnadc.py](scripts/perfil_pnadc.py) para tabular os microdados. A silver e a gold são executadas em sequência após o sucesso da etapa anterior. O comando devolve o código de saída da etapa que falhar. Para fixar trimestre e ano de renda, use, por exemplo, `python mscript.py --periodo 202603 --ano-renda 2025`.

Com uma bronze já extraída, execute apenas `python scripts/tratar_pnadc_silver.py`. Essa etapa funciona offline com a biblioteca padrão do Python. A entrada padrão fica em `dados/bronze/`. Se ela estiver ausente, o script procura a publicação anterior na raiz de `dados/`. Os argumentos `--entrada` e `--saida` aceitam caminhos alternativos. A entrada deve ser a extração completa, com as contagens, as referências e a origem de cada distribuição.

### Gold municipal

Para gerar somente a gold com a silver disponível, execute `python mscript.py --somente-gold`. Para reproduzir os pesos municipais desta entrega sem consultar a rede, execute `python mscript.py --somente-gold --referencia-local`. O script de gold também aceita `--entrada` e `--saida` para trabalhar com outra publicação silver. O arquivo usa UTF-8 com BOM, separador ponto e vírgula e ordem crescente de código municipal.

**Como ler uma linha.** A população publicada pelo IBGE em 1º de julho aparece em `populacao_municipal_ibge`. A parcela do total trimestral da PNADc atribuída ao município aparece em `populacao_total`. Por exemplo, Boa Esperança do Norte (MT) tem 5.983 residentes na estimativa municipal de julho de 2026 e recebe 5.916 pessoas na distribuição do total estadual da PNADc do 3º trimestre de 2026. Para consultar a estimativa oficial de população municipal, use a primeira coluna. Para agregar os valores de volta à silver, use a segunda. [Publicação municipal do IBGE, revisão de 29/10/2026](https://ftp.ibge.gov.br/Estimativas_de_Populacao/Estimativas_2026/POP2026_20261029.pdf)

| Campos na gold | Significado |
| --- | --- |
| `codigo_municipio`, `nome_municipio` | Código IBGE de sete dígitos e nome da localidade. Use o código para cruzamentos e junções. |
| `codigo_uf`, `sigla_uf`, `nome_uf` | UF de origem do perfil atribuído. |
| `ano_populacao_ibge`, `populacao_municipal_ibge`, `fonte_pesos` | Ano, população em pessoas e publicação usada para calcular o peso municipal. |
| `populacao_total`, faixas de idade, `escolaridade_*` | Pessoas estimadas pela distribuição das contagens estaduais trimestrais. O trimestre consta na bronze da mesma extração. |
| `ano_renda`, `conceito_renda`, faixas de renda e campos de cobertura | Referência anual e definição de renda da silver. Cada célula de faixa é uma contagem de pessoas. |
| `pessoas_com_renda_classificada`, `populacao_anual_renda` | Soma municipal das classes de renda e soma das classes com as duas categorias de cobertura, respectivamente. |
| `metodo_perfil` | Identifica a extrapolação proporcional da UF nas linhas exportadas. |

**Cálculo.** O peso municipal é a população municipal do IBGE dividida pela soma das populações municipais da mesma UF. Se um município representa 2% da UF, recebe aproximadamente 2% de cada contagem estadual. Esse procedimento atribui o mesmo perfil estadual a todos os municípios da UF, sujeito a arredondamento. As diferenças locais de composição etária, escolaridade ou renda ficam fora do modelo. As contagens servem para simular a distribuição das estimativas estaduais. Comparações entre perfis municipais dentro de uma UF exigem dados locais.

**Arredondamento e conferência.** O programa distribui o total trimestral pelo método dos maiores restos. Atribui primeiro a parte inteira de cada parcela e depois distribui as unidades restantes em ordem decrescente de resto, com desempate pelo menor código municipal. Para cada distribuição de idade, escolaridade e renda, ele reparte primeiro a soma estadual do grupo pelo mesmo método. Depois reparte as categorias em ordem crescente de contagem estadual, usando o saldo municipal como peso. Assim, cada município fecha o total que recebeu para o grupo, e a soma das localidades de cada UF reproduz exatamente cada coluna de contagem da silver. Os subtotais municipais de renda são calculados com as parcelas finais. A soma por idade ou escolaridade pode diferir ligeiramente de `populacao_total` porque a própria silver guarda estimativas com arredondamentos distintos. O total de renda pertence a outro período. Somar renda, idade e escolaridade entre si contaria as mesmas pessoas várias vezes.

**Fonte e cobertura.** A execução consulta o ano mais recente da tabela 6579, variável 9324, nos níveis UF e município. O projeto inclui uma cópia da referência de 1º de julho de 2026, revisão de 29/10/2026, com código, nome e população de cada localidade e os totais estaduais para conferência. Se a conexão falhar, o programa informa o uso da cópia local. Também usa essa cópia se ela for mais recente que o ano do catálogo. A publicação exige códigos únicos, população municipal positiva, as 27 UFs e a reconciliação com o total oficial de cada UF. Em 2026 são 5.571 localidades, incluindo Brasília, Fernando de Noronha e Boa Esperança do Norte. O arquivo é substituído somente depois das validações. [Tabela 6579 no SIDRA](https://sidra.ibge.gov.br/tabela/6579) · [Cópia da referência municipal](dados/referencia/populacao_municipal_2026.json)

**Renda e períodos da revisão de 23/11/2026.** O perfil de idade, escolaridade e população usa o 3º trimestre de 2026. A renda usa os quatro trimestres da 5ª visita de 2025. A data de publicação do ZIP desta visita é 16/10/2026. A da 1ª visita do mesmo ano é 23/09/2026. A numeração da visita identifica uma etapa de acompanhamento do domicílio. O ano da renda continua sendo 2025. A comparação por data de publicação das visitas é uma escolha deste projeto. [Arquivos da primeira visita](https://ftp.ibge.gov.br/Trabalho_e_Rendimento/Pesquisa_Nacional_por_Amostra_de_Domicilios_continua/Anual/Microdados/Visita/Visita_1/Dados/) · [Arquivos da quinta visita](https://ftp.ibge.gov.br/Trabalho_e_Rendimento/Pesquisa_Nacional_por_Amostra_de_Domicilios_continua/Anual/Microdados/Visita/Visita_5/Dados/)

### Visão municipal da população

O arquivo [populacao_total.csv](visões/populacao_total.csv) reúne a população total da gold, as faixas B (B1 + B2) e C (C1 + C2) de renda domiciliar total, a população de 18 a 35 anos completos e as duas colunas de cônjuge ou companheiro da pessoa responsável pelo domicílio. Cada indicador conta pessoas separadamente e as colunas de referência informam o trimestre da população e da idade e o ano da renda e da convivência conjugal.

Para fechar o intervalo exato de 18 a 35 anos, o script soma as faixas municipais de 20 a 34 anos e acrescenta as estimativas estaduais de 18 a 19 anos e de 35 anos. Os dois recortes são distribuídos pelo método dos maiores restos, usando como pesos as populações municipais nas respectivas faixas de 15 a 19 anos e de 35 a 39 anos da gold. Os totais por UF reproduzem a soma das idades individuais na bronze.

Para atualizar a visão depois de atualizar a bronze e a gold, execute `python scripts/gerar_visao_populacao.py`.

O arquivo [calculo_tam.csv](vis%C3%B5es/calculo_tam.csv), na pasta `visões`, foi elaborado com base na 6ª edição da pesquisa da Okiar Intelligence sobre consórcios, encomendada pela Associação Brasileira de Administradoras de Consórcios (ABAC) e divulgada em julho de 2026. [Publicação da ABAC](https://abac.org.br/sistema-downloads/materia-extra-de-julho-2026-dados-da-6a-edicao-da-pesquisa-da-okiar/?utm_source=chatgpt.com)

### Convivência conjugal na PNAD Contínua

A PNAD Contínua registra o vínculo de cada morador com a pessoa responsável pelo domicílio na variável `V2005`. Os dois códigos que identificam diretamente convivência conjugal com a pessoa responsável estão na tabela abaixo. O questionário reúne cônjuges e companheiros em uma mesma categoria por sexo relativo ao responsável. Por isso, os campos descrevem a condição no domicílio. A pesquisa usada neste projeto carece de uma variável de estado civil legal para tabular solteiros, casados, separados, divorciados e viúvos. [Questionário da PNAD Contínua, parte 2, quesito 5](https://www.ibge.gov.br/biblioteca/visualizacao/instrumentos_de_coleta/doc5670.pdf)

| Coluna | Conteúdo |
| --- | --- |
| `conjuge_ou_companheiro_do_responsavel_sexo_diferente` | Estimativa de moradores no código 02 de `V2005`. |
| `conjuge_ou_companheiro_do_responsavel_mesmo_sexo` | Estimativa de moradores no código 03 de `V2005`. |
| `ano_convivencia_pnadc` | Ano dos microdados anuais utilizados na silver e na gold. Na bronze, a referência já está em `ano_renda` e `visita_renda`. |

Cada coluna de contagem soma o peso de expansão anual calibrado `V1032` dos moradores enquadrados no respectivo código dentro da UF. A estimativa estadual é arredondada para pessoas inteiras. Cada domicílio contribui com os moradores declarados nos códigos 02 e 03. A pessoa responsável aparece no código 01 do questionário e fica fora dessas duas contagens. Por exemplo, um domicílio com a pessoa responsável e seu cônjuge de sexo diferente acrescenta à primeira coluna somente o peso do registro do cônjuge. Vínculos conjugais entre outros moradores ficam fora do alcance desse indicador.

O pipeline apura os dois códigos na mesma leitura usada para a renda anual, usando o mesmo ano, visita e layout. A presente base usa os quatro trimestres da 5ª visita de 2025. Na gold, os valores municipais são estimativas distribuídas a partir das contagens estaduais. O programa usa os mesmos pesos populacionais municipais e distribui as duas categorias junto com um saldo de demais moradores, usado somente no cálculo. A soma de cada coluna municipal por UF reproduz a contagem da silver. Para atualizar os indicadores com a extração completa, execute `python mscript.py`.

### Tratamentos e critérios de publicação da silver

1. **Estrutura.** Lê CSV UTF-8 com ou sem BOM, separado por ponto e vírgula. Exige os campos fixos produzidos pela bronze e ao menos uma coluna de idade no padrão `idade_NNN`, entre 000 e 130. Agrupa as idades observadas em faixas de cinco anos, em ordem crescente. Cabeçalhos duplicados, campos inesperados, linhas com quantidade incorreta de campos e valores em branco geram erro. Um zero explícito continua valendo zero.
2. **Identidade territorial.** Remove espaços nas extremidades, padroniza a sigla em maiúsculas e confere código, sigla e nome da UF. Na comparação dos nomes, aceita diferenças de caixa, acentos e espaços repetidos. Grava o nome com a grafia padronizada. Cada um dos 27 códigos deve aparecer exatamente uma vez. Uma duplicata interrompe o tratamento, pois somá-la duplicaria a estimativa.
3. **Períodos e origem.** Valida o trimestre e o formato do ano e confere a visita de renda segundo a regra metodológica descrita abaixo. Todas as UFs devem compartilhar trimestre, ano de renda, visita e URLs de origem. As quatro URLs precisam usar HTTPS e um subdomínio de `ibge.gov.br`. Os horários de coleta precisam ter fuso explícito. A validação das URLs é local.
4. **Contagens.** Converte as estimativas para inteiros não negativos e publica os números sem separadores de milhar. A população total deve ser positiva e múltipla de mil, conforme a precisão da tabela 6462. O total das categorias anuais de renda precisa ser positivo. Valores ausentes, negativos ou fracionários interrompem o tratamento.
5. **Conciliação trimestral.** Em cada UF, compara separadamente a soma por idade e a soma por escolaridade com a população total. A tolerância é de 500 pessoas pelo arredondamento do SIDRA, mais meia pessoa por categoria pelo arredondamento de cada contagem na bronze. Também compara a soma das idades de zero a quatro com a coluna de escolaridade dos menores de cinco anos, permitindo meia pessoa por parcela arredondada em ambos os lados.
6. **Publicação.** Ordena as 27 linhas pelo código da UF. Grava a silver em um arquivo temporário e só substitui o destino após validar o lote completo e concluir a escrita. Entrada e saída precisam ter caminhos distintos. Com a mesma bronze, a reexecução gera o mesmo conteúdo.

### Dicionário da saída silver

Cada linha representa uma UF. Os campos de identificação são `codigo_uf`, `sigla_uf` e `nome_uf`. A coluna `ano_renda` informa o ano das estimativas de renda. Consulte a bronze da mesma execução para identificar o trimestre de população, idade e escolaridade, a visita da pesquisa, as fontes e as datas de coleta.

As seis faixas da silver são uma **aproximação por renda domiciliar total**, baseada nas médias do Critério Brasil 2026. A classificação oficial da ABEP usa pontos obtidos com um questionário sobre bens, serviços e escolaridade. Os pontos estão na tabela como referência da ABEP. A contagem deste projeto usa os intervalos em reais. [Critério Brasil 2026, páginas 3 e 4](https://abep.org/wp-content/uploads/2026/03/CCEB_2026.pdf)

| Classe | Pontos ABEP | Média domiciliar ABEP | Faixa de renda domiciliar na silver | Coluna na bronze |
| --- | ---: | ---: | --- | --- |
| A | 73–100 | R$ 28.331,26 | Acima de R$ 20.983,72 | `renda_total_a` |
| B1 | 66–72 | R$ 13.636,18 | De R$ 10.755,46 até R$ 20.983,72 | `renda_total_b1` |
| B2 | 55–65 | R$ 7.874,72 | De R$ 6.200,81 até R$ 10.755,45 | `renda_total_b2` |
| C1 | 46–54 | R$ 4.526,88 | De R$ 3.587,60 até R$ 6.200,80 | `renda_total_c1` |
| C2 | 35–45 | R$ 2.648,30 | De R$ 1.912,93 até R$ 3.587,59 | `renda_total_c2` |
| DE | 0–34 | R$ 1.177,55 | De R$ 0,00 até R$ 1.912,92 | `renda_total_de` |

Cada corte é o ponto médio entre duas médias vizinhas, arredondado para baixo ao centavo. O centavo seguinte inicia a faixa superior. Os valores são nominais e as referências são fixas na edição ABEP 2026. Por exemplo, entre A e B1, o ponto médio é R$ 20.983,72. A silver inclui a classe e os limites em reais no cabeçalho.

Cada célula contém a estimativa de pessoas na faixa. A soma das seis faixas dá `pessoas_com_renda_classificada`. Com `renda_sem_informacao` e `renda_fora_do_universo`, obtém-se `populacao_anual_renda`. Para calcular uma participação entre pessoas com renda classificada, divida a contagem da faixa por `pessoas_com_renda_classificada`. Se o denominador for zero, a proporção é indefinida.

**O que mudou nos cabeçalhos.** Os sete rótulos antigos, de A+ a E, identificavam intervalos da renda por pessoa em salários mínimos (`VD5003`). Na classificação do IBGE, o salário mínimo de referência dessa variável é o do mês anterior ao mês da pesquisa. Usar um único valor de dezembro no título anual também podia induzir a erro. Os seis cabeçalhos atuais seguem o padrão `Renda domiciliar total - B2 (de R$ 6.200,81 até R$ 10.755,45)`. Uma família com quatro moradores elegíveis e renda total de R$ 7.000 entra em B2. Cada um dos quatro moradores conta nessa faixa com seu peso amostral. Os arquivos antigos só permitem recuperar as sete contagens agregadas. A revisão recalculou as seis contagens nos registros individuais da 5ª visita, preservando os dados trimestrais já publicados. [Conceitos de VD5001 e VD5003 no IBGE](https://ftp.ibge.gov.br/Trabalho_e_Rendimento/Pesquisa_Nacional_por_Amostra_de_Domicilios_continua/Trimestral/Microdados/Documentacao/Definicao_variaveis_derivadas_PNADC_20200211.pdf)

### Auditoria da renda de 2025


A segunda leitura percorreu os 373.974 registros do ZIP da 5ª visita e encontrou os 108 pares de UF e trimestre esperados. O conferidor leu a renda em reais, comparou diretamente com os cinco limites e somou os pesos `V1032` com aritmética decimal. Cada uma das seis faixas e as duas categorias de cobertura coincidiu com a bronze e a silver em todas as 27 UFs, após arredondar cada estimativa estadual para pessoas inteiras. O total Brasil abaixo soma esses valores estaduais. Nas 5.571 linhas da gold, o conferidor validou os subtotais de renda e somou por UF cada faixa, categoria de cobertura e subtotal para comparar com a silver. Essa conferência testa a distribuição municipal dos totais estaduais. O perfil observado de cada município exigiria outra fonte de dados.

| Faixa ou categoria | Pessoas estimadas no Brasil |
| --- | ---: |
| A | 8.554.249 |
| B1 | 19.761.708 |
| B2 | 35.935.676 |
| C1 | 54.414.424 |
| C2 | 52.673.516 |
| DE | 41.311.953 |
| **Com renda classificada** | **212.651.526** |
| Sem informação entre os elegíveis | 0 |
| Fora do universo de renda | 31.431 |
| **População anual da base de renda** | **212.682.957** |

Para reproduzir a conferência, salve o ZIP e o layout oficial na pasta atual e execute o comando abaixo. O conferidor permite indicar outras publicações com `--bronze`, `--silver` e `--gold`. Uma divergência interrompe o processo com erro e identifica a UF e o campo quando a comparação é estadual. [ZIP utilizado](https://ftp.ibge.gov.br/Trabalho_e_Rendimento/Pesquisa_Nacional_por_Amostra_de_Domicilios_continua/Anual/Microdados/Visita/Visita_5/Dados/PNADC_2025_visita5_20261016.zip) · [Layout utilizado](https://ftp.ibge.gov.br/Trabalho_e_Rendimento/Pesquisa_Nacional_por_Amostra_de_Domicilios_continua/Anual/Microdados/Visita/Visita_5/Documentacao/input_PNADC_2025_visita5_20261016.txt)

```powershell
python scripts/conferir_renda.py --microdados PNADC_2025_visita5_20261016.zip --layout input_PNADC_2025_visita5_20261016.txt
```

As colunas `de 0 a 4 anos`, `de 5 a 9 anos`, `de 10 a 14 anos` e seguintes informam a soma das estimativas das idades completas da bronze, incluindo as duas pontas indicadas no cabeçalho. Uma criança com 5 anos completos pertence ao grupo de 5 a 9 anos. Cada idade observada entra uma única vez. A saída contém uma coluna para cada faixa com idade observada no Brasil naquele trimestre.

As colunas `escolaridade_*` e `populacao_total` carregam as contagens trimestrais descritas na documentação da bronze. Todas as estimativas são inteiras e expressas em pessoas.

Em caso de falha, o script retorna código 1 e informa o motivo, com a linha para erros de conteúdo. Corrija ou regenere a bronze, confira se o CSV de destino está aberto em outro programa e reexecute a silver. A última publicação válida continua disponível.

## Executar a extração bronze

É necessário Python 3.8 ou superior, conexão HTTPS com `servicodados.ibge.gov.br` e `ftp.ibge.gov.br` e acesso de escrita à pasta de saída. O script usa apenas a biblioteca padrão. Na raiz do projeto, execute no PowerShell ou em outro terminal

```powershell
python scripts/extrair_populacao_pnadc.py
```

A saída padrão é **`dados/bronze/pnadc_por_uf.csv`**, com 27 linhas. Cada execução completa atualiza esse mesmo arquivo. Na linha de uma UF, `populacao_total` contém o total, `idade_018` contém a estimativa de pessoas de 18 anos, `escolaridade_superior_completo` contém a estimativa de pessoas com ensino superior completo e `renda_total_de` contém a estimativa de pessoas em domicílios com renda total até R$ 1.912,92.

Para consultar, por exemplo, o quarto trimestre de 2024 e escolher o arquivo de destino, execute

```powershell
python scripts/extrair_populacao_pnadc.py --periodo 202404 --saida dados/2024_T4.csv
```

Um caminho relativo em `--saida` parte da pasta atual do terminal. As pastas necessárias são criadas na gravação. Use `--help` para ver as opções.

## O que a estimativa mede

A população-alvo inclui os moradores de todas as idades em domicílios particulares permanentes na área de abrangência da pesquisa. Isso inclui crianças menores de 14 anos. Como a PNAD Contínua é amostral, o total representa uma estimativa. O IBGE já aplicou os pesos da pesquisa aos resultados agregados usados aqui. [Notas metodológicas da PNAD Contínua](https://ftp.ibge.gov.br/Trabalho_e_Rendimento/Pesquisa_Nacional_por_Amostra_de_Domicilios_continua/Notas_metodologicas/notas_metodologicas.pdf)

O recorte usa trimestres civis para comparar todas as UFs no mesmo intervalo. Os finais `01`, `02`, `03` e `04` correspondem, respectivamente, a janeiro–março, abril–junho, julho–setembro e outubro–dezembro. Assim, `202404` identifica outubro a dezembro de 2024. [Divulgações da PNAD Contínua](https://www.ibge.gov.br/estatisticas/sociais/populacao/9171-pesquisa-nacional-por-amostra-de-domicilios-continua-mensal.html)

## Extração do total populacional

1. O script consulta o catálogo de períodos do agregado 6462. Valida o formato dos códigos e escolhe o maior. Com `--periodo`, consulta diretamente o trimestre informado. [Períodos publicados](https://servicodados.ibge.gov.br/api/v3/agregados/6462/periodos)
2. Para esse único período, pede a variável `606` (população) nos níveis territoriais `N3[all]` (UFs) e `N1[all]` (Brasil). A consulta é feita em uma única requisição de valores. [Metadados da tabela e das variáveis](https://servicodados.ibge.gov.br/api/v3/agregados/6462/metadados)
3. Confere a variável, a unidade “Mil pessoas”, os 27 códigos de UF, o registro nacional e a presença de um valor inteiro positivo para cada localidade. Símbolos de indisponibilidade, duplicatas e cobertura incompleta interrompem a publicação do CSV.
4. Conserva o valor em milhares e multiplica por 1.000 para expressá-lo em pessoas. Por exemplo, um valor ilustrativo de 123 mil corresponde a 123.000 pessoas. A conversão preserva a precisão da fonte. O total nacional exibido vem diretamente do registro Brasil. O arredondamento em milhares pode produzir diferença entre esse total e a soma das UFs.
5. Ordena as linhas pelo código da UF e grava primeiro um arquivo temporário na pasta de destino. O CSV definitivo é substituído depois de concluída a escrita.

## Dicionário do CSV com `--somente-total`

No modo `--somente-total`, o arquivo padrão é `dados/populacao_uf_AAAA0T.csv` e tem uma linha por UF. Os CSVs usam UTF-8 com marca de codificação (BOM), ponto e vírgula como delimitador e números inteiros sem separador de milhar.

| Coluna | Significado |
| --- | --- |
| `periodo` | Trimestre de referência no formato AAAA0T. |
| `codigo_uf` | Código territorial de dois dígitos do IBGE. |
| `sigla_uf` | Sigla da UF correspondente ao código, incluindo DF. |
| `nome_uf` | Nome da UF devolvido pelo IBGE. |
| `populacao_mil_pessoas` | Estimativa na unidade publicada pelo SIDRA. |
| `populacao_pessoas` | Estimativa em pessoas, equivalente à coluna anterior multiplicada por 1.000. |
| `extraido_em_utc` | Data e hora UTC da consulta, em formato ISO 8601. |
| `url_fonte` | URL da consulta com a tabela, o trimestre, a variável e os níveis geográficos. |

## Conferência e reprodução

Para conferir uma UF, abra a tabela 6462, escolha a variável **População**, o mesmo trimestre e a UF desejada. Multiplique o resultado em **Mil pessoas** por 1.000 e compare com `populacao_total` na linha da UF. No modo `--somente-total`, compare o valor em milhares diretamente com `populacao_mil_pessoas`. Para conferir o valor nacional impresso no terminal, selecione **Brasil** e multiplique o valor publicado por 1.000. A coluna `fonte_populacao` aponta para a consulta ao SIDRA. [Conferir no SIDRA](https://sidra.ibge.gov.br/tabela/6462)

O IBGE pode revisar uma série histórica. Para reproduzir uma análise com os números originalmente usados, conserve o CSV e seu horário de extração. Para buscar a versão atualizada da mesma referência, execute novamente com `--periodo` e escolha outro nome em `--saida` se quiser comparar versões.

Se a execução indicar falha de conexão, verifique o acesso ao serviço do IBGE. Para um período sem dados, confira o código no catálogo. Se a cobertura estiver incompleta, consulte novamente após a atualização do serviço. Em caso de erro de escrita no Windows, feche o CSV em outros programas e verifique a permissão da pasta. A execução sinaliza falha com código diferente de zero e preserva o CSV anterior quando a extração falha.

## CSV consolidado

A chave da base é `codigo_uf`. Todas as contagens são estimativas de pessoas. Para localizar um resultado, selecione a linha da UF e a coluna da categoria desejada.

O trimestre do perfil vem da tabela 6462. Para a renda, o script consulta os anos publicados na tabela 7521, do tema Rendimento de todas as fontes, e escolhe o mais recente até o ano do trimestre selecionado. A contagem por faixa vem dos microdados anuais. É possível fixar as duas referências para reproduzir a seleção. [Períodos anuais da tabela 7521](https://servicodados.ibge.gov.br/api/v3/agregados/7521/periodos)

```powershell
python scripts/extrair_populacao_pnadc.py --periodo 202603 --ano-renda 2025
```

A execução completa baixa dois arquivos ZIP de microdados e seus layouts. Reserve algumas centenas de megabytes na pasta temporária e conexão para baixar ambos. O programa lê uma pessoa por vez de dentro de cada ZIP e libera o espaço temporário ao terminar. Para consultar somente a tabela de população, use `python scripts/extrair_populacao_pnadc.py --somente-total`.

### Idade e escolaridade trimestrais

O script lê os campos de largura fixa conforme o arquivo de input SAS do IBGE. Cada registro representa um morador. Para cada categoria e UF, a estimativa é a soma de `V1028`, peso trimestral calibrado dos moradores daquela categoria. [Microdados e documentação trimestrais](https://ftp.ibge.gov.br/Trabalho_e_Rendimento/Pesquisa_Nacional_por_Amostra_de_Domicilios_continua/Trimestral/Microdados/)

- **Idade** usa `V2009`, em anos completos na data de referência. A idade zero inclui os menores de um ano. A tabela contém uma coluna para cada idade observada na amostra brasileira do trimestre. Um zero indica ausência de observações naquela combinação de UF e idade. Estimativas de idades raras podem ter elevada incerteza amostral.
- **Escolaridade** usa `VD3004`, nível de instrução mais elevado alcançado, para pessoas de cinco anos ou mais. Os sete níveis são sem instrução e menos de um ano de estudo, fundamental incompleto, fundamental completo, médio incompleto, médio completo, superior incompleto e superior completo. Há colunas próprias para menores de cinco anos e para pessoas elegíveis com valor ausente. [Definições das variáveis derivadas](https://ftp.ibge.gov.br/Trabalho_e_Rendimento/Pesquisa_Nacional_por_Amostra_de_Domicilios_continua/Trimestral/Microdados/Documentacao/Definicao_variaveis_derivadas_PNADC_20200211.pdf)

### Renda domiciliar mensal total de todas as fontes

A extração usa `VD5001`, rendimento domiciliar total mensal efetivamente recebido, em reais nominais. Inclui rendimentos do trabalho e de outras fontes, como aposentadorias e benefícios, e exclui rendimentos em cartão ou tíquete transporte ou alimentação. Cada morador elegível recebe a classe do seu domicílio, inclusive crianças. O programa arredonda o valor da renda ao centavo mais próximo, com meio centavo arredondado para cima, e aplica os cortes acima. Renda zero entra em DE. Valores ausentes de moradores elegíveis entram em `renda_sem_informacao`. Os códigos 17, 18 e 19 de `V2005`, correspondentes a pensionista, empregado doméstico e parente do empregado doméstico, entram em `renda_fora_do_universo`. Aqui, pensionista é uma condição de moradia. [Definição de VD5001 e VD5002 no IBGE](https://ftp.ibge.gov.br/Trabalho_e_Rendimento/Pesquisa_Nacional_por_Amostra_de_Domicilios_continua/Trimestral/Microdados/Documentacao/Definicao_variaveis_derivadas_PNADC_20200211.pdf)

Cada pessoa contribui uma vez com o peso anual calibrado `V1032`. Para o ano selecionado, a extração compara as datas dos ZIPs nos índices da 1ª e da 5ª visitas e usa uma única visita nos quatro trimestres. Se só houver uma, usa a disponível. Em empate de data, prioriza a 5ª visita. O programa verifica a presença de todos os trimestres em cada UF. Para cada ano e visita, seleciona a revisão mais recente disponível do ZIP e do layout no diretório do IBGE. [Microdados por visita](https://ftp.ibge.gov.br/Trabalho_e_Rendimento/Pesquisa_Nacional_por_Amostra_de_Domicilios_continua/Anual/Microdados/Visita/) · [Nota técnica sobre rendimento de todas as fontes](https://www.ibge.gov.br/biblioteca/visualizacao/livros/liv102176.pdf)

### Colunas e conferência das distribuições

| Coluna ou conjunto de colunas | Interpretação |
| --- | --- |
| `codigo_uf`, `sigla_uf`, `nome_uf` | Identificação da UF. |
| `trimestre_populacao_idade_escolaridade` | Trimestre civil no formato AAAA0T. |
| `ano_renda`, `visita_renda` | Ano e visita da base anual de renda. |
| `populacao_total` | População trimestral estimada, em pessoas. |
| `renda_total_*` | Uma coluna para cada uma das seis faixas em reais. Somam-se a elas as colunas `renda_sem_informacao` e `renda_fora_do_universo`. |
| `escolaridade_*` | Uma coluna para cada nível de instrução e para as categorias de cobertura descritas acima. |
| `idade_NNN` | Uma coluna para cada idade observada no Brasil, em anos completos, com três dígitos. |
| `fonte_populacao`, `fonte_perfil`, `fonte_renda`, `layout_renda` | Endereços da consulta do total, dos dois ZIPs e do layout anual utilizados. |
| `coleta_populacao_utc`, `coleta_perfil_utc`, `coleta_renda_utc` | Horários UTC de obtenção ou processamento de cada fonte. |

Para conferir o total trimestral de uma UF, some as colunas de idade **ou** as colunas de escolaridade. Antes do arredondamento de cada categoria para pessoas inteiras, cada soma precisa reproduzir o total SIDRA da UF com tolerância de 500 pessoas, correspondente à publicação em milhares. Para o total anual de renda, some as oito colunas de renda. Para calcular a participação entre pessoas com renda classificada, use apenas as seis faixas. Cada distribuição conta os moradores segundo uma característica. Somar as três distribuições produziria múltiplas contagens.

Se uma fonte estiver indisponível ou a validação falhar, a execução completa para antes de publicar os resultados da extração. O CSV consolidado é publicado em uma única substituição após a validação das fontes. Em caso de falha de escrita, como um arquivo aberto no Excel, feche-o e repita a execução com os mesmos períodos.
