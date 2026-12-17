import React from 'react';
import { cn } from '@/utils/cn';

export interface CheckboxProps extends Omit<React.InputHTMLAttributes<HTMLInputElement>, 'type'> {
  label?: string;
  description?: string;
  error?: string;
}

const Checkbox = React.forwardRef<HTMLInputElement, CheckboxProps>(
  ({ label, description, error, className, id, ...props }, ref) => {
    const checkboxId = id || (label ? label.toLowerCase().replace(/\s+/g, '-') : undefined);
    return (
      <div className="space-y-1">
        <div className="flex items-start gap-2.5">
          <input
            ref={ref}
            id={checkboxId}
            type="checkbox"
            className={cn(
              'mt-0.5 h-4 w-4 rounded border-gray-300 text-accent-600',
              'focus:ring-2 focus:ring-accent-500 focus:ring-offset-1',
              'disabled:opacity-50 disabled:cursor-not-allowed',
              className
            )}
            {...props}
          />
          {(label || description) && (
            <div className="text-sm leading-5">
              {label && (
                <label htmlFor={checkboxId} className="font-medium text-gray-700 cursor-pointer">
                  {label}
                </label>
              )}
              {description && <p className="text-xs text-gray-500">{description}</p>}
            </div>
          )}
        </div>
        {error && <p className="text-xs text-error-600" role="alert">{error}</p>}
      </div>
    );
  }
);

Checkbox.displayName = 'Checkbox';
export default Checkbox;
