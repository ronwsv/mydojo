"""
Testes do app.services.payment_gateway — fábricas asaas_for/platform_asaas.

Roda com: docker exec bizcore_backend python -m unittest tests.test_payment_gateway -v
"""

import unittest
from unittest.mock import MagicMock, patch

from cryptography.fernet import Fernet


class TestAsaasFactory(unittest.TestCase):
    def setUp(self):
        from app.core.crypto import _fernet
        _fernet.cache_clear()
        self._fernet_key = Fernet.generate_key().decode()

    def _make_tenant(self, **overrides):
        """Cria um stub de Tenant compatível com os atributos lidos por asaas_for."""
        tenant = MagicMock()
        tenant.asaas_api_key_enc = overrides.get("asaas_api_key_enc")
        tenant.asaas_environment = overrides.get("asaas_environment")
        return tenant

    def test_asaas_for_no_key_raises(self):
        from app.services.payment_gateway import AsaasNotConfiguredError, asaas_for

        tenant = self._make_tenant(asaas_api_key_enc=None)
        with self.assertRaises(AsaasNotConfiguredError):
            asaas_for(tenant)

    def test_asaas_for_with_sandbox(self):
        with patch("app.core.crypto.settings") as mock_settings:
            mock_settings.ASAAS_ENCRYPTION_KEY = self._fernet_key
            from app.core.crypto import encrypt
            from app.models.tenant import AsaasEnvironment
            from app.services.payment_gateway import (
                ASAAS_BASE_URL_SANDBOX, asaas_for,
            )

            cipher = encrypt("$aact_test_key")
            env_mock = MagicMock()
            env_mock.value = AsaasEnvironment.SANDBOX.value

            tenant = self._make_tenant(
                asaas_api_key_enc=cipher,
                asaas_environment=env_mock,
            )

            client = asaas_for(tenant)
            self.assertEqual(client.base_url, ASAAS_BASE_URL_SANDBOX)

    def test_asaas_for_with_production(self):
        with patch("app.core.crypto.settings") as mock_settings:
            mock_settings.ASAAS_ENCRYPTION_KEY = self._fernet_key
            from app.core.crypto import encrypt
            from app.models.tenant import AsaasEnvironment
            from app.services.payment_gateway import (
                ASAAS_BASE_URL_PRODUCTION, asaas_for,
            )

            cipher = encrypt("$aact_prod_key")
            env_mock = MagicMock()
            env_mock.value = AsaasEnvironment.PRODUCTION.value

            tenant = self._make_tenant(
                asaas_api_key_enc=cipher,
                asaas_environment=env_mock,
            )

            client = asaas_for(tenant)
            self.assertEqual(client.base_url, ASAAS_BASE_URL_PRODUCTION)

    def test_asaas_for_unknown_env_falls_back_to_sandbox(self):
        """Fail-safe: env desconhecido nunca aponta pra produção."""
        with patch("app.core.crypto.settings") as mock_settings:
            mock_settings.ASAAS_ENCRYPTION_KEY = self._fernet_key
            from app.core.crypto import encrypt
            from app.services.payment_gateway import (
                ASAAS_BASE_URL_SANDBOX, asaas_for,
            )

            cipher = encrypt("key")
            tenant = self._make_tenant(
                asaas_api_key_enc=cipher,
                asaas_environment=None,  # nunca conectou um ambiente
            )

            client = asaas_for(tenant)
            self.assertEqual(client.base_url, ASAAS_BASE_URL_SANDBOX)

    def test_asaas_client_constructor_rejects_empty_key(self):
        from app.services.payment_gateway import (
            ASAAS_BASE_URL_SANDBOX, AsaasClient, AsaasNotConfiguredError,
        )

        with self.assertRaises(AsaasNotConfiguredError):
            AsaasClient(api_key="", base_url=ASAAS_BASE_URL_SANDBOX)


if __name__ == "__main__":
    unittest.main()
