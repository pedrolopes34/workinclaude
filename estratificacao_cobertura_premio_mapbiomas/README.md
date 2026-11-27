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
2. **Ambiente de execução → Executar tudo.** Não precisa editar nada (projeto GEE e asset IDs já vêm preenchidos,
   com a fonte citada).
3. Ao final, abra `RELATORIO.md` na pasta de saída:
   `Vida acadêmica /Pesquisa_Cientifica_Fev26Out27/04_Resultados_dos_Codigos/estratificacao_cobertura_premio_mapbiomas/`.

**À prova de erro:** nenhuma etapa interrompe o notebook. Uma etapa que falha fica "não executada" no relatório (com o
motivo; detalhe técnico em `07_checagens/erros.log`) e as seguintes continuam. Um município que falha sai só daquela
etapa (`07_checagens/exclusoes.csv`). As checagens D6, D4 (reprodução dos p antigos) e 4.5 (agosto do Fogo mensal)
viram avisos, e os resultados afetados saem marcados. Nada é preenchido no lugar do que não rodou. Se o Colab cair,
rode de novo: o que já foi gravado é reaproveitado.
