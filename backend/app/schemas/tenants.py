import json
from typing import Any, Optional

from pydantic import BaseModel, field_validator


class TenantUpdateRequest(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    logo_url: Optional[str] = None

    razao_social: Optional[str] = None
    cnpj: Optional[str] = None

    address_zip: Optional[str] = None
    address_street: Optional[str] = None
    address_number: Optional[str] = None
    address_neighborhood: Optional[str] = None
    address_complement: Optional[str] = None
    address_city: Optional[str] = None
    address_state: Optional[str] = None
    business_hours: Optional[str] = None  # JSON array de {weekday, open, close}

    @field_validator('business_hours', mode='before')
    @classmethod
    def validate_business_hours(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        # aceita lista Python (do JSON body) ou string JSON já serializada
        if isinstance(v, list):
            for item in v:
                wd = item.get('weekday')
                if not isinstance(wd, int) or not (0 <= wd <= 6):
                    raise ValueError(f"weekday inválido: {wd!r}. Use 0 (Seg) a 6 (Dom).")
                for key in ('open', 'close'):
                    t = item.get(key, '')
                    parts = t.split(':')
                    if len(parts) < 2 or not all(p.isdigit() for p in parts[:2]):
                        raise ValueError(f"{key!r} inválido: {t!r}. Use formato HH:MM.")
            return json.dumps(v)
        if isinstance(v, str):
            return v
        raise ValueError("business_hours deve ser lista ou string JSON.")
