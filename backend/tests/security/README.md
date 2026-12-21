# Testes de segurança

Suite focada em **regressão de segurança** — cada teste valida um item
específico do `/var/www/vulnerabilidades.md`. Quando um fix for revertido
acidentalmente em refatoração futura, esses testes quebram primeiro.

## Como rodar

Todos:
```bash
docker exec bizcore_backend python -m unittest discover tests.security -v
```

Por categoria:
```bash
docker exec bizcore_backend python -m unittest tests.security.test_input_validation -v
docker exec bizcore_backend python -m unittest tests.security.test_access_control -v
docker exec bizcore_backend python -m unittest tests.security.test_authentication -v
docker exec bizcore_backend python -m unittest tests.security.test_business_rules -v
```

## Cobertura

| Arquivo | Categoria do manual | Testes |
|---|---|---|
| `test_input_validation.py` | XSS, SQLi, payload gigante, URL allowlist, body size | 11 |
| `test_access_control.py` | Sem auth, cross-tenant, IDOR, role escalation | 10 |
| `test_authentication.py` | Token forge/expired/wrong-type, enumeration, password length | 8 |
| `test_business_rules.py` | LGPD anonymize guards, OWNER único, export leak | 7 |

## Decisões

- **SQLite in-memory por teste**: isolamento total. `StaticPool` pra
  manter uma conexão única (sqlite `:memory:` é por-conexão).
- **Sem Redis/Celery**: testes são unidade do contrato API. Rate limiter
  é resetado entre asserts via `limiter.reset()`.
- **TenantMiddleware**: o engine sqlite substitui `app.database.engine`
  globalmente (monkeypatch no `make_engine`) — o middleware abre Session
  direto do módulo, sem injection.
- **Sem auth real**: tokens são forjados via `create_access_token` /
  `create_student_access_token` direto. Em prod isso seria perigoso;
  aqui é o que permite testar deps de auth isoladas.
