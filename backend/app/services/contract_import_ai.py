"""
Extração de metadados de contratos importados via NVIDIA NIM (modelo Kimi K2).

Fluxo:
  1. Lê texto do PDF com pypdf (primeiras páginas + limite de caracteres).
  2. Monta prompt em pt-BR pedindo extração estruturada em JSON.
  3. Chama NVIDIA NIM (mesmo cliente httpx do nvidia_ai_service.py).
  4. Parseia JSON; valida datas/valor; retorna dict só com chaves válidas.
  5. Qualquer falha (PDF sem texto, NIM erro, JSON inválido) retorna {} —
     o frontend cai pro modo manual. Logamos pra debug mas não levantamos.

Saída esperada (chaves opcionais, todas estáveis):
  {
    "title": str,
    "external_contractor_name": str,
    "external_contractee_name": str,
    "valid_from": "YYYY-MM-DD",
    "valid_until": "YYYY-MM-DD",
    "signed_at": "YYYY-MM-DD",
    "external_total_value": float,
  }

Custo controlado: cap de 8 KB de texto bruto e max_tokens=600. Sem
NVIDIA_API_KEY → retorna {} (a UI exibe "análise automática indisponível").

Reusa o mesmo padrão do nvidia_ai_service.py (httpx síncrono, _extract_json
para defesa contra texto extra do modelo, timeout 120s).
"""
import json
import logging
import re
from datetime import date as date_type
from typing import Any, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

# Limite de texto enviado ao modelo. Contratos longos geralmente têm os
# campos relevantes (partes, datas, valor) na primeira página + cláusulas
# iniciais. 8 KB ≈ 2 páginas em texto comum.
_MAX_TEXT_CHARS = 8_000
# Modelos com raciocínio (nemotron-3) gastam tokens pensando antes do JSON;
# com 600 a resposta vinha cortada no meio.
_MAX_TOKENS = 4000
_TIMEOUT_S = 120.0

_PROMPT_TEMPLATE = """Você é um extrator de metadados de contratos jurídicos em português brasileiro.
Receba o TEXTO completo (ou parcial) de um contrato e devolva APENAS um objeto JSON com as
seguintes chaves opcionais — INCLUA somente as que você conseguir identificar com confiança:

{{
  "title": "Título / objeto do contrato (string curta)",
  "external_contractor_name": "Nome ou razão social do CONTRATANTE",
  "external_contractee_name": "Nome ou razão social do CONTRATADO",
  "valid_from": "Data de início de vigência no formato YYYY-MM-DD",
  "valid_until": "Data de término de vigência no formato YYYY-MM-DD",
  "signed_at": "Data em que o contrato foi assinado no formato YYYY-MM-DD",
  "external_total_value": "Valor total/mensal do contrato como número decimal (ex: 1500.00)"
}}

REGRAS:
- Se NÃO encontrar uma informação, OMITA a chave (não use null nem string vazia).
- Datas SEMPRE no formato YYYY-MM-DD. Converta "30 de março de 2026" → "2026-03-30".
- Valor monetário: apenas o número (sem "R$", sem ponto de milhar). "R$ 1.500,00" → 1500.00.
- NÃO invente valores. Em dúvida, omita a chave.
- Responda APENAS o JSON, sem texto adicional, sem markdown, sem ```json.

TEXTO DO CONTRATO:
\"\"\"
{text}
\"\"\""""


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    """Extrai texto de até 5 primeiras páginas do PDF. Pode retornar string
    vazia se o PDF for digitalizado (imagem) — nesse caso o caller cai no
    fluxo manual. Não usamos OCR aqui pra evitar dependências pesadas."""
    try:
        import io as _io
        from pypdf import PdfReader  # import tardio
        reader = PdfReader(_io.BytesIO(pdf_bytes))
        chunks = []
        for page in reader.pages[:5]:
            try:
                chunks.append(page.extract_text() or "")
            except Exception as exc:  # noqa: BLE001
                logger.warning("Falha ao extrair texto de página: %s", exc)
        text = "\n".join(chunks).strip()
        if len(text) > _MAX_TEXT_CHARS:
            text = text[:_MAX_TEXT_CHARS]
        return text
    except Exception as exc:  # noqa: BLE001
        logger.warning("Falha ao abrir PDF: %s", exc)
        return ""


def _call_nvidia(prompt: str) -> str:
    """Chama a API NVIDIA NIM (mesmo padrão de nvidia_ai_service._call_nvidia)
    e retorna o texto da resposta. Levanta httpx.HTTPStatusError em 4xx/5xx."""
    resp = httpx.post(
        f"{settings.NVIDIA_BASE_URL}/chat/completions",
        headers={
            "Authorization": f"Bearer {settings.NVIDIA_API_KEY}",
            "Accept": "application/json",
        },
        json={
            "model": settings.NVIDIA_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": _MAX_TOKENS,
            "temperature": 0.2,
            "top_p": 0.9,
            "stream": False,
        },
        timeout=_TIMEOUT_S,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def _extract_json_block(text: str) -> dict:
    """Tira blocos de markdown e isola o JSON. Mais permissivo que o
    _extract_json do nvidia_ai_service: o modelo pode (e às vezes faz)
    devolver explicações + JSON; queremos só o primeiro objeto."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`").lstrip("json").strip()
    start = cleaned.find("{")
    if start == -1:
        raise ValueError("nenhum JSON encontrado")
    data, _ = json.JSONDecoder().raw_decode(cleaned, start)
    if not isinstance(data, dict):
        raise ValueError("payload não é objeto JSON")
    return data


def _validate_iso_date(value: Any) -> Optional[str]:
    """Garante formato YYYY-MM-DD válido."""
    if not isinstance(value, str):
        return None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        date_type.fromisoformat(value)
        return value
    except ValueError:
        return None


def _validate_float(value: Any) -> Optional[float]:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.replace(",", "."))
        except ValueError:
            return None
    return None


def _sanitize(raw: dict) -> dict:
    """Filtra chaves conhecidas e valida cada uma. Tudo opcional."""
    out: dict[str, Any] = {}
    for key in ("title", "external_contractor_name", "external_contractee_name"):
        value = raw.get(key)
        if isinstance(value, str) and value.strip():
            out[key] = value.strip()[:500]
    for key in ("valid_from", "valid_until", "signed_at"):
        validated = _validate_iso_date(raw.get(key))
        if validated:
            out[key] = validated
    value = _validate_float(raw.get("external_total_value"))
    if value is not None and value > 0:
        out["external_total_value"] = round(value, 2)
    return out


def extract_metadata_from_pdf(pdf_bytes: bytes) -> dict:
    """Pipeline completo: PDF → texto → NVIDIA NIM → JSON validado.

    Retorna {} quando:
      - PDF sem texto extraível (digitalizado/imagem).
      - NVIDIA_API_KEY ausente.
      - API NIM falhou (timeout, 5xx, etc).
      - JSON retornado inválido.
    """
    text = _extract_pdf_text(pdf_bytes)
    if not text:
        logger.info("contract_import_ai: PDF sem texto extraível, pulando.")
        return {}

    if not settings.NVIDIA_API_KEY:
        logger.info("contract_import_ai: NVIDIA_API_KEY ausente, pulando.")
        return {}

    try:
        raw_response = _call_nvidia(_PROMPT_TEMPLATE.format(text=text))
        data = _extract_json_block(raw_response)
        return _sanitize(data)
    except httpx.HTTPStatusError as exc:
        logger.warning(
            "contract_import_ai: NVIDIA NIM HTTP %s: %s",
            exc.response.status_code, exc.response.text[:200],
        )
        return {}
    except (ValueError, json.JSONDecodeError) as exc:
        logger.warning("contract_import_ai: parse de resposta falhou: %s", exc)
        return {}
    except Exception as exc:  # noqa: BLE001
        logger.error("contract_import_ai: erro inesperado: %s", exc)
        return {}
