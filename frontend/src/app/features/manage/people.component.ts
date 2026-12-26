import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';

import { errorMessage } from '../../core/api-error';
import { Invitation, Member, ROLES, Role, keys } from '../../core/models';
import { ApiService } from '../../core/services/api.service';
import { SessionService } from '../../core/services/session.service';
import { ToastService } from '../../core/services/toast.service';
import { InvitationLinkComponent } from '../../shared/components/invitation-link.component';

@Component({
    selector: 'app-people',
    standalone: true,
    imports: [FormsModule, RouterLink, InvitationLinkComponent],
    template: `
    <div class="page">
      <a class="back" routerLink="/manage">← Manage</a>
      <h1>People</h1>
      @if (error()) { <p class="error">{{ error() }}</p> }

      @if (session.isManager()) {
        <form class="card" ngNativeValidate (ngSubmit)="invite()">
          <h2>Invite someone</h2>
          <label class="field">Who is it for? <input name="label" [(ngModel)]="label" maxlength="150" placeholder="Sipho, night shift" /></label>
          <label class="field">Role
            <select name="role" [(ngModel)]="role">@for (option of roleOptions; track option) { <option [value]="option">{{ roles[option].label }}</option> }</select>
            <small>{{ roles[role].help }}</small>
          </label>
          <label class="field">Unit
            <select name="unit" [(ngModel)]="unitId">
              <option value="">None</option>
              @for (unit of session.setup()?.units; track unit.id) { @if (unit.is_active) { <option [value]="unit.id">{{ unit.name }}</option> } }
            </select>
          </label>
          <button class="btn primary">Create invitation link</button>
        </form>
        @for (invitation of invitations(); track invitation.id) {
          <section class="card">
            <app-invitation-link [invitation]="invitation" />
            <button class="btn small danger" (click)="cancel(invitation)">Cancel invitation</button>
          </section>
        }
      }

      @for (member of members(); track member.id) {
        <section class="card" [class.off]="!member.is_active">
          <div class="row wrap">
            <strong class="grow">{{ member.user.display_name }}</strong>
            @if (member.handles_tip_offs) { <span class="badge">Reads tip-offs</span> }
            @if (!member.is_active) { <span class="badge">No access</span> }
          </div>
          <span class="muted">{{ member.user.email }}@if (member.unit) { · {{ member.unit.name }}}</span>
          @if (session.isManager()) {
            <div class="row wrap">
              <select class="grow" [attr.aria-label]="'Role of ' + member.user.display_name" [ngModel]="member.role" (ngModelChange)="update(member, { role: $event })" [disabled]="!member.is_active">
                @for (option of roleOptions; track option) { <option [value]="option">{{ roles[option].label }}</option> }
              </select>
              @if (member.is_active && (member.role === 'manager' || member.role === 'director')) {
                <button class="btn small" (click)="update(member, { handles_tip_offs: !member.handles_tip_offs })">{{ member.handles_tip_offs ? 'Stop reading tip-offs' : 'Let them read tip-offs' }}</button>
              }
              <button class="btn small" [class.danger]="member.is_active" (click)="setActive(member)">{{ member.is_active ? 'End access' : 'Restore access' }}</button>
            </div>
          } @else { <span>{{ roles[member.role].label }}</span> }
        </section>
      }
    </div>
  `
})
export class PeopleComponent implements OnInit {
    private api = inject(ApiService);
    private toast = inject(ToastService);
    session = inject(SessionService);

    readonly roles = ROLES;
    readonly roleOptions = keys(ROLES);
    members = signal<Member[]>([]);
    invitations = signal<Invitation[]>([]);
    error = signal('');
    label = '';
    role: Role = 'member';
    unitId = '';

    async ngOnInit(): Promise<void> {
        try {
            await this.load();
        } catch (error) {
            this.error.set(errorMessage(error, 'Could not load the people'));
        }
    }

    private async load(): Promise<void> {
        this.members.set(await this.api.get(this.session.estatePath('/members')));
        if (this.session.isManager()) this.invitations.set(await this.api.get(this.session.estatePath('/invitations')));
    }

    invite(): Promise<void> {
        return this.run(async () => {
            await this.api.post(this.session.estatePath('/invitations'), {
                role: this.role, unit_id: this.unitId || null, label: this.label.trim() || null
            });
            this.label = '';
        });
    }

    cancel(invitation: Invitation): Promise<void> {
        return this.run(() => this.api.delete(this.session.estatePath(`/invitations/${invitation.id}`)));
    }

    async setActive(member: Member): Promise<void> {
        if (member.is_active && !confirm(`End ${member.user.display_name}'s access to this estate?`)) return;
        await this.update(member, { is_active: !member.is_active });
    }

    update(member: Member, changes: Partial<Pick<Member, 'role' | 'handles_tip_offs' | 'is_active'>>): Promise<void> {
        return this.run(async () => {
            await this.api.patch(this.session.estatePath(`/members/${member.id}`), changes);
            // It may be the manager's own role, or decide whether tip-offs are open
            await this.session.refresh();
            this.toast.success('Saved');
        });
    }

    private async run(action: () => Promise<unknown>): Promise<void> {
        try {
            await action();
        } catch (error) {
            this.toast.error(errorMessage(error, 'That did not work'));
        }
        await this.load().catch(() => undefined); // Also puts a refused change back on screen
    }
}
