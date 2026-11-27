/** Return shape shared by form Server Actions used with React's useActionState. */
export type ActionState = {
  error?: string;
  ok?: boolean;
  /** echo back non-secret input so the form isn't wiped on error */
  values?: Record<string, string>;
  /** short success message to show next to the form */
  message?: string;
};
