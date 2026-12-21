"""
Captura de e-mail nas ferramentas grátis do site (bazarof.com.br/ferramentas).

Ferramentas: gerador de política de cancelamento e calculadora de faturamento
(POST .../calculadora/email → task send_tool_calc_email → send_calculo_email).

Fluxo do gerador de política de cancelamento:
  POST /api/v1/public/tools/politica-cancelamento/email
    → register_request() grava/atualiza o lead e aplica os limites de envio
    → task Celery send_tool_policy_email → send_policy_email() monta e envia

`gerar_politica` é o porte de `gerarPolitica` em
frontend/src/lib/util/politica-cancelamento.ts. Os dois precisam produzir o
mesmo texto: o teste test_tool_leads.py compara com um fixture gerado pelo
código TypeScript (ver o docstring do teste para regenerar).

Proteção contra uso do formulário como disparador de spam:
  - limite por IP no endpoint (slowapi);
  - no máximo PER_ADDRESS_PER_DAY envios por endereço por dia;
  - no máximo GLOBAL_PER_DAY envios por dia somando todos os endereços;
  - conteúdo montado aqui a partir das opções do formulário (texto livre só
    nos nomes, horário e férias, curtos e sem links — ver schemas/tool_leads.py).
"""
from __future__ import annotations

import html
import logging
import math
import secrets
from datetime import date, datetime
from typing import Optional

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.core.config import settings
from app.models.platform import PlatformToolLead
from app.schemas.tool_leads import CalculoIn, PoliticaIn

logger = logging.getLogger(__name__)

TOOL_POLITICA = "gerador-politica-cancelamento"
TOOL_CALCULADORA = "calculadora-preco-aula"

PER_ADDRESS_PER_DAY = 3
GLOBAL_PER_DAY = 300

POLITICA_TITULO = "Política de faltas, cancelamento e remarcação"
GERADOR_PATH = "/ferramentas/gerador-politica-cancelamento"
MODELO_DOCX_PATH = "/modelos/modelo-politica-de-cancelamento-bazarof.docx"
CALCULADORA_PATH = "/ferramentas/calculadora-preco-aula"
ARTIGO_PRECO_PATH = "/blog/quanto-cobrar-aula-particular-de-ingles"


class LimitReached(Exception):
    """Envio recusado por limite diário (do endereço ou global)."""


# ---------------------------------------------------------------------------
# Texto da política (porte de gerarPolitica)
# ---------------------------------------------------------------------------

_CANAIS = {
    "whatsapp": "pelo WhatsApp",
    "email": "por e-mail",
    "portal": "pelo portal do aluno",
    "telefone": "por telefone",
}


def _join_ou(items: list[str]) -> str:
    if len(items) <= 1:
        return items[0] if items else ""
    return f"{', '.join(items[:-1])} ou {items[-1]}"


def _format_date(iso: str) -> str:
    p = iso.split("-")
    return f"{p[2]}/{p[1]}/{p[0]}" if len(p) == 3 else iso


def _clamp(v: Optional[float], lo: int, hi: int, default: int) -> int:
    if v is None or not math.isfinite(v):
        return default
    # Math.round do JS arredonda .5 para cima (o round do Python não).
    return min(hi, max(lo, math.floor(v + 0.5)))


def gerar_politica(p: PoliticaIn) -> list[tuple[str, str]]:
    horario = p.horario.strip()
    ferias = p.ferias.strip()
    parcial_pct = _clamp(p.parcialPct, 10, 100, 50)
    tolerancia_min = _clamp(p.toleranciaMin, 5, 60, 20)
    feriados = "nao_cobradas" if p.modalidade == "avulsa" and p.feriados == "incluidas" else p.feriados
    ferias_regra = "sem_cobranca" if p.modalidade == "avulsa" else p.feriasRegra

    h = f"{p.antecedencia} horas"
    items: list[tuple[str, str]] = []

    items.append((
        "Horário reservado",
        f"O aluno tem um horário fixo reservado: {horario}. Esse horário não é oferecido a outros alunos enquanto o contrato estiver em vigor."
        if horario
        else "O aluno tem um horário fixo reservado, combinado na matrícula. Esse horário não é oferecido a outros alunos enquanto o contrato estiver em vigor.",
    ))

    canal = (
        f", {_join_ou([_CANAIS[c] for c in p.canais])}" if p.canais else ", pelo canal combinado na matrícula"
    )
    items.append(("Remarcação com aviso", f"O aluno pode remarcar a aula sem custo desde que avise com pelo menos {h} de antecedência{canal}."))

    if p.foraPrazo == "reposicao":
        fora = f"Cancelamentos com menos de {h} de antecedência só são repostos se ainda houver reposição disponível no mês. Caso contrário, contam como aula dada."
    elif p.foraPrazo == "parcial":
        fora = f"Cancelamentos com menos de {h} de antecedência geram cobrança de {parcial_pct}% do valor da aula e não geram reposição."
    else:
        fora = f"Cancelamentos com menos de {h} de antecedência contam como aula dada e não geram reposição."
    items.append(("Aviso fora do prazo", fora))

    items.append((
        "Falta sem aviso",
        "A ausência sem aviso conta como aula dada: é cobrada normalmente e não gera reposição."
        if p.modalidade == "avulsa"
        else "A ausência sem aviso conta como aula dada e não gera reposição.",
    ))

    if p.limite == "1a4":
        lim = "O aluno tem direito a 1 reposição a cada 4 aulas."
    else:
        n = int(p.limite)
        lim = f"O aluno tem direito a até {n} {'reposição' if n == 1 else 'reposições'} por mês."
    lim += (
        " Reposições não usadas podem ser usadas apenas no mês seguinte."
        if p.acumula
        else " Reposições não usadas no período não se acumulam."
    )
    items.append(("Limite de reposições", lim))

    items.append((
        "Prazo da reposição",
        f"A reposição deve acontecer em até {p.prazo} dias a partir da aula remarcada, em horário disponível na agenda do professor.",
    ))

    atraso = "Em caso de atraso do aluno, a aula termina no horário previsto."
    if p.tolerancia:
        atraso += f" Se o aluno não chegar nem avisar em até {tolerancia_min} minutos, a aula conta como falta sem aviso."
    items.append(("Atrasos", atraso))

    items.append((
        "Faltas do professor",
        "Se o professor precisar cancelar ou se atrasar, a aula será reposta integralmente, sem custo e sem contar no limite de reposições.",
    ))

    if p.excecoes:
        items.append((
            "Situações excepcionais",
            "Casos de doença comprovada, emergências ou outras situações excepcionais serão analisados individualmente.",
        ))

    if feriados == "repostas":
        fer = "As aulas que caírem em feriados nacionais serão repostas em data combinada."
    elif feriados == "nao_cobradas":
        fer = "As aulas que caírem em feriados nacionais não serão cobradas."
    else:
        fer = "As aulas que caírem em feriados nacionais já estão consideradas no valor da mensalidade e não geram reposição."
    if ferias:
        fer += (
            f" Durante as férias ({ferias}), não há aulas e a mensalidade é mantida."
            if ferias_regra == "mantida"
            else f" Durante as férias ({ferias}), não há aulas nem cobrança."
        )
    items.append(("Feriados e férias", fer))

    items.append((
        "Vigência e mudanças",
        (
            f"Esta política faz parte do contrato de prestação de serviços e vale a partir de {_format_date(p.vigencia)}."
            if p.vigencia
            else "Esta política faz parte do contrato de prestação de serviços e vale durante toda a sua vigência."
        )
        + " Qualquer mudança será combinada por escrito, com antecedência, e só valerá para os meses seguintes.",
    ))

    return items


def partes_politica(p: PoliticaIn) -> list[str]:
    parts = []
    if p.professor.strip():
        parts.append(f"Professor(a): {p.professor.strip()}")
    if p.aluno.strip():
        parts.append(f"Aluno(a): {p.aluno.strip()}")
    return parts


# ---------------------------------------------------------------------------
# E-mail
# ---------------------------------------------------------------------------

def _site() -> str:
    return settings.PLATFORM_SITE_URL.rstrip("/")


def unsubscribe_url(token: str) -> str:
    base = (settings.PUBLIC_API_URL or settings.PLATFORM_SITE_URL).rstrip("/")
    return f"{base}/api/v1/public/tools/descadastrar?token={token}"


def _rodape_lista(lead: PlatformToolLead, pedido: str) -> str:
    if lead.marketing_opt_in and not lead.unsubscribed_at:
        url = html.escape(unsubscribe_url(lead.unsubscribe_token), quote=True)
        return (
            "Você pediu para receber dicas do Bazarof neste endereço. "
            f'<a href="{url}" style="color:#F07B30;">Não quero mais receber</a>.'
        )
    return f"Você recebeu este e-mail porque pediu {pedido} no site. Não vamos mandar outros e-mails sem a sua permissão."


def render_policy_email(p: PoliticaIn, lead: PlatformToolLead) -> tuple[str, str]:
    """(assunto, html). Todo texto vindo do formulário passa por html.escape."""
    from app.services.notifications import _platform_email_layout

    e = html.escape
    items = gerar_politica(p)
    partes = partes_politica(p)
    a = 'style="color:#F07B30;"'

    regras = "".join(
        f'<li style="margin-bottom:10px;"><strong style="color:#111827;">{e(t)}.</strong> {e(txt)}</li>'
        for t, txt in items
    )
    partes_html = (
        f'<p style="margin:4px 0 0;color:#6b7280;font-size:14px;">{e(" · ".join(partes))}</p>' if partes else ""
    )
    assinaturas = "".join(
        f'<p style="margin:18px 0 0;color:#374151;">{rotulo}: ______________________________</p>'
        for rotulo in ("Aluno(a) ou responsável", "Professor(a)", "Local e data")
    )
    rodape_lista = _rodape_lista(lead, "a política")

    content = f"""
    <p style="margin:0 0 20px;color:#374151;line-height:1.6;">
      Aqui está a política que você montou no
      <a href="{_site()}{GERADOR_PATH}" {a}>gerador do Bazarof</a>.
      Copie o texto para o contrato ou envie ao aluno antes da primeira aula.
    </p>
    <div style="border:1px solid #e5e7eb;border-radius:8px;padding:20px 22px;">
      <h2 style="margin:0;color:#1e3a5f;font-size:18px;">{e(POLITICA_TITULO)}</h2>
      {partes_html}
      <ol style="margin:16px 0 0;padding-left:20px;color:#374151;line-height:1.6;font-size:15px;">{regras}</ol>
      {assinaturas}
    </div>
    <p style="margin:14px 0 0;color:#6b7280;font-size:13px;line-height:1.6;">
      Modelo de referência: não substitui a orientação de um advogado para o seu caso.
    </p>
    <p style="margin:24px 0 0;color:#374151;line-height:1.6;">
      Prefere preencher à mão? Baixe o
      <a href="{_site()}{MODELO_DOCX_PATH}" {a}>modelo em Word com campos em branco</a>.
    </p>
    <p style="margin:24px 0 0;color:#374151;line-height:1.6;">
      No Bazarof, cada aula fica registrada como realizada, cancelada ou falta, e o contrato com a sua
      política é assinado digitalmente.
      <a href="{_site()}/register" {a}>Teste grátis por 7 dias</a>.
    </p>
    <p style="margin:28px 0 0;color:#9ca3af;font-size:12px;line-height:1.6;">{rodape_lista}</p>"""

    return "Sua política de cancelamento de aulas", _platform_email_layout(content)


# ---------------------------------------------------------------------------
# Calculadora de faturamento (porte de frontend/src/lib/util/preco-aula.ts)
# ---------------------------------------------------------------------------

FAIXA_MERCADO = (50, 80)
_SEMANAS_ANO = 52


def _clampf(n: Optional[float], lo: float, hi: float) -> float:
    # Igual ao clamp do TS: valor ausente/inválido vira o mínimo.
    if n is None or not math.isfinite(n):
        return lo
    return min(max(n, lo), hi)


def _ceil_to(n: float, step: int) -> float:
    return math.ceil(n / step) * step


def _horas_vendidas(horas_semana, semanas_ferias, faltas_pct) -> float:
    horas = _clampf(horas_semana, 0, 80)
    ferias = _clampf(semanas_ferias, 0, 26)
    faltas = _clampf(faltas_pct, 0, 90) / 100
    return horas * ((_SEMANAS_ANO - ferias) / 12) * (1 - faltas)


def mensalidade_para_hora(mensalidade: Optional[float], aulas_semana: Optional[float]) -> float:
    return _clampf(mensalidade, 0, 1_000_000) / (_clampf(aulas_semana, 1, 7) * 4)


def calcular_preco_aula(c: CalculoIn) -> Optional[dict]:
    renda = _clampf(c.rendaDesejada, 0, 1_000_000)
    custos = _clampf(c.custosMensais, 0, 1_000_000)
    imposto = _clampf(c.impostoPct, 0, 50) / 100
    horas_vendidas = _horas_vendidas(c.horasSemana, c.semanasFerias, c.faltasPct)
    if horas_vendidas <= 0 or renda + custos <= 0:
        return None
    faturamento = (renda + custos) / (1 - imposto)
    preco_hora = faturamento / horas_vendidas
    sugerido = _ceil_to(preco_hora, 5)
    return {
        "horasVendidasMes": horas_vendidas,
        "faturamentoMes": faturamento,
        "precoHora": preco_hora,
        "precoSugerido": sugerido,
        "mensal1x": sugerido * 4,
        "mensal2x": sugerido * 8,
        "precoPosicionado": _ceil_to(sugerido * 1.4, 5),
    }


def calcular_ganho_aula(c: CalculoIn, preco_hora: Optional[float]) -> Optional[dict]:
    preco = _clampf(preco_hora, 0, 100_000)
    custos = _clampf(c.custosMensais, 0, 1_000_000)
    imposto = _clampf(c.impostoPct, 0, 50) / 100
    horas_vendidas = _horas_vendidas(c.horasSemana, c.semanasFerias, c.faltasPct)
    if horas_vendidas <= 0 or preco <= 0:
        return None
    faturamento = preco * horas_vendidas
    imposto_mes = faturamento * imposto
    posicionado = _ceil_to(preco * 1.4, 5)
    return {
        "horasVendidasMes": horas_vendidas,
        "faturamentoMes": faturamento,
        "impostoMes": imposto_mes,
        "rendaLiquida": faturamento - imposto_mes - custos,
        "mensal1x": preco * 4,
        "mensal2x": preco * 8,
        "precoPosicionado": posicionado,
        "rendaPosicionada": posicionado * horas_vendidas * (1 - imposto) - custos,
    }


def preco_hora_base(c: CalculoIn) -> float:
    if c.cobranca == "mensalidade":
        return mensalidade_para_hora(c.mensalidadeInformada, c.aulasSemanaPlano)
    return c.precoHoraInformado if c.precoHoraInformado is not None else 0.0


def brl(v: float, casas: int = 0) -> str:
    t = f"{abs(v):,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{'-' if v < 0 else ''}R$ {t}"


def num1(v: float) -> str:
    t = f"{v:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return t[:-2] if t.endswith(",0") else t


def _posicao(preco: float, sujeito: str) -> str:
    lo, hi = FAIXA_MERCADO
    faixa = f"({brl(lo)} a {brl(hi)} por hora)"
    if preco < lo:
        return f"{sujeito} está <strong>abaixo da média do mercado</strong> {faixa}. Você provavelmente pode cobrar mais."
    if preco > hi:
        return f"{sujeito} está <strong>acima da média do mercado</strong> {faixa}."
    return f"{sujeito} está <strong>dentro da média do mercado</strong> {faixa}."


def _linhas(rows: list[tuple[str, str]]) -> str:
    return "".join(
        f'<tr><td style="padding:6px 0;color:#6b7280;">{html.escape(k)}</td>'
        f'<td style="padding:6px 0 6px 16px;text-align:right;color:#111827;font-weight:bold;">{html.escape(v)}</td></tr>'
        for k, v in rows
    )


def render_calculo_email(c: CalculoIn, lead: PlatformToolLead) -> tuple[str, str]:
    """(assunto, html). Só números formatados aqui: nada de texto do navegador."""
    from app.services.notifications import _platform_email_layout

    a = 'style="color:#F07B30;"'
    custos = _clampf(c.custosMensais, 0, 1_000_000)
    premissas = [
        ("Custos mensais", brl(custos)),
        ("Horas de aula por semana", f"{num1(_clampf(c.horasSemana, 0, 80))} h"),
        ("Semanas de férias por ano", num1(_clampf(c.semanasFerias, 0, 26))),
        ("Faltas não pagas", f"{num1(_clampf(c.faltasPct, 0, 90))}%"),
        ("Imposto sobre o faturamento", f"{num1(_clampf(c.impostoPct, 0, 50))}%"),
    ]

    if c.modo == "cobrar":
        r = calcular_preco_aula(c)
        premissas.insert(0, ("Renda desejada por mês", brl(_clampf(c.rendaDesejada, 0, 1_000_000))))
        if r is None:
            destaque = '<p style="color:#374151;">Faltou a renda desejada ou as horas de aula por semana para calcular o preço.</p>'
            resultado = posicao = ""
        else:
            destaque = (
                '<p style="margin:0;color:#6b7280;font-size:13px;text-transform:uppercase;letter-spacing:1px;">Seu preço mínimo</p>'
                f'<p style="margin:6px 0 0;font-size:34px;font-weight:bold;color:#111827;">{brl(r["precoSugerido"])}<span style="font-size:16px;color:#6b7280;"> /hora</span></p>'
                f'<p style="margin:4px 0 0;color:#6b7280;font-size:13px;">Cálculo exato: {brl(r["precoHora"], 2)} por hora, arredondado para cima.</p>'
            )
            resultado = _linhas([
                ("Mensalidade, 1 aula por semana", brl(r["mensal1x"])),
                ("Mensalidade, 2 aulas por semana", brl(r["mensal2x"])),
                ("Horas que viram receita por mês", f"{num1(r['horasVendidasMes'])} h"),
                ("Faturamento necessário por mês", brl(r["faturamentoMes"])),
            ])
            posicao = (
                f"<p>{_posicao(r['precoSugerido'], 'Seu preço mínimo')}</p>"
                "<p>Com a gestão bem estruturada (contrato, agenda com regras e cobrança automática), dá para se "
                f"posicionar até 40% acima: cerca de <strong>{brl(r['precoPosicionado'])} por hora</strong>.</p>"
            )
        assunto = "Seu cálculo: quanto cobrar por aula"
    else:
        preco = preco_hora_base(c)
        g = calcular_ganho_aula(c, preco)
        if c.cobranca == "mensalidade":
            premissas.insert(0, ("Mensalidade cobrada", brl(_clampf(c.mensalidadeInformada, 0, 1_000_000))))
            premissas.insert(1, ("Aulas de 1 h por semana no plano", num1(_clampf(c.aulasSemanaPlano, 1, 7))))
        else:
            premissas.insert(0, ("Valor da hora-aula", brl(_clampf(c.precoHoraInformado, 0, 100_000), 2)))
        if g is None:
            destaque = '<p style="color:#374151;">Faltou o valor cobrado ou as horas de aula por semana para calcular a renda.</p>'
            resultado = posicao = ""
        else:
            cor = "#b91c1c" if g["rendaLiquida"] < 0 else "#111827"
            destaque = (
                '<p style="margin:0;color:#6b7280;font-size:13px;text-transform:uppercase;letter-spacing:1px;">Sua renda líquida</p>'
                f'<p style="margin:6px 0 0;font-size:34px;font-weight:bold;color:{cor};">{brl(g["rendaLiquida"])}<span style="font-size:16px;color:#6b7280;"> /mês</span></p>'
                f'<p style="margin:4px 0 0;color:#6b7280;font-size:13px;">O que sobra depois de pagar {brl(g["impostoMes"])} de imposto e {brl(custos)} de custos.</p>'
            )
            linhas = [
                ("Faturamento bruto por mês", brl(g["faturamentoMes"])),
                ("Horas que viram receita por mês", f"{num1(g['horasVendidasMes'])} h"),
            ]
            if c.cobranca == "mensalidade":
                linhas.append(("Sua hora-aula equivale a", brl(preco, 2)))
            else:
                linhas += [
                    ("Mensalidade, 1 aula por semana", brl(g["mensal1x"])),
                    ("Mensalidade, 2 aulas por semana", brl(g["mensal2x"])),
                ]
            resultado = _linhas(linhas)
            posicao = (
                f"<p>{_posicao(preco, 'Sua hora-aula')}</p>"
                f"<p>Cobrando 40% a mais, cerca de <strong>{brl(g['precoPosicionado'])} por hora</strong>, sua renda "
                f"líquida iria para <strong>{brl(g['rendaPosicionada'])} por mês</strong> com as mesmas horas.</p>"
            )
        assunto = "Seu cálculo: quanto você vai ganhar por mês"

    tabela_resultado = (
        f'<table width="100%" cellpadding="0" cellspacing="0" style="margin-top:16px;font-size:14px;">{resultado}</table>'
        if resultado else ""
    )
    content = f"""
    <p style="margin:0 0 20px;color:#374151;line-height:1.6;">
      Aqui está o cálculo que você fez na
      <a href="{_site()}{CALCULADORA_PATH}" {a}>calculadora de faturamento do Bazarof</a>.
    </p>
    <div style="border:1px solid #e5e7eb;border-radius:8px;padding:20px 22px;">
      {destaque}
      {tabela_resultado}
    </div>
    <div style="margin-top:16px;color:#374151;line-height:1.6;font-size:15px;">{posicao}</div>
    <p style="margin:24px 0 6px;color:#111827;font-weight:bold;font-size:14px;">Dados usados no cálculo</p>
    <table width="100%" cellpadding="0" cellspacing="0" style="font-size:14px;">{_linhas(premissas)}</table>
    <p style="margin:24px 0 0;color:#374151;line-height:1.6;">
      Quer entender as faixas de preço do mercado? Leia
      <a href="{_site()}{ARTIGO_PRECO_PATH}" {a}>quanto cobrar por aula particular de inglês</a>.
      Para proteger essa renda das faltas, monte sua
      <a href="{_site()}{GERADOR_PATH}" {a}>política de cancelamento</a> grátis.
    </p>
    <p style="margin:24px 0 0;color:#374151;line-height:1.6;">
      No Bazarof, a mensalidade de cada aluno é cobrada no automático por Pix, boleto ou cartão, e o contrato é
      assinado digitalmente. <a href="{_site()}/register" {a}>Teste grátis por 7 dias</a>.
    </p>
    <p style="margin:28px 0 0;color:#9ca3af;font-size:12px;line-height:1.6;">{_rodape_lista(lead, "o cálculo")}</p>"""

    return assunto, _platform_email_layout(content)


# ---------------------------------------------------------------------------
# Leads e limites
# ---------------------------------------------------------------------------

def _today() -> date:
    return datetime.utcnow().date()


def _sent_today(session: Session) -> int:
    total = session.exec(
        select(func.coalesce(func.sum(PlatformToolLead.day_count), 0)).where(PlatformToolLead.day == _today())
    ).one()
    return int(total or 0)


def register_request(session: Session, email: str, tool: str, marketing_opt_in: bool) -> PlatformToolLead:
    """Cria ou atualiza o lead e reserva um envio do dia. Levanta LimitReached.

    O consentimento só é ligado aqui, nunca desligado: desmarcar a caixa num
    pedido novo não retira o "sim" anterior (para sair, existe o link de
    descadastro). Pedido novo com a caixa marcada depois de um descadastro
    vale como novo consentimento.
    """
    email = email.strip().lower()
    if _sent_today(session) >= GLOBAL_PER_DAY:
        logger.warning("tool_leads: limite global diário (%d) atingido", GLOBAL_PER_DAY)
        raise LimitReached("global")

    lead = session.exec(
        select(PlatformToolLead).where(PlatformToolLead.email == email, PlatformToolLead.tool == tool)
    ).first()
    now = datetime.utcnow()
    if lead is None:
        lead = PlatformToolLead(email=email, tool=tool, unsubscribe_token=secrets.token_urlsafe(32))

    if lead.day != _today():
        lead.day, lead.day_count = _today(), 0
    if lead.day_count >= PER_ADDRESS_PER_DAY:
        raise LimitReached("address")

    lead.day_count += 1
    lead.request_count += 1
    if marketing_opt_in and (not lead.marketing_opt_in or lead.unsubscribed_at):
        lead.marketing_opt_in, lead.opt_in_at, lead.unsubscribed_at = True, now, None
    lead.updated_at = now
    session.add(lead)
    try:
        session.commit()
    except IntegrityError:
        # Dois pedidos simultâneos para o mesmo endereço: o outro criou a linha.
        session.rollback()
        return register_request(session, email, tool, marketing_opt_in)
    session.refresh(lead)
    return lead


def send_policy_email(session: Session, lead_id: int, politica: dict) -> bool:
    p = PoliticaIn.model_validate(politica)
    return _deliver(session, lead_id, lambda lead: render_policy_email(p, lead))


def send_calculo_email(session: Session, lead_id: int, calculo: dict) -> bool:
    c = CalculoIn.model_validate(calculo)
    return _deliver(session, lead_id, lambda lead: render_calculo_email(c, lead))


def _deliver(session: Session, lead_id: int, render) -> bool:
    lead = session.get(PlatformToolLead, lead_id)
    if lead is None:
        return False
    subject, body = render(lead)

    from app.services.notifications import email_service

    ok, err = email_service.send_raw(to=lead.email, subject=subject, html=body)
    lead.last_error = None if ok else (err or "Falha no envio.")[:500]
    if ok:
        lead.last_sent_at = datetime.utcnow()
    session.add(lead)
    session.commit()
    return ok


def unsubscribe(session: Session, token: str) -> bool:
    lead = session.exec(select(PlatformToolLead).where(PlatformToolLead.unsubscribe_token == token)).first()
    if lead is None:
        return False
    # Sair da lista vale para o endereço, não só para a ferramenta do link.
    now = datetime.utcnow()
    for row in session.exec(select(PlatformToolLead).where(PlatformToolLead.email == lead.email)).all():
        if not row.unsubscribed_at:
            row.marketing_opt_in = False
            row.unsubscribed_at = row.updated_at = now
            session.add(row)
    session.commit()
    return True
