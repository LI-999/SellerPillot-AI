import { apiRequest, buildQuery } from "./client";
import type { PaginatedData, SyncJob, SyncJobType, SyncTriggerResponse } from "../types/api";

export function triggerSync(jobType: SyncJobType = "FULL"): Promise<SyncTriggerResponse> {
  return apiRequest<SyncTriggerResponse>("/sync/trigger", {
    method: "POST",
    body: JSON.stringify({ job_type: jobType })
  });
}

export function listSyncJobs(page = 1, pageSize = 10): Promise<PaginatedData<SyncJob>> {
  return apiRequest<PaginatedData<SyncJob>>(
    `/sync/jobs${buildQuery({ page, page_size: pageSize })}`
  );
}
