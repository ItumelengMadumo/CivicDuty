import { Component, OnInit, effect, inject, signal, untracked } from '@angular/core';
import { RouterLink } from '@angular/router';

import { errorMessage } from '../../core/api-error';
import { OutboxItem, ReportPage, ReportSummary, ReportType } from '../../core/models';
import { ApiService } from '../../core/services/api.service';
import { OutboxService } from '../../core/services/outbox.service';
import { SessionService } from '../../core/services/session.service';
import { ReportCardComponent } from '../../shared/components/report-card.component';

interface View {
    label: string;
    params: Record<string, string | boolean>;
}

@Component({
    selector: 'app-report-list',
    standalone: true,
    imports: [RouterLink, ReportCardComponent],
    template: `
    <div class="page">
      <div class="row wrap">
        <h1 class="grow">{{ session.membership()?.estate?.name }}</h1>
        <a class="btn primary" routerLink="/reports/new">Report something</a>
      </div>

      @for (item of outbox.mine(); track item.clientId) {
        <div class="card">
          <strong>{{ item.report.title }}</strong>
          @if (item.error) {
            <span class="error">Not sent: {{ item.error }}</span>
            <div class="row">
              <button class="btn small" (click)="outbox.retry(item)">Try again</button>
              <button class="btn small danger" (click)="discard(item)">Delete</button>
            </div>
          } @else {
            <span class="muted">Saved on this device. It is sent when there is a connection.</span>
          }
        </div>
      }

      <div class="chips" role="group" aria-label="Which reports">
        @for (option of views(); track option.label) {
          <button class="chip" [class.active]="view() === option" [attr.aria-pressed]="view() === option" (click)="show(option)">{{ option.label }}</button>
        }
      </div>
      <div class="chips" role="group" aria-label="Type of report">
        @for (option of types; track option.label) {
          <button class="chip" [class.active]="type() === option.value" [attr.aria-pressed]="type() === option.value" (click)="showType(option.value)">{{ option.label }}</button>
        }
      </div>

      @if (error()) {
        <p class="error">{{ error() }}</p>
        <button class="btn" (click)="load()">Try again</button>
      }
      @for (report of reports(); track report.id) {
        <app-report-card [report]="report" />
      } @empty {
        @if (loaded()) { <p class="muted">Nothing here.</p> }
      }
      @if (reports().length < total()) { <button class="btn" (click)="loadMore()">Show more</button> }
    </div>
  `
})
export class ReportListComponent implements OnInit {
    private api = inject(ApiService);
    session = inject(SessionService);
    outbox = inject(OutboxService);

    readonly types: { label: string; value: ReportType | null }[] = [
        { label: 'All types', value: null }, { label: 'Maintenance', value: 'maintenance' }, { label: 'Incidents', value: 'incident' }
    ];
    views = signal(this.viewsForRole());
    view = signal(this.views()[0]);
    type = signal<ReportType | null>(null);
    reports = signal<ReportSummary[]>([]);
    total = signal(0);
    loaded = signal(false);
    error = signal('');
    private page = 1;
    private request = 0;
    private waiting = 0;

    constructor() {
        // Show a report as soon as it leaves the outbox
        effect(() => {
            const count = this.outbox.mine().length;
            if (count < this.waiting) untracked(() => void this.load());
            this.waiting = count;
        }, { allowSignalWrites: true });
    }

    ngOnInit(): Promise<void> {
        return this.load();
    }

    private viewsForRole(): View[] {
        const open: View = { label: 'Open', params: { is_open: true } };
        const mine: View = { label: 'Sent by me', params: { scope: 'mine' } };
        const assigned: View = { label: 'Assigned to me', params: { scope: 'assigned', is_open: true } };
        const closed: View = { label: 'Closed', params: { is_open: false } };
        switch (this.session.role()) {
            case 'manager': return [open, { label: 'Unassigned', params: { is_open: true, unassigned: true } }, assigned, closed, mine];
            case 'contractor': return [assigned, closed, mine];
            case 'guard': return [open, assigned, mine, closed];
            default: return [open, mine, closed];
        }
    }

    show(view: View): void {
        this.view.set(view);
        void this.load();
    }

    showType(type: ReportType | null): void {
        this.type.set(type);
        void this.load();
    }

    load(): Promise<void> {
        this.page = 1;
        return this.fetch();
    }

    loadMore(): Promise<void> {
        this.page++;
        return this.fetch();
    }

    private async fetch(): Promise<void> {
        const request = ++this.request; // A slow answer must not replace a newer one
        const type = this.type();
        try {
            const result = await this.api.get<ReportPage>(this.session.estatePath('/reports'), {
                ...this.view().params, ...(type ? { report_type: type } : {}), page: this.page
            });
            if (request !== this.request) return;
            this.reports.update(r => this.page === 1 ? result.items : [...r, ...result.items]);
            this.total.set(result.total);
            this.error.set('');
            this.loaded.set(true);
        } catch (error) {
            if (request === this.request) this.error.set(errorMessage(error, 'Could not load reports'));
        }
    }

    discard(item: OutboxItem): void {
        if (confirm('Delete this report? It was not sent.')) void this.outbox.remove(item.clientId);
    }
}
