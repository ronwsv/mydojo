import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.types import Scope

from slowapi.errors import RateLimitExceeded

from app.core.config import settings
from app.core.error_alert import alert_server_error
from app.core.honeypot import HoneypotMiddleware
from app.core.middleware import (
    BodySizeLimitMiddleware,
    SecurityHeadersMiddleware,
    TenantMiddleware,
)
from app.core.rate_limit import limiter

logger = logging.getLogger(__name__)

UPLOADS_DIR = Path("/app/uploads")
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: cria tabelas se não existirem
    from app.database import create_db_and_tables
    create_db_and_tables()
    yield
    # Shutdown: nada por enquanto


# Em produção fecha o swagger/redoc/openapi pra não vazar schema da API.
# Dev/staging mantém aberto pra facilitar debug e integração.
_is_prod = settings.ENVIRONMENT == "production"

app = FastAPI(
    title="MyDojo API",
    description="Plataforma SaaS para escolas de artes marciais",
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None if _is_prod else "/docs",
    redoc_url=None if _is_prod else "/redoc",
    openapi_url=None if _is_prod else "/openapi.json",
)

# Rate limit — slowapi precisa que o limiter esteja em app.state pro decorador
# @limiter.limit funcionar nos endpoints. Handler de RateLimitExceeded definido
# abaixo (depois de _cors_headers) pra devolver 429 com CORS preservado.
app.state.limiter = limiter

# SlowAPIMiddleware aplica os default_limits do limiter (em rate_limit.py)
# em TODOS os endpoints, mesmo os sem @limiter.limit explícito. Defesa contra
# DoS / exfiltração em massa. Adicionado ANTES do TenantMiddleware (mais
# innermost) pra que o 429 não gaste resolução de tenant primeiro.
from slowapi.middleware import SlowAPIMiddleware  # noqa: E402
app.add_middleware(SlowAPIMiddleware)

# Multi-tenant middleware (innermost — executa depois do CORS)
app.add_middleware(TenantMiddleware)

# Body size limit — rejeita payloads gigantes (1 MB JSON / 10 MB multipart)
# antes de qualquer parsing. Defesa contra DoS por payload e starving da
# memória do worker. Vem ANTES do TenantMiddleware no innermost (último add
# vira mais externo): assim 413 não gasta resolução de tenant primeiro.
app.add_middleware(BodySizeLimitMiddleware)

# Honeypot — intercepta probes (/wp-admin, /.env, ...) antes de TenantMiddleware
# perder tempo resolvendo subdomínio. Adicionado ANTES do SecurityHeaders/CORS
# pra ficar próximo do innermost — não precisa estar acima do CORS (a 404 não
# vaza nada que precise de header customizado além do que o CORS já injeta).
app.add_middleware(HoneypotMiddleware)

# Security headers — entre TenantMiddleware (inner) e CORS (outer). FastAPI
# empilha LIFO, então o último `add_middleware` vira o mais externo. Manter
# CORS por último garante que preflight OPTIONS continue respondido sem
# atravessar tenant/security; e ao mesmo tempo as respostas normais saem com
# headers injetados.
app.add_middleware(SecurityHeadersMiddleware)

# CORS (outermost — intercepta primeiro, responde ao preflight sem passar pelo tenant)
_origins = settings.ALLOWED_ORIGINS
_wildcard = "*" in _origins

# Fail-fast em produção: wildcard CORS + credentials é inseguro (qualquer site
# pode fazer request autenticada). Aqui o código desliga credentials se houver
# wildcard, mas com isso quebra silenciosamente login da SPA. Melhor recusar
# subir e forçar o operador a ajustar ALLOWED_ORIGINS. Defesa preventiva
# contra `ALLOWED_ORIGINS=["*"]` em .env de prod (caso "vou testar mais tarde"
# que vira permanente).
if _is_prod and _wildcard:
    raise RuntimeError(
        "ALLOWED_ORIGINS contém '*' em produção. CORS wildcard quebra cookies "
        "de autenticação e expõe a API a qualquer site. Liste explicitamente "
        "os domínios permitidos (ex: [\"https://mydojo.com.br\"])."
    )

_cors_origins = ["*"] if _wildcard else _origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=not _wildcard,
    allow_methods=["*"],
    allow_headers=["*"],
    # Sem isto o JS do frontend não enxerga o Content-Disposition (o navegador
    # esconde headers de resposta cross-origin que não estejam nesta lista), e
    # os downloads de PDF salvam com nome genérico em vez do nome real do
    # contrato. Frontend e API estão em subdomínios diferentes, então toda
    # resposta aqui é cross-origin.
    expose_headers=["Content-Disposition"],
)


def _cors_headers(request: Request) -> dict:
    """Retorna headers CORS para respostas de erro geradas fora do CORSMiddleware."""
    origin = request.headers.get("origin", "")
    if _wildcard:
        return {"Access-Control-Allow-Origin": "*"}
    if origin in _cors_origins:
        return {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Credentials": "true",
            "Vary": "Origin",
        }
    return {}


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    headers = {**(_cors_headers(request)), **(exc.headers or {})}
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=headers,
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    # 500 sem stack no log é falha invisível: ninguém sabe nem qual rota
    # quebrou (o stdout do uvicorn não agrega método/rota ao erro). Loga só o
    # componente path, sem query string, pra não gravar token de webhook.
    # O error_id vai no log E na resposta: o usuário informa o código no
    # suporte e achamos a stack exata com `grep <código>` nos logs do container.
    error_id = uuid.uuid4().hex[:8]
    logger.exception("Erro não tratado [%s] em %s %s", error_id, request.method, request.url.path)
    alert_server_error(error_id, request.method, request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Erro interno do servidor.", "error_id": error_id},
        headers={**_cors_headers(request), "X-Error-Id": error_id},
    )


@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    # Mensagem genérica em pt-BR. Detalhes do limite ficam nos headers
    # `Retry-After` / `X-RateLimit-*` que o slowapi popula via Limiter
    # (headers_enabled=True em rate_limit.py).
    headers = _cors_headers(request)
    return JSONResponse(
        status_code=429,
        content={"detail": "Muitas tentativas. Aguarde alguns minutos e tente novamente."},
        headers=headers,
    )

# Rotas v1
from app.api.v1.router import api_router
app.include_router(api_router, prefix="/api/v1")

# Artigos do site (HTML pronto em /artigos/ e /sitemap.xml) — fora do /api
# porque são páginas públicas servidas no domínio próprio da escola.
from app.api.public_site_pages import router as public_site_pages_router
app.include_router(public_site_pages_router)

# Arquivos estáticos (uploads de imagem)
# Bloqueia acesso direto a /uploads/contracts/* e /uploads/certificates/* — PDFs
# sensíveis com caminho previsível ({tenant_id}/{id}.pdf). Contratos passam pelo
# endpoint autenticado GET /contracts/{id}/download; certificados por
# GET /certificates/{id}/download ou pelo link público com share_token
# (GET /certificates/public/{share_token}/download). Avatars/fotos públicas
# (/uploads/*.jpg, *.png) continuam servidos diretamente — UUIDs como ofuscação
# são aceitáveis pra conteúdo que aparece em /site público.
_PRIVATE_UPLOAD_DIRS = ("contracts", "certificates")


class _ProtectedUploads(StaticFiles):
    async def __call__(self, scope: Scope, receive, send) -> None:
        # Em Mount, scope["path"] vem com TUDO antes do mount point ainda nele.
        # Ex: GET /uploads/contracts/2/foo.pdf → scope["path"] = "/contracts/2/foo.pdf"
        # MAS dependendo da versão do Starlette pode vir como "/uploads/contracts/2/foo.pdf".
        # Testamos os 2 jeitos pra ser robusto.
        raw_path = scope.get("path", "")
        if any(f"/{d}/" in raw_path or raw_path.endswith(f"/{d}") for d in _PRIVATE_UPLOAD_DIRS):
            response = JSONResponse(status_code=404, content={"detail": "Not Found"})
            await response(scope, receive, send)
            return
        await super().__call__(scope, receive, send)


app.mount("/uploads", _ProtectedUploads(directory=str(UPLOADS_DIR)), name="uploads")


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok", "app": settings.APP_NAME}
