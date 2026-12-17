import React from 'react';
import { Calendar } from 'lucide-react';
import { cn } from '@/utils/cn';

export interface DatePickerProps extends Omit<React.InputHTMLAttributes<HTMLInputElement>, 'type'> {
  label?: string;
  error?: string;
}

const DatePicker = React.forwardRef<HTMLInputElement, DatePickerProps>(
  ({ label, error, className, id, ...props }, ref) => {
    const pickerId = id || (label ? label.toLowerCase().replace(/\s+/g, '-') : undefined);
    return (
      <div className="space-y-1.5">
        {label && (
          <label htmlFor={pickerId} className="block text-sm font-medium text-gray-700">
            {label}
          </label>
        )}
        <div className="relative">
          <Calendar className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            ref={ref}
            id={pickerId}
            type="date"
            className={cn(
              'block w-full rounded-lg border pl-9 pr-3 py-2 text-sm shadow-sm bg-white',
              'focus:outline-none focus:ring-2 focus:ring-offset-0',
              error
                ? 'border-error-500 focus:ring-error-500/20'
                : 'border-gray-300 focus:border-accent-500 focus:ring-accent-500/20',
              className
            )}
            {...props}
          />
        </div>
        {error && <p className="text-xs text-error-600">{error}</p>}
      </div>
    );
  }
);

DatePicker.displayName = 'DatePicker';
export default DatePicker;
