"""
Habitar+ Investment Atlas — Passo 1: leitura e limpeza dos quadros PORDATA.

Lê os 9 Excel (folha "Quadro"), converte o formato largo em formato longo,
reconstrói a hierarquia territorial (Município -> NUTS III -> NUTS II) e
grava:
  dados_limpos/<indicador>.csv     uma linha por território x categoria x ano
  dados_limpos/painel_municipal.csv  uma linha por município x ano, uma coluna por indicador
  dados_limpos/regional_nuts2.csv    indicadores que só existem por NUTS II
  dados_limpos/relatorio_qualidade.txt

Uso:
  python limpeza_dados.py --entrada /caminho/para/dados --saida dados_limpos
"""
import argparse
import re
import unicodedata
from pathlib import Path

import openpyxl
import pandas as pd

# Identificação dos ficheiros por palavra-chave no nome (os nomes vêm com
# acentos trocados por "_" e, por vezes, com um prefixo aleatório).
FICHEIROS = {
    "concluidos":    "Conclu",
    "licenciados":   "Licenciados",
    "alojamentos":   "Familiares-cl",
    "densidade":     "Densidade",
    "saldos":        "Saldos",
    "estrangeiros":  "estrangeira",
    "poder_compra":  "Poder-de-compra",
    "dimensao_agregado": "Dimens",
    "escolaridade":  "escolaridade",
}

NIVEIS = ["NUTS 2013", "NUTS I", "NUTS II", "NUTS III", "Município"]

# Símbolos PORDATA (ver README). Valores com estes códigos ficam vazios.
SIMBOLOS_NULOS = {"-", "...", "//", "x", ""}
LINHA_CATEGORIA, LINHA_ANOS, PRIMEIRA_LINHA_DADOS = 10, 11, 12


def slug(texto: str) -> str:
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", t.lower()).strip("_")


def encontrar_ficheiro(pasta: Path, chave: str) -> Path:
    candidatos = [p for p in pasta.glob("*.xlsx") if chave.lower() in p.name.lower()]
    if len(candidatos) != 1:
        raise FileNotFoundError(f"Esperava 1 ficheiro com '{chave}', encontrei {len(candidatos)}")
    return candidatos[0]


def ler_valor(v):
    """Devolve (valor_numérico, flag_original). Trata símbolos e notas tipo '12,3 fr'."""
    if v is None:
        return None, None
    if isinstance(v, (int, float)):
        return float(v), None
    s = str(v).strip()
    if s in SIMBOLOS_NULOS:
        return None, s
    if s == "N":  # negligenciável
        return 0.0, "N"
    m = re.search(r"-?\d+(?:[.,]\d+)?", s)
    num = float(m.group().replace(",", ".")) if m else None
    flag = re.sub(r"-?\d+(?:[.,]\d+)?", "", s).strip() or None
    return num, flag


def ler_quadro(caminho: Path, indicador: str) -> pd.DataFrame:
    ws = openpyxl.load_workbook(caminho, read_only=True, data_only=True)["Quadro"]
    linhas = [list(r) for r in ws.iter_rows(values_only=True)]

    cab_cat, cab_anos = linhas[LINHA_CATEGORIA], linhas[LINHA_ANOS]
    assert cab_anos[0] == "Âmbito Geográfico", f"Cabeçalho inesperado em {caminho.name}"
    # Alguns quadros (ex.: saldos) têm os blocos na linha 9 em vez da 10.
    acima = linhas[LINHA_CATEGORIA - 1]
    if not any(c for c in cab_cat[2:]) and sum(1 for c in acima[2:] if c) > 1:
        cab_cat = acima

    # Categorias vêm em células fundidas: propagar para a direita.
    colunas, cat_atual = [], "Total"
    for i, ano in enumerate(cab_anos):
        if i < len(cab_cat) and cab_cat[i] is not None:
            cat_atual = str(cab_cat[i]).strip()
        if i < 2 or ano is None:
            continue
        txt = str(ano)
        colunas.append((i, cat_atual, int(re.sub(r"\D", "", txt)), "┴" in txt))

    registos, nuts2, nuts3 = [], None, None
    for r in linhas[PRIMEIRA_LINHA_DADOS:]:
        if not r or r[0] not in NIVEIS:
            continue  # notas de rodapé, legendas de símbolos, linhas vazias
        nivel, territorio = r[0], str(r[1]).strip()
        if nivel == "NUTS II":
            nuts2, nuts3 = territorio, None
        elif nivel == "NUTS III":
            nuts3 = territorio
        elif nivel in ("NUTS 2013", "NUTS I"):
            nuts2 = nuts3 = None
        for i, cat, ano, quebra in colunas:
            valor, flag = ler_valor(r[i] if i < len(r) else None)
            registos.append(dict(
                indicador=indicador, nivel=nivel, territorio=territorio,
                nuts2=nuts2 if nivel in ("NUTS II", "NUTS III", "Município") else None,
                nuts3=nuts3 if nivel == "Município" else (territorio if nivel == "NUTS III" else None),
                categoria=cat, ano=ano, valor=valor, flag=flag, quebra_serie=quebra,
            ))
    df = pd.DataFrame(registos)
    # Há municípios com o mesmo nome em regiões diferentes (ex.: Lagoa, Calheta):
    # o identificador único junta o nome à NUTS III.
    df["id_municipio"] = None
    m = df.nivel == "Município"
    df.loc[m, "id_municipio"] = df.loc[m, "territorio"] + " | " + df.loc[m, "nuts3"]
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--entrada", default="dados")
    ap.add_argument("--saida", default="dados_limpos")
    args = ap.parse_args()
    entrada, saida = Path(args.entrada), Path(args.saida)
    saida.mkdir(parents=True, exist_ok=True)

    quadros = {}
    for ind, chave in FICHEIROS.items():
        df = ler_quadro(encontrar_ficheiro(entrada, chave), ind)
        df.to_csv(saida / f"{ind}.csv", index=False)
        quadros[ind] = df

    # ---- Painel municipal: município x ano, uma coluna por indicador/categoria
    mun = pd.concat([d[d.nivel == "Município"] for d in quadros.values()])
    mun["variavel"] = mun.indicador + mun.categoria.map(
        lambda c: "" if c == "Total" else "_" + slug(c))
    painel = (mun.pivot_table(index=["id_municipio", "territorio", "nuts2", "nuts3", "ano"],
                              columns="variavel", values="valor", aggfunc="first")
                 .reset_index())
    painel.columns.name = None
    painel.to_csv(saida / "painel_municipal.csv", index=False)

    # ---- Indicadores só regionais
    reg = pd.concat([quadros["dimensao_agregado"], quadros["escolaridade"]])
    reg = reg[reg.nivel == "NUTS II"]
    reg.to_csv(saida / "regional_nuts2.csv", index=False)

    # ---- Relatório de qualidade
    linhas = []
    for ind, df in quadros.items():
        d = df[df.nivel == "Município"]
        alvo = d if len(d) else df[df.nivel == "NUTS II"]
        linhas.append(
            f"{ind:20s} nível={'Município' if len(d) else 'NUTS II':9s} "
            f"territórios={alvo.territorio.nunique():3d} "
            f"anos={alvo.ano.min()}–{alvo.ano.max()} ({alvo.ano.nunique()}) "
            f"categorias={alvo.categoria.nunique():2d} "
            f"nulos={alvo.valor.isna().sum():4d} "
            f"flags={dict(alvo.flag.value_counts())} "
            f"quebras_série={sorted(alvo[alvo.quebra_serie].ano.unique().tolist())}")
    ids = painel.id_municipio.nunique()
    linhas.append(f"\nMunicípios únicos no painel: {ids} (esperado 308)")
    dup = painel.drop_duplicates("id_municipio").territorio.value_counts()
    linhas.append(f"Nomes repetidos em regiões diferentes: {dup[dup > 1].index.tolist()}")
    rel = "\n".join(linhas)
    (saida / "relatorio_qualidade.txt").write_text(rel, encoding="utf-8")
    print(rel)


if __name__ == "__main__":
    main()
