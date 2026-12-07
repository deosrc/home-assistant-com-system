import type { HistoryRecord, MatchReason } from "./types";

/**
 * The filters of the Recent page; an empty string means "any". They are kept
 * in the URL's query string, so other pages can link to a filtered list.
 */
export interface HistoryFilters {
  /** A receiver's entry id. */
  receiver: string;
  /** A `targetKey`. */
  target: string;
  result: "" | "success" | "failed";
}

export const NO_FILTERS: HistoryFilters = {
  receiver: "",
  target: "",
  result: "",
};

export function filtersFromQuery(query: string): HistoryFilters {
  const params = new URLSearchParams(query);
  const result = params.get("result");
  return {
    receiver: params.get("receiver") ?? "",
    target: params.get("target") ?? "",
    result: result === "success" || result === "failed" ? result : "",
  };
}

/** The query string for the filters, with its "?", or an empty string. */
export function filtersToQuery(filters: HistoryFilters): string {
  const params = new URLSearchParams(
    Object.entries(filters).filter(([, value]) => value),
  );
  const query = params.toString();
  return query ? `?${query}` : "";
}

/**
 * The target filter value for why a receiver was included, such as
 * `area:office` or `everyone`. Being named is not a target of its own: the
 * receiver filter covers it.
 */
export function targetKey(reason: MatchReason): string | undefined {
  switch (reason.kind) {
    case "area":
    case "person":
      return `${reason.kind}:${reason.id}`;
    case "everyone":
    case "all_areas":
      return reason.kind;
    default:
      return undefined;
  }
}

/** The reverse of `targetKey`. */
export function targetReason(key: string): MatchReason {
  const [kind, ...id] = key.split(":");
  return { kind: kind as MatchReason["kind"], id: id.join(":") || undefined };
}

/**
 * Whether a notification passes the filters. The receiver and target must
 * match the same receiver result. The overall result is that of the whole
 * notification, counted as on the dashboard: failed when any receiver failed,
 * otherwise success.
 */
export function matchesFilters(
  record: HistoryRecord,
  { receiver, target, result }: HistoryFilters,
): boolean {
  if (result) {
    const failed = record.results.some((x) => x.result === "failed");
    if (failed !== (result === "failed")) return false;
  }
  if (!receiver && !target) return true;
  return record.results.some(
    (x) =>
      (!receiver || x.entry_id === receiver) &&
      (!target || !!x.reasons?.some((r) => targetKey(r) === target)),
  );
}
