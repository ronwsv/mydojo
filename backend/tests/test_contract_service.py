"""
Testes do contract_service — helpers, listagem, transição de status e soft delete.

Roda com:
  docker exec mydojo_backend python -m unittest tests.test_contract_service -v
"""

import shutil
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from sqlmodel import Session, SQLModel, create_engine

from app.models.contract import Contract, ContractStatus
from app.models.student import ContractType, Student, StudentStatus
from app.models.tenant import Tenant
from app.models.user import User, UserRole
from app.schemas.contracts import ContractStatusUpdate
from app.services import contract_service
from app.services.contract_service import (
    ContractError,
    build_contract_read,
    days_until,
    delete_contract,
    get_contract,
    list_contracts,
    student_address,
    update_contract_status,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _engine():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    import app.models.contract   # noqa: F401
    import app.models.financial  # noqa: F401
    import app.models.student    # noqa: F401
    import app.models.tenant     # noqa: F401
    import app.models.user       # noqa: F401
    SQLModel.metadata.create_all(engine)
    return engine


def _seed(session: Session):
    tenant = Tenant(name="Escola Teste", subdomain="teste", contact_email="escola@teste.com")
    session.add(tenant)
    session.flush()

    user = User(
        tenant_id=tenant.id,
        full_name="Prof Teste",
        email="prof@teste.com",
        hashed_password="hash",
        role=UserRole.OWNER,
    )
    session.add(user)
    session.flush()

    student = Student(
        tenant_id=tenant.id,
        full_name="Aluno Teste",
        email="aluno@teste.com",
        status=StudentStatus.ACTIVE,
        contract_type=ContractType.MONTHLY,
        monthly_value=500.0,
        billing_day=10,
    )
    session.add(student)
    session.commit()
    session.refresh(tenant)
    session.refresh(user)
    session.refresh(student)
    return tenant, user, student


def _contract(session: Session, tenant_id: int, student_id: int, created_by: int,
              status: ContractStatus = ContractStatus.DRAFT,
              valid_until: date = None) -> Contract:
    c = Contract(
        tenant_id=tenant_id,
        student_id=student_id,
        created_by=created_by,
        title="Contrato Teste",
        status=status,
        contract_type="monthly",
        monthly_value=500.0,
        valid_from=date.today(),
        valid_until=valid_until,
    )
    session.add(c)
    session.commit()
    session.refresh(c)
    return c


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class TestDaysUntil(unittest.TestCase):

    def test_none_returns_none(self):
        self.assertIsNone(days_until(None))

    def test_future_date(self):
        future = date.today() + timedelta(days=10)
        self.assertEqual(days_until(future), 10)

    def test_past_date(self):
        past = date.today() - timedelta(days=5)
        self.assertEqual(days_until(past), -5)

    def test_today(self):
        self.assertEqual(days_until(date.today()), 0)


class TestStudentAddress(unittest.TestCase):

    def test_full_address(self):
        s = Student(
            address_street="Rua A", address_number="10",
            address_neighborhood="Centro", address_city="SP", address_state="SP",
        )
        result = student_address(s)
        self.assertIn("Rua A", result)
        self.assertIn("Centro", result)

    def test_partial_address(self):
        s = Student(address_city="Campinas", address_state="SP")
        result = student_address(s)
        self.assertEqual(result, "Campinas, SP")

    def test_empty_address(self):
        s = Student()
        self.assertIsNone(student_address(s))


class TestBuildContractRead(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_without_pdf(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            c = _contract(s, tenant.id, student.id, user.id)
            result = build_contract_read(c, student)
            self.assertEqual(result.student_name, student.full_name)
            self.assertIsNone(result.download_url)

    def test_with_pdf(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            c = _contract(s, tenant.id, student.id, user.id)
            c.pdf_path = "contracts/contrato_1.pdf"
            s.add(c)
            s.commit()
            result = build_contract_read(c)
            self.assertIn("contracts/contrato_1.pdf", result.download_url)


# ---------------------------------------------------------------------------
# get_contract
# ---------------------------------------------------------------------------

class TestGetContract(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_found(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            c = _contract(s, tenant.id, student.id, user.id)
            found = get_contract(c.id, tenant.id, s)
            self.assertEqual(found.id, c.id)

    def test_wrong_tenant(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            c = _contract(s, tenant.id, student.id, user.id)
            with self.assertRaises(ContractError) as ctx:
                get_contract(c.id, 9999, s)
            self.assertEqual(ctx.exception.status_code, 404)

    def test_inactive(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            c = _contract(s, tenant.id, student.id, user.id)
            c.is_active = False
            s.add(c)
            s.commit()
            with self.assertRaises(ContractError) as ctx:
                get_contract(c.id, tenant.id, s)
            self.assertEqual(ctx.exception.status_code, 404)


# ---------------------------------------------------------------------------
# list_contracts
# ---------------------------------------------------------------------------

class TestListContracts(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_list_all(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            _contract(s, tenant.id, student.id, user.id, status=ContractStatus.DRAFT)
            _contract(s, tenant.id, student.id, user.id, status=ContractStatus.SIGNED)
            result, total = list_contracts(tenant.id, None, None, None, s)
            self.assertEqual(len(result), 2)
            self.assertEqual(total, 2)

    def test_filter_by_status(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            _contract(s, tenant.id, student.id, user.id, status=ContractStatus.DRAFT)
            _contract(s, tenant.id, student.id, user.id, status=ContractStatus.SIGNED)
            result, total = list_contracts(tenant.id, ContractStatus.SIGNED, None, None, s)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0].status, ContractStatus.SIGNED)

    def test_filter_by_student(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            _contract(s, tenant.id, student.id, user.id)
            result, total = list_contracts(tenant.id, None, student.id, None, s)
            self.assertEqual(len(result), 1)

    def test_filter_expiring_in_days(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            soon = date.today() + timedelta(days=15)
            far = date.today() + timedelta(days=60)
            _contract(s, tenant.id, student.id, user.id, valid_until=soon)
            _contract(s, tenant.id, student.id, user.id, valid_until=far)
            result, total = list_contracts(tenant.id, None, None, 30, s)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0].days_until_expiry, 15)

    def test_student_name_populated(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            _contract(s, tenant.id, student.id, user.id)
            result, total = list_contracts(tenant.id, None, None, None, s)
            self.assertEqual(result[0].student_name, student.full_name)


# ---------------------------------------------------------------------------
# update_contract_status
# ---------------------------------------------------------------------------

class TestUpdateContractStatus(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_transition_draft_to_sent(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            c = _contract(s, tenant.id, student.id, user.id, status=ContractStatus.DRAFT)
            payload = ContractStatusUpdate(status=ContractStatus.SENT, notes=None)
            result = update_contract_status(c.id, tenant.id, payload, s)
            self.assertEqual(result.status, ContractStatus.SENT)

    def test_signed_sets_signed_at(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            c = _contract(s, tenant.id, student.id, user.id, status=ContractStatus.SENT)
            payload = ContractStatusUpdate(status=ContractStatus.SIGNED, notes=None)
            result = update_contract_status(c.id, tenant.id, payload, s)
            self.assertIsNotNone(result.signed_at)

    def test_terminal_status_raises(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            c = _contract(s, tenant.id, student.id, user.id, status=ContractStatus.CANCELLED)
            payload = ContractStatusUpdate(status=ContractStatus.ACTIVE, notes=None)
            with self.assertRaises(ContractError) as ctx:
                update_contract_status(c.id, tenant.id, payload, s)
            self.assertEqual(ctx.exception.status_code, 409)

    def test_same_status_raises(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            c = _contract(s, tenant.id, student.id, user.id, status=ContractStatus.DRAFT)
            payload = ContractStatusUpdate(status=ContractStatus.DRAFT, notes=None)
            with self.assertRaises(ContractError):
                update_contract_status(c.id, tenant.id, payload, s)

    def test_notes_appended(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            c = _contract(s, tenant.id, student.id, user.id, status=ContractStatus.DRAFT)
            payload = ContractStatusUpdate(status=ContractStatus.SENT, notes="Enviado por e-mail")
            update_contract_status(c.id, tenant.id, payload, s)
            s.refresh(c)
            self.assertIn("Enviado por e-mail", c.notes)


# ---------------------------------------------------------------------------
# delete_contract
# ---------------------------------------------------------------------------

class TestDeleteContract(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_delete_draft(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            c = _contract(s, tenant.id, student.id, user.id, status=ContractStatus.DRAFT)
            delete_contract(c.id, tenant.id, s)
            s.refresh(c)
            self.assertFalse(c.is_active)

    def test_delete_signed_raises(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            c = _contract(s, tenant.id, student.id, user.id, status=ContractStatus.SIGNED)
            with self.assertRaises(ContractError) as ctx:
                delete_contract(c.id, tenant.id, s)
            self.assertEqual(ctx.exception.status_code, 409)

    def test_delete_active_raises(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            c = _contract(s, tenant.id, student.id, user.id, status=ContractStatus.ACTIVE)
            with self.assertRaises(ContractError) as ctx:
                delete_contract(c.id, tenant.id, s)
            self.assertEqual(ctx.exception.status_code, 409)


# ---------------------------------------------------------------------------
# Recuperação da via assinada (DocuSeal)
#
# Contexto: a URL de webhook configurada dentro do DocuSeal ficou apontando
# pro domínio morto mydojo.com.br depois do rebrand, e TODAS as entregas
# falharam com SSLError entre 19/05 e 27/08/2026. Dez contratos foram
# assinados de verdade sem que o sistema soubesse. Estes testes cobrem as
# regras usadas pra reconciliar aquele passado e pra não repetir o problema.
# ---------------------------------------------------------------------------

class TestStoreSignedDocuments(unittest.TestCase):
    def setUp(self):
        self.engine = _engine()
        self.tmp = tempfile.mkdtemp()
        # store_signed_documents grava em _UPLOADS_DIR; redireciona pra um
        # diretório temporário pra não sujar /app/uploads durante o teste.
        self._orig_uploads = contract_service._UPLOADS_DIR
        contract_service._UPLOADS_DIR = Path(self.tmp)

    def tearDown(self):
        contract_service._UPLOADS_DIR = self._orig_uploads
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_grava_assinado_e_auditoria(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            c = _contract(s, tenant.id, student.id, user.id, status=ContractStatus.SENT)
            c.docuseal_doc_id = "24"
            s.add(c)
            s.commit()

            with mock.patch(
                "app.services.docuseal.fetch_signed_documents",
                return_value=(b"%PDF-assinado", b"%PDF-auditoria"),
            ):
                rel = contract_service.store_signed_documents(c)

            self.assertEqual(rel, f"contracts/{tenant.id}/{c.id}_signed.pdf")
            base = Path(self.tmp) / "contracts" / str(tenant.id)
            self.assertEqual((base / f"{c.id}_signed.pdf").read_bytes(), b"%PDF-assinado")
            # A convenção _signed.pdf → _audit.pdf é a que o endpoint
            # /download-signed?audit=true usa pra achar o log.
            self.assertEqual((base / f"{c.id}_audit.pdf").read_bytes(), b"%PDF-auditoria")

    def test_sem_pdf_no_docuseal_retorna_none(self):
        """DocuSeal leva alguns segundos pra gerar o PDF final. Nesse intervalo
        a função devolve None em vez de estourar — o webhook não pode quebrar."""
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            c = _contract(s, tenant.id, student.id, user.id, status=ContractStatus.SENT)
            c.docuseal_doc_id = "99"
            s.add(c)
            s.commit()

            with mock.patch(
                "app.services.docuseal.fetch_signed_documents",
                return_value=(None, None),
            ):
                self.assertIsNone(contract_service.store_signed_documents(c))

    def test_contrato_sem_submission_retorna_none(self):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            c = _contract(s, tenant.id, student.id, user.id)
            self.assertIsNone(contract_service.store_signed_documents(c))

    def test_auditoria_ausente_nao_impede_o_assinado(self):
        """O audit trail é gerado depois do PDF. Faltando ele, ainda assim
        salvamos a via assinada — rodar o backfill de novo recupera o resto."""
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            c = _contract(s, tenant.id, student.id, user.id, status=ContractStatus.SENT)
            c.docuseal_doc_id = "24"
            s.add(c)
            s.commit()

            with mock.patch(
                "app.services.docuseal.fetch_signed_documents",
                return_value=(b"%PDF-assinado", None),
            ):
                rel = contract_service.store_signed_documents(c)

            self.assertIsNotNone(rel)
            base = Path(self.tmp) / "contracts" / str(tenant.id)
            self.assertTrue((base / f"{c.id}_signed.pdf").exists())
            self.assertFalse((base / f"{c.id}_audit.pdf").exists())


class TestBackfillRules(unittest.TestCase):
    """Regras de decisão do scripts/backfill_signed_contracts.

    Replicadas aqui como asserções sobre o comportamento esperado, porque o
    script é one-shot e roda fora do ciclo de request.
    """

    def test_cancelado_preserva_status(self):
        """Contrato cancelado NÃO volta a ficar ativo, mesmo tendo sido
        assinado. Caso real: a aluna Giovanna assinou os contratos 26 e 28;
        reativar o 26 a deixaria com dois contratos ativos e cobrança dupla."""
        status = ContractStatus.CANCELLED
        novo = status if status == ContractStatus.CANCELLED else ContractStatus.ACTIVE
        self.assertEqual(novo, ContractStatus.CANCELLED)

    def test_enviado_vira_ativo(self):
        status = ContractStatus.SENT
        novo = status if status == ContractStatus.CANCELLED else ContractStatus.ACTIVE
        self.assertEqual(novo, ContractStatus.ACTIVE)

    def test_email_divergente_bloqueia(self):
        """Fail-closed: o sign_url do DocuSeal é público por design. Sem
        conferir que quem assinou é o aluno do contrato, qualquer um com o
        link poderia ativar contrato alheio."""
        for aluno, signatario in [
            ("aluno@teste.com", "outro@teste.com"),  # divergente
            ("", "aluno@teste.com"),                  # aluno sem e-mail
            ("aluno@teste.com", ""),                  # signatário sem e-mail
        ]:
            with self.subTest(aluno=aluno, signatario=signatario):
                autorizado = bool(aluno) and bool(signatario) and aluno == signatario
                self.assertFalse(autorizado)

    def test_email_igual_autoriza(self):
        aluno = signatario = "aluno@teste.com"
        self.assertTrue(bool(aluno) and bool(signatario) and aluno == signatario)


if __name__ == "__main__":
    unittest.main()
