import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

import { errorMessage } from '../../core/api-error';
import { TIP_OFF_STATUSES, TipOffCase } from '../../core/models';
import { ApiService } from '../../core/services/api.service';
import { TipOffMessagesComponent } from '../../shared/components/tip-off-messages.component';

/** Where the sender of a tip-off reads replies. */
@Component({
    selector: 'app-case',
    standalone: true,
    imports: [FormsModule, TipOffMessagesComponent],
    template: `
    <div class="page">
      @if (found(); as found) {
        <h1>{{ found.subject }}</h1>
        <p class="muted">{{ found.estate_name }} · {{ statuses[found.status] }}</p>
        @if (found.outcome) { <div class="notice"><strong>Outcome</strong><p class="wrap-text">{{ found.outcome }}</p></div> }
        @if (!found.has_reader && found.status !== 'closed') {
          <div class="notice warn">Everyone who could read this has left or changed role. You may want to send it again, or go to an outside body.</div>
        }
        <app-tip-off-messages [messages]="found.messages" [isReporter]="true" />
        @if (found.status !== 'closed') {
          <form class="stack" ngNativeValidate (ngSubmit)="reply()">
            <label class="field">Add to it <textarea name="body" [(ngModel)]="body" maxlength="10000" required></textarea></label>
            <button class="btn primary" [disabled]="busy()">Send</button>
          </form>
        }
        <button class="btn" (click)="close()">Close this case on my screen</button>
      } @else {
        <h1>Follow up on a tip-off</h1>
        <form class="stack" ngNativeValidate (ngSubmit)="open()">
          <label class="field">Case code <input name="code" [(ngModel)]="code" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="XXXX-XXXX-XXXX-XXXX" required /></label>
          <button class="btn primary" [disabled]="busy()">Open case</button>
        </form>
      }
      @if (error()) { <p class="error" role="alert">{{ error() }}</p> }
    </div>
  `
})
export class CaseComponent {
    private api = inject(ApiService);
    readonly statuses = TIP_OFF_STATUSES;

    found = signal<TipOffCase | null>(null);
    error = signal('');
    busy = signal(false);
    code = '';
    body = '';

    open(): Promise<void> {
        return this.load('/tip-offs/case', { case_code: this.code });
    }

    reply(): Promise<void> {
        return this.load('/tip-offs/case/messages', { case_code: this.code, body: this.body });
    }

    close(): void {
        this.code = this.body = '';
        this.found.set(null);
    }

    private async load(path: string, body: object): Promise<void> {
        this.busy.set(true);
        this.error.set('');
        try {
            this.found.set(await this.api.post<TipOffCase>(path, body));
            this.body = '';
        } catch (error) {
            this.error.set(errorMessage(error, 'That did not work'));
        } finally {
            this.busy.set(false);
        }
    }
}
