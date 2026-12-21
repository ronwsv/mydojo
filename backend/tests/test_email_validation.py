"""
Validador de e-mail dos cadastros públicos (app/core/email_validation.py).

Nada aqui consulta DNS de verdade: `_resolve` é mockado em todos os testes da
camada DNS (a suíte roda com EMAIL_DNS_CHECK_ENABLED=false — tests/__init__.py —
e estes testes religam a flag localmente).

Roda com:
  python -m unittest tests.test_email_validation -v
"""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import dns.exception
import dns.resolver

from app.core import email_validation as ev
from app.core.config import settings


def _mx(*exchanges):
    return [SimpleNamespace(preference=10, exchange=e) for e in exchanges]


def _addr(*ips):
    return [SimpleNamespace(address=ip) for ip in ips]


def fake_dns(table):
    """`table`: {(domínio, tipo): resposta | exceção}. Ausente → NoAnswer."""
    calls = []

    def _resolve(domain, rdtype):
        calls.append((domain, rdtype))
        value = table.get((domain, rdtype), dns.resolver.NoAnswer())
        if isinstance(value, BaseException):
            raise value
        return value

    _resolve.calls = calls
    return _resolve


class _DnsOn(unittest.TestCase):
    def setUp(self):
        ev.clear_dns_cache()
        p = patch.object(settings, "EMAIL_DNS_CHECK_ENABLED", True)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(ev.clear_dns_cache)

    def with_dns(self, table):
        fake = fake_dns(table)
        p = patch.object(ev, "_resolve", fake)
        p.start()
        self.addCleanup(p.stop)
        return fake


class TestSyntaxAndDisposable(unittest.TestCase):
    def test_fldubai_na_lista(self):
        self.assertIn("fldubai.com", ev._disposable_domains())
        # Cabeçalho de comentários não vira "domínio".
        self.assertFalse(any(d.startswith("#") for d in ev._disposable_domains()))

    def test_descartavel_recusado(self):
        with self.assertRaises(ev.EmailRejected) as ctx:
            ev.validate_email_offline("lixo@fldubai.com")
        self.assertEqual(ctx.exception.code, "email_disposable")
        self.assertEqual(ctx.exception.message, ev.MSG_DISPOSABLE)

    def test_subdominio_de_descartavel_recusado(self):
        self.assertTrue(ev.is_disposable_domain("a.b.fldubai.com"))
        with self.assertRaises(ev.EmailRejected):
            ev.validate_email_offline("x@mail.FLDUBAI.com")

    def test_dominio_comum_nao_e_descartavel(self):
        for d in ("gmail.com", "hotmail.com", "uol.com.br", "com", "com.br"):
            self.assertFalse(ev.is_disposable_domain(d), d)

    def test_pai_nao_herda_bloqueio_do_filho(self):
        # A lista tem "0-mailer.dynv6.net": o domínio-pai dynv6.net não fica bloqueado.
        self.assertTrue(ev.is_disposable_domain("0-mailer.dynv6.net"))
        self.assertFalse(ev.is_disposable_domain("dynv6.net"))

    def test_sintaxe_invalida(self):
        for bad in ("", "sem-arroba", "a@b", "a b@gmail.com", "a@@gmail.com", "x@localhost", "x@site.test"):
            with self.assertRaises(ev.EmailRejected, msg=bad) as ctx:
                ev.validate_email_offline(bad)
            self.assertEqual(ctx.exception.code, "email_invalid")

    def test_normaliza_dominio(self):
        self.assertEqual(ev.validate_email_offline("  Fulano@GMAIL.com "), "Fulano@gmail.com")


class TestDns(_DnsOn):
    def test_gmail_com_mx_aceito(self):
        self.with_dns({("gmail.com", "MX"): _mx("gmail-smtp-in.l.google.com.")})
        self.assertEqual(ev.validate_external_email("fulano@gmail.com"), "fulano@gmail.com")

    def test_nxdomain_recusado(self):
        self.with_dns({("dominio-inexistente-xyz.com.br", "MX"): dns.resolver.NXDOMAIN()})
        with self.assertRaises(ev.EmailRejected) as ctx:
            ev.validate_external_email("fulano@dominio-inexistente-xyz.com.br")
        self.assertEqual(ctx.exception.code, "email_domain")
        self.assertEqual(ctx.exception.message, ev.MSG_DOMAIN)

    def test_null_mx_recusado(self):
        self.with_dns({("naorecebe.com.br", "MX"): _mx(".")})
        self.assertEqual(ev.check_domain_dns("naorecebe.com.br"), ev.DomainStatus.NO_MAIL)
        with self.assertRaises(ev.EmailRejected):
            ev.validate_external_email("a@naorecebe.com.br")

    def test_sem_mx_com_a_publico_aceito(self):
        self.with_dns({("escola.com.br", "A"): _addr("203.0.113.9", "8.8.8.8")})
        self.assertEqual(ev.check_domain_dns("escola.com.br"), ev.DomainStatus.OK)

    def test_sem_mx_com_a_privado_e_sem_aaaa_recusado(self):
        self.with_dns({("interno.com.br", "A"): _addr("10.0.0.5")})
        self.assertEqual(ev.check_domain_dns("interno.com.br"), ev.DomainStatus.NO_MAIL)

    def test_sem_nenhum_registro_recusado(self):
        self.with_dns({})  # MX, A e AAAA → NoAnswer
        self.assertEqual(ev.check_domain_dns("vazio.com.br"), ev.DomainStatus.NO_MAIL)

    def test_timeout_fail_open(self):
        self.with_dns({("lento.com.br", "MX"): dns.resolver.LifetimeTimeout(timeout=3.0, errors=[])})
        self.assertEqual(ev.check_domain_dns("lento.com.br"), ev.DomainStatus.UNKNOWN)
        self.assertEqual(ev.validate_external_email("a@lento.com.br"), "a@lento.com.br")

    def test_timeout_no_fallback_a_fail_open(self):
        self.with_dns({("lento2.com.br", "A"): dns.exception.Timeout()})
        self.assertEqual(ev.check_domain_dns("lento2.com.br"), ev.DomainStatus.UNKNOWN)

    def test_servfail_fail_open(self):
        self.with_dns({("quebrado.com.br", "MX"): dns.resolver.NoNameservers()})
        self.assertEqual(ev.validate_external_email("a@quebrado.com.br"), "a@quebrado.com.br")

    def test_sem_configuracao_de_dns_fail_open(self):
        self.with_dns({("x.com.br", "MX"): dns.resolver.NoResolverConfiguration()})
        self.assertEqual(ev.check_domain_dns("x.com.br"), ev.DomainStatus.UNKNOWN)

    def test_sem_rede_fail_open(self):
        self.with_dns({("y.com.br", "MX"): OSError(101, "Network is unreachable")})
        self.assertEqual(ev.check_domain_dns("y.com.br"), ev.DomainStatus.UNKNOWN)

    def test_cache_de_resultado_definitivo(self):
        fake = self.with_dns({("gmail.com", "MX"): _mx("gmail-smtp-in.l.google.com.")})
        ev.validate_external_email("a@gmail.com")
        ev.validate_external_email("b@GMAIL.com")
        self.assertEqual(fake.calls, [("gmail.com", "MX")])

    def test_unknown_nao_e_cacheado(self):
        fake = self.with_dns({("lento.com.br", "MX"): dns.exception.Timeout()})
        ev.check_domain_dns("lento.com.br")
        ev.check_domain_dns("lento.com.br")
        self.assertEqual(len(fake.calls), 2)

    def test_descartavel_nem_consulta_dns(self):
        fake = self.with_dns({})
        with self.assertRaises(ev.EmailRejected) as ctx:
            ev.validate_external_email("a@fldubai.com")
        self.assertEqual(ctx.exception.code, "email_disposable")
        self.assertEqual(fake.calls, [])

    def test_flag_desligada_nao_consulta_dns(self):
        fake = self.with_dns({("gmial.con", "MX"): dns.resolver.NXDOMAIN()})
        with patch.object(settings, "EMAIL_DNS_CHECK_ENABLED", False):
            self.assertEqual(ev.validate_external_email("a@gmial.con"), "a@gmial.con")
        self.assertEqual(fake.calls, [])

    def test_ensure_levanta_422_com_loc(self):
        from fastapi import HTTPException
        self.with_dns({("dominio-inexistente-xyz.com.br", "MX"): dns.resolver.NXDOMAIN()})
        with self.assertRaises(HTTPException) as ctx:
            ev.ensure_email_domain_accepts_mail("a@dominio-inexistente-xyz.com.br", "owner_email")
        self.assertEqual(ctx.exception.status_code, 422)
        self.assertEqual(ctx.exception.detail[0]["loc"], ["body", "owner_email"])
        self.assertEqual(ctx.exception.detail[0]["msg"], ev.MSG_DOMAIN)


if __name__ == "__main__":
    unittest.main()


class TestSugestaoDeDigitacao(unittest.TestCase):
    def test_sugere_provedor_comum(self):
        self.assertEqual(ev.suggest_email("ana@gmial.com"), "ana@gmail.com")
        self.assertEqual(ev.suggest_email("ana@hotmial.com"), "ana@hotmail.com")
        self.assertEqual(ev.suggest_email("ana@gmail.con"), "ana@gmail.com")
        self.assertEqual(ev.suggest_email("ana@outlok.com"), "ana@outlook.com")

    def test_nao_sugere_para_dominio_real(self):
        for e in ("ana@gmail.com", "ana@mail.com", "ana@bol.com.br", "ana@thebananacourse.com", "ana@fldubai.com", "ana@yopmail.com"):
            self.assertIsNone(ev.suggest_email(e), e)

    def test_descartavel_de_digitacao_vira_sugestao(self):
        with self.assertRaises(ev.EmailRejected) as ctx:
            ev.validate_email_offline("seunome@gmial.com")
        self.assertEqual(ctx.exception.code, "email_typo")
        self.assertIn("seunome@gmail.com", ctx.exception.message)

    def test_descartavel_comum_mantem_mensagem(self):
        with self.assertRaises(ev.EmailRejected) as ctx:
            ev.validate_email_offline("x@mailinator.com")
        self.assertEqual(ctx.exception.code, "email_disposable")

    def test_nxdomain_de_digitacao_vira_sugestao(self):
        with patch.object(settings, "EMAIL_DNS_CHECK_ENABLED", True), \
             patch.object(ev, "check_domain_dns", return_value=ev.DomainStatus.NOT_FOUND):
            with self.assertRaises(ev.EmailRejected) as ctx:
                ev.validate_email_dns("fulano@gmial.con")
        self.assertEqual(ctx.exception.code, "email_typo")
        self.assertIn("fulano@gmail.com", ctx.exception.message)
