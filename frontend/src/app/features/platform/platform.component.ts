import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

import { errorMessage } from '../../core/api-error';
import { Estate, Invitation } from '../../core/models';
import { ApiService } from '../../core/services/api.service';
import { ToastService } from '../../core/services/toast.service';
import { InvitationLinkComponent } from '../../shared/components/invitation-link.component';

/** For whoever runs CivicDuty: adding customers and inviting their first manager. */
@Component({
    selector: 'app-platform',
    standalone: true,
    imports: [FormsModule, InvitationLinkComponent],
    template: `
    <div class="page">
      <h1>Estates on this platform</h1>
      @if (invitation(); as invitation) {
        <section class="notice stack">
          <p>Send this link to the manager of {{ invitedTo() }}.</p>
          <app-invitation-link [invitation]="invitation" />
        </section>
      }
      @for (estate of estates(); track estate.id) {
        <section class="card" [class.off]="!estate.is_active">
          <div class="row wrap"><h2 class="grow">{{ estate.name }}</h2>@if (!estate.is_active) { <span class="badge">Suspended</span> }</div>
          <div class="row wrap">
            <button class="btn small" (click)="invite(estate)">Invite a manager</button>
            <button class="btn small" (click)="setActive(estate)">{{ estate.is_active ? 'Suspend' : 'Restore' }}</button>
          </div>
        </section>
      } @empty { <p class="muted">No estates yet.</p> }
      <form class="card" ngNativeValidate (ngSubmit)="add()">
        <h2>Add an estate</h2>
        <label class="field">Name <input name="name" [(ngModel)]="name" minlength="2" maxlength="150" required /></label>
        <label class="field">What its governing body is called <input name="body" [(ngModel)]="bodyName" maxlength="100" required /></label>
        <button class="btn primary">Add estate</button>
      </form>
    </div>
  `
})
export class PlatformComponent implements OnInit {
    private api = inject(ApiService);
    private toast = inject(ToastService);

    estates = signal<Estate[]>([]);
    invitation = signal<Invitation | null>(null);
    invitedTo = signal('');
    name = '';
    bodyName = "Property owners' association";

    ngOnInit(): Promise<void> {
        return this.run(async () => undefined);
    }

    add(): Promise<void> {
        return this.run(async () => {
            const created = await this.api.post<{ estate: Estate; manager_invitation: Invitation }>(
                '/platform/estates', { name: this.name, body_name: this.bodyName });
            this.showInvitation(created.estate, created.manager_invitation);
            this.name = '';
        });
    }

    invite(estate: Estate): Promise<void> {
        return this.run(async () =>
            this.showInvitation(estate, await this.api.post(`/platform/estates/${estate.id}/manager-invitation`)));
    }

    setActive(estate: Estate): Promise<void> {
        return this.run(() => this.api.patch(`/platform/estates/${estate.id}`, { is_active: !estate.is_active }));
    }

    private showInvitation(estate: Estate, invitation: Invitation): void {
        this.invitedTo.set(estate.name);
        this.invitation.set(invitation);
        window.scrollTo(0, 0);
    }

    private async run(action: () => Promise<unknown>): Promise<void> {
        try {
            await action();
            this.estates.set(await this.api.get('/platform/estates'));
        } catch (error) {
            this.toast.error(errorMessage(error, 'That did not work'));
        }
    }
}
