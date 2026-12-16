from pyspark import pipelines as dp
from pyspark.sql import functions as F

# ----------------------------------------------------------------------------
# Configuração
# ----------------------------------------------------------------------------
CATALOG = "itcompany"
SILVER_TABLE = f"{CATALOG}.bronze.silver_orc_data"

GOLD_CATALOG = "itcompany"
GOLD_SCHEMA = "gold"
GOLD_TABLE_25 = f"{GOLD_CATALOG}.{GOLD_SCHEMA}.gold_orc_data_25"
GOLD_TABLE_26 = f"{GOLD_CATALOG}.{GOLD_SCHEMA}.gold_orc_data_26"
DIM_CATEGORIA = f"{GOLD_CATALOG}.{GOLD_SCHEMA}.dim_categoria"

DELIMITADORES = r"\s+[-+]\s+"
MAX_PARTES = 4
MANTER_DESCRICAO_ORIGINAL = False


# ----------------------------------------------------------------------------
# Transformação comum às duas tabelas gold
# ----------------------------------------------------------------------------
def separar_descricao(df):
    """descricao_despesa -> categoria_despesa + descricao_despesa_1, _2, _3, ..."""
    partes = F.split(F.trim(F.col("descricao_despesa")), DELIMITADORES)

    df = df.withColumn("categoria_despesa", F.trim(F.try_element_at(partes, F.lit(1))))
    for i in range(1, MAX_PARTES):
        df = df.withColumn(f"descricao_despesa_{i}", F.trim(F.try_element_at(partes, F.lit(i + 1))))

    if not MANTER_DESCRICAO_ORIGINAL:
        df = df.drop("descricao_despesa")
    return df


def _filtrar_ano(ano: int):
    return (
        spark.read.table(SILVER_TABLE)
        .where(F.year(F.col("Data").cast("date")) == ano)
    )


def gold_do_ano(ano: int):
    df = separar_descricao(_filtrar_ano(ano))
    # Enriquecer com categoria_id a partir da dimensão
    dim = spark.read.table(DIM_CATEGORIA)
    return df.join(dim, on="categoria_despesa", how="left")


# ----------------------------------------------------------------------------
# Dimensão de categoria — roda primeiro (golds dependem dela)
# ----------------------------------------------------------------------------
@dp.table(name=DIM_CATEGORIA)
def dim_categoria():
    df_25 = separar_descricao(_filtrar_ano(2025)).select("categoria_despesa")
    df_26 = separar_descricao(_filtrar_ano(2026)).select("categoria_despesa")

    categorias = (
        df_25.unionByName(df_26)
        .where(F.col("categoria_despesa").isNotNull())
        .where(F.trim(F.col("categoria_despesa")) != "")
        .select(F.lower(F.trim(F.col("categoria_despesa"))).alias("categoria_despesa"))
        .distinct()
    )

    # Hash determinístico: o mesmo texto sempre gera o mesmo ID,
    # independente da ordem das linhas ou de novas categorias aparecerem.
    return categorias.withColumn("categoria_id", F.xxhash64("categoria_despesa"))


# ----------------------------------------------------------------------------
# Tabelas gold
# ----------------------------------------------------------------------------
@dp.table(name=GOLD_TABLE_25)
def gold_orc_data_25():
    return gold_do_ano(2025)


@dp.table(name=GOLD_TABLE_26)
def gold_orc_data_26():
    return gold_do_ano(2026)