import { cn } from '@/utils/cn';

export interface AvatarProps {
  src?: string | null;
  name?: string;
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}

export default function Avatar({ src, name, size = 'md', className }: AvatarProps) {
  const sizes = { sm: 'w-8 h-8 text-xs', md: 'w-10 h-10 text-sm', lg: 'w-14 h-14 text-lg' };
  const initial = name?.trim().charAt(0).toUpperCase() || '?';

  if (src) {
    return (
      <img
        src={src}
        alt={name || 'Avatar'}
        className={cn('rounded-full object-cover shrink-0', sizes[size], className)}
      />
    );
  }
  return (
    <div
      aria-label={name || 'Avatar'}
      className={cn(
        'rounded-full bg-primary-800 text-white flex items-center justify-center font-semibold shrink-0',
        sizes[size],
        className
      )}
    >
      {initial}
    </div>
  );
}
