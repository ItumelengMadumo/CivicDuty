import { DatePipe } from '@angular/common';
import { Component, Input, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';

import { errorMessage } from '../../core/api-error';
import { TIP_OFF_STATUSES, TipOffDetail, TipOffStatus, keys } from '../../core/models';
import { ApiService } from '../../core/services/api.service';
import { SessionService } from '../../core/services/session.service';
import { ToastService } from '../../core/services/toast.service';
import { TipOffMessagesComponent } from '../../shared/components/tip-off-messages.component';

@Component({
    selector: 'app-tip-off-detail',
    standalone: true,
    imports: [DatePipe, FormsModule, RouterLink, TipOffMessagesComponent],
    template: `
    <div class="page">
      <a class="back" routerLink="/tip-offs">← Tip-offs</a>
      @if (error()) { <p class="error">{{ error() }}</p> }
      @if (tipOff(); as t) {
        <h1>{{ t.subject }}</h1>
        <p class="muted">Received {{ t.received_on | date:'d MMM y' }} · {{ statuses[t.status] }}</p>
        <app-tip-off-messages [messages]="t.messages" />
        <form class="card" ngNativeValidate (ngSubmit)="reply()">
          <h2>Reply to the sender</h2>
          <label class="field">Message <textarea name="body" [(ngModel)]="body" maxlength="10000" required></textarea>
            <small>They see your name. Don't ask who they are.</small></label>
          <button class="btn primary" [disabled]="busy()">Send reply</button>
        </form>
        <form class="card" ngNativeValidate (ngSubmit)="update()">
          <h2>Progress</h2>
          <label class="field">Status
            <select name="status" [(ngModel)]="status">
              @for (option of options; track option) { <option [value]="option">{{ statuses[option] }}</option> }
            </select>
          </label>
          <label class="field">Outcome <textarea name="outcome" [(ngModel)]="outcome" maxlength="5000"></textarea>
            <small>Needed to close the case. The sender can read it.</small></label>
          <button class="btn primary" [disabled]="busy()">Save</button>
        </form>
      }
    </div>
  `
})
export class TipOffDetailComponent implements OnInit {
    @Input() id!: string;

    private api = inject(ApiService);
    private session = inject(SessionService);
    private toast = inject(ToastService);

    readonly statuses = TIP_OFF_STATUSES;
    readonly options = keys(TIP_OFF_STATUSES);
    tipOff = signal<TipOffDetail | null>(null);
    error = signal('');
    busy = signal(false);
    body = '';
    status: TipOffStatus = 'received';
    outcome = '';

    private get path(): string {
        return this.session.estatePath(`/tip-offs/${this.id}`);
    }

    async ngOnInit(): Promise<void> {
        try {
            const tipOff = await this.api.get<TipOffDetail>(this.path);
            this.status = tipOff.status;
            this.outcome = tipOff.outcome ?? '';
            this.tipOff.set(tipOff);
        } catch (error) {
            this.error.set(errorMessage(error, 'Could not load this tip-off'));
        }
    }

    reply(): Promise<void> {
        return this.run(async () => {
            this.tipOff.set(await this.api.post(`${this.path}/messages`, { body: this.body }));
            this.body = '';
            this.toast.success('Reply sent');
        });
    }

    update(): Promise<void> {
        const outcome = this.outcome.trim();
        return this.run(async () => {
            this.tipOff.set(await this.api.patch(this.path, { status: this.status, ...(outcome ? { outcome } : {}) }));
            this.toast.success('Saved');
        });
    }

    private async run(action: () => Promise<void>): Promise<void> {
        this.busy.set(true);
        try {
            await action();
        } catch (error) {
            this.toast.error(errorMessage(error, 'That did not work'));
        } finally {
            this.busy.set(false);
        }
    }
}
