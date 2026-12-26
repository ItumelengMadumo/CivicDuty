import { Component, OnInit, computed, inject } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';

import { NetworkService } from './core/services/network.service';
import { OutboxService } from './core/services/outbox.service';
import { SessionService } from './core/services/session.service';
import { ToastComponent } from './shared/components/toast/toast.component';

@Component({
    selector: 'app-root',
    standalone: true,
    imports: [RouterOutlet, RouterLink, RouterLinkActive, ToastComponent],
    template: `
    @if (!network.isOnline()) {
      <div class="offline" role="status">
        You're offline. {{ outbox.mine().length ? outbox.mine().length + ' waiting to send.' : 'New reports will be kept and sent later.' }}
      </div>
    }
    <main [class.with-nav]="links().length"><router-outlet /></main>
    @if (links().length) {
      <nav>
        @for (link of links(); track link.path) {
          <a [routerLink]="link.path" routerLinkActive="active" [routerLinkActiveOptions]="{ exact: link.path === '/reports' }">
            <span class="icon">{{ link.icon }}</span>{{ link.label }}
            @if (link.badge) { <span class="count">{{ link.badge }}</span> }
          </a>
        }
      </nav>
    }
    <app-toast />
  `,
    styles: [`
    .offline { background: #b91c1c; color: white; text-align: center; padding: .5rem 1rem; font-size: .875rem; }
    .with-nav { display: block; padding-bottom: var(--nav-height); }
    nav {
      position: fixed; inset: auto 0 0; z-index: 1000; display: flex; justify-content: center;
      background: var(--surface); border-top: 1px solid var(--border); padding-bottom: env(safe-area-inset-bottom);
    }
    a {
      position: relative; flex: 1; max-width: 7rem; display: flex; flex-direction: column; align-items: center;
      padding: .625rem .125rem; font-size: .75rem; font-weight: 500; color: var(--text-secondary);
    }
    a.active { color: var(--primary); }
    .icon { font-size: 1.375rem; line-height: 1.3; }
    .count {
      position: absolute; top: .25rem; left: calc(50% + .5rem); min-width: 1.125rem; padding: 0 .25rem; border-radius: 999px;
      background: #b91c1c; color: white; font-size: .6875rem; text-align: center;
    }
  `]
})
export class AppComponent implements OnInit {
    network = inject(NetworkService);
    outbox = inject(OutboxService);
    private session = inject(SessionService);

    links = computed(() => {
        const membership = this.session.membership();
        if (!this.session.token() || !membership) return [];
        const links: { path: string; label: string; icon: string; badge?: number }[] = [
            { path: '/reports', label: 'Reports', icon: '📋', badge: this.outbox.mine().length },
            { path: '/map', label: 'Map', icon: '🗺️' },
            { path: '/reports/new', label: 'New', icon: '➕' }
        ];
        if (membership.handles_tip_offs) links.push({ path: '/tip-offs', label: 'Tip-offs', icon: '🔒' });
        if (this.session.hasOversight()) links.push({ path: '/manage', label: 'Manage', icon: '⚙️' });
        links.push({ path: '/profile', label: 'Profile', icon: '👤' });
        return links;
    });

    ngOnInit(): void {
        document.documentElement.dataset['theme'] = localStorage.getItem('theme') || 'light';
        this.network.initialize();
        void this.outbox.initialize();
    }
}
