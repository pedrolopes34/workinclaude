# %% [markdown]
# # Adendo 5 — F11 a F15 (notebook separado)
# **Como rodar:** Ambiente de execução → Executar tudo. Nada para preencher.
#
# Só **lê** o que já existe no Drive: rasters e tabelas do notebook principal `estratificacao_cobertura`, os
# `dNBR_bruto_*`, a Tabela Final e os focos INPE. Tudo o que é novo vai para `estratificacao_cobertura_premio_mapbiomas/adendo5/`.
# Nenhum arquivo existente é alterado. Cada parte roda isolada: se uma falhar, as outras seguem e o relatório diz o que
# faltou. Os resultados por município ficam guardados, então rodar de novo depois de uma queda do Colab retoma de onde
# parou.
#
# - **F11** Tamanho de mancha (componentes conexos, 8-vizinhança) de Z1, Z2 e Z3 em vegetação nativa, 2024.
# - **F12** Proximidade de focos INPE (≤ 1 km) do "excesso" do F10 × controle com sorteio (999), 2024 e 2023.
# - **F13** Regiões 6 e 7 da Mata Atlântica do MapBiomas Fogo Col. 4 (máscara de cana): busca no ATBD.
# - **F14** Recall só quando a área MapBiomas ≥ 16 pixels de 30 m (1,44 ha); critérios e decreto recontados.
# - **F15** Decreto: volume de focos × presença de agrupamento.
# - **RELATORIO_ADENDO5.md**.

# %%
import os, sys, re, json, math, subprocess, traceback, unicodedata, datetime as dt
from pathlib import Path

def _instalar_se_faltar(modulo, pacote=None):
    try:
        __import__(modulo)
    except ImportError:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', pacote or modulo], check=True)

for _m in ['rasterio', 'geopandas', 'pypdf', 'openpyxl']:
    _instalar_se_faltar(_m)

import numpy as np, pandas as pd, geopandas as gpd
import rasterio
from rasterio.features import rasterize
from shapely.geometry import mapping
from scipy import stats, ndimage

RAIZ_DRIVE = Path(os.environ.get('A5_RAIZ_DRIVE', '/content/gdrive'))
if not (RAIZ_DRIVE / 'MyDrive').exists():
    from google.colab import drive
    drive.mount(str(RAIZ_DRIVE))   # só monta; nada é apagado
MYDRIVE = RAIZ_DRIVE / 'MyDrive'

# ---- parâmetros (iguais aos do notebook principal) ----
LIMIAR_DNBR = 0.27
CRS_AREA_IGUAL = 'ESRI:102033'
MESES_JUL_SET = [7, 8, 9]
LIMIARES_MANCHA_HA = [0.54, 1.4]          # áreas mínimas citadas pelo pesquisador (ATBD Col. 4, 2.4/2.6)
DIST_FOCO_M = 1000
N_SORTEIOS = 999
SEMENTE = 42
AREA_MIN_MB_KM2 = 16 * 30 * 30 / 1e6     # F14: 16 pixels de 30 m = 0,0144 km² (1,44 ha)
# F13: municípios nas regiões 6/7 da Mata Atlântica (máscara de cana). Vazio = ainda não determinado (ver F13).
F13_MUNICIPIOS_REGIOES_6_7 = []

STATUS = {}

class etapa:
    """Roda um bloco; se der erro, registra e segue (nenhuma célula interrompe o notebook)."""
    def __init__(self, nome): self.nome = nome
    def __enter__(self): print(f'\n=== {self.nome} ==='); return self
    def __exit__(self, tipo, valor, tb):
        if tipo is None:
            STATUS.setdefault(self.nome, ('ok', ''))
        else:
            STATUS[self.nome] = ('falhou', f'{tipo.__name__}: {str(valor)[:300]}')
            print(f'  ✗ {self.nome} não concluída — {tipo.__name__}: {valor}')
            traceback.print_exception(tipo, valor, tb, limit=3)
        return True

def _nf(s):
    return unicodedata.normalize('NFC', str(s)).strip().casefold()

def norm_nome(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', s.replace('_', ' ')).strip().lower()

def fdr_bh(p):
    p = np.asarray(p, float); q = np.full_like(p, np.nan); ok = np.isfinite(p)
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
A5 = OUT / 'adendo5'
(A5 / 'cache').mkdir(parents=True, exist_ok=True)
print('[saídas do notebook principal]', OUT)
print('[saída deste notebook]', A5)

# Índice do Drive gravado pelo notebook principal (nome → caminho). Se não existir, varre o Drive uma vez.
_ARQ_IDX = OUT / '00_config' / 'indice_drive_v2.csv'
if _ARQ_IDX.exists():
    INDICE = pd.read_csv(_ARQ_IDX)
else:
    _l = []
    for r, dirs, arqs in os.walk(RAIZ_DRIVE):
        if str(r).startswith(str(OUT)) or '/.Trash' in r:
            dirs[:] = []; continue
        _l += [(a, os.path.join(r, a), 0.0) for a in arqs]
    INDICE = pd.DataFrame(_l, columns=['nome', 'caminho', 'mtime'])
INDICE['_nome'] = INDICE['nome'].str.casefold()

def achar(nome, obrigatorio=True):
    m = INDICE[INDICE['_nome'] == nome.casefold()].sort_values('mtime', ascending=False)
    for c in m['caminho']:
        if Path(c).exists():
            return Path(c)
    if obrigatorio:
        raise FileNotFoundError(f'"{nome}" não encontrado no Drive.')
    return None

# %% [markdown]
# ## 0. Insumos comuns (municípios, legenda, meses D5, rasters)

# %%
MUN = G_MUN = None
COD_NATIVA, MESES_D5 = [], {}
with etapa('0 Insumos comuns'):
    MUN = pd.read_csv(OUT / '00_config' / 'municipios_63.csv')
    MUN['tem_cluster'] = MUN['tem_cluster'].astype(str) == 'True'
    G_MUN = gpd.read_file(OUT / '01_municipios' / 'municipios_63.gpkg').set_index('label').to_crs('EPSG:4326')
    leg = pd.read_csv(OUT / '04_gee' / 'legenda_oficial_usada.csv')
    COD_NATIVA = [int(c) for c in leg.loc[leg['grupo'] == 'Vegetação nativa', 'codigo']]
    d5 = pd.read_csv(OUT / '04_gee' / 'd5_datas_imagens_e_meses.csv')
    MESES_D5 = {r['label']: [int(m) for m in str(r['meses_mb_d5']).split(';')] for _, r in d5.iterrows()}
    LABELS = list(MUN['label'])
    print(f'{len(LABELS)} municípios · códigos de vegetação nativa: {COD_NATIVA} · datas D5: {len(MESES_D5)}')

def ler_raster(caminho, banda=1):
    with rasterio.open(caminho) as s:
        return s.read(banda), s.profile.copy(), s.nodata

def ler_dnbr(caminho):
    a, perfil, nd = ler_raster(caminho)
    a = a.astype('float32')
    val = np.isfinite(a) & ((a != nd) if nd is not None else True)
    return a, val, perfil

def mascara_mun(label, perfil):
    g = gpd.GeoSeries([G_MUN.loc[label, 'geometry']], crs='EPSG:4326').to_crs(perfil['crs']).iloc[0]
    return rasterize([(mapping(g), 1)], out_shape=(perfil['height'], perfil['width']), transform=perfil['transform'],
                     fill=0, dtype='uint8', all_touched=False).astype(bool)

def area_pixel_km2(label, perfil):
    """Área do pixel (km²) corrigida para área igual, como no notebook principal."""
    t = perfil['transform']
    crs = rasterio.crs.CRS.from_user_input(perfil['crs'])
    s = gpd.GeoSeries([G_MUN.loc[label, 'geometry']], crs='EPSG:4326')
    fator = float(s.to_crs(CRS_AREA_IGUAL).area.iloc[0] / s.to_crs(crs).area.iloc[0])
    return abs(t.a * t.e - t.b * t.d) * fator / 1e6

def insumos_2024(label):
    """dNBR original, máscara do município, Cobertura 2024, Fogo mensal 2024 e área do pixel."""
    dn, val, perfil = ler_dnbr(achar(f'dNBR_bruto_{label}_2024.tif'))
    cob = ler_raster(OUT / '04_gee' / 'cobertura' / f'cobertura_2023_2024_{label}__original.tif', 2)[0]
    fogo = ler_raster(OUT / '04_gee' / 'fogo_mensal' / f'fogo_mensal_2024_{label}__original.tif', 1)[0]
    return dn, val, perfil, mascara_mun(label, perfil), cob, fogo, area_pixel_km2(label, perfil)

def insumos_2023(label):
    a4 = OUT / 'adendo4'
    dn, val, perfil = ler_dnbr(a4 / 'dnbr_2023' / f'dNBR_2023_{label}.tif')
    cob = ler_raster(OUT / '04_gee' / 'cobertura' / f'cobertura_2023_2024_{label}__original.tif', 1)[0]
    fogo = ler_raster(a4 / 'fogo_2023' / f'fogo_col4_mensal_2023_{label}.tif', 1)[0]
    return dn, val, perfil, mascara_mun(label, perfil), cob, fogo, area_pixel_km2(label, perfil)

def cache(nome):
    return A5 / 'cache' / f'{nome}.json'

# %% [markdown]
# ## F11. Tamanho de mancha em vegetação nativa (2024, cenário principal)
# Zonas como no notebook principal: Z1 = dNBR ≥ 0,27 e MapBiomas (meses D5), Z2 = só dNBR, Z3 = só MapBiomas, dentro do
# município e onde o dNBR é válido. Cada zona é cruzada com vegetação nativa (Cobertura 2024) e dividida em manchas
# por componentes conexos com **8-vizinhança**.
#
# Complementar: as manchas da **zona inteira** (todas as classes), porque a área mínima do MapBiomas vale para a mancha
# queimada como um todo. Para cada pixel de nativa, conta-se a área da mancha da zona inteira em que ele está.

# %%
ESTR8 = np.ones((3, 3), int)

def manchas(mask):
    """Rótulos (8-vizinhança) e nº de pixels de cada mancha (índice 0 = fundo)."""
    lab, n = ndimage.label(mask, structure=ESTR8)
    return lab, np.bincount(lab.ravel(), minlength=n + 1)

def f11_municipio(label):
    arq = cache(f'f11_{label}')
    if arq.exists():
        return json.loads(arq.read_text())
    if label not in MESES_D5:
        raise ValueError('sem meses D5')
    dn, val, perfil, mun, cob, fogo, px = insumos_2024(label)
    px_ha = px * 100
    dom = mun & val
    d = (dn >= LIMIAR_DNBR) & val
    mb = np.isin(fogo, MESES_D5[label])
    nat = np.isin(cob, COD_NATIVA)
    zonas = {'Z1': d & mb & dom, 'Z2': d & ~mb & dom, 'Z3': ~d & mb & dom}
    res = {'label': label, 'px_ha': px_ha, 'zonas': {}}
    for z, m in zonas.items():
        lab_n, cont_n = manchas(m & nat)
        areas = (cont_n[1:] * px_ha).astype(float)                 # área de cada mancha em nativa (ha)
        lab_z, cont_z = manchas(m)
        area_mancha_zona = cont_z[lab_z[m & nat]] * px_ha           # por pixel de nativa: área da mancha da zona inteira
        res['zonas'][z] = {'areas_manchas_nativa_ha': np.round(areas, 4).tolist(),
                           'area_nativa_ha': float(areas.sum()),
                           **{f'area_nativa_em_mancha_zona_inteira_lt_{l}_ha': float((area_mancha_zona < l).sum() * px_ha)
                              for l in LIMIARES_MANCHA_HA}}
    arq.write_text(json.dumps(res))
    return res

F11 = {}
with etapa('F11 manchas por município'):
    for lab in LABELS:
        try:
            F11[lab] = f11_municipio(lab)
        except Exception as e:
            print(f'  ✗ {lab}: {type(e).__name__}: {Path(str(e)).name if "No such file" in str(e) else str(e)[:150]}')
    print(f'  {len(F11)}/{len(LABELS)} municípios processados')
    if len(F11) < len(LABELS):
        STATUS['F11 manchas por município'] = ('parcial', f'{len(F11)}/{len(LABELS)} municípios (ver saída da célula)')

with etapa('F11 resumo'):
    def resumo_manchas(areas, area_total_ha):
        a = np.asarray(areas, float)
        if len(a) == 0:
            return {'n_manchas': 0, 'area_total_ha': 0.0}
        r = {'n_manchas': len(a), 'area_total_ha': float(a.sum()), 'area_mediana_mancha_ha': float(np.median(a)),
             'p25_ha': float(np.percentile(a, 25)), 'p75_ha': float(np.percentile(a, 75)),
             'p90_ha': float(np.percentile(a, 90)), 'maior_mancha_ha': float(a.max())}
        for l in LIMIARES_MANCHA_HA:
            r[f'pct_area_em_manchas_lt_{l}_ha'] = float(100 * a[a < l].sum() / a.sum())
            r[f'pct_manchas_lt_{l}_ha'] = float(100 * (a < l).mean())
        return r

    lin_ag, lin_mun = [], []
    for z in ['Z1', 'Z2', 'Z3']:
        todas = np.concatenate([np.asarray(F11[l]['zonas'][z]['areas_manchas_nativa_ha'], float) for l in F11]) \
            if F11 else np.array([])
        r = resumo_manchas(todas, None)
        tot = sum(F11[l]['zonas'][z]['area_nativa_ha'] for l in F11)
        for lm in LIMIARES_MANCHA_HA:
            r[f'pct_area_em_mancha_da_zona_inteira_lt_{lm}_ha'] = (
                100 * sum(F11[l]['zonas'][z][f'area_nativa_em_mancha_zona_inteira_lt_{lm}_ha'] for l in F11) / tot
                if tot else np.nan)
        lin_ag.append({'zona': z, 'n_municipios': len(F11), **r})
        for l in F11:
            rr = resumo_manchas(F11[l]['zonas'][z]['areas_manchas_nativa_ha'], None)
            lin_mun.append({'label': l, 'zona': z, **rr})
    F11_AG = pd.DataFrame(lin_ag)
    F11_MUN = pd.DataFrame(lin_mun)
    F11_AG.to_csv(A5 / 'f11_manchas_nativa_agregado.csv', index=False)
    F11_MUN.to_csv(A5 / 'f11_manchas_nativa_por_municipio.csv', index=False)

    # distribuição: nº de manchas e área por classe de tamanho
    BINS = [0, 0.06, 0.1, 0.25, 0.54, 1.4, 5, 25, 100, np.inf]   # 1 pixel de 20 m ≈ 0,04 ha; 2 pixels ≈ 0,08 ha
    NOMES = ['1 pixel (≤0,06)', '0,06–0,1', '0,1–0,25', '0,25–0,54', '0,54–1,4', '1,4–5', '5–25', '25–100', '>100']
    dist = []
    for z in ['Z1', 'Z2', 'Z3']:
        a = np.concatenate([np.asarray(F11[l]['zonas'][z]['areas_manchas_nativa_ha'], float) for l in F11])
        c = pd.cut(a, BINS, labels=NOMES, right=True)
        g = pd.DataFrame({'classe_ha': c, 'a': a}).groupby('classe_ha', observed=False)['a']
        dd = pd.DataFrame({'zona': z, 'n_manchas': g.size(), 'area_ha': g.sum()}).reset_index()
        dd['pct_area'] = 100 * dd['area_ha'] / a.sum()
        dist.append(dd)
    F11_DIST = pd.concat(dist, ignore_index=True)
    F11_DIST.to_csv(A5 / 'f11_distribuicao_tamanho.csv', index=False)

    # Z2 × Z1 e Z2 × Z3: fração da área em manchas < limiar, por município (Wilcoxon pareado)
    comp = []
    for l_ha in LIMIARES_MANCHA_HA:
        col = f'pct_area_em_manchas_lt_{l_ha}_ha'
        pv = F11_MUN.pivot_table(index='label', columns='zona', values=col)
        for outra in ['Z1', 'Z3']:
            par = pv[['Z2', outra]].dropna()
            p = stats.wilcoxon(par['Z2'], par[outra]).pvalue if len(par) >= 5 else np.nan
            comp.append({'limiar_ha': l_ha, 'comparacao': f'Z2 × {outra}', 'n_municipios': len(par),
                         'mediana_Z2_pct': par['Z2'].median(), f'mediana_outra_pct': par[outra].median(),
                         'p_wilcoxon': p})
    F11_COMP = pd.DataFrame(comp)
    F11_COMP['p_fdr_bh'] = fdr_bh(F11_COMP['p_wilcoxon'])
    F11_COMP.to_csv(A5 / 'f11_comparacao_Z2_Z1_Z3.csv', index=False)
    print(F11_AG.round(2).T.to_string())
    print(F11_COMP.round(4).to_string(index=False))

# %% [markdown]
# ## F12. Proximidade de focos INPE do "excesso" do F10
# Excesso = pixels de vegetação nativa (Cobertura do ano) **sem fogo MapBiomas em jul–set**, com dNBR válido e
# **≥ 0,27**, dentro do município (o mesmo conjunto do F10). Medida: fração a **≤ 1 km** de algum foco INPE de jul–set
# do mesmo ano.
#
# **Controle:** em cada município, sorteia-se o mesmo nº de pixels de vegetação nativa sem fogo MapBiomas (com dNBR
# válido, qualquer valor), sem reposição, 999 vezes (semente 42). Sortear n pixels sem reposição de um conjunto com K
# perto de foco dá um nº de "perto" com distribuição hipergeométrica, então cada sorteio é gerado direto dela (mesmo
# resultado do sorteio pixel a pixel, sem guardar milhões de pixels). p unilateral = (1 + nº de sorteios ≥ observado) / 1000.
#
# **Focos:** arquivo estadual do INPE (`focos_br_sp_ref_<ano>.csv`), se estiver no Drive; senão, a união dos
# arquivos `focos_stdbscan_<m>_2018_2024.csv` dos 63 (só focos dentro desses municípios). A distância é calculada numa
# grade com 1 km de margem, para contar focos logo além da borda do raster.

# %%
def ler_focos_csv(caminho):
    df = pd.read_csv(caminho, encoding='utf-8-sig', low_memory=False)
    df.columns = [c.strip().lower() for c in df.columns]
    lat = next(c for c in ['latitude', 'lat'] if c in df.columns)
    lon = next(c for c in ['longitude', 'lon', 'long'] if c in df.columns)
    cdat = next((c for c in ['data_pas', 'data_hora_gmt', 'datahora', 'data_hora', 'data'] if c in df.columns), None)
    if {'ano', 'mes'} <= set(df.columns):
        ano, mes = pd.to_numeric(df['ano'], errors='coerce'), pd.to_numeric(df['mes'], errors='coerce')
    else:
        d = pd.to_datetime(df[cdat], errors='coerce')
        ano, mes = d.dt.year, d.dt.month
    out = pd.DataFrame({'lat': pd.to_numeric(df[lat], errors='coerce'), 'lon': pd.to_numeric(df[lon], errors='coerce'),
                        'ano': ano, 'mes': mes})
    if 'id_bdq' in df.columns:
        out['id'] = df['id_bdq'].astype(str)
    else:
        out['id'] = out['lat'].round(5).astype(str) + '_' + out['lon'].round(5).astype(str) + '_' + \
            (df[cdat].astype(str) if cdat else '')
    return out.dropna(subset=['lat', 'lon', 'ano', 'mes'])

FOCOS, FONTE_FOCOS = {}, {}
with etapa('F12 focos INPE jul–set (2023 e 2024)'):
    for ano in (2023, 2024):
        cam = achar(f'focos_br_sp_ref_{ano}.csv', obrigatorio=False)
        if cam is not None:
            f = ler_focos_csv(cam)
            FONTE_FOCOS[ano] = f'estadual: {cam}'
        else:
            partes = []
            for lab in LABELS:
                c = achar(f'focos_stdbscan_{lab.lower()}_2018_2024.csv', obrigatorio=False)
                if c is None:
                    c = next((achar(n, obrigatorio=False) for n in INDICE.loc[
                        INDICE['_nome'].str.startswith(f'focos_stdbscan_{norm_nome(lab).replace(" ", "_")}'), 'nome']
                        if achar(n, obrigatorio=False)), None)
                if c is not None:
                    partes.append(ler_focos_csv(c))
            f = pd.concat(partes, ignore_index=True)
            FONTE_FOCOS[ano] = f'união dos focos_stdbscan_* de {len(partes)} municípios (só focos dentro deles)'
        f = f[(f['ano'] == ano) & f['mes'].isin(MESES_JUL_SET)].drop_duplicates('id')
        FOCOS[ano] = gpd.GeoDataFrame(f, geometry=gpd.points_from_xy(f['lon'], f['lat']), crs='EPSG:4326')
        print(f'  {ano}: {len(FOCOS[ano]):,} focos jul–set · fonte: {FONTE_FOCOS[ano]}')

def perto_de_foco(perfil, focos, dist_m=DIST_FOCO_M):
    """Máscara (na grade do raster) dos pixels a ≤ dist_m de algum foco. Grade com margem para focos além da borda."""
    t = perfil['transform']
    crs = rasterio.crs.CRS.from_user_input(perfil['crs'])
    h, w = perfil['height'], perfil['width']
    if crs.is_geographic:
        lat0 = t.f + t.e * h / 2
        ry, rx = abs(t.e) * 111320.0, abs(t.a) * 111320.0 * math.cos(math.radians(lat0))
    else:
        ry, rx = abs(t.e), abs(t.a)
    py, px_ = int(math.ceil(dist_m / ry)) + 1, int(math.ceil(dist_m / rx)) + 1
    pts = focos.to_crs(crs)
    col, row = ~t * (pts.geometry.x.values, pts.geometry.y.values)
    col, row = np.floor(col).astype(int) + px_, np.floor(row).astype(int) + py
    H, W = h + 2 * py, w + 2 * px_
    ok = (row >= 0) & (row < H) & (col >= 0) & (col < W)
    sem = np.ones((H, W), bool)
    sem[row[ok], col[ok]] = False
    if sem.all():
        return np.zeros((h, w), bool)
    dist = ndimage.distance_transform_edt(sem, sampling=(ry, rx))
    return dist[py:py + h, px_:px_ + w] <= dist_m

def f12_municipio(label, ano):
    arq = cache(f'f12_{ano}_{label}')
    if arq.exists():
        return json.loads(arq.read_text())
    dn, val, perfil, mun, cob, fogo, px = (insumos_2024 if ano == 2024 else insumos_2023)(label)
    pool = mun & val & np.isin(cob, COD_NATIVA) & ~np.isin(fogo, MESES_JUL_SET)
    exc = pool & (dn >= LIMIAR_DNBR)
    perto = perto_de_foco(perfil, FOCOS[ano])
    r = {'label': label, 'ano': ano, 'N_pool': int(pool.sum()), 'K_pool_perto': int((pool & perto).sum()),
         'n_excesso': int(exc.sum()), 'x_excesso_perto': int((exc & perto).sum()), 'area_pixel_km2': px}
    arq.write_text(json.dumps(r))
    return r

F12_MUN = {}
for ano in (2024, 2023):
    with etapa(f'F12 {ano}: por município'):
        if ano not in FOCOS:
            raise RuntimeError('focos do ano não carregados (ver célula anterior)')
        lin = []
        for lab in LABELS:
            try:
                lin.append(f12_municipio(lab, ano))
            except Exception as e:
                print(f'  ✗ {lab}: {type(e).__name__}: {Path(str(e)).name if "No such file" in str(e) else str(e)[:150]}')
        F12_MUN[ano] = pd.DataFrame(lin)
        print(f'  {len(lin)}/{len(LABELS)} municípios')
        if len(lin) < len(LABELS):
            STATUS[f'F12 {ano}: por município'] = ('parcial', f'{len(lin)}/{len(LABELS)} municípios')

with etapa('F12 resumo e controle (999 sorteios)'):
    rng = np.random.default_rng(SEMENTE)
    res, por_mun = [], []
    for ano in (2024, 2023):
        if ano not in F12_MUN or F12_MUN[ano].empty:
            continue
        d = F12_MUN[ano]
        d = d[(d['n_excesso'] > 0) & (d['N_pool'] > 0)].copy()
        obs = d['x_excesso_perto'].sum() / d['n_excesso'].sum()
        sim = np.zeros(N_SORTEIOS)
        for _, r in d.iterrows():
            sim += rng.hypergeometric(r['K_pool_perto'], r['N_pool'] - r['K_pool_perto'], r['n_excesso'], size=N_SORTEIOS)
        sim /= d['n_excesso'].sum()
        d['frac_excesso_perto_pct'] = 100 * d['x_excesso_perto'] / d['n_excesso']
        d['frac_controle_esperada_pct'] = 100 * d['K_pool_perto'] / d['N_pool']
        par = d[['frac_excesso_perto_pct', 'frac_controle_esperada_pct']].dropna()
        pw = stats.wilcoxon(par.iloc[:, 0], par.iloc[:, 1]).pvalue if len(par) >= 5 else np.nan
        res.append({'ano': ano, 'n_municipios_com_excesso': len(d), 'pixels_excesso': int(d['n_excesso'].sum()),
                    'area_excesso_km2': float((d['n_excesso'] * d['area_pixel_km2']).sum()),
                    'frac_excesso_perto_foco_pct': 100 * obs,
                    'controle_media_pct': 100 * sim.mean(), 'controle_ic95_inf_pct': 100 * np.percentile(sim, 2.5),
                    'controle_ic95_sup_pct': 100 * np.percentile(sim, 97.5),
                    'razao_obs_controle': obs / sim.mean() if sim.mean() else np.nan,
                    'p_sorteio_unilateral': (1 + int((sim >= obs).sum())) / (N_SORTEIOS + 1),
                    'mediana_municipios_excesso_pct': d['frac_excesso_perto_pct'].median(),
                    'mediana_municipios_controle_pct': d['frac_controle_esperada_pct'].median(),
                    'p_wilcoxon_pareado_municipios': pw, 'fonte_focos': FONTE_FOCOS.get(ano, ''),
                    'n_focos_jul_set': len(FOCOS[ano])})
        por_mun.append(d.assign(ano=ano))
    F12_RES = pd.DataFrame(res)
    F12_RES.to_csv(A5 / 'f12_proximidade_focos_resumo.csv', index=False)
    pd.concat(por_mun, ignore_index=True).to_csv(A5 / 'f12_proximidade_focos_por_municipio.csv', index=False)
    print(F12_RES.round(4).T.to_string())

# %% [markdown]
# ## F13. Regiões 6 e 7 da Mata Atlântica (MapBiomas Fogo Col. 4, máscara de cana)
# O limite dessas regiões não está em nenhum arquivo do projeto. Esta célula baixa o ATBD oficial da Coleção 4 e grava
# os trechos que falam de regiões, cana e área mínima (`f13_trechos_atbd.txt`). Também procura no repositório público
# de código do MapBiomas Fogo arquivos com "region" no nome (`f13_arquivos_regioes_github.txt`). Nada é presumido: com
# esses trechos, a lista de municípios das regiões 6/7 é preenchida em `F13_MUNICIPIOS_REGIOES_6_7` (topo do notebook)
# e a estratificação é refeita sem eles na célula seguinte.

# %%
URL_ATBD = 'https://brasil.mapbiomas.org/wp-content/uploads/sites/4/2025/06/ATBD-MapBiomas-Fogo-Colecao-4.pdf'
with etapa('F13 ATBD: trechos sobre regiões, cana e área mínima'):
    import urllib.request
    from pypdf import PdfReader
    pdf = A5 / 'ATBD-MapBiomas-Fogo-Colecao-4.pdf'
    if not pdf.exists():
        urllib.request.urlretrieve(URL_ATBD, pdf)
    rd = PdfReader(str(pdf))
    rx = re.compile(r'regi(ão|ao|on|ões|oes)\s*\d|regions?\s*\d|sugar\s*cane|sugarcane|cana|minimum (mapping )?area|'
                    r'área mínima|0[.,]54\s*ha|1[.,]4\s*ha|mask', re.I)
    trechos = []
    for i, pg in enumerate(rd.pages, 1):
        txt = pg.extract_text() or ''
        for m in rx.finditer(txt):
            a, b = max(0, m.start() - 400), min(len(txt), m.end() + 400)
            trechos.append(f'--- página {i} ---\n{txt[a:b]}\n')
    vistos, uni = set(), []
    for t in trechos:
        if t not in vistos:
            vistos.add(t); uni.append(t)
    (A5 / 'f13_trechos_atbd.txt').write_text(f'Fonte: {URL_ATBD}\n{len(rd.pages)} páginas\n\n' + '\n'.join(uni),
                                             encoding='utf-8')
    print(f'  ATBD: {len(rd.pages)} páginas, {len(uni)} trechos gravados em f13_trechos_atbd.txt')

with etapa('F13 repositório de código do MapBiomas Fogo: arquivos de regiões'):
    import urllib.request
    achados = []
    for repo in ['mapbiomas-brazil/fire', 'mapbiomas/brazil-fire']:
        for ramo in ['main', 'master']:
            try:
                with urllib.request.urlopen(f'https://api.github.com/repos/{repo}/git/trees/{ramo}?recursive=1',
                                            timeout=30) as r:
                    arv = json.loads(r.read())
                achados += [f'{repo}@{ramo}: {x["path"]}' for x in arv.get('tree', [])
                            if re.search(r'region|regiao|regioes|mask|cana|sugar', x['path'], re.I)]
                break
            except Exception as e:
                achados.append(f'{repo}@{ramo}: não acessível ({type(e).__name__})')
    (A5 / 'f13_arquivos_regioes_github.txt').write_text('\n'.join(achados), encoding='utf-8')
    print('\n'.join(achados[:40]))

with etapa('F13 estratificação sem os municípios das regiões 6/7'):
    if not F13_MUNICIPIOS_REGIOES_6_7:
        STATUS['F13 estratificação sem os municípios das regiões 6/7'] = (
            'aguardando', 'lista das regiões 6/7 ainda não determinada (ver f13_trechos_atbd.txt)')
        print('  Lista vazia: aguardando a leitura dos trechos do ATBD. Nada calculado.')
    else:
        excl = {norm_nome(m) for m in F13_MUNICIPIOS_REGIOES_6_7}
        e = pd.read_csv(OUT / '05_zonas' / 'enriquecimento_por_municipio.csv')
        e = e[(e['cenario'] == 'principal') & e['zona'].isin(['Z1', 'Z2', 'Z3', 'Z4'])]
        rng = np.random.default_rng(SEMENTE)
        lin = []
        for versao, d0 in [('todos', e), ('sem regiões 6/7', e[~e['label'].map(norm_nome).isin(excl)])]:
            for (z, g), d in d0.groupby(['zona', 'grupo']):
                rz = d['razao_enriquecimento'].dropna().to_numpy()
                if len(rz) < 3:
                    continue
                boot = np.median(rng.choice(rz, (10000, len(rz)), replace=True), axis=1)
                dif = (d['pct_zona'] - d['pct_B']).dropna()
                p = stats.wilcoxon(dif, zero_method='wilcox').pvalue if (dif != 0).sum() >= 5 else np.nan
                lin.append({'versao': versao, 'zona': z, 'grupo': g, 'n_municipios': len(rz),
                            'mediana_razao': np.median(rz), 'ic95_inf': np.percentile(boot, 2.5),
                            'ic95_sup': np.percentile(boot, 97.5), 'p_wilcoxon': p})
        F13_RES = pd.DataFrame(lin)
        F13_RES.to_csv(A5 / 'f13_enriquecimento_sem_regioes_6_7.csv', index=False)
        print(F13_RES[F13_RES['grupo'].isin(['Cana-de-açúcar', 'Vegetação nativa'])].round(3).to_string(index=False))

# %% [markdown]
# ## F14. Recall só quando a área MapBiomas ≥ 16 pixels de 30 m (1,44 ha)
# Área MapBiomas = a da Tabela (agosto/2024, Col. 4). Abaixo de 0,0144 km², Recall = "não avaliável" e o município só
# pode ser positivo pelo p. Recontagem do critério antigo (p agrupamento × dNBR) e do recalculado (p agrupamento ×
# MapBiomas, polígono sem recorte, o mesmo da `criterio_recalculado_lado_a_lado.csv`), e da tabela do decreto.

# %%
DECRETO_68805 = [
    'Águas da Prata', 'Alumínio', 'Amparo', 'Bananal', 'Bebedouro', 'Bernardino de Campos', 'Boa Esperança do Sul',
    'Brodowski', 'Coronel Macedo', 'Dourado', 'Iacanga', 'Ibitinga', 'Itápolis', 'Itirapina', 'Jaú', 'Lucélia',
    'Luís Antônio', 'Monte Alegre do Sul', 'Monte Azul Paulista', 'Morro Agudo', 'Nova Granada', 'Pedregulho',
    'Piracicaba', 'Pirapora do Bom Jesus', 'Pitangueiras', 'Poloni', 'Pompeia', 'Pontal', 'Presidente Epitácio',
    'Ribeirão Preto', 'Rosana', 'Sabino', 'Salmourão', 'Santo Antônio da Alegria', 'Santo Antônio do Aracanguá',
    'São José do Rio Preto', 'São Luiz do Paraitinga', 'São Simão', 'Sertãozinho', 'Tabatinga', 'Taquarituba',
    'Torrinha', 'Ubarana', 'Urupês', 'Valentim Gentil']
DEC = {norm_nome(m) for m in DECRETO_68805}

with etapa('F14 Recall avaliável e critérios recontados'):
    C = pd.read_csv(OUT / 'criterio_recalculado_lado_a_lado.csv')
    C = C.merge(MUN[['label', 'area_mapbiomas_km2']], on='label', how='left')
    C['tem_cluster'] = C['tem_cluster'].astype(str) == 'True'
    C['decreto'] = C['label'].map(norm_nome).isin(DEC)
    C['recall_avaliavel'] = C['area_mapbiomas_km2'] >= AREA_MIN_MB_KM2
    rec_ok = C['recall_avaliavel'] & (C['recall_mb_pct'] >= 50)
    C['positivo_antigo_original'] = C['positivo_criterio_antigo'].astype(str) == 'True'
    C['positivo_recalculado_original'] = C['positivo_criterio_recalculado'].astype(str) == 'True'
    C['positivo_antigo_F14'] = C['tem_cluster'] & (rec_ok | (C['p_cluster_x_dnbr_tabela'] < 0.05))
    C['positivo_recalculado_F14'] = C['tem_cluster'] & (rec_ok | (C['p_cluster_x_mapbiomas'] < 0.05))
    cols = ['label', 'decreto', 'tem_cluster', 'area_mapbiomas_km2', 'recall_avaliavel', 'recall_mb_pct',
            'p_cluster_x_dnbr_tabela', 'p_cluster_x_mapbiomas', 'positivo_antigo_original', 'positivo_antigo_F14',
            'positivo_recalculado_original', 'positivo_recalculado_F14']
    C[cols].to_csv(A5 / 'f14_criterios_com_recall_avaliavel.csv', index=False)
    nao_av = C[C['tem_cluster'] & ~C['recall_avaliavel']]
    mud = C[(C['positivo_antigo_original'] != C['positivo_antigo_F14']) |
            (C['positivo_recalculado_original'] != C['positivo_recalculado_F14'])]
    lin = []
    for col, nome in [('positivo_antigo_original', 'antigo'), ('positivo_antigo_F14', 'antigo + F14'),
                      ('positivo_recalculado_original', 'recalculado D4'), ('positivo_recalculado_F14', 'recalculado D4 + F14')]:
        ct = pd.crosstab(C['decreto'], C[col]).reindex(index=[True, False], columns=[True, False], fill_value=0)
        lin.append({'criterio': nome, 'positivos_total': int(C[col].sum()), 'positivos_decreto': int(ct.loc[True, True]),
                    'n_decreto': int(ct.loc[True].sum()), 'positivos_fora': int(ct.loc[False, True]),
                    'n_fora': int(ct.loc[False].sum()), 'fisher_p': float(stats.fisher_exact(ct.values)[1])})
    F14_RES = pd.DataFrame(lin)
    F14_RES.to_csv(A5 / 'f14_positivos_e_decreto.csv', index=False)
    nao_av[['label', 'decreto', 'area_mapbiomas_km2', 'recall_mb_pct']].to_csv(A5 / 'f14_recall_nao_avaliavel.csv', index=False)
    mud[cols].to_csv(A5 / 'f14_municipios_que_mudaram.csv', index=False)
    print(f'Com agrupamento e Recall não avaliável (área MB < {AREA_MIN_MB_KM2} km²): {len(nao_av)}')
    print(nao_av[['label', 'area_mapbiomas_km2', 'recall_mb_pct']].to_string(index=False))
    print(F14_RES.to_string(index=False))
    print('Mudaram:', ', '.join(mud['label']) or 'nenhum')

# %% [markdown]
# ## F15. Decreto: volume de focos × presença de agrupamento
# k = menor nº de focos de ago/24 entre os 19 municípios do decreto (Tabela Final). Comparação com os focos dos 11 sem
# agrupamento e Fisher com "focos ≥ k" no lugar de "tem agrupamento".

# %%
with etapa('F15 volume de focos × decreto'):
    cam = OUT / 'e4_decreto_68805' / 'municipios_63_com_decreto.csv'
    D = pd.read_csv(cam)
    D['decreto'] = D['decreto'].astype(str) == 'True'
    D['tem_cluster'] = D['tem_cluster'].astype(str) == 'True'
    k = int(D.loc[D['decreto'], 'n_focos_ago24'].min())
    D['focos_ge_k'] = D['n_focos_ago24'] >= k
    sem = D.loc[~D['tem_cluster'], ['label', 'n_focos_ago24', 'decreto']].sort_values('n_focos_ago24')
    lin = []
    for col, nome in [('tem_cluster', 'tem agrupamento'), ('focos_ge_k', f'focos ago/24 ≥ {k}')]:
        ct = pd.crosstab(D['decreto'], D[col]).reindex(index=[True, False], columns=[True, False], fill_value=0)
        lin.append({'variavel': nome, 'sim_decreto': int(ct.loc[True, True]), 'nao_decreto': int(ct.loc[True, False]),
                    'sim_fora': int(ct.loc[False, True]), 'nao_fora': int(ct.loc[False, False]),
                    'fisher_p': float(stats.fisher_exact(ct.values)[1])})
    # agrupamento entre os que têm focos ≥ k (volume igual): o agrupamento ainda separa?
    Dk = D[D['focos_ge_k']]
    ct = pd.crosstab(Dk['decreto'], Dk['tem_cluster']).reindex(index=[True, False], columns=[True, False], fill_value=0)
    lin.append({'variavel': f'tem agrupamento, só municípios com focos ≥ {k}', 'sim_decreto': int(ct.loc[True, True]),
                'nao_decreto': int(ct.loc[True, False]), 'sim_fora': int(ct.loc[False, True]),
                'nao_fora': int(ct.loc[False, False]), 'fisher_p': float(stats.fisher_exact(ct.values)[1])})
    F15_RES = pd.DataFrame(lin)
    F15_RES.to_csv(A5 / 'f15_focos_x_decreto.csv', index=False)
    sem.to_csv(A5 / 'f15_focos_dos_sem_agrupamento.csv', index=False)
    dec = D.loc[D['decreto'], ['label', 'n_focos_ago24', 'n_clusters_ago24']].sort_values('n_focos_ago24')
    dec.to_csv(A5 / 'f15_focos_do_decreto.csv', index=False)
    print(f'k = {k} focos (mínimo no decreto: {", ".join(dec.loc[dec["n_focos_ago24"] == k, "label"])})')
    print('Focos dos 11 sem agrupamento:', sem['n_focos_ago24'].tolist())
    print(F15_RES.to_string(index=False))

# %% [markdown]
# ## RELATORIO_ADENDO5.md

# %%
def secao(titulo, fn):
    try:
        return f'## {titulo}\n' + fn()
    except Exception as ex:
        return f'## {titulo}\n_Não disponível ({type(ex).__name__}: {str(ex)[:200]}). Ver status._\n'

with etapa('Relatório'):
    ler = lambda n: pd.read_csv(A5 / n)
    R = ['# Adendo 5 — F11 a F15\n', f'Gerado em {dt.datetime.now():%d/%m/%Y %H:%M}. Arquivos em `adendo5/`.\n',
         '## Decisões\n'
         '- Zonas, limiar (0,27), meses D5, Cobertura 2024 e área do pixel (área igual) iguais às do notebook principal; '
         'Pitangueiras com o dNBR original recortado no município.\n'
         '- F11: componentes conexos com 8-vizinhança; áreas em ha. Além das manchas de zona∩nativa (pedido), as manchas '
         'da zona inteira (todas as classes), porque a área mínima do MapBiomas vale para a mancha queimada inteira.\n'
         '- F12: excesso = nativa sem fogo MapBiomas jul–set com dNBR ≥ 0,27 (conjunto do F10). Controle = mesmo n de '
         'pixels sorteados sem reposição entre os de nativa sem fogo MapBiomas com dNBR válido, no mesmo município, 999 '
         'vezes, semente 42 (gerado pela hipergeométrica, equivalente exato). Distância euclidiana na grade do dNBR, com '
         'margem de 1 km. Focos INPE jul–set do ano (satélite de referência).\n'
         '- F13: limite das regiões 6/7 buscado no ATBD oficial e no repositório de código; nenhuma lista presumida.\n'
         f'- F14: Recall avaliável se área MapBiomas (Tabela, agosto, Col. 4) ≥ 16 × 900 m² = {AREA_MIN_MB_KM2} km².\n'
         '- F15: k = menor nº de focos de ago/24 entre os municípios do decreto (Tabela Final).\n',
         '## Status\n' + md_tabela(pd.DataFrame([{'etapa': k, 'status': s, 'detalhe': x} for k, (s, x) in STATUS.items()]))]
    R.append(secao('F11 Manchas em vegetação nativa — agregado', lambda: md_tabela(ler('f11_manchas_nativa_agregado.csv'), 2)))
    R.append(secao('F11 Distribuição por classe de tamanho (ha)', lambda: md_tabela(ler('f11_distribuicao_tamanho.csv'), 1)))
    R.append(secao('F11 Fração da área em manchas pequenas, por município: Z2 × Z1 e Z2 × Z3',
                   lambda: md_tabela(ler('f11_comparacao_Z2_Z1_Z3.csv'), 3)))
    R.append(secao('F12 Proximidade de focos (≤ 1 km): excesso × controle',
                   lambda: md_tabela(ler('f12_proximidade_focos_resumo.csv').set_index('ano').T.reset_index()
                                     .rename(columns={'index': 'medida'}), 3)))
    R.append(secao('F13 Regiões 6/7', lambda: (
        md_tabela(ler('f13_enriquecimento_sem_regioes_6_7.csv'), 3) if (A5 / 'f13_enriquecimento_sem_regioes_6_7.csv').exists()
        else 'Lista das regiões 6/7 ainda não determinada. Trechos do ATBD em `f13_trechos_atbd.txt`; arquivos do '
             'repositório em `f13_arquivos_regioes_github.txt`.\n')))
    R.append(secao('F14 Recall não avaliável (com agrupamento)', lambda: md_tabela(ler('f14_recall_nao_avaliavel.csv'), 4)))
    R.append(secao('F14 Positivos e decreto', lambda: md_tabela(ler('f14_positivos_e_decreto.csv'), 4)))
    R.append(secao('F14 Municípios que mudaram', lambda: md_tabela(ler('f14_municipios_que_mudaram.csv'), 3)))
    R.append(secao('F15 Focos × decreto', lambda: md_tabela(ler('f15_focos_x_decreto.csv'), 4)
                   + '\nFocos dos sem agrupamento: ' + ', '.join(f'{r.label} ({r.n_focos_ago24})' for r in
                                                            ler('f15_focos_dos_sem_agrupamento.csv').itertuples()) + '\n'
                   + '\nFocos do decreto: ' + ', '.join(f'{r.label} ({r.n_focos_ago24})' for r in
                                                    ler('f15_focos_do_decreto.csv').itertuples()) + '\n'))
    (A5 / 'RELATORIO_ADENDO5.md').write_text('\n'.join(R), encoding='utf-8')
    print('RELATORIO_ADENDO5.md gravado.')

print('\n=== RESUMO ===')
for k_, (s, x) in STATUS.items():
    print(f'{"✓" if s == "ok" else ("…" if s in ("aguardando", "parcial") else "✗")} {k_} {x}')
