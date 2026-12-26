import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';

import { errorMessage } from '../../core/api-error';
import { ReportType, TYPES, keys } from '../../core/models';
import { ApiService } from '../../core/services/api.service';
import { SessionService } from '../../core/services/session.service';
import { ToastService } from '../../core/services/toast.service';
import { appLink, copyLink } from '../../shared/copy-link';

type Kind = 'zones' | 'units' | 'categories';

@Component({
    selector: 'app-layout',
    standalone: true,
    imports: [FormsModule, RouterLink],
    template: `
    <div class="page">
      <a class="back" routerLink="/manage">← Manage</a>
      <h1>Estate setup</h1>
      <p class="muted">Hiding something keeps it on old reports, but nobody can choose it for a new one.</p>

      <section class="card">
        <h2>Zones</h2>
        @for (zone of session.setup()?.zones; track zone.id) {
          <div class="row"><span class="grow" [class.muted]="!zone.is_active">{{ zone.name }}</span>
            <button class="btn small" (click)="toggle('zones', zone)">{{ zone.is_active ? 'Hide' : 'Show' }}</button></div>
        }
        <form class="row" ngNativeValidate (ngSubmit)="addZone()">
          <input class="grow" name="zone" [(ngModel)]="zoneName" maxlength="100" placeholder="Phase 1, North gate" aria-label="New zone" required />
          <button class="btn">Add</button>
        </form>
      </section>

      <section class="card">
        <h2>Units and buildings</h2>
        @for (unit of session.setup()?.units; track unit.id) {
          <div class="row"><span class="grow" [class.muted]="!unit.is_active">{{ unit.name }}<span class="muted">@if (unit.occupant) { · {{ unit.occupant }}}@if (zoneOf(unit.zone_id); as zone) { · {{ zone }}}</span></span>
            <button class="btn small" (click)="toggle('units', unit)">{{ unit.is_active ? 'Hide' : 'Show' }}</button></div>
        }
        <form class="stack" ngNativeValidate (ngSubmit)="addUnit()">
          <input name="unit" [(ngModel)]="unitName" maxlength="100" placeholder="Unit 12" aria-label="New unit" required />
          <input name="occupant" [(ngModel)]="occupant" maxlength="150" placeholder="Tenant business (optional)" aria-label="Tenant business" />
          <div class="row">
            <select class="grow" name="unitZone" [(ngModel)]="unitZoneId" aria-label="Zone of the unit">
              <option value="">No zone</option>
              @for (zone of session.setup()?.zones; track zone.id) { <option [value]="zone.id">{{ zone.name }}</option> }
            </select>
            <button class="btn">Add</button>
          </div>
        </form>
      </section>

      <section class="card">
        <h2>Categories</h2>
        @for (type of typeOptions; track type) {
          <strong>{{ types[type].label }}</strong>
          @for (category of session.setup()?.categories; track category.id) {
            @if (category.report_type === type) {
              <div class="row"><span class="grow" [class.muted]="!category.is_active">{{ category.icon }} {{ category.name }}</span>
                <button class="btn small" (click)="toggle('categories', category)">{{ category.is_active ? 'Hide' : 'Show' }}</button></div>
            }
          }
        }
        <form class="row wrap" ngNativeValidate (ngSubmit)="addCategory()">
          <input class="grow" name="category" [(ngModel)]="categoryName" maxlength="60" placeholder="New category" aria-label="New category" required />
          <select class="grow" name="categoryType" [(ngModel)]="categoryType" aria-label="Type of the category">
            @for (type of typeOptions; track type) { <option [value]="type">{{ types[type].label }}</option> }
          </select>
          <button class="btn">Add</button>
        </form>
      </section>

      @if (session.setup(); as setup) {
        <section class="card">
          <h2>Tip-off link</h2>
          @if (setup.takes_tip_offs) { <p class="muted">Put it on notice boards and in newsletters. Anyone with it can send a tip-off without an account.</p> }
          @else { <p class="notice warn">Choose who reads tip-offs under People before you share this link.</p> }
          <div class="row">
            <input class="grow" readonly [value]="link('/tip-off/' + setup.tip_off_code)" aria-label="Tip-off link" />
            <button class="btn" (click)="copy(setup.tip_off_code!)">{{ copied() ? 'Copied' : 'Copy' }}</button>
          </div>
          <button class="btn small danger" (click)="replaceLink()">Replace the link</button>
        </section>
      }
    </div>
  `
})
export class LayoutComponent {
    private api = inject(ApiService);
    private toast = inject(ToastService);
    session = inject(SessionService);

    readonly types = TYPES;
    readonly typeOptions = keys(TYPES);
    readonly link = appLink;
    copied = signal(false);
    zoneName = '';
    unitName = '';
    occupant = '';
    unitZoneId = '';
    categoryName = '';
    categoryType: ReportType = 'maintenance';

    zoneOf(id: string | null): string | undefined {
        return this.session.setup()?.zones.find(z => z.id === id)?.name;
    }

    addZone(): Promise<void> {
        return this.run(async () => {
            await this.api.post(this.session.estatePath('/zones'), { name: this.zoneName });
            this.zoneName = '';
        });
    }

    addUnit(): Promise<void> {
        return this.run(async () => {
            await this.api.post(this.session.estatePath('/units'), {
                name: this.unitName, occupant: this.occupant.trim() || null, zone_id: this.unitZoneId || null
            });
            this.unitName = this.occupant = '';
        });
    }

    addCategory(): Promise<void> {
        return this.run(async () => {
            await this.api.post(this.session.estatePath('/categories'), { name: this.categoryName, report_type: this.categoryType });
            this.categoryName = '';
        });
    }

    toggle(kind: Kind, row: { id: string; is_active: boolean }): Promise<void> {
        return this.run(() => this.api.patch(this.session.estatePath(`/${kind}/${row.id}`), { is_active: !row.is_active }));
    }

    async copy(code: string): Promise<void> {
        this.copied.set(await copyLink(`/tip-off/${code}`));
    }

    async replaceLink(): Promise<void> {
        if (!confirm('Replace the tip-off link? The old link and any posters with it stop working. Open cases are not affected.')) return;
        await this.run(() => this.api.post(this.session.estatePath('/tip-off-code')));
        this.copied.set(false);
    }

    private async run(action: () => Promise<unknown>): Promise<void> {
        try {
            await action();
            await this.session.loadSetup();
        } catch (error) {
            this.toast.error(errorMessage(error, 'That did not work'));
        }
    }
}
