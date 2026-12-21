"""
Testes do app.core.crypto — encrypt/decrypt round-trip e tamper detection.

Roda com: docker exec bizcore_backend python -m unittest tests.test_crypto -v
"""

import os
import unittest
from unittest.mock import patch

from cryptography.fernet import Fernet


class TestCrypto(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Garante que a chave de teste está disponível antes do import,
        # já que crypto._fernet() é cacheado via @lru_cache.
        cls._test_key = Fernet.generate_key().decode()

    def setUp(self):
        # Limpa o cache do fernet entre testes para suportar mocks de settings
        from app.core.crypto import _fernet
        _fernet.cache_clear()

    def test_round_trip(self):
        with patch("app.core.crypto.settings") as mock_settings:
            mock_settings.ASAAS_ENCRYPTION_KEY = self._test_key
            from app.core.crypto import encrypt, decrypt

            secret = "$aact_minha_chave_super_secreta_do_asaas_12345"
            cipher = encrypt(secret)

            self.assertNotEqual(cipher, secret, "ciphertext deve diferir do plaintext")
            self.assertEqual(decrypt(cipher), secret, "round-trip deve recuperar plaintext")

    def test_tamper_detection(self):
        from app.core.crypto import CryptoError

        with patch("app.core.crypto.settings") as mock_settings:
            mock_settings.ASAAS_ENCRYPTION_KEY = self._test_key
            from app.core.crypto import encrypt, decrypt

            cipher = encrypt("dados-importantes")
            # Adultera 1 char no meio do ciphertext
            tampered = cipher[:20] + ("X" if cipher[20] != "X" else "Y") + cipher[21:]

            with self.assertRaises(CryptoError):
                decrypt(tampered)

    def test_decrypt_with_wrong_key_fails(self):
        from app.core.crypto import CryptoError, _fernet

        # Encripta com chave A
        with patch("app.core.crypto.settings") as mock_settings:
            mock_settings.ASAAS_ENCRYPTION_KEY = self._test_key
            from app.core.crypto import encrypt
            cipher = encrypt("segredo")

        # Tenta descriptografar com chave B
        _fernet.cache_clear()
        with patch("app.core.crypto.settings") as mock_settings:
            mock_settings.ASAAS_ENCRYPTION_KEY = Fernet.generate_key().decode()
            from app.core.crypto import decrypt
            with self.assertRaises(CryptoError):
                decrypt(cipher)

    def test_missing_key_raises(self):
        from app.core.crypto import CryptoError, _fernet
        _fernet.cache_clear()

        with patch("app.core.crypto.settings") as mock_settings:
            mock_settings.ASAAS_ENCRYPTION_KEY = ""
            from app.core.crypto import encrypt
            with self.assertRaises(CryptoError):
                encrypt("qualquer-coisa")


if __name__ == "__main__":
    unittest.main()
