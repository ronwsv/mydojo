"""Dados mínimos válidos para os cadastros que exigem o que o Asaas precisa (CPF, telefone, endereço)."""

# CPF de teste com dígitos verificadores válidos (não pertence a ninguém).
STUDENT_REQUIRED = {
    "phone": "11999990000",
    "cpf": "52998224725",
    "address_zip": "01310100",
    "address_street": "Avenida Paulista",
    "address_number": "1000",
    "address_neighborhood": "Bela Vista",
    "address_city": "São Paulo",
    "address_state": "SP",
}


def student_payload(**fields) -> dict:
    """Payload de aluno válido; `fields` sobrescreve ou acrescenta campos."""
    return {"full_name": "Aluno Teste", "email": "aluno@teste.com", **STUDENT_REQUIRED, **fields}
