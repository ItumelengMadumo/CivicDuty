import { Component, Input, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';

import { errorMessage } from '../../core/api-error';
import { ROLES, TipOffForm } from '../../core/models';
import { ApiService } from '../../core/services/api.service';

/** Sending a tip-off. What is typed here is never saved on the device. */
@Component({
    selector: 'app-send-tip-off',
    standalone: true,
    imports: [FormsModule, RouterLink],
    template: `
    <div class="page">
      @if (caseCode()) {
        <h1>Your tip-off was sent</h1>
        <div class="notice warn stack">
          <p>Write down this case code. It is the only way to read replies, and nobody can recover it for you.</p>
          <p class="code">{{ caseCode() }}</p>
        </div>
        <p>Check back in a few days for questions or an outcome.</p>
        <a class="btn" routerLink="/case">Follow up on a case</a>
      }
      @if (!caseCode() && form(); as form) {
        <h1>Confidential tip-off</h1>
        <p>To {{ form.estate_name }}</p>
        @if (form.is_open) {
          <div class="notice">
            <p>You don't need an account. We don't store your name, account, device or internet address with the tip-off, even if you are signed in.</p>
            <p class="muted">What you write can still give you away, so leave out details that only you would know. Your employer may be able to see that you opened this page on its network or devices.</p>
          </div>
          <form class="stack" ngNativeValidate (ngSubmit)="send()">
            <label class="field">What is it about? <input name="subject" [(ngModel)]="subject" minlength="3" maxlength="150" autocomplete="off" required /></label>
            <label class="field">What happened? <textarea name="body" [(ngModel)]="body" minlength="10" maxlength="10000" rows="8" required></textarea>
              <small>Who, what, where and when, and how you know</small></label>
            <fieldset class="card">
              <legend>Is it about one of these people?</legend>
              <p class="muted">Tick anyone who must not see it. They won't be told that it exists.</p>
              @for (person of form.staff; track person.id) {
                <label class="check"><input type="checkbox" [name]="person.id" [checked]="excluded.has(person.id)" (change)="toggle(person.id)" />
                  <span>{{ person.display_name }}, {{ roles[person.role].label.toLowerCase() }}@if (person.reads_tip_offs) { <strong> (reads tip-offs)</strong>}</span></label>
              }
            </fieldset>
            @if (error()) { <p class="error" role="alert">{{ error() }}</p> }
            <button class="btn primary" [disabled]="busy()">Send tip-off</button>
          </form>
        } @else {
          <p>This estate is not taking tip-offs through CivicDuty yet.</p>
        }
        <a class="back" routerLink="/case">Already sent one? Follow it up</a>
      }
      @if (!form() && error()) {
        <h1>Tip-off</h1>
        <p class="error">{{ error() }}</p>
      }
    </div>
  `,
    styles: [`
    .code { font: 600 1.375rem monospace; overflow-wrap: anywhere; user-select: all; }
    fieldset { min-width: 0; }
    legend { padding: 0 .25rem; font-weight: 500; }
  `]
})
export class SendTipOffComponent implements OnInit {
    @Input() code!: string;

    private api = inject(ApiService);
    readonly roles = ROLES;

    form = signal<TipOffForm | null>(null);
    caseCode = signal('');
    error = signal('');
    busy = signal(false);
    subject = '';
    body = '';
    excluded = new Set<string>();

    async ngOnInit(): Promise<void> {
        try {
            this.form.set(await this.api.get(`/tip-offs/estates/${this.code}`));
        } catch (error) {
            this.error.set(errorMessage(error, 'Could not open this page'));
        }
    }

    toggle(id: string): void {
        if (!this.excluded.delete(id)) this.excluded.add(id);
    }

    async send(): Promise<void> {
        this.busy.set(true);
        this.error.set('');
        try {
            const receipt = await this.api.post<{ case_code: string }>(`/tip-offs/estates/${this.code}`, {
                subject: this.subject, body: this.body, exclude_user_ids: [...this.excluded]
            });
            this.caseCode.set(receipt.case_code);
            window.scrollTo(0, 0);
        } catch (error) {
            this.error.set(errorMessage(error, 'Could not send it. Nothing was saved'));
        } finally {
            this.busy.set(false);
        }
    }
}
