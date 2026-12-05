"""Gera o banco de regras a partir do repositório oficial, pelo processo oficial (Flyway).

Uso:
    python -I scripts/data_import/build_official_db.py [--commit SHA]

Etapas:
  1. Obtém o repositório oficial calculadora-rtc-regime-regular no commit fixado
     (em .cache/, fora do versionamento).
  2. Executa o Flyway pelo Maven Wrapper oficial, exatamente como o README oficial descreve.
  3. Copia o banco para data/build/ e grava data/manifest.json com SHA-256, commit,
     versão da base (VERSAO_BASE_DADO) e contagem de registros por tabela.

O banco gerado não é versionado: o manifesto é que garante a reprodutibilidade.
Executado por CI (Linux) e localmente (Windows).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import shutil
import sqlite3
import subprocess
import sys

REPO_URL = "https://github.com/ReceitaFederal/calculadora-rtc-regime-regular.git"
DEFAULT_COMMIT = "0d4b073da96db8d015e50736d1552bbc7623224e"

ROOT = pathlib.Path(__file__).resolve().parents[2]
CACHE = ROOT / ".cache" / "calculadora-rtc-regime-regular"
BUILD_DIR = ROOT / "data" / "build"
MANIFEST = ROOT / "data" / "manifest.json"


def run(cmd: list[str], cwd: pathlib.Path | None = None) -> str:
    print("$", " ".join(cmd), flush=True)
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        sys.stderr.write(result.stdout[-4000:] + "\n" + result.stderr[-4000:])
        raise SystemExit(f"Falha ({result.returncode}): {' '.join(cmd)}")
    return result.stdout


def checkout(commit: str) -> None:
    if not (CACHE / ".git").exists():
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "init", "-q", str(CACHE)])
        run(["git", "remote", "add", "origin", REPO_URL], cwd=CACHE)
    run(["git", "fetch", "-q", "--depth", "1", "origin", commit], cwd=CACHE)
    run(["git", "checkout", "-q", "--force", "FETCH_HEAD"], cwd=CACHE)
    head = run(["git", "rev-parse", "HEAD"], cwd=CACHE).strip()
    if head != commit:
        raise SystemExit(f"Commit obtido ({head}) difere do pedido ({commit})")


def migrate() -> pathlib.Path:
    db_dir = CACHE / "calculadora" / "db"
    db = db_dir / "calculadora-pro.db"
    if db.exists():
        db.unlink()
    db_dir.mkdir(parents=True, exist_ok=True)
    wrapper = str(CACHE / ("mvnw.cmd" if os.name == "nt" else "mvnw"))
    config = str(pathlib.Path("flyway") / "flyway-pro.conf")
    run([wrapper, "flyway:migrate", f"-Dflyway.configFiles={config}", "--batch-mode", "--errors"], cwd=CACHE)
    if not db.exists():
        raise SystemExit("O Flyway terminou, mas o banco não foi gerado")
    return db


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# Colunas preenchidas com a hora da geração: variam a cada execução e ficam fora do hash de conteúdo.
VOLATILE_COLUMNS = {("VERSAO_BASE_DADO", "VRBD_DATA")}


def content_hash(con: sqlite3.Connection) -> str:
    """SHA-256 determinístico do conteúdo das tabelas de regras.

    O SHA-256 do arquivo muda a cada geração (datas de execução gravadas pelo Flyway e pelas
    migrações). Este hash cobre o esquema e todas as linhas de todas as tabelas de dados, em
    ordem canônica, sem as colunas voláteis. Duas gerações do mesmo commit devem produzir o
    mesmo valor: ele identifica a versão das regras usada em cada cálculo.
    """
    h = hashlib.sha256()
    tables = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
        "AND name NOT LIKE 'flyway_%' ORDER BY name")]
    for table in tables:
        cols = [r[1] for r in con.execute(f'PRAGMA table_info("{table}")')
                if (table, r[1]) not in VOLATILE_COLUMNS]
        col_list = ", ".join(f'"{c}"' for c in cols)
        h.update(json.dumps(["table", table, cols]).encode())
        for row in con.execute(f'SELECT {col_list} FROM "{table}" ORDER BY {col_list}'):
            # repr preserva o valor exato de REAL (menor representação que volta ao mesmo double)
            h.update(json.dumps([type(v).__name__ + ":" + repr(v) for v in row], ensure_ascii=False).encode())
    return h.hexdigest()


def describe(db: pathlib.Path) -> dict:
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
            "AND name NOT LIKE 'flyway_%' ORDER BY name")]
        counts = {t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
        versao = con.execute(
            "SELECT VRBD_VERSAO_BASE_DADO, VRBD_DESCRICAO FROM VERSAO_BASE_DADO "
            "ORDER BY VRBD_ID DESC LIMIT 1").fetchone()
        aliquotas = [
            {"tributo": sigla, "valor_texto": str(valor), "inicio_vigencia": ini, "fim_vigencia": fim}
            for sigla, valor, ini, fim in con.execute(
                "SELECT t.TBTO_SIGLA, a.ALRE_VALOR, a.ALRE_INICIO_VIGENCIA, a.ALRE_FIM_VIGENCIA "
                "FROM ALIQUOTA_REFERENCIA a JOIN TRIBUTO t ON t.TBTO_ID = a.ALRE_TBTO_ID "
                "ORDER BY a.ALRE_INICIO_VIGENCIA, t.TBTO_ID")
        ]
        integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
        fk_violations = con.execute("PRAGMA foreign_key_check").fetchall()
        conteudo = content_hash(con)
    finally:
        con.close()
    return {
        "sha256_conteudo": conteudo,
        "versao_base": versao[0] if versao else None,
        "descricao_versao_base": versao[1] if versao else None,
        "aliquotas_referencia": aliquotas,
        "integrity_check": integrity,
        "foreign_key_violations": len(fk_violations),
        "registros_por_tabela": counts,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--commit", default=DEFAULT_COMMIT)
    args = parser.parse_args()

    checkout(args.commit)
    java = subprocess.run(["java", "-version"], capture_output=True, text=True).stderr.splitlines()[0]
    db = migrate()

    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    out = BUILD_DIR / "calculadora-pro.db"
    shutil.copyfile(db, out)
    digest = sha256(out)

    manifest = {
        "schema_manifesto": 1,
        "origem": {"repositorio": REPO_URL.removesuffix(".git"), "commit": args.commit,
                   "processo": "mvnw flyway:migrate -Dflyway.configFiles=flyway/flyway-pro.conf"},
        "geracao": {"data_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                    "java": java, "plataforma": sys.platform},
        # sha256_arquivo identifica o arquivo distribuído; varia a cada geração.
        # sha256_conteudo (abaixo) identifica as regras e é reproduzível.
        "banco": {"arquivo": "calculadora-pro.db", "sha256_arquivo": digest, "bytes": out.stat().st_size},
        **describe(out),
    }
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Banco: {out}\nSHA-256 arquivo: {digest}\n"
          f"SHA-256 conteúdo: {manifest['sha256_conteudo']}\nManifesto: {MANIFEST}")


if __name__ == "__main__":
    main()
