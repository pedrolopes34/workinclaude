# %% [markdown]
# # E4 — Decreto SP nº 68.805/2024 × resultados (notebook separado)
# Decreto de 24/08/2024: situação de emergência por incêndios florestais em **45 municípios**, com base nas ocorrências
# de **4 a 24 de agosto de 2024**, validade de 180 dias. O decreto é um **ato administrativo** (pedidos e relatórios
# da Defesa Civil), não um mapa de área queimada: aqui ele é uma **referência externa, independente** dos dois métodos,
# não verdade de campo. Lembrete para o texto: os 63 foram escolhidos por anomalia/volume de focos em agosto/2024,
# então a amostra já é enviesada para municípios com fogo.
#
# **Como rodar:** Ambiente de execução → Executar tudo. Nada para preencher.
# **Só lê** arquivos que já existem (Tabela Final e saídas do notebook principal `estratificacao_cobertura`) e grava
# tudo numa pasta nova: `estratificacao_cobertura_premio_mapbiomas/e4_decreto_68805/`. Nenhum arquivo existente é
# alterado. Se algum insumo faltar, a parte que depende dele é pulada e o relatório diz isso; o resto segue.
#
# - **1** Presença de agrupamento × decreto (Fisher) e métricas da Tabela entre os grupos (Mann-Whitney + AUC).
# - **2** Datas dos eventos do agrupamento × janela oficial 4–24/08.
# - **3** Critério de positivo (antigo e recalculado D4) × decreto.
# - **4** Cobertura por zona separada por decreto (composição agregada e razões de enriquecimento).
# - **5** `RELATORIO_E4.md`.

# %%
import os, re, unicodedata, traceback, datetime as dt
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats

RAIZ_DRIVE = Path(os.environ.get('E4_RAIZ_DRIVE', '/content/gdrive'))
if not (RAIZ_DRIVE / 'MyDrive').exists():
    from google.colab import drive
    drive.mount(str(RAIZ_DRIVE))   # só monta; nada é apagado
MYDRIVE = RAIZ_DRIVE / 'MyDrive'

STATUS = {}

class etapa:
    """Roda um bloco; se der erro, registra e segue (nenhuma célula interrompe o notebook)."""
    def __init__(self, nome): self.nome = nome
    def __enter__(self): print(f'\n=== {self.nome} ==='); return self
    def __exit__(self, tipo, valor, tb):
        if tipo is None:
            STATUS[self.nome] = ('ok', '')
        else:
            STATUS[self.nome] = ('falhou', f'{tipo.__name__}: {str(valor)[:300]}')
            print(f'  ✗ {self.nome} não concluída — {tipo.__name__}: {valor}')
            traceback.print_exception(tipo, valor, tb, limit=2)
        return True

def _nf(s):
    return unicodedata.normalize('NFC', str(s)).strip().casefold()

def norm_nome(s):
    """'São_José do Rio Preto' -> 'sao jose do rio preto'."""
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', s.replace('_', ' ')).strip().lower()

def fdr_bh(p):
    p = np.asarray(p, float)
    q = np.full_like(p, np.nan)
    ok = np.isfinite(p)
    if ok.sum():
        ps = p[ok]; o = np.argsort(ps)
        r = np.minimum.accumulate((ps[o] * len(ps) / (np.arange(len(ps)) + 1))[::-1])[::-1]
        tmp = np.empty_like(ps); tmp[o] = np.minimum(r, 1); q[ok] = tmp
    return q

def md_tabela(df, casas=3):
    df = df.copy()
    for c in df.columns:
        if pd.api.types.is_float_dtype(df[c]):
            df[c] = df[c].map(lambda v: '' if pd.isna(v) else f'{v:.{casas}f}'.replace('.', ','))
    cab = '| ' + ' | '.join(map(str, df.columns)) + ' |\n|' + '---|' * len(df.columns) + '\n'
    return cab + '\n'.join('| ' + ' | '.join(map(str, r)) + ' |' for r in df.astype(str).values) + '\n'

# ---- pasta de saída do notebook principal (só leitura) ----
def achar_pasta(nome, raiz=MYDRIVE, prof=5):
    for r, dirs, _ in os.walk(raiz):
        if r.count(os.sep) - str(raiz).count(os.sep) >= prof:
            dirs[:] = []; continue
        dirs[:] = [d for d in dirs if not d.startswith('.')]
        for d in dirs:
            if _nf(d) == _nf(nome):
                return Path(r) / d
    raise FileNotFoundError(f'Pasta "{nome}" não encontrada no MyDrive.')

OUT = achar_pasta('estratificacao_cobertura_premio_mapbiomas')
E4 = OUT / 'e4_decreto_68805'
E4.mkdir(exist_ok=True)
print('[saídas do notebook principal]', OUT)
print('[saída deste notebook]', E4)

def achar_arquivo(nome):
    """Procura pelo nome exato: primeiro no índice do Drive gravado pelo notebook principal, depois na pasta da pesquisa."""
    idx = OUT / '00_config' / 'indice_drive_v2.csv'
    if idx.exists():
        i = pd.read_csv(idx)
        m = i[i['nome'].str.casefold() == nome.casefold()].sort_values('mtime', ascending=False)
        for c in m['caminho']:
            if Path(c).exists():
                return Path(c)
    base = OUT.parent.parent   # .../Pesquisa_Cientifica_Fev26Out27
    for r, dirs, arqs in os.walk(base):
        dirs[:] = [d for d in dirs if not d.startswith('.') and Path(r, d) != OUT]
        for a in arqs:
            if a.casefold() == nome.casefold():
                return Path(r) / a
    raise FileNotFoundError(f'"{nome}" não encontrado.')

# %% [markdown]
# ## 0. Lista do decreto e junção com os 63 municípios
# Anexo do Decreto 68.805/2024 fornecido pelo pesquisador. "São Luís do Paraitinga" no anexo = "São Luiz do Paraitinga"
# no IBGE (grafia oficial, usada aqui).

# %%
DECRETO_68805 = [
    'Águas da Prata', 'Alumínio', 'Amparo', 'Bananal', 'Bebedouro', 'Bernardino de Campos', 'Boa Esperança do Sul',
    'Brodowski', 'Coronel Macedo', 'Dourado', 'Iacanga', 'Ibitinga', 'Itápolis', 'Itirapina', 'Jaú', 'Lucélia',
    'Luís Antônio', 'Monte Alegre do Sul', 'Monte Azul Paulista', 'Morro Agudo', 'Nova Granada', 'Pedregulho',
    'Piracicaba', 'Pirapora do Bom Jesus', 'Pitangueiras', 'Poloni', 'Pompeia', 'Pontal', 'Presidente Epitácio',
    'Ribeirão Preto', 'Rosana', 'Sabino', 'Salmourão', 'Santo Antônio da Alegria', 'Santo Antônio do Aracanguá',
    'São José do Rio Preto', 'São Luiz do Paraitinga', 'São Simão', 'Sertãozinho', 'Tabatinga', 'Taquarituba',
    'Torrinha', 'Ubarana', 'Urupês', 'Valentim Gentil']
JANELA_DECRETO = (4, 24)   # dias de agosto/2024 do decreto
assert len(DECRETO_68805) == 45 and len(set(DECRETO_68805)) == 45
DEC = {norm_nome(m) for m in DECRETO_68805}
MUN = None

with etapa('0 Municípios da amostra × decreto'):
    MUN = pd.read_csv(OUT / '00_config' / 'municipios_63.csv')
    MUN['tem_cluster'] = MUN['tem_cluster'].astype(str) == 'True'
    MUN['positivo_criterio_antigo'] = MUN['positivo_criterio_antigo'].astype(str) == 'True'
    MUN['decreto'] = MUN['label'].map(norm_nome).isin(DEC)
    MUN['_n'] = MUN['label'].map(norm_nome)
    assert len(MUN) == 63, f'esperava 63 municípios, achei {len(MUN)}'
    print(f'{int(MUN["decreto"].sum())} dos 63 estão no decreto:', ', '.join(sorted(MUN.loc[MUN['decreto'], 'label'])))

with etapa('0 Tabela Final (focos, agrupamentos, datas dos eventos)'):
    _arq = achar_arquivo('Tabela_Final_63_Municipios.xlsx')
    print('  lendo (sem alterar):', _arq)
    _tf = pd.read_excel(_arq, sheet_name=0, header=1)
    _tf.columns = [re.sub(r'\s+', ' ', str(c)).strip() for c in _tf.columns]
    _col = lambda ini: next(c for c in _tf.columns if c.startswith(ini))
    _tf = _tf[_tf['Cidade'].notna()].assign(_n=lambda d: d['Cidade'].map(norm_nome))
    _tf = _tf[[ '_n', _col('N° Focos'), _col('N° Clusters'), _col('Validação Temporal')]]
    _tf.columns = ['_n', 'n_focos_ago24', 'n_clusters_ago24', 'validacao_temporal']
    MUN = MUN.merge(_tf, on='_n', how='left')
    print('  casados com a Tabela:', int(MUN['n_focos_ago24'].notna().sum()), '/ 63')

with etapa('0 Critério recalculado D4 (p cluster × MapBiomas)'):
    _c = pd.read_csv(OUT / 'criterio_recalculado_lado_a_lado.csv')[['label', 'p_cluster_x_mapbiomas',
                                                                     'positivo_criterio_recalculado']]
    MUN = MUN.merge(_c, on='label', how='left')

with etapa('0 Gravar municipios_63_com_decreto.csv'):
    MUN.drop(columns='_n').to_csv(E4 / 'municipios_63_com_decreto.csv', index=False)

def comparar(df, col):
    a = pd.to_numeric(df.loc[df['decreto'], col], errors='coerce').dropna()
    b = pd.to_numeric(df.loc[~df['decreto'], col], errors='coerce').dropna()
    if len(a) == 0 or len(b) == 0:
        return None
    u = stats.mannwhitneyu(a, b, alternative='two-sided')
    return {'metrica': col, 'n_decreto': len(a), 'n_fora': len(b), 'mediana_decreto': float(a.median()),
            'mediana_fora': float(b.median()), 'AUC': float(u.statistic / (len(a) * len(b))),
            'p_mann_whitney': float(u.pvalue)}

# %% [markdown]
# ## 1. Presença de agrupamento e métricas × decreto
# AUC = probabilidade de um município do decreto ter valor maior que um de fora (0,5 = não separa os grupos).
# FDR (Benjamini-Hochberg) dentro de cada subconjunto.

# %%
with etapa('1 Presença de agrupamento e métricas × decreto'):
    ct = pd.crosstab(MUN['decreto'], MUN['tem_cluster']).reindex(index=[True, False], columns=[True, False], fill_value=0)
    p_f = float(stats.fisher_exact(ct.values)[1])
    pd.DataFrame({'grupo': ['decreto', 'fora do decreto'], 'com_agrupamento': ct[True].values,
                  'sem_agrupamento': ct[False].values, 'fisher_p': [p_f, np.nan]}
                 ).to_csv(E4 / 'e4_agrupamento_x_decreto.csv', index=False)
    print(ct, '\nFisher p =', round(p_f, 4))
    met = [c for c in ['n_focos_ago24', 'n_clusters_ago24', 'area_mapbiomas_km2', 'area_dnbr_km2', 'area_cluster_km2',
                       'IoU_dNBR_x_MapBiomas', 'IoU_cluster_x_MapBiomas', 'recall_tabela_pct',
                       'p_cluster_x_mapbiomas'] if c in MUN]
    partes = []
    for nome, d in [('63 municípios', MUN), ('só os com agrupamento', MUN[MUN['tem_cluster']])]:
        t = pd.DataFrame([r for r in (comparar(d, c) for c in met) if r]).assign(subconjunto=nome)
        t['p_fdr_bh'] = fdr_bh(t['p_mann_whitney'])
        partes.append(t)
    MET = pd.concat(partes, ignore_index=True)
    MET.to_csv(E4 / 'e4_metricas_x_decreto.csv', index=False)
    print(MET.round(3).to_string(index=False))

# %% [markdown]
# ## 2. Datas dos eventos do agrupamento × janela do decreto (4–24/08)
# Lido da coluna "Validação Temporal" da Tabela (dia inicial–final dos eventos de agosto). O MapBiomas Fogo é mensal e
# não permite essa verificação.

# %%
with etapa('2 Datas dos eventos × janela do decreto'):
    def dias(s):
        m = re.search(r'dia (\d+)(?:\s*[–-]\s*(\d+))?', str(s))
        return (int(m.group(1)), int(m.group(2) or m.group(1))) if m else (np.nan, np.nan)
    d = MUN[MUN['tem_cluster']].copy()
    d[['dia_inicial', 'dia_final']] = pd.DataFrame(d['validacao_temporal'].map(dias).tolist(), index=d.index)
    j0, j1 = JANELA_DECRETO
    d['algum_dia_na_janela'] = (d['dia_inicial'] <= j1) & (d['dia_final'] >= j0)
    d['todos_os_dias_na_janela'] = (d['dia_inicial'] >= j0) & (d['dia_final'] <= j1)
    d[['label', 'decreto', 'validacao_temporal', 'dia_inicial', 'dia_final', 'algum_dia_na_janela',
       'todos_os_dias_na_janela']].to_csv(E4 / 'e4_datas_eventos_x_janela.csv', index=False)
    DAT = d.groupby('decreto').agg(n=('label', 'count'), datas_lidas=('dia_inicial', 'count'),
                                   algum_dia_na_janela=('algum_dia_na_janela', 'sum'),
                                   todos_os_dias_na_janela=('todos_os_dias_na_janela', 'sum')).reset_index()
    DAT.to_csv(E4 / 'e4_datas_resumo.csv', index=False)
    print(DAT.to_string(index=False))
    print('Decreto com dias fora da janela:\n',
          d.loc[d['decreto'] & ~d['todos_os_dias_na_janela'], ['label', 'dia_inicial', 'dia_final']].to_string(index=False))

# %% [markdown]
# ## 3. Critério de positivo × decreto

# %%
with etapa('3 Critério de positivo × decreto'):
    lin = []
    for col, nome in [('positivo_criterio_antigo', 'antigo (Recall ≥ 50% ou p cluster × dNBR < 0,05)'),
                      ('positivo_criterio_recalculado', 'recalculado D4 (Recall ≥ 50% ou p cluster × MapBiomas < 0,05)')]:
        if col not in MUN:
            continue
        v = MUN[col].astype(str) == 'True'
        ct = pd.crosstab(MUN['decreto'], v).reindex(index=[True, False], columns=[True, False], fill_value=0)
        lin.append({'criterio': nome, 'positivos_decreto': int(ct.loc[True, True]), 'n_decreto': int(ct.loc[True].sum()),
                    'positivos_fora': int(ct.loc[False, True]), 'n_fora': int(ct.loc[False].sum()),
                    'fisher_p': float(stats.fisher_exact(ct.values)[1])})
    POS = pd.DataFrame(lin)
    POS.to_csv(E4 / 'e4_positivos_x_decreto.csv', index=False)
    print(POS.to_string(index=False))

# %% [markdown]
# ## 4. Cobertura por zona, separada por decreto (cenário principal)
# Composição agregada (soma das áreas) de B, Z1, Z2, Z3 e Z1∪Z3 em cada grupo; comparação das razões de
# enriquecimento por município entre os grupos (Mann-Whitney; FDR dentro da tabela). Pitangueiras: versão original.

# %%
with etapa('4 Composição por zona × decreto'):
    tz = pd.read_csv(OUT / 'tabela_zonas_por_municipio.csv')
    tz = tz[(tz['cenario'] == 'principal') & ((tz['label'] != 'Pitangueiras') | (tz['versao_dnbr'] == 'original'))]
    u = tz[tz['zona'].isin(['Z1', 'Z3'])].assign(zona='Z1∪Z3')
    z = pd.concat([tz[tz['zona'].isin(['B', 'Z1', 'Z2', 'Z3'])], u]).dropna(subset=['grupo'])
    z['decreto'] = z['label'].map(norm_nome).isin(DEC)
    if z['decreto'].nunique() < 2:
        avisos = 'só um dos grupos aparece na tabela de zonas'
        print('  ⚠', avisos)
    COMP = (z.groupby(['decreto', 'zona', 'grupo'])['area_km2'].sum()
            / z.groupby(['decreto', 'zona'])['area_km2'].sum() * 100).rename('pct_agregado').reset_index()
    COMP['n_municipios'] = COMP.apply(lambda r: z[(z['decreto'] == r['decreto']) & (z['zona'] == r['zona'])]['label'].nunique(), axis=1)
    COMP.to_csv(E4 / 'e4_composicao_por_decreto.csv', index=False)
    print(COMP[COMP['grupo'].isin(['Cana-de-açúcar', 'Vegetação nativa'])].pivot_table(
        index='zona', columns=['grupo', 'decreto'], values='pct_agregado').round(1).to_string())

with etapa('4 Razão de enriquecimento × decreto'):
    e = pd.read_csv(OUT / '05_zonas' / 'enriquecimento_por_municipio.csv')
    e = e[(e['cenario'] == 'principal') & e['zona'].isin(['Z1', 'Z2', 'Z3', 'Z4'])]
    e['decreto'] = e['label'].map(norm_nome).isin(DEC)
    lin = []
    for (zn, g), d in e.groupby(['zona', 'grupo']):
        a = d.loc[d['decreto'], 'razao_enriquecimento'].dropna()
        b = d.loc[~d['decreto'], 'razao_enriquecimento'].dropna()
        if len(a) and len(b):
            r = stats.mannwhitneyu(a, b, alternative='two-sided')
            lin.append({'zona': zn, 'grupo': g, 'n_decreto': len(a), 'n_fora': len(b),
                        'mediana_razao_decreto': a.median(), 'mediana_razao_fora': b.median(), 'p_mann_whitney': r.pvalue})
    if not lin:
        raise ValueError('tabela de enriquecimento sem municípios dos dois grupos (decreto e fora) para comparar')
    ENR = pd.DataFrame(lin)
    ENR['p_fdr_bh'] = fdr_bh(ENR['p_mann_whitney'])
    ENR.to_csv(E4 / 'e4_enriquecimento_por_decreto.csv', index=False)
    print(ENR[ENR['grupo'].isin(['Cana-de-açúcar', 'Vegetação nativa'])].round(3).to_string(index=False))
    print('Testes com FDR < 0,05:', int((ENR['p_fdr_bh'] < 0.05).sum()), 'de', len(ENR))

# %% [markdown]
# ## 5. RELATORIO_E4.md

# %%
def secao(titulo, fn):
    try:
        return f'## {titulo}\n' + fn()
    except Exception as ex:
        return f'## {titulo}\n_Não disponível ({type(ex).__name__}: {str(ex)[:200]}). Ver status._\n'

with etapa('5 RELATORIO_E4.md'):
    ler = lambda n: pd.read_csv(E4 / n)
    R = ['# E4 — Decreto SP nº 68.805/2024 × resultados\n',
         f'Gerado em {dt.datetime.now():%d/%m/%Y %H:%M}. Arquivos em `e4_decreto_68805/`.\n',
         'Decreto de 24/08/2024: situação de emergência por incêndios florestais em 45 municípios, ocorrências de '
         '4 a 24/08/2024, validade de 180 dias. Referência **administrativa e independente** dos dois métodos (não é '
         'verdade de campo). A amostra de 63 foi escolhida por anomalia/volume de focos em agosto/2024.\n',
         '## Decisões\n'
         '- "São Luís do Paraitinga" (anexo) casado com "São Luiz do Paraitinga" (IBGE).\n'
         '- Testes: Fisher exato (tabelas 2×2); Mann-Whitney bilateral com AUC = U/(n1·n2); FDR de Benjamini-Hochberg '
         'dentro de cada tabela.\n'
         '- Janela do decreto = dias 4 a 24 de agosto de 2024; datas dos eventos lidas da coluna "Validação Temporal" '
         'da Tabela Final.\n'
         '- Cobertura: cenário principal (Cobertura 2024, MapBiomas Fogo nos meses entre as imagens); Pitangueiras na '
         'versão original; Z1∪Z3 = soma das áreas de Z1 e Z3.\n',
         '## Status\n' + md_tabela(pd.DataFrame([{'etapa': k, 'status': s, 'detalhe': x} for k, (s, x) in STATUS.items()]))]
    R.append(secao('Municípios da amostra no decreto', lambda: (
        f'{int(MUN["decreto"].sum())} dos 63: ' + ', '.join(sorted(MUN.loc[MUN['decreto'], 'label'])) + '.\n')))
    R.append(secao('1. Presença de agrupamento × decreto', lambda: md_tabela(ler('e4_agrupamento_x_decreto.csv'), 4)))
    R.append(secao('1. Métricas × decreto', lambda: md_tabela(ler('e4_metricas_x_decreto.csv'), 3)))
    R.append(secao('2. Datas dos eventos × janela 4–24/08 (municípios com agrupamento)',
                   lambda: md_tabela(ler('e4_datas_resumo.csv'), 0)))
    R.append(secao('3. Critério de positivo × decreto', lambda: md_tabela(ler('e4_positivos_x_decreto.csv'), 4)))
    R.append(secao('4. Composição agregada por zona e grupo (% da área da zona)', lambda: md_tabela(
        ler('e4_composicao_por_decreto.csv').pivot_table(index=['zona', 'grupo'], columns='decreto',
                                                         values='pct_agregado').reset_index()
        .rename(columns={True: 'decreto', False: 'fora'}), 1)))
    R.append(secao('4. Razão de enriquecimento por município: decreto × fora',
                   lambda: md_tabela(ler('e4_enriquecimento_por_decreto.csv'), 3)))
    (E4 / 'RELATORIO_E4.md').write_text('\n'.join(R), encoding='utf-8')
    print('RELATORIO_E4.md gravado.')

print('\n=== RESUMO ===')
for k, (s, x) in STATUS.items():
    print(f'{"✓" if s == "ok" else "✗"} {k} {x}')
