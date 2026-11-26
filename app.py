"""
Habitar+ Investment Atlas — dashboard.
Executar:  streamlit run app.py
"""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import indicadores as ind

st.set_page_config(page_title="Habitar+ Investment Atlas", page_icon="🏘️", layout="wide")

# Cores (paleta validada da skill dataviz): destaque = azul, alternativa = aqua, evitar = laranja
AZUL, AQUA, LARANJA, CINZA = "#2a78d6", "#1baf7a", "#eb6834", "#b4b2ab"

ROTULOS = {
    "gap": "Défice procura − oferta",
    "oferta": "Oferta concluída",
    "pipeline": "Obra licenciada (a caminho)",
    "migr": "Saldo migratório",
    "migr_tend": "Aceleração migratória",
    "estr_var": "Crescimento de estrangeiros",
    "pipeline_vs_procura": "Licenciamento vs procura",
    "poder_compra": "Poder de compra",
    "cresc": "Crescimento populacional",
    "mercado": "Dimensão do mercado",
    "concorrencia": "Concorrência de obra nova",
}


@st.cache_data
def dados():
    return ind.calcular()


df = dados()

# ------------------------------------------------------------------ sidebar
st.sidebar.title("🏘️ Habitar+")
cid = st.sidebar.radio(
    "Cenário",
    list(ind.CENARIOS),
    format_func=lambda c: f"{c} · {ind.CENARIOS[c]['nome']}",
)
cen = ind.CENARIOS[cid]
publico = st.sidebar.radio("Vista", ["👪 Cidadãos", "💼 Investidores"], horizontal=True)

with st.sidebar.expander("⚖️ Ajustar pesos do cenário"):
    st.caption("Mexa nos pesos para testar a robustez do ranking.")
    pesos = []
    for c, w, d in cen["pesos"]:
        nw = st.slider(f"{ROTULOS[c]} ({'+' if d > 0 else '−'})", 0.0, 1.0, float(w), 0.05, key=f"{cid}-{c}")
        pesos.append((c, nw, d))
regioes = st.sidebar.multiselect("Regiões (NUTS II)", sorted(df.nuts2.unique()), default=sorted(df.nuts2.unique()))

# recalcular score com os pesos escolhidos (normalizados para somar 1)
tot = sum(w for _, w, _ in pesos) or 1
s = f"score_{cid}"
df[s] = sum((w / tot) * (df[f"p_{c}"] if d > 0 else 100 - df[f"p_{c}"]) for c, w, d in pesos).round(1)
vis = df[df.nuts2.isin(regioes)].copy()
if vis[f"elegivel_{cid}"].sum() < 2:
    st.warning("Selecione mais regiões — há poucos municípios elegíveis.")
    st.stop()
esc = ind.escolhas(vis, cid)

# ------------------------------------------------------------------ cabeçalho
st.title("Habitar+ Investment Atlas")
st.markdown(f"### Cenário {cid} — {cen['pergunta']}")
st.markdown(f"**Critério:** {cen['regra']}  \n"
            + " · ".join(f"{ROTULOS[c]} {'↑' if d > 0 else '↓'} **{w / tot:.0%}**" for c, w, d in pesos)
            + f"  \n<span style='color:gray'>Filtro: mín. {ind.MIN_ALOJ:,} alojamentos"
            + (" · poder de compra ≥ 75 · população a crescer" if cid == "C" else "")
            + (" · saldo migratório positivo" if cid == "B" else "")
            + " · médias 2018–2022 por 1000 alojamentos</span>", unsafe_allow_html=True)


def frase(r, papel):
    if publico.startswith("👪"):
        if papel == "evitar":
            return (f"Ganhou {r.cresc:+.1f} residentes por 1000 casas/ano. "
                    f"A pressão sobre a habitação é baixa face a outros municípios grandes.")
        return (f"Ganha {r.cresc:+.1f} residentes por 1000 casas/ano, mas só termina "
                f"{r.oferta:.1f} edifícios por 1000 casas. Estrangeiros residentes: {r.estr_var:+.0f}% desde 2017.")
    return (f"Poder de compra {r.poder_compra:.0f} (PT=100) · pipeline {r.pipeline:.1f} lic./1000 casas · "
            f"reabilitação {r.rehab_share:.0f}% das licenças")


c1, c2, c3 = st.columns(3)
for col, papel, titulo, cor in [(c1, "melhor", "🥇 Melhor opção", AZUL),
                                (c2, "alternativa", "🥈 Alternativa", AQUA),
                                (c3, "evitar", "⛔ A evitar", LARANJA)]:
    r = esc[papel]
    with col:
        st.markdown(f"<div style='border-left:6px solid {cor};padding:4px 12px'>"
                    f"<small>{titulo}</small><h3 style='margin:0'>{r.territorio}</h3>"
                    f"<small>{r.nuts3} · score {r[s]:.0f}/100 · <b>{r.resposta}</b></small></div>",
                    unsafe_allow_html=True)
        st.caption(frase(r, papel))

st.divider()

# ------------------------------------------------------------------ ranking + dispersão
picks = {esc["melhor"].id_municipio: "Melhor", esc["alternativa"].id_municipio: "Alternativa",
         esc["evitar"].id_municipio: "Evitar"}
cores_pick = {"Melhor": AZUL, "Alternativa": AQUA, "Evitar": LARANJA, "": CINZA}
vis["destaque"] = vis.id_municipio.map(picks).fillna("")

g1, g2 = st.columns([1, 1])
with g1:
    st.subheader("Mais e menos prioritários")
    el = vis[vis[f"elegivel_{cid}"]].sort_values(s, ascending=False)
    top, fundo = el.head(10), el.tail(5)
    rk = pd.concat([top, fundo]).iloc[::-1]
    rk["grupo"] = ["Menos prioritário"] * len(fundo) + ["Mais prioritário"] * len(top)
    fig = px.bar(rk, x=s, y="territorio", orientation="h", color="grupo",
                 color_discrete_map={"Mais prioritário": AZUL, "Menos prioritário": LARANJA},
                 hover_data={"nuts3": True, "resposta": True, s: ":.1f", "grupo": False},
                 labels={s: "Score (0–100)", "territorio": ""})
    fig.update_layout(height=480, margin=dict(l=0, r=10, t=10, b=0), bargap=0.25,
                      legend=dict(orientation="h", y=1.05, title=None))
    fig.update_xaxes(range=[0, 100])
    st.plotly_chart(fig, width="stretch")
    st.caption(f"Top 10 e últimos 5 entre {len(el)} municípios elegíveis.")

with g2:
    st.subheader("Procura vs oferta")
    fig = go.Figure()
    for nome in ["", "Evitar", "Alternativa", "Melhor"]:
        d = vis[vis.destaque == nome]
        fig.add_trace(go.Scatter(
            x=d.cresc, y=d.oferta, mode="markers+text" if nome else "markers", name=nome or "Outros municípios",
            text=d.territorio if nome else None, textposition="top center",
            marker=dict(size=13 if nome else 7, color=cores_pick[nome], opacity=1 if nome else 0.45,
                        line=dict(width=2, color="white")),
            customdata=d[["territorio", "resposta", s]],
            hovertemplate="<b>%{customdata[0]}</b><br>Crescimento %{x:.1f}/1000 casas<br>"
                          "Oferta %{y:.2f}/1000 casas<br>%{customdata[1]} · score %{customdata[2]:.0f}<extra></extra>"))
    fig.update_layout(height=480, margin=dict(l=0, r=10, t=10, b=0),
                      xaxis_title="Crescimento populacional (pessoas/1000 casas/ano)",
                      yaxis_title="Edifícios concluídos (por 1000 casas/ano)",
                      legend=dict(orientation="h", y=1.05))
    st.plotly_chart(fig, width="stretch")
    st.caption("À direita e em baixo = cresce muito e constrói pouco → maior falta de casas.")

st.divider()

# ------------------------------------------------------------------ tabela por público
st.subheader("👪 O que isto significa para quem cá vive" if publico.startswith("👪")
             else "💼 Indicadores para o investidor")
if publico.startswith("👪"):
    cols = {"territorio": "Município", "nuts3": "Região", s: "Score", "cresc": "Novos residentes /1000 casas",
            "oferta": "Casas novas /1000", "gap": "Défice", "estr_var": "Estrangeiros Δ% 2017–22", "resposta": "Resposta"}
else:
    cols = {"territorio": "Município", "nuts3": "Região", s: "Score", "poder_compra": "Poder de compra (PT=100)",
            "cresc": "Crescimento /1000", "pipeline": "Licenciados /1000", "concorrencia": "Obra nova lic. /1000",
            "rehab_share": "% reabilitação", "alojamentos": "Stock de casas", "resposta": "Resposta"}
tab = vis[vis[f"elegivel_{cid}"]].sort_values(s, ascending=False)[list(cols)].rename(columns=cols)
st.dataframe(tab.round(1), width="stretch", hide_index=True, height=300)

# ------------------------------------------------------------------ explorar município
with st.expander("🔎 Explorar um município"):
    m = st.selectbox("Município", df.sort_values("territorio").id_municipio,
                     index=int(df.sort_values("territorio").id_municipio.tolist().index(esc["melhor"].id_municipio)))
    r = df.set_index("id_municipio").loc[m]
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Score " + cid, f"{r[s]:.0f}")
    k2.metric("Crescimento /1000 casas", f"{r.cresc:+.1f}")
    k3.metric("Poder de compra", f"{r.poder_compra:.0f}")
    k4.metric("Resposta", r.resposta)
    p = pd.read_csv(ind.PAINEL)
    p = p[(p.id_municipio == m) & (p.ano >= 2009)]
    a, b = st.columns(2)
    sl = p.melt("ano", ["saldos_saldo_natural", "saldos_saldo_migratorio"], "tipo", "pessoas")
    sl["tipo"] = sl.tipo.map({"saldos_saldo_natural": "Natural", "saldos_saldo_migratorio": "Migratório"})
    a.plotly_chart(px.line(sl, x="ano", y="pessoas", color="tipo", markers=True, title="Saldos populacionais (pessoas)",
                           color_discrete_sequence=[AZUL, LARANJA]).update_layout(height=300), width="stretch")
    ob = p.melt("ano", ["licenciados_construcoes_novas", "licenciados_ampliacoes_alteracoes_e_reconstrucoes"], "tipo", "edifícios")
    ob["tipo"] = ob.tipo.map({"licenciados_construcoes_novas": "Obra nova",
                              "licenciados_ampliacoes_alteracoes_e_reconstrucoes": "Reabilitação"})
    b.plotly_chart(px.bar(ob, x="ano", y="edifícios", color="tipo", title="Edifícios licenciados",
                          color_discrete_sequence=[AZUL, AQUA]).update_layout(height=300, bargap=0.2),
                   width="stretch")

st.divider()

# ------------------------------------------------------------------ comparação + recomendação
st.subheader("O que muda entre cenários")
comp = []
for c, cc in ind.CENARIOS.items():
    e = ind.escolhas(dados(), c)
    comp.append({"Cenário": f"{c} · {cc['nome']}", "Melhor": e["melhor"].territorio,
                 "Alternativa": e["alternativa"].territorio, "Evitar": e["evitar"].territorio,
                 "Privilegia": cc["regra"]})
st.dataframe(pd.DataFrame(comp), width="stretch", hide_index=True)
st.markdown("""
- **A** mede a falta *atual*: premeia quem cresce sem construir (Odemira, com trabalhadores agrícolas imigrantes; Portimão).
- **B** olha para a *aceleração*: municípios médios onde a chegada de pessoas disparou nos últimos 5 anos (Entroncamento, São João da Madeira).
- **C** junta *capacidade de pagar e liquidez*: grandes mercados com poder de compra (Porto, Albufeira) — mas aqui a resposta já é reabilitar.
""")

st.success("""
**Recomendação: seguir o Cenário A — falta de casas agora.**
É o único assente em factos já observados (pessoas que chegaram e casas que não foram feitas), responde ao mandato social
de um programa habitacional e os seus vencedores têm também retorno razoável (Portimão está no top 5 do cenário C).

**Investir primeiro em Odemira — construir.** É o maior défice do país (+42 residentes por 1000 casas/ano contra 0,7 edifícios
concluídos) e quase não há obra a caminho. Recomenda-se construção nova e modular para trabalhadores.
**2.ª fase: São João da Madeira (construir)** — o único município no top 10 dos três cenários, a aposta mais robusta.
Em Lisboa e Porto a resposta é **reabilitar**: a população não cresce (Lisboa) ou a reabilitação já domina o licenciamento.
""")

with st.expander("⚠️ Limitações dos dados"):
    st.markdown("""
- **Não há população absoluta, preços, rendas, emprego, casas vazias nem sobrelotação.** Por isso tudo é normalizado por 1000 alojamentos.
- O ficheiro de *pressupostos* referido no README não estava incluído. Assumimos **2,5 pessoas por casa** para converter saldos em procura de casas.
- Os dados de obras contam **edifícios, não fogos**: um prédio de 40 apartamentos conta 1, o que subestima a oferta urbana.
- Alojamentos são estimativas desde 2011 e obras concluídas desde 2021. Estrangeiros não incluem residentes irregulares.
- Dimensão do agregado e escolaridade só existem por NUTS II e não foram usadas no ranking.
- Municípios com < 5000 alojamentos foram excluídos dos rankings (números pequenos → muito ruído).
""")
