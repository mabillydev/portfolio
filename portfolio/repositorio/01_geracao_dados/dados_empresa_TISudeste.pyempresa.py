"""
Gera, em UM único script e de forma coerente entre si, os dados de TI de uma empresa
de serviços de TI (atende empresas sem departamento de TI) para 2025 e 2026:

  1) dados_colaboradores.csv      -> gestão: gestores, times e data de admissão
  2) dados_orcamento_empresa.csv  -> despesas (licenças, contratos, treinamentos, viagens)
  3) orcamento_departamentos.csv  -> orçamento mensal por departamento

História que os dados contam
  2025: empresa pequena, focada em crescer com economia. Times enxutos, treinamentos
        (bolsas de cursos tecnólogos, cursos técnicos, palestras, capacitação de gestores),
        plataformas de curso (desenvolvedor, programação, oratória, inglês). Sem viagens.
        Despesas < R$ 600 mil, bem abaixo do orçado (< R$ 1 mi).
  2026: expansão. Todos os times contratam (1 a 12 pessoas), o pacote de ferramentas cresce
        e surgem viagens a filiais e eventos. Orçamento de R$ 0,8 a 1,5 mi; o realizado
        passa do orçado, com diferença de no máximo R$ 500 mil.

Regras principais (as 19 do pedido)
  - Viagens: todo valor_despesa de viagem é único (nunca repete); só em 2026.
  - Quantidades nunca passam do tamanho do time do gestor na data do lançamento.
  - No máximo 2 eventos por mês e 2 viagens a filial por gestor (no ano).
  - final_cartao único: 7778.
  - Cada descrição tem um ID fixo de 3 dígitos (ex.: 067 = Pacote viagem evento, 2 diárias).
  - Licenças mensais: quantidade = tamanho exato do time (sempre > 10), e há licenças avulsas.
  - Contratos: valor = taxa por pessoa x tamanho do time; igual em 2025 e 2026 se o time não mudou.

Também continuam valendo: 2% de ID_despesa nulo e 3% de Centro_Custo nulo.

Requisitos: pip install pandas numpy faker
"""

from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
import pandas as pd
from faker import Faker

# ----------------------------------------------------------------------------
# Configuração
# ----------------------------------------------------------------------------
SEED = 42
MAX_TENTATIVAS = 40            # se alguma regra não fechar, tenta outra semente

ARQ_PESSOAS = "dados_colaboradores.csv"
ARQ_DESPESAS = "dados_orcamento_empresa.csv"
ARQ_ORCAMENTO = "orcamento_departamentos.csv"

FINAL_CARTAO = "7778"

INICIO_2025, FIM_2025 = date(2025, 1, 1), date(2025, 12, 31)
INICIO_2026 = date(2026, 1, 1)
FIM_2026 = min(date.today(), date(2026, 12, 31))        # 2026 "até a data atual"

PCT_ID_DESPESA_NULO = 0.02
PCT_CENTRO_CUSTO_NULO = 0.03

# Times
TIME_2025_OPCOES = [11, 12, 12, 13, 13, 14]             # sempre > 10 (licenças > 10)
CONTRATACOES_MIN, CONTRATACOES_MAX = 1, 12               # por time, em 2026
MAX_TIMES_COM_12 = 2                                     # só 1 ou 2 times contratam 12

# Viagens (somente 2026)
MAX_EVENTOS_POR_MES = 2
MAX_VIAGENS_FILIAL = 2                                   # por gestor, no ano
P_EVENTOS_NO_MES = [0.92, 0.07, 0.01]                    # prob. de 0, 1 ou 2 eventos no mês

# Metas financeiras
TETO_DESPESAS_2025 = 600_000
ORC_2025_MAX = 1_000_000
ORC_2026_MIN, ORC_2026_MAX = 800_000, 1_500_000
DIF_2026_MIN, DIF_2026_MAX = 250_000, 470_000            # realizado - orçado (teto: 500 mil)
RAZAO_REALIZADO_ORCADO_2025 = (0.60, 0.68)
LIMITE_MES_ALTO = 70_000                                 # "meses acima de 70k" (2025)
MESES_ALTOS_2025 = (2, 4)

# ----------------------------------------------------------------------------
# Estrutura: 8 centros de custo x 3 gestores = 24 gestores
# ----------------------------------------------------------------------------
INFRA, ENG, SEG, DADOS, SUP, PROD, SIST, GOV = 1001, 1002, 1003, 1004, 1005, 1006, 1007, 1008

CENTROS_CUSTO = [
    (INFRA, "CC Infraestrutura e Cloud", "Infraestrutura",
     "Servidores, redes, nuvem (AWS/Azure/GCP) e operação de ambientes"),
    (ENG, "CC Desenvolvimento de Software", "Engenharia de Software",
     "Desenvolvimento, testes e entrega de aplicações internas e de produto"),
    (SEG, "CC Segurança da Informação", "Segurança",
     "Proteção de endpoints, identidade, monitoramento e resposta a incidentes"),
    (DADOS, "CC Dados e Analytics", "Dados e BI",
     "Engenharia de dados, data warehouse, BI e analytics"),
    (SUP, "CC Suporte e Service Desk", "Suporte ao Usuário",
     "Atendimento ao usuário, gestão de ativos e suporte técnico"),
    (PROD, "CC Produto e Design", "Produto e Design",
     "Design de interfaces, pesquisa com usuários e gestão de produto"),
    (SIST, "CC ERP e Sistemas Corporativos", "Sistemas Corporativos",
     "SAP, integrações e sistemas corporativos de apoio ao negócio"),
    (GOV, "CC Governança e Compliance de TI", "Governança de TI",
     "Políticas, auditoria, contratos de software e conformidade de TI"),
]
GESTORES_POR_CC = 3                      # 3 gestores por centro de custo = 24 gestores

# ----------------------------------------------------------------------------
# Catálogo: cada descrição tem SEMPRE o mesmo ID (3 dígitos)
#   licenca   -> mensal, quantidade = tamanho exato do time; preço = R$/licença/mês
#   plataforma-> licença de plataforma de curso (só 2025), mesma regra de licença
#   avulsa    -> poucas licenças pontuais (1 a 4), preço = R$/licença
#   contrato  -> mensal, valor = preço (R$ por pessoa/mês) x tamanho do time, quantidade 1
#   treino    -> treinamentos (só 2025)
#   viagem    -> só 2026, preços variam por data/antecedência (ver gerar_viagens)
# ccs = None significa todos os centros de custo
# ----------------------------------------------------------------------------
A25_26, A26, A25 = (2025, 2026), (2026,), (2025,)

CATALOGO = [
    # id, descricao, tipo, preco, ccs, anos
    (1, "Microsoft 365 - licenças", "licenca", 24, None, A25_26),
    (2, "Slack Business+ - licenças", "licenca", 19, None, A26),
    (3, "Jira Software (Atlassian) - licenças", "licenca", 22, (INFRA, ENG, SIST, SUP, GOV), A25_26),
    (4, "Confluence (Atlassian) - licenças", "licenca", 14, (ENG, INFRA, GOV, DADOS), A26),
    (5, "GitHub Enterprise - licenças", "licenca", 26, (INFRA, ENG, SEG), A25_26),
    (6, "Power BI Pro/Premium - licenças", "licenca", 20, (DADOS, SIST, GOV), A25_26),
    (7, "Zoom - licenças", "licenca", 12, None, A26),
    (8, "Claude (Anthropic) - licenças Team/Enterprise", "licenca", 70, (ENG, DADOS, PROD), A26),
    (9, "Gemini (Google) - licenças Workspace", "licenca", 55, (SUP, GOV, SIST), A26),
    (10, "Figma - licenças Professional", "licenca", 45, (PROD, ENG), A26),
    (11, "Adobe Creative Cloud - licenças", "licenca", 70, (PROD,), A26),
    (12, "Canva Teams - licenças", "licenca", 22, (PROD,), A26),
    (13, "Datadog - licenças de monitoramento", "licenca", 38, (INFRA, ENG), A26),
    (14, "Okta - usuários", "licenca", 20, (SEG, GOV), A26),
    (15, "CrowdStrike - endpoints protegidos", "licenca", 40, (SEG,), A26),
    (16, "JetBrains All Products - licenças", "licenca", 33, (ENG,), A26),
    (17, "Terraform Cloud (HashiCorp) - licenças", "licenca", 30, (INFRA,), A26),
    # plataformas de curso (2025)
    (18, "Alura - plataforma de cursos para desenvolvedores - licenças", "plataforma", 18, (INFRA, ENG, SEG, DADOS, SIST), A25),
    (19, "Udemy Business - cursos de linguagens de programação - licenças", "plataforma", 14, (ENG, DADOS, SIST), A25),
    (20, "Plataforma de oratória e comunicação - licenças", "plataforma", 10, (SUP, GOV, PROD), A25),
    (21, "Plataforma de inglês (idiomas online) - licenças", "plataforma", 12, (SUP, GOV, PROD, SIST, SEG), A25),
    # licenças avulsas
    (22, "Jira Software (Atlassian) - licenças avulsas (Desenvolvedor)", "avulsa", 330, (INFRA, ENG, SIST, SUP, GOV), A25_26),
    (23, "GitHub Enterprise - licenças avulsas (Desenvolvedor)", "avulsa", 380, (INFRA, ENG, SEG), A25_26),
    (24, "Figma - licenças avulsas (Designer)", "avulsa", 540, (PROD, ENG), A26),
    (25, "JetBrains All Products - licenças avulsas (IDE)", "avulsa", 400, (ENG,), A25_26),
    (26, "Power BI Pro - licenças avulsas (Analista)", "avulsa", 250, (DADOS, SIST, GOV), A25_26),
    (27, "Postman Team - licenças avulsas (API)", "avulsa", 270, (ENG, SIST), A25_26),
    (28, "Adobe Acrobat Pro - licenças avulsas", "avulsa", 520, None, A25_26),
    (29, "Microsoft Visio/Project - licenças avulsas", "avulsa", 310, None, A25_26),
    # contratos (R$ por pessoa do time por mês)
    (31, "AWS - contrato de nuvem", "contrato", 14, (INFRA, ENG), A25_26),
    (32, "Microsoft Azure - contrato de nuvem", "contrato", 11, (INFRA,), A25_26),
    (33, "Google Cloud Platform - contrato de nuvem", "contrato", 10, (INFRA, DADOS), A25_26),
    (34, "SAP S/4HANA - contrato de licenças", "contrato", 40, (SIST,), A25_26),
    (35, "Microsoft Enterprise Agreement - contrato", "contrato", 8, (GOV,), A25_26),
    (36, "ServiceNow ITSM - contrato", "contrato", 18, (SUP, GOV), A25_26),
    (37, "Snowflake - contrato", "contrato", 20, (DADOS,), A25_26),
    # treinamentos (2025)
    (41, "Bolsa de curso tecnólogo - mensalidade - bolsistas", "treino", 200, None, A25),
    (42, "Curso técnico - matrículas - vagas", "treino", 400, None, A25),
    (43, "Palestra técnica in-company - palestras", "treino", 1_800, None, A25),
    (44, "Capacitação de gestores - liderança e gestão - vagas", "treino", 1_300, None, A25),
    # viagens (2026)
    (60, "Passagem aérea - filial - passagens", "viagem", None, None, A26),
    (61, "Passagem aérea - evento - passagens", "viagem", None, None, A26),
    (62, "Combustível - viagem a filial - abastecimentos", "viagem", None, None, A26),
    (63, "Combustível - viagem a evento - abastecimentos", "viagem", None, None, A26),
    (64, "Alimentação - viagem de 2 dias - pessoas", "viagem", None, None, A26),
    (65, "Alimentação - viagem de 3 dias - pessoas", "viagem", None, None, A26),
    (66, "Pacote viagem filial - hospedagem + aluguel de carro (2 diárias) - pacotes", "viagem", None, None, A26),
    (67, "Pacote viagem evento - hospedagem + aluguel de carro (2 diárias) - pacotes", "viagem", None, None, A26),
    (68, "Pacote viagem filial - hospedagem + aluguel de carro (3 diárias) - pacotes", "viagem", None, None, A26),
    (69, "Pacote viagem evento - hospedagem + aluguel de carro (3 diárias) - pacotes", "viagem", None, None, A26),
    (70, "Inscrição em evento de tecnologia - ingressos", "viagem", None, None, A26),
]
ITENS = {
    i: dict(id=i, descricao=d, tipo=t, preco=p, ccs=c, anos=a) for i, d, t, p, c, a in CATALOGO
}
DESC_TIPO = {it["descricao"]: it["tipo"] for it in ITENS.values()}

# Sazonalidade de preço de viagens por mês (férias e fim de ano mais caros)
SAZON = {1: 1.15, 2: 0.95, 3: 0.92, 4: 0.96, 5: 0.93, 6: 0.97, 7: 1.20, 8: 0.94, 9: 0.95,
         10: 1.00, 11: 1.03, 12: 1.25}

COLUNAS_DESPESAS = [
    "ID_gestor", "Centro_Custo", "id_Centro_Custos", "departamento", "Data",
    "valor_despesa", "ID_despesa", "descricao_despesa", "quantidade", "final_cartao",
]


# ----------------------------------------------------------------------------
# Gestão: gestores, colaboradores e tamanho do time por data
# ----------------------------------------------------------------------------
def nome_completo(nomes: Faker) -> str:
    return f"{nomes.first_name()} {nomes.last_name()}"


def criar_gestores(nomes: Faker) -> list[dict]:
    """GESTORES_POR_CC gestores por centro de custo (sem dimensão de região)."""
    gestores, n = [], 1
    for id_cc, nome_cc, depto, desc in CENTROS_CUSTO:
        for _ in range(GESTORES_POR_CC):
            gestores.append(
                {
                    "ID_gestor": f"G{n:04d}",
                    "nome_gestor": nome_completo(nomes),
                    "Centro_Custo": nome_cc,
                    "id_Centro_Custos": id_cc,
                    "departamento": depto,
                    "descricao_CC": desc,
                }
            )
            n += 1
    return gestores


def sortear_contratacoes(rng: np.random.Generator, n_times: int) -> np.ndarray:
    """1 a 12 contratações por time; só 1 ou 2 times contratam 12."""
    contratacoes = rng.integers(CONTRATACOES_MIN, CONTRATACOES_MAX, size=n_times)   # 1..11
    n12 = int(rng.integers(1, MAX_TIMES_COM_12 + 1))
    contratacoes[rng.choice(n_times, size=n12, replace=False)] = CONTRATACOES_MAX
    return contratacoes


def criar_pessoas(rng: np.random.Generator, gestores: list[dict], nomes: Faker) -> pd.DataFrame:
    """Time de 2025 (admitido até 2024) + contratações ao longo de 2026."""
    contratacoes = sortear_contratacoes(rng, len(gestores))
    dias_2026 = max((FIM_2026 - date(2026, 1, 5)).days - 10, 1)
    registros = []
    for g, n_novos in zip(gestores, contratacoes):
        h25 = int(rng.choice(TIME_2025_OPCOES))
        datas = [date(2024, 6, 3) + timedelta(days=int(d)) for d in rng.integers(0, 200, size=h25)]
        datas += [date(2026, 1, 5) + timedelta(days=int(d)) for d in rng.integers(0, dias_2026, size=n_novos)]
        for d in datas:
            registros.append({**g, "data_admissao": d})
    pessoas = pd.DataFrame(registros).sort_values(["data_admissao", "ID_gestor"]).reset_index(drop=True)
    pessoas["ID_colaborador"] = [f"C{i:05d}" for i in range(1, len(pessoas) + 1)]
    pessoas["nome_colaborador"] = [nome_completo(nomes) for _ in range(len(pessoas))]
    return pessoas[
        ["ID_colaborador", "nome_colaborador", "departamento", "ID_gestor", "nome_gestor",
         "Centro_Custo", "id_Centro_Custos", "descricao_CC", "data_admissao"]
    ]


def montar_admissoes(pessoas: pd.DataFrame) -> dict:
    return {
        gid: np.sort(grp["data_admissao"].to_numpy(dtype="datetime64[D]"))
        for gid, grp in pessoas.groupby("ID_gestor")
    }


def tamanho_time(adm: dict, gid: str, data: date) -> int:
    """Quantas pessoas o time do gestor tem na data (admitidos até o dia)."""
    return int(np.searchsorted(adm[gid], np.datetime64(data), side="right"))


# ----------------------------------------------------------------------------
# Despesas
# ----------------------------------------------------------------------------
def linha(g: dict, data: date, item: dict, qtd: int, valor: float) -> dict:
    return {
        "ID_gestor": g["ID_gestor"],
        "Centro_Custo": g["Centro_Custo"],
        "id_Centro_Custos": g["id_Centro_Custos"],
        "departamento": g["departamento"],
        "Data": pd.Timestamp(data),
        "valor_despesa": round(float(valor), 2),
        "ID_despesa": f"{item['id']:03d}",
        "descricao_despesa": item["descricao"],
        "quantidade": int(qtd),
        "final_cartao": FINAL_CARTAO,
    }


def vale_para(item: dict, g: dict, ano: int) -> bool:
    return ano in item["anos"] and (item["ccs"] is None or g["id_Centro_Custos"] in item["ccs"])


def gerar_recorrentes(G, adm, dias, ano, fim) -> list[dict]:
    """Licenças, plataformas de curso e contratos: 1 cobrança por mês, sempre no mesmo dia."""
    linhas = []
    for g in G:
        for item in ITENS.values():
            if item["tipo"] not in ("licenca", "plataforma", "contrato") or not vale_para(item, g, ano):
                continue
            dia = dias[(g["ID_gestor"], item["id"])]
            for mes in range(1, 13):
                data = date(ano, mes, dia)
                if data > fim:
                    break
                time = tamanho_time(adm, g["ID_gestor"], data)
                if item["tipo"] == "contrato":
                    linhas.append(linha(g, data, item, 1, item["preco"] * time))
                else:
                    linhas.append(linha(g, data, item, time, item["preco"] * time))
    return linhas


def gerar_avulsas(rng, G, adm, ano, fim, n_max) -> list[dict]:
    """Poucas licenças pontuais (1 a 4), bem abaixo do tamanho do time."""
    linhas = []
    for g in G:
        itens = [i for i in ITENS.values() if i["tipo"] == "avulsa" and vale_para(i, g, ano)]
        fim_ano = fim if ano == 2026 else FIM_2025
        total_dias = (fim_ano - date(ano, 1, 1)).days
        for _ in range(int(rng.integers(0, n_max + 1))):
            item = itens[int(rng.integers(0, len(itens)))]
            data = date(ano, 1, 1) + timedelta(days=int(rng.integers(0, total_dias + 1)))
            qtd = int(rng.integers(1, 5))
            linhas.append(linha(g, data, item, qtd, qtd * item["preco"]))
    return linhas


def gerar_treinamentos_2025(rng, G, adm, dias) -> list[dict]:
    """Bolsas, cursos técnicos, palestras e capacitação de gestores (só 2025).

    Os pagamentos pontuais se concentram em alguns meses, que viram os meses de pico.
    """
    meses_pico = sorted(int(m) for m in rng.choice([2, 4, 5, 6, 8, 9, 10, 11],
                                                   size=int(rng.integers(2, 4)), replace=False))

    def data_pontual() -> date:
        mes = int(rng.choice(meses_pico)) if rng.random() < 0.85 else int(rng.integers(1, 13))
        return date(2025, mes, int(rng.integers(3, 27)))

    linhas = []
    for g in G:
        gid = g["ID_gestor"]
        time = tamanho_time(adm, gid, FIM_2025)
        # bolsas de curso tecnólogo: mensalidade de fev a dez, para parte dos times
        if rng.random() < 0.4:
            bolsistas = int(rng.integers(1, 4))
            for mes in range(2, 13):
                linhas.append(linha(g, date(2025, mes, dias[(gid, 41)]), ITENS[41], bolsistas,
                                    bolsistas * ITENS[41]["preco"]))
        # cursos técnicos (vagas)
        vagas = int(rng.integers(2, 7))
        linhas.append(linha(g, data_pontual(), ITENS[42], vagas, vagas * ITENS[42]["preco"]))
        # palestras
        for _ in range(int(rng.integers(0, 3))):
            linhas.append(linha(g, data_pontual(), ITENS[43], 1, ITENS[43]["preco"]))
        # capacitação do próprio gestor
        linhas.append(linha(g, data_pontual(), ITENS[44], 1, ITENS[44]["preco"]))
    return linhas


def gerar_viagens(rng, G, adm) -> tuple[list[dict], pd.DataFrame]:
    """Viagens a filiais e eventos (só 2026), com valores sempre diferentes entre si.

    Cada viagem gera linhas de passagem, hospedagem + carro, combustível, alimentação
    e, se for evento, ingressos. Preço varia por data (sazonalidade, dia da semana),
    antecedência da compra e sorteio; quantidades <= tamanho do time.
    """
    ultimo_inicio = FIM_2026 - timedelta(days=4)
    meses = [m for m in range(2, 13) if date(2026, m, 1) <= ultimo_inicio]
    linhas, viagens = [], []

    def dia_util(mes: int) -> date:
        cand = [date(2026, mes, d) for d in range(1, 29)
                if date(2026, mes, d).weekday() <= 3 and date(2026, mes, d) <= ultimo_inicio]
        return cand[int(rng.integers(0, len(cand)))]

    for g in G:
        gid = g["ID_gestor"]
        n_fil = int(rng.integers(1, MAX_VIAGENS_FILIAL + 1))
        planos = [("filial", int(m)) for m in rng.choice(meses, size=min(n_fil, len(meses)), replace=False)]
        for m in meses:
            planos += [("evento", m)] * int(rng.choice([0, 1, 2], p=P_EVENTOS_NO_MES))

        for tipo, mes in planos:
            inicio = dia_util(mes)
            dias = int(rng.choice([2, 3], p=[0.55, 0.45]))
            time = tamanho_time(adm, gid, inicio)
            n = int(rng.integers(2, min(6, time) + 1)) if tipo == "filial" else int(rng.integers(1, min(5, time) + 1))
            pacotes = math.ceil(n / 2)
            saz = SAZON[inicio.month]
            piso = date(2026, 1, 2)
            viagens.append({"ID_gestor": gid, "tipo": tipo, "inicio": inicio})

            # passagem: comprada com 10 a 35 dias de antecedência (mais perto = mais cara)
            compra = max(inicio - timedelta(days=int(rng.integers(10, 36))), piso)
            lead = (inicio - compra).days
            base = 1180 if tipo == "evento" else 940
            preco = base * saz * (1 + max(0, 21 - lead) * 0.018) * rng.uniform(0.92, 1.10)
            linhas.append((g, compra, ITENS[61 if tipo == "evento" else 60], n, preco))

            # hospedagem + carro (check-in): quinta é mais cara
            base = {("filial", 2): 1050, ("evento", 2): 1380, ("filial", 3): 1520, ("evento", 3): 1980}[(tipo, dias)]
            preco = base * saz * (1.07 if inicio.weekday() == 3 else 1.0) * rng.uniform(0.93, 1.08)
            idp = {("filial", 2): 66, ("evento", 2): 67, ("filial", 3): 68, ("evento", 3): 69}[(tipo, dias)]
            linhas.append((g, inicio, ITENS[idp], pacotes, preco))

            # combustível: abastecimentos (40 a 55 L a preço do litro do mês)
            litro = 5.79 + 0.012 * inicio.month + rng.uniform(0, 0.45)
            preco = rng.uniform(40, 55) * litro
            qtd = min(pacotes * (dias - 1), n)
            linhas.append((g, inicio + timedelta(days=1), ITENS[63 if tipo == "evento" else 62], max(qtd, 1), preco))

            # alimentação: por pessoa, para 2 ou 3 dias
            preco = dias * 112 * (1.12 if tipo == "evento" else 1.0) * rng.uniform(0.90, 1.15)
            linhas.append((g, inicio + timedelta(days=dias - 1), ITENS[64 if dias == 2 else 65], n, preco))

            # ingresso do evento: lote mais barato quanto mais cedo
            if tipo == "evento":
                compra_ing = max(inicio - timedelta(days=int(rng.integers(25, 76))), piso)
                lead_ing = (inicio - compra_ing).days
                fator = 0.82 if lead_ing >= 60 else 0.90 if lead_ing >= 40 else 1.0
                preco = 1120 * fator * rng.uniform(0.90, 1.12)
                linhas.append((g, compra_ing, ITENS[70], n, preco))

    # valores de viagem nunca se repetem: ajusta o preço unitário em centavos se colidir
    vistos, saida = set(), []
    for g, data, item, qtd, preco in linhas:
        preco = round(float(preco), 2)
        while round(qtd * preco, 2) in vistos:
            preco = round(preco + 0.01, 2)
        vistos.add(round(qtd * preco, 2))
        saida.append(linha(g, data, item, qtd, qtd * preco))
    return saida, pd.DataFrame(viagens)


def aplicar_nulos(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    n = len(df)
    df.loc[rng.choice(n, size=round(n * PCT_ID_DESPESA_NULO), replace=False), "ID_despesa"] = None
    df.loc[rng.choice(n, size=round(n * PCT_CENTRO_CUSTO_NULO), replace=False), "Centro_Custo"] = None
    return df


# ----------------------------------------------------------------------------
# Orçamento por departamento (12 meses de 2025 e de 2026)
# ----------------------------------------------------------------------------
def gerar_orcamento(rng, despesas: pd.DataFrame, pessoas: pd.DataFrame) -> pd.DataFrame:
    """Orçamento derivado do realizado: 2025 sobra folga; em 2026 o realizado estoura."""
    ano = despesas["Data"].dt.year
    s25 = float(despesas.loc[ano == 2025, "valor_despesa"].sum())
    s26 = float(despesas.loc[ano == 2026, "valor_despesa"].sum())

    totais = {
        2025: min(s25 / rng.uniform(*RAZAO_REALIZADO_ORCADO_2025), ORC_2025_MAX * 0.985),
        2026: s26 - rng.uniform(DIF_2026_MIN, DIF_2026_MAX),
    }

    pares = pessoas[["departamento"]].drop_duplicates().reset_index(drop=True)
    linhas = []
    for a in (2025, 2026):
        real = despesas[ano == a].groupby("departamento")["valor_despesa"].sum()
        corte = date(a, 12, 31)
        time = pessoas[pessoas["data_admissao"] <= corte].groupby("departamento").size()
        p = pares.copy()
        p["real"] = [real.get(d, 0.0) for d in p["departamento"]]
        p["time"] = [time.get(d, 0) for d in p["departamento"]]
        peso = 0.6 * p["real"] / p["real"].sum() + 0.4 * p["time"] / p["time"].sum()
        for mes in range(1, 13):
            rampa = 1.0 if a == 2025 else 1.0 + 0.35 * (mes - 1) / 11     # 2026 já prevê a contratação
            for i, par in p.iterrows():
                linhas.append({
                    "departamento": par["departamento"],
                    "Data": pd.Timestamp(a, mes, 1),
                    "_peso": peso[i] * rampa * rng.uniform(0.85, 1.15),
                })
    orc = pd.DataFrame(linhas)
    a_orc = orc["Data"].dt.year
    for a, total in totais.items():
        m = a_orc == a
        orc.loc[m, "orcamento"] = np.round(total * orc.loc[m, "_peso"] / orc.loc[m, "_peso"].sum(), 2)
    usados = set(orc.loc[a_orc == 2025, "orcamento"])
    for i in orc.index[a_orc == 2026]:
        v = orc.at[i, "orcamento"]
        while v in usados:
            v = round(v + 0.01, 2)
        orc.at[i, "orcamento"] = v
        usados.add(v)
    return orc[["departamento", "Data", "orcamento"]]


# ----------------------------------------------------------------------------
# Geração completa e verificação das regras
# ----------------------------------------------------------------------------
def gerar_tudo(seed: int) -> dict:
    rng = np.random.default_rng(seed)
    nomes = Faker("pt_BR")
    nomes.seed_instance(seed + 1)

    G = criar_gestores(nomes)
    pessoas = criar_pessoas(rng, G, nomes)
    adm = montar_admissoes(pessoas)
    dias = {(g["ID_gestor"], i): int(rng.integers(2, 28)) for g in G for i in ITENS}

    linhas = []
    linhas += gerar_recorrentes(G, adm, dias, 2025, FIM_2025)
    linhas += gerar_recorrentes(G, adm, dias, 2026, FIM_2026)
    linhas += gerar_avulsas(rng, G, adm, 2025, FIM_2025, n_max=2)
    linhas += gerar_avulsas(rng, G, adm, 2026, FIM_2026, n_max=5)
    linhas += gerar_treinamentos_2025(rng, G, adm, dias)
    viag, viagens = gerar_viagens(rng, G, adm)
    linhas += viag

    despesas = pd.DataFrame(linhas).sort_values(["Data", "ID_gestor"], kind="stable").reset_index(drop=True)
    orcamento = gerar_orcamento(rng, despesas, pessoas)
    despesas_final = aplicar_nulos(despesas[COLUNAS_DESPESAS].copy(), rng)
    return dict(pessoas=pessoas, adm=adm, G=G, despesas_sem_nulo=despesas, despesas=despesas_final,
                orcamento=orcamento, viagens=viagens)


def checar_regras(r: dict) -> tuple[list[str], list[str]]:
    """Devolve (falhas, relatorio). Falhas vazia = todas as regras fecharam."""
    d, pessoas, orc, adm = r["despesas_sem_nulo"], r["pessoas"], r["orcamento"], r["adm"]
    viagens = r["viagens"]
    falhas, rel = [], []

    def regra(ok: bool, texto: str) -> None:
        (rel if ok else falhas).append(("OK    " if ok else "FALHOU ") + texto)

    ano = d["Data"].dt.year
    tipo = d["descricao_despesa"].map(DESC_TIPO)
    time = np.array([tamanho_time(adm, g, x.date()) for g, x in zip(d["ID_gestor"], d["Data"])])
    s25 = d.loc[ano == 2025, "valor_despesa"].sum()
    s26 = d.loc[ano == 2026, "valor_despesa"].sum()

    # 1 valores de viagem únicos
    v = d[tipo == "viagem"]
    regra(v["valor_despesa"].is_unique, f"1  valores de viagem únicos ({len(v)} linhas, {v['valor_despesa'].nunique()} valores distintos)")
    # 2 quantidades dentro do time
    fora = (d["quantidade"].to_numpy() > time) & (tipo.isin(["licenca", "plataforma", "avulsa", "viagem", "treino"])).to_numpy()
    regra(not fora.any(), f"2  quantidade <= tamanho do time em todas as linhas ({int(fora.sum())} violações)")
    # 3 e 4 limites de viagem
    ev = viagens[viagens["tipo"] == "evento"].assign(mes=lambda x: x["inicio"].map(lambda y: y.month))
    max_ev = int(ev.groupby(["ID_gestor", "mes"]).size().max())
    max_fil = int(viagens[viagens["tipo"] == "filial"].groupby("ID_gestor").size().max())
    regra(max_ev <= MAX_EVENTOS_POR_MES, f"3  máx. de eventos por mês por gestor = {max_ev} (limite {MAX_EVENTOS_POR_MES})")
    regra(max_fil <= MAX_VIAGENS_FILIAL, f"4  máx. de viagens a filial por gestor = {max_fil} (limite {MAX_VIAGENS_FILIAL})")
    # 5 cartão
    regra((d["final_cartao"] == FINAL_CARTAO).all(), f"5  final_cartao sempre {FINAL_CARTAO}")
    # 6 IDs
    m1 = d.groupby("ID_despesa")["descricao_despesa"].nunique().max() == 1
    m2 = d.groupby("descricao_despesa")["ID_despesa"].nunique().max() == 1
    ok067 = set(d.loc[d["ID_despesa"] == "067", "descricao_despesa"]) == {ITENS[67]["descricao"]}
    regra(bool(m1 and m2 and ok067), "6  cada descrição tem 1 ID fixo (067 = Pacote viagem evento, 2 diárias)")
    # 7 e 8 licenças
    lic = (tipo.isin(["licenca", "plataforma"])).to_numpy()
    regra(bool((d.loc[lic, "quantidade"] > 10).all()), f"7  licenças mensais com quantidade > 10 (mín. {int(d.loc[lic, 'quantidade'].min())})")
    regra(bool((d.loc[lic, "quantidade"].to_numpy() == time[lic]).all()), "8  quantidade de licenças = tamanho exato do time")
    # 9 avulsas
    av = d[tipo == "avulsa"]
    regra(len(av) >= 20 and (av["quantidade"] <= 4).all(), f"9  licenças avulsas: {len(av)} linhas, quantidade de {av['quantidade'].min()} a {av['quantidade'].max()}")
    # 10 contratos: mesmo valor se o time não mudou
    c = d[tipo == "contrato"].copy()
    c["time"] = time[(tipo == "contrato").to_numpy()]
    regra(c.groupby(["ID_gestor", "ID_despesa", "time"])["valor_despesa"].nunique().max() == 1,
          "10 contratos: mesmo valor sempre que o tamanho do time é o mesmo (2025 e 2026)")
    # 11 e 12 times
    t25 = pessoas[pessoas["data_admissao"] <= FIM_2025].groupby("ID_gestor").size()
    t26 = pessoas.groupby("ID_gestor").size()
    contr = t26 - t25
    regra(t26.mean() >= 1.4 * t25.mean(), f"11 time médio 2025 = {t25.mean():.1f} x 2026 = {t26.mean():.1f} (+{t26.mean() / t25.mean() - 1:.0%})")
    regra(contr.between(1, 12).all() and 1 <= (contr == 12).sum() <= MAX_TIMES_COM_12,
          f"12 contratações por time de {int(contr.min())} a {int(contr.max())}; times com 12: {int((contr == 12).sum())}")
    # 14, 15, 16 totais
    b25 = orc.loc[orc["Data"].dt.year == 2025, "orcamento"].sum()
    b26 = orc.loc[orc["Data"].dt.year == 2026, "orcamento"].sum()
    regra(b25 < ORC_2025_MAX and ORC_2026_MIN <= b26 <= ORC_2026_MAX,
          f"14 orçamento 2025 = {b25:,.0f} (< 1 mi); 2026 = {b26:,.0f} (0,8 a 1,5 mi)")
    regra(s25 < TETO_DESPESAS_2025 and s25 < 0.7 * b25, f"15 despesas 2025 = {s25:,.0f} (< 600 mil) vs orçado {b25:,.0f}")
    regra(0 < s26 - b26 <= 500_000 and s26 > 1.15 * b26, f"16 despesas 2026 = {s26:,.0f} vs orçado {b26:,.0f}: diferença {s26 - b26:,.0f} (teto 500 mil)")
    # 13 orçamentos diferentes
    n_lin = int((orc["Data"].dt.year == 2025).sum())
    o25 = set(orc.loc[orc["Data"].dt.year == 2025, "orcamento"])
    o26 = set(orc.loc[orc["Data"].dt.year == 2026, "orcamento"])
    regra(not (o25 & o26), f"13 orçamento 2026 diferente do de 2025 (média/linha {b26 / n_lin:,.0f} vs {b25 / n_lin:,.0f})")
    # 17 sem viagem em 2025
    regra(not ((tipo == "viagem") & (ano == 2025)).any(), "17 nenhuma viagem em 2025")
    # 18 e 19 treinamentos e plataformas em 2025
    i25 = set(d.loc[ano == 2025, "ID_despesa"])
    regra({"041", "042", "043", "044"} <= i25, "18 2025 tem bolsas de tecnólogo, cursos técnicos, palestras e capacitação de gestores")
    regra({"018", "019", "020", "021"} <= i25, "19 2025 tem plataformas de desenvolvedor, programação, oratória e inglês")
    # meses acima de 70k (2025)
    mensal = d[ano == 2025].groupby(d["Data"].dt.month)["valor_despesa"].sum()
    altos = int((mensal > LIMITE_MES_ALTO).sum())
    regra(MESES_ALTOS_2025[0] <= altos <= MESES_ALTOS_2025[1], f"   meses de 2025 com total > 70 mil: {altos} {sorted(mensal[mensal > LIMITE_MES_ALTO].index.tolist())}")
    # nulos
    regra(abs(r['despesas']['ID_despesa'].isna().mean() - PCT_ID_DESPESA_NULO) < 0.001 and
          abs(r['despesas']['Centro_Custo'].isna().mean() - PCT_CENTRO_CUSTO_NULO) < 0.001,
          "   2% de ID_despesa nulo e 3% de Centro_Custo nulo")
    # a data máxima respeita "até a data atual"
    regra(d["Data"].max().date() <= FIM_2026, f"   última data de despesa {d['Data'].max().date()} (<= {FIM_2026})")
    return falhas, rel


def main() -> None:
    for tentativa in range(MAX_TENTATIVAS):
        r = gerar_tudo(SEED + tentativa)
        falhas, relatorio = checar_regras(r)
        if not falhas:
            break
    else:
        raise RuntimeError("Nenhuma semente atendeu todas as regras:\n" + "\n".join(falhas))

    r["pessoas"].to_csv(ARQ_PESSOAS, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")
    r["despesas"].to_csv(ARQ_DESPESAS, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")
    r["orcamento"].to_csv(ARQ_ORCAMENTO, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")

    d = r["despesas"]
    print(f"Semente usada: {SEED + tentativa}")
    print(f"{ARQ_PESSOAS}: {len(r['pessoas']):,} colaboradores, {len(r['G'])} gestores")
    print(f"{ARQ_DESPESAS}: {len(d):,} linhas (2025: {(d['Data'].dt.year == 2025).sum():,} | 2026: {(d['Data'].dt.year == 2026).sum():,})")
    print(f"{ARQ_ORCAMENTO}: {len(r['orcamento']):,} linhas")
    print("\nRegras verificadas:")
    print("\n".join(relatorio))


if __name__ == "__main__":
    main()