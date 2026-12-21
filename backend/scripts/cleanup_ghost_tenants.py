"""
Limpeza manual de escolas "fantasma" (mesma rotina da task diária do beat,
app.worker.tasks.cleanup_ghost_tenants). Critério completo em
app/services/ghost_tenant_cleanup.py.

Uso:
    # Só lista o que seria apagado (não altera nada):
    docker exec bizcore_worker python scripts/cleanup_ghost_tenants.py --dry-run

    # Apaga de verdade (pede confirmação):
    docker exec -it bizcore_worker python scripts/cleanup_ghost_tenants.py

    # Outro corte de idade:
    ... cleanup_ghost_tenants.py --dry-run --min-age-days 14
"""
import argparse
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.ghost_tenant_cleanup import (  # noqa: E402
    DEFAULT_MIN_AGE_DAYS,
    cleanup_ghost_tenants,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def main() -> int:
    parser = argparse.ArgumentParser(description="Apaga escolas fantasma (nunca verificadas/logadas).")
    parser.add_argument("--dry-run", action="store_true", help="só lista, não apaga")
    parser.add_argument("--min-age-days", type=int, default=DEFAULT_MIN_AGE_DAYS)
    parser.add_argument("--yes", action="store_true", help="não pede confirmação")
    args = parser.parse_args()

    preview = cleanup_ghost_tenants(dry_run=True, min_age_days=args.min_age_days)
    for t in preview["tenants"]:
        print(f"  id={t['id']:<6} subdomain={t['subdomain']:<30} criado_em={t['created_at']}")
    print(f"{preview['found']} escola(s) fantasma (criadas antes de {preview['cutoff']} UTC).")

    if args.dry_run or not preview["found"]:
        return 0
    if not args.yes and input("Apagar essas escolas? Digite 'apagar': ").strip() != "apagar":
        print("Cancelado.")
        return 1

    result = cleanup_ghost_tenants(dry_run=False, min_age_days=args.min_age_days)
    print(f"{result['deleted']} apagada(s), {result['skipped']} pulada(s).")
    for t in result["skipped_tenants"]:
        print(f"  pulada: id={t['id']} subdomain={t['subdomain']} motivo={t['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
