import { HttpInterceptorFn, HttpErrorResponse } from '@angular/common/http';
import { inject } from '@angular/core';
import { throwError } from 'rxjs';

import { NetworkService } from '../services/network.service';
import { environment } from '@env/environment';

/**
 * Fail API writes immediately while offline. The services that support offline
 * use (reports and validations) keep their own queue and retry later. Reads still
 * go through, because the service worker may have a cached copy.
 */
export const offlineInterceptor: HttpInterceptorFn = (req, next) => {
    const network = inject(NetworkService);

    if (req.method !== 'GET' && req.url.startsWith(environment.apiUrl) && !network.isOnline()) {
        return throwError(() => new HttpErrorResponse({
            error: { detail: 'You are offline' },
            status: 0,
            statusText: 'Offline',
            url: req.url
        }));
    }

    return next(req);
};
