# Habitar+ Investment Atlas

Dashboard interativo que responde às três perguntas da direção da Habitar+:

1. **Onde é que faltam mais casas** para quem já lá vive?
2. **Onde é que vai haver mais gente** à procura de casa nos próximos anos?
3. **Onde é que um investimento compensa**, para a comunidade e para quem investe?

Para cada pergunta há um cenário com um critério próprio. Cada cenário indica a **melhor opção**, uma **alternativa** e um **município a evitar**, e diz se a resposta é **construir ou reabilitar**. O dashboard tem duas vistas: **cidadãos** e **investidores**.

---

## Como correr

Requisitos: Python 3.10 ou superior.

```bash
# 1. Criar o ambiente e instalar as dependências (só na primeira vez)
python3 -m venv venv
source venv/bin/activate
pip install pandas openpyxl streamlit plotly

# 2. Limpar os dados (gera a pasta dados_limpos/)
python limpeza_dados.py --entrada dados --saida dados_limpos

# 3. (Opcional) Ver os rankings dos cenários no terminal
python indicadores.py

# 4. Abrir o dashboard
streamlit run app.py
```

O dashboard abre em **http://localhost:8501**.

Se não abrir:
- confirma que escreveste `http://` e não `https://`;
- se a porta estiver ocupada, corre `streamlit run app.py --server.port 8502`;
- em WSL ou numa máquina remota, usa o *Network URL* que o terminal mostra.

---

## Estrutura

```
dados/                      9 quadros PORDATA originais (.xlsx) + README dos dados
limpeza_dados.py            Passo 1: leitura e limpeza
indicadores.py              Passo 2: indicadores, cenários e recomendação
app.py                      Passo 3: dashboard Streamlit
dados_limpos/
  painel_municipal.csv      município × ano, uma coluna por indicador
  regional_nuts2.csv        indicadores que só existem por NUTS II
  indicadores.csv           indicadores finais, scores e resposta por município
  relatorio_qualidade.txt   verificação de cobertura, nulos e quebras de série
  <indicador>.csv           cada quadro em formato longo
```

---

## Como funciona

### 1. Limpeza (`limpeza_dados.py`)
- Lê a folha `Quadro` de cada Excel e passa do formato largo (anos em colunas) para o formato longo.
- Reconstrói a hierarquia territorial: Município → NUTS III → NUTS II.
- Cria um identificador único `nome | NUTS III`, porque há nomes repetidos (Lagoa, Calheta).
- Trata os símbolos PORDATA (`...`, `//`, `-`, `N`, `fr`) e marca as quebras de série (`┴`).
- Validação: a soma dos 308 municípios bate exatamente com o total de Portugal.

### 2. Indicadores (`indicadores.py`)
Os dados não trazem a população de cada município. Por isso tudo é **normalizado por 1000 alojamentos** e calculado como **média de 2018–2022**, para reduzir o ruído nos concelhos pequenos.

| Indicador | O que mede |
|---|---|
| `cresc` | Crescimento populacional (saldo total) por 1000 casas |
| `migr` | Saldo migratório por 1000 casas |
| `migr_tend` | Aceleração migratória (2018–22 vs 2013–17) |
| `oferta` | Edifícios concluídos por 1000 casas |
| `pipeline` | Edifícios licenciados por 1000 casas (obra a caminho) |
| `concorrencia` | Licenças de obra nova por 1000 casas |
| `gap` | Défice: `cresc / 2,5 − oferta` (assume 2,5 pessoas por casa) |
| `pipeline_vs_procura` | Licenciamento menos a procura migratória |
| `estr_var` | Variação % de residentes estrangeiros entre 2017 e 2022 |
| `rehab_share` | % das licenças que são de reabilitação |
| `poder_compra` | Índice de poder de compra (PT = 100) |
| `mercado` | N.º de alojamentos (liquidez do mercado) |

Cada indicador é convertido em **percentil (0–100)**. Isto põe unidades diferentes na mesma escala e evita que valores extremos dominem.

### 3. Cenários
O score é uma média ponderada dos percentis (↑ mais é melhor, ↓ menos é melhor).

| Cenário | Pesos | Filtros |
|---|---|---|
| **A · Falta de casas agora** | Défice ↑ 50% · Oferta ↓ 25% · Obra licenciada ↓ 25% | ≥ 5000 alojamentos |
| **B · Procura futura** | Aceleração migratória ↑ 35% · Estrangeiros ↑ 30% · Saldo migratório ↑ 15% · Licenciamento vs procura ↓ 20% | ≥ 5000 alojamentos, saldo migratório > 0 |
| **C · Retorno** | Poder de compra ↑ 35% · Crescimento ↑ 25% · Mercado ↑ 20% · Défice ↑ 10% · Concorrência ↓ 10% | ≥ 5000 alojamentos, poder de compra ≥ 75, população a crescer |

**Escolhas:**
- **Melhor:** o 1.º do ranking.
- **Alternativa:** o seguinte de **outra NUTS III**, para diversificar o mercado.
- **A evitar:** o pior score entre os **25% de municípios maiores**, ou seja, os que parecem atrativos só pela dimensão.

**Construir ou reabilitar:**
- **Reabilitar:** a população não cresce, ou ≥ 60% das licenças já são de reabilitação.
- **Construir:** cresce, o licenciamento fica abaixo da procura e a reabilitação é < 30%.
- **Misto:** os restantes casos.

### 4. Dashboard (`app.py`)
- **Barra lateral:** seletor de cenário, vista Cidadãos/Investidores, sliders para ajustar os pesos e filtro por região.
- **Cartões:** melhor opção, alternativa e a evitar, com score, resposta e explicação adaptada ao público.
- **Ranking:** top 10 (mais prioritários) e últimos 5 (menos prioritários).
- **Procura vs oferta:** dispersão em que cada ponto é um município (à direita e em baixo = maior falta de casas).
- **Tabela** com colunas diferentes para cidadãos e para investidores.
- **Explorar município:** evolução dos saldos populacionais e das licenças (obra nova vs reabilitação).
- **Comparação entre cenários, recomendação final e limitações.**

---

## Resultados

| Cenário | Melhor | Alternativa | Evitar |
|---|---|---|---|
| A · Falta de casas agora | Odemira | Portimão | Ponte de Lima |
| B · Procura futura | Entroncamento | São João da Madeira | Évora |
| C · Retorno | Porto | Albufeira | Marco de Canaveses |

### Recomendação
**Seguir o cenário A e investir primeiro em Odemira, a construir.**
- É o cenário assente em factos já observados, não em projeções, e responde ao mandato social do programa.
- Odemira tem o maior défice do país: +42 residentes por 1000 casas por ano, contra 0,7 edifícios concluídos. Sugere-se habitação modular para trabalhadores agrícolas.
- **2.ª fase: São João da Madeira (construir)**, o único município no top 10 dos três cenários.
- **Lisboa e Porto: reabilitar.** A população não cresce, ou a reabilitação já domina o licenciamento.

---

## Limitações
- Não há dados de população absoluta, preços, rendas, emprego, casas vazias nem sobrelotação.
- O ficheiro de pressupostos referido no README dos dados não estava incluído. Assumimos **2,5 pessoas por casa**.
- As obras contam **edifícios, não fogos**, o que subestima a oferta nas cidades.
- Os alojamentos são estimativas desde 2011, e as obras concluídas desde 2021.
- Os estrangeiros não incluem residentes em situação irregular.
- A dimensão do agregado e a escolaridade só existem por NUTS II e não entram no ranking.
- Municípios com menos de 5000 alojamentos estão excluídos dos rankings.
