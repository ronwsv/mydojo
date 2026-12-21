"""
WAHA (WhatsApp HTTP API) Service
Módulo 9 — envio de mensagens WhatsApp via instância WAHA auto-hospedada.

Design (espelha EmailService):
  - @property para config → hot-reload safe, sem estado em memória
  - _send() nunca lança exceção → retorna (bool, Optional[str])
  - Se WAHA_BASE_URL estiver vazia, simula o envio (log only) — útil em dev
  - Números normalizados para o formato WAHA: dígitos + DDI 55 + @c.us

Referência de endpoints WAHA usados:
  POST /api/sendText  — body: {session, chatId, text}
"""

import logging
import re
import time
from datetime import datetime
from typing import Optional, Tuple

import httpx

from app.core.config import settings
from app.core.timezone import format_sp

logger = logging.getLogger(__name__)

# Retry de envio: 3 tentativas com backoff 0s, 1s, 3s. Só retenta erros transitórios
# (timeout, conexão, 5xx). 4xx permanentes (sessão parada = 422) param na primeira
# porque retentar a chamada não resolve — mas antes de desistir tentamos uma
# recuperação automática de sessão (ver _try_recover_session).
_RETRY_DELAYS = (0.0, 1.0, 3.0)

# Auto-recover: aguardamos até este tempo a sessão sair de STARTING para WORKING
# antes de retentar o envio.
_RECOVER_WAIT_SECONDS = 25
_RECOVER_POLL_INTERVAL = 2.0

# Marcadores que indicam "sessão fora de WORKING — precisa restart". Cobrir tanto
# o 422 explícito do WAHA quanto o crash do Chromium interno (Target closed).
_SESSION_DEAD_MARKERS = (
    "session status is not as expected",
    "targetclose",
    "target closed",
    "protocol error",
)


# Disponibilidade (sessão em WORKING) é cacheada por processo para não consultar
# o WAHA a cada envio/render de tela.
_AVAILABILITY_TTL_SECONDS = 30.0
_availability_cache: Tuple[float, bool] = (0.0, False)

WHATSAPP_UNAVAILABLE_MSG = "WhatsApp indisponível: sessão da plataforma não está conectada."


def _is_transient_http_status(status_code: int) -> bool:
    return status_code >= 500 or status_code in (408, 429)


def _looks_like_dead_session(payload: str) -> bool:
    p = payload.lower()
    return any(marker in p for marker in _SESSION_DEAD_MARKERS)


# ---------------------------------------------------------------------------
# Utilitário de normalização de telefone
# ---------------------------------------------------------------------------

def normalize_phone(phone: str) -> str:
    """
    Normaliza número para formato WAHA: somente dígitos com DDI 55.

    Entradas aceitas: "11 99999-8888", "(11)98765-4321", "5511987654321"
    Saída: "5511987654321"
    """
    digits = re.sub(r"\D", "", phone).lstrip("0")
    if not digits.startswith("55"):
        digits = "55" + digits
    # Remove DDI duplicado (ex: "5555119...")
    while digits.startswith("5555"):
        digits = "55" + digits[4:]
    return digits


# ---------------------------------------------------------------------------
# Serviço WAHA
# ---------------------------------------------------------------------------

class WahaService:
    """
    Cliente WAHA stateless.
    Instancie uma vez como singleton (ver final do arquivo).
    """

    @property
    def _base_url(self) -> str:
        return settings.WAHA_BASE_URL.rstrip("/")

    @property
    def _api_key(self) -> str:
        return settings.WAHA_API_KEY

    @property
    def _session(self) -> str:
        return settings.WAHA_SESSION or "default"

    # ------------------------------------------------------------------ #
    # Envio primitivo                                                       #
    # ------------------------------------------------------------------ #

    def _post_send_text(self, chat_id: str, text: str) -> httpx.Response:
        return httpx.post(
            f"{self._base_url}/api/sendText",
            headers={"X-Api-Key": self._api_key},
            json={"session": self._session, "chatId": chat_id, "text": text},
            timeout=15.0,
        )

    def _try_recover_session(self) -> bool:
        """
        Tenta acordar a sessão WAHA quando o Chromium crashou ou ela foi parada
        externamente. Chama /start e aguarda até _RECOVER_WAIT_SECONDS pelo status
        sair de STARTING. Devolve True se acabou em WORKING.

        SCAN_QR_CODE = sessão precisa reescaneio manual; aqui retornamos False —
        operador precisa abrir o painel /admin/whatsapp.
        """
        logger.warning("WAHA: tentando recuperar sessão automaticamente…")
        ok, err = self.start_session()
        if not ok:
            logger.error("WAHA auto-recover falhou no /start: %s", err)
            return False
        deadline = time.monotonic() + _RECOVER_WAIT_SECONDS
        last_status = "UNKNOWN"
        while time.monotonic() < deadline:
            info = self.get_session_status()
            last_status = info.get("status", "UNKNOWN")
            if last_status == "WORKING":
                logger.info("WAHA auto-recover: sessão voltou para WORKING.")
                return True
            if last_status in ("SCAN_QR_CODE", "FAILED", "ERROR"):
                # Estados que não se resolvem sozinhos.
                logger.error("WAHA auto-recover: sessão em %s — precisa intervenção manual.", last_status)
                return False
            time.sleep(_RECOVER_POLL_INTERVAL)
        logger.error("WAHA auto-recover: timeout aguardando WORKING (último=%s).", last_status)
        return False

    def _send(self, phone: str, text: str) -> Tuple[bool, Optional[str]]:
        """
        Envia mensagem com retry de 3 tentativas (backoff 0s, 1s, 3s) pra erros
        transitórios (timeout, 5xx). Se detectar sessão WAHA morta (422 explícito
        ou crash do Chromium = "Target closed"), dispara auto-recover uma vez e
        retenta o envio antes de desistir.
        """
        if not self._base_url:
            logger.info("WAHA não configurado — mensagem simulada para %s: %.80s…", phone, text)
            return True, None

        # Sessão fora de WORKING = WhatsApp desligado (ex.: número sem parear desde
        # a mudança de política da Meta). Falha na hora, sem auto-recover — que
        # só seguraria a requisição ~40s pra acabar em SCAN_QR_CODE.
        if not self.is_available():
            return False, WHATSAPP_UNAVAILABLE_MSG

        chat_id = f"{normalize_phone(phone)}@c.us"
        last_error = "Falha WAHA desconhecida."
        recovered_once = False  # auto-recover só uma vez por chamada

        for attempt, delay in enumerate(_RETRY_DELAYS, start=1):
            if delay:
                time.sleep(delay)
            try:
                resp = self._post_send_text(chat_id, text)
                resp.raise_for_status()
                logger.info("WAHA OK → %s (tentativa %d)", chat_id, attempt)
                return True, None
            except httpx.HTTPStatusError as exc:
                status_code = exc.response.status_code
                body = exc.response.text[:200]
                last_error = f"WAHA HTTP {status_code}: {body}"

                # Sessão morta (422 explícito ou 500 com Target closed) →
                # tenta acordar uma vez e retenta no próximo ciclo.
                if not recovered_once and _looks_like_dead_session(body):
                    recovered_once = True
                    logger.warning("WAHA HTTP %d sugere sessão morta para %s; disparando auto-recover.", status_code, phone)
                    if self._try_recover_session():
                        continue  # próximo ciclo do retry com sessão viva
                    logger.error("WAHA auto-recover sem sucesso para %s.", phone)
                    return False, last_error + " (auto-recover falhou)"

                if not _is_transient_http_status(status_code):
                    logger.error("WAHA HTTP %d permanente para %s: %s", status_code, phone, last_error)
                    return False, last_error
                logger.warning("WAHA HTTP %d transitório para %s (tentativa %d/%d)", status_code, phone, attempt, len(_RETRY_DELAYS))
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_error = str(exc)[:200]
                logger.warning("WAHA rede transitório para %s (tentativa %d/%d): %s", phone, attempt, len(_RETRY_DELAYS), last_error)
                # Se as 2 primeiras tentativas time-outaram seguidas, é forte
                # indício de sessão travada. Tenta acordar antes da última.
                if not recovered_once and attempt >= 2:
                    recovered_once = True
                    logger.warning("WAHA: 2 timeouts seguidos — disparando auto-recover.")
                    self._try_recover_session()
                    # Independente do resultado, deixa o loop fazer a última
                    # tentativa: se a recuperação não rolou, o erro fica
                    # registrado no log e devolvemos a falha normalmente.
            except Exception as exc:
                last_error = str(exc)[:200]
                logger.error("Erro WAHA permanente para %s: %s", phone, last_error)
                return False, last_error
        logger.error("WAHA esgotou %d tentativas para %s: %s", len(_RETRY_DELAYS), phone, last_error)
        return False, last_error

    # ------------------------------------------------------------------ #
    # Templates de mensagem                                                 #
    # ------------------------------------------------------------------ #

    def send_lesson_reminder(
        self,
        to: str,
        student_name: str,
        lesson_dt: datetime,
        duration_minutes: int,
        lesson_type: str,
        tenant_name: str,
        online_link: Optional[str] = None,
    ) -> Tuple[bool, Optional[str]]:
        """Lembrete de aula agendada."""
        date_str = format_sp(lesson_dt, "%d/%m/%Y às %H:%M")
        link_line = f"\n🔗 Link: {online_link}" if online_link else ""
        text = (
            f"🔔 *Lembrete de aula*\n\n"
            f"Olá {student_name}!\n\n"
            f"Sua aula de *{lesson_type}* com *{tenant_name}* está agendada para:\n"
            f"📅 {date_str}\n"
            f"⏱ {duration_minutes} minutos"
            f"{link_line}\n\n"
            f"Qualquer dúvida, pode chamar. Até lá! 👋"
        )
        return self._send(to, text)

    def send_invoice(
        self,
        to: str,
        student_name: str,
        amount: float,
        due_date,
        tenant_name: str,
        reference_month: Optional[str] = None,
        pix_copy_paste: Optional[str] = None,
        invoice_url: Optional[str] = None,
    ) -> Tuple[bool, Optional[str]]:
        """Envio de cobrança (PIX/boleto disponível)."""
        month_label = f" ({reference_month})" if reference_month else ""
        due_str = due_date.strftime("%d/%m/%Y") if hasattr(due_date, "strftime") else str(due_date)
        pix_block = f"\n\n*PIX copia-e-cola:*\n{pix_copy_paste}" if pix_copy_paste else ""
        link_block = f"\n🔗 Fatura: {invoice_url}" if invoice_url else ""
        text = (
            f"💳 *Cobrança disponível{month_label}*\n\n"
            f"Olá {student_name}!\n\n"
            f"Sua cobrança no valor de *R$ {amount:.2f}* já está disponível.\n"
            f"📅 Vencimento: {due_str}"
            f"{pix_block}"
            f"{link_block}\n\n"
            f"_{tenant_name}_"
        )
        return self._send(to, text)

    def send_invoice_reminder(
        self,
        to: str,
        student_name: str,
        amount: float,
        due_date,
        days_overdue: int,
        tenant_name: str,
    ) -> Tuple[bool, Optional[str]]:
        """Lembrete de pagamento pendente ou vencido."""
        due_str = due_date.strftime("%d/%m/%Y") if hasattr(due_date, "strftime") else str(due_date)
        overdue_text = f" (há {days_overdue} dia(s))" if days_overdue > 0 else ""
        text = (
            f"⚠️ *Lembrete de pagamento*\n\n"
            f"Olá {student_name}!\n\n"
            f"Sua mensalidade de *R$ {amount:.2f}* venceu em {due_str}{overdue_text}.\n\n"
            f"Qualquer dúvida, estou à disposição! 😊\n\n"
            f"_{tenant_name}_"
        )
        return self._send(to, text)

    def send_welcome(
        self,
        to: str,
        student_name: str,
        tenant_name: str,
    ) -> Tuple[bool, Optional[str]]:
        """Boas-vindas para novo aluno."""
        text = (
            f"🎉 *Bem-vindo(a)!*\n\n"
            f"Olá {student_name}!\n\n"
            f"É com grande satisfação que te recebemos em *{tenant_name}*! "
            f"Estamos animados para começar essa jornada juntos.\n\n"
            f"Em breve entraremos em contato para agendar sua primeira aula. 📚"
        )
        return self._send(to, text)

    def send_contract_renewal_alert(
        self,
        to: str,
        student_name: str,
        contract_title: str,
        valid_until,
        days_until: int,
        tenant_name: str,
    ) -> Tuple[bool, Optional[str]]:
        """Alerta de vencimento de contrato."""
        due_str = valid_until.strftime("%d/%m/%Y") if hasattr(valid_until, "strftime") else str(valid_until)
        days_text = f"{days_until} dia{'s' if days_until != 1 else ''}"
        text = (
            f"📋 *Contrato próximo do vencimento*\n\n"
            f"Olá {student_name}!\n\n"
            f"Seu contrato *{contract_title}* com _{tenant_name}_ vence em *{days_text}* ({due_str}).\n\n"
            f"Entre em contato para renovar e continuar suas aulas sem interrupção. 😊"
        )
        return self._send(to, text)

    def send_contract_signature_request(
        self,
        to: str,
        student_name: str,
        contract_title: str,
        sign_url: str,
        tenant_name: str,
    ) -> Tuple[bool, Optional[str]]:
        """Pedido de assinatura digital do contrato (link DocuSeal)."""
        text = (
            f"✍️ *Contrato pronto para assinar*\n\n"
            f"Olá {student_name}!\n\n"
            f"Seu contrato *{contract_title}* com _{tenant_name}_ está pronto. "
            f"A assinatura é digital, rápida e tem o mesmo valor de uma física.\n\n"
            f"🔗 Acesse para assinar:\n{sign_url}\n\n"
            f"Qualquer dúvida, é só chamar. 👋"
        )
        return self._send(to, text)

    def send_payment_confirmation(
        self,
        to: str,
        student_name: str,
        amount: float,
        reference_month: Optional[str],
        tenant_name: str,
    ) -> Tuple[bool, Optional[str]]:
        """Confirmação de pagamento recebido."""
        month_label = f" ({reference_month})" if reference_month else ""
        text = (
            f"✅ *Pagamento confirmado{month_label}*\n\n"
            f"Olá {student_name}!\n\n"
            f"Recebemos seu pagamento de *R$ {amount:.2f}* com sucesso. Obrigado! 🙏\n\n"
            f"_{tenant_name}_"
        )
        return self._send(to, text)

    def send_raw(self, to: str, text: str) -> Tuple[bool, Optional[str]]:
        """Envia mensagem customizada (para templates personalizados)."""
        return self._send(to, text)

    # ------------------------------------------------------------------ #
    # Gerenciamento de sessão (pareamento via QR)                           #
    # ------------------------------------------------------------------ #

    @property
    def is_configured(self) -> bool:
        """True se WAHA_BASE_URL está definida (instância acessível)."""
        return bool(self._base_url)

    def _headers(self) -> dict:
        return {"X-Api-Key": self._api_key}

    def is_available(self) -> bool:
        """
        True se dá pra enviar WhatsApp agora (sessão em WORKING). Sem WAHA
        configurado (dev) o envio é simulado, então conta como disponível.
        Resultado cacheado por _AVAILABILITY_TTL_SECONDS.
        """
        global _availability_cache
        if not self._base_url:
            return True
        checked_at, available = _availability_cache
        if time.monotonic() - checked_at < _AVAILABILITY_TTL_SECONDS:
            return available
        available = self.get_session_status().get("status") == "WORKING"
        _availability_cache = (time.monotonic(), available)
        return available

    def get_session_status(self) -> dict:
        """
        Estado da sessão WhatsApp. Retorna sempre um dict com 'status' e 'me':
          STOPPED | STARTING | SCAN_QR_CODE | WORKING | FAILED
        Em erro de conexão devolve status='ERROR' com 'error' descritivo.
        """
        if not self.is_configured:
            return {"status": "NOT_CONFIGURED", "me": None}
        try:
            resp = httpx.get(
                f"{self._base_url}/api/sessions/{self._session}",
                headers=self._headers(),
                timeout=10.0,
            )
            if resp.status_code == 404:
                # Sessão ainda não existe — equivale a parada.
                return {"status": "STOPPED", "me": None}
            resp.raise_for_status()
            data = resp.json()
            return {"status": data.get("status", "UNKNOWN"), "me": data.get("me")}
        except Exception as exc:  # noqa: BLE001
            logger.error("Erro WAHA ao consultar sessão: %s", exc)
            return {"status": "ERROR", "me": None, "error": str(exc)}

    def start_session(self) -> Tuple[bool, Optional[str]]:
        """
        Cria (se necessário) e inicia a sessão. Idempotente: se já existe,
        apenas dispara /start. Retorna (sucesso, erro).
        """
        if not self.is_configured:
            return False, "WAHA não configurado (WAHA_BASE_URL vazia)."
        try:
            # Cria a sessão; 422 = já existe, segue para o /start.
            httpx.post(
                f"{self._base_url}/api/sessions",
                headers=self._headers(),
                json={"name": self._session, "start": False},
                timeout=20.0,
            )
            resp = httpx.post(
                f"{self._base_url}/api/sessions/{self._session}/start",
                headers=self._headers(),
                timeout=20.0,
            )
            # 200/201 = iniciada.
            if resp.status_code in (200, 201):
                return True, None
            # 422 "already started" numa sessão FAILED/travada: o /start não
            # recupera — precisa de /restart para o Chromium voltar a um estado
            # limpo (STARTING → SCAN_QR_CODE). Sem isso o botão "Iniciar sessão"
            # fica preso em FAILED. Ver incidente 2026-07-07 (sessão travada).
            if resp.status_code == 422 and "already" in resp.text.lower():
                restart = httpx.post(
                    f"{self._base_url}/api/sessions/{self._session}/restart",
                    headers=self._headers(),
                    timeout=30.0,
                )
                if restart.status_code in (200, 201):
                    return True, None
                return False, f"WAHA restart HTTP {restart.status_code}: {restart.text[:200]}"
            return False, f"WAHA HTTP {resp.status_code}: {resp.text[:200]}"
        except Exception as exc:  # noqa: BLE001
            logger.error("Erro WAHA ao iniciar sessão: %s", exc)
            return False, str(exc)

    def logout_session(self) -> Tuple[bool, Optional[str]]:
        """Desconecta o WhatsApp pareado (para parear outro número)."""
        if not self.is_configured:
            return False, "WAHA não configurado (WAHA_BASE_URL vazia)."
        try:
            resp = httpx.post(
                f"{self._base_url}/api/sessions/{self._session}/logout",
                headers=self._headers(),
                timeout=20.0,
            )
            if resp.status_code in (200, 201):
                return True, None
            return False, f"WAHA HTTP {resp.status_code}: {resp.text[:200]}"
        except Exception as exc:  # noqa: BLE001
            logger.error("Erro WAHA ao desconectar sessão: %s", exc)
            return False, str(exc)

    def get_qr_png(self) -> Tuple[Optional[bytes], Optional[str]]:
        """
        Busca o QR code atual (sempre fresco) como PNG.
        Retorna (bytes_png, None) ou (None, erro). O QR só existe quando a
        sessão está em SCAN_QR_CODE.
        """
        if not self.is_configured:
            return None, "WAHA não configurado (WAHA_BASE_URL vazia)."
        try:
            resp = httpx.get(
                f"{self._base_url}/api/{self._session}/auth/qr",
                headers=self._headers(),
                params={"format": "image"},
                timeout=15.0,
            )
            if resp.status_code != 200:
                return None, f"WAHA HTTP {resp.status_code}: {resp.text[:200]}"
            if "image" not in resp.headers.get("content-type", ""):
                return None, "Resposta do WAHA não é uma imagem (sessão pode já estar conectada)."
            return resp.content, None
        except Exception as exc:  # noqa: BLE001
            logger.error("Erro WAHA ao obter QR: %s", exc)
            return None, str(exc)


# Singleton — importar este em vez de instanciar diretamente
waha_service = WahaService()
