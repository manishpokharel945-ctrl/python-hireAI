import { useEffect, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import toast from 'react-hot-toast';
import { useAuth } from '@/contexts/AuthContext';
import { api } from '@/services/api';
import Button from '@/components/ui/Button';
import Card from '@/components/ui/Card';
import PageHeader from '@/components/ui/PageHeader';

const STEPS = [
  'Register', 'Business profile', 'Category', 'Business information', 'Products and knowledge',
  'Connect social accounts', 'Configure AI', 'Automation mode', 'Test AI', 'Activate workspace',
];

export default function OnboardingPage() {
  const { activeBusiness } = useAuth();
  const progress = useQuery({
    queryKey: ['onboarding', activeBusiness?.id],
    queryFn: () => api.get<{ current_step: number; completed_steps: number[]; skipped_steps: number[]; data: Record<string, unknown>; completed_at: string | null }>('/onboarding'),
    enabled: !!activeBusiness,
  });
  const [step, setStep] = useState(1);
  useEffect(() => {
    if (progress.data?.current_step) setStep(progress.data.current_step);
  }, [progress.data?.current_step]);
  const saveMutation = useMutation({
    mutationFn: (completed: boolean) => api.put('/onboarding', {
      current_step: step,
      completed_steps: Array.from({ length: step - 1 }, (_, i) => i + 1),
      skipped_steps: [],
      data: {},
      completed,
    }),
    onSuccess: () => toast.success('Setup progress saved.'),
  });

  return (
    <div className="p-6 max-w-4xl mx-auto space-y-6">
      <PageHeader title="Finish setup" description="Resume a guided, resumable onboarding checklist." />
      <Card className="p-5">
        <div className="grid grid-cols-5 gap-2 mb-6">
          {STEPS.map((label, index) => (
            <button key={label} onClick={() => setStep(index + 1)} className={`rounded-lg border p-2 text-xs ${step === index + 1 ? 'border-accent-500 bg-accent-50' : 'border-gray-200'}`}>
              {index + 1}. {label}
            </button>
          ))}
        </div>
        <h2 className="text-lg font-semibold">{STEPS[step - 1]}</h2>
        <p className="text-sm text-gray-500 mt-2">
          This step is saved to your workspace. Optional steps can be skipped and completed later.
        </p>
        <div className="flex justify-between mt-6">
          <Button variant="outline" disabled={step === 1} onClick={() => setStep((value) => Math.max(1, value - 1))}>Previous</Button>
          <div className="flex gap-2">
            <Button variant="outline" loading={saveMutation.isPending} onClick={() => saveMutation.mutate(false)}>Skip / Save</Button>
            <Button loading={saveMutation.isPending} onClick={() => saveMutation.mutate(step === 10)}>Continue</Button>
          </div>
        </div>
      </Card>
    </div>
  );
}
