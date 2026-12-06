import type { LucideIcon } from '@lucide/svelte';
import Car from '@lucide/svelte/icons/car';
import House from '@lucide/svelte/icons/house';
import Sofa from '@lucide/svelte/icons/sofa';
import PawPrint from '@lucide/svelte/icons/paw-print';
import Plane from '@lucide/svelte/icons/plane';
import HeartPulse from '@lucide/svelte/icons/heart-pulse';
import Stethoscope from '@lucide/svelte/icons/stethoscope';
import Banknote from '@lucide/svelte/icons/banknote';
import Smartphone from '@lucide/svelte/icons/smartphone';
import Shield from '@lucide/svelte/icons/shield';
import type { PolicyType } from '#lib/backend/types.js';

export const POLICY_TYPE_META: Record<PolicyType, { label: string; icon: LucideIcon }> = {
	car: { label: 'Car', icon: Car },
	home: { label: 'Home', icon: House },
	contents: { label: 'Contents', icon: Sofa },
	pet: { label: 'Pet', icon: PawPrint },
	travel: { label: 'Travel', icon: Plane },
	life: { label: 'Life', icon: HeartPulse },
	critical_illness: { label: 'Critical illness', icon: Stethoscope },
	income_protection: { label: 'Income protection', icon: Banknote },
	gadget: { label: 'Gadget', icon: Smartphone },
	other: { label: 'Other', icon: Shield }
};
