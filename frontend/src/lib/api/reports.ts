import { apiFetchBlob } from './client';

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function triggerDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

// ---------------------------------------------------------------------------
// Funções de download
// ---------------------------------------------------------------------------

export async function downloadFinancialReport(
  year: number,
  month: number,
  format: 'pdf' | 'csv' = 'pdf',
): Promise<void> {
  const { blob, filename } = await apiFetchBlob(
    `/api/v1/reports/financial?year=${year}&month=${month}&format=${format}`,
  );
  triggerDownload(blob, filename);
}

export async function downloadStudentsReport(format: 'csv' = 'csv'): Promise<void> {
  const { blob, filename } = await apiFetchBlob(
    `/api/v1/reports/students?format=${format}`,
  );
  triggerDownload(blob, filename);
}

export async function downloadAttendanceReport(
  start: string,
  end: string,
  format: 'pdf' | 'csv' = 'pdf',
): Promise<void> {
  const { blob, filename } = await apiFetchBlob(
    `/api/v1/reports/attendance?start=${start}&end=${end}&format=${format}`,
  );
  triggerDownload(blob, filename);
}
