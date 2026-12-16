# Lakeflow pipeline (Python): trata dados_contratos.csv e publica a dimensão de contratos
# para o Power BI, com a coluna "servicos" separada em servico_1, servico_2, ... e a
# contagem de serviços por contrato.
#
# Tabelas geradas:
#   dim_contratos             um registro por contrato (agora com a categoria de cada serviço)
#   contratos_rejeitados      contratos descartados na validação, com o motivo
#   dim_categoria_servico     as 7 categorias de serviço de outsourcing de TI (arquivo .txt)
#   dim_servico               serviço -> categoria (usada para categorizar as colunas servico_N)
#   dim_segmentacao_servicos  segmentos x serviços dos contratos ativos (arquivo data_contratos.csv)
#   contratos_servicos        1 linha por contrato x serviço (para os visuais de "onde o gasto é usado")
from functools import reduce

from pyspark import pipelines as dp
from pyspark.sql import functions as F

# ----------------------------------------------------------------------------
# Configuração
# ----------------------------------------------------------------------------
CATALOG = "itcompany"
SCHEMA = "gold"          # o schema precisa existir antes de rodar a pipeline

# Fonte: tabela de origem criada pelo upload do CSV dados_contratos.csv (Unity Catalog)
T_ORIGEM = f"{CATALOG}.bronze.dados_contratos"

T_CONTRATOS = f"{CATALOG}.{SCHEMA}.dim_contratos"
T_REJEITADOS = f"{CATALOG}.{SCHEMA}.contratos_rejeitados"

# Nº de colunas servico_N. Na pipeline não dá para descobrir o máximo olhando os dados
# (isso exigiria uma ação), então fica fixo. Hoje o maior contrato tem 4 serviços.
# Se algum dia houver mais, aumente este valor: qtd_servicos já conta todos os serviços,
# e o teste no fim do arquivo (contratos_rejeitados) avisa se faltar coluna.
MAX_SERVICOS = 4
SEPARADOR_SERVICOS = r"\s*\+\s*"      # "+" com ou sem espaços ao redor

# ----------------------------------------------------------------------------
# Referências embutidas no código (substituem os arquivos .txt e .csv: não precisa subir nada)
# ----------------------------------------------------------------------------
T_CATEGORIAS = f"{CATALOG}.{SCHEMA}.dim_categoria_servico"
T_SERVICOS = f"{CATALOG}.{SCHEMA}.dim_servico"
T_SEGMENTACAO = f"{CATALOG}.{SCHEMA}.dim_segmentacao_servicos"
T_CONTRATOS_SERVICOS = f"{CATALOG}.{SCHEMA}.contratos_servicos"

SEM_CATEGORIA = "Não categorizado"

# Categorias de serviço de outsourcing (Serviços_oferecidos_por_outsourcing.txt)
# (categoria_servico, descricao, como_o_bot_entra)
CATEGORIAS = [
    ("Service Desk / Help Desk terceirizado",
     "Foco no atendimento a chamados, suporte ao usuário e resolução de problemas do dia a dia.",
     None),
    ("Staff Augmentation",
     "Profissionais de TI dedicados, alocados na operação ou em projetos do cliente.",
     None),
    ("Consultoria de TI / Fábrica de software",
     "Projetos específicos, implantação de sistemas ou desenvolvimento sob demanda.",
     None),
    ("BPO (Business Process Outsourcing)",
     "Terceirização de processos que não são a atividade-fim, como suporte e relacionamento pós-venda.",
     "Triagem automatizada em SAC, pedidos e atendimento N1."),
    ("SaaS (Software as a Service) / CPaaS",
     "Software na nuvem, contratado como serviço.",
     "Aluguel da plataforma de chatbot."),
    ("Desenvolvimento de Software Sob Demanda (Fábrica de Software)",
     "Solução exclusiva, construída sob medida para o cliente.",
     "Integrações complexas ou IA sob medida."),
    ("Serviços Gerenciados de TI (MSP - Managed Services Provider)",
     "Gestão, manutenção e evolução contínua do ambiente ou da solução.",
     "A \"cura\" (manutenção e evolução contínua) do bot."),
]

# Serviços prestados aos contratos
S_SITE = "Site e e-commerce"
S_LOGISTICA = "Serviço logístico (gestão de entregas)"
S_BOT = "BOT de pós-venda"
S_GERENCIAMENTO = "Gerenciamento de e-commerce"
S_SITE_APOSTAS = "Criação, hospedagem e gestão do site de apostas"
S_SITE_BRASIL = "Criação, hospedagem e gestão do site no Brasil"
S_ATENDIMENTO = "atendimento ao time do Brasil"

# Serviço -> categoria. É a ÚNICA regra de categorização: para mudar a classificação,
# troque a categoria aqui (use os nomes exatos da lista CATEGORIAS) e rode a pipeline.
SERVICO_CATEGORIA = {
    S_SITE: "Desenvolvimento de Software Sob Demanda (Fábrica de Software)",
    S_LOGISTICA: "BPO (Business Process Outsourcing)",
    S_BOT: "BPO (Business Process Outsourcing)",
    S_GERENCIAMENTO: "Serviços Gerenciados de TI (MSP - Managed Services Provider)",
    S_SITE_APOSTAS: "Serviços Gerenciados de TI (MSP - Managed Services Provider)",
    S_SITE_BRASIL: "Serviços Gerenciados de TI (MSP - Managed Services Provider)",
    S_ATENDIMENTO: "Service Desk / Help Desk terceirizado",
}

# Segmentação dos contratos ativos (data_contratos.csv): (segmento, servico_1..servico_4)
SEGMENTACAO_ATIVOS = [
    ('E-commerce (loja)', S_BOT, None, None, None),
    ('E-commerce (loja)', S_BOT, S_GERENCIAMENTO, None, None),
    ('Rede de lojas', S_BOT, S_GERENCIAMENTO, None, None),
    ('Casa de apostas', S_SITE_APOSTAS, None, None, None),
    ('Casa de apostas (exterior)', S_SITE_BRASIL, S_ATENDIMENTO, None, None),
    ('E-commerce (loja)', S_GERENCIAMENTO, None, None, None),
    ('E-commerce (loja)', S_LOGISTICA, None, None, None),
    ('E-commerce (loja)', S_LOGISTICA, S_BOT, None, None),
    ('Rede de lojas', S_LOGISTICA, S_BOT, None, None),
    ('E-commerce (loja)', S_LOGISTICA, S_BOT, S_GERENCIAMENTO, None),
    ('Rede de lojas', S_LOGISTICA, S_BOT, S_GERENCIAMENTO, None),
    ('E-commerce (loja)', S_LOGISTICA, S_GERENCIAMENTO, None, None),
    ('Rede de lojas', S_LOGISTICA, S_GERENCIAMENTO, None, None),
    ('E-commerce (loja)', S_SITE, None, None, None),
    ('E-commerce (loja)', S_SITE, S_BOT, None, None),
    ('Rede de lojas', S_SITE, S_BOT, None, None),
    ('E-commerce (loja)', S_SITE, S_BOT, S_GERENCIAMENTO, None),
    ('Rede de lojas', S_SITE, S_BOT, S_GERENCIAMENTO, None),
    ('Rede de lojas', S_SITE, S_GERENCIAMENTO, None, None),
    ('E-commerce (loja)', S_SITE, S_LOGISTICA, None, None),
    ('Rede de lojas', S_SITE, S_LOGISTICA, None, None),
    ('E-commerce (loja)', S_SITE, S_LOGISTICA, S_BOT, None),
    ('Rede de lojas', S_SITE, S_LOGISTICA, S_BOT, None),
    ('Rede de lojas', S_SITE, S_LOGISTICA, S_BOT, S_GERENCIAMENTO),
    ('E-commerce (loja)', S_SITE, S_LOGISTICA, S_GERENCIAMENTO, None),
    ('Rede de lojas', S_SITE, S_LOGISTICA, S_GERENCIAMENTO, None),
]


# ----------------------------------------------------------------------------
# Funções auxiliares (só montam DataFrames, sem ações)
# ----------------------------------------------------------------------------
def limpar_texto(df, colunas):
    """Tira espaços sobrando e transforma texto vazio em nulo."""
    for c in colunas:
        df = df.withColumn(c, F.trim(F.regexp_replace(F.col(c), r"\s+", " ")))
        df = df.withColumn(c, F.when(F.col(c) == "", None).otherwise(F.col(c)))
    return df


def converter(coluna: str, tipo: str):
    """Conversão segura: valor inválido vira nulo (e é rejeitado depois), sem derrubar a pipeline."""
    return F.expr(f"try_cast(`{coluna}` as {tipo})")


def contratos_com_motivo():
    """Contratos limpos, sem duplicados, com a coluna motivo_rejeicao (nula = contrato válido)."""
    c = limpar_texto(
        spark.read.table(T_ORIGEM),
        ["ID_contrato", "cliente", "segmento", "servicos", "tipo_contrato", "origem", "moeda", "status"],
    )
    c = (c
        .withColumn("ID_contrato", F.upper("ID_contrato"))
        .withColumn("moeda", F.upper("moeda"))
        .withColumn("valor_mensal_moeda", converter("valor_mensal_moeda", "decimal(18,2)"))
        .withColumn("valor_mensal_brl_inicial", converter("valor_mensal_brl_inicial", "decimal(18,2)"))
        .withColumn("data_inicio", converter("data_inicio", "date"))
        .withColumn("data_fim", converter("data_fim", "date"))          # vazio = contrato sem fim (nulo)
        .withColumn("safra", converter("safra", "int"))
        .withColumn("dia_cobranca", converter("dia_cobranca", "int"))
        .dropDuplicates()
        .dropDuplicates(["ID_contrato"]))

    motivo = (
        F.when(F.col("ID_contrato").isNull(), "ID_contrato nulo")
         .when(F.col("data_inicio").isNull(), "data_inicio inválida")
         .when(~F.col("moeda").isin("BRL", "USD", "EUR"), "moeda desconhecida")
         .when(F.col("valor_mensal_moeda").isNull() | (F.col("valor_mensal_moeda") <= 0), "valor_mensal_moeda inválido")
         .when(F.col("valor_mensal_brl_inicial").isNull() | (F.col("valor_mensal_brl_inicial") <= 0), "valor_mensal_brl_inicial inválido")
         .when(F.col("data_fim").isNotNull() & (F.col("data_fim") < F.col("data_inicio")), "data_fim anterior à data_inicio")
    )
    return c.withColumn("motivo_rejeicao", motivo)


def separar_servicos(df):
    """servicos -> servico_1 ... servico_N + qtd_servicos (nº de serviços do contrato)."""
    lista = F.filter(F.split(F.col("servicos"), SEPARADOR_SERVICOS), lambda s: F.trim(s) != "")
    for i in range(1, MAX_SERVICOS + 1):
        # try_element_at devolve nulo quando o serviço i não existe
        df = df.withColumn(f"servico_{i}", F.trim(F.try_element_at(lista, F.lit(i))))
    # nº de serviços do contrato (0 quando a coluna servicos vem vazia)
    return df.withColumn("qtd_servicos", F.greatest(F.coalesce(F.size(lista), F.lit(0)), F.lit(0)))


def categorizar_servicos(df):
    """servico_N -> categoria_servico_N, qtd_categorias e categorias_servico (lista única, em ordem alfabética)."""
    # chaves em minúsculas e sem espaços sobrando, para o casamento não depender de maiúsculas
    pares = []
    for servico, categoria in SERVICO_CATEGORIA.items():
        pares += [F.lit(servico.strip().lower()), F.lit(categoria)]
    mapa = F.create_map(*pares)

    for i in range(1, MAX_SERVICOS + 1):
        servico = F.col(f"servico_{i}")
        df = df.withColumn(
            f"categoria_servico_{i}",
            F.when(servico.isNull(), F.lit(None).cast("string"))
             .otherwise(F.coalesce(F.try_element_at(mapa, F.lower(F.trim(servico))), F.lit(SEM_CATEGORIA))),
        )
    cats = F.array(*[F.col(f"categoria_servico_{i}") for i in range(1, MAX_SERVICOS + 1)])
    unicas = F.array_sort(F.array_distinct(F.filter(cats, lambda c: c.isNotNull())))
    return (df
            .withColumn("qtd_categorias", F.size(unicas))
            .withColumn("categorias_servico", F.when(F.size(unicas) > 0, F.concat_ws("; ", unicas))))


def contratos_validos():
    """Contratos válidos já com serviços separados e categorizados (usado por mais de uma tabela)."""
    validos = contratos_com_motivo().where(F.col("motivo_rejeicao").isNull()).drop("motivo_rejeicao")
    return categorizar_servicos(separar_servicos(validos))


# ----------------------------------------------------------------------------
# Tabelas
# ----------------------------------------------------------------------------
@dp.table(name=T_CONTRATOS, comment="Contratos tratados, com serviços separados, categorias de serviço e quantidades")
def dim_contratos():
    c = (contratos_validos()
         .withColumn("contrato_ativo", F.col("data_fim").isNull())
         .withColumn("mes_referencia_inicio", F.trunc("data_inicio", "MM")))   # relaciona com dim_calendario

    colunas_servicos = [f"servico_{i}" for i in range(1, MAX_SERVICOS + 1)]
    colunas_categorias = [f"categoria_servico_{i}" for i in range(1, MAX_SERVICOS + 1)]
    return c.select(
        "ID_contrato", "cliente", "segmento", "tipo_contrato", "origem", "status", "contrato_ativo",
        "servicos", *colunas_servicos, "qtd_servicos",
        *colunas_categorias, "qtd_categorias", "categorias_servico",
        "moeda", "valor_mensal_moeda", "valor_mensal_brl_inicial",
        "data_inicio", "mes_referencia_inicio", "data_fim", "safra", "dia_cobranca",
    )


@dp.table(name=T_REJEITADOS, comment="Contratos descartados na validação, com o motivo")
def contratos_rejeitados():
    rejeitados = contratos_com_motivo().where(F.col("motivo_rejeicao").isNotNull())

    # contratos com mais serviços do que colunas servico_N também entram aqui, para não perder dado em silêncio
    excesso = (separar_servicos(contratos_com_motivo().where(F.col("motivo_rejeicao").isNull()))
               .where(F.col("qtd_servicos") > MAX_SERVICOS)
               .select(*contratos_com_motivo().columns[:-1])
               .withColumn("motivo_rejeicao", F.lit(f"mais de {MAX_SERVICOS} serviços: aumente MAX_SERVICOS")))
    return rejeitados.unionByName(excesso)


# ----------------------------------------------------------------------------
# Tabelas de referência e tabela longa (schema gold)
# ----------------------------------------------------------------------------
@dp.table(name=T_CATEGORIAS, comment="Categorias de serviço de outsourcing de TI")
def dim_categoria_servico():
    return spark.createDataFrame(
        CATEGORIAS, "categoria_servico string, descricao string, como_o_bot_entra string"
    )


@dp.table(name=T_SERVICOS, comment="Serviço prestado -> categoria de serviço")
def dim_servico():
    linhas = [(s, c) for s, c in SERVICO_CATEGORIA.items()]
    return spark.createDataFrame(linhas, "servico string, categoria_servico string")


@dp.table(name=T_SEGMENTACAO, comment="Segmentação e serviços dos contratos ativos (data_contratos.csv)")
def dim_segmentacao_servicos():
    df = spark.createDataFrame(
        SEGMENTACAO_ATIVOS,
        "segmento string, servico_1 string, servico_2 string, servico_3 string, servico_4 string",
    )
    qtd = sum((F.col(f"servico_{i}").isNotNull().cast("int") for i in range(1, MAX_SERVICOS + 1)), F.lit(0))
    return categorizar_servicos(df.withColumn("qtd_servicos", qtd))


@dp.table(name=T_CONTRATOS_SERVICOS, comment="Uma linha por contrato x serviço, com a categoria do serviço")
def contratos_servicos():
    base = contratos_validos()
    partes = [
        base.where(F.col(f"servico_{i}").isNotNull()).select(
            "ID_contrato", "cliente", "segmento", "data_inicio", "safra",
            F.lit(i).alias("ordem_servico"),
            F.col(f"servico_{i}").alias("servico"),
            F.col(f"categoria_servico_{i}").alias("categoria_servico"),
        )
        for i in range(1, MAX_SERVICOS + 1)
    ]
    return reduce(lambda a, b: a.unionByName(b), partes)
