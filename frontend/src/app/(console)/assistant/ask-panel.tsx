"use client";

import { useActionState, useState } from "react";

import { askAssistant, type AssistantState } from "@/app/actions/assistant";
import { AssistantAnswer } from "@/components/assistant-answer";
import { Alert, buttonClass, inputClass } from "@/components/ui";

const EXAMPLES = [
  "How much notice do I need to give to cancel an appointment?",
  "What documents do I need to register as a new patient?",
  "When are the walk-in vaccination sessions?",
  "Can I pay my bill in instalments?",
];

export function AskPanel() {
  const [state, formAction, pending] = useActionState<AssistantState, FormData>(askAssistant, {});
  const [question, setQuestion] = useState("");

  return (
    <div className="space-y-5">
      <form action={formAction} className="space-y-3">
        <label htmlFor="question" className="sr-only">
          Question
        </label>
        <textarea
          id="question"
          name="question"
          rows={3}
          maxLength={500}
          required
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about appointments, registration, billing, records or clinic logistics…"
          className={inputClass}
        />
        <div className="flex flex-wrap items-center gap-2">
          <button type="submit" disabled={pending} className={buttonClass.primary}>
            {pending ? "Searching the documents…" : "Ask"}
          </button>
          {pending ? (
            <span className="text-xs text-slate-500">Local models can take 15–30 seconds.</span>
          ) : null}
        </div>
        <div className="flex flex-wrap gap-2" aria-label="Example questions">
          {EXAMPLES.map((example) => (
            <button
              key={example}
              type="button"
              onClick={() => setQuestion(example)}
              className="rounded-full border border-slate-300 bg-white px-3 py-1 text-xs text-slate-600 hover:border-teal-600 hover:text-teal-800"
            >
              {example}
            </button>
          ))}
        </div>
      </form>

      {state.error ? <Alert tone="error">{state.error}</Alert> : null}
      {state.result ? (
        <div className="space-y-2">
          <p className="text-sm text-slate-500">
            You asked: <span className="text-slate-800">{state.question}</span>
          </p>
          <AssistantAnswer result={state.result} />
        </div>
      ) : null}
    </div>
  );
}
