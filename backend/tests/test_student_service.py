"""
Testes do student_service — criação, validações, enroll e portal.

Roda com:
  docker exec mydojo_backend python -m unittest tests.test_student_service -v
"""

import unittest
from datetime import date
from typing import Optional

from sqlmodel import Session, SQLModel, create_engine

from app.models.financial import BillingType, Invoice, InvoiceStatus, InvoiceType
from app.models.student import ContractType, Student, StudentStatus
from app.models.tenant import Tenant
from app.schemas.students import EnrollRequest, StudentCreate
from tests.payloads import STUDENT_REQUIRED
from app.services.student_service import (
    StudentError,
    check_email_unique,
    check_student_limit,
    create_student,
    deserialize_json_list,
    enroll_student,
    get_student,
    get_student_stats,
    revoke_portal_access,
    serialize_json_list,
    set_portal_access,
    student_to_read,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _engine():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    import app.models.financial  # noqa: F401
    import app.models.student    # noqa: F401
    import app.models.tenant     # noqa: F401
    import app.models.user       # noqa: F401
    SQLModel.metadata.create_all(engine)
    return engine


def _seed(session: Session, max_students: Optional[int] = None) -> tuple[Tenant, Student]:
    tenant = Tenant(
        name="Escola Teste",
        subdomain="teste",
        contact_email="escola@teste.com",
        max_students=max_students,
    )
    session.add(tenant)
    session.flush()

    student = Student(
        tenant_id=tenant.id,
        full_name="Aluno Base",
        email="aluno@base.com",
        phone="11999990000",
        status=StudentStatus.ACTIVE,
        contract_type=ContractType.MONTHLY,
        monthly_value=500.0,
        billing_day=10,
    )
    session.add(student)
    session.commit()
    session.refresh(tenant)
    session.refresh(student)
    return tenant, student


# ---------------------------------------------------------------------------
# Serialização JSON
# ---------------------------------------------------------------------------

class TestJsonSerialization(unittest.TestCase):

    def test_serialize_none(self):
        self.assertIsNone(serialize_json_list(None))

    def test_serialize_list(self):
        result = serialize_json_list(["música", "viagens"])
        self.assertIn("música", result)

    def test_deserialize_none(self):
        self.assertIsNone(deserialize_json_list(None))

    def test_deserialize_empty_string(self):
        self.assertIsNone(deserialize_json_list(""))

    def test_deserialize_valid(self):
        result = deserialize_json_list('["a", "b"]')
        self.assertEqual(result, ["a", "b"])

    def test_deserialize_invalid_json(self):
        result = deserialize_json_list("not-json")
        self.assertEqual(result, [])

    def test_roundtrip(self):
        original = ["inglês", "negócios"]
        self.assertEqual(deserialize_json_list(serialize_json_list(original)), original)


# ---------------------------------------------------------------------------
# get_student
# ---------------------------------------------------------------------------

class TestGetStudent(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_found(self):
        with Session(self.engine) as s:
            tenant, student = _seed(s)
            found = get_student(student.id, tenant.id, s)
            self.assertEqual(found.id, student.id)

    def test_not_found_wrong_tenant(self):
        with Session(self.engine) as s:
            tenant, student = _seed(s)
            with self.assertRaises(StudentError) as ctx:
                get_student(student.id, 9999, s)
            self.assertEqual(ctx.exception.status_code, 404)

    def test_not_found_inactive(self):
        with Session(self.engine) as s:
            tenant, student = _seed(s)
            student.is_active = False
            s.add(student)
            s.commit()
            with self.assertRaises(StudentError) as ctx:
                get_student(student.id, tenant.id, s)
            self.assertEqual(ctx.exception.status_code, 404)


# ---------------------------------------------------------------------------
# check_student_limit
# ---------------------------------------------------------------------------

class TestCheckStudentLimit(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_no_limit(self):
        with Session(self.engine) as s:
            tenant, _ = _seed(s)
            # max_students=None → não levanta
            check_student_limit(tenant.id, s)

    def test_within_limit(self):
        with Session(self.engine) as s:
            tenant, _ = _seed(s, max_students=10)
            check_student_limit(tenant.id, s)  # 1 aluno, limite 10

    def test_limit_reached(self):
        with Session(self.engine) as s:
            tenant, _ = _seed(s, max_students=1)
            with self.assertRaises(StudentError) as ctx:
                check_student_limit(tenant.id, s)
            self.assertEqual(ctx.exception.status_code, 403)

    def test_tenant_not_found(self):
        with Session(self.engine) as s:
            _seed(s)
            with self.assertRaises(StudentError) as ctx:
                check_student_limit(9999, s)
            self.assertEqual(ctx.exception.status_code, 500)


# ---------------------------------------------------------------------------
# check_email_unique
# ---------------------------------------------------------------------------

class TestCheckEmailUnique(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_unique_email(self):
        with Session(self.engine) as s:
            tenant, _ = _seed(s)
            check_email_unique("novo@email.com", tenant.id, s)  # não levanta

    def test_duplicate_email(self):
        with Session(self.engine) as s:
            tenant, student = _seed(s)
            with self.assertRaises(StudentError) as ctx:
                check_email_unique(student.email, tenant.id, s)
            self.assertEqual(ctx.exception.status_code, 409)

    def test_same_email_different_tenant(self):
        with Session(self.engine) as s:
            tenant, student = _seed(s)
            other = Tenant(name="Outra", subdomain="outra", contact_email="outra@t.com")
            s.add(other)
            s.commit()
            s.refresh(other)
            check_email_unique(student.email, other.id, s)  # não levanta


# ---------------------------------------------------------------------------
# create_student
# ---------------------------------------------------------------------------

class TestCreateStudent(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def _body(self, **kwargs):
        defaults = dict(
            **STUDENT_REQUIRED,
            full_name="Novo Aluno",
            email="novo@aluno.com",
            contract_type=ContractType.MONTHLY,
            monthly_value=400.0,
            billing_day=5,
        )
        defaults.update(kwargs)
        return StudentCreate(**defaults)

    def test_create_success(self):
        with Session(self.engine) as s:
            tenant, _ = _seed(s)
            body = self._body()
            result = create_student(body, tenant.id, s)
            self.assertEqual(result.full_name, "Novo Aluno")
            self.assertIsNotNone(result.id)

    def test_create_duplicate_email_raises(self):
        with Session(self.engine) as s:
            tenant, student = _seed(s)
            body = self._body(email=student.email)
            with self.assertRaises(StudentError) as ctx:
                create_student(body, tenant.id, s)
            self.assertEqual(ctx.exception.status_code, 409)

    def test_create_serializes_interests(self):
        with Session(self.engine) as s:
            tenant, _ = _seed(s)
            body = self._body(email="i@t.com", interests=["viagens", "música"])
            result = create_student(body, tenant.id, s)
            self.assertEqual(result.interests, ["viagens", "música"])


# ---------------------------------------------------------------------------
# enroll_student
# ---------------------------------------------------------------------------

class TestEnrollStudent(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def _body(self, student_id=None, **kwargs):
        defaults = dict(
            student_id=student_id,
            contract_type=ContractType.MONTHLY,
            monthly_value=500.0,
            billing_day=10,
            billing_type=BillingType.PIX,
            first_due_date=date(2025, 2, 10),
            num_invoices=3,
            start_date=date(2025, 2, 1),
        )
        if student_id is None:
            defaults.update(STUDENT_REQUIRED)
        if student_id is None and "full_name" not in kwargs:
            defaults["full_name"] = "Matrícula Aluno"
        if student_id is None and "email" not in kwargs:
            defaults["email"] = "mat@aluno.com"
        defaults.update(kwargs)
        return EnrollRequest(**defaults)

    def test_enroll_new_student_creates_invoices(self):
        with Session(self.engine) as s:
            tenant, _ = _seed(s)
            body = self._body()
            result = enroll_student(body, tenant.id, s)
            self.assertEqual(len(result.invoices_created), 3)
            self.assertIsNotNone(result.student.id)

    def test_enroll_existing_student(self):
        with Session(self.engine) as s:
            tenant, student = _seed(s)
            body = self._body(student_id=student.id)
            result = enroll_student(body, tenant.id, s)
            self.assertEqual(result.student.id, student.id)
            self.assertEqual(len(result.invoices_created), 3)

    def test_enroll_skips_duplicate_monthly_invoice(self):
        with Session(self.engine) as s:
            tenant, student = _seed(s)
            # Cria fatura para 2025-02 antecipadamente
            existing = Invoice(
                tenant_id=tenant.id,
                student_id=student.id,
                amount=500.0,
                invoice_type=InvoiceType.MONTHLY,
                billing_type=BillingType.PIX,
                status=InvoiceStatus.PENDING,
                due_date=date(2025, 2, 10),
                reference_month="2025-02",
            )
            s.add(existing)
            s.commit()
            body = self._body(student_id=student.id, num_invoices=2)
            result = enroll_student(body, tenant.id, s)
            # 2025-02 duplicada, só 2025-03 criada
            self.assertEqual(len(result.invoices_created), 1)

    def test_enroll_package_invoice_amount(self):
        with Session(self.engine) as s:
            tenant, _ = _seed(s)
            body = self._body(
                email="pkg@t.com",
                full_name="Pacote Aluno",
                contract_type=ContractType.PACKAGE,
                monthly_value=None,
                lesson_value=80.0,
                package_lessons=5,
                num_invoices=1,
            )
            result = enroll_student(body, tenant.id, s)
            self.assertEqual(result.invoices_created[0].amount, 400.0)

    def test_enroll_new_student_no_name_raises(self):
        from types import SimpleNamespace
        with Session(self.engine) as s:
            tenant, _ = _seed(s)
            # Bypass Pydantic para testar a guard do serviço diretamente
            body = SimpleNamespace(
                student_id=None,
                full_name=None,
                email="x@t.com",
                phone=None, birth_date=None, cpf=None,
                address_zip=None, address_street=None, address_number=None,
                address_neighborhood=None, address_complement=None,
                address_city=None, address_state=None,
                responsible_name=None, responsible_cpf=None,
                responsible_phone=None, responsible_email=None,
                modality=None, belt=None,
                contract_type=ContractType.MONTHLY,
                monthly_value=500.0, lesson_value=None,
                package_lessons=None, billing_day=10,
                weekly_frequency=2,
                default_interest_rate=None, default_fine_rate=None,
                default_discount_rate=None, default_discount_days=None,
                pedagogical_notes=None,
                billing_type=BillingType.PIX,
                first_due_date=date(2025, 2, 10),
                num_invoices=1,
                start_date=date(2025, 2, 1),
            )
            with self.assertRaises(StudentError) as ctx:
                enroll_student(body, tenant.id, s)
            self.assertEqual(ctx.exception.status_code, 422)


# ---------------------------------------------------------------------------
# get_student_stats
# ---------------------------------------------------------------------------

class TestGetStudentStats(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_stats_counts_correctly(self):
        with Session(self.engine) as s:
            tenant, _ = _seed(s)
            paused = Student(
                tenant_id=tenant.id, full_name="Pausado",
                status=StudentStatus.PAUSED,
                contract_type=ContractType.MONTHLY, monthly_value=300.0, billing_day=5,
            )
            s.add(paused)
            s.commit()
            stats = get_student_stats(tenant.id, s)
            self.assertEqual(stats.total, 2)
            self.assertEqual(stats.active, 1)
            self.assertEqual(stats.paused, 1)

    def test_stats_empty_tenant(self):
        with Session(self.engine) as s:
            tenant, student = _seed(s)
            student.is_active = False
            s.add(student)
            s.commit()
            stats = get_student_stats(tenant.id, s)
            self.assertEqual(stats.total, 0)


# ---------------------------------------------------------------------------
# Portal do aluno
# ---------------------------------------------------------------------------

class TestPortalAccess(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_set_portal_access_with_password(self):
        with Session(self.engine) as s:
            tenant, student = _seed(s)
            result = set_portal_access(student.id, tenant.id, "senha123", s)
            self.assertEqual(result.student_id, student.id)
            self.assertEqual(result.temp_password, "senha123")

    def test_set_portal_access_auto_generates_password(self):
        with Session(self.engine) as s:
            tenant, student = _seed(s)
            result = set_portal_access(student.id, tenant.id, None, s)
            self.assertIsNotNone(result.temp_password)
            self.assertGreater(len(result.temp_password), 8)

    def test_set_portal_access_no_email_raises(self):
        with Session(self.engine) as s:
            tenant, _ = _seed(s)
            no_email = Student(
                tenant_id=tenant.id, full_name="Sem Email",
                contract_type=ContractType.MONTHLY, monthly_value=300.0, billing_day=5,
            )
            s.add(no_email)
            s.commit()
            s.refresh(no_email)
            with self.assertRaises(StudentError) as ctx:
                set_portal_access(no_email.id, tenant.id, "pwd", s)
            self.assertEqual(ctx.exception.status_code, 422)

    def test_revoke_portal_access(self):
        with Session(self.engine) as s:
            tenant, student = _seed(s)
            set_portal_access(student.id, tenant.id, "senha123", s)
            revoke_portal_access(student.id, tenant.id, s)
            s.refresh(student)
            self.assertIsNone(student.hashed_password)

    def test_revoke_portal_access_no_password_raises(self):
        with Session(self.engine) as s:
            tenant, student = _seed(s)
            with self.assertRaises(StudentError):
                revoke_portal_access(student.id, tenant.id, s)


if __name__ == "__main__":
    unittest.main()
