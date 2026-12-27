import createClient from "openapi-fetch";
import type { paths } from "./generated/schema";

export type ApiPaths = paths;

export interface CreateApiOptions {
  baseUrl: string;
  getAccessToken?: () => string | null;
  onUnauthorized?: () => void;
}

export function createApi({ baseUrl, getAccessToken, onUnauthorized }: CreateApiOptions) {
  const client = createClient<paths>({ baseUrl });

  client.use({
    onRequest({ request }) {
      const token = getAccessToken?.();
      if (token) request.headers.set("Authorization", `Bearer ${token}`);
      return request;
    },
    onResponse({ response }) {
      if (response.status === 401) onUnauthorized?.();
      return response;
    },
  });

  return client;
}
