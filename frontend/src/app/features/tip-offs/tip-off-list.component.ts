import { DatePipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { errorMessage } from '../../core/api-error';
import { TIP_OFF_STATUSES, TipOffSummary } from '../../core/models';
import { ApiService } from '../../core/services/api.service';
import { SessionService } from '../../core/services/session.service';

@Component({
    selector: 'app-tip-off-list',
    standalone: true,
    imports: [DatePipe, RouterLink],
    template: `
    <div class="page">
      <h1>Tip-offs</h1>
      <p class="muted">Only people chosen to read tip-offs see this page. Every time you open one, it is recorded.</p>
      @if (error()) { <p class="error">{{ error() }}</p> }
      @for (tipOff of tipOffs(); track tipOff.id) {
        <a class="card" [routerLink]="['/tip-offs', tipOff.id]">
          <div class="row wrap"><strong class="grow">{{ tipOff.subject }}</strong><span class="badge">{{ statuses[tipOff.status] }}</span></div>
          <span class="muted">Received {{ tipOff.received_on | date:'d MMM y' }}</span>
        </a>
      } @empty {
        @if (tipOffs()) { <p class="muted">No tip-offs yet.</p> }
      }
    </div>
  `
})
export class TipOffListComponent implements OnInit {
    private api = inject(ApiService);
    private session = inject(SessionService);
    readonly statuses = TIP_OFF_STATUSES;
    tipOffs = signal<TipOffSummary[] | null>(null);
    error = signal('');

    async ngOnInit(): Promise<void> {
        try {
            this.tipOffs.set(await this.api.get(this.session.estatePath('/tip-offs')));
        } catch (error) {
            this.error.set(errorMessage(error, 'Could not load tip-offs'));
        }
    }
}
