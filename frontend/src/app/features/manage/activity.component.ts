import { DatePipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { errorMessage } from '../../core/api-error';
import { AuditEntry } from '../../core/models';
import { ApiService } from '../../core/services/api.service';
import { SessionService } from '../../core/services/session.service';

const PAGE_SIZE = 50;
const ACTIONS: Record<string, string> = {
    estate_created: 'created the estate',
    estate_updated: 'changed the estate details',
    estate_suspended: 'suspended the estate',
    estate_restored: 'restored the estate',
    invitation_created: 'created an invitation',
    invitation_cancelled: 'cancelled an invitation',
    member_joined: 'joined',
    member_updated: "changed someone's access",
    reports_exported: 'exported reports',
    tip_off_link_replaced: 'replaced the tip-off link',
    tip_off_opened: 'opened a tip-off',
    tip_off_replied: 'replied to a tip-off',
    tip_off_updated: 'updated a tip-off'
};

@Component({
    selector: 'app-activity',
    standalone: true,
    imports: [DatePipe, RouterLink],
    template: `
    <div class="page">
      <a class="back" routerLink="/manage">← Manage</a>
      <h1>Activity log</h1>
      @if (error()) { <p class="error">{{ error() }}</p> }
      @for (entry of entries(); track entry.id) {
        <div>
          <strong>{{ entry.actor.display_name }}</strong> {{ actions[entry.action] || entry.action }}
          <div class="muted">{{ entry.created_at | date:'d MMM y, HH:mm' }}@if (describe(entry); as detail) { · {{ detail }}}</div>
        </div>
      }
      @if (hasMore()) { <button class="btn" (click)="load()">Show more</button> }
    </div>
  `
})
export class ActivityComponent implements OnInit {
    private api = inject(ApiService);
    private session = inject(SessionService);
    readonly actions = ACTIONS;
    entries = signal<AuditEntry[]>([]);
    hasMore = signal(false);
    error = signal('');

    ngOnInit(): Promise<void> {
        return this.load();
    }

    async load(): Promise<void> {
        try {
            const page = this.entries().length / PAGE_SIZE + 1;
            const more = await this.api.get<AuditEntry[]>(this.session.estatePath('/audit'), { page, page_size: PAGE_SIZE });
            this.entries.update(e => [...e, ...more]);
            this.hasMore.set(more.length === PAGE_SIZE);
        } catch (error) {
            this.error.set(errorMessage(error, 'Could not load the log'));
        }
    }

    describe(entry: AuditEntry): string {
        return Object.entries(entry.detail ?? {})
            .filter(([, value]) => value !== null)
            .map(([key, value]) => `${key.replace(/_/g, ' ')}: ${value}`).join(', ');
    }
}
