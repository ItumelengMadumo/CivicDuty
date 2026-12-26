/** The API's data, with the names the API uses. */

export type Role = 'member' | 'guard' | 'contractor' | 'manager' | 'director';
export type ReportType = 'maintenance' | 'incident';
export type ReportStatus = 'submitted' | 'acknowledged' | 'in_progress' | 'resolved' | 'rejected' | 'duplicate';
export type Priority = 'low' | 'normal' | 'high' | 'urgent';
export type TipOffStatus = 'received' | 'acknowledged' | 'investigating' | 'closed';

export interface Estate {
    id: string;
    name: string;
    body_name: string;
    is_active: boolean;
}

export interface Zone {
    id: string;
    name: string;
    is_active: boolean;
}

export interface Unit {
    id: string;
    zone_id: string | null;
    name: string;
    occupant: string | null;
    is_active: boolean;
}

export interface Category {
    id: string;
    report_type: ReportType;
    name: string;
    icon: string;
    is_active: boolean;
}

export interface EstateSetup {
    estate: Estate;
    zones: Zone[];
    units: Unit[];
    categories: Category[];
    takes_tip_offs: boolean;
    tip_off_code: string | null;
}

export interface Membership {
    id: string;
    role: Role;
    handles_tip_offs: boolean;
    estate: Estate;
    unit: Unit | null;
}

export interface Profile {
    id: string;
    email: string;
    display_name: string;
    phone: string | null;
    is_platform_admin: boolean;
    memberships: Membership[];
}

export interface Person {
    id: string;
    display_name: string;
}

export interface Member {
    id: string;
    user: Person & { email: string; phone: string | null };
    role: Role;
    unit: Unit | null;
    handles_tip_offs: boolean;
    is_active: boolean;
    created_at: string;
}

export interface Invitation {
    id: string;
    code: string;
    role: Role;
    unit: Unit | null;
    label: string | null;
    created_at: string;
    expires_at: string;
}

export interface NewReport {
    client_id: string;
    report_type: ReportType;
    category_id: string;
    title: string;
    description: string | null;
    zone_id: string | null;
    unit_id: string | null;
    landmark: string | null;
    latitude: number | null;
    longitude: number | null;
    location_accuracy: number | null;
    captured_at: string;
}

export interface ReportSummary {
    id: string;
    number: number;
    report_type: ReportType;
    category: Category;
    title: string;
    zone: { id: string; name: string } | null;
    unit: { id: string; name: string } | null;
    landmark: string | null;
    latitude: number | null;
    longitude: number | null;
    status: ReportStatus;
    priority: Priority;
    captured_at: string;
    created_at: string;
    updated_at: string;
    affected_count: number;
    is_mine: boolean;
    is_assigned_to_me: boolean;
}

export interface ReportEvent {
    action: 'submitted' | 'status' | 'assigned' | 'priority' | 'note';
    detail: string | null;
    notes: string | null;
    actor_name: string | null;
    created_at: string;
}

export interface ReportDetail extends ReportSummary {
    description: string | null;
    location_accuracy: number | null;
    resolved_at: string | null;
    reporter: Person | null;
    assignee: Person | null;
    media: { id: string; media_type: 'photo' | 'video'; url: string; created_at: string }[];
    events: ReportEvent[];
    affects_me: boolean;
    allowed_statuses: ReportStatus[];
    can_manage: boolean;
    can_add_media: boolean;
    can_mark_affected: boolean;
}

export interface ReportPage {
    items: ReportSummary[];
    total: number;
    page: number;
    page_size: number;
}

export interface ReportStats {
    open_by_type: Record<ReportType, number>;
    open_by_priority: Record<Priority, number>;
    unassigned: number;
    resolved_last_30_days: number;
    average_days_to_resolve: number | null;
}

export interface TipOffForm {
    estate_name: string;
    is_open: boolean;
    staff: { id: string; display_name: string; role: Role; reads_tip_offs: boolean }[];
}

export interface TipOffMessage {
    from_reporter: boolean;
    handler_name: string | null;
    body: string;
    sent_on: string;
}

export interface TipOffCase {
    estate_name: string;
    subject: string;
    status: TipOffStatus;
    outcome: string | null;
    has_reader: boolean;
    messages: TipOffMessage[];
}

export interface TipOffSummary {
    id: string;
    subject: string;
    status: TipOffStatus;
    received_on: string;
}

export interface TipOffDetail extends TipOffSummary {
    outcome: string | null;
    messages: TipOffMessage[];
}

export interface AuditEntry {
    id: string;
    actor: Person;
    action: string;
    detail: Record<string, unknown> | null;
    created_at: string;
}

/** A photo or video on this device, ready to upload. */
export interface LocalMedia {
    id: string;
    mediaType: 'photo' | 'video';
    mimeType: string;
    fileSize: number;
    blob: Blob;
    thumbnailBlob?: Blob;
}

/** A report saved on this device until the server has all of it. */
export interface OutboxItem {
    clientId: string;
    userId: string;
    estateId: string;
    report: NewReport;
    media: LocalMedia[];
    serverId?: string;
    /** Why the server refused it. It is not sent again until the user asks. */
    error?: string;
}

export const ROLES: Record<Role, { label: string; help: string }> = {
    member: { label: 'Member', help: 'Tenant, owner or resident. Reports things and sees all maintenance.' },
    guard: { label: 'Guard', help: 'Sees every report and handles incidents.' },
    contractor: { label: 'Contractor', help: 'Sees and updates only the reports assigned to them.' },
    manager: { label: 'Manager', help: 'Runs the estate: assigns work, invites people, changes the setup.' },
    director: { label: 'Director or trustee', help: 'Sees everything and exports it, but changes nothing.' }
};

export const TYPES: Record<ReportType, { label: string; icon: string; color: string }> = {
    maintenance: { label: 'Maintenance', icon: '🔧', color: '#2563eb' },
    incident: { label: 'Incident', icon: '🚨', color: '#dc2626' }
};

export const STATUSES: Record<ReportStatus, { label: string; color: string }> = {
    submitted: { label: 'New', color: '#1d4ed8' },
    acknowledged: { label: 'Acknowledged', color: '#0e7490' },
    in_progress: { label: 'In progress', color: '#b45309' },
    resolved: { label: 'Resolved', color: '#047857' },
    rejected: { label: 'Rejected', color: '#b91c1c' },
    duplicate: { label: 'Duplicate', color: '#475569' }
};

export const PRIORITIES: Record<Priority, string> = { low: 'Low', normal: 'Normal', high: 'High', urgent: 'Urgent' };

export const TIP_OFF_STATUSES: Record<TipOffStatus, string> = {
    received: 'Received', acknowledged: 'Acknowledged', investigating: 'Investigating', closed: 'Closed'
};

/** The keys of one of the tables above, in order and with their type. */
export function keys<K extends string>(table: Record<K, unknown>): K[] {
    return Object.keys(table) as K[];
}

export function placeOf(report: ReportSummary): string {
    const parts = [report.zone?.name, report.unit?.name, report.landmark].filter(Boolean);
    return parts.join(', ') || 'Point on the map';
}
