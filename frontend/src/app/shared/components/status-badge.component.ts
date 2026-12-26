import { Component, Input } from '@angular/core';

import { ReportStatus, STATUSES } from '../../core/models';

@Component({
    selector: 'app-status-badge',
    standalone: true,
    template: `<span class="badge" [style.background]="statuses[status].color">{{ statuses[status].label }}</span>`
})
export class StatusBadgeComponent {
    @Input({ required: true }) status!: ReportStatus;
    readonly statuses = STATUSES;
}
