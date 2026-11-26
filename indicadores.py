"""
Habitar+ Investment Atlas — Passo 2: indicadores e cenários.

Lê dados_limpos/painel_municipal.csv e calcula, por município:
  - indicadores normalizados por 1000 alojamentos (médias 2018–2022)
  - percentis 0–100 (robustos a outliers como Lisboa)
  - score dos 3 cenários + recomendação construir/reabilitar
Grava dados_limpos/indicadores.csv
"""
from pathlib import Path
import pandas as pd

PAINEL = Path("dados_limpos/painel_municipal.csv")
SAIDA = Path("dados_limpos/indicadores.csv")
JANELA = range(2018, 2023)          # médias de 5 anos para reduzir ruído
JANELA_ANT = range(2013, 2018)      # período anterior, para tendência
MIN_ALOJ = 5000                     # municípios mais pequenos: números demasiado voláteis

# ---------------------------------------------------------------- cenários
# Cada componente: (indicador, peso, sentido) — sentido +1 = mais é melhor para o score
CENARIOS = {
    "A": dict(
        nome="Falta de casas agora",
        pergunta="Onde é que faltam mais casas para quem já lá vive?",
        regra="Procura recente (saldo total) muito acima da oferta concluída, com pouca obra a caminho.",
        pesos=[("gap", 0.50, +1), ("oferta", 0.25, -1), ("pipeline", 0.25, -1)],
        filtro="alojamentos >= @MIN_ALOJ",
    ),
    "B": dict(
        nome="Procura futura",
        pergunta="Onde é que vai haver mais gente à procura de casa nos próximos anos?",
        regra="Atração migratória a acelerar (2018–22 vs 2013–17), crescimento de estrangeiros e licenciamento que não acompanha.",
        pesos=[("migr_tend", 0.35, +1), ("estr_var", 0.30, +1), ("migr", 0.15, +1), ("pipeline_vs_procura", 0.20, -1)],
        filtro="alojamentos >= @MIN_ALOJ and migr > 0",
    ),
    "C": dict(
        nome="Retorno comunidade + investidor",
        pergunta="Onde é que um investimento compensa, para a comunidade e para quem investe?",
        regra="Capacidade de pagar (poder de compra), crescimento sustentado e mercado grande (liquidez), com pouca concorrência de obra nova.",
        pesos=[("poder_compra", 0.35, +1), ("cresc", 0.25, +1), ("mercado", 0.20, +1), ("gap", 0.10, +1), ("concorrencia", 0.10, -1)],
        filtro="alojamentos >= @MIN_ALOJ and poder_compra >= 75 and cresc > 0",
    ),
}


def media(p, col, anos):
    return p[p.ano.isin(anos)].groupby("id_municipio")[col].mean()


def calcular() -> pd.DataFrame:
    p = pd.read_csv(PAINEL)
    base = p[p.ano == 2021].set_index("id_municipio")[
        ["territorio", "nuts2", "nuts3", "alojamentos", "densidade", "poder_compra", "estrangeiros"]].copy()
    k = 1000 / base.alojamentos

    base["cresc"] = media(p, "saldos_saldo_total", JANELA) * k
    base["migr"] = media(p, "saldos_saldo_migratorio", JANELA) * k
    base["natural"] = media(p, "saldos_saldo_natural", JANELA) * k
    base["migr_tend"] = base.migr - media(p, "saldos_saldo_migratorio", JANELA_ANT) * k
    base["oferta"] = media(p, "concluidos", JANELA) * k
    base["pipeline"] = media(p, "licenciados", JANELA) * k
    base["concorrencia"] = media(p, "licenciados_construcoes_novas", JANELA) * k
    # procura em "agregados": saldo total / ~2,5 pessoas por casa; edifícios ≈ fogos (aprox.)
    base["gap"] = base.cresc / 2.5 - base.oferta
    base["pipeline_vs_procura"] = base.pipeline - base.migr.clip(lower=0) / 2.5
    lic = media(p, "licenciados", JANELA)
    base["rehab_share"] = (media(p, "licenciados_ampliacoes_alteracoes_e_reconstrucoes", JANELA) / lic).fillna(0) * 100
    e = p.pivot_table(index="id_municipio", columns="ano", values="estrangeiros")
    base["estr_var"] = (e[2022] / e[2017].clip(lower=1) - 1) * 100
    base["estr_pct"] = e[2022] / base.alojamentos * 100   # estrangeiros por 100 casas
    base["crescimento_stock"] = (p.pivot_table(index="id_municipio", columns="ano", values="alojamentos")
                                 .pipe(lambda a: (a[2021] / a[2011] - 1) * 100))

    # percentis (0–100) sobre todos os municípios
    base["mercado"] = base.alojamentos
    for c in ["mercado", "cresc", "migr", "migr_tend", "oferta", "pipeline", "concorrencia", "gap",
              "pipeline_vs_procura", "estr_var", "poder_compra"]:
        base[f"p_{c}"] = base[c].rank(pct=True) * 100

    for cid, cen in CENARIOS.items():
        s = sum(w * (base[f"p_{c}"] if d > 0 else 100 - base[f"p_{c}"]) for c, w, d in cen["pesos"])
        elegivel = base.index.isin(base.query(cen["filtro"]).index)
        base[f"score_{cid}"] = s.round(1)
        base[f"elegivel_{cid}"] = elegivel

    base["resposta"] = base.apply(resposta, axis=1)
    return base.reset_index()


def resposta(r) -> str:
    """Construir: população a crescer e licenciamento abaixo da procura, com pouca reabilitação.
    Reabilitar: população estagnada/em queda (as casas existem, falta recuperá-las)
    ou reabilitação já domina o licenciamento (centros históricos).
    Misto: cresce e falta oferta, mas a reabilitação já tem peso."""
    if r.cresc <= 0 or r.rehab_share >= 60:
        return "Reabilitar"
    if r.pipeline_vs_procura < 0 and r.rehab_share < 30:
        return "Construir"
    return "Misto"


def escolhas(df: pd.DataFrame, cid: str) -> dict:
    """Melhor, alternativa (de outra NUTS III, para diversificar) e a evitar.
    'Evitar' = o pior entre municípios grandes (top 25% de alojamentos), i.e. os que à
    primeira vista parecem atrativos só pela dimensão."""
    s = f"score_{cid}"
    el = df[df[f"elegivel_{cid}"]].sort_values(s, ascending=False)
    melhor = el.iloc[0]
    alt = el[el.nuts3 != melhor.nuts3].iloc[0]
    grandes = df[df.alojamentos >= df.alojamentos.quantile(0.75)]
    evitar = grandes.sort_values(s).iloc[0]
    return dict(melhor=melhor, alternativa=alt, evitar=evitar)


if __name__ == "__main__":
    df = calcular()
    df.to_csv(SAIDA, index=False)
    cols = ["territorio", "nuts2", "alojamentos", "cresc", "migr", "oferta", "pipeline", "gap", "estr_var", "poder_compra", "resposta"]
    pd.set_option("display.width", 250)
    for cid, cen in CENARIOS.items():
        print(f"\n=== Cenário {cid}: {cen['nome']} ===")
        el = df[df[f"elegivel_{cid}"]].sort_values(f"score_{cid}", ascending=False)
        print(el[cols + [f"score_{cid}"]].head(6).round(1).to_string(index=False))
        e = escolhas(df, cid)
        print("→ melhor:", e["melhor"].territorio, "| alternativa:", e["alternativa"].territorio, "| evitar:", e["evitar"].territorio)
