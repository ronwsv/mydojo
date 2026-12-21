from datetime import datetime
from typing import Optional


def fmt_utc_z(v: Optional[datetime]) -> Optional[str]:
    """Serializa datetime naive (UTC do banco) como ISO com sufixo Z.

    Sem o Z, o navegador parseia como horário local — em servidores rodando
    em UTC isso desloca o horário em relação ao fuso real do usuário.
    """
    if v is None:
        return None
    return v.strftime("%Y-%m-%dT%H:%M:%SZ")
