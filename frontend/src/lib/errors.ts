/** Rate limit (HTTP 429) ka ek hi paigham, har page ke error mapper mein wahi. */
export const RATE_LIMITED_MESSAGE = "You are doing that too often. Wait a minute, then try again.";
export const isRateLimited = (status: number, code: string): boolean => code === "RATE_LIMITED" || (status === 429 && code === "UNKNOWN");
