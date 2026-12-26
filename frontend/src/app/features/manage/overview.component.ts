import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';

import { errorMessage } from '../../core/api-error';
import { ReportStats } from '../../core/models';
import { ApiService } from '../../core/services/api.service';
import { SessionService } from '../../core/services/session.service';
import { ToastService } from '../../core/services/toast.service';

@Component({
    selector: 'app-overview',
    standalone: true,
    imports: [FormsModule, RouterLink],
    template: `
    <div class="page">
      <h1>{{ session.membership()?.estate?.name }}</h1>
      @if (session.isManager() && session.setup() && !session.setup()!.takes_tip_offs) {
        <div class="notice warn">Tip-offs are switched off until you choose who reads them, under People.</div>
      }
      @if (error()) { <p class="error">{{ error() }}</p> }
      @if (stats(); as s) {
        <div class="tiles">
          <div class="card"><strong>{{ s.open_by_type.maintenance }}</strong>open maintenance</div>
          <div class="card"><strong>{{ s.open_by_type.incident }}</strong>open incidents</div>
          <div class="card"><strong>{{ s.unassigned }}</strong>not assigned</div>
          <div class="card"><strong>{{ s.open_by_priority.urgent + s.open_by_priority.high }}</strong>high or urgent</div>
          <div class="card"><strong>{{ s.resolved_last_30_days }}</strong>resolved in 30 days</div>
          <div class="card"><strong>{{ s.average_days_to_resolve ?? '–' }}</strong>days to resolve, on average</div>
        </div>
      }
      <div class="stack">
        <a class="btn" routerLink="/manage/people">People and invitations</a>
        @if (session.isManager()) { <a class="btn" routerLink="/manage/layout">Zones, units, categories and tip-off link</a> }
        <a class="btn" routerLink="/manage/activity">Activity log</a>
      </div>
      <form class="card" ngNativeValidate (ngSubmit)="export()">
        <h2>Export reports</h2>
        <div class="row wrap">
          <label class="field grow">From <input type="date" name="from" [(ngModel)]="from" /></label>
          <label class="field grow">To <input type="date" name="to" [(ngModel)]="to" /></label>
          <label class="field grow">As <select name="format" [(ngModel)]="format"><option value="pdf">PDF</option><option value="csv">CSV (Excel)</option></select></label>
        </div>
        <small class="muted">Exports name the people who reported. Tip-offs are never included.</small>
        <button class="btn primary">Download</button>
      </form>
    </div>
  `,
    styles: [`
    .tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(9rem, 1fr)); gap: .75rem; }
    .tiles .card { gap: 0; font-size: .875rem; }
    .tiles strong { font-size: 1.75rem; line-height: 1.3; }
  `]
})
export class OverviewComponent implements OnInit {
    private api = inject(ApiService);
    private toast = inject(ToastService);
    session = inject(SessionService);

    stats = signal<ReportStats | null>(null);
    error = signal('');
    from = '';
    to = '';
    format = 'pdf';

    async ngOnInit(): Promise<void> {
        try {
            this.stats.set(await this.api.get(this.session.estatePath('/reports/stats')));
        } catch (error) {
            this.error.set(errorMessage(error, 'Could not load the numbers'));
        }
    }

    async export(): Promise<void> {
        const params: Record<string, string> = { format: this.format };
        // The dates are whole days where the user is
        if (this.from) params['date_from'] = new Date(`${this.from}T00:00`).toISOString();
        if (this.to) {
            const end = new Date(`${this.to}T00:00`);
            end.setDate(end.getDate() + 1);
            params['date_to'] = end.toISOString();
        }
        try {
            const file = await this.api.download(this.session.estatePath('/reports/export'), params);
            const link = document.createElement('a');
            link.href = URL.createObjectURL(file);
            link.download = `reports.${this.format}`;
            link.click();
            setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
        } catch (error) {
            this.toast.error(errorMessage(error, 'Could not export'));
        }
    }
}
