import { Link } from 'react-router-dom';
import { Bot, Calendar, Check, Inbox, ShieldCheck, Sparkles, Users } from 'lucide-react';
import Button from '@/components/ui/Button';
import Card from '@/components/ui/Card';
import { useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '@/services/api';

const FEATURES = [
  {
    icon: Inbox,
    title: 'Unified Customer Inbox',
    desc: 'Manage customer messages from connected social accounts in one calm, organized workspace.',
  },
  {
    icon: Bot,
    title: 'Owner-Controlled AI',
    desc: 'AI drafts and assists using your business knowledge base — you stay in full control.',
  },
  {
    icon: Calendar,
    title: 'Content Studio & Calendar',
    desc: 'Draft, approve, and schedule posts with clear team approval workflows.',
  },
  {
    icon: Users,
    title: 'Customers & Leads CRM',
    desc: 'Keep track of inquiries, interested products, and follow-ups without spreadsheets.',
  },
  {
    icon: Sparkles,
    title: 'English & Nepali Ready',
    desc: 'Built for businesses in Nepal with full UTF-8 Devanagari support and NPR billing.',
  },
  {
    icon: ShieldCheck,
    title: 'Multi-Tenant & Role-Based',
    desc: 'Strict workspace isolation and granular staff permissions out of the box.',
  },
];

export default function LandingPage() {
  const plansQuery = useQuery({
    queryKey: ['public-plans'],
    queryFn: () => api.get<{ items: Array<{ code: string; name: string; price_amount: number; currency: string; billing_interval: string; entitlements: Record<string, unknown> }> }>('/billing/plans'),
  });
  useEffect(() => {
    document.title = 'SocialPilot AI — Social Media, Inbox & AI for Nepal';
    let meta = document.querySelector('meta[name="description"]');
    if (!meta) {
      meta = document.createElement('meta');
      meta.setAttribute('name', 'description');
      document.head.appendChild(meta);
    }
    meta.setAttribute('content', 'Manage social conversations, knowledge, content, leads and analytics for your Nepal business.');
  }, []);
  const plans: Array<{ name: string; price: string; period: string; featured: boolean; items: string[] }> = (plansQuery.data?.items || []).map((plan) => ({
    name: plan.name,
    price: `${plan.currency} ${plan.price_amount}`,
    period: `/${plan.billing_interval}`,
    featured: plan.code === 'growth',
    items: Object.entries(plan.entitlements).slice(0, 4).map(([key, value]) => `${key.replace(/_/g, ' ')}: ${value}`),
  }));
  return (
    <div>
      {/* Hero */}
      <section className="py-20 px-4 sm:px-6 bg-gray-50 border-b border-gray-200">
        <div className="max-w-4xl mx-auto text-center">
          <h1 className="text-3xl sm:text-5xl font-bold text-primary-950 tracking-tight">
            Manage Your Social Media & Customer Conversations with AI
          </h1>
          <p className="mt-4 text-base sm:text-lg text-gray-600 max-w-2xl mx-auto">
            SocialPilot AI helps small businesses organize customer inquiries, generate content,
            and manage social accounts from one simple dashboard.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <Link to="/register">
              <Button size="lg">Get Started Free</Button>
            </Link>
            <Link to="/login">
              <Button variant="outline" size="lg">Sign In</Button>
            </Link>
          </div>
        </div>
      </section>

      {/* Features */}
      <section id="features" className="py-16 px-4 sm:px-6 max-w-6xl mx-auto">
        <h2 className="text-2xl font-bold text-center text-gray-900 mb-10">
          Built for Real Small Businesses
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {FEATURES.map((f) => (
            <Card key={f.title}>
              <div className="w-10 h-10 rounded-lg bg-accent-50 flex items-center justify-center mb-4">
                <f.icon className="w-5 h-5 text-accent-600" />
              </div>
              <h3 className="font-semibold text-gray-900 mb-1.5">{f.title}</h3>
              <p className="text-sm text-gray-600">{f.desc}</p>
            </Card>
          ))}
        </div>
      </section>

      {/* Pricing */}
      <section id="pricing" className="py-16 px-4 sm:px-6 bg-gray-50 border-t border-gray-200">
        <div className="max-w-5xl mx-auto">
          <h2 className="text-2xl font-bold text-center text-gray-900 mb-10">
            Simple, Transparent Pricing
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {plans.map((plan) => (
              <Card
                key={plan.name}
                className={plan.featured ? 'border-accent-500 ring-1 ring-accent-500' : ''}
              >
                <h3 className="text-lg font-semibold text-gray-900">{plan.name}</h3>
                <div className="mt-2 mb-6">
                  <span className="text-2xl font-bold text-primary-950">{plan.price}</span>
                  <span className="text-sm text-gray-500">{plan.period}</span>
                </div>
                <ul className="space-y-2.5 mb-6">
                  {plan.items.map((item) => (
                    <li key={item} className="flex items-center gap-2 text-sm text-gray-600">
                      <Check className="w-4 h-4 text-success-600 shrink-0" />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
                <Link to="/register">
                  <Button variant={plan.featured ? 'primary' : 'outline'} className="w-full">
                    Start 14-Day Trial
                  </Button>
                </Link>
              </Card>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}
