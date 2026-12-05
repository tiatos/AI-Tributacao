"""Verificação independente do corpus-ouro: confere, nas respostas da API oficial, as
identidades que a política numérica oficial (ADR003 do regime regular) promete.

Uso:
    python -I scripts/golden/check_identities.py

Identidades conferidas em cada resposta HTTP 200:
  I1  v<tributo> = arred2(vBC × alíquota publicada ÷ 100) − vDif     (HALF_EVEN)
      alíquota publicada = gRed.pAliqEfet, se houver redução; senão p<tributo>
      (não aplicada a compra governamental, que tem regra própria com tolerância de 0,04)
  I2  vIBS = vIBSUF + vIBSMun                                         (no item)
  I3  total de cada campo = soma dos itens                            (vBC, vCBS, vIBSUF, vIBSMun, vIBS)

Este script é o primeiro protótipo do módulo de auditoria: não usa nada do motor oficial,
só os números publicados.
"""

from __future__ import annotations

import json
import pathlib
import sys
from decimal import ROUND_HALF_EVEN, Decimal
from collections import Counter

CHECAGENS: Counter = Counter()

ROOT = pathlib.Path(__file__).resolve().parents[2]
CORPUS = ROOT / "tests" / "GoldenTests" / "regime-geral"
CENTAVO = Decimal("0.01")


def arred2(x: Decimal) -> Decimal:
    return x.quantize(CENTAVO, rounding=ROUND_HALF_EVEN)


def D(v) -> Decimal:
    return Decimal(str(v)) if v is not None else Decimal(0)


def checar_tributo(grupo: dict, vbc: Decimal, sufixo: str, falhas: list[str], onde: str) -> None:
    if not grupo:
        return
    aliq = D(grupo["gRed"]["pAliqEfet"]) if "gRed" in grupo else D(grupo.get("p" + sufixo))
    vdif = D(grupo["gDif"]["vDif"]) if "gDif" in grupo else Decimal(0)
    CHECAGENS["I1"] += 1
    esperado = arred2(vbc * aliq / 100) - vdif
    obtido = D(grupo.get("v" + sufixo))
    if esperado != obtido:
        falhas.append(f"{onde} I1 v{sufixo}: esperado {esperado} (vBC {vbc} × {aliq}% − vDif {vdif}), obtido {obtido}")


def main() -> None:
    total, verificados, falhas = 0, 0, []
    for path in sorted(CORPUS.rglob("*.json")):
        if path.name == "manifest.json":
            continue
        total += 1
        caso = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
        if caso["resposta"]["status_http"] != 200:
            continue
        verificados += 1
        corpo = caso["resposta"]["corpo"]
        compra_gov = "gCompraGov" in json.dumps(caso["entrada"], default=str) or "tpEnteGov" in json.dumps(caso["entrada"], default=str)
        somas = {k: Decimal(0) for k in ("vBC", "vCBS", "vIBSUF", "vIBSMun", "vIBS")}
        for obj in corpo.get("objetos", []):
            ibscbs = obj.get("tribCalc", {}).get("IBSCBS", {})
            g = ibscbs.get("gIBSCBS")
            if not g:
                continue
            onde = f"{path.relative_to(CORPUS).as_posix()} item {obj.get('nObj')}"
            vbc = D(g["vBC"])
            if not compra_gov:
                checar_tributo(g.get("gCBS"), vbc, "CBS", falhas, onde)
                checar_tributo(g.get("gIBSUF"), vbc, "IBSUF", falhas, onde)
                checar_tributo(g.get("gIBSMun"), vbc, "IBSMun", falhas, onde)
            vibsuf = D(g.get("gIBSUF", {}).get("vIBSUF"))
            vibsmun = D(g.get("gIBSMun", {}).get("vIBSMun"))
            CHECAGENS["I2"] += 1
            if D(g.get("vIBS")) != vibsuf + vibsmun:
                falhas.append(f"{onde} I2 vIBS {g.get('vIBS')} ≠ {vibsuf} + {vibsmun}")
            somas["vBC"] += vbc
            somas["vCBS"] += D(g.get("gCBS", {}).get("vCBS"))
            somas["vIBSUF"] += vibsuf
            somas["vIBSMun"] += vibsmun
            somas["vIBS"] += D(g.get("vIBS"))

        tot = corpo.get("total", {}).get("tribCalc", {}).get("IBSCBSTot")
        if tot:
            totais = {"vBC": D(tot.get("vBCIBSCBS")), "vCBS": D(tot["gCBS"]["vCBS"]),
                      "vIBSUF": D(tot["gIBS"]["gIBSUF"]["vIBSUF"]), "vIBSMun": D(tot["gIBS"]["gIBSMun"]["vIBSMun"]),
                      "vIBS": D(tot["gIBS"]["vIBS"])}
            for k, v in totais.items():
                CHECAGENS["I3"] += 1
                if v != somas[k]:
                    falhas.append(f"{path.relative_to(CORPUS).as_posix()} I3 total {k} {v} ≠ soma dos itens {somas[k]}")

    print(f"Casos: {total} | com cálculo (HTTP 200) verificados: {verificados} | falhas: {len(falhas)}")
    print("Verificações executadas:", dict(sorted(CHECAGENS.items())))
    for f in falhas:
        print("  -", f)
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
