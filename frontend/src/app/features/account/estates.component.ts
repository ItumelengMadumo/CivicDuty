import { Component, inject } from '@angular/core';
import { Router, RouterLink } from '@angular/router';

import { errorMessage } from '../../core/api-error';
import { ROLES } from '../../core/models';
import { SessionService } from '../../core/services/session.service';
import { ToastService } from '../../core/services/toast.service';

/** Choosing between estates, for managing agents and anyone else with several. */
@Component({
    selector: 'app-estates',
    standalone: true,
    imports: [RouterLink],
    template: `
    <div class="page narrow">
      <h1>Your estates</h1>
      @for (membership of session.profile()?.memberships; track membership.id) {
        <button class="btn" (click)="open(membership.estate.id)">{{ membership.estate.name }}, {{ roles[membership.role].label }}</button>
      } @empty {
        <p>You don't belong to an estate yet. Open the invitation link from your estate's manager to join one.</p>
      }
      @if (session.profile()?.is_platform_admin) { <a class="btn" routerLink="/platform">Platform admin</a> }
      <button class="btn danger" (click)="session.end()">Sign out</button>
    </div>
  `
})
export class EstatesComponent {
    session = inject(SessionService);
    private router = inject(Router);
    private toast = inject(ToastService);
    readonly roles = ROLES;

    async open(id: string): Promise<void> {
        try {
            await this.session.openEstate(id);
            await this.router.navigateByUrl('/reports');
        } catch (error) {
            this.toast.error(errorMessage(error, 'Could not open this estate'));
        }
    }
}
