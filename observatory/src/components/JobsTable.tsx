import clsx from 'clsx'
import { FC, Fragment, useState } from 'react'

import { JobRequest, JobStatus } from '../repo'
import { formatDate, formatDurationBetween } from '../utils/datetime'
import { StyledLink } from './StyledLink'
import { Table, TD, TH, TR } from './Table'

export const StatusBadge: FC<{ status: JobStatus }> = ({ status }) => {
  const colors: Record<JobStatus, string> = {
    pending: 'bg-gray-100 text-gray-800',
    dispatched: 'bg-blue-100 text-blue-800',
    running: 'bg-yellow-100 text-yellow-800',
    completed: 'bg-green-100 text-green-800',
    failed: 'bg-red-100 text-red-800',
  }
  return <span className={`px-2 py-1 rounded text-xs font-medium ${colors[status]}`}>{status}</span>
}

function getTimeDiffColor(from: string | null, to: string | null): string {
  if (!from || !to) return ''
  const fromTs = new Date(from).getTime()
  const toTs = new Date(to).getTime()
  const seconds = Math.floor((toTs - fromTs) / 1000)
  if (seconds < 10) return 'text-green-600'
  if (seconds < 60) return 'text-yellow-600'
  return 'text-red-500'
}

const Timeline: FC<{ job: JobRequest }> = ({ job }) => {
  const dispatchedDiff = formatDurationBetween(job.created_at, job.dispatched_at)
  const runningDiff = formatDurationBetween(job.dispatched_at, job.running_at)
  const completedDiff = formatDurationBetween(job.running_at, job.completed_at)

  return (
    <table className="text-xs">
      <tbody>
        <tr>
          <td className="pr-2 text-gray-600">Created:</td>
          <td className="text-right">{formatDate(job.created_at)}</td>
          <td className="pl-2 w-16"></td>
        </tr>
        <tr>
          <td className="pr-2 text-gray-600">Dispatched:</td>
          <td className="text-right">{formatDate(job.dispatched_at)}</td>
          <td className={clsx('pl-2 text-right', getTimeDiffColor(job.created_at, job.dispatched_at))}>
            {dispatchedDiff ? `+${dispatchedDiff}` : ''}
          </td>
        </tr>
        <tr>
          <td className="pr-2 text-gray-600">Running:</td>
          <td className="text-right">{formatDate(job.running_at)}</td>
          <td className={clsx('pl-2 text-right', getTimeDiffColor(job.dispatched_at, job.running_at))}>
            {runningDiff ? `+${runningDiff}` : ''}
          </td>
        </tr>
        <tr>
          <td className="pr-2 text-gray-600">Completed:</td>
          <td className="text-right">{formatDate(job.completed_at)}</td>
          <td className={clsx('pl-2 text-right', getTimeDiffColor(job.running_at, job.completed_at))}>
            {completedDiff ? `+${completedDiff}` : ''}
          </td>
        </tr>
      </tbody>
    </table>
  )
}

const parsePolicyUri = (uri: string): { uuid: string } | null => {
  const match = uri.match(/^metta:\/\/policy\/([0-9a-fA-F-]{36})$/)
  if (match) {
    return { uuid: match[1] }
  }
  return null
}

const PolicyLink: FC<{ uri: string }> = ({ uri }) => {
  const parsed = parsePolicyUri(uri)
  if (parsed) {
    return (
      <StyledLink to={`/policies/versions/${parsed.uuid}`} className="font-mono text-xs" title={uri}>
        {uri}
      </StyledLink>
    )
  }
  return (
    <div className="font-mono text-xs text-wrap break-all" title={uri}>
      {uri}
    </div>
  )
}

type JobRowProps = {
  job: JobRequest
  hidePolicyUris?: boolean
}

const JobRow: FC<JobRowProps> = ({ job, hidePolicyUris }) => {
  const [expanded, setExpanded] = useState(false)
  const policyUris = job.job?.policy_uris as string[] | undefined
  const episodeTags = job.job?.episode_tags as Record<string, string> | undefined
  const episodeId = job.result?.episode_id as string | undefined
  const resultError = job.result?.error as string | undefined
  const lifecycleError = job.error

  const hasError = resultError || lifecycleError
  const hasExpandableContent = !episodeId && (hasError || job.result)

  return (
    <Fragment>
      <TR
        className={clsx(hasExpandableContent && 'hover:bg-gray-50 cursor-pointer')}
        onClick={() => hasExpandableContent && setExpanded(!expanded)}
      >
        <TD className="font-mono text-xs">{job.id.slice(0, 8)}</TD>
        <TD>
          <div className="flex flex-col gap-1">
            <StatusBadge status={job.status} />
          </div>
        </TD>
        {!hidePolicyUris && (
          <TD>
            {policyUris?.map((uri, i) => (
              <div key={i}>
                <PolicyLink uri={uri} />
              </div>
            ))}
          </TD>
        )}
        <TD>
          {episodeTags && Object.keys(episodeTags).length > 0 ? (
            <div className="flex flex-wrap gap-1">
              {Object.entries(episodeTags).map(([k, v]) => (
                <span key={k} className="px-1.5 py-0.5 bg-gray-100 text-gray-600 text-xs rounded" title={`${k}: ${v}`}>
                  {k}={v}
                </span>
              ))}
            </div>
          ) : (
            <span className="text-gray-400">-</span>
          )}
        </TD>
        <TD>
          <Timeline job={job} />
        </TD>
        <TD>
          {episodeId ? (
            <StyledLink to={`/episodes/${episodeId}`}>View</StyledLink>
          ) : resultError ? (
            <span className="text-red-600 text-xs">{expanded ? '[-] Error' : '[+] Error'}</span>
          ) : job.result ? (
            <span className="text-gray-600 text-xs">{expanded ? '[-] Result' : '[+] Result'}</span>
          ) : (
            '-'
          )}
        </TD>
      </TR>
      {expanded && hasExpandableContent && (
        <tr className="bg-gray-50">
          <td colSpan={hidePolicyUris ? 5 : 6} className="px-3 py-2 space-y-2">
            {lifecycleError && (
              <div>
                <div className="text-xs font-medium text-gray-500 mb-1">Job lifecycle error:</div>
                <pre className="text-xs text-red-600">{lifecycleError}</pre>
              </div>
            )}
            {resultError && (
              <div>
                <div className="text-xs font-medium text-gray-500 mb-1">Episode-runner error:</div>
                <pre className="text-xs whitespace-pre-wrap text-red-600">{resultError}</pre>
              </div>
            )}
            {job.result && !resultError && (
              <div>
                <div className="text-xs font-medium text-gray-500 mb-1">Result:</div>
                <pre className="text-xs whitespace-pre-wrap text-gray-600">{JSON.stringify(job.result, null, 2)}</pre>
              </div>
            )}
          </td>
        </tr>
      )}
    </Fragment>
  )
}

type JobsTableProps = {
  jobs: JobRequest[]
  hidePolicyUris?: boolean
}

export const JobsTable: FC<JobsTableProps> = ({ jobs, hidePolicyUris }) => {
  return (
    <div className="overflow-x-auto">
      <Table>
        <Table.Header>
          <TH style={{ width: 100 }}>Job ID</TH>
          <TH style={{ width: 100 }}>Status</TH>
          {!hidePolicyUris && <TH>Policy URIs</TH>}
          <TH style={{ width: 200 }}>Tags</TH>
          <TH style={{ width: 280 }}>Timeline</TH>
          <TH style={{ width: 100 }}>Result</TH>
        </Table.Header>
        <Table.Body>
          {jobs.map((job) => (
            <JobRow key={job.id} job={job} hidePolicyUris={hidePolicyUris} />
          ))}
        </Table.Body>
      </Table>
      {jobs.length === 0 && <div className="p-5 text-center text-gray-500">No jobs found</div>}
    </div>
  )
}
