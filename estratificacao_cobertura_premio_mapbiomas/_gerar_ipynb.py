"""Converte estratificacao_cobertura.py (formato percent: '# %%' / '# %% [markdown]') em .ipynb."""
import re, sys, nbformat
from pathlib import Path
src = Path('estratificacao_cobertura.py').read_text(encoding='utf-8')
partes = re.split(r'^# %%( \[markdown\])?[ \t]*\n', src, flags=re.M)
nb = nbformat.v4.new_notebook()
nb.metadata = {'kernelspec': {'name': 'python3', 'display_name': 'Python 3'}, 'language_info': {'name': 'python'},
               'colab': {'provenance': []}}
for i in range(1, len(partes), 2):
    md, corpo = partes[i], partes[i + 1].strip('\n')
    if md:
        nb.cells.append(nbformat.v4.new_markdown_cell('\n'.join(l[2:] if l.startswith('# ') else l.lstrip('#') for l in corpo.split('\n'))))
    else:
        nb.cells.append(nbformat.v4.new_code_cell(corpo))
nbformat.validate(nb)
nbformat.write(nb, 'estratificacao_cobertura.ipynb')
print(len(nb.cells), 'células')
