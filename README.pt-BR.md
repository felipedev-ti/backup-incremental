# Backup Incremental

[English (completo)](README.md)

![Tests](https://github.com/felipedev-ti/backup-incremental/actions/workflows/tests.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Ferramenta de linha de comando para backup incremental, feita em **Python puro** (somente biblioteca padrão, sem dependências).

Cada execução copia só o conteúdo novo, guarda todas as versões anteriores como snapshots e permite verificar e restaurar o backup.

## Por que é seguro

- Simula por padrão: sem `--execute`, nada é escrito.
- Nunca sobrescreve versões antigas nem arquivos existentes na restauração.
- Confere cada cópia pelo SHA-256 antes de guardá-la.

## Uso

```bash
git clone https://github.com/felipedev-ti/backup-incremental.git
cd backup-incremental
export PYTHONPATH=src

python -m incbackup backup ORIGEM DESTINO              # simulação
python -m incbackup backup ORIGEM DESTINO --execute    # backup de verdade
python -m incbackup list DESTINO                       # lista os snapshots
python -m incbackup verify DESTINO                     # confere a integridade
python -m incbackup restore DESTINO PASTA --execute    # restaura o mais recente
```

Os detalhes (como funciona, estrutura, testes e roadmap) estão no [README em inglês](README.md).

## Licença

MIT.
