import { api } from './client';

export interface ContractModalityRead {
  id: number;
  tenant_id: number;
  label: string;
  is_active: boolean;
  sort_order: number;
  created_at: string;
  updated_at: string;
}

export interface ContractModalityCreate {
  label: string;
  is_active?: boolean;
  sort_order?: number;
}

export interface ContractModalityUpdate {
  label?: string;
  is_active?: boolean;
  sort_order?: number;
}

export function listModalities(): Promise<ContractModalityRead[]> {
  return api.get('/api/v1/contract-modalities/');
}

export function createModality(payload: ContractModalityCreate): Promise<ContractModalityRead> {
  return api.post('/api/v1/contract-modalities/', payload);
}

export function updateModality(id: number, payload: ContractModalityUpdate): Promise<ContractModalityRead> {
  return api.patch(`/api/v1/contract-modalities/${id}`, payload);
}

export function deleteModality(id: number): Promise<void> {
  return api.del(`/api/v1/contract-modalities/${id}`);
}
