import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';

import { SessionService } from './services/session.service';

export const signedIn: CanActivateFn = (_route, state) =>
    !!inject(SessionService).token() || inject(Router).createUrlTree(['/login'], { queryParams: { next: state.url } });

/** Lets members of an estate through, if they also pass the check. The API enforces the same rules. */
export function member(check: (session: SessionService) => boolean = () => true): CanActivateFn {
    return (route, state) => {
        const session = inject(SessionService);
        const router = inject(Router);
        if (!session.token()) return signedIn(route, state);
        if (!session.membership()) return router.createUrlTree(['/estates']);
        return check(session) || router.createUrlTree(['/reports']);
    };
}

export const platformAdmin: CanActivateFn = (route, state) => {
    const session = inject(SessionService);
    if (!session.token()) return signedIn(route, state);
    return !!session.profile()?.is_platform_admin || inject(Router).createUrlTree(['/reports']);
};
