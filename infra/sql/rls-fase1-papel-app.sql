-- RLS fase 1: papel de aplicação sem superuser (docs/plano-rls.md).
--
-- Rodar COMO DONO do schema (dev: bazarof; produção: bizcore), conectado ao banco da app:
--   psql -U <dono> -d <banco> -v app_password='<senha>' -f infra/sql/rls-fase1-papel-app.sql
--
-- Idempotente. Não ativa policy nenhuma: só cria o papel e dá o mínimo para o app rodar.
-- O app usa DATABASE_URL com este papel; MIGRATION_DATABASE_URL segue com o dono (startup/DDL).

SELECT format('CREATE ROLE bazarof_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE PASSWORD %L', :'app_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bazarof_app') \gexec

-- Reaplica a senha e garante os atributos mesmo se o papel já existia.
SELECT format('ALTER ROLE bazarof_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE PASSWORD %L', :'app_password') \gexec

-- Bancos antigos (ex.: produção) têm CONNECT revogado de PUBLIC: sem isto o papel não conecta.
SELECT format('GRANT CONNECT ON DATABASE %I TO bazarof_app', current_database()) \gexec
-- ...e alguns têm CREATE aberto a PUBLIC no schema public: o app não deve criar tabelas.
-- O dono (que roda as migrações) mantém o direito por ACL própria.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

GRANT USAGE ON SCHEMA public TO bazarof_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO bazarof_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO bazarof_app;

-- Tabelas/sequences que o startup do dono criar no futuro já nascem acessíveis ao app.
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO bazarof_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO bazarof_app;
