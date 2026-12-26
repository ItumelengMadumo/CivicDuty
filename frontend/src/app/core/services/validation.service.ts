import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';

import { environment } from '@env/environment';
import { Validation, ValidationCreate, ValidationType } from '../models';
import { isRetryable } from '../api-error';
import { StorageService } from './storage.service';

@Injectable({
    providedIn: 'root'
})
export class ValidationService {
    private http = inject(HttpClient);
    private storage = inject(StorageService);

    private readonly baseUrl = `${environment.apiUrl}/validations`;

    /**
     * Respond to a report. Returns false if there was no connection and the
     * response was queued for later.
     */
    async createValidation(validation: ValidationCreate): Promise<boolean> {
        try {
            await this.send(validation);
            return true;
        } catch (error) {
            if (!isRetryable(error)) throw error;
            await this.storage.addToSyncQueue('validation', 'create', validation);
            return false;
        }
    }

    /**
     * Send a response straight to the server.
     */
    async send(validation: ValidationCreate): Promise<void> {
        await firstValueFrom(this.http.post(this.baseUrl, {
            report_id: validation.reportId,
            validation_type: validation.validationType,
            latitude: validation.latitude,
            longitude: validation.longitude
        }));
    }

    /**
     * Get the responses to a report, newest first.
     */
    async getReportValidations(reportId: string): Promise<Validation[]> {
        const items = await firstValueFrom(this.http.get<any[]>(`${this.baseUrl}/reports/${reportId}`));
        return items.map(toValidation);
    }

    /**
     * Get the current user's response to a report, if any.
     */
    async getUserValidation(reportId: string): Promise<Validation | null> {
        const summary = await firstValueFrom(this.http.get<any>(`${this.baseUrl}/reports/${reportId}/summary`));
        return summary.user_validation ? toValidation(summary.user_validation) : null;
    }

    /**
     * Get validation type options with descriptions.
     */
    getValidationTypes(): { value: ValidationType; label: string; icon: string; description: string }[] {
        return [
            { value: 'confirm', label: 'Confirm', icon: '✓', description: 'I have seen this issue too' },
            { value: 'flag_false', label: 'Inaccurate', icon: '⚠', description: 'This report seems wrong' },
            { value: 'flag_duplicate', label: 'Duplicate', icon: '⧉', description: 'This was already reported' },
            { value: 'flag_malicious', label: 'Abuse', icon: '🚫', description: 'This is spam or abusive' }
        ];
    }
}

function toValidation(data: any): Validation {
    return {
        id: data.id,
        reportId: data.report_id,
        validationType: data.validation_type,
        weight: data.weight,
        distanceFromReport: data.distance_from_report ?? undefined,
        createdAt: new Date(data.created_at)
    };
}
