import { DatePipe } from '@angular/common';
import { Component, Input } from '@angular/core';
import { RouterLink } from '@angular/router';

import { PRIORITIES, ReportSummary, placeOf } from '../../core/models';
import { StatusBadgeComponent } from './status-badge.component';

@Component({
    selector: 'app-report-card',
    standalone: true,
    imports: [DatePipe, RouterLink, StatusBadgeComponent],
    template: `
    <a class="card" [routerLink]="['/reports', report.id]">
      <div class="row wrap">
        <span class="muted grow">#{{ report.number }} · {{ report.category.icon }} {{ report.category.name }}</span>
        @if (report.priority === 'high' || report.priority === 'urgent') { <span class="badge" style="background: #b91c1c">{{ priorities[report.priority] }}</span> }
        <app-status-badge [status]="report.status" />
      </div>
      <strong>{{ report.title }}</strong>
      <span class="muted">{{ place(report) }} · {{ report.created_at | date:'d MMM y, HH:mm' }}@if (report.affected_count) { · affects {{ report.affected_count }} more}</span>
    </a>
  `
})
export class ReportCardComponent {
    @Input({ required: true }) report!: ReportSummary;
    readonly priorities = PRIORITIES;
    readonly place = placeOf;
}
