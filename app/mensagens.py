"""
Formatacao das mensagens enviadas ao Telegram (HTML simples: <b>, <i>).

Toda a "apresentacao" fica aqui, separada da logica: mudar o texto de um alerta
nao mexe em nada do processamento.
"""

import unicodedata
from datetime import date
from html import escape


def mesmo_nome(a: str, b: str) -> bool:
    """Compara ignorando acentos: 'PISTA ANIVERSARIO' == 'PISTA ANIVERSÁRIO'."""
    def sem_acento(texto: str) -> str:
        return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")
    return sem_acento(a) == sem_acento(b)


def brl(valor: float) -> str:
    """1234.5 -> 'R$ 1.234,50'"""
    texto = f"{valor:,.2f}"                       # '1,234.50'
    return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


def pct(parte: int, total: int) -> str:
    return f"{parte / total * 100:.0f}%" if total else "0%"


def _texto_dias(dias: int) -> str:
    if dias == 0:
        return "🎉 <b>É hoje!</b>"
    if dias == 1:
        return "⏳ Falta <b>1 dia</b>"
    return f"⏳ Faltam <b>{dias} dias</b>"


# ------------------------------------------------------------------
# Alertas
# ------------------------------------------------------------------

def vendidos(qtd: int) -> str:
    return f"{qtd} vendido" if qtd == 1 else f"{qtd} vendidos"


def alerta_virada(lote, lote_anterior) -> str:
    if lote_anterior is None:
        # primeiro lote da categoria: nao e virada, e abertura de vendas
        detalhe = "" if mesmo_nome(lote.lote, lote.categoria) else f" — {escape(lote.lote)}"
        return f"🆕 <b>Começou a vender</b>\n{escape(lote.categoria)}{detalhe}"
    if mesmo_nome(lote.lote, lote_anterior.lote):
        # lotes com o mesmo nome (ex.: mesmo lote com outro preco): nao ha nome novo para mostrar
        return (f"🔄 <b>Virada de lote</b>\nNovo lote de {escape(lote.categoria)} começou a vender\n"
                f"<i>o anterior fechou com {vendidos(lote_anterior.vendidos)}</i>")
    return (f"🔄 <b>Virada de lote</b>\n{escape(lote.categoria)} agora no <b>{escape(lote.lote)}</b>\n"
            f"<i>{escape(lote_anterior.lote)} fechou com {vendidos(lote_anterior.vendidos)}</i>")


def alerta_pico(novos: int, minutos: float) -> str:
    periodo = f"{minutos:.0f} min" if minutos >= 1 else f"{minutos * 60:.0f} s"
    return f"🔥 <b>Pico de vendas!</b>\n+{novos} ingressos em {periodo}"


def alerta_marco(marco: int) -> str:
    return f"🎯 Passou de <b>{marco} ingressos</b> vendidos!"


def alerta_meta(meta: int) -> str:
    return f"🏆 <b>META ATINGIDA!</b> {meta} ingressos vendidos 🥳"


def falha_coleta(erro: Exception, falhas: int, autenticacao: bool) -> str:
    if autenticacao:
        return ("🔑 <b>Token da Cheers expirou</b>\n"
                "Entre no painel, copie o novo token (DevTools → Network → Authorization) "
                "e atualize o CHEERS_AUTH_VALUE no .env.")
    return (f"⚠️ <b>Não consigo acessar as vendas</b>\n"
            f"{falhas} coletas seguidas falharam.\n<i>{escape(str(erro))}</i>")


def coleta_recuperada(falhas: int) -> str:
    return f"✅ Coleta normalizada depois de {falhas} falha(s)."


# ------------------------------------------------------------------
# Resumos e respostas a comandos
# ------------------------------------------------------------------

def inicio(config) -> str:
    fonte = "Simulador" if config.fonte == "simulador" else "Cheers (painel real)"
    return (f"🟢 <b>Monitor iniciado</b> — {escape(config.evento_nome)}\n"
            f"Fonte: {fonte} · coleta a cada {config.coleta_segundos}s · "
            f"resumo a cada {config.resumo_minutos} min\n\n" + ajuda())


def ajuda() -> str:
    return ("Comandos:\n"
            "/status — resumo completo agora\n"
            "/lotes — lote atual de cada categoria\n"
            "/hoje — vendas de hoje\n"
            "/ajuda — esta mensagem")


def resumo(snap, anterior, comparacao, config, titulo: str = "Resumo") -> str:
    """Mensagem principal: totais, variacao desde o resumo anterior, setores e comparacao."""
    linhas = [f"📊 <b>{titulo} — {escape(config.evento_nome)}</b>"]
    if comparacao:
        linhas.append(_texto_dias(comparacao.dias_para_evento))
    linhas.append("")

    variacao = ""
    if anterior is not None and anterior is not snap:
        novos = snap.ingressos - anterior.ingressos
        variacao = f" ({novos:+d} desde o último resumo)"
    linhas.append(f"🎟️ <b>{snap.ingressos}</b> ingressos pagos{variacao}")

    cortesias, produtos = snap.total("cortesia"), snap.total("produto")
    if cortesias or produtos:
        linhas.append(f"🎁 {cortesias} cortesias · 🥤 {produtos} produtos")

    linhas.append(f"💰 {brl(snap.faturamento)} · ticket médio {brl(snap.ticket_medio)}")

    setores = snap.ingressos_por("setor")
    if setores:
        linhas.append("📍 " + " · ".join(f"{s} {q} ({pct(q, snap.ingressos)})" for s, q in setores))

    top = snap.ingressos_por("categoria")[:3]
    if top:
        linhas.append("🏆 " + " · ".join(f"{escape(c)} {q}" for c, q in top))

    meta = config.alertas.get("meta_total") or 0
    if meta:
        linhas.append(f"🎯 Meta {meta}: {pct(snap.ingressos, meta)}")

    if comparacao and comparacao.variacao_pct is not None:
        c = comparacao
        sinal = "📈" if c.variacao_pct >= 0 else "📉"
        linhas += [
            "",
            f"{sinal} vs <b>{escape(c.referencia.nome)}</b>: <b>{c.variacao_pct:+.0f}%</b>",
            f"<i>vendas totais até ontem (com cortesias e produtos): "
            f"{c.atual_ate_ontem} agora × {c.referencia_ate_ontem} no anterior</i>",
            f"🔮 Projeção no ritmo do anterior: <b>~{c.projecao}</b> vendas",
        ]
    return "\n".join(linhas)


def lotes(snap) -> str:
    atuais = snap.lotes_atuais()
    if not atuais:
        return "Nenhum lote vendeu ainda."
    totais = dict(snap.ingressos_por("categoria"))
    # quantos lotes cada categoria tem: so faz sentido falar em "lote atual" se tiver mais de um
    qtd_lotes = {}
    for lote in snap.lotes:
        qtd_lotes[lote.categoria] = qtd_lotes.get(lote.categoria, 0) + 1

    com_virada = [l for l in atuais if qtd_lotes[l.categoria] > 1]
    unicos = [l for l in atuais if qtd_lotes[l.categoria] == 1]

    linhas = ["🏷️ <b>Lote atual por categoria</b>", ""]
    for lote in sorted(com_virada, key=lambda l: -totais.get(l.categoria, 0)):
        linhas.append(f"• <b>{escape(lote.categoria)}</b>: {escape(lote.lote)} — {vendidos(lote.vendidos)} "
                      f"<i>(total da categoria: {totais.get(lote.categoria, 0)})</i>")
    if unicos:
        linhas.append("")
        linhas.append("<i>Lotes únicos: " + " · ".join(
            f"{escape(l.categoria)} {l.vendidos}" for l in sorted(unicos, key=lambda l: -l.vendidos)) + "</i>")
    return "\n".join(linhas)


def hoje(snap, dia: date | None) -> str:
    if dia is None:
        return "Ainda não há vendas registradas."
    por_dia = {date.fromisoformat(d): q for d, q in snap.vendas_por_dia.items()}
    vendas_hoje = por_dia.get(dia, 0)
    ultimos7 = [q for d, q in por_dia.items() if 1 <= (dia - d).days <= 7]
    media = sum(ultimos7) / 7
    ontem = sum(q for d, q in por_dia.items() if (dia - d).days == 1)
    return (f"📅 <b>Hoje ({dia:%d/%m})</b>: {vendas_hoje} vendas\n"
            f"Ontem: {ontem} · média dos últimos 7 dias: {media:.0f}/dia")
