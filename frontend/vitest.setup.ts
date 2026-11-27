import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// Unmount rendered components between tests (no global test APIs are enabled).
afterEach(() => cleanup());
