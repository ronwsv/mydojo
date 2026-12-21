"""
Captura de e-mail nas ferramentas grátis do site (ver app/services/tool_leads.py).

  public_router → /api/v1/public/tools/...   formulário "Receber por e-mail" e descadastro
  admin_router  → /api/v1/admin/tool-leads/  lista para o super-admin
"""
import html
import logging

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from sqlmodel import select

from app.api.deps import CurrentSuperadmin, SessionDep
from app.core.email_validation import ensure_email_domain_accepts_mail
from app.core.rate_limit import limiter
from app.models.platform import PlatformToolLead
from app.schemas.tool_leads import CalculoEmailRequest, PoliticaEmailRequest, ToolLeadAdmin
from app.services import tool_leads

logger = logging.getLogger(__name__)

public_router = APIRouter()
admin_router = APIRouter()

_ACCEPTED = {"ok": True}


def _capturar(session, payload, tool: str) -> int | None:
    """Validação e limites comuns aos formulários. Devolve o id do lead, ou
    None quando o honeypot foi preenchido (nada a enviar)."""
    if payload.website.strip():
        # Honeypot preenchido: responde como sucesso para o robô não insistir.
        logger.info("tool_leads: honeypot preenchido, pedido ignorado (%s)", tool)
        return None

    ensure_email_domain_accepts_mail(payload.email, "email")

    try:
        lead = tool_leads.register_request(session, payload.email, tool, payload.marketing_opt_in)
    except tool_leads.LimitReached as exc:
        if str(exc) == "global":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="O envio por e-mail está indisponível agora. O resultado continua na página.",
            )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Este endereço já recebeu e-mails desta ferramenta várias vezes hoje. Tente amanhã.",
        )
    return lead.id


@public_router.post("/politica-cancelamento/email", status_code=status.HTTP_202_ACCEPTED)
@limiter.limit("5/hour")
def email_politica(request: Request, payload: PoliticaEmailRequest, session: SessionDep):
    lead_id = _capturar(session, payload, tool_leads.TOOL_POLITICA)
    if lead_id is not None:
        from app.worker.tasks import send_tool_policy_email

        send_tool_policy_email.delay(lead_id, payload.politica.model_dump())
    return _ACCEPTED


@public_router.post("/calculadora/email", status_code=status.HTTP_202_ACCEPTED)
@limiter.limit("5/hour")
def email_calculo(request: Request, payload: CalculoEmailRequest, session: SessionDep):
    lead_id = _capturar(session, payload, tool_leads.TOOL_CALCULADORA)
    if lead_id is not None:
        from app.worker.tasks import send_tool_calc_email

        send_tool_calc_email.delay(lead_id, payload.calculo.model_dump())
    return _ACCEPTED


_PAGE = """<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>Bazarof · Descadastro</title></head>
<body style="margin:0;background:#f4f4f5;font-family:Arial,sans-serif;color:#111827;">
<div style="max-width:440px;margin:64px auto;padding:32px;background:#fff;border-radius:8px;">
<p style="margin:0 0 16px;font-weight:bold;font-size:20px;">Bazarof</p>{body}</div></body></html>"""


def _page(body: str, code: int = 200) -> HTMLResponse:
    return HTMLResponse(_PAGE.format(body=body), status_code=code)


_INVALIDO = '<p style="line-height:1.6;">Este link de descadastro não é válido. Se quiser sair da lista, responda qualquer e-mail nosso ou escreva para contato@bazarof.com.br.</p>'


@public_router.get("/descadastrar", response_class=HTMLResponse)
def descadastrar_confirmar(token: str = ""):
    # GET só mostra o botão: leitores de e-mail e antivírus abrem links
    # sozinhos, e isso não pode tirar ninguém da lista.
    if not token:
        return _page(_INVALIDO, 404)
    t = html.escape(token, quote=True)
    return _page(
        '<p style="line-height:1.6;">Quer parar de receber dicas do Bazarof neste endereço?</p>'
        f'<form method="post" action="?token={t}">'
        '<button type="submit" style="margin-top:8px;padding:12px 24px;border:0;border-radius:8px;'
        'background:#F07B30;color:#fff;font-weight:bold;font-size:15px;cursor:pointer;">Sim, descadastrar</button>'
        "</form>"
    )


@public_router.post("/descadastrar", response_class=HTMLResponse)
@limiter.limit("20/hour")
def descadastrar(request: Request, session: SessionDep, token: str = ""):
    if not token or not tool_leads.unsubscribe(session, token):
        return _page(_INVALIDO, 404)
    return _page('<p style="line-height:1.6;">Pronto. Você não vai mais receber dicas do Bazarof neste endereço.</p>')


@admin_router.get("/", response_model=list[ToolLeadAdmin])
def list_tool_leads(_: CurrentSuperadmin, session: SessionDep):
    return session.exec(select(PlatformToolLead).order_by(PlatformToolLead.updated_at.desc())).all()
