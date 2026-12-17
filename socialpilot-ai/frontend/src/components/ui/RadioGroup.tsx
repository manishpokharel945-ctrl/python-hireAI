import { cn } from '@/utils/cn';

export interface RadioOption {
  value: string;
  label: string;
  description?: string;
}

export interface RadioGroupProps {
  name: string;
  label?: string;
  value: string;
  onChange: (value: string) => void;
  options: RadioOption[];
  error?: string;
  className?: string;
}

export default function RadioGroup({
  name,
  label,
  value,
  onChange,
  options,
  error,
  className,
}: RadioGroupProps) {
  return (
    <fieldset className={cn('space-y-2', className)}>
      {label && <legend className="text-sm font-medium text-gray-700">{label}</legend>}
      <div className="space-y-2">
        {options.map((opt) => {
          const optId = `${name}-${opt.value}`;
          const selected = value === opt.value;
          return (
            <label
              key={opt.value}
              htmlFor={optId}
              className={cn(
                'flex items-start gap-3 rounded-lg border p-3 cursor-pointer transition-colors',
                selected
                  ? 'border-accent-500 bg-accent-50/40'
                  : 'border-gray-200 bg-white hover:bg-gray-50'
              )}
            >
              <input
                id={optId}
                type="radio"
                name={name}
                value={opt.value}
                checked={selected}
                onChange={() => onChange(opt.value)}
                className="mt-0.5 h-4 w-4 border-gray-300 text-accent-600 focus:ring-accent-500"
              />
              <div>
                <span className="block text-sm font-medium text-gray-900">{opt.label}</span>
                {opt.description && (
                  <span className="block text-xs text-gray-500">{opt.description}</span>
                )}
              </div>
            </label>
          );
        })}
      </div>
      {error && <p className="text-xs text-error-600" role="alert">{error}</p>}
    </fieldset>
  );
}
