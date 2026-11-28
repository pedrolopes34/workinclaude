# Estratificação por Cobertura — relatório final para a produção textual

**Pesquisa PIBIC/CNPq (UNESP Tupã).** Agrupamento espaço-temporal de focos de calor (ST-DBSCAN) + severidade dNBR
(Sentinel-2), comparados ao MapBiomas Fogo em 63 municípios de SP, agosto/2024. Destino: Prêmio MapBiomas (9ª ed.),
enquadramento de **complementaridade entre métodos**.

**De onde vêm os números.** Tudo foi copiado dos relatórios gerados pelos notebooks no Drive, sem estimativa nem
arredondamento de memória:
- `RELATORIO.md` (análise principal, execução de 27/11/2026);
- `adendo4/RELATORIO_ADENDO4.md` (análises complementares, 27/11/2026 23:48);
- `e4_decreto_68805/RELATORIO_E4.md` (Decreto SP 68.805/2024, 28/11/2026 00:05);
- `adendo5/RELATORIO_ADENDO5.md` (F11–F15, 28/11/2026 01:07).

Cenário principal salvo indicação. Trechos interpretativos aparecem marcados como **[a discutir]**, para decidir com a
orientadora.

**Como usar este documento.** A Parte 1 resume o que foi feito. A Parte 2 traz os resultados. A Parte 3 traz os
textos prontos. A Parte 4 diz o que não afirmar. A Parte 5 lista as pendências.

---

## Parte 1 — O que foi feito

### 1.1 Auditoria prévia (Etapa 0)
Antes de qualquer análise nova, conferimos como a Tabela Final Holística foi gerada. O relatório completo está em
`ETAPA0_AUDITORIA.md`.

| Item | Achado | Como foi confirmado |
|---|---|---|
| Limiar de dNBR | **0,27** (não 0,10) | Área dNBR bate 63/63 com os CSVs da Tarefa 3; conferido pixel a pixel em Trabiju |
| Recall | Fração da área MapBiomas coberta pelo **polígono do agrupamento** | Fórmula reproduzida em 52/52 |
| Polígono do agrupamento | Buffer de eps (3 km) sobre os focos, medido dentro do retângulo do raster dNBR | Reproduzido em 52/52 (erro máx. 0,66%) |
| p-valor da Tabela | Permutação da IoU **agrupamento × dNBR**, não agrupamento × MapBiomas | Valores conferem com a `tarefa2` |
| MapBiomas Fogo | Coleção 4, agosto/2024 | Raster binário por município |
| Janelas | Agrupamentos e MapBiomas: agosto/2024; dNBR: julho × setembro/2024 | Código do 08_11 |

### 1.2 Decisões metodológicas aprovadas
- **D1** Limiar dNBR = 0,27 (limite inferior da classe moderada-baixa; Key & Benson, 2006).
- **D2** Grade = 20 m nativa de cada dNBR; Cobertura e Fogo reamostrados para ela (vizinho mais próximo).
- **D3** Os 11 municípios sem agrupamento recebem um rótulo único: "sem agrupamento em agosto de 2024".
- **D4** Novo teste de permutação agrupamento × MapBiomas Fogo, com o procedimento original sem alteração.
- **D5** As zonas Z1–Z3 usam os meses do MapBiomas entre as datas reais das imagens pré e pós (cenário principal).
  Agosto isolado entra como sensibilidade.
- **D6** O polígono do agrupamento foi reconstruído e conferido contra a Tabela antes de qualquer análise, com
  sensibilidade a buffers de 0,5, 1, 2 e 3 km.
- **D7** Pitangueiras ganhou uma versão paralela do dNBR no formato padrão (recortado no município).
- **D8** Na validação visual, verificamos o limiar usado na amostragem.
- **F2 (Adendo 4)** O polígono do agrupamento **recortado no limite municipal** é a versão principal. A versão sem
  recorte (retângulo do dNBR) só serve para reproduzir a Tabela.

### 1.3 A análise
Para cada município, a área foi dividida em zonas:
- **B** — município inteiro (linha de base);
- **Z1** — dNBR ≥ 0,27 **e** MapBiomas Fogo (concordância);
- **Z2** — só dNBR;
- **Z3** — só MapBiomas;
- **Z1∪Z3** — tudo o que o MapBiomas mapeia;
- **Z4** — polígono do agrupamento ST-DBSCAN (52 municípios).

Em cada zona, medimos a composição pelas classes do **MapBiomas Cobertura Coleção 10.1** (2024; 2023 como
sensibilidade), agrupadas em 9 grupos.

Para cada grupo e zona calculamos:
- a razão de enriquecimento (% na zona ÷ % no município);
- a mediana entre municípios, com IC 95% por bootstrap (10.000 reamostragens, semente fixa);
- o Wilcoxon pareado, com correção de Benjamini–Hochberg (FDR).

**Unidade amostral = município.**

Tudo roda em notebooks do Colab, comentados célula a célula e à prova de erro, publicados em
`estratificacao_cobertura_premio_mapbiomas/` no repositório:
- `estratificacao_cobertura.ipynb` — análise principal + Adendo 4;
- `e4_decreto_68805.ipynb` — decreto.

### 1.4 Checagens (todas passaram)
- Área dNBR ≥ 0,27 e área MapBiomas reproduzem a Tarefa 3 em **63/63** municípios (tolerância 0,01 km²).
- "Área ST-DBSCAN" reproduzida em **52/52** (erro máximo 0,66%).
- Teste de permutação original reproduzido: **52/52** p-valores idênticos (mesma ordem e semente).
- Soma das classes = área da zona (diferença ~10⁻¹²%); nenhum pixel sem classe no cenário principal.
- Datas das imagens pré/pós confirmadas em **63/63** municípios.
- O asset mensal do Fogo é o mesmo produto da Tabela: diferença de área mediana de 0,30% em agosto.
- Nenhum município excluído.

---

## Parte 2 — Resultados

### 2.1 Composição agregada (soma das áreas dos 63 municípios)

| Zona | Cana | Vegetação nativa | Mosaico | Pastagem | Outras temporárias |
|---|---|---|---|---|---|
| B — município | 37,7% | 20,2% | 18,1% | 8,0% | 5,0% |
| Z1 — dNBR e MapBiomas | 66,0% | 14,8% | 12,3% | 2,5% | 3,6% |
| Z2 — só dNBR | 50,1% | **27,4%** | 10,6% | 1,4% | 5,5% |
| Z3 — só MapBiomas | **73,7%** | **4,6%** | 11,1% | 3,0% | 6,3% |
| Z1∪Z3 — tudo o que o MapBiomas mapeia | 69,2% | 10,5% | 11,8% | 2,7% | 4,8% |

### 2.2 Enriquecimento (mediana entre municípios, IC 95%)

| Grupo | Z1 (n=61) | Z2 (n=63) | Z3 (n=61) | Z1∪Z3 (n=61) | Z4 (n=52) |
|---|---|---|---|---|---|
| Cana-de-açúcar | 1,25 (1,14–1,38) | 1,33 (1,17–1,46) | 1,33 (1,18–1,49) | 1,27 (1,19–1,38) | 1,04 (1,01–1,07) |
| Vegetação nativa | 0,80 (0,64–0,91) | 0,89 (0,63–1,04) | **0,29 (0,23–0,38)** | **0,63 (0,51–0,74)** | 1,03 (0,94–1,11) |
| Pastagem | 0,36 (0,24–0,55) | 0,13 (0,10–0,20) | 0,43 (0,25–0,65) | 0,39 (0,29–0,52) | 0,95 (0,75–1,09) |
| Outras temporárias | 0,61 (0,42–0,74) | 1,05 (0,91–1,24) | 1,37 (1,08–1,71) | 0,93 (0,79–1,20) | 1,10 (0,94–1,15) |
| Mosaico de usos | 0,84 (0,76–0,99) | 0,64 (0,58–0,78) | 0,82 (0,69–1,01) | — | 1,01 (0,98–1,05) |

Razão > 1: o grupo aparece mais na zona do que no município. Razão < 1: aparece menos.

**Correção para comparações múltiplas (BH):** dos 63 testes de Wilcoxon de enriquecimento, 45 têm p < 0,05 e
**44 continuam com q < 0,05**. Considerando só Z1–Z4, são 25 de 36 com p < 0,05 e 24 com q < 0,05. Com a
Cobertura 2023 ficam 43/63, e com o MapBiomas só de agosto, 44/63. Tabela completa em `resumo_enriquecimento.csv`.

### 2.3 Sensibilidade — o padrão se mantém em todas

| Cenário | Cana Z3 | Nativa Z3 | Nativa Z2 | Nativa Z1∪Z3 |
|---|---|---|---|---|
| Principal | 1,33 | 0,29 | 0,89 | 0,63 |
| Cobertura 2023 no lugar de 2024 | 1,35 | — | — | 0,64 |
| MapBiomas só de agosto | 1,15 | 0,21 | — | 0,48 |
| **MapBiomas Coleção 5** (agosto, F7) | 1,16 (0,99–1,30) | **0,19 (0,13–0,33)** | 0,91 (0,62–1,08) | 0,45 (0,31–0,71) |
| Limiar dNBR 0,27, só os 30 originais | 1,16 | 0,30 | 0,92 (0,62–1,16) | 0,50 |
| **Limiar dNBR 0,10**, só os 30 originais (F8) | 1,11 | 0,20 | **1,28 (1,16–1,38)** | 0,50 |

- **Coleção 5 × Coleção 4 (F7):** a área queimada em agosto é praticamente a mesma (diferença mediana de −0,19% por
  município). O padrão por cobertura se repete.
- **Limiar 0,10 (F8):** a vegetação nativa passa a ficar *enriquecida* na zona só-dNBR (1,28; IC 1,16–1,38;
  q = 0,010). Com o limiar 0,27, a razão é 0,92 nos mesmos 30 municípios. Z3 e Z1∪Z3 não mudam, porque não
  dependem do limiar.
- **Pitangueiras, dNBR antigo × padrão (D7):** a maior mudança na mediana da razão foi 0,005.

### 2.4 IoU dNBR × MapBiomas dentro e fora da cana (55 municípios)
Os valores principais são **medianas entre municípios** (os 55 que têm as duas situações). Para comparação, a tabela
também mostra a IoU agregada (soma das interseções ÷ soma das uniões).

| Cenário | Mediana dentro da cana | Mediana fora da cana | Wilcoxon (pareado) | Agregado dentro | Agregado fora |
|---|---|---|---|---|---|
| Principal (meses D5) | 0,200 | 0,214 | p = 0,36 | 0,236 | 0,160 |
| Só agosto | 0,025 | 0,045 | p = 0,036 | 0,088 | 0,052 |

Mediana e agregado apontam em direções opostas, porque o agregado é dominado pelos municípios com mais área. O texto
deve dizer qual dos dois está reportando.

### 2.5 Polígono do agrupamento: raio e recorte (F2 + F3; medianas, n = 52)

| Buffer | Recall MapBiomas (recortado) | IoU (recortado) | IoU (sem recorte) | Área mediana recortada (km²) |
|---|---|---|---|---|
| 0,5 km | 14,3% | 0,024 | 0,023 | 21,0 |
| 1 km | 29,8% | 0,028 | 0,027 | 47,1 |
| 2 km | 45,7% | 0,021 | 0,020 | 78,3 |
| 3 km (o da Tabela) | 57,5% | 0,019 | 0,016 | 114,4 |

- Recortar no município quase não muda o Recall (57,5% × 57,7% sem recorte).
- A IoU sobe um pouco com o recorte, porque o polígono encolhe (114 × 141 km²).
- O Recall cresce com o raio e a IoU tem máximo em 1 km. O raio de 3 km privilegia a cobertura do MapBiomas, não o
  ajuste da forma.

### 2.6 D4 — significância contra o MapBiomas
- O procedimento original reproduziu os p da Tabela (agrupamento × dNBR) em **52/52** municípios.
- Contra o MapBiomas, p < 0,05 em **11 de 52** municípios (polígono sem recorte) e em **8 de 52** (polígono
  recortado, versão principal).
- **Após BH, nenhum município fica com q < 0,05** nas duas versões (menor q = 0,17 sem recorte e 0,25 recortado).
- **Critério "positivo"** (Recall ≥ 50% ou p < 0,05): **36/63 no antigo → 28/63 no recalculado.** Oito municípios
  passaram de positivo a negativo: Altinópolis, Sertãozinho, Adamantina, Andradina, Rio Claro, Bebedouro, Piracicaba
  e Miguelópolis. A comparação lado a lado está em `criterio_recalculado_lado_a_lado.csv`. A Tabela Final Holística
  não foi alterada.
- Como nenhum p sobrevive ao FDR, quem sustenta o critério recalculado é o **Recall ≥ 50%**, não o teste de
  permutação.
- **Recall só com área MapBiomas mínima (F14):** com a exigência de pelo menos 16 pixels de 30 m (1,44 ha) de
  MapBiomas, dois municípios com agrupamento ficam com Recall "não avaliável": Lucélia (0,0012 km²) e Adamantina
  (0,0108 km²). Só Lucélia muda de classificação, porque seu Recall de 100% vinha de uma área minúscula. Os positivos
  passam de **36 para 35** no critério antigo e de **28 para 27** no recalculado.

### 2.7 Controle fenológico (F10) — quanto do "só dNBR" pode não ser fogo
F10 mede a fração dos pixels de vegetação nativa **sem fogo no MapBiomas (jul–set)** que passam do limiar 0,27 entre
julho e setembro.

| Ano | Mediana entre municípios | Agregado | Área nativa sem fogo (km²) |
|---|---|---|---|
| 2023 | 2,4% | 2,7% | 7.039 |
| 2024 | 9,4% | 17,8% | 6.638 |

- Em 2023, a mudança espectral "sem fogo" na vegetação nativa é pequena: cerca de 2,5% passam do limiar. Esse é o
  ruído fenológico esperado entre julho e setembro.
- Em 2024 a fração é quatro a seis vezes maior. Pode ser fogo que o MapBiomas não mapeou, estresse da seca extrema
  de 2024, ou as duas coisas. As seções 2.11 e 2.12 (F11 e F12) testam essas duas explicações.

### 2.8 Pitangueiras com dNBR e agrupamento recortados

| Versão | Área dNBR ≥ 0,27 (km²) | Área agrupamento (km²) | IoU agrupamento × MB | Recall | IoU dNBR × MB (ago) | IoU dNBR × MB (meses D5) |
|---|---|---|---|---|---|---|
| Tabela (sem recorte) | 584,0 | 431,3 | 0,062 | 93,7% | 0,022 | 0,110 |
| dNBR antigo recortado | 122,1 | 314,8 | 0,084 | 93,7% | 0,094 | 0,377 |
| dNBR padrão (D7) | 122,1 | 314,8 | 0,085 | 93,7% | 0,094 | 0,378 |

O raster antigo de Pitangueiras cobria uma área muito maior que o município. Recortado, a concordância com o
MapBiomas sobe de 0,110 para 0,377 (meses D5). Nas análises por cobertura, a mudança foi desprezível (2.3).

### 2.9 Validação visual × Cobertura 2024
Os pontos foram sorteados na "área extra" (agrupamento − MapBiomas). A marcação D8 é **limiar divergente**, porque a
amostragem não usou dNBR.

| Conjunto | n | Agrícola | Fogo real | Inconclusivo | Nuvem | Associação rótulo × cobertura |
|---|---|---|---|---|---|---|
| Inicial (18 municípios) | 92 | 60 | 11 | 18 | 3 | p = 0,24 (Monte Carlo) |
| Complementar (reclassificado) | 98 | 63 | 10 | 22 | 3 | p = 0,098 (Monte Carlo) |

- No conjunto inicial, 46,7% dos pontos "agrícola" caíram em cana.
- Dos 11 "fogo real", 3 caíram em cana, 4 em vegetação nativa, 2 em pastagem e 2 em mosaico.

### 2.10 Decreto SP nº 68.805/2024 como referência independente (E4)
O decreto de 24/08/2024 declarou situação de emergência por incêndios florestais em 45 municípios, com base nas
ocorrências de 4 a 24/08/2024. É um ato administrativo da Defesa Civil, independente dos dois métodos, e não um mapa
de área queimada.

**19 dos 63 municípios estão no decreto:** Alumínio, Amparo, Bebedouro, Boa Esperança do Sul, Dourado, Ibitinga,
Jaú, Lucélia, Morro Agudo, Nova Granada, Pedregulho, Piracicaba, Pitangueiras, Pontal, Ribeirão Preto, Salmourão,
São José do Rio Preto, Sertãozinho e Urupês.

**a) Presença de agrupamento**

| Grupo | Com agrupamento | Sem agrupamento |
|---|---|---|
| No decreto | **19** | **0** |
| Fora do decreto | 33 | 11 |

Fisher p = 0,025.

**b) Métricas** (Mann-Whitney; AUC = chance de um município do decreto ter valor maior que um de fora)

| Métrica | Mediana decreto | Mediana fora | AUC | p | q (BH) |
|---|---|---|---|---|---|
| Nº de agrupamentos (63) | 2 | 1 | 0,71 | 0,007 | 0,067 |
| Nº de focos (63) | 25 | 17 | 0,65 | 0,069 | 0,31 |
| Área MapBiomas, km² (63) | 7,6 | 2,4 | 0,62 | 0,13 | 0,39 |
| Área dNBR, km² (63) | 96,4 | 57,3 | 0,54 | 0,66 | 0,94 |
| IoU agrupamento × MB (52 com agrupamento) | 0,027 | 0,010 | 0,53 | 0,75 | 0,94 |
| Recall (52 com agrupamento) | 59,4% | 55,9% | 0,48 | 0,86 | 0,94 |

Entre os 52 municípios com agrupamento, **nenhuma métrica separa** os do decreto dos de fora (q ≥ 0,94 em todas).

**c) Datas.** Entre os municípios com agrupamento, o que diz a coluna "Validação Temporal" da Tabela:
- **Do decreto:** os 19 têm algum evento dentro de 4–24/08, e **16 dos 19 têm todos os eventos dentro da janela**.
  As exceções são Sertãozinho (dias 1–23), Jaú (3–23) e Morro Agudo (18–28).
- **Fora do decreto:** 32 de 33 têm algum evento na janela e 26 de 33 têm todos.
- O MapBiomas Fogo é mensal e não permite essa checagem.

**d) Critério de positivo.**
- Antigo: 14/19 no decreto × 22/44 fora (Fisher p = 0,10).
- Recalculado (D4): 11/19 (58%) × 17/44 (39%) (p = 0,18).

**e) Cobertura por zona, decreto × fora** (agregado, % da área da zona)

| | B decreto | B fora | Z2 decreto | Z2 fora | Z3 decreto | Z3 fora |
|---|---|---|---|---|---|---|
| Cana | 44,5 | 34,8 | 62,4 | 45,0 | 75,3 | 72,5 |
| Vegetação nativa | 11,5 | 24,0 | 11,6 | 33,9 | 5,0 | 4,3 |

- Os municípios do decreto têm mais cana na paisagem.
- O padrão principal aparece nos dois grupos: a vegetação nativa fica empobrecida em Z3 (razão mediana 0,39 no
  decreto e 0,26 fora).
- Nenhuma das 36 comparações de razão entre os grupos sobrevive ao FDR (q = 1,0 em todas). A nativa em Z4 tem
  p = 0,037 sem correção, o que é só um indício.

**f) Volume de focos × agrupamento (F15).** O decreto acompanha o **volume de focos**, não o agrupamento em si.
- O menor número de focos em agosto entre os 19 do decreto é **8** (Alumínio). Os 11 sem agrupamento têm de 0 a 6
  focos.

| Variável | Decreto (sim / não) | Fora (sim / não) | Fisher p |
|---|---|---|---|
| Tem agrupamento | 19 / 0 | 33 / 11 | 0,025 |
| 8 focos ou mais em ago/24 | 19 / 0 | 28 / 16 | **0,0014** |
| Tem agrupamento, só entre os com 8 focos ou mais | 19 / 0 | 28 / 0 | 1,0 |

- Todos os 47 municípios com 8 focos ou mais formaram agrupamento. Com o mesmo volume de focos, o agrupamento não
  acrescenta nada para separar o decreto.

**g) Lucélia.** A coluna "Motivo" da Tabela Final diz "recall<50%", mas o Recall calculado é 100%. O F14 explica a
diferença: a área MapBiomas de Lucélia é de 0,0012 km² (cerca de 3 pixels), pequena demais para o Recall ser
avaliado. Com o F14, Lucélia deixa de ser positiva, e o critério antigo fica em 13/19 no decreto, como na planilha.

### 2.11 Tamanho das manchas em vegetação nativa (F11, 2024)
Manchas = componentes conexos (8-vizinhança) de cada zona dentro da vegetação nativa, nos 63 municípios. 0,54 ha e
1,4 ha são as áreas mínimas do MapBiomas Fogo Coleção 4.

| Zona | Nº de manchas | Área total (ha) | Mancha mediana (ha) | % da área em manchas < 0,54 ha | % da área em manchas < 1,4 ha | % da área em manchas > 100 ha |
|---|---|---|---|---|---|---|
| Z1 (dNBR e MapBiomas) | 11.578 | 19.920 | 0,16 | 6,4% | 12,8% | 27,6% |
| Z2 (só dNBR) | 74.846 | 118.075 | 0,08 | **6,2%** | **9,9%** | **65,2%** |
| Z3 (só MapBiomas) | 9.630 | 4.522 | 0,08 | 21,8% | 37,3% | 15,7% |

- A maior parte das manchas de Z2 é pequena (87,6% abaixo de 0,54 ha), mas elas somam pouca área. **65% da área de
  Z2 em nativa está em 81 manchas com mais de 100 ha.**
- Contando a mancha da zona inteira (todas as classes, como o MapBiomas aplica a área mínima), só 3,7% da área de Z2
  em nativa está em manchas abaixo de 0,54 ha, e 5,8% abaixo de 1,4 ha.
- **Leitura:** a área mínima de mapeamento do MapBiomas explica no máximo cerca de 10% da vegetação nativa
  detectada só pelo dNBR. O restante está em manchas grandes.
- Por município (Wilcoxon pareado, com FDR), Z2 tem menos área em manchas pequenas que Z3: mediana de 17% contra 31%
  abaixo de 0,54 ha e de 30% contra 63% abaixo de 1,4 ha (q < 0,001). Contra Z1 não há diferença (q ≥ 0,39).

### 2.12 Proximidade de focos INPE do "excesso" do F10 (F12)
Excesso = pixels de vegetação nativa sem fogo MapBiomas em jul–set com dNBR ≥ 0,27 (o mesmo conjunto do F10). A
medida é a fração a até 1 km de algum foco INPE de jul–set do mesmo ano (arquivo estadual, satélite de referência).
O controle é o mesmo número de pixels de vegetação nativa sem fogo MapBiomas, sorteados ao acaso no mesmo município,
999 vezes.

| | 2024 | 2023 |
|---|---|---|
| Área do excesso | 1.181 km² | 193 km² |
| Focos INPE jul–set | 6.633 | 980 |
| Excesso a ≤ 1 km de foco (agregado) | **17,7%** | 1,1% |
| Controle (média; IC 95%) | 7,6% (7,6–7,7) | 0,9% (0,9–1,0) |
| Razão excesso ÷ controle | **2,3** | 1,2 |
| p (sorteio, unilateral) | 0,001 | 0,001 |
| Mediana por município: excesso × controle | 44,5% × 14,1% | 0% × 0,3% |
| Wilcoxon pareado por município | p < 0,001 | p = 0,71 |

- **2024:** o excesso fica perto de focos 2,3 vezes mais do que o acaso, de forma consistente entre os municípios.
  Parte do excesso é compatível com **fogo não mapeado pelo MapBiomas**.
- **2023 (base fenológica):** quase não há diferença em relação ao controle (razão 1,2), e por município não há
  diferença nenhuma (p = 0,71).
- Mesmo em 2024, **82% do excesso está a mais de 1 km de qualquer foco**. Esse restante é compatível com o estresse da
  seca ou com fogo que o satélite de referência não registrou. Este teste não separa esses dois casos.

### 2.13 Regiões 6 e 7 da Mata Atlântica no MapBiomas Fogo (F13)
- **O mecanismo** está no código oficial da Coleção 4 (`export_col4_masks-regions_lulc9.js`, repositório público
  `mapbiomas/brazil-fire`). Nas regiões 6 e 7 da Mata Atlântica, o fogo é descartado sobre as classes 19, 20, 39 e
  41 (lavouras temporárias, cana, soja e outras temporárias).
- **Earth Engine:** o contorno das cenas da região 7 na coleção de trabalho do MapBiomas Fogo contém **Apiaí** e
  **Barra do Chapéu**. Os dois estão entre os 11 sem agrupamento. Nenhuma cena da região 6 foi encontrada, e as cenas
  da região 7 lidas vão de 1985 a 2012.
- **Teste empírico:** 53 dos 63 municípios têm queima do MapBiomas sobre cana, então não estão sob a máscara. Os 10
  restantes têm pouca ou nenhuma cana, e o teste não consegue descartá-los: Alumínio, Amparo, Apiaí, Barra do Chapéu,
  Barra do Turvo, Guarulhos, Iporanga, Registro, Santana de Parnaíba e Suzano.
- **A estratificação não muda** sem os municípios das regiões 6/7, nem sem os 2 do Earth Engine, nem sem os 10 do
  teste empírico (recorte mais conservador):

| Razão mediana (IC 95%) | Todos | Sem os 2 (Earth Engine) | Sem os 10 (teste empírico) |
|---|---|---|---|
| Nativa em Z3 | 0,29 (0,22–0,38) | 0,29 (0,22–0,38) | 0,29 (0,23–0,38) |
| Cana em Z3 | 1,33 (1,18–1,49) | 1,34 (1,19–1,50) | 1,35 (1,26–1,50) |
| Cana em Z2 | 1,33 (1,17–1,46) | 1,35 (1,18–1,50) | 1,39 (1,19–1,54) |
| Nativa em Z2 | 0,89 (0,63–1,04) | 0,89 (0,70–1,04) | 0,89 (0,70–1,03) |

---

## Parte 3 — Textos prontos

### 3.1 Mensagem central
> As áreas que só um dos métodos detecta têm composição de cobertura diferente. O que só o MapBiomas Fogo mapeia está
> concentrado em cana-de-açúcar e quase não inclui vegetação nativa. O que só a severidade dNBR mapeia mantém uma
> fração de vegetação nativa próxima à do município. O padrão se repete em todas as sensibilidades testadas,
> inclusive na Coleção 5 do MapBiomas Fogo. **[a discutir: isso sustenta a complementaridade]**

### 3.2 Resumo (~250 palavras)
> Comparamos duas abordagens independentes de mapeamento de queimadas em 63 municípios paulistas no pico de focos de
> agosto de 2024. A primeira combina o agrupamento espaço-temporal de focos de calor (ST-DBSCAN) à severidade
> espectral (dNBR, Sentinel-2). A segunda é o MapBiomas Fogo (Coleção 4). Para entender onde os métodos concordam e
> discordam, estratificamos as zonas de concordância, as exclusivas de cada método e os polígonos dos agrupamentos
> pelas classes do MapBiomas Cobertura (Coleção 10.1).
>
> A cana-de-açúcar ocupa 37,7% da área estudada, mas responde por 66,0% da concordância e por 73,7% da área
> detectada só pelo MapBiomas, com enriquecimento mediano de 1,33 (IC 95% 1,18–1,49) nesta zona. A vegetação nativa
> (20,2% da área) é rara na zona exclusiva do MapBiomas (razão 0,29; IC 0,23–0,38) e mantém proporção próxima à do
> município na zona exclusiva do dNBR (0,89; IC 0,63–1,04).
>
> O padrão se repete com a Cobertura de 2023, com o MapBiomas restrito a agosto, com a Coleção 5 do MapBiomas Fogo e
> sem os municípios sob a máscara de lavouras do MapBiomas Fogo. A área mínima de mapeamento explica no máximo cerca
> de 10% da vegetação nativa detectada só pelo dNBR. Em 2024, a vegetação nativa com mudança espectral e sem fogo
> mapeado ficou perto de focos de calor 2,3 vezes mais do que o acaso, o que não ocorreu em 2023.
> Os 19 municípios da amostra incluídos no decreto estadual de emergência por incêndios (Decreto 68.805/2024)
> tiveram ao menos 8 focos em agosto e formaram agrupamento. Em 16 deles, os eventos caíram inteiramente na janela
> oficial de 4 a 24 de agosto, verificação que a resolução mensal do MapBiomas não permite.
>
> Uma auditoria da comparação original mostrou que o teste de significância comparava o agrupamento ao dNBR. Refeito
> contra o MapBiomas, nenhum município permanece significativo após correção para comparações múltiplas.
>
> Os resultados indicam que **[a discutir]** cada método capta porções diferentes da paisagem afetada.

### 3.3 Método — texto quase pronto
> **Área e período.** Foram analisados 63 municípios do estado de São Paulo (30 da amostra original e 33
> acrescentados por anomalia de focos), em agosto de 2024.
>
> **Agrupamento de focos.** Os focos de calor do INPE foram agrupados pelo ST-DBSCAN (raio espacial de 3 km, janela
> temporal de 1 dia, mínimo de 4 focos). O polígono de cada agrupamento é a união dos buffers de 3 km em torno dos
> focos, recortada no limite municipal do IBGE (2024).
>
> **Severidade.** A severidade foi medida pelo dNBR entre composições de mediana Sentinel-2 SR de julho e setembro de
> 2024 (bandas B8 e B12), em grade de 20 m. Considerou-se queimado o pixel com dNBR ≥ 0,27, limite inferior da
> classe de severidade moderada-baixa (Key & Benson, 2006).
>
> **Referências.** Foram usados o MapBiomas Fogo Coleção 4 (mensal), nos meses entre as datas das imagens pré e
> pós-fogo, e o MapBiomas Cobertura Coleção 10.1 (2024). Ambos foram reamostrados para a grade do dNBR por vizinho
> mais próximo.
>
> **Zonas.** Cada município foi dividido em zonas: concordância (dNBR e MapBiomas), exclusiva do dNBR, exclusiva do
> MapBiomas e polígono do agrupamento. A composição de cada zona foi comparada à do município pela razão de
> enriquecimento (participação do grupo na zona ÷ participação no município). Usou-se o município como unidade
> amostral, a mediana entre municípios com IC 95% por bootstrap (10.000 reamostragens), o teste de Wilcoxon pareado
> e a correção de Benjamini–Hochberg.
>
> **Sensibilidades.** Foram testados a Cobertura de 2023; o MapBiomas restrito a agosto; o MapBiomas Fogo Coleção 5;
> o limiar de dNBR 0,10; os raios de 0,5 a 3 km para o polígono; a exclusão dos municípios sob a máscara de lavouras
> das regiões 6 e 7 da Mata Atlântica do MapBiomas Fogo; e o Recall só com área MapBiomas de ao menos 16 pixels de
> 30 m.
>
> **Origem da vegetação nativa só detectada pelo dNBR.** Fez-se um controle fenológico com o mesmo cálculo em 2023.
> Mediu-se o tamanho das manchas (componentes conexos, 8-vizinhança) diante das áreas mínimas do MapBiomas Fogo
> (0,54 e 1,4 ha). Mediu-se a proximidade (≤ 1 km) dos focos INPE de julho a setembro, contra um controle de 999
> sorteios de pixels de vegetação nativa no mesmo município.
>
> **Referência externa.** Usou-se a lista de municípios do Decreto Estadual nº 68.805/2024, com os testes de Fisher e
> Mann-Whitney. O volume de focos e a presença de agrupamento foram testados separadamente.
>
> **Reprodutibilidade.** Antes da análise, o notebook reproduziu exatamente os números da comparação original
> (63/63 áreas, 52/52 polígonos, 52/52 p-valores). Ele está disponível publicamente.

### 3.4 Resultados — frases prontas
- "Na área total dos 63 municípios, a cana-de-açúcar ocupa 37,7%, mas responde por 66,0% da área detectada pelos
  dois métodos, 50,1% da detectada apenas pelo dNBR e 73,7% da detectada apenas pelo MapBiomas Fogo."
- "Nas duas zonas exclusivas, a cana-de-açúcar fica acima de sua participação no município (razão mediana 1,33 em
  ambas, IC 95% acima de 1)."
- "A vegetação nativa, 20,2% da área total, representa 4,6% da zona detectada apenas pelo MapBiomas (razão mediana
  0,29; IC 95% 0,23–0,38) e 27,4% da zona detectada apenas pelo dNBR (razão 0,89; IC 0,63–1,04)."
- "Considerando toda a área mapeada pelo MapBiomas Fogo, a cana-de-açúcar soma 69,2% (razão 1,27; IC 1,19–1,38) e a
  vegetação nativa 10,5% (razão 0,63; IC 0,51–0,74)."
- "Dos 63 testes de enriquecimento, 44 permanecem significativos após a correção de Benjamini–Hochberg."
- "O padrão se mantém com a Cobertura de 2023, com o MapBiomas restrito a agosto e com a Coleção 5 do MapBiomas Fogo,
  cuja área queimada em agosto difere da Coleção 4 em −0,19% (mediana por município). Na Coleção 5, a razão da
  vegetação nativa na zona exclusiva do MapBiomas é 0,19 (IC 0,13–0,33)."
- "Com limiar de dNBR mais permissivo (0,10), a vegetação nativa passa a ficar enriquecida na zona exclusiva do dNBR
  (razão 1,28; IC 1,16–1,38)."
- "A concordância entre os métodos (IoU) não difere dentro e fora das áreas de cana no cenário principal (mediana
  0,20 × 0,21; Wilcoxon p = 0,36)."
- "Na vegetação nativa sem fogo mapeado pelo MapBiomas, a fração de pixels acima do limiar foi de 2,4% em 2023
  (mediana por município) e de 9,4% em 2024."
- "Os 19 municípios da amostra incluídos no Decreto Estadual nº 68.805/2024 tiveram ao menos 8 focos em agosto
  (Fisher p = 0,0014 para 8 focos ou mais) e formaram agrupamento. Entre municípios com esse volume de focos, todos
  formaram agrupamento. Em 16 dos 19, os eventos do agrupamento ocorreram inteiramente na janela oficial de 4 a 24 de
  agosto."
- "A área mínima de mapeamento do MapBiomas Fogo explica pouco da vegetação nativa detectada apenas pelo dNBR: 6,2%
  dessa área está em manchas menores que 0,54 ha e 9,9% em manchas menores que 1,4 ha. 65% está em manchas com mais
  de 100 ha."
- "Em 2024, 17,7% da vegetação nativa com dNBR ≥ 0,27 e sem fogo no MapBiomas estava a até 1 km de um foco INPE,
  contra 7,6% esperados ao acaso (razão 2,3; p = 0,001). Em 2023 a razão foi de 1,2, sem diferença por município
  (p = 0,71)."
- "Excluir os municípios sob a máscara de lavouras das regiões 6 e 7 da Mata Atlântica do MapBiomas Fogo não altera
  as razões de enriquecimento (vegetação nativa na zona exclusiva do MapBiomas: 0,29 com e sem eles)."
- "Entre os municípios com agrupamento, nenhuma métrica de área ou concordância distinguiu os incluídos no decreto
  (q ≥ 0,94)."
- "Contra o MapBiomas, o teste de permutação indicou p < 0,05 em 8 de 52 municípios (polígono recortado), nenhum
  após a correção de Benjamini–Hochberg."

### 3.5 Discussão — linhas possíveis **[todas a discutir]**
1. **Complementaridade por tipo de cobertura.** O MapBiomas sozinho concentra-se em áreas de cana, e o dNBR sozinho
   alcança mais vegetação nativa. Uma combinação dos dois cobriria mais tipos de paisagem. O padrão resiste à troca
   de coleção, de ano de cobertura e de janela.
2. **Cautela com "só dNBR".** O dNBR mede mudança espectral entre julho e setembro e pode captar colheita e outras
   mudanças agrícolas. Z2 deve ser tratada como "mudança detectada, não confirmada como fogo", e não como "fogo que o
   MapBiomas perdeu".
   - O controle fenológico ajuda: em 2023, só ~2,5% da vegetação nativa sem fogo passou do limiar. Em 2024 foram
     9,4% (mediana) e 17,8% (agregado).
   - Não é efeito da área mínima do MapBiomas (F11): cerca de 90% dessa vegetação nativa está em manchas acima de
     1,4 ha, e 65% em manchas acima de 100 ha.
   - Parte parece fogo não mapeado (F12): em 2024, o excesso fica perto de focos 2,3 vezes mais do que o acaso, o que
     não acontece em 2023. Mas 82% do excesso de 2024 está a mais de 1 km de qualquer foco, e isso é compatível com o
     estresse da seca ou com fogo não registrado pelo satélite de referência.
   - **Síntese:** a vegetação nativa só detectada pelo dNBR em 2024 mistura fogo não mapeado pelo MapBiomas e mudança
     não ligada a fogo detectado. A proporção de cada um não é determinável com esses dados.
   - O limiar 0,10 amplia esse efeito: a nativa fica enriquecida em Z2.
   - A validação visual **não** amostrou Z2, e sim agrupamento − MapBiomas.
3. **Resolução temporal e o decreto.** O agrupamento data cada evento em dias. O MapBiomas é mensal. A coincidência
   com a janela oficial do decreto (16/19 inteiramente dentro de 4–24/08) mostra uma informação que só o agrupamento
   fornece. O decreto acompanha o **volume de focos** (8 ou mais em agosto), e não a extensão nem a qualidade do
   agrupamento. Com o mesmo volume de focos, o agrupamento não acrescenta poder de separação. Isso é coerente com um
   ato administrativo que registra ocorrências, e não áreas.
4. **Escolha do raio do polígono.** O Recall cresce com o raio (14% → 57%), mas a IoU tem máximo em 1 km. O raio de
   3 km favorece cobrir o MapBiomas, à custa da forma.
5. **Auditoria como contribuição.** A revisão do teste de significância (36 → 28 positivos, nenhum p sobrevivendo ao
   FDR) e a reprodução exata dos números originais mostram transparência metodológica.

### 3.6 Limitações (texto quase pronto)
- O dNBR é um composto de mediana de julho × setembro: delimita a mudança, mas não a data.
- As zonas "só dNBR" incluem colheita, outras mudanças não relacionadas a fogo e, em 2024, possivelmente estresse
  hídrico (F10). A proximidade de focos (F12) mostra que parte é fogo, mas não quanto.
- O F12 usa só os focos do satélite de referência e uma distância fixa de 1 km. Fogo pequeno ou breve pode não ter
  foco registrado.
- O limite das regiões 6 e 7 do MapBiomas Fogo não é publicado. Ele foi inferido pelo contorno das cenas no Earth
  Engine (2 municípios, região 7) e por um teste empírico conservador (10 municípios).
- Cobertura e Fogo têm 30 m e foram reamostrados para 20 m.
- A unidade amostral é o município (n ≤ 63). Os resultados são descritivos, sem inferência causal.
- A amostra de 63 foi escolhida por anomalia de focos em agosto/2024 e por isso é enviesada para municípios com fogo.
  Isso vale também para a comparação com o decreto.
- O decreto é um ato administrativo, não verdade de campo.
- A validação visual não mostrou associação clara entre rótulo e cobertura (p = 0,24 e 0,098). Ela foi amostrada na
  área agrupamento − MapBiomas, sem limiar de dNBR, e por isso não descreve Z2.
- O teste de permutação contra o MapBiomas não tem poder para municípios individuais após a correção para múltiplos
  testes.

### 3.7 Figuras e tabelas sugeridas
| Peça | Arquivo | Uso |
|---|---|---|
| Figura 1 | `08_figuras/F1_composicao_zonas_barras_100.png` | Composição de B, Z1, Z2 e Z3 |
| Figura 2 | `08_figuras/F2_enriquecimento_ic95.png` | Enriquecimento com IC 95% |
| Figura 3 | `08_figuras/F3_mapa_pitangueiras_original.png` | Mapa-exemplo |
| Tabela 1 | Seção 2.2 deste relatório | Enriquecimento resumido |
| Tabela 2 | Seção 2.3 deste relatório | Sensibilidades |
| Tabela 3 | Seção 2.10 c) e f) | Decreto × volume de focos, agrupamento e datas |
| Tabela 4 | Seções 2.11 e 2.12 | Origem da vegetação nativa só detectada pelo dNBR |
| Suplementar | `criterio_recalculado_lado_a_lado.csv` | Revisão do critério |

---

## Parte 4 — O que **não** afirmar
- Que o dNBR "detecta fogo que o MapBiomas não detecta". Z2 pode incluir colheita e estresse de seca (F10).
- Que a validação visual mede Z2. Ela mediu agrupamento − MapBiomas.
- O resumo "55% agrícola / 24% fogo real / 19% inconclusivo / 2% nuvem" da validação visual. A origem não foi
  encontrada, e os arquivos atuais dão 65/12/20/3 (92 pontos) e 64/10/22/3 (98).
- Que um método é "mais preciso", porque não há verdade de campo.
- Que o decreto "valida" as áreas mapeadas ou o agrupamento. Ele acompanha o volume de focos; o agrupamento não
  acrescenta nada com o mesmo volume (F15).
- Que a vegetação nativa só detectada pelo dNBR "é fogo" ou "é seca". Os dados mostram uma mistura das duas coisas,
  sem proporção determinável (F12).
- Que algum município é individualmente significativo contra o MapBiomas (nenhum sobrevive ao FDR).
- Relação causal entre cultura e fogo.
- Os p-valores antigos da Tabela como "significância contra o MapBiomas".

---

## Parte 5 — Pendências
1. **Edital da 9ª edição:** falta saber o formato, o limite de palavras e as seções exigidas, para ajustar o texto.
2. **Decidir com a orientadora:**
   - quanto espaço dar à revisão do critério (D4) e ao decreto;
   - como apresentar a síntese F10/F11/F12 (fogo não mapeado + mudança sem fogo detectado).
3. **Revisar os rascunhos da Parte 3**, sobretudo os trechos marcados **[a discutir]**.
4. **Juntar a branch `estratificacao-cobertura-etapa0` à `main`** do repositório.

## Arquivos
- **Drive:** `Vida acadêmica /Pesquisa_Cientifica_Fev26Out27/04_Resultados_dos_Codigos/estratificacao_cobertura_premio_mapbiomas/`
  - `RELATORIO.md`, CSVs e figuras;
  - `adendo4/RELATORIO_ADENDO4.md`;
  - `e4_decreto_68805/RELATORIO_E4.md`;
  - `adendo5/RELATORIO_ADENDO5.md`.
- **Repositório:** `estratificacao_cobertura_premio_mapbiomas/` na branch `estratificacao-cobertura-etapa0`
  - notebooks, `ETAPA0_AUDITORIA.md` e este relatório.
