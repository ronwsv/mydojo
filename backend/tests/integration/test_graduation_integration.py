"""
Testes de integração — Graduação (Módulo 3, fatia 1).

  GET/POST/PATCH/DELETE /api/v1/graduation/ranks
  POST  /api/v1/graduation/students/{id}/promote
  GET   /api/v1/graduation/students/{id}/history
  GET   /api/v1/graduation/students/{id}/eligibility

Roda com:
  docker exec mydojo_backend python -m unittest tests.integration.test_graduation_integration -v
"""

import unittest
from datetime import date

from sqlmodel import Session

from app.models.group_class import Attendance, GroupClass
from app.models.student import Belt, Student
from app.models.tenant import SubscriptionStatus, Tenant
from app.models.user import UserRole
from tests.integration.conftest_helpers import (
    TEST_SUBDOMAIN,
    _make_engine,
    auth_headers,
    make_client,
    patch_tenant,
    seed_student,
    seed_tenant,
    seed_user,
    teardown_client,
)


def _fake_tenant(tenant_id: int, subdomain: str = TEST_SUBDOMAIN) -> Tenant:
    return Tenant(
        id=tenant_id,
        name="t",
        subdomain=subdomain,
        contact_email=f"x@{subdomain}.com",
        is_active=True,
        subscription_status=SubscriptionStatus.ACTIVE,
    )


class TestGraduation(unittest.TestCase):
    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            owner = seed_user(s, tenant.id, role=UserRole.OWNER, email="owner@t.com")
            student = seed_student(s, tenant.id, email="a1@t.com")
            self.tenant_id = tenant.id
            self.owner_id = owner.id
            self.student_id = student.id
        patch_tenant(self, _fake_tenant(self.tenant_id))
        self.headers = auth_headers(self.owner_id, self.tenant_id)

    def tearDown(self):
        teardown_client(self.engine)

    def _ranks(self) -> list[dict]:
        resp = self.client.get("/api/v1/graduation/ranks?modality=jiu_jitsu", headers=self.headers)
        self.assertEqual(resp.status_code, 200, resp.text)
        return resp.json()

    def _seed_attendances(self, modality: str, dates: list[str]) -> None:
        """Insere presenças direto no banco (present=True) para exercitar a contagem."""
        with Session(self.engine) as s:
            gc = GroupClass(tenant_id=self.tenant_id, name="T", modality=modality)
            s.add(gc)
            s.commit()
            s.refresh(gc)
            for d in dates:
                s.add(Attendance(
                    tenant_id=self.tenant_id, class_id=gc.id, student_id=self.student_id,
                    class_date=date.fromisoformat(d), present=True, recorded_by=self.owner_id,
                ))
            s.commit()

    # ---- escada ----

    def test_lazy_seed_bjj_ladder(self):
        ranks = self._ranks()
        self.assertEqual([r["name"] for r in ranks],
                         ["Faixa Branca", "Faixa Azul", "Faixa Roxa", "Faixa Marrom", "Faixa Preta"])
        self.assertEqual(ranks[0]["order"], 0)

    def test_create_rank_order_clash(self):
        self._ranks()  # seed
        resp = self.client.post(
            "/api/v1/graduation/ranks",
            json={"modality": "jiu_jitsu", "name": "Duplicata", "order": 0},
            headers=self.headers,
        )
        self.assertEqual(resp.status_code, 409)

    def test_create_rank_other_modality(self):
        resp = self.client.post(
            "/api/v1/graduation/ranks",
            json={"modality": "judo", "name": "6º Kyu", "order": 0, "min_classes": 20},
            headers=self.headers,
        )
        self.assertEqual(resp.status_code, 201, resp.text)
        self.assertEqual(resp.json()["modality"], "judo")

    def _student(self) -> Student:
        with Session(self.engine) as s:
            return s.get(Student, self.student_id)

    def _promote(self, rank_id: int, modality: str = "jiu_jitsu", **extra) -> None:
        body = {"modality": modality, "rank_id": rank_id, **extra}
        resp = self.client.post(
            f"/api/v1/graduation/students/{self.student_id}/promote", json=body, headers=self.headers
        )
        self.assertEqual(resp.status_code, 201, resp.text)

    # ---- promoção + histórico ----

    def test_promote_and_history(self):
        ranks = self._ranks()
        branca = ranks[0]["id"]
        resp = self.client.post(
            f"/api/v1/graduation/students/{self.student_id}/promote",
            json={"modality": "jiu_jitsu", "rank_id": branca, "degree": 1, "graduated_on": "2026-01-01"},
            headers=self.headers,
        )
        self.assertEqual(resp.status_code, 201, resp.text)

        resp = self.client.get(
            f"/api/v1/graduation/students/{self.student_id}/history?modality=jiu_jitsu",
            headers=self.headers,
        )
        body = resp.json()
        self.assertEqual(body["current"]["rank_name"], "Faixa Branca")
        self.assertEqual(body["current"]["degree"], 1)
        self.assertEqual(len(body["history"]), 1)

    def test_promote_degree_above_max_rejected(self):
        ranks = self._ranks()
        branca = ranks[0]["id"]  # max_degrees = 4
        resp = self.client.post(
            f"/api/v1/graduation/students/{self.student_id}/promote",
            json={"modality": "jiu_jitsu", "rank_id": branca, "degree": 5},
            headers=self.headers,
        )
        self.assertEqual(resp.status_code, 400)

    def test_promote_invalid_rank_rejected(self):
        resp = self.client.post(
            f"/api/v1/graduation/students/{self.student_id}/promote",
            json={"modality": "jiu_jitsu", "rank_id": 99999, "degree": 0},
            headers=self.headers,
        )
        self.assertEqual(resp.status_code, 400)

    # ---- sync do belt legado (fatia 2) ----

    def test_promote_syncs_primary_belt(self):
        ranks = self._ranks()
        self.assertEqual(self._student().belt, Belt.BRANCA)  # default
        self._promote(ranks[1]["id"])  # Faixa Azul
        s = self._student()
        self.assertEqual(s.belt, Belt.AZUL)
        self.assertIsNotNone(s.belt_updated_at)

    def test_promote_other_modality_keeps_belt(self):
        # Rank de judo (modalidade secundária do aluno, cujo principal é jiu_jitsu).
        resp = self.client.post(
            "/api/v1/graduation/ranks",
            json={"modality": "judo", "name": "Faixa Azul", "order": 0},
            headers=self.headers,
        )
        judo_azul = resp.json()["id"]
        self._promote(judo_azul, modality="judo")
        self.assertEqual(self._student().belt, Belt.BRANCA)  # intacto

    def test_backfill_lower_rank_keeps_highest_belt(self):
        ranks = self._ranks()
        self._promote(ranks[2]["id"], graduated_on="2026-06-01")  # Roxa
        self.assertEqual(self._student().belt, Belt.ROXA)
        # Registrar graduação ANTIGA (Branca) não rebaixa o belt.
        self._promote(ranks[0]["id"], graduated_on="2025-01-01")  # Branca
        self.assertEqual(self._student().belt, Belt.ROXA)

    def test_colorless_rank_name_keeps_belt(self):
        ranks = self._ranks()
        self._promote(ranks[1]["id"])  # Azul
        # Rank de ordem maior, mas sem cor conhecida no nome → não apaga o belt.
        resp = self.client.post(
            "/api/v1/graduation/ranks",
            json={"modality": "jiu_jitsu", "name": "Grau Técnico", "order": 9},
            headers=self.headers,
        )
        self._promote(resp.json()["id"])
        self.assertEqual(self._student().belt, Belt.AZUL)

    # ---- critérios qualitativos (checklist por rank) ----

    def test_rank_requirements_roundtrip_clean(self):
        resp = self.client.post(
            "/api/v1/graduation/ranks",
            json={"modality": "judo", "name": "6º Kyu", "order": 0,
                  "requirements": ["  Ukemi ", "Ukemi", "", "O-goshi"]},
            headers=self.headers,
        )
        self.assertEqual(resp.status_code, 201, resp.text)
        # trim + dedup + descarta vazios, preservando ordem
        self.assertEqual(resp.json()["requirements"], ["Ukemi", "O-goshi"])

    def test_eligibility_qualitative_checkoff(self):
        ranks = self._ranks()
        branca = ranks[0]["id"]  # aluno nunca graduou → próximo rank = Branca
        self.client.patch(
            f"/api/v1/graduation/ranks/{branca}",
            json={"requirements": ["Armbar", "Triângulo"]}, headers=self.headers,
        )

        def elig():
            return self.client.get(
                f"/api/v1/graduation/students/{self.student_id}/eligibility?modality=jiu_jitsu",
                headers=self.headers,
            ).json()

        e = elig()
        self.assertEqual([r["label"] for r in e["requirements"]], ["Armbar", "Triângulo"])
        self.assertFalse(e["qualitative_met"])

        # marca um → ainda incompleto
        r1 = self.client.post(
            f"/api/v1/graduation/students/{self.student_id}/requirements",
            json={"rank_id": branca, "label": "Armbar"}, headers=self.headers,
        )
        self.assertEqual(r1.status_code, 204)
        self.assertFalse(elig()["qualitative_met"])

        # marca o segundo (idempotente no primeiro) → completo
        self.client.post(
            f"/api/v1/graduation/students/{self.student_id}/requirements",
            json={"rank_id": branca, "label": "Armbar"}, headers=self.headers,
        )  # repetido, não duplica
        self.client.post(
            f"/api/v1/graduation/students/{self.student_id}/requirements",
            json={"rank_id": branca, "label": "Triângulo"}, headers=self.headers,
        )
        e = elig()
        self.assertTrue(e["qualitative_met"])
        self.assertTrue(all(r["done"] for r in e["requirements"]))

        # desmarca um → volta a incompleto
        d = self.client.request(
            "DELETE", f"/api/v1/graduation/students/{self.student_id}/requirements",
            json={"rank_id": branca, "label": "Armbar"}, headers=self.headers,
        )
        self.assertEqual(d.status_code, 204)
        self.assertFalse(elig()["qualitative_met"])

    def test_check_requirement_rejects_unknown_label(self):
        ranks = self._ranks()
        branca = ranks[0]["id"]
        self.client.patch(
            f"/api/v1/graduation/ranks/{branca}",
            json={"requirements": ["Armbar"]}, headers=self.headers,
        )
        resp = self.client.post(
            f"/api/v1/graduation/students/{self.student_id}/requirements",
            json={"rank_id": branca, "label": "Kimura"}, headers=self.headers,
        )
        self.assertEqual(resp.status_code, 400)

    def test_eligibility_no_requirements_is_qualitative_met(self):
        # Sem requisitos configurados, qualitative_met é True (não bloqueia).
        self._ranks()
        e = self.client.get(
            f"/api/v1/graduation/students/{self.student_id}/eligibility?modality=jiu_jitsu",
            headers=self.headers,
        ).json()
        self.assertEqual(e["requirements"], [])
        self.assertTrue(e["qualitative_met"])

    # ---- elegibilidade (conta Attendance) ----

    def test_eligibility_counts_attendance_since_last_graduation(self):
        ranks = self._ranks()
        branca, azul = ranks[0]["id"], ranks[1]["id"]

        # Requisito quantitativo da Azul = 3 presenças.
        resp = self.client.patch(
            f"/api/v1/graduation/ranks/{azul}", json={"min_classes": 3}, headers=self.headers
        )
        self.assertEqual(resp.status_code, 200, resp.text)

        # Graduação base: Branca em 2026-01-01.
        self.client.post(
            f"/api/v1/graduation/students/{self.student_id}/promote",
            json={"modality": "jiu_jitsu", "rank_id": branca, "graduated_on": "2026-01-01"},
            headers=self.headers,
        )

        # 2 presenças após a graduação → ainda não bate.
        self._seed_attendances("jiu_jitsu", ["2026-02-01", "2026-02-08"])
        elig = self.client.get(
            f"/api/v1/graduation/students/{self.student_id}/eligibility?modality=jiu_jitsu",
            headers=self.headers,
        ).json()
        self.assertEqual(elig["next_rank_name"], "Faixa Azul")
        self.assertEqual(elig["classes_counted"], 2)
        self.assertEqual(elig["classes_remaining"], 1)
        self.assertFalse(elig["quantitative_met"])

        # 3ª presença → requisito quantitativo batido (mas não promove sozinho).
        self._seed_attendances("jiu_jitsu", ["2026-02-15"])
        elig = self.client.get(
            f"/api/v1/graduation/students/{self.student_id}/eligibility?modality=jiu_jitsu",
            headers=self.headers,
        ).json()
        self.assertEqual(elig["classes_counted"], 3)
        self.assertEqual(elig["classes_remaining"], 0)
        self.assertTrue(elig["quantitative_met"])

    # ---- fila de elegíveis (workflow 'aluno elegível') ----

    def _make_eligible_jiu_jitsu(self) -> None:
        """Deixa o aluno (jiu_jitsu/branca) elegível à Azul: min_classes=1 + 1 presença."""
        ranks = self._ranks()
        self.client.patch(
            f"/api/v1/graduation/ranks/{ranks[1]['id']}", json={"min_classes": 1}, headers=self.headers
        )
        self._promote(ranks[0]["id"], graduated_on="2026-01-01")  # Branca
        self._seed_attendances("jiu_jitsu", ["2026-02-01"])

    def test_eligible_list_includes_met_student(self):
        self._make_eligible_jiu_jitsu()
        body = self.client.get(
            "/api/v1/graduation/eligible?modality=jiu_jitsu", headers=self.headers
        ).json()
        self.assertEqual(len(body), 1)
        self.assertEqual(body[0]["student_id"], self.student_id)
        self.assertEqual(body[0]["student_name"], "Aluno Teste")
        self.assertEqual(body[0]["next_rank_name"], "Faixa Azul")
        self.assertTrue(body[0]["quantitative_met"])

    def test_eligible_list_excludes_not_met(self):
        # Requisito na 1ª faixa (aluno nunca graduou) e nenhuma presença → fila vazia.
        ranks = self._ranks()
        self.client.patch(
            f"/api/v1/graduation/ranks/{ranks[0]['id']}", json={"min_classes": 5}, headers=self.headers
        )
        body = self.client.get(
            "/api/v1/graduation/eligible?modality=jiu_jitsu", headers=self.headers
        ).json()
        self.assertEqual(body, [])

    def test_eligible_list_filters_by_primary_modality(self):
        # Aluno elegível em jiu_jitsu não aparece na fila de judo (modalidade principal != judo).
        self._make_eligible_jiu_jitsu()
        body = self.client.get(
            "/api/v1/graduation/eligible?modality=judo", headers=self.headers
        ).json()
        self.assertEqual(body, [])

    def test_eligibility_excludes_other_modality_and_pre_graduation(self):
        ranks = self._ranks()
        branca, azul = ranks[0]["id"], ranks[1]["id"]
        self.client.patch(
            f"/api/v1/graduation/ranks/{azul}", json={"min_classes": 1}, headers=self.headers
        )
        self.client.post(
            f"/api/v1/graduation/students/{self.student_id}/promote",
            json={"modality": "jiu_jitsu", "rank_id": branca, "graduated_on": "2026-01-01"},
            headers=self.headers,
        )
        # Presença de OUTRA modalidade e uma ANTES da graduação não contam.
        self._seed_attendances("judo", ["2026-03-01"])
        self._seed_attendances("jiu_jitsu", ["2025-12-01"])
        elig = self.client.get(
            f"/api/v1/graduation/students/{self.student_id}/eligibility?modality=jiu_jitsu",
            headers=self.headers,
        ).json()
        self.assertEqual(elig["classes_counted"], 0)


if __name__ == "__main__":
    unittest.main()
