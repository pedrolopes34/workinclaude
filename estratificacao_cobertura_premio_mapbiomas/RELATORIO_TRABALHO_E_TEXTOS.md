# Estratificação por Cobertura — o que foi feito e o que dá para escrever

**Pesquisa PIBIC/CNPq (UNESP Tupã).** Agrupamento espaço-temporal de focos de calor (ST-DBSCAN) + severidade dNBR
(Sentinel-2), comparados ao MapBiomas Fogo em 63 municípios de SP, agosto/2024. Destino: Prêmio MapBiomas (9ª ed.),
enquadramento de **complementaridade entre métodos**.

Todos os números abaixo vêm do `RELATORIO.md` gerado pelo notebook no Drive, execução de 27/11/2026, cenário
principal salvo indicação. Nenhum número foi estimado ou arredondado de memória.

---

## Parte 1 — O que foi feito

### 1.1 Auditoria prévia (Etapa 0)
Antes de qualquer análise nova, conferimos como a Tabela Final Holística foi gerada. Relatório completo em
`ETAPA0_AUDITORIA.md`. Achados principais:

| Item | Achado | Como foi confirmado |
|---|---|---|
| Limiar de dNBR | **0,27** (não 0,10) | Área dNBR bate 63/63 com os CSVs da Tarefa 3; conferido pixel a pixel em Trabiju |
| Recall | Fração da área MapBiomas coberta pelo **polígono do cluster** | Fórmula reproduzida em 52/52 |
| Polígono do cluster | Buffer de eps (3 km) sobre os focos, medido dentro do retângulo do raster dNBR | Reproduzido em 52/52 (erro máx. 0,66%) |
| p-valor da Tabela | Permutação do IoU **cluster × dNBR**, não cluster × MapBiomas | Valores conferem com a `tarefa2` |
| MapBiomas Fogo | Coleção 4, agosto/2024 | Raster binário por município |
| Janelas | Clusters e MapBiomas: agosto/2024; dNBR: julho × setembro/2024 | Código do 08_11 |

### 1.2 Decisões metodológicas aprovadas
- **D1** Limiar dNBR = 0,27 (limite inferior da classe moderada-baixa; Key & Benson, 2006).
- **D2** Grade = 20 m nativa de cada dNBR; Cobertura e Fogo reamostrados para ela (vizinho mais próximo).
- **D3** Os 11 municípios sem cluster: rótulo único "sem agrupamento em agosto de 2024".
- **D4** Novo teste de permutação cluster × MapBiomas Fogo, com o procedimento original sem alteração.
- **D5** Zonas Z1–Z3 com os meses do MapBiomas entre as datas reais das imagens pré e pós (principal); agosto
  isolado como sensibilidade.
- **D6** Polígono do cluster reconstruído e conferido contra a Tabela antes de qualquer análise; sensibilidade
  com buffers de 1, 2 e 3 km.
- **D7** Pitangueiras: versão paralela do dNBR no formato padrão (recortado no município).
- **D8** Validação visual: verificar o limiar usado na amostragem.

### 1.3 A análise
Para cada município, a área foi dividida em zonas:
- **B** — município inteiro (linha de base);
- **Z1** — dNBR ≥ 0,27 **e** MapBiomas Fogo (concordância);
- **Z2** — só dNBR;
- **Z3** — só MapBiomas;
- **Z4** — polígono do cluster ST-DBSCAN (52 municípios).

Em cada zona, medimos a composição pelas classes do **MapBiomas Cobertura Coleção 10.1** (2024; 2023 como
sensibilidade), agrupadas em 9 grupos. Para cada grupo e zona: razão de enriquecimento
(% na zona ÷ % no município), mediana entre municípios, IC 95% por bootstrap (10.000 reamostragens) e Wilcoxon
pareado. **Unidade amostral = município.**

Tudo roda num notebook do Colab, comentado célula a célula e à prova de erro, publicado em
`estratificacao_cobertura_premio_mapbiomas/` no repositório.

### 1.4 Checagens (todas passaram)
- Área dNBR ≥ 0,27 e área MapBiomas reproduzem a Tarefa 3 em **63/63** municípios (tolerância 0,01 km²).
- "Área ST-DBSCAN" reproduzida em **52/52** (erro máximo 0,66%).
- Teste de permutação original reproduzido: **52/52** p-valores idênticos (mesma ordem e semente).
- Soma das classes = área da zona (diferença ~10⁻¹²%); nenhum pixel sem classe no cenário principal.
- Datas das imagens pré/pós confirmadas em **63/63** municípios.
- Asset mensal do Fogo = mesmo produto da Tabela: diferença de área mediana de 0,30% em agosto.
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

### 2.2 Enriquecimento (mediana entre municípios, IC 95%)

| Grupo | Z1 (n=61) | Z2 (n=63) | Z3 (n=61) | Z4 (n=52) |
|---|---|---|---|---|
| Cana-de-açúcar | 1,25 (1,14–1,38) | 1,33 (1,17–1,46) | 1,33 (1,18–1,49) | 1,04 (1,01–1,07) |
| Vegetação nativa | 0,80 (0,64–0,91) | 0,89 (0,63–1,04) | **0,29 (0,23–0,38)** | 1,03 (0,94–1,11) |
| Pastagem | 0,36 (0,24–0,55) | 0,13 (0,10–0,20) | 0,43 (0,25–0,65) | 0,95 (0,75–1,09) |
| Outras temporárias | 0,61 (0,42–0,74) | 1,05 (0,91–1,24) | 1,37 (1,08–1,71) | 1,10 (0,94–1,15) |
| Mosaico de usos | 0,84 (0,76–0,99) | 0,64 (0,58–0,78) | 0,82 (0,69–1,01) | 1,01 (0,98–1,05) |

Razão > 1: o grupo aparece mais na zona do que no município; < 1: aparece menos. Tabela completa com p-valores
(Wilcoxon e FDR) em `resumo_enriquecimento.csv`.

### 2.3 Sensibilidade
- **Cobertura 2023 no lugar de 2024:** razões praticamente iguais (Cana Z1 1,23; Z2 1,35; Z3 1,35).
- **MapBiomas só de agosto:** mesmo padrão. A Cana segue enriquecida (Z1 1,14; Z2 1,38; Z3 1,15) e a vegetação
  nativa segue rara em Z3 (0,21).
- **Pitangueiras, dNBR antigo × padrão:** maior mudança na mediana da razão = 0,005. Recortar o raster antigo no
  município reduz a área dNBR ≥ 0,27 de 584,0 para 121,9 km².

### 2.4 IoU dNBR × MapBiomas dentro e fora da Cana (55 municípios)
Os valores de IoU são **medianas entre municípios** (os 55 que têm as duas situações). Para comparação, o IoU
agregado (soma das interseções ÷ soma das uniões dos 55) também aparece na tabela.

| Cenário | Mediana dentro da cana | Mediana fora da cana | Wilcoxon (pareado) | Agregado dentro | Agregado fora |
|---|---|---|---|---|---|
| Principal (meses D5) | 0,200 | 0,214 | p = 0,36 | 0,236 | 0,160 |
| Só agosto | 0,025 | 0,045 | p = 0,036 | 0,088 | 0,052 |

Mediana e agregado apontam em direções opostas (o agregado é dominado pelos municípios com mais área). O texto
deve dizer qual dos dois está reportando.

### 2.5 Polígono do cluster: sensibilidade ao raio (mediana entre municípios)
| Buffer | Recall MapBiomas | IoU cluster × MapBiomas |
|---|---|---|
| 1 km | 29,8% | 0,027 |
| 2 km | 45,7% | 0,020 |
| 3 km (o da Tabela) | 57,7% | 0,016 |

### 2.6 D4 — significância contra o MapBiomas (tabela nova)
- O procedimento original reproduziu os p da Tabela (cluster × dNBR) em **52/52** municípios.
- Com o MapBiomas como referência: p < 0,05 em **11 de 52** municípios com cluster.
- Critério "positivo" (Recall ≥ 50% ou p < 0,05): **36/63 no antigo → 28/63 no recalculado.** Oito municípios
  mudaram, todos de positivo para negativo: Altinópolis, Sertãozinho, Adamantina, Andradina, Rio Claro, Bebedouro,
  Piracicaba e Miguelópolis. Tabela lado a lado em `criterio_recalculado_lado_a_lado.csv`. A Tabela Final Holística
  não foi alterada.
- **Após correção de Benjamini–Hochberg (FDR) sobre os 52 testes:** **nenhum** município fica com q < 0,05 (menor
  q = 0,17). Versão com o cluster sem recorte (a que reproduz a Tabela). A versão com o cluster recortado no
  município (F2) entra na próxima execução do notebook (seção 10.2).
- **Testes de enriquecimento (Wilcoxon), cenário principal:** 63 testes (9 grupos × 7 zonas), 45 com p < 0,05 e
  **44 com q < 0,05** após BH. Só Z1–Z4: 36 testes, 25 com p < 0,05 e 24 com q < 0,05.

### 2.7 Validação visual × Cobertura 2024
Pontos sorteados na "área extra" (cluster − MapBiomas). Marcação D8: **limiar divergente**, porque a amostragem
não usou dNBR.

| Conjunto | n | Agrícola | Fogo real | Inconclusivo | Nuvem | Associação rótulo × cobertura |
|---|---|---|---|---|---|---|
| Inicial (18 municípios) | 92 | 60 | 11 | 18 | 3 | p = 0,24 (Monte Carlo) |
| Complementar (reclassificado) | 98 | 63 | 10 | 22 | 3 | p = 0,098 (Monte Carlo) |

No conjunto inicial, 46,7% dos pontos "agrícola" caíram em Cana; dos 11 "fogo real", 3 em Cana, 4 em vegetação
nativa, 2 em Pastagem e 2 em Mosaico.

---

## Parte 3 — O que dá para produzir em texto

Os rascunhos abaixo são descritivos e usam só os números acima. Frases interpretativas aparecem marcadas como
**[a discutir]**, para você decidir com a orientadora.

### 3.1 Mensagem central (uma frase)
> As áreas que só um dos métodos detecta têm composição de cobertura diferente: o que só o MapBiomas Fogo mapeia está
> concentrado em cana-de-açúcar e quase não inclui vegetação nativa, enquanto o que só a severidade dNBR mapeia
> mantém uma fração de vegetação nativa próxima à do município. **[a discutir: isso sustenta a complementaridade]**

### 3.2 Resumo (esqueleto, ~200 palavras)
> Comparamos duas abordagens independentes de mapeamento de queimadas, o agrupamento espaço-temporal de focos de
> calor (ST-DBSCAN) combinado à severidade espectral (dNBR, Sentinel-2), e o MapBiomas Fogo (Coleção 4), em 63
> municípios paulistas no pico de focos de agosto de 2024. Para entender onde os métodos concordam e discordam,
> estratificamos as zonas de concordância (dNBR e MapBiomas), as exclusivas de cada método e os polígonos dos
> agrupamentos pelas classes do MapBiomas Cobertura (Coleção 10.1). A cana-de-açúcar, que ocupa 38% da área
> estudada, representa 66% da concordância e 74% da área detectada só pelo MapBiomas, com enriquecimento mediano de
> 1,33 (IC 95% 1,18–1,49) nesta zona. A vegetação nativa (20% da área) é rara na zona exclusiva do MapBiomas
> (razão 0,29; IC 0,23–0,38) e mantém proporção próxima à do município na zona exclusiva do dNBR (0,89; IC
> 0,63–1,04). O padrão se repete com a Cobertura de 2023 e com o MapBiomas restrito a agosto. Uma auditoria da
> comparação original mostrou que o teste de significância testava o agrupamento contra o dNBR; refeito contra o
> MapBiomas, 11 de 52 municípios são significativos. Os resultados indicam que **[a discutir]** cada método capta
> porções diferentes da paisagem afetada.

### 3.3 Método — o que já pode ser redigido
- **Área e período:** 63 municípios de SP (30 da amostra original + 33 novos), agosto/2024; dNBR com composições
  de mediana Sentinel-2 SR de julho × setembro/2024 (B8/B12), grade de 20 m.
- **Agrupamento:** ST-DBSCAN (eps espacial 3 km, eps temporal 1 dia, min_samples 4) sobre focos INPE; polígono =
  buffer de 3 km dissolvido.
- **Referência:** MapBiomas Fogo Coleção 4 (mensal); Cobertura Coleção 10.1 (2024; 2023 como sensibilidade).
  Asset IDs no relatório técnico.
- **Zonas e estatística:** como em 1.3 (Z1–Z4, enriquecimento, bootstrap, Wilcoxon, unidade = município).
- **Reprodutibilidade (diferencial):** notebook público; reprodução exata dos números da Tabela Final antes da
  análise (63/63 áreas, 52/52 polígonos, 52/52 p-valores).

### 3.4 Resultados — frases prontas
- "Na área total dos 63 municípios, a cana-de-açúcar ocupa 37,7%, mas responde por 66,0% da área detectada pelos
  dois métodos, 50,1% da detectada apenas pelo dNBR e 73,7% da detectada apenas pelo MapBiomas Fogo."
- "Em todas as zonas de discordância, a cana-de-açúcar está acima de sua participação no município (razão mediana
  1,33 em ambas as zonas exclusivas, IC 95% acima de 1)."
- "A vegetação nativa, 20,2% da área total, representa 4,6% da zona detectada apenas pelo MapBiomas (razão mediana
  0,29; IC 95% 0,23–0,38) e 27,4% da zona detectada apenas pelo dNBR (razão 0,89; IC 0,63–1,04)."
- "A concordância entre os métodos (IoU) não difere dentro e fora das áreas de cana no cenário principal (0,20 ×
  0,21; Wilcoxon p = 0,36)."
- "Os padrões se mantêm com a Cobertura de 2023 e com o MapBiomas restrito a agosto."

### 3.5 Discussão — linhas possíveis **[todas a discutir]**
1. **Complementaridade por tipo de cobertura.** O MapBiomas sozinho concentra-se em áreas de cana; o dNBR sozinho
   alcança mais vegetação nativa. Uma combinação dos dois cobriria mais tipos de paisagem.
2. **Cautela com "só dNBR".** O dNBR mede mudança espectral entre julho e setembro e pode captar colheita e outras
   mudanças agrícolas. Z2 deve ser tratada como "mudança detectada, não confirmada como fogo", não como "fogo que o
   MapBiomas perdeu". **Atenção:** a validação visual **não** amostrou Z2. Ela amostrou a área do **cluster menos
   o MapBiomas** (polígono do agrupamento − MapBiomas Fogo, sem usar dNBR). Os 60 de 92 pontos "agrícolas" valem para
   essa área, não para Z2. O controle fenológico F10 (dNBR em vegetação nativa sem fogo) é o que trata de Z2.
3. **Resolução temporal.** O agrupamento data cada evento em dias; o MapBiomas é mensal. Isso já está na Tabela
   Final (validação temporal) e reforça a complementaridade.
4. **Auditoria como contribuição.** A revisão do teste de significância (36 → 28 municípios positivos) mostra
   transparência metodológica.

### 3.6 Limitações (texto quase pronto)
- dNBR é um composto de mediana de julho × setembro: delimita, mas não data, a mudança.
- Zonas "só dNBR" incluem colheita e outras mudanças não relacionadas a fogo.
- Cobertura e Fogo têm 30 m; foram reamostrados para 20 m.
- Unidade amostral = município (n ≤ 63); resultados descritivos, sem inferência causal.
- A validação visual não mostrou associação clara entre rótulo e cobertura (p = 0,24 e 0,098). Ela foi amostrada
  na área cluster − MapBiomas, sem limiar de dNBR, e por isso não descreve Z2.
- A origem do resumo "55% agrícola / 24% fogo real / 19% inconclusivo / 2% nuvem" (registrado em
  `CONTEXTO_PROJETO.md`, 07/08) **não foi encontrada**. Nenhum arquivo de rótulos no Drive reproduz esses
  números, nem por contagem, nem ponderado pela área da mancha, nem pela média por município, nem no subconjunto
  com coordenadas. Os arquivos atuais dão 65/12/20/3 (92 pontos) e 64/10/22/3 (98 reclassificados). Não usar o
  55/24/19/2 no texto.

### 3.7 Figuras e tabelas sugeridas
| Peça | Arquivo | Uso |
|---|---|---|
| Figura 1 | `08_figuras/F1_composicao_zonas_barras_100.png` | Composição de Z1, Z2, Z3 e B |
| Figura 2 | `08_figuras/F2_enriquecimento_ic95.png` | Enriquecimento com IC 95% |
| Figura 3 | `08_figuras/F3_mapa_pitangueiras_original.png` | Mapa-exemplo |
| Tabela 1 | Seção 2.2 deste relatório | Enriquecimento resumido |
| Tabela 2 | `criterio_recalculado_lado_a_lado.csv` | Revisão do critério (suplementar) |

### 3.8 O que **não** afirmar
- Que o dNBR "detecta fogo que o MapBiomas não detecta" (Z2 pode incluir colheita; ver F10).
- Que a validação visual mede Z2 (ela mediu cluster − MapBiomas).
- O resumo 55/24/19/2 da validação visual (origem não encontrada).
- Que um método é "mais preciso" (não há verdade de campo).
- Relação causal entre cultura e fogo.
- Os p-valores antigos da Tabela como "significância contra o MapBiomas".

---

## Parte 4 — Pendências
0. **Adendo 4:** a seção 10 do notebook (F2, F3, F7, F8, E2, F10, D4 com recorte e Pitangueiras recortada) precisa
   rodar no Colab. Os resultados saem em `adendo4/RELATORIO_ADENDO4.md`. **E4 (Decreto SP 68.805/2024)** não foi
   feito: falta a especificação da análise.
1. **Edital da 9ª edição:** formato, limite de palavras e seções exigidas. Falta para ajustar o texto.
2. **Decisão com a orientadora:** quanto espaço dar à revisão do critério (D4).
3. **Revisar os rascunhos da Parte 3**, sobretudo os trechos marcados **[a discutir]**.
4. **Juntar a branch `estratificacao-cobertura-etapa0` à `main`** do repositório.

## Arquivos
- **Drive:** `Vida acadêmica /Pesquisa_Cientifica_Fev26Out27/04_Resultados_dos_Codigos/estratificacao_cobertura_premio_mapbiomas/`
  (`RELATORIO.md`, CSVs, figuras).
- **Repositório:** `estratificacao_cobertura_premio_mapbiomas/` na branch `estratificacao-cobertura-etapa0`
  (notebook, `ETAPA0_AUDITORIA.md`, este relatório).
