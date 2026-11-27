# %% [markdown]
# # Estratificação da concordância dNBR × MapBiomas Fogo pelas classes do MapBiomas Cobertura (Col. 10.1)
#
# **Pesquisa PIBIC/CNPq (UNESP Tupã)** — ST-DBSCAN de focos de calor INPE + severidade dNBR (Sentinel-2)
# comparados ao MapBiomas Fogo em 63 municípios de SP, agosto/2024. Análise nova, para o Prêmio
# MapBiomas (9ª ed.), enquadramento de **complementaridade** entre métodos.
#
# ## Regras deste notebook
# 1. **Não altera nada que já existe.** Nenhum arquivo, planilha, raster ou resultado anterior é sobrescrito.
#    Tudo o que este notebook grava vai para uma pasta nova:
#    `04_Resultados_dos_Codigos/estratificacao_cobertura_premio_mapbiomas/` (dentro da pasta da pesquisa no Drive).
# 2. **Não inventa dado.** Se um insumo não é encontrado, o município sai daquela etapa e o motivo vai para
#    `07_checagens/exclusoes.csv`. Se faltar algo estrutural (asset, legenda), a célula para com uma mensagem.
# 3. **Reusa os mesmos insumos da Tabela Final Holística**: `tarefa3_*_limiar027.csv` + `tarefa3_*_fase4_rodada6.csv`,
#    os `dNBR_bruto_*` (limiar 0,27), os `MapBiomasFogo_bruto_*_ago2024.tif` e os focos já clusterizados.
# 4. **Nenhuma linha de deleção recursiva** (`rmtree`, `rm -rf`) existe aqui. Isso é regra do projeto.
#
# ## Como rodar (versão à prova de erro)
# **Ambiente de execução → Executar tudo.** Não é preciso editar nada.
# - **Nenhuma etapa interrompe o notebook.** Se uma etapa falhar, ela fica marcada como "não executada", o motivo vai
#   para `07_checagens/erros.log` e as etapas seguintes continuam. Se um município falhar, só ele sai daquela etapa
#   (`07_checagens/exclusoes.csv`).
# - **Checagens que antes paravam viram avisos** (D6, reprodução dos p no D4, agosto do Fogo mensal). Os resultados
#   afetados saem marcados; nada é inventado no lugar do que não rodou.
# - **Ao final sai sempre o `RELATORIO.md`**, com uma tabela de status de cada etapa no topo. Basta mandar esse arquivo.
# - **Retomável:** se o Colab cair, rode "Executar tudo" de novo; o que já foi gravado é reaproveitado.
#
# ## Estrutura
# 0. Configuração · 1. Limites municipais · 2. Polígonos de cluster + checagem D6 · 3. Permutação cluster × MapBiomas (D4)
# · 4. Exportação GEE alinhada à grade de cada dNBR · 5. Zonas Z1–Z4, estatísticas e sensibilidades
# · 6. Validação visual · 7. Checagens · 8. Figuras · 9. RELATORIO.md

# %% [markdown]
# ## 0. Configuração
# ### 0.1 Bibliotecas e registro de versões
# Instala só o que o Colab não traz (`rasterio`) e grava as versões de tudo em `00_config/versoes.json`.

# %%
import os, sys, json, re, time, math, ast, fnmatch, warnings, subprocess, platform
import unicodedata, datetime as dt
from pathlib import Path

def _instalar_se_faltar(modulo, pacote=None):
    """Instala um pacote via pip só se o import falhar (não reinstala o que já existe)."""
    try:
        __import__(modulo)
    except ImportError:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', pacote or modulo], check=True)

for _m, _p in [('rasterio', None), ('geopandas', None), ('shapely', None), ('pyproj', None),
               ('scipy', None), ('openpyxl', None), ('matplotlib', None)]:
    _instalar_se_faltar(_m, _p)

import numpy as np
import pandas as pd
import geopandas as gpd
import shapely
from shapely.geometry import mapping
from shapely.ops import unary_union
import pyproj
import rasterio
from rasterio.features import rasterize
from rasterio.warp import reproject, Resampling
from rasterio.transform import Affine
import scipy
from scipy import stats
import matplotlib
warnings.filterwarnings('ignore', category=RuntimeWarning)

# ---- Blindagem contra quedas do Drive montado (Errno 103 "connection abort", 5, 107, 110...) ----
# Toda leitura/gravação de CSV, GeoPackage, texto e raster tenta de novo, com espera crescente, antes de desistir.
# FileNotFoundError não é repetido (arquivo realmente ausente).
import functools
def com_retentativa(fn, tentativas=7):
    @functools.wraps(fn)
    def _w(*a, **k):
        for i in range(tentativas):
            try:
                return fn(*a, **k)
            except (FileNotFoundError, IsADirectoryError, PermissionError):
                raise
            except OSError as e:
                if i == tentativas - 1:
                    raise
                espera = min(2 ** i, 60)
                print(f'  [Drive] {type(e).__name__}: {e} — nova tentativa em {espera}s')
                time.sleep(espera)
    return _w

pd.read_csv = com_retentativa(pd.read_csv)
pd.DataFrame.to_csv = com_retentativa(pd.DataFrame.to_csv)
gpd.read_file = com_retentativa(gpd.read_file)
gpd.GeoDataFrame.to_file = com_retentativa(gpd.GeoDataFrame.to_file)
Path.write_text = com_retentativa(Path.write_text)
Path.read_text = com_retentativa(Path.read_text)

VERSOES = {
    'data_execucao': dt.datetime.now().isoformat(timespec='seconds'),
    'python': platform.python_version(),
    'numpy': np.__version__, 'pandas': pd.__version__, 'geopandas': gpd.__version__,
    'shapely': shapely.__version__, 'pyproj': pyproj.__version__, 'rasterio': rasterio.__version__,
    'gdal': rasterio.__gdal_version__, 'scipy': scipy.__version__, 'matplotlib': matplotlib.__version__,
}
print(json.dumps(VERSOES, indent=2))

# %% [markdown]
# ### 0.2 Drive e Earth Engine
# Monta o Drive (sem apagar nada; `force_remount` não é usado) e inicializa o Earth Engine.
# **Preencha `GEE_PROJECT`** com o ID do seu projeto Cloud registrado no Earth Engine.

# %%
GEE_PROJECT = 'concrete-bloom-374223'   # projeto GEE da pesquisa (CONTEXTO_PROJETO.md, armadilha nº 1)

EM_COLAB = 'google.colab' in sys.modules
if EM_COLAB and not os.path.isdir('/content/gdrive/MyDrive'):
    from google.colab import drive
    drive.mount('/content/gdrive')

GEE_OK = False
try:
    _instalar_se_faltar('ee', 'earthengine-api')
    import ee
    try:
        ee.Initialize(project=GEE_PROJECT)
    except Exception:
        ee.Authenticate()
        ee.Initialize(project=GEE_PROJECT)
    VERSOES['earthengine_api'] = ee.__version__
    GEE_OK = True
    print('[GEE] inicializado no projeto', GEE_PROJECT)
except Exception as _e:
    print(f'⚠ Earth Engine indisponível ({type(_e).__name__}: {_e}). As etapas que dependem dele serão marcadas '
          'como "não executadas" no relatório; o resto segue.')

# %% [markdown]
# ### 0.3 Parâmetros
# **Asset IDs: em branco de propósito.** Onde conferir:
# - **Cobertura Coleção 10.1**: página "Mapas e Dados → Coleções → Coleção 10" de `brasil.mapbiomas.org`
#   (seção "Acesso via Google Earth Engine") ou o repositório oficial `github.com/mapbiomas/user-toolkit`.
#   O asset é uma `ee.Image` com uma banda por ano (`classification_<ano>`); este notebook confere isso.
# - **MapBiomas Fogo Coleção 4, mensal**: `brasil.mapbiomas.org` → "Fogo" → "Coleção 4", ou
#   `github.com/mapbiomas/brazil-fire`. O `CONTEXTO_PROJETO.md` registra que o produto mensal da Col. 4 tem
#   **1 banda por ano** e o **valor do pixel = mês (1–12)**; este notebook confere isso antes de usar.
#
# **Legenda oficial (códigos → classes):** o notebook tenta extrair os códigos da planilha oficial de estatísticas
# da Coleção 10.1 que já está no seu Drive. Se ela não trouxer o código numérico do pixel, baixe a legenda
# oficial da Coleção 10 (CSV/XLSX, mesma página do MapBiomas) e indique o caminho em `CAMINHO_LEGENDA_OFICIAL`.

# %%
# Fonte dos dois IDs: toolkit oficial do MapBiomas, github.com/mapbiomas/user-toolkit, arquivos
# data/collections-lulc.js ('mapbiomas-brazil' → 'collection-10.1' → 'integration') e
# data/collections-fire.js ('mapbiomas-brazil' → 'collection-4.0' → 'monthly_burned'). Lidos em 27/11/2026.
# A seção 4.1 confere bandas e valores, e a 4.5 confere agosto contra o raster da Tabela.
ASSET_COBERTURA_COL10_1 = 'projects/mapbiomas-public/assets/brazil/lulc/collection10_1/mapbiomas_brazil_collection10_1_coverage_v1'
ASSET_FOGO_COL4_MENSAL  = 'projects/mapbiomas-public/assets/brazil/fire/collection4/mapbiomas_fire_collection4_monthly_burned_v1'
BANDA_FOGO_MENSAL_2024  = ''        # vazio = detecta automaticamente a banda de 2024 (e mostra qual escolheu)
BANDAS_COBERTURA        = {2023: '', 2024: ''}   # vazio = detecta 'classification_2023/2024'
CAMINHO_LEGENDA_OFICIAL = ''        # opcional: caminho no Drive para a legenda oficial da Coleção 10

# Parâmetros metodológicos (decisões aprovadas — ver RELATORIO.md, seção Decisões)
LIMIAR_DNBR = 0.27                  # D1: limite inferior da classe moderada-baixa (Key & Benson, 2006)
NO_DATA_DNBR = -9999                # nodata dos dNBR_bruto (08_11, NO_DATA)
TOL_AREA_D6 = 0.01                  # D6: tolerância de reprodução da "Área ST-DBSCAN" (1%)
BUFFERS_SENS_KM = [1, 2, 3]         # D6: sensibilidade de Recall/IoU
EPS_KM_PADRAO = 3.0                 # eps espacial do ST-DBSCAN oficial (06_11/08_11)
ANO_COB_PRINCIPAL, ANO_COB_SENS = 2024, 2023
N_BOOT = 10_000                     # bootstrap do IC95 da mediana
SEMENTE = 20240823                  # semente fixa (bootstrap e teste de Monte Carlo da Etapa 6)
N_MONTE_CARLO_QUI2 = 10_000
CRS_AREA_IGUAL = 'ESRI:102033'      # South America Albers Equal Area: correção de área por município

# Réplica dos parâmetros do dNBR (08_11, célula 3) — usados no D5 (datas) e no D7 (Pitangueiras padrão)
S2_COLECAO = 'COPERNICUS/S2_SR_HARMONIZED'
JANELA_PRE, JANELA_POS = ('2024-07-01', '2024-08-01'), ('2024-09-01', '2024-10-01')
NIVEIS_NUVEM_FALLBACK = [20, 40, 60, 80]
COBERTURA_MINIMA_PCT = 50
ESCALA_DNBR_M = 20

FORCAR = set()   # ex.: {'etapa2_clusters'} para refazer só essa etapa

# Nomes legados de arquivo (08_00, célula 2: NOME_FOCOS_OVERRIDE / NOME_CATALOGO_OVERRIDE)
NOME_FOCOS_OVERRIDE = {'Pitangueiras': 'focos_stdbscan_anual_estacao_seca_pitangueiras_2018_2024_v01.csv'}
NOME_CATALOGO_OVERRIDE = {'Pitangueiras': 'catalogo_eventos_stdbscan_anual_estacao_seca_pitangueiras_2018_2024_v01.csv'}

ROTULO_NEGATIVO = 'sem agrupamento em agosto de 2024'   # D3

# %% [markdown]
# ### 0.4 Pastas, índice do Drive e funções utilitárias
# - Localiza a pasta base da pesquisa (mesma lógica do `08_06`) e cria a pasta nova de saída.
# - Faz **um** índice de todos os arquivos do Drive (cacheado em `00_config/indice_drive.csv`), para não
#   varrer o Drive a cada busca. Quando um nome aparece em mais de uma pasta, usa o **mais recente**
#   (armadilha nº 4 do `CONTEXTO_PROJETO.md`) e registra a escolha em `00_config/insumos_usados.csv`.

# %%
MYDRIVE = Path('/content/gdrive/MyDrive')

def _norm_casefold(s):
    """Compara nomes de pasta ignorando acento composto/decomposto, maiúsculas e espaços nas pontas."""
    return unicodedata.normalize('NFC', s).strip().casefold()

NOME_PASTA_PESQUISA = 'Pesquisa_Cientifica_Fev26Out27'

def localizar_base():
    """Acha a pasta da pesquisa no MyDrive. No Drive do Pedro o caminho é
    'MyDrive/Vida acadêmica /Pesquisa_Cientifica_Fev26Out27' (com espaço no fim de 'Vida acadêmica ')."""
    # 1) um nível abaixo de qualquer pasta "Vida acadêmica" (com ou sem acento/espaço)
    for item in os.listdir(MYDRIVE):
        if _norm_casefold(item) in (_norm_casefold('Vida acadêmica'), _norm_casefold('Vida academica')):
            for sub in os.listdir(MYDRIVE / item):
                if _norm_casefold(sub) == _norm_casefold(NOME_PASTA_PESQUISA) and (MYDRIVE / item / sub).is_dir():
                    return MYDRIVE / item / sub
    # 2) direto na raiz
    if (MYDRIVE / NOME_PASTA_PESQUISA).is_dir():
        return MYDRIVE / NOME_PASTA_PESQUISA
    # 3) busca até 3 níveis de profundidade
    for raiz, dirs, _ in os.walk(MYDRIVE):
        if raiz.count(os.sep) - str(MYDRIVE).count(os.sep) >= 3:
            dirs[:] = []
            continue
        for d in dirs:
            if _norm_casefold(d) == _norm_casefold(NOME_PASTA_PESQUISA):
                return Path(raiz) / d
    raise FileNotFoundError(f'Pasta {NOME_PASTA_PESQUISA} não encontrada no MyDrive.')

BASE = localizar_base()
# Os resultados numerados da pesquisa (12_validacao_iou_jaccard, 19_tabela_final_holistica...) ficam em
# 04_Resultados_dos_Codigos; a pasta nova desta análise fica ao lado deles.
_PASTA_RES = next((BASE / d for d in os.listdir(BASE) if _norm_casefold(d) == _norm_casefold('04_Resultados_dos_Codigos')),
                  BASE / '04_Resultados_dos_Codigos')
OUT = _PASTA_RES / 'estratificacao_cobertura_premio_mapbiomas'
SUB = {k: OUT / k for k in ['00_config', '01_municipios', '02_clusters', '03_permutacao', '04_gee',
                            '05_zonas', '06_validacao_visual', '07_checagens', '08_figuras', '_marcadores']}
for p in SUB.values():
    p.mkdir(parents=True, exist_ok=True)
(SUB['05_zonas'] / 'por_municipio').mkdir(exist_ok=True)
for _s in ['cobertura', 'fogo_mensal', 'dnbr_padrao']:
    (SUB['04_gee'] / _s).mkdir(exist_ok=True)
(SUB['00_config'] / 'versoes.json').write_text(json.dumps(VERSOES, indent=2), encoding='utf-8')
print('[BASE]', BASE)
print('[SAÍDA]', OUT)

# ---- índice do Drive (uma varredura, cacheada) ----
# Varre o Drive montado inteiro, não só o MyDrive: parte dos insumos (ex.: SP_Municipios_2024.shp, cópias de
# dNBR/MapBiomas) está na pasta "Downloads" sincronizada do computador, que no Colab aparece em
# /content/gdrive/Othercomputers/<computador>/..., fora de MyDrive. Drives compartilhados também entram.
RAIZ_DRIVE = MYDRIVE.parent                       # /content/gdrive
ARQ_INDICE = SUB['00_config'] / 'indice_drive_v2.csv'
if ARQ_INDICE.exists() and 'indice' not in FORCAR:
    INDICE = pd.read_csv(ARQ_INDICE)
else:
    _linhas = []
    for raiz, dirs, arqs in os.walk(RAIZ_DRIVE, followlinks=True):
        if str(raiz).startswith(str(OUT)) or '/.Trash' in raiz:   # nunca usa a própria saída como insumo
            dirs[:] = []
            continue
        for a in arqs:
            p = os.path.join(raiz, a)
            try:
                st = os.stat(p)
                _linhas.append((a, p, st.st_mtime, st.st_size))
            except OSError:
                pass
    INDICE = pd.DataFrame(_linhas, columns=['nome', 'caminho', 'mtime', 'bytes']).drop_duplicates('caminho')
    INDICE.to_csv(ARQ_INDICE, index=False)
print(f'[índice] {len(INDICE):,} arquivos no Drive (MyDrive + Computadores + Drives compartilhados)')
print('         por área:', INDICE['caminho'].str.extract(r'/content/gdrive/([^/]+)')[0].value_counts().to_dict())

_INSUMOS, _CACHE_ACHAR = {}, {}

def gravar_insumos():
    """Grava a lista de insumos usados (chamada ao fim de cada etapa, não a cada busca)."""
    if _INSUMOS:
        pd.DataFrame.from_dict(_INSUMOS, orient='index').rename_axis('padrao').to_csv(SUB['00_config'] / 'insumos_usados.csv')

def achar(padrao, obrigatorio=True, todos=False):
    """Procura no índice por nome (padrão fnmatch, sem diferenciar maiúsculas). Devolve o mais recente.
    Só consulta o índice em memória (nenhum acesso ao Drive); o resultado fica guardado."""
    chave = (padrao.lower(), todos)
    if chave not in _CACHE_ACHAR:
        m = INDICE[INDICE['nome'].str.lower().apply(lambda n: fnmatch.fnmatch(n, padrao.lower()))]
        m = m.sort_values('mtime', ascending=False)
        if m.empty:
            _CACHE_ACHAR[chave] = [] if todos else None
        elif todos:
            _CACHE_ACHAR[chave] = list(m['caminho'])
        else:
            esc = m.iloc[0]
            _CACHE_ACHAR[chave] = esc['caminho']
            _INSUMOS[padrao] = {'caminho': esc['caminho'], 'mtime': dt.datetime.fromtimestamp(esc['mtime']).isoformat(),
                                'bytes': int(esc['bytes']), 'n_copias': len(m)}
    res = _CACHE_ACHAR[chave]
    if (res is None or res == []) and obrigatorio:
        raise FileNotFoundError(f'Não achei "{padrao}" no Drive.')
    return res

# ---- marcadores de etapa (retomada após queda do Colab) ----
def etapa_feita(nome):
    return (SUB['_marcadores'] / f'{nome}.ok').exists() and nome not in FORCAR

def marcar_etapa(nome, info=''):
    gravar_insumos()
    (SUB['_marcadores'] / f'{nome}.ok').write_text(f'{dt.datetime.now().isoformat()} {info}', encoding='utf-8')

# ---- registro de exclusões e decisões dinâmicas ----
ARQ_EXCL = SUB['07_checagens'] / 'exclusoes.csv'
def registrar_exclusao(etapa, municipio, motivo):
    lin = pd.DataFrame([{'etapa': etapa, 'municipio': municipio, 'motivo': motivo}])
    antigo = pd.read_csv(ARQ_EXCL) if ARQ_EXCL.exists() else pd.DataFrame(columns=lin.columns)
    pd.concat([antigo, lin]).drop_duplicates(['etapa', 'municipio']).to_csv(ARQ_EXCL, index=False)
    print(f'  [EXCLUÍDO] {etapa} · {municipio}: {motivo}')

ARQ_DEC = SUB['00_config'] / 'decisoes_dinamicas.json'
def registrar_decisao(chave, texto):
    d = json.loads(ARQ_DEC.read_text(encoding='utf-8')) if ARQ_DEC.exists() else {}
    d[chave] = texto
    ARQ_DEC.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding='utf-8')

# ---- Execução à prova de erro ----
# Cada etapa roda dentro de `with etapa_segura('nome'):` e cada município dentro de `with item_seguro(...)`.
# Se algo falhar, o erro vai para 07_checagens/erros.log, a etapa (ou o município) fica marcada e o notebook
# SEGUE. Nada é inventado: o que não rodou aparece como "não executada" no RELATORIO.md, com o motivo.
import traceback
ARQ_STATUS, ARQ_ERROS = SUB['07_checagens'] / 'status_etapas.csv', SUB['07_checagens'] / 'erros.log'
STATUS = {}   # status desta execução (etapas já gravadas antes também rodam e são registradas de novo)
AVISOS = {}
# Avisos valem para a execução em que foram gerados: os de rodadas anteriores saem do arquivo de decisões.
if ARQ_DEC.exists():
    _d = json.loads(ARQ_DEC.read_text(encoding='utf-8'))
    ARQ_DEC.write_text(json.dumps({k: v for k, v in _d.items() if not k.startswith('AVISO_')}, indent=2,
                                  ensure_ascii=False), encoding='utf-8')

def _log_erro(onde, tipo, exc, tb):
    try:
        with open(ARQ_ERROS, 'a', encoding='utf-8') as f:
            f.write(f'\n===== {dt.datetime.now().isoformat(timespec="seconds")} · {onde} =====\n')
            f.write(''.join(traceback.format_exception(tipo, exc, tb)))
    except Exception:
        pass

class etapa_segura:
    def __init__(self, nome):
        self.nome = nome
    def __enter__(self):
        self.t0 = time.time()
        print(f'\n▶ {self.nome}')
        return self
    def __exit__(self, tipo, exc, tb):
        if tipo in (KeyboardInterrupt, SystemExit):
            return False
        seg = round(time.time() - self.t0, 1)
        if tipo is None:
            STATUS[self.nome] = {'status': 'ok', 'detalhe': '', 'segundos': seg}
        else:
            det = f'{tipo.__name__}: {exc}'
            STATUS[self.nome] = {'status': 'não executada', 'detalhe': det[:600], 'segundos': seg}
            _log_erro(self.nome, tipo, exc, tb)
            print(f'  ⚠ "{self.nome}" não foi concluída: {det[:300]}\n    (detalhes em 07_checagens/erros.log; o notebook segue)')
        try:
            pd.DataFrame.from_dict(STATUS, orient='index').rename_axis('etapa').to_csv(ARQ_STATUS)
        except Exception:
            pass
        return True          # nunca interrompe o "Executar tudo"

class item_seguro:
    """Protege um município dentro de uma etapa: se falhar, ele sai daquela etapa (com motivo) e o laço segue."""
    def __init__(self, etapa, item):
        self.etapa, self.item = etapa, item
    def __enter__(self):
        return self
    def __exit__(self, tipo, exc, tb):
        if tipo is None or tipo in (KeyboardInterrupt, SystemExit):
            return False
        _log_erro(f'{self.etapa} · {self.item}', tipo, exc, tb)
        try:
            registrar_exclusao(self.etapa, str(self.item), f'erro: {tipo.__name__}: {str(exc)[:300]}')
        except Exception:
            pass
        return True

def avisar(chave, texto):
    """Checagem que antes parava o notebook: agora vira aviso no relatório e a análise segue marcada."""
    AVISOS[chave] = texto
    try:
        registrar_decisao(f'AVISO_{chave}', texto)
    except Exception:
        pass
    print(f'  ⚠ AVISO [{chave}] {texto}')

def norm_nome(s):
    """'São_José do Rio Preto' -> 'sao jose do rio preto' (para casar nomes entre fontes)."""
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', s.replace('_', ' ')).strip().lower()

def ler_csv(caminho):
    df = pd.read_csv(caminho, encoding='utf-8-sig')
    df.columns = [c.strip() for c in df.columns]
    return df

# %% [markdown]
# ### 0.5 Utilitários de raster
# - `ler_dnbr`: lê um `dNBR_bruto` e devolve valores, máscara de válidos e o perfil (grade nativa, D2).
# - `para_grade`: reamostra qualquer raster para a grade do dNBR por **vizinho mais próximo** (D2).
# - `mascara_poligono`: rasteriza um polígono na grade (centro do pixel dentro do polígono).
# - `fator_area_igual`: razão área(Albers igual-área)/área(CRS da grade) do município, para corrigir a área
#   nominal do pixel (decisão registrada: a grade fica nativa, só a área em km² é corrigida).

# %%
with etapa_segura('0.5 Utilitários de raster'):
    @com_retentativa
    def ler_dnbr(caminho):
        with rasterio.open(caminho) as src:
            a = src.read(1).astype('float32')
            perfil = src.profile.copy()
            nd = src.nodata
        valido = np.isfinite(a)
        if nd is not None:
            valido &= (a != nd)
        return a, valido, perfil

    @com_retentativa
    def para_grade(caminho_ou_array, perfil_destino, src_transform=None, src_crs=None, nodata_dst=np.nan,
                   dtype='float32'):
        """Reamostra para a grade do dNBR (vizinho mais próximo). Aceita caminho de raster ou array+transform+crs."""
        dst = np.full((perfil_destino['height'], perfil_destino['width']), nodata_dst, dtype=dtype)
        if isinstance(caminho_ou_array, (str, Path)):
            with rasterio.open(caminho_ou_array) as src:
                arr = src.read(1).astype(dtype)
                src_transform, src_crs, src_nd = src.transform, src.crs, src.nodata
        else:
            arr, src_nd = caminho_ou_array.astype(dtype), None
        reproject(arr, dst, src_transform=src_transform, src_crs=src_crs, src_nodata=src_nd,
                  dst_transform=perfil_destino['transform'], dst_crs=perfil_destino['crs'],
                  dst_nodata=nodata_dst, resampling=Resampling.nearest)
        return dst

    def mascara_poligono(geom, perfil, crs_geom='EPSG:4326'):
        g = gpd.GeoSeries([geom], crs=crs_geom).to_crs(perfil['crs']).iloc[0]
        if g.is_empty:
            return np.zeros((perfil['height'], perfil['width']), bool)
        return rasterize([(mapping(g), 1)], out_shape=(perfil['height'], perfil['width']),
                         transform=perfil['transform'], fill=0, dtype='uint8', all_touched=False).astype(bool)

    def area_pixel_nominal_km2(perfil, geom_4326=None):
        """Área nominal do pixel em km². Se a grade estiver em graus (CRS geográfico), converte pela razão de área
        do polígono do município (área igual / área no CRS da grade), para não somar graus²."""
        t = perfil['transform']
        a = abs(t.a * t.e - t.b * t.d)
        crs = rasterio.crs.CRS.from_user_input(perfil['crs'])
        if crs.is_geographic:
            assert geom_4326 is not None, 'grade em graus: passe o polígono do município para converter a área'
            return a * fator_area_igual(geom_4326, crs) / 1e6
        return a / 1e6

    def crs_para_ee(crs):
        """Código EPSG ('EPSG:31982') quando existe; senão o WKT, que o Earth Engine também aceita."""
        crs = rasterio.crs.CRS.from_user_input(crs)
        return f'EPSG:{crs.to_epsg()}' if crs.to_epsg() else crs.to_wkt()

    def fator_area_igual(geom_4326, crs_grade):
        s = gpd.GeoSeries([geom_4326], crs='EPSG:4326')
        return float(s.to_crs(CRS_AREA_IGUAL).area.iloc[0] / s.to_crs(crs_grade).area.iloc[0])

    @com_retentativa
    def salvar_tif(caminho, arr, perfil, dtype=None, nodata=None, descricoes=None):
        p = perfil.copy()
        arr = arr if arr.ndim == 3 else arr[None]
        p.update(count=arr.shape[0], dtype=dtype or arr.dtype, nodata=nodata, compress='deflate', tiled=True,
                 blockxsize=256, blockysize=256, driver='GTiff')
        tmp = str(caminho) + '.parcial'
        with rasterio.open(tmp, 'w', **p) as dst:
            dst.write(arr.astype(p['dtype']))
            if descricoes:
                for i, d in enumerate(descricoes, 1):
                    dst.set_band_description(i, d)
        os.replace(tmp, caminho)   # grava atômico: arquivo só aparece completo

# %% [markdown]
# ### 0.6 Lista dos 63 municípios e números da Tabela Final (insumos exatos da Tabela)
# Lê os mesmos CSVs que alimentaram a Tabela Final (conferido na Etapa 0: 63/63 em Área dNBR; 52/52 em
# Recall, IoU, CompMB e Área ST-DBSCAN). Calcula o Recall pela fórmula da Tabela e o critério antigo
# (Recall ≥ 50% **ou** p < 0,05, com o p da permutação cluster × dNBR). Os 11 sem cluster recebem o rótulo D3.

# %%
with etapa_segura('0.6 Lista dos 63 municípios e números da Tabela Final (insumos exatos da Tabela)'):
    T3 = pd.concat([ler_csv(achar('tarefa3_comparacao_mapbiomas_fogo_limiar027.csv')).assign(grupo_amostra='30 originais'),
                    ler_csv(achar('tarefa3_comparacao_mapbiomas_fogo_fase4_rodada6.csv')).assign(grupo_amostra='33 novos')],
                   ignore_index=True)
    T2 = pd.concat([ler_csv(achar('tarefa2_significancia_permutacao_limiar027.csv')),
                    ler_csv(achar('tarefa2_significancia_permutacao_fase4_rodada6.csv'))], ignore_index=True)
    assert len(T3) == 63, f'Esperava 63 municípios na Tarefa 3, achei {len(T3)}'

    MUN = T3.rename(columns={'municipio': 'label'}).copy()
    MUN['tem_cluster'] = MUN['status'].eq('valido_com_cluster')
    MUN['rotulo'] = np.where(MUN['tem_cluster'], 'com agrupamento em agosto de 2024', ROTULO_NEGATIVO)
    MUN['recall_tabela_pct'] = np.where(
        MUN['area_mapbiomas_km2'] > 0.001,
        100 * (MUN['area_mapbiomas_km2'] - MUN['MapBiomas_nao_capturado_cluster_km2']) / MUN['area_mapbiomas_km2'], np.nan)
    MUN.loc[~MUN['tem_cluster'], 'recall_tabela_pct'] = np.nan
    MUN = MUN.merge(T2[['municipio', 'p_valor', 'n_permutacoes', 'resolucao_permutacao_m', 'iou_real_grade_nativa']]
                    .rename(columns={'municipio': 'label', 'p_valor': 'p_cluster_x_dnbr_tabela',
                                     'iou_real_grade_nativa': 'iou_cluster_x_dnbr_tabela'}), on='label', how='left')
    MUN['positivo_criterio_antigo'] = MUN['tem_cluster'] & ((MUN['recall_tabela_pct'] >= 50) |
                                                             (MUN['p_cluster_x_dnbr_tabela'] < 0.05))
    MUN.to_csv(SUB['00_config'] / 'municipios_63.csv', index=False)
    print(MUN['rotulo'].value_counts().to_string())
    LABELS = list(MUN['label'])
    LABELS_CLUSTER = list(MUN.loc[MUN['tem_cluster'], 'label'])

# Valores padrão compartilhados entre etapas, lidos do disco quando uma execução anterior já os gravou. Assim uma
# etapa não depende de outra que falhou NESTA execução (ex.: com o Earth Engine fora, a etapa 5 ainda usa as datas
# D5 e os rasters já baixados antes).
MESES_D5, COD2GRUPO, COD2NOME = {}, {0: 'Sem classe'}, {0: 'Sem classe (0/no-data)'}
with etapa_segura('0.7 Retomada: resultados já gravados em execuções anteriores'):
    _arq_d5 = SUB['04_gee'] / 'd5_datas_imagens_e_meses.csv'
    if _arq_d5.exists():
        DATAS = pd.read_csv(_arq_d5).set_index('label')
        MESES_D5 = {lab: [int(m) for m in str(r['meses_mb_d5']).split(';')] for lab, r in DATAS.iterrows()}
    _arq_leg = SUB['04_gee'] / 'legenda_oficial_usada.csv'
    if _arq_leg.exists():
        _lg = pd.read_csv(_arq_leg)
        COD2NOME, COD2GRUPO = dict(zip(_lg['codigo'], _lg['classe_nome'])), dict(zip(_lg['codigo'], _lg['grupo']))
        COD2NOME[0], COD2GRUPO[0] = 'Sem classe (0/no-data)', 'Sem classe'
    CLUSTERS = {km: gpd.read_file(SUB['02_clusters'] / f'clusters_buffer_{km}km.gpkg').set_index('label')
                for km in BUFFERS_SENS_KM if (SUB['02_clusters'] / f'clusters_buffer_{km}km.gpkg').exists()}
    print(f'  retomada: datas D5 de {len(MESES_D5)} municípios; legenda com {len(COD2NOME)} códigos; '
          f'polígonos de cluster: {sorted(CLUSTERS)} km')

# %% [markdown]
# ## 1. Limites municipais IBGE e checagem dos 63
# Usa o mesmo shapefile do `08_11` (`SP_Municipios_2024`). Casa cada um dos 63 pelo nome normalizado,
# exige casamento único e grava `01_municipios/municipios_63.gpkg` (EPSG:4326) com a área em km²
# no CRS de área igual (ESRI:102033).

# %%
with etapa_segura('1. Limites municipais IBGE e checagem dos 63'):
    ARQ_MUN_GPKG = SUB['01_municipios'] / 'municipios_63.gpkg'
    if not etapa_feita('etapa1_municipios'):
        shp = next((c for c in achar('SP_Municipios_2024.shp', todos=True)
                    if all(Path(c).with_suffix(e).exists() for e in ('.dbf', '.shx', '.prj'))), None)
        if shp is None:
            raise FileNotFoundError('SP_Municipios_2024.shp com .dbf/.shx/.prj na mesma pasta não encontrado no Drive.')
        gm = gpd.read_file(shp)
        campo_nome = next((c for c in ['NM_MUN', 'NM_MUNICIP', 'NOME', 'NOME_MUN', 'MUNICIPIO', 'NM_MUNICIPIO', 'municipio']
                           if c in gm.columns), None)
        campo_cod = next((c for c in ['CD_MUN', 'CD_GEOCMU', 'CD_MUNICIP', 'GEOCODIGO', 'CD_IBGE'] if c in gm.columns), None)
        assert campo_nome, f'Campo de nome não encontrado. Colunas: {list(gm.columns)}'
        gm['_n'] = gm[campo_nome].map(norm_nome)
        linhas = []
        for lab in LABELS:
            with item_seguro('etapa1_municipios', lab):
                sub = gm[gm['_n'] == norm_nome(lab)]
                if len(sub) == 0:
                    registrar_exclusao('etapa1_municipios', lab, 'nome não encontrado no SP_Municipios_2024')
                    continue
                if len(sub) > 1:
                    avisar(f'etapa1_{lab}', f'"{lab}" casou com {len(sub)} polígonos no shapefile; usado o primeiro.')
                r = sub.iloc[0]
                linhas.append({'label': lab, 'nome_ibge': r[campo_nome],
                               'codigo_ibge': (str(r[campo_cod]) if campo_cod else None), 'geometry': r.geometry})
        G = gpd.GeoDataFrame(linhas, crs=gm.crs).to_crs('EPSG:4326')
        G['geometry'] = G.geometry.make_valid()
        G['area_km2_albers'] = G.to_crs(CRS_AREA_IGUAL).area / 1e6
        G.to_file(ARQ_MUN_GPKG, driver='GPKG')
        registrar_decisao('etapa1_shapefile', f'Limites: {shp} (campo nome={campo_nome}, código={campo_cod}).')
        marcar_etapa('etapa1_municipios', f'{len(G)} municípios')
    G_MUN = gpd.read_file(ARQ_MUN_GPKG).set_index('label')
    print(f'[Etapa 1] {len(G_MUN)}/63 municípios casados com o limite IBGE.')
    if len(G_MUN) < 63:
        avisar('etapa1', f'só {len(G_MUN)}/63 municípios casaram com o limite IBGE (ver exclusoes.csv).')

    def geom_mun(label):
        return G_MUN.loc[label, 'geometry']

    def epsg_utm_sirgas2000(lon):
        """Igual ao 08_11: zona UTM sul pela longitude -> EPSG SIRGAS 2000."""
        return 31960 + int((lon + 180) // 6) + 1

# %% [markdown]
# ## 2. Polígonos de cluster (D6) e checagem de reprodução da "Área ST-DBSCAN"
# Reconstrução **igual à do `08_00`/`08_06`**: focos de `focos_stdbscan_<m>_2018_2024.csv` com `ano == 2024`,
# `mes == 8` e `cluster != -1`, deduplicados por `id_bdq` (ou lat/lon); buffer de `eps_space_km` (catálogo de
# eventos, padrão 3 km) sobre cada foco; união dissolvida.
#
# **Checagem D6 (antes de qualquer análise):** a área tem que reproduzir `area_cluster_km2` da Tarefa 3
# (= "Área ST-DBSCAN" da Tabela) nos 52 municípios com **erro ≤ 1%**. Como o CRS métrico e o recorte usados
# originalmente não estão no código acessível, testamos variantes em ordem fixa: sem recorte (a do `08_06`),
# recorte no polígono do município e recorte no retângulo do raster dNBR. Fica a **primeira variante que passa nos 52**. Se nenhuma passar, a célula **para**
# e mostra a tabela de desvios. Também gera os polígonos de 1 e 2 km para a sensibilidade.

# %%
with etapa_segura('2. Polígonos de cluster (D6) e checagem de reprodução da "Área ST-DBSCAN"'):
    def carregar_focos_cluster_ago24(label):
        nome = NOME_FOCOS_OVERRIDE.get(label, f'focos_stdbscan_{label.lower()}_2018_2024.csv')
        caminho = achar(nome, obrigatorio=False)
        if caminho is None:
            return None, None, None
        df = ler_csv(caminho)
        col_lon = 'longitude' if 'longitude' in df.columns else 'lon'
        col_lat = 'latitude' if 'latitude' in df.columns else 'lat'
        ago = df[(df['ano'] == 2024) & (df['mes'] == 8) & (df['cluster'] != -1)].copy()
        chave = 'id_bdq' if 'id_bdq' in ago.columns else [col_lat, col_lon]
        ago = ago.drop_duplicates(subset=chave)
        g = gpd.GeoDataFrame(ago, geometry=gpd.points_from_xy(ago[col_lon], ago[col_lat]), crs='EPSG:4326')
        return g, caminho, (chave if isinstance(chave, str) else '+'.join(chave))

    def eps_do_catalogo(label):
        """Igual ao obter_eps_km do 08_06: linha ano=2024, mes_inicio=8 do catálogo; senão 3,0 km."""
        nome = NOME_CATALOGO_OVERRIDE.get(label, f'catalogo_eventos_stdbscan_{label.lower()}_2018_2024.csv')
        caminho = achar(nome, obrigatorio=False)
        try:
            if caminho is not None:
                cat = ler_csv(caminho)
                sub = cat[(cat['ano'] == 2024) & (cat['mes_inicio'] == 8)]
                if not sub.empty and 'eps_space_km' in sub.columns:
                    return float(sub['eps_space_km'].iloc[0]), 'catálogo'
        except Exception:
            pass
        return EPS_KM_PADRAO, 'padrão 3,0 km'

    # recorte: 'sem_recorte' | 'municipio' (polígono IBGE) | 'bbox_dnbr' (retângulo do raster dNBR_bruto do município).
    # Diagnóstico da 1ª execução (27/11/2026): sem recorte, 31/52 ficavam 1–19% ACIMA da Tabela; em Trabiju, recortar o
    # buffer de 3 km pelo retângulo do raster dNBR dá 79,555 km² (Tabela 79,883; 0,4%). O original media o cluster
    # dentro da extensão do raster dNBR. A variante entra na mesma bateria; o critério (≤ 1% nos 52) não muda.
    VARIANTES_D6 = [('EPSG:5880', 'sem_recorte'), ('UTM', 'sem_recorte'), (CRS_AREA_IGUAL, 'sem_recorte'),
                    ('EPSG:5880', 'municipio'), ('UTM', 'municipio'), (CRS_AREA_IGUAL, 'municipio'),
                    ('UTM', 'bbox_dnbr'), ('EPSG:5880', 'bbox_dnbr'), (CRS_AREA_IGUAL, 'bbox_dnbr')]

    _BBOX_DNBR = {}

    @com_retentativa
    def _ler_bbox_dnbr(cam):
        with rasterio.open(cam) as r:
            return r.bounds, r.crs

    def bbox_dnbr(label, crs_metrico):
        """Retângulo do dNBR_bruto do município (extensão do raster), no CRS métrico pedido (lido uma vez só)."""
        cam = achar(f'dNBR_bruto_{label}_2024.tif', obrigatorio=False)
        if cam is None:
            return None
        if label not in _BBOX_DNBR:
            _BBOX_DNBR[label] = _ler_bbox_dnbr(cam)
        bounds, crs = _BBOX_DNBR[label]
        return gpd.GeoSeries([shapely.geometry.box(*bounds)], crs=crs).to_crs(crs_metrico).iloc[0]

    def poligono_cluster(focos, raio_m, crs_metrico, recortar, label):
        g = focos.to_crs(crs_metrico)
        pol = unary_union(list(g.geometry.buffer(raio_m)))
        if recortar == 'municipio':
            pol = pol.intersection(gpd.GeoSeries([geom_mun(label)], crs='EPSG:4326').to_crs(crs_metrico).iloc[0])
        elif recortar == 'bbox_dnbr':
            bb = bbox_dnbr(label, crs_metrico)
            pol = pol.intersection(bb) if bb is not None else shapely.geometry.Polygon()
        return pol

    ARQ_D6 = SUB['02_clusters'] / 'd6_reproducao_area_st_dbscan.csv'
    if not etapa_feita('etapa2_clusters'):
        focos_cache, linhas = {}, []
        for lab in LABELS_CLUSTER:
            with item_seguro('etapa2_clusters', lab):
                focos, cam, chave = carregar_focos_cluster_ago24(lab)
                if focos is None or focos.empty:
                    registrar_exclusao('etapa2_clusters', lab, 'arquivo de focos clusterizados não encontrado ou sem foco de cluster em ago/24')
                    continue
                eps, origem_eps = eps_do_catalogo(lab)
                focos_cache[lab] = (focos, eps)
                utm = f'EPSG:{epsg_utm_sirgas2000(geom_mun(lab).centroid.x)}'
                ref = float(MUN.set_index('label').loc[lab, 'area_cluster_km2'])
                lin = {'label': lab, 'arquivo_focos': cam, 'chave_dedup': chave, 'n_focos': len(focos), 'eps_km': eps,
                       'origem_eps': origem_eps, 'area_tabela_km2': ref}
                for crs, rec in VARIANTES_D6:
                    crs_ef = utm if crs == 'UTM' else crs
                    a = poligono_cluster(focos, eps * 1000, crs_ef, rec, lab).area / 1e6
                    lin[f'area__{crs}__{rec}'] = a
                linhas.append(lin)
        D6 = pd.DataFrame(linhas)
        cols_var = [c for c in D6.columns if c.startswith('area__')]
        for c in cols_var:
            D6['desvio_rel__' + c[6:]] = (D6[c] - D6['area_tabela_km2']).abs() / D6['area_tabela_km2']
        D6.to_csv(ARQ_D6, index=False)

        escolhida = None
        for crs, rec in VARIANTES_D6:
            col = f'desvio_rel__{crs}__{rec}'
            n_ok = int((D6[col] <= TOL_AREA_D6).sum())
            print(f'  variante {crs:12s} {rec:12s}: {n_ok}/{len(D6)} dentro de 1%  '
                  f'(pior desvio {100 * D6[col].max():.2f}%)')
            if escolhida is None and n_ok == len(LABELS_CLUSTER) == len(D6):
                escolhida = (crs, rec)
        if escolhida is None:
            _ncol = lambda v: int((D6[f'desvio_rel__{v[0]}__{v[1]}'] <= TOL_AREA_D6).sum())
            escolhida = max(VARIANTES_D6, key=_ncol)
            _col = f'desvio_rel__{escolhida[0]}__{escolhida[1]}'
            avisar('D6', f'nenhuma variante reproduziu a Área ST-DBSCAN nos {len(LABELS_CLUSTER)} municípios com ≤ 1%; '
                         f'usada a melhor ({escolhida[0]}, {escolhida[1]}: {_ncol(escolhida)}/{len(LABELS_CLUSTER)}). '
                         f'Fora de 1%: {list(D6.loc[D6[_col] > TOL_AREA_D6, "label"])}; sem polígono (focos ausentes ou '
                         f'erro): {sorted(set(LABELS_CLUSTER) - set(D6["label"]))}. Resultados de Z4/Recall/IoU '
                         'desses municípios ficam marcados como "D6 não atendido".')
        crs_sel, rec_sel = escolhida
        registrar_decisao('D6_variante', f'Polígono do cluster = buffer de eps (3 km) sobre os focos de ago/24, dissolvido, '
                                         f'CRS métrico {crs_sel}, recorte = {rec_sel}: '
                                         f'primeira variante (ordem fixa) que reproduziu a Área ST-DBSCAN nos 52 com erro ≤ 1%.')
        # Polígonos finais: eps (=3 km) + 1 e 2 km para sensibilidade, guardados em EPSG:4326
        for km in BUFFERS_SENS_KM:
            regs = []
            for lab, (focos, eps) in focos_cache.items():
                with item_seguro('etapa2_poligonos', lab):
                    utm = f'EPSG:{epsg_utm_sirgas2000(geom_mun(lab).centroid.x)}'
                    crs_ef = utm if crs_sel == 'UTM' else crs_sel
                    raio = eps * 1000 if km == 3 else km * 1000
                    pol = poligono_cluster(focos, raio, crs_ef, rec_sel, lab)
                    regs.append({'label': lab, 'buffer_km': km, 'raio_m': raio, 'area_km2_crs_metrico': pol.area / 1e6,
                                 'geometry': gpd.GeoSeries([pol], crs=crs_ef).to_crs('EPSG:4326').iloc[0]})
            gpd.GeoDataFrame(regs, crs='EPSG:4326').to_file(SUB['02_clusters'] / f'clusters_buffer_{km}km.gpkg', driver='GPKG')
        marcar_etapa('etapa2_clusters', f'{crs_sel} recorte={rec_sel}')

    CLUSTERS = {km: gpd.read_file(SUB['02_clusters'] / f'clusters_buffer_{km}km.gpkg').set_index('label')
                for km in BUFFERS_SENS_KM}
    print(f'[Etapa 2] polígonos de cluster prontos para {len(CLUSTERS[3])} municípios. Tabela D6: {ARQ_D6}')

# %% [markdown]
# ## 3. Permutação cluster × MapBiomas Fogo (D4) e sensibilidade de Recall/IoU (D6)
# ### 3.1 Insumos na grade de cada dNBR
# - dNBR original (`dNBR_bruto_<m>_2024.tif`), na grade nativa de 20 m (D2).
# - MapBiomas Fogo agosto/2024 (`MapBiomasFogo_bruto_<m>_ago2024.tif`, o mesmo da Tabela), reamostrado para
#   a grade do dNBR por vizinho mais próximo. Na Etapa 0 isso reproduziu a área da Tarefa 3
#   (Trabiju: 770 px de 20 m = 0,308 km²).

# %%
with etapa_segura('3. Permutação cluster × MapBiomas Fogo (D4) e sensibilidade de Recall/IoU (D6)'):
    def caminho_dnbr(label, versao='original'):
        if versao == 'padrao':      # D7: versão paralela gerada na Etapa 4
            p = SUB['04_gee'] / 'dnbr_padrao' / f'dNBR_padrao_{label}_2024.tif'
            return str(p) if p.exists() else None
        return achar(f'dNBR_bruto_{label}_2024.tif', obrigatorio=False)

    def versoes_dnbr(label):
        return ['original', 'padrao'] if label == 'Pitangueiras' else ['original']

    def arq_cob(label, versao):
        return SUB['04_gee'] / 'cobertura' / f'cobertura_2023_2024_{label}__{versao}.tif'

    def arq_fogo(label, versao):
        return SUB['04_gee'] / 'fogo_mensal' / f'fogo_mensal_2024_{label}__{versao}.tif'

    def caminho_mb_agosto(label):
        return achar(f'MapBiomasFogo_bruto_{label}_ago2024.tif', obrigatorio=False)

    @com_retentativa
    def ler_banda(caminho, banda=1):
        with rasterio.open(caminho) as s_:
            return s_.read(banda)

    def mb_agosto_bruto_na_grade(label, perfil):
        return para_grade(caminho_mb_agosto(label), perfil)

    def mb_agosto_na_grade(label, perfil):
        """Máscara queimado/não queimado na grade do dNBR. O raster bruto só tem 0/1 numa pequena área e NaN no
        resto do município: NaN = pixel não queimado (o produto mascara o não queimado), e a Tarefa 3 conta só o
        valor 1 (Trabiju: 770 px = 0,308 km²). Por isso a 'validade' do MapBiomas é o município inteiro."""
        m = mb_agosto_bruto_na_grade(label, perfil)
        return (m == 1), np.ones(m.shape, bool)

# %% [markdown]
# ### 3.2 Recall e IoU cluster × MapBiomas (agosto/2024) recalculados, e sensibilidade 1/2/3 km
# Fórmula da Tabela (conferida na Etapa 0, 52/52): interseção = pixels MapBiomas (grade de 20 m) com centro
# dentro do polígono; Recall = interseção / área MapBiomas; IoU = interseção / (MapBiomas + polígono − interseção),
# com a **área inteira do polígono** (sem recorte, como na Tabela). Áreas nominais de pixel, como na Tarefa 3.
# O resultado de 3 km é comparado com a Tabela (desvio reportado; não é critério de parada).

# %%
with etapa_segura('3.2 Recall e IoU cluster × MapBiomas (agosto/2024) recalculados, e sensibilidade 1/2/3 km'):
    ARQ_SENS = SUB['03_permutacao'] / 'sensibilidade_buffer_recall_iou.csv'
    if not etapa_feita('etapa3_recall_iou'):
        linhas = []
        for lab in CLUSTERS[3].index:
            with item_seguro('etapa3_recall_iou', lab):
                cd = caminho_dnbr(lab)
                if cd is None or caminho_mb_agosto(lab) is None:
                    registrar_exclusao('etapa3_recall_iou', lab, 'dNBR_bruto ou MapBiomasFogo_bruto não encontrado')
                    continue
                _, _, perfil = ler_dnbr(cd)
                mb, _ = mb_agosto_na_grade(lab, perfil)
                px = area_pixel_nominal_km2(perfil, geom_mun(lab))
                a_mb = mb.sum() * px
                for km in BUFFERS_SENS_KM:
                    pol = CLUSTERS[km].loc[lab]
                    inter = (mb & mascara_poligono(pol.geometry, perfil)).sum() * px
                    a_pol = float(pol['area_km2_crs_metrico'])
                    linhas.append({'label': lab, 'buffer_km': km, 'area_mb_km2': a_mb, 'area_poligono_km2': a_pol,
                                   'intersecao_km2': inter,
                                   'recall_pct': 100 * inter / a_mb if a_mb > 0.001 else np.nan,
                                   'iou': inter / (a_mb + a_pol - inter) if (a_mb + a_pol - inter) > 0 else np.nan})
        S = pd.DataFrame(linhas).merge(MUN[['label', 'recall_tabela_pct', 'IoU_cluster_x_MapBiomas']], on='label')
        S['desvio_recall_pp_vs_tabela'] = np.where(S['buffer_km'] == 3, S['recall_pct'] - S['recall_tabela_pct'], np.nan)
        S['desvio_iou_vs_tabela'] = np.where(S['buffer_km'] == 3, S['iou'] - S['IoU_cluster_x_MapBiomas'], np.nan)
        S.to_csv(ARQ_SENS, index=False)
        marcar_etapa('etapa3_recall_iou')
    S_RECALL = pd.read_csv(ARQ_SENS)
    _s3 = S_RECALL[S_RECALL['buffer_km'] == 3]
    print(f'[3.2] reprodução com 3 km: |desvio Recall| mediano {np.nanmedian(_s3["desvio_recall_pp_vs_tabela"].abs()):.2f} p.p., '
          f'máximo {np.nanmax(_s3["desvio_recall_pp_vs_tabela"].abs()):.2f} p.p.')

# %% [markdown]
# ### 3.3 D4: código original da permutação (08_05 / 08_04)
# O teste que gerou o p da Tabela não é uma função: é um laço escrito direto na célula 0 do `08_05` (30 originais)
# e do `08_04` (33 novos), **idêntico nos dois**. Procedimento: para cada município, o polígono do cluster (buffer de
# eps sobre os focos do recorte `seca_jun_out_2024` de agosto/2024) é **transladado 999 vezes** para um ponto
# aleatório dentro do município e o IoU é recalculado numa grade de 100 m; p = fração dos pseudo-IoU ≥ IoU real.
# Semente `np.random.seed(42)` fixada **uma vez**, no início de cada notebook (a ordem dos municípios importa).
#
# Aqui: as 8 funções auxiliares são copiadas **sem alteração** (texto conferido contra o notebook original no Drive)
# e a preparação (Tarefa 1) e o laço (Tarefa 2) seguem o original linha a linha. A única troca no D4 é a máscara
# de referência: dNBR > 0,27 → MapBiomas Fogo agosto/2024. Cópia integral das células originais:
# `03_permutacao/codigo_relevante_08_05.py` e `_08_04.py`.

# %%
NOTEBOOKS_ORIGINAIS_D4 = ['08_05Comparativo_Oficial_IoUJaccardPixels_CORRIGIDO_v3.ipynb',
                          '08_04Comparativo_Fase4_Rodada6_33cidades.ipynb']

def _blocos_codigo(caminho):
    nb = json.load(open(caminho, encoding='utf-8'))
    out = []
    for i, c in enumerate(nb.get('cells', [])):
        if c.get('cell_type') != 'code':
            continue
        src = ''.join(c['source']) if isinstance(c['source'], list) else c['source']
        limpo = '\n'.join(('# ' + l) if l.lstrip().startswith(('!', '%')) else l for l in src.split('\n'))
        try:
            out.append((i, limpo, ast.parse(limpo)))
        except SyntaxError:
            pass
    return out

def salvar_codigo_relevante(caminho, destino):
    """Grava (texto) toda célula do notebook original ligada à permutação/tarefa2, inteira e sem alteração."""
    nb = json.load(open(caminho, encoding='utf-8'))
    rx = re.compile(r'permut|shuffl|embaralh|pseudo|np\.roll|n_perm|999|tarefa2|p_valor|signific', re.I)
    partes = []
    for i, c in enumerate(nb.get('cells', [])):
        if c.get('cell_type') != 'code':
            continue
        src = ''.join(c['source']) if isinstance(c['source'], list) else c['source']
        if rx.search(src):
            partes.append(f'# ======== célula {i} ========\n{src}\n')
    destino.write_text(f'# Extraído sem alteração de: {caminho}\n\n' + '\n'.join(partes), encoding='utf-8')
    return len(partes)

with etapa_segura('3.3 D4: código original da permutação (08_05/08_04)'):
    # ---- 8 funções copiadas SEM ALTERAÇÃO do 08_05, célula 0 (idênticas no 08_04) ----
    CODIGO_ORIGINAL_D4 = r'''def remover_acentos(txt):
    txt = str(txt)
    return "".join(c for c in unicodedata.normalize("NFKD", txt) if not unicodedata.combining(c))

def norm_text(x):
    x = remover_acentos(str(x)).lower().strip()
    return re.sub(r"\s+", " ", x)

def ler_eps_space_km(caminho_eventos, cluster_ids_alvo, fallback=3.0):
    """Le eps_space_km real do catalogo de eventos, para os cluster_ids
    especificos usados nesta validacao. Se nao encontrar, avisa e usa
    o fallback (documentado, nao escondido)."""
    if caminho_eventos is None:
        print(f"    [AVISO] catalogo_eventos nao encontrado — usando eps_space_km={fallback}km (fallback).")
        return fallback

    eventos = pd.read_csv(caminho_eventos)
    eventos.columns = [c.strip() for c in eventos.columns]

    sub = eventos[eventos["evento_id"].isin(cluster_ids_alvo)]
    if sub.empty:
        sub = eventos  # fallback: usa qualquer linha da cidade (eps costuma ser constante)

    valores = sub["eps_space_km"].dropna().unique()
    if len(valores) == 0:
        print(f"    [AVISO] eps_space_km ausente no catalogo — usando fallback={fallback}km.")
        return fallback
    if len(valores) > 1:
        print(f"    [AVISO] eps_space_km NAO e constante nesta cidade: {valores} — usando o primeiro.")
    return float(valores[0])

def construir_poligono_cluster(pontos_xy, eps_km):
    """Uniao de buffers de raio eps_km (em metros) ao redor de cada ponto
    (pontos_xy ja projetados num CRS metrico)."""
    raio_m = eps_km * 1000
    buffers = [Point(xy).buffer(raio_m) for xy in pontos_xy]
    return unary_union(buffers)

def carregar_dnbr(caminho_tif):
    with rasterio.open(caminho_tif) as src:
        banda = src.read(1, masked=True)
        crs = src.crs
        transform = src.transform
        shape = (src.height, src.width)
    dnbr_valido = ~banda.mask
    dnbr_valores = banda.filled(np.nan)
    return dnbr_valores, dnbr_valido, crs, transform, shape

def rasterizar_poligono(poligono, shape, transform):
    if poligono.is_empty:
        return np.zeros(shape, dtype=bool)
    return rasterize(
        [(poligono, 1)], out_shape=shape, transform=transform,
        fill=0, dtype="uint8", all_touched=True,
    ).astype(bool)

def calcular_iou(mascara_a, mascara_b):
    inter = np.logical_and(mascara_a, mascara_b).sum()
    uniao = np.logical_or(mascara_a, mascara_b).sum()
    return float(inter) / float(uniao) if uniao > 0 else np.nan

def gerar_grade_coarse(mascara_fina, transform, scale_m):
    resolucao_nativa = abs(transform.a)
    fator = max(1, round(scale_m / resolucao_nativa))
    mascara_coarse = mascara_fina[::fator, ::fator]
    transform_coarse = rasterio.Affine(
        transform.a * fator, transform.b, transform.c,
        transform.d, transform.e * fator, transform.f,
    )
    return mascara_coarse, transform_coarse, fator'''
    NS_D4 = {'np': np, 'pd': pd, 'gpd': gpd, 're': re, 'unicodedata': unicodedata, 'rasterio': rasterio,
             'rasterize': rasterize, 'Point': shapely.geometry.Point, 'unary_union': unary_union}
    exec(CODIGO_ORIGINAL_D4, NS_D4)
    # Parâmetros do original (08_05/08_04, célula 0): LIMIAR_DNBR, N_PERMUTACOES, SCALE_PERMUTACAO_M, RECORTE_ALVO, seed
    ORIG_D4 = {'LIMIAR_DNBR': 0.27, 'N_PERMUTACOES': 999, 'SCALE_PERMUTACAO_M': 100,
               'RECORTE_ALVO': 'seca_jun_out_2024', 'SEMENTE': 42}
    _fontes = {no.name: ast.get_source_segment(CODIGO_ORIGINAL_D4, no) for no in ast.parse(CODIGO_ORIGINAL_D4).body
               if isinstance(no, ast.FunctionDef)}
    CONFERENCIA_D4 = {}
    for nome_nb in NOTEBOOKS_ORIGINAIS_D4:
        with item_seguro('D4_conferencia_codigo', nome_nb):
            cam = achar(nome_nb, obrigatorio=False)
            if cam is None:
                CONFERENCIA_D4[nome_nb] = 'notebook não encontrado no Drive'
                continue
            salvar_codigo_relevante(cam, SUB['03_permutacao'] / f'codigo_relevante_{nome_nb[:5]}.py')
            # o notebook original redefine algumas funções em células diferentes: vale se QUALQUER definição for igual
            defs = {}
            for _, src, arv in _blocos_codigo(cam):
                for no in ast.walk(arv):
                    if isinstance(no, ast.FunctionDef):
                        defs.setdefault(no.name, set()).add(ast.get_source_segment(src, no))
            iguais = [n for n, f in _fontes.items() if f in defs.get(n, set())]
            CONFERENCIA_D4[nome_nb] = f'{len(iguais)}/{len(_fontes)} funções idênticas ao original'
    registrar_decisao('D4_codigo', f'Funções originais embutidas sem alteração; conferência: {CONFERENCIA_D4}.')
    if any(f'{len(_fontes)}/{len(_fontes)}' not in str(v) for v in CONFERENCIA_D4.values()):
        avisar('D4_codigo', f'conferência do texto das funções com o original: {CONFERENCIA_D4}')
    print('  conferência:', CONFERENCIA_D4)

# %% [markdown]
# ### 3.4 D4: preparação (Tarefa 1) e laço de permutação (Tarefa 2), como no original
# - Arquivos: o original procura só dentro do Meu Drive e pega o **mais recente** (`mais_recente`), com padrão
#   próprio para Pitangueiras. Reproduzido igual.
# - Preparação = Tarefa 1 do original: focos do recorte `seca_jun_out_2024` com `ano == 2024`, `mes == 8`,
#   `cluster != -1`; eps do catálogo pelos `cluster_id`; polígono = `construir_poligono_cluster`; dNBR > 0,27 e válido.
# - Laço = Tarefa 2 do original, com a máscara de referência como único parâmetro.

# %%
with etapa_segura('3.4 D4: preparação e laço de permutação (como no original)'):
    ld = NS_D4

    def mais_recente_mydrive(padroes):
        """= mais_recente() do original: rglob no MyDrive (sensível a maiúsculas), arquivo mais recente."""
        m = INDICE[INDICE['caminho'].str.startswith(str(MYDRIVE) + os.sep)
                   & INDICE['nome'].apply(lambda n: any(fnmatch.fnmatchcase(n, p) for p in padroes))]
        return None if m.empty else m.sort_values('mtime').iloc[-1]['caminho']

    def caminhos_da_cidade_d4(label):
        """= caminhos_da_cidade() do original."""
        slug = label.lower()
        if label == 'Pitangueiras':
            focos = mais_recente_mydrive(['focos_stdbscan_*pitangueiras*2018_2024*.csv'])
            eventos = mais_recente_mydrive(['catalogo_eventos_stdbscan*pitangueiras*2018_2024*.csv'])
        else:
            focos = mais_recente_mydrive([f'focos_stdbscan_{slug}_2018_2024.csv'])
            eventos = mais_recente_mydrive([f'catalogo_eventos_stdbscan_{slug}_2018_2024.csv'])
        dnbr = mais_recente_mydrive([f'dNBR_bruto_{label}_2024*.tif'])
        return {'focos': focos, 'eventos': eventos, 'dnbr': dnbr}

    def preparar_cidade_d4(label):
        """= corpo do laço da Tarefa 1 do original (a parte que alimenta a Tarefa 2)."""
        a = caminhos_da_cidade_d4(label)
        df = pd.read_csv(a['focos'])
        df.columns = [c.strip() for c in df.columns]
        df_recorte = df[df['recorte'].astype(str).str.endswith(ORIG_D4['RECORTE_ALVO'])].copy()
        if df_recorte.empty:
            df_recorte = df[df['ano'] == 2024].copy()
        clusters_ago = df_recorte[(df_recorte['ano'] == 2024) & (df_recorte['mes'] == 8)
                                  & (df_recorte['cluster'] != -1)].copy()
        cluster_ids = sorted(clusters_ago['cluster_id'].unique().tolist())
        eps_km = ld['ler_eps_space_km'](a['eventos'], cluster_ids)
        dnbr_valores, dnbr_valido, crs_raster, transform, shape = ld['carregar_dnbr'](a['dnbr'])
        col_lon = 'longitude' if 'longitude' in clusters_ago.columns else 'lon'
        col_lat = 'latitude' if 'latitude' in clusters_ago.columns else 'lat'
        gdf_pontos = gpd.GeoDataFrame(clusters_ago,
                                      geometry=gpd.points_from_xy(clusters_ago[col_lon], clusters_ago[col_lat]),
                                      crs='EPSG:4326').to_crs(crs_raster)
        pontos_xy = [(geom.x, geom.y) for geom in gdf_pontos.geometry]
        poligono_cluster = ld['construir_poligono_cluster'](pontos_xy, eps_km)
        cluster_mask = ld['rasterizar_poligono'](poligono_cluster, shape, transform)
        dnbr_bin = (dnbr_valores > ORIG_D4['LIMIAR_DNBR']) & dnbr_valido
        return {'pontos_xy': pontos_xy, 'eps_km': eps_km, 'crs_raster': crs_raster, 'transform': transform,
                'shape': shape, 'dnbr_bin': dnbr_bin, 'poligono_cluster': poligono_cluster,
                'iou_real': ld['calcular_iou'](cluster_mask, dnbr_bin), 'cluster_mask': cluster_mask, 'arquivos': a}

    # Shapefile como no original: gdf_sp_wgs84 com _nome_norm = norm_text(nome)
    _shp = next((c for c in achar('SP_Municipios_2024.shp', todos=True)
                 if all(Path(c).with_suffix(e).exists() for e in ('.dbf', '.shx'))), None)
    gdf_sp = gpd.read_file(_shp)
    _campo = next((c for c in ['NM_MUN', 'NM_MUNICIP', 'NOME', 'NOME_MUN', 'MUNICIPIO', 'NM_MUNICIPIO', 'municipio']
                   if c in gdf_sp.columns), None) or next(c for c in gdf_sp.columns if gdf_sp[c].dtype == object)
    gdf_sp['_nome_norm'] = gdf_sp[_campo].astype(str).map(ld['norm_text'])
    gdf_sp_wgs84 = gdf_sp.to_crs('EPSG:4326')

    def permutacao_original(label, cache, referencia_bin):
        """= corpo do laço da Tarefa 2 do original. Única troca: `dnbr_bin` -> `referencia_bin`."""
        pontos_xy = cache['pontos_xy']
        eps_km = cache['eps_km']
        dnbr_bin = referencia_bin
        transform = cache['transform']
        crs_raster = cache['crs_raster']
        dnbr_bin_coarse, transform_coarse, fator = ld['gerar_grade_coarse'](dnbr_bin, transform,
                                                                            ORIG_D4['SCALE_PERMUTACAO_M'])
        shape_coarse = dnbr_bin_coarse.shape
        nome_busca = label.lower().replace('_', ' ')
        sub = gdf_sp_wgs84[gdf_sp_wgs84['_nome_norm'] == nome_busca]
        if sub.empty:
            return None
        municipio_geom = sub.to_crs(crs_raster).geometry.iloc[0]
        minx, miny, maxx, maxy = municipio_geom.bounds
        centroide = np.mean(pontos_xy, axis=0)
        poligono_cluster = cache['poligono_cluster']
        mask_real_coarse = ld['rasterizar_poligono'](poligono_cluster, shape_coarse, transform_coarse)
        iou_real_coarse = ld['calcular_iou'](mask_real_coarse, dnbr_bin_coarse)
        pseudo_ious = []
        for i in range(ORIG_D4['N_PERMUTACOES']):
            tentativas = 0
            ponto_ok = None
            while tentativas < 200:
                rx = np.random.uniform(minx, maxx)
                ry = np.random.uniform(miny, maxy)
                if municipio_geom.contains(shapely.geometry.Point(rx, ry)):
                    ponto_ok = (rx, ry)
                    break
                tentativas += 1
            if ponto_ok is None:
                ponto_ok = tuple(centroide)
            dx, dy = ponto_ok[0] - centroide[0], ponto_ok[1] - centroide[1]
            pontos_transladados = [(x + dx, y + dy) for x, y in pontos_xy]
            poligono_pseudo = ld['construir_poligono_cluster'](pontos_transladados, eps_km)
            mask_pseudo = ld['rasterizar_poligono'](poligono_pseudo, shape_coarse, transform_coarse)
            pseudo_ious.append(ld['calcular_iou'](mask_pseudo, dnbr_bin_coarse))
        pseudo_ious = np.array(pseudo_ious, dtype=float)
        pseudo_validos = pseudo_ious[~np.isnan(pseudo_ious)]
        if len(pseudo_validos) == 0 or np.isnan(iou_real_coarse):
            p_valor, percentil = np.nan, np.nan
        else:
            p_valor = float(np.mean(pseudo_validos >= iou_real_coarse))
            percentil = float(stats.percentileofscore(pseudo_validos, iou_real_coarse))
        return {'iou_real_grade_coarse': iou_real_coarse, 'resolucao_permutacao_m': fator * 20,
                'pseudo_iou_media': float(np.nanmean(pseudo_validos)) if len(pseudo_validos) else np.nan,
                'percentil_iou_real': percentil, 'p_valor': p_valor}

    # Ordem e semente do original: um bloco por notebook, seed(42) no início de cada um
    GRUPOS_D4 = [('08_05 (30 originais)', 'tarefa2_significancia_permutacao_limiar027.csv'),
                 ('08_04 (33 novos)', 'tarefa2_significancia_permutacao_fase4_rodada6.csv')]
    CACHE_D4 = {}

# %% [markdown]
# ### 3.5 Validação: o procedimento reproduz os p antigos (cluster × dNBR)?
# Mesma ordem da `tarefa2`, mesma semente. Cada município fica marcado como reproduzido (igual até 1e-9) ou não.

# %%
ARQ_VAL_D4 = SUB['03_permutacao'] / 'd4_validacao_reproducao_p_cluster_x_dnbr.csv'
with etapa_segura('3.5 D4: validação — reproduz os p antigos (cluster × dNBR)'):
    if not ARQ_VAL_D4.exists() or 'etapa3_validacao_d4' in FORCAR:
        linhas = []
        for grupo, arq_t2 in GRUPOS_D4:
            t2 = ler_csv(achar(arq_t2))
            np.random.seed(ORIG_D4['SEMENTE'])
            for _, r in t2.iterrows():
                lab = r['municipio']
                with item_seguro('D4_validacao', lab):
                    if lab not in CACHE_D4:
                        CACHE_D4[lab] = preparar_cidade_d4(lab)
                    res = permutacao_original(lab, CACHE_D4[lab], CACHE_D4[lab]['dnbr_bin'])
                    linhas.append({'grupo': grupo, 'label': lab, 'p_tabela_cluster_x_dnbr': float(r['p_valor']),
                                   'p_reproduzido': res['p_valor'] if res else np.nan,
                                   'iou_coarse_tabela': float(r['iou_real_grade_coarse']),
                                   'iou_coarse_reproduzido': res['iou_real_grade_coarse'] if res else np.nan,
                                   'iou_nativo_tabela': float(r['iou_real_grade_nativa']),
                                   'iou_nativo_reproduzido': CACHE_D4[lab]['iou_real']})
                    print(f"  {lab:28s} p_tabela={r['p_valor']:.4f}  p_reproduzido={linhas[-1]['p_reproduzido']:.4f}")
        V = pd.DataFrame(linhas)
        V['dif'] = V['p_reproduzido'] - V['p_tabela_cluster_x_dnbr']
        V['reproduzido'] = V['dif'].abs() <= 1e-9
        V.to_csv(ARQ_VAL_D4, index=False)
    V = pd.read_csv(ARQ_VAL_D4)
    registrar_decisao('D4_validacao', f'Reprodução dos p cluster × dNBR: {int(V["reproduzido"].sum())}/{len(V)} '
                                      f'idênticos; maior diferença {V["dif"].abs().max():.4f}.')
    if not V['reproduzido'].all():
        avisar('D4', f'{int((~V["reproduzido"]).sum())} município(s) não reproduziram o p antigo exatamente '
                     f'(maior diferença {V["dif"].abs().max():.4f}); no D4 eles saem com "d4_validado = False".')

# %% [markdown]
# ### 3.6 D4: mesmo procedimento com MapBiomas Fogo agosto/2024 → critério recalculado
# Referência = `MapBiomasFogo_bruto_<m>_ago2024.tif` (o da Tabela) na grade do dNBR (vizinho mais próximo; NaN =
# não queimado). Mesma ordem e semente. Tabela nova `criterio_recalculado_lado_a_lado.csv` (a Tabela Final
# Holística não é tocada): critério antigo (Recall ≥ 50% ou p cluster × dNBR < 0,05) × recalculado
# (Recall_MB ≥ 50% ou p_MB < 0,05).

# %%
ARQ_D4 = SUB['03_permutacao'] / 'permutacao_cluster_x_mapbiomas.csv'
ARQ_CRIT = OUT / 'criterio_recalculado_lado_a_lado.csv'
with etapa_segura('3.6 D4: permutação cluster × MapBiomas e critério recalculado'):
    if not ARQ_D4.exists() or 'etapa3_d4' in FORCAR:
        linhas = []
        for grupo, arq_t2 in GRUPOS_D4:
            t2 = ler_csv(achar(arq_t2))
            np.random.seed(ORIG_D4['SEMENTE'])
            for lab in t2['municipio']:
                with item_seguro('D4_mapbiomas', lab):
                    if lab not in CACHE_D4:
                        CACHE_D4[lab] = preparar_cidade_d4(lab)
                    c = CACHE_D4[lab]
                    perfil_c = {'height': c['shape'][0], 'width': c['shape'][1], 'transform': c['transform'],
                                'crs': c['crs_raster']}
                    mb_bin, _ = mb_agosto_na_grade(lab, perfil_c)
                    res = permutacao_original(lab, c, mb_bin)
                    linhas.append({'grupo': grupo, 'label': lab,
                                   'iou_cluster_x_mb_nativo': NS_D4['calcular_iou'](c['cluster_mask'], mb_bin),
                                   'iou_cluster_x_mb_grade_100m': res['iou_real_grade_coarse'] if res else np.nan,
                                   'pseudo_iou_media': res['pseudo_iou_media'] if res else np.nan,
                                   'p_cluster_x_mapbiomas': res['p_valor'] if res else np.nan})
                    print(f"  {lab:28s} p_MB={linhas[-1]['p_cluster_x_mapbiomas']:.4f}")
        pd.DataFrame(linhas).to_csv(ARQ_D4, index=False)
    P_MB = pd.read_csv(ARQ_D4)
    V = pd.read_csv(ARQ_VAL_D4) if ARQ_VAL_D4.exists() else pd.DataFrame(columns=['label', 'reproduzido'])
    CRIT = MUN[['label', 'grupo_amostra', 'rotulo', 'tem_cluster', 'recall_tabela_pct', 'IoU_cluster_x_MapBiomas',
                'p_cluster_x_dnbr_tabela', 'positivo_criterio_antigo']].merge(
        P_MB[['label', 'p_cluster_x_mapbiomas', 'iou_cluster_x_mb_nativo']], on='label', how='left').merge(
        V[['label', 'reproduzido']].rename(columns={'reproduzido': 'd4_validado'}), on='label', how='left')
    CRIT['p_mb_calculado'] = CRIT['p_cluster_x_mapbiomas'].notna()
    CRIT['positivo_criterio_recalculado'] = (CRIT['tem_cluster'] & ((CRIT['recall_tabela_pct'] >= 50) |
                                             (CRIT['p_cluster_x_mapbiomas'] < 0.05))).astype(object)
    CRIT.loc[CRIT['tem_cluster'] & ~CRIT['p_mb_calculado'], 'positivo_criterio_recalculado'] = np.nan
    CRIT['mudou'] = (CRIT['positivo_criterio_antigo'] != CRIT['positivo_criterio_recalculado']).astype(object)
    CRIT.loc[CRIT['positivo_criterio_recalculado'].isna(), 'mudou'] = np.nan
    CRIT.rename(columns={'recall_tabela_pct': 'recall_mb_pct', 'IoU_cluster_x_MapBiomas': 'iou_cluster_x_mb_tabela'}
                ).to_csv(ARQ_CRIT, index=False)
    print(f'[D4] positivos: antigo {int(CRIT["positivo_criterio_antigo"].sum())}/63 · recalculado '
          f'{int((CRIT["positivo_criterio_recalculado"] == True).sum())}/63 · '
          f'mudaram {int((CRIT["mudou"] == True).sum())}')

# %% [markdown]
# ## 4. Earth Engine: Cobertura 2023/2024 e MapBiomas Fogo mensal na grade de cada dNBR
# ### 4.1 Conferência dos assets (preenchidos na seção 0.3)
# Confere que a Cobertura tem as bandas de 2023 e 2024 e que o Fogo mensal tem uma banda de 2024 cujos valores
# são meses (0–12). Se algo não bater, para: nada é preenchido de memória.

# %%
with etapa_segura('4. Earth Engine: Cobertura 2023/2024 e MapBiomas Fogo mensal na grade de cada dNBR'):
    assert GEE_OK, 'Earth Engine indisponível nesta execução (ver seção 0.2); esta etapa depende dele.'
    assert ASSET_COBERTURA_COL10_1 and ASSET_FOGO_COL4_MENSAL, \
        'Preencha ASSET_COBERTURA_COL10_1 e ASSET_FOGO_COL4_MENSAL (seção 0.3) conferindo no catálogo oficial do MapBiomas.'

    def _banda_do_ano(bandas, ano, informada):
        if informada:
            assert informada in bandas, f'Banda {informada} não existe. Bandas: {bandas}'
            return informada
        m = [b for b in bandas if re.search(rf'(^|\D){ano}$', b)]
        assert len(m) == 1, f'Não consegui escolher uma banda única de {ano} entre {bandas}. Preencha o parâmetro.'
        return m[0]

    IMG_COB_ASSET = ee.Image(ASSET_COBERTURA_COL10_1)
    BANDAS_COB_DISP = IMG_COB_ASSET.bandNames().getInfo()
    BANDA_COB = {ano: _banda_do_ano(BANDAS_COB_DISP, ano, BANDAS_COBERTURA.get(ano)) for ano in (2023, 2024)}
    IMG_FOGO_ASSET = ee.Image(ASSET_FOGO_COL4_MENSAL)
    BANDAS_FOGO_DISP = IMG_FOGO_ASSET.bandNames().getInfo()
    BANDA_FOGO = _banda_do_ano(BANDAS_FOGO_DISP, 2024, BANDA_FOGO_MENSAL_2024)

    _geo_teste = ee.Geometry(mapping(geom_mun('Pitangueiras')))
    _hist = IMG_FOGO_ASSET.select(BANDA_FOGO).reduceRegion(ee.Reducer.frequencyHistogram(), _geo_teste, 30,
                                                           maxPixels=1e9).getInfo()
    _valores = sorted(int(float(k)) for k in (list(_hist.values())[0] or {}).keys())
    assert set(_valores) <= set(range(0, 13)), f'Banda {BANDA_FOGO} não parece codificar meses (valores: {_valores}).'
    registrar_decisao('assets', f'Cobertura: {ASSET_COBERTURA_COL10_1} bandas {BANDA_COB}; Fogo mensal: '
                                f'{ASSET_FOGO_COL4_MENSAL} banda {BANDA_FOGO} (valores observados em Pitangueiras: {_valores}).')
    print('[4.1] Cobertura:', BANDA_COB, '| Fogo mensal:', BANDA_FOGO, 'valores', _valores)

# %% [markdown]
# ### 4.2 Legenda oficial da Coleção 10 (códigos confirmados em arquivo oficial, não de memória)
# Fonte 1: `CAMINHO_LEGENDA_OFICIAL`, se informado. Fonte 2: `data/legends.js` do toolkit oficial do MapBiomas
# (bloco Brasil; 5 códigos-âncora conferidos). Fonte 3: a planilha oficial de estatísticas da Col. 10.1 do Drive. Os grupos são atribuídos pelo **nome oficial**
# da classe (inglês ou português). Grava `04_gee/legenda_oficial_usada.csv`.

# %%
with etapa_segura('4.2 Legenda oficial da Coleção 10 (códigos confirmados em arquivo oficial, não de memória)'):
    ARQ_LEG = SUB['04_gee'] / 'legenda_oficial_usada.csv'

    def _limpar_nome_classe(s):
        return re.sub(r'^\s*\d+(\.\d+)*\.?\s*', '', str(s)).strip()

    def _legenda_toolkit():
        """Toolkit oficial do MapBiomas (github.com/mapbiomas/user-toolkit, data/legends.js, bloco 'mapbiomas-brazil').
        O arquivo cobre todos os códigos que uma coleção do Brasil pode ter (não é específico da 10.1); por isso cinco
        códigos-âncora são conferidos antes de usar."""
        import urllib.request
        url = 'https://raw.githubusercontent.com/mapbiomas/user-toolkit/master/data/legends.js'
        txt = urllib.request.urlopen(url, timeout=60).read().decode('utf-8')
        (SUB['04_gee'] / 'legends_toolkit_mapbiomas.js').write_text(txt, encoding='utf-8')
        i = txt.find("'mapbiomas-brazil'")
        assert i >= 0, 'bloco mapbiomas-brazil não encontrado no legends.js'
        j = txt.find("'mapbiomas-", i + 10)
        bloco = txt[i:j if j > 0 else None]
        pares = {}
        for cod, nome in re.findall(r"['\"](\d+)['\"]\s*:\s*['\"]([^'\"]+)['\"]", bloco):
            pares.setdefault(int(cod), nome)
        ancoras = {3: 'forest formation', 15: 'pasture', 20: 'sugar cane', 21: 'mosaic of uses', 39: 'soybean'}
        assert all(norm_nome(pares.get(c, '')) == n for c, n in ancoras.items()), \
            f'códigos-âncora não conferem no legends.js: { {c: pares.get(c) for c in ancoras} }'
        df = pd.DataFrame({'codigo': list(pares), 'classe_nome': list(pares.values())})
        df['fonte'] = f'{url} (bloco mapbiomas-brazil; âncoras 3/15/20/21/39 conferidas)'
        return df

    def _legenda_planilha(fonte):
        planilhas = (pd.read_excel(fonte, sheet_name=None, nrows=50) if str(fonte).lower().endswith(('xls', 'xlsx'))
                     else {'csv': pd.read_csv(fonte, nrows=50)})
        for aba, cab in planilhas.items():
            col_cod = next((c for c in cab.columns if str(c).strip().lower() in
                            ('class', 'class_id', 'id', 'pixel_value', 'codigo', 'código', 'value', 'classe_id')
                            and pd.api.types.is_integer_dtype(cab[c].dropna())), None)
            col_nome = next((c for c in cab.columns if str(c).strip().lower() in
                             ('class_level_4', 'class_name', 'description', 'classe', 'descricao', 'descrição',
                              'nome', 'name', 'level_4', 'label')), None)
            if col_cod is None or col_nome is None:
                continue
            df = (pd.read_excel(fonte, sheet_name=aba, usecols=[col_cod, col_nome])
                  if str(fonte).lower().endswith(('xls', 'xlsx')) else pd.read_csv(fonte, usecols=[col_cod, col_nome]))
            df = df.dropna().drop_duplicates()
            df = pd.DataFrame({'codigo': df[col_cod].astype(int), 'classe_nome': df[col_nome].map(_limpar_nome_classe)})
            df = df.drop_duplicates('codigo')
            df['fonte'] = f'{fonte} [aba {aba}; colunas {col_cod}/{col_nome}]'
            return df
        return None

    def carregar_legenda_oficial():
        """Ordem: arquivo indicado em CAMINHO_LEGENDA_OFICIAL → toolkit oficial (legends.js) → planilha oficial de
        estatísticas da Col. 10.1 no Drive (lenta: 78 MB)."""
        if CAMINHO_LEGENDA_OFICIAL:
            df = _legenda_planilha(CAMINHO_LEGENDA_OFICIAL)
            if df is not None:
                return df
        try:
            return _legenda_toolkit()
        except Exception as e:
            print('[4.2] toolkit do MapBiomas indisponível:', type(e).__name__, e)
        est = achar('MAPBIOMAS_BRAZIL-COVERAGE_STATISTICS-COL.10.1-MUNICIPALITIES_STATES_BIOMES.xlsx', obrigatorio=False)
        df = _legenda_planilha(est) if est else None
        if df is not None:
            return df
        raise RuntimeError('[4.2] Nenhuma fonte oficial de legenda (código → classe) acessível.')

    GRUPOS_POR_NOME = {
        'Vegetação nativa': ['forest formation', 'savanna formation', 'mangrove', 'floodable forest',
                             'wooded sandbank vegetation', 'wetland', 'grassland', 'hypersaline tidal flat',
                             'herbaceous sandbank vegetation', 'rocky outcrop', 'other non forest formations',
                             'formacao florestal', 'formacao savanica', 'mangue', 'floresta alagavel', 'restinga arborea',
                             'restinga arborizada', 'campo alagado e area pantanosa', 'formacao campestre', 'apicum',
                             'restinga herbacea', 'afloramento rochoso', 'outras formacoes nao florestais',
                             'outra formacao nao florestal', 'grassland formation', 'flooded savanna',
                             'other non-forest natural formation', 'herbaceous and shrubby vegetation', 'forest',
                             'savana alagavel', 'vegetacao herbacea e arbustiva', 'floresta'],
        'Pastagem': ['pasture', 'pastagem'],
        'Cana-de-açúcar': ['sugar cane', 'cana'],
        'Outras lavouras temporárias': ['soybean', 'soja', 'rice', 'arroz', 'cotton', 'algodao', 'algodao (beta)',
                                        'cotton (beta)', 'other temporary crops', 'outras lavouras temporarias',
                                        'temporary crop', 'lavoura temporaria'],
        'Lavouras perenes': ['coffee', 'cafe', 'citrus', 'palm oil', 'dende', 'other perennial crops',
                             'outras lavouras perenes', 'perennial crop', 'lavoura perene'],
        'Silvicultura': ['forest plantation', 'silvicultura'],
        'Mosaico de usos': ['mosaic of uses', 'mosaico de usos'],
        'Área não vegetada/urbana': ['beach, dune and sand spot', 'praia, duna e areal', 'urban area', 'area urbanizada',
                                     'mining', 'mineracao', 'photovoltaic power plant', 'photovoltaic project',
                                     'usina fotovoltaica', 'other non vegetated areas', 'outras areas nao vegetadas',
                                     'outra area nao vegetada', 'photovoltaic power plant (beta)', 'non vegetated area',
                                     'area nao vegetada'],
        'Água': ['river, lake and ocean', 'rio, lago e oceano', 'aquaculture', 'aquicultura', 'water', 'agua'],
    }
    ORDEM_GRUPOS = ['Água', 'Cana-de-açúcar', 'Silvicultura', 'Pastagem', 'Outras lavouras temporárias',
                    'Vegetação nativa', 'Lavouras perenes', 'Área não vegetada/urbana', 'Mosaico de usos', 'Não mapeado',
                    'Sem classe']
    _NOME2GRUPO = {norm_nome(n): g for g, ns in GRUPOS_POR_NOME.items() for n in ns}

    if not ARQ_LEG.exists() or 'legenda' in FORCAR:
        LEG = carregar_legenda_oficial()
        LEG['grupo'] = LEG['classe_nome'].map(lambda s: _NOME2GRUPO.get(norm_nome(s)))
        LEG.loc[LEG['classe_nome'].map(norm_nome).isin(['not observed', 'nao observado']), 'grupo'] = 'Sem classe'
        LEG.to_csv(ARQ_LEG, index=False)
    LEG = pd.read_csv(ARQ_LEG)
    COD2NOME = dict(zip(LEG['codigo'], LEG['classe_nome']))
    COD2GRUPO = dict(zip(LEG['codigo'], LEG['grupo']))
    COD2NOME[0], COD2GRUPO[0] = 'Sem classe (0/no-data)', 'Sem classe'
    print(LEG[['codigo', 'classe_nome', 'grupo']].to_string(index=False))

# %% [markdown]
# ### 4.3 Datas reais das imagens pré/pós (D5) e dNBR padrão de Pitangueiras (D7)
# Réplica da seleção de cenas do `08_11` (célula 3): Sentinel-2 SR harmonizado, julho × setembro/2024, fallback de
# nuvem 20→40→60→80% e cobertura válida mínima de 50% no município. Para cada município grava as datas de todas
# as cenas pré e pós. **Conferência**: a média do dNBR replicado no município tem que bater com a média do
# `dNBR_bruto` (tolerância 0,005); se não bater, as datas ficam marcadas como "não confirmadas".
#
# **Meses do MapBiomas Fogo para Z1–Z3 (D5):** todo mês com pelo menos um dia no intervalo
# [última data pré, primeira data pós].
#
# **D7:** para Pitangueiras, o dNBR replicado (mesmos parâmetros e datas) é baixado recortado no município, em
# grade UTM de 20 m alinhada a múltiplos de 20 m: `04_gee/dnbr_padrao/dNBR_padrao_Pitangueiras_2024.tif`.

# %%
with etapa_segura('4.3 Datas reais das imagens pré/pós (D5) e dNBR padrão de Pitangueiras (D7)'):
    assert GEE_OK, 'Earth Engine indisponível nesta execução (ver seção 0.2); esta etapa depende dele.'
    S2 = ee.ImageCollection(S2_COLECAO)

    def replicar_dnbr(g):
        for lim in NIVEIS_NUVEM_FALLBACK:
            antes = S2.filterBounds(g).filterDate(*JANELA_PRE).filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', lim))
            depois = S2.filterBounds(g).filterDate(*JANELA_POS).filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', lim))
            if antes.size().getInfo() == 0 or depois.size().getInfo() == 0:
                continue
            dnbr = (antes.median().normalizedDifference(['B8', 'B12'])
                    .subtract(depois.median().normalizedDifference(['B8', 'B12'])).rename('dNBR').clip(g).toFloat())
            frac = dnbr.mask().rename('dNBR').reduceRegion(ee.Reducer.mean(), g, 100, maxPixels=1e9,
                                                             bestEffort=True).getInfo().get('dNBR')
            cob = 0.0 if frac is None else 100 * float(frac)
            if cob >= COBERTURA_MINIMA_PCT:
                return dnbr, antes, depois, lim, cob
        return None

    def _datas(colecao):
        ms = colecao.aggregate_array('system:time_start').getInfo()
        return sorted({dt.datetime.fromtimestamp(m / 1000, dt.timezone.utc).date() for m in ms})

    def meses_no_intervalo(d0, d1):
        out, d = [], dt.date(d0.year, d0.month, 1)
        while d <= d1:
            out.append(d.month)
            d = dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1)
        return out

    def grade_municipio_utm(label, passo=ESCALA_DNBR_M):
        """Grade UTM SIRGAS 2000 de 20 m, alinhada a múltiplos de 20 m, cobrindo o município (para o D7)."""
        epsg = epsg_utm_sirgas2000(geom_mun(label).centroid.x)
        b = gpd.GeoSeries([geom_mun(label)], crs='EPSG:4326').to_crs(epsg).total_bounds
        x0, y1 = math.floor(b[0] / passo) * passo, math.ceil(b[3] / passo) * passo
        x1, y0 = math.ceil(b[2] / passo) * passo, math.floor(b[1] / passo) * passo
        return {'driver': 'GTiff', 'crs': rasterio.crs.CRS.from_epsg(epsg), 'transform': Affine(passo, 0, x0, 0, -passo, y1),
                'width': int((x1 - x0) / passo), 'height': int((y1 - y0) / passo), 'count': 1, 'dtype': 'float32'}

    def compute_pixels_grade(imagem, perfil, dtype, bloco=1024):
        """Baixa a imagem do GEE exatamente na grade (CRS + transform) do perfil, em blocos (limite do computePixels).
        Reamostragem = padrão do Earth Engine (vizinho mais próximo)."""
        H, W, t = perfil['height'], perfil['width'], perfil['transform']
        _c = crs_para_ee(perfil['crs'])
        crs_req = {'crsCode': _c} if _c.startswith('EPSG:') else {'crsWkt': _c}
        nb = imagem.bandNames().size().getInfo()
        out = np.zeros((nb, H, W), dtype)
        for r0 in range(0, H, bloco):
            for c0 in range(0, W, bloco):
                h, w = min(bloco, H - r0), min(bloco, W - c0)
                tt = t * Affine.translation(c0, r0)
                req = {'expression': imagem, 'fileFormat': 'NUMPY_NDARRAY',
                       'grid': {'dimensions': {'width': w, 'height': h},
                                'affineTransform': {'scaleX': tt.a, 'shearX': tt.b, 'translateX': tt.c,
                                                    'shearY': tt.d, 'scaleY': tt.e, 'translateY': tt.f}, **crs_req}}
                for tent in range(6):
                    try:
                        arr = ee.data.computePixels(req)
                        break
                    except Exception:
                        if tent == 5:
                            raise
                        time.sleep(2 ** tent)
                for i, nome in enumerate(arr.dtype.names):
                    out[i, r0:r0 + h, c0:c0 + w] = arr[nome]
        return out

    ARQ_DATAS = SUB['04_gee'] / 'd5_datas_imagens_e_meses.csv'
    if not etapa_feita('etapa4_datas'):
        linhas = []
        for lab in LABELS:
            with item_seguro('etapa4_datas', lab):
                g = ee.Geometry(mapping(geom_mun(lab)))
                r = replicar_dnbr(g)
                if r is None:
                    registrar_exclusao('etapa4_datas', lab, 'réplica do dNBR sem cena válida (fallback até 80%)')
                    continue
                dnbr_ee, antes, depois, lim, cob = r
                d_pre, d_pos = _datas(antes), _datas(depois)
                meses = meses_no_intervalo(max(d_pre), min(d_pos))
                lin = {'label': lab, 'nuvem_max_pct_usada': lim, 'cobertura_valida_pct': cob,
                       'n_cenas_pre': len(d_pre), 'n_cenas_pos': len(d_pos),
                       'datas_pre': ';'.join(map(str, d_pre)), 'datas_pos': ';'.join(map(str, d_pos)),
                       'ultima_pre': str(max(d_pre)), 'primeira_pos': str(min(d_pos)), 'meses_mb_d5': ';'.join(map(str, meses))}
                cd = caminho_dnbr(lab)
                if cd is not None:
                    dn, val, perfil = ler_dnbr(cd)
                    mm = mascara_poligono(geom_mun(lab), perfil) & val
                    media_local = float(dn[mm].mean()) if mm.any() else np.nan
                    media_ee = dnbr_ee.reduceRegion(ee.Reducer.mean(), g, crs=crs_para_ee(perfil['crs']),
                                                    crsTransform=list(perfil['transform'])[:6], maxPixels=1e10).getInfo().get('dNBR')
                    lin.update({'media_dnbr_local': media_local, 'media_dnbr_replicado': media_ee,
                                'datas_confirmadas': (media_ee is not None and abs(media_ee - media_local) <= 0.005)})
                linhas.append(lin)
                if lab == 'Pitangueiras':     # D7
                    arq_p = SUB['04_gee'] / 'dnbr_padrao' / 'dNBR_padrao_Pitangueiras_2024.tif'
                    if not arq_p.exists():
                        perfil_p = grade_municipio_utm(lab)
                        img = dnbr_ee.unmask(NO_DATA_DNBR, sameFootprint=False).clip(g).unmask(NO_DATA_DNBR, sameFootprint=False)
                        arr = compute_pixels_grade(img, perfil_p, 'float32')[0]
                        salvar_tif(arq_p, arr, perfil_p, dtype='float32', nodata=NO_DATA_DNBR, descricoes=['dNBR'])
                print(f'  {lab:28s} nuvem<{lim}% · pré {len(d_pre)} cenas até {max(d_pre)} · pós desde {min(d_pos)} · meses {meses}')
        pd.DataFrame(linhas).to_csv(ARQ_DATAS, index=False)
        marcar_etapa('etapa4_datas')
    DATAS = pd.read_csv(ARQ_DATAS).set_index('label')
    MESES_D5 = {lab: [int(m) for m in str(r['meses_mb_d5']).split(';')] for lab, r in DATAS.iterrows()}
    print(f'[4.3] datas confirmadas pela média do dNBR: {int(DATAS.get("datas_confirmadas", pd.Series()).sum())}/{len(DATAS)}')

# %% [markdown]
# ### 4.4 Exportação por município, alinhada à grade de cada dNBR (D2)
# Para cada grade (a do `dNBR_bruto` de cada município e, para Pitangueiras, também a do dNBR padrão do D7)
# baixa: Cobertura 2023 e 2024 (2 bandas, `uint8`, 0 = sem classe) e Fogo mensal 2024 (valor = mês, 0 = não
# queimado). Destino: `04_gee/cobertura/` e `04_gee/fogo_mensal/`. Arquivos já baixados são pulados.

# %%
with etapa_segura('4.4 Exportação por município, alinhada à grade de cada dNBR (D2)'):
    assert GEE_OK, 'Earth Engine indisponível nesta execução (ver seção 0.2); esta etapa depende dele.'
    IMG_COB = IMG_COB_ASSET.select([BANDA_COB[2023], BANDA_COB[2024]], ['cob_2023', 'cob_2024']).unmask(0).toUint8()
    IMG_FOGO = IMG_FOGO_ASSET.select([BANDA_FOGO], ['mes_2024']).unmask(0).toUint8()

    for lab in LABELS:
        for v in versoes_dnbr(lab):
            with item_seguro('etapa4_export', f'{lab}__{v}'):
                cd = caminho_dnbr(lab, v)
                if cd is None:
                    registrar_exclusao('etapa4_export', f'{lab}__{v}', 'raster dNBR não encontrado')
                    continue
                _, _, perfil = ler_dnbr(cd)
                if not arq_cob(lab, v).exists():
                    salvar_tif(arq_cob(lab, v), compute_pixels_grade(IMG_COB, perfil, 'uint8'), perfil, dtype='uint8',
                               nodata=None, descricoes=['cobertura_2023', 'cobertura_2024'])
                if not arq_fogo(lab, v).exists():
                    salvar_tif(arq_fogo(lab, v), compute_pixels_grade(IMG_FOGO, perfil, 'uint8'), perfil, dtype='uint8',
                               nodata=None, descricoes=['mes_queimado_2024'])
                print(f'  ok {lab}__{v}')
    marcar_etapa('etapa4_export')

# %% [markdown]
# ### 4.5 Conferência: Fogo mensal (mês = 8) × `MapBiomasFogo_bruto_*_ago2024.tif`
# Se o asset mensal informado for o mesmo produto da Tabela, agosto extraído dele tem que coincidir com o raster de
# agosto já usado. Grava a concordância (IoU e % de pixels iguais) por município em `07_checagens/`.

# %%
with etapa_segura('4.5 Conferência: Fogo mensal (mês = 8) × `MapBiomasFogo_bruto_*_ago2024.tif`'):
    ARQ_CHK_AGO = SUB['07_checagens'] / 'fogo_mensal_agosto_vs_bruto_agosto.csv'
    if not ARQ_CHK_AGO.exists() or 'chk_agosto' in FORCAR:
        linhas = []
        for lab in LABELS:
            with item_seguro('etapa4_chk_agosto', lab):
                cd = caminho_dnbr(lab)
                if cd is None or caminho_mb_agosto(lab) is None or not arq_fogo(lab, 'original').exists():
                    continue
                _, val, perfil = ler_dnbr(cd)
                mm = mascara_poligono(geom_mun(lab), perfil) & val
                m8 = ler_banda(arq_fogo(lab, 'original')) == 8
                bruto, bruto_val = mb_agosto_na_grade(lab, perfil)
                dom = mm & bruto_val
                u = (m8 | bruto)[dom].sum()
                linhas.append({'label': lab, 'px_mensal_ago': int(m8[dom].sum()), 'px_bruto_ago': int(bruto[dom].sum()),
                               'iou': (m8 & bruto)[dom].sum() / u if u else np.nan,
                               'pct_pixels_iguais': 100 * (m8 == bruto)[dom].mean() if dom.any() else np.nan})
        pd.DataFrame(linhas, columns=['label', 'px_mensal_ago', 'px_bruto_ago', 'iou', 'pct_pixels_iguais']).to_csv(ARQ_CHK_AGO, index=False)
    _chk = pd.read_csv(ARQ_CHK_AGO)
    assert len(_chk), 'nenhum município com Fogo mensal exportado para conferir'
    print(_chk.describe().round(4).to_string())
    # Critério: mesma ÁREA queimada em agosto (municípios com ≥ 1.000 px). O IoU fica < 1 mesmo sendo o mesmo produto:
    # os dois chegam à grade de 20 m por caminhos diferentes a partir de pixels de 30 m (GEE direto × raster de 30 m já
    # exportado e reamostrado), e meio pixel de deslocamento nas bordas derruba o IoU de manchas pequenas.
    _chk['dif_area_pct'] = 100 * (_chk['px_mensal_ago'] - _chk['px_bruto_ago']).abs() / _chk['px_bruto_ago'].replace(0, np.nan)
    _grandes = _chk[_chk['px_bruto_ago'] >= 1000]
    _med = float(_grandes['dif_area_pct'].median()) if len(_grandes) else np.nan
    registrar_decisao('chk_fogo_mensal_agosto', f'Agosto do asset mensal × raster bruto da Tabela: diferença de área mediana '
                                                f'{_med:.3f}% nos {len(_grandes)} municípios com ≥ 1.000 px (máx. '
                                                f'{_grandes["dif_area_pct"].max():.3f}%); IoU mediano {_chk["iou"].median():.3f} '
                                                '(IoU < 1 = deslocamento de borda entre as duas reamostragens 30 m → 20 m).')
    if not np.isfinite(_med) or _med > 2:
        avisar('4.5', f'agosto do Fogo mensal × MapBiomasFogo_bruto_ago2024 da Tabela: diferença de área mediana '
                      f'{_med:.2f}% (> 2%). O cenário principal (meses D5) fica marcado como "Fogo mensal não conferido"; '
                      'o cenário sens_mb_agosto usa o raster da própria Tabela.')

# %% [markdown]
# ## 5. Zonas Z1–Z4, composição por classe e estatísticas
# ### 5.1 Zonas por município (grade nativa do dNBR, recorte no limite IBGE)
# - **B** = município inteiro (linha de base).
# - **Z1** = dNBR ≥ 0,27 ∩ MapBiomas · **Z2** = dNBR \ MapBiomas · **Z3** = MapBiomas \ dNBR, dentro do
#   município e só onde o dNBR é válido.
# - MapBiomas para Z1–Z3: **principal** = meses do D5 (Fogo mensal); **sensibilidade** = agosto isolado
#   (`MapBiomasFogo_bruto_*_ago2024.tif`).
# - **Z4** = polígono do cluster (3 km, D6) ∩ município, e seus cruzamentos com Z1/Z2/Z3 calculados **com agosto**
#   (D5). Só municípios com cluster.
# - Cenários: `principal` (Cobertura 2024, meses D5), `sens_cobertura_2023`, `sens_mb_agosto`.
# - Área: pixels × área nominal × fator de área igual do município (ESRI:102033).
# Cada município grava `05_zonas/por_municipio/<m>__<versão>.csv` (retomável).

# %%
with etapa_segura('5. Zonas Z1–Z4, composição por classe e estatísticas'):
    CENARIOS = {'principal': (ANO_COB_PRINCIPAL, 'meses_d5'),
                'sens_cobertura_2023': (ANO_COB_SENS, 'meses_d5'),
                'sens_mb_agosto': (ANO_COB_PRINCIPAL, 'agosto')}
    CODIGOS_CANA = [c for c, g in COD2GRUPO.items() if g == 'Cana-de-açúcar']
    CODIGOS_SEM_GRUPO = set()

    def processar_municipio(label, versao):
        base = SUB['05_zonas'] / 'por_municipio' / f'{label}__{versao}'
        arq_z, arq_i, arq_m = Path(f'{base}.csv'), Path(f'{base}__iou_cana.csv'), Path(f'{base}__meta.json')
        if arq_z.exists() and arq_i.exists() and arq_m.exists() and 'etapa5_zonas' not in FORCAR:
            return pd.read_csv(arq_z), pd.read_csv(arq_i), json.loads(arq_m.read_text())
        cd = caminho_dnbr(label, versao)
        if cd is None or not arq_cob(label, versao).exists() or not arq_fogo(label, versao).exists():
            registrar_exclusao('etapa5_zonas', f'{label}__{versao}', 'falta dNBR, Cobertura ou Fogo mensal exportado')
            return None
        dn, val, perfil = ler_dnbr(cd)
        mun = mascara_poligono(geom_mun(label), perfil)
        px_nom = area_pixel_nominal_km2(perfil, geom_mun(label))
        px = (px_nom if rasterio.crs.CRS.from_user_input(perfil['crs']).is_geographic
              else px_nom * fator_area_igual(geom_mun(label), perfil['crs']))
        d = (dn >= LIMIAR_DNBR) & val
        dom = mun & val
        cob = {2023: ler_banda(arq_cob(label, versao), 1), 2024: ler_banda(arq_cob(label, versao), 2)}
        mes = ler_banda(arq_fogo(label, versao), 1)
        mb_ago_bruto = mb_agosto_bruto_na_grade(label, perfil)
        mb_ago, mb_ago_val = mb_agosto_na_grade(label, perfil)
        tem_meses = label in MESES_D5
        mb_meses = np.isin(mes, MESES_D5[label]) if tem_meses else None
        tem_cl = 3 in CLUSTERS and label in CLUSTERS[3].index
        C = (mascara_poligono(CLUSTERS[3].loc[label].geometry, perfil) & mun) if tem_cl else None

        linhas, iou_l = [], []
        for cen, (ano, jan) in CENARIOS.items():
            if jan == 'meses_d5' and not tem_meses:
                registrar_exclusao(f'etapa5_{cen}', f'{label}__{versao}', 'sem datas D5 (réplica do dNBR falhou)')
                continue
            mb, dom_s = (mb_meses, dom) if jan == 'meses_d5' else (mb_ago, dom & mb_ago_val)
            zonas = {'B': mun, 'Z1': d & mb & dom_s, 'Z2': d & ~mb & dom_s, 'Z3': ~d & mb & dom_s}
            if tem_cl:
                dA = dom & mb_ago_val
                zonas.update({'Z4': C & dom, 'Z4∩Z1': C & d & mb_ago & dA, 'Z4∩Z2': C & d & ~mb_ago & dA,
                              'Z4∩Z3': C & ~d & mb_ago & dA})
            cv = cob[ano]
            for z, m in zonas.items():
                n_tot = int(m.sum())
                cont = np.bincount(cv[m].ravel(), minlength=256)
                for cod in np.nonzero(cont)[0]:
                    if COD2GRUPO.get(int(cod)) is None or (isinstance(COD2GRUPO.get(int(cod)), float)):
                        CODIGOS_SEM_GRUPO.add(int(cod))
                    linhas.append({'label': label, 'versao_dnbr': versao, 'cenario': cen, 'ano_cobertura': ano,
                                   'janela_mb_z1_z3': jan, 'zona': z, 'classe_codigo': int(cod),
                                   'classe_nome': COD2NOME.get(int(cod), f'código {cod} (fora da legenda)'),
                                   'grupo': COD2GRUPO.get(int(cod)), 'n_pixels': int(cont[cod]),
                                   'area_km2': cont[cod] * px, 'area_zona_km2': n_tot * px,
                                   'pct_na_zona': 100 * cont[cod] / n_tot})
                if n_tot == 0:
                    linhas.append({'label': label, 'versao_dnbr': versao, 'cenario': cen, 'ano_cobertura': ano,
                                   'janela_mb_z1_z3': jan, 'zona': z, 'classe_codigo': np.nan, 'classe_nome': '(zona vazia)',
                                   'grupo': None, 'n_pixels': 0, 'area_km2': 0.0, 'area_zona_km2': 0.0, 'pct_na_zona': np.nan})
            cana = np.isin(cv, CODIGOS_CANA)
            uni = (d | mb) & dom_s
            for nome, sel in (('dentro_cana', cana), ('fora_cana', ~cana)):
                u = int((uni & sel).sum())
                iou_l.append({'label': label, 'versao_dnbr': versao, 'cenario': cen, 'recorte': nome,
                              'area_uniao_km2': u * px, 'area_intersecao_km2': (d & mb & dom_s & sel).sum() * px,
                              'iou_dnbr_x_mb': ((d & mb & dom_s & sel).sum() / u) if u else np.nan})
        meta = {'label': label, 'versao_dnbr': versao, 'crs': str(perfil['crs']), 'px_nominal_m2': px_nom * 1e6,
                'fator_area_igual': px / px_nom, 'px_municipio': int(mun.sum()),
                'px_dnbr_invalido_no_municipio': int((mun & ~val).sum()),
                'px_mb_agosto_nan_no_municipio_lido_como_nao_queimado': int((mun & ~np.isfinite(mb_ago_bruto)).sum()),
                'area_dnbr027_raster_inteiro_nominal_km2': float(d.sum() * px_nom),
                'area_dnbr027_no_municipio_km2': float((d & mun).sum() * px),
                'area_mb_agosto_raster_inteiro_nominal_km2': float((mb_ago & mb_ago_val).sum() * px_nom),
                'area_mb_agosto_no_municipio_km2': float((mb_ago & mun).sum() * px),
                'area_municipio_grade_km2': float(mun.sum() * px),
                'area_municipio_poligono_albers_km2': float(G_MUN.loc[label, 'area_km2_albers'])}
        zdf, idf = pd.DataFrame(linhas), pd.DataFrame(iou_l)
        zdf.to_csv(arq_z, index=False); idf.to_csv(arq_i, index=False)
        arq_m.write_text(json.dumps(meta, indent=2), encoding='utf-8')
        return zdf, idf, meta

    R_Z, R_I, R_M = [], [], []
    for lab in LABELS:
        for v in versoes_dnbr(lab):
            with item_seguro('etapa5_zonas', f'{lab}__{v}'):
                r = processar_municipio(lab, v)
                if r is None:
                    continue
                R_Z.append(r[0]); R_I.append(r[1]); R_M.append(r[2])
                print(f'  zonas ok: {lab}__{v}')
    TZ, TI, TM = pd.concat(R_Z, ignore_index=True), pd.concat(R_I, ignore_index=True), pd.DataFrame(R_M)
    _sem = sorted(set(TZ.loc[TZ['grupo'].isna() & TZ['classe_codigo'].notna(), 'classe_codigo'].astype(int)))
    if _sem:
        TZ.loc[TZ['grupo'].isna() & TZ['classe_codigo'].notna(), 'grupo'] = 'Não mapeado'
        avisar('5.1', f'códigos de Cobertura sem grupo na legenda: {_sem} — contados no grupo "Não mapeado".')
    TZ.to_csv(OUT / 'tabela_zonas_por_municipio.csv', index=False)
    TI.to_csv(SUB['05_zonas'] / 'iou_dnbr_x_mb_dentro_fora_cana_por_municipio.csv', index=False)
    TM.to_csv(SUB['07_checagens'] / 'meta_por_municipio.csv', index=False)
    marcar_etapa('etapa5_zonas')
    print(f'[5.1] {TZ["label"].nunique()} municípios · {len(TZ):,} linhas em tabela_zonas_por_municipio.csv')

# %% [markdown]
# ### 5.2 Estatísticas por grupo e zona (unidade amostral = município)
# Para cada cenário, grupo e zona: mediana de % na zona e de % em B entre municípios; razão de enriquecimento
# (% na zona / % em B, só onde % em B > 0) por município e sua mediana; **IC 95% por bootstrap** (10.000
# reamostragens de municípios, semente fixa, percentis 2,5/97,5) para a mediana da razão e da % na zona;
# **Wilcoxon pareado** (% na zona × % em B, bilateral, `zero_method='wilcox'`). Entram só municípios com a zona
# não vazia (n). `n_efetivo_wilcoxon` = municípios com diferença ≠ 0. Coluna extra: p ajustado por FDR
# (Benjamini–Hochberg) dentro do cenário. Para o resumo, Pitangueiras entra com o dNBR original recortado (D7);
# a versão padrão gera um resumo paralelo.

# %%
with etapa_segura('5.2 Estatísticas por grupo e zona (unidade amostral = município)'):
    def bootstrap_ic_mediana(x, semente=SEMENTE, n_boot=N_BOOT):
        x = np.asarray(x, float)
        x = x[np.isfinite(x)]
        if len(x) == 0:
            return np.nan, np.nan
        rng = np.random.default_rng(semente)
        meds = np.median(x[rng.integers(0, len(x), (n_boot, len(x)))], axis=1)
        return float(np.percentile(meds, 2.5)), float(np.percentile(meds, 97.5))

    def fdr_bh(p):
        p = np.asarray(p, float)
        ok = np.isfinite(p)
        q = np.full_like(p, np.nan)
        if ok.sum():
            ps = p[ok]
            o = np.argsort(ps)
            r = ps[o] * len(ps) / (np.arange(len(ps)) + 1)
            r = np.minimum.accumulate(r[::-1])[::-1]
            tmp = np.empty_like(ps); tmp[o] = np.minimum(r, 1)
            q[ok] = tmp
        return q

    def pct_por_grupo(tz):
        a = tz.dropna(subset=['grupo']).groupby(['label', 'zona', 'grupo'])['area_km2'].sum().unstack('grupo', fill_value=0)
        az = tz.groupby(['label', 'zona'])['area_zona_km2'].first()
        a = a.reindex(az.index, fill_value=0)
        pct = a.div(az.replace(0, np.nan), axis=0) * 100
        return pct.reindex(columns=[g for g in ORDEM_GRUPOS if g in pct.columns]), az

    def resumo_enriquecimento(tz_cen, cenario):
        pct, az = pct_por_grupo(tz_cen)
        B = pct.xs('B', level='zona')
        linhas, enr = [], []
        for zona in [z for z in ['Z1', 'Z2', 'Z3', 'Z4', 'Z4∩Z1', 'Z4∩Z2', 'Z4∩Z3', 'Z1∪Z3'] if z in pct.index.get_level_values('zona')]:
            P = pct.xs(zona, level='zona')
            P = P[az.xs(zona, level='zona').reindex(P.index) > 0]
            for g in pct.columns:
                x, b = P[g].astype(float), B.loc[P.index, g].astype(float)
                razao = (x / b).where(b > 0)
                for lab in P.index:
                    enr.append({'cenario': cenario, 'label': lab, 'zona': zona, 'grupo': g, 'pct_zona': x[lab],
                                'pct_B': b[lab], 'razao_enriquecimento': razao[lab]})
                dif = (x - b).to_numpy()
                n_ef = int(np.sum(dif != 0))
                try:
                    p = float(stats.wilcoxon(x, b, zero_method='wilcox').pvalue) if n_ef > 0 else np.nan
                except ValueError:
                    p = np.nan
                ic_r = bootstrap_ic_mediana(razao)
                ic_z = bootstrap_ic_mediana(x)
                linhas.append({'cenario': cenario, 'grupo': g, 'zona': zona, 'n_municipios': len(P),
                               'n_razao_definida': int(razao.notna().sum()), 'n_efetivo_wilcoxon': n_ef,
                               'mediana_pct_zona': float(np.median(x)) if len(x) else np.nan,
                               'ic95_pct_zona_inf': ic_z[0], 'ic95_pct_zona_sup': ic_z[1],
                               'mediana_pct_B': float(np.median(b)) if len(b) else np.nan,
                               'mediana_razao': float(np.nanmedian(razao)) if razao.notna().any() else np.nan,
                               'ic95_razao_inf': ic_r[0], 'ic95_razao_sup': ic_r[1], 'p_wilcoxon': p})
        res = pd.DataFrame(linhas)
        res['p_fdr_bh'] = fdr_bh(res['p_wilcoxon'])
        return res, pd.DataFrame(enr)

    def selecionar(tz, cenario, versao_pit='original'):
        return tz[(tz['cenario'] == cenario) & ((tz['label'] != 'Pitangueiras') | (tz['versao_dnbr'] == versao_pit))
                  & ((tz['label'] == 'Pitangueiras') | (tz['versao_dnbr'] == 'original'))]

    RES, ENR = [], []
    for cen in CENARIOS:
        r, e = resumo_enriquecimento(selecionar(TZ, cen), cen)
        RES.append(r); ENR.append(e)
    RESUMO = pd.concat(RES, ignore_index=True)
    RESUMO.to_csv(OUT / 'resumo_enriquecimento.csv', index=False)
    pd.concat(ENR, ignore_index=True).to_csv(SUB['05_zonas'] / 'enriquecimento_por_municipio.csv', index=False)
    print(RESUMO[RESUMO['cenario'] == 'principal'].round(3).to_string(index=False))

# %% [markdown]
# ### 5.3 IoU dNBR × MapBiomas dentro e fora de Cana
# Por município e cenário (mesma definição de Z1–Z3): IoU = |Z1| / |Z1 ∪ Z2 ∪ Z3| restrito aos pixels de Cana
# (ou fora de Cana) na Cobertura do cenário. Resumo: medianas e Wilcoxon pareado (dentro × fora) com n efetivo.

# %%
with etapa_segura('5.3 IoU dNBR × MapBiomas dentro e fora de Cana'):
    TI_sel = TI[(TI['label'] != 'Pitangueiras') | (TI['versao_dnbr'] == 'original')]
    linhas = []
    for cen in CENARIOS:
        w = TI_sel[TI_sel['cenario'] == cen].pivot_table(index='label', columns='recorte', values='iou_dnbr_x_mb')
        w = w.dropna()
        dif = (w['dentro_cana'] - w['fora_cana']).to_numpy() if len(w) else np.array([])
        n_ef = int(np.sum(dif != 0))
        p = float(stats.wilcoxon(w['dentro_cana'], w['fora_cana'], zero_method='wilcox').pvalue) if n_ef > 0 else np.nan
        linhas.append({'cenario': cen, 'n_municipios_com_os_dois': len(w), 'n_efetivo_wilcoxon': n_ef,
                       'mediana_iou_dentro_cana': float(w['dentro_cana'].median()) if len(w) else np.nan,
                       'mediana_iou_fora_cana': float(w['fora_cana'].median()) if len(w) else np.nan,
                       'p_wilcoxon': p})
    RES_CANA = pd.DataFrame(linhas)
    RES_CANA.to_csv(SUB['05_zonas'] / 'resumo_iou_dentro_fora_cana.csv', index=False)
    print(RES_CANA.round(4).to_string(index=False))

# %% [markdown]
# ### 5.4 D7: Pitangueiras com o dNBR antigo (recortado) × dNBR padrão
# Diferença de área e de % por zona e grupo entre as duas versões, e o efeito de trocar a versão no resumo geral.

# %%
with etapa_segura('5.4 D7: Pitangueiras com o dNBR antigo (recortado) × dNBR padrão'):
    pit = TZ[TZ['label'] == 'Pitangueiras']
    if set(pit['versao_dnbr']) >= {'original', 'padrao'}:
        comp = (pit.dropna(subset=['grupo']).groupby(['cenario', 'zona', 'grupo', 'versao_dnbr'])
                .agg(area_km2=('area_km2', 'sum'), area_zona_km2=('area_zona_km2', 'first')).unstack('versao_dnbr'))
        comp.columns = [f'{a}__{b}' for a, b in comp.columns]
        comp['pct__original'] = 100 * comp['area_km2__original'] / comp['area_zona_km2__original']
        comp['pct__padrao'] = 100 * comp['area_km2__padrao'] / comp['area_zona_km2__padrao']
        comp['dif_pct_pp'] = comp['pct__padrao'] - comp['pct__original']
        comp.reset_index().to_csv(SUB['05_zonas'] / 'd7_pitangueiras_original_vs_padrao.csv', index=False)
        r_p, _ = resumo_enriquecimento(selecionar(TZ, 'principal', 'padrao'), 'principal_pitangueiras_padrao')
        r_p.to_csv(SUB['05_zonas'] / 'd7_resumo_enriquecimento_pitangueiras_padrao.csv', index=False)
        D7_EFEITO = r_p.merge(RESUMO[RESUMO['cenario'] == 'principal'], on=['grupo', 'zona'], suffixes=('_padrao', '_original'))
        D7_EFEITO['dif_mediana_razao'] = D7_EFEITO['mediana_razao_padrao'] - D7_EFEITO['mediana_razao_original']
        print('[D7] maior |mudança| na mediana da razão ao trocar a versão de Pitangueiras:',
              round(float(D7_EFEITO['dif_mediana_razao'].abs().max()), 4))
    else:
        registrar_exclusao('D7', 'Pitangueiras', 'versão padrão do dNBR não disponível — comparação não feita')

# %% [markdown]
# ## 6. Validação visual (rodada 1) × Cobertura 2024 (com a marcação D8)
# - Conjunto **inicial**: `eixo3_classificacao_visual_92pontos.csv` (18 municípios). **Complementar**:
#   `eixo3_classificacao_visual_ANTIGA_98pontos_reclassificada.csv` (decisão do pesquisador).
# - Coordenadas: `pontos_amostrados_expansao_15.csv`, `pontos_amostrados_areiopolis_ibitinga.csv`,
#   `pontos_amostrados_pontes_gestal.csv` (junção por município + ponto).
# - Classe de Cobertura 2024 no ponto: amostrada no próprio asset (30 m, projeção nativa).
# - Teste: qui-quadrado se nenhuma esperada < 1 e no máximo 20% < 5 (regra de Cochran); senão teste de Monte Carlo
#   da estatística qui-quadrado (10.000 permutações dos rótulos, semente fixa), substituto do exato de Fisher
#   para tabelas maiores que 2×2 (o SciPy só tem Fisher 2×2).
# - **D8**: verifica no código do `08_00` se a amostragem usou algum limiar de dNBR.

# %%
with etapa_segura('6. Validação visual (rodada 1) × Cobertura 2024 (com a marcação D8)'):
    cam_08_00 = achar('08_00Analise_Imagens_IdPadroes_CORRIGIDO.ipynb', obrigatorio=False)
    limiares_08_00 = []
    if cam_08_00:
        for _, src, _ in _blocos_codigo(cam_08_00):
            limiares_08_00 += re.findall(r'dnbr\w*\s*(?:>=|>)\s*(0?\.\d+)', src, flags=re.I)
    D8_STATUS = ('LIMIAR DIVERGENTE: a amostragem dos pontos da rodada 1 (08_00) não usa limiar de dNBR — os pontos '
                 'foram sorteados na "área extra" = polígono do cluster − MapBiomas Fogo (o próprio código diz que usa '
                 'o raster MapBiomas, não o dNBR). Polígono do cluster nessa amostragem: GeoJSON de evento (buffer de '
                 '500 m) quando existia, senão buffer de eps sobre os focos.') if not limiares_08_00 else (
                 f'Limiares de dNBR encontrados no 08_00: {sorted(set(limiares_08_00))} — '
                 + ('igual a 0,27.' if set(limiares_08_00) == {'0.27'} else 'LIMIAR DIVERGENTE de 0,27.'))
    registrar_decisao('D8', D8_STATUS)
    print('[D8]', D8_STATUS)

    _arqs_coord = ['pontos_amostrados_expansao_15.csv', 'pontos_amostrados_areiopolis_ibitinga.csv',
                   'pontos_amostrados_pontes_gestal.csv']
    _achados = [(n, achar(n, obrigatorio=False)) for n in _arqs_coord]
    for n, c in _achados:
        if c is None:
            registrar_exclusao('etapa6_validacao_visual', n, 'arquivo de coordenadas não encontrado')
    coords = pd.concat([ler_csv(c) for _, c in _achados if c], ignore_index=True)
    _dup = coords.duplicated(['municipio', 'ponto_id'], keep='first')
    if _dup.any():
        registrar_decisao('etapa6_coord_duplicadas', f'{int(_dup.sum())} coordenadas repetidas (município+ponto): fica a primeira.')
    coords = coords[~_dup]

    ARQ_PTS = SUB['06_validacao_visual'] / 'pontos_com_cobertura_2024.csv'
    if not ARQ_PTS.exists() or 'etapa6' in FORCAR:
        _r = []
        for nome, conj in [('eixo3_classificacao_visual_92pontos.csv', 'inicial_92'),
                           ('eixo3_classificacao_visual_ANTIGA_98pontos_reclassificada.csv', 'complementar_98_reclassificada')]:
            c = achar(nome, obrigatorio=False)
            if c is None:
                registrar_exclusao('etapa6_validacao_visual', nome, 'arquivo de rótulos não encontrado')
            else:
                _r.append(ler_csv(c).assign(conjunto=conj))
        rots = pd.concat(_r, ignore_index=True)
        pts = rots.merge(coords[['municipio', 'ponto_id', 'lat', 'lon']], on=['municipio', 'ponto_id'], how='left')
        for _, r in pts[pts['lat'].isna()].iterrows():
            registrar_exclusao('etapa6_validacao_visual', f'{r["conjunto"]}:{r["municipio"]}:{r["ponto_id"]}', 'sem coordenada')
        ok = pts.dropna(subset=['lat', 'lon']).reset_index(drop=True)
        if GEE_OK and 'IMG_COB_ASSET' in globals():
            # classe no asset (30 m, projeção nativa)
            fc = ee.FeatureCollection([ee.Feature(ee.Geometry.Point([float(r.lon), float(r.lat)]), {'k': int(i)})
                                       for i, r in ok.iterrows()])
            img24 = IMG_COB_ASSET.select(BANDA_COB[2024]).unmask(0)
            amostras = img24.sampleRegions(collection=fc, properties=['k'], scale=30,
                                           projection=IMG_COB_ASSET.select(BANDA_COB[2024]).projection()).getInfo()
            cls = {f['properties']['k']: int(f['properties'][BANDA_COB[2024]]) for f in amostras['features']}
            registrar_decisao('etapa6_amostragem', 'Classe de Cobertura 2024 no ponto: amostrada no asset (30 m).')
        else:
            # sem Earth Engine: lê a Cobertura 2024 já baixada (grade de 20 m do dNBR) no pixel do ponto
            cls = {}
            for i, r in ok.iterrows():
                with item_seguro('etapa6_amostra_local', f'{r["municipio"]}:{r["ponto_id"]}'):
                    with rasterio.open(arq_cob(r['municipio'], 'original')) as src_:
                        x, y = pyproj.Transformer.from_crs('EPSG:4326', src_.crs, always_xy=True).transform(r.lon, r.lat)
                        cls[i] = int(next(src_.sample([(x, y)], indexes=2))[0])
            registrar_decisao('etapa6_amostragem', 'Earth Engine indisponível: classe lida da Cobertura 2024 baixada '
                                                   '(grade de 20 m do dNBR, vizinho mais próximo).')
        ok['classe_codigo_2024'] = ok.index.map(cls)
        ok['classe_nome'] = ok['classe_codigo_2024'].map(COD2NOME)
        ok['grupo'] = ok['classe_codigo_2024'].map(COD2GRUPO)
        ok['marcacao_d8'] = D8_STATUS.split(':')[0]
        ok.to_csv(ARQ_PTS, index=False)
    PTS = pd.read_csv(ARQ_PTS)

    def testar_contingencia(tab, semente=SEMENTE):
        tab = tab.loc[tab.sum(axis=1) > 0, tab.sum(axis=0) > 0]
        if tab.shape[0] < 2 or tab.shape[1] < 2:
            return {'teste': 'não aplicável (tabela degenerada)', 'n': int(tab.values.sum())}
        chi2, p, gl, esp = stats.chi2_contingency(tab.values, correction=False)
        cochran_ok = (esp >= 1).all() and (esp < 5).mean() <= 0.2
        if cochran_ok:
            return {'teste': 'qui-quadrado de Pearson', 'estatistica': chi2, 'gl': int(gl), 'p': p,
                    'n': int(tab.values.sum()), 'pct_esperadas_menor_5': float((esp < 5).mean() * 100)}
        linhas_rot = np.repeat(np.arange(tab.shape[0]), tab.sum(axis=1).values)
        colunas = np.concatenate([np.repeat(np.arange(tab.shape[1]), tab.iloc[i].values) for i in range(tab.shape[0])])
        rng = np.random.default_rng(semente)
        def _chi(lr, cc):
            t = np.zeros(tab.shape); np.add.at(t, (lr, cc), 1)
            return ((t - esp) ** 2 / esp).sum()
        obs = _chi(linhas_rot, colunas)
        maiores = sum(_chi(rng.permutation(linhas_rot), colunas) >= obs - 1e-12 for _ in range(N_MONTE_CARLO_QUI2))
        return {'teste': f'Monte Carlo da estatística qui-quadrado ({N_MONTE_CARLO_QUI2} permutações; Cochran não atendido)',
                'estatistica': obs, 'gl': int(gl), 'p': (maiores + 1) / (N_MONTE_CARLO_QUI2 + 1),
                'n': int(tab.values.sum()), 'pct_esperadas_menor_5': float((esp < 5).mean() * 100)}

    CONT, TESTES = [], {}
    for conj, sub in PTS.groupby('conjunto'):
        tab = pd.crosstab(sub['classe'], sub['grupo'])
        TESTES[conj] = testar_contingencia(tab)
        longo = tab.stack().rename('n').reset_index()
        longo['pct_na_linha'] = 100 * longo['n'] / longo.groupby('classe')['n'].transform('sum')
        longo.insert(0, 'conjunto', conj)
        longo['marcacao_d8'] = D8_STATUS.split(':')[0]
        CONT.append(longo)
    pd.concat(CONT, ignore_index=True).rename(columns={'classe': 'rotulo_visual'}).to_csv(
        OUT / 'contingencia_validacao_visual.csv', index=False)
    (SUB['06_validacao_visual'] / 'testes_contingencia.json').write_text(
        json.dumps(TESTES, indent=2, ensure_ascii=False, default=float), encoding='utf-8')
    print(json.dumps(TESTES, indent=2, ensure_ascii=False, default=float))

# %% [markdown]
# ## 7. Checagens (Etapa 5 do pedido original)
# 1. Soma das áreas por classe = área da zona (tolerância < 0,5%).
# 2. Pixels sem classe (0/no-data) por zona; dNBR inválido e MapBiomas sem dado dentro do município.
# 3. Reprodução das áreas da Tarefa 3 (dNBR ≥ 0,27 e MapBiomas agosto, raster inteiro, área nominal) e efeito do
#    recorte municipal (relevante em Pitangueiras).
# 4. Datas D5 confirmadas, reprodução D6, validação D4 e lista de exclusões por etapa.

# %%
with etapa_segura('7. Checagens (Etapa 5 do pedido original)'):
    CHK = {}
    s = TZ[TZ['area_zona_km2'] > 0].groupby(['label', 'versao_dnbr', 'cenario', 'zona']).agg(
        soma=('area_km2', 'sum'), area_zona=('area_zona_km2', 'first'))
    s['dif_rel'] = (s['soma'] - s['area_zona']).abs() / s['area_zona']
    CHK['soma_classes_max_dif_rel_pct'] = float(100 * s['dif_rel'].max())
    CHK['soma_classes_ok'] = bool((s['dif_rel'] < 0.005).all())
    s.reset_index().to_csv(SUB['07_checagens'] / 'soma_classes_vs_area_zona.csv', index=False)

    sem = TZ[TZ['classe_codigo'] == 0].groupby(['cenario', 'zona'])[['n_pixels', 'area_km2']].sum().reset_index()
    sem.to_csv(SUB['07_checagens'] / 'pixels_sem_classe_por_zona.csv', index=False)
    CHK['area_sem_classe_km2_principal'] = float(sem.loc[sem['cenario'] == 'principal', 'area_km2'].sum())

    rep = TM[TM['versao_dnbr'] == 'original'].merge(MUN[['label', 'area_dnbr_km2', 'area_mapbiomas_km2']], on='label')
    rep['dif_dnbr_km2'] = rep['area_dnbr027_raster_inteiro_nominal_km2'] - rep['area_dnbr_km2']
    rep['dif_mb_km2'] = rep['area_mb_agosto_raster_inteiro_nominal_km2'] - rep['area_mapbiomas_km2']
    rep['efeito_recorte_dnbr_km2'] = rep['area_dnbr027_no_municipio_km2'] - rep['area_dnbr027_raster_inteiro_nominal_km2']
    rep.to_csv(SUB['07_checagens'] / 'reproducao_areas_tarefa3_e_recorte.csv', index=False)
    CHK['n_dnbr_reproduz_tarefa3_0_01km2'] = int((rep['dif_dnbr_km2'].abs() <= 0.01).sum())
    CHK['n_mb_reproduz_tarefa3_0_01km2'] = int((rep['dif_mb_km2'].abs() <= 0.01).sum())
    CHK['n_municipios_checados'] = len(rep)
    _p = rep[rep['label'] == 'Pitangueiras']
    if len(_p):
        CHK['pitangueiras_dnbr027_raster_inteiro_km2'] = float(_p['area_dnbr027_raster_inteiro_nominal_km2'].iloc[0])
        CHK['pitangueiras_dnbr027_recortado_km2'] = float(_p['area_dnbr027_no_municipio_km2'].iloc[0])
    CHK['px_dnbr_invalido_no_municipio_total'] = int(TM['px_dnbr_invalido_no_municipio'].sum())
    CHK['px_mb_agosto_nan_lido_como_nao_queimado_total'] = int(TM['px_mb_agosto_nan_no_municipio_lido_como_nao_queimado'].sum())
    if 'datas_confirmadas' in DATAS:
        CHK['d5_datas_confirmadas'] = f'{int(DATAS["datas_confirmadas"].sum())}/{len(DATAS)}'
    CHK['exclusoes'] = pd.read_csv(ARQ_EXCL).to_dict('records') if ARQ_EXCL.exists() else []
    (SUB['07_checagens'] / 'checagens_resumo.json').write_text(json.dumps(CHK, indent=2, ensure_ascii=False, default=str),
                                                               encoding='utf-8')
    print(json.dumps({k: v for k, v in CHK.items() if k != 'exclusoes'}, indent=2, ensure_ascii=False, default=str))
    print(f'exclusões registradas: {len(CHK["exclusoes"])}')

# %% [markdown]
# ## 8. Figuras (PNG, 300 dpi, fonte Inter, texto em preto)
# Paleta categorical validada (ordem fixa de 8 matizes, checagem de daltonismo aprovada); o 9º grupo
# (Mosaico de usos) e "Sem classe" ficam em cinzas neutros. Toda identidade de cor tem rótulo/legenda.
# - **F1** barras 100% empilhadas: composição agregada (soma das áreas dos municípios) de Z1, Z2, Z3 e B.
# - **F2** razão de enriquecimento (mediana entre municípios) por grupo, com IC 95%, um painel por zona.
# - **F3** mapa-exemplo de Pitangueiras: Z1/Z2/Z3 sobre a Cobertura 2024 (dNBR original recortado, meses D5).

# %%
with etapa_segura('8. Figuras (PNG, 300 dpi, fonte Inter, texto em preto)'):
    import matplotlib.pyplot as plt
    import matplotlib.ticker
    from matplotlib import font_manager
    from matplotlib.patches import Patch
    from matplotlib.colors import to_rgb

    CORES_GRUPO = {'Água': '#257de0', 'Cana-de-açúcar': '#f47230', 'Silvicultura': '#00b894', 'Pastagem': '#f2a600',
                   'Outras lavouras temporárias': '#ee7fac', 'Vegetação nativa': '#008a17', 'Lavouras perenes': '#6a4ce2',
                   'Área não vegetada/urbana': '#ec4647', 'Mosaico de usos': '#9a9a9a', 'Não mapeado': '#5c5c5c',
                   'Sem classe': '#d9d9d9'}
    TINTA, GRADE_COR, EIXO_COR = '#000000', '#e7e7e7', '#c2c2c2'

    def configurar_fonte_inter():
        destino = SUB['08_figuras'] / '_fonte' / 'Inter.ttf'
        destino.parent.mkdir(exist_ok=True)
        if not destino.exists():
            import urllib.request
            try:
                urllib.request.urlretrieve('https://raw.githubusercontent.com/google/fonts/main/ofl/inter/Inter%5Bopsz%2Cwght%5D.ttf',
                                           destino)
            except Exception as e:
                print('[fonte] não consegui baixar a Inter:', e)
        if destino.exists():
            font_manager.fontManager.addfont(str(destino))
            nome = font_manager.FontProperties(fname=str(destino)).get_name()
            plt.rcParams['font.family'] = nome
            return nome
        registrar_decisao('fonte', 'Inter indisponível no ambiente; figuras geradas com DejaVu Sans (ver Limitações).')
        return 'DejaVu Sans'

    FONTE = configurar_fonte_inter()
    plt.rcParams.update({'text.color': TINTA, 'axes.labelcolor': TINTA, 'xtick.color': TINTA, 'ytick.color': TINTA,
                         'axes.edgecolor': EIXO_COR, 'axes.titlecolor': TINTA, 'savefig.dpi': 300, 'figure.dpi': 110,
                         'axes.spines.top': False, 'axes.spines.right': False, 'font.size': 9})

    def _cor_texto(hexcor):
        return TINTA

    # ---- F1 ----
    with etapa_segura('8. Figura F1'):
        sel = selecionar(TZ, 'principal').dropna(subset=['grupo'])
        agg = sel[sel['zona'].isin(['Z1', 'Z2', 'Z3', 'B'])].groupby(['zona', 'grupo'])['area_km2'].sum().unstack(fill_value=0)
        agg = agg.reindex(index=['Z1', 'Z2', 'Z3', 'B'], columns=[g for g in ORDEM_GRUPOS if g in agg.columns], fill_value=0)
        comp = agg.div(agg.sum(axis=1), axis=0) * 100
        comp.to_csv(SUB['08_figuras'] / 'F1_dados_composicao_agregada.csv')
        rot_z = {'Z1': 'Z1 · dNBR e MapBiomas', 'Z2': 'Z2 · só dNBR', 'Z3': 'Z3 · só MapBiomas', 'B': 'B · município inteiro'}
        fig, ax = plt.subplots(figsize=(7.5, 3.6))
        for i, z in enumerate(comp.index[::-1]):
            esq = 0
            for g in comp.columns:
                v = comp.loc[z, g]
                if v <= 0:
                    continue
                ax.barh(i, v, left=esq, color=CORES_GRUPO[g], edgecolor='white', linewidth=1.2, height=0.62)
                if v >= 4:
                    ax.text(esq + v / 2, i, f'{v:.0f}%', ha='center', va='center', fontsize=7.5, color=TINTA)
                esq += v
        ax.set_yticks(range(len(comp)), [rot_z[z] for z in comp.index[::-1]])
        ax.set_xlim(0, 100); ax.set_xlabel('% da área da zona')
        ax.xaxis.grid(True, color=GRADE_COR, linewidth=0.6); ax.set_axisbelow(True)
        n_m = sel['label'].nunique()
        ax.set_title(f'Composição da Cobertura 2024 por zona de concordância (agregado de {n_m} municípios)', loc='left',
                     fontsize=10, fontweight='bold')
        ax.legend(handles=[Patch(color=CORES_GRUPO[g], label=g) for g in comp.columns], ncol=4, fontsize=7, frameon=False,
                  loc='upper center', bbox_to_anchor=(0.45, -0.2))
        fig.tight_layout()
        fig.savefig(SUB['08_figuras'] / 'F1_composicao_zonas_barras_100.png', dpi=300, bbox_inches='tight')
        plt.close(fig)

    # ---- F2 ----
    with etapa_segura('8. Figura F2'):
        pr = RESUMO[(RESUMO['cenario'] == 'principal') & RESUMO['zona'].isin(['Z1', 'Z2', 'Z3', 'Z4'])
                    & (RESUMO['grupo'] != 'Sem classe')]
        zonas_f2 = [z for z in ['Z1', 'Z2', 'Z3', 'Z4'] if z in set(pr['zona'])]
        grupos_f2 = [g for g in ORDEM_GRUPOS if g in set(pr['grupo'])]
        fig, axs = plt.subplots(1, len(zonas_f2), figsize=(2.3 * len(zonas_f2) + 1.6, 3.8), sharey=True)
        axs = np.atleast_1d(axs)
        for ax, z in zip(axs, zonas_f2):
            d = pr[pr['zona'] == z].set_index('grupo').reindex(grupos_f2)
            y = np.arange(len(grupos_f2))[::-1]
            okm = d['mediana_razao'].notna() & (d['mediana_razao'] > 0)
            lo = (d['mediana_razao'] - d['ic95_razao_inf']).clip(lower=0)
            hi = (d['ic95_razao_sup'] - d['mediana_razao']).clip(lower=0)
            ax.errorbar(d.loc[okm, 'mediana_razao'], y[okm.values], xerr=[lo[okm], hi[okm]], fmt='o', ms=4.5,
                        color='#191919', ecolor='#191919', elinewidth=1, capsize=2)
            ax.axvline(1, color=EIXO_COR, linewidth=1, zorder=0)
            ax.set_xscale('log')
            _xmin = np.nanmin(np.r_[d['ic95_razao_inf'].where(d['ic95_razao_inf'] > 0), d['mediana_razao'].where(d['mediana_razao'] > 0)])
            ax.xaxis.set_major_locator(matplotlib.ticker.FixedLocator(
                [0.01, 0.1, 1, 10] if np.isfinite(_xmin) and _xmin < 0.2 else [0.25, 0.5, 1, 2, 4, 8]))
            ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f'{v:g}'.replace('.', ',')))
            ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
            ax.set_title(f'{z}  (n = {int(d["n_municipios"].max()) if d["n_municipios"].notna().any() else 0})',
                         fontsize=9, loc='left')
            ax.xaxis.grid(True, which='major', color=GRADE_COR, linewidth=0.6); ax.set_axisbelow(True)
        axs[0].set_yticks(np.arange(len(grupos_f2))[::-1], grupos_f2)
        fig.supxlabel('Razão de enriquecimento (% na zona ÷ % no município), escala log; linha = 1', fontsize=8)
        fig.suptitle('Enriquecimento por grupo de Cobertura: mediana entre municípios e IC 95% (bootstrap)',
                     x=0.01, ha='left', fontsize=10, fontweight='bold')
        fig.tight_layout()
        fig.savefig(SUB['08_figuras'] / 'F2_enriquecimento_ic95.png', dpi=300, bbox_inches='tight')
        plt.close(fig)

    # ---- F3 ----
    def mapa_pitangueiras(versao='original'):
        dn, val, perfil = ler_dnbr(caminho_dnbr('Pitangueiras', versao))
        mun = mascara_poligono(geom_mun('Pitangueiras'), perfil)
        cv = ler_banda(arq_cob('Pitangueiras', versao), 2)
        mb = np.isin(ler_banda(arq_fogo('Pitangueiras', versao)), MESES_D5['Pitangueiras'])
        d = (dn >= LIMIAR_DNBR) & val
        dom = mun & val
        rgb = np.ones(cv.shape + (3,))
        for cod, g in COD2GRUPO.items():
            if isinstance(g, str) and g in CORES_GRUPO:
                c = np.array(to_rgb(CORES_GRUPO[g]))
                rgb[(cv == cod) & mun] = 0.45 * c + 0.55        # tom claro da cor do grupo (fundo)
        cores_z = {'Z1 · dNBR e MapBiomas': '#000000', 'Z2 · só dNBR': '#0f4a96', 'Z3 · só MapBiomas': '#a8201a'}
        for (nome, cor), m in zip(cores_z.items(), [d & mb & dom, d & ~mb & dom, ~d & mb & dom]):
            rgb[m] = to_rgb(cor)
        rgb[~mun] = 1.0
        linhas, colunas = np.where(mun)
        r0, r1, c0, c1 = linhas.min(), linhas.max() + 1, colunas.min(), colunas.max() + 1
        t = perfil['transform']
        _geo = rasterio.crs.CRS.from_user_input(perfil['crs']).is_geographic
        _k = 1 if _geo else 1000
        ext = [(t.c + c0 * t.a) / _k, (t.c + c1 * t.a) / _k, (t.f + r1 * t.e) / _k, (t.f + r0 * t.e) / _k]
        fig, ax = plt.subplots(figsize=(7.5, 6.2))
        ax.imshow(rgb[r0:r1, c0:c1], extent=ext, interpolation='nearest')
        contorno = gpd.GeoSeries([geom_mun('Pitangueiras')], crs='EPSG:4326').to_crs(perfil['crs']).boundary
        for geom in getattr(contorno.iloc[0], 'geoms', [contorno.iloc[0]]):
            x, y = geom.xy
            ax.plot(np.array(x) / _k, np.array(y) / _k, color='#191919', linewidth=0.8)
        ax.set_xlabel('Longitude (°)' if _geo else f'E (km, {perfil["crs"].to_string()})')
        ax.set_ylabel('Latitude (°)' if _geo else 'N (km)')
        grupos_presentes = [g for g in ORDEM_GRUPOS if g in {COD2GRUPO.get(int(c)) for c in np.unique(cv[mun])}]
        leg1 = ax.legend(handles=[Patch(color=c, label=n) for n, c in cores_z.items()], title='Zonas', fontsize=7,
                         title_fontsize=8, frameon=False, loc='upper left', bbox_to_anchor=(1.01, 1))
        ax.add_artist(leg1)
        ax.legend(handles=[Patch(color=0.45 * np.array(to_rgb(CORES_GRUPO[g])) + 0.55, label=g) for g in grupos_presentes],
                  title='Cobertura 2024', fontsize=7, title_fontsize=8, frameon=False, loc='upper left',
                  bbox_to_anchor=(1.01, 0.62))
        ax.set_title(f'Pitangueiras: zonas de concordância sobre a Cobertura 2024 (dNBR {versao}, '
                     f'MapBiomas meses {MESES_D5["Pitangueiras"]})', loc='left', fontsize=9.5, fontweight='bold')
        fig.tight_layout()
        fig.savefig(SUB['08_figuras'] / f'F3_mapa_pitangueiras_{versao}.png', dpi=300, bbox_inches='tight')
        plt.close(fig)

    with etapa_segura('8. Figura F3 (dNBR original)'):
        mapa_pitangueiras('original')
    with etapa_segura('8. Figura F3 (dNBR padrão, D7)'):
        if caminho_dnbr('Pitangueiras', 'padrao') and arq_cob('Pitangueiras', 'padrao').exists():
            mapa_pitangueiras('padrao')

    print('[8] figuras em', SUB['08_figuras'])

# %% [markdown]
# ## 9. RELATORIO.md (gerado a partir das saídas em disco)
# Seções: Etapa 0 (achados da auditoria), Decisões, Resultados (só números e descrição, sem interpretação causal),
# Checagens, Limitações e lista de arquivos gerados.

# %%
with etapa_segura('9. RELATORIO.md (gerado a partir das saídas em disco)'):
    def md_tabela(df, casas=3):
        df = df.copy()
        for c in df.columns:
            if pd.api.types.is_float_dtype(df[c]):
                df[c] = df[c].map(lambda v: '' if pd.isna(v) else f'{v:.{casas}f}'.replace('.', ','))
        cab = '| ' + ' | '.join(map(str, df.columns)) + ' |\n|' + '---|' * len(df.columns) + '\n'
        return cab + '\n'.join('| ' + ' | '.join(map(str, r)) + ' |' for r in df.astype(str).values) + '\n'

    def secao(titulo, fn):
        """Monta uma seção do relatório; se faltar algum insumo (etapa não executada), a seção diz isso e o resto segue."""
        try:
            return f'### {titulo}\n' + fn()
        except Exception as e:
            return f'### {titulo}\n_Não disponível nesta execução ({type(e).__name__}: {str(e)[:200]}). Ver tabela de status._\n'

    def _ler(caminho):
        return pd.read_csv(caminho) if Path(caminho).exists() else None

    DEC_DIN = json.loads(ARQ_DEC.read_text(encoding='utf-8')) if ARQ_DEC.exists() else {}
    R = []
    R.append('# Estratificação da concordância dNBR × MapBiomas Fogo pela Cobertura (Col. 10.1)\n')
    R.append(f'Gerado automaticamente em {dt.datetime.now():%d/%m/%Y %H:%M} pelo notebook `estratificacao_cobertura.ipynb`. '
             f'Versões: `00_config/versoes.json`. Insumos (caminho e data de cada arquivo usado): `00_config/insumos_usados.csv`.\n')
    _st = pd.DataFrame.from_dict(STATUS, orient='index').rename_axis('etapa').reset_index() if STATUS else pd.DataFrame()
    _n_ok = int((_st['status'] == 'ok').sum()) if len(_st) else 0
    R.append(f'## Status desta execução\n{_n_ok} de {len(_st)} etapas concluídas. '
             'Etapas "não executadas" não geraram números (nada foi preenchido no lugar); o motivo está ao lado e o '
             'detalhe técnico em `07_checagens/erros.log`.\n\n'
             + (md_tabela(_st[['etapa', 'status', 'detalhe']], 1) if len(_st) else 'Sem registro de etapas.\n'))
    _avisos_todos = {**{k.replace('AVISO_', ''): v for k, v in DEC_DIN.items() if k.startswith('AVISO_')}, **AVISOS}
    R.append('**Avisos (checagens que não passaram; os resultados afetados estão marcados):**\n'
             + (''.join(f'- `{k}`: {v}\n' for k, v in _avisos_todos.items()) if _avisos_todos else '- Nenhum.\n'))
    R.append('## Etapa 0 — achados da auditoria\n')
    R.append('Relatório completo: `ETAPA0_AUDITORIA.md` (repositório). Resumo:\n'
             '- **Limiar dNBR da Tabela Final = 0,27.** Área dNBR bate 63/63 com `tarefa3_*_limiar027` + `_fase4_rodada6`; '
             'conferido também pixel a pixel em Trabiju (10,770 km²).\n'
             '- **Recall** = |MapBiomas ∩ polígono do cluster| / |MapBiomas| (52/52). IoU, CompMB e Área ST-DBSCAN '
             'vêm da mesma Tarefa 3 (52/52).\n'
             '- **p-valor da Tabela** = permutação do IoU **cluster × dNBR** (999 permutações, grade de 100 m), não do IoU '
             'cluster × MapBiomas exibido ao lado. Motivou o D4.\n'
             '- Janelas: MapBiomas e clusters em agosto/2024; dNBR = julho × setembro/2024. Os 11 negativos tinham 3 '
             'rotulagens diferentes (unificadas pelo D3).\n'
             '- MapBiomas Fogo Col. 4 agosto/2024 (rasters binários por município, reamostrados para a grade do dNBR). '
             'Cobertura 10.1: o projeto só tinha a estatística tabular. dNBR em 20 m. Pitangueiras: raster antigo, maior '
             'que o município.\n')
    R.append('## Decisões\n')
    R.append('**Aprovadas pelo pesquisador:**\n'
             '- **D1** Limiar oficial dNBR = 0,27, limite inferior da classe de severidade moderada-baixa (Key & Benson, '
             '2006). O 0,10 não é usado em nada; por isso não há sensibilidade com 0,10.\n'
             '- **D2** Grade = 20 m nativa de cada dNBR; tudo é reamostrado para a grade/transform de cada raster dNBR '
             '(vizinho mais próximo para categóricos).\n'
             f'- **D3** Rótulo único dos 11 negativos: "{ROTULO_NEGATIVO}".\n'
             '- **D4** Novo teste de permutação para IoU cluster × MapBiomas Fogo (agosto/2024) com a função original '
             '(extraída do 08_05 sem alteração de lógica, nº de permutações ou semente); critério recalculado: Positivo = '
             'Recall_MB ≥ 50% ou p_MB < 0,05, em tabela nova, lado a lado com o antigo.\n'
             '- **D5** Z1–Z3: principal = meses do MapBiomas Fogo entre as datas reais das imagens pré e pós de cada '
             'município; agosto isolado = sensibilidade. Z4 usa agosto.\n'
             '- **D6** Polígono do cluster = buffer de 3 km sobre os focos (dissolvido), reproduzindo a Área ST-DBSCAN '
             'nos 52 com erro ≤ 1% antes de qualquer análise; sensibilidade de Recall e IoU com 1, 2 e 3 km.\n'
             '- **D7** Pitangueiras: dNBR no formato padrão (recortado, mesmos parâmetros e datas) como versão paralela.\n'
             '- **D8** Validação visual da rodada 1: verificar o limiar de dNBR dos polígonos; se não for 0,27, marcar.\n'
             '- Validação visual: conjunto inicial = 92 pontos (18 municípios); complementar = 98 pontos reclassificados.\n')
    R.append('**Tomadas na implementação:**\n'
             '- CRS: a grade fica nativa (UTM SIRGAS 2000 de cada dNBR, D2), em vez de reprojetar tudo para ESRI:102033. '
             'A área em km² é corrigida para área igual por um fator por município = área(ESRI:102033)/área(UTM) do '
             'polígono municipal. Proporções não mudam.\n'
             '- Cobertura e Fogo mensal baixados direto na grade de cada dNBR (`computePixels`, reamostragem padrão do '
             'Earth Engine = vizinho mais próximo).\n'
             '- D5: mês entra se tiver ao menos um dia em [última data pré, primeira data pós]. As datas vêm de uma réplica '
             'da seleção de cenas do 08_11, conferida pela média do dNBR no município (tolerância 0,005).\n'
             '- D7: no resumo geral, Pitangueiras entra com o dNBR antigo **recortado** no município (insumo da Tabela); '
             'a versão padrão gera um resumo paralelo e uma tabela de diferenças.\n'
             '- Domínio de Z1–Z3: município ∩ dNBR válido. B = município inteiro. No `MapBiomasFogo_bruto_*_ago2024.tif`, '
             'NaN = não queimado (o raster só tem 0/1 numa pequena área; a Tarefa 3 conta só o valor 1).\n'
             '- Estatística: entram só municípios com a zona não vazia. Razão de enriquecimento só onde % em B > 0. '
             'IC 95% por percentis do bootstrap. Coluna extra de FDR (Benjamini–Hochberg) por cenário; o p bruto é o '
             'principal.\n'
             '- Grupos pela legenda oficial, por nome de classe. "Afloramento rochoso", "Apicum" e "Outras formações não '
             'florestais" foram para Vegetação nativa (formações naturais não florestais). "Não observado" e código 0 = '
             'Sem classe.\n'
             '- Etapa 4: Monte Carlo da estatística qui-quadrado quando a regra de Cochran falha (o SciPy não tem exato de '
             'Fisher r×c).\n')
    if DEC_DIN:
        R.append('**Registradas durante a execução:**\n' + ''.join(f'- `{k}`: {v}\n' for k, v in DEC_DIN.items()
                                                                 if not k.startswith('AVISO_')))

    R.append('\n## Resultados\n')
    R.append(secao('Amostra', lambda: f'- Municípios: {len(MUN)} (com agrupamento em agosto/2024: {int(MUN["tem_cluster"].sum())}; '
                    f'"{ROTULO_NEGATIVO}": {int((~MUN["tem_cluster"]).sum())}).\n'
                    f'- Municípios na tabela de zonas: {pd.read_csv(OUT / "tabela_zonas_por_municipio.csv", usecols=["label"])["label"].nunique()}.\n'))

    def _s_d6():
        D6T = pd.read_csv(ARQ_D6)
        cols = [c for c in D6T.columns if c.startswith('desvio_rel__')]
        return md_tabela(pd.DataFrame({'variante': [c.replace('desvio_rel__', '') for c in cols],
                                       'municipios_dentro_de_1pct': [int((D6T[c] <= TOL_AREA_D6).sum()) for c in cols],
                                       'pior_desvio_pct': [100 * D6T[c].max() for c in cols]}), 2)
    R.append(secao('D6 — reprodução da Área ST-DBSCAN', _s_d6))
    R.append(secao('D6 — sensibilidade de Recall e IoU ao raio do buffer (mediana entre municípios)',
                   lambda: md_tabela(pd.read_csv(ARQ_SENS).groupby('buffer_km')[['recall_pct', 'iou']].median().reset_index(), 3)))

    def _s_d4():
        VD4, CRITR = pd.read_csv(ARQ_VAL_D4), pd.read_csv(ARQ_CRIT)
        _v = lambda col: CRITR[col].astype(str) == 'True'
        mud = CRITR[_v('mudou')]
        return (f'- Validação (o procedimento original reproduz os p cluster × dNBR da tarefa2, mesma ordem e semente): '
                f'{int((VD4["dif"].abs() <= 1e-9).sum())}/{len(VD4)} idênticos; maior diferença {VD4["dif"].abs().max():.4f}.\n'
                f'- Positivos: critério antigo {int(_v("positivo_criterio_antigo").sum())}/63; critério recalculado '
                f'{int(_v("positivo_criterio_recalculado").sum())}/63; mudaram {len(mud)}; '
                f'p_MB não calculado em {int((_v("tem_cluster") & ~_v("p_mb_calculado")).sum())}.\n'
                f'- p_MB < 0,05 em {int((CRITR["p_cluster_x_mapbiomas"] < 0.05).sum())} de '
                f'{int(CRITR["p_cluster_x_mapbiomas"].notna().sum())} municípios com cluster.\n'
                + (md_tabela(mud[['label', 'recall_mb_pct', 'p_cluster_x_dnbr_tabela', 'p_cluster_x_mapbiomas',
                                  'positivo_criterio_antigo', 'positivo_criterio_recalculado']], 3) if len(mud) else '')
                + 'Tabela completa: `criterio_recalculado_lado_a_lado.csv`.\n')
    R.append(secao('D4 — permutação cluster × MapBiomas Fogo', _s_d4))
    R.append(secao('Composição agregada (F1, cenário principal, % da área da zona)',
                   lambda: md_tabela(pd.read_csv(SUB['08_figuras'] / 'F1_dados_composicao_agregada.csv').round(2), 2)))

    def _s_enr():
        RES = pd.read_csv(OUT / 'resumo_enriquecimento.csv')
        t = RES[(RES['cenario'] == 'principal') & RES['zona'].isin(['Z1', 'Z2', 'Z3', 'Z4'])][
            ['zona', 'grupo', 'n_municipios', 'n_efetivo_wilcoxon', 'mediana_pct_zona', 'mediana_pct_B', 'mediana_razao',
             'ic95_razao_inf', 'ic95_razao_sup', 'p_wilcoxon', 'p_fdr_bh']]
        return md_tabela(t, 3) + 'Cruzamentos Z4∩Z1/Z2/Z3 e os cenários de sensibilidade estão em `resumo_enriquecimento.csv`.\n'
    R.append(secao('Enriquecimento por grupo e zona (cenário principal)', _s_enr))
    R.append(secao('Sensibilidade (mediana da razão de enriquecimento por cenário)', lambda: md_tabela(
        pd.read_csv(OUT / 'resumo_enriquecimento.csv').query("zona in ['Z1', 'Z2', 'Z3']")
        .pivot_table(index=['zona', 'grupo'], columns='cenario', values='mediana_razao').reset_index(), 3)))
    R.append(secao('IoU dNBR × MapBiomas dentro e fora de Cana',
                   lambda: md_tabela(pd.read_csv(SUB['05_zonas'] / 'resumo_iou_dentro_fora_cana.csv'), 4)))

    def _s_d7():
        d7 = pd.read_csv(SUB['05_zonas'] / 'd7_pitangueiras_original_vs_padrao.csv')
        d7p = d7[(d7['cenario'] == 'principal') & d7['zona'].isin(['B', 'Z1', 'Z2', 'Z3', 'Z4'])]
        rp = pd.read_csv(SUB['05_zonas'] / 'd7_resumo_enriquecimento_pitangueiras_padrao.csv')
        ro = pd.read_csv(OUT / 'resumo_enriquecimento.csv').query("cenario == 'principal'")
        ef = rp.merge(ro, on=['grupo', 'zona'], suffixes=('_padrao', '_original'))
        return (md_tabela(d7p[['zona', 'grupo', 'area_zona_km2__original', 'area_zona_km2__padrao', 'pct__original',
                               'pct__padrao', 'dif_pct_pp']], 2)
                + f'Maior mudança na mediana da razão de enriquecimento do conjunto ao trocar a versão: '
                  f'{(ef["mediana_razao_padrao"] - ef["mediana_razao_original"]).abs().max():.4f}.\n')
    R.append(secao('D7 — Pitangueiras, dNBR antigo recortado × padrão (cenário principal)', _s_d7))

    def _s_vis():
        CONTR = pd.read_csv(OUT / 'contingencia_validacao_visual.csv')
        TT = json.loads((SUB['06_validacao_visual'] / 'testes_contingencia.json').read_text(encoding='utf-8'))
        return (f'**Marcação D8:** {D8_STATUS}\n\n'
                + md_tabela(CONTR[['conjunto', 'rotulo_visual', 'grupo', 'n', 'pct_na_linha']], 1)
                + ''.join(f'- {k}: {v.get("teste")}; n = {v.get("n")}; p = {float(v.get("p", float("nan"))):.4f}\n'
                          for k, v in TT.items())
                + 'Rótulos presentes nos arquivos: agricola, fogo_real, inconclusivo, nuvem (não existe "sem relevância").\n')
    R.append(secao('Validação visual × Cobertura 2024', _s_vis))

    R.append('\n## Checagens\n')
    R.append(secao('Resumo das checagens', lambda: ''.join(
        f'- `{k}`: {v}\n' for k, v in json.loads((SUB['07_checagens'] / 'checagens_resumo.json').read_text(encoding='utf-8')).items()
        if k != 'exclusoes')))
    R.append('\n**Municípios excluídos por etapa e motivo:**\n' + (md_tabela(pd.read_csv(ARQ_EXCL), 0) if ARQ_EXCL.exists()
                                                                 else 'Nenhum.\n'))
    R.append('\n## Limitações\n'
             '- O código que gerou IoU/Recall/p na Tabela (08_05/08_04) não foi lido na auditoria (limite do conector); '
             'os itens foram confirmados pelos dados. O D4 usa a função original lida em tempo de execução e validada '
             'pela reprodução dos p antigos.\n'
             '- O polígono de cluster é uma reconstrução (D6); a reprodução da área está na tabela D6. Recall/IoU '
             'recalculados podem diferir da Tabela (desvios em `03_permutacao/sensibilidade_buffer_recall_iou.csv`).\n'
             '- As datas do D5 vêm de uma réplica da seleção de cenas; onde a média do dNBR não confere '
             '(`datas_confirmadas = False`), as datas são aproximadas. O dNBR é um composto de mediana: os meses '
             'escolhidos delimitam, mas não datam, a mudança.\n'
             '- Os 30 municípios originais tiveram o dNBR gerado por notebooks anteriores ao 08_11; a réplica supõe o '
             'mesmo procedimento (conferido pela média).\n'
             '- Cobertura 30 m reamostrada para 20 m (vizinho mais próximo) e Fogo mensal 30 m idem.\n'
             '- Validação visual: as coordenadas vêm dos arquivos de pontos atuais; para o conjunto "ANTIGA reclassificada" '
             'não há como confirmar que os pontos são os mesmos da amostragem antiga.\n'
             '- Resultados descritivos por município (n ≤ 63); sem interpretação causal.\n')
    R.append('\n## Arquivos gerados\n' + ''.join(
        f'- `{p.relative_to(OUT)}`\n' for p in sorted(OUT.rglob('*'))
        if p.is_file() and '_marcadores' not in p.parts and '_fonte' not in p.parts
        and not p.name.endswith('.parcial') and 'por_municipio' not in p.parts))
    R.append(f'- `05_zonas/por_municipio/` ({len(list((SUB["05_zonas"] / "por_municipio").glob("*")))} arquivos por município)\n')
    gravar_insumos()
    (OUT / 'RELATORIO.md').write_text('\n'.join(R), encoding='utf-8')
    print('RELATORIO.md gravado em', OUT / 'RELATORIO.md')

# %% [markdown]
# ## 10. Adendo 4 — análises complementares
# Nada das seções 0–9 é alterado: tudo vai para `adendo4/` e para `adendo4/RELATORIO_ADENDO4.md`.
# - **F2** Polígono do cluster **recortado no município** = versão principal; sem recorte (retângulo do dNBR) só para
#   reproduzir a Tabela. Vale para Recall, IoU e D4.
# - **F3** Buffer de 0,5 km somado à sensibilidade (0,5 / 1 / 2 / 3 km).
# - **F7** MapBiomas Fogo **Coleção 5**, agosto/2024, como referência alternativa.
# - **F8** Limiar dNBR **0,10** nos 30 municípios originais (lado a lado com 0,27 no mesmo subconjunto).
# - **E2** Composição de **Z1∪Z3** (= toda a área MapBiomas dentro do domínio do dNBR).
# - **D4/FDR** p-valores do D4 com e sem recorte e testes de enriquecimento após Benjamini–Hochberg.
# - **F10** Controle fenológico: dNBR jul→set/2023 (mesmo método do 08_11) em vegetação nativa sem fogo no MapBiomas.
# - **Pitangueiras** com dNBR e cluster recortados: tabela própria.
# - **E4** (Decreto SP 68.805/2024): não implementado — a análise pedida não foi especificada (ver relatório).

# %%
with etapa_segura('10.0 Adendo 4: preparação'):
    A4 = OUT / 'adendo4'
    for _s in ['', 'fogo_col5', 'fogo_2023', 'dnbr_2023', 'zonas']:
        (A4 / _s).mkdir(parents=True, exist_ok=True)
    BUFFERS_A4_KM = [0.5, 1, 2, 3]
    # Fonte: toolkit oficial MapBiomas, github.com/mapbiomas/user-toolkit, data/collections-fire.js,
    # 'mapbiomas-brazil' → 'collection-5' → 'monthly_burned' (lido em 27/11/2026). Conferido na 10.4.
    ASSET_FOGO_COL5_MENSAL = 'projects/mapbiomas-public/assets/brazil/fire/collection5/mapbiomas_fire_collection5_monthly_burned_v1'
    CODIGOS_NATIVA = [c for c, g in COD2GRUPO.items() if g == 'Vegetação nativa']
    LABELS_30 = list(MUN.loc[MUN['grupo_amostra'] == '30 originais', 'label'])

    def px_km2(label, perfil):
        """Área do pixel em km² (nominal × fator de área igual; em grade geográfica já vem convertida)."""
        nom = area_pixel_nominal_km2(perfil, geom_mun(label))
        return nom if rasterio.crs.CRS.from_user_input(perfil['crs']).is_geographic else nom * fator_area_igual(geom_mun(label), perfil['crs'])

    def linhas_composicao(label, cenario, zonas, cv, px):
        rows = []
        for z, m in zonas.items():
            n_tot = int(m.sum())
            if n_tot == 0:
                rows.append({'label': label, 'versao_dnbr': 'original', 'cenario': cenario, 'zona': z,
                             'classe_codigo': np.nan, 'classe_nome': '(zona vazia)', 'grupo': None, 'n_pixels': 0,
                             'area_km2': 0.0, 'area_zona_km2': 0.0, 'pct_na_zona': np.nan})
                continue
            cont = np.bincount(cv[m].ravel(), minlength=256)
            for cod in np.nonzero(cont)[0]:
                rows.append({'label': label, 'versao_dnbr': 'original', 'cenario': cenario, 'zona': z,
                             'classe_codigo': int(cod), 'classe_nome': COD2NOME.get(int(cod)),
                             'grupo': COD2GRUPO.get(int(cod)), 'n_pixels': int(cont[cod]), 'area_km2': cont[cod] * px,
                             'area_zona_km2': n_tot * px, 'pct_na_zona': 100 * cont[cod] / n_tot})
        return rows

    def bh_contagem(p):
        q = fdr_bh(p)
        return int(np.sum(np.asarray(p, float) < 0.05)), int(np.sum(q < 0.05)), int(np.isfinite(np.asarray(p, float)).sum())

# %% [markdown]
# ### 10.1 F2 + F3 — Recall e IoU cluster × MapBiomas (agosto/2024): recorte no município × sem recorte; 0,5/1/2/3 km
# Mesma fórmula da Tabela (pixels MapBiomas de 20 m com centro no polígono; área vetorial do polígono no CRS UTM da
# reconstrução D6). "sem_recorte" = retângulo do dNBR (a versão que reproduz a Tabela); "recorte_municipio" = principal.

# %%
ARQ_A4_RI = A4 / 'f2_f3_recall_iou_por_municipio.csv'
with etapa_segura('10.1 F2+F3: Recall/IoU com e sem recorte, buffers 0,5–3 km'):
    if not ARQ_A4_RI.exists() or 'a4_recall' in FORCAR:
        linhas = []
        for lab in LABELS_CLUSTER:
            with item_seguro('A4_recall_iou', lab):
                focos, _, _ = carregar_focos_cluster_ago24(lab)
                eps, _ = eps_do_catalogo(lab)
                utm = f'EPSG:{epsg_utm_sirgas2000(geom_mun(lab).centroid.x)}'
                _, _, perfil = ler_dnbr(caminho_dnbr(lab))
                mb, _ = mb_agosto_na_grade(lab, perfil)
                pxn = area_pixel_nominal_km2(perfil, geom_mun(lab))
                a_mb = mb.sum() * pxn
                for versao, rec in [('sem_recorte', 'bbox_dnbr'), ('recorte_municipio', 'municipio')]:
                    for km in BUFFERS_A4_KM:
                        raio = eps * 1000 if km == 3 else km * 1000
                        pol = poligono_cluster(focos, raio, utm, rec, lab)
                        inter = (mb & mascara_poligono(pol, perfil, crs_geom=utm)).sum() * pxn
                        a_pol = pol.area / 1e6
                        linhas.append({'label': lab, 'versao_poligono': versao, 'buffer_km': km, 'area_poligono_km2': a_pol,
                                       'area_mb_km2': a_mb, 'intersecao_km2': inter,
                                       'recall_pct': 100 * inter / a_mb if a_mb > 0.001 else np.nan,
                                       'iou': inter / (a_mb + a_pol - inter) if (a_mb + a_pol - inter) > 0 else np.nan,
                                       'comp_mb_km2': a_pol - inter})
        pd.DataFrame(linhas).to_csv(ARQ_A4_RI, index=False)
    RI = pd.read_csv(ARQ_A4_RI)
    RI_RES = RI.groupby(['versao_poligono', 'buffer_km']).agg(
        n=('label', 'nunique'), recall_mediana_pct=('recall_pct', 'median'), iou_mediana=('iou', 'median'),
        area_poligono_mediana_km2=('area_poligono_km2', 'median')).reset_index()
    RI_RES.to_csv(A4 / 'f2_f3_resumo.csv', index=False)
    print(RI_RES.round(4).to_string(index=False))

# %% [markdown]
# ### 10.2 F2 no D4 — permutação com o cluster recortado no município
# Mesmo procedimento da 3.4 (mesma ordem, semente 42, 999 translações, grade de 100 m). Única diferença: o polígono
# real e cada pseudo-polígono transladado são recortados pelo polígono do município antes de rasterizar. As
# translações sorteadas são as mesmas (o recorte não consome números aleatórios).

# %%
ARQ_A4_D4 = A4 / 'd4_permutacao_cluster_recortado_x_mapbiomas.csv'
with etapa_segura('10.2 F2: D4 com o cluster recortado no município'):
    def permutacao_recortada(label, cache, referencia_bin):
        """= permutacao_original (3.4) + recorte do polígono real e dos pseudo-polígonos pelo município."""
        pontos_xy, eps_km, transform, crs_raster = cache['pontos_xy'], cache['eps_km'], cache['transform'], cache['crs_raster']
        dnbr_bin_coarse, transform_coarse, fator = ld['gerar_grade_coarse'](referencia_bin, transform,
                                                                            ORIG_D4['SCALE_PERMUTACAO_M'])
        shape_coarse = dnbr_bin_coarse.shape
        sub = gdf_sp_wgs84[gdf_sp_wgs84['_nome_norm'] == label.lower().replace('_', ' ')]
        if sub.empty:
            return None
        municipio_geom = sub.to_crs(crs_raster).geometry.iloc[0]
        minx, miny, maxx, maxy = municipio_geom.bounds
        centroide = np.mean(pontos_xy, axis=0)
        mask_real_coarse = ld['rasterizar_poligono'](cache['poligono_cluster'].intersection(municipio_geom),
                                                     shape_coarse, transform_coarse)
        iou_real_coarse = ld['calcular_iou'](mask_real_coarse, dnbr_bin_coarse)
        pseudo_ious = []
        for i in range(ORIG_D4['N_PERMUTACOES']):
            tentativas, ponto_ok = 0, None
            while tentativas < 200:
                rx = np.random.uniform(minx, maxx)
                ry = np.random.uniform(miny, maxy)
                if municipio_geom.contains(shapely.geometry.Point(rx, ry)):
                    ponto_ok = (rx, ry)
                    break
                tentativas += 1
            if ponto_ok is None:
                ponto_ok = tuple(centroide)
            dx, dy = ponto_ok[0] - centroide[0], ponto_ok[1] - centroide[1]
            pseudo = ld['construir_poligono_cluster']([(x + dx, y + dy) for x, y in pontos_xy], eps_km).intersection(municipio_geom)
            pseudo_ious.append(ld['calcular_iou'](ld['rasterizar_poligono'](pseudo, shape_coarse, transform_coarse),
                                                  dnbr_bin_coarse))
        pv = np.array(pseudo_ious, dtype=float)
        pv = pv[~np.isnan(pv)]
        p = float(np.mean(pv >= iou_real_coarse)) if len(pv) and not np.isnan(iou_real_coarse) else np.nan
        return {'iou_real_grade_coarse': iou_real_coarse, 'p_valor': p}

    if not ARQ_A4_D4.exists() or 'a4_d4' in FORCAR:
        linhas = []
        for grupo, arq_t2 in GRUPOS_D4:
            t2 = ler_csv(achar(arq_t2))
            np.random.seed(ORIG_D4['SEMENTE'])
            for lab in t2['municipio']:
                with item_seguro('A4_D4_recorte', lab):
                    if lab not in CACHE_D4:
                        CACHE_D4[lab] = preparar_cidade_d4(lab)
                    c = CACHE_D4[lab]
                    perfil_c = {'height': c['shape'][0], 'width': c['shape'][1], 'transform': c['transform'], 'crs': c['crs_raster']}
                    mb_bin, _ = mb_agosto_na_grade(lab, perfil_c)
                    r = permutacao_recortada(lab, c, mb_bin)
                    linhas.append({'grupo': grupo, 'label': lab, 'p_cluster_recortado_x_mapbiomas': r['p_valor'] if r else np.nan,
                                   'iou_grade_100m': r['iou_real_grade_coarse'] if r else np.nan})
                    print(f"  {lab:28s} p_MB(recorte)={linhas[-1]['p_cluster_recortado_x_mapbiomas']:.4f}")
        pd.DataFrame(linhas).to_csv(ARQ_A4_D4, index=False)

# %% [markdown]
# ### 10.3 D4 e enriquecimento após correção de Benjamini–Hochberg (FDR)

# %%
ARQ_A4_FDR = A4 / 'fdr_resumo.csv'
with etapa_segura('10.3 D4 e enriquecimento após FDR (Benjamini–Hochberg)'):
    lin = []
    if ARQ_D4.exists():
        _p = pd.read_csv(ARQ_D4)['p_cluster_x_mapbiomas']
        a, b, n = bh_contagem(_p)
        lin.append({'teste': 'D4 p cluster × MapBiomas — sem recorte (reproduz a Tabela)', 'n_testes': n, 'p<0,05': a, 'q_BH<0,05': b})
    if ARQ_A4_D4.exists():
        _p = pd.read_csv(ARQ_A4_D4)['p_cluster_recortado_x_mapbiomas']
        a, b, n = bh_contagem(_p)
        lin.append({'teste': 'D4 p cluster × MapBiomas — recortado no município (principal F2)', 'n_testes': n, 'p<0,05': a, 'q_BH<0,05': b})
    _r = pd.read_csv(OUT / 'resumo_enriquecimento.csv')
    for cen, g in _r.groupby('cenario'):
        lin.append({'teste': f'Wilcoxon de enriquecimento — {cen} (todos os grupos × zonas; BH dentro do cenário)',
                    'n_testes': int(g['p_wilcoxon'].notna().sum()), 'p<0,05': int((g['p_wilcoxon'] < 0.05).sum()),
                    'q_BH<0,05': int((g['p_fdr_bh'] < 0.05).sum())})
        g4 = g[g['zona'].isin(['Z1', 'Z2', 'Z3', 'Z4'])]
        lin.append({'teste': f'  idem, só Z1–Z4 — {cen}', 'n_testes': int(g4['p_wilcoxon'].notna().sum()),
                    'p<0,05': int((g4['p_wilcoxon'] < 0.05).sum()), 'q_BH<0,05': int((fdr_bh(g4['p_wilcoxon']) < 0.05).sum())})
    FDR = pd.DataFrame(lin)
    FDR.to_csv(ARQ_A4_FDR, index=False)
    print(FDR.to_string(index=False))

# %% [markdown]
# ### 10.4 F7 (Coleção 5) e F10 (fenologia) — exportações do Earth Engine
# Na grade de cada dNBR original: Fogo **Coleção 5** mensal 2024; Fogo **Coleção 4** mensal **2023**; **dNBR
# jul→set/2023** com a mesma réplica do 08_11 (S2 SR harmonizado, medianas, B8/B12, fallback de nuvem 20→80%, cobertura
# ≥ 50%), só com as datas trocadas para 2023.

# %%
ARQ_A4_D23 = A4 / 'dnbr_2023' / 'datas_dnbr_2023.csv'
with etapa_segura('10.4 F7/F10: exportações do Earth Engine (Col. 5 2024, Fogo 2023, dNBR 2023)'):
    assert GEE_OK, 'Earth Engine indisponível nesta execução (ver seção 0.2); esta etapa depende dele.'
    IMG_FOGO5 = ee.Image(ASSET_FOGO_COL5_MENSAL)
    _b5 = _banda_do_ano(IMG_FOGO5.bandNames().getInfo(), 2024, '')
    _b23 = _banda_do_ano(BANDAS_FOGO_DISP, 2023, '')
    IMG_F5 = IMG_FOGO5.select([_b5], ['mes_2024']).unmask(0).toUint8()
    IMG_F23 = IMG_FOGO_ASSET.select([_b23], ['mes_2023']).unmask(0).toUint8()
    registrar_decisao('A4_assets', f'F7: {ASSET_FOGO_COL5_MENSAL} banda {_b5}; F10: {ASSET_FOGO_COL4_MENSAL} banda {_b23}.')

    def replicar_dnbr_janela(g, pre, pos):
        """= replicar_dnbr (4.3) com as janelas pré/pós como parâmetro."""
        for lim in NIVEIS_NUVEM_FALLBACK:
            antes = S2.filterBounds(g).filterDate(*pre).filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', lim))
            depois = S2.filterBounds(g).filterDate(*pos).filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', lim))
            if antes.size().getInfo() == 0 or depois.size().getInfo() == 0:
                continue
            dnbr = (antes.median().normalizedDifference(['B8', 'B12'])
                    .subtract(depois.median().normalizedDifference(['B8', 'B12'])).rename('dNBR').clip(g).toFloat())
            frac = dnbr.mask().rename('dNBR').reduceRegion(ee.Reducer.mean(), g, 100, maxPixels=1e9,
                                                             bestEffort=True).getInfo().get('dNBR')
            cob = 0.0 if frac is None else 100 * float(frac)
            if cob >= COBERTURA_MINIMA_PCT:
                return dnbr, antes, depois, lim, cob
        return None

    datas23 = []
    for lab in LABELS:
        with item_seguro('A4_export', lab):
            _, _, perfil = ler_dnbr(caminho_dnbr(lab))
            f5 = A4 / 'fogo_col5' / f'fogo_col5_mensal_2024_{lab}.tif'
            if not f5.exists():
                salvar_tif(f5, compute_pixels_grade(IMG_F5, perfil, 'uint8'), perfil, dtype='uint8', nodata=None)
            f23 = A4 / 'fogo_2023' / f'fogo_col4_mensal_2023_{lab}.tif'
            if not f23.exists():
                salvar_tif(f23, compute_pixels_grade(IMG_F23, perfil, 'uint8'), perfil, dtype='uint8', nodata=None)
            d23 = A4 / 'dnbr_2023' / f'dNBR_2023_{lab}.tif'
            if not d23.exists():
                g = ee.Geometry(mapping(geom_mun(lab)))
                r = replicar_dnbr_janela(g, ('2023-07-01', '2023-08-01'), ('2023-09-01', '2023-10-01'))
                if r is None:
                    raise RuntimeError('réplica do dNBR 2023 sem cena válida (fallback até 80%)')
                dnbr_ee, antes, depois, lim, cob = r
                img = dnbr_ee.unmask(NO_DATA_DNBR, sameFootprint=False)
                salvar_tif(d23, compute_pixels_grade(img, perfil, 'float32')[0], perfil, dtype='float32', nodata=NO_DATA_DNBR)
                datas23.append({'label': lab, 'nuvem_max_pct_usada': lim, 'cobertura_valida_pct': cob,
                                'datas_pre': ';'.join(map(str, _datas(antes))), 'datas_pos': ';'.join(map(str, _datas(depois)))})
            print(f'  ok {lab}')
    if datas23:
        _ant = pd.read_csv(ARQ_A4_D23) if ARQ_A4_D23.exists() else pd.DataFrame()
        pd.concat([_ant, pd.DataFrame(datas23)]).drop_duplicates('label', keep='last').to_csv(ARQ_A4_D23, index=False)

# %% [markdown]
# ### 10.5 F7, F8 e E2 — composição e enriquecimento por cenário
# - **F7** `sens_col5_agosto`: Z1–Z3 com o MapBiomas Fogo Coleção 5 (agosto/2024) no lugar da Coleção 4 (63 municípios).
# - **F8** `limiar_010_30orig` e `limiar_027_30orig`: dNBR ≥ 0,10 e ≥ 0,27 nos 30 originais (meses D5, Cobertura 2024).
# - **E2** zona **Z1∪Z3** (toda a área MapBiomas no domínio do dNBR) em todos os cenários.

# %%
ARQ_A4_TZ = A4 / 'tabela_zonas_adendo4.csv'
with etapa_segura('10.5 F7/F8/E2: composição e enriquecimento'):
    partes = []
    for lab in LABELS:
        arq = A4 / 'zonas' / f'{lab}.csv'
        if arq.exists() and 'a4_zonas' not in FORCAR:
            partes.append(pd.read_csv(arq))
            continue
        with item_seguro('A4_zonas', lab):
            dn, val, perfil = ler_dnbr(caminho_dnbr(lab))
            mun = mascara_poligono(geom_mun(lab), perfil)
            px = px_km2(lab, perfil)
            dom = mun & val
            cv = ler_banda(arq_cob(lab, 'original'), 2)
            rows = []
            f5 = A4 / 'fogo_col5' / f'fogo_col5_mensal_2024_{lab}.tif'
            if f5.exists():
                d = (dn >= LIMIAR_DNBR) & val
                mb5 = ler_banda(f5) == 8
                rows += linhas_composicao(lab, 'sens_col5_agosto', {'B': mun, 'Z1': d & mb5 & dom, 'Z2': d & ~mb5 & dom,
                                                                    'Z3': ~d & mb5 & dom, 'Z1∪Z3': mb5 & dom}, cv, px)
                mb4, _ = mb_agosto_na_grade(lab, perfil)
                rows.append({'label': lab, 'versao_dnbr': 'original', 'cenario': 'comparacao_col5_col4', 'zona': 'area_agosto',
                             'classe_codigo': np.nan, 'classe_nome': 'col4', 'grupo': None, 'n_pixels': int((mb4 & mun).sum()),
                             'area_km2': (mb4 & mun).sum() * px, 'area_zona_km2': (mb5 & mun).sum() * px, 'pct_na_zona': np.nan})
            if lab in LABELS_30 and lab in MESES_D5:
                mb = np.isin(ler_banda(arq_fogo(lab, 'original')), MESES_D5[lab])
                for lim, nome in [(0.10, 'limiar_010_30orig'), (0.27, 'limiar_027_30orig')]:
                    d = (dn >= lim) & val
                    rows += linhas_composicao(lab, nome, {'B': mun, 'Z1': d & mb & dom, 'Z2': d & ~mb & dom,
                                                          'Z3': ~d & mb & dom, 'Z1∪Z3': mb & dom}, cv, px)
            out = pd.DataFrame(rows)
            out.to_csv(arq, index=False)
            partes.append(out)
    TZ4 = pd.concat(partes, ignore_index=True) if partes else pd.DataFrame()
    # E2 nos cenários da seção 5: Z1∪Z3 = Z1 + Z3 (mesmas classes, mesmas áreas)
    _tz = pd.read_csv(OUT / 'tabela_zonas_por_municipio.csv')
    _tz = _tz[(_tz['label'] != 'Pitangueiras') | (_tz['versao_dnbr'] == 'original')]
    _u = _tz[_tz['zona'].isin(['Z1', 'Z3'])]
    _az = _u.groupby(['label', 'cenario', 'zona'])['area_zona_km2'].first().groupby(['label', 'cenario']).sum().rename('area_zona_km2')
    _u = (_u.dropna(subset=['classe_codigo']).groupby(['label', 'cenario', 'classe_codigo', 'classe_nome', 'grupo'], dropna=False)
          [['area_km2', 'n_pixels']].sum().reset_index().merge(_az.reset_index(), on=['label', 'cenario']))
    _u['zona'], _u['versao_dnbr'] = 'Z1∪Z3', 'original'
    _u['pct_na_zona'] = 100 * _u['area_km2'] / _u['area_zona_km2']
    TZ_E2 = pd.concat([_tz[_tz['zona'] == 'B'], _u], ignore_index=True)
    pd.concat([TZ4, TZ_E2], ignore_index=True).to_csv(ARQ_A4_TZ, index=False)

    RES4 = []
    for cen in ['sens_col5_agosto', 'limiar_010_30orig', 'limiar_027_30orig']:
        sub = TZ4[TZ4['cenario'] == cen] if len(TZ4) else TZ4
        if len(sub):
            RES4.append(resumo_enriquecimento(sub, cen)[0])
    for cen in ['principal', 'sens_mb_agosto', 'sens_cobertura_2023']:
        RES4.append(resumo_enriquecimento(TZ_E2[TZ_E2['cenario'] == cen], f'E2_{cen}')[0])
    RES4 = pd.concat(RES4, ignore_index=True)
    RES4.to_csv(A4 / 'resumo_enriquecimento_adendo4.csv', index=False)
    # composição agregada (soma das áreas) por cenário e zona
    _todas = pd.concat([TZ4[TZ4['cenario'] != 'comparacao_col5_col4'] if len(TZ4) else TZ4,
                        TZ_E2.assign(cenario='E2_' + TZ_E2['cenario'])], ignore_index=True).dropna(subset=['grupo'])
    COMP4 = (_todas.groupby(['cenario', 'zona', 'grupo'])['area_km2'].sum()
             / _todas.groupby(['cenario', 'zona'])['area_km2'].sum() * 100).rename('pct_agregado').reset_index()
    COMP4.to_csv(A4 / 'composicao_agregada_adendo4.csv', index=False)
    if len(TZ4):
        _c = TZ4[TZ4['cenario'] == 'comparacao_col5_col4']
        COL5 = pd.DataFrame({'label': _c['label'], 'area_col4_ago_km2': _c['area_km2'], 'area_col5_ago_km2': _c['area_zona_km2']})
        COL5['dif_pct'] = 100 * (COL5['area_col5_ago_km2'] - COL5['area_col4_ago_km2']) / COL5['area_col4_ago_km2'].replace(0, np.nan)
        COL5.to_csv(A4 / 'f7_area_col5_x_col4_agosto.csv', index=False)
    print(RES4[RES4['zona'].isin(['Z1', 'Z2', 'Z3', 'Z1∪Z3'])][['cenario', 'zona', 'grupo', 'n_municipios', 'mediana_razao',
                                                                 'ic95_razao_inf', 'ic95_razao_sup', 'p_fdr_bh']].round(3).to_string(index=False))

# %% [markdown]
# ### 10.6 F10 — controle fenológico (vegetação nativa sem fogo no MapBiomas)
# Por município: pixels de **vegetação nativa** (Cobertura do ano) **sem fogo no MapBiomas Fogo em jul–set** do ano,
# com dNBR válido. Fração com **dNBR ≥ 0,27**: 2023 (dNBR jul→set/2023, Cobertura 2023, Fogo 2023) e 2024 (dNBR
# original, Cobertura 2024, Fogo 2024). Comparação: % de vegetação nativa em Z2/2024 (cenário principal).

# %%
ARQ_A4_F10 = A4 / 'f10_controle_fenologico_por_municipio.csv'
with etapa_segura('10.6 F10: controle fenológico 2023 × 2024'):
    linhas = []
    for lab in LABELS:
        with item_seguro('A4_F10', lab):
            dn24, val24, perfil = ler_dnbr(caminho_dnbr(lab))
            mun = mascara_poligono(geom_mun(lab), perfil)
            px = px_km2(lab, perfil)
            cob23, cob24 = ler_banda(arq_cob(lab, 'original'), 1), ler_banda(arq_cob(lab, 'original'), 2)
            lin = {'label': lab}
            sel24 = mun & np.isin(cob24, CODIGOS_NATIVA) & ~np.isin(ler_banda(arq_fogo(lab, 'original')), [7, 8, 9]) & val24
            lin.update({'px_nativa_sem_fogo_2024': int(sel24.sum()), 'px_dnbr027_2024': int((sel24 & (dn24 >= LIMIAR_DNBR)).sum())})
            d23 = A4 / 'dnbr_2023' / f'dNBR_2023_{lab}.tif'
            f23 = A4 / 'fogo_2023' / f'fogo_col4_mensal_2023_{lab}.tif'
            if d23.exists() and f23.exists():
                dn23, val23, _ = ler_dnbr(d23)
                sel23 = mun & np.isin(cob23, CODIGOS_NATIVA) & ~np.isin(ler_banda(f23), [7, 8, 9]) & val23
                lin.update({'px_nativa_sem_fogo_2023': int(sel23.sum()), 'px_dnbr027_2023': int((sel23 & (dn23 >= LIMIAR_DNBR)).sum())})
            lin['area_pixel_km2'] = px
            linhas.append(lin)
    F10 = pd.DataFrame(linhas)
    for a in ('2023', '2024'):
        if f'px_nativa_sem_fogo_{a}' in F10:
            F10[f'frac_dnbr027_{a}_pct'] = 100 * F10[f'px_dnbr027_{a}'] / F10[f'px_nativa_sem_fogo_{a}'].replace(0, np.nan)
    _tz = pd.read_csv(OUT / 'tabela_zonas_por_municipio.csv')
    _z2 = _tz[(_tz['cenario'] == 'principal') & (_tz['zona'] == 'Z2') & ((_tz['label'] != 'Pitangueiras') | (_tz['versao_dnbr'] == 'original'))]
    _nat = _z2[_z2['grupo'] == 'Vegetação nativa'].groupby('label')['area_km2'].sum()
    _az = _z2.groupby('label')['area_zona_km2'].first()
    F10 = F10.merge((100 * _nat / _az).rename('pct_nativa_em_Z2_2024').reset_index(), on='label', how='left')
    F10.to_csv(ARQ_A4_F10, index=False)
    F10_RES = []
    for a in ('2023', '2024'):
        if f'frac_dnbr027_{a}_pct' in F10:
            F10_RES.append({'ano': a, 'n_municipios': int(F10[f'frac_dnbr027_{a}_pct'].notna().sum()),
                            'mediana_entre_municipios_pct': float(F10[f'frac_dnbr027_{a}_pct'].median()),
                            'agregado_pct': float(100 * F10[f'px_dnbr027_{a}'].sum() / F10[f'px_nativa_sem_fogo_{a}'].sum()),
                            'area_nativa_sem_fogo_km2': float((F10[f'px_nativa_sem_fogo_{a}'] * F10['area_pixel_km2']).sum())})
    F10_RES.append({'ano': 'Z2/2024 (% de nativa na zona só-dNBR)', 'n_municipios': int(F10['pct_nativa_em_Z2_2024'].notna().sum()),
                    'mediana_entre_municipios_pct': float(F10['pct_nativa_em_Z2_2024'].median()),
                    'agregado_pct': float(100 * _nat.sum() / _az.sum()), 'area_nativa_sem_fogo_km2': np.nan})
    F10_RES = pd.DataFrame(F10_RES)
    F10_RES.to_csv(A4 / 'f10_resumo.csv', index=False)
    print(F10_RES.round(3).to_string(index=False))

# %% [markdown]
# ### 10.7 Pitangueiras com dNBR e cluster recortados no município
# Três versões: **Tabela** (dNBR antigo inteiro, cluster no retângulo do dNBR), **dNBR antigo recortado** e **dNBR padrão
# (D7)**, as duas últimas com o cluster recortado no município. MapBiomas Fogo agosto/2024 (o da Tabela).

# %%
ARQ_A4_PIT = A4 / 'pitangueiras_metricas_recortadas.csv'
with etapa_segura('10.7 Pitangueiras: métricas com dNBR e cluster recortados'):
    lab = 'Pitangueiras'
    focos, _, _ = carregar_focos_cluster_ago24(lab)
    eps, _ = eps_do_catalogo(lab)
    utm = f'EPSG:{epsg_utm_sirgas2000(geom_mun(lab).centroid.x)}'
    linhas = []
    for versao, versao_dnbr, rec, recortar_dnbr in [('Tabela (sem recorte)', 'original', 'bbox_dnbr', False),
                                                    ('dNBR antigo recortado', 'original', 'municipio', True),
                                                    ('dNBR padrão (D7)', 'padrao', 'municipio', True)]:
        with item_seguro('A4_pitangueiras', versao):
            dn, val, perfil = ler_dnbr(caminho_dnbr(lab, versao_dnbr))
            mun = mascara_poligono(geom_mun(lab), perfil)
            pxn = area_pixel_nominal_km2(perfil, geom_mun(lab))
            area_dom = (val & mun) if recortar_dnbr else val
            d = (dn >= LIMIAR_DNBR) & area_dom
            mb, _ = mb_agosto_na_grade(lab, perfil)
            pol = poligono_cluster(focos, eps * 1000, utm, rec, lab)
            cm = mascara_poligono(pol, perfil, crs_geom=utm)
            a_mb, a_pol, a_d = mb.sum() * pxn, pol.area / 1e6, d.sum() * pxn
            inter = (mb & cm).sum() * pxn
            mbm = np.isin(ler_banda(arq_fogo(lab, versao_dnbr)), MESES_D5.get(lab, [8])) & mun if arq_fogo(lab, versao_dnbr).exists() else None
            linhas.append({'versao': versao, 'area_mapbiomas_ago_km2': a_mb, 'area_dnbr027_km2': a_d,
                           'area_cluster_km2': a_pol, 'iou_cluster_x_mb': inter / (a_mb + a_pol - inter),
                           'recall_pct': 100 * inter / a_mb if a_mb else np.nan, 'comp_mb_km2': a_pol - inter,
                           'iou_dnbr_x_mb_ago': (d & mb).sum() / (d | mb).sum() if (d | mb).any() else np.nan,
                           'iou_dnbr_x_mb_meses_d5': ((d & mbm).sum() / (d | mbm).sum()) if mbm is not None else np.nan})
    PIT = pd.DataFrame(linhas)
    _tz = pd.read_csv(OUT / 'tabela_zonas_por_municipio.csv')
    _p = _tz[(_tz['label'] == lab) & (_tz['cenario'] == 'principal')].dropna(subset=['grupo'])
    _pct = (_p.groupby(['versao_dnbr', 'zona', 'grupo'])['area_km2'].sum() / _p.groupby(['versao_dnbr', 'zona'])['area_km2'].sum() * 100)
    _pct.rename('pct').reset_index().to_csv(A4 / 'pitangueiras_composicao_zonas.csv', index=False)
    PIT.to_csv(ARQ_A4_PIT, index=False)
    print(PIT.round(4).to_string(index=False))

# %% [markdown]
# ### 10.8 RELATORIO_ADENDO4.md

# %%
with etapa_segura('10.8 RELATORIO_ADENDO4.md'):
    R4 = ['# Adendo 4 — análises complementares\n',
          f'Gerado em {dt.datetime.now():%d/%m/%Y %H:%M}. Arquivos em `adendo4/`. Seções 0–9 inalteradas.\n']
    _st = {k: v for k, v in STATUS.items() if k.startswith('10.')}
    R4.append('## Status\n' + md_tabela(pd.DataFrame([{'etapa': k, 'status': v['status'], 'detalhe': v['detalhe']}
                                                       for k, v in _st.items()]), 1))
    R4.append(secao('F2 + F3 — Recall e IoU cluster × MapBiomas (medianas entre municípios)',
                    lambda: md_tabela(pd.read_csv(A4 / 'f2_f3_resumo.csv'), 3)
                    + '"recorte_municipio" = principal (F2); "sem_recorte" = retângulo do dNBR, reproduz a Tabela.\n'))
    R4.append(secao('D4 e enriquecimento após Benjamini–Hochberg', lambda: md_tabela(pd.read_csv(ARQ_A4_FDR), 0)))

    def _s_d4rec():
        a = pd.read_csv(ARQ_D4)[['label', 'p_cluster_x_mapbiomas']]
        b = pd.read_csv(ARQ_A4_D4)[['label', 'p_cluster_recortado_x_mapbiomas']]
        m = a.merge(b, on='label')
        m['q_sem_recorte'], m['q_recortado'] = fdr_bh(m['p_cluster_x_mapbiomas']), fdr_bh(m['p_cluster_recortado_x_mapbiomas'])
        return md_tabela(m.sort_values('p_cluster_recortado_x_mapbiomas').head(15), 4) + '(15 menores p; tabela completa em `adendo4/`)\n'
    R4.append(secao('D4 por município — sem recorte × recortado', _s_d4rec))
    R4.append(secao('F7 — área queimada em agosto, Coleção 5 × Coleção 4', lambda: md_tabela(
        pd.read_csv(A4 / 'f7_area_col5_x_col4_agosto.csv').describe().loc[['count', '50%', 'min', 'max']].reset_index(), 3)))

    def _s_enr4():
        r = pd.read_csv(A4 / 'resumo_enriquecimento_adendo4.csv')
        r = r[r['zona'].isin(['Z1', 'Z2', 'Z3', 'Z1∪Z3']) & r['grupo'].isin(['Cana-de-açúcar', 'Vegetação nativa', 'Pastagem',
                                                                           'Outras lavouras temporárias'])]
        return md_tabela(r[['cenario', 'zona', 'grupo', 'n_municipios', 'mediana_razao', 'ic95_razao_inf', 'ic95_razao_sup',
                            'p_wilcoxon', 'p_fdr_bh']], 3) + 'Todos os grupos em `adendo4/resumo_enriquecimento_adendo4.csv`.\n'
    R4.append(secao('F7 / F8 / E2 — enriquecimento (grupos principais)', _s_enr4))
    R4.append(secao('F7 / F8 / E2 — composição agregada (% da área da zona)', lambda: md_tabela(
        pd.read_csv(A4 / 'composicao_agregada_adendo4.csv').pivot_table(index=['cenario', 'zona'], columns='grupo',
                                                                         values='pct_agregado').reset_index(), 1)))
    R4.append(secao('F10 — controle fenológico', lambda: md_tabela(pd.read_csv(A4 / 'f10_resumo.csv'), 3)
                    + 'Fração dos pixels de vegetação nativa **sem fogo no MapBiomas (jul–set)** com dNBR ≥ 0,27. '
                      'A última linha é a % de vegetação nativa dentro de Z2/2024 (cenário principal).\n'))
    R4.append(secao('Pitangueiras — métricas com dNBR e cluster recortados',
                    lambda: md_tabela(pd.read_csv(ARQ_A4_PIT), 3)))
    R4.append('## E4 — Decreto SP 68.805/2024\nNão executado: a análise pedida para o decreto não foi especificada nesta '
              'sessão. Nada foi feito no lugar.\n')
    gravar_insumos()
    (A4 / 'RELATORIO_ADENDO4.md').write_text('\n'.join(R4), encoding='utf-8')
    print('RELATORIO_ADENDO4.md gravado em', A4)
