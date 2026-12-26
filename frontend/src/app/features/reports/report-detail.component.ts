import { DatePipe } from '@angular/common';
import { Component, Input, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';

import { errorMessage } from '../../core/api-error';
import { PRIORITIES, Person, Priority, ReportDetail, ReportEvent, ReportStatus, STATUSES, TYPES, keys, placeOf } from '../../core/models';
import { ApiService } from '../../core/services/api.service';
import { MediaService } from '../../core/services/media.service';
import { OutboxService } from '../../core/services/outbox.service';
import { SessionService } from '../../core/services/session.service';
import { ToastService } from '../../core/services/toast.service';
import { StatusBadgeComponent } from '../../shared/components/status-badge.component';

@Component({
    selector: 'app-report-detail',
    standalone: true,
    imports: [DatePipe, FormsModule, RouterLink, StatusBadgeComponent],
    template: `
    <div class="page">
      <a class="back" routerLink="/reports">← Reports</a>
      @if (error()) { <p class="error">{{ error() }}</p> }
      @if (report(); as r) {
        <div class="row wrap">
          <span class="muted grow">#{{ r.number }} · {{ types[r.report_type].label }} · {{ r.category.icon }} {{ r.category.name }}</span>
          <app-status-badge [status]="r.status" />
        </div>
        <h1>{{ r.title }}</h1>
        @if (r.description) { <p class="wrap-text">{{ r.description }}</p> }

        <section class="card">
          <p>📍 {{ place(r) }}
            @if (r.latitude !== null) { <a class="back" target="_blank" rel="noopener" [href]="'https://www.openstreetmap.org/?mlat=' + r.latitude + '&mlon=' + r.longitude + '#map=18/' + r.latitude + '/' + r.longitude">Open map</a> }</p>
          <p class="muted">Seen {{ r.captured_at | date:'d MMM y, HH:mm' }}@if (r.reporter) {, reported by {{ r.is_mine ? 'you' : r.reporter.display_name }}}</p>
          <p class="muted">Priority: {{ priorities[r.priority] }} · {{ r.assignee ? 'Assigned to ' + r.assignee.display_name : 'Not assigned yet' }}</p>
          @if (r.report_type === 'maintenance') {
            <div class="row wrap">
              <span class="grow">{{ r.affected_count ? 'Also affects ' + r.affected_count + (r.affected_count === 1 ? ' other person' : ' other people') : 'Nobody else has said it affects them' }}</span>
              @if (r.affects_me || r.can_mark_affected) {
                <button class="btn small" [class.primary]="!r.affects_me" (click)="toggleAffected(r)">{{ r.affects_me ? 'It no longer affects me' : 'Affects me too' }}</button>
              }
            </div>
          }
        </section>

        @if (r.media.length || r.can_add_media) {
          <section class="card">
            <h2>Photos and videos</h2>
            <div class="photos">
              @for (item of r.media; track item.id) {
                @if (item.media_type === 'photo') { <a [href]="item.url" target="_blank" rel="noopener"><img [src]="item.url" alt="Photo of the report" /></a> }
                @else { <video [src]="item.url" controls></video> }
              }
            </div>
            @if (r.can_add_media) { <input type="file" accept="image/jpeg,image/png,image/webp" aria-label="Add a photo" [disabled]="busy()" (change)="addPhoto($event)" /> }
          </section>
        }

        @if (r.can_manage || r.allowed_statuses.length) {
          <form class="card" ngNativeValidate (ngSubmit)="save()">
            <h2>Update</h2>
            <label class="field">Status
              <select name="status" [(ngModel)]="status">
                <option [value]="r.status">{{ statuses[r.status].label }}</option>
                @for (option of r.allowed_statuses; track option) { <option [value]="option">{{ statuses[option].label }}</option> }
              </select>
            </label>
            @if (r.can_manage) {
              <label class="field">Priority
                <select name="priority" [(ngModel)]="priority">
                  @for (option of priorityOptions; track option) { <option [value]="option">{{ priorities[option] }}</option> }
                </select>
              </label>
              <label class="field">Assigned to
                <select name="assignee" [(ngModel)]="assigneeId">
                  <option value="">Nobody</option>
                  @for (person of assignees(); track person.id) { <option [value]="person.id">{{ person.display_name }}</option> }
                </select>
              </label>
            }
            <label class="field">Note <textarea name="notes" [(ngModel)]="notes" maxlength="2000"></textarea>
              <small>{{ r.report_type === 'maintenance' ? 'Everyone in the estate can read this' : 'The reporter, security and management can read this' }}</small></label>
            <button class="btn primary" [disabled]="busy()">Save</button>
          </form>
        }

        <section class="card">
          <h2>History</h2>
          @for (event of r.events; track $index) {
            <div>
              <strong>{{ describe(event) }}</strong>
              <div class="muted">{{ event.actor_name || 'The person who reported it' }} · {{ event.created_at | date:'d MMM y, HH:mm' }}</div>
              @if (event.notes) { <p class="wrap-text">{{ event.notes }}</p> }
            </div>
          }
        </section>
      }
    </div>
  `
})
export class ReportDetailComponent implements OnInit {
    @Input() id!: string;

    private api = inject(ApiService);
    private session = inject(SessionService);
    private outbox = inject(OutboxService);
    private mediaService = inject(MediaService);
    private toast = inject(ToastService);

    readonly types = TYPES;
    readonly statuses = STATUSES;
    readonly priorities = PRIORITIES;
    readonly priorityOptions = keys(PRIORITIES);
    readonly place = placeOf;

    report = signal<ReportDetail | null>(null);
    assignees = signal<Person[]>([]);
    error = signal('');
    busy = signal(false);
    status!: ReportStatus;
    priority!: Priority;
    assigneeId = '';
    notes = '';

    private get path(): string {
        return this.session.estatePath(`/reports/${this.id}`);
    }

    async ngOnInit(): Promise<void> {
        try {
            const report = await this.api.get<ReportDetail>(this.path);
            if (report.can_manage) {
                const people = await this.api.get<Person[]>(this.session.estatePath('/reports/assignees'));
                // Someone who has left since stays visible as the assignee
                const current = report.assignee;
                this.assignees.set(current && !people.some(p => p.id === current.id) ? [...people, current] : people);
            }
            this.show(report);
        } catch (error) {
            this.error.set(errorMessage(error, 'Could not load this report'));
        }
    }

    private show(report: ReportDetail): void {
        this.report.set(report);
        this.status = report.status;
        this.priority = report.priority;
        this.assigneeId = report.assignee?.id ?? '';
        this.notes = '';
    }

    describe(event: ReportEvent): string {
        switch (event.action) {
            case 'submitted': return 'Reported';
            case 'status': return STATUSES[event.detail as ReportStatus].label;
            case 'priority': return `Priority set to ${PRIORITIES[event.detail as Priority].toLowerCase()}`;
            case 'assigned': return event.detail ? `Assigned to ${event.detail}` : 'No longer assigned';
            case 'note': return 'Note';
        }
    }

    save(): Promise<void> {
        const report = this.report()!;
        const changes: Record<string, unknown> = {};
        if (this.status !== report.status) changes['status'] = this.status;
        if (this.priority !== report.priority) changes['priority'] = this.priority;
        if (this.assigneeId !== (report.assignee?.id ?? '')) changes['assignee_id'] = this.assigneeId || null;
        if (this.notes.trim()) changes['notes'] = this.notes.trim();
        if (!Object.keys(changes).length) return Promise.resolve();
        return this.run(async () => {
            this.show(await this.api.patch<ReportDetail>(this.path, changes));
            this.toast.success('Saved');
        });
    }

    toggleAffected(report: ReportDetail): Promise<void> {
        const path = `${this.path}/affected`;
        return this.run(async () =>
            this.show(await (report.affects_me ? this.api.delete<ReportDetail>(path) : this.api.put<ReportDetail>(path))));
    }

    async addPhoto(event: Event): Promise<void> {
        const input = event.target as HTMLInputElement;
        const file = input.files?.[0];
        if (!file) return;
        await this.run(async () => {
            await this.outbox.upload(this.path, await this.mediaService.processMedia(file, 'photo'));
            // Only the photos are replaced, so that a half-written note is not lost
            const { media, can_add_media } = await this.api.get<ReportDetail>(this.path);
            this.report.update(r => r && { ...r, media, can_add_media });
            this.toast.success('Photo added');
        });
        input.value = '';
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
