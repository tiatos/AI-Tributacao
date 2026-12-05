"""Gera o corpus de testes-ouro a partir da API oficial (regime regular) rodando localmente.

Uso (com a API oficial no ar em 127.0.0.1, ver scripts/golden/README.md):
    python -I scripts/golden/generate_golden.py [--url http://127.0.0.1:18080/api] [--variantes 8] [--semente 20261204]

Para cada caso, grava em tests/GoldenTests/regime-geral/:
    {"caso", "origem", "entrada", "resposta": {"status_http", "corpo"}}
e um manifest.json com o commit oficial, as versões da API e da base, e o hash de
conteúdo das regras (data/manifest.json).

Fontes dos casos:
  1. Entradas JSON dos testes oficiais (src/test/resources/entradas) enviadas a POST /regime-geral,
     incluindo os casos de validação, cujo erro esperado também é gravado.
  2. Variantes determinísticas (semente fixa) dos casos oficiais de cálculo correto: troca só
     baseCalculo e quantidade por valores que exercitam o arredondamento HALF_EVEN, centavos
     mínimos e valores grandes.

Todos os números são lidos e gravados como decimais exatos (sem float).
"""

from __future__ import annotations

import argparse
import datetime as dt
import decimal
import json
import pathlib
import random
import re
import shutil
import urllib.error
import urllib.request
from decimal import Decimal

ROOT = pathlib.Path(__file__).resolve().parents[2]
OFFICIAL = ROOT / ".cache" / "calculadora-rtc-regime-regular"
ENTRADAS = OFFICIAL / "src" / "test" / "resources" / "entradas"
OUT = ROOT / "tests" / "GoldenTests" / "regime-geral"
DATA_MANIFEST = ROOT / "data" / "manifest.json"

# Pastas com entradas de outros endpoints (base unificada, pedágio, observabilidade, XML):
# fora do escopo da v1 e não enviadas a /regime-geral.
PASTAS_EXCLUIDAS = {"observabilidade", "pedagio", "xml", "indicadores"}

_TOKEN = re.compile(r'"@@DEC:([-0-9.Ee+]+)@@"')


def carregar(path: pathlib.Path):
    return json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal, parse_int=Decimal)


def _marcar(obj):
    if isinstance(obj, Decimal):
        return "@@DEC:" + str(obj) + "@@"
    if isinstance(obj, dict):
        return {k: _marcar(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_marcar(v) for v in obj]
    return obj


def dumps(obj, indent: int | None = 2) -> str:
    """JSON com números decimais exatos (Decimal vira número JSON sem passar por float)."""
    return _TOKEN.sub(r"\1", json.dumps(_marcar(obj), ensure_ascii=False, indent=indent))


def post(url: str, corpo: str) -> tuple[int, object]:
    req = urllib.request.Request(url, data=corpo.encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            status, texto = r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        status, texto = e.code, e.read().decode("utf-8")
    try:
        corpo = json.loads(texto, parse_float=Decimal, parse_int=Decimal)
    except json.JSONDecodeError:
        return status, texto
    # Respostas de erro (Problem Details) trazem a hora do processamento: removida para que o
    # corpus seja reproduzível. Nenhum outro campo é alterado.
    if isinstance(corpo, dict) and "timestamp" in corpo:
        corpo["timestamp"] = "<removido: hora do processamento>"
    return status, corpo


def get_json(url: str):
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def entradas_de_testes_desativados() -> dict[str, str]:
    """Mapeia entrada JSON (relativa a entradas/) → classe de teste oficial marcada com @Disabled.

    O corpus registra o comportamento real da API também nesses casos, mas eles são sinalizados:
    a própria Receita não garante o resultado esperado desses testes no commit fixado.
    """
    mapa: dict[str, str] = {}
    java = OFFICIAL / "src" / "test" / "java"
    for path in java.rglob("*.java"):
        texto = path.read_text(encoding="utf-8", errors="replace")
        if not re.search(r"^\s*@Disabled\b", texto, re.MULTILINE):
            continue
        for ref in re.findall(r'classpath:entradas/([^"]+\.json)', texto):
            mapa[ref] = path.stem
    return mapa


def eh_operacao_regime_geral(entrada) -> bool:
    return isinstance(entrada, dict) and isinstance(entrada.get("itens"), list) and "dataHoraEmissao" in entrada


def valores_variantes(rng: random.Random, n: int) -> list[Decimal]:
    """Valores de base com casos-limite fixos e o restante aleatório (semente fixa)."""
    fixos = [Decimal("0.01"), Decimal("0.05"), Decimal("1.11"), Decimal("55.55"),
             Decimal("123.45"), Decimal("999.99"), Decimal("1000000.00"), Decimal("9999999999.99")]
    out = fixos[:n]
    while len(out) < n:
        # 2 casas: a API oficial recusa base com mais casas (leiaute 13v2). O arredondamento
        # HALF_EVEN é exercitado no produto base × alíquota.
        out.append(Decimal(rng.randint(1, 100_000_000)) / Decimal(100))
    return out


# Quantas vezes cada caso de erro é repetido para detectar mensagens não determinísticas.
REPETICOES_ERRO = 10

# Casos com muitos itens geram arquivos grandes; limitam-se as variantes deles.
MAX_ITENS_VARIANTES_COMPLETAS = 50
VARIANTES_CASOS_GRANDES = 2


def gerar_variantes(nome: str, entrada, rng: random.Random, n: int):
    if len(entrada["itens"]) > MAX_ITENS_VARIANTES_COMPLETAS:
        n = min(n, VARIANTES_CASOS_GRANDES)
    bases = valores_variantes(rng, n)
    for i, base in enumerate(bases, start=1):
        v = json.loads(dumps(entrada, None), parse_float=Decimal, parse_int=Decimal)
        for j, item in enumerate(v["itens"]):
            nova_base = base + Decimal(j)  # itens diferentes, bases diferentes
            if "baseCalculo" in item:
                item["baseCalculo"] = nova_base
            seletivo = item.get("impostoSeletivo")
            if isinstance(seletivo, dict) and "baseCalculo" in seletivo:
                # Regra oficial: base CBS/IBS = base do IS + IS informado. Mantém a entrada consistente.
                informado = seletivo.get("impostoInformado", Decimal(0))
                seletivo["baseCalculo"] = nova_base - informado
            if "quantidade" in item:
                item["quantidade"] = Decimal(rng.randint(1, 5000)) / Decimal(10)
        yield f"{nome}__var{i:02d}", v


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="http://127.0.0.1:18080/api")
    # 8 valores-limite fixos + o restante aleatório com 3 casas decimais
    ap.add_argument("--variantes", type=int, default=12)
    ap.add_argument("--semente", type=int, default=20261204)
    args = ap.parse_args()
    decimal.getcontext().prec = 50

    endpoint = args.url.rstrip("/") + "/calculadora/regime-geral"
    versao = get_json(args.url.rstrip("/") + "/calculadora/dados-abertos/versao")
    dados = json.loads(DATA_MANIFEST.read_text(encoding="utf-8"))
    commit = dados["origem"]["commit"]
    if versao.get("versaoDb") != dados.get("versao_base"):
        raise SystemExit(f"A API usa a base {versao.get('versaoDb')}, mas data/manifest.json registra "
                         f"{dados.get('versao_base')}. Gere o banco e o corpus a partir do mesmo commit.")

    if OUT.exists():
        shutil.rmtree(OUT)
    rng = random.Random(args.semente)
    casos, ignorados = [], []
    desativados = entradas_de_testes_desativados()
    casos_desativados = []

    arquivos = sorted(p for p in ENTRADAS.rglob("*.json"))
    for path in arquivos:
        rel = path.relative_to(ENTRADAS).as_posix()
        if set(path.relative_to(ENTRADAS).parts[:-1]) & PASTAS_EXCLUIDAS:
            ignorados.append({"arquivo": rel, "motivo": "endpoint fora do escopo da v1"})
            continue
        entrada = carregar(path)
        if not eh_operacao_regime_geral(entrada):
            ignorados.append({"arquivo": rel, "motivo": "não é operação do endpoint /regime-geral"})
            continue
        categoria = "validacoes" if rel.startswith("validacoes/") else "oficiais"
        nome = re.sub(r"[^A-Za-z0-9_.-]+", "_", rel.removesuffix(".json"))
        origem = f"{OFFICIAL.name}@{commit}:src/test/resources/entradas/{rel}"
        casos.append((categoria, nome, origem, entrada))
        if rel in desativados:
            casos_desativados.append({"caso": f"{categoria}/{nome}", "teste_oficial_desativado": desativados[rel]})

        if categoria == "oficiais":
            status, _ = post(endpoint, dumps(entrada, None))
            if status == 200:
                for vnome, v in gerar_variantes(nome, entrada, rng, args.variantes):
                    casos.append(("variantes", vnome, f"variante de {origem} (semente {args.semente})", v))

    resumo: dict[str, dict[str, int]] = {}
    nao_deterministicos = []
    for categoria, nome, origem, entrada in casos:
        corpo_req = dumps(entrada, None)
        status, corpo = post(endpoint, corpo_req)
        resposta = {"status_http": status, "corpo": corpo}
        if status != 200:
            # A API oficial processa itens em paralelo: com vários itens inválidos, o erro
            # informado pode variar. Repete o caso e registra todas as mensagens observadas.
            vistos = {dumps(corpo, None)}
            for _ in range(REPETICOES_ERRO):
                s2, c2 = post(endpoint, corpo_req)
                if s2 != status:
                    raise SystemExit(f"{nome}: status HTTP variou entre execuções ({status} e {s2})")
                vistos.add(dumps(c2, None))
            if len(vistos) > 1:
                detalhes = sorted({json.loads(v).get("detail", "") for v in vistos})
                resposta["corpo"] = None
                resposta["nao_deterministico"] = {
                    "motivo": "a API oficial retorna um entre vários erros possíveis (itens processados em paralelo)",
                    "detalhes_observados": detalhes,
                    "corpo_exemplo": corpo,
                }
                nao_deterministicos.append(f"{categoria}/{nome}")
        destino = OUT / categoria / f"{nome}.json"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(dumps({"caso": nome, "origem": origem, "entrada": entrada,
                                  "resposta": resposta}) + "\n", encoding="utf-8", newline="\n")
        r = resumo.setdefault(categoria, {})
        r[str(status)] = r.get(str(status), 0) + 1

    manifesto = {
        "schema_manifesto": 1,
        "gerado_em_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "motor_oficial": {"repositorio": dados["origem"]["repositorio"], "commit": commit,
                          "versao_app": versao.get("versaoApp"), "versao_base": versao.get("versaoDb"),
                          "endpoint": "POST /api/calculadora/regime-geral"},
        "regras_sha256_conteudo": dados["sha256_conteudo"],
        "semente_variantes": args.semente,
        "variantes_por_caso": args.variantes,
        "casos_por_categoria_e_status_http": resumo,
        "total_casos": len(casos),
        # Casos cuja classe de teste oficial está com @Disabled no commit fixado. A resposta gravada
        # é o comportamento real da API; não há garantia oficial de que seja o resultado pretendido.
        "casos_de_testes_oficiais_desativados": casos_desativados,
        # Casos de erro cuja mensagem variou entre execuções: o motor Swift deve igualar o status
        # HTTP e produzir uma das mensagens listadas no próprio caso.
        "casos_com_erro_nao_deterministico": nao_deterministicos,
        "entradas_oficiais_nao_incluidas": ignorados,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"total": len(casos), "resumo": resumo, "ignorados": len(ignorados)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
