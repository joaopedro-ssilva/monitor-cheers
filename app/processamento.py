"""
Processamento: transforma o JSON cru do painel em dados limpos e estruturados.

O JSON da Cheers (endpoint dashboard-info) traz cada lote como uma lista posicional:
    [id, rotulo, vendidos, entradas, nome_do_lote, categoria, null, null]
Ex.: [284245, "MEZANINO ESTUDANTE (OPEN ...): 4º LOTE MEZANINO", 19, 12,
      "4º LOTE MEZANINO", "MEZANINO ESTUDANTE (OPEN FERNET E CORONA ATÉ 00H30)", null, null]

Aqui fazemos:
1. validacao do formato (a API e nao-oficial e pode mudar sem aviso);
2. normalizacao dos nomes (maiusculas, brindes entre parenteses, erros de digitacao);
3. classificacao de cada item em ingresso, cortesia ou produto, e no seu setor.
"""

import logging
import re
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime

log = logging.getLogger(__name__)


class ErroFormato(Exception):
    """O JSON recebido nao tem o formato esperado."""


@dataclass
class Lote:
    id: int
    categoria: str      # normalizada, ex.: "MEZANINO ESTUDANTE"
    lote: str           # normalizado, ex.: "4º LOTE MEZANINO"
    setor: str          # PISTA, MEZANINO... ou OUTROS
    tipo: str           # "ingresso", "cortesia" ou "produto"
    vendidos: int
    entradas: int       # 2º numero da API; provavelmente check-ins na portaria


@dataclass
class Snapshot:
    """Fotografia das vendas num instante (uma coleta)."""

    coletado_em: datetime
    lotes: list[Lote]
    faturamento: float
    vendas_por_dia: dict[str, int]   # {"2026-11-27": 186, ...}

    def total(self, tipo: str | None = None) -> int:
        """Soma de vendidos, opcionalmente so de um tipo (ingresso/cortesia/produto)."""
        return sum(l.vendidos for l in self.lotes if tipo is None or l.tipo == tipo)

    @property
    def total_geral(self) -> int:
        """Tudo o que foi vendido (mesmo numero que o painel mostra em 'Ingressos vendidos')."""
        return self.total()

    @property
    def ingressos(self) -> int:
        """Somente ingressos pagos (sem cortesias e sem produtos como copos)."""
        return self.total("ingresso")

    @property
    def ticket_medio(self) -> float:
        """Mesmo calculo do painel: faturamento / total vendido."""
        return self.faturamento / self.total_geral if self.total_geral else 0.0

    def ingressos_por(self, campo: str) -> list[tuple[str, int]]:
        """Agrega os ingressos pagos por 'setor' ou 'categoria', do maior para o menor."""
        contagem = Counter()
        for lote in self.lotes:
            if lote.tipo == "ingresso":
                contagem[getattr(lote, campo)] += lote.vendidos
        return contagem.most_common()

    def lotes_atuais(self) -> list[Lote]:
        """Para cada categoria, o lote mais recente que ja vendeu (o lote 'da vez')."""
        atuais: dict[str, Lote] = {}
        for lote in sorted(self.lotes, key=lambda l: l.id):
            if lote.tipo == "ingresso" and lote.vendidos > 0:
                atuais[lote.categoria] = lote   # ids maiores sobrescrevem os menores
        return list(atuais.values())

    # --- conversao para guardar no banco ---
    def to_dict(self) -> dict:
        dados = asdict(self)
        dados["coletado_em"] = self.coletado_em.isoformat()
        return dados

    @classmethod
    def from_dict(cls, dados: dict) -> "Snapshot":
        return cls(
            coletado_em=datetime.fromisoformat(dados["coletado_em"]),
            lotes=[Lote(**l) for l in dados["lotes"]],
            faturamento=dados["faturamento"],
            vendas_por_dia=dados["vendas_por_dia"],
        )


def normalizar_nome(texto: str, correcoes: dict | None = None) -> str:
    """
    'MEZANINO FEMINO (OPEN FERNET E CORONA ATÉ 00H30) (Cópia)' -> 'MEZANINO FEMININO'
    'Pista aniversário'                                        -> 'PISTA ANIVERSÁRIO'
    """
    texto = texto.upper()
    texto = re.sub(r"\(.*?\)", " ", texto)          # remove tudo entre parenteses
    for errado, certo in (correcoes or {}).items():
        texto = re.sub(rf"\b{errado}\b", certo, texto)  # \b = so a palavra inteira
    return " ".join(texto.split())                   # tira espacos duplicados


def classificar_tipo(categoria: str, regras: dict) -> str:
    if any(palavra in categoria for palavra in regras["cortesias"]):
        return "cortesia"
    if any(palavra in categoria for palavra in regras["produtos"]):
        return "produto"
    return "ingresso"


def identificar_setor(categoria: str, regras: dict) -> str:
    palavras = categoria.split()
    for setor in regras["setores"]:
        if setor in palavras:
            return setor
    return "OUTROS"


def interpretar_dashboard(dados: dict, regras: dict, agora: datetime | None = None) -> Snapshot:
    """Valida o JSON do dashboard-info e converte num Snapshot."""
    # 1. Validacao do "envelope" da resposta
    if not isinstance(dados, dict):
        raise ErroFormato(f"esperava um objeto JSON, veio {type(dados).__name__}")
    if dados.get("status") != "Success":
        raise ErroFormato(f"API respondeu status={dados.get('status')!r}: {dados.get('message')}")
    for campo in ("ticket", "balance", "graphic"):
        if campo not in dados:
            raise ErroFormato(f"campo obrigatorio '{campo}' ausente na resposta")

    # 2. Cada linha de 'ticket' vira um Lote limpo
    correcoes = regras.get("correcoes", {})
    lotes = []
    for linha in dados["ticket"]:
        if not isinstance(linha, list) or len(linha) < 6:
            raise ErroFormato(f"linha de lote em formato inesperado: {linha!r}")
        id_lote, _rotulo, vendidos, entradas, nome_lote, categoria = linha[:6]
        categoria = normalizar_nome(categoria, correcoes)
        lotes.append(
            Lote(
                id=int(id_lote),
                categoria=categoria,
                lote=normalizar_nome(nome_lote, correcoes),
                setor=identificar_setor(categoria, regras),
                tipo=classificar_tipo(categoria, regras),
                vendidos=int(vendidos or 0),
                entradas=int(entradas or 0),
            )
        )

    snapshot = Snapshot(
        coletado_em=agora or datetime.now(),
        lotes=lotes,
        faturamento=float(dados["balance"]),
        vendas_por_dia={str(dia): int(qtd) for dia, qtd in dados["graphic"]},
    )

    # 3. Conferencia: a soma dos lotes deve bater com o total informado pela API
    total_api = dados.get("total_tickets")
    if total_api is not None and int(total_api) != snapshot.total_geral:
        log.warning("Soma dos lotes (%d) difere do total da API (%s)", snapshot.total_geral, total_api)

    return snapshot
