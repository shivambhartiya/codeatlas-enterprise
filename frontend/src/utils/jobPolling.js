const delay = (ms) => new Promise((resolve) => window.setTimeout(resolve, ms));

export async function pollJob(fetchJob, { interval = 3500, timeout = 900000, onUpdate } = {}) {
  const startedAt = Date.now();

  while (Date.now() - startedAt < timeout) {
    let response;
    try {
      response = await fetchJob();
    } catch (error) {
      const detail = error?.response?.data?.detail;
      throw new Error(detail || error.message || 'Unable to read background job status.');
    }
    const job = response.data;
    onUpdate?.(job);

    if (job.status === 'completed') {
      return job.result;
    }
    if (job.status === 'failed') {
      throw new Error(job.error || job.message || 'Background job failed.');
    }

    await delay(interval);
  }

  throw new Error('IBM Bob is still working. Please try refreshing this section in a moment.');
}

export async function resolveStartedJob(startResponse, fetchJob, options) {
  const job = startResponse.data;
  options?.onUpdate?.(job);
  if (job.status === 'completed') {
    return job.result;
  }
  if (!job.job_id) {
    throw new Error(job.error || 'The job did not return an id.');
  }
  return pollJob(() => fetchJob(job.job_id), options);
}
