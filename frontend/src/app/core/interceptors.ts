import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, throwError } from 'rxjs';

import { environment } from '@env/environment';
import { NetworkService } from './services/network.service';
import { SessionService } from './services/session.service';

/** Adds the sign-in to API requests, and signs out when the API no longer accepts it. */
export const authInterceptor: HttpInterceptorFn = (req, next) => {
    // Tip-offs must reach the server without anything that says who is signed in
    const isAnonymous = !req.url.startsWith(environment.apiUrl) || req.url.startsWith(`${environment.apiUrl}/tip-offs/`);
    const session = inject(SessionService);
    const token = session.token();
    if (isAnonymous || !token) return next(req);

    return next(req.clone({ setHeaders: { Authorization: `Bearer ${token}` } })).pipe(
        catchError((error: HttpErrorResponse) => {
            if (error.status === 401 && session.token() === token) session.end();
            return throwError(() => error);
        })
    );
};

/** Fails API writes at once while offline. New reports wait in the outbox instead. */
export const offlineInterceptor: HttpInterceptorFn = (req, next) => {
    if (req.method === 'GET' || !req.url.startsWith(environment.apiUrl) || inject(NetworkService).isOnline()) {
        return next(req);
    }
    return throwError(() => new HttpErrorResponse({ status: 0, statusText: 'Offline', url: req.url }));
};
