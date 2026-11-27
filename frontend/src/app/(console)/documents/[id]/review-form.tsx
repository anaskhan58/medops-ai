"use client";

import { useActionState, useState } from "react";

import { approveDocument } from "@/app/actions/documents";
import type { ActionState } from "@/app/actions/types";
import { Alert, buttonClass, inputClass, labelClass } from "@/components/ui";
import type { IntakeDocument } from "@/lib/api/types";
import { DOCUMENT_FIELDS, DOCUMENT_TYPES } from "@/lib/constants";
import { fullName, humanize } from "@/lib/format";
import { fieldLabel, prefill } from "@/lib/workflow";

type KnownType = (typeof DOCUMENT_TYPES)[number];

const HINTS: Record<string, string> = {
  date_of_birth: "YYYY-MM-DD or 12 April 1988",
  valid_until: "YYYY-MM-DD or 31 December 2027",
  mrn: "MRN-XXXXXXXX",
  urgency: "routine or urgent",
};

export function ReviewForm({ doc }: { doc: IntakeDocument }) {
  const [state, formAction, pending] = useActionState<ActionState, FormData>(approveDocument, {});
  const initialType = doc.doc_type === "unknown" ? "" : doc.doc_type;
  const [docType, setDocType] = useState<KnownType | "">(initialType as KnownType | "");
  const people = doc.patient ? [doc.patient] : doc.candidates;
  const [patientChoice, setPatientChoice] = useState(people.length === 1 ? people[0].id : people.length ? "" : "other");

  if (state.ok) return <Alert tone="success">{state.message}</Alert>;

  return (
    <form action={formAction} className="space-y-5">
      {state.error ? <Alert tone="error">{state.error}</Alert> : null}
      <input type="hidden" name="id" value={doc.id} />

      <div>
        <label htmlFor="doc_type" className={labelClass}>Document type</label>
        <select
          id="doc_type"
          name="doc_type"
          value={docType}
          onChange={(e) => setDocType(e.target.value as KnownType | "")}
          className={inputClass}
        >
          <option value="" disabled={initialType !== ""}>Choose a type…</option>
          {DOCUMENT_TYPES.map((t) => (
            <option key={t} value={t}>{humanize(t)}</option>
          ))}
        </select>
      </div>

      <fieldset>
        <legend className={labelClass}>Patient</legend>
        <div className="space-y-1.5 text-sm">
          {people.map((p) => (
            <label key={p.id} className="flex items-center gap-2">
              <input
                type="radio"
                name="patient_id"
                value={p.id}
                checked={patientChoice === p.id}
                onChange={() => setPatientChoice(p.id)}
              />
              {fullName(p)} <span className="font-mono text-xs text-slate-500">{p.mrn}</span>
            </label>
          ))}
          <label className="flex items-center gap-2">
            <input
              type="radio"
              name="patient_id"
              value="other"
              checked={patientChoice === "other"}
              onChange={() => setPatientChoice("other")}
            />
            Another patient, by MRN
          </label>
          {patientChoice === "other" ? (
            <input
              name="patient_mrn"
              aria-label="Patient MRN"
              placeholder="MRN-00000001"
              className={`${inputClass} max-w-xs font-mono`}
            />
          ) : null}
        </div>
      </fieldset>

      {docType ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {DOCUMENT_FIELDS[docType].map((name) => {
            const value = prefill(doc, name);
            return (
              <div key={`${docType}:${name}`}>
                <label htmlFor={`field-${name}`} className={labelClass}>{fieldLabel(name)}</label>
                <input type="hidden" name={`orig:${name}`} value={value} />
                <input
                  id={`field-${name}`}
                  name={`field:${name}`}
                  defaultValue={value}
                  placeholder={HINTS[name]}
                  className={`${inputClass} ${doc.fields[name] && !doc.fields[name].valid ? "border-red-300" : ""}`}
                />
              </div>
            );
          })}
        </div>
      ) : (
        <p className="text-sm text-slate-500">Choose the document type to see its fields.</p>
      )}

      <button type="submit" disabled={pending || !docType} className={buttonClass.primary}>
        {pending ? "Approving…" : "Approve"}
      </button>
    </form>
  );
}
