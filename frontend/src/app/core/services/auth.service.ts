import { Injectable, signal, computed } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Router } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { v4 as uuidv4 } from 'uuid';

import { environment } from '@env/environment';
import { TokenResponse, AuthState, User } from '../models';

/** Convert an API user to the app's model. */
export function toUser(data: any): User {
    return {
        id: data.id,
        role: data.role,
        status: data.status,
        trustScore: data.trust_score,
        reportsSubmitted: data.reports_submitted,
        reportsConfirmed: data.reports_confirmed,
        validationsGiven: data.validations_given,
        createdAt: new Date(data.created_at),
        isAnonymous: data.is_anonymous,
        displayName: data.display_name ?? undefined,
        email: data.email ?? undefined,
        phone: data.phone ?? undefined,
        emailVerified: data.email_verified,
        phoneVerified: data.phone_verified
    };
}

@Injectable({
    providedIn: 'root'
})
export class AuthService {
    private readonly TOKEN_KEY = 'civicduty_token';
    private readonly USER_KEY = 'civicduty_user';
    private readonly DEVICE_ID_KEY = 'civicduty_device_id';

    private readonly PROFILE_KEY = 'civicduty_profile';

    private authState = signal<AuthState>({
        isAuthenticated: false,
        isAnonymous: true,
        userId: null,
        token: null,
        expiresAt: null
    });

    // Public computed signals
    readonly isAuthenticated = computed(() => this.authState().isAuthenticated);
    readonly isAnonymous = computed(() => this.authState().isAnonymous);
    readonly userId = computed(() => this.authState().userId);
    readonly token = computed(() => this.authState().token);

    private _user = signal<User | null>(null);
    readonly user = this._user.asReadonly();
    readonly isAdmin = computed(() => this._user()?.role === 'admin');
    readonly isModerator = computed(() => this.isAdmin() || this._user()?.role === 'moderator');

    constructor(
        private http: HttpClient,
        private router: Router
    ) { }

    /**
     * Initialize authentication on app startup.
     * Restores existing session or creates anonymous auth.
     */
    async initializeAuth(): Promise<void> {
        const storedToken = localStorage.getItem(this.TOKEN_KEY);
        const storedUser = localStorage.getItem(this.USER_KEY);

        if (storedToken && storedUser) {
            try {
                const userData = JSON.parse(storedUser);
                const expiresAt = new Date(userData.expiresAt);

                // Check if token is still valid
                if (expiresAt > new Date()) {
                    this.authState.set({
                        isAuthenticated: true,
                        isAnonymous: userData.isAnonymous,
                        userId: userData.userId,
                        token: storedToken,
                        expiresAt
                    });
                    await this.loadUser();
                    return;
                }
            } catch {
                // Invalid stored data, clear it
                this.clearStorage();
            }
        }

        // No valid session, authenticate anonymously
        await this.authenticateAnonymous();
    }

    /**
     * Authenticate with device fingerprint for anonymous usage.
     */
    async authenticateAnonymous(): Promise<void> {
        const deviceId = this.getOrCreateDeviceId();
        const fingerprint = await this.generateFingerprint(deviceId);

        try {
            const response = await firstValueFrom(
                this.http.post<TokenResponse>(`${environment.apiUrl}/auth/anonymous`, {
                    device_fingerprint: fingerprint,
                    platform: this.getPlatform(),
                    app_version: '1.0.0'
                })
            );

            await this.handleAuthResponse(response);
        } catch (error) {
            console.error('Anonymous auth failed:', error);
            // Leave signed out; the login page offers a retry
            this.authState.set({
                isAuthenticated: false,
                isAnonymous: true,
                userId: null,
                token: null,
                expiresAt: null
            });
        }
    }

    /**
     * Register a new identified account. Anonymous reports made earlier on this
     * device are deliberately not linked to it.
     */
    async register(email: string, password: string, displayName: string): Promise<void> {
        const response = await firstValueFrom(
            this.http.post<TokenResponse>(`${environment.apiUrl}/auth/register`, {
                email,
                password,
                display_name: displayName
            })
        );
        await this.handleAuthResponse(response);
    }

    /**
     * Login with credentials.
     */
    async login(email: string, password: string): Promise<void> {
        const response = await firstValueFrom(
            this.http.post<TokenResponse>(`${environment.apiUrl}/auth/login`, { email, password })
        );
        await this.handleAuthResponse(response);
    }

    /**
     * Load the signed-in user's profile, falling back to the last known one offline.
     */
    async loadUser(): Promise<void> {
        try {
            const data = await firstValueFrom(this.http.get<any>(`${environment.apiUrl}/auth/me`));
            const user = toUser(data);
            this._user.set(user);
            localStorage.setItem(this.PROFILE_KEY, JSON.stringify(user));
        } catch {
            const stored = localStorage.getItem(this.PROFILE_KEY);
            if (stored && this.isAuthenticated()) {
                this._user.set(JSON.parse(stored));
            }
        }
    }

    /**
     * Logout and clear session.
     */
    async logout(): Promise<void> {
        this.clearStorage();
        this._user.set(null);
        this.authState.set({
            isAuthenticated: false,
            isAnonymous: true,
            userId: null,
            token: null,
            expiresAt: null
        });

        // Re-authenticate anonymously before showing a page that needs a session
        await this.authenticateAnonymous();
        await this.router.navigate(['/map']);
    }

    /**
     * Get the current auth token for API requests.
     */
    getToken(): string | null {
        return this.authState().token;
    }

    /**
     * Check if the current token is expired.
     */
    isTokenExpired(): boolean {
        const expiresAt = this.authState().expiresAt;
        if (!expiresAt) return true;
        return expiresAt <= new Date();
    }

    private async handleAuthResponse(response: TokenResponse): Promise<void> {
        const isAnonymous = response.is_anonymous;
        const expiresAt = new Date(Date.now() + response.expires_in * 1000);

        this.authState.set({
            isAuthenticated: true,
            isAnonymous,
            userId: response.user_id,
            token: response.access_token,
            expiresAt
        });

        // Persist to storage
        localStorage.setItem(this.TOKEN_KEY, response.access_token);
        localStorage.setItem(this.USER_KEY, JSON.stringify({
            userId: response.user_id,
            isAnonymous,
            expiresAt: expiresAt.toISOString()
        }));

        await this.loadUser();
    }

    private clearStorage(): void {
        localStorage.removeItem(this.TOKEN_KEY);
        localStorage.removeItem(this.USER_KEY);
        localStorage.removeItem(this.PROFILE_KEY);
    }

    private getOrCreateDeviceId(): string {
        let deviceId = localStorage.getItem(this.DEVICE_ID_KEY);
        if (!deviceId) {
            deviceId = uuidv4();
            localStorage.setItem(this.DEVICE_ID_KEY, deviceId);
        }
        return deviceId;
    }

    private async generateFingerprint(deviceId: string): Promise<string> {
        // Combine device ID with browser characteristics
        const components = [
            deviceId,
            navigator.userAgent,
            navigator.language,
            screen.width + 'x' + screen.height,
            new Date().getTimezoneOffset().toString()
        ];

        const data = components.join('|');
        const encoder = new TextEncoder();
        const dataBuffer = encoder.encode(data);

        const hashBuffer = await crypto.subtle.digest('SHA-256', dataBuffer);
        const hashArray = Array.from(new Uint8Array(hashBuffer));
        return hashArray.map(b => b.toString(16).padStart(2, '0')).join('');
    }

    private getPlatform(): string {
        const ua = navigator.userAgent;
        if (/android/i.test(ua)) return 'android';
        if (/iPad|iPhone|iPod/.test(ua)) return 'ios';
        if (/Windows/.test(ua)) return 'windows';
        if (/Mac/.test(ua)) return 'macos';
        if (/Linux/.test(ua)) return 'linux';
        return 'web';
    }
}
