"""
Integração com DocuSeal Community Edition (self-hosted).

Fluxo por contrato:
  1. Clona o template base (DOCUSEAL_TEMPLATE_ID) → novo template temporário
  2. Substitui o PDF do template clonado pelo PDF gerado do contrato
     (via SQLite do DocuSeal + Active Storage no volume compartilhado)
  3. Cria submission com o template clonado (campo de assinatura já posicionado)
  4. O template clonado é arquivado SOMENTE após a assinatura ser concluída
     (via webhook) ou manualmente. NÃO arquivar antes — o DocuSeal exibe
     "formulário eliminado" para links ativos de templates arquivados.

Requer:
  - Volume docuseal_data montado em DOCUSEAL_DATA_DIR (/docuseal_data)
  - DOCUSEAL_TEMPLATE_ID com template base configurado no painel DocuSeal
  - Campo de assinatura no template base já na posição correta (lado direito)

Concorrência: usa threading.Lock + SQLite WAL mode para suportar múltiplos
contratos sendo enviados simultaneamente.
"""
import base64
import hashlib
import logging
import shutil
import sqlite3
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

import httpx

from app.core.config import settings

# Lock global para serializar escritas no SQLite do DocuSeal.
# Protege contra race conditions quando múltiplos contratos são enviados
# simultaneamente (FastAPI com múltiplos workers threads).
_sqlite_lock = threading.Lock()

_log = logging.getLogger(__name__)

# Posição do campo de assinatura (normalizada 0-1, origem top-left)
# Lado direito da última página — alinhado com a linha "CONTRATANTE"
_SIG_FIELD = {
    "x": 0.55,
    "y": 0.85,
    "w": 0.35,
    "h": 0.08,
}

# Fallback do CPF: logo abaixo da assinatura.
_CPF_FIELD = {
    "x": 0.58,
    "y": 0.94,
    "w": 0.32,
    "h": 0.025,
}


def _headers() -> dict[str, str]:
    if settings.DOCUSEAL_BASE_URL.startswith("https://api.docuseal.com"):
        return {"Authorization": f"Token {settings.DOCUSEAL_API_KEY}", "Accept": "application/json"}
    return {"X-Auth-Token": settings.DOCUSEAL_API_KEY, "Accept": "application/json"}


def _base() -> str:
    """Retorna a URL base sem sufixos de versão de API (/api, /api/v1, /v1)."""
    url = settings.DOCUSEAL_BASE_URL.rstrip("/")
    for suffix in ("/api/v1", "/v1", "/api"):
        if url.endswith(suffix):
            url = url[: -len(suffix)]
            break
    return url


# Domínios "antigos" que ainda podem aparecer em embed_src se a config interna
# do DocuSeal não foi atualizada. Lista crescente — sempre que mudarmos o
# domínio público do projeto, adicionar o antigo aqui.
_STALE_HOST_TOKENS = ("docuseal.bizcore.com.br", "bizcore.com.br")


def _ensure_public_host(sign_url: str, slug: Optional[str]) -> str:
    """Garante que o sign_url use DOCUSEAL_PUBLIC_URL como host quando configurado.

    Defesa em profundidade: a função create_submission já privilegia o public_base
    sobre o embed_src, mas este helper protege contra qualquer caminho futuro que
    aceite uma URL de fora (reuso do retorno, cache stale, mudança de fluxo).

    Comportamento:
    - Sem DOCUSEAL_PUBLIC_URL setado → retorna o sign_url original (nada a corrigir).
    - sign_url contém um host "stale" conhecido (lista _STALE_HOST_TOKENS) → reescreve
      pra DOCUSEAL_PUBLIC_URL + /s/<slug> e loga warning com tenant_id ausente
      (operador deve investigar pq embed_src veio errado em runtime).
    - Caso contrário → retorna o sign_url original.
    """
    if not settings.DOCUSEAL_PUBLIC_URL:
        return sign_url
    lowered = sign_url.lower()
    if not any(token in lowered for token in _STALE_HOST_TOKENS):
        return sign_url
    public_base = settings.DOCUSEAL_PUBLIC_URL.rstrip("/")
    rewritten = f"{public_base}/s/{slug}" if slug else public_base
    _log.warning(
        "docuseal: sign_url retornado com host stale (%s) — reescrito para %s",
        sign_url, rewritten,
    )
    return rewritten


def _check_config() -> None:
    if not settings.DOCUSEAL_API_KEY:
        raise ValueError("DOCUSEAL_API_KEY não configurada.")
    if settings.DOCUSEAL_TEMPLATE_ID <= 0:
        raise ValueError("DOCUSEAL_TEMPLATE_ID não configurado (deve ser > 0).")


# ---------------------------------------------------------------------------
# Substituição de blob via volume compartilhado + SQLite
# ---------------------------------------------------------------------------

def _active_storage_key(blob_key: str) -> str:
    """Deriva o caminho de disco do Active Storage a partir da key do blob.

    O DocuSeal (DiskService) usa os primeiros 4 chars da key diretamente,
    não SHA256. Ex: key='8024bbdb...' → '80/24/8024bbdb...'
    """
    return f"{blob_key[:2]}/{blob_key[2:4]}/{blob_key}"


def _replace_template_document(
    template_id: int,
    attachment_uuid: str,
    pdf_path: Path,
    contract_title: str,
) -> None:
    """
    Substitui o documento do template clonado pelo PDF gerado do contrato.

    Operações:
    1. Lê o SQLite do DocuSeal para encontrar o blob atual do attachment
    2. Cria um novo blob no SQLite apontando para o PDF copiado
    3. Copia o PDF para o storage do DocuSeal (estrutura Active Storage)
    4. Atualiza o attachment para usar o novo blob_id
    5. Remove previews antigas (serão regeneradas pelo DocuSeal ao acessar)
    """
    data_dir = Path(settings.DOCUSEAL_DATA_DIR)
    db_path = data_dir / "db.sqlite3"
    storage_dir = data_dir / "attachments"

    if not db_path.exists():
        raise RuntimeError(
            f"Banco SQLite do DocuSeal não encontrado em {db_path}. "
            "Verifique se o volume docuseal_data está montado em DOCUSEAL_DATA_DIR."
        )

    # Copia o PDF para o storage antes de adquirir o lock (operação de I/O pura).
    # resolve() garante que symlinks no pdf_path não escapem para fora do storage.
    pdf_path_resolved = pdf_path.resolve()
    new_key = str(uuid.uuid4()).replace("-", "")
    rel_path = _active_storage_key(new_key)
    dest_path = storage_dir / rel_path
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(pdf_path_resolved, dest_path)

    pdf_bytes = pdf_path_resolved.read_bytes()
    # Rails Active Storage usa base64(MD5), não hex
    checksum = base64.b64encode(hashlib.md5(pdf_bytes).digest()).decode()
    filename = f"contract_{template_id}.pdf"
    n_pages = _count_pdf_pages_bytes(pdf_bytes)

    # O DocuSeal requer metadata com número de páginas para renderizar o documento
    import json as _json
    blob_metadata = _json.dumps({
        "identified": True,
        "analyzed": True,
        "pdf": {"number_of_pages": n_pages},
    })

    with _sqlite_lock, sqlite3.connect(str(db_path), timeout=30.0) as conn:
        # WAL mode: permite leituras concorrentes enquanto uma escrita ocorre
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=30000")
        # Cria o novo blob com metadata correto
        conn.execute(
            """
            INSERT INTO active_storage_blobs
              (key, filename, content_type, metadata, byte_size, checksum, created_at, service_name)
            VALUES (?, ?, 'application/pdf', ?, ?, ?, datetime('now'), 'disk')
            """,
            (new_key, filename, blob_metadata, len(pdf_bytes), checksum),
        )
        new_blob_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        # Busca o attachment e seus previews
        row = conn.execute(
            "SELECT id, blob_id FROM active_storage_attachments WHERE uuid = ?",
            (attachment_uuid,),
        ).fetchone()

        if not row:
            raise RuntimeError(f"Attachment uuid={attachment_uuid} não encontrado no DocuSeal.")

        attachment_id, old_blob_id = row

        # Remove previews antigas do attachment (evita mostrar página errada)
        conn.execute(
            "DELETE FROM active_storage_attachments WHERE record_type = 'ActiveStorage::Attachment' AND record_id = ?",
            (attachment_id,),
        )

        # Aponta o attachment para o novo blob
        conn.execute(
            "UPDATE active_storage_attachments SET blob_id = ? WHERE id = ?",
            (new_blob_id, attachment_id),
        )

        # Remove o blob antigo se não for referenciado por outros attachments
        other_refs = conn.execute(
            "SELECT COUNT(*) FROM active_storage_attachments WHERE blob_id = ?",
            (old_blob_id,),
        ).fetchone()[0]
        if other_refs == 0:
            old_blob_key = conn.execute(
                "SELECT key FROM active_storage_blobs WHERE id = ?", (old_blob_id,)
            ).fetchone()
            if old_blob_key:
                old_file = storage_dir / _active_storage_key(old_blob_key[0])
                if old_file.exists() and "template_base" not in str(old_file):
                    pass  # Deixa o arquivo; limpeza de blobs é responsabilidade do DocuSeal

        conn.commit()

    # Atualiza o nome do schema no template para refletir o contrato
    _update_template_schema_name(template_id, attachment_uuid, contract_title)

    _log.info(
        "DocuSeal: documento do template %s substituído (attachment_uuid=%s, blob_key=%s)",
        template_id, attachment_uuid, new_key,
    )


def _update_template_schema_name(template_id: int, attachment_uuid: str, name: str) -> None:
    """Atualiza o nome do template e do documento no schema via API.

    O schema[].name é o título que aparece na página de assinatura do DocuSeal.
    Sem isso, o documento mostra o nome do template base original.
    """
    try:
        resp = httpx.put(
            f"{_base()}/api/templates/{template_id}",
            headers={**_headers(), "Content-Type": "application/json"},
            json={
                "name": name,
                "schema": [{"attachment_uuid": attachment_uuid, "name": name}],
            },
            timeout=15.0,
        )
        resp.raise_for_status()
    except Exception as exc:
        _log.warning("DocuSeal: não foi possível atualizar nome do template %s: %s", template_id, exc)


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------

def _clone_template(title: str) -> tuple[int, str, str]:
    """
    Clona o template base e retorna (new_template_id, attachment_uuid, submitter_uuid).
    """
    resp = httpx.post(
        f"{_base()}/api/templates/{settings.DOCUSEAL_TEMPLATE_ID}/clone",
        headers={**_headers(), "Content-Type": "application/json"},
        json={"name": title},
        timeout=30.0,
    )
    _log.debug("DocuSeal clone status=%s body=%s", resp.status_code, resp.text[:300])
    try:
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise ValueError(
            f"DocuSeal rejeitou clone do template (HTTP {exc.response.status_code}): "
            f"{exc.response.text[:200]}"
        ) from exc

    data = resp.json()
    template_id: int = data["id"]
    schema = data.get("schema", [])
    submitters = data.get("submitters", [])

    if not schema:
        raise ValueError("DocuSeal retornou schema vazio no clone.")
    if not submitters:
        raise ValueError("DocuSeal retornou submitters vazio no clone.")

    attachment_uuid: str = schema[0]["attachment_uuid"]
    submitter_uuid: str = submitters[0]["uuid"]
    return template_id, attachment_uuid, submitter_uuid


def _ensure_contract_fields(
    template_id: int,
    submitter_uuid: str,
    sig_area: dict,
    cpf_area: dict,
) -> None:
    """
    Define os campos do CONTRATANTE (assinatura desenhada + CPF digitado) nas
    coordenadas exatas do PDF gerado.

    A `area` de cada campo PRECISA conter o attachment_uuid do documento atual.
    Sem ele, o DocuSeal não consegue mapear o campo a uma página e não o
    renderiza na tela de assinatura — o signatário vê só "Recusar/Baixar".
    """
    resp = httpx.get(
        f"{_base()}/api/templates/{template_id}",
        headers=_headers(),
        timeout=15.0,
    )
    resp.raise_for_status()
    data = resp.json()
    fields = data.get("fields", [])

    # Descobre o attachment_uuid do documento atual (após troca do PDF).
    attachment_uuid = None
    schema = data.get("schema") or []
    if schema:
        attachment_uuid = schema[0].get("attachment_uuid")
    if not attachment_uuid:
        docs = data.get("documents") or []
        if docs:
            attachment_uuid = docs[0].get("uuid")
    if not attachment_uuid:
        raise ValueError(
            f"DocuSeal: template {template_id} sem attachment_uuid — "
            "não é possível posicionar os campos do contratante."
        )

    sig_area_full = {**sig_area, "attachment_uuid": attachment_uuid}
    cpf_area_full = {**cpf_area, "attachment_uuid": attachment_uuid}

    # Os campos PRECISAM de uuid próprio. Sem ele, o DocuSeal renderiza o
    # campo mas não consegue associar o valor — o submit falha com
    # RequiredFieldError ("Missing field").
    sig_field = {
        "uuid": str(uuid.uuid4()),
        "submitter_uuid": submitter_uuid,
        "name": "assinatura do aluno",
        "type": "signature",
        "required": True,
        "areas": [sig_area_full],
    }
    cpf_field = {
        "uuid": str(uuid.uuid4()),
        "submitter_uuid": submitter_uuid,
        "name": "CPF do contratante",
        "type": "text",
        "required": True,
        "areas": [cpf_area_full],
    }

    # Remove versões anteriores APENAS dos campos que vamos sobrescrever,
    # identificando-os pelo `name`. Preserva qualquer outro campo (incluindo
    # uma eventual assinatura da CONTRATADA pré-configurada no template base).
    def _keep(f: dict) -> bool:
        name = f.get("name")
        if name == "assinatura do aluno":
            return False
        if name == "CPF do contratante":
            return False
        return True

    updated_fields = [f for f in fields if _keep(f)]
    updated_fields.append(sig_field)
    updated_fields.append(cpf_field)

    httpx.put(
        f"{_base()}/api/templates/{template_id}",
        headers={**_headers(), "Content-Type": "application/json"},
        json={"fields": updated_fields},
        timeout=15.0,
    ).raise_for_status()


def _archive_template(template_id: int) -> None:
    """Arquiva o template clonado para não poluir o painel DocuSeal."""
    try:
        httpx.delete(
            f"{_base()}/api/templates/{template_id}",
            headers=_headers(),
            timeout=10.0,
        ).raise_for_status()
        _log.info("DocuSeal: template clonado %s arquivado.", template_id)
    except Exception as exc:
        _log.warning("DocuSeal: não foi possível arquivar template %s: %s", template_id, exc)


def _fetch_submission(docuseal_doc_id: str) -> Optional[dict]:
    """GET /api/submissions/{id} — retorna o JSON cru ou None em erro.

    Helper compartilhado pelos consumidores (get_submission_signer_email,
    get_submission_cpf). Webhook hoje chama 2 helpers que cada um faz 1 GET
    — futuramente vale memoizar por request_id pra economizar 1 round-trip
    (atualmente 2 GETs/webhook).
    """
    _check_config()
    try:
        resp = httpx.get(
            f"{_base()}/api/submissions/{docuseal_doc_id}",
            headers=_headers(),
            timeout=15.0,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        _log.warning("DocuSeal: falha ao buscar submission %s: %s", docuseal_doc_id, exc)
        return None


def get_submission_signer_email(docuseal_doc_id: str) -> Optional[str]:
    """Retorna o e-mail do primeiro submitter (signatário) da submission.

    Usado pelo webhook para validar que quem assinou bate com o student do
    contrato. Devolve None em erro/timeout/payload inesperado — chamador
    deve interpretar None como "não foi possível validar" e bloquear a
    ativação (fail-closed).

    O try/except cobre TODO o parsing pra restaurar fail-closed silencioso
    (regressão da refatoração que extraiu _fetch_submission): se DocuSeal
    devolver `submitters: ["str"]` ou `[null]`, o `submitters[0].get(...)`
    daria AttributeError e a exceção subia ao webhook, que retornava 500 e
    o DocuSeal continuava reenviando. Agora retornamos None e o webhook
    bloqueia a ativação como esperado.
    """
    data = _fetch_submission(docuseal_doc_id)
    if not data:
        return None
    try:
        submitters = data.get("submitters") or []
        if not submitters:
            return None
        email = submitters[0].get("email")
        return email.strip().lower() if isinstance(email, str) and email.strip() else None
    except Exception as exc:
        _log.warning(
            "DocuSeal: payload inesperado em submission %s: %s",
            docuseal_doc_id, exc,
        )
        return None


def get_submission_cpf(docuseal_doc_id: str) -> Optional[str]:
    """Retorna o CPF (apenas dígitos) digitado pelo signatário no DocuSeal,
    ou None se o campo não foi preenchido / payload inesperado.

    O campo é nomeado "CPF do contratante" em `_ensure_contract_fields`.
    DocuSeal expõe os valores em `submitters[0].values` (list de dicts
    `{field, value}`) ou `submitters[0].fields[*].value` dependendo da
    versão. Tentamos ambos os formatos.

    Usado pelo webhook para persistir o CPF em `student.cpf` quando ele
    ainda estiver vazio — fecha o follow-up explícito do commit `80bca89`
    ("Persistir o CPF no banco fica como follow-up").

    Fail-closed em qualquer erro de parsing — webhook prefere não gravar
    CPF (e Dennis preenche manualmente) do que gravar lixo.
    """
    data = _fetch_submission(docuseal_doc_id)
    if not data:
        return None
    try:
        submitters = data.get("submitters") or []
        if not submitters:
            return None
        submitter = submitters[0]

        # Formato 1 (DocuSeal CE recente): `values` é list de {field, value}
        raw = None
        for v in (submitter.get("values") or []):
            if isinstance(v, dict) and v.get("field") == "CPF do contratante":
                raw = v.get("value")
                break

        # Formato 2 (legado / outras versões): `fields` é list de {name, value}
        if raw is None:
            for f in (submitter.get("fields") or []):
                if isinstance(f, dict) and f.get("name") == "CPF do contratante":
                    raw = f.get("value")
                    break

        if not isinstance(raw, str) or not raw.strip():
            return None

        # Normaliza: só dígitos. CPF válido tem 11; CNPJ tem 14 (responsável PJ).
        digits = "".join(c for c in raw if c.isdigit())
        if len(digits) not in (11, 14):
            _log.info(
                "DocuSeal: CPF digitado em submission %s não tem 11/14 dígitos (%d). Ignorando.",
                docuseal_doc_id, len(digits),
            )
            return None
        return digits
    except Exception as exc:
        _log.warning(
            "DocuSeal: payload inesperado em submission %s ao extrair CPF: %s",
            docuseal_doc_id, exc,
        )
        return None


def archive_cloned_template_for_contract(
    docuseal_doc_id: str,
    template_id: Optional[int] = None,
) -> None:
    """
    Arquiva o template clonado de um contrato.

    Chamado:
    - Pelo webhook handler após submission.completed (docuseal_doc_id lookup)
    - Pelo delete_contract quando o contrato é excluído com submission ativa

    Se template_id já for conhecido (salvo em docuseal_template_id), é usado
    diretamente sem chamada adicional à API. Caso contrário, é buscado via submission.
    """
    _check_config()
    try:
        if template_id:
            _archive_template(template_id)
            return
        resp = httpx.get(
            f"{_base()}/api/submissions/{docuseal_doc_id}",
            headers=_headers(),
            timeout=15.0,
        )
        resp.raise_for_status()
        tid = resp.json().get("template_id")
        if tid:
            _archive_template(tid)
    except Exception as exc:
        _log.warning(
            "DocuSeal: não foi possível arquivar template do contrato doc_id=%s: %s",
            docuseal_doc_id, exc,
        )


def get_submission_completion(docuseal_doc_id: str) -> Optional[tuple[datetime, str]]:
    """Retorna `(completed_at, email_do_signatario)` de uma submission assinada.

    Lê direto do SQLite do DocuSeal, não da API, porque o consumidor é o
    script de backfill: ele precisa da data REAL da assinatura (que pode ser
    de meses atrás) como fato jurídico, não do momento em que rodamos o
    script. `completed_at` do Rails é gravado em UTC, mesma convenção do
    `signed_at` do nosso banco (`datetime.utcnow()`).

    Devolve None se a submission não existe, não foi concluída, ou em
    qualquer erro de leitura.
    """
    db_path = Path(settings.DOCUSEAL_DATA_DIR) / "db.sqlite3"
    if not db_path.exists():
        _log.warning("DocuSeal: SQLite não encontrado em %s.", db_path)
        return None
    try:
        with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=15.0) as conn:
            row = conn.execute(
                "SELECT completed_at, email FROM submitters "
                "WHERE submission_id = ? AND completed_at IS NOT NULL "
                "ORDER BY id DESC LIMIT 1",
                (docuseal_doc_id,),
            ).fetchone()
        if not row or not row[0]:
            return None
        # Rails grava 'YYYY-MM-DD HH:MM:SS.ffffff'; fromisoformat lida com isso.
        completed_at = datetime.fromisoformat(row[0])
        email = (row[1] or "").strip().lower()
        return completed_at, email
    except Exception as exc:
        _log.warning(
            "DocuSeal: falha ao ler conclusão da submission %s: %s",
            docuseal_doc_id, exc,
        )
        return None


def fetch_signed_documents(
    docuseal_doc_id: str,
) -> tuple[Optional[bytes], Optional[bytes]]:
    """Lê do DocuSeal o PDF assinado e o log de auditoria de uma submission.

    Retorna `(pdf_assinado, log_auditoria)`. Qualquer um pode vir None se o
    DocuSeal ainda não terminou de gerar o arquivo (a geração do PDF final e
    do audit trail acontece alguns segundos DEPOIS do `completed_at`).

    Lê direto do SQLite + Active Storage no volume compartilhado, mesmo
    caminho que `_replace_template_document` usa na ida — evita depender da
    API (que exigiria baixar por URL assinada) e funciona offline.

    Onde cada arquivo mora no Active Storage:
      - contrato assinado: attachment `documents` do **Submitter**
      - log de auditoria:  attachment `audit_trail` da **Submission**

    Fail-closed: devolve `(None, None)` em qualquer erro, sempre logando.
    Nunca levanta exceção — o chamador (webhook) não pode quebrar por causa
    disso, já que a assinatura em si já é válida no DocuSeal.
    """
    db_path = Path(settings.DOCUSEAL_DATA_DIR) / "db.sqlite3"
    storage_dir = Path(settings.DOCUSEAL_DATA_DIR) / "attachments"

    if not db_path.exists():
        _log.warning(
            "DocuSeal: SQLite não encontrado em %s — não é possível buscar "
            "o PDF assinado da submission %s.", db_path, docuseal_doc_id,
        )
        return None, None

    def _read_blob(conn, sql: str, params: tuple) -> Optional[bytes]:
        row = conn.execute(sql, params).fetchone()
        if not row:
            return None
        blob_file = storage_dir / _active_storage_key(row[0])
        if not blob_file.exists():
            _log.warning("DocuSeal: blob %s ausente em disco (%s).", row[0], blob_file)
            return None
        return blob_file.read_bytes()

    try:
        # mode=ro: leitura pura. NÃO usar immutable=1 — o banco está vivo
        # (WAL) e o DocuSeal pode estar escrevendo neste exato momento.
        with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=15.0) as conn:
            signed = _read_blob(
                conn,
                """
                SELECT b.key
                  FROM active_storage_attachments a
                  JOIN active_storage_blobs b ON b.id = a.blob_id
                  JOIN submitters s ON s.id = a.record_id
                 WHERE a.record_type = 'Submitter'
                   AND a.name = 'documents'
                   AND s.submission_id = ?
                 ORDER BY a.id DESC
                 LIMIT 1
                """,
                (docuseal_doc_id,),
            )
            audit = _read_blob(
                conn,
                """
                SELECT b.key
                  FROM active_storage_attachments a
                  JOIN active_storage_blobs b ON b.id = a.blob_id
                 WHERE a.record_type = 'Submission'
                   AND a.name = 'audit_trail'
                   AND a.record_id = ?
                 ORDER BY a.id DESC
                 LIMIT 1
                """,
                (docuseal_doc_id,),
            )

            # Conferência de integridade: o DocuSeal grava o SHA-256 do
            # documento final (base64) em completed_documents no momento da
            # assinatura. Se não bater, o arquivo em disco foi adulterado ou
            # trocado — logamos ALTO mas ainda devolvemos os bytes, porque
            # não ter o PDF é pior do que ter um com hash divergente.
            if signed:
                row = conn.execute(
                    """
                    SELECT cd.sha256
                      FROM completed_documents cd
                      JOIN submitters s ON s.id = cd.submitter_id
                     WHERE s.submission_id = ?
                     ORDER BY cd.id DESC
                     LIMIT 1
                    """,
                    (docuseal_doc_id,),
                ).fetchone()
                if row and row[0]:
                    digest = hashlib.sha256(signed).digest()
                    # O Rails grava com Base64.urlsafe_encode64 (alfabeto -_),
                    # mas aceitamos as duas variantes pra não depender da
                    # versão do DocuSeal.
                    expected = {
                        base64.urlsafe_b64encode(digest).decode(),
                        base64.b64encode(digest).decode(),
                    }
                    if row[0] not in expected:
                        _log.error(
                            "DocuSeal: SHA-256 do PDF assinado da submission %s NÃO "
                            "confere. esperado=%s obtido=%s",
                            docuseal_doc_id, row[0],
                            base64.urlsafe_b64encode(digest).decode(),
                        )
    except Exception as exc:
        _log.warning(
            "DocuSeal: falha ao ler documentos assinados da submission %s: %s",
            docuseal_doc_id, exc,
        )
        return None, None

    if not signed:
        _log.warning(
            "DocuSeal: submission %s sem PDF assinado disponível ainda.",
            docuseal_doc_id,
        )
    return signed, audit


def _count_pdf_pages_bytes(data: bytes) -> int:
    """Conta páginas do PDF a partir dos bytes via campo /Count."""
    import re
    m = re.search(rb"/Count\s+(\d+)", data)
    if m:
        return int(m.group(1))
    return max(1, data.count(b"/Type /Page") + data.count(b"/Type/Page"))


def _count_pdf_pages(pdf_path: Path) -> int:
    """Conta páginas do PDF via campo /Count no dicionário /Pages."""
    try:
        return _count_pdf_pages_bytes(pdf_path.read_bytes())
    except Exception:
        return 3


_REQUIRED_AREA_KEYS = {"page", "x", "y", "w", "h"}


def _is_valid_area(d) -> bool:
    """True se `d` é um dict com todas as chaves obrigatórias de uma area."""
    return isinstance(d, dict) and _REQUIRED_AREA_KEYS.issubset(d.keys())


def _load_field_areas(pdf_path: Path) -> tuple[dict, dict]:
    """Carrega coordenadas de assinatura + CPF salvas pelo contract_pdf.

    Retorna (sig_area, cpf_area). Aceita:
      - Formato novo: {"signature": {...}, "cpf": {...}}
      - Formato antigo (apenas signature, sem CPF): gera cpf via fallback
      - Sem JSON ou JSON inválido: dois fallbacks, com warning
    """
    json_path = pdf_path.with_suffix(".json")
    n_pages = _count_pdf_pages(pdf_path)
    last = n_pages - 1
    fallback_sig = {**_SIG_FIELD, "page": last}
    fallback_cpf = {**_CPF_FIELD, "page": last}

    if json_path.exists():
        import json as _json
        try:
            data = _json.loads(json_path.read_text())
        except Exception as exc:
            _log.warning(
                "DocuSeal: JSON de coordenadas inválido em %s (%s) — usando fallback.",
                json_path, exc,
            )
            return fallback_sig, fallback_cpf

        if isinstance(data, dict):
            # Formato novo: {"signature": {...}, "cpf": {...}}
            if "signature" in data:
                sig = data["signature"] if _is_valid_area(data["signature"]) else fallback_sig
                cpf_raw = data.get("cpf")
                cpf = cpf_raw if _is_valid_area(cpf_raw) else {**_CPF_FIELD, "page": sig.get("page", last)}
                if sig is fallback_sig or cpf is not cpf_raw:
                    _log.warning("DocuSeal: %s com area incompleta — usando fallback parcial.", json_path)
                return sig, cpf
            # Formato antigo: o JSON inteiro É o sig_area
            if _is_valid_area(data):
                return data, {**_CPF_FIELD, "page": data.get("page", last)}

        _log.warning(
            "DocuSeal: estrutura de %s não reconhecida — usando fallback.",
            json_path,
        )
        return fallback_sig, fallback_cpf

    _log.warning("DocuSeal: JSON de coordenadas ausente para %s — usando fallback.", pdf_path)
    return fallback_sig, fallback_cpf


def create_submission(
    signer_name: str,
    signer_email: str,
    pdf_path: Path,
    contract_title: str,
) -> tuple[int, str, int]:
    """
    Cria uma solicitação de assinatura no DocuSeal com o PDF gerado do contrato.

    Fluxo Community Edition:
      1. Clona o template base
      2. Substitui o documento do clone pelo PDF preenchido do contrato
      3. Posiciona o campo de assinatura nas coordenadas exatas do PDF
      4. Cria submission

    Retorna (submission_id, sign_url, cloned_template_id).
    O cloned_template_id deve ser salvo no contrato para arquivamento pós-assinatura.
    """
    _check_config()

    sig_area, cpf_area = _load_field_areas(pdf_path)

    # 1. Clona o template base
    try:
        cloned_id, attachment_uuid, submitter_uuid = _clone_template(contract_title)
    except Exception as exc:
        raise ValueError(f"Erro ao clonar template DocuSeal: {exc}") from exc

    try:
        # 2. Substitui o PDF do template clonado
        _replace_template_document(cloned_id, attachment_uuid, pdf_path, contract_title)

        # 3. Posiciona os campos do contratante (assinatura + CPF) no PDF
        _ensure_contract_fields(cloned_id, submitter_uuid, sig_area, cpf_area)

        # 4. Cria a submission
        payload = {
            "template_id": cloned_id,
            "submitters": [
                {
                    "uuid": submitter_uuid,
                    "email": signer_email,
                    "name": signer_name,
                }
            ],
            "send_email": False,
        }

        resp = httpx.post(
            f"{_base()}/api/submissions",
            headers={**_headers(), "Content-Type": "application/json"},
            json=payload,
            timeout=60.0,
        )
        _log.debug("DocuSeal create_submission status=%s body=%s", resp.status_code, resp.text[:300])
        try:
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise ValueError(
                f"DocuSeal rejeitou submission (HTTP {exc.response.status_code}): "
                f"{exc.response.text[:200]}"
            ) from exc

        submitters = resp.json()
        if not submitters:
            raise ValueError("DocuSeal retornou lista de signatários vazia.")

        submitter = submitters[0]
        submission_id: int = submitter.get("submission_id") or submitter.get("id")
        if not submission_id:
            raise ValueError("DocuSeal não retornou submission_id.")

        # IMPORTANTE: o `embed_src` que o DocuSeal retorna vem com o host da
        # config global salva DENTRO do DocuSeal (settings → app_url). Esse host
        # ficou amarrado ao domínio antigo do projeto ("bizcore.com.br") e não
        # acompanha mudanças de DNS / rebranding do nosso lado. Resultado real:
        # contratos enviados com link pra host morto → aluno não consegue assinar.
        #
        # Solução: quando temos DOCUSEAL_PUBLIC_URL no settings (env do backend),
        # IGNORAMOS o embed_src e sempre montamos `${PUBLIC_URL}/s/${slug}` —
        # o slug é estável e o path /s/<slug> é o handler de assinatura pública.
        # Como fallback (env não setada), preservamos o comportamento antigo.
        slug = submitter.get("slug")
        if settings.DOCUSEAL_PUBLIC_URL:
            public_base = settings.DOCUSEAL_PUBLIC_URL.rstrip("/")
            sign_url: str = f"{public_base}/s/{slug}" if slug else submitter.get("embed_src")
        else:
            public_base = _base()
            sign_url = submitter.get("embed_src") or (f"{public_base}/s/{slug}" if slug else None)
        if not sign_url:
            raise ValueError("DocuSeal não retornou URL de assinatura.")

        # Defesa em profundidade: se por qualquer drift de config o sign_url
        # ainda voltar com host antigo "bizcore", forçamos o rewrite pra
        # DOCUSEAL_PUBLIC_URL e logamos. Slug é estável entre hosts da mesma
        # instância DocuSeal — o rewrite é seguro.
        sign_url = _ensure_public_host(sign_url, slug)

        return submission_id, sign_url, cloned_id

    except Exception:
        # Em caso de falha, arquiva o template clonado (não foi usado)
        _archive_template(cloned_id)
        raise
