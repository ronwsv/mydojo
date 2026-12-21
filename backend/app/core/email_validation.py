"""
Validação de e-mail digitado em formulários PÚBLICOS (sem login).

Motivo: em 31/10/2026 alguém criou 3 escolas-lixo com e-mail do domínio
descartável fldubai.com; duas nunca verificaram o e-mail e ficaram como
tenants "fantasma". Antes disso o cadastro só checava o formato.

Camadas (nesta ordem):
  1. Sintaxe — pacote email-validator (sem rede). Também recusa domínios de
     uso especial (.test, .local, .invalid…).
  2. Domínio descartável — lista pública em app/core/data/disposable_domains.txt
     (instruções de atualização no cabeçalho do arquivo). Subdomínio de domínio
     listado também cai (a.b.fldubai.com → fldubai.com).
  3. DNS — o domínio precisa aceitar e-mail: MX, ou A/AAAA como fallback
     (RFC 5321 §5). Recusa só quando a resposta é DEFINITIVA: NXDOMAIN, null MX
     (RFC 7505) ou nenhum registro de e-mail. Timeout, SERVFAIL, falta de rede
     ou de resolv.conf → deixa passar (fail open): um soluço de DNS nunca pode
     barrar um cadastro legítimo. Timeout curto e cache em memória por domínio.

As camadas 1 e 2 são baratas e rodam dentro dos validators do Pydantic. A 3 faz
I/O de rede e por isso NÃO roda no validator (a validação do corpo acontece no
event loop, mesmo em endpoint `def`): o endpoint chama
`ensure_email_domain_accepts_mail` (em endpoint `async`, via threadpool).

NÃO usar em login, esqueci-a-senha nem reenvio de verificação: esses fluxos
precisam aceitar o que já está no banco e não podem revelar se a conta existe.
"""

from __future__ import annotations

import ipaddress
import logging
import threading
import time
from enum import Enum
from functools import lru_cache
from pathlib import Path

import dns.exception
import dns.resolver
from email_validator import EmailNotValidError, validate_email
from fastapi import HTTPException
from pydantic_core import PydanticCustomError

from app.core.config import settings

logger = logging.getLogger(__name__)

MSG_INVALID = "E-mail inválido. Confira se digitou certo."
MSG_DISPOSABLE = "Use um e-mail permanente — endereços temporários não são aceitos."
MSG_DOMAIN = "O domínio deste e-mail não existe ou não recebe e-mails. Confira se digitou certo."
MSG_TYPO = "Parece um erro de digitação. Você quis dizer {suggestion}?"

_DISPOSABLE_FILE = Path(__file__).parent / "data" / "disposable_domains.txt"


class EmailRejected(ValueError):
    """E-mail recusado. `code` vai como `type` no 422; `message` é o texto pro usuário."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------------------
# Sugestão de digitação (mesma regra de frontend/src/lib/util/email-suggest.ts)
# ---------------------------------------------------------------------------
# Domínios como gmial.com/hotmial.com EXISTEM e estão na lista de descartáveis
# (são armadilhas de erro de digitação). Barrar está certo, mas a mensagem útil
# é "Você quis dizer …@gmail.com?", não "endereço temporário".

_PROVIDERS = (
    "gmail.com", "hotmail.com", "outlook.com", "live.com", "yahoo.com",
    "yahoo.com.br", "icloud.com", "uol.com.br", "bol.com.br", "terra.com.br", "msn.com",
)
# Domínios reais a 1–2 letras de um provedor: nunca sugerir troca para eles.
_KNOWN_VALID = frozenset(_PROVIDERS) | frozenset({
    "mail.com", "email.com", "gmx.com", "gmx.net", "ymail.com", "me.com", "mac.com",
    "hotmail.com.br", "outlook.com.br", "live.com.br", "globo.com", "globomail.com",
    "ig.com.br", "r7.com", "zipmail.com.br", "aol.com", "proton.me", "protonmail.com",
})


def _edit_distance(a: str, b: str) -> int:
    """Levenshtein com transposição de vizinhos (gmial ↔ gmail conta 1)."""
    d = [[i if j == 0 else (j if i == 0 else 0) for j in range(len(b) + 1)] for i in range(len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[len(a)][len(b)]


def suggest_email(email: str) -> str | None:
    """E-mail com o domínio corrigido (ex.: fulano@gmail.com) ou None."""
    value = (email or "").strip()
    at = value.rfind("@")
    if at < 1 or at == len(value) - 1:
        return None
    local, domain = value[:at], value[at + 1:].lower()
    if domain in _KNOWN_VALID or len(domain) < 4:
        return None
    max_distance = 2 if len(domain) >= 9 else 1
    best, best_dist = None, max_distance + 1
    for provider in _PROVIDERS:
        # Mesma 1ª letra: erro de digitação raramente começa errado, e isso evita
        # sugerir hotmail.com para yopmail.com (descartável a 2 letras de distância).
        if domain[0] != provider[0]:
            continue
        dist = _edit_distance(domain, provider)
        if dist < best_dist:
            best, best_dist = provider, dist
    return f"{local}@{best}" if best else None


def _reject(email: str, code: str, message: str) -> EmailRejected:
    """Se o domínio recusado parece erro de digitação, troca a mensagem pela sugestão."""
    suggestion = suggest_email(email)
    if suggestion:
        return EmailRejected("email_typo", MSG_TYPO.format(suggestion=suggestion))
    return EmailRejected(code, message)


# ---------------------------------------------------------------------------
# 1. Sintaxe
# ---------------------------------------------------------------------------

def _parse(email: str) -> tuple[str, str]:
    """Retorna (e-mail normalizado, domínio em ASCII minúsculo) ou levanta EmailRejected."""
    try:
        info = validate_email((email or "").strip(), check_deliverability=False)
    except EmailNotValidError as exc:
        raise EmailRejected("email_invalid", MSG_INVALID) from exc
    return info.normalized, info.ascii_domain.lower()


# ---------------------------------------------------------------------------
# 2. Domínios descartáveis
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _disposable_domains() -> frozenset[str]:
    """Carrega a lista uma vez por processo."""
    with _DISPOSABLE_FILE.open(encoding="utf-8") as fh:
        return frozenset(
            line.strip().lower()
            for line in fh
            if line.strip() and not line.lstrip().startswith("#")
        )


def is_disposable_domain(domain: str) -> bool:
    """True se o domínio, ou algum domínio-pai dele, está na lista."""
    labels = domain.strip().lower().rstrip(".").split(".")
    blocked = _disposable_domains()
    # Para em len-1: o TLD sozinho ("com") nunca é candidato.
    return any(".".join(labels[i:]) in blocked for i in range(len(labels) - 1))


def validate_email_offline(email: str) -> str:
    """Camadas 1 + 2 (sem rede). Retorna o e-mail normalizado."""
    normalized, domain = _parse(email)
    if is_disposable_domain(domain):
        raise _reject(email, "email_disposable", MSG_DISPOSABLE)
    return normalized


def external_email_field(value: str) -> str:
    """Para usar dentro de `@field_validator`: erro sai no 422 sem o prefixo
    "Value error, " que o Pydantic põe em ValueError comum."""
    try:
        return validate_email_offline(value)
    except EmailRejected as exc:
        raise PydanticCustomError(exc.code, exc.message) from exc


# ---------------------------------------------------------------------------
# 3. DNS
# ---------------------------------------------------------------------------

class DomainStatus(str, Enum):
    OK = "ok"                # tem MX (ou A/AAAA público)
    NOT_FOUND = "not_found"  # NXDOMAIN — o domínio não existe
    NO_MAIL = "no_mail"      # existe, mas null MX / sem MX nem A/AAAA
    UNKNOWN = "unknown"      # timeout, SERVFAIL, sem rede… → fail open


_CACHE_TTL = {
    DomainStatus.OK: 6 * 3600,
    # Recusas expiram antes: alguém pode estar configurando o domínio agora.
    DomainStatus.NOT_FOUND: 3600,
    DomainStatus.NO_MAIL: 3600,
}
_CACHE_MAX = 2048
_cache: dict[str, tuple[DomainStatus, float]] = {}
_cache_lock = threading.Lock()


def clear_dns_cache() -> None:
    with _cache_lock:
        _cache.clear()


def _resolve(domain: str, rdtype: str):
    """Consulta isolada (ponto de mock dos testes). Resolver próprio: não mexe
    no resolver default do dnspython, que é global do processo."""
    resolver = dns.resolver.Resolver()  # lê /etc/resolv.conf; pode levantar NoResolverConfiguration
    timeout = settings.EMAIL_DNS_TIMEOUT_SECONDS
    resolver.timeout = timeout
    resolver.lifetime = timeout
    return resolver.resolve(domain, rdtype, search=False)


def _has_global_address(domain: str, rdtype: str) -> bool:
    """A/AAAA com pelo menos um IP público. IP privado/loopback não conta
    (mesmo critério do email-validator). NoAnswer → False."""
    try:
        answer = _resolve(domain, rdtype)
    except dns.resolver.NoAnswer:
        return False
    for record in answer:
        try:
            if ipaddress.ip_address(record.address).is_global:
                return True
        except ValueError:
            continue
    return False


def _query_domain(domain: str) -> DomainStatus:
    try:
        try:
            answer = _resolve(domain, "MX")
        except dns.resolver.NoAnswer:
            # Sem MX: fallback A, depois AAAA (RFC 5321 §5).
            if _has_global_address(domain, "A") or _has_global_address(domain, "AAAA"):
                return DomainStatus.OK
            return DomainStatus.NO_MAIL
        # Null MX (RFC 7505): "0 ." = o domínio declara que não recebe e-mail.
        exchanges = [str(r.exchange).rstrip(".") for r in answer]
        if not any(exchanges):
            return DomainStatus.NO_MAIL
        return DomainStatus.OK
    except dns.resolver.NXDOMAIN:
        return DomainStatus.NOT_FOUND
    except dns.exception.Timeout:  # inclui LifetimeTimeout
        logger.warning("Validação de e-mail: timeout de DNS para %s — aceitando (fail open)", domain)
        return DomainStatus.UNKNOWN
    except dns.resolver.NoNameservers:  # SERVFAIL/REFUSED em todos os servidores
        logger.warning("Validação de e-mail: servidores DNS falharam para %s — aceitando (fail open)", domain)
        return DomainStatus.UNKNOWN
    except dns.resolver.NoResolverConfiguration:
        logger.warning("Validação de e-mail: sem configuração de DNS no host — aceitando (fail open)")
        return DomainStatus.UNKNOWN
    except OSError as exc:  # rede indisponível
        logger.warning("Validação de e-mail: erro de rede no DNS para %s (%s) — aceitando", domain, exc)
        return DomainStatus.UNKNOWN
    except dns.exception.DNSException as exc:
        # Qualquer outra falha do dnspython (resposta malformada, YXDOMAIN…) não
        # é prova de que o domínio não existe.
        logger.warning("Validação de e-mail: falha de DNS para %s (%s) — aceitando", domain, type(exc).__name__)
        return DomainStatus.UNKNOWN


def check_domain_dns(domain: str) -> DomainStatus:
    """Status do domínio, com cache em memória (UNKNOWN nunca é cacheado)."""
    domain = domain.strip().lower().rstrip(".")
    now = time.monotonic()
    with _cache_lock:
        hit = _cache.get(domain)
        if hit and hit[1] > now:
            return hit[0]

    result = _query_domain(domain)  # fora do lock: pode levar segundos

    ttl = _CACHE_TTL.get(result)
    if ttl:
        with _cache_lock:
            if len(_cache) >= _CACHE_MAX:
                _cache.pop(next(iter(_cache)))  # descarta o mais antigo
            _cache[domain] = (result, now + ttl)
    return result


def validate_email_dns(email: str) -> None:
    """Camada 3. Levanta EmailRejected só se o domínio com certeza não recebe e-mail."""
    if not settings.EMAIL_DNS_CHECK_ENABLED:
        return
    _, domain = _parse(email)
    result = check_domain_dns(domain)
    if result in (DomainStatus.NOT_FOUND, DomainStatus.NO_MAIL):
        logger.info("Validação de e-mail: domínio %s recusado (%s)", domain, result.value)
        raise _reject(email, "email_domain", MSG_DOMAIN)


def validate_external_email(email: str) -> str:
    """Todas as camadas. Retorna o e-mail normalizado ou levanta EmailRejected."""
    normalized = validate_email_offline(email)
    validate_email_dns(normalized)
    return normalized


def ensure_email_domain_accepts_mail(email: str, field: str) -> None:
    """Camada 3 para endpoints: 422 no mesmo formato do erro de validação do
    FastAPI (`detail` = lista com `loc`), pra o front mostrar ao lado do campo.
    Bloqueante (DNS): em endpoint `async`, chamar via run_in_threadpool."""
    try:
        validate_email_dns(email)
    except EmailRejected as exc:
        raise HTTPException(
            status_code=422,  # mesmo status do erro de validação do FastAPI
            detail=[{"type": exc.code, "loc": ["body", field], "msg": exc.message}],
        ) from exc
