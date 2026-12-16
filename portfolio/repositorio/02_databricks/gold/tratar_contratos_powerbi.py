# Lakeflow pipeline (Python): trata dados_contratos.csv e publica a dimensão de contratos
# para o Power BI, com a coluna "servicos" separada em servico_1, servico_2, ... e a
# contagem de serviços por contrato.
#
# Tabelas geradas:
#   dim_contratos          um registro por contrato
#   contratos_rejeitados   contratos descartados na validação, com o motivo
from pyspark import pipelines as dp
from pyspark.sql import functions as F

# ----------------------------------------------------------------------------
# Configuração
# ----------------------------------------------------------------------------
CATALOG = "itcompany"
SCHEMA = "gold"          # o schema precisa existir antes de rodar a pipeline

# Pasta onde o CSV está (Volume do Unity Catalog). Ajuste para o seu caminho.
PASTA_ENTRADA = "/Volumes/itcompany/bronze/raw"
ARQ_CONTRATOS = f"{PASTA_ENTRADA}/dados_contratos.csv"

T_CONTRATOS = f"{CATALOG}.{SCHEMA}.dim_contratos"
T_REJEITADOS = f"{CATALOG}.{SCHEMA}.contratos_rejeitados"

# Nº de colunas servico_N. Na pipeline não dá para descobrir o máximo olhando os dados
# (isso exigiria uma ação), então fica fixo. Hoje o maior contrato tem 4 serviços.
# Se algum dia houver mais, aumente este valor: qtd_servicos já conta todos os serviços,
# e o teste no fim do arquivo (contratos_rejeitados) avisa se faltar coluna.
MAX_SERVICOS = 4
SEPARADOR_SERVICOS = r"\s*\+\s*"      # "+" com ou sem espaços ao redor


# ----------------------------------------------------------------------------
# Funções auxiliares (só montam DataFrames, sem ações)
# ----------------------------------------------------------------------------
def ler_csv(caminho: str):
    """Lê tudo como texto e limpa o BOM (﻿) do nome das colunas."""
    df = (spark.read.format("csv")
          .option("header", True)
          .option("encoding", "UTF-8")
          .load(caminho))
    return df.toDF(*[c.replace("﻿", "").strip() for c in df.columns])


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
        ler_csv(ARQ_CONTRATOS),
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


# ----------------------------------------------------------------------------
# Tabelas
# ----------------------------------------------------------------------------
@dp.table(name=T_CONTRATOS, comment="Contratos tratados, com serviços separados e quantidade de serviços")
def dim_contratos():
    validos = contratos_com_motivo().where(F.col("motivo_rejeicao").isNull()).drop("motivo_rejeicao")
    c = separar_servicos(validos)
    c = (c
         .withColumn("contrato_ativo", F.col("data_fim").isNull())
         .withColumn("mes_referencia_inicio", F.trunc("data_inicio", "MM")))   # relaciona com dim_calendario

    colunas_servicos = [f"servico_{i}" for i in range(1, MAX_SERVICOS + 1)]
    return c.select(
        "ID_contrato", "cliente", "segmento", "tipo_contrato", "origem", "status", "contrato_ativo",
        "servicos", *colunas_servicos, "qtd_servicos",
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
