import os

# A suíte não pode depender de DNS real (CI sem rede, domínios fictícios como
# nova.com/escola-teste.com). Precisa vir antes de qualquer import de
# app.core.config. Os testes da camada DNS ligam a flag e mockam o resolvedor
# (tests/test_email_validation.py).
os.environ.setdefault("EMAIL_DNS_CHECK_ENABLED", "false")
