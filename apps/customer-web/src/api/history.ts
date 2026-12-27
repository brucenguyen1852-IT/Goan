import { apiClient } from "@/api/client";
import type { Trip } from "@/types";

export async function getTripHistory(before?: string, limit = 20): Promise<Trip[]> {
  const { data } = await apiClient.get<Trip[]>("/trips", { params: { before, limit } });
  return data;
}
