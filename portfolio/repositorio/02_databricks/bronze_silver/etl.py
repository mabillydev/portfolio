# ETL Bronze -> Silver: dados_orcamento_empresa  ->  cleaned_silver_orc_data
#
# Etapas:
#   1. Verificação e correção de erros de digitação (espaços, caixa, acentos, variações raras)
#   2. Correção de nulos (Centro_Custo e ID_despesa)
#   3. Verificação e remoção de linhas duplicadas
#   4. Escrita da tabela nova "cleaned_silver_orc_data" (a tabela de origem NÃO é alterada)
#
# Reexecute sempre que um novo dataset for carregado na tabela de origem:
# as regras de correção são derivadas do próprio dataset.
import difflib
import re
import unicodedata

from pyspark.sql import functions as F

# ----------------------------------------------------------------------------
# Configuração
# ----------------------------------------------------------------------------
CATALOG = "dataegeneering"
SCHEMA = "porfolio"
SRC_TABLE = f"{CATALOG}.{SCHEMA}.dados_orcamento_empresa"
DEST_TABLE = f"{CATALOG}.{SCHEMA}.cleaned_silver_orc_data"

TEXT_COLS = ["Centro_Custo", "departamento", "Região", "descricao_despesa"]

# Correção de digitação: um valor só vira outro se for MUITO parecido (>= MIN_SIMILARITY)
# e MUITO mais raro que o valor correto (<= RARE_RATIO das ocorrências dele).
# O limite de raridade evita juntar itens legítimos parecidos, como "(2 diárias)" e "(3 diárias)".
MIN_SIMILARITY = 0.85
RARE_RATIO = 0.05

df = spark.table(SRC_TABLE)
rows_raw = df.count()
print(f"Linhas na origem ({SRC_TABLE}): {rows_raw:,}")


# ============================================================================
# 1. ERROS DE DIGITAÇÃO
# ============================================================================
def _fold(s: str) -> str:
    """Minúsculas, sem acentos e sem espaços repetidos (só para comparar)."""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", s).strip().lower()


def build_typo_map(frame, col: str) -> dict:
    """Mapeia variações raras e muito parecidas para o valor mais frequente."""
    rows = [
        (r[col], r["n"])
        for r in frame.where(F.col(col).isNotNull()).groupBy(col).agg(F.count("*").alias("n")).collect()
    ]
    rows.sort(key=lambda x: -x[1])

    canon, mapping = [], {}
    for val, n in rows:
        best, best_score = None, 0.0
        for cval, cn in canon:
            mesmo_texto = _fold(val) == _fold(cval)          # só caixa/acento/espaço diferente
            if not mesmo_texto and n > cn * RARE_RATIO:
                continue
            score = 1.0 if mesmo_texto else difflib.SequenceMatcher(None, _fold(val), _fold(cval)).ratio()
            if score > best_score:
                best, best_score = cval, score
        if best is not None and best_score >= MIN_SIMILARITY:
            mapping[val] = best
        else:
            canon.append((val, n))
    return mapping


# 1a. Limpeza básica: espaços nas pontas/duplicados; texto vazio vira nulo
for c in TEXT_COLS:
    df = df.withColumn(c, F.trim(F.regexp_replace(F.col(c).cast("string"), r"\s+", " ")))
    df = df.withColumn(c, F.when(F.col(c) == "", None).otherwise(F.col(c)))

# 1b. Variações de digitação
print("\n--- Erros de digitação encontrados ---")
total_typos = 0
for c in TEXT_COLS:
    mapping = build_typo_map(df, c)
    if mapping:
        afetadas = df.where(F.col(c).isin(list(mapping))).count()
        total_typos += afetadas
        print(f"{c}: {len(mapping)} variações, {afetadas:,} linhas corrigidas")
        for errado, certo in mapping.items():
            print(f"   '{errado}'  ->  '{certo}'")
        map_expr = F.create_map(*[F.lit(x) for kv in mapping.items() for x in kv])
        df = df.withColumn(c, F.coalesce(map_expr[F.col(c)], F.col(c)))
    else:
        print(f"{c}: nenhuma variação encontrada")
print(f"Total de linhas com texto corrigido: {total_typos:,}")

# 1c. Verificações de valores inválidos (apenas relatório, nada é removido)
print("\n--- Valores inválidos (apenas relatório) ---")
checks = {
    "valor_despesa nulo ou <= 0": F.col("valor_despesa").isNull() | (F.col("valor_despesa") <= 0),
    "quantidade nula ou <= 0": F.col("quantidade").isNull() | (F.col("quantidade") <= 0),
    "Data nula": F.col("Data").isNull(),
    "final_cartao fora do padrão de 4 dígitos": ~F.col("final_cartao").cast("string").rlike(r"^\d{4}$"),
}
for nome, cond in checks.items():
    print(f"{nome}: {df.where(cond).count():,}")

# 1d. Consistência dos mapeamentos 1:1 (depois da correção de digitação)
conflitos_cc = (df.where(F.col("Centro_Custo").isNotNull())
                  .groupBy("id_Centro_Custos").agg(F.countDistinct("Centro_Custo").alias("n"))
                  .where("n > 1").count())
conflitos_id = (df.where(F.col("ID_despesa").isNotNull())
                  .groupBy("descricao_despesa").agg(F.countDistinct("ID_despesa").alias("n"))
                  .where("n > 1").count())
print(f"id_Centro_Custos com mais de 1 Centro_Custo: {conflitos_cc}")
print(f"descricao_despesa com mais de 1 ID_despesa: {conflitos_id}")


# ============================================================================
# 2. CORREÇÃO DE NULOS
# - Centro_Custo  <- id_Centro_Custos (mapeamento 1:1 do cost center)
# - ID_despesa    <- descricao_despesa (cada descrição tem exatamente 1 ID)
# ============================================================================
nulls_before = {c: df.where(F.col(c).isNull()).count() for c in df.columns}
print("\nNulls before:", {k: v for k, v in nulls_before.items() if v > 0} or "none")

cc_map = (df.where(F.col("Centro_Custo").isNotNull())
            .groupBy("id_Centro_Custos")
            .agg(F.min("Centro_Custo").alias("Centro_Custo_ok")))

dp_map = (df.where(F.col("ID_despesa").isNotNull())
            .groupBy("descricao_despesa")
            .agg(F.min("ID_despesa").alias("ID_despesa_ok")))

cols = df.columns
df = (df
    .join(F.broadcast(cc_map), "id_Centro_Custos", "left")
    .withColumn("Centro_Custo", F.coalesce(F.col("Centro_Custo"), F.col("Centro_Custo_ok")))
    .join(F.broadcast(dp_map), "descricao_despesa", "left")
    .withColumn("ID_despesa", F.coalesce(F.col("ID_despesa"), F.col("ID_despesa_ok")))
    .drop("Centro_Custo_ok", "ID_despesa_ok")
    .select(*cols))

nulls_after = {c: df.where(F.col(c).isNull()).count() for c in df.columns}
print("Nulls after:", {k: v for k, v in nulls_after.items() if v > 0} or "none")


# ============================================================================
# 3. LINHAS DUPLICADAS (linhas idênticas em todas as colunas)
# ============================================================================
rows_before_dedup = df.count()
dups_extra = rows_before_dedup - df.dropDuplicates().count()
print(f"\n--- Duplicadas ---\nLinhas duplicadas (cópias extras): {dups_extra:,}")

if dups_extra > 0:
    print("Exemplos de linhas que aparecem mais de uma vez:")
    (df.groupBy(*df.columns).count().where("count > 1")
       .orderBy(F.desc("count")).show(10, truncate=False))

df_clean = df.dropDuplicates()


# ============================================================================
# 4. ESCRITA DA TABELA NOVA: cleaned_silver_orc_data
# ============================================================================
(df_clean.write
    .format("delta")
    .mode("overwrite")
    .option("overwriteSchema", "true")
    .saveAsTable(DEST_TABLE))

df_result = spark.table(DEST_TABLE)

print(f"\nTabela gravada: {DEST_TABLE}")
print(f"Rows origem / silver: {rows_raw:,} / {df_result.count():,}")
print("Nulls final:", {c: df_result.where(F.col(c).isNull()).count() for c in df_result.columns})

display(df_result)
