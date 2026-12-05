# Importação de dados oficiais

## `build_official_db.py`

Gera o banco de regras pelo **processo oficial** (Flyway via Maven Wrapper) a partir do commit fixado do repositório `calculadora-rtc-regime-regular`, e grava [`data/manifest.json`](../../data/manifest.json).

```powershell
python -I scripts/data_import/build_official_db.py
```

Requisitos: Git, Python 3.10 ou superior, JDK e internet na primeira execução (o Maven Wrapper baixa o Maven e o Flyway). O README oficial pede o JDK 25 para compilar a API. Para gerar o banco (só `flyway:migrate`), o JDK 21 funcionou; a versão usada fica registrada no manifesto.

### Dois hashes

| Campo | Identifica | Reproduzível? |
|---|---|---|
| `banco.sha256_arquivo` | O arquivo `.db` distribuído | Não. Muda a cada geração (datas de execução gravadas no banco) |
| `sha256_conteudo` | As regras: esquema e todas as linhas, exceto `VERSAO_BASE_DADO.VRBD_DATA` | **Sim.** Mesmo commit, mesmo valor |

O app grava o `sha256_conteudo` em cada cálculo. É ele que prova qual versão das regras foi usada.

### Verificações automáticas no manifesto

- `integrity_check` deve ser `ok`.
- `foreign_key_violations` deve ser `0`.
- `aliquotas_referencia` lista as vigências. Uma data fora delas deve ser recusada pelo motor.

O banco gerado (`data/build/`) e a cópia do repositório oficial (`.cache/`) não são versionados.
