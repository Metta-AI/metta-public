import { FC, useCallback, useContext, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { AppContext } from './AppContext'
import { Button } from './components/Button'
import { Card } from './components/Card'
import { Input } from './components/Input'
import { JobsTable } from './components/JobsTable'
import { Spinner } from './components/Spinner'
import { JobRequest, JobStatus } from './repo'

const StatusDropdown: FC<{ value: JobStatus | ''; onChange: (value: JobStatus | '') => void }> = ({
  value,
  onChange,
}) => {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value as JobStatus | '')}
      className="rounded border h-8 border-gray-300 bg-white text-gray-800 text-sm py-1 px-2"
    >
      <option value="">All Statuses</option>
      <option value="pending">Pending</option>
      <option value="dispatched">Dispatched</option>
      <option value="running">Running</option>
      <option value="completed">Completed</option>
      <option value="failed">Failed</option>
    </select>
  )
}

export const EpisodeJobs: FC = () => {
  const { repo } = useContext(AppContext)
  const [searchParams, setSearchParams] = useSearchParams()
  const [jobs, setJobs] = useState<JobRequest[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [statusFilter, setStatusFilter] = useState<JobStatus | ''>('')
  const [page, setPage] = useState(0)
  const pageSize = 50

  const jobIdFilter = searchParams.get('jobId') || ''

  const handleJobIdChange = (value: string) => {
    if (value) {
      setSearchParams({ jobId: value })
    } else {
      setSearchParams({})
    }
    setPage(0)
  }

  const loadJobs = useCallback(async () => {
    try {
      const statuses = statusFilter ? [statusFilter] : undefined
      const result = await repo.getJobs({
        job_type: 'episode',
        statuses,
        job_id: jobIdFilter || undefined,
        limit: pageSize,
        offset: page * pageSize,
      })
      setJobs(result)
      setError(null)
    } catch (err: any) {
      setError(`Failed to load jobs: ${err.message}`)
    } finally {
      setLoading(false)
    }
  }, [repo, statusFilter, jobIdFilter, page])

  useEffect(() => {
    loadJobs()
  }, [loadJobs])

  useEffect(() => {
    const interval = setInterval(loadJobs, 5000)
    return () => clearInterval(interval)
  }, [loadJobs])

  return (
    <div className="p-5 max-w-[1600px] mx-auto">
      <Card title="Episode Jobs">
        {error && (
          <div className="px-4 py-3 mb-5 text-sm bg-red-50 border border-red-400 text-red-800 rounded">{error}</div>
        )}

        <div className="mb-4 flex gap-4 items-center">
          <div className="max-w-80">
            <Input
              value={jobIdFilter}
              onChange={(value) => handleJobIdChange(value)}
              placeholder="Filter by Job ID..."
            />
          </div>
          <StatusDropdown value={statusFilter} onChange={setStatusFilter} />
          <Button onClick={loadJobs} disabled={loading}>
            Refresh
          </Button>
          {jobIdFilter && (
            <Button onClick={() => handleJobIdChange('')} theme="secondary">
              Clear Filter
            </Button>
          )}
        </div>

        {loading && jobs.length === 0 ? (
          <Spinner size="lg" />
        ) : (
          <>
            <JobsTable jobs={jobs} />
            <div className="flex gap-2 justify-center py-5">
              <Button onClick={() => setPage((p) => Math.max(0, p - 1))} disabled={page === 0}>
                Previous
              </Button>
              <span className="px-3 py-2 text-sm">Page {page + 1}</span>
              <Button onClick={() => setPage((p) => p + 1)} disabled={jobs.length < pageSize}>
                Next
              </Button>
            </div>
          </>
        )}
      </Card>
    </div>
  )
}
