"""
Gera os dados de CONTRATOS e FATURAMENTO (2025 e 2026) de uma empresa de TI que presta
serviços (site/e-commerce, logística, BOT de pós-venda, gerenciamento de e-commerce)
para empresas sem departamento de TI. Foi feito para rodar ao lado de gerar_dados_ti.py
e ser comparado com o realizado/orçado de TI em um dashboard.

História
  2024  19 contratos fechados (empresas pequenas, mensalidade < R$ 40 mil).
  2025  de abril a dezembro entram 1 a 3 contratos por mês (< R$ 80 mil). Parte são casas
        de apostas (contratos vitalícios, pagos em dólar/euro). Em dezembro, contrato de
        R$ 400 mil/mês (US$ 69 mil) com casa de apostas estrangeira: criação, hospedagem
        e gestão do site no Brasil + atendimento ao time do Brasil.
  2026  fevereiro: 12 contratos novos, 2 contratos de gerenciamento de e-commerce não
        renovados (R$ 30 mil e R$ 27 mil) e o faturamento mensal chega a R$ 1 milhão no
        fim do mês. De março em diante entram de 2 a 9 contratos por mês, de R$ 30 mil a
        R$ 100 mil mensais.

Regras de faturamento
  - Cada contrato é faturado uma vez por mês, no dia do início do contrato (máx. dia 28),
    do mês de início em diante, até a data atual (mesmo corte do gerar_dados_ti.py).
  - Contrato em dólar/euro tem valor FIXO na moeda de origem; o valor em reais varia todo
    mês conforme a cotação do dia da conversão (a cotação é sintética, com ruído diário).
  - Casas de apostas pagam em USD ou EUR e são contratos vitalícios (sem data de fim).

Saídas
  dados_contratos.csv      um registro por contrato
  dados_faturamento.csv    uma linha por fatura (contrato x mês)
  faturamento_mensal.csv   resumo mensal para o dashboard
  faturamento_vs_ti.csv    faturamento x realizado x orçado de TI por mês (só se os CSVs de
                           gerar_dados_ti.py estiverem na mesma pasta)

Requisitos: pip install pandas numpy
"""

from __future__ import annotations

import calendar
import math
import os
from datetime import date

import numpy as np
import pandas as pd

# ----------------------------------------------------------------------------
# Configuração
# ----------------------------------------------------------------------------
SEED = 42
MAX_TENTATIVAS = 60            # se alguma regra não fechar, tenta outra semente

ARQ_CONTRATOS = "dados_contratos.csv"
ARQ_FATURAMENTO = "dados_faturamento.csv"
ARQ_MENSAL = "faturamento_mensal.csv"
ARQ_COMPARATIVO = "faturamento_vs_ti.csv"
ARQ_REALIZADO = "dados_orcamento_empresa.csv"      # saída de gerar_dados_ti.py
ARQ_ORCADO = "orcamento_departamentos.csv"         # saída de gerar_dados_ti.py

INICIO_DADOS = date(2025, 1, 1)
FIM = min(date.today(), date(2026, 12, 31))        # mesmo corte do gerar_dados_ti.py

# 2024 / 2025
N_INICIAIS = 19
VALOR_INICIAL_MAX = 40_000
NOVOS_2025_POR_MES = (1, 2)                        # de abril a dezembro
MES_INICIO_CRESCIMENTO = 4
VALOR_2025_MAX = 80_000
PCT_APOSTAS_2025 = 0.25

# Contrato estrangeiro do fim de 2025: US$ 69 mil = R$ 400 mil na cotação da assinatura
CONTRATO_GRANDE = dict(brl=400_000, usd=69_000, data=date(2025, 12, 15))

# Marco de 2026
FEV_NOVOS = 12
MARCO_FATURAMENTO = 1_000_000
ALVO_JAN_2026 = (850_000, 900_000)                 # fatura de jan/26, antes do marco
ALVO_FEV_2026 = (1_010_000, 1_030_000)             # fatura de fev/26 (cruza R$ 1 mi no fim do mês)
FEV_VALOR_MIN, FEV_VALOR_MAX = 8_000, 60_000       # contratos de fev/26 (valor não informado)
NAO_RENOVADOS = (30_000, 27_000)                   # gerenciamento de e-commerce, fev/26

# Resto de 2026
NOVOS_2026_POR_MES = (1, 5)                        # de março em diante
VALOR_2026 = (30_000, 200_000)
PCT_APOSTAS_2026 = 0.20

# ----------------------------------------------------------------------------
# Catálogos
# ----------------------------------------------------------------------------
SOBRENOMES = [
    "Almeida", "Andrade", "Araújo", "Barbosa", "Barros", "Batista", "Borges", "Campos",
    "Cardoso", "Carvalho", "Castro", "Coelho", "Correia", "Costa", "Cunha", "Dias",
    "Duarte", "Farias", "Fernandes", "Ferreira", "Freitas", "Garcia", "Gomes", "Gonçalves",
    "Guimarães", "Lima", "Lopes", "Macedo", "Machado", "Marques", "Martins", "Melo",
    "Mendes", "Moraes", "Moreira", "Moura", "Nascimento", "Nogueira", "Nunes", "Oliveira",
    "Pacheco", "Pereira", "Pinto", "Ramos", "Rezende", "Ribeiro", "Rocha", "Santana",
    "Santos", "Silva", "Soares", "Sousa", "Teixeira", "Tavares", "Vasconcelos", "Vieira",
]
SEGMENTOS_LOJA = [
    "Calçados", "Moda", "Eletro", "Pet Shop", "Casa & Decor", "Esportes", "Cosméticos",
    "Livraria", "Brinquedos", "Farma", "Ótica", "Papelaria", "Joias", "Móveis",
]
PALAVRAS_APOSTA = [
    "Zenith", "Atlas", "Nova", "Orion", "Vega", "Titan", "Apex", "Lumen", "Solaris", "Delta",
    "Mirage", "Vortex", "Polaris", "Quasar", "Helix", "Nimbus", "Argos", "Cobalt", "Ember", "Zorvex",
]
SUFIXOS_APOSTA = ["Bet", "Gaming", "Sports"]
SERV_LOJA = [
    "Site e e-commerce", "Serviço logístico (gestão de entregas)",
    "BOT de pós-venda", "Gerenciamento de e-commerce",
]
SERV_APOSTA = "Criação, hospedagem e gestão do site de apostas"
SERV_GRANDE = "Criação, hospedagem e gestão do site no Brasil + atendimento ao time do Brasil"

ORIGENS = {
    "inicial": "Carteira inicial (2024)",
    "cresc_2025": "Crescimento 2025",
    "grande_2025": "Casa de apostas estrangeira (fim de 2025)",
    "fev_2026": "Entrada em fev/2026",
    "exp_2026": "Expansão 2026",
}


class CalibracaoImpossivel(Exception):
    """A semente atual não permite fechar as metas; main tenta a próxima."""


# ----------------------------------------------------------------------------
# Câmbio (sintético): cotação diária de USD/BRL e EUR/BRL
# ----------------------------------------------------------------------------
def gerar_cambio(rng: np.random.Generator) -> pd.DataFrame:
    dias = pd.date_range(INICIO_DADOS, FIM, freq="D")
    n = len(dias)
    usd = np.empty(n)
    eurusd = np.empty(n)
    x, e = math.log(6.10), math.log(1.04)
    for t in range(n):
        x += 0.01 * (math.log(5.75) - x) + 0.0055 * rng.standard_normal()
        e += 0.01 * (math.log(1.10) - e) + 0.003 * rng.standard_normal()
        usd[t], eurusd[t] = math.exp(x), math.exp(e)
    # ancora a série: no dia da assinatura US$ 69 mil valem exatamente R$ 400 mil
    ref = dias.get_loc(pd.Timestamp(CONTRATO_GRANDE["data"]))
    usd *= (CONTRATO_GRANDE["brl"] / CONTRATO_GRANDE["usd"]) / usd[ref]
    usd = np.clip(usd, 4.8, 6.9)
    return pd.DataFrame({"usd": usd.round(4), "eur": (usd * eurusd).round(4)}, index=dias)


def cotacao(cambio: pd.DataFrame, moeda: str, d: date) -> float:
    return 1.0 if moeda == "BRL" else float(cambio.at[pd.Timestamp(d), moeda.lower()])


# ----------------------------------------------------------------------------
# Contratos
# ----------------------------------------------------------------------------
class Fabrica:
    """Cria contratos com nomes únicos e chave interna."""

    def __init__(self, rng: np.random.Generator):
        self.rng = rng
        self.usados: set[str] = set()
        self.n = 0

    def _nome(self, gerar) -> str:
        while True:
            nome = gerar()
            if nome not in self.usados:
                self.usados.add(nome)
                return nome

    def nome_loja(self, rede: bool = False) -> str:
        r = self.rng
        def gerar():
            base = f"{r.choice(SOBRENOMES)} {r.choice(SEGMENTOS_LOJA)}"
            return f"Rede {base}" if rede else base
        return self._nome(gerar)

    def nome_aposta(self) -> str:
        r = self.rng
        return self._nome(lambda: f"{r.choice(PALAVRAS_APOSTA)} {r.choice(SUFIXOS_APOSTA)}")

    def servicos(self, minimo: int = 1, maximo: int = 3) -> str:
        k = int(self.rng.integers(minimo, maximo + 1))
        escolhidos = self.rng.choice(len(SERV_LOJA), size=k, replace=False)
        return " + ".join(SERV_LOJA[i] for i in sorted(escolhidos))

    def contrato(self, grupo, cliente, segmento, servicos, tipo, moeda, valor_moeda, inicio,
                 escalavel=False, teto=None, nao_renovar=False) -> dict:
        self.n += 1
        return dict(
            chave=self.n, grupo=grupo, cliente=cliente, segmento=segmento, servicos=servicos,
            tipo=tipo, moeda=moeda, valor_moeda=float(valor_moeda), data_inicio=inicio,
            dia=min(inicio.day, 28), data_fim=None, escalavel=escalavel, teto=teto,
            nao_renovar=nao_renovar,
        )


def criar_contratos_2025(rng, fab: Fabrica, cambio) -> list[dict]:
    cs = []
    # --- 19 contratos fechados em 2024; os 2 primeiros são os que não serão renovados em fev/26
    for i in range(N_INICIAIS):
        inicio = date(2024, 1, 1) + pd.Timedelta(days=int(rng.integers(0, 366)))
        inicio = date(inicio.year, inicio.month, inicio.day)
        if i < len(NAO_RENOVADOS):
            cs.append(fab.contrato("inicial", fab.nome_loja(), "E-commerce (loja)",
                                   "Gerenciamento de e-commerce", "Recorrente", "BRL",
                                   NAO_RENOVADOS[i], inicio, nao_renovar=True))
        else:
            v = float(np.clip(rng.lognormal(math.log(9_000), 0.55), 4_000, 35_000))
            cs.append(fab.contrato("inicial", fab.nome_loja(), "E-commerce (loja)", fab.servicos(),
                                   "Recorrente", "BRL", v, inicio, escalavel=True,
                                   teto=VALOR_INICIAL_MAX))

    # --- crescimento de abril a dezembro de 2025
    def novo_2025(inicio: date) -> dict:
        if rng.random() < PCT_APOSTAS_2025:
            moeda = "USD" if rng.random() < 0.7 else "EUR"
            brl = float(rng.uniform(25_000, 55_000))
            return fab.contrato("cresc_2025", fab.nome_aposta(), "Casa de apostas", SERV_APOSTA,
                                "Vitalício", moeda, brl / cotacao(cambio, moeda, inicio), inicio,
                                escalavel=True, teto=VALOR_2025_MAX)
        v = float(np.clip(rng.lognormal(math.log(8_000), 0.6), 4_000, 50_000))
        return fab.contrato("cresc_2025", fab.nome_loja(), "E-commerce (loja)", fab.servicos(),
                            "Recorrente", "BRL", v, inicio, escalavel=True, teto=VALOR_2025_MAX)

    for mes in range(MES_INICIO_CRESCIMENTO, 13):
        n = int(rng.integers(NOVOS_2025_POR_MES[0], NOVOS_2025_POR_MES[1] + 1))
        if mes == 12:       # o contrato grande conta entre os 1 a 3 de dezembro
            cs.append(fab.contrato("grande_2025", "Zorvex Gaming Ltd.", "Casa de apostas (exterior)",
                                   SERV_GRANDE, "Vitalício", "USD", CONTRATO_GRANDE["usd"],
                                   CONTRATO_GRANDE["data"]))
            fab.usados.add("Zorvex Gaming Ltd.")
            n -= 1
        for _ in range(n):
            dia = int(rng.integers(1, 28))
            cs.append(novo_2025(date(2025, mes, dia)))
    return cs


def receita_jan_2026(c: dict, valor_moeda: float, cambio) -> float:
    d = date(2026, 1, min(c["dia"], 31))
    return valor_moeda * cotacao(cambio, c["moeda"], d)


def escalar_2025(rng, cs: list[dict], cambio) -> None:
    """Ajusta os valores de 2024/2025 para que a fatura de jan/26 fique perto do alvo (< R$ 1 mi)."""
    alvo = float(rng.uniform(*ALVO_JAN_2026))
    fixo = sum(receita_jan_2026(c, c["valor_moeda"], cambio) for c in cs if not c["escalavel"])
    var = sum(receita_jan_2026(c, c["valor_moeda"], cambio) for c in cs if c["escalavel"])
    s = (alvo - fixo) / var
    if not 0.4 <= s <= 1.6:
        raise CalibracaoImpossivel(f"fator de escala fora do razoável ({s:.2f})")
    for c in cs:
        if not c["escalavel"]:
            continue
        fator = cotacao(cambio, c["moeda"], c["data_inicio"])          # BRL por unidade na assinatura
        brl = float(np.clip(c["valor_moeda"] * fator * s, 3_000, c["teto"] - 100))
        c["valor_moeda"] = float(round(brl / fator / 100) * 100)


def criar_contratos_fev_2026(rng, fab: Fabrica, existentes: list[dict], cambio) -> list[dict]:
    """12 contratos novos em fev/26, calibrados para a fatura de fevereiro cruzar R$ 1 mi no fim do mês."""
    for c in existentes:                          # os 2 contratos não renovados saem de fevereiro
        if c["nao_renovar"]:
            c["data_fim"] = date(2026, 1, 31)
    base = faturar(existentes, cambio)
    base_fev = float(base[(base["Data"].dt.year == 2026) & (base["Data"].dt.month == 2)]["faturamento_brl"].sum())
    alvo = float(rng.uniform(*ALVO_FEV_2026))
    falta = alvo - base_fev
    if not FEV_NOVOS * FEV_VALOR_MIN <= falta <= FEV_NOVOS * FEV_VALOR_MAX:
        raise CalibracaoImpossivel(f"falta R$ {falta:,.0f} para os contratos de fev/26")

    w = rng.lognormal(math.log(15_000), 0.5, size=FEV_NOVOS)
    v = w * falta / w.sum()
    for _ in range(30):
        v = np.clip(v, FEV_VALOR_MIN, FEV_VALOR_MAX)
        dif = falta - v.sum()
        livres = (v > FEV_VALOR_MIN + 1) & (v < FEV_VALOR_MAX - 1)
        if abs(dif) < 50 or not livres.any():
            break
        v[livres] += dif / livres.sum()
    v = np.round(v / 100) * 100
    v[int(np.argmax(v))] += round((falta - v.sum()) / 100) * 100

    dias = np.concatenate([rng.integers(2, 22, size=FEV_NOVOS - 3), rng.integers(24, 28, size=3)])
    rng.shuffle(dias)
    return [
        fab.contrato("fev_2026", fab.nome_loja(rede=True), "Rede de lojas", fab.servicos(2, 4),
                     "Recorrente", "BRL", valor, date(2026, 2, int(dia)))
        for valor, dia in zip(v, dias)
    ]


def criar_contratos_2026(rng, fab: Fabrica, cambio) -> list[dict]:
    cs = []
    for mes in range(3, 13):
        if date(2026, mes, 1) > FIM:
            break
        max_dia = min(28, FIM.day) if (FIM.year, FIM.month) == (2026, mes) else 28
        for _ in range(int(rng.integers(NOVOS_2026_POR_MES[0], NOVOS_2026_POR_MES[1] + 1))):
            inicio = date(2026, mes, int(rng.integers(1, max_dia + 1)))
            if rng.random() < PCT_APOSTAS_2026:
                moeda = "USD" if rng.random() < 0.7 else "EUR"
                brl = int(rng.integers(31, 201)) * 1000
                valor = round(brl / cotacao(cambio, moeda, inicio) / 100) * 100
                cs.append(fab.contrato("exp_2026", fab.nome_aposta(), "Casa de apostas", SERV_APOSTA,
                                       "Vitalício", moeda, valor, inicio))
            else:
                brl = int(rng.integers(30, 201)) * 1000
                cs.append(fab.contrato("exp_2026", fab.nome_loja(rede=True), "Rede de lojas",
                                       fab.servicos(2, 4), "Recorrente", "BRL", brl, inicio))
    return cs


# ----------------------------------------------------------------------------
# Faturamento
# ----------------------------------------------------------------------------
def faturar(cs: list[dict], cambio) -> pd.DataFrame:
    """Uma fatura por contrato por mês, até FIM, enquanto o contrato estiver vigente."""
    linhas = []
    for c in cs:
        d0 = c["data_inicio"]
        y, m = max((d0.year, d0.month), (INICIO_DADOS.year, INICIO_DADOS.month))
        while date(y, m, 1) <= FIM:
            if (y, m) == (d0.year, d0.month):
                data = d0
            else:
                data = date(y, m, min(c["dia"], calendar.monthrange(y, m)[1]))
            if data <= FIM and (c["data_fim"] is None or data <= c["data_fim"]):
                cot = round(cotacao(cambio, c["moeda"], data), 4)
                linhas.append({
                    "chave": c["chave"], "Data": pd.Timestamp(data), "moeda": c["moeda"],
                    "valor_moeda": c["valor_moeda"], "cotacao": cot,
                    "faturamento_brl": round(c["valor_moeda"] * cot, 2),
                })
            y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    return pd.DataFrame(linhas)


def montar_tabelas(cs: list[dict], cambio):
    cs = sorted(cs, key=lambda c: (c["data_inicio"], c["chave"]))
    ids = {c["chave"]: f"CT{i:04d}" for i, c in enumerate(cs, start=1)}

    contratos = pd.DataFrame([{
        "ID_contrato": ids[c["chave"]],
        "cliente": c["cliente"],
        "segmento": c["segmento"],
        "servicos": c["servicos"],
        "tipo_contrato": c["tipo"],
        "origem": ORIGENS[c["grupo"]],
        "moeda": c["moeda"],
        "valor_mensal_moeda": c["valor_moeda"],
        "valor_mensal_brl_inicial": round(c["valor_moeda"] * cotacao(cambio, c["moeda"], c["data_inicio"]), 2),
        "data_inicio": c["data_inicio"],
        "data_fim": c["data_fim"],
        "status": "Não renovado (fev/2026)" if c["data_fim"] else "Ativo",
        "safra": c["data_inicio"].year,
        "dia_cobranca": c["dia"],
    } for c in cs])

    fat = faturar(cs, cambio)
    fat["ID_contrato"] = fat["chave"].map(ids)
    fat = fat.merge(contratos[["ID_contrato", "cliente", "segmento"]], on="ID_contrato")
    fat = fat.sort_values(["Data", "ID_contrato"]).reset_index(drop=True)
    fat["faturamento_acumulado_mes"] = fat.groupby(fat["Data"].dt.to_period("M"))["faturamento_brl"].cumsum().round(2)
    fat = fat[["ID_contrato", "cliente", "segmento", "Data", "moeda", "valor_moeda", "cotacao",
               "faturamento_brl", "faturamento_acumulado_mes"]]
    return contratos, fat


def resumo_mensal(contratos: pd.DataFrame, fat: pd.DataFrame, cambio: pd.DataFrame) -> pd.DataFrame:
    meses = pd.period_range(INICIO_DADOS, FIM, freq="M")
    mes_fat = fat["Data"].dt.to_period("M")
    m = pd.DataFrame(index=meses)
    m["faturamento_brl"] = fat.groupby(mes_fat)["faturamento_brl"].sum().round(2)
    m["contratos_faturados"] = fat.groupby(mes_fat)["ID_contrato"].nunique()
    ini = pd.to_datetime(contratos["data_inicio"]).dt.to_period("M")
    fim = (pd.to_datetime(contratos["data_fim"]) + pd.Timedelta(days=1)).dt.to_period("M")
    m["novos_contratos"] = ini.value_counts().reindex(meses).fillna(0).astype(int)
    m["contratos_nao_renovados"] = fim.value_counts().reindex(meses).fillna(0).astype(int)
    inicial = int((ini < meses[0]).sum())
    m["contratos_ativos_fim_mes"] = inicial + m["novos_contratos"].cumsum() - m["contratos_nao_renovados"].cumsum()
    m["faturamento_acumulado_ano"] = m["faturamento_brl"].groupby(m.index.year).cumsum().round(2)
    m["variacao_pct_mes"] = (m["faturamento_brl"].pct_change() * 100).round(2)
    cam = cambio.copy()
    cam["mes"] = cam.index.to_period("M")
    mm = cam.groupby("mes")[["usd", "eur"]].mean().round(4)
    m["cotacao_usd_media"], m["cotacao_eur_media"] = mm["usd"], mm["eur"]
    m["mes_parcial"] = [(p.year, p.month) == (FIM.year, FIM.month) and FIM < p.to_timestamp(how="end").date()
                        for p in meses]
    m.index = m.index.to_timestamp()
    m.index.name = "Data"
    return m.reset_index()


def comparar_com_ti(mensal: pd.DataFrame) -> pd.DataFrame | None:
    """Junta o faturamento ao realizado e ao orçado de TI (se os CSVs de gerar_dados_ti.py existirem)."""
    if not (os.path.exists(ARQ_REALIZADO) and os.path.exists(ARQ_ORCADO)):
        return None
    real = pd.read_csv(ARQ_REALIZADO, parse_dates=["Data"], usecols=["Data", "valor_despesa"])
    orc = pd.read_csv(ARQ_ORCADO, parse_dates=["Data"], usecols=["Data", "orcamento"])
    real = real.groupby(real["Data"].dt.to_period("M").dt.to_timestamp())["valor_despesa"].sum().rename("realizado_ti")
    orc = orc.groupby("Data")["orcamento"].sum().rename("orcado_ti")
    comp = mensal[["Data", "faturamento_brl", "mes_parcial"]].merge(real, on="Data", how="left").merge(orc, on="Data", how="left")
    comp["realizado_ti"] = comp["realizado_ti"].round(2)
    comp["realizado_pct_faturamento"] = (comp["realizado_ti"] / comp["faturamento_brl"] * 100).round(2)
    comp["faturamento_menos_realizado"] = (comp["faturamento_brl"] - comp["realizado_ti"]).round(2)
    return comp


# ----------------------------------------------------------------------------
# Geração completa e verificação das regras
# ----------------------------------------------------------------------------
def gerar_tudo(seed: int) -> dict:
    rng = np.random.default_rng(seed)
    cambio = gerar_cambio(rng)
    fab = Fabrica(rng)

    cs = criar_contratos_2025(rng, fab, cambio)
    escalar_2025(rng, cs, cambio)
    fev = criar_contratos_fev_2026(rng, fab, cs, cambio)
    exp = criar_contratos_2026(rng, fab, cambio)

    contratos, fat = montar_tabelas(cs + fev + exp, cambio)
    mensal = resumo_mensal(contratos, fat, cambio)
    return dict(contratos=contratos, faturamento=fat, mensal=mensal, cambio=cambio)


def checar_regras(r: dict) -> tuple[list[str], list[str]]:
    c, f, m = r["contratos"], r["faturamento"], r["mensal"]
    falhas, rel = [], []

    def regra(ok: bool, texto: str) -> None:
        (rel if ok else falhas).append(("OK    " if ok else "FALHOU ") + texto)

    c = c.assign(data_inicio=pd.to_datetime(c["data_inicio"]), data_fim=pd.to_datetime(c["data_fim"]))
    fat_mes = f.groupby(f["Data"].dt.to_period("M"))["faturamento_brl"].sum()
    novos = c.groupby(c["data_inicio"].dt.to_period("M")).size()

    ini = c[c["data_inicio"].dt.year == 2024]
    regra(len(ini) == N_INICIAIS and (ini["valor_mensal_brl_inicial"] < VALOR_INICIAL_MAX).all(),
          f"19 contratos fechados em 2024, todos < R$ 40 mil (maior: {ini['valor_mensal_brl_inicial'].max():,.0f})")

    p = pd.Period
    nov25 = [int(novos.get(p(f"2025-{mes:02d}"), 0)) for mes in range(1, 13)]
    ok25 = all(n == 0 for n in nov25[:3]) and all(1 <= n <= 3 for n in nov25[3:])
    c25 = c[(c["data_inicio"].dt.year == 2025) & (c["origem"] != ORIGENS["grande_2025"])]
    regra(ok25 and (c25["valor_mensal_brl_inicial"] < VALOR_2025_MAX).all(),
          f"2025: novos contratos por mês (jan a dez) = {nov25}; maior valor fora o de 400k = {c25['valor_mensal_brl_inicial'].max():,.0f} (< 80 mil)")

    g = c[c["origem"] == ORIGENS["grande_2025"]].iloc[0]
    fg = f[f["ID_contrato"] == g["ID_contrato"]]
    regra(g["moeda"] == "USD" and g["valor_mensal_moeda"] == CONTRATO_GRANDE["usd"] and abs(fg["faturamento_brl"].iloc[0] - 400_000) < 1,
          f"contrato grande: US$ {g['valor_mensal_moeda']:,.0f}/mês, 1ª fatura R$ {fg['faturamento_brl'].iloc[0]:,.2f}")
    regra(fg["faturamento_brl"].nunique() == len(fg) and len(fg) >= 6,
          f"contrato grande varia com o câmbio: R$ {fg['faturamento_brl'].min():,.0f} a R$ {fg['faturamento_brl'].max():,.0f} em {len(fg)} faturas")

    jan, fev = fat_mes[p("2026-01")], fat_mes[p("2026-02")]
    antes = fat_mes[fat_mes.index < p("2026-02")].max()
    f_fev = f[(f["Data"].dt.year == 2026) & (f["Data"].dt.month == 2)]
    cruzou = f_fev[f_fev["faturamento_acumulado_mes"] >= MARCO_FATURAMENTO]["Data"].min()
    regra(antes < MARCO_FATURAMENTO <= fev and cruzou.day >= 24,
          f"1º milhão em fev/26: jan = R$ {jan:,.0f}, fev = R$ {fev:,.0f}, cruza R$ 1 mi em {cruzou:%d/%m/%Y}")

    regra(int(novos.get(p("2026-02"), 0)) == FEV_NOVOS, f"fev/26 com {int(novos.get(p('2026-02'), 0))} contratos novos")
    nr = c[c["status"].str.startswith("Não renovado")]
    sem_fatura = f[f["ID_contrato"].isin(nr["ID_contrato"]) & (f["Data"] >= "2026-02-01")]
    regra(sorted(nr["valor_mensal_brl_inicial"]) == sorted(NAO_RENOVADOS) and (nr["servicos"] == "Gerenciamento de e-commerce").all()
          and sem_fatura.empty, f"2 contratos não renovados em fev/26: {sorted(nr['valor_mensal_brl_inicial'].tolist(), reverse=True)}, sem faturas desde fev")

    n26 = [int(novos.get(p(f"2026-{mes:02d}"), 0)) for mes in range(3, 13) if date(2026, mes, 1) <= FIM]
    e26 = c[(c["origem"] == ORIGENS["exp_2026"])]
    regra(all(1 <= n <= 5 for n in n26) and e26["valor_mensal_brl_inicial"].between(*VALOR_2026).all(),
          f"mar a dez/26: novos por mês = {n26}; valores de R$ {e26['valor_mensal_brl_inicial'].min():,.0f} a R$ {e26['valor_mensal_brl_inicial'].max():,.0f}")

    est = f[f["moeda"] != "BRL"]
    varia = est.groupby("ID_contrato").agg(n=("cotacao", "size"), d=("cotacao", "nunique"))
    regra((varia[varia["n"] >= 3]["d"] > 1).all(), f"{est['ID_contrato'].nunique()} contratos em moeda estrangeira, todos com cotação variando por mês")
    vit = c[c["tipo_contrato"] == "Vitalício"]
    regra(vit["data_fim"].isna().all(), f"{len(vit)} contratos vitalícios (casas de apostas) sem data de fim")
    regra(f["Data"].max().date() <= FIM and (f["faturamento_brl"] > 0).all() and c["ID_contrato"].is_unique,
          f"faturas até {f['Data'].max():%d/%m/%Y} (corte {FIM:%d/%m/%Y}), valores positivos, IDs únicos")
    return falhas, rel


def main() -> None:
    for tentativa in range(MAX_TENTATIVAS):
        try:
            r = gerar_tudo(SEED + tentativa)
        except CalibracaoImpossivel:
            continue
        falhas, relatorio = checar_regras(r)
        if not falhas:
            break
    else:
        raise RuntimeError("Nenhuma semente atendeu todas as regras:\n" + "\n".join(falhas))

    c, f, m = r["contratos"], r["faturamento"], r["mensal"]
    c.to_csv(ARQ_CONTRATOS, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")
    f.to_csv(ARQ_FATURAMENTO, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")
    m.to_csv(ARQ_MENSAL, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")
    comp = comparar_com_ti(m)
    if comp is not None:
        comp.to_csv(ARQ_COMPARATIVO, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")

    ano = f["Data"].dt.year
    print(f"Semente usada: {SEED + tentativa}")
    print(f"{ARQ_CONTRATOS}: {len(c)} contratos | {ARQ_FATURAMENTO}: {len(f):,} faturas | {ARQ_MENSAL}: {len(m)} meses")
    print(f"Faturamento 2025: R$ {f.loc[ano == 2025, 'faturamento_brl'].sum():,.0f} | 2026 (até {FIM:%d/%m}): R$ {f.loc[ano == 2026, 'faturamento_brl'].sum():,.0f}")
    print("\nRegras verificadas:")
    print("\n".join(relatorio))
    if comp is None:
        print(f"\nObs.: {ARQ_COMPARATIVO} não foi gerado, pois {ARQ_REALIZADO} e {ARQ_ORCADO} não estão nesta pasta. "
              "Rode gerar_dados_ti.py primeiro (na mesma pasta) para gerar o comparativo.")
    else:
        t = comp.dropna(subset=["realizado_ti"])
        print(f"\nComparativo com TI ({ARQ_COMPARATIVO}): {len(t)} meses em comum | "
              f"faturamento > realizado em {int((t['faturamento_brl'] > t['realizado_ti']).sum())} de {len(t)} meses | "
              f"realizado de TI = {t['realizado_ti'].sum() / t['faturamento_brl'].sum():.1%} do faturamento")


if __name__ == "__main__":
    main()
