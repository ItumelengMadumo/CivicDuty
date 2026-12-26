import { Component, Input, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';

import { errorMessage } from '../../core/api-error';
import { ROLES, Role } from '../../core/models';
import { ApiService } from '../../core/services/api.service';
import { SessionService } from '../../core/services/session.service';

@Component({
    selector: 'app-join',
    standalone: true,
    imports: [FormsModule, RouterLink],
    template: `
    <div class="page narrow">
      @if (invitation(); as invitation) {
        <h1>Join {{ invitation.estate_name }}</h1>
        <p>You are invited as <strong>{{ roles[invitation.role].label }}</strong>@if (invitation.unit_name) { for {{ invitation.unit_name }}}.
          <span class="muted">{{ roles[invitation.role].help }}</span></p>
        @if (session.profile(); as profile) {
          <p>You are signed in as {{ profile.display_name }} ({{ profile.email }}).</p>
          <button class="btn primary" [disabled]="busy()" (click)="accept()">Join with this account</button>
          <button class="btn" (click)="session.end()">Use another account</button>
        } @else {
          <form class="stack" ngNativeValidate (ngSubmit)="register()">
            <label class="field">Your name <input name="name" [(ngModel)]="name" autocomplete="name" minlength="2" maxlength="100" required /></label>
            <label class="field">Email <input type="email" name="email" [(ngModel)]="email" autocomplete="username" required /></label>
            <label class="field">Password <input type="password" name="password" [(ngModel)]="password" autocomplete="new-password" minlength="8" maxlength="72" required />
              <small>At least 8 characters</small></label>
            <button class="btn primary" [disabled]="busy()">Create account and join</button>
          </form>
          <p class="muted">Already have an account? <a class="back" routerLink="/login" [queryParams]="{ next: '/join/' + code }">Sign in first</a></p>
        }
      }
      @if (error()) { <p class="error" role="alert">{{ error() }}</p> }
    </div>
  `
})
export class JoinComponent implements OnInit {
    @Input() code!: string;

    private api = inject(ApiService);
    private router = inject(Router);
    session = inject(SessionService);

    readonly roles = ROLES;
    invitation = signal<{ estate_name: string; role: Role; unit_name: string | null } | null>(null);
    busy = signal(false);
    error = signal('');
    name = '';
    email = '';
    password = '';

    async ngOnInit(): Promise<void> {
        try {
            this.invitation.set(await this.api.get(`/invitations/${this.code}`));
        } catch (error) {
            this.error.set(errorMessage(error, 'Could not open this invitation'));
        }
    }

    accept(): Promise<void> {
        return this.join(async () => {
            const before = new Set(this.session.profile()!.memberships.map(m => m.id));
            await this.api.post(`/invitations/${this.code}/accept`);
            await this.session.refresh();
            const joined = this.session.profile()!.memberships.find(m => !before.has(m.id));
            if (joined) await this.session.openEstate(joined.estate.id);
        });
    }

    register(): Promise<void> {
        return this.join(() =>
            this.session.register(this.code, { email: this.email, password: this.password, display_name: this.name }));
    }

    private async join(action: () => Promise<void>): Promise<void> {
        this.busy.set(true);
        this.error.set('');
        try {
            await action();
            await this.router.navigateByUrl('/reports');
        } catch (error) {
            this.error.set(errorMessage(error, 'Could not join'));
        } finally {
            this.busy.set(false);
        }
    }
}
