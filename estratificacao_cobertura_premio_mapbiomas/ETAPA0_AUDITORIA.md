# Etapa 0 — Auditoria prévia (estratificação por Cobertura, Prêmio MapBiomas 9ª ed.)

Data: 27/11/2026. Nenhum arquivo, planilha, parâmetro ou resultado existente foi
alterado. Tudo aqui é leitura. Rasters baixados para conferência ficaram só em área
temporária, fora do Drive e do repositório.

**Escopo do que foi lido:** `Tabela_Final_63_Municipios.xlsx` (pasta
`19_tabela_final_holistica`); `tarefa1/2/3_*.csv` (pastas `12_validacao_iou_jaccard`);
notebooks `08_06`, `08_11`, `08_12` e o script `especificacao_pitangueiras_ago2024_mapbiomas.py`;
GeoJSONs de evento (Adamantina e Pitangueiras v02); rasters de Trabiju
(`dNBR_bruto_Trabiju_2024.tif`, `MapBiomasFogo_bruto_Trabiju_ago2024.tif`).

**Limitação central da auditoria:** os dois notebooks que de fato calcularam
IoU/Recall/p-valor (`08_05Comparativo_Oficial_IoUJaccardPixels_CORRIGIDO_v3.ipynb`,
11,6 MB, 30 originais; `08_04Comparativo_Fase4_Rodada6_33cidades.ipynb`, 12,7 MB, 33
novos) passam do limite de 10 MB do conector do Google Drive e não puderam ser lidos.
O conector também não baixa revisões antigas. Por isso, os itens a, b e f foram
confirmados **pelos dados** (recalculando a Tabela a partir dos CSVs intermediários e
de um raster), e não por arquivo/linha desses dois notebooks. Onde a confirmação é só
inferência, isso está dito.

---

## a. Limiar de dNBR que gerou a Tabela Final → **0,27** (confirmado pelos dados)

- A coluna "Área dNBR (km²)" da Tabela bate **63/63** com
  `tarefa3_comparacao_mapbiomas_fogo_limiar027.csv` (30 originais, 13/08) +
  `tarefa3_comparacao_mapbiomas_fogo_fase4_rodada6.csv` (33 novos, 14/08), com
  tolerância de 0,006 km².
- Com `tarefa3_comparacao_mapbiomas_fogo.csv` (07/08, versão anterior) bate só
  33/63: bate nos 33 novos, que vêm do mesmo arquivo, e não bate em nenhum dos 30
  originais. Ex.: Pitangueiras = 583,97 km² na Tabela e no `_limiar027`; 1.362,41 km²
  na versão de 07/08.
- Verificação direta no raster: `dNBR_bruto_Trabiju_2024.tif` (20 m, EPSG:31982,
  nodata −9999). dNBR ≥ 0,27 → **10,770 km²** (Tabela: 10,77). dNBR ≥ 0,10 → 38,03 km².
  Isso confirma o 0,27 também no grupo dos 33 novos, cujo CSV não traz o limiar no nome.
- A legenda da Tabela também diz 0,27 ("Área acima do limiar de severidade dNBR (0,27)").
- **Onde está o 0,10:** (i) na versão de 07/08 da Tarefa 3 (superada); (ii) é o limiar
  de "evidência fraca" das faixas de severidade (0,10 / 0,27 / 0,44) usadas nos GeoJSON
  de evento (`pct_dnbr_gt_010`, `pct_dnbr_gt_027` …); (iii) é o limiar do software
  (camada "Mudança na vegetação", `docs/DECISIONS.md`). **Nada disso alimenta a Tabela
  Final.**
- Arquivo/linha da linha de código com `>= 0.27`: **não verificável** (está no 08_05/08_04).
- **Consequência para a análise nova:** como existe resultado completo da Tarefa 3 com
  0,10 para os 30 originais, faz sentido rodar a sensibilidade com 0,10 (Etapa 3),
  mantendo 0,27 como principal.

## b. Definição de Recall → **fração da área MapBiomas coberta pelo polígono do CLUSTER** (não pelo dNBR)

Fórmula (legenda da Tabela, conferida nos dados):

```
Recall = (Área_MapBiomas − MapBiomas_nao_capturado_cluster) / Área_MapBiomas
       = |MapBiomas ∩ Cluster| / |MapBiomas|
```

- Bate **52/52** municípios com cluster, usando as colunas `area_mapbiomas_km2` e
  `MapBiomas_nao_capturado_cluster_km2` da Tarefa 3 (tolerância de 0,06 p.p.).
- A hipótese alternativa "fração do MapBiomas coberta pelo dNBR"
  (`MapBiomas_nao_capturado_dNBR_km2`) bate em 1/52, ou seja, está descartada.
- Lucélia: Área MapBiomas = 0,0012 km² → Recall = N/A na Tabela.
- Na mesma verificação: IoU da Tabela = `IoU_cluster_x_MapBiomas` (52/52); CompMB =
  `cluster_nao_capturado_MapBiomas_km2` (52/52); "Área ST-DBSCAN" = `area_cluster_km2` (52/52).
- Arquivo/linha da fórmula no código: **não verificável** (08_05/08_04). Fonte usada:
  legenda da Tabela + recálculo.

## c. Janelas temporais

**Métricas da Tabela (IoU, Recall, CompMB):**
- MapBiomas Fogo: agosto/2024. A banda do raster por município se chama
  `queimado_agosto_2024` (binário 0/1).
- Clusters: focos de **agosto/2024** (`mes = 8` nos GeoJSON de evento; o ST-DBSCAN foi
  rodado no recorte "estação seca jun–out/2024" e filtrado para agosto).
- dNBR: mediana Sentinel-2 SR de **julho/2024** (antes) × **setembro/2024** (depois),
  B8/B12. Ref.: `08_11`, célula 3, linhas 278 (`filterDate("2024-07-01","2024-08-01")`)
  e 284 (`filterDate("2024-09-01","2024-10-01")`). O dNBR cobre, portanto, ~jul–set, e
  não só agosto.

**p-valor — ⚠️ achado importante (registrado, não corrigido):**
- A coluna "Significância (p<0,05)" da Tabela vem de
  `tarefa2_significancia_permutacao_limiar027.csv` / `_fase4_rodada6.csv`: 999
  permutações, grade de 100 m.
- Essa permutação testa o **IoU cluster × dNBR** (`iou_real_grade_nativa`, igual ao IoU
  da Tarefa 1). **Não** testa o IoU cluster × MapBiomas, que é o IoU exibido ao lado na
  Tabela.
- Ex.: Pitangueiras. IoU na Tabela = 0,0615 (cluster × MapBiomas); p = 0,223, que é o
  p do IoU cluster × dNBR = 0,1772. Mesmo padrão em todos os que conferi (Altinópolis,
  Olímpia, Ibitinga, Andradina, Adamantina, Motuca, Cajuru, Paraguaçu Paulista, Trabiju).
- A legenda da Tabela não deixa isso claro.

**Os 11 municípios "sem cluster" — há três rotulagens diferentes:**

| Município | `tarefa1` (status) | `tarefa3` (status) | Tabela Final (Status) | Focos ago/24 |
|---|---|---|---|---|
| Apiaí | sem_cluster_2024 | valido_sem_cluster_agosto | Sem foco/cluster em todo o histórico | 2 |
| Barra do Turvo | sem_cluster_2024 | valido_sem_cluster_agosto | Sem foco/cluster em todo o histórico | 4 |
| Registro | sem_cluster_2024 | valido_sem_cluster_agosto | Sem foco/cluster em todo o histórico | 1 |
| Guarulhos | sem_cluster_2024 | valido_sem_cluster_agosto | Sem foco/cluster em todo o histórico | 6 |
| Suzano | sem_cluster_2024 | valido_sem_cluster_agosto | Válido, sem cluster em ago/24 | 5 |
| Viradouro | sem_cluster_2024 | valido_sem_cluster_agosto | Válido, sem cluster em ago/24 | 1 |
| Terra Roxa | cluster_fora_agosto | valido_sem_cluster_agosto | Válido, sem cluster em ago/24 | 0 |
| Tupã | cluster_fora_agosto | valido_sem_cluster_agosto | Válido, sem cluster em ago/24 | 0 |
| Barra do Chapéu | cluster_fora_agosto | valido_sem_cluster_agosto | Válido, sem cluster em ago/24 | 0 |
| Iporanga | cluster_fora_agosto | valido_sem_cluster_agosto | Válido, sem cluster em ago/24 | 0 |
| Lençóis Paulista | sem_cluster_2024 | valido_sem_cluster_agosto | Válido, sem cluster em ago/24 | 4 |

- O critério operacional que define os 11 é **agosto/2024**: nenhum cluster com
  `mes = 8`. A Tarefa 1 subdivide pelo **ano de 2024** (sem cluster no ano todo × cluster
  em outro mês).
- Incoerências da Tabela: (i) "Sem foco/cluster em todo o histórico" aparece para
  municípios que têm focos em ago/24 (ex.: Guarulhos, 6 focos); (ii) Suzano e Viradouro
  estão "sem cluster em 2024" na Tarefa 1, mas aparecem só como "sem cluster em ago/24"
  na Tabela.
- Para a análise nova isso não muda nada (os 11 entram em Z1–Z3 e não em Z4), mas fica
  registrado.

## d. Produto do MapBiomas Fogo → Coleção 4, recorte agosto/2024; **asset ID não confirmado**

- Legenda da Tabela: "MapBiomas Fogo Coleção 4, agosto/2024".
- Insumo efetivo: `MapBiomasFogo_bruto_<Município>_ago2024.tif`, um por município (todos
  os 63 existem no Drive). São binários 0/1, 30 m, banda `queimado_agosto_2024`, já
  recortados (Trabiju: EPSG:31982, NaN fora do município).
- Na Tarefa 3, a área MapBiomas está na **grade de 20 m do dNBR**. Trabiju: 0,308 km² =
  770 px de 20 m, contra 0,311 km² nos 346 px nativos de 30 m. Ou seja, o MapBiomas foi
  reamostrado para a grade do dNBR antes de calcular as métricas.
- O `CONTEXTO_PROJETO.md` registra que o produto "mensal" da Col. 4 tem 1 banda/ano com
  pixel = mês. Uma banda binária "queimado_agosto_2024" é coerente com `pixel == 8` sobre
  esse produto, mas o **código de exportação e o asset ID estão no 08_05/08_04** (não
  lidos).
- O asset que aparece no repositório
  (`…/collection4/mapbiomas_fire_collection4_annual_burned_coverage_v1`,
  `pipeline/validacao/mapbiomas_gee.py:25`) é o do **software** e **não** é necessariamente
  o da pesquisa.
- **Decisão para a análise nova:** reusar exatamente os `MapBiomasFogo_bruto_*_ago2024.tif`
  (regra 3). Assim o asset ID não é necessário para reproduzir, mas continua pendente
  para o texto do Prêmio.

## e. Coleção 10.1 de Cobertura no projeto → **só estatística tabular; nenhum raster/asset**

- O projeto usou apenas `MAPBIOMAS_BRAZIL-COVERAGE_STATISTICS-COL.10.1-MUNICIPALITIES_STATES_BIOMES.xlsx`
  (aba `COVERAGE_10.1`, colunas por ano até **2024**, campo `class_level_4`). Ref.:
  `especificacao_pitangueiras_ago2024_mapbiomas.py` (células "0.1.1" e seguintes). Há 3
  cópias no Drive, cada uma com 78,7 MB.
- Nenhum notebook ou script lido usa asset/raster de Cobertura. Não há GeoTIFF de
  Cobertura no Drive.
- Anos disponíveis na estatística: série até 2024 (2023 incluído), o que atende o
  principal (2024) e a sensibilidade (2023). **Mas** a estatística municipal só serve
  para a linha de base B. Não serve para Z1–Z4, que exigem o **raster**.
- Tentativa de obter o raster daqui: o bucket público do MapBiomas responde, mas o
  caminho testado não existe ou não é público. Não testei outros caminhos para não
  "chutar" URL. O site oficial (lista de downloads e legenda) está bloqueado pela rede
  deste ambiente, e não há credencial do Earth Engine aqui.

## f. Como o cluster vira polígono → **duas geometrias diferentes coexistem**

1. **GeoJSON de evento "oficial"** (`eventos_stdbscan_<m>_agosto_2024_validacao_dnbr.geojson`):
   união de **buffers de 500 m** em torno de cada foco do cluster (`buffer_m = 500`,
   MultiPolygon, CRS84). Usado na validação espectral por evento (zonal stats). Existe
   no Drive para só ~14 municípios.
2. **Polígono usado na Tabela Final ("Área ST-DBSCAN", IoU, Recall, CompMB):** **não é**
   o de 500 m.
   - Pitangueiras: união dos buffers de 500 m = 72,27 km²; envoltória convexa = 364,73 km²;
     Tabela = 432,90 km².
   - Testei buffer de **3 km (= eps_space)** sobre os focos, obtido exatamente como
     buffer(500 m) + buffer(2.500 m): **431,35 km²** em Pitangueiras (diferença de 0,4%)
     e 91,02 km² em Adamantina (Tabela 86,43; diferença de 5%).
   - O `08_06` (célula 1, linha 230) documenta exatamente essa reconstrução,
     `unary_union(buffer(eps_km*1000))` sobre os focos de agosto/2024, como "mesmo
     método usado em Areiópolis/Ibitinga".
   - **Conclusão: a Tabela usa, muito provavelmente, união de buffers de 3 km sobre os
     focos dos clusters de ago/24, sem recorte pelo limite municipal.** Pitangueiras tem
     cluster de 432,9 km² para um município de 430,9 km². A confirmação por arquivo/linha
     depende do 08_05/08_04.
   - A diferença de 5% em Adamantina pode vir de deduplicação de focos ou da resolução
     do buffer. Não deu para isolar.

## g. dNBR de Pitangueiras → **sim, continua no formato antigo (maior que o município)**

- `dNBR_bruto_Pitangueiras_2024.tif`: 39,3 MB, de 17/07. Os demais `dNBR_bruto_*` são de
  06/08 e 14/08 e têm de 0,2 a 16 MB. Esse arquivo não pôde ser baixado (limite de 10 MB),
  então a extensão em pixels não foi medida.
- Evidência indireta e inequívoca: área dNBR ≥ 0,27 = **583,97 km²**, maior que a área do
  município (430,9 km²). O raster vai além do limite municipal, coerente com o buffer
  circular de 25 km (~50 × 50 km) do piloto (`CONTEXTO_PROJETO.md`). Nos demais, o dNBR
  já vem recortado pelo polígono municipal (Trabiju: 64,06 km² válidos para 63,7 km² de
  município).
- Existe também `dNBR_Pitangueiras_recortado.tif` (9,1 MB, 17/07). **Não** sei se é o
  recorte municipal nem se foi usado em algum lugar. Não usei.

---

## Achados adicionais que afetam as próximas etapas

1. **Resolução do dNBR é 20 m, não 10 m.** `08_11`, célula 3, linhas 392/408
   (`scale=20`); o mesmo vale para `08_12`. CRS de exportação: UTM SIRGAS 2000 dinâmico
   (`epsg = 31960 + zona`). Todas as áreas da Tabela estão na grade de 20 m. Para cumprir
   a regra 3, a grade de referência da análise nova deveria ser **20 m** (Cobertura 30 m →
   20 m por vizinho mais próximo), e não 10 m como pedido na Etapa 1.
2. **Validação visual "rodada 1":** candidato `eixo3_classificacao_visual_92pontos.csv`
   (pasta `13_validacao_visual_piloto_eixo3`): 18 municípios, rótulos
   `agricola / fogo_real / inconclusivo / nuvem` (não existe rótulo "sem relevância"),
   **sem coordenadas**. As coordenadas estão em `pontos_amostrados_expansao_15.csv`,
   `pontos_amostrados_areiopolis_ibitinga.csv` e `pontos_amostrados_pontes_gestal.csv`
   (join por município + `ponto_id`). Há também uma versão
   `…_ANTIGA_98pontos_reclassificada.csv`. **Preciso de confirmação de qual é a "rodada 1".**
3. **Insumos acima de 10 MB que o conector não baixa:** `dNBR_bruto` de Pitangueiras
   (39,3 MB), Paraguaçu Paulista (16,2), Barra do Turvo (15,8), Altinópolis (14,8),
   Olímpia (12,9), Cajuru (10,5) e Tupã (10,3). Lista parcial: a busca do Drive não
   devolveu `dNBR_bruto` de todos os 63, e os demais devem estar nas pastas `GEE_<Cidade>`.

## O que bloqueia as Etapas 1–5 neste ambiente

| Insumo | Situação | Caminho possível |
|---|---|---|
| Cobertura Col. 10.1 (raster, 2024 e 2023) | Não existe no Drive; sem credencial do Earth Engine aqui | Rodar o notebook no Colab (GEE já autenticado, projeto do Pedro) **ou** Pedro exporta os recortes para o Drive |
| dNBR > 10 MB (≥ 7 municípios, incluindo Pitangueiras) | Conector não baixa | Rodar no Colab com o Drive montado |
| Polígono do cluster (Z4) | GeoJSON de 500 m só para ~14 municípios; o da Tabela é (inferido) buffer de 3 km sobre focos | Reconstruir a partir dos CSVs de focos com cluster (`focos_stdbscan_<m>_2018_2024.csv`), como no 08_06 |
| Limite municipal IBGE | Shapefile `SP_Municipios_2024` está no Drive (usado pelo 08_11) | OK no Colab |
