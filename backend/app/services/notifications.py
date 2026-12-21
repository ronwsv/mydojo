"""
Serviço de notificações — canal Email via Resend.

Design:
  - EmailService é stateless e usa @property para ler as chaves do settings
    no momento do envio (não na construção), garantindo hot-reload de config.
  - Todos os templates são funções que retornam HTML simples sem dependências externas.
  - Falhas de envio são logadas mas NÃO geram exceção — o chamador verifica o bool retornado
    e registra o resultado no NotificationLog.
  - Se RESEND_API_KEY estiver vazia, os emails são simulados (logged only) sem erro.
"""

import base64
import html as _html
import logging
import smtplib
import time
from datetime import date, datetime
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

import httpx

from app.core.config import settings
from app.core.timezone import format_sp

logger = logging.getLogger(__name__)

_RESEND_URL = "https://api.resend.com/emails"

# Retry de envio: 3 tentativas com backoff 0s, 1s, 3s. Só retenta erros transitórios
# (timeout, conexão, 5xx). Erros permanentes (auth, 4xx) param na primeira.
_RETRY_DELAYS = (0.0, 1.0, 3.0)


def _is_transient_smtp_error(exc: Exception) -> bool:
    """Erros SMTP que justificam retry — exclui falha de auth e RCPT inválido."""
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return False
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return False
    if isinstance(exc, (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError, TimeoutError, ConnectionError)):
        return True
    return isinstance(exc, smtplib.SMTPException)


def _is_transient_http_status(status_code: int) -> bool:
    """5xx + 408/429 são transitórios; demais 4xx são permanentes."""
    return status_code >= 500 or status_code in (408, 429)


# ---------------------------------------------------------------------------
# Templates HTML
# ---------------------------------------------------------------------------

# Rodapé padrão: e-mails para alunos. Quem escreve para escola/equipe passa o seu.
FOOTER_STUDENT = "Você está recebendo este e-mail porque tem aulas agendadas com {tenant_name}."
FOOTER_SUPPORT = "Você está recebendo este e-mail porque abriu um chamado no suporte do Bazarof."
FOOTER_SCHOOL = "Você está recebendo este e-mail porque sua escola usa o Bazarof."
FOOTER_INTERNAL = "Alerta interno da plataforma Bazarof."


def _base_layout(content: str, tenant_name: str, footer: str | None = None) -> str:
    footer_text = (footer or FOOTER_STUDENT).format(tenant_name=tenant_name)
    return f"""
<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{tenant_name}</title>
</head>
<body style="margin:0;padding:0;background:#f4f4f5;font-family:Arial,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#f4f4f5;padding:32px 16px;">
    <tr><td align="center">
      <table width="600" cellpadding="0" cellspacing="0" style="background:#fff;border-radius:8px;overflow:hidden;max-width:600px;">
        <!-- Header -->
        <tr>
          <td style="background:#4F46E5;padding:24px 32px;">
            <p style="margin:0;color:#fff;font-size:20px;font-weight:bold;">{tenant_name}</p>
          </td>
        </tr>
        <!-- Body -->
        <tr>
          <td style="padding:32px;">
            {content}
          </td>
        </tr>
        <!-- Footer -->
        <tr>
          <td style="padding:16px 32px;background:#f9fafb;border-top:1px solid #e5e7eb;">
            <p style="margin:0;color:#6b7280;font-size:12px;text-align:center;">
              {footer_text}
            </p>
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""


def _render_welcome(student_name: str, tenant_name: str) -> str:
    content = f"""
    <h2 style="margin:0 0 16px;color:#111827;">Bem-vindo(a), {student_name}! 👋</h2>
    <p style="color:#374151;line-height:1.6;">
      Estamos muito felizes em ter você conosco em <strong>{tenant_name}</strong>.
      Sua jornada de aprendizado começa agora!
    </p>
    <p style="color:#374151;line-height:1.6;">
      Em breve você receberá informações sobre sua primeira aula.
      Qualquer dúvida, entre em contato com seu professor.
    </p>
    <p style="color:#374151;margin-top:24px;">Até breve! 🎉</p>"""
    return _base_layout(content, tenant_name)


def _render_lesson_reminder(
    student_name: str,
    lesson_dt: datetime,
    duration_minutes: int,
    lesson_type: str,
    online_link: Optional[str],
    tenant_name: str,
) -> str:
    type_labels = {
        "online": "Online",
        "presential": "Presencial",
        "conversation": "Conversation Class",
        "trial": "Aula Experimental",
    }
    type_label = type_labels.get(lesson_type, lesson_type.title())
    date_str = format_sp(lesson_dt, "%d/%m/%Y às %H:%M")

    link_block = ""
    if online_link:
        link_block = f"""
    <div style="margin:24px 0;padding:16px;background:#EEF2FF;border-radius:6px;">
      <p style="margin:0 0 8px;color:#4338CA;font-weight:bold;">Link da aula:</p>
      <a href="{online_link}" style="color:#4F46E5;word-break:break-all;">{online_link}</a>
    </div>"""

    content = f"""
    <h2 style="margin:0 0 16px;color:#111827;">Lembrete de aula 📅</h2>
    <p style="color:#374151;line-height:1.6;">Olá, <strong>{student_name}</strong>!</p>
    <p style="color:#374151;line-height:1.6;">
      Este é um lembrete da sua aula agendada:
    </p>
    <table style="width:100%;border-collapse:collapse;margin:16px 0;">
      <tr><td style="padding:8px 0;color:#6b7280;width:140px;">Data e hora</td>
          <td style="padding:8px 0;color:#111827;font-weight:bold;">{date_str}</td></tr>
      <tr><td style="padding:8px 0;color:#6b7280;">Duração</td>
          <td style="padding:8px 0;color:#111827;">{duration_minutes} minutos</td></tr>
      <tr><td style="padding:8px 0;color:#6b7280;">Tipo</td>
          <td style="padding:8px 0;color:#111827;">{type_label}</td></tr>
    </table>
    {link_block}
    <p style="color:#374151;margin-top:16px;">Até lá! 😊</p>"""
    return _base_layout(content, tenant_name)


def _render_invoice(
    student_name: str,
    amount: float,
    due_date: date,
    reference_month: Optional[str],
    pix_copy_paste: Optional[str],
    invoice_url: Optional[str],
    tenant_name: str,
    discount_rate: Optional[float] = None,
    discount_days: Optional[int] = None,
    fine_rate: Optional[float] = None,
    interest_rate: Optional[float] = None,
) -> str:
    amount_str = f"R$ {amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    due_str = due_date.strftime("%d/%m/%Y")
    period = f" — referente a {reference_month}" if reference_month else ""

    # Bloco verde de desconto antecipado quando há regra configurada.
    # discount_days=0 → "se pagar até o vencimento". >0 → "se pagar até N dias antes".
    discount_block = ""
    if discount_rate is not None and discount_rate > 0:
        from datetime import timedelta
        days = discount_days if discount_days is not None else 0
        discounted = round(amount * (1 - discount_rate / 100), 2)
        discounted_str = f"R$ {discounted:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        deadline = due_date - timedelta(days=days)
        deadline_str = deadline.strftime("%d/%m/%Y")
        if days == 0:
            condition = f"se pagar até <strong>{deadline_str}</strong>"
        else:
            condition = f"se pagar até <strong>{deadline_str}</strong> ({days} dia{'s' if days != 1 else ''} antes do vencimento)"
        discount_block = f"""
    <div style="margin:16px 0;padding:14px 16px;background:#F0FDF4;border-radius:6px;border:1px solid #BBF7D0;">
      <p style="margin:0;color:#166534;font-size:15px;">
        💸 <strong>{discounted_str}</strong> {condition}
        <span style="color:#15803D;">— desconto de {discount_rate:.0f}% de pontualidade.</span>
      </p>
    </div>"""

    # Linha cinza descrevendo encargos de atraso, se houver.
    late_block = ""
    if (fine_rate is not None and fine_rate > 0) or (interest_rate is not None and interest_rate > 0):
        parts = []
        if fine_rate and fine_rate > 0:
            parts.append(f"multa de {fine_rate:.0f}%")
        if interest_rate and interest_rate > 0:
            parts.append(f"juros de {interest_rate:.0f}% ao mês")
        late_block = f"""
    <p style="margin:8px 0 16px;color:#6b7280;font-size:13px;">
      Após o vencimento: {' + '.join(parts)}.
    </p>"""

    pix_block = ""
    if pix_copy_paste:
        pix_block = f"""
    <div style="margin:20px 0;padding:16px;background:#F0FDF4;border-radius:6px;border:1px solid #BBF7D0;">
      <p style="margin:0 0 8px;color:#166534;font-weight:bold;">PIX Copia e Cola:</p>
      <code style="font-size:12px;word-break:break-all;color:#15803D;">{pix_copy_paste}</code>
    </div>"""

    url_block = ""
    if invoice_url:
        url_block = f"""
    <div style="margin:16px 0;">
      <a href="{invoice_url}" style="display:inline-block;padding:12px 24px;background:#4F46E5;color:#fff;border-radius:6px;text-decoration:none;font-weight:bold;">
        Ver fatura / Boleto
      </a>
    </div>"""

    content = f"""
    <h2 style="margin:0 0 16px;color:#111827;">Sua cobrança está disponível 💳</h2>
    <p style="color:#374151;line-height:1.6;">Olá, <strong>{student_name}</strong>!</p>
    <p style="color:#374151;line-height:1.6;">
      Sua mensalidade{period} está disponível para pagamento.
    </p>
    <table style="width:100%;border-collapse:collapse;margin:16px 0;">
      <tr><td style="padding:8px 0;color:#6b7280;width:140px;">Valor</td>
          <td style="padding:8px 0;color:#111827;font-weight:bold;font-size:18px;">{amount_str}</td></tr>
      <tr><td style="padding:8px 0;color:#6b7280;">Vencimento</td>
          <td style="padding:8px 0;color:#111827;">{due_str}</td></tr>
    </table>
    {discount_block}
    {late_block}
    {pix_block}
    {url_block}"""
    return _base_layout(content, tenant_name)


def _render_invoice_reminder(
    student_name: str,
    amount: float,
    due_date: date,
    days_overdue: int,
    tenant_name: str,
) -> str:
    amount_str = f"R$ {amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    due_str = due_date.strftime("%d/%m/%Y")
    days_text = f"{days_overdue} dia{'s' if days_overdue != 1 else ''} em atraso"

    content = f"""
    <h2 style="margin:0 0 16px;color:#111827;">Lembrete de pagamento ⚠️</h2>
    <p style="color:#374151;line-height:1.6;">Olá, <strong>{student_name}</strong>!</p>
    <p style="color:#374151;line-height:1.6;">
      Notamos que sua mensalidade ainda não foi identificada como paga.
      Tudo bem? 😊
    </p>
    <table style="width:100%;border-collapse:collapse;margin:16px 0;">
      <tr><td style="padding:8px 0;color:#6b7280;width:140px;">Valor</td>
          <td style="padding:8px 0;color:#111827;font-weight:bold;">{amount_str}</td></tr>
      <tr><td style="padding:8px 0;color:#6b7280;">Vencimento</td>
          <td style="padding:8px 0;color:#DC2626;">{due_str} ({days_text})</td></tr>
    </table>
    <p style="color:#374151;line-height:1.6;">
      Se já realizou o pagamento, desconsidere esta mensagem.
      Caso precise de ajuda, entre em contato com seu professor.
    </p>"""
    return _base_layout(content, tenant_name)


def _render_contract_renewal_alert(
    student_name: str,
    contract_title: str,
    valid_until: date,
    days_until: int,
    tenant_name: str,
) -> str:
    due_str = valid_until.strftime("%d/%m/%Y")
    urgency_color = "#DC2626" if days_until <= 7 else "#D97706"
    days_text = f"{days_until} dia{'s' if days_until != 1 else ''}"

    content = f"""
    <h2 style="margin:0 0 16px;color:#111827;">Contrato próximo do vencimento 📋</h2>
    <p style="color:#374151;line-height:1.6;">Olá, <strong>{student_name}</strong>!</p>
    <p style="color:#374151;line-height:1.6;">
      Seu contrato com <strong>{tenant_name}</strong> está próximo do vencimento.
    </p>
    <table style="width:100%;border-collapse:collapse;margin:16px 0;">
      <tr><td style="padding:8px 0;color:#6b7280;width:160px;">Contrato</td>
          <td style="padding:8px 0;color:#111827;font-weight:bold;">{contract_title}</td></tr>
      <tr><td style="padding:8px 0;color:#6b7280;">Vencimento</td>
          <td style="padding:8px 0;color:{urgency_color};font-weight:bold;">{due_str} (em {days_text})</td></tr>
    </table>
    <p style="color:#374151;line-height:1.6;">
      Entre em contato com sua escola para renovar e continuar suas aulas sem interrupção.
    </p>"""
    return _base_layout(content, tenant_name)


def _render_payment_confirmation(
    student_name: str,
    amount: float,
    paid_at: datetime,
    tenant_name: str,
) -> str:
    amount_str = f"R$ {amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    paid_str = format_sp(paid_at, "%d/%m/%Y às %H:%M")

    content = f"""
    <h2 style="margin:0 0 16px;color:#111827;">Pagamento confirmado ✅</h2>
    <p style="color:#374151;line-height:1.6;">Olá, <strong>{student_name}</strong>!</p>
    <p style="color:#374151;line-height:1.6;">
      Seu pagamento foi confirmado com sucesso. Obrigado!
    </p>
    <table style="width:100%;border-collapse:collapse;margin:16px 0;">
      <tr><td style="padding:8px 0;color:#6b7280;width:140px;">Valor</td>
          <td style="padding:8px 0;color:#111827;font-weight:bold;">{amount_str}</td></tr>
      <tr><td style="padding:8px 0;color:#6b7280;">Data</td>
          <td style="padding:8px 0;color:#111827;">{paid_str}</td></tr>
    </table>
    <p style="color:#16A34A;font-weight:bold;">Suas aulas continuam garantidas. Até breve! 🎉</p>"""
    return _base_layout(content, tenant_name)


def _render_contract_signature_request(
    student_name: str,
    contract_title: str,
    sign_url: str,
    tenant_name: str,
) -> str:
    # Escape conteúdo controlado por operador/tenant: nome do aluno, título do
    # contrato e nome da escola passam por html.escape. URL escapa com quote=True
    # para neutralizar aspas dentro do atributo href.
    name_e = _html.escape(student_name)
    title_e = _html.escape(contract_title)
    tenant_e = _html.escape(tenant_name)
    url_attr = _html.escape(sign_url, quote=True)
    url_text = _html.escape(sign_url)

    content = f"""
    <h2 style="margin:0 0 16px;color:#111827;">Contrato pronto para assinatura ✍️</h2>
    <p style="color:#374151;line-height:1.6;">Olá, <strong>{name_e}</strong>!</p>
    <p style="color:#374151;line-height:1.6;">
      Seu contrato <strong>{title_e}</strong> com <strong>{tenant_e}</strong>
      está pronto para você assinar digitalmente.
    </p>
    <p style="color:#374151;line-height:1.6;">
      A assinatura é feita online — basta clicar no botão abaixo e seguir as instruções.
      É rápido, seguro e tem o mesmo valor legal de uma assinatura física.
    </p>
    <div style="text-align:center;margin:24px 0;">
      <a href="{url_attr}"
         style="display:inline-block;background:#4F46E5;color:#fff;text-decoration:none;
                padding:14px 28px;border-radius:8px;font-weight:bold;font-size:16px;">
        Assinar contrato agora
      </a>
    </div>
    <p style="color:#6b7280;font-size:13px;line-height:1.5;">
      Se o botão não funcionar, copie e cole este link no seu navegador:<br>
      <a href="{url_attr}" style="color:#4F46E5;word-break:break-all;">{url_text}</a>
    </p>
    <p style="color:#374151;line-height:1.6;margin-top:24px;">
      Qualquer dúvida, é só entrar em contato com a escola. Até breve! 👋
    </p>"""
    return _base_layout(content, tenant_name)


# ---------------------------------------------------------------------------
# EmailService
# ---------------------------------------------------------------------------

class EmailService:
    """
    Cliente Resend para envio de e-mails transacionais.
    Lê RESEND_API_KEY via @property para suportar hot-reload de configuração.
    Retorna bool — nunca levanta exceção para o chamador.
    """

    @property
    def _api_key(self) -> str:
        return settings.RESEND_API_KEY

    @property
    def _from_address(self) -> str:
        return f"{settings.APP_NAME} <noreply@{settings.BASE_DOMAIN}>"

    def _send_smtp(
        self,
        to: str,
        subject: str,
        html: str,
        attachments: Optional[list[tuple[str, bytes]]] = None,
    ) -> tuple[bool, Optional[str]]:
        """
        Envia via SMTP com retry de 3 tentativas (backoff 0s, 1s, 3s) para erros
        transitórios (timeout, conexão, 5xx). Auth/RCPT inválido param na primeira.
        """
        from_header = f"{settings.APP_NAME} <{settings.EMAIL_USER}>"
        # Sem anexo: "alternative" (só corpo). Com anexo: precisa ser "mixed",
        # senão o cliente de e-mail trata o PDF como corpo alternativo e não
        # mostra o anexo.
        msg = MIMEMultipart("mixed" if attachments else "alternative")
        msg["Subject"] = subject
        msg["From"] = from_header
        msg["To"] = to
        msg.attach(MIMEText(html, "html", "utf-8"))
        for name, data in attachments or []:
            part = MIMEApplication(data, _subtype="pdf")
            part.add_header("Content-Disposition", "attachment", filename=name)
            msg.attach(part)

        last_error = "Falha SMTP desconhecida."
        for attempt, delay in enumerate(_RETRY_DELAYS, start=1):
            if delay:
                time.sleep(delay)
            try:
                if settings.EMAIL_PORT == 465:
                    with smtplib.SMTP_SSL(settings.EMAIL_HOST, settings.EMAIL_PORT, timeout=15) as smtp:
                        smtp.login(settings.EMAIL_USER, settings.EMAIL_PASSWORD)
                        smtp.sendmail(settings.EMAIL_USER, [to], msg.as_string())
                else:
                    with smtplib.SMTP(settings.EMAIL_HOST, settings.EMAIL_PORT, timeout=15) as smtp:
                        smtp.ehlo()
                        smtp.starttls()
                        smtp.ehlo()
                        smtp.login(settings.EMAIL_USER, settings.EMAIL_PASSWORD)
                        smtp.sendmail(settings.EMAIL_USER, [to], msg.as_string())
                logger.info("Email SMTP enviado: %s → %s (tentativa %d)", subject, to, attempt)
                return True, None
            except smtplib.SMTPAuthenticationError:
                logger.error("SMTP: falha de autenticação para %s — verifique EMAIL_USER e EMAIL_PASSWORD", settings.EMAIL_USER)
                return False, "Falha de autenticação SMTP."
            except smtplib.SMTPRecipientsRefused as exc:
                detail = f"Destinatário recusado: {str(exc)[:180]}"
                logger.error("SMTP RCPT recusado para %s: %s", to, detail)
                return False, detail
            except Exception as exc:
                last_error = str(exc)[:200]
                if not _is_transient_smtp_error(exc):
                    logger.error("SMTP error permanente para %s (tentativa %d): %s", to, attempt, last_error)
                    return False, last_error
                logger.warning("SMTP transitório para %s (tentativa %d/%d): %s", to, attempt, len(_RETRY_DELAYS), last_error)
        logger.error("SMTP esgotou %d tentativas para %s: %s", len(_RETRY_DELAYS), to, last_error)
        return False, last_error

    def _send(
        self,
        to: str,
        subject: str,
        html: str,
        attachments: Optional[list[tuple[str, bytes]]] = None,
    ) -> tuple[bool, Optional[str]]:
        """
        Envia via Resend (preferencial) ou SMTP (fallback). Retry de 3 tentativas
        (backoff 0s, 1s, 3s) em erros transitórios (timeout, conexão, 5xx, 408, 429).
        Erros 4xx permanentes param na primeira. Nunca levanta exceção.

        `attachments` é uma lista de `(nome_do_arquivo, bytes)`. Usado pelo
        envio de contrato assinado, que anexa o PDF. Mantenha os anexos
        pequenos: o Resend limita o payload total a ~40 MB, e o timeout aqui
        é de 10s (30s quando há anexo).
        """
        if self._api_key:
            last_error = "Falha Resend desconhecida."
            payload = {"from": self._from_address, "to": [to], "subject": subject, "html": html}
            if attachments:
                payload["attachments"] = [
                    {"filename": name, "content": base64.b64encode(data).decode()}
                    for name, data in attachments
                ]
            for attempt, delay in enumerate(_RETRY_DELAYS, start=1):
                if delay:
                    time.sleep(delay)
                try:
                    resp = httpx.post(
                        _RESEND_URL,
                        headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"},
                        json=payload,
                        timeout=30.0 if attachments else 10.0,
                    )
                    resp.raise_for_status()
                    logger.info("Email Resend enviado: %s → %s (tentativa %d)", subject, to, attempt)
                    return True, None
                except httpx.HTTPStatusError as exc:
                    last_error = f"HTTP {exc.response.status_code}: {exc.response.text[:200]}"
                    if not _is_transient_http_status(exc.response.status_code):
                        logger.error("Resend HTTP %d permanente para %s: %s", exc.response.status_code, to, last_error)
                        return False, last_error
                    logger.warning("Resend HTTP %d transitório para %s (tentativa %d/%d)", exc.response.status_code, to, attempt, len(_RETRY_DELAYS))
                except (httpx.TimeoutException, httpx.NetworkError) as exc:
                    last_error = str(exc)[:200]
                    logger.warning("Resend rede transitório para %s (tentativa %d/%d): %s", to, attempt, len(_RETRY_DELAYS), last_error)
                except Exception as exc:
                    last_error = str(exc)[:200]
                    logger.error("Falha Resend para %s: %s", to, last_error)
                    return False, last_error
            logger.error("Resend esgotou %d tentativas para %s: %s", len(_RETRY_DELAYS), to, last_error)
            return False, last_error

        if settings.EMAIL_HOST and settings.EMAIL_USER and settings.EMAIL_PASSWORD:
            return self._send_smtp(to, subject, html, attachments)

        logger.warning("Nenhum provedor de e-mail configurado — email NÃO enviado para %s", to)
        return False, "Nenhum provedor de e-mail configurado."

    # ------------------------------------------------------------------
    # Métodos públicos
    # ------------------------------------------------------------------

    def send_welcome(self, to: str, student_name: str, tenant_name: str) -> tuple[bool, Optional[str]]:
        return self._send(
            to=to,
            subject=f"Bem-vindo(a) à {tenant_name}!",
            html=_render_welcome(student_name, tenant_name),
        )

    def send_lesson_reminder(
        self,
        to: str,
        student_name: str,
        lesson_dt: datetime,
        duration_minutes: int,
        lesson_type: str,
        tenant_name: str,
        online_link: Optional[str] = None,
    ) -> tuple[bool, Optional[str]]:
        return self._send(
            to=to,
            subject=f"Lembrete: sua aula é em breve — {format_sp(lesson_dt, '%d/%m %H:%M')}",
            html=_render_lesson_reminder(
                student_name, lesson_dt, duration_minutes, lesson_type, online_link, tenant_name
            ),
        )

    def send_invoice(
        self,
        to: str,
        student_name: str,
        amount: float,
        due_date: date,
        tenant_name: str,
        reference_month: Optional[str] = None,
        pix_copy_paste: Optional[str] = None,
        invoice_url: Optional[str] = None,
        discount_rate: Optional[float] = None,
        discount_days: Optional[int] = None,
        fine_rate: Optional[float] = None,
        interest_rate: Optional[float] = None,
    ) -> tuple[bool, Optional[str]]:
        return self._send(
            to=to,
            subject=f"[{tenant_name}] Sua cobrança está disponível",
            html=_render_invoice(
                student_name, amount, due_date, reference_month, pix_copy_paste, invoice_url, tenant_name,
                discount_rate=discount_rate, discount_days=discount_days,
                fine_rate=fine_rate, interest_rate=interest_rate,
            ),
        )

    def send_invoice_reminder(
        self,
        to: str,
        student_name: str,
        amount: float,
        due_date: date,
        days_overdue: int,
        tenant_name: str,
    ) -> tuple[bool, Optional[str]]:
        return self._send(
            to=to,
            subject=f"[{tenant_name}] Lembrete: pagamento pendente",
            html=_render_invoice_reminder(student_name, amount, due_date, days_overdue, tenant_name),
        )

    def send_contract_renewal_alert(
        self,
        to: str,
        student_name: str,
        contract_title: str,
        valid_until: date,
        days_until: int,
        tenant_name: str,
    ) -> tuple[bool, Optional[str]]:
        return self._send(
            to=to,
            subject=f"[{tenant_name}] Seu contrato vence em {days_until} dia{'s' if days_until != 1 else ''}",
            html=_render_contract_renewal_alert(
                student_name, contract_title, valid_until, days_until, tenant_name
            ),
        )

    def send_contract_signature_request(
        self,
        to: str,
        student_name: str,
        contract_title: str,
        sign_url: str,
        tenant_name: str,
    ) -> tuple[bool, Optional[str]]:
        return self._send(
            to=to,
            subject=f"[{tenant_name}] Seu contrato está pronto para assinar",
            html=_render_contract_signature_request(student_name, contract_title, sign_url, tenant_name),
        )

    def send_payment_confirmation(
        self,
        to: str,
        student_name: str,
        amount: float,
        paid_at: datetime,
        tenant_name: str,
    ) -> tuple[bool, Optional[str]]:
        return self._send(
            to=to,
            subject=f"[{tenant_name}] Pagamento confirmado ✓",
            html=_render_payment_confirmation(student_name, amount, paid_at, tenant_name),
        )

    def send_raw(
        self,
        to: str,
        subject: str,
        html: str,
        attachments: Optional[list[tuple[str, bytes]]] = None,
    ) -> tuple[bool, Optional[str]]:
        """Envia email com subject e HTML customizados (para templates personalizados).

        `attachments`: lista de `(nome_do_arquivo, bytes)` — ver `_send`.
        """
        return self._send(to=to, subject=subject, html=html, attachments=attachments)

    def send_trial_expiring(
        self,
        to: str,
        tenant_name: str,
        days_remaining: int,
        upgrade_url: str,
    ) -> tuple[bool, Optional[str]]:
        if days_remaining == 0:
            subject = f"[Bazarof] Seu período de teste encerrou hoje — {tenant_name}"
            urgency = "Seu período de teste <strong>encerrou hoje</strong>."
            cta_label = "Escolher meu plano agora"
        elif days_remaining == 1:
            subject = f"[Bazarof] Último dia de teste — {tenant_name}"
            urgency = "Seu período de teste encerra <strong>amanhã</strong>."
            cta_label = "Garantir meu acesso"
        else:
            subject = f"[Bazarof] Seu teste expira em {days_remaining} dias — {tenant_name}"
            urgency = f"Seu período de teste expira em <strong>{days_remaining} dias</strong>."
            cta_label = "Ver planos e continuar"

        content = f"""
    <h2 style="margin:0 0 16px;color:#111827;">Atenção, {tenant_name}!</h2>
    <p style="color:#374151;line-height:1.6;">{urgency}</p>
    <p style="color:#374151;line-height:1.6;">
      Para continuar usando o Bazarof sem interrupção — seus alunos, contratos,
      cobranças e histórico intactos — escolha um plano antes que o acesso seja suspenso.
    </p>
    <div style="margin:28px 0;text-align:center;">
      <a href="{upgrade_url}"
         style="display:inline-block;background:#F07B30;color:#fff;font-weight:bold;
                padding:14px 32px;border-radius:8px;text-decoration:none;font-size:16px;">
        {cta_label} →
      </a>
    </div>
    <p style="color:#6b7280;font-size:13px;line-height:1.6;">
      Dúvidas? Responda este e-mail ou acesse o chat de suporte.
    </p>"""

        layout = f"""
<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Bazarof</title>
</head>
<body style="margin:0;padding:0;background:#f4f4f5;font-family:Arial,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#f4f4f5;padding:32px 16px;">
    <tr><td align="center">
      <table width="600" cellpadding="0" cellspacing="0" style="background:#fff;border-radius:8px;overflow:hidden;max-width:600px;">
        <tr>
          <td style="background:#0b1829;padding:24px 32px;">
            <p style="margin:0;color:#fff;font-size:20px;font-weight:bold;">Bazarof</p>
          </td>
        </tr>
        <tr>
          <td style="padding:32px;">{content}</td>
        </tr>
        <tr>
          <td style="padding:16px 32px;background:#f9fafb;border-top:1px solid #e5e7eb;">
            <p style="margin:0;color:#6b7280;font-size:12px;text-align:center;">
              Bazarof · O sistema completo para professores de idiomas
            </p>
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""

        return self._send(to=to, subject=subject, html=layout)

    # ---------------------------------------------------------------
    # Plataforma → Escola (Bazarof → Tenant.contact_email)
    # ---------------------------------------------------------------

    def send_platform_payment_failed(
        self,
        to: str,
        tenant_name: str,
        amount: float,
        invoice_url: Optional[str],
        due_date: Optional[date],
    ) -> tuple[bool, Optional[str]]:
        """Avisa o owner da escola que a cobrança Bazarof venceu sem pagamento.

        Disparado pelo webhook Asaas (admin.py:webhook_platform) quando o
        evento PAYMENT_OVERDUE chega. Inclui link da fatura no Asaas para o
        owner regularizar."""
        tenant_e = _html.escape(tenant_name)
        amount_fmt = f"R$ {amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        due_fmt = due_date.strftime("%d/%m/%Y") if due_date else "—"
        invoice_url_attr = _html.escape(invoice_url, quote=True) if invoice_url else ""

        subject = f"[Bazarof] Sua mensalidade está em atraso — {tenant_name}"

        cta_block = ""
        if invoice_url:
            cta_block = f"""
    <div style="margin:28px 0;text-align:center;">
      <a href="{invoice_url_attr}"
         style="display:inline-block;background:#F07B30;color:#fff;font-weight:bold;
                padding:14px 32px;border-radius:8px;text-decoration:none;font-size:16px;">
        Regularizar pagamento agora →
      </a>
    </div>"""

        content = f"""
    <h2 style="margin:0 0 16px;color:#111827;">Olá, {tenant_e}</h2>
    <p style="color:#374151;line-height:1.6;">
      Sua mensalidade do Bazarof venceu em <strong>{due_fmt}</strong> e ainda não
      registramos o pagamento de <strong>{amount_fmt}</strong>.
    </p>
    <p style="color:#374151;line-height:1.6;">
      Para evitar interrupção do acesso da escola, regularize o quanto antes.
      Seus dados, alunos e cobranças continuam preservados.
    </p>{cta_block}
    <p style="color:#6b7280;font-size:13px;line-height:1.6;">
      Já pagou? Aguarde algumas horas até a confirmação do Asaas. Dúvidas?
      Responda este e-mail.
    </p>"""

        layout = _platform_email_layout(content)
        return self._send(to=to, subject=subject, html=layout)

    def send_platform_welcome(
        self,
        to: str,
        owner_name: str,
        tenant_name: str,
        app_url: str,
        support_email: str,
    ) -> tuple[bool, Optional[str]]:
        """Boas-vindas ao owner do tenant logo após o auto-register.

        Best-effort — chamador em auth.py deve engolir exceções (já tratado)."""
        owner_e = _html.escape(owner_name)
        tenant_e = _html.escape(tenant_name)
        app_url_attr = _html.escape(app_url, quote=True)
        support_e = _html.escape(support_email)

        subject = f"[Bazarof] Bem-vindo(a) — {tenant_name} está no ar"

        content = f"""
    <h2 style="margin:0 0 16px;color:#111827;">Bem-vindo(a), {owner_e}! 🎉</h2>
    <p style="color:#374151;line-height:1.6;">
      Sua escola <strong>{tenant_e}</strong> já está pronta no Bazarof.
      Você tem <strong>7 dias de teste grátis</strong> para conhecer todas
      as funcionalidades antes de escolher um plano.
    </p>
    <p style="color:#374151;line-height:1.6;">Próximos passos:</p>
    <ul style="color:#374151;line-height:1.8;padding-left:20px;">
      <li>Cadastre seus primeiros alunos</li>
      <li>Personalize o site público de captação</li>
      <li>Configure sua chave Asaas para começar a cobrar</li>
      <li>Envie contratos digitais com assinatura eletrônica</li>
    </ul>
    <div style="margin:28px 0;text-align:center;">
      <a href="{app_url_attr}"
         style="display:inline-block;background:#F07B30;color:#fff;font-weight:bold;
                padding:14px 32px;border-radius:8px;text-decoration:none;font-size:16px;">
        Acessar minha escola →
      </a>
    </div>
    <p style="color:#6b7280;font-size:13px;line-height:1.6;">
      Qualquer dúvida, responda este e-mail ou escreva para
      <a href="mailto:{support_e}" style="color:#F07B30;">{support_e}</a>.
      Boas-vindas e bons negócios!
    </p>"""

        layout = _platform_email_layout(content)
        return self._send(to=to, subject=subject, html=layout)


def _platform_email_layout(content: str) -> str:
    """Layout HTML compartilhado pelos e-mails plataforma→escola.

    Espelha o layout de send_trial_expiring mas extraído pra função separada
    porque é usado por 3 templates agora (trial + payment_failed + welcome)."""
    return f"""
<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Bazarof</title>
</head>
<body style="margin:0;padding:0;background:#f4f4f5;font-family:Arial,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#f4f4f5;padding:32px 16px;">
    <tr><td align="center">
      <table width="600" cellpadding="0" cellspacing="0" style="background:#fff;border-radius:8px;overflow:hidden;max-width:600px;">
        <tr>
          <td style="background:#0b1829;padding:24px 32px;">
            <p style="margin:0;color:#fff;font-size:20px;font-weight:bold;">Bazarof</p>
          </td>
        </tr>
        <tr>
          <td style="padding:32px;">{content}</td>
        </tr>
        <tr>
          <td style="padding:16px 32px;background:#f9fafb;border-top:1px solid #e5e7eb;">
            <p style="margin:0;color:#6b7280;font-size:12px;text-align:center;">
              Bazarof · O sistema completo para professores de idiomas
            </p>
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""


# Singleton — instanciado uma vez, lê config dinamicamente via @property
email_service = EmailService()
