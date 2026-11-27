/**
 * Friendly aliases over the types generated from the backend's OpenAPI schema
 * (`npm run gen:api`). Never hand-write API shapes: regenerate instead.
 */
import type { components } from "./schema";

type Schemas = components["schemas"];

export type UserOut = Schemas["UserOut"];
export type Role = UserOut["role"];
export type TokenResponse = Schemas["TokenResponse"];
export type PatientOut = Schemas["PatientOut"];
export type PatientPage = Schemas["PatientPage"];
export type ProviderOut = Schemas["ProviderOut"];
export type AppointmentOut = Schemas["AppointmentOut"];
export type AppointmentPage = Schemas["AppointmentPage"];
export type AppointmentStatus = AppointmentOut["status"];
export type VisitType = AppointmentOut["visit_type"];
export type Availability = Schemas["Availability"];
export type Slot = Schemas["Slot"];
export type DashboardSummary = Schemas["DashboardSummary"];
export type StatusCounts = Schemas["StatusCounts"];
export type DailyCount = Schemas["DailyCount"];
export type ProviderUtilization = Schemas["ProviderUtilization"];
export type AskResponse = Schemas["AskResponse"];
export type AnswerStatus = AskResponse["status"];
export type AssistantSource = Schemas["Source"];
export type KnowledgeDocument = Schemas["DocumentOut"];
export type IngestReport = Schemas["IngestReportOut"];
export type AgentResponse = Schemas["AgentResponse"];
export type AgentProposal = Schemas["ProposalOut"];
export type AgentOption = Schemas["Option"];
export type IntakeDocument = Schemas["IntakeDocumentOut"];
export type IntakeDocumentSummary = Schemas["IntakeDocumentSummary"];
export type ExtractedField = Schemas["ExtractedField"];
export type MatchedPatient = Schemas["MatchedPatient"];
export type DocumentType = Schemas["DocumentType"];
export type DocumentStatus = Schemas["DocumentStatus"];
export type TaskOut = Schemas["TaskOut"];
export type TaskStatus = Schemas["TaskStatus"];
export type OutboxSummary = Schemas["OutboxSummary"];
export type OutboxEvent = Schemas["OutboxEventOut"];
export type RunResult = Schemas["RunResult"];
