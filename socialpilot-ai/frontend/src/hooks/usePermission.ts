import { useAuth } from '@/contexts/AuthContext';

export function usePermission(permission: string): boolean {
  const { membership } = useAuth();
  if (!membership) return false;
  return membership.permissions.includes(permission);
}

export function usePermissions(permissions: string[]): boolean[] {
  const { membership } = useAuth();
  if (!membership) return permissions.map(() => false);
  return permissions.map((p) => membership.permissions.includes(p));
}
