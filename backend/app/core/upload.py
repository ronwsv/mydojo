"""
Validação de upload de arquivos.

Camada de defesa em profundidade contra upload malicioso:
  1. `Content-Type` declarado pelo cliente — sinal fraco (atacante controla).
  2. Magic bytes (header binário do arquivo) — sinal forte, valida o que o
     arquivo REALMENTE é. Detectado via `libmagic` (lib mantida pelo projeto
     `file`, mesma usada por `file(1)` no shell).

Sem a checagem #2, atacante envia um shell script com header forjado
`Content-Type: image/jpeg` e o backend salva o arquivo no disco com extensão
.jpg, abrindo vetor pra futura execução / phishing / armazenamento abusivo.

Uso:
    contents = await validate_upload(
        file,
        allowed_mimes={"image/jpeg", "image/png", "image/webp"},
        max_bytes=5 * 1024 * 1024,
    )
    # contents é bytes — pode ser escrito direto, sem `await file.read()` de
    # novo. file.seek(0) foi feito pra outros consumidores conseguirem ler.
"""
from typing import Iterable

import magic
from fastapi import HTTPException, UploadFile, status


async def validate_upload(
    file: UploadFile,
    allowed_mimes: Iterable[str],
    max_bytes: int,
) -> tuple[bytes, str]:
    """Lê o arquivo, valida tamanho e magic bytes contra `allowed_mimes`.

    Retorna `(bytes, detected_mime)`. O MIME detectado é útil pra decidir a
    extensão do arquivo salvo — devolver `.jpg` mesmo que o cliente declare
    `image/png` no header seria errado. O caller usa o MIME confiável.

    Faz rewind do file descriptor pra outros consumidores poderem ler.

    Raises:
        413 — arquivo excede max_bytes.
        400 — magic bytes não batem com allowed_mimes.
    """
    contents = await file.read()
    if len(contents) > max_bytes:
        # 413 Payload Too Large é semanticamente correto, mesmo que o cliente
        # tenha "vencido" o limite. Cliente deve devolver mensagem clara.
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Arquivo muito grande. Limite: {max_bytes // (1024 * 1024)} MB.",
        )

    # 2048 bytes do início são suficientes pra libmagic identificar qualquer
    # formato. Ler o arquivo inteiro pra magic é desperdício.
    detected_mime = magic.from_buffer(contents[:2048], mime=True)
    if detected_mime not in set(allowed_mimes):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tipo de arquivo não permitido.",
        )

    # Rewind pra próximos consumidores (ex: contract_import_ai recebe `data`
    # mas alguém poderia querer ler file de novo no futuro).
    await file.seek(0)
    return contents, detected_mime
