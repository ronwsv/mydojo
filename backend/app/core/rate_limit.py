"""
Rate limit baseado em slowapi + Redis.

Por IP — credential stuffing tenta vários usuários do mesmo host, não vale
limitar por user (já que o usuário ainda nem está autenticado nos paths que
mais precisam de proteção: login, register, forgot-password).

Storage Redis compartilhado entre workers Uvicorn. Sem isso, dois processos
contariam separadamente e o limite efetivo dobrava.

`get_remote_address` lê `request.client.host`. Em produção atrás de proxy
(Caddy), Uvicorn precisa ser iniciado com `--proxy-headers
--forwarded-allow-ips='*'` para que o IP real venha de X-Forwarded-For. Sem
isso, todos os requests aparecem como vindos do IP do Caddy — limite global,
não por cliente. Documentado em PRODUCTION_CUTOVER.md.
"""
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import settings

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=settings.REDIS_URL,
    # Defaults globais como rede de contenção contra DoS / exfiltração em massa.
    # Aplicado em TODOS os endpoints (inclusive os sem @limiter.limit explícito).
    # Endpoints com decorador específico (login: 5/min, signup: 3/hora) substituem
    # estes defaults — slowapi aplica o MENOR limite quando há sobreposição.
    #
    # Numbers escolhidos para tolerar uso normal do SPA (5-10 calls em dashboard
    # ao carregar) sem atrapalhar, mas bloquear scraping/scanning:
    #   - 300/min = 5 req/s sustentado → painel carrega 10x antes de bloquear
    #   - 5000/h  = ~83/min sustentado → uso intenso de dia inteiro cabe
    # Atacante scriptado tentando paginar lista de students pulando skip vai
    # bater no teto em <1min.
    default_limits=["5000/hour", "300/minute"],
    # headers_enabled=False: o slowapi tenta injetar `X-RateLimit-*` em TODAS
    # as respostas, mas pra isso exige que o endpoint declare `response:
    # Response` OU retorne um starlette.Response — não funciona com Pydantic
    # response_model (que é como 95% dos endpoints declaram). Mantemos o rate
    # limit funcional sem expor contagem ao cliente; o handler de 429 (em
    # main.py) ainda devolve mensagem clara.
    headers_enabled=False,
)
