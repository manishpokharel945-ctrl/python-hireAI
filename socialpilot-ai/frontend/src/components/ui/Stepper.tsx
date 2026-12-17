import { Check } from 'lucide-react';
import { cn } from '@/utils/cn';

export interface StepItem {
  id: string;
  title: string;
  description?: string;
}

export interface StepperProps {
  steps: StepItem[];
  currentStep: number; // 0-based index
}

export default function Stepper({ steps, currentStep }: StepperProps) {
  return (
    <nav aria-label="Progress">
      <ol className="flex items-center justify-between gap-2">
        {steps.map((step, idx) => {
          const completed = idx < currentStep;
          const active = idx === currentStep;
          return (
            <li key={step.id} className="flex-1 flex items-center gap-2">
              <div className="flex items-center gap-2.5 min-w-0">
                <span
                  className={cn(
                    'flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-semibold border',
                    completed && 'bg-success-600 border-success-600 text-white',
                    active && 'bg-accent-600 border-accent-600 text-white',
                    !completed && !active && 'bg-white border-gray-300 text-gray-500'
                  )}
                >
                  {completed ? <Check className="w-4 h-4" /> : idx + 1}
                </span>
                <div className="hidden sm:block min-w-0">
                  <p className={cn('text-xs font-semibold truncate', active ? 'text-gray-900' : 'text-gray-500')}>
                    {step.title}
                  </p>
                  {step.description && (
                    <p className="text-[11px] text-gray-400 truncate">{step.description}</p>
                  )}
                </div>
              </div>
              {idx < steps.length - 1 && (
                <div className={cn('flex-1 h-0.5', completed ? 'bg-success-500' : 'bg-gray-200')} />
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
