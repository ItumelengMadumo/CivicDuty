import { Routes } from '@angular/router';
import { adminGuard, moderatorGuard } from '../../core/guards/auth.guard';

export const ADMIN_ROUTES: Routes = [
    {
        path: '',
        loadComponent: () => import('./dashboard/admin-dashboard.component').then(m => m.AdminDashboardComponent),
        canActivate: [moderatorGuard]
    },
    {
        path: 'reports',
        loadComponent: () => import('./reports/admin-reports.component').then(m => m.AdminReportsComponent),
        canActivate: [moderatorGuard]
    },
    {
        path: 'users',
        loadComponent: () => import('./users/admin-users.component').then(m => m.AdminUsersComponent),
        canActivate: [adminGuard]
    },
    {
        path: 'exports',
        loadComponent: () => import('./exports/admin-exports.component').then(m => m.AdminExportsComponent),
        canActivate: [moderatorGuard]
    }
];
