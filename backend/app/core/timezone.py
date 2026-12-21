"""
Timezone canônico do app — fixo em America/Sao_Paulo.

Por que fixo e não configurável por tenant: hoje a Bazarof atende só
professores brasileiros, e cada tenant compartilha agenda/cobrança/notificações
todas no mesmo fuso. Configurar por tenant teria custo de complexidade alto
(envio de notificação, batch de mensalidades, cron jobs) sem benefício real.
Se um dia houver tenant fora do Brasil, isso vira coluna em Tenant.

Por que **não** confiamos no navegador do user:
  - User pode estar viajando (acessa de outro país, hora do navegador != hora
    de operação real da escola).
  - User pode ter timezone configurado errado no SO.
  - Bot/script externo (API integration) não tem navegador.

Regra de ouro:
  - Banco de dados: SEMPRE UTC (já é assim com `datetime.utcnow()`).
  - Lógica de horário "operacional" do tenant (agenda, dia de cobrança,
    horário de envio): SEMPRE em America/Sao_Paulo.
  - Conversão acontece nos limites: entrada (parse) e saída (display).

Uso:
    from app.core.timezone import SAO_PAULO, now_sp, to_utc

    sp_dt = now_sp()                              # datetime aware em SP
    utc_dt = to_utc(sp_dt)                        # datetime aware em UTC
    sp_dt2 = from_utc_naive(utc_dt_naive)         # converte UTC naive → aware em SP
"""
from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import Optional

from zoneinfo import ZoneInfo

# Zona canônica do app. Sem horário de verão desde 2019 (Brasil aboliu DST).
SAO_PAULO = ZoneInfo("America/Sao_Paulo")
UTC = timezone.utc


def now_sp() -> datetime:
    """Hora atual em America/Sao_Paulo (aware)."""
    return datetime.now(SAO_PAULO)


def now_utc() -> datetime:
    """Hora atual em UTC (aware). Prefira esta sobre `datetime.utcnow()` —
    `utcnow()` retorna naive, o que mascara bugs de fuso."""
    return datetime.now(UTC)


def today_sp() -> date:
    """Data civil em São Paulo. Quando você precisa de `date.today()` mas
    operando no fuso correto, use isto — `date.today()` usa o fuso do SO
    (que em prod é UTC, então pode dar dia errado às 22h SP-23h SP)."""
    return now_sp().date()


def to_utc(dt: datetime) -> datetime:
    """Converte qualquer datetime para UTC aware.

    Aceita:
      - aware (qualquer fuso) → converte
      - naive → assume que já está em UTC (compatível com `datetime.utcnow()`
        legado espalhado pelo código)

    Use isto antes de salvar no banco para manter a invariante "UTC sempre".
    """
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def to_sp(dt: datetime) -> datetime:
    """Converte qualquer datetime para America/Sao_Paulo aware.

    Mesma regra de `to_utc`: naive vira UTC e depois é convertido pra SP.
    Use ao formatar horários para o usuário ou comparar com horários
    operacionais (ex: "é segunda 9h SP?").
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(SAO_PAULO)


def from_utc_naive(dt_naive: datetime) -> datetime:
    """Converte um datetime UTC naive (como salvo no banco) para aware em SP.
    Atalho idiomático para quando você lê do banco e quer exibir em SP."""
    if dt_naive.tzinfo is not None:
        return dt_naive.astimezone(SAO_PAULO)
    return dt_naive.replace(tzinfo=UTC).astimezone(SAO_PAULO)


def today_bounds_utc() -> tuple[datetime, datetime]:
    """Retorna (início, fim) do dia atual em SP como UTC naive (prontos para
    comparar com scheduled_at, salvo como UTC naive no banco).

    Use em queries que filtram "aulas de hoje" — evita a janela errada quando
    o servidor roda em UTC (o dia UTC pode ser diferente do dia SP após 21h).
    """
    now = now_sp()
    start = to_utc(now.replace(hour=0,  minute=0,  second=0,  microsecond=0)).replace(tzinfo=None)
    end   = to_utc(now.replace(hour=23, minute=59, second=59, microsecond=999999)).replace(tzinfo=None)
    return start, end


def combine_sp(d: date, t: time) -> datetime:
    """Combina `date` + `time` interpretando ambos como horário de SP.
    Retorna datetime aware em SP.

    Use ao construir a data/hora de uma aula a partir de `start_date` (data
    civil escolhida pelo user) + `start_time` (hora escolhida pelo user).
    Sem isso, `datetime.combine(date, time)` retorna naive que o resto do
    código interpreta como UTC — bug clássico nas recorrências.

    Se `t` já tem tzinfo, ignoramos e re-anchoramos em SP (frontend pode
    mandar `09:00:00-03:00` redundantemente; o offset é só hint).
    """
    naive = datetime.combine(d, t.replace(tzinfo=None))
    return naive.replace(tzinfo=SAO_PAULO)


def combine_sp_to_utc(d: date, t: time) -> datetime:
    """Atalho: combina date+time em SP e devolve UTC aware. Pronto para
    persistir no banco (UTC) ou comparar com `now_utc()`."""
    return combine_sp(d, t).astimezone(UTC)


def day_start_utc(d: date) -> datetime:
    """Início do dia civil em SP, em UTC naive (pronto pra comparar com
    colunas `datetime` do banco — todas armazenadas em UTC naive).

    Use no lugar de `datetime.combine(d, datetime.min.time())` em filtros
    do tipo `Lesson.scheduled_at >= X`. Sem esse helper, o cálculo ingênuo
    usa "meia-noite UTC" como começo do dia — perde as primeiras 3h do dia
    SP (00:00–03:00 SP que no banco estão como 03:00–06:00 UTC do mesmo
    dia civil)."""
    return combine_sp(d, time.min).astimezone(UTC).replace(tzinfo=None)


def day_end_utc(d: date) -> datetime:
    """Fim do dia civil em SP, em UTC naive (23:59:59.999999 SP → UTC).

    Use no lugar de `datetime.combine(d, datetime.max.time())` em filtros
    do tipo `Lesson.scheduled_at <= X`. Análogo a `day_start_utc`."""
    return combine_sp(d, time.max).astimezone(UTC).replace(tzinfo=None)


def format_sp(dt: datetime, fmt: str = "%d/%m/%Y às %H:%M") -> str:
    """Formata um datetime para string exibida ao usuário em horário de SP.

    Aceita aware (converte) e naive (assume UTC — compatível com colunas do
    banco que usam `datetime.utcnow()`). Use SEMPRE isto em vez de
    `dt.strftime(...)` direto quando o `dt` vem do banco e o texto vai pro
    user (email, WhatsApp, PDF) — caso contrário o user vê 3h adiantado.

    Para colunas `date` (não `datetime`), use direto `d.strftime("%d/%m/%Y")`
    — date civil é fuso-neutra.
    """
    return to_sp(dt).strftime(fmt)


def parse_iso_to_utc(iso: str) -> datetime:
    """Parse de string ISO 8601 e converte para UTC aware.

    Strings recebidas do frontend devem trazer offset explícito
    (ex: `2026-06-15T09:00:00-03:00`). Se vier sem offset, assumimos SP —
    é o fuso operacional da plataforma."""
    dt = datetime.fromisoformat(iso)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=SAO_PAULO)
    return dt.astimezone(UTC)
