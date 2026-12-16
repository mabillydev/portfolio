# Lakeflow pipeline (Python): acrescenta à dim_calendario as colunas de trimestre, semestre,
# mês abreviado e mês/ano no formato do Power BI, cada uma com a sua coluna de ordenação.
#
# Uma tabela de pipeline só pode ser definida uma vez, então este arquivo NÃO redefine a
# dim_calendario: ele lê a que já existe e publica dim_calendario_pbi (todas as colunas
# originais + as novas). No Power BI, use a dim_calendario_pbi.
# (Se preferir manter o nome dim_calendario, apague a definição dela do outro arquivo da pipeline,
#  troque T_ORIGEM para a tabela que alimenta o calendário e T_DESTINO para o nome antigo.)
from pyspark import pipelines as dp
from pyspark.sql import functions as F

CATALOG = "itcompany"
SCHEMA = "gold"          # o schema precisa existir antes de rodar a pipeline

T_ORIGEM = f"{CATALOG}.{SCHEMA}.dim_calendario"
T_DESTINO = f"{CATALOG}.{SCHEMA}.dim_calendario_pbi"

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho",
         "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


@dp.table(name=T_DESTINO, comment="dim_calendario com trimestre, semestre, mês abreviado e mês/ano + colunas de ordenação")
def dim_calendario_pbi():
    df = spark.read.table(T_ORIGEM)

    # tudo é calculado a partir de Data, para não depender das outras colunas
    ano = F.year("Data")
    mes = F.month("Data")
    trimestre = F.quarter("Data")
    semestre = F.when(mes <= 6, 1).otherwise(2)
    nome_mes = F.element_at(F.array(*[F.lit(m) for m in MESES]), mes)
    mes_abrev = F.lower(F.substring(nome_mes, 1, 3))                     # LOWER(LEFT(NomeMês, 3))

    return (df
        # [ano] & " - 1º Trimestre"
        .withColumn("trimestre_ano", F.concat(ano.cast("string"), F.lit(" - "), trimestre.cast("string"), F.lit("º Trimestre")))
        .withColumn("trimestre_ano_ordem", ano * 10 + trimestre)         # 20251, 20252, ...
        # [ano] & " - 1º Semestre"
        .withColumn("semestre_ano", F.concat(ano.cast("string"), F.lit(" - "), semestre.cast("string"), F.lit("º Semestre")))
        .withColumn("semestre_ano_ordem", ano * 10 + semestre)           # 20251, 20252, ...
        # LOWER(LEFT(NomeMês, 3))  ->  jan, fev, mar, ...
        .withColumn("mes_abreviado", mes_abrev)
        .withColumn("mes_abreviado_ordem", mes)                          # 1 a 12
        # YEAR([Data]) & "/" & FORMAT([Data], "MMM")  ->  2025/jan
        .withColumn("mes_ano", F.concat(ano.cast("string"), F.lit("/"), mes_abrev))
        .withColumn("mes_ano_ordem", ano * 100 + mes))                   # 202501, 202502, ...
