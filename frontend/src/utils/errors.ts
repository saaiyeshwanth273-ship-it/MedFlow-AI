import { ApiError } from "../api/client";

/** Extract a safe user-facing message from an unknown error without leaking raw internals. */
export function getErrorMessage(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback;
}
