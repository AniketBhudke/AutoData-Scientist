import { Alert, Card, PageHeader } from "../components/ui";

export default function AdminSectionPage({ title, subtitle }) {
  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader title={title} subtitle={subtitle} />
      <Card>
        <Alert tone="info">This administration module is part of the phased portal rollout. The backend authorization and navigation architecture is active; detailed controls are being added in the next implementation phase.</Alert>
      </Card>
    </div>
  );
}
