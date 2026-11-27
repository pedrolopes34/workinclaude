# Estratificação por Cobertura (Prêmio MapBiomas, 9ª ed.)

Análise nova: estratifica a concordância/discordância entre dNBR (Sentinel-2, limiar 0,27) e MapBiomas Fogo
pelas classes do MapBiomas Cobertura Coleção 10.1 nos 63 municípios da pesquisa (agosto/2024).

| Arquivo | O quê |
|---|---|
| `ETAPA0_AUDITORIA.md` | Auditoria prévia (limiar, Recall, janelas, produtos, geometria dos clusters) |
| `estratificacao_cobertura.ipynb` | Notebook para o Google Colab, comentado célula a célula (etapas 0–9) |
| `estratificacao_cobertura.py` | Mesmo conteúdo em formato texto "percent" (`# %%`), bom para revisar diffs |
| `_gerar_ipynb.py` | Regera o `.ipynb` a partir do `.py` |

## Como rodar
1. Abra `estratificacao_cobertura.ipynb` no Colab com a conta onde estão os dados da pesquisa.
2. `GEE_PROJECT` e os asset IDs (Cobertura Col. 10.1 e Fogo Col. 4 mensal) já vêm preenchidos (fonte: toolkit oficial
   `mapbiomas/user-toolkit`); o notebook confere bandas, valores e agosto contra o raster da Tabela.
3. Rode tudo. Não há passo manual: o D4 só segue se a função original reproduzir os p antigos.
4. Saídas: `Vida acadêmica /Pesquisa_Cientifica_Fev26Out27/04_Resultados_dos_Codigos/estratificacao_cobertura_premio_mapbiomas/` no Drive (pasta nova). Nada existente é alterado.

Cada etapa grava em disco e é retomável: se o Colab cair, rode de novo do início.

Paradas previstas (de propósito):
- **D6:** se a "Área ST-DBSCAN" não for reproduzida com erro ≤ 1% nos 52 municípios com cluster.
- **D4:** se a função original não reproduzir os p antigos (cluster × dNBR).
- **Legenda:** se algum código de Cobertura ficar sem grupo.
- **4.5:** se o agosto do Fogo mensal não coincidir com o raster de agosto da Tabela.
