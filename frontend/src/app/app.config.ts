import { APP_INITIALIZER, ApplicationConfig, isDevMode } from '@angular/core';
import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { provideAnimations } from '@angular/platform-browser/animations';
import { provideRouter, withComponentInputBinding } from '@angular/router';
import { provideServiceWorker } from '@angular/service-worker';

import { routes } from './app.routes';
import { authInterceptor, offlineInterceptor } from './core/interceptors';
import { SessionService } from './core/services/session.service';

export const appConfig: ApplicationConfig = {
    providers: [
        provideRouter(routes, withComponentInputBinding()),
        provideHttpClient(withInterceptors([authInterceptor, offlineInterceptor])),
        provideAnimations(),
        // Route guards need to know who is signed in before the first navigation
        {
            provide: APP_INITIALIZER,
            useFactory: (session: SessionService) => () => session.initialize(),
            deps: [SessionService],
            multi: true
        },
        provideServiceWorker('ngsw-worker.js', {
            enabled: !isDevMode(),
            registrationStrategy: 'registerWhenStable:30000'
        })
    ]
};
