"""
Sanitização de HTML em campos de texto livre.

Defesa em profundidade contra XSS armazenado: a CSP (script-src 'self') já
bloqueia execução de <script> injetado, mas sanitizar na entrada ajuda quando:
  - O conteúdo é renderizado em contexto SEM CSP (e-mail HTML enviado via
    Resend, PDF gerado por fpdf2, export JSON consumido por outro sistema).
  - O navegador do usuário tem extensão que afrouxa CSP.
  - Atacante encontra um modo de elevar bypass (relatórios de CVE em CSP).

Estratégia: usamos `nh3` (binding Rust de ammonia, sucessor de bleach que
foi deprecado em 2023). 10x mais rápido e mantido.

Dois modos:
  - `strip_all_html(s)`: remove TODAS as tags, devolve só texto. Default pra
    campos como bio, notes, descriptions onde HTML nunca é intencional.
  - `clean_safe_html(s)`: mantém tags básicas (b, i, em, strong, br, p, ul,
    ol, li, a). Use quando UI realmente renderizar HTML (rich-text editor).

NÃO usar pra inputs que vão pra SQL — Pydantic já barra tipo errado e o
SQLAlchemy parametriza. Sanitização aqui é só pra contexto HTML/PDF/email.
"""
from typing import Optional

import nh3

# Allowlist mínima — apenas inline formatting. Sem <script>, <iframe>, <object>,
# <embed>, <style>, <link>, on* handlers, etc.
_SAFE_TAGS = {"b", "i", "em", "strong", "u", "br", "p", "ul", "ol", "li", "a"}
# `rel` é gerenciado pelo link_rel="noopener noreferrer" — nh3 panica se
# também aparecer aqui (conflito de fontes).
_SAFE_ATTRS = {
    "a": {"href", "title", "target"},
}
# href com allowlist: http/https/mailto. Bloqueia javascript:/data:/file:.
_SAFE_URL_SCHEMES = {"http", "https", "mailto"}


def strip_all_html(s: Optional[str]) -> Optional[str]:
    """Remove TODAS as tags HTML. Devolve só texto puro.

    Use em campos onde HTML nunca faz sentido: bio, notes, description,
    pedagogical_notes, preferred_schedule, full_name, etc.

    None/vazio passam transparentemente.
    """
    if s is None:
        return None
    if not isinstance(s, str):
        return s
    # tags=set() = remove tudo. attributes=set() idem.
    cleaned = nh3.clean(s, tags=set(), attributes={})
    return cleaned


def clean_safe_html(s: Optional[str]) -> Optional[str]:
    """Mantém apenas tags inline básicas (b, i, em, strong, br, p, ul, ol, li, a).

    Use quando UI renderizar HTML intencional (rich-text editor). Atributos
    `href` sanitizados via allowlist de protocolos.
    """
    if s is None:
        return None
    if not isinstance(s, str):
        return s
    return nh3.clean(
        s,
        tags=_SAFE_TAGS,
        attributes=_SAFE_ATTRS,
        url_schemes=_SAFE_URL_SCHEMES,
        link_rel="noopener noreferrer",
    )
