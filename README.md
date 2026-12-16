# IT Company · Pipeline medalhão no Databricks + Dashboard Power BI

Projeto de engenharia de dados de ponta a ponta para uma **empresa fictícia de outsourcing de TI**: geração de dados sintéticos, arquitetura medalhão no **Databricks** (PySpark, Delta Lake, Unity Catalog, Lakeflow Pipelines) e consumo em **Power BI**.

> **Aviso:** todos os dados são **sintéticos** (gerados com Faker/Pandas) e a empresa e os clientes são fictícios.

## Contexto e desafio

A empresa atende clientes sem departamento de TI próprio: e-commerces, redes de lojas e casas de apostas. Em 2025 investiu na capacitação dos colaboradores e, em 2026, os contratos ficaram mais completos, com mais serviços por cliente. A gestão precisava enxergar:

- onde o orçamento de TI é gasto e como o realizado se compara ao orçado;
- como contratos e faturamento evoluíram;
- quais categorias de serviço cada contrato contém.

Os dados chegavam com duplicidades, nulos, erros de digitação e serviços sem classificação.

## Arquitetura

```
Geração de dados sintéticos (Python / Faker / Pandas)
        │
        ▼
Bronze  (CSV carregado no Unity Catalog · catálogo itcompany)
        │
        ▼
Silver  (PySpark: limpo, tipado, deduplicado, validado)
        │
        ▼
Gold    (Lakeflow Pipelines: dim_contratos, fato_faturamento, dim_calendario…)
        │
        ▼
Modelo semântico e dashboard (Power BI)

Qualidade: tabelas de rejeitados com o motivo e conciliação entre fato e resumo mensal
```

## Estrutura do repositório

```
├── 01_geracao_dados/
│   ├── gerar_dados_ti.py                  # colaboradores, orçamento e despesas de TI
│   └── gerar_faturamento_contratos.py     # contratos, faturamento e comparativo com TI
├── 02_databricks/
│   ├── bronze_silver/                     # limpeza, tipagem e deduplicação (etl.py, silver_to_gold.py)
│   └── gold/
│       ├── f_contrator_silver.py          # dim_contratos + categorias de serviço
│       ├── tratar_faturamento_powerbi.py  # fato_faturamento, faturamento_mensal, dim_calendario
│       └── dim_calendario_colunas.py      # dim_calendario_pbi (colunas de ordenação do Power BI)
├── 03_powerbi/                            # modelo semântico (.pbip) 
├── docs/                                  # diagrama e prints do dashboard
├── data_amostra/                          
├── requirements.txt
└── README.md
```

## Dados gerados

| Script | Arquivos de saída |
|---|---|
| `gerar_dados_ti.py` | `dados_colaboradores.csv`, `dados_orcamento_empresa.csv`, `orcamento_departamentos.csv` |
| `gerar_faturamento_contratos.py` | `dados_contratos.csv`, `dados_faturamento.csv`, `faturamento_mensal.csv`, `faturamento_vs_ti.csv` |

Regras de negócio simuladas, entre outras:
- orçamento e realizado de TI por departamento e mês, com 2025 menor que 2026;
- licenças de software com quantidade igual ao tamanho da equipe e contratos com valor fixo;
- viagens somente em 2026, e capacitações (cursos, palestras, bolsas) em 2025;
- contratos de casas de apostas em moeda estrangeira (USD/EUR), com câmbio variável por mês;
- crescimento de contratos ao longo de 2025 e 2026, incluindo não renovações.

Os scripts validam as regras com uma função de checagem e repetem a geração com outra semente até que todas passem.

## Tabelas do schema gold

| Tabela | Descrição |
|---|---|
| `dim_contratos` | um registro por contrato, com `servico_1..4`, `categoria_servico_1..4`, `qtd_servicos`, `qtd_categorias` |
| `contratos_servicos` | uma linha por contrato e serviço, com a categoria |
| `dim_categoria_servico` | as 7 categorias de serviço de outsourcing de TI |
| `dim_servico` | serviço → categoria (regra editável no código) |
| `dim_segmentacao_servicos` | segmentos e serviços dos contratos ativos |
| `contratos_rejeitados` | contratos descartados na validação, com o motivo |
| `fato_faturamento`, `faturamento_mensal` | faturas e resumo mensal |
| `faturamento_rejeitados`, `faturamento_conciliacao` | qualidade: rejeições e conciliação fato × mensal |
| `dim_calendario`, `dim_calendario_pbi` | calendário com colunas de ordenação para o Power BI |

## Stack

Databricks · PySpark · Delta Lake · Unity Catalog · Lakeflow Pipelines · Python · Pandas · Faker · SQL · Power BI

## Autora

**Mabilly Nascimento**  · [LinkedIn](www.linkedin.com/in/mabilly-nascimento)
