import { Component, OnDestroy, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { v4 as uuidv4 } from 'uuid';

import { environment } from '@env/environment';
import { LocalMedia, ReportType, TYPES, keys } from '../../core/models';
import { LocationService, Position } from '../../core/services/location.service';
import { MediaService } from '../../core/services/media.service';
import { NetworkService } from '../../core/services/network.service';
import { OutboxService } from '../../core/services/outbox.service';
import { SessionService } from '../../core/services/session.service';
import { ToastService } from '../../core/services/toast.service';

@Component({
    selector: 'app-report-create',
    standalone: true,
    imports: [FormsModule],
    template: `
    <form class="page" (ngSubmit)="submit()">
      <h1>Report something</h1>

      <div class="row" role="group" aria-label="Type of report">
        @for (option of typeOptions; track option) {
          <button type="button" class="btn grow" [class.primary]="type() === option" [attr.aria-pressed]="type() === option" (click)="setType(option)">
            {{ types[option].icon }}&nbsp; {{ types[option].label }}
          </button>
        }
      </div>
      <p class="muted">
        @if (type() === 'maintenance') { Something broken or in need of repair. Everyone in the estate can see it. }
        @else { Something that happened, such as a theft or an accident. Only you, security and management can see it. In an emergency, phone first. }
      </p>

      <div class="field">What is it?
        <div class="chips">
          @for (category of categories(); track category.id) {
            <button type="button" class="chip" [class.active]="categoryId() === category.id" [attr.aria-pressed]="categoryId() === category.id" (click)="categoryId.set(category.id)">
              {{ category.icon }} {{ category.name }}
            </button>
          }
        </div>
      </div>

      <label class="field">Short title <input name="title" [(ngModel)]="title" maxlength="100" placeholder="Light out at gate 2" /></label>
      <label class="field">Details <textarea name="description" [(ngModel)]="description" maxlength="5000"></textarea></label>

      <section class="card">
        <h2>Where is it?</h2>
        @if (zones().length) {
          <label class="field">Zone
            <select name="zone" [(ngModel)]="zoneId">
              <option value="">Not sure</option>
              @for (zone of zones(); track zone.id) { <option [value]="zone.id">{{ zone.name }}</option> }
            </select>
          </label>
        }
        @if (units().length) {
          <label class="field">Unit or building
            <select name="unit" [(ngModel)]="unitId">
              <option value="">None</option>
              @for (unit of units(); track unit.id) { <option [value]="unit.id">{{ unit.name }}@if (unit.occupant) { ({{ unit.occupant }})}</option> }
            </select>
          </label>
        }
        <label class="field">Landmark <input name="landmark" [(ngModel)]="landmark" maxlength="200" placeholder="Behind the loading bay" /></label>
        @if (position(); as point) {
          <div class="row"><span class="grow">📍 Location added, accurate to {{ round(point.accuracy) }} m</span>
            <button type="button" class="btn small" (click)="position.set(null)">Remove</button></div>
        } @else {
          <button type="button" class="btn" [disabled]="locating()" (click)="locate()">📍&nbsp; {{ locating() ? 'Finding you…' : 'Add my location' }}</button>
        }
      </section>

      <section class="card">
        <h2>Photos and videos</h2>
        <div class="photos">
          @for (item of media(); track item.id) {
            <div class="stack">
              <img [src]="previews[item.id]" alt="Added photo or video" />
              <button type="button" class="btn small" (click)="removeMedia(item)">Remove</button>
            </div>
          }
        </div>
        @if (media().length < maxMedia) {
          <input type="file" accept="image/jpeg,image/png,image/webp,video/mp4,video/webm,video/quicktime" multiple aria-label="Add photos or videos" (change)="addFiles($event)" />
        }
      </section>

      @if (problem()) { <p class="error" role="alert">{{ problem() }}</p> }
      <button class="btn primary" [disabled]="busy()">Send report</button>
    </form>
  `
})
export class ReportCreateComponent implements OnDestroy {
    private session = inject(SessionService);
    private outbox = inject(OutboxService);
    private location = inject(LocationService);
    private mediaService = inject(MediaService);
    private network = inject(NetworkService);
    private toast = inject(ToastService);
    private router = inject(Router);

    readonly types = TYPES;
    readonly typeOptions = keys(TYPES);
    readonly maxMedia = environment.maxMediaPerReport;
    readonly round = Math.round;

    type = signal<ReportType>('maintenance');
    categoryId = signal('');
    categories = computed(() => this.session.setup()?.categories.filter(c => c.is_active && c.report_type === this.type()) ?? []);
    zones = computed(() => this.session.setup()?.zones.filter(z => z.is_active) ?? []);
    units = computed(() => this.session.setup()?.units.filter(u => u.is_active) ?? []);
    position = signal<Position | null>(null);
    locating = signal(false);
    media = signal<LocalMedia[]>([]);
    previews: Record<string, string> = {};
    problem = signal('');
    busy = signal(false);

    title = '';
    description = '';
    zoneId = '';
    unitId = '';
    landmark = '';
    private capturedAt = new Date();

    ngOnDestroy(): void {
        Object.values(this.previews).forEach(URL.revokeObjectURL);
    }

    setType(type: ReportType): void {
        this.type.set(type);
        this.categoryId.set('');
    }

    async locate(): Promise<void> {
        this.locating.set(true);
        try {
            this.position.set(await this.location.getCurrentPosition());
        } catch {
            this.toast.error('Could not find your location. Choose a zone or describe a landmark instead');
        } finally {
            this.locating.set(false);
        }
    }

    async addFiles(event: Event): Promise<void> {
        const input = event.target as HTMLInputElement;
        for (const file of Array.from(input.files ?? [])) {
            const type = file.type.startsWith('video/') ? 'video' : 'photo';
            const isValid = type === 'video' ? this.mediaService.isValidVideoType(file) : this.mediaService.isValidImageType(file);
            if (this.media().length >= this.maxMedia) {
                this.toast.error(`A report can have ${this.maxMedia} photos and videos at most`);
                break;
            }
            if (!isValid || !this.mediaService.isValidFileSize(file, type)) {
                this.toast.error(`${file.name} is too large or not a photo or video we support`);
                continue;
            }
            try {
                const item = await this.mediaService.processMedia(file, type);
                this.previews[item.id] = URL.createObjectURL(item.thumbnailBlob ?? item.blob);
                this.media.update(m => [...m, item]);
            } catch {
                this.toast.error(`Could not read ${file.name}`);
            }
        }
        input.value = '';
    }

    removeMedia(item: LocalMedia): void {
        URL.revokeObjectURL(this.previews[item.id]);
        delete this.previews[item.id];
        this.media.update(m => m.filter(x => x.id !== item.id));
    }

    async submit(): Promise<void> {
        const position = this.position();
        const problem = !this.categoryId() ? 'Choose what it is'
            : this.title.trim().length < 3 ? 'Give it a short title'
            : !(this.zoneId || this.unitId || this.landmark.trim() || position) ? 'Say where it is: a zone, a unit, a landmark or your location'
            : '';
        this.problem.set(problem);
        if (problem) return;

        this.busy.set(true);
        const clientId = uuidv4();
        try {
            await this.outbox.add({
                clientId,
                userId: this.session.profile()!.id,
                estateId: this.session.membership()!.estate.id,
                media: this.media(),
                report: {
                    client_id: clientId, report_type: this.type(), category_id: this.categoryId(), title: this.title.trim(),
                    description: this.description.trim() || null, zone_id: this.zoneId || null, unit_id: this.unitId || null,
                    landmark: this.landmark.trim() || null, latitude: position?.latitude ?? null, longitude: position?.longitude ?? null,
                    location_accuracy: position?.accuracy ?? null, captured_at: this.capturedAt.toISOString()
                }
            });
        } catch {
            this.problem.set('Could not save the report on this device. Check that it has free space');
            this.busy.set(false);
            return;
        }
        const waiting = this.outbox.mine().find(i => i.clientId === clientId);
        if (!waiting) this.toast.success('Report sent');
        else if (waiting.error) this.toast.error(`Not sent: ${waiting.error}`);
        else this.toast.info(this.network.isOnline() ? 'Saved. Still sending' : 'Saved. It will be sent when you are back online');
        await this.router.navigateByUrl('/reports');
    }
}
