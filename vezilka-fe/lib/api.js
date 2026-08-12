/**
 * Central API configuration.
 * Base URL is read from NEXT_PUBLIC_API_URL so it works on both server and client.
 */
const getApiBaseUrl = () => {
  const url = process.env.NEXT_PUBLIC_API_URL;
  // Explicit setting wins (including "" ⇒ same-origin via reverse proxy).
  if (typeof url === "string") return url.replace(/\/$/, "");
  if (process.env.NODE_ENV === "production") {
    throw new Error(
      "NEXT_PUBLIC_API_URL must be defined for production builds (use empty string for same-origin)."
    );
  }
  return "http://localhost:8000";
};

export const API_BASE_URL = getApiBaseUrl();

export default API_BASE_URL;
