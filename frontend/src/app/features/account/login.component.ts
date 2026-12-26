import { Component, Input, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';

import { errorMessage } from '../../core/api-error';
import { SessionService } from '../../core/services/session.service';

@Component({
    selector: 'app-login',
    standalone: true,
    imports: [FormsModule, RouterLink],
    template: `
    <div class="page narrow">
      <h1>Sign in to CivicDuty</h1>
      <form class="stack" ngNativeValidate (ngSubmit)="submit()">
        <label class="field">Email <input type="email" name="email" [(ngModel)]="email" autocomplete="username" required /></label>
        <label class="field">Password <input type="password" name="password" [(ngModel)]="password" autocomplete="current-password" required /></label>
        @if (error()) { <p class="error" role="alert">{{ error() }}</p> }
        <button class="btn primary" [disabled]="busy()">Sign in</button>
      </form>
      <p class="muted">New here? Ask your estate's manager for an invitation link.</p>
      <p class="muted">Sent a tip-off? <a class="back" routerLink="/case">Follow it up with your case code</a></p>
    </div>
  `
})
export class LoginComponent {
    /** Where to go afterwards */
    @Input() next?: string;

    private session = inject(SessionService);
    private router = inject(Router);

    email = '';
    password = '';
    busy = signal(false);
    error = signal('');

    async submit(): Promise<void> {
        this.busy.set(true);
        this.error.set('');
        try {
            await this.session.signIn(this.email, this.password);
            await this.router.navigateByUrl(this.next?.startsWith('/') ? this.next : '/reports');
        } catch (error) {
            this.error.set(errorMessage(error, 'Could not sign in'));
        } finally {
            this.busy.set(false);
        }
    }
}
