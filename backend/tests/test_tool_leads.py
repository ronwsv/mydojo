"""
"Receber por e-mail" das ferramentas grátis (gerador de política e calculadora).

Sem rede e sem Postgres: o banco é um SQLite em memória só com a tabela de
leads, o DNS e o envio de e-mail são substituídos por mocks, e a task do
Celery não é enfileirada.

Roda com:
  docker exec bizcore_backend python -m unittest tests.test_tool_leads -v

O fixture tests/fixtures/politica_cancelamento_cases.json sai do código
TypeScript (frontend/src/lib/util/politica-cancelamento.ts). Se o texto da
política mudar lá, regenere o fixture (esbuild do arquivo .ts + node chamando
gerarPolitica/partesPolitica com as mesmas entradas) e ajuste o porte em
app/services/tool_leads.py até este teste passar.
"""
import json
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine, select

from app.models.platform import PlatformToolLead
from app.schemas.tool_leads import CalculoIn, PoliticaEmailRequest, PoliticaIn
from app.services import tool_leads as tl

CASES = json.loads((Path(__file__).parent / "fixtures" / "politica_cancelamento_cases.json").read_text())
BASE = CASES[0]["input"]
CALC = json.loads((Path(__file__).parent / "fixtures" / "preco_aula_cases.json").read_text())
CALC_BASE = {"modo": "cobrar", "rendaDesejada": 5000, "custosMensais": 900, "horasSemana": 20,
             "semanasFerias": 4, "faltasPct": 5, "impostoPct": 6}


def make_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    PlatformToolLead.__table__.create(engine)
    return engine


class PortTests(unittest.TestCase):
    def test_matches_typescript(self):
        for i, case in enumerate(CASES):
            with self.subTest(case=i):
                p = PoliticaIn.model_validate(case["input"])
                self.assertEqual([list(x) for x in tl.gerar_politica(p)], case["items"])
                self.assertEqual(tl.partes_politica(p), case["partes"])


class CalcPortTests(unittest.TestCase):
    """Fixture gerado por frontend/src/lib/util/preco-aula.ts (mesmo processo do outro)."""

    def assertSameResult(self, got, expected):
        if expected is None:
            self.assertIsNone(got)
            return
        self.assertEqual(set(got), set(expected))
        for k, v in expected.items():
            self.assertAlmostEqual(got[k], v, places=9, msg=k)

    def test_preco(self):
        for i, case in enumerate(CALC["preco"]):
            with self.subTest(case=i):
                c = CalculoIn.model_validate({"modo": "cobrar", **case["input"]})
                self.assertSameResult(tl.calcular_preco_aula(c), case["output"])

    def test_ganho(self):
        for i, case in enumerate(CALC["ganho"]):
            with self.subTest(case=i):
                inp = dict(case["input"])
                preco = inp.pop("precoHora")
                c = CalculoIn.model_validate({"modo": "ganhar", **inp})
                self.assertSameResult(tl.calcular_ganho_aula(c, preco), case["output"])

    def test_mensalidade(self):
        for case in CALC["mensalidade"]:
            self.assertAlmostEqual(tl.mensalidade_para_hora(case["mensalidade"], case["aulas"]), case["output"])

    def test_formatting(self):
        self.assertEqual(tl.brl(6276.6), "R$ 6.277")
        self.assertEqual(tl.brl(82.586, 2), "R$ 82,59")
        self.assertEqual(tl.brl(-1234), "-R$ 1.234")
        self.assertEqual(tl.num1(76.0), "76")
        self.assertEqual(tl.num1(1234.56), "1.234,6")


class InputTests(unittest.TestCase):
    def politica(self, **kw):
        return PoliticaIn.model_validate({**BASE, **kw})

    def test_rejects_links_in_free_text(self):
        for campo, valor in [
            ("professor", "Visite https://golpe.example"),
            ("aluno", "www.golpe.example"),
            ("horario", "ganhe pix em golpe.com"),
            ("ferias", "fale com a@b.com"),
            ("professor", "promo em loja.shop agora"),
        ]:
            with self.subTest(campo=campo, valor=valor), self.assertRaises(ValidationError):
                self.politica(**{campo: valor})

    def test_accepts_normal_text(self):
        p = self.politica(
            professor="Prof. Ana S. Souza", aluno="Carlos Lima Jr.",
            horario="terças e quintas, das 19h às 20h", ferias="de 20/12 a 10/01",
        )
        self.assertEqual(p.professor, "Prof. Ana S. Souza")

    def test_rejects_unknown_option_and_extra_field(self):
        with self.assertRaises(ValidationError):
            self.politica(antecedencia="2")
        with self.assertRaises(ValidationError):
            PoliticaIn.model_validate({**BASE, "html": "<b>oi</b>"})

    def test_length_limits(self):
        with self.assertRaises(ValidationError):
            self.politica(professor="a" * 81)

    def test_control_chars_become_spaces(self):
        self.assertEqual(self.politica(aluno="Ana\nLima").aluno, "Ana Lima")

    def test_bad_date(self):
        with self.assertRaises(ValidationError):
            self.politica(vigencia="31/12/2026")

    def test_request_rejects_disposable_email(self):
        with self.assertRaises(ValidationError):
            PoliticaEmailRequest.model_validate({"email": "x@mailinator.com", "politica": BASE})


class EmailTests(unittest.TestCase):
    def lead(self, **kw):
        return PlatformToolLead(email="a@b.com", tool=tl.TOOL_POLITICA, unsubscribe_token="tok123", **kw)

    def test_escapes_user_text(self):
        p = PoliticaIn.model_validate({**BASE, "professor": "<script>x</script>"})
        _, body = tl.render_policy_email(p, self.lead())
        self.assertNotIn("<script>x", body)
        self.assertIn("&lt;script&gt;x&lt;/script&gt;", body)

    def test_unsubscribe_link_only_with_opt_in(self):
        p = PoliticaIn.model_validate(BASE)
        _, sem = tl.render_policy_email(p, self.lead())
        _, com = tl.render_policy_email(p, self.lead(marketing_opt_in=True))
        self.assertNotIn("descadastrar?token=", sem)
        self.assertIn("descadastrar?token=tok123", com)

    def test_contains_all_rules(self):
        p = PoliticaIn.model_validate(BASE)
        _, body = tl.render_policy_email(p, self.lead())
        for titulo, _ in tl.gerar_politica(p):
            self.assertIn(f"{titulo}.</strong>", body)


class CalcEmailTests(unittest.TestCase):
    lead = EmailTests.lead

    def test_cobrar(self):
        assunto, body = tl.render_calculo_email(CalculoIn.model_validate(CALC_BASE), self.lead())
        self.assertIn("quanto cobrar", assunto)
        self.assertIn("R$ 85", body)            # preço sugerido do caso base
        self.assertIn("R$ 82,59", body)         # cálculo exato
        self.assertIn("Renda desejada por mês", body)

    def test_ganhar_mensalidade(self):
        c = CalculoIn.model_validate({**CALC_BASE, "modo": "ganhar", "cobranca": "mensalidade",
                                      "mensalidadeInformada": 280, "aulasSemanaPlano": 1})
        assunto, body = tl.render_calculo_email(c, self.lead())
        self.assertIn("quanto você vai ganhar", assunto)
        self.assertIn("Sua hora-aula equivale a", body)
        self.assertIn("R$ 70,00", body)

    def test_incomplete_input_does_not_crash(self):
        c = CalculoIn.model_validate({"modo": "ganhar", "precoHoraInformado": None})
        _, body = tl.render_calculo_email(c, self.lead())
        self.assertIn("Faltou o valor cobrado", body)

    def test_rejects_text_and_extra_fields(self):
        with self.assertRaises(ValidationError):
            CalculoIn.model_validate({**CALC_BASE, "rendaDesejada": "<b>spam</b>"})
        with self.assertRaises(ValidationError):
            CalculoIn.model_validate({**CALC_BASE, "mensagem": "oi"})


class RegisterTests(unittest.TestCase):
    def setUp(self):
        self.session = Session(make_engine())

    def tearDown(self):
        self.session.close()

    def reg(self, email="Prof@Example.com", opt=False):
        return tl.register_request(self.session, email, tl.TOOL_POLITICA, opt)

    def test_upsert_and_normalizes(self):
        a = self.reg()
        b = self.reg()
        self.assertEqual(a.id, b.id)
        self.assertEqual(b.email, "prof@example.com")
        self.assertEqual(b.request_count, 2)

    def test_per_address_daily_limit(self):
        for _ in range(tl.PER_ADDRESS_PER_DAY):
            self.reg()
        with self.assertRaises(tl.LimitReached):
            self.reg()

    def test_limit_resets_next_day(self):
        for _ in range(tl.PER_ADDRESS_PER_DAY):
            self.reg()
        lead = self.session.exec(select(PlatformToolLead)).one()
        lead.day = date.today() - timedelta(days=1)
        self.session.add(lead)
        self.session.commit()
        self.assertEqual(self.reg().day_count, 1)

    def test_global_daily_limit(self):
        with mock.patch.object(tl, "GLOBAL_PER_DAY", 2):
            self.reg("a@example.com")
            self.reg("b@example.com")
            with self.assertRaises(tl.LimitReached):
                self.reg("c@example.com")

    def test_opt_in_is_sticky_until_unsubscribe(self):
        lead = self.reg(opt=True)
        self.assertTrue(lead.marketing_opt_in)
        self.assertTrue(self.reg(opt=False).marketing_opt_in)

        self.assertTrue(tl.unsubscribe(self.session, lead.unsubscribe_token))
        self.session.refresh(lead)
        self.assertFalse(lead.marketing_opt_in)
        self.assertIsNotNone(lead.unsubscribed_at)

        again = self.reg(opt=True)
        self.assertTrue(again.marketing_opt_in)
        self.assertIsNone(again.unsubscribed_at)

    def test_unsubscribe_covers_every_tool(self):
        a = self.reg(opt=True)
        b = tl.register_request(self.session, "prof@example.com", tl.TOOL_CALCULADORA, True)
        tl.unsubscribe(self.session, a.unsubscribe_token)
        self.session.refresh(b)
        self.assertFalse(b.marketing_opt_in)

    def test_unsubscribe_unknown_token(self):
        self.assertFalse(tl.unsubscribe(self.session, "nao-existe"))

    def test_send_records_result(self):
        lead = self.reg()
        with mock.patch("app.services.notifications.email_service.send_raw", return_value=(True, None)) as send:
            self.assertTrue(tl.send_policy_email(self.session, lead.id, BASE))
        send.assert_called_once()
        self.assertEqual(send.call_args.kwargs["to"], "prof@example.com")
        self.session.refresh(lead)
        self.assertIsNotNone(lead.last_sent_at)

        with mock.patch("app.services.notifications.email_service.send_raw", return_value=(False, "HTTP 422")):
            self.assertFalse(tl.send_policy_email(self.session, lead.id, BASE))
        self.session.refresh(lead)
        self.assertEqual(lead.last_error, "HTTP 422")


class EndpointTests(unittest.TestCase):
    URL = "/api/v1/public/tools/politica-cancelamento/email"

    def setUp(self):
        from app.core.rate_limit import limiter
        from app.database import get_session
        from app.main import app

        self.engine = make_engine()

        def _session():
            with Session(self.engine) as s:
                yield s

        self.app, self.get_session, self.limiter = app, get_session, limiter
        app.dependency_overrides[get_session] = _session
        self._limiter_was = limiter.enabled
        limiter.enabled = False
        self.client = TestClient(app)
        self.dns = mock.patch("app.api.v1.endpoints.tool_leads.ensure_email_domain_accepts_mail")
        self.dns.start()
        self.delay = mock.patch("app.worker.tasks.send_tool_policy_email.delay")
        self.delay_mock = self.delay.start()

    def tearDown(self):
        self.dns.stop()
        self.delay.stop()
        self.app.dependency_overrides.pop(self.get_session, None)
        self.limiter.enabled = self._limiter_was

    def leads(self):
        with Session(self.engine) as s:
            return s.exec(select(PlatformToolLead)).all()

    def post(self, **kw):
        body = {"email": "prof@example.com", "politica": BASE, **kw}
        return self.client.post(self.URL, json=body)

    def test_happy_path_queues_email(self):
        r = self.post(marketing_opt_in=True)
        self.assertEqual(r.status_code, 202, r.text)
        [lead] = self.leads()
        self.assertTrue(lead.marketing_opt_in)
        self.delay_mock.assert_called_once()
        self.assertEqual(self.delay_mock.call_args.args[0], lead.id)

    def test_honeypot_is_silently_ignored(self):
        r = self.post(website="http://spam.example")
        self.assertEqual(r.status_code, 202)
        self.assertEqual(self.leads(), [])
        self.delay_mock.assert_not_called()

    def test_address_limit_is_429(self):
        for _ in range(tl.PER_ADDRESS_PER_DAY):
            self.assertEqual(self.post().status_code, 202)
        r = self.post()
        self.assertEqual(r.status_code, 429)
        self.assertEqual(self.delay_mock.call_count, tl.PER_ADDRESS_PER_DAY)

    def test_link_in_name_is_422(self):
        r = self.post(politica={**BASE, "professor": "acesse golpe.com"})
        self.assertEqual(r.status_code, 422)
        self.delay_mock.assert_not_called()

    def test_unsubscribe_get_does_not_unsubscribe(self):
        self.post(marketing_opt_in=True)
        token = self.leads()[0].unsubscribe_token
        r = self.client.get(f"/api/v1/public/tools/descadastrar?token={token}")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Sim, descadastrar", r.text)
        self.assertTrue(self.leads()[0].marketing_opt_in)

        r = self.client.post(f"/api/v1/public/tools/descadastrar?token={token}")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(self.leads()[0].marketing_opt_in)

    def test_unsubscribe_bad_token_is_404(self):
        self.assertEqual(self.client.post("/api/v1/public/tools/descadastrar?token=x").status_code, 404)

    def test_calculadora_queues_email(self):
        with mock.patch("app.worker.tasks.send_tool_calc_email.delay") as delay:
            r = self.client.post("/api/v1/public/tools/calculadora/email",
                                 json={"email": "prof@example.com", "calculo": CALC_BASE})
        self.assertEqual(r.status_code, 202, r.text)
        [lead] = self.leads()
        self.assertEqual(lead.tool, tl.TOOL_CALCULADORA)
        delay.assert_called_once()
        self.assertEqual(delay.call_args.args[1]["rendaDesejada"], 5000)

    def test_admin_list_requires_auth(self):
        self.assertIn(self.client.get("/api/v1/admin/tool-leads/").status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
