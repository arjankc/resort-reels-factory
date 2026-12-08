import type { LibraryResponse, RenderJobRecord } from '../../types/api';

interface RenderHistoryPanelProps {
  library: LibraryResponse | undefined;
  isLoading: boolean;
}

function statusTone(status: RenderJobRecord['status']): string {
  switch (status) {
    case 'completed':
      return 'text-emerald-300';
    case 'failed':
      return 'text-rose-300';
    case 'rendering':
    case 'validating':
      return 'text-amber-300';
    default:
      return 'text-zinc-400';
  }
}

export function RenderHistoryPanel({ library, isLoading }: RenderHistoryPanelProps) {
  const jobs = library?.jobs ?? [];
  const outputs = library?.outputs ?? [];

  // Jobs already expose downloads for completed renders — only list orphan MP4s here.
  const jobEdlIds = new Set(
    jobs
      .filter((j) => j.status === 'completed' && (j.output_url || j.output_filename))
      .map((j) => j.edl_id),
  );
  const orphanOutputs = outputs.filter((o) => !jobEdlIds.has(o.edl_id));

  return (
    <div className="mx-auto max-w-4xl space-y-4 p-4">
      <header>
        <h2 className="text-lg font-semibold text-zinc-100">Render history</h2>
        <p className="text-sm text-zinc-400">Past render jobs and finished MP4 exports from the local cache.</p>
      </header>

      {isLoading ? (
        <p className="text-sm text-zinc-500">Loading render history…</p>
      ) : jobs.length === 0 && orphanOutputs.length === 0 ? (
        <div className="rounded-xl border border-dashed border-zinc-800 px-6 py-12 text-center text-sm text-zinc-500">
          No renders yet. Complete a storyboard in Studio and export an MP4.
        </div>
      ) : (
        <>
          <section className="space-y-2">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Jobs</h3>
            <ul className="space-y-2">
              {jobs.map((job) => (
                <li
                  key={job.job_id}
                  className="rounded-xl border border-zinc-800 bg-zinc-900/60 px-4 py-3 text-sm"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium text-zinc-100">{job.edl_id}</span>
                    <span className={`text-xs font-semibold uppercase ${statusTone(job.status)}`}>
                      {job.status}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-zinc-400">{job.message}</p>
                  {job.output_url && job.status === 'completed' && (
                    <a
                      href={`${job.output_url}?download=1`}
                      className="mt-2 inline-block text-xs text-sky-300 hover:underline"
                    >
                      Download {job.output_filename ?? 'output.mp4'}
                    </a>
                  )}
                </li>
              ))}
            </ul>
          </section>

          {orphanOutputs.length > 0 && (
            <section className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Other outputs</h3>
              <ul className="divide-y divide-zinc-800 rounded-xl border border-zinc-800 bg-zinc-900/40">
                {orphanOutputs.map((o) => (
                  <li key={o.filename} className="flex items-center justify-between px-4 py-2.5 text-sm">
                    <span className="text-zinc-200">{o.filename}</span>
                    <a href={`${o.url}?download=1`} className="text-xs text-sky-300 hover:underline">
                      Download
                    </a>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </div>
  );
}