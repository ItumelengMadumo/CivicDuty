import { Injectable, computed, inject, signal } from '@angular/core';
import { DBSchema, IDBPDatabase, openDB } from 'idb';

import { errorMessage, isRetryable } from '../api-error';
import { LocalMedia, OutboxItem, ReportDetail } from '../models';
import { ApiService } from './api.service';
import { NetworkService } from './network.service';
import { SessionService } from './session.service';

interface OutboxDB extends DBSchema {
    outbox: { key: string; value: OutboxItem };
}

const RETRY_EVERY_MS = 30_000;

/**
 * Reports on their way to the server. Each one is saved on the device first and
 * removed once the server has the report and all of its photos.
 */
@Injectable({ providedIn: 'root' })
export class OutboxService {
    private api = inject(ApiService);
    private network = inject(NetworkService);
    private session = inject(SessionService);

    private db: Promise<IDBPDatabase<OutboxDB>> = openDB<OutboxDB>('civicduty', 2, {
        upgrade(db) {
            // Version 1 held reports for the municipal app, which no server accepts any more
            for (const name of Array.from(db.objectStoreNames)) db.deleteObjectStore(name);
            db.createObjectStore('outbox', { keyPath: 'clientId' });
        }
    });
    private items = signal<OutboxItem[]>([]);
    private isSending = false;

    /** The signed-in person's unsent reports. Someone else's on this device stay hidden. */
    readonly mine = computed(() => this.items().filter(i => i.userId === this.session.profile()?.id));

    async initialize(): Promise<void> {
        await this.reload();
        window.addEventListener('network:online', () => this.sendAll());
        setInterval(() => this.sendAll(), RETRY_EVERY_MS);
        await this.sendAll();
    }

    private async reload(): Promise<void> {
        this.items.set(await (await this.db).getAll('outbox'));
    }

    private async save(item: OutboxItem): Promise<void> {
        await (await this.db).put('outbox', item);
        await this.reload();
    }

    async remove(clientId: string): Promise<void> {
        await (await this.db).delete('outbox', clientId);
        await this.reload();
    }

    async add(item: OutboxItem): Promise<void> {
        await this.save(item);
        await this.sendAll();
    }

    async retry(item: OutboxItem): Promise<void> {
        await this.save({ ...item, error: undefined });
        await this.sendAll();
    }

    async sendAll(): Promise<void> {
        if (this.isSending || !this.network.isOnline()) return;
        this.isSending = true;
        try {
            for (const item of this.mine().filter(i => !i.error)) {
                try {
                    await this.send(item);
                } catch (error) {
                    if (isRetryable(error)) break; // No connection: try the rest later too
                    const latest = await (await this.db).get('outbox', item.clientId);
                    if (latest) await this.save({ ...latest, error: errorMessage(error, 'The server refused this report') });
                }
            }
        } finally {
            this.isSending = false;
        }
    }

    /** Send one report. Progress is saved after every step, so a retry carries on where it stopped. */
    private async send(item: OutboxItem): Promise<void> {
        const reports = `/estates/${item.estateId}/reports`;
        if (!item.serverId) {
            const report = await this.api.post<ReportDetail>(reports, item.report);
            item = { ...item, serverId: report.id };
            await this.save(item);
        }
        while (item.media.length) {
            await this.upload(`${reports}/${item.serverId}`, item.media[0]);
            item = { ...item, media: item.media.slice(1) };
            await this.save(item);
        }
        await this.remove(item.clientId);
    }

    /** Upload one photo or video to a report that is on the server. */
    async upload(reportPath: string, media: LocalMedia): Promise<void> {
        const { media_id, upload_url } = await this.api.post<{ media_id: string; upload_url: string }>(
            `${reportPath}/media`, { mime_type: media.mimeType, file_size: media.fileSize }
        );
        await this.api.upload(upload_url, media.blob, media.mimeType);
        await this.api.post(`${reportPath}/media/${media_id}/confirm`);
    }
}
