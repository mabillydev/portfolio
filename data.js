/* =====================================================================
   data.js
   ===================================================================== */

/* ---------- ABAS ---------- */
const TABS = [
  { id: "dashboard", icon: "📊", label: "Dashboards Power BI", sub: "Vendas · RH" },
  { id: "case",      icon: "🛠️", label: "Engenharia de Dados", sub: "Fabric · Databricks · GCP" },
];

/* ---------- ITENS ---------- */
const ITEMS = [

  /* ===================== DASHBOARDS POWER BI ===================== */
  {
    type: "dashboard",                      
    id: "orçamento",                            
    category: "orçamento",                      
    title: "Analise comparativa de orçamento",
    description: "Orçamento vs realizado e análise evolutiva.",
    image: "assets/img/dash01.png",         
    tags: ["Power BI", "Orçamento"],
    embedUrl: "https://app.powerbi.com/view?r=eyJrIjoiNjBhMWMzMzQtZjU0MC00Zjk5LWEzNjAtODRmYWM0NGE3NTMxIiwidCI6Ijk3YWU2MmI1LTBlOGQtNDY3Yi1iYTFlLTZkNzVlMjlmYmYyZiJ9",

    // LEGENDA
    caption: "Dados fictícios/anonimizados. Use os filtros e clique nos gráficos para interagir.",
  
  },

  /* ===================== CASES DE ENGENHARIA DE DADOS ===================== */
  
  {
    type: "case",
    id: "databricks",
    category: "Databricks",
    title: "Pipelines em Larga Escala com Databricks",
    description: "Ingestão, transformação e modelagem com Spark/PySpark e Delta Lake.",
    image: "assets/img/case-databriks.png",
    tags: ["Databricks", "PySpark"],
    context: "Uma empresa de outsourcing de TI atende clientes sem departamento próprio (e-commerces, redes de lojas e casas de apostas). Em 2025 ela investiu na capacitação dos colaboradores, e em 2026 os contratos ficaram mais completos, com mais serviços por cliente. A gestão precisava enxergar onde o orçamento de TI era gasto, como os contratos e o faturamento evoluíram e se as despesas acompanhavam o crescimento. Os dados estavam em planilhas compartilhadas, com duplicidades, nulos e erros de digitação e falta de falhas de classificação.",
    flow: `API para extração/criação de dados (Python / Faker / Pandas)
                  │
                  ▼
          Databriks (orquestração)  ──►  Bronze  (raw / Delta Lake)
                  │
                  ▼
          Databricks (Spark/PySpark)  ──►  Silver  (limpo, tipado, deduplicado)                  
                  │
                  ▼
          Modelo semântico (Power BI)  ──►  Gold  (tabelas analíticas)
                  │
                  ▼
          Consumo (Power BI / SQL Endpoint) 

          Qualidade: tabelas de rejeitados com o motivo e conciliação entre fato e resumo mensal`,
    role: ["Desenvolvimento e manutenção de pipelines com Databricks (Spark/PySpark).",
           "Scripts em Python para integração com APIs e SQL/PL-SQL para modelagem e consultas.", 
           "Desenvolvimento do modelo semântico no Power BI para consumo final dos dados.", 
           "Modelagem e construção do dashboard no Power BI."],
    stack: ["Databricks", "PySpark", "Azure Data Factory", "SQL", "Python"],
    result: "Pipelines resilientes e padronizadas, com ingestão e transformação centralizadas em Databricks, reduzindo dependência operacionais e garantindo dados seguros para analises.",
  },
  
];
