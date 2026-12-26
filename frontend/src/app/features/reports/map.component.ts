import { Component, ElementRef, OnDestroy, OnInit, ViewChild, inject, signal } from '@angular/core';
import * as L from 'leaflet';

import { environment } from '@env/environment';
import { errorMessage } from '../../core/api-error';
import { ReportSummary, TYPES } from '../../core/models';
import { ApiService } from '../../core/services/api.service';
import { LocationService } from '../../core/services/location.service';
import { SessionService } from '../../core/services/session.service';
import { ToastService } from '../../core/services/toast.service';
import { ReportCardComponent } from '../../shared/components/report-card.component';

const JOHANNESBURG: L.LatLngTuple = [-26.2041, 28.0473];

/** Open reports that were sent with a location. */
@Component({
    selector: 'app-map',
    standalone: true,
    imports: [ReportCardComponent],
    template: `
    <div class="frame">
      <div #map class="map"></div>
      <button class="btn locate" (click)="showMe()">📍&nbsp; My location</button>
      @if (selected(); as report) { <app-report-card class="over" [report]="report" /> }
      @else if (isEmpty()) { <p class="card over">No open report has a map location. Reports with only a zone or landmark are in the list.</p> }
    </div>
  `,
    styles: [`
    .frame { position: relative; height: calc(100dvh - var(--nav-height)); }
    .map { height: 100%; z-index: 1; }
    .locate { position: absolute; top: 1rem; right: 1rem; z-index: 2; }
    .over { position: absolute; left: 1rem; right: 4rem; bottom: 2rem; max-width: 26rem; z-index: 2; }
  `]
})
export class MapComponent implements OnInit, OnDestroy {
    @ViewChild('map', { static: true }) container!: ElementRef<HTMLElement>;

    private api = inject(ApiService);
    private session = inject(SessionService);
    private location = inject(LocationService);
    private toast = inject(ToastService);
    private map!: L.Map;
    private me?: L.Marker;

    selected = signal<ReportSummary | null>(null);
    isEmpty = signal(false);

    async ngOnInit(): Promise<void> {
        this.map = L.map(this.container.nativeElement, { center: JOHANNESBURG, zoom: 13, zoomControl: false });
        L.tileLayer(environment.mapTileUrl, { attribution: environment.mapAttribution, maxZoom: 19 }).addTo(this.map);
        L.control.zoom({ position: 'bottomright' }).addTo(this.map);
        this.map.on('click', () => this.selected.set(null));
        try {
            const reports = await this.api.get<ReportSummary[]>(this.session.estatePath('/reports/map'));
            this.isEmpty.set(!reports.length);
            reports.forEach(r => this.addMarker(r));
            if (reports.length) {
                this.map.fitBounds(reports.map(r => [r.latitude!, r.longitude!] as L.LatLngTuple), { maxZoom: 17, padding: [40, 40] });
            }
        } catch (error) {
            this.toast.error(errorMessage(error, 'Could not load the map'));
        }
    }

    ngOnDestroy(): void {
        this.map.remove();
    }

    private addMarker(report: ReportSummary): void {
        // An element, because a string would be read as HTML and managers can type any icon
        const pin = document.createElement('div');
        pin.className = 'marker-content';
        pin.style.background = TYPES[report.report_type].color;
        pin.textContent = report.category.icon;
        L.marker([report.latitude!, report.longitude!], {
            icon: L.divIcon({ className: 'report-marker', html: pin, iconSize: [36, 36] }), title: report.title
        }).on('click', () => this.selected.set(report)).addTo(this.map);
    }

    async showMe(): Promise<void> {
        try {
            const { latitude, longitude } = await this.location.getCurrentPosition();
            this.me?.remove();
            this.me = L.marker([latitude, longitude], {
                icon: L.divIcon({ className: 'user-marker', html: '<div class="user-marker-dot"></div>', iconSize: [24, 24] }),
                interactive: false, zIndexOffset: -1000
            }).addTo(this.map);
            this.map.setView([latitude, longitude], 17);
        } catch {
            this.toast.error('Could not find your location');
        }
    }
}
