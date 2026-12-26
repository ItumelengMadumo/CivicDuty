import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';

import { environment } from '@env/environment';

type Params = Record<string, string | number | boolean>;

/** Requests to the API, as promises. */
@Injectable({ providedIn: 'root' })
export class ApiService {
    private http = inject(HttpClient);

    get<T>(path: string, params: Params = {}): Promise<T> {
        return firstValueFrom(this.http.get<T>(environment.apiUrl + path, { params }));
    }

    download(path: string, params: Params = {}): Promise<Blob> {
        return firstValueFrom(this.http.get(environment.apiUrl + path, { params, responseType: 'blob' }));
    }

    post<T = void>(path: string, body: unknown = null): Promise<T> {
        return firstValueFrom(this.http.post<T>(environment.apiUrl + path, body));
    }

    patch<T = void>(path: string, body: unknown): Promise<T> {
        return firstValueFrom(this.http.patch<T>(environment.apiUrl + path, body));
    }

    put<T = void>(path: string): Promise<T> {
        return firstValueFrom(this.http.put<T>(environment.apiUrl + path, null));
    }

    delete<T = void>(path: string): Promise<T> {
        return firstValueFrom(this.http.delete<T>(environment.apiUrl + path));
    }

    /** Upload a file straight to storage, with an address the API signed. */
    async upload(url: string, file: Blob, mimeType: string): Promise<void> {
        await firstValueFrom(this.http.put(url, file, { headers: { 'Content-Type': mimeType }, responseType: 'text' }));
    }
}
