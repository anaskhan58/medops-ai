import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { PatientForm } from "@/app/(console)/patients/new/patient-form";
import { Alert, Card, PageHeader, Skeleton } from "@/components/ui";
import { getCurrentUser } from "@/lib/dal";
import { canWrite } from "@/lib/roles";

export const metadata: Metadata = { title: "Register patient" };

export default function NewPatientPage() {
  return (
    <>
      <PageHeader
        title="Register patient"
        description="Administrative details only - this system stores no clinical information."
        action={<Link href="/patients" className="text-sm text-teal-700 hover:underline">Back to patients</Link>}
      />
      <Card className="max-w-2xl">
        <Suspense fallback={<Skeleton className="h-80" />}>
          <Gate />
        </Suspense>
      </Card>
    </>
  );
}

async function Gate() {
  const user = await getCurrentUser();
  if (!canWrite(user.role)) {
    return <Alert tone="info">Your role ({user.role}) can view patients but not register them.</Alert>;
  }
  return <PatientForm />;
}
