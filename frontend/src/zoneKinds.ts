import { Ban, Flame, Footprints, Forklift, ShieldCheck, Truck, type LucideIcon } from 'lucide-react';
import type { ZoneKind } from './types';

type ZoneKindDetails = {
  label: string;
  icon: LucideIcon;
  color: string;
  iconClass: string;
  selectedClass: string;
  ruleLabel: string;
  subtitle?: string;
  vehicle?: { singular: string; plural: string };
};

export const zoneKinds: Record<ZoneKind, ZoneKindDetails> = {
  fire_smoke: {
    label: 'Fire & smoke', icon: Flame, color: '#ea580c',
    iconClass: 'text-orange-700', selectedClass: 'border-orange-500 bg-orange-50',
    ruleLabel: 'Fire, smoke & nearby people', subtitle: 'Detect fire, smoke and people nearby (image-based estimate)',
  },
  ppe: {
    label: 'PPE compliance', icon: ShieldCheck, color: '#3b82f6',
    iconClass: 'text-blue-900', selectedClass: 'border-blue-900 bg-blue-50',
    ruleLabel: 'Required PPE', subtitle: 'โซนตรวจอุปกรณ์ PPE บนตัวคน',
  },
  restricted: {
    label: 'Restricted / no entry', icon: Ban, color: '#f59e0b',
    iconClass: 'text-amber-600', selectedClass: 'border-amber-500 bg-amber-50',
    ruleLabel: 'No person entry', subtitle: 'โซนห้ามคนเข้า',
  },
  worker_walkway: {
    label: 'Worker walkway', icon: Footprints, color: '#10b981',
    iconClass: 'text-emerald-700', selectedClass: 'border-emerald-500 bg-emerald-50',
    ruleLabel: 'People outside walkway', subtitle: 'ทางเดินคนงาน · แจ้งเตือนเมื่อคนอยู่นอกทางเดิน',
  },
  truck_pathway: {
    label: 'Truck pathway', icon: Truck, color: '#0891b2',
    iconClass: 'text-cyan-700', selectedClass: 'border-cyan-500 bg-cyan-50',
    ruleLabel: 'Person entry and truck exit', vehicle: { singular: 'truck', plural: 'trucks' },
  },
  forklift_pathway: {
    label: 'Forklift pathway', icon: Forklift, color: '#8b5cf6',
    iconClass: 'text-violet-600', selectedClass: 'border-violet-500 bg-violet-50',
    ruleLabel: 'Person entry and forklift exit', vehicle: { singular: 'forklift', plural: 'forklifts' },
  },
  vehicle_pathway: {
    label: 'Vehicle pathway', icon: Truck, color: '#8b5cf6',
    iconClass: 'text-violet-600', selectedClass: 'border-violet-500 bg-violet-50',
    ruleLabel: 'Person entry and vehicle exit', vehicle: { singular: 'vehicle', plural: 'vehicles' },
  },
};

export const newZoneKinds: ZoneKind[] = ['ppe', 'restricted', 'truck_pathway', 'forklift_pathway', 'fire_smoke', 'worker_walkway'];
