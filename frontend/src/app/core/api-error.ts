import { HttpErrorResponse } from '@angular/common/http';

/** The request never got an answer, or the server asked us to try again. */
export function isRetryable(error: unknown): boolean {
    if (!(error instanceof HttpErrorResponse)) return true;
    return error.status === 0 || error.status === 408 || error.status === 429 || error.status >= 500;
}

/** A message worth showing to a person, from an API or JavaScript error. */
export function errorMessage(error: any, fallback: string): string {
    const detail = error?.error?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail[0]?.msg) return detail[0].msg;
    if (error instanceof HttpErrorResponse) return error.status === 0 ? 'No connection to the server' : fallback;
    return error?.message || fallback;
}
