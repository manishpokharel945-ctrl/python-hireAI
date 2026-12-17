import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import toast from 'react-hot-toast';
import { useAuth } from '@/contexts/AuthContext';
import { api } from '@/services/api';
import type { ApiError } from '@/types';
import Button from '@/components/ui/Button';
import Card from '@/components/ui/Card';
import Input from '@/components/ui/Input';
import PageHeader from '@/components/ui/PageHeader';
import Select from '@/components/ui/Select';
import Stepper from '@/components/ui/Stepper';
import Textarea from '@/components/ui/Textarea';

const CATEGORY_LABELS: Record<string, string> = {
  clothing_fashion: 'Clothing & Fashion',
  restaurant_cafe: 'Restaurant & Cafe',
  retail_shop: 'Retail Shop',
  electronics: 'Electronics',
  educational_institute: 'Educational Institute',
  consultancy: 'Consultancy',
  ecommerce: 'E-Commerce',
  hotel_travel: 'Hotel & Travel',
  service_provider: 'Service Provider',
  digital_marketing: 'Digital Marketing Agency',
  other: 'Other',
};

const STEPS = [
  { id: 'basics', title: 'Business Basics', description: 'Name & category' },
  { id: 'locale', title: 'Contact & Locale', description: 'Timezone & currency' },
];

export default function CreateBusinessPage() {
  const [step, setStep] = useState(0);
  const [name, setName] = useState('');
  const [category, setCategory] = useState('');
  const [description, setDescription] = useState('');
  const [phone, setPhone] = useState('');
  const [email, setEmail] = useState('');
  const [address, setAddress] = useState('');
  const [timezone, setTimezone] = useState('Asia/Kathmandu');
  const [currency, setCurrency] = useState('NPR');
  const [loading, setLoading] = useState(false);

  const { refreshUser } = useAuth();
  const navigate = useNavigate();

  const { data: catData } = useQuery({
    queryKey: ['business-categories'],
    queryFn: () => api.get<{ categories: string[] }>('/businesses/categories'),
  });

  const categoryOptions = (catData?.categories || Object.keys(CATEGORY_LABELS)).map((c) => ({
    value: c,
    label: CATEGORY_LABELS[c] || c,
  }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      await api.post('/businesses', {
        name,
        category: category || undefined,
        description: description || undefined,
        phone: phone || undefined,
        email: email || undefined,
        address: address || undefined,
        timezone,
        currency,
      });
      await refreshUser();
      toast.success('Business workspace created!');
      navigate('/dashboard');
    } catch (err) {
      toast.error((err as ApiError).message || 'Failed to create business');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="p-6 max-w-2xl mx-auto">
      <PageHeader
        title="Create Business Workspace"
        description="Set up a workspace for your business"
        breadcrumbs={[{ label: 'Overview', to: '/dashboard' }, { label: 'New Business' }]}
      />

      <Card className="mb-6" padding="sm">
        <Stepper steps={STEPS} currentStep={step} />
      </Card>

      <Card>
        <form onSubmit={handleSubmit} className="space-y-4">
          {step === 0 && (
            <>
              <Input
                label="Business Name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                placeholder="e.g. Himalayan Loom Boutique"
              />
              <Select
                label="Category"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                options={categoryOptions}
                placeholder="Select a category"
              />
              <Textarea
                label="Description"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="What does your business offer?"
              />
              <div className="flex justify-end gap-3 pt-2">
                <Button variant="outline" onClick={() => navigate(-1)}>
                  Cancel
                </Button>
                <Button
                  onClick={() => {
                    if (!name.trim()) {
                      toast.error('Please enter a business name');
                      return;
                    }
                    setStep(1);
                  }}
                >
                  Next
                </Button>
              </div>
            </>
          )}

          {step === 1 && (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Input
                  label="Contact Phone"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="+977-98XXXXXXXX"
                />
                <Input
                  label="Contact Email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="hello@business.com"
                />
              </div>
              <Input
                label="Address"
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                placeholder="Kathmandu, Nepal"
              />
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Select
                  label="Timezone"
                  value={timezone}
                  onChange={(e) => setTimezone(e.target.value)}
                  options={[
                    { value: 'Asia/Kathmandu', label: 'Nepal Standard Time (UTC+05:45)' },
                    { value: 'Asia/Kolkata', label: 'India (UTC+05:30)' },
                    { value: 'UTC', label: 'UTC' },
                  ]}
                />
                <Select
                  label="Currency"
                  value={currency}
                  onChange={(e) => setCurrency(e.target.value)}
                  options={[
                    { value: 'NPR', label: 'NPR - Nepalese Rupee' },
                    { value: 'INR', label: 'INR - Indian Rupee' },
                    { value: 'USD', label: 'USD - US Dollar' },
                  ]}
                />
              </div>
              <div className="flex justify-between pt-2">
                <Button variant="outline" onClick={() => setStep(0)}>
                  Back
                </Button>
                <Button type="submit" loading={loading}>
                  Create Workspace
                </Button>
              </div>
            </>
          )}
        </form>
      </Card>
    </div>
  );
}
