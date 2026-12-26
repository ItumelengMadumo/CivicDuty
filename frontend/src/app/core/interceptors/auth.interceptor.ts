import { HttpInterceptorFn, HttpRequest, HttpHandlerFn, HttpErrorResponse } from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, throwError } from 'rxjs';

import { AuthService } from '../services/auth.service';
import { environment } from '@env/environment';

export const authInterceptor: HttpInterceptorFn = (req: HttpRequest<unknown>, next: HttpHandlerFn) => {
    const authService = inject(AuthService);

    // Only add token to API requests
    if (!req.url.startsWith(environment.apiUrl)) {
        return next(req);
    }

    // Skip auth for public endpoints
    const publicEndpoints = ['/auth/anonymous', '/auth/login', '/auth/register', '/health'];
    if (publicEndpoints.some(endpoint => req.url.includes(endpoint))) {
        return next(req);
    }

    const token = authService.token();

    if (token) {
        req = req.clone({
            setHeaders: {
                Authorization: `Bearer ${token}`
            }
        });
    }

    return next(req).pipe(
        catchError((error: HttpErrorResponse) => {
            // Refreshing needs a valid token, so an expired session has to start again
            if (error.status === 401 && authService.token() === token) {
                authService.logout();
            }
            return throwError(() => error);
        })
    );
};
