import { useParams } from 'react-router-dom';
import Card from '@/components/ui/Card';
import PageHeader from '@/components/ui/PageHeader';

export default function LegalPage() {
  const { type } = useParams();
  const title = type === 'terms' ? 'Terms of Service' : type === 'cookies' ? 'Cookie Notice' : 'Privacy Policy';
  return (
    <div className="p-6 max-w-3xl mx-auto">
      <PageHeader title={title} description="DRAFT — replace with reviewed legal text before production launch." />
      <Card className="p-6 space-y-4 text-sm text-gray-700">
        <p>This page contains placeholder policy text and is not approved legal advice.</p>
        <p>SocialPilot AI stores workspace, account, conversation, lead, analytics and AI processing records only for the purposes described by the business deploying the platform.</p>
        <p>Personal data handling must be reviewed against applicable Nepal privacy requirements and Meta Platform Terms before pilot launch.</p>
        <p>Contact the deploying organization to make a privacy request, export request, or deletion request.</p>
      </Card>
    </div>
  );
}
