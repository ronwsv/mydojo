"""
Utilitários compartilhados entre schemas Pydantic.

URL validation: rejeita protocolos perigosos (javascript:, data:, file:, vbscript:)
mesmo quando o frontend escapa o atributo href — defesa em profundidade contra
XSS via campo livre. Aceita apenas http: e https:.
"""
from urllib.parse import urlparse

# Allowlist explícita. blocklist (rejeitar javascript:) é frágil — atacante
# acha variações (`Java Script:`, `j&NewLine;avascript:`). Allowlist é robusta
# porque qualquer protocolo novo precisa ser adicionado explicitamente.
_SAFE_URL_SCHEMES = {"http", "https"}

# Tamanho máximo razoável pra URL — RFC 7230 sugere 8000 bytes como limite
# prático. Por aqui 2KB é mais que folgado pra qualquer caso legítimo
# (instagram, drive, youtube, etc.) e bloqueia payloads exploit/DoS.
URL_MAX_LENGTH = 2000


def validate_safe_url(v: str) -> str:
    """Valida que `v` é uma URL com protocolo seguro. Strip aplicado.

    Levanta ValueError com mensagem amigável caso:
    - vazia / muito longa
    - sem scheme ou netloc
    - scheme fora da allowlist (http/https)

    Use em pydantic field_validator:
        @field_validator("url")
        @classmethod
        def validate_url(cls, v: str) -> str:
            return validate_safe_url(v)
    """
    v = (v or "").strip()
    if not v:
        raise ValueError("URL não pode ser vazia.")
    if len(v) > URL_MAX_LENGTH:
        raise ValueError(f"URL muito longa (máximo {URL_MAX_LENGTH} caracteres).")
    try:
        parsed = urlparse(v)
    except Exception as exc:
        raise ValueError(f"URL inválida: {exc}") from exc
    if not parsed.scheme or not parsed.netloc:
        raise ValueError("URL deve ser válida (ex: https://drive.google.com/...).")
    if parsed.scheme.lower() not in _SAFE_URL_SCHEMES:
        # Não cito os schemes rejeitados na mensagem pra não ensinar atacante
        # quais formas tentar.
        raise ValueError("URL deve começar com http:// ou https://.")
    return v


def validate_safe_url_optional(v):
    """Versão opcional: None / vazio → None. Útil pra campos Optional[str]."""
    if v is None:
        return None
    v = v.strip() if isinstance(v, str) else v
    if not v:
        return None
    return validate_safe_url(v)


# ---------------------------------------------------------------------------
# Tamanhos máximos compartilhados por campos de texto livre
# ---------------------------------------------------------------------------
#
# Sem isso, Pydantic aceita strings de tamanho ilimitado por padrão.
# Atacante manda 10 MB no campo `notes` e o backend grava no Postgres — DoS
# por storage + lentidão em SELECT que devolve o campo.
#
# Limites escolhidos com folga sobre o caso de uso real:
#   - SHORT: códigos, labels, slugs           → 80 chars
#   - NAME: nomes, títulos                    → 200 chars
#   - LINE: 1-2 linhas (descrições curtas)    → 500 chars
#   - PARAGRAPH: 1 parágrafo (notes, bio)     → 2.000 chars
#   - LONG: texto longo (description, body)   → 10.000 chars
#
# Use direto via Field(max_length=TEXT_PARAGRAPH_MAX) ou via _validate_text_len.
TEXT_SHORT_MAX = 80
TEXT_NAME_MAX = 200
TEXT_LINE_MAX = 500
TEXT_PARAGRAPH_MAX = 2_000
TEXT_LONG_MAX = 10_000


def sanitize_text(v):
    """Strip HTML em campo opcional de texto livre. Aceita None/vazio.

    Use em field_validator dos schemas Create/Update pra remover tags
    HTML/JS antes de salvar. CSP já bloqueia <script> renderizado pela SPA,
    mas o texto também sai em e-mails (Resend) e PDFs (fpdf2) onde CSP
    não vale — defesa em profundidade.

    Para texto com formatação intencional (rich-text editor), use
    `clean_safe_html` direto do `app.core.sanitize` em vez deste helper.
    """
    if v is None:
        return None
    if not isinstance(v, str):
        return v
    from app.core.sanitize import strip_all_html
    return strip_all_html(v)
