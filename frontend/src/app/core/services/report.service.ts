import { Injectable, signal, computed } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable, firstValueFrom, map } from 'rxjs';
import { v4 as uuidv4 } from 'uuid';

import { environment } from '@env/environment';
import {
    Report,
    ReportMapItem,
    ReportFilters,
    PaginatedResponse,
    LocalReport,
    LocalMedia,
    ReportCategory,
    ReportStatus
} from '../models';
import { StorageService } from './storage.service';
import { errorMessage, isRetryable } from '../api-error';

@Injectable({
    providedIn: 'root'
})
export class ReportService {
    private _localReports = signal<LocalReport[]>([]);
    readonly localReports = this._localReports.asReadonly();

    /** Reports being uploaded right now, so that background sync does not send them twice. */
    private submitting = new Set<string>();

    readonly pendingCount = computed(() =>
        this._localReports().filter(r => r.status === 'pending_upload').length
    );

    constructor(
        private http: HttpClient,
        private storage: StorageService
    ) {
        this.loadLocalReports();
    }

    /**
     * Load local reports from IndexedDB.
     */
    async loadLocalReports(): Promise<void> {
        await this.storage.init();
        const reports = await this.storage.getAllReports();
        this._localReports.set(reports);
    }

    // ============ Report CRUD ============

    /**
     * Create a new report (saved locally first).
     */
    async createReport(data: {
        category: ReportCategory;
        subcategory?: string;
        title?: string;
        description?: string;
        address?: string;
        latitude: number;
        longitude: number;
        locationAccuracy?: number;
        media: LocalMedia[];
    }): Promise<LocalReport> {
        const clientId = uuidv4();
        const now = new Date();

        for (const item of data.media) {
            await this.storage.saveMedia(item, clientId);
        }

        // Create local report
        const localReport: LocalReport = {
            clientId,
            category: data.category,
            subcategory: data.subcategory,
            title: data.title,
            description: data.description,
            address: data.address,
            latitude: data.latitude,
            longitude: data.longitude,
            locationAccuracy: data.locationAccuracy,
            capturedAt: now,
            createdAt: now,
            status: 'draft',
            media: data.media
        };

        await this.storage.saveReport(localReport);

        // Update signal
        this._localReports.update(reports => [...reports, localReport]);

        return localReport;
    }

    /**
     * Submit a local report to the server.
     */
    async submitReport(clientId: string): Promise<Report | null> {
        const localReport = await this.storage.getReport(clientId);
        if (!localReport || this.submitting.has(clientId)) return null;
        this.submitting.add(clientId);

        // Update status to pending
        await this.storage.updateReportStatus(clientId, 'pending_upload');
        this.updateLocalReportStatus(clientId, 'pending_upload');

        try {
            // Submit report to server
            const response = await firstValueFrom(this.http.post<any>(`${environment.apiUrl}/reports`, {
                client_id: localReport.clientId,
                category: localReport.category,
                subcategory: localReport.subcategory,
                title: localReport.title,
                description: localReport.description,
                address: localReport.address,
                latitude: localReport.latitude,
                longitude: localReport.longitude,
                location_accuracy: localReport.locationAccuracy,
                captured_at: localReport.capturedAt.toISOString()
            }));
            await this.storage.setServerId(clientId, response.id);

            // Upload media
            const media = await this.storage.getMediaForReport(clientId);
            for (const m of media.filter(item => item.uploadStatus !== 'uploaded')) {
                await this.uploadMedia(response.id, m);
            }

            // Mark as synced
            await this.storage.updateReportStatus(clientId, 'synced');
            this.updateLocalReportStatus(clientId, 'synced');

            return this.transformReport(response);
        } catch (error: any) {
            // Keep retrying in the background unless the server rejected the content
            const status = isRetryable(error) ? 'pending_upload' : 'draft';
            await this.storage.updateReportStatus(clientId, status, errorMessage(error, 'Upload failed'));
            this.updateLocalReportStatus(clientId, status);
            throw error;
        } finally {
            this.submitting.delete(clientId);
        }
    }

    /**
     * Upload media for a report.
     */
    private async uploadMedia(reportId: string, media: LocalMedia): Promise<void> {
        if (!media.blob) return;

        // Get upload URL
        const uploadInfo = await firstValueFrom(this.http.post<{
            media_id: string;
            upload_url: string;
            expires_in: number;
            max_size: number;
        }>(`${environment.apiUrl}/reports/${reportId}/media/upload-url`, null, {
            params: {
                media_type: media.mediaType,
                mime_type: media.mimeType,
                file_size: media.fileSize.toString()
            }
        }));

        // Upload to S3
        const stored = await fetch(uploadInfo.upload_url, {
            method: 'PUT',
            body: media.blob,
            headers: {
                'Content-Type': media.mimeType
            }
        });
        if (!stored.ok) throw new Error(`Media upload failed (${stored.status})`);

        // Confirm upload
        await firstValueFrom(this.http.post(`${environment.apiUrl}/reports/${reportId}/media/${uploadInfo.media_id}/confirm`, null, {
            params: {
                ...(media.width && { width: media.width.toString() }),
                ...(media.height && { height: media.height.toString() }),
                ...(media.duration && { duration: media.duration.toString() })
            }
        }));

        // Update local media status
        await this.storage.updateMediaStatus(media.id, 'uploaded');
    }

    /**
     * Get reports from server with filters.
     */
    getReports(filters: ReportFilters = {}): Observable<PaginatedResponse<Report>> {
        let params = new HttpParams();

        if (filters.categories?.length) {
            filters.categories.forEach(c => params = params.append('categories', c));
        }
        if (filters.statuses?.length) {
            filters.statuses.forEach(s => params = params.append('statuses', s));
        }
        if (filters.minScore !== undefined) params = params.set('min_score', filters.minScore.toString());
        if (filters.maxScore !== undefined) params = params.set('max_score', filters.maxScore.toString());
        if (filters.dateFrom) params = params.set('date_from', filters.dateFrom.toISOString());
        if (filters.dateTo) params = params.set('date_to', filters.dateTo.toISOString());
        if (filters.north !== undefined) params = params.set('north', filters.north.toString());
        if (filters.south !== undefined) params = params.set('south', filters.south.toString());
        if (filters.east !== undefined) params = params.set('east', filters.east.toString());
        if (filters.west !== undefined) params = params.set('west', filters.west.toString());
        if (filters.page) params = params.set('page', filters.page.toString());
        if (filters.pageSize) params = params.set('page_size', filters.pageSize.toString());
        if (filters.sortBy) params = params.set('sort_by', filters.sortBy);
        if (filters.sortOrder) params = params.set('sort_order', filters.sortOrder);

        return this.http.get<PaginatedResponse<Report>>(`${environment.apiUrl}/reports`, { params })
            .pipe(map(response => this.transformReportResponse(response)));
    }

    /**
     * Get reports for map display.
     */
    getMapReports(bounds: { north: number; south: number; east: number; west: number }, filters?: ReportFilters): Observable<ReportMapItem[]> {
        let params = new HttpParams()
            .set('north', bounds.north.toString())
            .set('south', bounds.south.toString())
            .set('east', bounds.east.toString())
            .set('west', bounds.west.toString());

        if (filters?.categories?.length) {
            filters.categories.forEach(c => params = params.append('categories', c));
        }
        if (filters?.statuses?.length) {
            filters.statuses.forEach(s => params = params.append('statuses', s));
        }

        return this.http.get<any[]>(`${environment.apiUrl}/reports/map`, { params }).pipe(
            map(items => items.map(item => ({
                id: item.id,
                category: item.category,
                status: item.status,
                latitude: item.latitude,
                longitude: item.longitude,
                totalScore: item.total_score,
                confirmationCount: item.confirmation_count,
                createdAt: new Date(item.created_at)
            })))
        );
    }

    /**
     * Get current user's reports.
     */
    getMyReports(page: number = 1, pageSize: number = 20): Observable<PaginatedResponse<Report>> {
        return this.http.get<PaginatedResponse<Report>>(`${environment.apiUrl}/reports/my`, {
            params: { page: page.toString(), page_size: pageSize.toString() }
        }).pipe(map(response => this.transformReportResponse(response)));
    }

    /**
     * Get a single report by ID.
     */
    getReport(id: string): Observable<Report> {
        return this.http.get<Report>(`${environment.apiUrl}/reports/${id}`)
            .pipe(map(report => this.transformReport(report)));
    }

    /**
     * Update a report.
     */
    updateReport(id: string, data: { title?: string; description?: string; subcategory?: string }): Observable<Report> {
        return this.http.patch<Report>(`${environment.apiUrl}/reports/${id}`, data)
            .pipe(map(report => this.transformReport(report)));
    }

    /**
     * List every report for staff, newest first.
     */
    getAdminReports(page: number, status?: string, category?: string): Observable<PaginatedResponse<Report>> {
        const params: Record<string, string> = { page: page.toString() };
        if (status) params['status'] = status;
        if (category) params['category'] = category;

        return this.http.get<any>(`${environment.apiUrl}/admin/reports`, { params })
            .pipe(map(response => this.transformReportResponse(response)));
    }

    /**
     * Move a report to a new status (staff only).
     */
    setStatus(id: string, status: ReportStatus, notes?: string): Observable<Report> {
        return this.http.patch<any>(`${environment.apiUrl}/admin/reports/${id}/status`, { status, notes })
            .pipe(map(report => this.transformReport(report)));
    }

    /**
     * Delete a local draft report.
     */
    async deleteLocalReport(clientId: string): Promise<void> {
        await this.storage.deleteReport(clientId);
        this._localReports.update(reports =>
            reports.filter(r => r.clientId !== clientId)
        );
    }

    // ============ Helpers ============

    private updateLocalReportStatus(clientId: string, status: LocalReport['status']): void {
        this._localReports.update(reports =>
            reports.map(r => r.clientId === clientId ? { ...r, status } : r)
        );
    }

    private transformReportResponse(response: any): PaginatedResponse<Report> {
        return {
            total: response.total,
            page: response.page,
            pageSize: response.page_size,
            totalPages: response.total_pages,
            items: response.items.map((item: any) => this.transformReport(item))
        };
    }

    private transformReport(data: any): Report {
        return {
            id: data.id,
            clientId: data.client_id,
            category: data.category,
            subcategory: data.subcategory,
            title: data.title,
            description: data.description,
            latitude: data.latitude,
            longitude: data.longitude,
            locationAccuracy: data.location_accuracy,
            address: data.address,
            status: data.status,
            totalScore: data.total_score,
            confirmationCount: data.confirmation_count,
            flagCount: data.flag_count,
            isEligibleForEscalation: data.is_eligible_for_escalation,
            capturedAt: new Date(data.captured_at),
            submittedAt: data.submitted_at ? new Date(data.submitted_at) : undefined,
            createdAt: new Date(data.created_at),
            updatedAt: new Date(data.updated_at),
            media: (data.media || []).map((m: any) => ({
                id: m.id,
                mediaType: m.media_type,
                mimeType: m.mime_type,
                fileSize: m.file_size,
                width: m.width,
                height: m.height,
                duration: m.duration,
                storageUrl: m.storage_url,
                uploadStatus: m.upload_status
            })),
            statusHistory: (data.status_history || []).map((e: any) => ({
                id: e.id,
                previousStatus: e.previous_status,
                newStatus: e.new_status,
                changeSource: e.change_source,
                notes: e.notes,
                createdAt: new Date(e.created_at)
            })),
            reporterTrustScore: data.reporter_trust_score,
            isOwnReport: data.is_own_report
        };
    }
}
