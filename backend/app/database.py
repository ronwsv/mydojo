from sqlalchemy import text
from sqlmodel import SQLModel, Session, create_engine

from app.core.config import settings
from app.core import rls  # noqa: F401  (registra o evento after_begin)

engine = create_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    pool_pre_ping=True,
)

# Startup (create_all/ALTER/enums) precisa de DDL: usa o dono do schema se configurado.
# Em runtime o app usa `engine`, que pode ser um papel sem superuser (docs/plano-rls.md).
migration_engine = (create_engine(settings.MIGRATION_DATABASE_URL, pool_pre_ping=True)
                    if settings.MIGRATION_DATABASE_URL else engine)

# Migrações incrementais: colunas adicionadas após create_all inicial.
# Cada entrada é (tabela, coluna, definição SQL). Idempotentes via IF NOT EXISTS.
_ADD_COLUMNS = [
    # Fluxo de caixa projetado: despesas existentes são realizadas (DEFAULT 'paid').
    # Senha definida por outra pessoa (criação/reset pelo dono): troca no primeiro acesso.
    ("users",    "must_change_password", "BOOLEAN NOT NULL DEFAULT FALSE"),
    ("expenses", "status",       "VARCHAR NOT NULL DEFAULT 'paid'"),
    ("expenses", "paid_at",      "TIMESTAMP"),
    ("expenses", "recurring_id", "INTEGER REFERENCES recurring_expenses(id)"),
    ("contracts", "docuseal_template_id", "INTEGER"),
    ("password_reset_tokens", "attempts", "INTEGER NOT NULL DEFAULT 0"),
    ("tenants", "onboarding_steps", "TEXT"),
    # Graduação fatia 2: requisitos qualitativos (JSON TEXT) na escada já existente.
    ("graduation_ranks", "requirements", "TEXT"),
    # Cancelamento/arquivamento (feature: encerrar vínculo do aluno) — todos opcionais.
    ("invoices",  "cancelled_at",            "TIMESTAMP"),
    ("invoices",  "cancel_reason_category",  "VARCHAR(40)"),
    ("invoices",  "cancel_reason",           "TEXT"),
    ("invoices",  "asaas_cancel_attempts",   "INTEGER NOT NULL DEFAULT 0"),
    ("invoices",  "asaas_last_error",        "TEXT"),
    ("contracts", "cancelled_at",            "TIMESTAMP"),
    ("contracts", "cancel_reason_category",  "VARCHAR(40)"),
    ("contracts", "cancel_reason",           "TEXT"),
    ("students",  "archived_at",             "TIMESTAMP"),
    ("students",  "archive_reason_category", "VARCHAR(40)"),
    ("students",  "archive_reason",          "TEXT"),
    # Cobrança recorrente da plataforma → escola (dia de vencimento mensal escolhido pelo cliente).
    ("tenants",   "billing_day",             "INTEGER"),
    # Isenção da cobrança recorrente (escola-modelo do sócio, parcerias).
    ("tenants",   "billing_exempt",          "BOOLEAN NOT NULL DEFAULT FALSE"),
    # Link Facebook no site vitrine (opcional, mesmo padrão de instagram_url e linkedin_url).
    ("site_contents", "facebook_url",         "VARCHAR"),
    # Artigos (/artigos/): URL pública do site próprio da escola. Vazio = desligado.
    ("site_contents", "public_site_url",      "VARCHAR"),
    # Anexos de imagem (prints) em tickets de suporte — JSON serializado de lista de URLs.
    ("support_tickets", "image_urls",         "TEXT"),
    # Importação de contratos externos — campos só preenchidos quando source='imported'.
    # `source` ganha NOT NULL DEFAULT 'internal' pra preservar semântica dos contratos
    # existentes; um filtro `source=imported` em /contracts/ vai mostrar só os novos.
    ("contracts", "source",                          "VARCHAR(20) NOT NULL DEFAULT 'internal'"),
    ("contracts", "imported_at",                     "TIMESTAMP"),
    ("contracts", "imported_file_path",              "TEXT"),
    ("contracts", "imported_file_original_name",     "TEXT"),
    ("contracts", "external_contractor_name",        "TEXT"),
    ("contracts", "external_contractee_name",        "TEXT"),
    ("contracts", "external_total_value",            "DOUBLE PRECISION"),
    # MFA TOTP do super-admin (fase 2 de hardening). Opt-in: campos nulos =
    # MFA desativado, login segue só com e-mail + senha (fast path).
    ("users",     "totp_secret",                     "VARCHAR(64)"),
    ("users",     "totp_pending_secret",             "VARCHAR(64)"),
    ("users",     "totp_pending_expires_at",         "TIMESTAMP"),
    ("users",     "totp_enabled",                    "BOOLEAN NOT NULL DEFAULT FALSE"),
    ("users",     "totp_enabled_at",                 "TIMESTAMP"),
    # Anti-replay: timestamp em segundos do último code aceito. Code com
    # ts == totp_last_used_ts é rejeitado (mesmo válido na janela).
    ("users",     "totp_last_used_ts",               "INTEGER"),
    # Horário de funcionamento da escola — JSON array de {weekday, open, close}.
    ("tenants",   "business_hours",                 "TEXT"),
    # Política de cobrança por fatura (snapshot). Defaults vêm de Student.default_*
    # quando a fatura é criada — ver create_invoice_with_dedup. Permite override
    # por fatura no modal Nova cobrança e blinda histórico contra mudança de
    # política no aluno.
    ("invoices",  "discount_rate",                   "DOUBLE PRECISION"),
    ("invoices",  "discount_days",                   "INTEGER"),
    ("invoices",  "fine_rate",                       "DOUBLE PRECISION"),
    ("invoices",  "interest_rate",                   "DOUBLE PRECISION"),
    # Valor BRUTO cobrado ao cliente (Asaas: campo `value` do webhook).
    # paid_amount = LÍQUIDO recebido (Asaas: `netValue`, com taxa descontada).
    # Diferença = custo do gateway. Útil pra reconciliação contábil.
    ("invoices",  "gross_amount",                    "DOUBLE PRECISION"),
    # Aulas em grupo/dupla: N lessons no mesmo slot/professor compartilham
    # este ID. check_conflicts() ignora colisões entre aulas do mesmo group_id
    # — permite agendar 4 alunos na mesma sala/horário. Null = aula individual.
    ("lessons",   "group_id",                        "INTEGER"),
    # Reenfileiramento de WhatsApp que falhou por timeout do WAHA. Conta as
    # tentativas de reenvio já feitas pela task retry_failed_whatsapp (teto=6).
    ("notification_logs", "retry_count",              "INTEGER NOT NULL DEFAULT 0"),
    # Token público para download de certificado sem autenticação (links de WhatsApp/email).
    ("certificates", "share_token",                   "VARCHAR(32) UNIQUE"),
    # Contrato completo (novo modelo E2L): campos de identificação/termos que o
    # PDF passa a exibir. RG é identidade do aluno (ao lado de cpf); professor,
    # plataforma, dia e horário são snapshot dos termos no contrato.
    ("students",  "rg",              "VARCHAR(20)"),
    ("contracts", "teacher_name",    "TEXT"),
    # 80 = TEXT_SHORT_MAX do schema; ex.: "Terça-feira e quinta-feira" (VIP 2x).
    ("contracts", "class_platform",  "VARCHAR(80)"),
    ("contracts", "class_weekday",   "VARCHAR(80)"),
    ("contracts", "class_time",      "VARCHAR(80)"),
    # PDF assinado baixado do DocuSeal pós-assinatura. Separado de pdf_path
    # (que é a via em branco enviada pra assinar) pra preservar os dois.
    ("contracts", "signed_pdf_path", "TEXT"),
]

# Tabelas adicionadas após o create_all inicial — criadas via SQL direto para evitar
# conflitos com SQLModel em bancos com dados existentes.
_ADD_TABLES = [
    """
    CREATE TABLE IF NOT EXISTS student_materials (
        id          SERIAL PRIMARY KEY,
        tenant_id   INTEGER NOT NULL REFERENCES tenants(id),
        student_id  INTEGER NOT NULL REFERENCES students(id),
        created_by  INTEGER NOT NULL REFERENCES users(id),
        title       TEXT NOT NULL,
        url         TEXT NOT NULL,
        description TEXT,
        created_at  TIMESTAMP NOT NULL DEFAULT NOW()
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_student_materials_tenant ON student_materials(tenant_id)",
    "CREATE INDEX IF NOT EXISTS ix_student_materials_student ON student_materials(student_id)",
    """
    CREATE TABLE IF NOT EXISTS accountant_tenant_access (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        accountant_id   INTEGER NOT NULL REFERENCES platform_accountants(id),
        tenant_id       INTEGER NOT NULL REFERENCES tenants(id),
        is_active       INTEGER NOT NULL DEFAULT 1,
        granted_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        revoked_at      DATETIME
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_ata_accountant ON accountant_tenant_access(accountant_id)",
    "CREATE INDEX IF NOT EXISTS ix_ata_tenant ON accountant_tenant_access(tenant_id)",
    """
    CREATE TABLE IF NOT EXISTS password_reset_tokens (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER NOT NULL REFERENCES users(id),
        code_hash   TEXT NOT NULL,
        expires_at  DATETIME NOT NULL,
        used_at     DATETIME,
        attempts    INTEGER NOT NULL DEFAULT 0,
        created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_prt_user ON password_reset_tokens(user_id)",
    # Blacklist de JWT persistente — defesa em profundidade. Redis era o único
    # store (fail-open quando indisponível, perde no restart sem AOF).
    # Postgres como fonte de verdade auditável + Redis como cache O(1).
    # jti único, expires_at pra limpeza periódica.
    """
    CREATE TABLE IF NOT EXISTS token_blacklist (
        jti         VARCHAR(64) PRIMARY KEY,
        expires_at  TIMESTAMP NOT NULL,
        revoked_at  TIMESTAMP NOT NULL DEFAULT NOW(),
        reason      VARCHAR(40)
    )
    """,
    # Lookup quente por expires_at pra limpeza:
    #   DELETE FROM token_blacklist WHERE expires_at < NOW()
    "CREATE INDEX IF NOT EXISTS ix_token_blacklist_expires ON token_blacklist(expires_at)",
    # Anti-duplicate enroll race: 2 cliques rápidos em /students/enroll antes
    # criavam 2 Students com mesmo email no mesmo tenant. UNIQUE parcial mata
    # essa race (só impacta is_active=true — alunos arquivados podem ter email
    # repetido sem colidir). Aplicação trata IntegrityError devolvendo 409.
    """
    CREATE UNIQUE INDEX IF NOT EXISTS uq_student_tenant_email_active
    ON students (tenant_id, email)
    WHERE is_active = true AND email IS NOT NULL
    """,
    # Tenant.billing_exempt indexado: filtragem freqüente em workers (
    # generate_platform_invoices, expire_trials) sobre cardinalidade alta.
    # SQLModel Field(index=True) só cria índice no CREATE TABLE — em bases
    # existentes precisa criar explicitamente aqui.
    "CREATE INDEX IF NOT EXISTS ix_tenants_billing_exempt ON tenants(billing_exempt)",
    # Backup codes do MFA do super-admin (fase 2). Tabela separada (vs JSON
    # numa coluna de users) por 3 motivos: audit trail nativo (used_at), race
    # condition trivial via UPDATE ... WHERE used_at IS NULL, e regenerate =
    # DELETE + INSERT atômico.
    """
    CREATE TABLE IF NOT EXISTS superadmin_backup_codes (
        id          SERIAL PRIMARY KEY,
        user_id     INTEGER NOT NULL REFERENCES users(id),
        code_hash   TEXT NOT NULL,
        used_at     TIMESTAMP,
        created_at  TIMESTAMP NOT NULL DEFAULT NOW()
    )
    """,
    # Índice parcial em códigos não usados — única lookup quente. Reduz
    # tamanho do índice já que codes usados são minoria por design (10 ao
    # todo) e o consume só precisa achar entre os não-usados.
    "CREATE INDEX IF NOT EXISTS ix_sabc_user_unused ON superadmin_backup_codes(user_id) WHERE used_at IS NULL",
    # Backup codes do MFA de staff (OWNER/ADMIN/TEACHER/ACCOUNTANT) — tabela
    # paralela a superadmin_backup_codes. Separação por simplicidade: regenerate
    # invalida todos do mesmo usuário sem precisar filtrar role.
    """
    CREATE TABLE IF NOT EXISTS staff_backup_codes (
        id          SERIAL PRIMARY KEY,
        user_id     INTEGER NOT NULL REFERENCES users(id),
        code_hash   TEXT NOT NULL,
        used_at     TIMESTAMP,
        created_at  TIMESTAMP NOT NULL DEFAULT NOW()
    )
    """,
    # Índice parcial em códigos não usados (mesma estratégia do superadmin).
    "CREATE INDEX IF NOT EXISTS ix_sfbc_user_unused ON staff_backup_codes(user_id) WHERE used_at IS NULL",
    # Aulas em grupo/dupla — busca por group_id no check_conflicts e ao
    # cancelar/listar membros do grupo. Parcial porque a maioria das aulas
    # é individual (group_id IS NULL).
    "CREATE INDEX IF NOT EXISTS ix_lessons_group_id ON lessons(group_id) WHERE group_id IS NOT NULL",
    # Certificados de conclusão emitidos pela escola para alunos.
    """
    CREATE TABLE IF NOT EXISTS certificates (
        id           SERIAL PRIMARY KEY,
        tenant_id    INTEGER NOT NULL REFERENCES tenants(id),
        student_id   INTEGER NOT NULL REFERENCES students(id),
        created_by   INTEGER NOT NULL REFERENCES users(id),
        student_name TEXT NOT NULL,
        course_name  TEXT NOT NULL,
        belt         TEXT NOT NULL,
        issued_by    TEXT NOT NULL,
        course_start DATE NOT NULL,
        course_end   DATE NOT NULL,
        issued_at    DATE NOT NULL,
        created_at   TIMESTAMP NOT NULL DEFAULT NOW()
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_certificates_tenant ON certificates(tenant_id)",
    "CREATE INDEX IF NOT EXISTS ix_certificates_student ON certificates(student_id)",
    # Turmas coletivas + chamada (frequência esportiva). modality como TEXT (valor do
    # enum Modality), igual a certificates.belt — sem depender do tipo enum do Postgres.
    """
    CREATE TABLE IF NOT EXISTS group_classes (
        id          SERIAL PRIMARY KEY,
        tenant_id   INTEGER NOT NULL REFERENCES tenants(id),
        name        TEXT NOT NULL,
        modality    TEXT NOT NULL,
        teacher_id  INTEGER REFERENCES users(id),
        weekday     INTEGER,
        start_time  TIME,
        is_active   BOOLEAN NOT NULL DEFAULT TRUE,
        created_at  TIMESTAMP NOT NULL DEFAULT NOW(),
        updated_at  TIMESTAMP NOT NULL DEFAULT NOW()
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_group_classes_tenant ON group_classes(tenant_id)",
    "CREATE INDEX IF NOT EXISTS ix_group_classes_teacher ON group_classes(teacher_id)",
    "CREATE INDEX IF NOT EXISTS ix_group_classes_active ON group_classes(is_active)",
    """
    CREATE TABLE IF NOT EXISTS class_enrollments (
        id          SERIAL PRIMARY KEY,
        tenant_id   INTEGER NOT NULL REFERENCES tenants(id),
        class_id    INTEGER NOT NULL REFERENCES group_classes(id),
        student_id  INTEGER NOT NULL REFERENCES students(id),
        created_at  TIMESTAMP NOT NULL DEFAULT NOW()
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_class_enrollments_tenant ON class_enrollments(tenant_id)",
    "CREATE INDEX IF NOT EXISTS ix_class_enrollments_class ON class_enrollments(class_id)",
    "CREATE INDEX IF NOT EXISTS ix_class_enrollments_student ON class_enrollments(student_id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_enrollment_class_student ON class_enrollments(class_id, student_id)",
    """
    CREATE TABLE IF NOT EXISTS attendances (
        id          SERIAL PRIMARY KEY,
        tenant_id   INTEGER NOT NULL REFERENCES tenants(id),
        class_id    INTEGER NOT NULL REFERENCES group_classes(id),
        student_id  INTEGER NOT NULL REFERENCES students(id),
        class_date  DATE NOT NULL,
        present     BOOLEAN NOT NULL DEFAULT TRUE,
        recorded_by INTEGER NOT NULL REFERENCES users(id),
        created_at  TIMESTAMP NOT NULL DEFAULT NOW(),
        updated_at  TIMESTAMP NOT NULL DEFAULT NOW()
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_attendances_tenant ON attendances(tenant_id)",
    "CREATE INDEX IF NOT EXISTS ix_attendances_class ON attendances(class_id)",
    "CREATE INDEX IF NOT EXISTS ix_attendances_student ON attendances(student_id)",
    "CREATE INDEX IF NOT EXISTS ix_attendances_date ON attendances(class_date)",
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_attendance_class_student_date ON attendances(class_id, student_id, class_date)",
    # Graduação: escada configurável por (escola, modalidade) + histórico de promoções.
    # modality como TEXT (valor do enum Modality), igual a group_classes/certificates.
    """
    CREATE TABLE IF NOT EXISTS graduation_ranks (
        id           SERIAL PRIMARY KEY,
        tenant_id    INTEGER NOT NULL REFERENCES tenants(id),
        modality     TEXT NOT NULL,
        name         TEXT NOT NULL,
        "order"      INTEGER NOT NULL,
        max_degrees  INTEGER NOT NULL DEFAULT 0,
        min_classes  INTEGER,
        min_months   INTEGER,
        is_active    BOOLEAN NOT NULL DEFAULT TRUE,
        created_at   TIMESTAMP NOT NULL DEFAULT NOW(),
        updated_at   TIMESTAMP NOT NULL DEFAULT NOW()
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_graduation_ranks_tenant ON graduation_ranks(tenant_id)",
    'CREATE UNIQUE INDEX IF NOT EXISTS uq_rank_tenant_modality_order ON graduation_ranks(tenant_id, modality, "order")',
    """
    CREATE TABLE IF NOT EXISTS graduations (
        id           SERIAL PRIMARY KEY,
        tenant_id    INTEGER NOT NULL REFERENCES tenants(id),
        student_id   INTEGER NOT NULL REFERENCES students(id),
        modality     TEXT NOT NULL,
        rank_name    TEXT NOT NULL,
        rank_order   INTEGER NOT NULL,
        degree       INTEGER NOT NULL DEFAULT 0,
        graduated_on DATE NOT NULL,
        approved_by  INTEGER NOT NULL REFERENCES users(id),
        notes        TEXT,
        created_at   TIMESTAMP NOT NULL DEFAULT NOW()
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_graduations_tenant ON graduations(tenant_id)",
    "CREATE INDEX IF NOT EXISTS ix_graduations_student ON graduations(student_id)",
    """
    CREATE TABLE IF NOT EXISTS graduation_requirement_checks (
        id          SERIAL PRIMARY KEY,
        tenant_id   INTEGER NOT NULL REFERENCES tenants(id),
        student_id  INTEGER NOT NULL REFERENCES students(id),
        rank_id     INTEGER NOT NULL REFERENCES graduation_ranks(id),
        label       TEXT NOT NULL,
        checked_by  INTEGER NOT NULL REFERENCES users(id),
        checked_at  TIMESTAMP NOT NULL DEFAULT NOW()
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_reqcheck_tenant ON graduation_requirement_checks(tenant_id)",
    "CREATE INDEX IF NOT EXISTS ix_reqcheck_student ON graduation_requirement_checks(student_id)",
    'CREATE UNIQUE INDEX IF NOT EXISTS uq_reqcheck_student_rank_label ON graduation_requirement_checks(tenant_id, student_id, rank_id, label)',
]


def create_db_and_tables() -> None:
    """Cria todas as tabelas no banco (usado no startup da aplicação)."""
    from app.models import tenant, user, student, financial, site, schedule, notification, contract, platform, support, certificate, group_class, graduation  # noqa: F401
    SQLModel.metadata.create_all(migration_engine)

    with migration_engine.connect() as conn:
        for table, column, col_def in _ADD_COLUMNS:
            try:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {col_def}"))
                conn.commit()
            except Exception:
                conn.rollback()

        for stmt in _ADD_TABLES:
            try:
                conn.execute(text(stmt))
                conn.commit()
            except Exception:
                conn.rollback()

        # Backfill: certificados criados antes da adição de share_token ficaram com NULL.
        # Gera um token único para cada um usando gen_random_uuid() do PostgreSQL.
        try:
            conn.execute(text("""
                UPDATE certificates
                SET share_token = replace(gen_random_uuid()::text, '-', '')
                WHERE share_token IS NULL
            """))
            conn.commit()
        except Exception:
            conn.rollback()

        # Migração: adiciona valores ao enum notificationtemplate
        _pg_add_enum_value(conn, "notificationtemplate", "CONTRACT_RENEWAL")
        _pg_add_enum_value(conn, "notificationtemplate", "TRIAL_EXPIRING")
        _pg_add_enum_value(conn, "notificationtemplate", "CONTRACT_SIGNATURE_REQUEST")
        # Notificações da plataforma → escola (PR feat/platform-school-notifications).
        _pg_add_enum_value(conn, "notificationtemplate", "PLATFORM_PAYMENT_FAILED")
        _pg_add_enum_value(conn, "notificationtemplate", "PLATFORM_WELCOME")
        # Comunicados/broadcast (escola→alunos e plataforma→escolas).
        _pg_add_enum_value(conn, "notificationtemplate", "ANNOUNCEMENT")
        _pg_add_enum_value(conn, "notificationtemplate", "PLATFORM_BROADCAST")

        # Migração: novo status para faturas aguardando confirmação de cancelamento no Asaas.
        # SQLAlchemy persiste enums pelo NOME do membro (uppercase), não pelo .value.
        # Os valores anteriores (PENDING, PAID, ...) confirmam o padrão neste schema.
        _pg_add_enum_value(conn, "invoicestatus", "PENDING_CANCEL")

        # Migração: "Em andamento" nos tickets de suporte existia no modelo e na
        # tela do admin, mas não no enum do banco (salvar dava erro de banco).
        _pg_add_enum_value(conn, "ticketstatus", "IN_PROGRESS")

        # Migração: nova forma de pagamento "Pró bono" (isenção/aula gratuita).
        # Não vai pro Asaas, nasce já como PAID com paid_amount=0.
        _pg_add_enum_value(conn, "billingtype", "PRO_BONO")

        # Migração: novas categorias de despesa (pró-labore e pagamento de professores).
        _pg_add_enum_value(conn, "expensecategory", "PRO_LABORE")
        _pg_add_enum_value(conn, "expensecategory", "TEACHER_PAYMENT")

        # Migração: tenant_notification_configs.tenant_id permite NULL (templates globais)
        # Remove FK e torna coluna nullable para que tenant_id IS NULL = template da plataforma.
        _pg_migrate_notification_global(conn)

        # Migração: dedup de mensalidade ignora canceladas. Antes o
        # UniqueConstraint(student_id, reference_month, invoice_type) bloqueava
        # recriar mensalidade de um mês cuja fatura anterior foi cancelada.
        # Troca por partial unique index excluindo CANCELLED, só para MONTHLY.
        _pg_migrate_invoice_dedup_ignore_cancelled(conn)


def _pg_add_enum_value(conn, enum_name: str, value: str) -> None:
    """Adiciona um valor a um tipo enum PostgreSQL se ainda não existir.

    Lookup case-insensitive previne adicionar variações (`PENDING` vs `pending`)
    do mesmo valor — o PostgreSQL distingue, mas semanticamente são duplicatas.

    Usa `ADD VALUE IF NOT EXISTS` (Postgres ≥ 12) como segunda camada de defesa
    contra race em startup paralelo (backend + Celery worker).
    """
    try:
        exists = conn.execute(text(
            "SELECT 1 FROM pg_enum e JOIN pg_type t ON e.enumtypid = t.oid "
            "WHERE t.typname = :enum AND LOWER(e.enumlabel) = LOWER(:val)"
        ), {"enum": enum_name, "val": value}).first()
        if not exists:
            conn.execute(text(f"ALTER TYPE {enum_name} ADD VALUE IF NOT EXISTS '{value}'"))
            conn.commit()
    except Exception as exc:
        # Loga em vez de engolir silenciosamente — facilita debug de permissões/DB.
        import logging as _logging
        _logging.getLogger(__name__).warning(
            "Falha em _pg_add_enum_value(%s, %s): %s", enum_name, value, exc,
        )
        conn.rollback()


def _pg_migrate_notification_global(conn) -> None:
    """Torna tenant_notification_configs.tenant_id nullable para templates globais."""
    try:
        # Verifica se a coluna ainda é NOT NULL
        row = conn.execute(text(
            "SELECT is_nullable FROM information_schema.columns "
            "WHERE table_name='tenant_notification_configs' AND column_name='tenant_id'"
        )).first()
        if row and row[0] == 'NO':
            # Descobre o nome real da FK (pode variar conforme a criação inicial)
            fk_row = conn.execute(text(
                "SELECT tc.constraint_name FROM information_schema.table_constraints tc "
                "JOIN information_schema.key_column_usage kcu "
                "  ON tc.constraint_name = kcu.constraint_name "
                "WHERE tc.table_name = 'tenant_notification_configs' "
                "  AND tc.constraint_type = 'FOREIGN KEY' "
                "  AND kcu.column_name = 'tenant_id' LIMIT 1"
            )).first()
            if fk_row:
                conn.execute(text(
                    f"ALTER TABLE tenant_notification_configs DROP CONSTRAINT {fk_row[0]}"
                ))
            # Torna coluna nullable
            conn.execute(text(
                "ALTER TABLE tenant_notification_configs ALTER COLUMN tenant_id DROP NOT NULL"
            ))
            conn.commit()
        # Cria índice único parcial para templates globais (idempotente)
        conn.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_notif_config_global_event "
            "ON tenant_notification_configs (event_type) "
            "WHERE tenant_id IS NULL"
        ))
        conn.commit()
    except Exception:
        conn.rollback()


def _pg_migrate_invoice_dedup_ignore_cancelled(conn) -> None:
    """Substitui o UniqueConstraint total por partial unique index que ignora
    canceladas.

    Antes: `UniqueConstraint(student_id, reference_month, invoice_type)` (do
    SQLModel) bloqueava o professor de criar uma nova mensalidade do mesmo mês
    quando a anterior foi cancelada — caso comum quando ele cancela por engano
    ou o aluno desiste e depois retorna.

    Depois: o partial unique index só conta linhas com status != CANCELLED.
    Múltiplas canceladas podem coexistir para o mesmo mês; só uma viva.
    Idempotente — roda em todo startup sem efeito colateral.
    """
    try:
        # Procura a constraint UNIQUE que cobre exatamente as 3 colunas
        # (student_id, reference_month, invoice_type) — independente da ordem.
        # `conkey` é array de attnum (int2[]); convertemos pra set ordenado de
        # nomes pra comparar sem depender da ordem em que o SQLAlchemy criou.
        row = conn.execute(text(
            "SELECT c.conname "
            "FROM pg_constraint c "
            "WHERE c.conrelid = 'invoices'::regclass "
            "  AND c.contype = 'u' "
            "  AND (SELECT string_agg(a.attname, ',' ORDER BY a.attname) "
            "       FROM pg_attribute a "
            "       WHERE a.attrelid = c.conrelid "
            "         AND a.attnum = ANY(c.conkey)) "
            "      = 'invoice_type,reference_month,student_id' "
            "LIMIT 1"
        )).first()
        if row:
            conn.execute(text(f"ALTER TABLE invoices DROP CONSTRAINT {row[0]}"))
        # Unicidade só para MENSALIDADE: um aluno pode ter várias cobranças
        # avulsas (MANUAL), aulas avulsas (SINGLE) ou pacotes no mesmo mês.
        # O índice antigo (uq_invoice_student_month_type_active) cobria todos
        # os tipos e estourava 500 na 2ª avulsa do mês (17/11/2026).
        conn.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_invoice_student_month_monthly_active "
            "ON invoices (student_id, reference_month) "
            "WHERE status != 'CANCELLED' AND invoice_type = 'MONTHLY'"
        ))
        conn.execute(text("DROP INDEX IF EXISTS uq_invoice_student_month_type_active"))
        conn.commit()
    except Exception as exc:
        conn.rollback()
        import logging as _logging
        _logging.getLogger(__name__).warning(
            "Falha em _pg_migrate_invoice_dedup_ignore_cancelled: %s", exc
        )


def system_session() -> Session:
    """Sessão com bypass de RLS: worker, scripts e caminhos que veem várias escolas."""
    return Session(engine, info={"rls_bypass": True})


def get_session():
    """Dependência FastAPI que fornece uma Session por request."""
    # Bypass por padrão (login, webhooks, site público, admin). Requisições de usuário
    # de escola são restringidas ao tenant em get_current_user / get_current_student.
    with system_session() as session:
        yield session
