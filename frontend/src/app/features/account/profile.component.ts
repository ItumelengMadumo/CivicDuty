import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';

import { errorMessage } from '../../core/api-error';
import { ROLES } from '../../core/models';
import { ApiService } from '../../core/services/api.service';
import { SessionService } from '../../core/services/session.service';
import { ToastService } from '../../core/services/toast.service';

@Component({
    selector: 'app-profile',
    standalone: true,
    imports: [FormsModule, RouterLink],
    template: `
    <div class="page">
      <h1>{{ session.profile()?.display_name }}</h1>
      <p class="muted">{{ session.profile()?.email }}</p>

      @if (session.membership(); as membership) {
        <section class="card">
          <h2>{{ membership.estate.name }}</h2>
          <p>{{ roles[membership.role].label }}@if (membership.unit) {, {{ membership.unit.name }}}</p>
          <div class="row wrap">
            @if (session.profile()!.memberships.length > 1) { <a class="btn small" routerLink="/estates">Switch estate</a> }
            @if (session.setup()?.takes_tip_offs) { <a class="btn small" [routerLink]="['/tip-off', session.setup()!.tip_off_code]">Send a confidential tip-off</a> }
          </div>
        </section>
      }
      @if (session.profile()?.is_platform_admin) { <a class="btn" routerLink="/platform">Platform admin</a> }

      <label class="card check"><span><input type="checkbox" [checked]="isDark()" (change)="toggleTheme()" /> Dark theme</span></label>

      <details class="card">
        <summary>Change password</summary>
        <form class="stack" ngNativeValidate (ngSubmit)="changePassword()">
          <label class="field">Current password <input type="password" name="current" [(ngModel)]="current" autocomplete="current-password" required /></label>
          <label class="field">New password <input type="password" name="new" [(ngModel)]="replacement" autocomplete="new-password" minlength="8" maxlength="72" required /></label>
          <button class="btn primary">Change password</button>
        </form>
      </details>

      <button class="btn danger" (click)="session.end()">Sign out</button>
    </div>
  `
})
export class ProfileComponent {
    session = inject(SessionService);
    private api = inject(ApiService);
    private toast = inject(ToastService);

    readonly roles = ROLES;
    isDark = signal(document.documentElement.dataset['theme'] === 'dark');
    current = '';
    replacement = '';

    toggleTheme(): void {
        this.isDark.update(v => !v);
        const theme = this.isDark() ? 'dark' : 'light';
        document.documentElement.dataset['theme'] = theme;
        localStorage.setItem('theme', theme);
    }

    async changePassword(): Promise<void> {
        try {
            await this.api.post('/auth/password', { current_password: this.current, new_password: this.replacement });
            this.current = this.replacement = '';
            this.toast.success('Password changed');
        } catch (error) {
            this.toast.error(errorMessage(error, 'Could not change your password'));
        }
    }
}
