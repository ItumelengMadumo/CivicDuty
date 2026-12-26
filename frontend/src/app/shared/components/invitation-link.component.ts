import { Component, Input, signal } from '@angular/core';

import { Invitation, ROLES } from '../../core/models';
import { appLink, copyLink } from '../copy-link';

/** An invitation with its link, ready to copy into WhatsApp or an email. */
@Component({
    selector: 'app-invitation-link',
    standalone: true,
    template: `
    <div class="stack">
      <strong>{{ invitation.label || roles[invitation.role].label }}</strong>
      <span class="muted">{{ roles[invitation.role].label }}@if (invitation.unit) {, {{ invitation.unit.name }}}. Works once, until {{ expires }}.</span>
      <div class="row">
        <input class="grow" readonly [value]="link(path)" aria-label="Invitation link" />
        <button class="btn" (click)="copy()">{{ copied() ? 'Copied' : 'Copy' }}</button>
      </div>
    </div>
  `
})
export class InvitationLinkComponent {
    @Input({ required: true }) invitation!: Invitation;
    readonly roles = ROLES;
    readonly link = appLink;
    copied = signal(false);

    get path(): string {
        return `/join/${this.invitation.code}`;
    }

    get expires(): string {
        return new Date(this.invitation.expires_at).toLocaleDateString();
    }

    async copy(): Promise<void> {
        this.copied.set(await copyLink(this.path));
    }
}
