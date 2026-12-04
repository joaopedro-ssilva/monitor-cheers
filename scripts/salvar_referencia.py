"""
Salva a curva de vendas de um evento real da Cheers como "referencia" para comparar
os proximos eventos ("a essa altura, o anterior tinha vendido X").

Use depois que o evento acabar (com FONTE=cheers e o token valido no .env):

    py scripts/salvar_referencia.py --nome "La Noche Latina" --data 2026-11-27

Depois aponte o campo `referencia` do config.yaml para o arquivo gerado.
O arquivo fica em dados/referencias/, que NAO vai para o GitHub (dados reais).
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import RAIZ, carregar_config  # noqa: E402
from app.fonte import ErroFonte, buscar_dashboard  # noqa: E402
from app.processamento import interpretar_dashboard  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--nome", required=True, help="nome do evento, ex.: 'La Noche Latina'")
    parser.add_argument("--data", required=True, help="data do evento, AAAA-MM-DD")
    args = parser.parse_args()

    os.environ["FONTE"] = "cheers"
    config = carregar_config()
    try:
        dados = buscar_dashboard(config)
    except ErroFonte as erro:
        sys.exit(f"Nao foi possivel buscar os dados: {erro}")
    snap = interpretar_dashboard(dados, config.classificacao)

    referencia = {
        "nome": args.nome,
        "data_evento": args.data,
        "total": snap.total_geral,
        "vendas_por_dia": [[dia, qtd] for dia, qtd in sorted(snap.vendas_por_dia.items())],
    }
    pasta = RAIZ / "dados" / "referencias"
    pasta.mkdir(parents=True, exist_ok=True)
    nome_arquivo = re.sub(r"[^a-z0-9]+", "-", args.nome.lower()).strip("-") + ".json"
    destino = pasta / nome_arquivo
    destino.write_text(json.dumps(referencia, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Referencia salva em {destino.relative_to(RAIZ)} ({snap.total_geral} vendas)")
    print(f'No config.yaml, use:  referencia: "{destino.relative_to(RAIZ).as_posix()}"')


if __name__ == "__main__":
    main()
