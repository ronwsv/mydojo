"""
Migração one-shot: recupera assinaturas que o webhook do DocuSeal perdeu.

Contexto:
  No rebrand BizCore → Bazarof, a URL de webhook configurada DENTRO do
  DocuSeal continuou apontando pra `https://api.bizcore.com.br/...`, domínio
  que não tem mais certificado válido. Resultado: 100% das entregas falharam
  com `SSLError` de 19/05/2026 a 27/08/2026 — 68 eventos, todos com
  `status=error` no SQLite do DocuSeal.

  Consequência: alunos assinaram o contrato de verdade, o DocuSeal registrou
  a assinatura e gerou o PDF assinado, mas o nosso banco nunca soube. Os
  contratos ficaram em SENT, sem `signed_at`, sem ativação, e o PDF assinado
  existia só dentro do volume do DocuSeal.

  A causa raiz foi corrigida (webhook apontando pra api.bazarof.com.br —
  ver infra/env.patch.md). Este script conserta o passado.

O que o script faz, por contrato com `docuseal_doc_id` preenchido:
  1. Lê `completed_at` e o e-mail do signatário no SQLite do DocuSeal.
     Sem conclusão registrada → pula (contrato realmente não foi assinado).
  2. Valida `signer_email == student.email` — MESMA regra fail-closed do
     webhook. O sign_url do DocuSeal é público por design, então sem essa
     checagem qualquer um com o link poderia ativar contrato de outro aluno.
  3. Grava `signed_at` = data REAL da assinatura no DocuSeal, não `utcnow()`.
     As assinaturas são de junho/julho — a data é o fato jurídico.
  4. Move o status pra ACTIVE, EXCETO se já estiver CANCELLED. Contrato
     cancelado foi decisão deliberada de alguém; o backfill registra que
     houve assinatura, mas não ressuscita o contrato. (Caso concreto: a
     aluna Giovanna assinou os contratos 26 e 28; o 26 foi cancelado e
     reativá-lo deixaria ela com dois contratos ativos e cobrança dupla.)
  5. Salva o PDF assinado + log de auditoria em /uploads e preenche
     `signed_pdf_path` (via contract_service.store_signed_documents).
  6. Preenche `student.cpf` com o CPF digitado no DocuSeal se ainda vazio —
     mesma lógica do webhook.

O que o script NÃO faz, de propósito:
  - NÃO envia e-mail. As assinaturas são de meses atrás; um "bem-vindo, seu
    contrato foi assinado" chegando agora confunde o aluno.
  - NÃO arquiva o template clonado no DocuSeal. Arquivar quebra links de
    assinatura ativos e não há ganho em mexer nisso retroativamente.

Uso:
  docker compose exec backend python -m scripts.backfill_signed_contracts
  docker compose exec backend python -m scripts.backfill_signed_contracts --apply

Idempotente: rodar 2x não causa efeito colateral. Contratos já com
`signed_at` E `signed_pdf_path` preenchidos são ignorados — o que permite
rodar de novo pra recuperar só o log de auditoria que o DocuSeal ainda não
tinha gerado na primeira passada.
"""
import sys
from datetime import datetime

from sqlmodel import Session, select

from app.database import engine
from app.models.contract import Contract, ContractStatus
from app.models.student import Student

# Contract tem FK pra tenants e users. Sem esses models registrados no
# metadata do SQLModel, o mapper não consegue resolver as foreign keys e
# qualquer session.get() estoura NoReferencedTableError. Import só pelo
# efeito colateral de registro.
from app.models.tenant import Tenant  # noqa: F401
from app.models.user import User  # noqa: F401

from app.services import contract_service
from app.services.docuseal import get_submission_completion, get_submission_cpf


def _process(session: Session, apply: bool) -> tuple[int, int]:
    """Retorna (n_atualizados, n_pulados_por_divergencia)."""
    contracts = session.exec(
        select(Contract)
        .where(Contract.docuseal_doc_id.is_not(None))
        .where(Contract.docuseal_doc_id != "")
        .order_by(Contract.id)
    ).all()

    changed = 0
    blocked = 0

    for contract in contracts:
        # Já totalmente reconciliado — nada a fazer.
        if contract.signed_at and contract.signed_pdf_path:
            continue

        completion = get_submission_completion(contract.docuseal_doc_id)
        if not completion:
            continue  # não assinado no DocuSeal
        completed_at, signer_email = completion

        student = session.get(Student, contract.student_id)
        student_email = (student.email or "").strip().lower() if student else ""

        # Fail-closed, igual ao webhook: sem e-mail dos dois lados batendo,
        # não ativamos nada.
        if not student_email or not signer_email or signer_email != student_email:
            print(
                f"  ⚠ contrato {contract.id}: BLOQUEADO por divergência de e-mail "
                f"(aluno={student_email or '—'} / assinou={signer_email or '—'})"
            )
            blocked += 1
            continue

        keeps_cancelled = contract.status == ContractStatus.CANCELLED
        new_status = contract.status if keeps_cancelled else ContractStatus.ACTIVE

        print(f"  contrato {contract.id} — {contract.title}")
        print(f"    aluno:       {student.full_name}")
        print(f"    assinou em:  {completed_at}  (submission {contract.docuseal_doc_id})")
        print(f"    status:      {contract.status.value} → {new_status.value}"
              + ("   [status preservado: cancelado deliberadamente]" if keeps_cancelled else ""))

        if apply:
            # Só grava signed_at se ainda estiver vazio. Contratos 10 e 12 já
            # tinham a data registrada (diferença de ~3s pro DocuSeal); não há
            # ganho em sobrescrever, e não sobrescrever mantém o script
            # inofensivo se rodar de novo.
            if not contract.signed_at:
                contract.signed_at = completed_at
            contract.status = new_status
            # updated_at = AGORA. A linha está sendo modificada neste momento;
            # jogá-lo pra completed_at reescreveria a história pra trás e
            # apagaria o registro de que os contratos 10 e 12 foram cancelados
            # DEPOIS de assinados.
            contract.updated_at = datetime.utcnow()

            signed_rel = contract_service.store_signed_documents(contract)
            if signed_rel:
                contract.signed_pdf_path = signed_rel
                print(f"    PDF assinado: {signed_rel}")
            else:
                print("    PDF assinado: ⚠ indisponível no DocuSeal")

            if student and not (student.cpf and student.cpf.strip()):
                cpf = get_submission_cpf(contract.docuseal_doc_id)
                if cpf:
                    student.cpf = cpf
                    session.add(student)
                    print(f"    CPF:         {cpf} (preenchido a partir do DocuSeal)")

            session.add(contract)
        else:
            print("    PDF assinado: será extraído do DocuSeal")

        print()
        changed += 1

    return changed, blocked


def run(apply: bool = False) -> None:
    mode = "APPLY" if apply else "DRY-RUN"
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print(f" Backfill de contratos assinados — webhook DocuSeal  [{mode}]")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n")

    with Session(engine) as session:
        changed, blocked = _process(session, apply)
        if apply and changed > 0:
            session.commit()

    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    if changed == 0:
        print(" Nenhum contrato para atualizar. Banco já está consistente.")
    elif apply:
        print(f" ✓ {changed} contratos reconciliados e commitados.")
    else:
        print(f" {changed} contratos serão reconciliados.")
        print(" Rodar de novo com --apply para executar.")
    if blocked:
        print(f" ⚠ {blocked} bloqueados por divergência de e-mail — revisar manualmente.")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")


if __name__ == "__main__":
    run(apply="--apply" in sys.argv)
