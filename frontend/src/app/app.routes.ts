import { Routes } from '@angular/router';

import { member, platformAdmin, signedIn } from './core/guards';

export const routes: Routes = [
    { path: '', redirectTo: 'reports', pathMatch: 'full' },

    // Open to anyone with the link
    { path: 'login', title: 'Sign in', loadComponent: () => import('./features/account/login.component').then(m => m.LoginComponent) },
    { path: 'join/:code', title: 'Join', loadComponent: () => import('./features/account/join.component').then(m => m.JoinComponent) },
    { path: 'tip-off/:code', title: 'Tip-off', loadComponent: () => import('./features/tip-offs/send-tip-off.component').then(m => m.SendTipOffComponent) },
    { path: 'case', title: 'Follow up', loadComponent: () => import('./features/tip-offs/case.component').then(m => m.CaseComponent) },

    { path: 'estates', title: 'Your estates', canActivate: [signedIn], loadComponent: () => import('./features/account/estates.component').then(m => m.EstatesComponent) },
    { path: 'profile', title: 'Profile', canActivate: [signedIn], loadComponent: () => import('./features/account/profile.component').then(m => m.ProfileComponent) },
    { path: 'platform', title: 'Platform', canActivate: [platformAdmin], loadComponent: () => import('./features/platform/platform.component').then(m => m.PlatformComponent) },

    { path: 'reports', title: 'Reports', canActivate: [member()], loadComponent: () => import('./features/reports/report-list.component').then(m => m.ReportListComponent) },
    { path: 'reports/new', title: 'New report', canActivate: [member()], loadComponent: () => import('./features/reports/report-create.component').then(m => m.ReportCreateComponent) },
    { path: 'reports/:id', title: 'Report', canActivate: [member()], loadComponent: () => import('./features/reports/report-detail.component').then(m => m.ReportDetailComponent) },
    { path: 'map', title: 'Map', canActivate: [member()], loadComponent: () => import('./features/reports/map.component').then(m => m.MapComponent) },

    { path: 'tip-offs', title: 'Tip-offs', canActivate: [member(s => s.membership()!.handles_tip_offs)], loadComponent: () => import('./features/tip-offs/tip-off-list.component').then(m => m.TipOffListComponent) },
    { path: 'tip-offs/:id', title: 'Tip-off', canActivate: [member(s => s.membership()!.handles_tip_offs)], loadComponent: () => import('./features/tip-offs/tip-off-detail.component').then(m => m.TipOffDetailComponent) },

    { path: 'manage', title: 'Manage', canActivate: [member(s => s.hasOversight())], loadComponent: () => import('./features/manage/overview.component').then(m => m.OverviewComponent) },
    { path: 'manage/people', title: 'People', canActivate: [member(s => s.hasOversight())], loadComponent: () => import('./features/manage/people.component').then(m => m.PeopleComponent) },
    { path: 'manage/layout', title: 'Estate setup', canActivate: [member(s => s.isManager())], loadComponent: () => import('./features/manage/layout.component').then(m => m.LayoutComponent) },
    { path: 'manage/activity', title: 'Activity', canActivate: [member(s => s.hasOversight())], loadComponent: () => import('./features/manage/activity.component').then(m => m.ActivityComponent) },

    { path: '**', redirectTo: 'reports' }
];
