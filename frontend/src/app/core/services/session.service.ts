import { Injectable, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';

import { EstateSetup, Profile } from '../models';
import { ApiService } from './api.service';

const TOKEN = 'civicduty_token';
const PROFILE = 'civicduty_profile';
const ESTATE = 'civicduty_estate';
const SETUP = 'civicduty_setup';

function read<T>(key: string): T | null {
    try {
        return JSON.parse(localStorage.getItem(key) ?? 'null');
    } catch {
        return null;
    }
}

/** Who is signed in, and which of their estates is open. Kept on the device for use offline. */
@Injectable({ providedIn: 'root' })
export class SessionService {
    private api = inject(ApiService);
    private router = inject(Router);

    readonly token = signal(localStorage.getItem(TOKEN));
    readonly profile = signal(read<Profile>(PROFILE));
    private estateId = signal(localStorage.getItem(ESTATE));
    readonly setup = signal(read<EstateSetup>(SETUP));

    readonly membership = computed(() => {
        const memberships = this.profile()?.memberships ?? [];
        return memberships.find(m => m.estate.id === this.estateId()) ?? (memberships.length === 1 ? memberships[0] : null);
    });
    readonly role = computed(() => this.membership()?.role);
    readonly isManager = computed(() => this.role() === 'manager');
    readonly hasOversight = computed(() => this.isManager() || this.role() === 'director');

    /** The API path of something in the open estate. */
    estatePath(path = ''): string {
        return `/estates/${this.membership()!.estate.id}${path}`;
    }

    /** Bring the stored session up to date when the app starts. */
    async initialize(): Promise<void> {
        if (this.token()) {
            await this.refresh().catch(() => undefined); // Offline: carry on with what is stored
        }
    }

    async refresh(): Promise<void> {
        const profile = await this.api.get<Profile>('/auth/me');
        this.profile.set(profile);
        localStorage.setItem(PROFILE, JSON.stringify(profile));
        await this.loadSetup();
    }

    async loadSetup(): Promise<void> {
        const membership = this.membership();
        if (this.setup()?.estate.id !== membership?.estate.id) {
            this.setup.set(null);
            localStorage.removeItem(SETUP);
        }
        if (!membership) return;
        const setup = await this.api.get<EstateSetup>(this.estatePath());
        this.setup.set(setup);
        localStorage.setItem(SETUP, JSON.stringify(setup));
    }

    async openEstate(id: string): Promise<void> {
        this.estateId.set(id);
        localStorage.setItem(ESTATE, id);
        await this.loadSetup();
    }

    async signIn(email: string, password: string): Promise<void> {
        await this.start(await this.api.post('/auth/login', { email, password }));
    }

    async register(code: string, account: { email: string; password: string; display_name: string }): Promise<void> {
        await this.start(await this.api.post(`/invitations/${code}/register`, account));
    }

    private async start(response: { access_token: string }): Promise<void> {
        this.token.set(response.access_token);
        localStorage.setItem(TOKEN, response.access_token);
        await this.refresh();
    }

    /** Sign out. Unsent reports stay on the device until the same person signs in again. */
    end(): void {
        for (const key of [TOKEN, PROFILE, ESTATE, SETUP]) localStorage.removeItem(key);
        this.token.set(null);
        this.profile.set(null);
        this.estateId.set(null);
        this.setup.set(null);
        // While the app is still starting, the route guards do this
        if (this.router.navigated) void this.router.navigate(['/login']);
    }
}
